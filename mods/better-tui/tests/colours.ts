// The colour measures the palette and theme tests share, each from its published formula, independent of the mod's
// colour module: WCAG 2's contrast and Ottosson's OKLab (https://bottosson.github.io/posts/oklab/), in polar form too.

/** A `#rrggbb` colour's channels, 0 to 255. */
export const rgb = (hex: string): [number, number, number] => [1, 3, 5].map(i => Number.parseInt(hex.slice(i, i + 2), 16)) as [number, number, number]

const linear = (hex: string) => rgb(hex).map(c => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4)) as [number, number, number]

/** WCAG 2's relative luminance. */
export const luminance = (hex: string): number => {
  const [r, g, b] = linear(hex)
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** WCAG 2's contrast ratio of two `#rrggbb` colours, 1 to 21. */
export const contrast = (a: string, b: string): number => {
  const [low, high] = [luminance(a), luminance(b)].sort((p, q) => p - q) as [number, number]
  return (high + 0.05) / (low + 0.05)
}

/** OKLab from sRGB by Ottosson's published matrices: lightness, a and b. */
export const oklab = (hex: string): [number, number, number] => {
  const [r, g, b] = linear(hex)
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

/** OKLab distance between two colours. */
export const distance = (a: string, b: string): number => {
  const [p, q] = [oklab(a), oklab(b)]
  return Math.hypot(...p.map((v, i) => v - (q[i] as number)))
}

/** OKLCH hue, degrees. */
export const hueOf = (hex: string): number => {
  const [, a, b] = oklab(hex)
  return ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360
}

/** OKLCH chroma. */
export const chromaOf = (hex: string): number => {
  const [, a, b] = oklab(hex)
  return Math.hypot(a, b)
}

/** Degrees between two hues, either way round. */
export const hueGap = (a: number, b: number): number => Math.abs(((a - b + 540) % 360) - 180)

/** Whether a colour is at the edge of sRGB: a channel spent, so no more chroma fits at its lightness and hue. */
export const atGamutEdge = (hex: string): boolean => rgb(hex).some(v => v === 0 || v === 255)

/**
 * Anthropic's orange, the primary accent of its brand guidelines (anthropics/skills, skills/brand-guidelines/SKILL.md:
 * "Orange: `#d97757`"): OKLCH chroma 0.1308, hue 38.76.
 */
export const ANTHROPIC_ORANGE = '#d97757'

/**
 * Whether a colour has ANTHROPIC_ORANGE's chroma: within rounding, or less where sRGB cuts it at the gamut's edge;
 * never more.
 */
export const hasAnthropicChroma = (hex: string): boolean => {
  const gap = chromaOf(ANTHROPIC_ORANGE) - chromaOf(hex)
  return gap > -0.003 && (gap < 0.003 || atGamutEdge(hex))
}
