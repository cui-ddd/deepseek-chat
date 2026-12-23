# DeepSeek 聊天页面 — 设计文档

- 作者：崔涵（人工智能学院 · 2601B班）
- 日期：2026-12-23
- 定位：2601B 第一周周考技能试卷 · 技能题（100 分）

## 1. 意图与缘由

用 vibe coding 的方式完成一套可交付的 DeepSeek 聊天页面：前端 React、后端 FastAPI、数据库 MySQL，并完整演示工程规范（gitflow、PR、Docker 三容器编排）。

这份文档有两个身份：既是开发依据，也是试卷要求的「规格设计文件」（5 分）。因此除技术设计外，还专门记录评分点与任务的对应关系。

## 2. 目标

### 功能目标（50 分）

| # | 功能 | 分值 | 验收标准 |
|---|------|------|----------|
| F1 | 登录、注册 | 10 | 注册写库、密码哈希存储、签发 JWT；登录失败有明确提示；登录后进入会话页 |
| F2 | markdown 流式渲染 | 5 | 模型输出边收边渲染，代码块高亮，不出现「先显示原始井号再变标题」的闪烁 |
| F3 | 深度思考 | 10 | 思考链独立折叠区，实时流式展开；正文单独渲染；可折叠/展开、耗时显示 |
| F4 | 联网搜索 | 10 | 声明 `deepseek_web_search`，流中展示检索来源（标题+URL），正文带引用 |
| F5 | 会话管理 | 5 | 左侧会话列表、新建、删除、重命名（双击或菜单改名），持久化到 MySQL |
| F6 | 模型切换 | 5 | 输入框旁下拉在 Flash / V4 Pro 间切换，实际请求命中对应模型 ID |
| F7 | 整体无报错无 bug | 5 | 全流程走通，浏览器控制台与后端日志无未处理异常 |

### 规范目标（50 分）

| # | 要求 | 分值 | 落地方式 |
|---|------|------|----------|
| S1 | 前后端初始化与配置（React / FastAPI / MySQL） | 5 | 两个独立工程目录，`.env.example` 齐全 |
| S2 | 产出规格设计文件、计划文档 | 5 | 本文档 + `docs/plan/implementation-plan.md` |
| S3 | 设计合理 gitflow 且 Agent 严格遵守 | 10 | 见第 5 节，每个 task 一个 feature 分支 |
| S4 | 推 dev 到远程，提 PR 合并 main | 10 | 每个功能完成后推 dev；阶段性提 PR 合 main |
| S5 | 远程 main 分支不允许删除、推送，合并必须 PR | 5 | GitHub 分支保护规则 + 截图留证 |
| S6 | Docker 容器化部署 | 5 | 前端、后端各自可单独 build 运行 |
| S7 | AI 生成前后端 Dockerfile | 5 | 两个 Dockerfile，多阶段构建 |
| S8 | Docker compose 编排前端/后端/数据库 | 5 | `docker-compose.yml` 三个服务，一条命令起全站 |

### 非目标

- 不做多租户/团队协作、不做文件上传、不做多模态图片输入。
- 不做生产级高可用（无负载均衡、无 Redis 缓存、无消息队列）。
- 不追求与 DeepSeek 官网像素级一致，只还原布局骨架与交互结构。
- 不做用户自定义系统提示词、不做对话分享。

### 反目标（技术上跑通也算失败的情况）

- 深度思考用假数据、假延迟模拟——必须是真实 `reasoning_content` 流。
- 联网搜索写死几条结果——必须真实调用官方搜索工具。
- gitflow 只存在于文档里，历史里看不到 feature 分支和 PR。
- 用 SQLite/内存库冒充 MySQL。
- 代码里硬编码 API Key 或提交 `.env`。

## 3. 约束

- **时间**：试卷给 3.5 小时（含理论卷），代码须能在该窗口内完成并可演示。
- **API 额度**：key 余额约 0.94 元，演示够用，开发期不跑大规模压测。
- **联网搜索能力**：仅 `deepseek-flash` 支持服务器侧 web 工具；`deepseek-v4-pro` 不支持。前端在 V4 Pro 下需对「联网搜索」按钮做可用性提示。
- **思考参数**：思考模式与 `temperature` / `presence_penalty` / `frequency_penalty` 互斥，请求中不得携带。
- **环境**：Windows 10 + Git Bash，Node 24、Python 3.13、MySQL 8.0.12（phpstudy）、Docker Desktop（需启动）。

## 4. 方案比较与选择

### 方案 A：按评分表切 task，每 task 一个 feature 分支（已选）

初始化 → 登录注册 → 会话管理 → SSE 流式与 markdown → 深度思考 → 联网搜索 → 模型切换 → Docker，逐块从 dev 拉分支、完成后合并。

- 优点：git 历史与评分表 1:1 对应，答辩可逐条对照；每块可独立回滚。
- 代价：推进需顺序进行，周期略长。

### 方案 B：功能一次性做完，后期补流程

- 优点：页面出现得早。
- 缺点：历史呈「一坨合并」，规范分 25 分难以证明，答辩风险高。

### 方案 C：一次性交付最终项目

- 优点：最快。
- 缺点：无过程、无分支历史，基本放弃规范分。

**选择理由**：试卷规范分与功能分各占一半，只有 A 能同时满足「过程可证明」与「结果可用」。

### 关键技术选型（builder 层的取舍，已定）

- **流式协议**：后端 FastAPI `StreamingResponse`，`text/event-stream`；事件类型 `reasoning` / `content` / `search` / `done` / `error`，前端用 `fetch` + `ReadableStream` 解析（不用 EventSource，因需带 Authorization 头）。
- **联网搜索**：直接用 DeepSeek 官方 `tools: [{"type":"deepseek_web_search"}]`（Chat Completions 协议），不引入第三方搜索服务。
- **认证**：JWT（`python-jose` + `passlib[bcrypt]`），token 存 localStorage，请求走 `Authorization: Bearer`。
- **ORM/迁移**：SQLAlchemy 2.x + 建表脚本（不引入 Alembic，节省时间；三张表加一条初始化 SQL 足够）。
- **markdown 渲染**：`react-markdown` + `remark-gfm` + `rehype-highlight`，流式期间对未闭合代码块做容错补齐。
- **Docker**：前端多阶段（node build → nginx），后端 slim 镜像 + uvicorn，MySQL 8 官方镜像 + 初始化 SQL 挂载。

## 5. gitflow 规范（S3 核心）

分支：

- `main`：受保护，禁止直接 push，只能通过 PR 合入。
- `dev`：集成分支，功能分支的合并目标。
- `feature/<task>`：每个 task 从 `dev` 拉出，完成后合回 `dev`。

规则：

1. 任何代码不得直接提交到 `main`。
2. 每个 task 开始前先 `git checkout dev && git pull`，再 `git checkout -b feature/<task>`。
3. 功能分支完成后合回 `dev`（本地合并，保留分支名可追溯）。
4. 阶段性把 `dev` 推远程，并以 PR 合并到 `main`。
5. 远程 `main` 开启分支保护：禁止删除、禁止直接 push、必须 PR。

任务与分支对应：

| 分支 | 内容 | 对应得分 |
|------|------|----------|
| `feature/project-init` | 前后端脚手架、目录、配置、文档 | S1 S2 |
| `feature/auth` | 注册、登录、JWT、用户表 | F1 |
| `feature/conversations` | 会话 CRUD、消息表、会话列表 UI | F5 |
| `feature/sse-chat` | SSE 流式通道、markdown 流式渲染 | F2 |
| `feature/thinking` | reasoning_content 分流、思考折叠区 | F3 |
| `feature/web-search` | deepseek_web_search 工具、来源展示 | F4 |
| `feature/model-switch` | 模型下拉、后端透传模型 ID | F6 |
| `feature/docker` | Dockerfile ×2、compose、nginx | S6 S7 S8 |

## 6. 架构

```
浏览器 (React + Vite)
   │  HTTP / SSE (Authorization: Bearer <JWT>)
   ▼
FastAPI
   ├── /api/auth       注册/登录
   ├── /api/conversations  会话 CRUD
   └── /api/chat       SSE 流式转发
          │
          ▼
     DeepSeek API (chat/completions, stream=true)
          │
   SQLAlchemy ──► MySQL 8
```

数据表：

- `users(id, username, password_hash, created_at)`
- `conversations(id, user_id, title, model, created_at, updated_at)`
- `messages(id, conversation_id, role, content, reasoning, created_at)`

## 7. 已定细节

- 会话标题：首条用户消息截取前 20 字自动生成，可手动重命名覆盖。
- 删除会话：级联删除消息。
- 思考链不入库（仅当轮展示），正文与用户消息入库，保证多轮上下文。
- 多轮上下文只发 `role/content`，不回传 `reasoning_content`（无 tools 时官方会忽略）。
- 错误处理：API 401/额度不足/网络断开，SSE 发 `error` 事件，前端气泡提示，不白屏。
- 端口：前端 5173（dev，经 Vite proxy）/ 80（容器内 nginx）；后端 8000；MySQL 3306。

## 8. 留给 builder 的部分

- 具体组件拆分与文件命名。
- 样式细节与配色（参考截图：左侧窄侧栏 + 底部输入框 + 圆角胶囊按钮）。
- 测试策略与验证脚本的具体写法。
- 文档与提交信息的具体措辞。
