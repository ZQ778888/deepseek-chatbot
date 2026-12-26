# DeepSeek 聊天机器人

课程项目：基于 **FastAPI + SQLAlchemy + SQLite + Vue 3 + Vite + Pinia + Vue Router** 的多轮聊天机器人。普通对话支持流式输出；Agent 模式通过 OpenAI 兼容的 `tool_calls` 调用 `search_web`，最多 5 轮，并返回可追溯的步骤与来源。

## 功能

- F1 多轮对话：同一会话保存完整上下文，并把历史消息传给模型。
- F2 会话管理：会话列表、按最近活跃排序、新建会话（首条消息落库）与级联删除。
- F3 流式输出：`/api/chat/stream` 返回纯文本分块，前端边收边渲染。
- F4 ORM 持久化：SQLAlchemy 模型 + SQLite，服务重启后消息仍在。
- F5 关键词查询：只查当前会话，忽略大小写并保留原始顺序，`%`、`_` 按字面匹配。
- F6 前端界面：对话页、会话管理页、404 页、错误态与关键词筛选。
- F7 Agent 工具调用：模型返回 `tool_calls`，后端执行搜索并回传 `tool` 消息。
- F8 来源展示：响应和 assistant 消息保存 `steps`、`sources`，前端展示研究轨迹与来源链接。

## 目录

| 路径 | 说明 |
| --- | --- |
| `backend/app/config.py` | `Settings`、`SecretStr`、路径解析 |
| `backend/app/db.py` / `models.py` | SQLAlchemy 引擎、ORM 模型、UTC 时间类型 |
| `backend/app/store/` | 会话/消息仓储与事务 |
| `backend/app/routers/` | `/api` 下的聊天、会话、Agent 路由 |
| `backend/app/services/` | 聊天编排、Agent 编排、OpenAI 兼容模型客户端 |
| `backend/app/agent/` | `search_web` 适配器、最多 5 轮的 Agent 循环 |
| `backend/tests/` | 离线 pytest：存储、接口、Agent、模型客户端、生产托管 |
| `frontend/src/` | Vue 视图、Pinia store、API 客户端与组件 |
| `docs/软件设计说明书.md` | 完整课程设计说明书 |
| `docs/images/` | 说明书使用的页面截图 |

## 环境要求

- Python 3.9+（本地验证版本：3.9.13）
- Node.js 20.19+（本地验证版本：24.22.3）
- pnpm 或 npm；下文默认使用 pnpm，也可用 `npm --prefix frontend ...` 等价命令

## 安装

在仓库根目录执行：

```powershell
python -m pip install -r backend/requirements-dev.txt
pnpm --dir frontend install
```

## 配置 `.env`

真实配置只放在本地的 `backend/.env`，它已被 `.gitignore` 排除，禁止提交。先复制模板：

```powershell
Copy-Item backend/.env.example backend/.env
```

变量名与示例值（示例不是真实 Key）：

```dotenv
CHATBOT_API_KEY=your-deepseek-api-key
CHATBOT_BASE_URL=https://api.deepseek.com
CHATBOT_MODEL=deepseek-chat
CHATBOT_SEARCH_URL=https://api.deepseek.com/v1/tools/search
CHATBOT_TIMEOUT_SECONDS=60
CHATBOT_DB_PATH=data/chatbot.db
```

- `CHATBOT_API_KEY` 是唯一的模型/搜索 Key 来源，后端用 `SecretStr` 持有。
- 未配置 `CHATBOT_API_KEY` 时服务仍可启动，`/api/sessions` 等接口可用，模型相关接口返回 503。
- 前端只有公开的 `VITE_API_BASE`（默认 `/api`），不要在任何 `VITE_*` 变量或前端代码中放 Key；需要覆盖时复制 `frontend/.env.example` 为 `frontend/.env.local`。
- 离线测试不需要真实 Key。

## 启动（两个终端各一条命令）

先按上面的“安装”和“配置”完成准备。在仓库根目录执行：

**终端 1：启动后端**

```powershell
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

**终端 2：启动前端开发服务器**

```powershell
pnpm --dir frontend dev
```

访问 <http://localhost:5173>。Vite 会把 `/api/...` **保留前缀**代理到 `http://127.0.0.1:8000/api/...`；后端在 `/api` 提供 API，在未托管前端构建产物时也保留根路径兼容路由。

## 生产构建与单服务托管

```powershell
pnpm --dir frontend build
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

访问 <http://127.0.0.1:8000>。FastAPI 在 `/api` 优先匹配 API，并用 StaticFiles 与 SPA fallback 托管 `frontend/dist`；刷新 `/chat/xxx`、`/sessions` 等前端路由不会 404，未知 `/api/...` 仍返回 JSON 404，模型接口的 502/503 不会被页面回退吞掉。OpenAPI 文档在 <http://127.0.0.1:8000/docs>。

> 说明：若 `frontend/dist` 尚未构建，后端不会注册 SPA 回退，此时根路径 `/chat`、`/sessions` 等旧接口仍可用于接口调试；生产访问前请先执行前端构建并重启后端。

## 测试与验证

后端测试全部离线 mock，不需要真实 Key 或网络：

```powershell
cd backend
python -m pytest -q -W error
```

当前共 **57** 项测试通过，覆盖存储、接口、流式、Agent 工具循环/降级、Key 脱敏与生产托管。前端构建验证使用 `pnpm --dir frontend build`。

更完整的设计、接口、ER 图、Agent 时序与测试矩阵见 [软件设计说明书](docs/软件设计说明书.md)。
