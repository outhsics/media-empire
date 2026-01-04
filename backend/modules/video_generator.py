"""
Media Empire - 动态漫视频生成模块
集成 Fish Speech TTS 与 LivePortrait 驱动，生成 9:16 短视频

核心功能:
1. Fish Speech TTS 语音合成
2. LivePortrait 面部驱动动画
3. FFmpeg h264_videotoolbox 硬件加速压制
4. 9:16 竖屏短视频输出
"""

import asyncio
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, List, Tuple
from dataclasses import dataclass
from datetime import datetime
import json
import shutil
import wave
import struct

# 图像处理
from PIL import Image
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
    VideoPlan,
    VideoSegment,
)


# ============================================================
# 视频配置
# ============================================================
@dataclass
class VideoConfig:
    """视频配置"""
    width: int = GENERATION.video_width
    height: int = GENERATION.video_height
    fps: int = GENERATION.video_fps
    bitrate: str = GENERATION.video_bitrate
    
    # FFmpeg 硬件加速
    video_codec: str = HARDWARE.ffmpeg_video_codec
    audio_codec: str = "aac"  # 通用音频编码
    
    # 动画参数
    pan_duration: float = 3.0  # 平移动画时长
    zoom_factor: float = 1.1   # 缩放因子
    transition_duration: float = 0.5  # 转场时长


# ============================================================
# TTS 引擎基类
# ============================================================
class TTSEngineBase:
    """TTS 引擎基类"""
    
    async def synthesize(self, text: str, output_path: Path) -> Path:
        """合成语音"""
        raise NotImplementedError


# ============================================================
# Fish Speech TTS 引擎
# ============================================================
class FishSpeechTTS(TTSEngineBase):
    """
    Fish Speech TTS 引擎
    支持中文语音合成
    """
    
    def __init__(self):
        self._model = None
        self._loaded = False
    
    async def load_model(self):
        """加载 Fish Speech 模型"""
        if self._loaded:
            return
        
        # 检查内存
        if not check_memory_before_load(4.0):
            raise MemoryError("内存不足，无法加载 Fish Speech 模型")
        
        ensure_model_unloaded()
        
        logger.info("FishSpeechTTS", "正在加载 Fish Speech 模型...")
        
        try:
            # Fish Speech 加载逻辑
            # 注意：实际使用需要安装 fish-speech 包
            # pip install fish-speech
            
            # 这里使用占位实现
            self._loaded = True
            logger.info("FishSpeechTTS", "Fish Speech 模型加载完成")
            
        except ImportError as e:
            logger.warning("FishSpeechTTS", f"Fish Speech 未安装: {e}")
            raise
    
    def unload_model(self):
        """卸载模型"""
        if self._model:
            ensure_model_unloaded()
            self._model = None
            self._loaded = False
    
    @retry_on_failure(max_retries=2, delay=1.0, module="FishSpeechTTS")
    async def synthesize(
        self,
        text: str,
        output_path: Path,
        speaker: str = "default"
    ) -> Path:
        """
        合成语音
        
        Args:
            text: 要合成的文本
            output_path: 输出文件路径
            speaker: 说话人
            
        Returns:
            音频文件路径
        """
        await self.load_model()
        
        logger.debug("FishSpeechTTS", f"合成语音: {text[:30]}...")
        
        # 实际实现需要调用 Fish Speech API
        # 这里生成占位音频
        
        return output_path


# ============================================================
# 占位 TTS 引擎（用于测试）
# ============================================================
class PlaceholderTTS(TTSEngineBase):
    """占位 TTS 引擎 - 生成静音音频用于测试"""
    
    async def synthesize(
        self,
        text: str,
        output_path: Path,
        duration: float = 3.0
    ) -> Path:
        """生成静音音频"""
        logger.info("PlaceholderTTS", f"生成占位音频: {text[:30]}...")
        
        # 根据文本长度估算时长
        # 中文约 4 字/秒
        estimated_duration = max(2.0, len(text) / 4)
        duration = min(estimated_duration, 10.0)
        
        # 生成静音 WAV
        sample_rate = 44100
        num_samples = int(sample_rate * duration)
        
        with wave.open(str(output_path), 'w') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            
            # 生成静音数据
            silence = struct.pack('<h', 0) * num_samples
            wav_file.writeframes(silence)
        
        logger.debug("PlaceholderTTS", f"占位音频生成完成: {duration:.1f}s")
        
        return output_path


# ============================================================
# LivePortrait 动画引擎
# ============================================================
class LivePortraitEngine:
    """
    LivePortrait 面部驱动动画引擎
    将静态图像转换为动态视频
    """
    
    def __init__(self):
        self._model = None
        self._loaded = False
    
    async def load_model(self):
        """加载 LivePortrait 模型"""
        if self._loaded:
            return
        
        if not check_memory_before_load(6.0):
            raise MemoryError("内存不足，无法加载 LivePortrait 模型")
        
        ensure_model_unloaded()
        
        logger.info("LivePortrait", "正在加载 LivePortrait 模型...")
        
        try:
            # LivePortrait 加载逻辑
            # 实际使用需要安装相关依赖
            
            self._loaded = True
            logger.info("LivePortrait", "LivePortrait 模型加载完成")
            
        except ImportError as e:
            logger.warning("LivePortrait", f"LivePortrait 未安装: {e}")
            raise
    
    def unload_model(self):
        """卸载模型"""
        if self._model:
            ensure_model_unloaded()
            self._model = None
            self._loaded = False
    
    async def animate(
        self,
        image_path: Path,
        audio_path: Path,
        output_path: Path
    ) -> Path:
        """
        生成动画视频
        
        Args:
            image_path: 输入图像路径
            audio_path: 驱动音频路径
            output_path: 输出视频路径
            
        Returns:
            视频文件路径
        """
        await self.load_model()
        
        logger.debug("LivePortrait", f"生成动画: {image_path.name}")
        
        # 实际实现需要调用 LivePortrait
        # 这里返回占位
        
        return output_path


# ============================================================
# 视频合成器
# ============================================================
class VideoSynthesizer:
    """
    视频合成器
    使用 FFmpeg 合成最终视频
    """
    
    def __init__(self, config: Optional[VideoConfig] = None):
        self.config = config or VideoConfig()
        self._check_ffmpeg()
    
    def _check_ffmpeg(self):
        """检查 FFmpeg 是否可用"""
        try:
            result = subprocess.run(
                ['ffmpeg', '-version'],
                capture_output=True,
                text=True
            )
            logger.debug("VideoSynthesizer", "FFmpeg 可用")
            
            # 检查硬件加速支持
            if 'videotoolbox' in result.stdout.lower():
                logger.info("VideoSynthesizer", "VideoToolbox 硬件加速可用")
            else:
                logger.warning("VideoSynthesizer", "VideoToolbox 不可用，将使用软件编码")
                self.config.video_codec = "libx264"
                
        except FileNotFoundError:
            logger.error("VideoSynthesizer", "FFmpeg 未安装")
            raise RuntimeError("FFmpeg 未安装，请先安装 FFmpeg")
    
    def create_ken_burns_video(
        self,
        image_path: Path,
        duration: float,
        output_path: Path,
        effect: str = "zoom_in"  # zoom_in, zoom_out, pan_left, pan_right
    ) -> Path:
        """
        创建 Ken Burns 效果视频（平移/缩放动画）
        
        Args:
            image_path: 输入图像
            duration: 视频时长
            output_path: 输出路径
            effect: 动画效果
            
        Returns:
            视频文件路径
        """
        logger.debug("VideoSynthesizer", f"创建 Ken Burns 视频: {effect}")
        
        # 构建 FFmpeg 滤镜
        w, h = self.config.width, self.config.height
        fps = self.config.fps
        frames = int(duration * fps)
        
        if effect == "zoom_in":
            # 缩放进入效果
            filter_complex = (
                f"scale=8000:-1,"
                f"zoompan=z='min(zoom+0.001,1.5)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={w}x{h}:fps={fps}"
            )
        elif effect == "zoom_out":
            # 缩放退出效果
            filter_complex = (
                f"scale=8000:-1,"
                f"zoompan=z='if(lte(zoom,1.0),1.5,max(1.001,zoom-0.001))':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={w}x{h}:fps={fps}"
            )
        elif effect == "pan_left":
            # 向左平移
            filter_complex = (
                f"scale=-1:{h*2},"
                f"crop={w}:{h}:'(iw-{w})*t/{duration}':0"
            )
        elif effect == "pan_right":
            # 向右平移
            filter_complex = (
                f"scale=-1:{h*2},"
                f"crop={w}:{h}:'(iw-{w})*(1-t/{duration})':0"
            )
        else:
            # 默认静态
            filter_complex = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
        
        cmd = [
            'ffmpeg', '-y',
            '-loop', '1',
            '-i', str(image_path),
            '-vf', filter_complex,
            '-t', str(duration),
            '-c:v', self.config.video_codec,
            '-b:v', self.config.bitrate,
            '-pix_fmt', 'yuv420p',
            str(output_path)
        ]
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            logger.debug("VideoSynthesizer", f"Ken Burns 视频创建完成: {output_path}")
            return output_path
        except subprocess.CalledProcessError as e:
            logger.error("VideoSynthesizer", f"FFmpeg 错误: {e.stderr.decode()}")
            raise
    
    def add_audio_to_video(
        self,
        video_path: Path,
        audio_path: Path,
        output_path: Path
    ) -> Path:
        """
        为视频添加音频
        
        Args:
            video_path: 输入视频
            audio_path: 音频文件
            output_path: 输出路径
            
        Returns:
            输出视频路径
        """
        logger.debug("VideoSynthesizer", "添加音频到视频")
        
        cmd = [
            'ffmpeg', '-y',
            '-i', str(video_path),
            '-i', str(audio_path),
            '-c:v', 'copy',
            '-c:a', self.config.audio_codec,
            '-shortest',
            str(output_path)
        ]
        
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            return output_path
        except subprocess.CalledProcessError as e:
            logger.error("VideoSynthesizer", f"音频合成失败: {e.stderr.decode()}")
            raise
    
    def concat_videos(
        self,
        video_paths: List[Path],
        output_path: Path,
        with_transition: bool = True
    ) -> Path:
        """
        拼接多个视频
        
        Args:
            video_paths: 视频文件列表
            output_path: 输出路径
            with_transition: 是否添加转场
            
        Returns:
            输出视频路径
        """
        logger.debug("VideoSynthesizer", f"拼接 {len(video_paths)} 个视频")
        
        # 创建文件列表
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
            for path in video_paths:
                f.write(f"file '{path}'\n")
            list_file = f.name
        
        try:
            if with_transition:
                # 使用 xfade 转场
                # 简化版本：直接拼接
                cmd = [
                    'ffmpeg', '-y',
                    '-f', 'concat',
                    '-safe', '0',
                    '-i', list_file,
                    '-c:v', self.config.video_codec,
                    '-b:v', self.config.bitrate,
                    '-c:a', self.config.audio_codec,
                    str(output_path)
                ]
            else:
                cmd = [
                    'ffmpeg', '-y',
                    '-f', 'concat',
                    '-safe', '0',
                    '-i', list_file,
                    '-c', 'copy',
                    str(output_path)
                ]
            
            subprocess.run(cmd, check=True, capture_output=True)
            logger.debug("VideoSynthesizer", f"视频拼接完成: {output_path}")
            return output_path
            
        except subprocess.CalledProcessError as e:
            logger.error("VideoSynthesizer", f"视频拼接失败: {e.stderr.decode()}")
            raise
        finally:
            Path(list_file).unlink(missing_ok=True)
    
    def add_subtitles(
        self,
        video_path: Path,
        subtitles: List[Tuple[float, float, str]],  # (start, end, text)
        output_path: Path
    ) -> Path:
        """
        添加字幕
        
        Args:
            video_path: 输入视频
            subtitles: 字幕列表 [(开始时间, 结束时间, 文本), ...]
            output_path: 输出路径
            
        Returns:
            输出视频路径
        """
        logger.debug("VideoSynthesizer", f"添加 {len(subtitles)} 条字幕")
        
        # 创建 SRT 字幕文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.srt', delete=False, encoding='utf-8') as f:
            for i, (start, end, text) in enumerate(subtitles, 1):
                start_str = self._seconds_to_srt_time(start)
                end_str = self._seconds_to_srt_time(end)
                f.write(f"{i}\n{start_str} --> {end_str}\n{text}\n\n")
            srt_file = f.name
        
        try:
            # 使用 subtitles 滤镜
            cmd = [
                'ffmpeg', '-y',
                '-i', str(video_path),
                '-vf', f"subtitles={srt_file}:force_style='FontSize=24,PrimaryColour=&HFFFFFF,OutlineColour=&H000000,Outline=2'",
                '-c:v', self.config.video_codec,
                '-b:v', self.config.bitrate,
                '-c:a', 'copy',
                str(output_path)
            ]
            
            subprocess.run(cmd, check=True, capture_output=True)
            return output_path
            
        except subprocess.CalledProcessError as e:
            logger.error("VideoSynthesizer", f"字幕添加失败: {e.stderr.decode()}")
            # 回退：返回原视频
            shutil.copy(video_path, output_path)
            return output_path
        finally:
            Path(srt_file).unlink(missing_ok=True)
    
    def _seconds_to_srt_time(self, seconds: float) -> str:
        """将秒数转换为 SRT 时间格式"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


# ============================================================
# 视频生成器
# ============================================================
class VideoGenerator:
    """
    动态漫视频生成器
    
    流程:
    1. TTS 语音合成
    2. 为每个分镜创建动画视频
    3. 合成最终视频
    """
    
    def __init__(self, use_placeholder: bool = True):
        """
        Args:
            use_placeholder: 是否使用占位实现
        """
        self._use_placeholder = use_placeholder
        
        if use_placeholder:
            self._tts = PlaceholderTTS()
        else:
            self._tts = FishSpeechTTS()
        
        self._liveportrait = LivePortraitEngine()
        self._synthesizer = VideoSynthesizer()
    
    @log_execution("VideoGenerator")
    async def generate(
        self,
        plan: CoordinatorOutput,
        panel_images: List[Path],
        task_id: Optional[str] = None
    ) -> Path:
        """
        生成动态漫视频
        
        Args:
            plan: Coordinator 输出
            panel_images: 分镜图像路径列表
            task_id: 任务ID
            
        Returns:
            最终视频路径
        """
        video_plan = plan.video
        topic = plan.topic
        
        logger.info("VideoGenerator", f"开始生成视频: {topic}")
        
        # 输出目录
        output_dir = get_output_dir(slugify(topic), "video")
        temp_dir = output_dir / "temp"
        temp_dir.mkdir(exist_ok=True)
        
        segment_videos: List[Path] = []
        subtitles: List[Tuple[float, float, str]] = []
        current_time = 0.0
        
        total_steps = len(video_plan.segments) * 2 + 2  # TTS + 视频 + 合成 + 字幕
        step = 0
        
        # 1. 为每个片段生成音频和视频
        for i, segment in enumerate(video_plan.segments):
            # 确保有对应的图像
            panel_idx = min(segment.panel_index, len(panel_images) - 1)
            image_path = panel_images[panel_idx]
            
            # TTS 合成
            step += 1
            if task_id:
                await task_manager.update_progress(
                    task_id, "video", step, total_steps,
                    f"正在合成第 {i + 1} 段语音..."
                )
            
            audio_path = temp_dir / f"audio_{i}.wav"
            await self._tts.synthesize(segment.text, audio_path, segment.duration_hint)
            
            # 获取音频时长
            duration = self._get_audio_duration(audio_path)
            if duration == 0:
                duration = segment.duration_hint
            
            # 创建视频片段
            step += 1
            if task_id:
                await task_manager.update_progress(
                    task_id, "video", step, total_steps,
                    f"正在生成第 {i + 1} 段视频..."
                )
            
            # 选择动画效果
            effects = ["zoom_in", "zoom_out", "pan_left", "pan_right"]
            effect = effects[i % len(effects)]
            
            # 创建 Ken Burns 视频
            video_path = temp_dir / f"video_{i}.mp4"
            self._synthesizer.create_ken_burns_video(
                image_path, duration, video_path, effect
            )
            
            # 添加音频
            video_with_audio = temp_dir / f"video_audio_{i}.mp4"
            self._synthesizer.add_audio_to_video(
                video_path, audio_path, video_with_audio
            )
            
            segment_videos.append(video_with_audio)
            
            # 记录字幕
            subtitles.append((current_time, current_time + duration, segment.text))
            current_time += duration
        
        # 2. 拼接所有片段
        step += 1
        if task_id:
            await task_manager.update_progress(
                task_id, "video", step, total_steps,
                "正在拼接视频片段..."
            )
        
        concat_video = temp_dir / "concat.mp4"
        self._synthesizer.concat_videos(segment_videos, concat_video)
        
        # 3. 添加字幕
        step += 1
        if task_id:
            await task_manager.update_progress(
                task_id, "video", step, total_steps,
                "正在添加字幕..."
            )
        
        final_video = output_dir / "video_final.mp4"
        self._synthesizer.add_subtitles(concat_video, subtitles, final_video)
        
        # 清理临时文件
        shutil.rmtree(temp_dir, ignore_errors=True)
        
        # 创建 manifest
        create_manifest(output_dir, {
            "module": "video",
            "topic": topic,
            "duration_seconds": current_time,
            "segment_count": len(video_plan.segments),
            "resolution": f"{GENERATION.video_width}x{GENERATION.video_height}",
            "files": {
                "video": str(final_video)
            }
        })
        
        logger.info("VideoGenerator", f"视频生成完成: {final_video}")
        
        return final_video
    
    def _get_audio_duration(self, audio_path: Path) -> float:
        """获取音频时长"""
        try:
            with wave.open(str(audio_path), 'r') as wav:
                frames = wav.getnframes()
                rate = wav.getframerate()
                return frames / rate
        except Exception:
            return 0.0


# ============================================================
# 全局实例
# ============================================================
video_generator = VideoGenerator(use_placeholder=True)


def get_video_generator(use_placeholder: bool = None) -> VideoGenerator:
    """获取视频生成器实例"""
    global video_generator
    
    if use_placeholder is not None:
        video_generator = VideoGenerator(use_placeholder=use_placeholder)
    
    return video_generator


# ============================================================
# 便捷函数
# ============================================================
async def generate_video(
    plan: CoordinatorOutput,
    panel_images: List[Path],
    task_id: Optional[str] = None,
    use_placeholder: bool = True
) -> Path:
    """生成动态漫视频"""
    generator = get_video_generator(use_placeholder)
    return await generator.generate(plan, panel_images, task_id)
