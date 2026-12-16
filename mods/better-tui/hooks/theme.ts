/**
 * The generated themes (#358, ADR 0004): two Claude Code themes, `better-tui-dark` and `better-tui-light`, each the
 * reference colours after colour correction for the latest terminal background of its kind. A theme file holds `name`
 * (its label in `/theme`), `base` (the built-in theme unlisted keys and the syntax and markdown colours come from) and
 * `overrides`, one colour a key (code.claude.com terminal-config, "Create a custom theme"; a running session redraws
 * when its file changes, 2.1.348: agent-wiki shared/notes/claude-code/2026-12-16-custom-theme-file-mod-write-reload-2.1.348.md).
 */

import { correct, kindOf, REFERENCE_COLOURS } from './colour'

/** A generated theme for one background: its kind, its file's name in the config folder's `themes`, and its text. */
export type GeneratedTheme = { kind: 'dark' | 'light'; file: string; text: string }

/** The theme last worked out, kept until another background is asked for. */
let last: { background: string; theme: GeneratedTheme } | undefined

/**
 * The generated theme of `background`'s kind (`kindOf`, the palette's rule), every reference key corrected for it: on
 * REFERENCE the reference colours themselves. Worked out once per background.
 */
export function generatedTheme(background: string): GeneratedTheme {
  const key = background.toLowerCase()

  if (last?.background === key) {
    return last.theme
  }

  const kind = kindOf(key)
  const overrides = Object.fromEntries(Object.entries(REFERENCE_COLOURS).map(([name, hex]) => [name, correct(hex, key)]))
  const text = `${JSON.stringify({ name: `better-tui ${kind}`, base: kind, overrides }, null, 2)}\n`
  last = { background: key, theme: { kind, file: `better-tui-${kind}.json`, text } }

  return last.theme
}
