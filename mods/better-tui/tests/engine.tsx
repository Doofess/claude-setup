// The world beneath the plugin for the status bar's, the background's, the palette's and the generated themes' tests
// (bar.test.tsx, overflow.test.tsx, background.test.tsx, palette.test.tsx, theme.test.tsx): what the engine answers the
// mod's reads and writes with, and
// the events it raises, each in the shape the engine sends.
import { mock, type TestBody } from 'claude-code/testing'

export type On = Parameters<TestBody>[1]
export type Raise = Parameters<TestBody>[0]

/** The tests' time: the demo figures' reset countdowns read 2h10m and 3d4h from here. */
export const NOW = 1_700_000_000_000
export const HOME = 'C:/Users/me'
export const CWD = 'C:/dev/claude-setup'
export const USER_SETTINGS = `${HOME}/.claude/settings.json`

/**
 * The tests' terminal draws icons: BETTER_TUI_NERD_FONT at 1 says the font has the Nerd Font glyphs (#340), as no font
 * setting the mod reads is there. A test of the recognition itself sets it to '', no override.
 */
export const ICONS = { BETTER_TUI_NERD_FONT: '1' } as const

/**
 * The demo figures (an Opus session 1h33m in, its context at 11%, the plan windows at 23% and 41%, $1.23 spent),
 * as the engine hands them to a mod (2.1.346 d.ts: SessionUsage at its `$.session.usage()`,
 * SessionRateLimit's `kind`, `percentUsed` and ISO `resetsAt`; observed in turn.complete in agent-wiki
 * shared/notes/claude-code/2026-12-13-mod-statusbar-port-refresh-2.1.346.md, section 1).
 */
export const usage = (over: Record<string, unknown> = {}) => ({
  startedAt: NOW - 5_580_000,
  context: { tokens: 112_000, window: 1_000_000, percent: 11 },
  rateLimits: [
    { kind: 'five_hour', percentUsed: 23, resetsAt: new Date(NOW + (2 * 3600 + 10 * 60) * 1000).toISOString() },
    { kind: 'seven_day', percentUsed: 41, resetsAt: new Date(NOW + (3 * 86400 + 4 * 3600) * 1000).toISOString() },
  ],
  cost: { usd: 1.23 },
  ...over,
})

/** A working copy as `vcs.detect` answers (d.ts VcsWorkingCopy; the engine takes any credential out of `remote`). */
export const copy = (remote: string | null = 'https://github.com/Doofess/claude-setup.git', branch: string | null = 'main') => ({
  vcs: 'git',
  root: CWD,
  mainRoot: CWD,
  revision: '0123456789abcdef0123456789abcdef01234567',
  branch,
  defaultBranch: 'main',
  remote,
})

/**
 * WT_PROFILE_ID as Windows Terminal sets it, a profile's guid in braces (observed in a Terminal window on 2.1.346:
 * agent-wiki shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 1).
 */
export const ID = '{3ad42e7b-e073-5f3e-ac57-1c259ffa86a8}'
export const LOCAL = `${HOME}/AppData/Local`
/** Terminal's Stable settings file (its path observed on this PC: the 2026-12-13 note above, section 2). */
export const STABLE = `${LOCAL}/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json`

/** Terminal's settings.json, its profiles in the `list` and `defaults` form this PC's Terminal 1.25 writes. */
export const settings = (profile: object, more: object = {}) =>
  JSON.stringify({ profiles: { defaults: {}, list: [{ guid: '{0caa0dad-35be-5f56-a8ff-afceeeaa6101}', name: 'Command Prompt', background: '#123456' }, { guid: ID, name: 'PowerShell', ...profile }] }, ...more })

/** The world beneath the plugin, each answer read again at every call, so a test can change it as it goes. */
export const engine = (
  on: On,
  options: {
    usage?: () => object
    model?: () => string
    label?: () => string | undefined
    vcs?: () => object | null
    /**
     * Each file's JSON, or its text as a string; read again at every call, so a test may change or drop one. A write
     * lands here as its text, so a test reads back what the mod wrote.
     */
    files?: Record<string, object | string>
    env?: Record<string, string>
    mode?: () => string | undefined
    /** Each file call as it reaches the files, `<event> <path>` (forward slashes): a test counts reads and writes. */
    calls?: string[]
    /** The operating system `$.session.info()` names (d.ts SessionInfo.platform); unset, the harness's own answer. */
    platform?: () => string
  } = {},
) => {
  const time = mock.clock(on, { now: NOW })
  mock.env(on, { USERPROFILE: HOME, ...ICONS, ...options.env })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  // d.ts SessionMeasureResult: `{ changed }`, echoed by core.
  on('session.measure', (_, e) => ({ changed: e.changed }))
  on('session.cwd', () => ({ value: CWD }))
  on('session.root', () => ({ value: CWD }))
  on('session.model', () => ({ value: options.model?.() ?? 'claude-opus-5-5' }))
  // The display name comes with a summary breakdown (d.ts SessionContextBreakdown.modelLabel; observed as
  // `Haiku 5.5` in the 2026-12-14 note mod-statusline-redraw-text-chain, section 6).
  on('session.usage', (_, e) => {
    const figures = (options.usage ?? usage)() as { context: object }
    const label = options.label === undefined ? 'Opus' : options.label()
    return { value: (e.breakdown === undefined ? figures : { ...figures, context: { ...figures.context, breakdown: { modelLabel: label } } }) as never }
  })
  // Where the engine runs (2.1.352 d.ts SessionInfo at 17516, `platform?: 'macos' | 'windows' | 'wsl' | 'linux' |
  // 'unknown'` at 17549, "the engine always gives it"; `transcriptPath` the one field it always has; engine 2.1.353).
  const platform = options.platform
  if (platform !== undefined) {
    on('session.info', () => ({ value: { transcriptPath: '', platform: platform() } }) as never)
  }
  // The event's own result (d.ts VcsDetectResult: a VcsWorkingCopy, or null outside one).
  on('vcs.detect', () => (options.vcs === undefined ? copy() : options.vcs()) as never)
  // The live permission mode (d.ts EngineState.mode, as settings spell it); unset, the host serves none.
  on('state.get', (_, e, next) => {
    const at = e as { plugin: string; key: string }
    return at.plugin === 'engine' && at.key === 'mode' && options.mode !== undefined ? { value: { value: options.mode(), version: 1 } as never } : next(e)
  })
  const files: Record<string, object | string> = options.files ?? { [USER_SETTINGS]: { autoCompactWindow: 300_000, effortLevel: 'high' } }
  const at = (event: string, path: string) => {
    const slashed = path.replace(/\\/g, '/')
    options.calls?.push(`${event} ${slashed}`)
    return slashed
  }
  on('fs.read', (_, e) => {
    const file = files[at('fs.read', e.path)]

    if (file === undefined) {
      throw new Error('ENOENT')
    }

    return { value: typeof file === 'string' ? file : JSON.stringify(file) }
  })
  // A write (d.ts 2.1.348 `fs.write` at 10561: `{ path, text }`, `text` always) lands as the file's text, its folders
  // made as needed; with no `ifVersion` it answers nothing (the result `void | StoreSetResult` at 10918).
  on('fs.write', (_, e) => {
    files[at('fs.write', e.path)] = e.text
    return { value: undefined }
  })
  on('fs.exists', (_, e) => ({ value: files[at('fs.exists', e.path)] !== undefined }))
  // A folder's entries (2.1.348 d.ts `fs.list` at 10922, FsEntry at 7641), from the files under it;
  // rejects where no file is under it, as for a folder that is not there.
  on('fs.list', (_, e) => {
    const dir = `${at('fs.list', e.path).replace(/\/$/, '')}/`
    const names = Object.keys(files).filter(path => path.startsWith(dir)).map(path => path.slice(dir.length))

    if (names.length === 0) {
      throw new Error('ENOENT')
    }

    const entry = (name: string) => ({ name, kind: names.includes(name) ? ('file' as const) : ('dir' as const), size: 100, mtimeMs: 0, isLink: false })
    return { value: [...new Set(names.map(name => name.split('/')[0] as string))].map(entry) }
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    if (e.component === 'PromptHint') {
      // As on 2.1.310: the engine draws its own ` · ` before a hook's tail.
      const props = e.props as { hint: string; tail?: string }
      return <Text>{`engine ${props.hint}${props.tail ? ` · ${props.tail}` : ''}`}</Text>
    }

    if (e.component === 'StatusLine') {
      // The command's output, as the engine draws it.
      return <Text>{`engine ${(e.props as { text: string | null }).text ?? ''}`}</Text>
    }

    return <Text>engine</Text>
  })

  return time
}

export const start = ($: Raise) => $.session.start({ cwd: CWD, surface: 'terminal', isInteractive: true } as never)

/**
 * Usage moved, as the engine says it (d.ts SessionMeasureInput: the figures `$.session.usage()` answers, less
 * `startedAt`, and the units that moved; observed with `changed: ["context","rateLimits","cost"]` on a first request,
 * agent-wiki shared/notes/claude-code/2026-12-14-mod-statusline-redraw-text-chain-2.1.346.md, section 1).
 */
export const measure = ($: Raise, figures: { context: object; rateLimits: object[]; cost?: object } = usage()) =>
  $.session.measure({ context: figures.context, rateLimits: figures.rateLimits, ...(figures.cost ? { cost: figures.cost } : {}), changed: ['context', 'rateLimits', 'cost'] } as never)

/** The status line as the engine asks for it (d.ts StatusLine; `text` null with no command or an empty one, observed). */
export const STATUS = (columns: number, text: string | null = null) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'StatusLine',
    requestId: 'status',
    props: { text, isManaged: false, isWorking: false, maxRows: 5, columns },
  }) as const

/** The hint line as the engine asks for it (d.ts PromptHint), in a window `columns` wide. */
export const HINT_ROW = (hint: string, columns: number, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'PromptHint',
    requestId: 'h1',
    props: { isDraft: false, isWorking: false, hint },
    viewport: { columns, rows: 30 },
    ...extra,
  }) as const

/**
 * Claude Code's theme setting `value`, as `$.config.list()` gives its `/config` row (d.ts 2.1.352 ConfigRow at 2760; the
 * row observed on 2.1.346, its value the setting as written: agent-wiki
 * shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 4). `value` is read again at every call.
 */
export const themeSetting = (on: On, value: () => string) =>
  on('config.list', () => ({
    value: [
      {
        key: 'theme',
        label: 'Theme',
        kind: 'choice' as const,
        value: value(),
        options: ['auto', 'dark', 'light', 'light-daltonized', 'dark-daltonized', 'light-ansi', 'dark-ansi'],
        provider: { plugin: 'engine' },
        isLocked: false,
      },
    ] as never,
  }))

/** How the theme mismatch hint starts (#415): it names the mod. */
export const HINT_START = 'better-tui: This terminal is '

/**
 * The theme mismatch hint as the status line draws it, a row of its own (#415): its text and colour, or undefined
 * where it draws none. The status line as the engine asks for it (`STATUS`), with `maxRows` as given.
 */
export const themeHint = async ($: Raise, maxRows = 5) => {
  const ui = await $.ui.mount({ ...STATUS(200), props: { ...STATUS(200).props, maxRows } })
  const row = (await ui.findAll({ type: 'Text' })).find(t => t.text.startsWith(HINT_START))
  await ui.unmount()
  return row === undefined ? undefined : { text: row.text, color: row.props.color }
}

/** Each Nerd Font icon (a private-use code point) as one space, to read a line without the font. */
export const plain = (text: string | undefined) => (text ?? '').replace(/[\u{E000}-\u{F8FF}\u{F0000}-\u{FFFFD}]/gu, ' ')
