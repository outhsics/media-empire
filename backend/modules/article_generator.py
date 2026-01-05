"""
Media Empire - 深度文章生成模块
生成 SEO 优化、排版精美的 Markdown 技术文章
"""

import asyncio
from pathlib import Path
from datetime import datetime
from typing import Optional
from dataclasses import dataclass
import json
import re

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
    task_manager,
    TaskStatus,
)
from modules.coordinator import (
    coordinator,
    ArticlePlan,
    CoordinatorOutput,
)


# ============================================================
# 文章元数据
# ============================================================
@dataclass
class ArticleMetadata:
    """文章元数据"""
    title: str
    slug: str
    keywords: list
    meta_description: str
    word_count: int
    reading_time_minutes: int
    created_at: str
    
    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "slug": self.slug,
            "keywords": self.keywords,
            "meta_description": self.meta_description,
            "word_count": self.word_count,
            "reading_time_minutes": self.reading_time_minutes,
            "created_at": self.created_at
        }
    
    def to_frontmatter(self) -> str:
        """生成 YAML frontmatter"""
        keywords_str = ", ".join(self.keywords)
        return f"""---
title: "{self.title}"
slug: "{self.slug}"
keywords: [{keywords_str}]
description: "{self.meta_description}"
date: "{self.created_at}"
reading_time: {self.reading_time_minutes} min
---
"""


# ============================================================
# 文章生成器
# ============================================================
class ArticleGenerator:
    """
    深度文章生成器
    
    功能:
    1. 调用 Coordinator 生成文章内容
    2. SEO 优化处理
    3. Markdown 格式化
    4. 元数据生成
    """
    
    def __init__(self):
        self._coordinator = coordinator
    
    @log_execution("ArticleGenerator")
    async def generate(
        self,
        topic: str,
        task_id: Optional[str] = None,
        plan: Optional[CoordinatorOutput] = None
    ) -> tuple[Path, ArticleMetadata]:
        """
        生成完整文章
        
        Args:
            topic: 热点话题
            task_id: 任务ID（用于进度更新）
            plan: 可选的预生成计划
            
        Returns:
            tuple: (文章文件路径, 元数据)
        """
        logger.info("ArticleGenerator", f"开始生成文章: {topic}")
        
        # 更新进度
        if task_id:
            await task_manager.update_progress(
                task_id, "article", 1, 5, "正在规划文章结构..."
            )
        
        # 1. 获取或生成计划
        if plan is None:
            plan = await self._coordinator.generate_plan(topic)
        
        article_plan = plan.article
        
        if task_id:
            await task_manager.update_progress(
                task_id, "article", 2, 5, "正在撰写文章内容..."
            )
        
        # 2. 生成文章内容
        content = await self._coordinator.generate_article_content(
            article_plan, topic
        )
        
        if task_id:
            await task_manager.update_progress(
                task_id, "article", 3, 5, "正在优化SEO..."
            )
        
        # 3. SEO 优化
        optimized_content = self._optimize_seo(content, article_plan)
        
        if task_id:
            await task_manager.update_progress(
                task_id, "article", 4, 5, "正在生成元数据..."
            )
        
        # 4. 生成元数据
        metadata = self._generate_metadata(
            optimized_content, 
            article_plan,
            topic
        )
        
        # 5. 添加 frontmatter
        final_content = metadata.to_frontmatter() + "\n" + optimized_content
        
        if task_id:
            await task_manager.update_progress(
                task_id, "article", 5, 5, "正在保存文件..."
            )
        
        # 6. 保存文件
        slug = slugify(topic)
        if task_id:
             # task_id[:8] may be enough, but full is safer for unique
             slug = f"{slug}_{task_id}"
             
        output_dir = get_output_dir(slug, "article")
        # 统一使用 article.md 以避免中文路径问题
        article_path = output_dir / "article.md"
        
        with open(article_path, "w", encoding="utf-8") as f:
            f.write(final_content)
        
        # 7. 创建 manifest
        create_manifest(output_dir, {
            "module": "article",
            "topic": topic,
            "metadata": metadata.to_dict(),
            "files": [str(article_path)]
        })
        
        logger.info("ArticleGenerator", f"文章生成完成: {article_path}")
        
        return article_path, metadata
    
    def _optimize_seo(self, content: str, plan: ArticlePlan) -> str:
        """
        SEO 优化处理
        
        1. 确保标题层级正确
        2. 添加关键词密度检查
        3. 优化图片 alt 标签
        4. 添加内部链接占位符
        """
        lines = content.split('\n')
        optimized_lines = []
        
        # 确保第一个标题是 H1
        found_h1 = False
        for line in lines:
            # 检查是否是标题
            if line.startswith('#'):
                if not found_h1:
                    # 第一个标题强制为 H1
                    line = '# ' + line.lstrip('#').strip()
                    found_h1 = True
                else:
                    # 后续标题至少是 H2
                    if line.startswith('# ') and not line.startswith('## '):
                        line = '#' + line
            
            optimized_lines.append(line)
        
        optimized_content = '\n'.join(optimized_lines)
        
        # 添加关键词相关内容
        keywords_section = self._generate_keywords_section(plan.keywords)
        
        # 在文章末尾添加相关阅读
        related_section = self._generate_related_section(plan.keywords)
        
        return optimized_content + "\n\n" + keywords_section + "\n\n" + related_section
    
    def _generate_keywords_section(self, keywords: list) -> str:
        """生成关键词标签区域"""
        tags = " ".join([f"`{kw}`" for kw in keywords[:5]])
        return f"""---

**标签**: {tags}"""
    
    def _generate_related_section(self, keywords: list) -> str:
        """生成相关阅读区域"""
        return """
## 延伸阅读

> 💡 本文由 Media Empire AI 内容工厂自动生成
> 
> 如需了解更多相关内容，请关注我们的后续更新。
"""
    
    def _generate_metadata(
        self, 
        content: str, 
        plan: ArticlePlan,
        topic: str
    ) -> ArticleMetadata:
        """生成文章元数据"""
        # 计算字数（中文按字符计算）
        # 移除 Markdown 标记
        clean_content = re.sub(r'[#*`\[\]()>-]', '', content)
        word_count = len(clean_content.replace(' ', '').replace('\n', ''))
        
        # 估算阅读时间（中文约 400 字/分钟）
        reading_time = max(1, word_count // 400)
        
        # 生成 slug
        slug = slugify(plan.title) or slugify(topic)
        
        return ArticleMetadata(
            title=plan.title,
            slug=slug,
            keywords=plan.keywords,
            meta_description=plan.meta_description[:160],
            word_count=word_count,
            reading_time_minutes=reading_time,
            created_at=datetime.now().isoformat()
        )
    
    async def generate_from_plan(
        self,
        plan: CoordinatorOutput,
        task_id: Optional[str] = None
    ) -> tuple[Path, ArticleMetadata]:
        """从现有计划生成文章"""
        return await self.generate(
            topic=plan.topic,
            task_id=task_id,
            plan=plan
        )


# ============================================================
# 全局实例
# ============================================================
article_generator = ArticleGenerator()


# ============================================================
# 便捷函数
# ============================================================
async def generate_article(
    topic: str,
    task_id: Optional[str] = None,
    plan: Optional[CoordinatorOutput] = None
) -> tuple[Path, ArticleMetadata]:
    """生成深度文章"""
    return await article_generator.generate(topic, task_id, plan)
