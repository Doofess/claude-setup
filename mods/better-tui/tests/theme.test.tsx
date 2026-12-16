// The generated themes (#358, spec #353): the two Claude Code themes the mod writes in the config folder's `themes`,
// read back from the shared fixture's files (engine.tsx), with its file calls counted.
import { expect, test } from 'claude-code/testing'

import { palette, REFERENCE_COLOURS } from '../hooks/register'
import { engine, HINT_ROW, HOME, STATUS, start } from './engine'

/** The config folder with no CLAUDE_CONFIG_DIR: `.claude` in the home folder, as Claude Code finds it. */
const THEMES = `${HOME}/.claude/themes`
const DARK = `${THEMES}/better-tui-dark.json`
const LIGHT = `${THEMES}/better-tui-light.json`

/** A theme file as Claude Code reads it (code.claude.com terminal-config, "Create a custom theme"): name, base, overrides. */
type Theme = { name: string; base: string; overrides: Record<string, string> }

const theme = (text: object | string | undefined): Theme | undefined => (typeof text === 'string' ? (JSON.parse(text) as Theme) : undefined)

test('a session on #0C0C0C writes better-tui-dark: base dark, and every reference key at its reference colour', async ($, on) => {
  const files: Record<string, object | string> = {}
  engine(on, { files, env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  const written = theme(files[DARK])
  expect(written?.name).toBe('better-tui dark')
  expect(written?.base).toBe('dark')
  expect(written?.overrides).toEqual({ ...REFERENCE_COLOURS })
  expect(files[LIGHT]).toBeUndefined()
})

test("a session's start writes its theme only where the file's text would change", async ($, on) => {
  const files: Record<string, object | string> = {}
  const calls: string[] = []
  engine(on, { files, calls, env: { TERMINAL_BACKGROUND: '#1e1e1e' } })
  const writes = () => calls.filter(call => call.startsWith('fs.write'))

  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`])
  const first = files[DARK]

  // A second session on the same background: the file already says it.
  await start($)
  expect(writes()).toHaveLength(1)
  expect(files[DARK]).toBe(first)

  // Another dark session wrote its own background's colours since: the file is the latest background's again.
  files[DARK] = (first as string).replace(/"text": "#[0-9a-f]{6}"/, '"text": "#123456"')
  await start($)
  expect(writes()).toHaveLength(2)
  expect(files[DARK]).toBe(first)
})

/** A Windows Terminal window: its profile (WT_PROFILE_ID) and Terminal's Stable settings file, as background.test.tsx's. */
const ID = '{3ad42e7b-e073-5f3e-ac57-1c259ffa86a8}'
const LOCAL = `${HOME}/AppData/Local`
const STABLE = `${LOCAL}/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json`
const WINDOW = { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL }
/** Terminal's settings with the profile in `scheme` (one Terminal bundles), `more` beside it. */
const scheme = (name: string, more: object = {}) => JSON.stringify({ profiles: { list: [{ guid: ID, name: 'PowerShell', colorScheme: name, ...more }] } })

test("a background change writes the theme of the new background's kind; a change that keeps the background touches no theme", async ($, on) => {
  const files: Record<string, object | string> = { [STABLE]: scheme('Campbell') }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  // No settings hook answers the classic event: it settles with nothing of its own (d.ts ClassicResultOf).
  on('classic.FileChanged', () => ({}))
  await start($)
  const dark = files[DARK]
  expect(theme(dark)?.overrides.text).toBe('#ffffff')
  const themeCalls = () => calls.filter(call => call.includes('/themes/'))
  const before = themeCalls().length

  // The profile's font changed, its scheme did not: the background stays, and no theme file is read or written.
  files[STABLE] = scheme('Campbell', { font: { face: 'Consolas' } })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(themeCalls()).toHaveLength(before)

  // One Half Light (#fafafa): the light theme, for it; the dark one as it was.
  files[STABLE] = scheme('One Half Light')
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(theme(files[LIGHT])?.overrides.text).toBe(palette('#fafafa').text)
  expect(files[DARK]).toBe(dark)

  // Half written: the background stays, and so do the themes.
  const settled = themeCalls().length
  files[STABLE] = '{ "profiles": '
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(themeCalls()).toHaveLength(settled)

  // Back to Campbell: the dark theme says Campbell's colours still, so it is read and left alone.
  files[STABLE] = scheme('Campbell')
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(themeCalls().slice(settled)).toEqual([`fs.read ${DARK}`])
})

test('under NO_COLOR no theme file is read or written, at the start or on a background change', async ($, on) => {
  // NO_COLOR in the session's own environment, where Claude Code draws no colour and no theme applies (2.1.348: agent-wiki
  // shared/notes/claude-code/2026-12-16-theme-per-session-config-dir-theme-list-no-color-2.1.348.md, section 4).
  const files: Record<string, object | string> = { [STABLE]: scheme('Campbell') }
  const calls: string[] = []
  engine(on, { files, calls, env: { ...WINDOW, NO_COLOR: '1' } })
  on('classic.FileChanged', () => ({}))
  await start($)

  files[STABLE] = scheme('One Half Light')
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(calls.filter(call => call.includes('/themes/'))).toEqual([])
  expect([files[DARK], files[LIGHT]]).toEqual([undefined, undefined])
})

/**
 * The `/config` menu's theme row, as `$.config.list()` gives it (d.ts 2.1.348 ConfigRow; observed: `kind: "choice"`, its
 * value the setting as written, `custom:<slug>` for a custom theme, and only the built-in names in `options`: the
 * 2026-12-16 per-session theme note above, section 3).
 */
const themeRow = (value: string) => ({
  key: 'theme',
  label: 'Theme',
  kind: 'choice' as const,
  value,
  options: ['auto', 'dark', 'light', 'light-daltonized', 'dark-daltonized', 'light-ansi', 'dark-ansi'],
  provider: { plugin: 'engine' },
  isLocked: false,
})

test("a background the mod cannot read writes the theme of its fallback's kind: plain dark, or light for a light theme", async ($, on) => {
  // #353's clarification of 2026-12-16: the fallback is #0C0C0C, plain dark, unless the picked theme says light (a
  // light built-in, or a custom theme whose file has a light base, better-tui-light included): #f6f5f3, and the light
  // theme for it. A Terminal window whose settings file is not there reads no background.
  let picked = 'dark'
  on('config.list', () => ({ value: [themeRow(picked)] as never }))
  const files: Record<string, object | string> = {}
  engine(on, { files, env: WINDOW })

  for (const [setting, kind, background] of [
    ['dark', 'dark', '#0c0c0c'],
    ['auto', 'dark', '#0c0c0c'],
    ['light', 'light', '#f6f5f3'],
    ['light-daltonized', 'light', '#f6f5f3'],
    // The light theme's own file, which the case before wrote with base light, says the theme is light.
    ['custom:better-tui-light', 'light', '#f6f5f3'],
    ['custom:better-tui-dark', 'dark', '#0c0c0c'],
  ] as const) {
    // Each session finds only what it writes; the light theme's file stays for the case that picks it.
    delete files[DARK]

    if (setting !== 'custom:better-tui-light') {
      delete files[LIGHT]
    }

    picked = setting
    await start($)
    const written = theme(files[kind === 'dark' ? DARK : LIGHT])
    expect([setting, written?.base, files[kind === 'dark' ? LIGHT : DARK]]).toEqual([setting, kind, undefined])
    expect([setting, written?.overrides.text]).toEqual([setting, palette(background).text])
  }

  // Plain dark is the reference colours themselves.
  picked = 'dark'
  await start($)
  expect(theme(files[DARK])?.overrides).toEqual({ ...REFERENCE_COLOURS })
})

test('a dark and a light session each write only their own theme; two light ones leave it to the latest background', async ($, on) => {
  // The kit runs one session a test: the sessions here start one after another in one config folder, each in its own
  // Terminal window's colours, as sessions in two windows do (the per-session theme note above, section 1: one file,
  // several sessions).
  const files: Record<string, object | string> = { [STABLE]: scheme('Campbell') }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  const writes = () => calls.filter(call => call.startsWith('fs.write'))

  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`])
  const dark = files[DARK]

  files[STABLE] = scheme('One Half Light')
  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`, `fs.write ${LIGHT}`])
  expect(files[DARK]).toBe(dark)
  expect(theme(files[LIGHT])?.overrides.text).toBe(palette('#fafafa').text)

  // A second light session on Solarized Light (#fdf6e3): the light theme follows it; the dark one stays.
  files[STABLE] = scheme('Solarized Light')
  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`, `fs.write ${LIGHT}`, `fs.write ${LIGHT}`])
  expect(theme(files[LIGHT])?.overrides.text).toBe(palette('#fdf6e3').text)
  expect(files[DARK]).toBe(dark)
})

test("the mod never sets the user's theme, and writes no file but its own two themes", async ($, on) => {
  // `config.set` is raised for every `/config` row a plugin's `$.config.set` changes (d.ts 2.1.348 at 6406); a theme
  // pick in `/theme` raises it too (the per-session theme note above, section 3).
  const sets: unknown[] = []
  on('config.set', (_, e) => {
    sets.push(e)
    return { value: e.value } as never
  })
  on('config.list', () => ({ value: [themeRow('custom:better-tui-dark')] as never }))
  const files: Record<string, object | string> = { [STABLE]: scheme('Campbell') }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  on('classic.FileChanged', () => ({}))
  await start($)
  files[STABLE] = scheme('One Half Light')
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })

  expect(sets).toEqual([])
  expect(calls.filter(call => call.startsWith('fs.write'))).toEqual([`fs.write ${DARK}`, `fs.write ${LIGHT}`])
})

test('no theme file is read or written while a row draws', async ($, on) => {
  const files: Record<string, object | string> = { [STABLE]: scheme('One Half Light') }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  on('classic.FileChanged', () => ({}))
  await start($)
  const started = calls.length

  // The status bar, the hint line and a command's output card (d.ts 2.1.348 StatusLine, PromptHint, CommandOutput props).
  for (const target of [
    STATUS(200),
    HINT_ROW('? for shortcuts', 124),
    { plugin: 'better-tui', surface: 'terminal', component: 'CommandOutput', requestId: 'c1', props: { command: 'review', args: '', text: 'done', isErrored: false } },
  ] as const) {
    const ui = await $.ui.mount(target)
    await ui.unmount()
  }

  expect(calls.slice(started)).toEqual([])
})

/** WCAG 2's contrast ratio of two `#rrggbb` colours, from the spec's formulas. */
const contrast = (a: string, b: string) => {
  const luminance = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map(i => Number.parseInt(hex.slice(i, i + 2), 16) / 255).map(c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)) as [number, number, number]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const [low, high] = [luminance(a), luminance(b)].sort((p, q) => p - q) as [number, number]
  return (high + 0.05) / (low + 0.05)
}

for (const background of ['#f6f5f3', '#FAFAFA', '#ffffff']) {
  test(`a session on ${background} writes better-tui-light: base light, every reference key, each word colour at 4.5:1 or more`, async ($, on) => {
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)

    const written = theme(files[LIGHT])
    expect(written?.name).toBe('better-tui light')
    expect(written?.base).toBe('light')
    expect(Object.keys(written?.overrides ?? {}).sort()).toEqual(Object.keys(REFERENCE_COLOURS).sort())
    expect(files[DARK]).toBeUndefined()

    // A colour that reads at 4.5:1 or more on #0C0C0C (a word's) reads so on this background too; one below it there
    // (a fill, a border: `subtle`, the diff backgrounds) keeps the contrast it has there (#355's colour correction).
    for (const [key, hex] of Object.entries(REFERENCE_COLOURS)) {
      const own = written?.overrides[key] ?? ''
      const there = contrast(hex, '#0c0c0c')
      const here = contrast(own, background.toLowerCase())
      const kept = there >= 4.5 ? here >= 4.5 : Math.abs(here - there) < 0.05
      expect([key, /^#[0-9a-f]{6}$/.test(own), kept]).toEqual([key, true, true])
    }

    // The theme's text and dim text are the mod's own rows' (the palette's `text` and `dim`): one look.
    expect([written?.overrides.text, written?.overrides.inactive]).toEqual([palette(background).text, palette(background).dim])
  })
}
