# AGV 物流管理系统

基于前后端分离架构的 AGV（自动导引小车）物流管理系统，支持订单管理、实时监控、AGV 调度优化和 AI 智能助手功能。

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
- 轨迹可视化
- 多 AGV 协同调度优化（IGA/PSO 算法）

### AI 智能助手
- 自然语言交互
- 语音下单、查询订单
- 支持 DeepSeek / Ollama 等大模型

## 技术栈

**后端**
- FastAPI + Uvicorn
- SQLAlchemy + SQLite
- Pydantic
- JWT (python-jose)
- WebSocket

**前端**
- HTML5 + CSS3 + 原生 JavaScript
- Canvas 实时绘图
- WebSocket 客户端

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

### 3. 安装依赖

```bash
cd code
pip install -r requirements.txt
```

### 4. 初始化数据库

```bash
python init_db.py
```

### 5. 启动服务

```bash
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

### 6. 访问系统

浏览器打开 http://localhost:8000

### 默认账户

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 管理员 | 123@qq.com | 123456 |
| 普通用户 | 1234@qq.com | 123456 |

## 项目结构

```
our_web/
├── code/
│   ├── app.py                 # FastAPI 主入口
│   ├── api.py                 # REST API 路由
│   ├── agv.py                 # AGV 专用 API
│   ├── auth.py                # 认证模块
│   ├── database.py            # 数据库配置
│   ├── models.py              # ORM 模型
│   ├── schemas.py             # Pydantic 模型
│   ├── ai_agent.py            # AI 智能助手
│   ├── multi_agv_scheduler.py # 多 AGV 调度算法
│   ├── prediction.py          # 订单预测
│   ├── init_db.py             # 数据库初始化
│   ├── dashboard.html         # 主控制台
│   ├── login.html             # 登录页
│   ├── register.html          # 注册页
│   ├── index.html             # 首页
│   └── style.css              # 样式文件
├── 多agv调度方案/              # 调度算法研究文档
├── start_app.bat              # Windows 快速启动脚本
└── requirements.txt           # Python 依赖
```

## AI 助手配置

如需启用 AI 助手功能，编辑 `code/.env` 文件：

```env
# 方案1: DeepSeek API (推荐)
AI_API_KEY=your-deepseek-api-key
AI_BASE_URL=https://api.deepseek.com
AI_MODEL=deepseek-chat

# 方案2: Ollama 本地模型
# AI_API_KEY=ollama
# AI_BASE_URL=http://localhost:11434/v1
# AI_MODEL=qwen3:8b
```

## API 文档

启动服务后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 开发说明

- 数据库文件: `agv.db`（SQLite，自动生成）
- 静态文件: `code/` 目录直接映射到根路径
- CORS 已配置，允许跨域访问

## 许可证

MIT License
