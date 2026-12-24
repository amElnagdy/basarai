from datetime import datetime, timezone

from app.services.presets import (
    MODEL_FOR_PROVIDER,
    PLATFORM_PRESETS,
    PRESET_TO_ASPECT_RATIO,
    build_download_filename,
    sanitize_brand_name,
)


def test_presets_has_exactly_13_entries():
    assert len(PLATFORM_PRESETS) == 13


def test_presets_dimensions_within_db_bounds():
    for key, (w, h, _label) in PLATFORM_PRESETS.items():
        assert 256 <= w <= 4096, f"{key} width out of range"
        assert 256 <= h <= 4096, f"{key} height out of range"


def test_every_preset_has_an_aspect_ratio():
    assert set(PLATFORM_PRESETS.keys()) == set(PRESET_TO_ASPECT_RATIO.keys())


def test_aspect_ratios_are_from_supported_set():
    supported = {"1:1", "9:16", "16:9"}
    for ratio in PRESET_TO_ASPECT_RATIO.values():
        assert ratio in supported


def test_model_for_provider():
    assert MODEL_FOR_PROVIDER == {
        "openai": "gpt-image-2",
        "gemini": "gemini-3-pro-image-preview",
    }


def test_sanitize_brand_name_simple():
    assert sanitize_brand_name("My Brand!") == "my-brand"


def test_sanitize_brand_name_preserves_non_ascii():
    assert sanitize_brand_name("日本語") == "日本語"


def test_sanitize_brand_name_arabic():
    assert sanitize_brand_name("قهوة الصباح") == "قهوة-الصباح"
    assert sanitize_brand_name("تطبيق المصلي") == "تطبيق-المصلي"


def test_sanitize_brand_name_arabic_with_diacritics():
    assert sanitize_brand_name("قَهْوَةُ الصَّبَاحِ") == "قَهْوَةُ-الصَّبَاحِ"


def test_sanitize_brand_name_mixed_arabic_and_english():
    assert sanitize_brand_name("تطبيق المصلي Pro! 2026") == "تطبيق-المصلي-pro-2026"
    assert sanitize_brand_name("Coffee قهوة_Morning") == "coffee-قهوة-morning"


def test_sanitize_brand_name_empty_and_diacritics_only_fallback():
    assert sanitize_brand_name("") == "brand"
    assert sanitize_brand_name("   ") == "brand"
    assert sanitize_brand_name("\u064e\u064f\u0650") == "brand"


def test_sanitize_brand_name_arabic_truncation_at_40():
    raw = "قهوة الصباح الفاخرة للتحميص المختص في الرياض والسعودية"
    result = sanitize_brand_name(raw)
    assert len(result) <= 40
    assert not result.endswith("-")
    assert result.startswith("قهوة-الصباح")


def test_sanitize_brand_name_only_punctuation_fallback():
    assert sanitize_brand_name("!!!---...") == "brand"


def test_sanitize_brand_name_truncation_at_40():
    raw = "A very long brand name with many many many words to test truncation"
    result = sanitize_brand_name(raw)
    assert len(result) <= 40
    assert not result.endswith("-")


def test_sanitize_brand_name_collapses_hyphens():
    assert sanitize_brand_name("foo  !! bar") == "foo-bar"


def test_build_download_filename_example_from_spec():
    dt = datetime(2026, 4, 11, 14, 30, 52, tzinfo=timezone.utc)
    result = build_download_filename("My Brand!", "instagram_post", dt)
    assert result == "my-brand-instagram_post-20260411-143052.png"


def test_build_download_filename_arabic():
    dt = datetime(2026, 4, 11, 14, 30, 52, tzinfo=timezone.utc)
    result = build_download_filename("قهوة الصباح", "instagram_post", dt)
    assert result == "قهوة-الصباح-instagram_post-20260411-143052.png"


def test_build_download_filename_converts_to_utc():
    from datetime import timedelta, timezone as tz
    eastern = tz(timedelta(hours=-4))
    dt = datetime(2026, 4, 11, 10, 30, 52, tzinfo=eastern)
    result = build_download_filename("My Brand!", "instagram_post", dt)
    assert result == "my-brand-instagram_post-20260411-143052.png"
