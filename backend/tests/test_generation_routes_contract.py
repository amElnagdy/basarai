"""The web routes for Generations: requests, responses and error codes."""

import io

import pytest
from PIL import Image

from app.config import settings
from app.core import vault
from app.core.auth import User, get_current_user
from app.main import app
from app.routers import generations as generations_router
from app.services import generations as generation_service
from app.services.providers.base import ProviderError, ProviderResult
from tests.fake_supabase import FakeSupabaseClient

OWNER = User(id="user-owner", email="owner@example.com")
STRANGER = User(id="user-stranger", email="stranger@example.com")

# The module whose image provider calls the web Generate flow goes through.
PROVIDER_MODULE = generation_service


def _png(size=(64, 64), color="red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


class FakeImageProvider:
    """Stands in for OpenAI and Gemini: returns a PNG, or raises what it is told to."""

    def __init__(self):
        self.calls: list[dict] = []
        self.error: Exception | None = None
        self.image_bytes = _png((256, 256))

    def _result(self, **kwargs) -> ProviderResult:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return ProviderResult(image_bytes=self.image_bytes, request_id="req_fake")

    async def openai(self, **kwargs) -> ProviderResult:
        return self._result(provider="openai", **kwargs)

    def gemini(self, **kwargs) -> ProviderResult:
        return self._result(provider="gemini", **kwargs)


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabaseClient()
    for module in (generations_router, vault):
        monkeypatch.setattr(module, "get_service_client", lambda: fake)
    return fake


@pytest.fixture
def provider(monkeypatch):
    fake = FakeImageProvider()
    monkeypatch.setattr(PROVIDER_MODULE, "openai_generate", fake.openai)
    monkeypatch.setattr(PROVIDER_MODULE, "gemini_generate", fake.gemini)
    return fake


@pytest.fixture
def signed_in():
    def sign_in(user: User):
        app.dependency_overrides[get_current_user] = lambda: user

    sign_in(OWNER)
    yield sign_in
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def web(client, db, provider, signed_in):
    return client


@pytest.fixture
def brand(db):
    brand = db.seed("brands", owner_user_id=OWNER.id, name="Coffee Co", logo_path=None)
    for name in ("openai", "gemini"):
        secret_id = f"secret-{name}"
        db.vault_secrets[secret_id] = f"sk-{name}"
        db.seed(
            "provider_keys",
            brand_id=brand["id"],
            provider=name,
            is_active=True,
            vault_secret_id=secret_id,
        )
    return brand


def _generate(web, brand_id, **overrides):
    body = {
        "prompt": "A latte on a wooden table",
        "provider": "openai",
        "platform_preset": "instagram_post",
        "logo_mode": "none",
        **overrides,
    }
    return web.post(f"/brands/{brand_id}/generate", json=body)


GENERATION_FIELDS = {
    "id", "prompt", "provider", "model", "platform_preset", "width", "height",
    "logo_mode", "status", "image_url", "download_filename", "error_code",
    "error_message", "created_at", "completed_at", "kind", "video_url", "cost_estimate_usd",
}


# -- generate -----------------------------------------------------------------


def test_generate_returns_the_succeeded_generation(web, db, brand):
    response = _generate(web, brand["id"])

    assert response.status_code == 200
    body = response.json()
    assert set(body) == GENERATION_FIELDS
    assert body["status"] == "succeeded"
    assert body["provider"] == "openai"
    assert body["model"] == "gpt-image-2"
    assert (body["width"], body["height"]) == (1080, 1080)
    assert body["image_url"].endswith(f"/brands/{brand['id']}/generations/{body['id']}.png")
    assert body["download_filename"].endswith(".png")
    assert body["error_code"] is None
    assert (body["kind"], body["video_url"], body["cost_estimate_usd"]) == ("image", None, None)


def test_generate_refuses_a_video_preset(web, db, brand):
    response = _generate(web, brand["id"], platform_preset="instagram_reel")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert db.rows("generations") == []


def test_generate_stores_the_png_at_the_preset_size(web, db, brand):
    body = _generate(web, brand["id"], platform_preset="instagram_story").json()

    stored = db.storage_objects[
        (settings.STORAGE_BUCKET, f"brands/{brand['id']}/generations/{body['id']}.png")
    ]
    image = Image.open(io.BytesIO(stored))
    assert image.format == "PNG"
    assert image.size == (1080, 1920)


def test_generate_with_gemini_uses_the_gemini_key(web, provider, brand):
    response = _generate(web, brand["id"], provider="gemini")

    assert response.status_code == 200
    assert response.json()["provider"] == "gemini"
    assert provider.calls[-1]["provider"] == "gemini"
    assert provider.calls[-1]["api_key"] == "sk-gemini"


def test_generate_for_another_users_brand_is_404(web, signed_in, brand):
    signed_in(STRANGER)

    response = _generate(web, brand["id"])

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "BRAND_NOT_FOUND"


def test_generate_watermark_without_a_logo_is_400(web, brand):
    response = _generate(web, brand["id"], logo_mode="watermark")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "LOGO_REQUIRED"


def test_generate_watermark_with_a_logo_succeeds(web, db, brand):
    logo_path = f"brands/{brand['id']}/logo.png"
    db.storage_objects[(settings.STORAGE_BUCKET, logo_path)] = _png((32, 32), "blue")
    db.tables["brands"][0]["logo_path"] = logo_path

    response = _generate(web, brand["id"], logo_mode="watermark")

    assert response.status_code == 200
    assert response.json()["logo_mode"] == "watermark"


def test_generate_without_an_active_key_is_400(web, db, brand):
    db.tables["provider_keys"] = []

    response = _generate(web, brand["id"])

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "NO_ACTIVE_KEY"
    assert error["message"] == (
        "No active openai key for this brand. Add or activate a key on the Keys page."
    )


def test_generate_with_a_bad_request_body_is_400(web, brand):
    response = _generate(web, brand["id"], prompt="  ")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_generate_provider_failure_is_502_and_recorded(web, db, provider, brand):
    provider.error = ProviderError("RATE_LIMIT", "Rate limit exceeded")

    response = _generate(web, brand["id"])

    assert response.status_code == 502
    error = response.json()["error"]
    assert (error["code"], error["message"]) == ("RATE_LIMIT", "Rate limit exceeded")
    [row] = db.rows("generations")
    assert (row["status"], row["error_code"]) == ("failed", "RATE_LIMIT")


def test_generate_unexpected_failure_is_500_without_details(web, db, provider, brand):
    provider.image_bytes = b"not an image"

    response = _generate(web, brand["id"])

    assert response.status_code == 500
    error = response.json()["error"]
    assert (error["code"], error["message"]) == (
        "INTERNAL_ERROR", "Something went wrong. Please try again."
    )
    [row] = db.rows("generations")
    assert (row["status"], row["error_code"]) == ("failed", "INTERNAL_ERROR")


def test_generate_unclassified_provider_exception_is_502(web, db, provider, brand):
    provider.error = RuntimeError("boom")

    response = _generate(web, brand["id"])

    assert response.status_code == 502
    [row] = db.rows("generations")
    assert row["status"] == "failed"


# -- options ------------------------------------------------------------------


def test_generation_options_list_preset_kinds_and_priced_video_lengths(web):
    response = web.get("/generation-options")

    assert response.status_code == 200
    body = response.json()
    presets = {p["id"]: p for p in body["presets"]}
    assert len(presets) == 22
    assert presets["instagram_post"]["kind"] == "image"
    assert presets["youtube_short"] == {
        "id": "youtube_short", "name": "YouTube Short", "width": 720, "height": 1280,
        "kind": "video",
    }
    assert body["video_lengths"] == [
        {"seconds": 4, "cost_estimate_usd": 0.28},
        {"seconds": 8, "cost_estimate_usd": 0.56},
        {"seconds": 12, "cost_estimate_usd": 0.83},
    ]


def test_generation_options_need_a_signed_in_user(client):
    assert client.get("/generation-options").status_code == 401


# -- history ------------------------------------------------------------------


def _seed_generation(db, brand, **overrides) -> dict:
    row = {
        "brand_id": brand["id"],
        "prompt": "A latte on a wooden table",
        "provider": "openai",
        "model": "gpt-image-2",
        "platform_preset": "instagram_post",
        "width": 1080,
        "height": 1080,
        "logo_mode": "none",
        "status": "succeeded",
        "image_path": None,
        "error_code": None,
        "error_message": None,
        "completed_at": "2026-06-07T12:30:15+00:00",
        "provider_request_id": "req_abc",
        **overrides,
    }
    return db.seed("generations", **row)


def test_history_lists_terminal_generations_newest_first(web, db, brand):
    old = _seed_generation(db, brand, created_at="2026-06-01T10:00:00+00:00")
    new = _seed_generation(
        db, brand, created_at="2026-06-02T10:00:00+00:00", status="failed",
        error_code="RATE_LIMIT", error_message="Rate limit exceeded",
    )
    # Still running (recent): left out. A stale one would be listed as failed.
    _seed_generation(db, brand, status="pending")

    response = web.get(f"/brands/{brand['id']}/generations")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"items", "next_cursor", "page_size"}
    assert body["page_size"] == 24
    assert body["next_cursor"] is None
    assert [item["id"] for item in body["items"]] == [new["id"], old["id"]]
    assert body["items"][0]["error_message"] == "Rate limit exceeded"
    for item in body["items"]:
        assert (item["kind"], item["video_url"], item["cost_estimate_usd"]) == ("image", None, None)


def test_history_pages_with_a_cursor(web, db, brand):
    rows = [
        _seed_generation(db, brand, created_at=f"2026-06-01T10:{minute:02d}:00+00:00")
        for minute in range(30)
    ]

    first = web.get(f"/brands/{brand['id']}/generations").json()
    second = web.get(
        f"/brands/{brand['id']}/generations", params={"cursor": first["next_cursor"]}
    ).json()

    assert len(first["items"]) == 24
    assert first["next_cursor"]
    assert [item["id"] for item in second["items"]] == [r["id"] for r in reversed(rows[:6])]
    assert second["next_cursor"] is None


def test_history_filters_by_provider_and_status(web, db, brand):
    gemini = _seed_generation(db, brand, provider="gemini", model="gemini-x")
    _seed_generation(db, brand)
    _seed_generation(db, brand, provider="gemini", status="failed")

    response = web.get(
        f"/brands/{brand['id']}/generations", params={"provider": "gemini", "status": "succeeded"}
    )

    assert [item["id"] for item in response.json()["items"]] == [gemini["id"]]


@pytest.mark.parametrize(
    "params", [{"provider": "dalle"}, {"status": "pending"}, {"cursor": "not-a-cursor!!"}]
)
def test_history_with_a_bad_filter_or_cursor_is_400(web, brand, params):
    response = web.get(f"/brands/{brand['id']}/generations", params=params)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_history_of_another_users_brand_is_404(web, signed_in, brand):
    signed_in(STRANGER)

    response = web.get(f"/brands/{brand['id']}/generations")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "BRAND_NOT_FOUND"


# -- detail -------------------------------------------------------------------


def test_detail_returns_the_generation(web, db, brand):
    row = _seed_generation(db, brand, image_path=f"brands/{brand['id']}/generations/x.png")

    response = web.get(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == GENERATION_FIELDS | {"provider_request_id"}
    assert body["provider_request_id"] == "req_abc"
    assert body["image_url"].endswith(f"brands/{brand['id']}/generations/x.png")
    assert body["download_filename"].endswith(".png")


@pytest.mark.parametrize("status", ["pending", "processing"])
def test_detail_of_an_unfinished_generation_is_404(web, db, brand, status):
    row = _seed_generation(db, brand, status=status)

    response = web.get(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "GENERATION_NOT_FOUND"


def test_detail_of_another_users_generation_is_404(web, db, signed_in, brand):
    row = _seed_generation(db, brand)
    signed_in(STRANGER)

    response = web.get(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "BRAND_NOT_FOUND"


def test_detail_of_a_generation_in_another_brand_is_404(web, db, brand):
    other = db.seed("brands", owner_user_id=OWNER.id, name="Tea Co")
    row = _seed_generation(db, other)

    response = web.get(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "GENERATION_NOT_FOUND"


# -- delete -------------------------------------------------------------------


def test_delete_removes_the_row_and_the_stored_image(web, db, brand):
    path = f"brands/{brand['id']}/generations/x.png"
    db.storage_objects[(settings.STORAGE_BUCKET, path)] = _png()
    row = _seed_generation(db, brand, image_path=path)

    response = web.delete(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 204
    assert db.rows("generations") == []
    assert (settings.STORAGE_BUCKET, path) not in db.storage_objects


def test_delete_when_storage_fails_is_502_and_keeps_the_row(web, db, brand):
    row = _seed_generation(db, brand, image_path="brands/x/generations/x.png")
    db.fail_storage_removal()

    response = web.delete(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "STORAGE_DELETE_FAILED"
    assert len(db.rows("generations")) == 1


def test_delete_another_users_generation_is_404(web, db, signed_in, brand):
    row = _seed_generation(db, brand)
    signed_in(STRANGER)

    response = web.delete(f"/brands/{brand['id']}/generations/{row['id']}")

    assert response.status_code == 404
    assert len(db.rows("generations")) == 1


def test_delete_a_missing_generation_is_404(web, brand):
    response = web.delete(f"/brands/{brand['id']}/generations/00000000-0000-0000-0000-000000000009")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "GENERATION_NOT_FOUND"
