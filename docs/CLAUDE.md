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
│   ├── ai_agent.py          # AI 助手核心逻辑（Function Calling 工具定义/执行、流式输出）
│   ├── agv.py               # AGV 专用 API 路由（订单状态变更）
│   ├── auth.py              # 认证模块：JWT 签发/验证、密码处理、DB 会话、权限依赖
│   ├── database.py          # SQLAlchemy 引擎 & 会话工厂（SQLite）
│   ├── models.py            # ORM 模型定义（5 张表）
│   ├── schemas.py           # Pydantic 请求/响应模型
│   ├── init_db.py           # 初始化脚本：建表 + 插入种子数据 + 创建默认用户
│   ├── dashboard.html       # 主控制台（订单 CRUD + 个人信息 + AGV 实时监控画布 + AI 精灵萌宠助手）
│   ├── login.html           # 登录页
│   ├── register.html        # 注册页
│   ├── index.html           # 首页/着陆页
│   ├── robot_viewer.html    # 机械臂 3D 可视化（Three.js + URDF + IK 解算 + BLE 蓝牙控制）
│   ├── convert_stl_to_glb.py # STL→GLB 格式转换脚本
│   └── style.css            # 全局样式（赛博朋克2077风格 + 精灵萌宠动画 + 响应式布局）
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

## 机械臂 IK 解算（robot_viewer.html）

### 架构概览

`robot_viewer.html` 集成了完整的逆运动学（IK）解算系统，分为以下模块：

| 模块 | 核心函数 | 功能 |
|------|---------|------|
| 解析 IK | `ikSolve` / `ikMoveTo` | 余弦定理求解三关节角度 |
| 零位标定 | `computeZeroIK` / `autoCalibZero` | 推算出 URDF 零位对应的 IK 偏置角 |
| 关节控制 | `setJointValue` / `updateJoint` | 更新 3D 模型 + 同步后端 API + BLE |
| 姿态管理 | `resetAllJoints` / `saveHomePosition` / `goHome` | 归零 / 保存复位位 / 恢复复位位 |
| 可视化标记 | `targetMarker`(黄球) / `eeMarker`(红球) | 目标点 + 末端执行器 3D 可视化 |
| 模型渲染 | `buildRobotHierarchy` / `applyJointRotation` / `applyMimicRecursive` | URDF → Three.js 层级 + Mimic 级联 |

### IK 解算核心逻辑

**参数**：底座高度 34.5 cm，大臂 14.8 cm，小臂 16.0 cm，臂向偏移 14.6 cm

**公式**：余弦定理在肩关节-肘关节-末端构成的三角形中求解
- `baseAngle = atan(X / Y)` — 底座水平旋转角
- `horizProj = √(X²+Y²) - IK_ARM_COMPENSATION` — 目标水平距离
- `heightDiff = |IK_BASE_HEIGHT - Z|` — 目标垂直距离
- `bigAngle = acos((大臂² + 斜边² - 小臂²) / (2×大臂×斜边)) + 斜边倾角`
- `smallAngle = acos((大臂² + 小臂² - 斜边²) / (2×大臂×小臂)) + bigAngle - π/2`

**校准补偿**：
```javascript
calibBig = -(result.bigArmTotal - ZERO_IK.big);   // 取反 + 减零位偏置
calibSmall = -(result.smallArmTotal - ZERO_IK.small);
adjX = X - (X/radius) * GRIP_OFFSET;  // 目标回缩 5cm（手爪间距补偿）
```

**坐标系**：IK 在 "前后(Y)-高度(Z)-左右(X)" 空间内计算；Three.js 世界轴为 X(红/左右)、Y(绿/高度)、Z(蓝/前后)。目标球映射：`(sx=Y/100, sy=Z/100, sz=X/100)`。

### IK 面板 UI 控件

| 控件 | ID | 功能 |
|------|-----|------|
| X/Y/Z 输入框 | `ik-x/y/z` | 目标坐标（cm），步长 0.5 |
| 移动到目标 | `btn-ik-go` | 执行 IK 解算并移动机械臂 |
| 回到初始位 | `btn-ik-home` | 重置输入框 + 移动到 (0,35,39.5) |
| 随机移动 | `btn-ik-random` | 随机生成 (X:-40~40, Y:25~45, Z:25~45) 并解算 |
| 标定零位 | `btn-calib-zero` | 关节归零后采集末端坐标，更新 ZERO_CALIB |
| 预设按钮 | `.btn-preset` | 初始位 / 低抓取 / 远伸位 / 中位 |

### 关键常量

| 常量 | 值 | 说明 |
|------|-----|------|
| `IK_BASE_HEIGHT` | 34.5 | 底座高度（cm） |
| `IK_BIG_ARM_LEN` | 14.8 | 大臂长度（cm） |
| `IK_SMALL_ARM_LEN` | 16.0 | 小臂长度（cm） |
| `IK_ARM_COMPENSATION` | 14.6 | 底座中心到肩关节水平偏移（cm） |
| `GRIP_OFFSET` | 5.0 | 末端 link 到手爪闭合处距离（cm） |
| `ZERO_CALIB_X/Y/Z` | 从 localStorage 读取 | 零位标定点坐标 |

## AI 精灵萌宠助手（dashboard.html）

### 架构概览

dashboard.html 右下角的 AI 助手入口从简单圆形气泡升级为赛博朋克风格精灵萌宠「奇奇」，融合科技感与可爱元素。组件采用纯 SVG + CSS3 动画实现，零额外前端依赖。

### 萌宠视觉构成

| 部件 | SVG 元素 | 视觉效果 |
|------|---------|---------|
| 身体 | `<ellipse>` + 径向渐变 | 暗色渐变体 + 霓虹青描边 + 虚线装饰环 |
| 眼睛 | `<ellipse>` + 高光点 | 大尺寸霓虹径向渐变眼 + 白色高光 |
| 天线 | `<line>` + `<circle>` | 单根天线 + 发光球（SVG filter glow） |
| 嘴巴 | `<path>` | 霓虹弧线，通过 scaleY 变化形态 |
| 腮红 | `<ellipse>` | 品红色半透明椭圆 |
| 粒子 | `<circle>` × 3 | 青/品红/黄三色浮动粒子 |
| 光环 | `<div>` CSS | 底部椭圆投影，呼吸脉冲 |
| 状态灯 | `<div>` CSS | 右上角小圆点，颜色随状态变化 |

### 状态管理

通过 `setPetState(state)` 函数管理五种状态，切换时更新 CSS 类名和状态灯样式：

| 状态 | CSS 类 | 身体动画 | 眼睛 | 天线 | 嘴巴 | 状态灯 |
|------|--------|---------|------|------|------|--------|
| idle | （默认） | `pet-idle-bob` 3s 浮动 | `pet-blink` 4s 眨眼 | `pet-antenna-pulse` 2s 脉冲 | 微笑弧线 | 绿色呼吸 |
| hover | （:hover） | `pet-hover-bounce` 0.6s 弹跳 | `pet-hover-blink` 2s 快眨 | 增强发光 | scaleY(1.5) 上扬 | 绿色呼吸 |
| thinking | `.state-thinking` | `pet-think-sway` 1.5s 摇摆 | `pet-think-look` 眼球移动 | `pet-think-antenna` 0.5s 黄闪 | scaleY(0.3) 扁平 | 黄色急闪 |
| responding | `.state-responding` | `pet-talk-bounce` 0.4s 微弹 | 正常 | `pet-talk-antenna` 0.6s 青脉冲 | `pet-talk-mouth` 0.3s 开合 | 青色闪烁 |
| clicked | `.state-clicked` | `pet-click-jump` 0.5s 跳跃旋转 | — | — | — | — |

### 状态流转

```
用户点击萌宠 → clicked（0.5s）→ 打开聊天窗口
用户发送消息 → thinking（等待 API 响应）→ responding（流式接收中）→ idle（完成）
请求失败 → thinking → idle
关闭聊天窗口 → idle
```

### 关键函数

| 函数 | 位置 | 功能 |
|------|------|------|
| `setPetState(state)` | dashboard.html `<script>` | 切换萌宠状态：更新 CSS 类、状态灯样式、tooltip 文字 |
| `appendAiMessage(content, isUser)` | dashboard.html `<script>` | 添加聊天消息，bot 消息前插入迷你奇奇 SVG 头像 |
| `sendAiMessage()` | dashboard.html `<script>` | 发送 AI 消息，内部调用 `setPetState('thinking')` / `setPetState('responding')` / `setPetState('idle')` |

### CSS 动画兼容性

所有动画使用 `transform`（translateY / rotate / scale / scaleY）和 `opacity` 属性，避免使用 `d: path()` 和 `r:` 等非标准 CSS 属性动画（Firefox 不支持），确保跨浏览器兼容。仅使用 `transform` 和 `opacity` 触发 GPU 合成层，保证 60fps 性能。

### 聊天窗口增强

- **窗口标题**：`QI-QI // AI` + 迷你奇奇 SVG 头像
- **Bot 消息头像**：每条 AI 回复前显示 24px 迷你奇奇 SVG
- **欢迎语**：`你好！我是奇奇，AGV物流管理系统的AI助手。`

### 悬浮提示与状态灯

- **pet-tooltip**：鼠标悬停萌宠时显示状态文字，`// AI 助手在线` / `// 思考中...` / `// 回复中...`
- **pet-status-indicator**：右上角 14px 圆点，绿色（在线）/ 黄色（思考）/ 青色（回答），各有独立闪烁动画

## 已知问题 & 注意事项

1. **密码明文存储**：`auth.py` 的 `get_password_hash` 直接返回原文，`verify_password` 用 `==` 比较。`init_db.py` 写入了 bcrypt hash，但实际验证不走 bcrypt。如需修复，需统一启用 passlib 的 bcrypt。
2. SECRET_KEY 硬编码在源码中，生产环境应改用环境变量。
3. SQLite 数据库路径写死为绝对路径 `d:/our_web/agv.db`，不可移植。
4. `test_ws.py` 是独立的模拟后端（端口 8001），与主 app.py 无关，仅用于 `test_map.html` 测试。
5. dashboard.html 中轨迹绘制代码有重复（蓝色连接线画了两次），是历史遗留。
6. **坐标系转换**：机械设计软件（SolidWorks、UG 等）默认 Z 轴朝上，而 Three.js 默认 Y 轴朝上。`robot_viewer.html` 在模型加载完成后通过 `rootGroup.rotation.x = -Math.PI / 2`（绕 X 轴旋转 -90°）将模型"扶正"。IK 解算在"前后(Y)-高度(Z)-左右(X)"空间内以余弦定理求解，结果通过零位偏置（`ZERO_IK`）和符号取反（`-`）校准到 3D 模型关节空间。
