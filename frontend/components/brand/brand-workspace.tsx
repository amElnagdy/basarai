'use client'

/**
 * The app wears the brand. One wrapper sets --brand / --on-brand from
 * kit colors[0]; descendants re-mix hover, ring, and weak fills.
 *
 * Accent only — never paint a large surface or body copy with the raw hex.
 * The same vars are copied onto documentElement so Radix portals (dialogs,
 * toasts) still resolve the workspace accent.
 */
import * as React from 'react'
import { useEffect } from 'react'

/** Basar's own default accent (petrol) when a brand has no kit color yet. */
export const BASAR_ACCENT = '#1E6E82'

/**
 * Readable text color for a solid `--brand` fill, by WCAG relative luminance.
 */
// Pure black: #0B1220 caps mid-tone brands near 4.33:1, below the 4.5:1 floor.
const ON_BRAND_DARK = '#000000'
const ON_BRAND_LIGHT = '#FFFFFF'

export function onBrandTextColor(hex: string): string {
  const c = normalizeHex(hex)
  if (!c) return ON_BRAND_LIGHT
  const toLinear = (v: number) => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))
  const r = toLinear(parseInt(c.slice(0, 2), 16) / 255)
  const g = toLinear(parseInt(c.slice(2, 4), 16) / 255)
  const b = toLinear(parseInt(c.slice(4, 6), 16) / 255)
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
  // Pick whichever text color gives the higher WCAG contrast ratio.
  const dark = relativeLuminanceOfHex(ON_BRAND_DARK)
  const contrastWithLight = 1.05 / (luminance + 0.05)
  const contrastWithDark = (luminance + 0.05) / (dark + 0.05)
  return contrastWithDark > contrastWithLight ? ON_BRAND_DARK : ON_BRAND_LIGHT
}

function relativeLuminanceOfHex(hex: string): number {
  const c = hex.replace(/^#/, '')
  const toLinear = (v: number) => (v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))
  const r = toLinear(parseInt(c.slice(0, 2), 16) / 255)
  const g = toLinear(parseInt(c.slice(2, 4), 16) / 255)
  const b = toLinear(parseInt(c.slice(4, 6), 16) / 255)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** Accepts #abc / #aabbcc / aabbcc. Returns 6 hex chars, or null if invalid. */
export function normalizeHex(input: string): string | null {
  if (!input) return null
  let c = input.trim().replace(/^#/, '')
  if (/^[0-9a-f]{3}$/i.test(c)) c = c.split('').map((x) => x + x).join('')
  return /^[0-9a-f]{6}$/i.test(c) ? c.toUpperCase() : null
}

/** Same rule as backend KitAnswers.colors: # plus exactly six hex digits. */
export function isKitColor(input: string): boolean {
  return /^#[0-9A-Fa-f]{6}$/.test(input)
}

export function formatHex(input: string): string {
  const c = normalizeHex(input)
  return c ? `#${c}` : input
}

export interface BrandWorkspaceProps {
  color?: string | null
  className?: string
  children: React.ReactNode
  /** When false, only the wrapper is re-skinned. Nested previews must not own documentElement. */
  syncRoot?: boolean
}

export function BrandWorkspace({
  color,
  className,
  children,
  syncRoot = true,
}: BrandWorkspaceProps) {
  const normalized = normalizeHex(color ?? '')
  const brand = normalized ? `#${normalized}` : BASAR_ACCENT
  const onBrand = onBrandTextColor(brand)

  useEffect(() => {
    if (!syncRoot) return
    const root = document.documentElement
    const previousBrand = root.style.getPropertyValue('--brand')
    const previousOnBrand = root.style.getPropertyValue('--on-brand')
    root.style.setProperty('--brand', brand)
    root.style.setProperty('--on-brand', onBrand)
    return () => {
      if (previousBrand) root.style.setProperty('--brand', previousBrand)
      else root.style.removeProperty('--brand')
      if (previousOnBrand) root.style.setProperty('--on-brand', previousOnBrand)
      else root.style.removeProperty('--on-brand')
    }
  }, [brand, onBrand, syncRoot])

  return (
    <div
      className={className}
      style={
        {
          '--brand': brand,
          '--on-brand': onBrand,
        } as React.CSSProperties
      }
    >
      {children}
    </div>
  )
}
