"""Turning a stored Generation row into what callers see; shared by generating and the history."""

from datetime import datetime

from app.config import settings
from app.services.presets import build_download_filename


def build_public_image_url(image_path: str | None) -> str | None:
    if not image_path:
        return None
    return (
        f"{settings.SUPABASE_URL}/storage/v1/object/public/"
        f"{settings.STORAGE_BUCKET}/{image_path}"
    )


def as_datetime(value: str | datetime) -> datetime:
    """A row timestamp as a datetime: the database returns ISO strings."""
    return datetime.fromisoformat(value) if isinstance(value, str) else value


def download_filename(row: dict, brand_name: str) -> str | None:
    """The file name to download a succeeded Generation's image under, else None."""
    if not row.get("image_path") or not row.get("completed_at"):
        return None
    return build_download_filename(
        brand_name=brand_name,
        preset_identifier=row["platform_preset"],
        completed_at=as_datetime(row["completed_at"]),
    )


def generation_fields(row: dict) -> dict:
    """The fields every Generation response model shares, taken from a row."""
    return {
        "id": row["id"],
        "prompt": row["prompt"],
        "provider": row["provider"],
        "model": row["model"],
        "kind": row["kind"],
        "platform_preset": row["platform_preset"],
        "width": row["width"],
        "height": row["height"],
        "logo_mode": row["logo_mode"],
        "status": row["status"],
        "image_url": build_public_image_url(row.get("image_path")),
        "video_url": None,  # nothing makes a video yet, so there is no stored clip to link to
        "cost_estimate_usd": row.get("cost_estimate_usd"),
        "error_code": row.get("error_code"),
        "error_message": row.get("error_message"),
        "created_at": row["created_at"],
        "completed_at": row.get("completed_at"),
    }
