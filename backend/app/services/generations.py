"""Generations: making a Brand's images, on the web and for Agents.

Every operation that a User calls takes the signed-in User's internal id; another
User's Brand or Generation is reported as not found. Browsing and deleting past
Generations lives in ``generation_history``.

Generating is split in two so that it can run in the background:
``start_generation`` checks the request and stores a ``pending`` Generation, and
``run_generation`` calls the image provider and stores the outcome. The web app
runs both in one request through ``generate``; an Agent starts one with
``start_agent_generation`` and fetches it later with ``get_agent_generation``.
A Generation that never finishes is recorded as failed by the stale rule
(``STALE_AFTER``).
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from supabase import Client

from app.config import settings
from app.core.vault import read_secret
from app.models.generation import (
    AgentGeneration,
    GenerateRequest,
    GenerationResponse,
    GenerationSourceEnum,
    GenerationStatusEnum,
    LogoModeEnum,
)
from app.services.brands import get_owned_brand_row
from app.services.error_mapping import classify_provider_error
from app.services.errors import (
    InternalError,
    LimitReachedError,
    NotFoundError,
    ServiceError,
    UpstreamError,
    ValidationError,
)
from app.services.generation_rows import (
    as_datetime,
    download_filename,
    generation_fields,
)
from app.services.postprocess import downscale_preview, resize_to_preset
from app.services.presets import (
    MODEL_FOR_PROVIDER,
    PLATFORM_PRESETS,
    PRESET_TO_ASPECT_RATIO,
)
from app.services.prompt_composer import (
    BrandContext,
    build_platform_context,
    compose_full_prompt,
)
from app.services.providers.base import ProviderError, ProviderResult
from app.services.providers.gemini_image import gemini_generate
from app.services.providers.openai_image import openai_generate
from app.services.watermark import apply_watermark

logger = logging.getLogger(__name__)

PROVIDER_TIMEOUT_SECONDS = 120.0

_CRASH_MESSAGE = "Something went wrong. Please try again."

# A Generation still pending or processing this long after it was created is
# treated as failed: its background run died (for example in a server restart).
STALE_AFTER = timedelta(minutes=10)

_RUNNING_STATUSES = (GenerationStatusEnum.pending.value, GenerationStatusEnum.processing.value)

_WATERMARK_MODES = (LogoModeEnum.watermark.value, LogoModeEnum.both.value)


def _generation_response(row: dict, brand_name: str) -> GenerationResponse:
    return GenerationResponse(
        **generation_fields(row), download_filename=download_filename(row, brand_name)
    )


# -- generating ---------------------------------------------------------------


def _active_key(client: Client, brand_id: UUID | str, provider: str) -> dict:
    result = (
        client.table("provider_keys")
        .select("*")
        .eq("brand_id", str(brand_id))
        .eq("provider", provider)
        .eq("is_active", True)
        .maybe_single()
        .execute()
    )
    if result is None or result.data is None:
        raise ValidationError(
            "NO_ACTIVE_KEY",
            f"No active {provider} key for this brand. Add or activate a key on the Keys page.",
        )
    return result.data


def _brand_context(client: Client, brand_id: UUID | str, brand_name: str) -> BrandContext | None:
    """The Brand Kit answers to compose into the prompt, or None unless the Kit is complete."""
    result = (
        client.table("brand_kits")
        .select("tagline, tone, audience, colors, avoid_words, status")
        .eq("brand_id", str(brand_id))
        .maybe_single()
        .execute()
    )
    if result is None or result.data is None:
        return None
    row = result.data
    if row.get("status") != "complete":
        return None
    return BrandContext(
        name=brand_name,
        tagline=row.get("tagline"),
        tone=row.get("tone"),
        audience=row.get("audience"),
        colors=row.get("colors") or [],
        avoid_words=row.get("avoid_words"),
    )


def _check_request(
    client: Client, user_id: str, brand_id: UUID | str, request: GenerateRequest
) -> None:
    brand = get_owned_brand_row(client, user_id, brand_id)
    if request.logo_mode.value in _WATERMARK_MODES and not brand.get("logo_path"):
        raise ValidationError(
            "LOGO_REQUIRED",
            "This logo mode requires an uploaded brand logo. Please upload a logo on the Settings page.",
        )
    _active_key(client, brand_id, request.provider.value)


def _pending_values(brand_id: UUID | str, request: GenerateRequest) -> dict:
    preset = PLATFORM_PRESETS[request.platform_preset.value]
    return {
        "id": str(uuid4()),
        "brand_id": str(brand_id),
        "prompt": request.prompt,
        "provider": request.provider.value,
        "model": MODEL_FOR_PROVIDER[request.provider.value],
        "platform_preset": request.platform_preset.value,
        "width": preset.width,
        "height": preset.height,
        "logo_mode": request.logo_mode.value,
    }


def _log_started(row: dict) -> None:
    logger.info(
        "generate start generation_id=%s brand_id=%s provider=%s preset=%s logo_mode=%s source=%s",
        row["id"], row["brand_id"], row["provider"], row["platform_preset"], row["logo_mode"],
        row.get("source"),
    )


def start_generation(
    client: Client, user_id: str, brand_id: UUID | str, request: GenerateRequest
) -> dict:
    """Check the request and store it as a ``pending`` web Generation; return its row.

    Raises NotFoundError for a Brand the User doesn't own, and ValidationError
    (LOGO_REQUIRED, NO_ACTIVE_KEY) when the Brand can't make this Generation.
    """
    _check_request(client, user_id, brand_id, request)
    values = {
        **_pending_values(brand_id, request),
        "status": GenerationStatusEnum.pending.value,
        "source": GenerationSourceEnum.web.value,
    }
    row = client.table("generations").insert(values).execute().data[0]
    _log_started(row)
    return row


async def _call_provider(row: dict, api_key: str, prompt: str) -> ProviderResult:
    try:
        if row["provider"] == "openai":
            return await asyncio.wait_for(
                openai_generate(
                    api_key=api_key,
                    prompt=prompt,
                    width=row["width"],
                    height=row["height"],
                    model=row["model"],
                ),
                timeout=PROVIDER_TIMEOUT_SECONDS,
            )
        return await asyncio.wait_for(
            asyncio.to_thread(
                gemini_generate,
                api_key=api_key,
                prompt=prompt,
                aspect_ratio=PRESET_TO_ASPECT_RATIO[row["platform_preset"]],
                model=row["model"],
            ),
            timeout=PROVIDER_TIMEOUT_SECONDS,
        )
    except TimeoutError as exc:
        raise ProviderError(
            "TIMEOUT", "The request took too long to complete. Please try again."
        ) from exc
    except ProviderError:
        raise
    except Exception as exc:
        code, user_msg = classify_provider_error(exc)
        raise ProviderError(code, user_msg) from exc


def _mark_failed(client: Client, generation_id: str, code: str, message: str) -> None:
    client.table("generations").update(
        {
            "status": GenerationStatusEnum.failed.value,
            "error_code": code,
            "error_message": (message or "")[:1000],
            "completed_at": datetime.now(UTC).isoformat(),
        }
    ).eq("id", generation_id).execute()


def _mark_key_used(client: Client, key_id: str, now_iso: str) -> None:
    try:
        client.table("provider_keys").update({"last_used_at": now_iso}).eq("id", key_id).execute()
    except Exception:
        logger.warning("Failed to update last_used_at for key %s (non-critical)", key_id, exc_info=True)


async def _make_image(client: Client, row: dict, brand: dict) -> dict:
    generation_id = row["id"]
    brand_id = row["brand_id"]
    client.table("generations").update(
        {"status": GenerationStatusEnum.processing.value}
    ).eq("id", generation_id).execute()

    key = _active_key(client, brand_id, row["provider"])
    brand_has_logo = bool(brand.get("logo_path"))
    prompt = compose_full_prompt(
        user_prompt=row["prompt"],
        brand_context=_brand_context(client, brand_id, brand["name"]),
        platform=build_platform_context(
            preset_id=row["platform_preset"],
            width=row["width"],
            height=row["height"],
            aspect_ratio=PRESET_TO_ASPECT_RATIO[row["platform_preset"]],
        ),
        logo_mode=row["logo_mode"],
        brand_has_logo=brand_has_logo,
    )
    result = await _call_provider(row, read_secret(key["vault_secret_id"]), prompt)

    image_bytes = resize_to_preset(result.image_bytes, row["width"], row["height"])
    bucket = client.storage.from_(settings.STORAGE_BUCKET)
    if row["logo_mode"] in _WATERMARK_MODES and brand_has_logo:
        image_bytes = apply_watermark(image_bytes, bucket.download(brand["logo_path"]))

    image_path = f"brands/{brand_id}/generations/{generation_id}.png"
    bucket.upload(image_path, image_bytes, {"content-type": "image/png", "upsert": "false"})

    now_iso = datetime.now(UTC).isoformat()
    succeeded = {
        "status": GenerationStatusEnum.succeeded.value,
        "image_path": image_path,
        "provider_request_id": result.request_id,
        "completed_at": now_iso,
    }
    updated = client.table("generations").update(succeeded).eq("id", generation_id).execute()
    _mark_key_used(client, key["id"], now_iso)
    logger.info("generate success generation_id=%s brand_id=%s", generation_id, brand_id)
    if updated.data:
        return updated.data[0]
    logger.warning("No row data returned for succeeded generation %s", generation_id)
    return {**row, **succeeded, "error_code": None, "error_message": None}


async def run_generation(client: Client, generation_id: UUID | str) -> dict:
    """Make the image for a started Generation and store the outcome; return the final row.

    A failure is recorded on the Generation as ``failed`` and then raised:
    UpstreamError with the provider's error code, or InternalError for anything
    unexpected. Neither message holds a Provider Key or other secret.
    """
    generation_id = str(generation_id)
    row = (
        client.table("generations").select("*").eq("id", generation_id).single().execute().data
    )
    brand = client.table("brands").select("*").eq("id", row["brand_id"]).single().execute().data
    try:
        return await _make_image(client, row, brand)
    except (ProviderError, ValidationError) as e:
        code = e.code
        message = e.user_message if isinstance(e, ProviderError) else e.message
        if row.get("source") == GenerationSourceEnum.agent.value:
            message = _AGENT_MESSAGES.get(code, message)
        _mark_failed(client, generation_id, code, message)
        logger.info(
            "generate failed code=%s generation_id=%s brand_id=%s", code, generation_id, row["brand_id"]
        )
        if isinstance(e, ValidationError):
            raise
        raise UpstreamError(code, message) from e
    except Exception as e:
        # Only the error type: an exception message could hold a Provider Key.
        logger.error(
            "generate pipeline unexpected error generation_id=%s brand_id=%s error_type=%s",
            generation_id, row["brand_id"], type(e).__name__,
        )
        _mark_failed(client, generation_id, "INTERNAL_ERROR", _CRASH_MESSAGE)
        raise InternalError("INTERNAL_ERROR", _CRASH_MESSAGE) from e


async def generate(
    client: Client, user_id: str, brand_id: UUID | str, request: GenerateRequest
) -> GenerationResponse:
    """Start a Generation and wait for its image: the web app's synchronous flow."""
    brand = get_owned_brand_row(client, user_id, brand_id)
    row = start_generation(client, user_id, brand_id, request)
    return _generation_response(await run_generation(client, row["id"]), brand["name"])


# -- Agent Generations: start now, fetch later ---------------------------------

# The web app's messages point at its pages; an Agent's User needs to know it's the web app.
_AGENT_MESSAGES = {
    "NO_ACTIVE_KEY": (
        "This Brand has no active key for this provider. "
        "Add or activate one on the Keys page of the Basar web app, then try again."
    ),
    "LOGO_REQUIRED": (
        "This Logo Mode needs a Brand logo. "
        "Upload one on the Settings page of the Basar web app, or use Logo Mode none or prompt."
    ),
}

PREVIEW_MAX_SIDE = 512

# How many Agent Generations one User may have running at once, across all their
# Brands, so that an Agent stuck in a loop can't run up the provider bill.
AGENT_RUNNING_LIMIT = 3

# Background runs are kept referenced so the event loop doesn't drop them.
_background_runs: set[asyncio.Task] = set()


async def _run_in_background(client: Client, generation_id: str) -> None:
    try:
        await run_generation(client, generation_id)
    except ServiceError as e:
        # run_generation has already recorded the failure on the Generation.
        logger.info("background generation failed generation_id=%s code=%s", generation_id, e.code)
    except Exception as e:  # noqa: BLE001 - logged by type only, then recorded
        # Only the error type is logged: a message could hold a secret.
        logger.error(
            "background generation crashed generation_id=%s error_type=%s",
            generation_id, type(e).__name__,
        )
        try:
            _mark_failed(client, generation_id, "INTERNAL_ERROR", _CRASH_MESSAGE)
        except Exception:  # noqa: BLE001 - best effort; the stale rule covers it
            logger.error("could not mark generation failed generation_id=%s", generation_id)


def _insert_capped_agent_generation(
    client: Client, brand_id: UUID | str, request: GenerateRequest
) -> dict:
    """Store a pending Agent Generation unless the User is at ``AGENT_RUNNING_LIMIT``.

    The database function (migration 00019) counts and inserts under a per-User
    lock, so parallel starts cannot slip past the cap.
    """
    values = _pending_values(brand_id, request)
    rows = (
        client.rpc(
            "insert_capped_agent_generation",
            {
                **{f"p_{column}": value for column, value in values.items()},
                "p_limit": AGENT_RUNNING_LIMIT,
                "p_stale_before": stale_before().isoformat(),
            },
        )
        .execute()
        .data
    )
    if not rows:
        logger.info("agent generation refused at the cap brand_id=%s", brand_id)
        raise LimitReachedError(
            "AGENT_GENERATION_LIMIT_REACHED",
            f"There are already {AGENT_RUNNING_LIMIT} Agent Generations running for this "
            "User, the most allowed at once. Wait for one to finish (check it with "
            "get_generation until it succeeds or fails), then start this one again.",
        )
    return rows[0]


async def start_agent_generation(
    client: Client, user_id: str, brand_id: UUID | str, request: GenerateRequest
) -> dict:
    """Store a ``pending`` Agent Generation, make its image in the background, return the row at once.

    Raises the same errors as ``start_generation``, and LimitReachedError
    (AGENT_GENERATION_LIMIT_REACHED) while the User already has
    ``AGENT_RUNNING_LIMIT`` Agent Generations running, across all their Brands.
    Web Generations and stale ones don't count.
    """
    try:
        _check_request(client, user_id, brand_id, request)
    except ValidationError as e:
        if e.code in _AGENT_MESSAGES:
            raise ValidationError(e.code, _AGENT_MESSAGES[e.code]) from e
        raise
    row = _insert_capped_agent_generation(client, brand_id, request)
    _log_started(row)
    task = asyncio.get_running_loop().create_task(_run_in_background(client, row["id"]))
    _background_runs.add(task)
    task.add_done_callback(_background_runs.discard)
    return row


async def drain_background_runs() -> None:
    """Wait for every background run still going (tests use it to await the outcome)."""
    while _background_runs:
        await asyncio.gather(*_background_runs, return_exceptions=True)


def stale_before(now: datetime | None = None) -> datetime:
    """Running Generations created before this instant are stale (see ``STALE_AFTER``)."""
    return (now or datetime.now(UTC)) - STALE_AFTER


def _stale_failure() -> dict:
    return {
        "status": GenerationStatusEnum.failed.value,
        "error_code": "TIMEOUT",
        "error_message": "The Generation did not finish in time. Please start it again.",
        "completed_at": datetime.now(UTC).isoformat(),
    }


def fail_if_stale(client: Client, row: dict) -> dict:
    """The row, recorded as failed (TIMEOUT) first if it is a stale running Generation."""
    if row["status"] not in _RUNNING_STATUSES or as_datetime(row["created_at"]) >= stale_before():
        return row
    # Only while still running, so a run that just finished keeps its outcome.
    updated = (
        client.table("generations")
        .update(_stale_failure())
        .eq("id", row["id"])
        .in_("status", list(_RUNNING_STATUSES))
        .execute()
    )
    logger.info("generation stale marked failed generation_id=%s", row["id"])
    if updated.data:
        return updated.data[0]
    return client.table("generations").select("*").eq("id", row["id"]).single().execute().data


def fail_stale_generations(client: Client, brand_id: UUID | str) -> None:
    """Record every stale running Generation of the Brand as failed (TIMEOUT)."""
    updated = (
        client.table("generations")
        .update(_stale_failure())
        .eq("brand_id", str(brand_id))
        .in_("status", list(_RUNNING_STATUSES))
        .lt("created_at", stale_before().isoformat())
        .execute()
    )
    if updated.data:
        logger.info(
            "generations stale marked failed brand_id=%s count=%d", brand_id, len(updated.data)
        )


@dataclass
class FetchedGeneration:
    generation: AgentGeneration
    preview_png: bytes | None
    """A PNG about ``PREVIEW_MAX_SIDE`` px on its longest side, once succeeded."""


def _preview(client: Client, image_path: str) -> bytes | None:
    try:
        stored = client.storage.from_(settings.STORAGE_BUCKET).download(image_path)
        return downscale_preview(stored, PREVIEW_MAX_SIDE)
    except Exception as e:  # noqa: BLE001 - no preview rather than no result
        logger.warning("preview failed path=%s error_type=%s", image_path, type(e).__name__)
        return None


def get_agent_generation(
    client: Client, user_id: str, generation_id: UUID | str
) -> FetchedGeneration:
    """One of the User's Generations in any status, by id alone.

    A stale running Generation is recorded as failed first. Raises NotFoundError
    (GENERATION_NOT_FOUND) for an unknown id or another User's Generation.
    """
    not_found = NotFoundError("GENERATION_NOT_FOUND", "Generation not found")
    try:
        generation_id = str(UUID(str(generation_id)))
    except ValueError:
        raise not_found from None
    result = (
        client.table("generations").select("*").eq("id", generation_id).maybe_single().execute()
    )
    if result is None or result.data is None:
        raise not_found
    row = result.data
    try:
        get_owned_brand_row(client, user_id, row["brand_id"])
    except NotFoundError:
        raise not_found from None

    row = fail_if_stale(client, row)
    generation = AgentGeneration(**generation_fields(row), brand_id=row["brand_id"])
    succeeded = row["status"] == GenerationStatusEnum.succeeded.value
    preview = _preview(client, row["image_path"]) if succeeded else None
    return FetchedGeneration(generation=generation, preview_png=preview)
