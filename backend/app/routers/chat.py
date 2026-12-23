import json
from collections.abc import AsyncIterator

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal, get_db
from ..models import Conversation, Message, User
from ..schemas import ChatIn
from ..security import get_current_user

router = APIRouter(prefix="/api/chat", tags=["chat"])

ALLOWED_MODELS = {"deepseek-flash", "deepseek-v4-pro"}
SEARCH_CAPABLE_MODELS = {"deepseek-flash"}  # V4 Pro 不支持服务端联网工具


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_messages(history: list[Message], user_text: str) -> list[dict]:
    """多轮上下文只回传 role/content（无 tools 时 reasoning_content 会被忽略）。"""
    msgs = [{"role": m.role, "content": m.content or ""} for m in history]
    msgs.append({"role": "user", "content": user_text})
    return msgs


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
                try:
                    detail = json.loads(raw).get("error", {}).get("message", raw.decode()[:300])
                except Exception:
                    detail = raw.decode()[:300] or "上游服务异常"
                yield {"event": "error", "data": {"message": f"DeepSeek 接口错误（{resp.status_code}）：{detail}"}}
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
    try:
        conv = db.get(Conversation, payload.conversation_id)
        if conv is None or conv.user_id != user.id:
            raise HTTPException(404, "会话不存在")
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
        user_msg = Message(conversation_id=conv.id, role="user", content=payload.message)
        db.add(user_msg)
        db.commit()
        conv_id = conv.id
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
                    yield sse("error", item["data"])
                    return
                data = item["data"]
                choices = data.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}

                rc = delta.get("reasoning_content")
                if rc:
                    reasoning_parts.append(rc)
                    yield sse("reasoning", {"text": rc})

                # 注意：上游会把 server_tool_calls 与首段 content 放在同一个 chunk 里，
                # 因此必须全部字段处理完，不能提前 continue。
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
            db2 = SessionLocal()
            try:
                msg = Message(
                    conversation_id=conv_id, role="assistant",
                    content=answer, reasoning=thought or None,
                )
                db2.add(msg)
                db2.flush()
                message_id = msg.id
                db2.commit()
            finally:
                db2.close()

            yield sse("done", {
                "message_id": message_id,
                "content": answer,
                "reasoning": thought,
                "sources": list(sources.values()),
                "citations": citations,
            })
        except httpx.HTTPError as e:
            yield sse("error", {"message": f"网络请求失败：{e}"})
        except Exception as e:  # 兜底，保证前端不白屏
            yield sse("error", {"message": f"生成失败：{e}"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
