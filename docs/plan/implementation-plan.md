# DeepSeek 聊天页面 — 实施计划

配套设计文档：`docs/specs/2026-12-23-deepseek-chat-design.md`

## 实施顺序与分支

按评分表切分任务，每个任务从 `dev` 新建独立 `feature` 分支，完成后合并回 `dev`。

| # | 分支 | 交付内容 | 对应分值 | 验收方式 |
|---|------|----------|----------|----------|
| 1 | `feature/project-init` | 前后端脚手架、配置、设计文档、计划文档、gitignore | S1 S2 | 目录结构完整，`.env.example` 齐全 |
| 2 | `feature/auth` | 注册/登录接口、JWT、密码哈希、登录注册页 | F1 | 新用户可注册并进入会话页；错误密码有提示 |
| 3 | `feature/core-chat` | 会话 CRUD、SSE 流式通道、markdown 流式渲染 | F2 F5 | 新建/重命名/删除会话；回答逐字输出且标题/代码块渲染正确 |
| 4 | `feature/thinking-search` | reasoning_content 分流、思考折叠区、deepseek_web_search、来源卡片、模型切换 | F3 F4 F6 | 思考链独立流式；搜索返回来源；切换模型请求命中对应 ID |
| 5 | `feature/docker` | 后端 Dockerfile、前端多阶段 Dockerfile + nginx、compose 三容器编排 | S6 S7 S8 | `docker compose config` 通过；三服务齐备 |

## 关键技术决策

1. **流式协议**：后端 `StreamingResponse` + `text/event-stream`，事件类型 `reasoning` / `content` / `search` / `citations` / `done` / `error`。前端用 `fetch` + `ReadableStream` 解析，因需携带 JWT 头，不能用 `EventSource`。
2. **联网搜索**：声明官方 `tools: [{"type": "deepseek_web_search"}]`。实测返回结构中 `server_tool_calls` 为两层 `[step{calls:[{action, sources}]}]`，须展开 call 层再取 `action.queries` 与 `sources`。
3. **模型约束**：仅 `deepseek-flash` 支持服务端联网工具；`deepseek-v4-pro` 发起搜索请求时后端返回 400，前端同步禁用按钮。
4. **思考参数**：思考模式下不携带 `temperature` / `presence_penalty` / `frequency_penalty`。
5. **markdown 流式容错**：对未闭合代码围栏补齐，摘除行尾残缺标记，避免渲染闪烁。
6. **多轮上下文**：仅回传 `role` / `content`，不回传 `reasoning_content`。

## 验证清单

- [x] 注册 → 登录 → 进入会话页
- [x] 深度思考：reasoning 与 content 分两条事件流
- [x] 联网搜索：来源卡片在正文流式开始前出现（实测 0.8 秒，此刻正文长度 0）
- [x] 联网搜索：正文下方渲染参考来源列表
- [x] V4 Pro + 搜索被正确拒绝（400）
- [x] 会话新建 / 重命名 / 删除
- [x] 越权访问他人会话返回 404
- [x] 前端 `npm run build` 通过
- [x] `docker compose config` 通过
- [x] 三容器实跑，容器内 SSE 对话验证通过
- [x] 浏览器端全流程走查（截图见 `docs/screenshots/`）
- [x] 远程仓库推送与 PR（PR #1 #2 #3 均已合并）
- [ ] main 分支保护规则（需在 GitHub 网页手动配置，见 `docs/branch-protection.md`）

## 风险与应对

| 风险 | 应对 |
|------|------|
| API 额度低（约 0.94 元） | 演示用短问题，避免长上下文压测 |
| MySQL 3306 被其他软件服务占用 | 本地开发使用 phpstudy 实例；容器内用 3307 映射 |
| GitHub 网络抖动 | 推送失败时重试，或以 Gitee 作为备用远程 |
