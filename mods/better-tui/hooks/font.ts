/**
 * Nerd Font recognition (#340, spec #334's "Nerd Font recognition"): the mod draws its icons only where the
 * terminal's font setting names a Nerd Font, and words otherwise. Each step is a pure helper here; the hooks module
 * reads the env and the files.
 */

import { jsonc, terminalProfile } from './background'

/** VS Code's user settings file under `appData` (%APPDATA%), on Windows. */
export const vscodeSettings = (appData: string) => `${appData}/Code/User/settings.json`

/**
 * The font family VS Code's terminal is set to, from the text of its settings.json (JSON with comments and trailing
 * commas): `terminal.integrated.fontFamily`, or undefined where the text does not set it or cannot be read.
 */
export function vscodeFont(text: string): string | undefined {
  const read = jsonc(text)
  const settings = read?.value
  const family = typeof settings === 'object' && settings !== null ? (settings as Record<string, unknown>)['terminal.integrated.fontFamily'] : undefined

  return typeof family === 'string' && family !== '' ? family : undefined
}

/** The face Windows Terminal draws a profile in where neither it nor profiles.defaults names one. */
export const TERMINAL_DEFAULT_FACE = 'Cascadia Mono'

/**
 * A font setting that names a Nerd Font: one with "Nerd Font" in it, or ending in the word NF, NFM or NFP, the short
 * family names Nerd Fonts v3 gives each font. Font names are matched in any case, as Windows looks fonts up.
 */
export function nerdFont(name: string): boolean {
  return /nerd font/i.test(name) || /(?:^|\s)NF[MP]?$/i.test(name.trim())
}

/** The `face` of a layer's `font` object, or undefined where it names none. */
const faceOf = (at: Record<string, unknown>): string | undefined => {
  const font = at.font
  const face = typeof font === 'object' && font !== null ? (font as Record<string, unknown>).face : undefined
  return typeof face === 'string' && face !== '' ? face : undefined
}

/**
 * The font face Windows Terminal draws the profile `profileId` (WT_PROFILE_ID) in, from the text of its settings.json:
 * the profile's own, else profiles.defaults', else Terminal's default. Null where the file does not say (no such
 * profile, or a fragment's that names no face here); undefined where the text cannot be read as settings text.
 */
export function terminalFont(text: string, profileId: string): string | null | undefined {
  const found = terminalProfile(text, profileId)

  if (found === undefined || found === null) {
    return found
  }

  const own = faceOf(found.profile)

  if (found.fragment && own === undefined) {
    return null
  }

  return own ?? faceOf(found.defaults) ?? TERMINAL_DEFAULT_FACE
}
