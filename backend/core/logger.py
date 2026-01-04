"""
Media Empire - 统一日志系统
支持控制台、文件、WebSocket 多通道输出
"""

import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional, Callable, List
from dataclasses import dataclass, field
from enum import Enum
import json
import asyncio
from functools import wraps
import traceback

from .config import PROJECT_ROOT


# ============================================================
# 日志级别定义
# ============================================================
class LogLevel(Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"
    
    # 自定义业务级别
    TASK_START = "TASK_START"
    TASK_PROGRESS = "TASK_PROGRESS"
    TASK_SUCCESS = "TASK_SUCCESS"
    TASK_FAILED = "TASK_FAILED"
    MEMORY_WARNING = "MEMORY_WARNING"
    MODEL_LOADED = "MODEL_LOADED"
    MODEL_UNLOADED = "MODEL_UNLOADED"


@dataclass
class LogEntry:
    """日志条目"""
    timestamp: str
    level: str
    module: str
    message: str
    task_id: Optional[str] = None
    progress: Optional[float] = None
    extra: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "level": self.level,
            "module": self.module,
            "message": self.message,
            "task_id": self.task_id,
            "progress": self.progress,
            "extra": self.extra
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)


# ============================================================
# WebSocket 广播器
# ============================================================
class WebSocketBroadcaster:
    """WebSocket 日志广播器"""
    
    def __init__(self):
        self._connections: List[asyncio.Queue] = []
        self._lock = asyncio.Lock()
    
    async def register(self, queue: asyncio.Queue):
        """注册新的 WebSocket 连接"""
        async with self._lock:
            self._connections.append(queue)
    
    async def unregister(self, queue: asyncio.Queue):
        """注销 WebSocket 连接"""
        async with self._lock:
            if queue in self._connections:
                self._connections.remove(queue)
    
    async def broadcast(self, entry: LogEntry):
        """广播日志到所有连接"""
        async with self._lock:
            dead_connections = []
            for queue in self._connections:
                try:
                    queue.put_nowait(entry)
                except asyncio.QueueFull:
                    dead_connections.append(queue)
            
            # 清理死连接
            for conn in dead_connections:
                self._connections.remove(conn)
    
    @property
    def connection_count(self) -> int:
        return len(self._connections)


# ============================================================
# 核心日志器
# ============================================================
class MediaEmpireLogger:
    """Media Empire 统一日志器"""
    
    _instance: Optional['MediaEmpireLogger'] = None
    _initialized: bool = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._log_dir = PROJECT_ROOT / "logs"
        self._log_dir.mkdir(exist_ok=True)
        
        # 日志文件
        date_str = datetime.now().strftime("%Y-%m-%d")
        self._log_file = self._log_dir / f"media-empire-{date_str}.log"
        
        # 配置标准 logging
        self._setup_logging()
        
        # WebSocket 广播器
        self.broadcaster = WebSocketBroadcaster()
        
        # 回调函数列表
        self._callbacks: List[Callable[[LogEntry], None]] = []
    
    def _setup_logging(self):
        """配置 Python logging"""
        # 创建格式器
        formatter = logging.Formatter(
            '%(asctime)s | %(levelname)-8s | %(name)-15s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        console_handler.setLevel(logging.DEBUG)
        
        # 文件处理器
        file_handler = logging.FileHandler(
            self._log_file, 
            encoding='utf-8'
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(logging.DEBUG)
        
        # 配置根日志器
        root_logger = logging.getLogger("media-empire")
        root_logger.setLevel(logging.DEBUG)
        root_logger.addHandler(console_handler)
        root_logger.addHandler(file_handler)
        
        self._logger = root_logger
    
    def _create_entry(
        self,
        level: LogLevel,
        module: str,
        message: str,
        task_id: Optional[str] = None,
        progress: Optional[float] = None,
        **extra
    ) -> LogEntry:
        """创建日志条目"""
        return LogEntry(
            timestamp=datetime.now().isoformat(),
            level=level.value,
            module=module,
            message=message,
            task_id=task_id,
            progress=progress,
            extra=extra
        )
    
    def _emit(self, entry: LogEntry):
        """发送日志"""
        # 写入标准日志
        log_level = getattr(logging, entry.level, logging.INFO)
        self._logger.log(log_level, f"[{entry.module}] {entry.message}")
        
        # 触发回调
        for callback in self._callbacks:
            try:
                callback(entry)
            except Exception:
                pass
        
        # 异步广播到 WebSocket
        try:
            loop = asyncio.get_running_loop()
            asyncio.create_task(self.broadcaster.broadcast(entry))
        except RuntimeError:
            # 没有运行中的事件循环
            pass
    
    def add_callback(self, callback: Callable[[LogEntry], None]):
        """添加日志回调"""
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[LogEntry], None]):
        """移除日志回调"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    # ========== 标准日志方法 ==========
    
    def debug(self, module: str, message: str, **extra):
        entry = self._create_entry(LogLevel.DEBUG, module, message, **extra)
        self._emit(entry)
    
    def info(self, module: str, message: str, **extra):
        entry = self._create_entry(LogLevel.INFO, module, message, **extra)
        self._emit(entry)
    
    def warning(self, module: str, message: str, **extra):
        entry = self._create_entry(LogLevel.WARNING, module, message, **extra)
        self._emit(entry)
    
    def error(self, module: str, message: str, **extra):
        entry = self._create_entry(LogLevel.ERROR, module, message, **extra)
        self._emit(entry)
    
    def critical(self, module: str, message: str, **extra):
        entry = self._create_entry(LogLevel.CRITICAL, module, message, **extra)
        self._emit(entry)
    
    # ========== 业务日志方法 ==========
    
    def task_start(self, task_id: str, module: str, message: str, **extra):
        entry = self._create_entry(
            LogLevel.TASK_START, module, message, 
            task_id=task_id, progress=0.0, **extra
        )
        self._emit(entry)
    
    def task_progress(
        self, 
        task_id: str, 
        module: str, 
        message: str, 
        progress: float,
        **extra
    ):
        entry = self._create_entry(
            LogLevel.TASK_PROGRESS, module, message,
            task_id=task_id, progress=progress, **extra
        )
        self._emit(entry)
    
    def task_success(self, task_id: str, module: str, message: str, **extra):
        entry = self._create_entry(
            LogLevel.TASK_SUCCESS, module, message,
            task_id=task_id, progress=1.0, **extra
        )
        self._emit(entry)
    
    def task_failed(self, task_id: str, module: str, message: str, **extra):
        entry = self._create_entry(
            LogLevel.TASK_FAILED, module, message,
            task_id=task_id, **extra
        )
        self._emit(entry)
    
    def memory_warning(self, module: str, usage_percent: float, **extra):
        entry = self._create_entry(
            LogLevel.MEMORY_WARNING, module,
            f"内存使用率: {usage_percent:.1f}%",
            **extra
        )
        self._emit(entry)
    
    def model_loaded(self, module: str, model_name: str, **extra):
        entry = self._create_entry(
            LogLevel.MODEL_LOADED, module,
            f"模型已加载: {model_name}",
            **extra
        )
        self._emit(entry)
    
    def model_unloaded(self, module: str, model_name: str, **extra):
        entry = self._create_entry(
            LogLevel.MODEL_UNLOADED, module,
            f"模型已卸载: {model_name}",
            **extra
        )
        self._emit(entry)


# ============================================================
# 全局日志实例
# ============================================================
logger = MediaEmpireLogger()


# ============================================================
# 装饰器
# ============================================================
def log_execution(module: str):
    """函数执行日志装饰器"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            func_name = func.__name__
            logger.debug(module, f"开始执行: {func_name}")
            try:
                result = await func(*args, **kwargs)
                logger.debug(module, f"执行完成: {func_name}")
                return result
            except Exception as e:
                logger.error(module, f"执行失败: {func_name} - {str(e)}")
                logger.debug(module, traceback.format_exc())
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            func_name = func.__name__
            logger.debug(module, f"开始执行: {func_name}")
            try:
                result = func(*args, **kwargs)
                logger.debug(module, f"执行完成: {func_name}")
                return result
            except Exception as e:
                logger.error(module, f"执行失败: {func_name} - {str(e)}")
                logger.debug(module, traceback.format_exc())
                raise
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    return decorator


def retry_on_failure(max_retries: int = 3, delay: float = 1.0, module: str = "Retry"):
    """失败重试装饰器"""
    def decorator(func):
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(max_retries):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_error = e
                    if attempt < max_retries - 1:
                        logger.warning(
                            module, 
                            f"第 {attempt + 1} 次尝试失败，{delay}秒后重试: {str(e)}"
                        )
                        await asyncio.sleep(delay)
                    else:
                        logger.error(
                            module,
                            f"已达最大重试次数 ({max_retries})，任务失败: {str(e)}"
                        )
            raise last_error
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            import time
            last_error = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_error = e
                    if attempt < max_retries - 1:
                        logger.warning(
                            module,
                            f"第 {attempt + 1} 次尝试失败，{delay}秒后重试: {str(e)}"
                        )
                        time.sleep(delay)
                    else:
                        logger.error(
                            module,
                            f"已达最大重试次数 ({max_retries})，任务失败: {str(e)}"
                        )
            raise last_error
        
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    return decorator
