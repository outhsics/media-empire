"""
Media Empire - 内存管理器单例
M4 Mac 16GB 性能防火墙 - 最高优先级

核心职责:
1. 内存独占模式 - 严禁多模型同时驻留
2. 显式资源释放 - del model + gc.collect() + torch.mps.empty_cache()
3. 实时内存监控 - 超阈值自动触发清理
"""

import gc
import psutil
import threading
from typing import Optional, Dict, Any, TypeVar, Generic
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from contextlib import contextmanager
import asyncio

from .config import HARDWARE
from .logger import logger

T = TypeVar('T')


# ============================================================
# 模型类型定义
# ============================================================
class ModelType(Enum):
    """模型类型枚举"""
    FLUX = "flux"           # 图像生成
    FISH_SPEECH = "fish_speech"  # TTS
    LIVEPORTRAIT = "liveportrait"  # 视频驱动
    DEEPSEEK = "deepseek"   # LLM (API调用，不占显存)


@dataclass
class ModelInfo:
    """模型信息"""
    model_type: ModelType
    model_name: str
    loaded_at: datetime
    estimated_memory_gb: float
    instance: Any = None


# ============================================================
# 内存状态
# ============================================================
@dataclass
class MemoryStatus:
    """内存状态"""
    total_gb: float
    used_gb: float
    available_gb: float
    percent: float
    
    # MPS 专用
    mps_allocated_gb: Optional[float] = None
    mps_cached_gb: Optional[float] = None
    
    @property
    def is_warning(self) -> bool:
        return self.percent >= HARDWARE.memory_warning_threshold * 100
    
    @property
    def is_critical(self) -> bool:
        return self.percent >= HARDWARE.memory_critical_threshold * 100
    
    def to_dict(self) -> dict:
        return {
            "total_gb": round(self.total_gb, 2),
            "used_gb": round(self.used_gb, 2),
            "available_gb": round(self.available_gb, 2),
            "percent": round(self.percent, 1),
            "mps_allocated_gb": round(self.mps_allocated_gb, 2) if self.mps_allocated_gb else None,
            "mps_cached_gb": round(self.mps_cached_gb, 2) if self.mps_cached_gb else None,
            "is_warning": self.is_warning,
            "is_critical": self.is_critical
        }


# ============================================================
# 模型管理器单例
# ============================================================
class ModelManager:
    """
    模型管理器单例
    
    【内存独占模式】核心实现:
    - 同一时刻只允许一个大模型驻留内存
    - 切换模块时强制执行完整的内存释放流程
    - 支持 MPS (Metal Performance Shaders) 设备
    """
    
    _instance: Optional['ModelManager'] = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._current_model: Optional[ModelInfo] = None
        self._model_lock = asyncio.Lock()
        self._sync_lock = threading.Lock()
        
        # 检测 PyTorch 和 MPS 可用性
        self._torch_available = False
        self._mps_available = False
        self._check_torch()
        
        logger.info("ModelManager", "内存管理器初始化完成")
        logger.info("ModelManager", f"PyTorch: {self._torch_available}, MPS: {self._mps_available}")
    
    def _check_torch(self):
        """检测 PyTorch 环境"""
        try:
            import torch
            self._torch_available = True
            self._mps_available = (
                hasattr(torch.backends, 'mps') and 
                torch.backends.mps.is_available()
            )
        except ImportError:
            self._torch_available = False
            self._mps_available = False
    
    # ========== 内存监控 ==========
    
    def get_memory_status(self) -> MemoryStatus:
        """获取当前内存状态"""
        mem = psutil.virtual_memory()
        
        status = MemoryStatus(
            total_gb=mem.total / (1024 ** 3),
            used_gb=mem.used / (1024 ** 3),
            available_gb=mem.available / (1024 ** 3),
            percent=mem.percent
        )
        
        # 获取 MPS 内存信息
        if self._torch_available and self._mps_available:
            try:
                import torch
                if hasattr(torch.mps, 'current_allocated_memory'):
                    status.mps_allocated_gb = torch.mps.current_allocated_memory() / (1024 ** 3)
                if hasattr(torch.mps, 'driver_allocated_memory'):
                    status.mps_cached_gb = torch.mps.driver_allocated_memory() / (1024 ** 3)
            except Exception:
                pass
        
        return status
    
    def check_memory_health(self) -> bool:
        """检查内存健康状态，必要时触发清理"""
        status = self.get_memory_status()
        
        if status.is_critical:
            logger.memory_warning("ModelManager", status.percent)
            logger.warning("ModelManager", "内存临界！强制执行清理...")
            self._force_cleanup()
            return False
        
        if status.is_warning:
            logger.memory_warning("ModelManager", status.percent)
            return True
        
        return True
    
    # ========== 模型生命周期管理 ==========
    
    @property
    def current_model(self) -> Optional[ModelInfo]:
        """当前加载的模型"""
        return self._current_model
    
    @property
    def has_model_loaded(self) -> bool:
        """是否有模型加载"""
        return self._current_model is not None
    
    def _force_cleanup(self):
        """强制清理所有资源"""
        logger.info("ModelManager", "执行强制内存清理...")
        
        # 卸载当前模型
        if self._current_model:
            self._unload_model_internal()
        
        # Python GC
        gc.collect()
        
        # MPS 缓存清理
        if self._torch_available and self._mps_available:
            try:
                import torch
                torch.mps.empty_cache()
                if hasattr(torch.mps, 'synchronize'):
                    torch.mps.synchronize()
            except Exception as e:
                logger.warning("ModelManager", f"MPS 缓存清理失败: {e}")
        
        logger.info("ModelManager", "强制清理完成")
    
    def _unload_model_internal(self):
        """内部模型卸载逻辑"""
        if not self._current_model:
            return
        
        model_name = self._current_model.model_name
        model_instance = self._current_model.instance
        
        logger.info("ModelManager", f"开始卸载模型: {model_name}")
        
        # 1. 删除模型实例
        if model_instance is not None:
            del model_instance
        
        # 2. 清除引用
        self._current_model.instance = None
        self._current_model = None
        
        # 3. Python 垃圾回收
        gc.collect()
        
        # 4. MPS 缓存清理
        if self._torch_available and self._mps_available:
            try:
                import torch
                torch.mps.empty_cache()
                if hasattr(torch.mps, 'synchronize'):
                    torch.mps.synchronize()
            except Exception as e:
                logger.warning("ModelManager", f"MPS 缓存清理异常: {e}")
        
        logger.model_unloaded("ModelManager", model_name)
    
    def unload_current_model(self):
        """同步卸载当前模型"""
        with self._sync_lock:
            self._unload_model_internal()
    
    async def unload_current_model_async(self):
        """异步卸载当前模型"""
        async with self._model_lock:
            self._unload_model_internal()
    
    def register_model(
        self,
        model_type: ModelType,
        model_name: str,
        instance: Any,
        estimated_memory_gb: float = 4.0
    ):
        """
        注册新模型
        
        【关键】调用此方法前必须先卸载旧模型
        """
        with self._sync_lock:
            # 安全检查：如果有旧模型，先卸载
            if self._current_model:
                logger.warning(
                    "ModelManager", 
                    f"检测到旧模型 {self._current_model.model_name}，自动卸载..."
                )
                self._unload_model_internal()
            
            # 注册新模型
            self._current_model = ModelInfo(
                model_type=model_type,
                model_name=model_name,
                loaded_at=datetime.now(),
                estimated_memory_gb=estimated_memory_gb,
                instance=instance
            )
            
            logger.model_loaded("ModelManager", model_name)
    
    async def register_model_async(
        self,
        model_type: ModelType,
        model_name: str,
        instance: Any,
        estimated_memory_gb: float = 4.0
    ):
        """异步注册新模型"""
        async with self._model_lock:
            if self._current_model:
                logger.warning(
                    "ModelManager",
                    f"检测到旧模型 {self._current_model.model_name}，自动卸载..."
                )
                self._unload_model_internal()
            
            self._current_model = ModelInfo(
                model_type=model_type,
                model_name=model_name,
                loaded_at=datetime.now(),
                estimated_memory_gb=estimated_memory_gb,
                instance=instance
            )
            
            logger.model_loaded("ModelManager", model_name)
    
    @contextmanager
    def model_context(
        self,
        model_type: ModelType,
        model_name: str,
        estimated_memory_gb: float = 4.0
    ):
        """
        模型上下文管理器
        
        用法:
            with model_manager.model_context(ModelType.FLUX, "flux-schnell", 8.0) as ctx:
                # 加载模型
                model = load_flux_model()
                ctx.set_instance(model)
                # 使用模型
                result = model.generate(...)
            # 退出时自动清理
        """
        class ModelContext:
            def __init__(self, manager: 'ModelManager'):
                self._manager = manager
                self._instance = None
            
            def set_instance(self, instance: Any):
                self._instance = instance
                self._manager.register_model(
                    model_type, model_name, instance, estimated_memory_gb
                )
        
        # 进入前检查内存
        self.check_memory_health()
        
        # 确保没有其他模型
        if self._current_model:
            self.unload_current_model()
        
        ctx = ModelContext(self)
        try:
            yield ctx
        finally:
            # 退出时清理
            self.unload_current_model()
    
    # ========== 设备管理 ==========
    
    def get_device(self) -> str:
        """获取最佳计算设备"""
        if self._mps_available:
            return HARDWARE.device  # "mps"
        return HARDWARE.fallback_device  # "cpu"
    
    def get_torch_device(self):
        """获取 PyTorch 设备对象"""
        if not self._torch_available:
            raise RuntimeError("PyTorch 未安装")
        
        import torch
        device_name = self.get_device()
        return torch.device(device_name)
    
    # ========== 状态报告 ==========
    
    def get_status(self) -> dict:
        """获取完整状态报告"""
        memory = self.get_memory_status()
        
        return {
            "memory": memory.to_dict(),
            "current_model": {
                "type": self._current_model.model_type.value if self._current_model else None,
                "name": self._current_model.model_name if self._current_model else None,
                "loaded_at": self._current_model.loaded_at.isoformat() if self._current_model else None,
                "estimated_memory_gb": self._current_model.estimated_memory_gb if self._current_model else None
            },
            "hardware": {
                "torch_available": self._torch_available,
                "mps_available": self._mps_available,
                "device": self.get_device(),
                "max_memory_gb": HARDWARE.max_memory_gb,
                "prefer_4bit": HARDWARE.prefer_4bit_quantization
            }
        }


# ============================================================
# 全局单例
# ============================================================
model_manager = ModelManager()


# ============================================================
# 便捷函数
# ============================================================
def ensure_model_unloaded():
    """确保模型已卸载"""
    model_manager.unload_current_model()


async def ensure_model_unloaded_async():
    """异步确保模型已卸载"""
    await model_manager.unload_current_model_async()


def get_memory_status() -> MemoryStatus:
    """获取内存状态"""
    return model_manager.get_memory_status()


def check_memory_before_load(required_gb: float) -> bool:
    """加载前检查内存是否足够"""
    status = model_manager.get_memory_status()
    
    if status.available_gb < required_gb:
        logger.warning(
            "ModelManager",
            f"内存不足: 需要 {required_gb:.1f}GB, 可用 {status.available_gb:.1f}GB"
        )
        # 尝试清理
        model_manager.unload_current_model()
        gc.collect()
        
        # 重新检查
        status = model_manager.get_memory_status()
        return status.available_gb >= required_gb
    
    return True
