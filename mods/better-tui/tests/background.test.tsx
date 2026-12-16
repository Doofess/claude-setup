import { expect, test } from 'claude-code/testing'

import { envBackground, palette, resolveBackground, terminalBackground, terminalSettings, themeBackground, themeFile } from '../hooks/register'
import { engine, HINT_ROW, HOME, type Raise, STATUS, start } from './engine'

test('TERMINAL_BACKGROUND takes #rrggbb or rrggbb in any case; anything else moves on', () => {
  expect(envBackground('#F6F5F3')).toBe('#f6f5f3')
  expect(envBackground('0c0C0c')).toBe('#0c0c0c')

  for (const invalid of [undefined, '', ' #ffffff', '#fff', 'fff', '#12345', '#1234567', 'ggggggg', '#gg0000', 'rgb(1,2,3)', '##ffffff']) {
    expect([invalid, envBackground(invalid)]).toEqual([invalid, undefined])
  }
})

/**
 * WT_PROFILE_ID as Windows Terminal sets it, a profile's guid in braces (observed in a Terminal window on 2.1.346:
 * agent-wiki shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 1).
 */
const ID = '{3ad42e7b-e073-5f3e-ac57-1c259ffa86a8}'

/** Terminal's settings.json, its profiles in the `list` and `defaults` form this PC's Terminal 1.25 writes. */
const settings = (profile: object, more: object = {}) =>
  JSON.stringify({ profiles: { defaults: {}, list: [{ guid: '{0caa0dad-35be-5f56-a8ff-afceeeaa6101}', name: 'Command Prompt', background: '#123456' }, { guid: ID, name: 'PowerShell', ...profile }] }, ...more })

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
  // profiles.defaults is no answer for a profile the file does not hold.
  const defaults = JSON.stringify({ profiles: { defaults: { background: '#ffffff' }, list: [] } })
  expect(terminalBackground(defaults, ID)).toBeNull()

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

  // A fragment's profile carries the fragment's `source` (Microsoft.WSL's, as this PC's settings.json has it); its
  // colours may be the fragment file's, which the mod does not read.
  expect(terminalBackground(file({ source: 'Microsoft.WSL' }), ID)).toBeNull()
  // What the settings file itself gives that profile is still read.
  expect(terminalBackground(file({ source: 'Microsoft.WSL', colorScheme: 'Tango Light' }), ID)).toBe('#ffffff')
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

test("a custom theme's file: a user's in the config folder's themes, and none for a plugin's", () => {
  // `custom:<slug>` is `<config dir>/themes/<slug>.json`; a plugin's theme is `custom:<plugin>:<name>` (the 2026-12-06
  // theme note, section 4, and this wiki's 2026-12-06 light-mode page, 2.1.337 facts). The mod ships no themes (#339)
  // and knows no other plugin's folder, so a plugin's theme has no file it reads.
  expect(themeFile('custom:paper', 'C:/Users/me/.claude')).toBe('C:/Users/me/.claude/themes/paper.json')

  for (const none of [undefined, 'dark', 'light', 'auto', 'custom:better-tui:clear-light', 'custom:other-plugin:paper', 'custom:', 'custom:../x', 'custom:a:b:c']) {
    expect([none, themeFile(none, 'C:/Users/me/.claude')]).toEqual([none, undefined])
  }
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

const LOCAL = `${HOME}/AppData/Local`
/** Terminal's Stable settings file (its path observed on this PC: the 2026-12-13 note above, section 2). */
const STABLE = `${LOCAL}/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json`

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
 * the 2026-12-13 note above, section 4: its value is the setting as written).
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
  // a file outside the folder raised FileChanged on 2.1.346, the 2026-12-13 note above, section 2).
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

test("Terminal's settings are not watched where TERMINAL_BACKGROUND is set, as they are not read", async ($, on) => {
  expect(await watchedWith($, on, { TERMINAL_BACKGROUND: '#ffffff' })).toEqual([])
})

test("Terminal's settings are not watched where TERM_PROGRAM is set, as they are not read", async ($, on) => {
  expect(await watchedWith($, on, { TERM_PROGRAM: 'vscode' })).toEqual([])
})
