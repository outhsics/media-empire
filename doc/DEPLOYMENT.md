# Media Empire - 本地部署指南

## 项目结构

完整的 Media Empire 项目由三个部分组成：

```
media-empire/                    # 后端项目 (Python FastAPI)
├── backend/                     # 核心代码
│   ├── core/                    # 基础设施 (日志、内存管理、任务管理)
│   ├── modules/                 # AIGC 生成模块
│   └── api/                     # FastAPI 应用
├── setup_m4.sh                  # 一键启动脚本
├── requirements.txt             # Python 依赖
├── README.md                    # 后端文档
└── .env.example                 # 环境变量模板

media-empire-web/               # 前端项目 (React + Next.js)
├── client/                      # React 源代码
│   ├── src/
│   │   ├── pages/              # 页面组件
│   │   ├── components/         # UI 组件
│   │   ├── hooks/              # 自定义 Hooks
│   │   └── index.css           # 全局样式
│   └── public/                 # 静态资源
├── package.json                # Node.js 依赖
└── README.md                    # 前端文档
```

## 模型下载说明

### 是否需要下载模型？

**简短答案**：不需要立即下载，但如果要生成真实内容需要。

| 场景 | 是否需要模型 | 说明 |
|------|------------|------|
| **演示模式** | ❌ 否 | 使用模拟数据展示 UI，无需任何模型 |
| **生成文章** | ❌ 否 | 调用 DeepSeek API，无需本地模型 |
| **生成漫画** | ✅ 是 | 需要 Flux.1 (4GB, 4-bit 量化) |
| **生成视频** | ✅ 是 | 需要 LivePortrait + Fish Speech |

### 模型列表

如果要启用完整功能，需要以下模型：

| 模型 | 大小 | 来源 | 用途 |
|------|------|------|------|
| Flux.1-dev (4-bit) | ~4GB | HuggingFace | 漫画分镜生成 |
| LivePortrait | ~500MB | GitHub | 口型驱动动画 |
| Fish Speech | ~1GB | GitHub | 中文 TTS 配音 |

**总计**：约 5.5GB (4-bit 量化后)

### 模型下载步骤

如果您的 M4 Mac 有足够空间，可以在启动后端后自动下载：

```bash
# 1. 启动后端（会自动下载缺失的模型）
cd media-empire
./setup_m4.sh start

# 2. 首次运行会自动下载模型到 ~/.cache/huggingface/
# 预计耗时：10-30 分钟（取决于网络速度）

# 3. 下载完成后，后续启动会直接加载缓存
```

**或者手动下载**（如果自动下载失败）：

```bash
# 安装 huggingface-hub
pip install huggingface-hub

# 下载 Flux.1 (4-bit 量化版)
huggingface-cli download \
  "black-forest-labs/FLUX.1-dev" \
  --local-dir ./models/flux1-dev

# 下载 LivePortrait
git clone https://github.com/KwaiVGI/LivePortrait.git ./models/liveportrait

# 下载 Fish Speech
git clone https://github.com/fishaudio/fish-speech.git ./models/fish-speech
```

## 本地运行步骤

### 前置要求

- **操作系统**：macOS 14+ (Sonoma) 或 Ubuntu 22.04+
- **Python**：3.10+
- **Node.js**：18+
- **内存**：16GB+ (推荐 M4 Mac)
- **磁盘**：50GB+ (用于模型和输出)
- **网络**：稳定的互联网连接

### 第一步：环境准备

```bash
# 1. 克隆或下载项目
# 假设您已下载了三个文件夹到本地
cd /path/to/media-empire

# 2. 检查系统要求
./setup_m4.sh check

# 3. 安装依赖（自动创建虚拟环境）
./setup_m4.sh setup
```

### 第二步：配置 API Key

```bash
# 1. 复制环境变量模板
cp .env.example .env

# 2. 编辑 .env 文件，填入必要的 API Key
# 使用您喜欢的编辑器打开 .env
nano .env

# 必填项：
# DEEPSEEK_API_KEY=sk_xxxxxxxxxxxx  # 从 https://platform.deepseek.com 获取

# 可选项：
# OPENAI_API_KEY=sk_xxxxxxxxxxxx    # 备用 API
# USE_PLACEHOLDER=true               # 演示模式（无需 GPU）
```

**获取 DeepSeek API Key**：
1. 访问 https://platform.deepseek.com
2. 注册账户并充值
3. 创建 API Key
4. 复制到 `.env` 文件

### 第三步：启动后端服务

```bash
# 启动 FastAPI 后端
./setup_m4.sh start

# 输出示例：
# [INFO] API 服务就绪，监听端口 8000
# 
# 访问 API 文档：http://localhost:8000/api/docs
```

**后端启动时间**：
- 首次启动：3-5 分钟（下载模型）
- 后续启动：10-30 秒

### 第四步：启动前端服务（另一个终端）

```bash
# 进入前端目录
cd media-empire-web

# 安装依赖（仅首次需要）
npm install
# 或使用 pnpm（更快）
pnpm install

# 启动开发服务器
npm run dev
# 或
pnpm dev

# 输出示例：
# ➜  Local:   http://localhost:3000/
# ➜  Network: http://192.168.x.x:3000/
```

**前端启动时间**：5-10 秒

### 第五步：访问应用

打开浏览器访问：

```
http://localhost:3000
```

您应该看到：
- ✅ 深色赛博朋克界面
- ✅ 任务提交表单
- ✅ 实时日志流
- ✅ 内存监控面板
- ✅ 历史内容画廊（演示数据）

## 运行模式

### 模式 1：演示模式（推荐首先尝试）

**特点**：无需 GPU，无需下载模型，即可体验完整 UI

```bash
# 1. 启动后端（演示模式）
cd media-empire
USE_PLACEHOLDER=true ./setup_m4.sh start

# 2. 启动前端（另一个终端）
cd media-empire-web
npm run dev

# 3. 访问 http://localhost:3000
# 4. 点击"开始生成"，会看到模拟任务流程
```

**演示模式的特点**：
- 任务提交立即返回模拟数据
- 日志显示模拟的生成过程
- 内存监控显示模拟数据
- 无需真实的 GPU 或 API 调用

### 模式 2：完整模式（需要 GPU + API Key）

```bash
# 1. 配置 .env
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY
nano .env

# 2. 设置为完整模式
USE_PLACEHOLDER=false
PREFER_4BIT=true

# 3. 启动后端
./setup_m4.sh start
# 首次启动会下载模型（10-30 分钟）

# 4. 启动前端
cd media-empire-web
npm run dev

# 5. 现在可以提交真实任务，生成真实内容
```

## 故障排除

### 问题 1：后端无法启动

```bash
# 检查 Python 版本
python3 --version  # 需要 3.10+

# 检查虚拟环境
source .venv/bin/activate
pip list | grep fastapi

# 查看详细错误
./setup_m4.sh start 2>&1 | tee backend.log
```

### 问题 2：前端无法连接后端

```bash
# 检查后端是否运行
curl http://localhost:8000/api/health
# 应该返回 {"status": "healthy"}

# 检查 WebSocket 连接
# 打开浏览器控制台 (F12)，查看 Network -> WS
# 应该看到 ws://localhost:8000/ws 连接成功
```

### 问题 3：模型下载失败

```bash
# 手动指定 HuggingFace 镜像
export HF_ENDPOINT=https://huggingface.co
export HF_HOME=/path/to/models

# 重新启动
./setup_m4.sh start
```

### 问题 4：内存不足

```bash
# 启用 4-bit 量化
USE_PLACEHOLDER=true  # 演示模式
PREFER_4BIT=true      # 4-bit 量化
MAX_MEMORY_GB=12      # 限制最大内存

# 重新启动
./setup_m4.sh start
```

## 目录结构详解

启动后，会生成以下目录：

```
media-empire/
├── .venv/                  # Python 虚拟环境
├── outputs/                # 生成的内容
│   └── 2025-01-04/
│       └── AI_Agent_趋势/
│           ├── article/    # 文章输出
│           ├── comic/      # 漫画输出
│           └── video/      # 视频输出
├── logs/                   # 运行日志
├── models/                 # 本地模型缓存
└── ~/.cache/huggingface/   # HuggingFace 模型缓存

media-empire-web/
├── node_modules/           # Node.js 依赖
├── dist/                   # 构建输出（生产环境）
└── .next/                  # Next.js 缓存
```

## 性能优化建议

### M4 Mac 特定优化

```bash
# 启用 MPS (Metal Performance Shaders)
export PYTORCH_ENABLE_MPS_FALLBACK=1

# 启用 4-bit 量化
export PREFER_4BIT=true

# 限制 FFmpeg 线程数
export FFMPEG_THREAD_QUEUE_SIZE=512
```

### 内存监控

```bash
# 实时监控内存使用
watch -n 1 'ps aux | grep python'

# 或使用 Activity Monitor (macOS)
# 或使用 top (Linux)
```

## 常见问题 (FAQ)

**Q: 可以在 Windows 上运行吗？**
A: 理论上可以，但 VideoToolbox 硬件加速仅限 macOS。Windows 用户需要使用软件编码，速度会慢 5-10 倍。

**Q: 可以在云服务器上运行吗？**
A: 可以，但需要 GPU 支持（NVIDIA CUDA 或 AMD ROCm）。M4 Mac 优化的代码需要调整。

**Q: 如何部署到生产环境？**
A: 见 `README.md` 的"部署"章节。推荐使用 Docker + Kubernetes。

**Q: 如何扩展功能？**
A: 见 `README.md` 的"开发指南"章节。

## 获取帮助

- 📖 **文档**：查看 `README.md` 和 `backend/README.md`
- 🐛 **Bug 报告**：提交 GitHub Issue
- 💬 **讨论**：加入社区 Discord

---

**祝您使用愉快！** 🚀
