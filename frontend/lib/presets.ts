import type { GenerationKind, ImagePreset, PlatformPreset } from '@/types'

export interface PresetInfo {
  width: number
  height: number
  label: string
  shortLabel: string
  kind: GenerationKind
}

export const PLATFORM_PRESETS: Record<PlatformPreset, PresetInfo> = {
  instagram_post:        { width: 1080, height: 1080, label: 'Instagram Post', shortLabel: 'Post', kind: 'image' },
  instagram_story:       { width: 1080, height: 1920, label: 'Instagram Story', shortLabel: 'Story', kind: 'image' },
  instagram_reel_cover:  { width: 1080, height: 1920, label: 'Instagram Reel Cover', shortLabel: 'Reel', kind: 'image' },
  facebook_post:         { width: 1200, height:  630, label: 'Facebook Post', shortLabel: 'Post', kind: 'image' },
  facebook_cover:        { width:  820, height:  312, label: 'Facebook Cover', shortLabel: 'Cover', kind: 'image' },
  facebook_story:        { width: 1080, height: 1920, label: 'Facebook Story', shortLabel: 'Story', kind: 'image' },
  twitter_post:          { width: 1200, height:  675, label: 'Twitter Post', shortLabel: 'Post', kind: 'image' },
  twitter_header:        { width: 1500, height:  500, label: 'Twitter Header', shortLabel: 'Header', kind: 'image' },
  linkedin_post:         { width: 1200, height:  627, label: 'LinkedIn Post', shortLabel: 'Post', kind: 'image' },
  linkedin_banner:       { width: 1584, height:  396, label: 'LinkedIn Banner', shortLabel: 'Banner', kind: 'image' },
  tiktok_video_cover:    { width: 1080, height: 1920, label: 'TikTok Video Cover', shortLabel: 'Cover', kind: 'image' },
  youtube_thumbnail:     { width: 1280, height:  720, label: 'YouTube Thumbnail', shortLabel: 'Thumb', kind: 'image' },
  youtube_banner:        { width: 2560, height: 1440, label: 'YouTube Banner', shortLabel: 'Banner', kind: 'image' },
  instagram_reel:        { width:  720, height: 1280, label: 'Instagram Reel', shortLabel: 'Reel', kind: 'video' },
  instagram_story_video: { width:  720, height: 1280, label: 'Instagram Story', shortLabel: 'Story', kind: 'video' },
  tiktok_video:          { width:  720, height: 1280, label: 'TikTok Video', shortLabel: 'Video', kind: 'video' },
  youtube_short:         { width:  720, height: 1280, label: 'YouTube Short', shortLabel: 'Short', kind: 'video' },
  facebook_story_video:  { width:  720, height: 1280, label: 'Facebook Story', shortLabel: 'Story', kind: 'video' },
  youtube_video:         { width: 1280, height:  720, label: 'YouTube Video', shortLabel: 'Video', kind: 'video' },
  facebook_video:        { width: 1280, height:  720, label: 'Facebook Video', shortLabel: 'Video', kind: 'video' },
  linkedin_video:        { width: 1280, height:  720, label: 'LinkedIn Video', shortLabel: 'Video', kind: 'video' },
  x_video:               { width: 1280, height:  720, label: 'X Video', shortLabel: 'Video', kind: 'video' },
}

export function gcd(a: number, b: number): number {
  return b === 0 ? a : gcd(b, a % b)
}

export function aspectRatioLabel(width: number, height: number): string {
  const g = gcd(width, height)
  return `${width / g}:${height / g}`
}

/** The presets the image form offers: image presets only. */
export const PRESETS_BY_PLATFORM: Record<string, ImagePreset[]> = {
  Instagram: ['instagram_post', 'instagram_story', 'instagram_reel_cover'],
  Facebook:  ['facebook_post', 'facebook_cover', 'facebook_story'],
  'Twitter/X': ['twitter_post', 'twitter_header'],
  LinkedIn:  ['linkedin_post', 'linkedin_banner'],
  TikTok:    ['tiktok_video_cover'],
  YouTube:   ['youtube_thumbnail', 'youtube_banner'],
}
