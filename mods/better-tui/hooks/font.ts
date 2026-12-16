/**
 * Nerd Font recognition (#340, spec #334's "Nerd Font recognition"): the mod draws its icons only where the
 * terminal's font setting names a Nerd Font, and words otherwise. Each step is a pure helper here; the hooks module
 * reads the env and the files.
 */

import { jsonc, type ProfileLayers, profileValue } from './background'

/** A setting's value as text: a string that is not empty, else undefined. */
const nonEmpty = (value: unknown): string | undefined => (typeof value === 'string' && value !== '' ? value : undefined)

/** VS Code's user settings file under `appData` (%APPDATA%), on Windows. */
export const vscodeSettings = (appData: string) => `${appData}/Code/User/settings.json`

/**
 * The font family list VS Code's terminal is set to, from the text of its settings.json (JSON with comments and
 * trailing commas): `terminal.integrated.fontFamily`, else `editor.fontFamily`, which the terminal falls back to where
 * its own is unset or empty; undefined where the text sets neither or cannot be read.
 */
export function vscodeFont(text: string): string | undefined {
  const settings = jsonc(text)?.value
  const at = typeof settings === 'object' && settings !== null ? (settings as Record<string, unknown>) : {}

  return nonEmpty(at['terminal.integrated.fontFamily']) ?? nonEmpty(at['editor.fontFamily'])
}

/** The face Windows Terminal draws a profile in where neither it nor profiles.defaults names one. */
export const TERMINAL_DEFAULT_FACE = 'Cascadia Mono'

/**
 * A font setting that holds a Nerd Font: a list (Windows Terminal's `font.face`, VS Code's font family) whose glyphs
 * the first name lacks fall through to the later names in order, so any name in it counts. A Nerd Font's name has
 * "Nerd Font" in it, or ends in the word NF, NFM or NFP, the short family names Nerd Fonts v3 gives each font; names
 * are matched in any case, as Windows looks fonts up.
 */
export function nerdFont(setting: string): boolean {
  return fontFamilies(setting).some(name => /nerd font/i.test(name) || /(?:^|\s)NF[MP]?$/i.test(name))
}

/**
 * The names in a font list, as Windows Terminal reads its `font.face` (`til::iterate_font_families`, PR #16821) and
 * as CSS reads a font-family: commas split; `"` or `'` quote a name, the quotes dropped and the other kind literal
 * inside; a backslash takes the next character as it is; spaces outside quotes are trimmed and collapsed; an empty
 * name is skipped, and a name whose quote is never closed is dropped.
 */
function fontFamilies(setting: string): string[] {
  const names: string[] = []
  let name = ''
  let quote: string | undefined
  let space = false

  const add = (char: string) => {
    name += space && name !== '' ? ` ${char}` : char
    space = false
  }

  for (let i = 0; i < setting.length; i++) {
    const char = setting[i] as string

    if (char === '\\' && i + 1 < setting.length) {
      add(setting[++i] as string)
    } else if (quote !== undefined) {
      if (char === quote) {
        quote = undefined
      } else {
        name += char
      }
    } else if (char === '"' || char === "'") {
      quote = char
      if (space && name !== '') {
        name += ' '
      }
      space = false
    } else if (char === ',') {
      if (name !== '') {
        names.push(name)
      }
      name = ''
      space = false
    } else if (/\s/.test(char)) {
      space = true
    } else {
      add(char)
    }
  }

  if (quote === undefined && name !== '') {
    names.push(name)
  }

  return names
}

/**
 * The face a layer (a profile, or profiles.defaults) names: its `font.face`, else the older `fontFace` Terminal still
 * reads; undefined where it names none.
 */
const faceOf = (at: Record<string, unknown>): string | undefined => {
  const font = at.font
  return nonEmpty(typeof font === 'object' && font !== null ? (font as Record<string, unknown>).face : undefined) ?? nonEmpty(at.fontFace)
}

/**
 * The font face Windows Terminal draws the profile `profileId` (WT_PROFILE_ID) in, from the texts of its settings
 * files (terminalSettings) and fragment files (fragmentFolders), undefined where one is unreadable, the profile found
 * and layered as its background is (profileValue). Undefined where that cannot be told.
 */
export function terminalFont(texts: readonly (string | undefined)[], profileId: string, fragments: readonly (string | undefined)[] = []): string | undefined {
  return profileValue(texts, profileId, fontOf, fragments)
}

/**
 * The face a profile's layers give it, field by field as Terminal resolves `font`: the first layer that names one,
 * else Terminal's default; null where a fragment not read may name it.
 */
function fontOf({ layers, complete }: ProfileLayers): string | null {
  for (const layer of layers) {
    const face = faceOf(layer)

    if (face !== undefined) {
      return face
    }
  }

  return complete ? TERMINAL_DEFAULT_FACE : null
}
