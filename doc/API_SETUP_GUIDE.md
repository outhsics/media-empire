# Media Empire - API 配置完整指南

## 问题诊断

您遇到的错误：
```
Error code: 404 - models/gemini-1.5-flash is not found
```

**原因**：项目配置使用的是 **DeepSeek API**，但您的代码或环境中使用了 **Google Gemini API**。

---

## 解决方案

### 方案 1：使用 DeepSeek API（推荐）✅

DeepSeek 是最优选择，因为：
- ✅ 成本低（比 GPT-4 便宜 50%+）
- ✅ 中文支持最好
- ✅ 项目已完全集成
- ✅ 无需修改代码

#### 第一步：获取 DeepSeek API Key

1. **访问官网**：https://platform.deepseek.com

2. **注册账户**
   - 点击右上角 "Sign Up"
   - 用邮箱或手机注册
   - 验证邮箱

3. **充值余额**
   - 登录后进入 "Billing"
   - 选择充值金额（最少 $5）
   - 选择支付方式（支持支付宝、微信）
   - 完成充值

4. **创建 API Key**
   - 进入 "API Keys" 页面
   - 点击 "Create new secret key"
   - 复制生成的 Key（格式：`sk_xxxxxxxxxxxx`）
   - **重要**：保存好这个 Key，关闭后无法再看到

#### 第二步：配置项目

**方式 A：编辑 .env 文件（推荐）**

```bash
# 1. 进入项目目录
cd /path/to/media-empire

# 2. 复制环境变量模板
cp .env.example .env

# 3. 编辑 .env 文件
nano .env
# 或用您喜欢的编辑器打开

# 4. 添加以下内容
DEEPSEEK_API_KEY=sk_your_api_key_here
USE_PLACEHOLDER=false

# 5. 保存并退出
```

**方式 B：设置环境变量（临时）**

```bash
# 在启动后端前设置环境变量
export DEEPSEEK_API_KEY=sk_your_api_key_here

# 然后启动
./setup_m4.sh start
```

#### 第三步：验证配置

```bash
# 1. 启动后端
./setup_m4.sh start

# 2. 在另一个终端测试 API
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "AI Agent 2025 发展趋势",
    "modules": ["article"],
    "use_placeholder": false
  }'

# 应该返回类似：
# {"task_id": "task_xxxx", "status": "pending", ...}
```

---

### 方案 2：使用 Google Gemini API（可选）

如果您已经有 Gemini API Key，可以配置使用它。

#### 第一步：获取 Gemini API Key

1. **访问 Google AI Studio**：https://aistudio.google.com/app/apikey

2. **创建 API Key**
   - 点击 "Create API key"
   - 选择项目（或创建新项目）
   - 复制 API Key

#### 第二步：修改项目配置

需要修改后端代码以支持 Gemini API。

**编辑 `backend/modules/coordinator.py`**：

```python
# 在 initialize 方法中添加 Gemini 支持

async def initialize(self):
    """初始化 API 客户端"""
    if self._initialized:
        return
    
    # 优先使用 DeepSeek API
    deepseek_key = get_deepseek_api_key()
    if deepseek_key:
        self._client = AsyncOpenAI(
            api_key=deepseek_key,
            base_url=MODELS.deepseek_base_url
        )
        self._model = MODELS.deepseek_model
        logger.info("Coordinator", "使用 DeepSeek API")
    
    # 其次尝试 Gemini API
    elif os.environ.get("GOOGLE_API_KEY"):
        import google.generativeai as genai
        genai.configure(api_key=os.environ.get("GOOGLE_API_KEY"))
        self._client = genai.GenerativeModel('gemini-1.5-flash')
        self._model = "gemini-1.5-flash"
        logger.info("Coordinator", "使用 Google Gemini API")
    
    # 最后回退到 OpenAI
    else:
        openai_key = get_openai_api_key()
        if openai_key:
            self._client = AsyncOpenAI()
            self._model = "gpt-4-mini"
            logger.info("Coordinator", "使用 OpenAI API")
        else:
            raise ValueError("未配置任何 API Key")
    
    self._initialized = True
```

**编辑 `.env` 文件**：

```bash
GOOGLE_API_KEY=your_gemini_api_key_here
```

---

## API 成本对比

| API | 价格 | 中文支持 | 推荐度 |
|-----|------|---------|--------|
| **DeepSeek** | $0.27/100K tokens | ⭐⭐⭐⭐⭐ | ✅ 最优 |
| **Google Gemini** | 免费（有配额限制） | ⭐⭐⭐⭐ | ⚠️ 可用 |
| **OpenAI GPT-4** | $30/100K tokens | ⭐⭐⭐⭐ | ❌ 太贵 |
| **Claude 3** | $15/100K tokens | ⭐⭐⭐⭐ | ❌ 较贵 |

**结论**：DeepSeek 是最优选择。

---

## 常见问题排查

### Q1：API Key 无效怎么办？

```bash
# 检查 .env 文件是否正确
cat .env | grep DEEPSEEK_API_KEY

# 确保格式正确：
# DEEPSEEK_API_KEY=sk_xxxxxxxxxxxx
# （没有引号，没有空格）

# 重新启动后端
./setup_m4.sh start
```

### Q2：收到 401 Unauthorized 错误

```
原因：API Key 无效或已过期

解决：
1. 检查 API Key 是否正确复制
2. 检查 API Key 是否已过期
3. 重新生成新的 API Key
4. 确保账户有充足余额
```

### Q3：收到 429 Too Many Requests 错误

```
原因：请求过于频繁，触发限流

解决：
1. 等待几秒后重试
2. 检查是否有多个进程同时请求
3. 升级 API 配额
```

### Q4：收到 500 Internal Server Error 错误

```
原因：API 服务器错误

解决：
1. 检查网络连接
2. 等待几分钟后重试
3. 查看详细错误日志
4. 联系 API 服务商支持
```

---

## 测试 API 连接

### 方法 1：通过 API 端点测试

```bash
# 启动后端
cd /path/to/media-empire
./setup_m4.sh start

# 在另一个终端运行测试
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "测试话题",
    "modules": ["article"],
    "use_placeholder": false
  }'

# 成功响应示例：
# {
#   "task_id": "task_abc123",
#   "status": "pending",
#   "created_at": "2025-01-04T10:00:00Z"
# }
```

### 方法 2：通过前端界面测试

```bash
# 1. 启动后端
cd /path/to/media-empire
./setup_m4.sh start

# 2. 启动前端（另一个终端）
cd /path/to/media-empire-web
npm run dev

# 3. 打开浏览器访问 http://localhost:3000

# 4. 在任务表单中：
#    - 输入话题：测试话题
#    - 选择模块：深度文章
#    - 取消勾选"使用占位图"
#    - 点击"开始生成"

# 5. 如果成功，应该看到：
#    - 任务状态从 "pending" 变为 "running"
#    - 实时日志显示生成进度
#    - 最后显示 "success"
```

### 方法 3：查看详细日志

```bash
# 查看后端日志
tail -f /path/to/media-empire/logs/app.log

# 或在启动时看实时输出
./setup_m4.sh start 2>&1 | tee backend.log
```

---

## 最小化测试代码

如果您想快速测试 API 连接，可以使用这个 Python 脚本：

```python
# test_api.py
import asyncio
import os
from pathlib import Path

# 添加项目路径
import sys
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from modules.coordinator import coordinator

async def test():
    """测试 Coordinator API"""
    try:
        # 初始化
        await coordinator.initialize()
        
        # 测试生成计划
        result = await coordinator.generate_plan("AI Agent 2025 发展趋势")
        
        print("✅ API 连接成功！")
        print(f"生成的文章标题：{result.article.title}")
        print(f"生成的分镜数：{len(result.comic.panels)}")
        print(f"生成的视频片段数：{len(result.video.segments)}")
        
    except Exception as e:
        print(f"❌ API 连接失败：{e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # 确保 .env 已配置
    asyncio.run(test())
```

**运行测试**：

```bash
cd /path/to/media-empire
python test_api.py
```

---

## 生产环境配置建议

### 使用 Docker 部署

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

# 复制项目
COPY . .

# 安装依赖
RUN pip install -r requirements.txt

# 设置环境变量（从外部注入）
ENV DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}

# 启动服务
CMD ["python", "-m", "backend.api.main"]
```

**启动容器**：

```bash
docker build -t media-empire .

docker run -e DEEPSEEK_API_KEY=sk_xxxx \
  -p 8000:8000 \
  media-empire
```

### 使用 systemd 服务（Linux）

```ini
# /etc/systemd/system/media-empire.service
[Unit]
Description=Media Empire AIGC Factory
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/home/ubuntu/media-empire
Environment="DEEPSEEK_API_KEY=sk_xxxx"
ExecStart=/home/ubuntu/media-empire/.venv/bin/python -m backend.api.main
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**启动服务**：

```bash
sudo systemctl enable media-empire
sudo systemctl start media-empire
sudo systemctl status media-empire
```

---

## 总结

### 快速开始（3 步）

1. **获取 DeepSeek API Key**
   ```
   https://platform.deepseek.com → 注册 → 充值 → 创建 API Key
   ```

2. **配置项目**
   ```bash
   cd /path/to/media-empire
   cp .env.example .env
   # 编辑 .env，添加 DEEPSEEK_API_KEY
   ```

3. **启动服务**
   ```bash
   ./setup_m4.sh start
   ```

### 验证配置

```bash
# 测试 API
curl -X POST http://localhost:8000/api/tasks \
  -H "Content-Type: application/json" \
  -d '{"topic": "测试", "modules": ["article"], "use_placeholder": false}'
```

---

**需要帮助？** 查看详细日志或联系支持。
