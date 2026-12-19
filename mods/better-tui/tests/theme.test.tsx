// The generated themes (#358, spec #353): the two Claude Code themes the mod writes in the config folder's `themes`,
// read back from the shared fixture's files (engine.tsx), with its file calls counted.
import { expect, test } from 'claude-code/testing'

import { palette, REFERENCE_COLOURS } from '../hooks/register'
import { ANTHROPIC_ORANGE, chromaOf, contrast, distance, hasAnthropicChroma, hueGap, hueOf, luminance } from './colours'
import { engine, HINT_ROW, HOME, ID, LOCAL, STABLE, STATUS, settings, start } from './engine'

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

/**
 * Each palette colour the mod's own rows draw a word in, and the theme keys whose reference colour is that colour's
 * (palette.test.tsx's TODAY quotes each one's key; the hex values are the reference table's, palette.test.tsx's
 * MEASURED): the theme draws those keys as the rows draw the word.
 */
const SHARED = {
  text: ['text'],
  dim: ['inactive'],
  claude: ['claude', 'briefLabelClaude', 'clawd_body'], // #d77757
  success: ['success'],
  error: ['error'],
  warning: ['warning'],
  permission: ['permission', 'suggestion', 'remember', 'rate_limit_fill'], // #b1b9f9
  planMode: ['planMode'],
  autoAccept: ['autoAccept', 'merged', 'effortUltra'], // #af87ff
  ide: ['ide'],
  autoAcceptShimmer: ['autoAcceptShimmer'],
  rainbowRed: ['rainbow_red'],
  rainbowOrange: ['rainbow_orange'],
  rainbowYellow: ['rainbow_yellow'],
  rainbowGreen: ['rainbow_green'],
} as const

for (const background of ['#0C0C0C', '#f6f5f3', '#FAFAFA', '#002b36']) {
  test(`on ${background} a theme key draws the colour the mod's own rows draw for the same reference colour`, async ($, on) => {
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)

    const overrides = theme(files[DARK] ?? files[LIGHT])?.overrides ?? {}
    const ink = palette(background)

    for (const [role, keys] of Object.entries(SHARED)) {
      for (const key of keys) {
        expect([role, key, overrides[key]]).toEqual([role, key, ink[role as keyof typeof SHARED]])
      }
    }
  })
}

/**
 * The conversation's agent chips, which Claude Code fills with the theme's `<colour>_FOR_SUBAGENTS_ONLY` keys, and the
 * mod's own chips under the bar: one fill each on every background (#395), the dark theme's as measured on 2.1.348
 * (palette.test.tsx's MEASURED), black reading on each at 5.7:1 or more.
 */
const CHIP_KEYS = {
  red_FOR_SUBAGENTS_ONLY: ['chipRed', '#f04747'],
  blue_FOR_SUBAGENTS_ONLY: ['chipBlue', '#6a9bcc'],
  green_FOR_SUBAGENTS_ONLY: ['chipGreen', '#16a34a'],
  yellow_FOR_SUBAGENTS_ONLY: ['chipYellow', '#ca8a04'],
  purple_FOR_SUBAGENTS_ONLY: ['chipPurple', '#857fbd'],
  orange_FOR_SUBAGENTS_ONLY: ['chipOrange', '#d97757'],
  pink_FOR_SUBAGENTS_ONLY: ['chipPink', '#c7668a'],
  cyan_FOR_SUBAGENTS_ONLY: ['chipCyan', '#0891b2'],
} as const

for (const background of ['#0C0C0C', '#1e1e1e', '#002b36', '#f6f5f3', '#FAFAFA', '#ffffff']) {
  test(`on ${background} the theme fills the conversation's agent chips as the mod's rows fill theirs, unchanged from the dark theme`, async ($, on) => {
    // #395's review: correcting the eight keys as words moved the conversation's chips off the rows' (blue #2a5a86 on
    // #f6f5f3, where black reads at 2.9:1).
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const overrides = theme(files[DARK] ?? files[LIGHT])?.overrides ?? {}

    for (const [key, [chip, hex]] of Object.entries(CHIP_KEYS)) {
      expect([key, overrides[key], palette(background)[chip]]).toEqual([key, hex, hex])
    }
  })
}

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

/** A Windows Terminal window: its profile (WT_PROFILE_ID), whose settings are in Terminal's Stable settings file. */
const WINDOW = { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL }

test("a background change writes the theme of the new background's kind; a change that keeps the background touches no theme", async ($, on) => {
  const files: Record<string, object | string> = { [STABLE]: settings({ colorScheme: 'Campbell' }) }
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
  files[STABLE] = settings({ colorScheme: 'Campbell', font: { face: 'Consolas' } })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(themeCalls()).toHaveLength(before)

  // One Half Light (#fafafa): the light theme, for it; the dark one as it was.
  files[STABLE] = settings({ colorScheme: 'One Half Light' })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(theme(files[LIGHT])?.overrides.text).toBe(palette('#fafafa').text)
  expect(files[DARK]).toBe(dark)

  // Half written: the background stays, and so do the themes.
  const settled = themeCalls().length
  files[STABLE] = '{ "profiles": '
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(themeCalls()).toHaveLength(settled)

  // Back to Campbell: the dark theme says Campbell's colours still, so it is read and left alone.
  files[STABLE] = settings({ colorScheme: 'Campbell' })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(themeCalls().slice(settled)).toEqual([`fs.read ${DARK}`])
})

test('a session that fell back keeps its theme current once it reads its background, the same colour as the fallback too', async ($, on) => {
  // Terminal's settings half written at the start: no background read, so the fallback (#0C0C0C, for no theme setting)
  // leaves the dark file there as it is (the owner's Q243).
  const stale = '{\n  "name": "better-tui dark",\n  "base": "dark",\n  "overrides": {\n    "text": "#eeeeee"\n  }\n}\n'
  const files: Record<string, object | string> = { [STABLE]: '{ "profiles": ', [DARK]: stale }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  on('classic.FileChanged', () => ({}))
  await start($)
  expect(files[DARK]).toBe(stale)

  // Then Campbell, read: #0C0C0C as the fallback was, but read now, so the dark file is made current.
  files[STABLE] = settings({ colorScheme: 'Campbell' })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(calls.filter(call => call.startsWith('fs.write'))).toEqual([`fs.write ${DARK}`])
  expect(theme(files[DARK])?.overrides).toEqual({ ...REFERENCE_COLOURS })
})

test('under NO_COLOR no theme file is read or written, at the start or on a background change', async ($, on) => {
  // NO_COLOR in the session's own environment, where Claude Code draws no colour and no theme applies (2.1.348: agent-wiki
  // shared/notes/claude-code/2026-12-16-theme-per-session-config-dir-theme-list-no-color-2.1.348.md, section 4).
  const files: Record<string, object | string> = { [STABLE]: settings({ colorScheme: 'Campbell' }) }
  const calls: string[] = []
  engine(on, { files, calls, env: { ...WINDOW, NO_COLOR: '1' } })
  on('classic.FileChanged', () => ({}))
  await start($)

  files[STABLE] = settings({ colorScheme: 'One Half Light' })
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
  const files: Record<string, object | string> = { [STABLE]: settings({ colorScheme: 'Campbell' }) }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  const writes = () => calls.filter(call => call.startsWith('fs.write'))

  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`])
  const dark = files[DARK]

  files[STABLE] = settings({ colorScheme: 'One Half Light' })
  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`, `fs.write ${LIGHT}`])
  expect(files[DARK]).toBe(dark)
  expect(theme(files[LIGHT])?.overrides.text).toBe(palette('#fafafa').text)

  // A second light session on Solarized Light (#fdf6e3): the light theme follows it; the dark one stays.
  files[STABLE] = settings({ colorScheme: 'Solarized Light' })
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
  const files: Record<string, object | string> = { [STABLE]: settings({ colorScheme: 'Campbell' }) }
  const calls: string[] = []
  engine(on, { files, calls, env: WINDOW })
  on('classic.FileChanged', () => ({}))
  await start($)
  files[STABLE] = settings({ colorScheme: 'One Half Light' })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })

  expect(sets).toEqual([])
  expect(calls.filter(call => call.startsWith('fs.write'))).toEqual([`fs.write ${DARK}`, `fs.write ${LIGHT}`])
})

test('no theme file is read or written while a row draws', async ($, on) => {
  const files: Record<string, object | string> = { [STABLE]: settings({ colorScheme: 'One Half Light' }) }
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

test('a session that read no background writes its fallback kind only where the file is missing, and never overwrites one', async ($, on) => {
  // The owner's Q243 (2026-12-16, revising #353's Q184): only a session that read its terminal background keeps a theme
  // current. One that fell back (a headless `claude -p`, an SDK run, a window outside Terminal: no TERMINAL_BACKGROUND,
  // no WT_PROFILE_ID) writes its kind's file only so `/theme` lists it.
  let picked = 'dark'
  on('config.list', () => ({ value: [themeRow(picked)] as never }))
  const files: Record<string, object | string> = {}
  const calls: string[] = []
  engine(on, { files, calls })
  const writes = () => calls.filter(call => call.startsWith('fs.write'))

  // No file yet: written, plain dark.
  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`])
  expect(theme(files[DARK])?.overrides).toEqual({ ...REFERENCE_COLOURS })

  // A file a session that read its background wrote (its colours another background's): left byte for byte.
  const dark = '{\n  "name": "better-tui dark",\n  "base": "dark",\n  "overrides": {\n    "text": "#eeeeee"\n  }\n}\n'
  files[DARK] = dark
  await start($)
  expect(writes()).toHaveLength(1)
  expect(files[DARK]).toBe(dark)

  // The light fallback alike: missing, written; there, left.
  picked = 'light'
  await start($)
  expect(writes()).toEqual([`fs.write ${DARK}`, `fs.write ${LIGHT}`])
  const light = '{\n  "name": "better-tui light",\n  "base": "light",\n  "overrides": {\n    "text": "#1a1a1a"\n  }\n}\n'
  files[LIGHT] = light
  await start($)
  expect(writes()).toHaveLength(2)
  expect(files[LIGHT]).toBe(light)
})

/**
 * The orange family's theme keys (#385), the ones drawn from `claude`, each with the contrast band it takes on a light
 * background, the lowest at or above its floor: the words and marks 4.5:1; the shimmer 7:1, a darker step, so the
 * shimmer between it and `claude` shows (the owner's decision of 2026-12-17).
 */
const ORANGE_KEYS = {
  claude: [4.5, 4.6],
  briefLabelClaude: [4.5, 4.6],
  clawd_body: [4.5, 4.6],
  claudeShimmer: [7, 7.5],
} as const

/**
 * Each light background's orange family, worked out in Python from the published formulas (WCAG 2, Ottosson's OKLab),
 * apart from the mod: `claude` (and the keys drawn with it) at 4.51:1 and 4.50:1, the shimmer at 7.03:1 and 7.04:1.
 */
const ORANGE_ON = {
  '#f6f5f3': { claude: '#b35536', claudeShimmer: '#913616' },
  '#FAFAFA': { claude: '#b75839', claudeShimmer: '#943919' },
} as const

for (const [background, expected] of Object.entries(ORANGE_ON)) {
  test(`on ${background} better-tui-light draws the orange family in Anthropic's orange's hue and chroma at the lowest contrast of its floor or more, its shimmer apart and darker`, async ($, on) => {
    // #397, the owner's decisions of 2026-12-18, revising #385's vivid orange (about #c8430b on #f6f5f3, at the gamut's
    // edge): Anthropic's #d97757, its lightness lowered only until it reads at its floor, its chroma giving way only to sRGB.
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const overrides = theme(files[LIGHT])?.overrides ?? {}

    for (const [key, [floor, below]] of Object.entries(ORANGE_KEYS)) {
      const own = overrides[key] ?? ''
      const c = contrast(own, background.toLowerCase())
      const off = hueGap(hueOf(own), hueOf(ANTHROPIC_ORANGE))
      expect([key, c >= floor && c < below ? 'lowest' : c, hasAnthropicChroma(own) ? 'chroma' : chromaOf(own), off <= 1 ? 'hue' : off]).toEqual([key, 'lowest', 'chroma', 'hue'])
    }

    expect([overrides.claude, overrides.briefLabelClaude, overrides.clawd_body, overrides.claudeShimmer]).toEqual([
      expected.claude,
      expected.claude,
      expected.claude,
      expected.claudeShimmer,
    ])

    // The logo's and the spinner's shimmer moves between the two: 1.1.2's pair on #f6f5f3 (#903717 and #703010) sat
    // 0.071 apart in OKLab; the pair keeps at least that, the shimmer the darker.
    const d = distance(overrides.claude ?? '', overrides.claudeShimmer ?? '')
    const darker = luminance(overrides.claudeShimmer ?? '') < luminance(overrides.claude ?? '')
    expect([d >= 0.07 ? 'apart' : d, darker]).toEqual(['apart', true])
  })
}

/**
 * 1.1.2's generated themes on a dark background and a light one, as its colour module worked them out in this test
 * kit (2026-12-17, the release's colour.ts and theme.ts).
 */
const RELEASED: Record<string, Record<string, string>> = {
  '#1e1e1e': {
    text: '#ffffff', inverseText: '#181818', inactive: '#b0b0b0', inactiveShimmer: '#c7c7c7', subtle: '#5a5a5a', suggestion: '#b7bfff', remember: '#b7bfff',
    permission: '#b7bfff', permissionShimmer: '#d4dbff', claude: '#e28160', claudeShimmer: '#f2a686', success: '#58c36e', error: '#ff7d8d', warning: '#ffc843',
    warningShimmer: '#ffe358', merged: '#b694ff', promptBorder: '#939393', promptBorderShimmer: '#aeaeae', planMode: '#54a197', autoAccept: '#b694ff', bashBorder: '#ff70b8',
    ide: '#5795dd', fastMode: '#ff8841', fastModeShimmer: '#ffaf5f', effortUltra: '#b694ff', rainbow_red: '#f76961', rainbow_red_shimmer: '#ffa39b', rainbow_orange: '#fe935f',
    rainbow_orange_shimmer: '#ffc095', rainbow_yellow: '#ffc864', rainbow_yellow_shimmer: '#ffe4a5', rainbow_green: '#98cf89', rainbow_green_shimmer: '#bdeab8', rainbow_blue: '#8ab2e5', rainbow_blue_shimmer: '#b9d2f5',
    rainbow_indigo: '#a58cd3', rainbow_indigo_shimmer: '#c9baec', rainbow_violet: '#d28bbd', rainbow_violet_shimmer: '#ecb9d7', diffAdded: '#2d6635', diffRemoved: '#863440', diffAddedDimmed: '#516254',
    diffRemovedDimmed: '#745258', diffAddedWord: '#45b16a', diffRemovedWord: '#c06476', userMessageBackground: '#3c3c3c', userMessageBackgroundHover: '#474747', bashMessageBackgroundColor: '#4c464b', memoryBackgroundColor: '#414b51',
    selectionBg: '#305983', composerSidebarBackground: '#313131', rate_limit_fill: '#b7bfff', rate_limit_empty: '#5a5d7b', briefLabelYou: '#81bcf0', briefLabelClaude: '#e28160', autoAcceptShimmer: '#d4bbff',
    clawd_body: '#e28160', clawd_background: '#181818', professionalBlue: '#73a5d6', chromeYellow: '#ffc229', red_FOR_SUBAGENTS_ONLY: '#fd5351', blue_FOR_SUBAGENTS_ONLY: '#73a5d6', green_FOR_SUBAGENTS_ONLY: '#2bae55',
    yellow_FOR_SUBAGENTS_ONLY: '#d4931d', purple_FOR_SUBAGENTS_ONLY: '#908ac9', orange_FOR_SUBAGENTS_ONLY: '#e48160', pink_FOR_SUBAGENTS_ONLY: '#d37195', cyan_FOR_SUBAGENTS_ONLY: '#239dbe',
  },
  '#f6f5f3': {
    text: '#000000', inverseText: '#fdfdfd', inactive: '#4a4a4a', inactiveShimmer: '#383838', subtle: '#a0a0a0', suggestion: '#4a4e86', remember: '#4a4e86',
    permission: '#4a4e86', permissionShimmer: '#202543', claude: '#903717', claudeShimmer: '#703010', success: '#006124', error: '#a60c39', warning: '#6b4f00',
    warningShimmer: '#282100', merged: '#6639ab', promptBorder: '#636363', promptBorderShimmer: '#4b4b4b', planMode: '#005e56', autoAccept: '#6639ab', bashBorder: '#a60069',
    ide: '#135497', fastMode: '#863a00', fastModeShimmer: '#5d3300', effortUltra: '#6639ab', rainbow_red: '#a5181d', rainbow_red_shimmer: '#762422', rainbow_orange: '#8e3900',
    rainbow_orange_shimmer: '#522700', rainbow_yellow: '#6f4d00', rainbow_yellow_shimmer: '#281c00', rainbow_green: '#2c5e1c', rainbow_green_shimmer: '#042d02', rainbow_blue: '#274c77', rainbow_blue_shimmer: '#1e314d',
    rainbow_indigo: '#6a5293', rainbow_indigo_shimmer: '#42345e', rainbow_violet: '#7f3f6e', rainbow_violet_shimmer: '#512a43', diffAdded: '#71ac76', diffRemoved: '#f1949c', diffAddedDimmed: '#8d9f90',
    diffRemovedDimmed: '#ba959a', diffAddedWord: '#006932', diffRemovedWord: '#b3596b', userMessageBackground: '#c9c9c9', userMessageBackgroundHover: '#b9b9b9', bashMessageBackgroundColor: '#bdb7bd', memoryBackgroundColor: '#acb8be',
    selectionBg: '#7ca8d6', composerSidebarBackground: '#dadada', rate_limit_fill: '#4a4e86', rate_limit_empty: '#9397b8', briefLabelYou: '#074875', briefLabelClaude: '#903717', autoAcceptShimmer: '#624688',
    clawd_body: '#903717', clawd_background: '#fdfdfd', professionalBlue: '#2a5a86', chromeYellow: '#443100', red_FOR_SUBAGENTS_ONLY: '#c91726', blue_FOR_SUBAGENTS_ONLY: '#2a5a86', green_FOR_SUBAGENTS_ONLY: '#006e2d',
    yellow_FOR_SUBAGENTS_ONLY: '#774f00', purple_FOR_SUBAGENTS_ONLY: '#645e99', orange_FOR_SUBAGENTS_ONLY: '#9a3e1e', pink_FOR_SUBAGENTS_ONLY: '#a3466a', cyan_FOR_SUBAGENTS_ONLY: '#006f89',
  },
}

/**
 * The five keys Claude Code 2.1.352 draws in new colours (#398; agent-wiki
 * shared/notes/claude-code/2026-12-18-dark-table-2.1.352.md, section 1), on each background of RELEASED: each the new
 * reference colour moved by colour correction, worked out in Python from the published formulas (WCAG 2, Ottosson's
 * OKLab: the step from #0C0C0C scaled to the room the background leaves, the contrast held between the lower of 4.5:1
 * and the colour's own on #0C0C0C, and that, by a 20-step search of lightness), apart from the mod. The same script
 * gives RELEASED's 1.1.2 values from the 2.1.348 colours. No word is drawn in any of the five now: each is below 4.5:1 on
 * #0C0C0C (diffAddedWord's #147d19 at 3.70:1, its #38a660 was at 6.33:1), so each keeps its own contrast. But on
 * light the two changed-word fills, which colour correction alone made #2f9130 and #d86975 there (1.1.5), are then
 * lightened under the diff's text (#403, DIFF_WORDS_ON).
 */
const CHANGED_352: Record<keyof typeof RELEASED, Record<string, string>> = {
  '#1e1e1e': { diffAdded: '#235623', diffAddedWord: '#258827', diffRemovedWord: '#b24755', bashMessageBackgroundColor: '#3c3c3c', selectionBg: '#24568a' },
  '#f6f5f3': { diffAdded: '#89c087', diffAddedWord: '#4eae4d', diffRemovedWord: '#e97884', bashMessageBackgroundColor: '#c9c9c9', selectionBg: '#76abe4' },
}

for (const [background, colours] of Object.entries(RELEASED)) {
  test(`on ${background} the generated theme keeps 1.1.2's colours, but on light the orange family's, 2.1.352's five and the agent chips`, async ($, on) => {
    // #385: the orange family on a light background changes; #398: so do the five keys 2.1.352 changed; #395: the eight
    // agent chips are the dark theme's on every background (CHIP_KEYS' test); #403: on light the diff's fills take
    // their own rule (DIFF_WORDS_ON's test). Every colour drawn from the other keys stays.
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const written = theme(files[DARK] ?? files[LIGHT])
    const kept = (key: string) =>
      !(key in (CHANGED_352[background] ?? {})) && !(key in CHIP_KEYS) && (written?.base === 'dark' || !(key in ORANGE_KEYS || DIFF_FILLS.has(key)))

    expect(Object.keys(written?.overrides ?? {}).sort()).toEqual(Object.keys(colours).sort())

    for (const [key, hex] of Object.entries(colours).filter(([key]) => kept(key))) {
      expect([key, written?.overrides[key]]).toEqual([key, hex])
    }
  })
}

for (const [background, colours] of Object.entries(CHANGED_352)) {
  test(`on ${background} the generated theme draws 2.1.352's five changed keys from their new reference colours`, async ($, on) => {
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const overrides = theme(files[DARK] ?? files[LIGHT])?.overrides ?? {}

    for (const [key, hex] of Object.entries(colours)) {
      expect([key, overrides[key], overrides[key] === RELEASED[background]?.[key]]).toEqual([key, hex, false])
    }

    // 2.1.352's bash background is its user message background, #323232 (the note above): the theme draws the two alike.
    expect(overrides.bashMessageBackgroundColor).toBe(overrides.userMessageBackground)
  })
}

/**
 * The diff's text on a light terminal: #333333, measured live on 2.1.352 under better-tui-light on #f6f5f3 (#403). It
 * is the light base's syntax colour, which no key of the generated theme sets (the theme's `text` is the mod's own,
 * near black), so the changed-word fills are made to read under it.
 */
const DIFF_TEXT = '#333333'

/** Each changed-word fill and the line fill it is drawn inside. */
const WORD_LINE = { diffAddedWord: 'diffAdded', diffRemovedWord: 'diffRemoved' } as const

/** The diff's four fills, words and lines: on light each takes a rule of its own (#403), not the terminal's contrast. */
const DIFF_FILLS: ReadonlySet<string> = new Set([...Object.keys(WORD_LINE), ...Object.values(WORD_LINE)])

/**
 * better-tui-light's changed-word fills (#403): 1.1.5's (#2f9130 and #d86975 on #f6f5f3, where DIFF_TEXT read at 3.14
 * and 3.73:1) lightened by OKLab lightness alone to the darkest at which DIFF_TEXT reads at 4.5:1, worked out in Python
 * from the published formulas (WCAG 2, Ottosson's OKLab), apart from the mod: 4.50 to 4.53:1 on each.
 */
const DIFF_WORDS_ON = {
  '#f6f5f3': { diffAddedWord: '#4eae4d', diffRemovedWord: '#e97884' },
  '#FAFAFA': { diffAddedWord: '#4fae4e', diffRemovedWord: '#e87983' },
  '#ffffff': { diffAddedWord: '#4eae4d', diffRemovedWord: '#e97983' },
  // #405: greyer light backgrounds, a warm one among them (Belafonte Day's #d5ccba).
  '#e0e0e0': { diffAddedWord: '#4eae4d', diffRemovedWord: '#e87983' },
  '#d0d0d0': { diffAddedWord: '#4fae4d', diffRemovedWord: '#e97884' },
  '#c8c8c8': { diffAddedWord: '#51ae50', diffRemovedWord: '#e97884' },
  '#d5ccba': { diffAddedWord: '#4fae4d', diffRemovedWord: '#e97983' },
} as const

/**
 * The least OKLab distance a word fill keeps from its line fill (the owner's ruling of 2026-12-19, #403): the repo's
 * own "apart" step, the orange family's shimmer pair's (0.07). The removed pair on #f6f5f3 fell short of it, 0.066
 * apart (dark's removed pair, 0.105).
 */
const WORD_STEP = 0.07

/**
 * better-tui-light's line fills (#403, the owner's ruling of 2026-12-19; #405): each as colour correction gives it, but
 * lightened by OKLab lightness alone, its hue held, only as far as it takes to be the lighter of its pair and stand
 * WORD_STEP from its word fill, worked out in Python as above. On #f6f5f3 only the removed line moves, to #f3969d,
 * 0.0715 apart; on #FAFAFA and #ffffff each stands that far apart already (added 0.115 and 0.127; removed 0.077 and
 * 0.087), and on #e0e0e0 the added one (0.071). On a greyer background colour correction leaves a line fill darker than
 * the word fill DIFF_TEXT needs (#d0d0d0's #6ca26b and #d17780, in 1.1.6's first build), so it is lightened past it.
 */
const LINES_ON = {
  '#f6f5f3': { diffAdded: { corrected: '#89c087', drawn: '#89c087' }, diffRemoved: { corrected: '#f1949c', drawn: '#f3969d' } },
  '#FAFAFA': { diffAdded: { corrected: '#8dc48b', drawn: '#8dc48b' }, diffRemoved: { corrected: '#f598a0', drawn: '#f598a0' } },
  '#ffffff': { diffAdded: { corrected: '#91c88f', drawn: '#91c88f' }, diffRemoved: { corrected: '#fa9ba4', drawn: '#fa9ba4' } },
  '#e0e0e0': { diffAdded: { corrected: '#79af77', drawn: '#79af77' }, diffRemoved: { corrected: '#df848c', drawn: '#f3969d' } },
  '#d0d0d0': { diffAdded: { corrected: '#6ca26b', drawn: '#79af77' }, diffRemoved: { corrected: '#d17780', drawn: '#f3969e' } },
  '#c8c8c8': { diffAdded: { corrected: '#679c65', drawn: '#7bb179' }, diffRemoved: { corrected: '#ca717a', drawn: '#f3969e' } },
  '#d5ccba': { diffAdded: { corrected: '#6b9f69', drawn: '#79ad76' }, diffRemoved: { corrected: '#ce757e', drawn: '#f3969e' } },
} as const

for (const [background, expected] of Object.entries(DIFF_WORDS_ON)) {
  test(`on ${background} better-tui-light's changed-word fills read under the diff text at the lowest of 4.5:1 or more, in their hue, a step from the line fills`, async ($, on) => {
    const files: Record<string, object | string> = {}
    engine(on, { files, env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const overrides = theme(files[LIGHT])?.overrides ?? {}

    for (const [key, line] of Object.entries(WORD_LINE)) {
      const own = overrides[key] ?? ''
      const fill = overrides[line] ?? ''
      const c = contrast(own, DIFF_TEXT)
      const off = hueGap(hueOf(own), hueOf(REFERENCE_COLOURS[key as keyof typeof WORD_LINE]))
      const d = distance(own, fill)
      // Further from the background than its line fill, as on dark: the darker of the two here.
      const step = d >= WORD_STEP && luminance(own) < luminance(fill)
      expect([key, c >= 4.5 && c < 4.6 ? 'lowest' : c, off <= 1 ? 'hue' : off, step ? 'step' : d]).toEqual([key, 'lowest', 'hue', 'step'])
    }

    expect({ diffAddedWord: overrides.diffAddedWord, diffRemovedWord: overrides.diffRemovedWord }).toEqual(expected)

    // Each line fill: the diff text reads on it too, in its corrected hue, and where it moved, no further than the step
    // needs.
    for (const [word, key] of Object.entries(WORD_LINE)) {
      const { corrected, drawn } = LINES_ON[background as keyof typeof LINES_ON][key]
      const line = overrides[key] ?? ''
      const c = contrast(line, DIFF_TEXT)
      const off = hueGap(hueOf(line), hueOf(corrected))
      const d = distance(line, overrides[word] ?? '')
      const least = line === corrected || d < WORD_STEP + 0.005
      expect([key, line, c >= 4.5 ? 'reads' : c, off <= 1 ? 'hue' : off, least ? 'least' : d]).toEqual([key, drawn, 'reads', 'hue', 'least'])
    }
  })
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
    // An agent chip's fill is read against its black name, not the background (#395; CHIP_KEYS' test), and a
    // changed-word fill against the diff's text, and a line fill against its word fill (#403; DIFF_WORDS_ON's test).
    const ownRule = (key: string) => key in CHIP_KEYS || DIFF_FILLS.has(key)
    for (const [key, hex] of Object.entries(REFERENCE_COLOURS).filter(([key]) => !ownRule(key))) {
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
