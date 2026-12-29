import { describe, expect, it } from 'vitest'

import { PLATFORM_PRESETS, PRESETS_BY_PLATFORM } from './presets'

describe('Platform Presets', () => {
  it('offers the 13 image presets, and no video preset, in the image form', () => {
    const offered = Object.values(PRESETS_BY_PLATFORM).flat()

    expect(offered).toHaveLength(13)
    expect(offered.map((id) => PLATFORM_PRESETS[id].kind)).toEqual(Array(13).fill('image'))
  })

  it('has 9 video presets, vertical or landscape at 720p', () => {
    const videoSizes = Object.values(PLATFORM_PRESETS)
      .filter((preset) => preset.kind === 'video')
      .map((preset) => `${preset.width}x${preset.height}`)

    expect(videoSizes.filter((size) => size === '720x1280')).toHaveLength(5)
    expect(videoSizes.filter((size) => size === '1280x720')).toHaveLength(4)
    expect(videoSizes).toHaveLength(9)
  })
})
