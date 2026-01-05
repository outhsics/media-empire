"""
云存储服务模块
封装 Hugging Face Datasets 上传逻辑
"""

import asyncio
from pathlib import Path
from typing import Optional

from .config import STORAGE
from .logger import logger

class StorageService:
    """存储服务 (Hugging Face)"""
    
    def __init__(self):
        self._api = None
        self._repo_id = STORAGE.hf_repo_id
        self._initialized = False
        
    def initialize(self):
        """初始化 HF 客户端"""
        if self._initialized:
            return
            
        if not STORAGE.is_configured:
            logger.warning("Storage", "Hugging Face Token 未配置，仅使用本地存储")
            return
            
        try:
            from huggingface_hub import HfApi
            self._api = HfApi(token=STORAGE.hf_token)
            
            # 检查/创建 Dataset 仓库
            try:
                self._api.create_repo(
                    repo_id=self._repo_id,
                    repo_type="dataset",
                    exist_ok=True,
                    private=False 
                )
                logger.info("Storage", f"HF 仓库就绪: {self._repo_id}")
            except Exception as e:
                logger.error("Storage", f"创建仓库失败 (可能是权限不足或仓库已存在): {e}")

            self._initialized = True
            logger.info("Storage", "HF 存储服务已初始化")
        except ImportError:
            logger.error("Storage", "未安装 huggingface_hub")
        except Exception as e:
            logger.error("Storage", f"HF 初始化失败: {e}")
            
    async def upload_file(self, file_path: Path, object_name: str = None) -> Optional[str]:
        """
        上传文件到 Hugging Face
        
        Args:
            file_path: 本地文件路径
            object_name: 仓库内路径 (例如 images/001.png)
            
        Returns:
            公开访问 URL
        """
        if not self._initialized:
            return None
            
        if not file_path.exists():
            logger.error("Storage", f"文件不存在: {file_path}")
            return None
            
        if object_name is None:
            object_name = file_path.name
            
        try:
            # 异步执行上传
            loop = asyncio.get_running_loop()
            
            # 使用 run_in_executor 避免阻塞主线程
            await loop.run_in_executor(
                None,
                lambda: self._api.upload_file(
                    path_or_fileobj=str(file_path),
                    path_in_repo=object_name,
                    repo_id=self._repo_id,
                    repo_type="dataset"
                )
            )
            
            logger.info("Storage", f"文件已上传: {object_name}")
            
            # 构建 URL
            # 格式: https://huggingface.co/datasets/{repo_id}/resolve/main/{path}
            url = f"https://huggingface.co/datasets/{self._repo_id}/resolve/main/{object_name}"
            return url
            
        except Exception as e:
            logger.error("Storage", f"上传失败 {object_name}: {e}")
            return None

    def get_public_url(self, object_name: str) -> Optional[str]:
        """获取文件的公开 URL"""
        return f"https://huggingface.co/datasets/{self._repo_id}/resolve/main/{object_name}"

# 全局实例
storage_service = StorageService()
