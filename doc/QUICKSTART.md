# Media Empire - 快速启动指南 (5分钟)

## 三个文件夹说明

| 文件夹 | 用途 | 技术栈 |
|--------|------|--------|
| `media-empire/` | 后端服务 | Python FastAPI |
| `media-empire-web/` | 前端界面 | React + Tailwind |
| (可选) 模型文件夹 | 本地模型 | PyTorch |

## 模型下载 - 简明版

### 演示模式（推荐先试这个）
✅ **无需下载任何模型**
- 使用模拟数据展示 UI
- 完全免费
- 立即可用

### 完整模式（可选）
⚠️ **需要下载模型**
- Flux.1 (4GB) - 漫画生成
- LivePortrait (500MB) - 视频驱动
- Fish Speech (1GB) - 语音合成
- **总计**：5.5GB

**何时下载**：启动后端时自动下载（首次 10-30 分钟）

## 最快启动方式 (3 个命令)

### 终端 1 - 启动后端

```bash
cd media-empire
./setup_m4.sh setup    # 首次运行一次
./setup_m4.sh start    # 启动服务
```

### 终端 2 - 启动前端

```bash
cd media-empire-web
npm install            # 首次运行一次
npm run dev            # 启动开发服务器
```

### 浏览器

```
访问 http://localhost:3000
```

## 配置 API Key（可选但推荐）

```bash
# 编辑后端配置
cd media-empire
cp .env.example .env
# 用编辑器打开 .env，添加：
# DEEPSEEK_API_KEY=sk_your_key_here
# USE_PLACEHOLDER=false
```

**获取 API Key**：https://platform.deepseek.com

## 验证安装

### 后端是否正常？
```bash
curl http://localhost:8000/api/health
# 应该返回 {"status": "healthy"}
```

### 前端是否正常？
```
打开浏览器访问 http://localhost:3000
应该看到深色界面和任务表单
```

### WebSocket 是否连接？
```
打开浏览器控制台 (F12 -> Network -> WS)
应该看到 ws://localhost:8000/ws 连接成功
```

## 常见问题速查

| 问题 | 解决方案 |
|------|---------|
| 后端启动失败 | 检查 Python 3.10+ 和 FFmpeg |
| 前端无法连接 | 确保后端运行在 8000 端口 |
| 模型下载慢 | 正常，首次 10-30 分钟 |
| 内存不足 | 使用 `USE_PLACEHOLDER=true` |
| 需要更多帮助 | 查看 `DEPLOYMENT.md` |

## 下一步

- 📖 详细部署指南：见 `DEPLOYMENT.md`
- 🔧 API 文档：访问 `http://localhost:8000/api/docs`
- 💻 源代码修改：编辑 `backend/` 和 `media-empire-web/client/src/`

---

**就这么简单！** 🎉
