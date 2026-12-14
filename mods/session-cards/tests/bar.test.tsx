import { expect, test } from 'claude-code/testing'

import { palette, REFERENCE } from '../hooks/register'
import { CWD, engine, measure, NOW, plain, type Raise, STATUS, start, USER_SETTINGS, usage } from './engine'

/** The palette on the dark reference background, which this ticket draws on (#323 finds the real one). */
const INK = palette(REFERENCE)

type Drawn = { findAll: (q: { type: 'Text' }) => Promise<{ text: string; props: Record<string, unknown> }[]> }

/** The bar's text: the one Text that holds the line. */
const bar = async (ui: Drawn) => (await ui.findAll({ type: 'Text' }))[0]?.text

test('the bar draws statusbar.py\'s demo row in the status line', async ($, on) => {
  engine(on)
  await start($)

  const ui = await $.ui.mount(STATUS(200))
  expect(plain(await bar(ui))).toBe(DEMO_ROW)
  await ui.unmount()
})

const DEMO_ROW =
  '  Doofess/claude-setup    main │   Opus   high │   ████████ 42%  112k/267k │   5H ████████ 23%  → 2h10m │   7D ████████ 41%  → 3d4h │ $ 1.23 │   1h33m'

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
  branch: '\u{E0A0} ',
  robot: '\u{F06A9} ',
  bolt: '\u{F0E7} ',
  ctx: '\u{F1C0} ',
  clock: '\u{F0150} ',
  fiveHour: '\u{F017} ',
}

test('with SESSION_CARDS_NO_NERD_FONT set, short words replace the icons and the rest of the line is the same', async ($, on) => {
  engine(on, { env: { SESSION_CARDS_NO_NERD_FONT: '1' } })
  await start($)

  const { line } = await drawn($, 200)
  expect(line).toBe('Doofess/claude-setup  main │ Opus · high │ ctx ████████ 42%  112k/267k │ 5H ████████ 23%  → 2h10m │ 7D ████████ 41%  → 3d4h │ $ 1.23 │ session 1h33m')
  // No private-use (Nerd Font) code point: it reads the same in Consolas or Cascadia Mono.
  expect([...line].filter(c => (c.codePointAt(0) ?? 0) > 0x2fff)).toEqual([])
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
  // At 122 cells the 7-day reset drops before the 5-hour one, but once the 5-hour reset (one cell wider) has gone
  // too, the 7-day reset fits again and comes back.
  engine(on)
  await start($)

  const { line } = await drawn($, 122)
  expect([...line].length).toBe(122)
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

test('the pieces drop by importance, and the repo, branch, model and context always stay, the repo first', async ($, on) => {
  engine(on)
  await start($)
  const markers = { 'session time': '1h33m', cost: '$ 1.23', '7d reset': '→ 3d4h', '5h reset': '→ 2h10m', '7d meter': '41%', '5h meter': '23%' }
  const goneAt: Record<string, number> = {}

  for (let columns = 200; columns > 10; columns--) {
    const line = plain((await drawn($, columns)).line)

    for (const [name, marker] of Object.entries(markers)) {
      if (!line.includes(marker) && goneAt[name] === undefined) {
        goneAt[name] = columns
      }
    }

    for (const stays of ['main', 'Opus', '42%', '112k/267k']) {
      expect([columns, line.includes(stays)]).toEqual([columns, true])
    }

    expect([columns, /^ *(?:Doofess\/)?c/.test(line)]).toEqual([columns, true])
  }

  expect(Object.keys(goneAt)).toEqual(Object.keys(markers))
  expect(new Set(Object.values(goneAt)).size).toBeGreaterThan(1)
})

test('a 116-cell footer keeps the repo whole', async ($, on) => {
  engine(on)
  await start($)

  const { line } = await drawn($, 116)
  expect([...line].length).toBeLessThanOrEqual(116)
  expect(line).toContain('Doofess/claude-setup')
})

test('a 56-cell footer keeps the context and the model, and the repo gives up its owner, then most letters', async ($, on) => {
  // statusbar.py at COLUMNS=60, less its margin of 4.
  engine(on)
  await start($)

  const line = plain((await drawn($, 56)).line)
  expect([...line].length).toBeLessThanOrEqual(56)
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

  expect(plain((await drawn($, 200)).line)).toBe('  Doofess/claude-setup    main │   Opus │   ████████ 0%  0/267k')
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

test('a GitLab repo takes GitLab\'s icon and orange, and the words keep the bare name', async ($, on) => {
  const gitlab = () => ({ vcs: 'git', root: CWD, mainRoot: CWD, revision: 'abc', branch: 'main', defaultBranch: null, remote: 'https://gitlab.com/grp/proj.git' })
  engine(on, { vcs: gitlab })
  await start($)

  const { line, spans } = await drawn($, 200)
  expect(spanOf(spans, ICON.gitlab)?.color).toBe(INK.gitlab)
  expect(spanOf(spans, 'grp/proj')?.color).toBe(INK.gitlab)
  expect(line.startsWith(`${ICON.gitlab}grp/proj  `)).toBe(true)
})

test('outside a repo there is no repo or branch; a detached head shows its short sha', async ($, on) => {
  let copy: object | null = null
  engine(on, { vcs: () => copy })
  await start($)
  expect(plain((await drawn($, 200)).line).startsWith('  Opus')).toBe(true)

  copy = { vcs: 'git', root: CWD, mainRoot: CWD, revision: '0123456789abcdef', branch: null, defaultBranch: null, remote: null }
  await measure($)
  expect(plain((await drawn($, 200)).line).startsWith('  0123456 │   Opus')).toBe(true)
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
    ['claude-fable-5-1', 'fable'],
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

  // xhigh lit on its middle letter, max's rainbow going on from its red bolt, as the agent rows draw them.
  await steps($, 'xhigh')
  const xhigh = (await drawn($, 200)).spans
  expect(['x', 'h', 'i', 'g', 'h'].map((c, i) => xhigh.filter(s => s.text === c).map(s => [s.color, s.bold])[i === 4 ? 1 : 0])).toEqual([
    [INK.autoAccept, false],
    [INK.autoAccept, false],
    [INK.autoAccept, true],
    [INK.autoAccept, false],
    [INK.autoAccept, false],
  ])
  await steps($, 'max')
  const max = (await drawn($, 200)).spans
  expect([spanOf(max, ICON.bolt)?.color, spanOf(max, 'm')?.color, spanOf(max, 'a')?.color, spanOf(max, 'x')?.color]).toEqual([
    INK.error,
    INK.warning,
    INK.success,
    INK.warning,
  ])
})

/** A main-loop request at `effort` (d.ts TurnStepInput: no agentId on main; `effort` the level it asks for). */
const steps = async ($: Raise, effort?: string) => {
  for await (const _ of $.turn.step({ turnId: 't', index: 0, model: 'claude-opus-5-5', messageCount: 1, ...(effort === undefined ? {} : { effort }) } as never)) {
    // the chunks are the engine's
  }
}

test('the branch icon is the meters\' yellow and the name the text colour', async ($, on) => {
  engine(on)
  await start($)

  const { spans } = await drawn($, 200)
  expect(spanOf(spans, ICON.branch)?.color).toBe(INK.meterMid)
  expect(spanOf(spans, 'main')?.color).toBe(INK.text)
})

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

test('in words the context meter\'s word takes its colour', async ($, on) => {
  engine(on, { env: { SESSION_CARDS_NO_NERD_FONT: '1' } })
  await start($)

  expect(spanOf((await drawn($, 200)).spans, 'ctx ')?.color).toBe(INK.meterLow)
})

test('everything visible has a colour, the separators and reset times the text colour, nothing dim', async ($, on) => {
  let words = ''
  engine(on, { env: { SESSION_CARDS_NO_NERD_FONT: words } })
  await start($)

  for (const set of ['', '1']) {
    words = set
    const { spans } = await drawn($, 200)

    for (const span of spans.filter(s => s.text.trim() !== '')) {
      expect([span.text, span.color === undefined]).toEqual([span.text, false])
      expect([span.text, span.color === INK.dim]).toEqual([span.text, false])
    }
  }

  const { spans } = await drawn($, 200)
  expect(spanOf(spans, ' │ ')?.color).toBe(INK.text)
  expect(spanOf(spans, '→ 2h10m')?.color).toBe(INK.text)
})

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
