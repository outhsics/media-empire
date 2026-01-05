"""
Media Empire - 任务状态管理器
支持任务队列、状态追踪、自动重试
"""

import asyncio
import uuid
from datetime import datetime
from typing import Optional, Dict, List, Callable, Any
from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path

from .config import OUTPUTS_ROOT, API, slugify
from .logger import logger


# ============================================================
# 任务状态定义
# ============================================================
class TaskStatus(Enum):
    """任务状态"""
    PENDING = "pending"         # 等待中
    RUNNING = "running"         # 运行中
    SUCCESS = "success"         # 成功
    FAILED = "failed"           # 失败
    CANCELLED = "cancelled"     # 已取消
    RETRYING = "retrying"       # 重试中


class TaskModule(Enum):
    """任务模块"""
    COORDINATOR = "coordinator"  # 任务编排
    ARTICLE = "article"          # 文章生成
    COMIC = "comic"              # 漫画生成
    VIDEO = "video"              # 视频生成
    FULL_PIPELINE = "full"       # 完整流水线


@dataclass
class TaskProgress:
    """任务进度"""
    current_step: str
    step_index: int
    total_steps: int
    percent: float
    message: str
    
    def to_dict(self) -> dict:
        return {
            "current_step": self.current_step,
            "step_index": self.step_index,
            "total_steps": self.total_steps,
            "percent": round(self.percent, 1),
            "message": self.message
        }


@dataclass
class TaskResult:
    """任务结果"""
    success: bool
    output_dir: Optional[str] = None
    files: List[str] = field(default_factory=list)
    error: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "output_dir": self.output_dir,
            "files": self.files,
            "error": self.error,
            "metadata": self.metadata
        }


@dataclass
class Task:
    """任务实体"""
    id: str
    topic: str
    module: TaskModule
    status: TaskStatus = TaskStatus.PENDING
    progress: Optional[TaskProgress] = None
    result: Optional[TaskResult] = None
    
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    retry_count: int = 0
    max_retries: int = 3
    
    # 任务配置
    config: dict = field(default_factory=dict)
    
    # 中间数据
    coordinator_output: Optional[dict] = None
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "topic": self.topic,
            "module": self.module.value,
            "status": self.status.value,
            "progress": self.progress.to_dict() if self.progress else None,
            "result": self.result.to_dict() if self.result else None,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "retry_count": self.retry_count,
            "max_retries": self.max_retries,
            "config": self.config
        }
    
    @property
    def duration_seconds(self) -> Optional[float]:
        """任务耗时（秒）"""
        if self.started_at and self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        elif self.started_at:
            return (datetime.now() - self.started_at).total_seconds()
        return None


# ============================================================
# 任务管理器
# ============================================================
class TaskManager:
    """任务管理器"""
    
    _instance: Optional['TaskManager'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self._tasks: Dict[str, Task] = {}
        self._task_queue: asyncio.Queue = None
        self._running_tasks: Dict[str, asyncio.Task] = {}
        self._callbacks: List[Callable[[Task], None]] = []
        self._lock = asyncio.Lock()
        
        logger.info("TaskManager", "任务管理器初始化完成")
    
    async def initialize(self):
        """异步初始化"""
        if self._task_queue is None:
            self._task_queue = asyncio.Queue()
            # 恢复历史任务
            await self._restore_from_outputs()
            
    async def _restore_from_outputs(self):
        """从输出目录恢复历史任务"""
        try:
            if not OUTPUTS_ROOT.exists():
                return
                
            logger.info("TaskManager", "正在从 outputs 目录恢复历史任务...")
            count = 0
            
            # 遍历日期目录
            for date_dir in sorted(OUTPUTS_ROOT.iterdir()):
                if not date_dir.is_dir():
                    continue
                    
                # 遍历话题目录
                for topic_dir in date_dir.iterdir():
                    if not topic_dir.is_dir():
                        continue
                        
                    # 检查是否有 manifest.json 或 metadata
                    # 这里我们需要构建一个 Task 对象
                    # 由于没有完整的任务元数据文件，我们只能根据目录结构重建一个近似的任务
                    
                    # 检查是否已有模块输出
                    modules = []
                    for m in [TaskModule.ARTICLE, TaskModule.COMIC, TaskModule.VIDEO]:
                        if (topic_dir / m.value).exists():
                            modules.append(m.value)
                            
                    if not modules:
                        continue
                        
                    # 创建恢复的任务
                    # 使用目录名作为 ID 的一部分，确保唯一性但不冲突
                    topic = topic_dir.name
                    task_id = f"restored_{slugify(topic)[:8]}"
                    
                    # 可以在这里查找是否有 task.json (如果之前保存过)
                    # 暂时简单重建
                    
                    if task_id in self._tasks:
                        continue

                    task = Task(
                        id=task_id,
                        topic=topic,
                        module=TaskModule.FULL_PIPELINE,
                        status=TaskStatus.SUCCESS, # 假设存在的即为成功
                        created_at=datetime.fromtimestamp(topic_dir.stat().st_ctime),
                        completed_at=datetime.fromtimestamp(topic_dir.stat().st_mtime),
                        config={"modules": modules},
                        result=TaskResult(
                            success=True,
                            output_dir=str(topic_dir),
                            files=[], # 暂不列出所有文件
                            metadata={"restored": True}
                        )
                    )
                    
                    self._tasks[task_id] = task
                    count += 1
            
            logger.info("TaskManager", f"已恢复 {count} 个历史任务")
            
        except Exception as e:
            logger.error("TaskManager", f"恢复历史任务失败: {e}")
    
    # ========== 任务创建 ==========
    
    def create_task(
        self,
        topic: str,
        module: TaskModule,
        config: Optional[dict] = None
    ) -> Task:
        """创建新任务"""
        task_id = str(uuid.uuid4())[:8]
        
        task = Task(
            id=task_id,
            topic=topic,
            module=module,
            config=config or {}
        )
        
        self._tasks[task_id] = task
        logger.task_start(task_id, "TaskManager", f"创建任务: {topic} ({module.value})")
        
        # 触发回调
        self._notify_callbacks(task)
        
        return task
    
    # ========== 任务状态更新 ==========
    
    async def update_status(self, task_id: str, status: TaskStatus):
        """更新任务状态"""
        async with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return
            
            old_status = task.status
            task.status = status
            
            if status == TaskStatus.RUNNING and not task.started_at:
                task.started_at = datetime.now()
            
            if status in (TaskStatus.SUCCESS, TaskStatus.FAILED, TaskStatus.CANCELLED):
                task.completed_at = datetime.now()
            
            logger.info(
                "TaskManager",
                f"任务 {task_id} 状态变更: {old_status.value} -> {status.value}"
            )
            
            self._notify_callbacks(task)
    
    async def update_progress(
        self,
        task_id: str,
        current_step: str,
        step_index: int,
        total_steps: int,
        message: str = ""
    ):
        """更新任务进度"""
        async with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return
            
            percent = (step_index / total_steps) * 100 if total_steps > 0 else 0
            
            task.progress = TaskProgress(
                current_step=current_step,
                step_index=step_index,
                total_steps=total_steps,
                percent=percent,
                message=message
            )
            
            logger.task_progress(
                task_id, "TaskManager",
                f"[{step_index}/{total_steps}] {current_step}: {message}",
                percent
            )
            
            self._notify_callbacks(task)
    
    async def set_result(
        self,
        task_id: str,
        success: bool,
        output_dir: Optional[str] = None,
        files: Optional[List[str]] = None,
        error: Optional[str] = None,
        metadata: Optional[dict] = None
    ):
        """设置任务结果"""
        async with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return
            
            task.result = TaskResult(
                success=success,
                output_dir=output_dir,
                files=files or [],
                error=error,
                metadata=metadata or {}
            )
            
            if success:
                task.status = TaskStatus.SUCCESS
                logger.task_success(task_id, "TaskManager", f"任务完成: {task.topic}")
            else:
                task.status = TaskStatus.FAILED
                logger.task_failed(task_id, "TaskManager", f"任务失败: {error}")
            
            task.completed_at = datetime.now()
            self._notify_callbacks(task)
    
    async def set_coordinator_output(self, task_id: str, output: dict):
        """设置 Coordinator 输出"""
        async with self._lock:
            task = self._tasks.get(task_id)
            if task:
                task.coordinator_output = output
    
    # ========== 任务查询 ==========
    
    def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务"""
        return self._tasks.get(task_id)
    
    def get_all_tasks(self) -> List[Task]:
        """获取所有任务"""
        return list(self._tasks.values())
    
    def get_tasks_by_status(self, status: TaskStatus) -> List[Task]:
        """按状态获取任务"""
        return [t for t in self._tasks.values() if t.status == status]
    
    def get_recent_tasks(self, limit: int = 20) -> List[Task]:
        """获取最近的任务"""
        tasks = sorted(
            self._tasks.values(),
            key=lambda t: t.created_at,
            reverse=True
        )
        return tasks[:limit]
    
    # ========== 重试机制 ==========
    
    async def retry_task(self, task_id: str) -> bool:
        """重试失败的任务"""
        task = self._tasks.get(task_id)
        if not task:
            return False
        
        if task.status != TaskStatus.FAILED:
            return False
        
        if task.retry_count >= task.max_retries:
            logger.warning(
                "TaskManager",
                f"任务 {task_id} 已达最大重试次数 ({task.max_retries})"
            )
            return False
        
        task.retry_count += 1
        task.status = TaskStatus.RETRYING
        task.result = None
        task.progress = None
        task.started_at = None
        task.completed_at = None
        
        logger.info(
            "TaskManager",
            f"任务 {task_id} 开始第 {task.retry_count} 次重试"
        )
        
        self._notify_callbacks(task)
        return True
    
    # ========== 回调管理 ==========
    
    def add_callback(self, callback: Callable[[Task], None]):
        """添加任务状态变更回调"""
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[Task], None]):
        """移除回调"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def _notify_callbacks(self, task: Task):
        """通知所有回调"""
        for callback in self._callbacks:
            try:
                callback(task)
            except Exception as e:
                logger.error("TaskManager", f"回调执行失败: {e}")
    
    # ========== 持久化 ==========
    
    def save_task_history(self, task_id: str):
        """保存任务历史到文件"""
        task = self._tasks.get(task_id)
        if not task or not task.result or not task.result.output_dir:
            return
        
        history_file = Path(task.result.output_dir) / "task_history.json"
        with open(history_file, "w", encoding="utf-8") as f:
            json.dump(task.to_dict(), f, ensure_ascii=False, indent=2)
    
    def get_statistics(self) -> dict:
        """获取任务统计"""
        total = len(self._tasks)
        by_status = {}
        for status in TaskStatus:
            count = len([t for t in self._tasks.values() if t.status == status])
            by_status[status.value] = count
        
        # 计算平均耗时
        completed_tasks = [
            t for t in self._tasks.values()
            if t.duration_seconds is not None and t.status == TaskStatus.SUCCESS
        ]
        avg_duration = (
            sum(t.duration_seconds for t in completed_tasks) / len(completed_tasks)
            if completed_tasks else 0
        )
        
        return {
            "total": total,
            "by_status": by_status,
            "average_duration_seconds": round(avg_duration, 1),
            "running_count": len(self._running_tasks)
        }


# ============================================================
# 全局实例
# ============================================================
task_manager = TaskManager()
