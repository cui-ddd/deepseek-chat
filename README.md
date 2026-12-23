# DeepSeek 聊天页面

基于 React + FastAPI + MySQL 的 DeepSeek 聊天页面，支持 SSE 流式对话、深度思考、联网搜索、会话管理与模型切换。

## 技术栈

| 层 | 技术 |
|----|------|
| 前端 | React 18 + Vite + react-markdown |
| 后端 | FastAPI + SQLAlchemy + PyMySQL |
| 数据库 | MySQL 8.0 |
| 部署 | Docker + Docker Compose（前端 nginx / 后端 uvicorn / MySQL） |

## 功能

- 用户注册与登录（JWT + bcrypt）
- SSE 流式对话输出
- Markdown 流式渲染（含代码高亮与未闭合围栏容错）
- 深度思考（`reasoning_content` 独立流 + 折叠展示）
- 联网搜索（官方 `deepseek_web_search` 工具，带来源卡片与引用）
- 会话管理（列表、新建、删除、重命名）
- 模型切换（`deepseek-flash` / `deepseek-v4-pro`）

## 目录结构

```
deepseek-chat/
├── backend/            FastAPI 后端
│   ├── app/
│   │   ├── routers/    auth / conversations / chat
│   │   ├── models.py   用户、会话、消息
│   │   └── main.py     应用入口
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/           React 前端
│   ├── src/components/ LoginPage / ChatApp / MarkdownStream / ThinkingBlock / Sources
│   ├── Dockerfile      多阶段构建 -> nginx
│   └── nginx.conf      含 SSE 反代（关闭缓冲）
├── db/init.sql         MySQL 初始化
├── docker-compose.yml  三容器编排
└── docs/               设计文档与计划文档
```

## 本地运行

### 1. 数据库

确保 MySQL 8 已启动，创建库（后端首次启动也会自动创建）：

```sql
CREATE DATABASE deepseek_chat DEFAULT CHARACTER SET utf8mb4;
```

### 2. 后端

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows
pip install -r requirements.txt
cp .env.example .env          # 填入 DEEPSEEK_API_KEY 与数据库密码
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. 前端

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

前端 `vite.config.js` 中 `/api` 默认代理到 `http://127.0.0.1:8001`，如后端端口不同请同步修改。

### 4. Docker 一键启动

```bash
cp .env.example .env          # 填入 DEEPSEEK_API_KEY
docker compose up -d --build
```

访问 `http://localhost:8080`。

| 服务 | 容器端口 | 宿主机端口 |
|------|----------|-----------|
| frontend | 80 | 8080 |
| backend | 8000 | 8000 |
| db | 3306 | 3307 |

## API 一览

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/register` | 注册 |
| POST | `/api/auth/login` | 登录 |
| GET | `/api/conversations` | 会话列表 |
| POST | `/api/conversations` | 新建会话 |
| PATCH | `/api/conversations/{id}` | 重命名 |
| DELETE | `/api/conversations/{id}` | 删除 |
| GET | `/api/conversations/{id}/messages` | 历史消息 |
| POST | `/api/chat` | SSE 流式对话 |

SSE 事件类型：`reasoning`、`content`、`search`、`citations`、`done`、`error`。

## Git 流程

```
main          ← 受保护，仅通过 PR 合并
 └─ dev       ← 集成分支
     ├─ feature/project-init
     ├─ feature/auth
     ├─ feature/core-chat
     ├─ feature/thinking-search
     └─ feature/docs
```

## 说明

- 仅 `deepseek-flash` 支持服务端联网搜索，切到 `deepseek-v4-pro` 时前端会禁用该按钮。
- `.env` 不入库，密钥只存在于本地。
