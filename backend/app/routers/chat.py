import asyncio
import json
import logging
import threading
import time
from collections.abc import AsyncIterator
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal, get_db
from ..models import Conversation, Message, User
from ..schemas import ChatIn
from ..security import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

ALLOWED_MODELS = {"deepseek-flash", "deepseek-v4-pro"}
SEARCH_CAPABLE_MODELS = {"deepseek-flash"}  # V4 Pro 不支持服务端联网工具

# 同一会话同一时刻只允许一条进行中的回复，否则并发两条流会各自读同一份历史，
# 落库顺序交错，历史变成 user,user,assistant,assistant 这种非法序列。
# 进程内互斥，基于单 worker 部署（见 Dockerfile CMD）；多 worker 需换分布式锁。
_active_streams: dict[int, float] = {}
_active_streams_lock = threading.Lock()
_STREAM_STALE_AFTER = 600  # 秒；兜底清理因客户端异常断开而未被释放的条目


def _reserve_stream(conv_id: int) -> bool:
    """抢占会话的流式生成权。已被占用返回 False。"""
    now = time.monotonic()
    with _active_streams_lock:
        for cid, started in list(_active_streams.items()):
            if now - started > _STREAM_STALE_AFTER:
                _active_streams.pop(cid, None)
                logger.warning("stale stream reservation cleared (conv=%s)", cid)
        if conv_id in _active_streams:
            return False
        _active_streams[conv_id] = now
        return True


def _release_stream(conv_id: int) -> None:
    with _active_streams_lock:
        _active_streams.pop(conv_id, None)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_messages(history: list[Message], user_text: str) -> list[dict]:
    """多轮上下文只回传 role/content（无 tools 时 reasoning_content 会被忽略）。"""
    msgs = [{"role": m.role, "content": m.content or ""} for m in history]
    msgs.append({"role": "user", "content": user_text})
    return msgs


_UPSTREAM_USER_MESSAGES = {
    400: "请求参数有误，请调整后重试",
    401: "模型服务鉴权失败，请检查服务端 API Key 配置",
    402: "模型服务额度不足，请检查账户余额",
    403: "模型服务拒绝了本次请求，请检查权限配置",
    404: "模型服务地址无效，请检查服务端 base_url 配置",
    429: "请求过于频繁，请稍后再试",
}


def _upstream_error_message(status: int) -> str:
    if status in _UPSTREAM_USER_MESSAGES:
        return _UPSTREAM_USER_MESSAGES[status]
    if 500 <= status < 600:
        return "模型服务暂时不可用，请稍后重试"
    return f"模型服务返回异常（{status}）"


async def stream_deepseek(payload: dict, model: str) -> AsyncIterator[dict]:
    body = {
        "model": model,
        "messages": payload["messages"],
        "stream": True,
    }
    if payload["thinking"]:
        body["thinking"] = {"type": "enabled"}
        body["reasoning_effort"] = "high"
    else:
        body["thinking"] = {"type": "disabled"}
    if payload["web_search"]:
        body["tools"] = [{"type": "deepseek_web_search"}]

    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=180, write=10, pool=10)) as client:
        async with client.stream(
            "POST", f"{settings.deepseek_base_url}/chat/completions",
            headers=headers, json=body,
        ) as resp:
            if resp.status_code != 200:
                raw = await resp.aread()
                # 上游的错误详情里可能包含 key 片段、请求 id、内部路径等，
                # 只记录到服务端日志，给用户的是可读的原因，不外泄细节。
                logger.warning("upstream rejected request: status=%s body=%s",
                               resp.status_code, raw.decode(errors="replace")[:500])
                yield {
                    "event": "error",
                    "data": {"message": _upstream_error_message(resp.status_code)},
                }
                return

            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                chunk = line[5:].strip()
                if chunk == "[DONE]":
                    break
                try:
                    data = json.loads(chunk)
                except json.JSONDecodeError:
                    continue
                yield {"event": "_chunk", "data": data}


class ConversationGone(Exception):
    """生成过程中会话被删除，assistant 消息无法再落库。"""


def _save_assistant_message(conv_id: int, answer: str, thought: str) -> int:
    """保存 assistant 回复，返回消息 id。

    会话在流式期间被删除时，外键会拒绝插入。这里把这种情况识别为
    ConversationGone，让上层给出友好提示，而不是把数据库报错原文抛给前端。
    """
    db = SessionLocal()
    try:
        msg = Message(
            conversation_id=conv_id, role="assistant",
            content=answer, reasoning=thought or None,
        )
        db.add(msg)
        db.flush()
        message_id = msg.id
        db.commit()
        return message_id
    except IntegrityError as exc:
        db.rollback()
        if _is_foreign_key_error(exc):
            raise ConversationGone from exc
        raise
    finally:
        db.close()


def _is_foreign_key_error(exc: IntegrityError) -> bool:
    code = getattr(getattr(exc, "orig", None), "args", [None])[0]
    return code == 1452  # MySQL: Cannot add or update a child row


def _drop_user_turn(conv_id: int, user_message_id: int | None) -> None:
    """删除本轮写入的 user 消息，让这一轮干净地回退。

    按主键删除而不是按内容匹配：用户连发两条同样的话时，按内容会误删更早的那条。
    """
    if user_message_id is None:
        return
    db = SessionLocal()
    try:
        msg = db.get(Message, user_message_id)
        if msg is not None and msg.role == "user" and msg.conversation_id == conv_id:
            db.delete(msg)
            db.commit()
    except Exception:  # 回滚是尽力而为，失败不能影响主流程
        db.rollback()
        logger.exception("failed to rollback user turn (conv=%s, msg=%s)", conv_id, user_message_id)
    finally:
        db.close()


def _save_interrupted_turn(conv_id: int, answer: str, thought: str, user_message_id: int | None) -> None:
    """客户端中途停止时的收尾。

    已经流到前端的内容会留在界面上，刷新后必须一致，所以有内容就落库；
    一个字都没收到则整轮回滚，避免留下一条等不到回复的 user 消息。
    """
    if not answer.strip():
        _drop_user_turn(conv_id, user_message_id)
        return
    db = SessionLocal()
    try:
        msg = Message(
            conversation_id=conv_id, role="assistant",
            content=answer, reasoning=thought or None,
        )
        db.add(msg)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _is_foreign_key_error(exc):
            logger.info("conversation %s deleted while streaming; partial reply dropped", conv_id)
        else:
            logger.exception("failed to save interrupted turn (conv=%s)", conv_id)
    except Exception:
        db.rollback()
        logger.exception("failed to save interrupted turn (conv=%s)", conv_id)
    finally:
        db.close()


def _iter_calls(steps: list[dict]) -> list[dict]:
    """server_tool_calls 是两层结构：[step{index, calls:[call...]}]，展开成 call 列表。"""
    out: list[dict] = []
    for step in steps or []:
        out.extend(step.get("calls") or [])
    return out


def _merge_sources(acc: dict, steps: list[dict]) -> list[dict]:
    """把流式分片的搜索源按 url 去重合并，供前端展示来源卡片。"""
    for call in _iter_calls(steps):
        for src in call.get("sources") or []:
            url = src.get("url")
            if not url:
                continue
            if url not in acc:
                acc[url] = {
                    "url": url,
                    "title": src.get("title") or "",
                    "site_name": src.get("site_name") or "",
                }
    return list(acc.values())


@router.post("")
def chat(
    payload: ChatIn,
    user: User = Depends(get_current_user),
):
    if payload.model not in ALLOWED_MODELS:
        raise HTTPException(400, "不支持的模型")
    if payload.web_search and payload.model not in SEARCH_CAPABLE_MODELS:
        raise HTTPException(400, "该模型不支持联网搜索，请切换到 Flash 模型")

    # 会话归属与历史在进入流之前同步读取，避免在异步生成器里长期持有连接
    db = SessionLocal()
    conv_id: int | None = None
    user_message_id: int | None = None
    try:
        conv = db.get(Conversation, payload.conversation_id)
        if conv is None or conv.user_id != user.id:
            raise HTTPException(404, "会话不存在")

        # 同一会话并发回复会打乱历史顺序，直接拒绝后到的请求
        if not _reserve_stream(conv.id):
            raise HTTPException(409, "该会话正在生成回复，请稍候再发送")
        conv_id = conv.id
        history = db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.id.asc())
        ).all()
        messages = build_messages(history, payload.message)

        # 首条消息自动生成标题
        if conv.title in ("新对话", "") and not history:
            conv.title = payload.message.strip()[:20] or "新对话"
        conv.model = payload.model
        # 显式刷新会话活跃时间：仅增删 Message 时 Conversation 行不会被标记为 dirty，
        # 数据库的 ON UPDATE CURRENT_TIMESTAMP 不会触发，会话列表就会按错误的顺序排列。
        conv.updated_at = datetime.now()
        user_msg = Message(conversation_id=conv.id, role="user", content=payload.message)
        db.add(user_msg)
        db.commit()
        user_message_id = user_msg.id
    except BaseException:
        # 占位后任何失败（含请求被人为中断）都要回滚并释放，否则会话会被永久锁死
        db.rollback()
        if conv_id is not None:
            _release_stream(conv_id)
        raise
    finally:
        db.close()

    upstream = {
        "messages": messages,
        "thinking": payload.thinking,
        "web_search": payload.web_search,
    }

    async def event_generator() -> AsyncIterator[str]:
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        sources: dict[str, dict] = {}
        citations: list[dict] = []
        queries: list[str] = []
        message_id: int | None = None

        try:
            async for item in stream_deepseek(upstream, payload.model):
                if item["event"] == "error":
                    # 上游拒绝本次请求（鉴权失败、参数错误、限流等）：本轮没有回答，
                    # 必须回滚已写入的 user 消息，否则历史里会永久残留一条等不到回复的消息。
                    yield sse("error", item["data"])
                    _drop_user_turn(conv_id, user_message_id)
                    return
                data = item["data"]
                choices = data.get("choices") or []
                if not choices:
                    continue
                first = choices[0]
                delta = first.get("delta") or {}

                # 联网搜索的进度事件在 choices[0].server_tool_event（与 delta 并列），
                # 在正文开始之前就到达，正好用于「流中展示来源」。
                tool_event = first.get("server_tool_event")
                if tool_event:
                    ev_call = tool_event.get("call") or {}
                    if tool_event.get("type") == "call_started":
                        action = ev_call.get("action") or {}
                        for q in action.get("queries") or []:
                            q = (q or "").strip()
                            if q and q not in queries:
                                queries.append(q)
                        if queries:
                            yield sse("search", {"queries": queries, "sources": list(sources.values())})
                    elif tool_event.get("type") == "call_completed":
                        merged = _merge_sources(sources, [{"calls": [ev_call]}])
                        if merged:
                            yield sse("search", {"queries": queries, "sources": merged})

                rc = delta.get("reasoning_content")
                if rc:
                    reasoning_parts.append(rc)
                    yield sse("reasoning", {"text": rc})
                stc = delta.get("server_tool_calls")
                if stc:
                    for call in _iter_calls(stc):
                        action = call.get("action") or {}
                        for q in action.get("queries") or []:
                            q = (q or "").strip()
                            if q and q not in queries:
                                queries.append(q)
                    merged = _merge_sources(sources, stc)
                    if merged:
                        yield sse("search", {"queries": queries, "sources": merged})

                ann = delta.get("annotations")
                if ann:
                    for a in ann:
                        uc = a.get("url_citation") if a.get("type") == "url_citation" else None
                        if uc and uc.get("url") and all(c["url"] != uc["url"] for c in citations):
                            citations.append({"url": uc["url"], "title": uc.get("title") or ""})
                    if citations:
                        yield sse("citations", {"citations": citations})

                ct = delta.get("content")
                if ct:
                    content_parts.append(ct)
                    yield sse("content", {"text": ct})

            answer = "".join(content_parts)
            thought = "".join(reasoning_parts)

            # 落库：正文入库，思考链作为该条消息的附属字段一并保存，便于刷新后回看
            try:
                message_id = _save_assistant_message(conv_id, answer, thought)
            except ConversationGone:
                # 会话在生成过程中被删除：内容已经推送给用户，但已无处保存
                yield sse("error", {"message": "该会话已被删除，本次回复未能保存"})
                return

            yield sse("done", {
                "message_id": message_id,
                "content": answer,
                "reasoning": thought,
                "sources": list(sources.values()),
                "citations": citations,
            })
        except httpx.HTTPError:
            yield sse("error", {"message": "网络请求失败，请稍后重试"})
            # 上游失败时本轮没有回答，必须把已写入的 user 消息一并回滚，
            # 否则历史会留下一条永远等不到回复的用户消息。
            _drop_user_turn(conv_id, user_message_id)
        except (asyncio.CancelledError, GeneratorExit):
            # 客户端主动停止生成（前端 stop()）或连接断开。已流出的内容仍留在
            # 用户界面上，刷新后必须一致，所以把半截回答落库；一个字都没收到就整轮回滚。
            _save_interrupted_turn(
                conv_id, "".join(content_parts), "".join(reasoning_parts), user_message_id
            )
            raise
        except Exception:  # 兜底，保证前端不白屏；不把内部异常细节暴露给客户端
            logger.exception("chat stream failed (conv=%s)", conv_id)
            _drop_user_turn(conv_id, user_message_id)
            yield sse("error", {"message": "生成失败，请稍后重试"})
        finally:
            # 无论正常结束、异常还是被取消，都必须释放会话的生成权
            _release_stream(conv_id)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
