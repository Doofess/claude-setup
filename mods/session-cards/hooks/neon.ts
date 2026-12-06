/**
 * The `neon` effect of chalk-animation 2.0.3 (MIT, https://github.com/bokub/chalk-animation), ported because a
 * mod cannot import npm packages and the library prints ANSI on its own timer.
 * Its copyright notice and licence text are in ../THIRD_PARTY_NOTICES.md.
 *
 * Its algorithm: frame `n` every 500 ms; even frames are dim, odd frames bold. Its own colours (rgb 88,80,85 and
 * 213,70,242) are replaced by Fable's gold, the theme's `warning` key in both frames, so it follows light and dark.
 */
export const NEON_MS = 500

export function neon(frame: number): { color: 'warning'; bold: boolean; dimColor: boolean } {
  return frame % 2 === 0
    ? { color: 'warning', bold: false, dimColor: true }
    : { color: 'warning', bold: true, dimColor: false }
}
