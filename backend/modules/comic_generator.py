"""
Media Empire - 漫画长图生成模块
基于 Flux.1 生成 4 格分镜，自动拼接长图并合成中文气泡

核心功能:
1. 调用 Flux.1 生成分镜图像
2. 自动拼接为长图
3. 合成带背景阴影的中文气泡
4. 支持多种视觉风格
"""

import asyncio
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass
from datetime import datetime
import json
import math

# 图像处理
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import io

import sys
sys.path.insert(0, str(__file__).rsplit('/', 2)[0])

from core import (
    logger,
    log_execution,
    retry_on_failure,
    get_output_dir,
    create_manifest,
    slugify,
    GENERATION,
    HARDWARE,
    MODELS,
    model_manager,
    ModelType,
    ensure_model_unloaded,
    check_memory_before_load,
    task_manager,
)
from modules.coordinator import (
    CoordinatorOutput,
    ComicPanel,
    ComicPlan,
)


# ============================================================
# 气泡样式配置
# ============================================================
@dataclass
class BubbleStyle:
    """气泡样式"""
    bg_color: Tuple[int, int, int, int] = (255, 255, 255, 240)
    text_color: Tuple[int, int, int] = (30, 30, 30)
    border_color: Tuple[int, int, int, int] = (100, 100, 100, 200)
    shadow_color: Tuple[int, int, int, int] = (0, 0, 0, 80)
    border_width: int = 2
    padding: int = GENERATION.bubble_padding
    radius: int = GENERATION.bubble_radius
    shadow_offset: int = GENERATION.bubble_shadow_offset
    shadow_blur: int = GENERATION.bubble_shadow_blur
    font_size: int = GENERATION.bubble_font_size
    max_width: int = 300


# ============================================================
# 图像生成器基类
# ============================================================
class ImageGeneratorBase:
    """图像生成器基类"""
    
    async def generate(self, prompt: str, **kwargs) -> Image.Image:
        """生成图像"""
        raise NotImplementedError


# ============================================================
# Flux.1 图像生成器
# ============================================================
class FluxImageGenerator(ImageGeneratorBase):
    """
    Flux.1 图像生成器
    支持 4-bit 量化以适配 16GB 内存
    """
    
    def __init__(self):
        self._pipe = None
        self._loaded = False
    
    async def load_model(self):
        """加载 Flux.1 模型"""
        if self._loaded:
            return
        
        # 检查内存
        if not check_memory_before_load(8.0):
            raise MemoryError("内存不足，无法加载 Flux.1 模型")
        
        # 确保没有其他模型
        ensure_model_unloaded()
        
        logger.info("FluxGenerator", "正在加载 Flux.1 模型...")
        
        try:
            import torch
            from diffusers import FluxPipeline
            
            device = model_manager.get_device()
            
            # 优先加载 4-bit 量化版本
            if HARDWARE.prefer_4bit_quantization:
                logger.info("FluxGenerator", "尝试加载 4-bit 量化模型...")
                try:
                    self._pipe = FluxPipeline.from_pretrained(
                        MODELS.flux_4bit_id,
                        torch_dtype=torch.float16,
                    )
                except Exception as e:
                    logger.warning("FluxGenerator", f"4-bit 模型加载失败: {e}")
                    self._pipe = None
            
            # 回退到标准模型
            if self._pipe is None:
                self._pipe = FluxPipeline.from_pretrained(
                    MODELS.flux_model_id,
                    torch_dtype=torch.float16,
                )
            
            # 移动到设备
            self._pipe = self._pipe.to(device)
            
            # 启用内存优化
            if hasattr(self._pipe, 'enable_attention_slicing'):
                self._pipe.enable_attention_slicing()
            
            # 注册到内存管理器
            model_manager.register_model(
                ModelType.FLUX,
                "flux.1-schnell",
                self._pipe,
                estimated_memory_gb=8.0
            )
            
            self._loaded = True
            logger.info("FluxGenerator", "Flux.1 模型加载完成")
            
        except ImportError as e:
            logger.error("FluxGenerator", f"依赖未安装: {e}")
            raise
        except Exception as e:
            logger.error("FluxGenerator", f"模型加载失败: {e}")
            raise
    
    def unload_model(self):
        """卸载模型"""
        if self._pipe:
            ensure_model_unloaded()
            self._pipe = None
            self._loaded = False
            logger.info("FluxGenerator", "Flux.1 模型已卸载")
    
    @retry_on_failure(max_retries=2, delay=1.0, module="FluxGenerator")
    async def generate(
        self,
        prompt: str,
        width: int = GENERATION.comic_panel_width,
        height: int = GENERATION.comic_panel_height,
        num_inference_steps: int = MODELS.flux_steps,
        guidance_scale: float = MODELS.flux_guidance_scale,
    ) -> Image.Image:
        """
        生成图像
        
        Args:
            prompt: 生成提示词（英文）
            width: 图像宽度
            height: 图像高度
            num_inference_steps: 推理步数
            guidance_scale: 引导强度
            
        Returns:
            PIL.Image: 生成的图像
        """
        await self.load_model()
        
        logger.debug("FluxGenerator", f"生成图像: {prompt[:50]}...")
        
        try:
            import torch
            
            with torch.no_grad():
                result = self._pipe(
                    prompt=prompt,
                    width=width,
                    height=height,
                    num_inference_steps=num_inference_steps,
                    guidance_scale=guidance_scale,
                )
            
            image = result.images[0]
            logger.debug("FluxGenerator", f"图像生成完成: {image.size}")
            
            return image
            
        except Exception as e:
            logger.error("FluxGenerator", f"图像生成失败: {e}")
            raise

# ============================================================
# SiliconFlow API 图像生成器
# ============================================================
class SiliconFlowGenerator(ImageGeneratorBase):
    """
    SiliconFlow Flux API 图像生成器
    无需本地 GPU，通过 API 生成高质量图片
    """
    
    def __init__(self):
        self._api_key = None
        self._base_url = "https://api.siliconflow.cn/v1"
        self._model = "black-forest-labs/FLUX.1-schnell" # 免费模型
    
    async def generate(
        self,
        prompt: str,
        width: int = GENERATION.comic_panel_width,
        height: int = GENERATION.comic_panel_height,
        **kwargs
    ) -> Image.Image:
        """调用 SiliconFlow API 生成图像"""
        import os
        import aiohttp
        
        self._api_key = os.environ.get("SILICONFLOW_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
        if not self._api_key:
            raise ValueError("未配置 SiliconFlow API Key")
            
        logger.info("SiliconFlowGenerator", f"调用 API 生成图像: {prompt[:30]}...")
        
        url = f"{self._base_url}/images/generations"
        
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self._model,
            "prompt": prompt,
            "image_size": f"{width}x{height}",
            "batch_size": 1,
            "num_inference_steps": 4, # Schnell 模型只需很少步数
            "seed": kwargs.get("seed", 42)
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(url, json=payload, headers=headers) as response:
                    if response.status != 200:
                        error_text = await response.text()
                        raise RuntimeError(f"API 请求失败: {response.status} - {error_text}")
                    
                    data = await response.json()
                    image_url = data["data"][0]["url"]
                    
                    # 下载图片
                    async with session.get(image_url) as img_res:
                        if img_res.status != 200:
                            raise RuntimeError("下载生成图片失败")
                        
                        image_data = await img_res.read()
                        image = Image.open(io.BytesIO(image_data))
                        
                        logger.info("SiliconFlowGenerator", "图像生成成功")
                        return image
                        
        except Exception as e:
            logger.error("SiliconFlowGenerator", f"生成失败: {e}")
            raise
# ============================================================
# 占位图生成器（用于测试/演示）
# ============================================================
class PlaceholderImageGenerator(ImageGeneratorBase):
    """占位图生成器 - 用于无 GPU 环境的测试"""
    
    async def generate(
        self,
        prompt: str,
        width: int = GENERATION.comic_panel_width,
        height: int = GENERATION.comic_panel_height,
        **kwargs
    ) -> Image.Image:
        """生成占位图"""
        logger.info("PlaceholderGenerator", f"生成占位图: {prompt[:30]}...")
        
        # 创建渐变背景
        image = Image.new('RGB', (width, height), (40, 40, 50))
        draw = ImageDraw.Draw(image)
        
        # 添加网格
        for i in range(0, width, 50):
            draw.line([(i, 0), (i, height)], fill=(60, 60, 70), width=1)
        for i in range(0, height, 50):
            draw.line([(0, i), (width, i)], fill=(60, 60, 70), width=1)
        
        # 添加提示词文本
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
        except:
            font = ImageFont.load_default()
        
        # 文本换行
        words = prompt.split()
        lines = []
        current_line = []
        for word in words:
            current_line.append(word)
            if len(' '.join(current_line)) > 40:
                lines.append(' '.join(current_line[:-1]))
                current_line = [word]
        if current_line:
            lines.append(' '.join(current_line))
        
        # 绘制文本
        y = height // 2 - len(lines) * 10
        for line in lines[:5]:  # 最多5行
            bbox = draw.textbbox((0, 0), line, font=font)
            text_width = bbox[2] - bbox[0]
            x = (width - text_width) // 2
            draw.text((x, y), line, fill=(150, 150, 160), font=font)
            y += 25
        
        # 添加边框
        draw.rectangle(
            [(10, 10), (width - 10, height - 10)],
            outline=(80, 80, 90),
            width=2
        )
        
        return image


# ============================================================
# 气泡合成器
# ============================================================
class BubbleSynthesizer:
    """
    气泡合成器
    在图像上绘制带阴影的中文对话气泡
    """
    
    def __init__(self, style: Optional[BubbleStyle] = None):
        self.style = style or BubbleStyle()
        self._font = None
        self._load_font()
    
    def _load_font(self):
        """加载中文字体"""
        font_paths = [
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/System/Library/Fonts/PingFang.ttc",  # macOS
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        
        for path in font_paths:
            try:
                self._font = ImageFont.truetype(path, self.style.font_size)
                logger.debug("BubbleSynthesizer", f"加载字体: {path}")
                return
            except:
                continue
        
        logger.warning("BubbleSynthesizer", "未找到中文字体，使用默认字体")
        self._font = ImageFont.load_default()
    
    def _wrap_text(self, text: str, max_width: int) -> List[str]:
        """文本换行"""
        lines = []
        current_line = ""
        
        for char in text:
            test_line = current_line + char
            # 估算文本宽度
            bbox = self._font.getbbox(test_line)
            width = bbox[2] - bbox[0]
            
            if width <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = char
        
        if current_line:
            lines.append(current_line)
        
        return lines
    
    def _create_bubble(
        self,
        text: str,
        position: str = "top"  # top, bottom, left, right
    ) -> Tuple[Image.Image, Tuple[int, int]]:
        """
        创建气泡图像
        
        Returns:
            tuple: (气泡图像, 尺寸)
        """
        # 文本换行
        lines = self._wrap_text(text, self.style.max_width - 2 * self.style.padding)
        
        # 计算尺寸
        line_height = self.style.font_size + 8
        text_height = len(lines) * line_height
        text_width = max(
            self._font.getbbox(line)[2] - self._font.getbbox(line)[0]
            for line in lines
        ) if lines else 0
        
        bubble_width = text_width + 2 * self.style.padding
        bubble_height = text_height + 2 * self.style.padding
        
        # 创建带阴影的气泡
        total_width = bubble_width + self.style.shadow_offset + self.style.shadow_blur
        total_height = bubble_height + self.style.shadow_offset + self.style.shadow_blur
        
        bubble_img = Image.new('RGBA', (total_width, total_height), (0, 0, 0, 0))
        
        # 绘制阴影
        shadow = Image.new('RGBA', (bubble_width, bubble_height), self.style.shadow_color)
        shadow = shadow.filter(ImageFilter.GaussianBlur(self.style.shadow_blur))
        bubble_img.paste(
            shadow,
            (self.style.shadow_offset, self.style.shadow_offset),
            shadow
        )
        
        # 绘制气泡主体
        draw = ImageDraw.Draw(bubble_img)
        
        # 圆角矩形
        x0, y0 = 0, 0
        x1, y1 = bubble_width, bubble_height
        r = self.style.radius
        
        # 填充背景
        draw.rounded_rectangle(
            [(x0, y0), (x1, y1)],
            radius=r,
            fill=self.style.bg_color,
            outline=self.style.border_color,
            width=self.style.border_width
        )
        
        # 绘制文本
        y = self.style.padding
        for line in lines:
            bbox = self._font.getbbox(line)
            line_width = bbox[2] - bbox[0]
            x = (bubble_width - line_width) // 2
            draw.text(
                (x, y),
                line,
                fill=self.style.text_color,
                font=self._font
            )
            y += line_height
        
        return bubble_img, (bubble_width, bubble_height)
    
    def add_bubble(
        self,
        image: Image.Image,
        text: str,
        position: str = "bottom",
        offset: Tuple[int, int] = (0, 0)
    ) -> Image.Image:
        """
        在图像上添加气泡
        
        Args:
            image: 原始图像
            text: 气泡文本
            position: 位置 (top, bottom, center)
            offset: 位置偏移
            
        Returns:
            添加气泡后的图像
        """
        if not text or not text.strip():
            return image
        
        # 创建气泡
        bubble, (bw, bh) = self._create_bubble(text)
        
        # 计算位置
        img_w, img_h = image.size
        
        if position == "top":
            x = (img_w - bw) // 2 + offset[0]
            y = 20 + offset[1]
        elif position == "bottom":
            x = (img_w - bw) // 2 + offset[0]
            y = img_h - bh - 30 + offset[1]
        elif position == "center":
            x = (img_w - bw) // 2 + offset[0]
            y = (img_h - bh) // 2 + offset[1]
        else:
            x = offset[0]
            y = offset[1]
        
        # 确保在图像范围内
        x = max(10, min(x, img_w - bw - 10))
        y = max(10, min(y, img_h - bh - 10))
        
        # 合成
        result = image.copy().convert('RGBA')
        result.paste(bubble, (x, y), bubble)
        
        return result.convert('RGB')


# ============================================================
# 漫画长图生成器
# ============================================================
class ComicGenerator:
    """
    漫画长图生成器
    
    流程:
    1. 生成 4 格分镜图像
    2. 添加对话气泡
    3. 拼接为长图
    """
    
    def __init__(self, use_placeholder: bool = False, generator_type: str = "siliconflow"):
        """
        Args:
            use_placeholder: 兼容旧参数，如果要用占位图传 True
            generator_type: 生成器类型 ("siliconflow", "flux_local", "placeholder")
        """
        self._use_placeholder = use_placeholder
        
        if use_placeholder:
            generator_type = "placeholder"
            
        logger.info("ComicGenerator", f"初始化漫画生成器: {generator_type}")
        
        if generator_type == "siliconflow":
            self._image_generator = SiliconFlowGenerator()
        elif generator_type == "flux_local":
            self._image_generator = FluxImageGenerator()
        else:
            self._image_generator = PlaceholderImageGenerator()
        
        self._bubble_synthesizer = BubbleSynthesizer()
    
    @log_execution("ComicGenerator")
    async def generate(
        self,
        plan: CoordinatorOutput,
        task_id: Optional[str] = None
    ) -> Tuple[Path, List[Path]]:
        """
        生成漫画长图
        
        Args:
            plan: Coordinator 输出的计划
            task_id: 任务ID
            
        Returns:
            tuple: (长图路径, 分镜图像路径列表)
        """
        comic_plan = plan.comic
        topic = plan.topic
        
        logger.info("ComicGenerator", f"开始生成漫画: {topic}")
        
        # 输出目录
        slug = slugify(topic)
        if task_id:
            slug = f"{slug}_{task_id}"
            
        output_dir = get_output_dir(slug, "comic")
        
        panel_images: List[Image.Image] = []
        panel_paths: List[Path] = []
        
        total_steps = len(comic_plan.panels) + 2  # 分镜 + 气泡 + 拼接
        
        # 1. 生成分镜图像
        for i, panel in enumerate(comic_plan.panels):
            if task_id:
                await task_manager.update_progress(
                    task_id, "comic", i + 1, total_steps,
                    f"正在生成第 {i + 1} 格分镜..."
                )
            
            # 构建完整提示词
            full_prompt = self._build_prompt(panel, comic_plan.style)
            
            # 生成图像
            image = await self._image_generator.generate(full_prompt)
            
            # 保存原始分镜
            panel_path = output_dir / f"panel_{i + 1}.png"
            image.save(panel_path, "PNG")
            panel_paths.append(panel_path)
            
            panel_images.append(image)
            
            logger.debug("ComicGenerator", f"分镜 {i + 1} 生成完成")
        
        # 2. 添加气泡
        if task_id:
            await task_manager.update_progress(
                task_id, "comic", len(comic_plan.panels) + 1, total_steps,
                "正在合成对话气泡..."
            )
        
        panels_with_bubbles = []
        for i, (image, panel) in enumerate(zip(panel_images, comic_plan.panels)):
            if panel.dialogue:
                # 根据情绪选择气泡位置
                position = self._get_bubble_position(panel.emotion, i)
                image_with_bubble = self._bubble_synthesizer.add_bubble(
                    image, panel.dialogue, position
                )
            else:
                image_with_bubble = image
            
            panels_with_bubbles.append(image_with_bubble)
            
            # 保存带气泡的分镜
            bubble_path = output_dir / f"panel_{i + 1}_bubble.png"
            image_with_bubble.save(bubble_path, "PNG")
        
        # 3. 拼接长图
        if task_id:
            await task_manager.update_progress(
                task_id, "comic", total_steps, total_steps,
                "正在拼接长图..."
            )
        
        long_image = self._stitch_panels(panels_with_bubbles)
        
        # 保存长图
        long_image_path = output_dir / "comic_long.png"
        long_image.save(long_image_path, "PNG", optimize=True)
        
        # 创建 manifest
        create_manifest(output_dir, {
            "module": "comic",
            "topic": topic,
            "style": comic_plan.style,
            "panel_count": len(comic_plan.panels),
            "files": {
                "long_image": str(long_image_path),
                "panels": [str(p) for p in panel_paths]
            }
        })
        
        logger.info("ComicGenerator", f"漫画生成完成: {long_image_path}")
        
        # 卸载模型释放内存
        if hasattr(self._image_generator, 'unload_model'):
            self._image_generator.unload_model()
        
        return long_image_path, panel_paths
    
    def _build_prompt(self, panel: ComicPanel, style: str) -> str:
        """构建商业级图像生成提示词"""
        # 1. 基础描述
        base_prompt = panel.prompt
        
        # 2. 视觉风格增强
        # 如果 plan 中没有指定详细风格，使用默认的高质量电影风格
        style_prompt = style if style else "cinematic movie scene, masterpiece"
        
        # 3. 商业级质量修饰词 (Magic Words for Flux)
        quality_boosters = [
            "award winning cinematography",
            "8k resolution",
            "highly detailed",
            "photorealistic",
            "dramatic lighting",
            "volumetric fog",
            "depth of field",
            "imax quality",
            "film grain"
        ]
        
        # 4. 情绪光影增强
        emotion_lighting = {
            "happy": "golden hour lighting, warm atmosphere, vibrant colors, soft shadows",
            "sad": "blue hour, rain, cold color palette, melancholic atmosphere, cinematic moody lighting",
            "angry": "high contrast, dramatic shadows, red and black tones, intense atmosphere",
            "surprised": "dynamic angle, dutch angle, shock zoom effect, expressive lighting",
            "excited": "bright studio lighting, high saturation, dynamic motion blur",
            "neutral": "studio soft lighting, neutral color grading, shallow depth of field",
            "fear": "low key lighting, chiaroscuro, mysterious atmosphere, dark shadows"
        }
        lighting = emotion_lighting.get(panel.emotion, "cinematic lighting")
        
        # 5. 镜头语言 (根据描述推断或随机增加变化)
        camera_angles = [
            "wide angle shot", 
            "close up shot", 
            "over the shoulder shot",
            "low angle shot"
        ]
        # 简单的随机镜头逻辑，实际可以用 LLM 规划
        import random
        camera = random.choice(camera_angles)
        
        # 组装最终 Prompt
        # 结构: [主语描述], [风格], [环境/光影], [镜头], [质量修饰]
        final_prompt = f"{base_prompt}, {style_prompt}, {lighting}, {camera}, {', '.join(quality_boosters)}"
        
        return final_prompt
    
    def _get_bubble_position(self, emotion: str, panel_index: int) -> str:
        """根据情绪和位置决定气泡位置"""
        # 交替位置以增加视觉变化
        positions = ["top", "bottom", "top", "bottom"]
        return positions[panel_index % len(positions)]
    
    def _stitch_panels(self, panels: List[Image.Image]) -> Image.Image:
        """
        拼接分镜为长图
        
        布局: 垂直排列，带间隔和边距
        """
        if not panels:
            raise ValueError("没有可拼接的分镜")
        
        panel_width = GENERATION.comic_panel_width
        panel_height = GENERATION.comic_panel_height
        gap = GENERATION.comic_gap
        padding = GENERATION.comic_padding
        
        # 计算长图尺寸
        total_width = panel_width + 2 * padding
        total_height = (
            len(panels) * panel_height + 
            (len(panels) - 1) * gap + 
            2 * padding
        )
        
        # 创建背景
        long_image = Image.new('RGB', (total_width, total_height), (20, 20, 25))
        
        # 粘贴分镜
        y = padding
        for panel in panels:
            # 调整尺寸
            panel_resized = panel.resize(
                (panel_width, panel_height),
                Image.Resampling.LANCZOS
            )
            
            # 添加边框阴影效果
            shadow = Image.new('RGBA', (panel_width + 10, panel_height + 10), (0, 0, 0, 100))
            shadow = shadow.filter(ImageFilter.GaussianBlur(5))
            long_image.paste(
                shadow.convert('RGB'),
                (padding - 5, y - 5),
            )
            
            # 粘贴分镜
            long_image.paste(panel_resized, (padding, y))
            
            y += panel_height + gap
        
        return long_image


# ============================================================
# 全局实例
# ============================================================
# ============================================================
# 全局实例
# ============================================================
comic_generator = ComicGenerator(use_placeholder=False, generator_type="siliconflow")


def get_comic_generator(use_placeholder: bool = None, generator_type: str = "siliconflow") -> ComicGenerator:
    """获取漫画生成器实例"""
    global comic_generator
    
    if use_placeholder is not None or generator_type:
        comic_generator = ComicGenerator(use_placeholder=use_placeholder or False, generator_type=generator_type)
    
    return comic_generator


# ============================================================
# 便捷函数
# ============================================================
async def generate_comic(
    plan: CoordinatorOutput,
    task_id: Optional[str] = None,
    use_placeholder: bool = False  # 修改默认值为 False
) -> Tuple[Path, List[Path]]:
    """生成漫画长图"""
    # 强制不使用占位符，除非显式指定
    generator = get_comic_generator(use_placeholder)
    return await generator.generate(plan, task_id)
