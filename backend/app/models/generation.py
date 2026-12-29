from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ProviderEnum(str, Enum):
    openai = "openai"
    gemini = "gemini"


class LogoModeEnum(str, Enum):
    none = "none"
    prompt = "prompt"
    watermark = "watermark"
    both = "both"


class GenerationStatusEnum(str, Enum):
    pending = "pending"
    processing = "processing"
    succeeded = "succeeded"
    failed = "failed"


class GenerationSourceEnum(str, Enum):
    """Where a Generation was started: in the web app or by an Agent."""

    web = "web"
    agent = "agent"


class GenerationKindEnum(str, Enum):
    """What a Generation makes."""

    image = "image"
    video = "video"


class ImagePresetEnum(str, Enum):
    """The Platform Presets an image Generation can use."""

    instagram_post = "instagram_post"
    instagram_story = "instagram_story"
    instagram_reel_cover = "instagram_reel_cover"
    facebook_post = "facebook_post"
    facebook_cover = "facebook_cover"
    facebook_story = "facebook_story"
    twitter_post = "twitter_post"
    twitter_header = "twitter_header"
    linkedin_post = "linkedin_post"
    linkedin_banner = "linkedin_banner"
    tiktok_video_cover = "tiktok_video_cover"
    youtube_thumbnail = "youtube_thumbnail"
    youtube_banner = "youtube_banner"


class VideoPresetEnum(str, Enum):
    """The Platform Presets a video Generation can use.

    The two Stories end in ``_video`` because the image Stories have the plain ids.
    """

    instagram_reel = "instagram_reel"
    instagram_story_video = "instagram_story_video"
    tiktok_video = "tiktok_video"
    youtube_short = "youtube_short"
    facebook_story_video = "facebook_story_video"
    youtube_video = "youtube_video"
    facebook_video = "facebook_video"
    linkedin_video = "linkedin_video"
    x_video = "x_video"


PlatformPresetEnum = ImagePresetEnum | VideoPresetEnum


class PlatformPresetOption(BaseModel):
    id: PlatformPresetEnum
    name: str
    width: int
    height: int
    kind: GenerationKindEnum


class VideoLengthOption(BaseModel):
    seconds: int
    cost_estimate_usd: float = Field(
        description="What a video this long should add to the User's own Gemini bill, in US dollars."
    )


class GenerationOptions(BaseModel):
    """What a Generation can be made with; the same for every Brand."""

    presets: list[PlatformPresetOption]
    video_lengths: list[VideoLengthOption]


class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=4000)
    provider: ProviderEnum
    platform_preset: ImagePresetEnum
    logo_mode: LogoModeEnum = LogoModeEnum.none

    @field_validator("prompt")
    @classmethod
    def strip_prompt(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Prompt must be at least 3 characters after trimming")
        if len(v) > 4000:
            raise ValueError("Prompt must be at most 4000 characters after trimming")
        return v


class GenerationResponse(BaseModel):
    id: str
    prompt: str
    provider: ProviderEnum
    model: str
    kind: GenerationKindEnum
    platform_preset: PlatformPresetEnum
    width: int
    height: int
    logo_mode: LogoModeEnum
    status: GenerationStatusEnum
    image_url: str | None
    video_url: str | None
    cost_estimate_usd: float | None
    download_filename: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class GenerationHistoryStatusEnum(str, Enum):
    succeeded = "succeeded"
    failed = "failed"


class GenerationHistoryItem(BaseModel):
    id: str
    prompt_excerpt: str
    provider: ProviderEnum
    model: str
    kind: GenerationKindEnum
    platform_preset: PlatformPresetEnum
    width: int
    height: int
    logo_mode: LogoModeEnum
    status: GenerationHistoryStatusEnum
    image_url: str | None
    video_url: str | None
    cost_estimate_usd: float | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class GenerationHistoryPage(BaseModel):
    items: list[GenerationHistoryItem]
    next_cursor: str | None
    page_size: Literal[24]


class GenerationDetailResponse(BaseModel):
    id: str
    prompt: str
    provider: ProviderEnum
    model: str
    kind: GenerationKindEnum
    platform_preset: PlatformPresetEnum
    width: int
    height: int
    logo_mode: LogoModeEnum
    status: GenerationHistoryStatusEnum
    provider_request_id: str | None
    image_url: str | None
    video_url: str | None
    cost_estimate_usd: float | None
    download_filename: str | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None


class AgentGeneration(BaseModel):
    """A Generation as an Agent sees it, in any status."""

    id: str
    brand_id: str
    status: GenerationStatusEnum
    prompt: str
    provider: ProviderEnum
    model: str
    kind: GenerationKindEnum
    platform_preset: PlatformPresetEnum
    width: int
    height: int
    logo_mode: LogoModeEnum
    image_url: str | None
    video_url: str | None
    cost_estimate_usd: float | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    completed_at: datetime | None
