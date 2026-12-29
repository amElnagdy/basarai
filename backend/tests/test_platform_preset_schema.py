"""The Platform Presets in the migrations match the ones the code offers."""

import re
from pathlib import Path

from app.models.generation import GenerationKindEnum
from app.services.presets import PLATFORM_PRESETS

MIGRATIONS = Path(__file__).parents[2] / "supabase" / "migrations"


def _all_sql() -> str:
    return "\n".join(path.read_text() for path in sorted(MIGRATIONS.glob("*.sql")))


def _quoted(sql: str) -> set[str]:
    return set(re.findall(r"'(\w+)'", sql))


def _database_presets() -> set[str]:
    sql = _all_sql()
    created = re.search(r"CREATE TYPE platform_preset_t AS ENUM \((.*?)\);", sql, re.DOTALL)
    added = re.findall(r"ALTER TYPE platform_preset_t ADD VALUE IF NOT EXISTS '(\w+)'", sql)
    return _quoted(created.group(1)) | set(added)


def _presets_of(kind: GenerationKindEnum) -> set[str]:
    return {preset_id for preset_id, preset in PLATFORM_PRESETS.items() if preset.kind == kind}


def test_the_database_accepts_every_preset_the_code_offers():
    assert set(PLATFORM_PRESETS) - _database_presets() == set()


def test_the_kind_check_lists_exactly_the_video_presets():
    check = re.search(
        r"CONSTRAINT chk_generations_preset_kind.*?platform_preset::text IN \((.*?)\)",
        _all_sql(),
        re.DOTALL,
    )

    assert _quoted(check.group(1)) == _presets_of(GenerationKindEnum.video)
