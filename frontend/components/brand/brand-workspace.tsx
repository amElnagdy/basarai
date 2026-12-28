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

const LIGHT_TEXT = '#FFFFFF'
const DARK_INK = '#0B1220'

function relativeLuminance(hex: string): number {
  const toLinear = (v: number) => (v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4))
  const r = toLinear(parseInt(hex.slice(0, 2), 16) / 255)
  const g = toLinear(parseInt(hex.slice(2, 4), 16) / 255)
  const b = toLinear(parseInt(hex.slice(4, 6), 16) / 255)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrastRatio(lumA: number, lumB: number): number {
  const lighter = Math.max(lumA, lumB)
  const darker = Math.min(lumA, lumB)
  return (lighter + 0.05) / (darker + 0.05)
}

const LIGHT_TEXT_LUMINANCE = relativeLuminance('FFFFFF')
const DARK_INK_LUMINANCE = relativeLuminance('0B1220')

/**
 * Readable text color for a solid `--brand` fill, by WCAG 2.1 contrast ratio.
 */
export function onBrandTextColor(hex: string): string {
  const c = normalizeHex(hex)
  if (!c) return LIGHT_TEXT
  const lum = relativeLuminance(c)
  return contrastRatio(lum, DARK_INK_LUMINANCE) > contrastRatio(lum, LIGHT_TEXT_LUMINANCE)
    ? DARK_INK
    : LIGHT_TEXT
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
