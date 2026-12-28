import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, resolve } from 'node:path'
import { describe, it } from 'node:test'
import { fileURLToPath } from 'node:url'
import ts from 'typescript'

const __dirname = dirname(fileURLToPath(import.meta.url))
const BRAND_WORKSPACE_PATH = resolve(__dirname, '../brand-workspace.tsx')
const STEP_COLORS_PATH = resolve(__dirname, '../../kit/steps/step-colors.tsx')

function loadBrandWorkspace() {
  const source = readFileSync(BRAND_WORKSPACE_PATH, 'utf8')
  const { outputText } = ts.transpileModule(source, {
    fileName: BRAND_WORKSPACE_PATH,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
      esModuleInterop: true,
    },
  })
  const mod = { exports: {} }
  const req = createRequire(BRAND_WORKSPACE_PATH)
  const fn = new Function('exports', 'require', 'module', '__filename', '__dirname', outputText)
  fn(mod.exports, req, mod, BRAND_WORKSPACE_PATH, dirname(BRAND_WORKSPACE_PATH))
  return mod.exports
}

function loadCuratedColors() {
  const source = readFileSync(STEP_COLORS_PATH, 'utf8')
  const match = source.match(/const CURATED\s*=\s*\[([\s\S]*?)\]/)
  assert.ok(match, 'Expected CURATED palette array in step-colors.tsx')
  const colors = [...match[1].matchAll(/#[0-9A-Fa-f]{6}/g)].map((m) => m[0].toUpperCase())
  assert.ok(colors.length > 0, 'Expected at least one color in CURATED palette')
  return colors
}

function parseHex(hex) {
  let normalized = hex.trim().replace(/^#/, '')
  if (/^[0-9a-f]{3}$/i.test(normalized)) {
    normalized = normalized
      .split('')
      .map((c) => c + c)
      .join('')
  }
  assert.match(normalized, /^[0-9a-f]{6}$/i, `Expected valid hex color, got "${hex}"`)
  return [
    parseInt(normalized.slice(0, 2), 16) / 255,
    parseInt(normalized.slice(2, 4), 16) / 255,
    parseInt(normalized.slice(4, 6), 16) / 255,
  ]
}

// WCAG 2.1 relative luminance (IEC 61966-2-1 linearization threshold 0.04045)
function relativeLuminance(hex) {
  const toLinear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  const [r, g, b] = parseHex(hex).map(toLinear)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrastRatio(hexA, hexB) {
  const lumA = relativeLuminance(hexA)
  const lumB = relativeLuminance(hexB)
  const lighter = Math.max(lumA, lumB)
  const darker = Math.min(lumA, lumB)
  return (lighter + 0.05) / (darker + 0.05)
}

const WCAG_AA_NORMAL_TEXT = 4.5
const LIGHT_TEXT = '#FFFFFF'
const DARK_INK = '#0B1220'

const { onBrandTextColor } = loadBrandWorkspace()
const CURATED_COLORS = loadCuratedColors()

describe('onBrandTextColor WCAG contrast', () => {
  it('meets WCAG AA (4.5:1) for every curated swatch in step-colors.tsx', () => {
    const failures = []
    for (const bg of CURATED_COLORS) {
      const fg = onBrandTextColor(bg)
      const ratio = contrastRatio(fg, bg)
      if (ratio < WCAG_AA_NORMAL_TEXT) {
        failures.push(
          `${bg} -> ${fg} (contrast ${ratio.toFixed(2)}:1 < ${WCAG_AA_NORMAL_TEXT}:1; ` +
            `vs ${LIGHT_TEXT}: ${contrastRatio(LIGHT_TEXT, bg).toFixed(2)}:1, ` +
            `vs ${DARK_INK}: ${contrastRatio(DARK_INK, bg).toFixed(2)}:1)`
        )
      }
    }
    assert.deepEqual(failures, [], `Curated swatches failing WCAG AA:\n${failures.join('\n')}`)
  })

  for (const [label, bg] of [
    ['yellow-600 / amber (CURATED)', '#CA8A04'],
    ['amber-600 (Tailwind)', '#D97706'],
    ['amber-500 (Tailwind)', '#F59E0B'],
    ['orange-600 (CURATED)', '#EA580C'],
    ['orange-500 (Tailwind)', '#F97316'],
    ['green-600 (CURATED)', '#16A34A'],
    ['green-500 (Tailwind)', '#22C55E'],
    ['teal-600 (CURATED)', '#0D9488'],
  ]) {
    it(`meets WCAG AA (4.5:1) for ${label} (${bg})`, () => {
      const fg = onBrandTextColor(bg)
      const ratio = contrastRatio(fg, bg)
      assert.ok(
        ratio >= WCAG_AA_NORMAL_TEXT,
        `${label} (${bg}) returned ${fg} with contrast ${ratio.toFixed(2)}:1, expected >= ${WCAG_AA_NORMAL_TEXT}:1`
      )
    })
  }

  it('meets WCAG AA (4.5:1) for extreme light and dark colors', () => {
    for (const bg of ['#FFFFFF', '#F8FAFC', '#000000', '#0B1220', '#0F172A']) {
      const fg = onBrandTextColor(bg)
      const ratio = contrastRatio(fg, bg)
      assert.ok(
        ratio >= WCAG_AA_NORMAL_TEXT,
        `${bg} returned ${fg} with contrast ${ratio.toFixed(2)}:1, expected >= ${WCAG_AA_NORMAL_TEXT}:1`
      )
    }
  })

  it('meets WCAG AA (4.5:1) for shorthand, lowercase, and unprefixed hex inputs', () => {
    for (const bg of ['ea580c', '#ca8a04', ' 16a34a ', '#0f0', '#fff', '000']) {
      const fg = onBrandTextColor(bg)
      const ratio = contrastRatio(fg, bg)
      assert.ok(
        ratio >= WCAG_AA_NORMAL_TEXT,
        `"${bg}" returned ${fg} with contrast ${ratio.toFixed(2)}:1, expected >= ${WCAG_AA_NORMAL_TEXT}:1`
      )
    }
  })

  it('picks at least as much contrast as the better of white and dark ink for mid-tones', () => {
    for (const bg of ['#808080', '#767676', '#E07020', '#10B981', '#EC4899', '#EF4444']) {
      const fg = onBrandTextColor(bg)
      const actual = contrastRatio(fg, bg)
      const best = Math.max(contrastRatio(LIGHT_TEXT, bg), contrastRatio(DARK_INK, bg))
      assert.ok(
        actual + 1e-9 >= best,
        `${bg} returned ${fg} (${actual.toFixed(2)}:1), less than best option (${best.toFixed(2)}:1)`
      )
    }
  })

  it('falls back to white for invalid or empty input', () => {
    assert.equal(onBrandTextColor(''), LIGHT_TEXT)
    assert.equal(onBrandTextColor('not-a-color'), LIGHT_TEXT)
  })
})
