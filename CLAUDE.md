# CLAUDE.md — AGV物流管理系统

## 项目概览

AGV（自动导引小车）物流管理系统的全栈 Web 应用，用于管理物流订单、监控 AGV 小车实时状态。前后端分离，后端提供 RESTful API + WebSocket，前端为原生 HTML/CSS/JS 的 SPA。

## 技术栈

| 层次 | 技术 | 版本 |
|------|------|------|
| Web 框架 | FastAPI | 0.135.1 |
| ASGI 服务器 | Uvicorn | 0.42.0 |
| ORM | SQLAlchemy | 2.0.48 |
| 数据库 | SQLite | — (文件: `d:/our_web/agv.db`) |
| 数据校验 | Pydantic | 2.12.5 |
| JWT 认证 | python-jose | 3.5.0 |
| 密码处理 | passlib + bcrypt | 1.7.4 / 5.0.0 |
| 前端 | HTML5 + CSS3 + 原生 JS | — |

## 启动方式

```bash
# 1. 激活虚拟环境
d:\our_web\venv\Scripts\activate

# 2. 启动（二选一）
cd D:\our_web\code
uvicorn app:app --reload --host 0.0.0.0 --port 8000

# 或
d:\our_web\venv\Scripts\python.exe code\app.py
```

浏览器访问 `http://localhost:8000`，默认首页为 `index.html`（StaticFiles 挂载 `code/` 目录且 `html=True`）。

## 项目结构

```
our_web/
├── code/                    # 所有源码
│   ├── app.py               # FastAPI 主入口：创建 app、CORS、WebSocket、挂载静态文件
│   ├── api.py               # 核心 REST API 路由（用户/物品/加工区/存放区/订单 CRUD）
│   ├── agv.py               # AGV 专用 API 路由（订单状态变更）
│   ├── auth.py              # 认证模块：JWT 签发/验证、密码处理、DB 会话、权限依赖
│   ├── database.py          # SQLAlchemy 引擎 & 会话工厂（SQLite）
│   ├── models.py            # ORM 模型定义（5 张表）
│   ├── schemas.py           # Pydantic 请求/响应模型
│   ├── init_db.py           # 初始化脚本：建表 + 插入种子数据 + 创建默认用户
│   ├── dashboard.html       # 主控制台（订单 CRUD + 个人信息 + AGV 实时监控画布）
│   ├── login.html           # 登录页
│   ├── register.html        # 注册页
│   ├── index.html           # 首页/着陆页
│   └── style.css            # 全局样式（响应式布局）
├── agv.db                   # SQLite 数据库文件
├── test_ws.py               # 独立的 WebSocket 模拟测试后端（端口 8001）
├── test_map.html            # 独立的 AGV 地图测试页面（连接 test_ws.py）
├── start_app.bat            # Windows 启动批处理
└── venv/                    # Python 虚拟环境
```

## 数据库模型 (5 张表)

### users
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| username | VARCHAR UNIQUE | 用户名 |
| email | VARCHAR UNIQUE | 邮箱 |
| password_hash | VARCHAR | 密码（**当前为明文存储**） |
| is_admin | BOOLEAN | 管理员标识，默认 false |
| created_at | DATETIME | 东八区时间 |

### items
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | — |
| name | VARCHAR UNIQUE | 物品名称 |
| description | VARCHAR | 描述 |

### processing_areas
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | — |
| name | VARCHAR UNIQUE | 加工区名称 |
| location | VARCHAR | 位置描述 |

### storage_areas
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | — |
| name | VARCHAR UNIQUE | 存放区名称 |
| location | VARCHAR | 位置描述 |
| capacity | INTEGER | 容量 |

### orders
| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | — |
| user_id | FK → users.id | 创建者 |
| item_id | FK → items.id | 操作物品 |
| processing_area_id | FK → processing_areas.id | 加工区 |
| storage_area_id | FK → storage_areas.id | 存放区 |
| status | VARCHAR | pending / processing / completed / cancelled |
| created_at | DATETIME | 东八区 |
| updated_at | DATETIME | 东八区，自动更新 |

ORM 关系：所有 FK 表均通过 `relationship` 反向关联到 Order，Order 通过 `back_populates` 关联到各父表。User 与 Order 一对多。

## API 路由清单

### 认证 (`/api/auth`)
- `POST /api/auth/register` → 注册（公开）
- `POST /api/auth/login` → 登录，返回 JWT token（公开）

### 用户 (`/api`)
- `GET /api/users/me` → 当前用户信息（需登录）
- `PUT /api/users/me` → 修改个人信息（需登录）
- `GET /api/users` → 用户列表（需管理员）

### 基础数据 (`/api`)
- `POST/GET /api/items` → 物品 CRUD（创建需管理员）
- `POST/GET /api/processing-areas` → 加工区 CRUD
- `POST/GET /api/storage-areas` → 存放区 CRUD

### 订单 (`/api`)
- `POST /api/orders` → 创建订单（需登录）
- `GET /api/orders` → 订单列表（普通用户只看自己的，管理员看全部）
- `GET /api/orders/{id}` → 订单详情（权限校验）
- `PUT /api/orders/{id}/status?status=xxx` → 修改状态（需管理员）
- `DELETE /api/orders/{id}` → 删除（需管理员）

### AGV 专用 (`/api/agv`)
- `GET /api/agv/orders` → 获取所有 pending 订单
- `PUT /api/agv/orders/{id}/process` → 标记为 processing
- `PUT /api/agv/orders/{id}/complete` → 标记为 completed
- `PUT /api/agv/orders/{id}/cancel` → 标记为 cancelled

### AGV 遥测 & 实时
- `POST /api/agv/telemetry` → STM32/ROS 小车上报数据 `{x, y, speed, battery, state, path}`
- `WS /ws/agv_status` → WebSocket，每 0.5s 推送 `current_agv_state` JSON

## 认证机制

- JWT 签名算法 HS256，密钥硬编码在 `auth.py`
- Token 有效期 30 分钟
- 前端 token 存储在 `localStorage`，请求时通过 `Authorization: Bearer <token>` 传递
- 权限分级：`get_current_active_user`（登录即可）vs `get_admin_user`（需 is_admin=True）
- **安全警告**：`auth.py` 中 `verify_password` 和 `get_password_hash` 为明文直传，未真正使用 bcrypt 哈希

## WebSocket 实时监控协议

app.py 维护全局 `current_agv_state` 字典，结构：
```json
{
  "x": 150, "y": 150,
  "speed": 0,
  "battery": 100.0,
  "state": "待机停车",
  "path": []
}
```
- 小车通过 `POST /api/agv/telemetry` 更新此状态
- 前端 dashboard.html 通过 WebSocket 接收推送，在 Canvas 上绘制：
  - **红色圆点**：AGV 当前位置
  - **蓝色连线**：历史轨迹（最近 50 个点）
  - **绿色虚线**：规划路径（`path` 字段）

## 前端架构

- 纯原生 JS，无框架
- SPA 式页面切换：dashboard.html 内通过 `switchPage()` 切换 4 个子页面
- 所有 API 请求 hardcode `http://localhost:8000`，使用 Fetch API
- 响应式 CSS（768px 断点）
- 订单状态中文映射：pending→待处理, processing→处理中, completed→已完成, cancelled→已取消

## 默认账户

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 管理员 | 123@qq.com | 123456 |
| 普通用户 | 1234@qq.com | 123456 |

种子数据：5 种物品(A-E)、2 个加工区、3 个存放区（由 `init_db.py` 初始化）。

## 已知问题 & 注意事项

1. **密码明文存储**：`auth.py` 的 `get_password_hash` 直接返回原文，`verify_password` 用 `==` 比较。`init_db.py` 写入了 bcrypt hash，但实际验证不走 bcrypt。如需修复，需统一启用 passlib 的 bcrypt。
2. SECRET_KEY 硬编码在源码中，生产环境应改用环境变量。
3. SQLite 数据库路径写死为绝对路径 `d:/our_web/agv.db`，不可移植。
4. `test_ws.py` 是独立的模拟后端（端口 8001），与主 app.py 无关，仅用于 `test_map.html` 测试。
5. dashboard.html 中轨迹绘制代码有重复（蓝色连接线画了两次），是历史遗留。
