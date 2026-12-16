/**
 * Nerd Font recognition (#340, spec #334's "Nerd Font recognition"): the mod draws its icons only where the
 * terminal's font setting names a Nerd Font, and words otherwise. Each step is a pure helper here; the hooks module
 * reads the env and the files.
 */

import { jsonc, terminalProfile } from './background'

/** A font name a setting gives: a string that is not empty, else undefined. */
const named = (value: unknown): string | undefined => (typeof value === 'string' && value !== '' ? value : undefined)

/** VS Code's user settings file under `appData` (%APPDATA%), on Windows. */
export const vscodeSettings = (appData: string) => `${appData}/Code/User/settings.json`

/**
 * The font family VS Code's terminal is set to, from the text of its settings.json (JSON with comments and trailing
 * commas): `terminal.integrated.fontFamily`, else `editor.fontFamily`, which the terminal falls back to where its own
 * is unset or empty; undefined where the text sets neither or cannot be read. A family is a CSS font-family list, and
 * the terminal draws in its first family: that one, its quotes taken off.
 */
export function vscodeFont(text: string): string | undefined {
  const settings = jsonc(text)?.value
  const at = typeof settings === 'object' && settings !== null ? (settings as Record<string, unknown>) : {}
  const list = named(at['terminal.integrated.fontFamily']) ?? named(at['editor.fontFamily'])

  return named(list?.split(',')[0]?.trim().replace(/^(["'])(.*)\1$/, '$2').trim())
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

/**
 * The face a layer (a profile, or profiles.defaults) names: its `font.face`, else the older `fontFace` Terminal still
 * reads; undefined where it names none.
 */
const faceOf = (at: Record<string, unknown>): string | undefined => {
  const font = at.font
  return named(typeof font === 'object' && font !== null ? (font as Record<string, unknown>).face : undefined) ?? named(at.fontFace)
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
