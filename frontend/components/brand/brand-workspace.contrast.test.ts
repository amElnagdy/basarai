import { describe, expect, it } from 'vitest'
import { BASAR_ACCENT, normalizeHex, onBrandTextColor } from './brand-workspace'

/**
 * Brand text contrast: the text drawn on a solid `--brand` fill must reach
 * at least 4.5:1 WCAG contrast against that fill.
 */
const MIN_CONTRAST = 4.5

function relativeLuminance(hex: string): number {
  const c = normalizeHex(hex)
  if (!c) throw new Error(`invalid hex: ${hex}`)
  const toLinear = (v: number) => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))
  const r = toLinear(parseInt(c.slice(0, 2), 16) / 255)
  const g = toLinear(parseInt(c.slice(2, 4), 16) / 255)
  const b = toLinear(parseInt(c.slice(4, 6), 16) / 255)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrastRatio(a: string, b: string): number {
  const la = relativeLuminance(a)
  const lb = relativeLuminance(b)
  const [hi, lo] = la > lb ? [la, lb] : [lb, la]
  return (hi + 0.05) / (lo + 0.05)
}

/** 16 levels per channel (0, 17, 34, ... 255) = 4096 colors covering the RGB cube. */
function sampleBrandColors(): string[] {
  const levels = Array.from({ length: 16 }, (_, i) => Math.round((i * 255) / 15))
  const hex = (n: number) => n.toString(16).padStart(2, '0')
  const colors: string[] = []
  for (const r of levels) for (const g of levels) for (const b of levels) {
    colors.push(`#${hex(r)}${hex(g)}${hex(b)}`)
  }
  return colors
}

describe('onBrandTextColor contrast', () => {
  it('keeps at least 4.5:1 contrast for the default BASAR accent', () => {
    const text = onBrandTextColor(BASAR_ACCENT)
    expect(contrastRatio(BASAR_ACCENT, text)).toBeGreaterThanOrEqual(MIN_CONTRAST)
  })

  it('keeps at least 4.5:1 contrast for every sampled brand color', () => {
    const failures: { brand: string; text: string; ratio: number }[] = []
    for (const brand of sampleBrandColors()) {
      const text = onBrandTextColor(brand)
      const ratio = contrastRatio(brand, text)
      if (ratio < MIN_CONTRAST) failures.push({ brand, text, ratio: Math.round(ratio * 100) / 100 })
    }
    // Report the count and the worst offenders so the failure is readable.
    const worst = [...failures].sort((a, b) => a.ratio - b.ratio).slice(0, 5)
    expect(
      failures.length,
      `${failures.length} brand colors below ${MIN_CONTRAST}:1; worst: ${JSON.stringify(worst)}`,
    ).toBe(0)
  })
})
