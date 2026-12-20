import { expect, test } from 'claude-code/testing'

import { envBackground, palette, resolveBackground, terminalBackground, terminalSettings, themeBackground, themeFile } from '../hooks/register'
import { CWD, engine, HINT_ROW, HOME, ID, LOCAL, plain, type Raise, STABLE, STATUS, settings, start, themeHint } from './engine'

test('TERMINAL_BACKGROUND takes #rrggbb or rrggbb in any case; anything else moves on', () => {
  expect(envBackground('#F6F5F3')).toBe('#f6f5f3')
  expect(envBackground('0c0C0c')).toBe('#0c0c0c')

  for (const invalid of [undefined, '', ' #ffffff', '#fff', 'fff', '#12345', '#1234567', 'ggggggg', '#gg0000', 'rgb(1,2,3)', '##ffffff']) {
    expect([invalid, envBackground(invalid)]).toEqual([invalid, undefined])
  }
})

test("Terminal's settings: the profile's own background", () => {
  expect(terminalBackground(settings({ background: '#FDF6E3', colorScheme: 'Campbell' }), ID)).toBe('#fdf6e3')
})

test("Terminal's settings: the background of the profile's scheme, one of the file's own", () => {
  const schemes = { schemes: [{ name: 'Other', background: '#000000' }, { name: 'Ubuntu Light', background: '#F8F8F8' }] }
  expect(terminalBackground(settings({ colorScheme: 'Ubuntu Light' }, schemes), ID)).toBe('#f8f8f8')
})

/**
 * The schemes Terminal bundles, each with its background, as its defaults.json lists them (Windows Terminal
 * 1.25.3131.0 on this PC, `C:\Program Files\WindowsApps\Microsoft.WindowsTerminal_1.25.3131.0_x64__8wekyb3d8bbwe\
 * defaults.json`, read 2026-12-14); a settings file names one without defining it.
 */
const BUNDLED = {
  Dimidium: '#141414',
  Ottosson: '#000000',
  Campbell: '#0c0c0c',
  'Campbell Powershell': '#012456',
  Vintage: '#000000',
  'One Half Dark': '#282c34',
  'One Half Light': '#fafafa',
  'Solarized Dark': '#002b36',
  'Solarized Light': '#fdf6e3',
  'Tango Dark': '#000000',
  'Tango Light': '#ffffff',
  'Dark+': '#1e1e1e',
  'VSCode Dark Modern': '#1f1f1f',
  'VSCode Light Modern': '#ffffff',
  CGA: '#000000',
  'IBM 5153': '#000000',
} as const

test("Terminal's settings: a scheme Terminal bundles, by the table of its own", () => {
  for (const [name, background] of Object.entries(BUNDLED)) {
    expect([name, terminalBackground(settings({ colorScheme: name }), ID)]).toEqual([name, background])
  }
})

test("Terminal's settings: a profile that says neither takes profiles.defaults' background, then its scheme's", () => {
  const withDefaults = (defaults: object, profile: object = {}) =>
    JSON.stringify({ profiles: { defaults, list: [{ guid: ID, name: 'PowerShell', ...profile }] }, schemes: [{ name: 'Mine', background: '#EEEEEE' }] })

  expect(terminalBackground(withDefaults({ background: '#F6F5F3', colorScheme: 'Campbell' }), ID)).toBe('#f6f5f3')
  expect(terminalBackground(withDefaults({ colorScheme: 'Mine' }), ID)).toBe('#eeeeee')
  expect(terminalBackground(withDefaults({ colorScheme: 'Tango Light' }), ID)).toBe('#ffffff')
  // The profile's own scheme comes before the defaults' scheme.
  expect(terminalBackground(withDefaults({ colorScheme: 'Tango Light' }, { colorScheme: 'Mine' }), ID)).toBe('#eeeeee')
})

test("Terminal's settings: any background, the defaults' too, comes before any scheme, the profile's own too", () => {
  // Terminal resolves `background` and `colorScheme` each on its own (profile, then profiles.defaults), applies the
  // scheme, then a resolved background over it (microsoft/terminal TerminalSettings.cpp `_ApplyAppearanceSettings`;
  // agent-wiki shared/notes/windows/2026-12-14-wt-profile-background-precedence.md): profile background, defaults
  // background, profile scheme, defaults scheme, Campbell.
  const file = (defaults: object, profile: object) =>
    JSON.stringify({ profiles: { defaults, list: [{ guid: ID, name: 'PowerShell', ...profile }] }, schemes: [{ name: 'Mine', background: '#EEEEEE' }] })

  expect(terminalBackground(file({ background: '#F6F5F3' }, { colorScheme: 'Mine' }), ID)).toBe('#f6f5f3')
  expect(terminalBackground(file({ background: '#F6F5F3' }, { background: '#101010', colorScheme: 'Mine' }), ID)).toBe('#101010')
  // A scheme name that matches nothing moves on down the list: the defaults' scheme, then Campbell.
  expect(terminalBackground(file({ colorScheme: 'Mine' }, { colorScheme: 'Nowhere' }), ID)).toBe('#eeeeee')
  expect(terminalBackground(file({ colorScheme: 'Nowhere' }, { colorScheme: 'Nowhere either' }), ID)).toBe('#0c0c0c')
})

test("Terminal's settings are JSON with comments and trailing commas", () => {
  const text = `// Terminal's own header comment
{
  "$schema": "https://aka.ms/terminal-profiles-schema", // a URL is no comment
  "profiles": {
    /* the profiles */
    "defaults": {},
    "list": [
      { "guid": "${ID}", "name": "a // b /* c */", "colorScheme": "Mine", },
    ],
  },
  "schemes": [{ "name": "Mine", "background": "#ABCDEF", /* light */ },],
}
`
  expect(terminalBackground(text, ID)).toBe('#abcdef')
})

test("Terminal's settings saved with a UTF-8 byte order mark are read as the same settings", () => {
  // An editor that saves UTF-8 with a BOM (Notepad's "UTF-8 with BOM") puts U+FEFF first; Terminal reads the file
  // still. The d.ts (2.1.346, `$.fs.read`: "Reads a file and returns its text") does not say whether the read drops it.
  expect(terminalBackground(`\u{FEFF}${settings({ background: '#FDF6E3' })}`, ID)).toBe('#fdf6e3')
  expect(themeBackground('custom:mine', `\u{FEFF}${JSON.stringify({ base: 'light' })}`)).toBe('#f6f5f3')
})

test("Terminal's settings: an unknown profile says nothing (null); a file that is not JSON is unreadable (undefined)", () => {
  expect(terminalBackground(settings({ background: '#ffffff' }), '{00000000-0000-0000-0000-000000000000}')).toBeNull()
  expect(terminalBackground(settings({ background: '#ffffff' }), '')).toBeNull()
  // One file that does not hold the profile says nothing of it; where no file holds it, resolveBackground takes the
  // files' profiles.defaults (a tab opened for a bare command line, below).
  const defaults = JSON.stringify({ profiles: { defaults: { background: '#ffffff' }, list: [] } })
  expect(terminalBackground(defaults, ID)).toBeNull()
  expect(resolveBackground({ profileId: ID, terminal: [defaults], fallback: '#0C0C0C' })).toBe('#ffffff')

  for (const broken of ['', '{', '{"profiles": {"list": [}', '{"a": 1} x']) {
    expect([broken, terminalBackground(broken, ID)]).toEqual([broken, undefined])
  }

  // JSON, but no settings: read, and saying nothing.
  for (const other of ['null', '[1, 2]', '{"profiles": 3}']) {
    expect([other, terminalBackground(other, ID)]).toEqual([other, null])
  }
})

test("Terminal's settings: a fragment's profile, and a scheme pair that follows Windows' light or dark mode, say nothing", () => {
  const file = (profile: object, defaults: object = { colorScheme: 'Campbell' }) =>
    JSON.stringify({ profiles: { defaults, list: [{ guid: ID, name: 'Ubuntu', ...profile }] } })

  // A fragment's profile carries the fragment's `source` (Microsoft.WSL's, as this PC's settings.json has it). One
  // settings file reads no fragment, and a fragment's `background` would come before any scheme, the entry's too
  // (the 2026-12-16 layering note): so a scheme alone says nothing, a background does.
  expect(terminalBackground(file({ source: 'Microsoft.WSL' }), ID)).toBeNull()
  expect(terminalBackground(file({ source: 'Microsoft.WSL', colorScheme: 'Tango Light' }), ID)).toBeNull()
  expect(terminalBackground(file({ source: 'Microsoft.WSL', background: '#FFFFFF' }), ID)).toBe('#ffffff')
  expect(terminalBackground(file({ source: 'Microsoft.WSL' }, { background: '#FAFAFA' }), ID)).toBe('#fafafa')
  // Terminal's own profile generators' sources (Windows.Terminal.PowershellCore on this PC) are no fragment.
  expect(terminalBackground(file({ source: 'Windows.Terminal.PowershellCore' }), ID)).toBe('#0c0c0c')

  const pair = { light: 'One Half Light', dark: 'One Half Dark' }
  expect(terminalBackground(file({ colorScheme: pair }), ID)).toBeNull()
  expect(terminalBackground(file({}, { colorScheme: pair }), ID)).toBeNull()
})

test("Terminal's settings: a profile whose file names no colour anywhere is in Campbell, Terminal's default scheme", () => {
  // A profile's colorScheme defaults to "Campbell" (Learn's profile appearance page, in agent-wiki
  // shared/notes/windows/2026-12-06-light-backgrounds-and-bg-query.md, section 1).
  expect(terminalBackground(JSON.stringify({ profiles: { defaults: {}, list: [{ guid: ID }] } }), ID)).toBe('#0c0c0c')
  expect(terminalBackground(JSON.stringify({ profiles: { list: [{ guid: ID }] } }), ID)).toBe('#0c0c0c')
})

test("Terminal's settings: profiles as a bare list, the form Terminal's own defaults.json keeps, and a guid in any case", () => {
  const text = JSON.stringify({ profiles: [{ guid: ID.toUpperCase(), colorScheme: 'Solarized Light' }] })
  expect(terminalBackground(text, ID)).toBe('#fdf6e3')
})

test("the fallback from Claude Code's theme: a light one gives #f6f5f3, anything else #0C0C0C", () => {
  // The theme row's value is the setting as written (observed on 2.1.346: `custom:clear`, `auto`, `dark` unset; agent-wiki
  // shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 4); its options name the built-ins.
  for (const light of ['light', 'light-daltonized', 'light-ansi']) {
    expect([light, themeBackground(light)]).toEqual([light, '#f6f5f3'])
  }

  // The mod ships no themes (#339): a plugin theme's name says nothing, the retired clear-light's included, as the
  // settings may still name it until the installer moves it (#337).
  for (const dark of [undefined, '', 'auto', 'dark', 'dark-daltonized', 'dark-ansi', 'custom:clear', 'custom:session-cards:clear-light']) {
    expect([dark, themeBackground(dark)]).toEqual([dark, '#0C0C0C'])
  }

  // A custom theme is light when its file says `base: light`; its base is one of the built-ins (2.1.337's loader, in
  // agent-wiki shared/notes/claude-code/2026-12-06-theme-light-mode-facts-2.1.337.md, section 4).
  expect(themeBackground('custom:paper', '{ "name": "Paper", "base": "light", "overrides": {} }')).toBe('#f6f5f3')
  expect(themeBackground('custom:paper', '{ "base": "light-daltonized" }')).toBe('#f6f5f3')
  expect(themeBackground('custom:clear', '{ "name": "Clear", "base": "dark", "overrides": {} }')).toBe('#0C0C0C')
  expect(themeBackground('custom:paper', '{ "name": "Paper" }')).toBe('#0C0C0C')
  expect(themeBackground('custom:paper', 'not json')).toBe('#0C0C0C')
})

test("Terminal's settings files: Stable's, Preview's and the unpackaged build's", () => {
  // Stable's was read on this PC (the 2026-12-13 note, section 2). Preview's is its package's LocalState the same way,
  // the package family `microsoft.windowsterminalpreview_8wekyb3d8bbwe` in winget's index on this PC (source
  // 2026.1213.1930.43, table pfns2). The unpackaged build's folder is `Microsoft\Windows Terminal\` under
  // %LOCALAPPDATA% (Terminal 1.25.3131.0's Microsoft.Terminal.Settings.Model.dll, UTF-16 at byte 1793732, beside
  // `settings.json` at 1701064).
  expect(terminalSettings('C:/Users/me/AppData/Local')).toEqual([
    'C:/Users/me/AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json',
    'C:/Users/me/AppData/Local/Packages/Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe/LocalState/settings.json',
    'C:/Users/me/AppData/Local/Microsoft/Windows Terminal/settings.json',
  ])
})

test("a custom theme's file: a user's in the config folder's themes, a plugin's in its root's themes where the root is known", () => {
  // `custom:<slug>` is `<config dir>/themes/<slug>.json`; a plugin's theme is `custom:<plugin>:<name>`, its file
  // `themes/<name>.json` under the plugin's root (agent-wiki shared/notes/claude-code/2026-12-06-theme-light-mode-facts-2.1.337.md,
  // section 4, and 2026-12-06-mod-statusline-replacement-2.1.337.md, section 7, observed with `custom:sbprobe:probe-t`).
  // The root is the one `plugin.register` named (d.ts 2.1.353 PluginRegisterInput `root`, 11769).
  const roots = new Map([['designer', 'C:/Users/me/.claude/plugins/cache/m/designer/1.0.0']])
  expect(themeFile('custom:paper', 'C:/Users/me/.claude')).toBe('C:/Users/me/.claude/themes/paper.json')
  expect(themeFile('custom:paper', 'C:/Users/me/.claude', roots)).toBe('C:/Users/me/.claude/themes/paper.json')
  expect(themeFile('custom:designer:dusk', 'C:/Users/me/.claude', roots)).toBe('C:/Users/me/.claude/plugins/cache/m/designer/1.0.0/themes/dusk.json')

  // A plugin whose root the mod never learnt (one with a hooks module ordered before the mod, whose plugin.register it
  // does not hear: agent-wiki shared/notes/claude-code/2026-12-20-plugin-register-themes-only-2.1.353.md, section 2),
  // and names it cannot read.
  for (const none of [undefined, 'dark', 'light', 'auto', 'custom:better-tui:clear-light', 'custom:other-plugin:paper', 'custom:', 'custom:../x', 'custom:a:b:c']) {
    expect([none, themeFile(none, 'C:/Users/me/.claude', roots)]).toEqual([none, undefined])
  }

  for (const none of ['custom:designer:', 'custom:designer:../x', 'custom:designer:a\\b', 'custom::dusk']) {
    expect([none, themeFile(none, 'C:/Users/me/.claude', roots)]).toEqual([none, undefined])
  }

  expect(themeFile('custom:designer:dusk', 'C:/Users/me/.claude')).toBeUndefined()
})

test('the order: TERMINAL_BACKGROUND, then Terminal (not with TERM_PROGRAM set), then the fallback', () => {
  const light = settings({ colorScheme: 'One Half Light' })
  const sources = { profileId: ID, terminal: [light], fallback: '#0C0C0C' }

  expect(resolveBackground({ ...sources, env: '#123456' })).toBe('#123456')
  expect(resolveBackground({ ...sources, env: 'not a colour' })).toBe('#fafafa')
  expect(resolveBackground(sources)).toBe('#fafafa')
  // A terminal started from a Terminal tab (VS Code's, an ssh session) says so in TERM_PROGRAM: the profile is not
  // what draws it.
  expect(resolveBackground({ ...sources, termProgram: 'vscode' })).toBe('#0C0C0C')
  expect(resolveBackground({ ...sources, termProgram: '' })).toBe('#fafafa')
  // Outside Terminal (no WT_PROFILE_ID), or no file that knows the profile: the fallback.
  expect(resolveBackground({ ...sources, profileId: undefined })).toBe('#0C0C0C')
  expect(resolveBackground({ ...sources, terminal: [] })).toBe('#0C0C0C')
  // Each of Terminal's settings files in turn (Stable, Preview, unpackaged): a missing or broken one, or one without
  // the profile, passes to the next.
  const other = JSON.stringify({ profiles: { list: [] } })
  expect(resolveBackground({ ...sources, terminal: [undefined, '{', other, light] })).toBe('#fafafa')
})

test("where two of Terminal's settings files hold the profile in different colours, neither is trusted: the fallback", () => {
  // Terminal's generated profiles (Windows PowerShell, Command Prompt) take the same GUID in Stable and in Preview, so
  // WT_PROFILE_ID cannot say which of the two draws the window.
  const stable = settings({ colorScheme: 'One Half Light' })
  const preview = settings({ colorScheme: 'One Half Dark' })
  const sources = { profileId: ID, fallback: '#0C0C0C' }

  expect(resolveBackground({ ...sources, terminal: [stable, preview] })).toBe('#0C0C0C')
  expect(resolveBackground({ ...sources, terminal: [stable, undefined, preview] })).toBe('#0C0C0C')
  // Both in the same colour: no doubt.
  expect(resolveBackground({ ...sources, terminal: [stable, settings({ background: '#FAFAFA' })] })).toBe('#fafafa')
  // One file holding the profile and one that does not say: the one that says.
  expect(resolveBackground({ ...sources, terminal: [JSON.stringify({ profiles: { list: [] } }), preview] })).toBe('#282c34')
})

/** The colour the status bar draws its separators in: the palette's text colour on the background it draws on. */
const separator = async ($: Raise) => {
  const ui = await $.ui.mount(STATUS(200))
  const colour = (await ui.findAll({ type: 'Text' })).find(t => t.text === ' │ ')?.props.color
  await ui.unmount()
  return colour
}

test("in a Windows Terminal window, the mod draws in its profile's scheme", async ($, on) => {
  engine(on, { env: { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL }, files: { [STABLE]: settings({ colorScheme: 'One Half Light' }) } })
  await start($)

  expect(await separator($)).toBe(palette('#fafafa').text)
})

/**
 * The `/config` menu's theme row, as `$.config.list()` gives it (d.ts ConfigRow, 2751; the row observed on 2.1.346 in
 * agent-wiki shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 4: its value is the setting
 * as written).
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

test("with nothing found, the mod draws on the fallback Claude Code's theme gives", async ($, on) => {
  let theme = 'light'
  on('config.list', () => ({ value: [themeRow(theme)] as never }))
  // A custom theme's file is in the config folder's `themes` (2026-12-06 theme note, section 4).
  engine(on, { files: { [`${HOME}/.claude/themes/paper.json`]: { name: 'Paper', base: 'light', overrides: {} } } })

  for (const [setting, background] of [
    ['light', '#f6f5f3'],
    ['custom:paper', '#f6f5f3'],
    ['custom:session-cards:clear-light', '#0C0C0C'],
    ['dark', '#0C0C0C'],
    ['auto', '#0C0C0C'],
  ] as const) {
    theme = setting
    await start($)
    expect([setting, await separator($)]).toEqual([setting, palette(background).text])
  }
})

test("a Terminal scheme change redraws the mod in the new colours with no restart; an unreadable file keeps the last", async ($, on) => {
  const files: Record<string, string> = { [STABLE]: settings({ colorScheme: 'Campbell' }) }
  engine(on, { env: { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL }, files })
  // No settings hook answers either classic event: each settles with nothing of its own (d.ts ClassicResultOf).
  on('classic.SessionStart', () => ({}))
  on('classic.FileChanged', () => ({}))
  // The session asks to hear of changes to Terminal's settings: SessionStart's `watchPaths` (d.ts ClassicResult, 1962;
  // a file outside the folder raised FileChanged on 2.1.346, the 2026-12-13 mod-bg-colour-sources note, section 2).
  const started = await $.classic.SessionStart({ source: 'startup' })
  expect((started.watchPaths ?? []).map(path => path.replace(/\\/g, '/'))).toEqual([STABLE])
  await start($)

  const ui = await $.ui.mount(STATUS(200))
  const colour = async () => (await ui.findAll({ type: 'Text' })).find(t => t.text === ' │ ')?.props.color
  expect(await colour()).toBe(palette('#0c0c0c').text)
  // A card too: a command's output card (d.ts CommandOutput's props, 15488), its border in the verb colour's mark.
  const card = await $.ui.mount({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'CommandOutput',
    requestId: 'c1',
    props: { command: 'review', args: '', text: 'done', isErrored: false },
  })
  const border = async () => (await card.findAll({ type: 'Box' })).find(b => b.props.borderColor !== undefined)?.props.borderColor
  expect(await border()).toBe(palette('#0c0c0c').permissionMark)
  // And the hint line, narrow enough to hold pieces the bar dropped: they share the bar's layout.
  const hint = await $.ui.mount(HINT_ROW('? for shortcuts', 124))
  const hintSeparator = async () => (await hint.findAll({ type: 'Text' })).find(t => t.text === ' │ ')?.props.color
  expect(await hintSeparator()).toBe(palette('#0c0c0c').text)

  // The file as Terminal writes it, and the change as the engine raises it (d.ts FileChangedHookInput, 7522).
  files[STABLE] = settings({ colorScheme: 'Solarized Light' })
  await $.classic.FileChanged({ file_path: STABLE.replace(/\//g, '\\'), event: 'change' })
  expect(await colour()).toBe(palette('#fdf6e3').text)
  expect(await border()).toBe(palette('#fdf6e3').permissionMark)
  expect(await hintSeparator()).toBe(palette('#fdf6e3').text)
  await card.unmount()
  await hint.unmount()

  // Half written, then gone: the colours stay.
  files[STABLE] = '{ "profiles": '
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(await colour()).toBe(palette('#fdf6e3').text)

  delete files[STABLE]
  await $.classic.FileChanged({ file_path: STABLE, event: 'unlink' })
  expect(await colour()).toBe(palette('#fdf6e3').text)

  // Another file's change is not Terminal's.
  files[STABLE] = settings({ colorScheme: 'Campbell' })
  await $.classic.FileChanged({ file_path: `${HOME}/notes.txt`, event: 'change' })
  expect(await colour()).toBe(palette('#fdf6e3').text)

  await $.classic.FileChanged({ file_path: STABLE, event: 'add' })
  expect(await colour()).toBe(palette('#0c0c0c').text)
  await ui.unmount()
})

/** What a SessionStart asks the session to watch, in a Terminal window with `env` set too. */
const watchedWith = async ($: Raise, on: Parameters<typeof engine>[0], env: Record<string, string>) => {
  engine(on, { env: { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL, ...env }, files: { [STABLE]: settings({ colorScheme: 'Campbell' }) } })
  on('classic.SessionStart', () => ({}))
  return (await $.classic.SessionStart({ source: 'startup' })).watchPaths ?? []
}

/**
 * Whether the status bar draws its Nerd Font icons (a private-use code point). The tests here say "words" for the other
 * set: the bar's Symbol icons since #414, the cards' words.
 */
const drawsIcons = async ($: Raise) => {
  const ui = await $.ui.mount(STATUS(200))
  const line = (await ui.findAll({ type: 'Text' }))[0]?.text ?? ''
  await ui.unmount()
  return line !== plain(line)
}

/**
 * A Windows Terminal window (WT_PROFILE_ID, the d.ts `$.env.get` at 10756 answering it) whose Stable settings file
 * holds `file`, with no BETTER_TUI_NERD_FONT override ('' is neither 1 nor 0). Each test starts the session again
 * after changing `file.text`: the font is read at the session's start.
 */
const terminalWindow = (on: Parameters<typeof engine>[0], env: Record<string, string> = {}, mode?: () => string) => {
  const files: Record<string, string> = {}
  engine(on, { env: { BETTER_TUI_NERD_FONT: '', WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL, ...env }, files, ...(mode === undefined ? {} : { mode }) })
  return files
}

test("a Windows Terminal profile in a plain font draws words", async ($, on) => {
  const files = terminalWindow(on)
  // Terminal 1.25's settings name a profile's font as `font: { face }` (this PC's settings.json, profiles.defaults).
  files[STABLE] = settings({ font: { face: 'Cascadia Mono' } })
  await start($)

  expect(await drawsIcons($)).toBe(false)
})

/**
 * Nerd Fonts' family names (nerdfonts.com, v3): `<Font> Nerd Font`, its Mono and Propo variants, and the short
 * `<Font> NF`, `NFM` and `NFP` names v3 gives each in Windows' 31-character limit.
 */
const NERD_FONTS = ['JetBrainsMono Nerd Font', 'JetBrainsMono Nerd Font Mono', 'Hack Nerd Font Propo', 'CaskaydiaCove NF', 'CaskaydiaCove NFM', 'CaskaydiaMono NFP']
/** Fonts without the glyphs, Terminal's default among them; a name that only ends in the letters is no Nerd Font. */
const PLAIN_FONTS = ['Cascadia Mono', 'Consolas', 'Courier New', 'CONF', 'Nerdy Mono', 'NF Sans']

test('a Windows Terminal profile in a Nerd Font draws icons; one in a plain font words', async ($, on) => {
  const files = terminalWindow(on)

  for (const [face, icons] of [...NERD_FONTS.map(f => [f, true] as const), ...PLAIN_FONTS.map(f => [f, false] as const)]) {
    files[STABLE] = settings({ font: { face } })
    await start($)
    expect([face, await drawsIcons($)]).toEqual([face, icons])
  }
})

test('the cards and the hint line follow the font the bar does', async ($, on) => {
  const files = terminalWindow(on, {}, () => 'acceptEdits')
  // A command's output card (d.ts CommandOutput's props, 15488) and the hint line in a mode with a label (the engine's
  // live mode, EngineState.mode, 7312), whose shield only a Nerd Font draws.
  const drawn = async () => {
    const texts: string[] = []

    for (const target of [
      { plugin: 'better-tui', surface: 'terminal', component: 'CommandOutput', requestId: 'c1', props: { command: 'review', args: '', text: 'done', isErrored: false } },
      HINT_ROW('(shift+tab to cycle)', 200),
    ] as const) {
      const ui = await $.ui.mount(target)
      texts.push((await ui.findAll({ type: 'Text' })).map(t => t.text).join(''))
      await ui.unmount()
    }

    return texts.map(t => t !== plain(t))
  }

  files[STABLE] = settings({ font: { face: 'JetBrainsMono Nerd Font' } })
  await start($)
  expect(await drawn()).toEqual([true, true])

  files[STABLE] = settings({ font: { face: 'Consolas' } })
  await start($)
  expect(await drawn()).toEqual([false, false])
})

// A hot reload runs `register` again with no session.start (bar.test.tsx's hot-reload tests), so nothing has read the
// font when the rows draw again. #353: no file is read in a draw.
test('after a hot reload a card reads no font file while it draws: words, then icons once the font is read after the draw', async ($, on) => {
  const calls: string[] = []
  const time = engine(on, {
    env: { BETTER_TUI_NERD_FONT: '', WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL },
    files: { [STABLE]: settings({ font: { face: 'JetBrainsMono Nerd Font' } }) },
    calls,
  })
  // A command's output card (d.ts CommandOutput's props, 15488) and a tool's row (ToolUse, 15315).
  const card = await $.ui.mount({ plugin: 'better-tui', surface: 'terminal', component: 'CommandOutput', requestId: 'c1', props: { command: 'review', args: '', text: 'done', isErrored: false } })
  const tool = await $.ui.mount({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'ToolUse',
    requestId: 't1',
    props: { tool_use_id: 't1', tool: 'Bash', input: { command: 'ls' }, isRunning: false, isErrored: false, isInterrupted: false },
  })
  const icons = async () =>
    await Promise.all([card, tool].map(async ui => {
      const text = (await ui.findAll({ type: 'Text' })).map(t => t.text).join('')
      return text !== plain(text)
    }))

  expect(calls).toEqual([])
  expect(await icons()).toEqual([false, false])

  await time.advance(1)
  expect(calls).toContain(`fs.read ${STABLE}`)
  expect(await icons()).toEqual([true, true])
  await card.unmount()
  await tool.unmount()
})

test("a profile that names no font draws in profiles.defaults' font; with none there, in Terminal's default, Cascadia Mono", async ($, on) => {
  const files = terminalWindow(on)
  const file = (defaults: object, profile: object = {}) => JSON.stringify({ profiles: { defaults, list: [{ guid: ID, name: 'PowerShell', ...profile }] } })

  // This PC's settings.json sets the font in profiles.defaults alone (the 2026-12-14 precedence note, "This PC").
  files[STABLE] = file({ font: { face: 'JetBrainsMono Nerd Font' } })
  await start($)
  expect(await drawsIcons($)).toBe(true)

  // The profile's own face comes first, either way.
  files[STABLE] = file({ font: { face: 'JetBrainsMono Nerd Font' } }, { font: { face: 'Consolas' } })
  await start($)
  expect(await drawsIcons($)).toBe(false)

  files[STABLE] = file({ font: { face: 'Consolas' } }, { font: { face: 'CaskaydiaCove NF' } })
  await start($)
  expect(await drawsIcons($)).toBe(true)

  // A font block that names no face, or none at all: Terminal's default face, which has no Nerd Font glyphs.
  files[STABLE] = file({ font: { size: 12 } }, { font: {} })
  await start($)
  expect(await drawsIcons($)).toBe(false)
})

test("Terminal's older `fontFace` key is read where `font.face` is absent: the profile's, then the defaults'", async ($, on) => {
  const files = terminalWindow(on)
  const file = (defaults: object, profile: object = {}) => JSON.stringify({ profiles: { defaults, list: [{ guid: ID, name: 'PowerShell', ...profile }] } })

  // Terminal still reads the key it named a profile's font with before `font` (Learn's profile appearance page,
  // "Font face": `fontFace`, the older form of `font.face`).
  for (const [name, text, icons] of [
    ["the profile's fontFace", file({}, { fontFace: 'CaskaydiaCove NF' }), true],
    ["the defaults' fontFace", file({ fontFace: 'JetBrainsMono Nerd Font' }), true],
    ["the profile's fontFace before the defaults' font.face", file({ font: { face: 'JetBrainsMono Nerd Font' } }, { fontFace: 'Consolas' }), false],
    ["font.face before fontFace in one layer", file({}, { font: { face: 'Consolas' }, fontFace: 'CaskaydiaCove NF' }), false],
    ["the profile's font.face before the defaults' fontFace", file({ fontFace: 'Consolas' }, { font: { face: 'Hack NFM' } }), true],
  ] as const) {
    files[STABLE] = text
    await start($)
    expect([name, await drawsIcons($)]).toEqual([name, icons])
  }
})

/**
 * The profile a tab Terminal opens for a bare command line runs as (`wt -w new ... claude.exe`, as capture.ps1's demos
 * do): WT_PROFILE_ID `{3ad42e7b-e073-5f3e-ac57-1c259ffa86a8}` in a demo window (agent-wiki
 * shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 1), a GUID no settings file on this
 * PC lists (its Stable settings.json read 2026-12-16: twelve profiles, none of them this one). Such a tab draws in
 * profiles.defaults' font: #340's live check on 2026-12-16 (Terminal 1.25.3131.0) showed the demo window in this PC's
 * defaults face, JetBrainsMono Nerd Font, which no listed profile overrides.
 */
const COMMAND_LINE_TAB = '{3ad42e7b-e073-5f3e-ac57-1c259ffa86a8}'

test("a tab whose profile no settings file lists (a bare command line's) draws in profiles.defaults' font", async ($, on) => {
  const files = terminalWindow(on, { WT_PROFILE_ID: COMMAND_LINE_TAB })
  // This PC's file in its shape: the face in profiles.defaults alone, the listed profiles naming none.
  const file = (defaults: object) => JSON.stringify({ profiles: { defaults, list: [{ guid: '{574e775e-4f2a-5b96-ac1e-a2962a402336}', name: 'PowerShell' }] } })

  files[STABLE] = file({ font: { face: 'JetBrainsMono Nerd Font', cellHeight: '1.25' } })
  await start($)
  expect(await drawsIcons($)).toBe(true)

  files[STABLE] = file({ fontFace: 'CaskaydiaCove NF' })
  await start($)
  expect(await drawsIcons($)).toBe(true)

  files[STABLE] = file({ font: { face: 'Consolas' } })
  await start($)
  expect(await drawsIcons($)).toBe(false)

  // No face in the defaults: Terminal's default, Cascadia Mono.
  files[STABLE] = file({})
  await start($)
  expect(await drawsIcons($)).toBe(false)
})

test("a tab whose profile no settings file lists draws on profiles.defaults' colours, as its font", async ($, on) => {
  const files = terminalWindow(on, { WT_PROFILE_ID: COMMAND_LINE_TAB })
  const file = (defaults: object, more: object = {}) =>
    JSON.stringify({ profiles: { defaults, list: [{ guid: '{574e775e-4f2a-5b96-ac1e-a2962a402336}', name: 'PowerShell', colorScheme: 'Campbell' }] }, ...more })

  for (const [name, text, background] of [
    ["the defaults' scheme, one Terminal bundles", file({ colorScheme: 'One Half Light' }), '#fafafa'],
    ["the defaults' scheme, one of the file's own", file({ colorScheme: 'Mine' }, { schemes: [{ name: 'Mine', background: '#EEEEEE' }] }), '#eeeeee'],
    ["the defaults' background over their scheme", file({ background: '#F6F5F3', colorScheme: 'Campbell' }), '#f6f5f3'],
    ['no colour in the defaults: Campbell', file({}), '#0c0c0c'],
  ] as const) {
    files[STABLE] = text
    await start($)
    expect([name, await separator($)]).toEqual([name, palette(background).text])
  }
})

/**
 * Terminal's layering of a profile, setting by setting and `font` field by field (microsoft/terminal at
 * v1.25.3131.0, this PC's build, CascadiaSettingsSerialization.cpp's FinalizeLayering and _addUserProfileParent:
 * agent-wiki shared/notes/windows/2026-12-16-wt-profile-layering.md): the profile's own entry in settings.json, then
 * profiles.defaults, then fragments' `updates` aimed at it, then the fragment's own profile, then Terminal's defaults.
 * This PC's Ubuntu: its entry in settings.json and its fragment file, as they are (read 2026-12-16).
 */
const UBUNTU = '{623493e3-49f5-5489-a6d8-815ba8983059}'
const WSL_FRAGMENT = `${LOCAL}/Microsoft/Windows Terminal/Fragments/Microsoft.WSL/${UBUNTU}.json`
const ubuntuSettings = (defaults: object) =>
  JSON.stringify({ profiles: { defaults, list: [{ guid: UBUNTU, hidden: false, name: 'Ubuntu', source: 'Microsoft.WSL' }] } })
const ubuntuFragment = (profile: object = {}, updates: object[] = []) =>
  JSON.stringify({
    profiles: [
      { hidden: true, updates: '{2c4de342-38b7-51cf-b940-2309a097f518}' },
      ...updates.map(u => ({ updates: UBUNTU, ...u })),
      { colorScheme: 'Ubuntu', font: { face: 'Ubuntu Sans Mono', size: 12 }, guid: UBUNTU, name: 'Ubuntu', ...profile },
    ],
    schemes: [{ name: 'Ubuntu', background: '#300A24' }],
  })
/** This PC's profiles.defaults. */
const PC_DEFAULTS = { colorScheme: 'Campbell', font: { cellHeight: '1.25', face: 'JetBrainsMono Nerd Font' }, startingDirectory: 'C:\\dev' }

test("a fragment's profile: profiles.defaults before the fragment, the fragment's own where neither sets the field", async ($, on) => {
  const files = terminalWindow(on, { WT_PROFILE_ID: UBUNTU })

  for (const [name, set, icons, background] of [
    // This PC: the defaults' face and scheme, not Ubuntu Sans Mono and Ubuntu's purple.
    ["this PC's Ubuntu", { [STABLE]: ubuntuSettings(PC_DEFAULTS), [WSL_FRAGMENT]: ubuntuFragment() }, true, '#0c0c0c'],
    // Neither the entry nor the defaults set them: the fragment's face, and its scheme from its own schemes.
    ['the defaults setting neither', { [STABLE]: ubuntuSettings({}), [WSL_FRAGMENT]: ubuntuFragment() }, false, '#300a24'],
    ["the fragment's Nerd Font, the defaults' scheme", { [STABLE]: ubuntuSettings({ colorScheme: 'One Half Light' }), [WSL_FRAGMENT]: ubuntuFragment({ font: { face: 'Hack NFM' } }) }, true, '#fafafa'],
    // A fragment's `updates` comes before the fragment's own profile.
    ['an update over the fragment', { [STABLE]: ubuntuSettings({}), [WSL_FRAGMENT]: ubuntuFragment({}, [{ font: { face: 'CaskaydiaCove NF' }, background: '#123456' }]) }, true, '#123456'],
    // Field by field: a defaults' font with no face leaves the face to the fragment.
    ["the defaults' font without a face", { [STABLE]: ubuntuSettings({ font: { size: 11 } }), [WSL_FRAGMENT]: ubuntuFragment({ font: { face: 'JetBrainsMono NF' } }) }, true, '#300a24'],
    // A fragment that sets neither: Terminal's defaults, Cascadia Mono and Campbell.
    ['a fragment setting neither', { [STABLE]: ubuntuSettings({}), [WSL_FRAGMENT]: ubuntuFragment({ colorScheme: undefined, font: undefined }) }, false, '#0c0c0c'],
  ] as const) {
    for (const path of Object.keys(files)) {
      delete files[path]
    }

    Object.assign(files, set)
    await start($)
    expect([name, await drawsIcons($), await separator($)]).toEqual([name, icons, palette(background).text])
  }
})

test("a session's start reads each of Terminal's settings and fragment files once, for the font and the background alike", async ($, on) => {
  const reads: string[] = []
  // Each read as it passes to the fixture beneath (d.ts `fs.read`), counted, as agents.test.tsx counts state reads.
  on('*', (_, e, next) => {
    if (next.is('fs.read', e)) {
      reads.push(e.path.replace(/\\/g, '/'))
    }

    return next(e as never)
  })
  const files = terminalWindow(on, { WT_PROFILE_ID: UBUNTU })
  files[STABLE] = ubuntuSettings(PC_DEFAULTS)
  files[WSL_FRAGMENT] = ubuntuFragment()
  await start($)

  expect([STABLE, WSL_FRAGMENT].map(path => [path, reads.filter(read => read === path).length])).toEqual([
    [STABLE, 1],
    [WSL_FRAGMENT, 1],
  ])
  expect(await drawsIcons($)).toBe(true)
})

test("a fragment file in %ProgramData%'s fragment folder is read as one in %LOCALAPPDATA%'s", async ($, on) => {
  // Learn's "JSON fragment extensions": fragments for all users in %ProgramData%\Microsoft\Windows Terminal\Fragments.
  const files = terminalWindow(on, { WT_PROFILE_ID: UBUNTU, ProgramData: 'C:/ProgramData' })
  files[STABLE] = ubuntuSettings({})
  files[`C:/ProgramData/Microsoft/Windows Terminal/Fragments/Microsoft.WSL/${UBUNTU}.json`] = ubuntuFragment({ font: { face: 'Hack NFM' } })
  await start($)
  expect([await drawsIcons($), await separator($)]).toEqual([true, palette('#300a24').text])
})

test("a fragment's profile whose fragment file is not found: what the entry and the defaults set, else words and the fallback", async ($, on) => {
  // A light theme, so the fallback (#f6f5f3) is told apart from Campbell.
  on('config.list', () => ({ value: [themeRow('light')] as never }))
  const files = terminalWindow(on, { WT_PROFILE_ID: UBUNTU })

  // The defaults' face comes before any fragment's; their scheme does not, as a fragment's background would win over it.
  files[STABLE] = ubuntuSettings(PC_DEFAULTS)
  await start($)
  expect([await drawsIcons($), await separator($)]).toEqual([true, palette('#f6f5f3').text])

  // A background in the defaults comes before any fragment's.
  files[STABLE] = ubuntuSettings({ ...PC_DEFAULTS, background: '#FAFAFA' })
  await start($)
  expect(await separator($)).toBe(palette('#fafafa').text)

  // The defaults set no face, no background and no scheme: the fragment, not read, may set any of them.
  files[STABLE] = ubuntuSettings({})
  await start($)
  expect([await drawsIcons($), await separator($)]).toEqual([false, palette('#f6f5f3').text])
})

/** Terminal Preview's settings file (terminalSettings' second). */
const PREVIEW = `${LOCAL}/Packages/Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe/LocalState/settings.json`

test("a font the mod cannot read draws words: an unreadable or missing file, two files that differ, a fragment's profile", async ($, on) => {
  const files = terminalWindow(on)
  const nerd = settings({ font: { face: 'JetBrainsMono Nerd Font' } })

  for (const [name, set] of [
    ['no settings file', {}],
    ['a file that is not settings text', { [STABLE]: '{ "profiles": ' }],
    // A profile no file lists is drawn in profiles.defaults' face: the files' defaults disagree.
    ['two files without the profile, their defaults in different faces', {
      [STABLE]: JSON.stringify({ profiles: { defaults: { font: { face: 'JetBrainsMono Nerd Font' } }, list: [] } }),
      [PREVIEW]: JSON.stringify({ profiles: { defaults: { font: { face: 'Consolas' } }, list: [] } }),
    }],
    // A file that lists the profile says, not another's defaults: Preview's plain face, not Stable's Nerd Font defaults.
    ['one file listing the profile in a plain face', {
      [STABLE]: JSON.stringify({ profiles: { defaults: { font: { face: 'JetBrainsMono Nerd Font' } }, list: [] } }),
      [PREVIEW]: settings({ font: { face: 'Consolas' } }),
    }],
    // Stable and Preview give generated profiles the same GUID: which of the two draws the window is not known.
    ['Stable and Preview in different fonts', { [STABLE]: nerd, [PREVIEW]: settings({ font: { face: 'Consolas' } }) }],
    // A fragment's profile (Microsoft.WSL's, as on this PC) whose entry and defaults name no face, and whose fragment
    // file is not found: the fragment may name one.
    ['a fragment profile neither its entry nor the defaults name a face for', { [STABLE]: JSON.stringify({ profiles: { defaults: {}, list: [{ guid: ID, source: 'Microsoft.WSL' }] } }) }],
  ] as const) {
    for (const path of Object.keys(files)) {
      delete files[path]
    }

    Object.assign(files, set)
    await start($)
    expect([name, await drawsIcons($)]).toEqual([name, false])
  }

  // What does say: both files in the same font, one file of two, a fragment's profile that names its face here, and
  // one whose defaults name it (they come before any fragment's).
  for (const [name, set] of [
    ['Stable and Preview in the same font', { [STABLE]: nerd, [PREVIEW]: nerd }],
    ['a broken Stable file beside Preview', { [STABLE]: '{', [PREVIEW]: nerd }],
    ['a fragment profile naming its face', { [STABLE]: settings({ source: 'Microsoft.WSL', font: { face: 'Hack NFM' } }) }],
    ['a fragment profile whose defaults name a face', { [STABLE]: JSON.stringify({ profiles: { defaults: { font: { face: 'JetBrainsMono Nerd Font' } }, list: [{ guid: ID, source: 'Microsoft.WSL' }] } }) }],
  ] as const) {
    for (const path of Object.keys(files)) {
      delete files[path]
    }

    Object.assign(files, set)
    await start($)
    expect([name, await drawsIcons($)]).toEqual([name, true])
  }
})

test("the font is read where TERMINAL_BACKGROUND sets the colour, and not where TERM_PROGRAM names another terminal", async ($, on) => {
  const files = terminalWindow(on, { TERMINAL_BACKGROUND: '#f6f5f3' })
  files[STABLE] = settings({ font: { face: 'JetBrainsMono Nerd Font' } })
  await start($)
  expect(await drawsIcons($)).toBe(true)
  expect(await separator($)).toBe(palette('#f6f5f3').text)
})

/** VS Code's user settings on Windows (%APPDATA%\Code\User\settings.json; this PC's, read 2026-12-16). */
const ROAMING = `${HOME}/AppData/Roaming`
const VSCODE = `${ROAMING}/Code/User/settings.json`

test("in VS Code's terminal, its terminal font family: a Nerd Font draws icons, a plain one or none words", async ($, on) => {
  // VS Code's terminal sets TERM_PROGRAM to vscode; one opened from a Terminal tab keeps WT_PROFILE_ID, whose profile
  // here is in a plain font, so only VS Code's own setting gives the icons.
  const files = terminalWindow(on, { TERM_PROGRAM: 'vscode', APPDATA: ROAMING })
  files[STABLE] = settings({ font: { face: 'Consolas' } })

  for (const [name, text, icons] of [
    ['a Nerd Font', JSON.stringify({ 'terminal.integrated.minimumContrastRatio': 1, 'terminal.integrated.fontFamily': 'JetBrainsMono Nerd Font' }), true],
    ['a short Nerd Font name', JSON.stringify({ 'terminal.integrated.fontFamily': 'CaskaydiaCove NFM' }), true],
    // VS Code's settings are JSON with comments and trailing commas, as Terminal's are.
    ['JSON with comments', '{\n  // the terminal\'s font\n  "terminal.integrated.fontFamily": "Hack Nerd Font Mono", /* mono */\n}\n', true],
    ['a plain font', JSON.stringify({ 'terminal.integrated.fontFamily': 'Consolas' }), false],
    ['no terminal font family', JSON.stringify({ 'editor.fontSize': 14 }), false],
    ['a family that is not text', JSON.stringify({ 'terminal.integrated.fontFamily': 3 }), false],
    ['a file that is not settings text', '{ "terminal.integrated.fontFamily": ', false],
    ['no settings file', undefined, false],
  ] as const) {
    if (text === undefined) {
      delete files[VSCODE]
    } else {
      files[VSCODE] = text
    }

    await start($)
    expect([name, await drawsIcons($)]).toEqual([name, icons])
  }
})

test("in VS Code's terminal with no terminal font family set, the editor's font family", async ($, on) => {
  // VS Code's terminal falls back to `editor.fontFamily` where `terminal.integrated.fontFamily` is unset or empty
  // (VS Code's setting description: "Controls the font family of the terminal. Defaults to `editor.fontFamily`'s
  // value").
  const files = terminalWindow(on, { TERM_PROGRAM: 'vscode', APPDATA: ROAMING })

  for (const [name, set, icons] of [
    ['only the editor in a Nerd Font', { 'editor.fontFamily': 'JetBrainsMono Nerd Font' }, true],
    ['the terminal empty, the editor in a Nerd Font', { 'terminal.integrated.fontFamily': '', 'editor.fontFamily': 'CaskaydiaCove NF' }, true],
    ['only the editor in a plain font', { 'editor.fontFamily': 'Consolas' }, false],
    ['the terminal plain, the editor in a Nerd Font', { 'terminal.integrated.fontFamily': 'Consolas', 'editor.fontFamily': 'JetBrainsMono Nerd Font' }, false],
    ['the terminal in a Nerd Font, the editor plain', { 'terminal.integrated.fontFamily': 'Hack NFM', 'editor.fontFamily': 'Consolas' }, true],
  ] as const) {
    files[VSCODE] = JSON.stringify(set)
    await start($)
    expect([name, await drawsIcons($)]).toEqual([name, icons])
  }
})

/**
 * Font lists: a glyph the first family lacks is drawn from the next that has it, in order, so a Nerd Font anywhere in
 * the list draws the icons. Windows Terminal's `font.face` takes a comma-separated list since 1.21 (release
 * v1.21.1272.0, PR #16821; its parser, `til::iterate_font_families`: commas split, `"` or `'` quote a name and are
 * dropped, a backslash escapes the next character, spaces outside quotes are trimmed, an unclosed quote drops the last
 * name; agent-wiki shared/notes/windows/2026-12-16-wt-font-face-fallback-list.md). VS Code's is a CSS font-family list,
 * whose fallback is the same.
 */
const FONT_LISTS = [
  ['JetBrainsMono NF, Segoe UI Emoji', true],
  ["Consolas, 'Symbols Nerd Font Mono'", true],
  ['"JetBrainsMono Nerd Font", Consolas, monospace', true],
  ["  'Hack NFM'  ", true],
  ['Consolas,CaskaydiaCove NFP', true],
  ['Consolas, Hack\\ NFM', true],
  // A quoted name keeps its comma: one name, "Hack NF, Bold", which is no Nerd Font's.
  ["'Hack NF, Bold', Consolas", false],
  // An unclosed quote drops the last name.
  ["Consolas, 'Hack NFM", false],
  ["Consolas, 'Courier New', monospace", false],
  [', ,', false],
] as const

for (const [list, icons] of FONT_LISTS) {
  test(`the font list ${JSON.stringify(list)} draws ${icons ? 'icons' : 'words'} in a Windows Terminal profile`, async ($, on) => {
    const terminal = terminalWindow(on)
    terminal[STABLE] = settings({ font: { face: list } })
    await start($)
    expect(['Terminal', await drawsIcons($)]).toEqual(['Terminal', icons])
  })

  test(`the font list ${JSON.stringify(list)} draws ${icons ? 'icons' : 'words'} in VS Code's terminal`, async ($, on) => {
    const files = terminalWindow(on, { TERM_PROGRAM: 'vscode', APPDATA: ROAMING })
    files[VSCODE] = JSON.stringify({ 'terminal.integrated.fontFamily': list })
    await start($)
    expect(['terminal family', await drawsIcons($)]).toEqual(['terminal family', icons])

    // The editor's family, where the terminal's is unset, the same way.
    files[VSCODE] = JSON.stringify({ 'editor.fontFamily': list })
    await start($)
    expect(['editor family', await drawsIcons($)]).toEqual(['editor family', icons])
  })
}

test('a terminal TERM_PROGRAM names but VS Code is not read: words', async ($, on) => {
  // WezTerm sets TERM_PROGRAM, and a shell started in it from a Terminal tab keeps WT_PROFILE_ID.
  const files = terminalWindow(on, { TERM_PROGRAM: 'WezTerm' })
  files[STABLE] = settings({ font: { face: 'JetBrainsMono Nerd Font' } })
  await start($)
  expect(await drawsIcons($)).toBe(false)
})

// BETTER_TUI_NERD_FONT at 1 draws icons and at 0 words, whatever the font; any other value is no override.
for (const [face, value, icons] of [
  ['Consolas', '1', true],
  ['JetBrainsMono Nerd Font', '0', false],
  ['Consolas', 'yes', false],
  ['JetBrainsMono Nerd Font', 'no', true],
  ['JetBrainsMono Nerd Font', ' 0', true],
] as const) {
  test(`BETTER_TUI_NERD_FONT=${JSON.stringify(value)} in a profile in ${face} draws ${icons ? 'icons' : 'words'}`, async ($, on) => {
    const files = terminalWindow(on, { BETTER_TUI_NERD_FONT: value })
    files[STABLE] = settings({ font: { face } })
    await start($)
    expect(await drawsIcons($)).toBe(icons)
  })
}

test("Terminal's settings are not watched where TERMINAL_BACKGROUND is set, as they are not read", async ($, on) => {
  expect(await watchedWith($, on, { TERMINAL_BACKGROUND: '#ffffff' })).toEqual([])
})

test("Terminal's settings are not watched where TERM_PROGRAM is set, as they are not read", async ($, on) => {
  expect(await watchedWith($, on, { TERM_PROGRAM: 'vscode' })).toEqual([])
})

/** The hint the session shows where its theme's kind is not its terminal's (#415, the owner's Q15), naming better-tui. */
const DARK_ON_LIGHT = 'better-tui: This terminal is light but your theme is dark: pick Auto in /theme'
const LIGHT_ON_DARK = 'better-tui: This terminal is dark but your theme is light: pick Auto in /theme'

/**
 * A session's world with the theme setting `theme` (the `/config` row, `themeRow`) and what `env` and `files` give it,
 * and how to read the theme mismatch hint the status line draws (`themeHint`): its text, or none.
 */
const hintsWith = (
  $: Raise,
  on: Parameters<typeof engine>[0],
  theme: string,
  env: Record<string, string>,
  files?: Record<string, object | string>,
  calls?: string[],
) => {
  on('config.list', () => ({ value: [themeRow(theme)] as never }))
  engine(on, { env, ...(files === undefined ? {} : { files }), ...(calls === undefined ? {} : { calls }) })
  return async () => {
    const hint = await themeHint($)
    return hint === undefined ? [] : [hint.text]
  }
}

for (const theme of ['dark', 'light']) {
  test(`the hint writes no setting and no file: a ${theme} theme on a light terminal writes only the generated theme`, async ($, on) => {
    // `config.set` is raised for every `/config` row a plugin's `$.config.set` changes, the theme's too (d.ts 2.1.352
    // 'config.set' at 6420; the 2026-12-16 per-session theme note, section 3).
    const sets: unknown[] = []
    on('config.set', (_, e) => {
      sets.push(e)
      return { value: e.value } as never
    })
    const calls: string[] = []
    const hints = hintsWith($, on, theme, { TERMINAL_BACKGROUND: '#f6f5f3' }, undefined, calls)
    await start($)

    // The dark theme is hinted at, the light one not; both write the same: the generated theme of the terminal's kind.
    expect(await hints()).toHaveLength(theme === 'dark' ? 1 : 0)
    expect(sets).toEqual([])
    expect(calls.filter(call => call.startsWith('fs.write'))).toEqual([`fs.write ${HOME}/.claude/themes/better-tui-light.json`])
  })
}

test('a dark theme on a light terminal shows the hint to pick Auto', async ($, on) => {
  const hints = hintsWith($, on, 'dark', { TERMINAL_BACKGROUND: '#f6f5f3' })
  await start($)

  // The status line's row, in the palette's text colour, its time and its place above the bar: bar.test.tsx.
  expect(await hints()).toEqual([DARK_ON_LIGHT])
})

for (const theme of ['light', 'light-daltonized', 'light-ansi']) {
  test(`a ${theme} theme on a dark terminal, read from Terminal's settings, shows the hint to pick Auto, once`, async ($, on) => {
    const hints = hintsWith($, on, theme, { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL }, { [STABLE]: settings({ colorScheme: 'Campbell' }) })
    await start($)

    expect(await hints()).toEqual([LIGHT_ON_DARK])
  })
}

for (const [theme, background] of [
  ['dark', '#0c0c0c'],
  ['dark-ansi', '#1e1e1e'],
  ['light', '#f6f5f3'],
  ['light-daltonized', '#ffffff'],
  ['auto', '#0c0c0c'],
  ['auto', '#f6f5f3'],
] as const) {
  test(`a ${theme} theme on ${background} shows no hint`, async ($, on) => {
    const hints = hintsWith($, on, theme, { TERMINAL_BACKGROUND: background })
    await start($)

    expect(await hints()).toEqual([])
  })
}

for (const theme of ['dark', 'light']) {
  test(`with no background read (a window outside Terminal), a ${theme} theme shows no hint`, async ($, on) => {
    // VS Code's terminal keeps WT_PROFILE_ID from the Terminal it was started in, but sets TERM_PROGRAM: not read.
    const env = { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL, TERM_PROGRAM: 'vscode' }
    const hints = hintsWith($, on, theme, env, { [STABLE]: settings({ colorScheme: theme === 'dark' ? 'One Half Light' : 'Campbell' }) })
    await start($)

    expect(await hints()).toEqual([])
  })
}

test("the hint is the session start's alone: a Terminal scheme change to the other kind shows none, nor a second", async ($, on) => {
  const files: Record<string, object | string> = { [STABLE]: settings({ colorScheme: 'Campbell' }) }
  const hints = hintsWith($, on, 'dark', { WT_PROFILE_ID: ID, LOCALAPPDATA: LOCAL }, files)
  // No settings hook answers the classic event (d.ts ClassicResultOf); the change as the engine raises it (d.ts 2.1.352
  // FileChangedHookInput, 7538).
  on('classic.FileChanged', () => ({}))
  await start($)

  files[STABLE] = settings({ colorScheme: 'One Half Light' })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(await separator($)).toBe(palette('#fafafa').text)
  expect(await hints()).toEqual([])

  // The next session on that light terminal, its theme still dark: once.
  await start($)
  files[STABLE] = settings({ colorScheme: 'Solarized Light' })
  await $.classic.FileChanged({ file_path: STABLE, event: 'change' })
  expect(await hints()).toEqual([DARK_ON_LIGHT])
})

test('under NO_COLOR, where no theme draws, no hint', async ($, on) => {
  // NO_COLOR in the session's own environment: Claude Code draws no colour and no theme applies (2.1.348, agent-wiki
  // shared/notes/claude-code/2026-12-16-theme-per-session-config-dir-theme-list-no-color-2.1.348.md, section 4).
  const hints = hintsWith($, on, 'dark', { TERMINAL_BACKGROUND: '#f6f5f3', NO_COLOR: '1' })
  await start($)

  expect(await hints()).toEqual([])
})

test('a session no one sees (claude -p, an SDK run) shows no hint', async ($, on) => {
  const hints = hintsWith($, on, 'dark', { TERMINAL_BACKGROUND: '#f6f5f3' })
  // d.ts 2.1.352 SessionStartInput (18411): `surface` null and `isInteractive` false for a `-p` run or the SDK.
  await $.session.start({ cwd: CWD, surface: null, isInteractive: false } as never)

  expect(await hints()).toEqual([])
})

/** A custom theme's file in the config folder's `themes` (the 2026-12-06 theme note, section 4). */
const themeIn = (name: string, theme: object) => ({ [`${HOME}/.claude/themes/${name}.json`]: theme })

for (const [theme, files, background, hint] of [
  ['custom:paper', themeIn('paper', { name: 'Paper', base: 'light', overrides: {} }), '#0c0c0c', LIGHT_ON_DARK],
  ['custom:ink', themeIn('ink', { name: 'Ink', base: 'dark-ansi', overrides: {} }), '#f6f5f3', DARK_ON_LIGHT],
  // A base Claude Code does not know draws dark, `auto` among them, and so does none (2.1.353, observed: agent-wiki
  // shared/notes/claude-code/2026-12-19-colours-without-custom-theme.md, section C).
  ['custom:follow', themeIn('follow', { name: 'Follow', base: 'auto', overrides: {} }), '#f6f5f3', DARK_ON_LIGHT],
  ['custom:bare', themeIn('bare', { name: 'Bare', overrides: {} }), '#f6f5f3', DARK_ON_LIGHT],
  ['custom:paper', themeIn('paper', { name: 'Paper', base: 'light', overrides: {} }), '#f6f5f3', undefined],
  // Its kind not known: a custom theme whose file is not there, a theme of a plugin whose root the mod never learnt.
  ['custom:gone', {}, '#f6f5f3', undefined],
  ['custom:other-plugin:dusk', {}, '#f6f5f3', undefined],
] as const) {
  test(`a custom theme goes by its file's base: ${theme} ${JSON.stringify(Object.values(files)[0] ?? 'no file')} on ${background}`, async ($, on) => {
    const hints = hintsWith($, on, theme, { TERMINAL_BACKGROUND: background }, { ...files })
    await start($)

    expect(await hints()).toEqual(hint === undefined ? [] : [hint])
  })
}

/**
 * A plugin that ships a theme: the kit raises `plugin.register` for it, naming its `root` (d.ts 2.1.353
 * PluginRegisterInput, 11755: "The plugin's directory ... absolute"), as the engine does in the mod's hooks for every
 * plugin with no hooks module of its own (a themes-only one, `root` and `provides.themes` on the event), whatever its
 * order, and for one with a module ordered after the mod (2.1.353, observed: agent-wiki
 * shared/notes/claude-code/2026-12-20-plugin-register-themes-only-2.1.353.md, sections 1 and 2). Its theme file is
 * `themes/<name>.json` under that root, the setting `custom:<plugin>:<name>` (agent-wiki
 * shared/notes/claude-code/2026-12-06-mod-statusline-replacement-2.1.337.md, section 7, observed).
 */
const PLUGIN_THEMES = { plugins: [{ name: 'dusk-themes', register: () => {} }] }

/** Puts `theme` in `files` as the theme `<name>` of each plugin the kit registers, under the root it names. */
const pluginTheme = (on: Parameters<typeof engine>[0], files: Record<string, object | string>, name: string, theme: object) =>
  on('plugin.register', (_, e) => {
    files[`${e.root.replace(/\\/g, '/')}/themes/${name}.json`] = theme
    return { allow: true }
  })

for (const [base, background, hint] of [
  ['light', '#0c0c0c', LIGHT_ON_DARK],
  ['dark', '#f6f5f3', DARK_ON_LIGHT],
  ['light', '#f6f5f3', undefined],
] as const) {
  test(`a plugin's theme goes by its file's base, read under the plugin's root: base ${base} on ${background}`, PLUGIN_THEMES, async ($, on) => {
    const files: Record<string, object | string> = {}
    pluginTheme(on, files, 'dusk', { name: 'Dusk', base, overrides: {} })
    const hints = hintsWith($, on, 'custom:dusk-themes:dusk', { TERMINAL_BACKGROUND: background }, files)
    await start($)

    expect(await hints()).toEqual(hint === undefined ? [] : [hint])
  })
}

test("with nothing found, a plugin's light theme gives the light fallback, as a user's does", PLUGIN_THEMES, async ($, on) => {
  const files: Record<string, object | string> = {}
  pluginTheme(on, files, 'dusk', { name: 'Dusk', base: 'light', overrides: {} })
  on('config.list', () => ({ value: [themeRow('custom:dusk-themes:dusk')] as never }))
  engine(on, { files })
  await start($)

  expect(await separator($)).toBe(palette('#f6f5f3').text)
})
