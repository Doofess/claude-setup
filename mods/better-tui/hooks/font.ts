/**
 * Nerd Font recognition (#340, spec #334's "Nerd Font recognition"): the mod draws its icons only where the
 * terminal's font setting names a Nerd Font, and words otherwise. Each step is a pure helper here; the hooks module
 * reads the env and the files.
 */

import { jsonc, terminalLayers, terminalProfile } from './background'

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
 * The font face Windows Terminal draws the profile `profileId` (WT_PROFILE_ID) in, from the texts of its settings
 * files (terminalSettings, undefined where one is unreadable): the profile's own face, else profiles.defaults', else
 * Terminal's default. A profile no file lists (the one a tab opened for a bare command line runs as) is drawn in
 * profiles.defaults' face. Undefined where that cannot be told: files that give different faces (Stable and Preview
 * share generated profiles' GUIDs), a fragment's profile that names no face here, or no file read.
 */
export function terminalFont(texts: readonly (string | undefined)[], profileId: string): string | undefined {
  const listed = new Set<string>()
  const unlisted = new Set<string>()
  let holds = false

  for (const text of texts) {
    const found = text === undefined ? undefined : terminalProfile(text, profileId)

    if (found === null) {
      unlisted.add(faceOf(terminalLayers(text ?? '')?.defaults ?? {}) ?? TERMINAL_DEFAULT_FACE)
    } else if (found !== undefined) {
      holds = true
      const own = faceOf(found.profile)

      // A fragment's profile that names no face here may take one from the fragment's own file, which is not read.
      if (!found.fragment || own !== undefined) {
        listed.add(own ?? faceOf(found.defaults) ?? TERMINAL_DEFAULT_FACE)
      }
    }
  }

  // Where a file lists the profile, only those that do say; else every file read speaks for its defaults.
  const faces = holds ? listed : unlisted
  return faces.size === 1 ? [...faces][0] : undefined
}
