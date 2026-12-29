"""Tools an Agent uses to browse and delete a Brand's past Generations."""

import pytest

from app.config import settings


@pytest.fixture
def brand(mcp, db):
    return db.seed("brands", owner_user_id=mcp.user_id, name="Coffee Co")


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


def _error_code(result: dict) -> str:
    assert result["isError"] is True
    return result["structuredContent"]["error"]["code"]


# -- list_generations ---------------------------------------------------------


def test_list_generations_is_offered_read_only(mcp):
    annotations = mcp.list_tools()["list_generations"]["annotations"]

    assert annotations["readOnlyHint"] is True


def test_list_generations_pages_newest_first_with_a_cursor(mcp, db, brand):
    rows = [
        _seed_generation(db, brand, created_at=f"2026-06-01T10:{minute:02d}:00+00:00")
        for minute in range(30)
    ]
    newest_first = [row["id"] for row in reversed(rows)]

    first = mcp.call_tool("list_generations", {"brand_id": brand["id"]})
    first_page = first["structuredContent"]
    second = mcp.call_tool(
        "list_generations", {"brand_id": brand["id"], "cursor": first_page["next_cursor"]}
    )
    second_page = second["structuredContent"]

    assert first["isError"] is False
    assert [item["id"] for item in first_page["items"]] == newest_first[:24]
    assert [item["id"] for item in second_page["items"]] == newest_first[24:]
    assert second_page["next_cursor"] is None


def test_list_generations_gives_a_prompt_excerpt(mcp, db, brand):
    _seed_generation(db, brand, prompt="A latte " * 40)

    result = mcp.call_tool("list_generations", {"brand_id": brand["id"]})

    item = result["structuredContent"]["items"][0]
    assert len(item["prompt_excerpt"]) == 120
    assert item["prompt_excerpt"].endswith("…")
    assert "prompt" not in item


def test_list_generations_gives_each_items_kind_video_url_and_cost_estimate(mcp, db, brand):
    _seed_generation(db, brand)

    result = mcp.call_tool("list_generations", {"brand_id": brand["id"]})

    item = result["structuredContent"]["items"][0]
    assert (item["kind"], item["video_url"], item["cost_estimate_usd"]) == ("image", None, None)


def test_list_generations_filters_by_outcome_and_provider(mcp, db, brand):
    wanted = _seed_generation(
        db, brand, provider="gemini", model="gemini-image", status="failed",
        error_code="RATE_LIMIT", error_message="Rate limit exceeded",
    )
    _seed_generation(db, brand, provider="gemini", model="gemini-image")
    _seed_generation(db, brand, provider="openai", status="failed")

    result = mcp.call_tool(
        "list_generations", {"brand_id": brand["id"], "outcome": "failed", "provider": "gemini"}
    )

    items = result["structuredContent"]["items"]
    assert [item["id"] for item in items] == [wanted["id"]]
    assert items[0]["error_message"] == "Rate limit exceeded"


def test_list_generations_of_another_users_brand_is_not_found(mcp, db):
    theirs = db.seed("brands", owner_user_id="someone-else", name="Not Mine")
    _seed_generation(db, theirs)

    result = mcp.call_tool("list_generations", {"brand_id": theirs["id"]})

    assert _error_code(result) == "BRAND_NOT_FOUND"


def test_list_generations_refuses_an_invalid_cursor(mcp, brand):
    result = mcp.call_tool("list_generations", {"brand_id": brand["id"], "cursor": "nonsense"})

    assert _error_code(result) == "VALIDATION_ERROR"


# -- delete_generation --------------------------------------------------------


def test_delete_generation_is_offered_as_destructive_and_asks_the_user_first(mcp):
    tool = mcp.list_tools()["delete_generation"]

    assert tool["annotations"]["destructiveHint"] is True
    assert tool["annotations"]["readOnlyHint"] is False
    assert "ask the user" in tool["description"].lower()


def test_delete_generation_removes_the_row_and_the_stored_image(mcp, db, brand):
    path = f"brands/{brand['id']}/generations/img.png"
    db.storage_objects[(settings.STORAGE_BUCKET, path)] = b"png"
    doomed = _seed_generation(db, brand, image_path=path)
    kept = _seed_generation(db, brand)

    result = mcp.call_tool(
        "delete_generation", {"brand_id": brand["id"], "generation_id": doomed["id"]}
    )

    assert result["isError"] is False
    assert result["structuredContent"] == {"deleted": True, "id": doomed["id"]}
    assert [row["id"] for row in db.rows("generations")] == [kept["id"]]
    assert db.storage_objects == {}


def test_delete_generation_of_another_users_brand_is_not_found(mcp, db):
    theirs = db.seed("brands", owner_user_id="someone-else", name="Not Mine")
    generation = _seed_generation(db, theirs)

    result = mcp.call_tool(
        "delete_generation", {"brand_id": theirs["id"], "generation_id": generation["id"]}
    )

    assert _error_code(result) == "BRAND_NOT_FOUND"
    assert len(db.rows("generations")) == 1


def test_delete_generation_from_another_brand_is_not_found(mcp, db, brand):
    theirs = db.seed("brands", owner_user_id="someone-else", name="Not Mine")
    generation = _seed_generation(db, theirs)

    result = mcp.call_tool(
        "delete_generation", {"brand_id": brand["id"], "generation_id": generation["id"]}
    )

    assert _error_code(result) == "GENERATION_NOT_FOUND"
    assert len(db.rows("generations")) == 1


def test_delete_generation_keeps_the_row_when_storage_fails(mcp, db, brand):
    generation = _seed_generation(db, brand, image_path="brands/x/generations/y.png")
    db.fail_storage_removal()

    result = mcp.call_tool(
        "delete_generation", {"brand_id": brand["id"], "generation_id": generation["id"]}
    )

    assert _error_code(result) == "STORAGE_DELETE_FAILED"
    assert len(db.rows("generations")) == 1


def test_delete_generation_refuses_an_id_that_is_not_a_uuid(mcp, db, brand):
    _seed_generation(db, brand)

    result = mcp.call_tool("delete_generation", {"brand_id": brand["id"], "generation_id": "x"})

    assert result["isError"] is True
    assert len(db.rows("generations")) == 1
