import { expect, test } from 'claude-code/testing'

import {
  type BarData,
  barInk,
  compactWindow,
  fmtReset,
  fmtSession,
  fmtTokens,
  HEADROOM,
  layout,
  palette,
  REFERENCE,
  remoteRepo,
  settingsFiles,
  shortRepo,
  tracks,
} from '../hooks/register'
import { CWD, copy, engine, HINT_ROW, measure, NOW, plain, type Raise, STATUS, start, themeHint, themeSetting, USER_SETTINGS, usage } from './engine'

/** The palette on the dark reference background, which a session that finds no other draws on. */
const INK = palette(REFERENCE)

type Drawn = { findAll: (q: { type: 'Text' }) => Promise<{ text: string; props: Record<string, unknown> }[]> }

/** The bar's text: the one Text that holds the line. */
const bar = async (ui: Drawn) => (await ui.findAll({ type: 'Text' }))[0]?.text

test('the bar draws the demo figures in the status line', async ($, on) => {
  engine(on)
  await start($)

  const ui = await $.ui.mount(STATUS(200))
  expect(plain(await bar(ui))).toBe(DEMO_ROW)
  await ui.unmount()
})

const DEMO_ROW =
  '  Doofess/claude-setup  Branch → main │   Opus   high │   ████████ 42%  112k/267k │   5H ████████ 23%  → 2h10m │   7D ████████ 41%  → 3d4h │ $ 1.23 │   1h33m'

/** The bar at `columns`, its whole text and its spans (each Text but the one that holds them). */
const drawn = async ($: Raise, columns: number, text: string | null = null) => {
  const ui = await $.ui.mount(STATUS(columns, text))
  const texts = await ui.findAll({ type: 'Text' })
  await ui.unmount()
  return { line: texts[0]?.text ?? '', spans: texts.slice(1).map(t => ({ text: t.text, color: t.props.color, bold: t.props.bold })) }
}

/** The span whose text is exactly `text`. */
const spanOf = (spans: { text: string; color: unknown; bold: unknown }[], text: string) => spans.find(s => s.text === text)

const ICON = {
  github: '\u{F09B} ',
  gitlab: '\u{F296} ',
  robot: '\u{F06A9} ',
  bolt: '\u{F0E7} ',
  ctx: '\u{F1C0} ',
  clock: '\u{F0150} ',
  fiveHour: '\u{F017} ',
}

test('with BETTER_TUI_NERD_FONT at 0, Symbol icons replace the Nerd Font icons and the rest of the line is the same', async ($, on) => {
  // #414 (spec #409): repo ⚷, model ✻, effort ↯, context ≡, 5-hour ◷, 7-day ▦, session time ◴, each and a space.
  engine(on, { env: { BETTER_TUI_NERD_FONT: '0' } })
  await start($)

  const { line } = await drawn($, 200)
  expect(line).toBe('⚷ Doofess/claude-setup  Branch → main │ ✻ Opus ↯ high │ ≡ ████████ 42%  112k/267k │ ◷ 5H ████████ 23%  → 2h10m │ ▦ 7D ████████ 41%  → 3d4h │ $ 1.23 │ ◴ 1h33m')
  // No private-use (Nerd Font) code point: it reads the same in Consolas or Cascadia Mono.
  expect(line).toBe(plain(line))
})

test('the window meters name their window once, in the meter\'s colour', async ($, on) => {
  engine(on)
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(spanOf(spans, '5H')?.color).toBe(INK.meterLow)
  expect(spanOf(spans, ICON.fiveHour)?.color).toBe(INK.meterLow)
  expect(plain(line).split('5H').length - 1).toBe(1)
})

test('leftover room is filled again with smaller pieces', async ($, on) => {
  // At 129 cells the 7-day reset drops before the 5-hour one, but once the 5-hour reset (one cell wider) has gone
  // too, the 7-day reset fits again and comes back (122 before #414's `Branch →`, 7 cells wider than the icon).
  engine(on)
  await start($)

  const { line } = await drawn($, 129)
  expect([...line].length).toBe(129)
  expect(line).not.toContain('$ 1.23')
  expect(line).not.toContain('→ 2h10m')
  for (const piece of ['Doofess/claude-setup', 'high', '→ 3d4h']) {
    expect(line).toContain(piece)
  }
})

test('the model and its effort stay together', async ($, on) => {
  engine(on)
  await start($)

  const { line } = await drawn($, 110)
  expect(line).toContain('Opus')
  expect(line).toContain('high')
})

// With the Nerd Font icons and the Symbol icons alike (BETTER_TUI_NERD_FONT at 1, then 0), each icon one cell.
for (const font of ['1', '0']) {
  test(`the pieces drop by importance, the repo giving up its cells first, and the context always stays whole (BETTER_TUI_NERD_FONT=${font})`, async ($, on) => {
    engine(on, { env: { BETTER_TUI_NERD_FONT: font } })
    await start($)
    // In the order they go: the session time first, the branch last (the owner's Q40, #414: the effort, the model and
    // the branch move whole to the hint line once all else has, so the engine cuts no figure).
    const markers = {
      'session time': '1h33m',
      cost: '$ 1.23',
      '7d reset': '→ 3d4h',
      '5h reset': '→ 2h10m',
      '7d meter': '41%',
      '5h meter': '23%',
      effort: 'high',
      model: 'Opus',
      branch: 'Branch',
    }
    const goneAt: Record<string, number> = {}
    let repoGone: number | undefined
    // The context meter alone, its icon and the space after it, a cell each.
    const context = [...'  ████████ 42%  112k/267k'].length

    for (let columns = 200; columns > 10; columns--) {
      const line = plain((await drawn($, columns)).line)

      for (const [name, marker] of Object.entries(markers)) {
        if (!line.includes(marker) && goneAt[name] === undefined) {
          goneAt[name] = columns
        }
      }

      // The repo gives up its cells first and the branch, past it, keeps its first letter at least; once the line is
      // too wide even so, the repo goes, for good (the owner's Q89, #317).
      const repo = /^⚷? *(?:Doofess\/)?c/.test(line)
      repoGone ??= repo ? undefined : columns
      expect([columns, repo]).toEqual([columns, repoGone === undefined])

      // The context stays, and wherever it fits alone the line fits the row, so the engine cuts no figure.
      expect([columns, line.includes('42%  112k/267k') || columns < context]).toEqual([columns, true])
      expect([columns, [...line].length <= columns || columns < context]).toEqual([columns, true])

      // While the branch is drawn it keeps its first letter at least.
      expect([columns, !line.includes('Branch') || / m(?:ain|a?i?…) │/.test(line)]).toEqual([columns, true])
    }

    expect(Object.keys(goneAt)).toEqual(Object.keys(markers))
    // The effort, the model and the branch go one at a time, after the repo, in that order.
    expect([goneAt.effort, goneAt.model, goneAt.branch].every((at, i, all) => (repoGone ?? 0) > (at ?? 0) && (i === 0 || (all[i - 1] ?? 0) > (at ?? 0)))).toBe(true)
    // At a 60-cell footer the repo and the branch at one letter each still leave the line a cell too wide (53 before
    // #414's `Branch →`, 7 cells wider than the branch icon).
    expect(repoGone).toBe(60)
  })
}

test('a 123-cell footer keeps the repo whole', async ($, on) => {
  // 116 before #414's `Branch →`.
  engine(on)
  await start($)

  const { line } = await drawn($, 123)
  expect([...line].length).toBeLessThanOrEqual(123)
  expect(line).toContain('Doofess/claude-setup')
})

test('a 63-cell footer keeps the context and the model, and the repo gives up its owner, then most letters', async ($, on) => {
  // statusbar.py at COLUMNS=60, less its margin of 4, and the 7 cells #414's `Branch →` adds.
  engine(on)
  await start($)

  const line = plain((await drawn($, 63)).line)
  expect([...line].length).toBeLessThanOrEqual(63)
  for (const stays of ['Opus', 'main', '42%', 'high']) {
    expect(line).toContain(stays)
  }
  expect(line.trimStart().startsWith('c…')).toBe(true)
})

test('absent figures leave their pieces out', async ($, on) => {
  engine(on, {
    usage: () => usage({ rateLimits: [], cost: undefined, startedAt: NOW + 1, context: { tokens: 0, window: 300_000 } }),
    files: { [USER_SETTINGS]: { autoCompactWindow: 300_000 } },
  })
  await start($)

  expect(plain((await drawn($, 200)).line)).toBe('  Doofess/claude-setup  Branch → main │   Opus │   ████████ 0%  0/267k')
})

test('the cost, the model and the effort are coloured', async ($, on) => {
  engine(on)
  await start($)

  const { spans } = await drawn($, 200)
  // The dollar sign is the cost's icon, green with a space after it; the amount is in the text colour.
  expect(spanOf(spans, '$ ')?.color).toBe(INK.success)
  expect(spanOf(spans, '1.23')?.color).toBe(INK.text)
  expect(spanOf(spans, 'Opus')).toEqual({ text: 'Opus', color: INK.claude, bold: true })
  expect(spanOf(spans, 'high')?.color).toBe(INK.error)
})

test('the repo and its icon are the permission violet, the session time and its own clock too', async ($, on) => {
  engine(on)
  await start($)

  const { spans } = await drawn($, 200)
  for (const text of [ICON.github, 'Doofess/claude-setup', ICON.clock, '1h33m']) {
    expect([text, spanOf(spans, text)?.color]).toEqual([text, INK.permission])
  }
  expect(ICON.clock).not.toBe(ICON.fiveHour)
})

/** The Symbol icons (#414, spec #409), each with the palette role its Nerd Font icon is drawn in (the repo's: text). */
const SYMBOLS = [
  ['⚷', 'text'], // repo, U+26B7
  ['✻', 'claude'], // model (Opus), U+273B
  ['↯', 'error'], // effort (high), U+21AF
  ['≡', 'meterLow'], // context, U+2261
  ['◷', 'meterLow'], // 5-hour, U+25F7
  ['▦', 'meterLow'], // 7-day, U+25A6
  ['◴', 'permission'], // session time, U+25F4
] as const

for (const background of [REFERENCE, '#f6f5f3']) {
  test(`on ${background} with no Nerd Font each Symbol icon is drawn in its colour, followed by one space`, async ($, on) => {
    engine(on, { env: { BETTER_TUI_NERD_FONT: '0', TERMINAL_BACKGROUND: background } })
    await start($)
    const ink = palette(background)

    const { spans } = await drawn($, 200)
    for (const [icon, role] of SYMBOLS) {
      expect([icon, spanOf(spans, `${icon} `)?.color]).toEqual([icon, ink[role]])
    }
    // The session time keeps its clock's violet, as with a Nerd Font.
    expect(spanOf(spans, '1h33m')?.color).toBe(ink.permission)
  })
}

test('each Symbol icon is one code point with no Emoji property', () => {
  // The mod counts a code point as one cell (cellsOf). The Unicode data gives none of these East Asian Wide width:
  // ⚷ ✻ ↯ ◷ ◴ are Neutral, ≡ and ▦ Ambiguous, as is the → (U+2192) the bar's reset times have drawn since #322,
  // whose hint-line placements count it as one cell and lined up under their meters in #322's live checks. That
  // Claude Code counts the seven alike is the live check's (#414).
  for (const [icon] of SYMBOLS) {
    expect([icon, [...icon].length, /\p{Emoji}/u.test(icon)]).toEqual([icon, 1, false])
  }
})

test('with no Nerd Font under NO_COLOR the Symbol icons are drawn with no colour', async ($, on) => {
  engine(on, { env: { BETTER_TUI_NERD_FONT: '0', NO_COLOR: '1' } })
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(line).toEndWith('│ $ 1.23 │ ◴ 1h33m')
  expect(spans.filter(s => s.color !== undefined)).toEqual([])
})

test('a GitLab repo takes GitLab\'s icon and orange', async ($, on) => {
  const gitlab = () => ({ vcs: 'git', root: CWD, mainRoot: CWD, revision: 'abc', branch: 'main', defaultBranch: null, remote: 'https://gitlab.com/grp/proj.git' })
  engine(on, { vcs: gitlab })
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(spanOf(spans, ICON.gitlab)?.color).toBe(INK.gitlab)
  expect(spanOf(spans, 'grp/proj')?.color).toBe(INK.gitlab)
  expect(line.startsWith(`${ICON.gitlab}grp/proj  `)).toBe(true)
})

test('with no Nerd Font a GitLab repo takes the one repo icon, ⚷ in the text colour, its name in GitLab\'s orange', async ($, on) => {
  // The owner's Q2: the three repo logos become one plain repo symbol.
  engine(on, { vcs: () => copy('https://gitlab.com/grp/proj.git'), env: { BETTER_TUI_NERD_FONT: '0' } })
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(line.startsWith('⚷ grp/proj  Branch → main │ ')).toBe(true)
  expect(spanOf(spans, '⚷ ')?.color).toBe(INK.text)
  expect(spanOf(spans, 'grp/proj')?.color).toBe(INK.gitlab)
})

// Linux's standard font (DejaVu Sans Mono) has no ⚷ (U+26B7); Windows Terminal draws it from Segoe UI Symbol, under WSL
// too (the Fable agent's DirectWrite probe of 2026-12-19, Cascadia Mono and Consolas alike). With no icon at all, one
// arrow joins the repo and the branch (#437).
for (const [platform, place] of [
  ['linux', 'Repo → Doofess/claude-setup → main'],
  ['wsl', '⚷ Doofess/claude-setup  Branch → main'],
  ['windows', '⚷ Doofess/claude-setup  Branch → main'],
  ['macos', '⚷ Doofess/claude-setup  Branch → main'],
] as const) {
  test(`with no Nerd Font on ${platform} the repo and branch read \`${place}\``, async ($, on) => {
    engine(on, { env: { BETTER_TUI_NERD_FONT: '0' }, platform: () => platform })
    await start($)

    expect((await drawn($, 200)).line).toStartWith(`${place} │ ✻ Opus`)
  })
}

test('with no icon at all a detached head in a repo keeps `Branch →` before its short sha', async ($, on) => {
  // engine.tsx's `copy`, its branch null where HEAD is detached: d.ts 2.1.353 VcsWorkingCopy.branch (24133), "null
  // where it is on none", with `revision` what is checked out.
  engine(on, { env: { BETTER_TUI_NERD_FONT: '0' }, platform: () => 'linux', vcs: () => copy(undefined, null) })
  await start($)

  expect((await drawn($, 200)).line).toStartWith('Repo → Doofess/claude-setup  Branch → 0123456 │ ✻ Opus')
})

test('`Repo →` is in the text colour and the repo keeps its own', async ($, on) => {
  engine(on, { env: { BETTER_TUI_NERD_FONT: '0' }, platform: () => 'linux' })
  await start($)

  expect((await drawn($, 200)).spans.slice(0, 3)).toEqual([
    { text: 'Repo', color: INK.text, bold: false },
    { text: ' → ', color: INK.text, bold: false },
    { text: 'Doofess/claude-setup', color: INK.permission, bold: false },
  ])
})

test('after a hot reload (no session.start) the bar draws `Repo →` until the platform is read after the draw, then ⚷', async ($, on) => {
  const time = engine(on, { env: { BETTER_TUI_NERD_FONT: '0' }, platform: () => 'windows' })
  await measure($)

  const ui = await $.ui.mount(STATUS(200))
  expect(await bar(ui)).toStartWith('Repo → Doofess/claude-setup')
  await time.advance(1)
  expect(await bar(ui)).toStartWith('⚷ Doofess/claude-setup')
  await ui.unmount()
})

test('with a Nerd Font on Linux the repo keeps its Nerd Font icon', async ($, on) => {
  engine(on, { platform: () => 'linux' })
  await start($)

  expect((await drawn($, 200)).line).toStartWith(`${ICON.github}Doofess/claude-setup  Branch → main`)
})

test('a self-hosted GitLab remote, over ssh with a port, takes the GitLab look too', async ($, on) => {
  // statusbar.py's workspace.repo case: the mod has no workspace.repo (the repo comes from the engine's working
  // copy's remote alone), so its GitLab look comes from the remote, whatever its host and form.
  engine(on, { vcs: () => copy('ssh://git@gitlab.example.org:2222/a/b.git') })
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(line.startsWith(`${ICON.gitlab}a/b  `)).toBe(true)
  expect(spanOf(spans, 'a/b')?.color).toBe(INK.gitlab)
})

test('outside a repo there is no repo or branch; a detached head shows its short sha', async ($, on) => {
  let copy: object | null = null
  engine(on, { vcs: () => copy })
  await start($)
  expect(plain((await drawn($, 200)).line).startsWith('  Opus')).toBe(true)

  copy = { vcs: 'git', root: CWD, mainRoot: CWD, revision: '0123456789abcdef', branch: null, defaultBranch: null, remote: null }
  await measure($)
  expect(plain((await drawn($, 200)).line).startsWith('Branch → 0123456 │   Opus')).toBe(true)
})

test('the model icon is the robot, in the model\'s colour, or the text colour for a model with no family', async ($, on) => {
  let model = 'claude-opus-5-5'
  engine(on, { model: () => model, label: () => (model === 'claude-opus-5-5' ? 'Opus' : undefined) })
  await start($)
  expect(spanOf((await drawn($, 200)).spans, ICON.robot)?.color).toBe(INK.claude)

  // A model the engine has no display name for shows its id.
  model = 'x-model'
  await measure($)
  const { spans } = await drawn($, 200)
  expect(spanOf(spans, ICON.robot)?.color).toBe(INK.text)
  expect(spanOf(spans, 'x-model')?.color).toBe(INK.text)
})

test('each model family its own colour, as the agent rows draw it', async ($, on) => {
  let model = ''
  engine(on, { model: () => model, label: () => model })
  await start($)

  for (const [id, role] of [
    ['claude-opus-5-5', 'claude'],
    ['claude-sonnet-5-5', 'ide'],
    ['claude-haiku-5-5', 'planMode'],
    ['claude-mythos-1', 'text'],
  ] as const) {
    model = id
    await measure($)
    expect([id, spanOf((await drawn($, 200)).spans, id)]).toEqual([id, { text: id, color: INK[role], bold: true }])
  }
})

test('the effort has a bolt in its colour, each level its own; the words keep a dot', async ($, on) => {
  let level = 'low'
  engine(on, { env: { CLAUDE_CODE_EFFORT_LEVEL: 'low' } })
  on('turn.step', async function* () {
    return { turnId: 't', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  await start($)

  for (const [effort, role] of [['low', 'success'], ['medium', 'warning'], ['high', 'error']] as const) {
    level = effort
    await steps($, level)
    const { spans } = await drawn($, 200)
    expect([effort, spanOf(spans, ICON.bolt)?.color, spanOf(spans, effort)?.color]).toEqual([effort, INK[role], INK[role]])
  }

})

/** The colours of the `n` spans after the span `after` (an icon), letter by letter, and that icon's. */
const after = (spans: { text: string; color: unknown; bold: unknown }[], icon: string, n: number) => {
  const at = spans.findIndex(s => s.text === icon)
  return { icon: spans[at]?.color, letters: spans.slice(at + 1, at + 1 + n).map(s => [s.text, s.color, s.bold]) }
}

// The three effects stay still (the owner's Q83, #322): each is drawn the same a minute on.
test('xhigh is a still shimmer: the violet word with its middle letter in the lighter violet', async ($, on) => {
  const time = engine(on, { env: { CLAUDE_CODE_EFFORT_LEVEL: 'xhigh' } })
  await start($)
  const still = [...'xhigh'].map((c, i) => [c, i === 2 ? INK.autoAcceptShimmer : INK.autoAccept, false])

  for (const at of ['now', 'a minute on']) {
    const { icon, letters } = after((await drawn($, 200)).spans, ICON.bolt, 5)
    expect([at, icon, letters]).toEqual([at, INK.autoAccept, still])
    await time.advance(60_000)
  }
})

test('max is a still rainbow: a red bolt, then orange, yellow and green', async ($, on) => {
  const time = engine(on, { env: { CLAUDE_CODE_EFFORT_LEVEL: 'max' } })
  await start($)

  for (const at of ['now', 'a minute on']) {
    const { icon, letters } = after((await drawn($, 200)).spans, ICON.bolt, 3)
    expect([at, icon, letters]).toEqual([
      at,
      INK.rainbowRed,
      [
        ['m', INK.rainbowOrange, false],
        ['a', INK.rainbowYellow, false],
        ['x', INK.rainbowGreen, false],
      ],
    ])
    await time.advance(60_000)
  }
})

test('Fable\'s name is a still gold gradient in bold, gold to amber, the robot in the first gold', async ($, on) => {
  const time = engine(on, { model: () => 'claude-fable-5-1', label: () => 'Fable 5.1' })
  await start($)
  const G = [INK.fableGold1, INK.fableGold2, INK.fableGold3, INK.fableGold4, INK.fableGold5]
  // statusbar.py's linear gradient over the name's nine letters, in the palette's five stops.
  const stops = [0, 1, 1, 2, 2, 3, 3, 4, 4]

  for (const at of ['now', 'a minute on']) {
    const { icon, letters } = after((await drawn($, 200)).spans, ICON.robot, 9)
    expect([at, icon, letters]).toEqual([at, INK.fableGold1, [...'Fable 5.1'].map((c, i) => [c, G[stops[i] as number], true])])
    await time.advance(60_000)
  }
})

/** How many `$.clock.every` periods of each length ran beneath the plugin. */
const periodsOf = (on: Parameters<typeof engine>[0]) => {
  const by: Record<number, number> = {}
  on('*', (_, e, next) => {
    if (next.is('clock.every', e)) {
      by[e.ms] = (by[e.ms] ?? 0) + 1
    }

    return next(e as never)
  })
  return by
}

test('no timer runs for the effects: whatever the model or effort, the bar\'s only timer is its minute', async ($, on) => {
  const periods = periodsOf(on)
  let model = 'claude-opus-5-5'
  const time = engine(on, { model: () => model, label: () => model })
  on('turn.step', async function* () {
    return { turnId: 't', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  await start($)
  const ui = await $.ui.mount(STATUS(200))

  for (const [id, effort] of [
    ['claude-opus-5-5', 'high'],
    ['claude-opus-5-5', 'xhigh'],
    ['claude-opus-5-5', 'max'],
    ['claude-fable-5-1', 'high'],
    ['claude-fable-5-1', 'max'],
  ] as const) {
    model = id
    await steps($, effort)
    await measure($)
    await time.advance(60_000)
  }

  await ui.unmount()
  expect(Object.keys(periods)).toEqual(['60000'])
})

/** A main-loop request at `effort` (d.ts TurnStepInput: no agentId on main; `effort` the level it asks for). */
const steps = async ($: Raise, effort?: string) => {
  for await (const _ of $.turn.step({ turnId: 't', index: 0, model: 'claude-opus-5-5', messageCount: 1, ...(effort === undefined ? {} : { effort }) } as never)) {
    // the chunks are the engine's
  }
}

// #414 (the owner's Q11, Q17): the branch is a word label with any font, as the `Time` label was.
for (const font of ['1', '0']) {
  test(`the branch reads \`Branch → <name>\`, Branch in the meters' yellow, the arrow and the name the text colour (BETTER_TUI_NERD_FONT=${font})`, async ($, on) => {
    engine(on, { env: { BETTER_TUI_NERD_FONT: font } })
    await start($)

    const { line, spans } = await drawn($, 200)
    const at = spans.findIndex(s => s.text === 'Branch')
    expect(spans.slice(at, at + 3)).toEqual([
      { text: 'Branch', color: INK.meterMid, bold: false },
      { text: ' → ', color: INK.text, bold: false },
      { text: 'main', color: INK.text, bold: false },
    ])
    // No branch icon in either set.
    expect(line).not.toContain('\u{E0A0}')
  })
}

test('a meter\'s icon and figures take its level\'s colour, its blocks the level\'s fill and track', async ($, on) => {
  let used = 42
  engine(on, { usage: () => usage({ rateLimits: [{ kind: 'five_hour', percentUsed: used }] }) })
  await start($)
  const tracks = trackColours()

  const { spans } = await drawn($, 200)
  expect(spanOf(spans, ICON.ctx)?.color).toBe(INK.meterLow)
  expect(spanOf(spans, ' 42%  112k/267k')?.color).toBe(INK.meterLow)

  // Green below 50, yellow from 50, orange from 70, red from 90: 8 cells filled to the percentage, rounded half up.
  for (const [pct, fill, track, filled] of [
    [49, INK.meterLow, tracks.low, 4],
    [50, INK.meterMid, tracks.mid, 4],
    [70, INK.claude, tracks.high, 6],
    [90, INK.error, tracks.max, 7],
    [100, INK.error, tracks.max, 8],
    [0, INK.meterLow, tracks.low, 0],
  ] as const) {
    used = pct
    await measure($)
    const meter = (await drawn($, 200)).spans
    const blocks = [
      ...(filled > 0 ? [{ text: '█'.repeat(filled), color: fill, bold: false }] : []),
      ...(filled < 8 ? [{ text: '█'.repeat(8 - filled), color: track, bold: false }] : []),
    ]
    // The window's name, a space, then the blocks.
    const at = meter.findIndex(s => s.text === '5H') + 2
    expect([pct, ...meter.slice(at, at + blocks.length)]).toEqual([pct, ...blocks])
  }
})

/** Today's meter tracks on the dark reference (statusbar.py's LEVELS), each its fill's hue at a third of the brightness. */
const trackColours = () => ({ low: '#194325', mid: '#4e4314', high: '#48281d', max: '#55242b' })

// In Nerd Font icons and in Symbol icons (BETTER_TUI_NERD_FONT at 1, then 0).
for (const font of ['1', '0']) {
  test(`everything visible has a colour, the separators and reset times the text colour, nothing dim (BETTER_TUI_NERD_FONT=${font})`, async ($, on) => {
    engine(on, { env: { BETTER_TUI_NERD_FONT: font } })
    await start($)

    const { spans } = await drawn($, 200)

    for (const span of spans.filter(s => s.text.trim() !== '')) {
      expect([span.text, span.color === undefined]).toEqual([span.text, false])
      expect([span.text, span.color === INK.dim]).toEqual([span.text, false])
    }

    expect(spanOf(spans, ' │ ')?.color).toBe(INK.text)
    expect(spanOf(spans, '→ 2h10m')?.color).toBe(INK.text)
  })
}

test('every colour the bar draws is one of the palette or a meter track', async ($, on) => {
  engine(on, { usage: () => usage({ rateLimits: [{ kind: 'five_hour', percentUsed: 95 }, { kind: 'seven_day', percentUsed: 75 }] }) })
  await start($)
  const allowed = new Set<unknown>([...Object.values(INK), ...Object.values(trackColours())])

  for (const span of (await drawn($, 200)).spans.filter(s => s.color !== undefined)) {
    expect([span.text, allowed.has(span.color)]).toEqual([span.text, true])
  }
})

test('with NO_COLOR set, the bar draws no colour', async ($, on) => {
  engine(on, { env: { NO_COLOR: '1' } })
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(plain(line)).toBe(DEMO_ROW)
  expect(spans.filter(s => s.color !== undefined)).toEqual([])
})

/**
 * The live check's world at an 80-column window (2026-12-14, `-Columns 80`): Opus 5.5 at high effort in its 400k
 * auto-compact window, 37k of context, no plan reading yet. The engine's `columns` is the window's less 4, the cells
 * statusbar.py fitted to (observed 116 at 120: agent-wiki shared/notes/claude-code/
 * 2026-12-13-mod-statusbar-port-refresh-2.1.346.md, "Width").
 */
const AT_80 = 80 - 4
const narrow = (on: Parameters<typeof engine>[0], branch: string, env: Record<string, string> = {}) =>
  engine(on, {
    usage: () => usage({ context: { tokens: 37_000, window: 1_000_000 }, rateLimits: [], cost: undefined }),
    label: () => 'Opus 5.5',
    vcs: () => copy('https://github.com/Doofess/claude-setup.git', branch),
    files: { [USER_SETTINGS]: { autoCompactWindow: 400_000, effortLevel: 'high' } },
    env,
  })

test('at an 80-column window the bar keeps its pieces, the repo cut to fit, then the branch', async ($, on) => {
  narrow(on, 'mod-statusbar-317')
  await start($)

  // statusbar.py's row in the live check's B80.png, on the integration tip, was `  claud…    mod-statusbar-317 │ …`:
  // #414's `Branch →` takes 7 cells more, 4 of them the repo's, down to one letter, and 3 off the branch's end.
  expect(plain((await drawn($, AT_80)).line)).toBe('  c…  Branch → mod-statusbar… │   Opus 5.5   high │   ████████ 10%  37k/367k')
})

test('a branch too long for the window is cut with an ellipsis once the repo is at its shortest, so no piece is cut by the engine', async ($, on) => {
  // Live at 80 columns on a worktree branch (A80.png): the pieces that always stay came to 89 cells, and the engine
  // cut the line at the row's edge through the context meter.
  narrow(on, 'worktree-agent-ae6698831d44487a6')
  await start($)

  const line = plain((await drawn($, AT_80)).line)
  expect(line).toBe('  c…  Branch → worktree-agen… │   Opus 5.5   high │   ████████ 10%  37k/367k')
  expect([...line].length).toBe(AT_80)

  // The fit is the footer row's `columns`, not the window's: `viewport.columns` is the whole surface (d.ts
  // RenderViewport, "Cells across"), 4 cells wider than the row the line is cut at.
  const ui = await $.ui.mount({ ...STATUS(AT_80), viewport: { columns: 80, rows: 30 } } as never)
  expect(plain((await ui.findAll({ type: 'Text' }))[0]?.text)).toBe(line)
  await ui.unmount()
})

test('where the repo and branch at their shortest still leave the line too wide, the repo goes, the branch takes its room and the context stays whole', async ($, on) => {
  // Live at 60 columns on a worktree branch (c60.png, the live check of f3c5690): `c… │ w… │ … 37k/36…`, the pieces
  // that always stay a cell over the 56-cell footer even with the repo and the branch at one letter each, and the
  // engine cut the context's figure. The repo goes then, not the branch (the owner's Q89, #317: the repo does not
  // change in a session, and the branch tells worktrees and pull requests apart). Since #414's `Branch →`, 7 cells
  // wider than the branch icon, that is a 64-column window, at which the branch takes back the repo's room.
  narrow(on, 'worktree-agent-ae6698831d44487a6')
  await start($)

  const line = plain((await drawn($, 64 - 4)).line)
  expect(line).toBe('Branch → wor… │   Opus 5.5   high │   ████████ 10%  37k/367k')
  expect([...line].length).toBe(60)
})

// The owner's Q40 (2026-12-19): `Branch →` stays, and no figure is ever cut by the engine at the row's edge; a piece
// that does not fit moves whole to the hint line. Names the bar shortens itself with `…` are fine.
for (const font of ['1', '0']) {
  for (const branch of ['mod-statusbar-317', 'worktree-agent-ae6698831d44487a6']) {
    test(`at 60 and 80 columns no figure is cut, the context whole on the bar (BETTER_TUI_NERD_FONT=${font}, branch ${branch})`, async ($, on) => {
      narrow(on, branch, { BETTER_TUI_NERD_FONT: font })
      await start($)

      for (const columns of [60, 80]) {
        const line = plain((await drawn($, columns - 4)).line)
        // The line fits the footer row, so the engine cuts nothing, and it ends with the context's whole figure.
        expect([columns, [...line].length <= columns - 4, /│ [ ≡] ████████ 10% {2}37k\/367k$/.test(line)]).toEqual([columns, true, true])
      }
    })
  }
}

test('at 60 columns the effort moves whole to the hint line, the branch takes back the room it leaves and the context stays whole', async ($, on) => {
  // c60.png's world (the live check of f3c5690): the repo, the branch at one letter, the model, the effort and the
  // context are 58 cells with #414's `Branch →`, 2 over the 56-cell footer.
  const time = narrow(on, 'worktree-agent-ae6698831d44487a6')
  await start($)

  const line = plain((await drawn($, 60 - 4)).line)
  expect(line).toBe('Branch → worktr… │   Opus 5.5 │   ████████ 10%  37k/367k')
  await time.advance(100)
  const ui = await $.ui.mount(HINT_ROW('? for shortcuts', 60))
  expect(plain((await ui.findAll({ type: 'Text' }))[0]?.text)).toContain(' high')
  await ui.unmount()
})

test('at 40 columns the model and the branch move too, and the context alone stays whole on the bar', async ($, on) => {
  // The manual's 40-column picture (statusbar-narrow.png) showed the context meter cut by the engine.
  narrow(on, 'worktree-agent-ae6698831d44487a6')
  await start($)

  expect(plain((await drawn($, 40 - 4)).line)).toBe('  ████████ 10%  37k/367k')
})

const FIVE = (percentUsed: number, inMs?: number) => ({
  kind: 'five_hour',
  percentUsed,
  ...(inMs === undefined ? {} : { resetsAt: new Date(NOW + inMs).toISOString() }),
})
const SEVEN = (percentUsed: number) => ({ kind: 'seven_day', percentUsed, resetsAt: new Date(NOW + (3 * 86400 + 4 * 3600) * 1000).toISOString() })

test('a plan meter keeps its last value until its window resets, then shows 0% with no reset time', async ($, on) => {
  // A response reports only the windows it has a reading for (observed: only seven_day came, 2026-12-13 note).
  let limits: object[] = [FIVE(23, (2 * 3600 + 10 * 60) * 1000), SEVEN(41)]
  const time = engine(on, { usage: () => usage({ rateLimits: limits }) })
  await start($)

  limits = [SEVEN(42)]
  await measure($, usage({ rateLimits: limits }))
  expect(plain((await drawn($, 200)).line)).toContain('5H ████████ 23%  → 2h10m │   7D ████████ 42%')

  // Past the 5-hour reset with no new report: empty again, its reset time unknown.
  await time.advance((2 * 3600 + 11 * 60) * 1000)
  const line = plain((await drawn($, 200)).line)
  expect(line).toContain('5H ████████ 0% │')
  expect(line).not.toContain('→ 0m')

  // A new report sets it again.
  limits = [FIVE(5, 5 * 3600 * 1000), SEVEN(42)]
  await measure($, usage({ rateLimits: limits }))
  expect(plain((await drawn($, 200)).line)).toContain('5H ████████ 5%  → 2h49m')
})

test('the plan meters are blank in a new session until a response reports them', async ($, on) => {
  let limits: object[] = []
  engine(on, { usage: () => usage({ rateLimits: limits }) })
  await start($)

  expect(plain((await drawn($, 200)).line)).not.toContain('5H')
  expect(plain((await drawn($, 200)).line)).not.toContain('7D')

  limits = [SEVEN(41)]
  await measure($, usage({ rateLimits: limits }))
  const line = plain((await drawn($, 200)).line)
  expect(line).toContain('7D ████████ 41%')
  expect(line).not.toContain('5H')
})

test('before any request the effort is CLAUDE_CODE_EFFORT_LEVEL, else the effortLevel setting', async ($, on) => {
  engine(on, { env: { CLAUDE_CODE_EFFORT_LEVEL: 'low' } })
  await start($)

  expect(plain((await drawn($, 200)).line)).toContain('Opus   low │')
})

test('a model\'s own effortLevel in a later settings file wins over an earlier top-level one', async ($, on) => {
  engine(on, {
    files: {
      [USER_SETTINGS]: { effortLevel: 'low' },
      [`${CWD}/.claude/settings.local.json`]: { modelSettings: { 'claude-opus-5-5': { effortLevel: 'medium' } } },
    },
  })
  await start($)

  expect(plain((await drawn($, 200)).line)).toContain('Opus   medium │')
})

test('the main loop\'s request sets the effort, a subagent\'s does not, and a request with none clears it', async ($, on) => {
  engine(on)
  on('turn.step', async function* () {
    return { turnId: 't', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  await start($)
  expect(plain((await drawn($, 200)).line)).toContain('Opus   high │')

  await steps($, 'medium')
  expect(plain((await drawn($, 200)).line)).toContain('Opus   medium │')

  // A subagent's step (d.ts TurnStepInput.agentId: its id; absent on main) is the agent row's, not the bar's.
  for await (const _ of $.turn.step({ turnId: 't', index: 0, model: 'claude-opus-5-5', messageCount: 1, effort: 'max', agentId: 'a1' } as never)) {
    // the chunks are the engine's
  }
  expect(plain((await drawn($, 200)).line)).toContain('Opus   medium │')

  // No effort on the request (`unset` or `auto`, or a model without effort): none shown, and the setting not read again.
  await steps($)
  expect(plain((await drawn($, 200)).line)).toContain('  Opus │')
  await measure($)
  expect(plain((await drawn($, 200)).line)).toContain('  Opus │')
})

/**
 * A slash command's result row as session.append raises it: a user row of the main conversation (no `agentId`), at
 * the door `command`, whose text is `<local-command-stdout>` around the command's output (d.ts 2.1.346
 * SessionAppendInput, SessionAppendDoor; the texts observed on 2.1.346, agent-wiki shared/notes/claude-code/
 * 2026-12-14-mod-effort-model-live-signals-2.1.346.md, A2, and the probe's logged rows there, run e2 for
 * `/effort medium` and `/model sonnet`: `"door":"command","origin":{"kind":"unclassified"}`, no agentId).
 */
const commandRow = ($: Raise, text: string, over: object = {}) =>
  $.session.append({
    message: { type: 'user', role: 'user', content: [{ type: 'text', text: `<local-command-stdout>${text}</local-command-stdout>` }] },
    door: 'command',
    origin: { kind: 'unclassified' },
    uuid: 'row-1',
    ...over,
  } as never)

test('/effort and /model show at once, with no turn', async ($, on) => {
  let model = 'claude-opus-5-5'
  engine(on, { model: () => model, label: () => (model === 'claude-opus-5-5' ? 'Opus' : 'Sonnet 5.5') })
  await start($)
  const ui = await $.ui.mount(STATUS(200))

  await commandRow($, 'Set effort level to medium (this session only): Balanced')
  expect(plain(await bar(ui))).toContain('Opus   medium │')

  model = 'claude-sonnet-5-5'
  await commandRow($, 'Set model to `Sonnet 5.5` and saved as your default for new sessions')
  expect(plain(await bar(ui))).toContain('Sonnet 5.5   medium │')

  // Another command's output changes nothing.
  await commandRow($, 'Set effort level to')
  expect(plain(await bar(ui))).toContain('Sonnet 5.5   medium │')
  await ui.unmount()
})

test('only a command\'s own output row sets the effort: a quote of one in a response, a tool result or a subagent\'s row does not', async ($, on) => {
  engine(on)
  await start($)
  const ui = await $.ui.mount(STATUS(200))
  const said = '<local-command-stdout>Set effort level to low (this session only): Quick</local-command-stdout>'

  // The model quoting a command's output (d.ts SessionAppendOrigin `model`, door `response`).
  await $.session.append({
    message: { type: 'assistant', role: 'assistant', content: [{ type: 'text', text: `It printed ${said}` }] },
    door: 'response',
    origin: { kind: 'model', model: 'claude-opus-5-5' },
    uuid: 'row-2',
  } as never)
  // A tool's result holding that text (door `tool-result`, origin `tool`).
  await $.session.append({
    message: { type: 'user', role: 'user', content: [{ type: 'text', text: said }] },
    door: 'tool-result',
    origin: { kind: 'tool', tool: 'Read' },
    uuid: 'row-3',
  } as never)
  // A row of a subagent's conversation (d.ts SessionAppendInput.agentId: its id; absent on main).
  await commandRow($, 'Set effort level to low (this session only): Quick', { agentId: 'a1', uuid: 'row-4' })
  // The command's text quoted inside a prompt row at the command door is not its output.
  await $.session.append({
    message: { type: 'user', role: 'user', content: [{ type: 'text', text: `<command-args>${said}</command-args>` }] },
    door: 'command',
    origin: { kind: 'unclassified' },
    uuid: 'row-5',
  } as never)
  expect(plain(await bar(ui))).toContain('Opus   high │')

  await commandRow($, 'Set effort level to low (this session only): Quick', { uuid: 'row-6' })
  expect(plain(await bar(ui))).toContain('Opus   low │')
  await ui.unmount()
})

test('an effort said while the bar\'s figures are being gathered is not undone when that gather ends', async ($, on) => {
  let wrote = () => {}
  const lowWritten = new Promise<void>(resolve => {
    wrote = resolve
  })
  on('*', (_, e, next) => {
    if (next.is('state.set', e) && e.key === 'bar' && (e.value as { effort?: string } | null)?.effort === 'low') {
      wrote()
    }

    return next(e as never)
  })
  // The working copy's answer for one gather is held back until the test lets it go.
  let hold: Promise<object> | undefined
  let reached = () => {}
  const atHold = new Promise<void>(resolve => {
    reached = resolve
  })
  let tokens = 112_000
  engine(on, {
    usage: () => usage({ context: { tokens, window: 1_000_000 } }),
    vcs: () => {
      const held = hold
      hold = undefined

      if (held === undefined) {
        return copy()
      }

      reached()
      return held
    },
  })
  await start($)
  const ui = await $.ui.mount(STATUS(200))
  expect(plain(await bar(ui))).toContain('Opus   high │')

  let release = () => {}
  hold = new Promise(resolve => {
    release = () => resolve(copy())
  })
  // Usage moved: its gather reads the bar, then waits on the working copy.
  tokens = 200_000
  const measured = measure($, usage({ context: { tokens, window: 1_000_000 } }))
  await atHold
  // `/effort low` meanwhile: its own gather runs, unless it waits its turn behind the first (then 200 real ms pass;
  // the test runner has setTimeout, which the mod's types do not declare).
  const said = commandRow($, 'Set effort level to low (this session only): Quick')
  const { setTimeout: later } = globalThis as unknown as { setTimeout: (run: () => void, ms: number) => unknown }
  await Promise.race([lowWritten, new Promise<void>(resolve => later(resolve, 200))])
  release()
  await measured
  await said

  // Both stand: the usage that moved, and the effort said.
  expect(plain(await bar(ui))).toContain('Opus   low │')
  expect(plain(await bar(ui))).toContain('200k/267k')
  await ui.unmount()
})

test('a model switch shows the new model\'s name', async ($, on) => {
  let model = 'claude-opus-5-5'
  engine(on, { model: () => model, label: () => (model === 'claude-opus-5-5' ? 'Opus' : 'Haiku 5.5') })
  on('classic.PostModelSwitch', () => ({}))
  await start($)

  model = 'claude-haiku-5-5'
  // d.ts / 2.1.346 observed (A3): `from_model`, `to_model`, `requested_model`, `source`.
  await $.classic.PostModelSwitch({ from_model: 'claude-opus-5-5', to_model: model, requested_model: 'haiku', source: 'command' } as never)
  const { spans } = await drawn($, 200)
  expect(spanOf(spans, 'Haiku 5.5')?.color).toBe(INK.planMode)
})

test('the bar redraws when usage moves, and each minute for the clock', async ($, on) => {
  let tokens = 112_000
  const time = engine(on, { usage: () => usage({ context: { tokens, window: 1_000_000 } }) })
  await start($)
  const ui = await $.ui.mount(STATUS(200))

  tokens = 200_000
  await measure($, usage({ context: { tokens, window: 1_000_000 } }))
  expect(plain(await bar(ui))).toContain('75%  200k/267k')

  await time.advance(60_000)
  expect(plain(await bar(ui))).toContain('1h34m')
  await ui.unmount()
})

// A hot reload runs `register` again with no session.start, so the bar asks the session where it draws: "Empty in a
// plain -p run" (d.ts 2.1.346, `$.session.surfaces`), `terminal` under the REPL.
for (const [where, surfaces, ticks] of [
  ['under the REPL', ['terminal'], true],
  ['in a -p run', [], false],
] as const) {
  test(`after a hot reload (no session.start), an idle session's bar ${ticks ? 'moves' : 'runs no timer'} with the clock ${where}`, async ($, on) => {
    const periods: number[] = []
    on('*', (_, e, next) => {
      if (next.is('clock.every', e)) {
        periods.push(e.ms)
      }

      return next(e as never)
    })
    const time = engine(on)
    on('session.surfaces', () => ({ value: surfaces }) as never)

    // The first gather after the reload: usage moved.
    await measure($)
    const ui = await $.ui.mount(STATUS(200))
    expect(plain(await bar(ui))).toContain('1h33m')
    periods.length = 0

    await time.advance(60_000)
    expect(plain(await bar(ui))).toContain(ticks ? '1h34m' : '1h33m')
    expect(periods).toEqual(ticks ? [60_000] : [])
    await ui.unmount()
  })
}

test('idle, the bar runs one timer period a minute', async ($, on) => {
  const periods: number[] = []
  on('*', (_, e, next) => {
    if (next.is('clock.every', e)) {
      periods.push(e.ms)
    }

    return next(e as never)
  })
  const time = engine(on)
  await start($)
  periods.length = 0

  await time.advance(10 * 60_000)
  expect(periods).toEqual(Array(10).fill(60_000))
})

test('a long session keeps the bar\'s state one bounded value', { timeoutMs: 60_000 }, async ($, on) => {
  const sizes: number[] = []
  on('*', (_, e, next) => {
    if (next.is('state.set', e) && e.key === 'bar') {
      sizes.push(JSON.stringify(e.value).length)
    }

    return next(e as never)
  })
  let i = 0
  const time = engine(on, { usage: () => usage({ cost: { usd: i }, context: { tokens: 1000 * i, window: 1_000_000 } }) })
  on('turn.step', async function* () {
    return { turnId: 't', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  await start($)

  for (i = 0; i < 2000; i++) {
    await steps($, i % 2 === 0 ? 'high' : 'low')
    await measure($)
    await commandRow($, 'Set effort level to max (this session only)')
    await time.advance(1000)
  }

  expect(Math.max(...sizes)).toBeLessThan(800)
})

// statusbar.py's FormatTest and its short_repo, fmt_elapsed and origin_remote tests, at the helpers register.tsx exports.
test('tokens: 950, 12k, 1.2M', () => {
  for (const [n, text] of [[950, '950'], [12_345, '12k'], [135_000, '135k'], [267_000, '267k'], [1_000_000, '1M'], [1_234_567, '1.2M']] as const) {
    expect(fmtTokens(n)).toBe(text)
  }
})

test('reset times: minutes, hours and minutes, days and hours, and no 0h; under a minute or past is now', () => {
  const now = NOW
  expect(fmtReset(now + 45 * 60_000, now)).toBe('→ 45m')
  expect(fmtReset(now + (2 * 3600 + 10 * 60) * 1000, now)).toBe('→ 2h10m')
  expect(fmtReset(now + (3 * 86400 + 4 * 3600 + 20 * 60) * 1000, now)).toBe('→ 3d4h')
  expect(fmtReset(now + (5 * 86400 + 20 * 60) * 1000, now)).toBe('→ 5d')
  expect(fmtReset(now - 5000, now)).toBe('→now')
})

test('session time: 0m, 12m, 1h33m, 1d2h, 1d', () => {
  for (const [ms, text] of [[0, '0m'], [59_000, '0m'], [12 * 60_000, '12m'], [5_580_000, '1h33m'], [26 * 3_600_000 + 60_000, '1d2h'], [24 * 3_600_000 + 60_000, '1d']] as const) {
    expect([ms, fmtSession(ms)]).toEqual([ms, text])
  }
})

test('a short repo: whole, then without its owner, then cut with an ellipsis', () => {
  expect(shortRepo('Doofess/claude-setup', 20)).toBe('Doofess/claude-setup')
  expect(shortRepo('Doofess/claude-setup', 19)).toBe('claude-setup')
  expect(shortRepo('Doofess/claude-setup', 9)).toBe('claude-s…')
  expect(shortRepo('Doofess/claude-setup', 0)).toBe('c…')
})

test('the repo from the remote: its host kind and path', () => {
  expect(remoteRepo('https://gitlab.com/grp/sub/proj.git')).toEqual({ kind: 'gitlab', path: 'grp/sub/proj' })
  expect(remoteRepo('git@github.com:Doofess/claude-setup.git')).toEqual({ kind: 'github', path: 'Doofess/claude-setup' })
  expect(remoteRepo('https://gitlab.example.org/a/b')).toEqual({ kind: 'gitlab', path: 'a/b' })
  expect(remoteRepo('ssh://git@gitlab.example.org:2222/a/b.git')).toEqual({ kind: 'gitlab', path: 'a/b' })
  expect(remoteRepo('https://bitbucket.org/a/b')).toEqual({ kind: 'other', path: 'a/b' })
  expect(remoteRepo('https://github.com/')).toBeUndefined()
})

test('the settings files in precedence order on Windows', () => {
  expect(settingsFiles('C:/u', 'C:\\p')).toEqual([
    'C:/u/.claude/settings.json',
    'C:/p/.claude/settings.json',
    'C:/p/.claude/settings.local.json',
    'C:/ProgramData/ClaudeCode/managed-settings.json',
  ])
})

// statusbar.py's CompactWindowTest, its engine sources cited there: agent-wiki notes/claude-code/
// 2026-12-04-auto-compact-window-parsing*.md (engine 2.1.336) and the owner's #168 rule.
const modelWindow = (key: string, model = 'claude-opus-5-5', others: Record<string, object> = {}) =>
  compactWindow(model, 1_000_000, undefined, [{ modelSettings: { [key]: { autoCompactWindow: 200_000 }, ...others } }])
const fromFiles = (...files: object[]) => compactWindow('m', 1_000_000, undefined, files)
const fromEnv = (text: string) => compactWindow('m', 2_000_000, text, [{ autoCompactWindow: 300_000 }])

test('the compact window: a model entry under another spelling of the running model applies', () => {
  for (const [key, model] of [
    ['claude-opus-5-5[1m]', 'claude-opus-5-5'], ['claude-opus-5-5', 'claude-opus-5-5[1m]'], ['[1m]', '[1m]'],
    ['claude-opus-5-5[1M]', 'claude-opus-5-5'], ['claude-opus-5-5', 'claude-opus-5-5[1M]'], ['[1M]', '[1m]'],
    ['claude-opus-5-5[2m]', 'claude-opus-5-5'], ['claude-opus-5-5[1m', 'claude-opus-5-5'],
    ['CLAUDE-OPUS-5-5', 'claude-opus-5-5'], ['Claude-Opus-5-5[1m]', 'claude-opus-5-5'], ['claude-opus-5-5', 'Claude-Opus-5-5'],
    ['claude-opus-5-5-20251101', 'claude-opus-5-5'], ['claude-opus-5-5-20991231', 'claude-opus-5-5'], ['claude-opus-5-5-2099123', 'claude-opus-5-5'],
    ['claude-opus-5-5-209912311', 'claude-opus-5-5'], ['claude-opus-5-5-２０９９１２３１', 'claude-opus-5-5'], ['claude-opus-5-5-foo', 'claude-opus-5-5'],
    ['my-claude-opus-5-5', 'claude-opus-5-5'], ['claude-opus-5-5', 'claude-opus-5-5-20251101'], ['claude-opus-5-5-20991231', 'claude-opus-5-5-20251101[1m]'],
    ['claude-opus-5-5', 'claude-opus-5-5-٢٠٢٥١١٠١'], ['claude-opus-4-20250514', 'claude-opus-4'], ['claude-opus-4-x', 'claude-opus-4'],
    ['claude-opus-5.5', 'claude-opus-5-5'], ['claude-opus-5-5', 'claude-opus-5.5'], ['claude-sonnet-5.5', 'claude-sonnet-5-5'],
    ['claude-sonnet-5-5', 'claude-sonnet-5.5'], ['claude-opus-5.5[1m]', 'claude-opus-5-5'], ['claude-opus-5.5-20251101', 'claude-opus-5.5'],
    ['claude-sonnet-5[1m].5', 'claude-sonnet-5'], ['claude-sonnet-5.[1m]5', 'claude-sonnet-5'], ['claude-sonnet-5[1M].5', 'claude-sonnet-5'],
    ['claude-opus-5-[1m]5', 'claude-opus-5-5'], ['claude-sonnet-[1m]5.5', 'claude-sonnet-5'], ['claude-opus-5.٥', 'claude-opus-5-٥'],
    ['', ''], ['[1m]', ''],
    ...['claude-opus-5-5.1', 'claude-opus-5-5.1[1m]', 'claude-opus-5-5_5', 'claude-opus-5-5-x', 'claude-opus-5-5-latest', 'claude-opus-5-5x',
      'claude-opus-5-5-v2', 'claude-opus-5-5@20251101', 'xclaude-opus-5-5', 'x-claude-opus-5-5', 'anthropic/claude-opus-5-5'].map(k => [k, 'claude-opus-5-5']),
  ] as const) {
    expect([key, model, modelWindow(key, model)]).toEqual([key, model, 200_000])
  }
})

test('the compact window: an entry for another model, or with a digit or version segment after the id, does not apply', () => {
  for (const [key, model] of [
    ...['claude-opus-4-5', 'claude-opus-5', 'claude-opus-5-50', 'sonnet', 'opus'].map(k => [k, 'claude-opus-5-5']),
    ['claude-opus-4-1', 'claude-opus-4'], ['claude-sonnet-4-5', 'claude-sonnet-4'], ['claude-sonnet-5-5', 'claude-sonnet-5'],
    ['claude-opus-5-5', 'claude-opus-5'], ['claude-opus-5-5[1m]', 'claude-opus-5'], ['claude-opus-5-12', 'claude-opus-5'],
    ['claude-sonnet-5.5', 'claude-sonnet-5'], ['claude-sonnet-5.1', 'claude-sonnet-5'], ['claude-sonnet-5.5[1m]', 'claude-sonnet-5'],
    ['claude-sonnet-5-5.5', 'claude-sonnet-5'], ['claude-sonnet-5-5', 'claude-sonnet-5'], ['claude-opus-5-[1m]5', 'claude-opus-5'],
    ['claude-opus-٥.5', 'claude-opus-٥'], ['claude-opus-5-5', ''],
  ] as const) {
    expect([key, model, modelWindow(key, model)]).toEqual([key, model, 1_000_000])
  }
})

test('the compact window: the canonical key wins, else the first variant in file order; a later file overrides', () => {
  const variant = { autoCompactWindow: 200_000 }
  const canonicalKey = { autoCompactWindow: 300_000 }
  for (const entries of [{ 'claude-opus-5-5[1m]': variant, 'claude-opus-5-5': canonicalKey }, { 'claude-opus-5-5': canonicalKey, 'claude-opus-5-5[1m]': variant }]) {
    expect(compactWindow('claude-opus-5-5[1m]', 1_000_000, undefined, [{ modelSettings: entries }])).toBe(300_000)
  }
  const others = { 'my-claude-opus-5-5': { autoCompactWindow: 150_000 }, 'claude-opus-5-5-20251101': { autoCompactWindow: 250_000 } }
  expect(modelWindow('claude-opus-5-5', 'claude-opus-5-5', others)).toBe(200_000)
  expect(modelWindow('claude-opus-5-5', 'claude-opus-5-5-20251101', others)).toBe(200_000)

  const mine = { autoCompactWindow: 150_000 }
  const dated = { autoCompactWindow: 250_000 }
  expect(compactWindow('claude-opus-5-5-20251101', 1_000_000, undefined, [{ modelSettings: { 'my-claude-opus-5-5': mine, 'Claude-Opus-5-5-20251101': dated } }])).toBe(150_000)
  expect(compactWindow('claude-opus-5-5-20251101', 1_000_000, undefined, [{ modelSettings: { 'Claude-Opus-5-5-20251101': dated, 'my-claude-opus-5-5': mine } }])).toBe(250_000)

  for (const [earlier, later, expected] of [['claude-opus-5-5', 'claude-opus-5-5[1m]', 200_000], ['my-claude-opus-5-5', 'claude-opus-5-5-20251101', 250_000]] as const) {
    const files = [{ modelSettings: { [earlier]: { autoCompactWindow: expected === 200_000 ? 400_000 : 150_000 } } }, { modelSettings: { [later]: { autoCompactWindow: expected } } }]
    expect(compactWindow('claude-opus-5-5', 1_000_000, undefined, files)).toBe(expected)
  }
  const files = [{ modelSettings: { 'claude-opus-5-5[1m]': { autoCompactWindow: 200_000 } } }, { modelSettings: { 'claude-sonnet-5-5': { autoCompactWindow: 150_000 } } }]
  expect(compactWindow('claude-opus-5-5', 1_000_000, undefined, files)).toBe(200_000)
})

test('the compact window from the settings files: an integer of 100k or more; a top-level value resets per-model ones', () => {
  expect(compactWindow('m', 200_000, '150000', [{ autoCompactWindow: 300_000 }])).toBe(150_000)
  expect(compactWindow('m', 200_000, '500000', [])).toBe(200_000)
  expect(fromFiles({ modelSettings: { m: { autoCompactWindow: 150_000 } } }, { autoCompactWindow: 300_000 })).toBe(300_000)
  expect(fromFiles({ autoCompactWindow: 300_000 }, { modelSettings: { m: { autoCompactWindow: 150_000 } } })).toBe(150_000)
  expect(compactWindow('m', 200_000, undefined, [{ modelSettings: { m: { autoCompactWindow: 'auto' } } }])).toBe(200_000)
  expect(compactWindow('m', 200_000, undefined, [])).toBe(200_000)
  for (const w of [350_000, 150_000, 100_000]) {
    expect(fromFiles({ autoCompactWindow: w })).toBe(w)
  }
  for (const dropped of ['400k', '0.4M', '400000', 'auto', 400, 99_999, 0, true, null]) {
    expect([dropped, fromFiles({ autoCompactWindow: 300_000 }, { autoCompactWindow: dropped })]).toEqual([dropped, 300_000])
  }
  expect(fromFiles({ modelSettings: { m: { autoCompactWindow: 150_000 } } }, { autoCompactWindow: 'auto' })).toBe(150_000)
  for (const dropped of ['400k', 'auto', 400]) {
    expect(fromFiles({ autoCompactWindow: dropped })).toBe(1_000_000)
  }
  expect(fromFiles({ autoCompactWindow: 300_000, modelSettings: { m: { autoCompactWindow: 400_000 } } })).toBe(400_000)
  expect(fromFiles({ autoCompactWindow: 300_000, modelSettings: { m: { autoCompactWindow: 'auto' } } })).toBe(1_000_000)
  for (const dropped of ['400k', '0.4M', '400000', 400, 99_999]) {
    expect(fromFiles({ autoCompactWindow: 350_000, modelSettings: { m: { autoCompactWindow: dropped } } })).toBe(350_000)
  }
  // Past JavaScript's Number.MAX_SAFE_INTEGER, which the engine's settings schema keeps. The figures come as the
  // settings file's text, as `fs.read` hands them over.
  const read = (text: string) => JSON.parse(text) as object
  expect(fromFiles({ autoCompactWindow: 300_000 }, read('{"autoCompactWindow": 9007199254740991}'))).toBe(1_000_000)
  expect(fromFiles({ autoCompactWindow: 300_000 }, read('{"autoCompactWindow": 9007199254740993}'))).toBe(300_000)
  expect(fromFiles({ autoCompactWindow: 300_000 }, read('{"autoCompactWindow": 1e20}'))).toBe(300_000)
  expect(fromFiles(read('{"autoCompactWindow": 300000, "modelSettings": {"m": {"autoCompactWindow": 9007199254740993}}}'))).toBe(300_000)
})

test('the compact window from CLAUDE_CODE_AUTO_COMPACT_WINDOW, as the engine reads it', () => {
  for (const [text, tokens] of [['400k', 400_000], ['0.4M', 400_000], ['400K', 400_000], ['1m', 1_000_000], ['150000', 150_000], ['1000000.0', 1_000_000]] as const) {
    expect([text, compactWindow('m', 1_000_000, text, [])]).toEqual([text, tokens])
  }
  for (const [text, tokens] of [
    ['400_000', 400_000], ['400,000', 400_000], ['400 000', 400_000], ['400\u00a0000', 400_000], ['1,000,000', 1_000_000],
    ['+400000', 400_000], ['4e5', 400_000], ['1e6', 1_000_000], ['1.5e5', 150_000],
    ['400 k', 400_000], ['400K', 400_000], ['0.4M', 400_000], ['  400k  ', 400_000], ['100.0006k', 100_001],
    // The leading digits of trailing text are tokens, raised to 100,000; exactly 1 token is usable.
    ['400abc', 100_000], ['1,5', 100_000], ['0.001k', 100_000],
    // Below one token, unusable, or not an integer exponent form: the settings stand.
    ['0.5', 300_000], ['auto', 300_000], ['', 300_000], ['-400000', 300_000], ['1e999k', 300_000],
    ['1.5e0', 300_000], ['4.00005e4', 300_000], ['1e-1', 300_000], ['0.0007k', 300_000], ['0.0004k', 300_000],
  ] as const) {
    expect([text, fromEnv(text)]).toEqual([text, tokens])
  }
  for (const text of ['400', '99999', '1000']) {
    expect(compactWindow('m', 1_000_000, text, [{ autoCompactWindow: 300_000 }])).toBe(100_000)
  }
  for (const text of ['abc', '0']) {
    expect(compactWindow('m', 1_000_000, text, [{ autoCompactWindow: 300_000 }])).toBe(300_000)
  }
})

test('the context meter is full 33k below the compact window', () => {
  expect(300_000 - HEADROOM).toBe(267_000)
})

// The overflow record the bar's layout gives the hint line, from statusbar.py's DEMO figures (the figures the gather
// above makes of `usage()`, settings and the working copy): statusbar.py's record tests, at `layout`.
const DEMO: BarData = {
  repo: { kind: 'github', path: 'Doofess/claude-setup' },
  branch: 'main',
  model: { id: 'claude-opus-5-5', label: 'Opus' },
  effort: 'high',
  tokens: 112_000,
  window: 1_000_000,
  compact: 300_000,
  plans: {
    five_hour: { percent: 23, resetsAt: NOW + (2 * 3600 + 10 * 60) * 1000 },
    seven_day: { percent: 41, resetsAt: NOW + (3 * 86400 + 4 * 3600) * 1000 },
  },
  cost: 1.23,
  startedAt: NOW - 5_580_000,
  now: NOW,
}
const BAR_INK = barInk(INK, tracks(REFERENCE))
const textOf = (spans: { text: string }[]) => plain(spans.map(s => s.text).join(''))
/** Where the hint line's columns start: the status line's first cell (statusbar.py's STATUS_X, measured on 2.1.310). */
const STATUS_X = 2

/** The widest room, from 200 cells down, whose fitted line passes `test`, with its line and record. */
const recordWhere = (test: (line: string) => boolean) => {
  for (let room = 200; room > 56; room--) {
    const { line, overflow } = layout(DEMO, BAR_INK, true, room)

    if (test(textOf(line))) {
      return { room, line: textOf(line), overflow }
    }
  }

  throw new Error('no such room')
}

/** Cells to the first meter block in `text` after `from`. */
const blockAt = (text: string, from = 0) => [...text.slice(0, text.indexOf('█', from))].length

// #437 (spec #409, the owner's decisions of 2026-12-19): with no icons at all (no Nerd Font, and no ⚷, as on Linux's
// standard font) the repo and the branch read as one piece, `Repo → owner/name → main`, the branch's `Branch →` one
// arrow in the text colour.
test('with no icons at all the repo and the branch are joined by an arrow in the text colour', () => {
  const { line } = layout(DEMO, BAR_INK, false, 200, false)

  expect(textOf(line)).toStartWith('Repo → Doofess/claude-setup → main │ ✻ Opus ↯ high │ ')
  expect(line.slice(0, 5)).toEqual([
    { text: 'Repo', colour: INK.text, bold: false },
    { text: ' → ', colour: INK.text, bold: false },
    { text: 'Doofess/claude-setup', colour: INK.permission, bold: false },
    { text: ' → ', colour: INK.text, bold: false },
    { text: 'main', colour: INK.text, bold: false },
  ])
})

// The owner's decisions 2 and 3, and the acceptance criterion's detached commit: each keeps `Branch → `.
for (const [name, data, icons, repoSymbol, place] of [
  // `textOf` reads the Nerd Font's GitHub icon as a space.
  ['with the Nerd Font icons', DEMO, true, false, '  Doofess/claude-setup  Branch → main'],
  ['with the ⚷ Symbol icon', DEMO, false, true, '⚷ Doofess/claude-setup  Branch → main'],
  ['with no repo (no origin remote)', { ...DEMO, repo: undefined }, false, false, 'Branch → main'],
  ['on a detached commit', { ...DEMO, branch: '0123456', detached: true }, false, false, 'Repo → Doofess/claude-setup  Branch → 0123456'],
] as const) {
  test(`${name} the branch keeps \`Branch →\``, () => {
    expect(textOf(layout(data, BAR_INK, icons, 200, repoSymbol).line)).toStartWith(`${place} │ `)
  })
}

// The 80-column live check's world (`narrow` above) at the layout: 37k of a 400k auto-compact window, no plan readings.
const NARROW: BarData = {
  repo: { kind: 'github', path: 'Doofess/claude-setup' },
  branch: 'worktree-agent-ae6698831d44487a6',
  model: { id: 'claude-opus-5-5', label: 'Opus 5.5' },
  effort: 'high',
  tokens: 37_000,
  window: 1_000_000,
  compact: 400_000,
  plans: {},
  now: NOW,
}

test('with no icons at all, narrower, the repo shortens first, then the branch\'s end, both arrows staying', () => {
  // The owner's decision 4. The model, the effort and the context take 47 cells with their separators; `Repo → ` 7,
  // the joining ` → ` 3, the repo 20 and the branch 32: 109 in all.
  const rest = ' │ ✻ Opus 5.5 ↯ high │ ≡ ████████ 10%  37k/367k'
  const at = (room: number) => textOf(layout(NARROW, BAR_INK, false, room, false).line)

  expect(at(109)).toBe(`Repo → Doofess/claude-setup → worktree-agent-ae6698831d44487a6${rest}`)
  // A cell short, the repo gives up its owner; 9 short, its name is cut.
  expect(at(108)).toBe(`Repo → claude-setup → worktree-agent-ae6698831d44487a6${rest}`)
  expect(at(100)).toBe(`Repo → claude-set… → worktree-agent-ae6698831d44487a6${rest}`)
  // Once the repo is down to one letter, the branch's end goes.
  expect(at(70)).toBe(`Repo → c… → worktree-a…${rest}`)
  expect(at(61)).toBe(`Repo → c… → w…${rest}`)

  for (let room = 109; room >= 61; room--) {
    const line = at(room)
    expect([room, [...line].length <= room, /^Repo → [^ ]+ → [^ ]+ │ ✻/.test(line)]).toEqual([room, true, true])
  }
})

test('below the repo\'s last width the repo goes and the branch, alone, takes back `Branch →`', () => {
  // A case the owner's decisions leave open (#437): with no repo piece the branch keeps `Branch →` (decision 3).
  expect(textOf(layout(NARROW, BAR_INK, false, 60, false).line)).toBe('Branch → wor… │ ✻ Opus 5.5 ↯ high │ ≡ ████████ 10%  37k/367k')
})

test('a dropped meter moves with its reset time, as one bar of its rank; neither is left under a bar or at the margin', () => {
  const { overflow } = recordWhere(line => !line.includes('41%'))

  expect((overflow.bars ?? []).map(b => textOf(b.spans).trim())).toEqual(['7D ████████ 41%  → 3d4h'])
  // statusbar.py's P_7D, the 7-day meter's place in the drop order: after the 5-hour meter's 1.
  expect(overflow.bars?.[0]?.rank).toBe(2)

  for (const entry of [...(overflow.under ?? []), ...(overflow.right ?? [])]) {
    expect([textOf(entry.spans).includes('3d4h'), textOf(entry.spans).includes('41%')]).toEqual([false, false])
  }
})

test('a moved meter lines up under the last meter left on the bar; a second one starts a separator after the first', () => {
  const one = recordWhere(line => !line.includes('41%'))
  const seven = one.overflow.bars?.[0]
  expect((seven?.col ?? 0) + blockAt(textOf(seven?.spans ?? []))).toBe(STATUS_X + blockAt(one.line, one.line.indexOf('5H')))

  const two = recordWhere(line => !line.includes('23%'))
  const [first, second] = two.overflow.bars ?? []
  expect([textOf(first?.spans ?? []).includes('5H'), textOf(second?.spans ?? []).includes('7D')]).toEqual([true, true])
  // Under the context meter, the last left; the 7D bar a ` │ ` after the 5H bar's end.
  expect((first?.col ?? 0) + blockAt(textOf(first?.spans ?? []))).toBe(STATUS_X + blockAt(two.line))
  expect(second?.col).toBe((first?.col ?? 0) + [...textOf(first?.spans ?? [])].length + 3)
})

test('a moved meter clears the reset time under the last bar: it starts a separator after it', () => {
  const { line, overflow } = recordWhere(line => line.includes('23%') && !line.includes('2h10m') && !line.includes('41%'))
  const [reset] = overflow.under ?? []

  expect(textOf(reset?.spans ?? [])).toBe('2h10m')
  expect(reset?.col).toBe(STATUS_X + blockAt(line, line.indexOf('5H')))
  expect(overflow.bars?.[0]?.col).toBe((reset?.col ?? 0) + 5 + 3)
})

test('the pieces at the right carry their rank: the session time drops before the cost', () => {
  const { overflow } = recordWhere(line => !line.includes('1.23') && !line.includes('1h33m'))
  const ranks = Object.fromEntries((overflow.right ?? []).map(r => [textOf(r.spans).trim(), r.rank]))

  expect(ranks['1h33m']).toBeGreaterThan(ranks['$ 1.23'] as number)
})

test('an effort level the bar does not know is drawn in the text colour, its bolt too', async ($, on) => {
  engine(on)
  on('turn.step', async function* () {
    return { turnId: 't', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  await start($)

  await steps($, 'odd')
  const { spans } = await drawn($, 200)
  expect([spanOf(spans, ICON.bolt)?.color, spanOf(spans, 'odd')?.color]).toEqual([INK.text, INK.text])
})

// The theme mismatch hint (#415) is a row of the status line's own, in the palette's text colour: an engine toast is
// drawn in the theme's grey, which the mismatched theme leaves unreadable (#415's live checks on 2.1.353: the toast's
// title and the bar line's text #a8a8a8 on #f6f5f3 at 2.18:1, #5f5f5f on #0c0c0c at 3.06:1).
for (const [theme, background, terminal] of [
  ['dark', '#f6f5f3', 'light'],
  ['light', '#0c0c0c', 'dark'],
] as const) {
  test(`a ${theme} theme on ${background}: the hint is the status line's first row for 15 s, in the text colour, the bar under it`, async ($, on) => {
    const toasts: unknown[] = []
    // d.ts 2.1.352 'ui.toast' at 10432, its result void at 10873.
    on('ui.toast', (_, e) => {
      toasts.push(e)
      return { value: undefined }
    })
    themeSetting(on, () => theme)
    const time = engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)

    const text = `better-tui: This terminal is ${terminal} but your theme is ${theme}: pick Auto in /theme`
    expect(await themeHint($)).toEqual({ text, color: palette(background).text })
    const ui = await $.ui.mount(STATUS(200))
    const rows = (await ui.findAll({ type: 'Text' })).filter(t => t.text === text || plain(t.text) === DEMO_ROW)
    expect(rows.map(t => t.text === text)).toEqual([true, false])
    await ui.unmount()
    expect(toasts).toEqual([])

    await time.advance(14_000)
    expect((await themeHint($))?.text).toBe(text)
    await time.advance(1_000)
    expect(await themeHint($)).toBeUndefined()
    const after = await $.ui.mount(STATUS(200))
    expect(plain(await bar(after))).toBe(DEMO_ROW)
    await after.unmount()
  })
}

test("after a hot reload, which drops the hint's timer, the hint ends by the bar's first gather past its time", async ($, on) => {
  // A reload keeps `$.state` and raises no session.start (the plugin-authoring skill, 2.1.352): the hint the session's
  // start stored stays, with nothing to end it. Its stored value, as `state.get` answers it (d.ts StateGetResult).
  const text = 'better-tui: This terminal is light but your theme is dark: pick Auto in /theme'
  on('*', (_, e, next) => {
    const stored = next.is('state.get', e) && e.plugin === 'better-tui' && e.key === 'themeHint'
    return stored ? ({ value: { value: { text, until: NOW + 15_000 }, version: 1 } } as never) : next(e as never)
  })
  const time = engine(on)
  await measure($)
  expect((await themeHint($))?.text).toBe(text)

  await time.advance(15_000)
  await measure($)
  expect(await themeHint($)).toBeUndefined()
})

test('a status line with one row to spare draws the bar alone, and no hint', async ($, on) => {
  themeSetting(on, () => 'dark')
  engine(on, { env: { TERMINAL_BACKGROUND: '#f6f5f3' } })
  await start($)

  // d.ts 2.1.352 StatusLine.maxRows (15834): five at most, fewer where more would push the hint line off the screen.
  expect(await themeHint($, 1)).toBeUndefined()
  expect(await themeHint($, 2)).toBeDefined()
})

test('a session start that is not a time draws no session time, and the rest of the bar stays', async ($, on) => {
  // d.ts SessionUsage.startedAt is a number (claude-code.d.ts 18488), so a boolean cannot come; a number can still be
  // NaN or infinite, or after now.
  let startedAt = Number.NaN
  engine(on, { usage: () => usage({ startedAt }) })
  await start($)

  for (const at of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY, NOW + 60_000]) {
    startedAt = at
    await measure($)
    const line = plain((await drawn($, 200)).line)
    expect([at, line.endsWith('$ 1.23'), /NaN|Infinity/.test(line)]).toEqual([at, true, false])
  }
})
