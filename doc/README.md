# Media Empire - AIGC 内容工厂

> 全自动化 1-to-3 内容生产流水线，针对 Apple Silicon M4 Mac (16GB) 深度优化

## 项目概述

Media Empire 是一个全自动化的 AIGC 内容生产系统。输入一个热点话题，系统将自动生成三种形态的内容：深度技术文章、4 格漫画长图、以及 9:16 短视频。整个系统针对 M4 Mac 16GB 统一内存进行了深度优化，实现了内存独占模式、4-bit 量化优先加载、以及 VideoToolbox 硬件加速。

## 核心特性

### 三大内容模块

| 模块 | 输出格式 | 技术栈 | 说明 |
|------|----------|--------|------|
| 深度文章 | Markdown | DeepSeek-V3 | SEO 优化、结构化排版、自动生成元数据 |
| 漫画长图 | PNG | Flux.1 + Pillow | 4 格分镜、自动拼接、中文气泡合成 |
| 动态视频 | MP4 (9:16) | Fish Speech + LivePortrait | TTS 配音、口型驱动、硬件加速编码 |

### M4 Mac 性能防火墙

系统在底层代码中强制执行以下稳定性逻辑，确保在 16GB 内存限制下稳定运行：

**内存独占模式**：`ModelManager` 单例确保同一时刻只有一个大模型驻留内存。切换模块时自动执行 `del model` → `gc.collect()` → `torch.mps.empty_cache()` 三步清理。

**4-bit 优先加载**：默认使用 4-bit 量化模型（通过 bitsandbytes），将 Flux.1 等大模型的内存占用从 12GB+ 压缩至 4GB 左右。

**硬件加速驱动**：视频压制强制使用 Apple Silicon 的 `h264_videotoolbox` 编码器，相比软件编码速度提升 5-10 倍。

## 系统架构

```
media-empire/
├── backend/
│   ├── core/                 # 核心基础设施
│   │   ├── config.py         # 全局配置与硬件约束
│   │   ├── logger.py         # 日志系统 (支持 WebSocket 推送)
│   │   ├── memory_manager.py # 内存管理器单例
│   │   └── task_manager.py   # 任务状态管理
│   ├── modules/              # AIGC 生成模块
│   │   ├── coordinator.py    # DeepSeek 任务编排
│   │   ├── article_generator.py
│   │   ├── comic_generator.py
│   │   └── video_generator.py
│   └── api/
│       └── main.py           # FastAPI 应用
├── outputs/                  # 输出目录 (按日期/话题组织)
│   └── {date}/{topic_slug}/{module}/
├── setup_m4.sh              # 一键启动脚本
├── requirements.txt
└── .env.example
```

## 快速开始

### 系统要求

- macOS 14+ (Sonoma) 或 Ubuntu 22.04+
- Python 3.10+
- FFmpeg (带 VideoToolbox 支持)
- 16GB+ 内存 (推荐 M4 Mac)

### 安装步骤

```bash
# 1. 克隆项目
git clone https://github.com/your-repo/media-empire.git
cd media-empire

# 2. 运行一键安装脚本
./setup_m4.sh setup

# 3. 配置 API Key
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY

# 4. 启动服务
./setup_m4.sh start
```

### 访问服务

- **API 文档**: http://localhost:8000/api/docs
- **前端控制台**: http://localhost:3000 (如已部署)

## API 使用

### 创建任务

```bash
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "AI Agent 2025 发展趋势",
    "modules": ["article", "comic", "video"],
    "use_placeholder": true
  }'
```

### 查询任务状态

```bash
curl http://localhost:8000/api/tasks/{task_id}
```

### WebSocket 实时日志

```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  switch (data.type) {
    case 'log':
      console.log(`[${data.data.level}] ${data.data.message}`);
      break;
    case 'task_update':
      console.log(`任务 ${data.data.id}: ${data.data.status}`);
      break;
    case 'memory_update':
      console.log(`内存: ${data.data.percent}%`);
      break;
  }
};
```

## 输出结构

每次任务完成后，输出文件按以下结构组织：

```
outputs/
└── 2025-01-04/
    └── AI_Agent_趋势/
        ├── article/
        │   ├── article.md          # Markdown 文章
        │   └── manifest.json       # 元数据
        ├── comic/
        │   ├── panel_1.png         # 分镜 1
        │   ├── panel_2.png         # 分镜 2
        │   ├── panel_3.png         # 分镜 3
        │   ├── panel_4.png         # 分镜 4
        │   ├── comic_long.png      # 拼接长图
        │   └── manifest.json
        └── video/
            ├── audio.wav           # TTS 音频
            ├── video_raw.mp4       # 原始视频
            ├── video_final.mp4     # 最终输出
            └── manifest.json
```

## 配置说明

### 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | 必填 |
| `OPENAI_API_KEY` | OpenAI API 密钥 (备用) | 可选 |
| `PREFER_4BIT` | 优先使用 4-bit 量化 | `true` |
| `MAX_MEMORY_GB` | 最大内存使用 | `14` |
| `USE_PLACEHOLDER` | 使用占位图像 | `true` |

### 硬件优化选项

```python
# backend/core/config.py

class Hardware:
    # M4 Mac 16GB 优化配置
    max_memory_gb: float = 14.0
    memory_warning_threshold: float = 0.75
    memory_critical_threshold: float = 0.90
    prefer_4bit: bool = True
    mps_enabled: bool = True
```

## 模块详解

### Coordinator (任务编排)

Coordinator 模块调用 DeepSeek-V3 API，将用户输入的话题转化为结构化的任务包：

```python
{
  "topic": "AI Agent 2025 发展趋势",
  "article_plan": {
    "title": "...",
    "outline": [...],
    "keywords": [...]
  },
  "comic_plan": {
    "style": "赛博朋克",
    "panels": [
      {"scene": "...", "prompt": "...", "dialogue": "..."},
      ...
    ]
  },
  "video_plan": {
    "segments": [
      {"text": "...", "duration": 5.0},
      ...
    ]
  }
}
```

### Article Generator (文章生成)

生成 SEO 优化的 Markdown 文章，包含：

- 结构化标题层级 (H1-H4)
- 关键词自然分布
- 代码块语法高亮
- 自动生成 meta description

### Comic Generator (漫画生成)

基于 Flux.1 生成 4 格分镜，特性包括：

- 统一视觉风格 (通过 style prompt)
- 自动长图拼接
- 中文气泡合成 (带阴影效果)
- 支持占位图模式 (无 GPU 时)

### Video Generator (视频生成)

生成 9:16 竖版短视频：

- Fish Speech TTS 中文配音
- LivePortrait 口型驱动
- VideoToolbox 硬件加速编码
- 自动字幕合成

## 开发指南

### 运行测试

```bash
source .venv/bin/activate
pytest tests/ -v
```

### 代码格式化

```bash
black backend/
isort backend/
```

### 添加新模块

1. 在 `backend/modules/` 创建新模块文件
2. 实现 `async def generate(plan, task_id, **kwargs)` 接口
3. 在 `backend/modules/__init__.py` 导出
4. 在 `backend/api/main.py` 的 pipeline 中调用

## 故障排除

### 内存不足

如果遇到内存不足错误：

1. 确保 `USE_PLACEHOLDER=true` (禁用实际图像生成)
2. 检查是否有其他大型应用占用内存
3. 重启服务以清理内存泄漏

### VideoToolbox 不可用

在非 macOS 系统上，视频编码会自动回退到 `libx264`：

```bash
# 检查 FFmpeg 编码器
ffmpeg -encoders | grep videotoolbox
```

### WebSocket 连接失败

确保后端服务正在运行，并检查防火墙设置：

```bash
# 检查端口
lsof -i :8000
```

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！

---

**Media Empire** - 让内容创作自动化 🚀
