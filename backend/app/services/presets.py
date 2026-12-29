import re
import unicodedata
from datetime import UTC, datetime
from typing import NamedTuple

from app.models.generation import (
    GenerationKindEnum,
    GenerationOptions,
    PlatformPresetOption,
    VideoLengthOption,
)


class PresetSpec(NamedTuple):
    width: int
    height: int
    label: str
    kind: GenerationKindEnum


# Each Platform Preset is for images or for videos, never both. The database check
# chk_generations_preset_kind (migration 00020) lists the video ones too.
PLATFORM_PRESETS: dict[str, PresetSpec] = {
    "instagram_post":        PresetSpec(1080, 1080, "Instagram Post", GenerationKindEnum.image),
    "instagram_story":       PresetSpec(1080, 1920, "Instagram Story", GenerationKindEnum.image),
    "instagram_reel_cover":  PresetSpec(1080, 1920, "Instagram Reel Cover", GenerationKindEnum.image),
    "facebook_post":         PresetSpec(1200,  630, "Facebook Post", GenerationKindEnum.image),
    "facebook_cover":        PresetSpec( 820,  312, "Facebook Cover", GenerationKindEnum.image),
    "facebook_story":        PresetSpec(1080, 1920, "Facebook Story", GenerationKindEnum.image),
    "twitter_post":          PresetSpec(1200,  675, "Twitter Post", GenerationKindEnum.image),
    "twitter_header":        PresetSpec(1500,  500, "Twitter Header", GenerationKindEnum.image),
    "linkedin_post":         PresetSpec(1200,  627, "LinkedIn Post", GenerationKindEnum.image),
    "linkedin_banner":       PresetSpec(1584,  396, "LinkedIn Banner", GenerationKindEnum.image),
    "tiktok_video_cover":    PresetSpec(1080, 1920, "TikTok Video Cover", GenerationKindEnum.image),
    "youtube_thumbnail":     PresetSpec(1280,  720, "YouTube Thumbnail", GenerationKindEnum.image),
    "youtube_banner":        PresetSpec(2560, 1440, "YouTube Banner", GenerationKindEnum.image),
    "instagram_reel":        PresetSpec( 720, 1280, "Instagram Reel", GenerationKindEnum.video),
    "instagram_story_video": PresetSpec( 720, 1280, "Instagram Story", GenerationKindEnum.video),
    "tiktok_video":          PresetSpec( 720, 1280, "TikTok Video", GenerationKindEnum.video),
    "youtube_short":         PresetSpec( 720, 1280, "YouTube Short", GenerationKindEnum.video),
    "facebook_story_video":  PresetSpec( 720, 1280, "Facebook Story", GenerationKindEnum.video),
    "youtube_video":         PresetSpec(1280,  720, "YouTube Video", GenerationKindEnum.video),
    "facebook_video":        PresetSpec(1280,  720, "Facebook Video", GenerationKindEnum.video),
    "linkedin_video":        PresetSpec(1280,  720, "LinkedIn Video", GenerationKindEnum.video),
    "x_video":               PresetSpec(1280,  720, "X Video", GenerationKindEnum.video),
}

PRESET_TO_ASPECT_RATIO: dict[str, str] = {
    "instagram_post":       "1:1",
    "instagram_story":      "9:16",
    "instagram_reel_cover": "9:16",
    "facebook_story":       "9:16",
    "tiktok_video_cover":   "9:16",
    "facebook_post":        "16:9",
    "twitter_post":         "16:9",
    "linkedin_post":        "16:9",
    "youtube_thumbnail":    "16:9",
    "twitter_header":       "16:9",
    "facebook_cover":       "16:9",
    "linkedin_banner":      "16:9",
    "youtube_banner":       "16:9",
    "instagram_reel":       "9:16",
    "instagram_story_video": "9:16",
    "tiktok_video":         "9:16",
    "youtube_short":        "9:16",
    "facebook_story_video": "9:16",
    "youtube_video":        "16:9",
    "facebook_video":       "16:9",
    "linkedin_video":       "16:9",
    "x_video":              "16:9",
}

MODEL_FOR_PROVIDER: dict[str, str] = {
    "openai": "gpt-image-2",
    "gemini": "gemini-3-pro-image",
}

# The video model and its price change together: Google bills $12 per 1M video output
# tokens, and a 720p clip is 5,792 tokens a second.
VIDEO_MODEL = "gemini-omni-1.2-flash"
VIDEO_PRICE_PER_SECOND_USD = 0.0695
VIDEO_LENGTHS_SECONDS = (4, 8, 12)

_HYPHEN_RUNS = re.compile(r"-+")


def video_cost_estimate_usd(length_seconds: int) -> float:
    """The Cost Estimate of a video: what it should add to the User's own Gemini bill."""
    return round(length_seconds * VIDEO_PRICE_PER_SECOND_USD, 2)


def generation_options() -> GenerationOptions:
    """Every Platform Preset, and the video lengths with their Cost Estimates."""
    return GenerationOptions(
        presets=[
            PlatformPresetOption(
                id=preset_id,
                name=spec.label,
                width=spec.width,
                height=spec.height,
                kind=spec.kind,
            )
            for preset_id, spec in PLATFORM_PRESETS.items()
        ],
        video_lengths=[
            VideoLengthOption(seconds=seconds, cost_estimate_usd=video_cost_estimate_usd(seconds))
            for seconds in VIDEO_LENGTHS_SECONDS
        ],
    )


def _is_name_char(char: str) -> bool:
    # Letters and digits in any script, plus combining marks such as Arabic harakat.
    return char.isalnum() or unicodedata.category(char).startswith("M")


def sanitize_brand_name(raw: str) -> str:
    normalized = unicodedata.normalize("NFC", raw).lower()
    replaced = "".join(c if _is_name_char(c) else "-" for c in normalized)
    cleaned = _HYPHEN_RUNS.sub("-", replaced).strip("-")
    if not cleaned:
        return "brand"
    truncated = cleaned[:40].rstrip("-")
    return truncated or "brand"


def build_download_filename(
    brand_name: str, preset_identifier: str, completed_at: datetime
) -> str:
    ts = completed_at.astimezone(UTC).strftime("%Y%m%d-%H%M%S")
    return f"{sanitize_brand_name(brand_name)}-{preset_identifier}-{ts}.png"
