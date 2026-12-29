-- ========================================
-- The checks that tie a Generation to its kind
-- ========================================
-- Separate from 00020 because the backfill below stores an enum value that 00020
-- added, which Postgres allows only in a later transaction. The backfill has to
-- run before the checks, or adding them aborts on an existing row.

-- 'tiktok_video' has been in platform_preset_t since 00001, where it meant a TikTok
-- image at 1080x1920. From 00020 it is a video preset, so any Generation still
-- holding it would be an image with a video preset, which the check below rejects
-- and which the app would show as a video. They are the same 1080x1920 image the app
-- now calls tiktok_video_cover, so they become that.
UPDATE generations
   SET platform_preset = 'tiktok_video_cover'
 WHERE platform_preset = 'tiktok_video'
   AND kind = 'image';

ALTER TABLE generations
  -- This list and the video presets in backend/app/services/presets.py must match;
  -- backend/tests/test_platform_preset_schema.py pins them to each other.
  ADD CONSTRAINT chk_generations_preset_kind
    CHECK (
      (kind = 'video') = (platform_preset::text IN (
        'instagram_reel',
        'instagram_story_video',
        'tiktok_video',
        'youtube_short',
        'facebook_story_video',
        'youtube_video',
        'facebook_video',
        'linkedin_video',
        'x_video'
      ))
    ),
  ADD CONSTRAINT chk_generations_kind_fields
    CHECK (
      CASE kind
        WHEN 'image' THEN
          length_seconds IS NULL AND
          start_image_generation_id IS NULL AND
          cost_estimate_usd IS NULL AND
          video_path IS NULL AND
          poster_path IS NULL
        WHEN 'video' THEN
          length_seconds IS NOT NULL AND length_seconds > 0 AND
          cost_estimate_usd IS NOT NULL AND cost_estimate_usd >= 0 AND
          image_path IS NULL
      END
    );

-- The status checks from 00006 knew only image_path. A succeeded video has its
-- clip and first frame instead; an unfinished or failed one has neither.
ALTER TABLE generations
  DROP CONSTRAINT chk_generations_status_succeeded,
  DROP CONSTRAINT chk_generations_status_failed,
  DROP CONSTRAINT chk_generations_status_pending_processing,
  ADD CONSTRAINT chk_generations_status_succeeded
    CHECK (
      status != 'succeeded' OR (
        CASE kind
          WHEN 'image' THEN image_path IS NOT NULL
          WHEN 'video' THEN video_path IS NOT NULL AND poster_path IS NOT NULL
        END AND
        error_code IS NULL AND
        error_message IS NULL AND
        completed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT chk_generations_status_failed
    CHECK (
      status != 'failed' OR (
        image_path IS NULL AND
        video_path IS NULL AND
        poster_path IS NULL AND
        error_code IS NOT NULL AND
        completed_at IS NOT NULL
      )
    ),
  ADD CONSTRAINT chk_generations_status_pending_processing
    CHECK (
      status NOT IN ('pending', 'processing') OR (
        image_path IS NULL AND
        video_path IS NULL AND
        poster_path IS NULL AND
        error_code IS NULL AND
        error_message IS NULL AND
        completed_at IS NULL
      )
    );
