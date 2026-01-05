
import os
import time
import asyncio
import httpx
from pathlib import Path
from typing import Optional
from http import HTTPStatus
import logging

try:
    import dashscope
    from dashscope import VideoSynthesis
except ImportError as e:
    import logging
    logging.getLogger("media-empire").error(f"[VideoCloud] Failed to import dashscope: {e}")
    dashscope = None

from backend.core.config import get_dashscope_api_key

class AliyunVideoClient:
    """
    阿里云百炼 (Wanx) 视频生成客户端
    """
    
    def __init__(self):
        self.logger = logging.getLogger("media-empire")
        self.api_key = get_dashscope_api_key()
        
        if self.api_key and dashscope:
            dashscope.api_key = self.api_key
        
        self.model = "wanx2.1-i2v-plus"
        
    async def generate_i2v(self, image_path: str, prompt: str = "Cinematic animated scene", output_path: str = None) -> Optional[str]:
        """
        生成图生视频
        
        Args:
            image_path: 本地图片路径 (absolute path)
            prompt: 提示词
            output_path: 保存路径
            
        Returns:
            str: 生成的视频文件路径，失败返回 None
        """
        if not dashscope:
            self.logger.error("[VideoCloud] dashscope SDK not installed.")
            return None
            
        if not self.api_key:
            # 尝试从环境变量再次获取
            self.api_key = os.environ.get("DASHSCOPE_API_KEY")
            if self.api_key:
                dashscope.api_key = self.api_key
            else:
                self.logger.warning("[VideoCloud] Missing DASHSCOPE_API_KEY. Fallback to Ken Burns.")
                return None
        
        if not os.path.exists(image_path):
            self.logger.error(f"[VideoCloud] Image not found: {image_path}")
            return None
            
        try:
            self.logger.info(f"[VideoCloud] Submitting Wanx task for {Path(image_path).name}...")
            
            # 使用 SDK 提交任务
            # SDK 支持 file:// 协议上传本地文件
            img_url = f"file://{image_path}"
            
            # 1. 提交任务
            rsp = VideoSynthesis.call(
                model=self.model,
                prompt=prompt,
                img_url=img_url
            )
            
            if rsp.status_code != HTTPStatus.OK:
                self.logger.error(f"[VideoCloud] Task submission failed: {rsp.code} - {rsp.message}")
                return None
                
            task_id = rsp.output.task_id
            self.logger.info(f"[VideoCloud] Task submitted: {task_id}. Waiting for completion...")
            
            # 2. 轮询状态
            max_retries = 60 # 60 * 2s = 120s timeout
            for i in range(max_retries):
                # Check status
                status_rsp = VideoSynthesis.fetch(task_id)
                
                if status_rsp.status_code != HTTPStatus.OK:
                    self.logger.error(f"[VideoCloud] Check status failed: {status_rsp.code} - {status_rsp.message}")
                    await asyncio.sleep(2)
                    continue
                    
                task_status = status_rsp.output.task_status
                
                if task_status == 'SUCCEEDED':
                    video_url = status_rsp.output.video_url
                    self.logger.info(f"[VideoCloud] Task SUCCEEDED. Downloading video...")
                    
                    # 3. 下载视频
                    return await self._download_video(video_url, output_path)
                    
                elif task_status in ['FAILED', 'CANCELED']:
                    self.logger.error(f"[VideoCloud] Task {task_status}: {status_rsp.output.message}")
                    return None
                    
                else:
                    # PENDING, RUNNING
                    if i % 5 == 0:
                        self.logger.debug(f"[VideoCloud] Task {task_status} ({i}/{max_retries})...")
                    await asyncio.sleep(2)
            
            self.logger.error("[VideoCloud] Task timed out.")
            return None
            
        except Exception as e:
            self.logger.error(f"[VideoCloud] Exception: {str(e)}")
            return None

    async def _download_video(self, url: str, output_path: str) -> Optional[str]:
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(url, timeout=60)
                if resp.status_code == 200:
                    with open(output_path, "wb") as f:
                        f.write(resp.content)
                    self.logger.info(f"[VideoCloud] Video saved to {output_path}")
                    return output_path
                else:
                    self.logger.error(f"[VideoCloud] Download failed: {resp.status_code}")
                    return None
        except Exception as e:
            self.logger.error(f"[VideoCloud] Download exception: {e}")
            return None

# 全局实例
video_cloud_client = AliyunVideoClient()
