"""
Media Empire - DeepSeek Coordinator
任务编排核心：调用 LLM API 生成统一 JSON 任务包

输出结构:
{
    "topic": "原始话题",
    "article": {
        "title": "SEO优化标题",
        "outline": ["章节1", "章节2", ...],
        "keywords": ["关键词1", "关键词2", ...],
        "meta_description": "SEO描述"
    },
    "comic": {
        "style": "视觉风格描述",
        "panels": [
            {
                "scene": "场景描述",
                "prompt": "Flux.1 生成提示词",
                "dialogue": "角色对话/旁白",
                "emotion": "情绪标签"
            },
            ...
        ]
    },
    "video": {
        "script": "完整配音文稿",
        "segments": [
            {
                "text": "配音片段",
                "panel_index": 0,
                "duration_hint": 3.0
            },
            ...
        ],
        "bgm_style": "背景音乐风格建议"
    }
}
"""

import json
import asyncio
from typing import Optional, Dict, Any
from dataclasses import dataclass
import httpx
from openai import AsyncOpenAI

import sys
sys.path.insert(0, str(__file__).rsplit('/', 2)[0])

from core import (
    logger, 
    log_execution, 
    retry_on_failure,
    MODELS,
    get_deepseek_api_key,
    get_openai_api_key,
    get_gemini_api_key,
)


# ============================================================
# Coordinator 输出数据结构
# ============================================================
@dataclass
class ArticlePlan:
    """文章规划"""
    title: str
    outline: list
    keywords: list
    meta_description: str
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ArticlePlan':
        return cls(
            title=data.get("title", ""),
            outline=data.get("outline", []),
            keywords=data.get("keywords", []),
            meta_description=data.get("meta_description", "")
        )


@dataclass
class ComicPanel:
    """漫画分镜"""
    scene: str
    prompt: str
    dialogue: str
    emotion: str
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ComicPanel':
        return cls(
            scene=data.get("scene", ""),
            prompt=data.get("prompt", ""),
            dialogue=data.get("dialogue", ""),
            emotion=data.get("emotion", "neutral")
        )


@dataclass
class ComicPlan:
    """漫画规划"""
    style: str
    panels: list  # List[ComicPanel]
    
    @classmethod
    def from_dict(cls, data: dict) -> 'ComicPlan':
        panels = [ComicPanel.from_dict(p) for p in data.get("panels", [])]
        return cls(
            style=data.get("style", ""),
            panels=panels
        )


@dataclass
class VideoSegment:
    """视频片段"""
    text: str
    panel_index: int
    duration_hint: float
    
    @classmethod
    def from_dict(cls, data: dict) -> 'VideoSegment':
        return cls(
            text=data.get("text", ""),
            panel_index=data.get("panel_index", 0),
            duration_hint=data.get("duration_hint", 3.0)
        )


@dataclass
class VideoPlan:
    """视频规划"""
    script: str
    segments: list  # List[VideoSegment]
    bgm_style: str
    
    @classmethod
    def from_dict(cls, data: dict) -> 'VideoPlan':
        segments = [VideoSegment.from_dict(s) for s in data.get("segments", [])]
        return cls(
            script=data.get("script", ""),
            segments=segments,
            bgm_style=data.get("bgm_style", "")
        )


@dataclass
class CoordinatorOutput:
    """Coordinator 完整输出"""
    topic: str
    article: ArticlePlan
    comic: ComicPlan
    video: VideoPlan
    raw_response: dict
    
    @classmethod
    def from_dict(cls, data: dict) -> 'CoordinatorOutput':
        return cls(
            topic=data.get("topic", ""),
            article=ArticlePlan.from_dict(data.get("article", {})),
            comic=ComicPlan.from_dict(data.get("comic", {})),
            video=VideoPlan.from_dict(data.get("video", {})),
            raw_response=data
        )
    
    def to_dict(self) -> dict:
        return self.raw_response


# ============================================================
# System Prompt
# ============================================================
COORDINATOR_SYSTEM_PROMPT = """你是 Media Empire 的内容策划专家。根据用户提供的热点话题，你需要生成一个完整的内容生产计划，包含三个模块：

## 1. 深度文章模块 (article)
- title: SEO优化的吸引人标题（包含核心关键词）
- outline: 文章大纲，4-6个章节标题
- keywords: 5-8个SEO关键词
- meta_description: 160字符以内的SEO描述

## 2. 漫画分镜模块 (comic)
- style: 统一的视觉风格描述（如"赛博朋克风格，霓虹灯光，高对比度"）
- panels: 4个分镜，每个包含：
  - scene: 场景描述（中文）
  - prompt: Flux.1图像生成提示词（英文，详细描述画面构图、光影、风格）
  - dialogue: 角色对话或旁白（中文，简短有力，适合气泡展示）
  - emotion: 情绪标签（happy/sad/angry/surprised/neutral/excited）

## 3. 视频配音模块 (video)
- script: 完整的配音文稿（中文，口语化，适合TTS朗读）
- segments: 配音片段数组，与漫画分镜对应：
  - text: 该片段的配音文本
  - panel_index: 对应的分镜索引（0-3）
  - duration_hint: 建议时长（秒）
- bgm_style: 背景音乐风格建议

## 输出要求
1. 必须输出有效的JSON格式
2. 所有中文内容使用简体中文
3. Flux.1 prompt 必须是英文，包含详细的画面描述
4. 内容要有趣、有深度、适合社交媒体传播
5. 漫画对话要简洁，每句不超过20个字"""


# ============================================================
# Coordinator 类
# ============================================================
class Coordinator:
    """
    DeepSeek Coordinator
    负责调用 LLM API 生成统一任务包
    """
    
    def __init__(self):
        self._client: Optional[AsyncOpenAI] = None
        self._model = MODELS.deepseek_model
        self._initialized = False
    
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
            logger.info("Coordinator", "使用 DeepSeek API")
        
        # 其次检查 Gemini API
        elif (gemini_key := get_gemini_api_key()):
            self._client = AsyncOpenAI(
                api_key=gemini_key,
                base_url=MODELS.gemini_base_url
            )
            self._model = MODELS.gemini_model
            logger.info("Coordinator", "使用 Gemini API")

        else:
            # 回退到 OpenAI 兼容 API
            openai_key = get_openai_api_key()
            if openai_key:
                self._client = AsyncOpenAI()  # 使用环境变量配置
                self._model = "gpt-4.1-mini"
                logger.info("Coordinator", "使用 OpenAI 兼容 API")
            else:
                raise ValueError("未配置 DEEPSEEK_API_KEY, GEMINI_API_KEY 或 OPENAI_API_KEY")
        
        self._initialized = True
    
    @retry_on_failure(max_retries=3, delay=2.0, module="Coordinator")
    @log_execution("Coordinator")
    async def generate_plan(self, topic: str) -> CoordinatorOutput:
        """
        生成内容生产计划
        
        Args:
            topic: 热点话题
            
        Returns:
            CoordinatorOutput: 完整的任务规划
        """
        await self.initialize()
        
        logger.info("Coordinator", f"开始规划话题: {topic}")
        
        user_prompt = f"""请为以下热点话题生成完整的内容生产计划：

话题：{topic}

请直接输出JSON格式的规划结果，不要包含任何其他文字说明。"""

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": COORDINATOR_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=4000,
                response_format={"type": "json_object"}
            )
            
            content = response.choices[0].message.content
            logger.debug("Coordinator", f"API 响应长度: {len(content)}")
            
            # 解析 JSON
            try:
                data = json.loads(content)
            except json.JSONDecodeError as e:
                logger.error("Coordinator", f"JSON 解析失败: {e}")
                # 尝试提取 JSON
                import re
                json_match = re.search(r'\{[\s\S]*\}', content)
                if json_match:
                    data = json.loads(json_match.group())
                else:
                    raise
            
            # 添加原始话题
            data["topic"] = topic
            
            # 验证必要字段
            self._validate_output(data)
            
            output = CoordinatorOutput.from_dict(data)
            logger.info("Coordinator", f"规划完成: {len(output.comic.panels)} 个分镜")
            
            return output
            
        except Exception as e:
            logger.error("Coordinator", f"生成失败: {str(e)}")
            raise
    
    def _validate_output(self, data: dict):
        """验证输出结构"""
        required_keys = ["article", "comic", "video"]
        for key in required_keys:
            if key not in data:
                raise ValueError(f"缺少必要字段: {key}")
        
        # 验证漫画分镜
        comic = data.get("comic", {})
        panels = comic.get("panels", [])
        if len(panels) < 4:
            logger.warning("Coordinator", f"分镜数量不足: {len(panels)}/4")
            # 补充空分镜
            while len(panels) < 4:
                panels.append({
                    "scene": "待补充",
                    "prompt": "placeholder scene",
                    "dialogue": "",
                    "emotion": "neutral"
                })
            comic["panels"] = panels
        
        # 验证视频片段
        video = data.get("video", {})
        segments = video.get("segments", [])
        if len(segments) < 4:
            logger.warning("Coordinator", f"视频片段不足: {len(segments)}/4")
    
    async def generate_article_content(
        self, 
        plan: ArticlePlan, 
        topic: str
    ) -> str:
        """
        根据大纲生成完整文章
        
        Args:
            plan: 文章规划
            topic: 原始话题
            
        Returns:
            str: Markdown 格式的完整文章
        """
        await self.initialize()
        
        logger.info("Coordinator", f"开始生成文章: {plan.title}")
        
        outline_text = "\n".join([f"- {item}" for item in plan.outline])
        keywords_text = ", ".join(plan.keywords)
        
        prompt = f"""请根据以下大纲撰写一篇深度技术文章：

标题：{plan.title}
话题：{topic}
关键词：{keywords_text}

大纲：
{outline_text}

要求：
1. 使用 Markdown 格式
2. 每个章节 300-500 字
3. 包含代码示例（如适用）
4. 语言专业但易懂
5. 自然融入关键词，优化SEO
6. 结尾包含总结和展望

请直接输出文章内容，不要包含其他说明。"""

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": "你是一位资深技术作家，擅长撰写深度技术文章。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=4000
            )
            
            content = response.choices[0].message.content
            logger.info("Coordinator", f"文章生成完成: {len(content)} 字符")
            
            return content
            
        except Exception as e:
            logger.error("Coordinator", f"文章生成失败: {str(e)}")
            raise


# ============================================================
# 全局实例
# ============================================================
coordinator = Coordinator()


# ============================================================
# 便捷函数
# ============================================================
async def create_content_plan(topic: str) -> CoordinatorOutput:
    """创建内容生产计划"""
    return await coordinator.generate_plan(topic)


async def generate_article(plan: ArticlePlan, topic: str) -> str:
    """生成完整文章"""
    return await coordinator.generate_article_content(plan, topic)
