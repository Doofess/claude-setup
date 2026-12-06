/**
 * The `neon` effect of chalk-animation 2.0.3 (MIT, https://github.com/bokub/chalk-animation), ported because a
 * mod cannot import npm packages and the library prints ANSI on its own timer.
 * Its copyright notice and licence text are in ../THIRD_PARTY_NOTICES.md.
 *
 * Its algorithm: frame `n` every 500 ms; even frames are dim, odd frames bold. Its own colours (rgb 88,80,85 and
 * 213,70,242) are replaced by Fable's family key, `bashBorder`, in both frames, so it follows light and dark and
 * stays apart from the effort levels' keys.
 */
export const NEON_MS = 500

export function neon(frame: number): { color: 'bashBorder'; bold: boolean; dimColor: boolean } {
  return frame % 2 === 0
    ? { color: 'bashBorder', bold: false, dimColor: true }
    : { color: 'bashBorder', bold: true, dimColor: false }
}
