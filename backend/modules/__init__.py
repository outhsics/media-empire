"""
Media Empire - AIGC 生成模块
"""

from .coordinator import (
    Coordinator,
    CoordinatorOutput,
    ArticlePlan,
    ComicPanel,
    ComicPlan,
    VideoSegment,
    VideoPlan,
    coordinator,
    create_content_plan,
    generate_article as coordinator_generate_article,
)

from .article_generator import (
    ArticleGenerator,
    ArticleMetadata,
    article_generator,
    generate_article,
)

from .comic_generator import (
    ComicGenerator,
    BubbleStyle,
    BubbleSynthesizer,
    comic_generator,
    get_comic_generator,
    generate_comic,
)

from .video_generator import (
    VideoGenerator,
    VideoConfig,
    VideoSynthesizer,
    video_generator,
    get_video_generator,
    generate_video,
)

__all__ = [
    # Coordinator
    'Coordinator', 'CoordinatorOutput', 'ArticlePlan',
    'ComicPanel', 'ComicPlan', 'VideoSegment', 'VideoPlan',
    'coordinator', 'create_content_plan',
    
    # Article
    'ArticleGenerator', 'ArticleMetadata',
    'article_generator', 'generate_article',
    
    # Comic
    'ComicGenerator', 'BubbleStyle', 'BubbleSynthesizer',
    'comic_generator', 'get_comic_generator', 'generate_comic',
    
    # Video
    'VideoGenerator', 'VideoConfig', 'VideoSynthesizer',
    'video_generator', 'get_video_generator', 'generate_video',
]
