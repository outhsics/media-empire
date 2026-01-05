"""
Media Empire - 系统配置中心
针对 M4 Mac 16GB 统一内存优化
"""

import os
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional
import json

# ============================================================
# 路径配置
# ============================================================
PROJECT_ROOT = Path(__file__).parent.parent.parent

# ============================================================
# 提前加载 .env 文件（确保在 ModelConfig 初始化之前）
# ============================================================
def _load_env_early():
    """提前加载环境变量"""
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    # 使用 setdefault 避免覆盖已有环境变量
                    os.environ.setdefault(key.strip(), value.strip())

_load_env_early()
BACKEND_ROOT = PROJECT_ROOT / "backend"
OUTPUTS_ROOT = PROJECT_ROOT / "outputs"
WEB_ROOT = PROJECT_ROOT / "web"
ASSETS_LINK = WEB_ROOT / "public" / "assets"

# 模型缓存目录
MODELS_CACHE = Path.home() / ".cache" / "media-empire"
MODELS_CACHE.mkdir(parents=True, exist_ok=True)

# ============================================================
# 硬件约束配置 - M4 Mac 16GB 性能防火墙
# ============================================================
@dataclass
class HardwareConfig:
    """M4 Mac 硬件限制配置"""
    # 内存限制
    max_memory_gb: float = 14.0  # 预留2GB给系统
    memory_warning_threshold: float = 0.8  # 80%警告阈值
    memory_critical_threshold: float = 0.9  # 90%临界阈值
    
    # 模型加载策略
    prefer_4bit_quantization: bool = True  # 优先4-bit量化
    max_concurrent_models: int = 1  # 严禁多模型同时驻留
    
    # FFmpeg 硬件加速
    ffmpeg_video_codec: str = "h264_videotoolbox"  # Apple Silicon 硬编码
    ffmpeg_audio_codec: str = "aac_at"  # AudioToolbox 音频编码
    
    # MPS 设备配置
    device: str = "mps"  # Metal Performance Shaders
    fallback_device: str = "cpu"


@dataclass
class ModelConfig:
    """模型配置"""
    # Flux.1 图像生成
    flux_model_id: str = "black-forest-labs/FLUX.1-schnell"
    flux_4bit_id: str = "sayakpaul/flux.1-schnell-fp8-e4m3fn"
    flux_steps: int = 4
    flux_guidance_scale: float = 0.0
    
    # Fish Speech TTS
    fish_speech_model: str = "fishaudio/fish-speech-1.5"
    fish_speech_sample_rate: int = 44100
    
    # LivePortrait
    liveportrait_model: str = "KwaiVGI/LivePortrait"
    
    # DeepSeek API
    # DeepSeek API
    deepseek_model: str = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
    deepseek_base_url: str = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")

    # Gemini API
    gemini_model: str = os.environ.get("GEMINI_MODEL", "gemini-1.5-flash")
    gemini_base_url: str = os.environ.get("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")


@dataclass  
class GenerationConfig:
    """生成参数配置"""
    # 文章生成
    article_max_tokens: int = 4000
    article_temperature: float = 0.7
    
    # 漫画分镜
    comic_panels: int = 4
    comic_panel_width: int = 768
    comic_panel_height: int = 768
    comic_gap: int = 20
    comic_padding: int = 40
    
    # 气泡样式
    bubble_font_size: int = 28
    bubble_padding: int = 20
    bubble_radius: int = 15
    bubble_shadow_offset: int = 4
    bubble_shadow_blur: int = 8
    
    # 视频参数
    video_width: int = 1080
    video_height: int = 1920  # 9:16 竖屏
    video_fps: int = 30
    video_bitrate: str = "8M"


@dataclass
class APIConfig:
    """API 配置"""
    host: str = "0.0.0.0"
    port: int = 8000
    websocket_heartbeat: int = 30
    max_concurrent_tasks: int = 2
    task_timeout: int = 600  # 10分钟超时

@dataclass
class StorageConfig:
    """存储配置 (Hugging Face)"""
    hf_token: str = os.environ.get("HF_TOKEN", "")
    hf_repo_id: str = os.environ.get("HF_REPO_ID", "media-empire-assets")  # 例如: username/dataset-name
    
    @property
    def is_configured(self) -> bool:
        """检查配置是否完整"""
        return bool(self.hf_token)


# ============================================================
# 全局配置实例
# ============================================================
HARDWARE = HardwareConfig()
MODELS = ModelConfig()
GENERATION = GenerationConfig()
API = APIConfig()
STORAGE = StorageConfig()


# ============================================================
# 输出目录管理
# ============================================================
def get_output_dir(topic_slug: str, module: str) -> Path:
    """
    获取输出目录路径
    格式: /outputs/{date}/{topic_slug}/{module}/
    """
    date_str = datetime.now().strftime("%Y-%m-%d")
    output_dir = OUTPUTS_ROOT / date_str / topic_slug / module
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def create_manifest(output_dir: Path, metadata: dict) -> Path:
    """创建资产清单文件"""
    manifest_path = output_dir / "manifest.json"
    manifest_data = {
        "created_at": datetime.now().isoformat(),
        "output_dir": str(output_dir),
        **metadata
    }
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, ensure_ascii=False, indent=2)
    return manifest_path


def slugify(text: str) -> str:
    """将文本转换为URL友好的slug"""
    import re
    # 移除特殊字符，保留中文、字母、数字
    text = re.sub(r'[^\w\u4e00-\u9fff\s-]', '', text)
    # 空格转下划线
    text = re.sub(r'[\s]+', '_', text)
    # 限制长度
    return text[:50].strip('_')


# ============================================================
# 环境变量加载
# ============================================================
def load_env():
    """加载环境变量"""
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        with open(env_file) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ.setdefault(key.strip(), value.strip())


def get_deepseek_api_key() -> Optional[str]:
    """获取 DeepSeek API Key"""
    return os.environ.get("DEEPSEEK_API_KEY")


def get_openai_api_key() -> Optional[str]:
    """获取 OpenAI API Key (用于备用)"""
    return os.environ.get("OPENAI_API_KEY")


def get_gemini_api_key() -> Optional[str]:
    """获取 Gemini API Key"""
    return os.environ.get("GEMINI_API_KEY")


def get_dashscope_api_key() -> Optional[str]:
    """获取 Aliyun DashScope API Key"""
    return os.environ.get("DASHSCOPE_API_KEY")
