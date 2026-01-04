"""
Media Empire - FastAPI 后端主应用
提供 REST API 和 WebSocket 实时日志推送
"""

import asyncio
from pathlib import Path
from typing import Optional, List
from datetime import datetime
import json
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, Field

import sys
sys.path.insert(0, str(__file__).rsplit('/', 3)[0])

from backend.core import (
    logger,
    LogEntry,
    API,
    OUTPUTS_ROOT,
    PROJECT_ROOT,
    get_memory_status,
    model_manager,
    task_manager,
    TaskStatus,
    TaskModule,
    Task,
    slugify,
)
from backend.modules import (
    coordinator,
    create_content_plan,
    generate_article,
    generate_comic,
    generate_video,
    CoordinatorOutput,
)


# ============================================================
# FastAPI 应用
# ============================================================
app = FastAPI(
    title="Media Empire API",
    description="全自动化 AIGC 内容工厂 API",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# Pydantic 模型
# ============================================================
class TaskCreateRequest(BaseModel):
    """创建任务请求"""
    topic: str = Field(..., min_length=1, max_length=200, description="热点话题")
    modules: List[str] = Field(
        default=["article", "comic", "video"],
        description="要执行的模块列表"
    )
    use_placeholder: bool = Field(
        default=True,
        description="是否使用占位图像（无 GPU 时）"
    )


class TaskResponse(BaseModel):
    """任务响应"""
    id: str
    topic: str
    module: str
    status: str
    progress: Optional[dict] = None
    result: Optional[dict] = None
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


class MemoryStatusResponse(BaseModel):
    """内存状态响应"""
    total_gb: float
    used_gb: float
    available_gb: float
    percent: float
    is_warning: bool
    is_critical: bool
    current_model: Optional[dict] = None


class SystemStatusResponse(BaseModel):
    """系统状态响应"""
    memory: MemoryStatusResponse
    tasks: dict
    uptime: str


# ============================================================
# WebSocket 连接管理
# ============================================================
class ConnectionManager:
    """WebSocket 连接管理器"""
    
    def __init__(self):
        self.active_connections: List[WebSocket] = []
    
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("WebSocket", f"新连接，当前连接数: {len(self.active_connections)}")
    
    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info("WebSocket", f"连接断开，当前连接数: {len(self.active_connections)}")
    
    async def broadcast(self, message: dict):
        """广播消息到所有连接"""
        disconnected = []
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)
        
        for conn in disconnected:
            self.disconnect(conn)
    
    async def send_log(self, entry: LogEntry):
        """发送日志条目"""
        await self.broadcast({
            "type": "log",
            "data": entry.to_dict()
        })
    
    async def send_task_update(self, task: Task):
        """发送任务更新"""
        await self.broadcast({
            "type": "task_update",
            "data": task.to_dict()
        })
    
    async def send_memory_update(self):
        """发送内存状态更新"""
        status = get_memory_status()
        await self.broadcast({
            "type": "memory_update",
            "data": status.to_dict()
        })


ws_manager = ConnectionManager()


# ============================================================
# 日志回调
# ============================================================
def log_callback(entry: LogEntry):
    """日志回调 - 转发到 WebSocket"""
    asyncio.create_task(ws_manager.send_log(entry))


def task_callback(task: Task):
    """任务回调 - 转发到 WebSocket"""
    asyncio.create_task(ws_manager.send_task_update(task))


# 注册回调
logger.add_callback(log_callback)
task_manager.add_callback(task_callback)


# ============================================================
# 后台任务执行器
# ============================================================
async def execute_full_pipeline(task_id: str, topic: str, modules: List[str], use_placeholder: bool):
    """执行完整的内容生产流水线"""
    try:
        await task_manager.update_status(task_id, TaskStatus.RUNNING)
        
        # 1. Coordinator 规划
        logger.info("Pipeline", f"[{task_id}] 开始内容规划...")
        plan = await create_content_plan(topic)
        await task_manager.set_coordinator_output(task_id, plan.to_dict())
        
        output_files = []
        output_dir = None
        
        # 2. 文章生成
        if "article" in modules:
            logger.info("Pipeline", f"[{task_id}] 生成文章...")
            article_path, metadata = await generate_article(topic, task_id, plan)
            output_files.append(str(article_path))
            output_dir = str(article_path.parent.parent)
        
        # 3. 漫画生成
        panel_images = []
        if "comic" in modules:
            logger.info("Pipeline", f"[{task_id}] 生成漫画...")
            comic_path, panels = await generate_comic(plan, task_id, use_placeholder)
            output_files.append(str(comic_path))
            panel_images = panels
            if not output_dir:
                output_dir = str(comic_path.parent.parent)
        
        # 4. 视频生成
        if "video" in modules and panel_images:
            logger.info("Pipeline", f"[{task_id}] 生成视频...")
            video_path = await generate_video(plan, panel_images, task_id, use_placeholder)
            output_files.append(str(video_path))
        
        # 完成
        await task_manager.set_result(
            task_id,
            success=True,
            output_dir=output_dir,
            files=output_files,
            metadata={
                "topic": topic,
                "modules": modules,
                "plan": plan.to_dict()
            }
        )
        
        logger.info("Pipeline", f"[{task_id}] 流水线完成!")
        
    except Exception as e:
        logger.error("Pipeline", f"[{task_id}] 流水线失败: {str(e)}")
        await task_manager.set_result(
            task_id,
            success=False,
            error=str(e)
        )


# ============================================================
# API 路由
# ============================================================

@app.get("/api/health")
async def health_check():
    """健康检查"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.get("/api/status", response_model=SystemStatusResponse)
async def get_system_status():
    """获取系统状态"""
    memory = get_memory_status()
    model_status = model_manager.get_status()
    task_stats = task_manager.get_statistics()
    
    return {
        "memory": {
            **memory.to_dict(),
            "current_model": model_status.get("current_model")
        },
        "tasks": task_stats,
        "uptime": datetime.now().isoformat()
    }


@app.get("/api/memory")
async def get_memory():
    """获取内存状态"""
    status = model_manager.get_status()
    return status


# ============================================================
# 任务 API
# ============================================================

@app.post("/api/tasks", response_model=TaskResponse)
async def create_task(request: TaskCreateRequest, background_tasks: BackgroundTasks):
    """创建新任务"""
    # 创建任务
    task = task_manager.create_task(
        topic=request.topic,
        module=TaskModule.FULL_PIPELINE,
        config={
            "modules": request.modules,
            "use_placeholder": request.use_placeholder
        }
    )
    
    # 启动后台执行
    background_tasks.add_task(
        execute_full_pipeline,
        task.id,
        request.topic,
        request.modules,
        request.use_placeholder
    )
    
    return TaskResponse(
        id=task.id,
        topic=task.topic,
        module=task.module.value,
        status=task.status.value,
        created_at=task.created_at.isoformat()
    )


@app.get("/api/tasks", response_model=List[TaskResponse])
async def list_tasks(limit: int = 20):
    """获取任务列表"""
    tasks = task_manager.get_recent_tasks(limit)
    return [
        TaskResponse(
            id=t.id,
            topic=t.topic,
            module=t.module.value,
            status=t.status.value,
            progress=t.progress.to_dict() if t.progress else None,
            result=t.result.to_dict() if t.result else None,
            created_at=t.created_at.isoformat(),
            started_at=t.started_at.isoformat() if t.started_at else None,
            completed_at=t.completed_at.isoformat() if t.completed_at else None
        )
        for t in tasks
    ]


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str):
    """获取任务详情"""
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    return TaskResponse(
        id=task.id,
        topic=task.topic,
        module=task.module.value,
        status=task.status.value,
        progress=task.progress.to_dict() if task.progress else None,
        result=task.result.to_dict() if task.result else None,
        created_at=task.created_at.isoformat(),
        started_at=task.started_at.isoformat() if task.started_at else None,
        completed_at=task.completed_at.isoformat() if task.completed_at else None
    )


@app.post("/api/tasks/{task_id}/retry")
async def retry_task(task_id: str, background_tasks: BackgroundTasks):
    """重试失败的任务"""
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    
    success = await task_manager.retry_task(task_id)
    if not success:
        raise HTTPException(status_code=400, detail="无法重试该任务")
    
    # 重新执行
    background_tasks.add_task(
        execute_full_pipeline,
        task.id,
        task.topic,
        task.config.get("modules", ["article", "comic", "video"]),
        task.config.get("use_placeholder", True)
    )
    
    return {"message": "任务已重新提交"}


# ============================================================
# 内容浏览 API
# ============================================================

@app.get("/api/outputs")
async def list_outputs():
    """列出所有输出内容"""
    outputs = []
    
    if OUTPUTS_ROOT.exists():
        for date_dir in sorted(OUTPUTS_ROOT.iterdir(), reverse=True):
            if date_dir.is_dir():
                for topic_dir in date_dir.iterdir():
                    if topic_dir.is_dir():
                        manifest_path = None
                        modules = []
                        
                        for module_dir in topic_dir.iterdir():
                            if module_dir.is_dir():
                                modules.append(module_dir.name)
                                m_path = module_dir / "manifest.json"
                                if m_path.exists() and not manifest_path:
                                    manifest_path = m_path
                        
                        metadata = {}
                        if manifest_path:
                            with open(manifest_path) as f:
                                metadata = json.load(f)
                        
                        outputs.append({
                            "date": date_dir.name,
                            "topic": topic_dir.name,
                            "modules": modules,
                            "path": str(topic_dir),
                            "metadata": metadata
                        })
    
    return outputs


@app.get("/api/outputs/{date}/{topic}/{module}/files")
async def list_output_files(date: str, topic: str, module: str):
    """列出指定输出目录的文件"""
    output_dir = OUTPUTS_ROOT / date / topic / module
    
    if not output_dir.exists():
        raise HTTPException(status_code=404, detail="目录不存在")
    
    files = []
    for f in output_dir.iterdir():
        if f.is_file():
            files.append({
                "name": f.name,
                "size": f.stat().st_size,
                "url": f"/assets/{date}/{topic}/{module}/{f.name}"
            })
    
    return files


# ============================================================
# WebSocket 端点
# ============================================================

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket 实时日志推送"""
    await ws_manager.connect(websocket)
    
    try:
        # 发送初始状态
        await ws_manager.send_memory_update()
        
        # 发送最近的任务
        for task in task_manager.get_recent_tasks(5):
            await ws_manager.send_task_update(task)
        
        # 保持连接
        while True:
            try:
                # 接收心跳或命令
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=API.websocket_heartbeat
                )
                
                # 处理命令
                try:
                    cmd = json.loads(data)
                    if cmd.get("type") == "ping":
                        await websocket.send_json({"type": "pong"})
                    elif cmd.get("type") == "get_memory":
                        await ws_manager.send_memory_update()
                except json.JSONDecodeError:
                    pass
                    
            except asyncio.TimeoutError:
                # 发送心跳
                await websocket.send_json({"type": "heartbeat"})
                
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception as e:
        logger.error("WebSocket", f"连接错误: {e}")
        ws_manager.disconnect(websocket)


# ============================================================
# 启动事件
# ============================================================

@app.on_event("startup")
async def startup_event():
    """应用启动"""
    logger.info("API", "Media Empire API 启动中...")
    
    # 初始化任务管理器
    await task_manager.initialize()
    
    # 确保输出目录存在
    OUTPUTS_ROOT.mkdir(parents=True, exist_ok=True)
    
    logger.info("API", f"API 服务就绪，监听端口 {API.port}")


@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭"""
    logger.info("API", "Media Empire API 关闭中...")
    
    # 清理资源
    model_manager.unload_current_model()


# ============================================================
# 主入口
# ============================================================
if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host=API.host,
        port=API.port,
        reload=True,
        log_level="info"
    )
