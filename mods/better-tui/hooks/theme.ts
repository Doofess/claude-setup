/**
 * The generated themes (#358, ADR 0004): two Claude Code themes, `better-tui-dark` and `better-tui-light`, each the
 * reference colours after colour correction for the latest terminal background of its kind. A theme file holds `name`
 * (its label in `/theme`), `base` (the built-in theme unlisted keys and the syntax and markdown colours come from) and
 * `overrides`, one colour a key (code.claude.com terminal-config, "Create a custom theme"; a running session redraws
 * when its file changes, 2.1.348: agent-wiki shared/notes/claude-code/2026-12-16-custom-theme-file-mod-write-reload-2.1.348.md).
 */
import type { EngineInterface } from 'claude-code'

import { correctKey, type Kind, kindOf, REFERENCE_COLOURS, type ReferenceKey } from './colour'
import { folders, noColourIn } from './home'

/** A generated theme for one background: its kind, its file's name in the config folder's `themes`, and its text. */
export type GeneratedTheme = { kind: Kind; file: string; text: string }

/** The theme last worked out, kept until another background is asked for. */
let last: { background: string; theme: GeneratedTheme } | undefined

/**
 * The generated theme of `background`'s kind (`kindOf`, the palette's rule), every reference key corrected for it
 * (`correctKey`: the orange family in Anthropic's orange on light, the agent chips as the rows' own, the changed-word
 * diff fills on light lightened under the diff's text, any other as the palette corrects a word in that colour): on
 * REFERENCE the reference colours themselves. Worked out once per background.
 */
export function generatedTheme(background: string): GeneratedTheme {
  const key = background.toLowerCase()

  if (last?.background === key) {
    return last.theme
  }

  const kind = kindOf(key)
  const overrides = Object.fromEntries((Object.keys(REFERENCE_COLOURS) as ReferenceKey[]).map(name => [name, correctKey(name, key)]))
  const text = `${JSON.stringify({ name: `better-tui ${kind}`, base: kind, overrides }, null, 2)}\n`
  last = { background: key, theme: { kind, file: `better-tui-${kind}.json`, text } }

  return last.theme
}

/**
 * The terminal background a session draws on, and whether it read it (TERMINAL_BACKGROUND or Terminal's settings) or
 * fell back to the one Claude Code's theme gives (background.ts).
 */
export type Found = { background: string; read: boolean }

/**
 * Keeps the generated theme of the found background's kind in the config folder's `themes`. A background read keeps it
 * current: written only where the file's text would change, as another session of that kind may have written it
 * already (an unreadable file is written). A fallback (a headless `claude -p`, an SDK run, a window outside Terminal)
 * writes it only where there is no file yet, so `/theme` lists it, and never overwrites one (the owner's Q243). A file
 * it cannot write stays as it was. None under NO_COLOR, where no theme applies (2.1.348, observed), nor where no
 * config folder is known.
 */
async function keepTheme($: EngineInterface, { background, read }: Found): Promise<void> {
  const { config } = await folders($)

  if (config === '' || (await noColourIn($))) {
    return
  }

  const { file, text } = generatedTheme(background)
  const path = `${config}/themes/${file}`
  const write = read ? (await $.fs.read(path).catch(() => undefined)) !== text : !(await $.fs.exists(path).catch(() => true))

  if (write) {
    await $.fs.write(path, text).catch(() => undefined)
  }
}

/**
 * The background a session last kept its generated theme for, lower case, and whether it read it; none before its
 * start.
 */
export type Themed = { background?: string; read?: boolean }

/**
 * Keeps the generated theme for the background found (#358): at a session's start (which empties `themed` first) for
 * the background found, and on a change of Terminal's settings where the background changed with it, or was read where
 * it fell back before (the same colour, but now the file is kept current). None where no background was found (a
 * settings file that cannot be read now keeps the last).
 */
export async function themeFor($: EngineInterface, themed: Themed, found: Found | undefined): Promise<void> {
  if (found === undefined) {
    return
  }

  const background = found.background.toLowerCase()

  if (background === themed.background && (themed.read === true || !found.read)) {
    return
  }

  themed.background = background
  themed.read = found.read
  await keepTheme($, found)
}
