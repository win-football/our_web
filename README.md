# AGV 机械臂集成管理系统

基于前后端分离架构的 AGV（自动导引小车）+ 并联机械臂集成管理系统，支持订单管理、实时监控、多 AGV 协同调度优化（IGA/PSO 算法）、机械臂 3D 可视化与关节控制。

## 功能特性

### 用户系统
- 用户注册与登录（JWT 认证）
- 个人信息管理
- 管理员/普通用户权限分级

### 订单管理
- 创建、查看、取消订单
- 订单状态自动推进
- 订单进度实时追踪

### AGV 小车管理
- 实时位置监控（WebSocket）
- 轨迹可视化（红色位置点 / 蓝色历史轨迹 / 绿色规划路径）
- AGV 遥测数据接收（位置、速度、电量、状态）

### 多 AGV 协同调度优化
- **三种调度算法**：贪心基线 / IGA 改进遗传算法 / PSO 粒子群优化
- **两种调度模式**：
  - `一单到底`：订单级别分配，一个 AGV 负责一整个订单的全流程
  - `FJSP 柔性穿插`：任务级别分配，AGV 可在工序间隙穿插其他订单任务（MS+OS 双层编码 + POX 交叉）
- **甘特图可视化**：AGV 分组堆叠条形图，含返回充电区段（半透明黄色）
- **收敛曲线**：Y 轴为完工时间(s)，第 0 代 = 贪心基线
- **结果选择器**：支持自动(最优)/贪心基线/IGA/PSO 手动切换
- **AGV 数量**：最多支持 50 台，充电区矩形网格布局（≤40 台: 4×10，≤50 台: 5×10）
- **字典序适应度**：优先优化完工时间，其次考虑总延迟

### 机械臂 3D 可视化
- URDF 模型加载与渲染（Three.js + GLTFLoader）
- STL → GLB 格式自动转换管道
- 关节实时控制滑块（独立关节独立控制）
- **Mimic 关节级联同步**：主动关节拖动后，所有从动 mimic 关节自动跟随
- **四元数叠加旋转**：保留 URDF 中装配倾角（rpy），在初始姿态上叠加关节旋转，不会散架
- 坐标系自动适配：CAD 软件（Z-up）→ Three.js（Y-up），绕 X 轴旋转 -90° 自动扶正

### 机械臂逆运动学（IK）解算
- **解析法余弦定理解算**：输入世界坐标 (X, Y, Z) → 输出底座/大臂/小臂三关节角度
- **坐标系自动标定**（📐 标定零位）：一键采集机械臂零位末端坐标，自动计算 IK 偏置
- **手爪间距补偿**（GRIP_OFFSET = 4.5 cm）：IK 目标自动回缩，使手爪闭合处对齐目标
- **方向自动校正**：自动检测关节旋转方向，大臂/小臂角度取反以对齐 3D 模型
- **目标标记（黄球）**：IK 面板输入的期望位置在 3D 场景中实时显示
- **末端标记（红球）**：机械臂末端 link + 4.5 cm 手爪偏移位置实时跟随
- **红黄偏差实时显示**：末端 link 坐标、手爪位置、红黄球重合距离三项数据
- **随机测试**（🎲 随机移动）：在合法工作空间内随机生成目标点自动解算，快速验证精度
- **预设位置**：初始位 / 低位抓取 / 远距伸展 / 中间位 四个快捷位置

### 机械臂复位与姿态保存
- **复位所有关节**（↺）：回到用户自定义的复位姿态
- **全部归零**（⟲）：所有关节归零（CAD 导出位）
- **💾 保存当前为复位位**：将当前关节角度存入 localStorage，复位时恢复
- 复位数据跨会话持久化（浏览器 localStorage）

### AI 助手（豆包）

AI 助手「豆包」是一个全功能调度助手，支持自然语言交互、语音输入输出、调度优化等能力。

#### 环境配置

AI 助手依赖外部 API 服务，需在 `code/` 目录下创建 `.env` 文件（与 `app.py` 同目录），配置以下环境变量：

```bash
# ==================== AI 对话配置 ====================
# 支持任何 OpenAI 兼容的 API（DeepSeek / 小米MiMo / 本地Ollama 等）
AI_API_KEY=your-api-key
AI_BASE_URL=https://api.xiaomimimo.com/v1
AI_MODEL=mimo-v2.5-pro

# ==================== 语音合成（TTS）配置 ====================
# 方案1：豆包（字节跳动）TTS — 需要火山引擎账号
VOLC_TTS_API_KEY=your-volc-key
VOLC_TTS_RESOURCE_ID=seed-tts-2.0
VOLC_TTS_SPEAKER=S_2rZPo1Y42

# 方案2：小米 MiMo TTS — 需要小米开放平台账号
MIMO_TTS_API_KEY=your-mimo-key
MIMO_TTS_VOICE=冰糖
MIMO_TTS_STYLE=用简洁专业的语气朗读

# ==================== 语音识别（ASR）配置 ====================
# 默认复用 MIMO_TTS_API_KEY，也可单独配置
MIMO_ASR_API_KEY=your-mimo-key

# ==================== RDK 小车控制配置 ====================
RDK_BASE_URL=http://192.168.137.106:8080
RDK_TIMEOUT=10
```

> **提示**：TTS 和 ASR 为可选功能。不配置时 AI 助手的文字交互功能不受影响。

#### 功能列表

**自然语言交互**
- 15 个 Function Calling 工具，覆盖订单管理与调度优化全流程
- 订单管理：查询成品/原材料/加工区/存放区、创建/查看/取消/删除订单
- 调度优化：运行三种算法（贪心/IGA/PSO）、两种模式（一单到底/FJSP穿插）、三种规模（小/中/大）
- 结果分析：算法对比、改善率、收敛特征、负优化判定、甘特图概要、AGV 任务详情
- 流式输出：逐 token 实时显示，Markdown 实时渲染

**语音输出（TTS）**
- 两种语音引擎可切换：豆包（字节跳动） / MiMo（小米）
- 自动朗读：开启后 AI 回复自动语音播报
- 手动朗读：每条 AI 消息旁有喇叭按钮，点击可朗读
- MiMo 预设音色：冰糖、茉莉、Mia、Chloe（女声）/ 苏打、白桦、Milo、Dean（男声）
- MiMo 风格控制：支持音频标签（如 `(唐三)`、`(高冷)`）、自然语言描述、导演模式
- **自定义音色复刻**：上传一段音频，AI 用该音色朗读（基于 MiMo 声音克隆技术）

**语音输入（ASR）**
- 点击麦克风按钮开始录音，再次点击结束
- 16kHz 单声道 PCM 采集，最长 30 秒
- 录音完成后自动识别并填入输入框
- 基于小米 MiMo ASR 模型，支持中英文

**聊天窗口**
- Markdown 渲染：表格、加粗、标题、列表、代码块，赛博朋克风格
- 窗口可缩放：左上角拖拽手柄调整大小 + 全屏切换按钮（⤢）
- 窗口尺寸持久化到 localStorage，刷新不丢失
- 聊天头像：每条 AI 回复前显示迷你头像

**萌宠形象动画**
- 赛博朋克风格的 SVG 精灵形象，纯 CSS3 动画，60fps 流畅运行
- 状态动画：待机（浮动+眨眼）/ 悬停（弹跳旋转）/ 思考中（摇摆+黄闪）/ 回答中（嘴巴开合+青色脉冲）
- 右上角状态指示灯：绿色=在线 / 黄色=思考 / 青色=回答

### 机械臂 URDF 模型说明（hybird_robot2）

模型为 4 自由度并联机械臂构型，仅 4 个独立主动关节，其余为 mimic 从动关节：

| 主动关节 | 从动 mimic 关节 | 关系 |
|---------|----------------|------|
| `p1l1joint` | p1l2joint, p1l3joint, p2l2joint, p2l3joint, p3l1joint, p3l2joint | 并联臂链 |
| `p2l1joint` | p2l2joint, p2l3joint, p3l1joint, p3l2joint | 并联臂链 |
| `p4l1joint` | p4l2joint, p5l1joint | 夹爪链 |
| `p5l1joint` | p5l2joint, p5l3joint | 夹爪链 |

## 技术栈

**后端**
- FastAPI + Uvicorn
- SQLAlchemy + SQLite
- Pydantic
- JWT (python-jose)
- WebSocket
- robot_api.py（URDF 解析 / GLB 网格服务 / 关节状态管理）

**前端**
- HTML5 + CSS3 + 原生 JavaScript
- Three.js r160（3D 渲染）
- GLTFLoader（模型加载）
- OrbitControls（视角控制）
- WebSocket 客户端

**算法**
- multi_agv_scheduler.py（多 AGV 调度核心：贪心 / IGA / PSO）
- algo_check.py（算法验证 + 展示一体化脚本）

**Node.js 依赖**（用于文档生成）
- sharp（SVG → PNG 转换）
- docx（Word 文档生成）

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/win-football/our_web.git
cd our_web
```

### 2. 创建虚拟环境

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate
```

### 3. 安装 Python 依赖

```bash
pip install -r code/requirements.txt
```

### 4. 初始化数据库

```bash
cd code
python init_db.py
```

### 5. 启动服务

```bash
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

### 6. 访问系统

- 主控制台：http://localhost:8000/dashboard.html
- 机械臂 3D 可视化：http://localhost:8000/robot_viewer.html
- API 文档：http://localhost:8000/docs

### 默认账户

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 管理员 | 123@qq.com | 123456 |
| 普通用户 | 1234@qq.com | 123456 |

## 项目结构

```
our_web/
├── code/                         # 所有源码
│   ├── app.py                    # FastAPI 主入口（CORS / WebSocket / 静态文件）
│   ├── api.py                    # REST API 路由（用户 / 订单 / AGV / 基础数据）
│   ├── ai_agent.py               # AI 助手核心逻辑（Function Calling / 流式输出）
│   ├── agv.py                    # AGV 专用 API 路由（订单状态变更）
│   ├── auth.py                   # JWT 认证模块
│   ├── database.py               # SQLAlchemy + SQLite 配置
│   ├── models.py                 # ORM 数据模型（5 张表）
│   ├── schemas.py                # Pydantic 请求/响应模型
│   ├── init_db.py                # 数据库初始化（建表 + 种子数据）
│   ├── seed_data.py               # 种子数据生成
│   ├── multi_agv_scheduler.py     # 多 AGV 调度核心（贪心/IGA/PSO + 两种调度模式）
│   ├── algo_check.py              # 算法验证 + 展示一体化脚本
│   ├── prediction.py             # 预测模块
│   ├── robot_api.py              # 机械臂专用 API（URDF 解析 / GLB 网格 / 关节状态）
│   ├── rdk_client.py             # RDK 机器人客户端
│   ├── rdk_dispatch.py           # RDK 任务调度
│   ├── rdk_control.html          # RDK 控制界面
│   ├── rdk_http_bridge/           # RDK HTTP 桥接（ROS 功能包）
│   ├── gen_flowcharts_v2.py      # 算法流程图生成脚本（IGA/PSO SVG → PNG）
│   ├── convert_stl_to_glb.py     # STL → GLB 格式转换脚本
│   ├── dashboard.html            # 主控制台（订单 + AGV 监控 + AI 萌宠 + 多AGV调度）
│   ├── robot_viewer.html         # 机械臂 3D 可视化（Three.js + IK 解算 + BLE）
│   ├── login.html                # 登录页
│   ├── register.html             # 注册页
│   ├── index.html                # 首页
│   ├── style.css                 # 全局样式（赛博朋克2077风格 + 精灵萌宠动画）
│   ├── iga_v2.svg                # IGA 算法流程图
│   ├── pso_v2.svg                # PSO 算法流程图
│   ├── map.png                   # AGV 地图底图
│   ├── robot_meshes/             # 原始 STL 网格文件
│   ├── robot_meshes_glb/         # 转换后的 GLB 格式文件
│   ├── requirements.txt          # Python 依赖
│   └── 项目文档.txt               # 项目说明文档
├── docs/                         # 文档目录
│   ├── 机械臂解算方法.md           # 机械臂 IK 解算完整技术文档
│   ├── CLAUDE.md                 # 开发者上下文文档
│   ├── 优化技术/                  # 优化技术课程文档
│   │   ├── 多agv调度问题.md        # 调度问题数学描述
│   │   ├── 相关代码文件指南.md      # 代码文件说明
│   │   ├── iga_flowchart.png      # IGA 流程图
│   │   ├── pso_flowchart.png      # PSO 流程图
│   │   └── 结课成果.docx           # 结课报告
│   ├── 建模理论与仿真技术/         # 建模仿真课程文档
│   │   ├── 期末报告初稿.docx       # 期末报告
│   │   ├── 参考文献/              # 参考文献 PDF
│   │   └── ...
│   ├── 多agv调度方案/             # 调度方案设计文档
│   └── 语音功能相关说明文档/       # 语音 API 说明
├── hybird_robot2 (2)/            # ROS 风格机械臂模型包（SolidWorks 导出）
│   ├── urdf/
│   │   └── hybird_robot2.urdf    # 机器人 URDF 描述文件
│   ├── config/                   # 关节名称配置
│   ├── launch/                   # ROS launch 启动文件
│   └── scripts/
│       └── parallelogram_solver.py  # 并联臂运动学求解器
├── map/                          # AGV 地图数据
│   ├── WHEELTEC.pgm             # 地图栅格
│   └── WHEELTEC.yaml             # 地图配置
├── AGENTS.md                     # AI 代理工作规则文档
├── package.json                  # Node.js 依赖配置（sharp + docx）
├── start_app.bat                 # Windows 快速启动脚本
└── .gitignore                    # Git 忽略规则
```

## 机械臂前端关节控制实现说明

`robot_viewer.html` 中涉及 URDF mimic 关节联动与 IK 解算的核心实现：

**递归级联 Mimic 更新**（`applyMimicRecursive`）：拖动主动关节后，自动递归更新所有从动关节的角度，覆盖多层 mimic 依赖链。

**四元数叠加旋转**（`applyJointRotation`）：
- 建链时：将 URDF 的 `rpy` 转为初始四元数 `initialQuat` 并备份到 `userData`
- 更新时：`finalQuat = initialQuat × jointRotation`，保留装配倾角的同时叠加关节旋转

**逆运动学解算**（`ikSolve` + `ikMoveTo`）：
- 纯余弦定理求解：已知大臂 14.8 cm、小臂 16.0 cm、底座高度 34.5 cm、臂向偏移 14.6 cm
- 输入目标 (X, Y, Z) → 输出底座角 / 大臂角 / 小臂角（弧度）
- 底座旋转角使用 `Math.atan2(X, Y)` 自动处理象限和 Y=0 情况
- 通过 `ZERO_CALIB` 零位标定点抵消 URDF 关节零位与 IK 参考位之间的偏置
- 大臂/小臂角度取反（`-`）以适配关节轴方向
- 目标坐标自动减去 `GRIP_OFFSET`（4.5 cm），使手爪闭合处（红球）对准目标

**零位标定**（`autoCalibZero`）：
- 关节归零后一键采集 3D 场景中末端 link 的世界坐标
- 自动计算 ikSolve 在该标定点对应的角度，作为 `ZERO_IK` 偏置
- 标定数据保存至 localStorage，刷新不丢

**关节到电机指令映射**（`jointToBleCommand`）：
- PAN（底座）：绝对角度模式，`scale=-58.57, offset=203.5`
- BIG（大臂）：相对增量模式，减速比 0.24，死区 0.3°
- SMALL（小臂）：相对增量模式，减速比 0.2，方向翻转 + 间隙补偿 25°
- GRIP（夹爪）：绝对角度模式，`scale=-120.2, offset=150`

## API 文档

启动服务后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 开发说明

- 数据库文件: `agv.db`（SQLite，自动生成，已 gitignore）
- 静态文件: `code/` 目录映射到根路径
- 机械臂网格：优先使用 `robot_meshes_glb/` 下的 GLB 文件
- CORS 已配置，允许跨域访问
- Node.js 依赖（sharp/docx）用于文档生成，非运行时必需

## 许可证

MIT License
