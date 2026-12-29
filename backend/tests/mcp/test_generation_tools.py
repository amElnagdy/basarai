"""Generation tools an Agent sees and calls: list presets, start, then fetch."""

import base64
import io
import time

import pytest
from PIL import Image

from app.core import vault
from app.services import generations
from tests.test_generation_service import FakeImageProvider


@pytest.fixture
def provider(db, monkeypatch):
    fake = FakeImageProvider()
    monkeypatch.setattr(vault, "get_service_client", lambda: db)
    monkeypatch.setattr(generations, "openai_generate", fake.openai)
    monkeypatch.setattr(generations, "gemini_generate", fake.gemini)
    return fake


@pytest.fixture
def brand(mcp, db):
    brand = db.seed("brands", owner_user_id=mcp.user_id, name="Coffee Co", logo_path=None)
    db.vault_secrets["secret-openai"] = "sk-openai-SECRET"
    db.seed(
        "provider_keys", brand_id=brand["id"], provider="openai", is_active=True,
        vault_secret_id="secret-openai",
    )
    return brand


def _start(mcp, brand, **overrides):
    arguments = {
        "brand_id": brand["id"],
        "prompt": "A latte on a wooden table",
        "platform_preset": "instagram_post",
        "provider": "openai",
        **overrides,
    }
    return mcp.call_tool("start_generation", arguments)


def _fetch_until_finished(mcp, generation_id):
    for _ in range(100):
        result = mcp.call_tool("get_generation", {"generation_id": generation_id})
        if result["structuredContent"]["status"] in ("succeeded", "failed"):
            return result
        time.sleep(0.02)
    raise AssertionError("Generation did not finish")


def test_generation_tools_are_offered_with_their_annotations(mcp):
    tools = mcp.list_tools()

    assert tools["list_generation_options"]["annotations"]["readOnlyHint"] is True
    assert tools["get_generation"]["annotations"]["readOnlyHint"] is True
    assert tools["start_generation"]["annotations"]["readOnlyHint"] is False
    assert tools["start_generation"]["annotations"]["destructiveHint"] is False


IMAGE_PRESET_IDS = {
    "instagram_post", "instagram_story", "instagram_reel_cover", "facebook_post",
    "facebook_cover", "facebook_story", "twitter_post", "twitter_header", "linkedin_post",
    "linkedin_banner", "tiktok_video_cover", "youtube_thumbnail", "youtube_banner",
}

VERTICAL_VIDEO_PRESET_IDS = {
    "instagram_reel", "instagram_story_video", "tiktok_video", "youtube_short",
    "facebook_story_video",
}

LANDSCAPE_VIDEO_PRESET_IDS = {"youtube_video", "facebook_video", "linkedin_video", "x_video"}


def test_generation_options_give_every_preset_with_its_kind_and_size(mcp):
    result = mcp.call_tool("list_generation_options")

    presets = result["structuredContent"]["presets"]
    sizes = {p["id"]: (p["width"], p["height"]) for p in presets if p["kind"] == "video"}
    assert {p["id"] for p in presets if p["kind"] == "image"} == IMAGE_PRESET_IDS
    assert sizes == {
        **dict.fromkeys(VERTICAL_VIDEO_PRESET_IDS, (720, 1280)),
        **dict.fromkeys(LANDSCAPE_VIDEO_PRESET_IDS, (1280, 720)),
    }
    assert {p["id"]: p for p in presets}["instagram_story"] == {
        "id": "instagram_story", "name": "Instagram Story", "width": 1080, "height": 1920,
        "kind": "image",
    }


def test_generation_options_price_every_video_length(mcp):
    result = mcp.call_tool("list_generation_options")

    assert result["structuredContent"]["video_lengths"] == [
        {"seconds": 4, "cost_estimate_usd": 0.28},
        {"seconds": 8, "cost_estimate_usd": 0.56},
        {"seconds": 12, "cost_estimate_usd": 0.83},
    ]


def test_start_returns_a_pending_generation_then_fetch_returns_preview_url_and_metadata(
    mcp, db, brand, provider
):
    started = _start(mcp, brand)

    assert started["isError"] is False
    generation_id = started["structuredContent"]["id"]
    assert started["structuredContent"]["status"] == "pending"

    result = _fetch_until_finished(mcp, generation_id)

    assert result["isError"] is False
    meta = result["structuredContent"]
    assert meta["status"] == "succeeded"
    assert (meta["platform_preset"], meta["width"], meta["height"], meta["provider"]) == (
        "instagram_post", 1080, 1080, "openai",
    )
    assert (meta["kind"], meta["video_url"], meta["cost_estimate_usd"]) == ("image", None, None)
    assert meta["created_at"]
    assert meta["image_url"].endswith(f"generations/{generation_id}.png")
    [image] = [c for c in result["content"] if c["type"] == "image"]
    assert image["mimeType"] == "image/png"
    preview = Image.open(io.BytesIO(base64.b64decode(image["data"])))
    assert preview.size == (512, 512)
    [row] = db.rows("generations")
    assert row["source"] == "agent"


def test_a_failed_generation_gives_its_error_code_and_message(mcp, brand, provider):
    provider.error = RuntimeError("Incorrect API key provided: sk-openai-SECRET")

    started = _start(mcp, brand)
    result = _fetch_until_finished(mcp, started["structuredContent"]["id"])

    meta = result["structuredContent"]
    assert meta["status"] == "failed"
    assert meta["error_code"]
    assert meta["error_message"]
    assert not [c for c in result["content"] if c["type"] == "image"]
    assert "sk-openai-SECRET" not in str(result)


def test_starting_without_an_active_key_says_to_add_one_in_the_web_app(mcp, db, brand):
    result = _start(mcp, brand, provider="gemini")

    assert result["isError"] is True
    error = result["structuredContent"]["error"]
    assert error["code"] == "NO_ACTIVE_KEY"
    assert "web app" in error["message"]
    assert db.rows("generations") == []


def test_starting_a_watermark_without_a_logo_says_to_upload_one_in_the_web_app(mcp, brand):
    result = _start(mcp, brand, logo_mode="watermark")

    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "LOGO_REQUIRED"
    assert "web app" in result["structuredContent"]["error"]["message"]


def test_starting_with_a_blank_prompt_is_a_validation_error(mcp, db, brand):
    result = _start(mcp, brand, prompt="     ")

    assert result["isError"] is True
    assert result["structuredContent"]["error"]["code"] == "VALIDATION_ERROR"
    assert db.rows("generations") == []


def test_start_generation_offers_and_accepts_image_presets_only(mcp, db, brand):
    schema = mcp.list_tools()["start_generation"]["inputSchema"]
    offered = schema["$defs"]["ImagePresetEnum"]["enum"]

    result = _start(mcp, brand, platform_preset="instagram_reel")

    assert set(offered) == IMAGE_PRESET_IDS
    assert result["isError"] is True
    assert "platform_preset" in str(result)
    assert db.rows("generations") == []


def test_another_users_brand_and_generation_are_not_found(mcp, db):
    theirs = db.seed("brands", owner_user_id="someone-else", name="Not Mine")
    their_generation = db.seed(
        "generations", brand_id=theirs["id"], prompt="Their image", provider="openai",
        model="gpt-image-2", platform_preset="instagram_post", width=1080, height=1080,
        logo_mode="none", status="pending", source="agent",
    )

    started = _start(mcp, theirs)
    fetched = mcp.call_tool("get_generation", {"generation_id": their_generation["id"]})

    assert started["structuredContent"]["error"]["code"] == "BRAND_NOT_FOUND"
    assert fetched["isError"] is True
    assert fetched["structuredContent"]["error"]["code"] == "GENERATION_NOT_FOUND"


def test_a_fourth_running_agent_generation_is_refused_with_wait_for_one_to_finish(mcp, db, brand):
    for _ in range(3):
        db.seed(
            "generations", brand_id=brand["id"], prompt="A latte", provider="openai",
            model="gpt-image-2", platform_preset="instagram_post", width=1080, height=1080,
            logo_mode="none", status="processing", source="agent",
        )

    result = _start(mcp, brand)

    assert result["isError"] is True
    error = result["structuredContent"]["error"]
    assert error["code"] == "AGENT_GENERATION_LIMIT_REACHED"
    assert "wait" in error["message"].lower()
    assert len(db.rows("generations")) == 3
