import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { capMap, fmtElapsed, palette, REFERENCE, turnLine } from '../hooks/register'
import { ANTHROPIC_ORANGE, contrast, hasAnthropicChroma, hueGap, hueOf } from './colours'
import { engine, ICONS, start } from './engine'

type Raise = Parameters<TestBody>[0]
type On = Parameters<TestBody>[1]

/** The cards' colours: the palette on the dark reference background, which a session that finds no other draws on. */
const INK = palette(REFERENCE)

const AT = new Date(2026, 9, 24, 12, 34).getTime()

const ROW = (requestId: string, props: object = {}, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'TurnDuration',
    requestId,
    props: { word: 'Brewed', durationMs: 1_016_000, isExpanded: false, ...props },
    ...extra,
  }) as const

const NOTE = (requestId: string, id: string) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'UserMessage',
    requestId,
    props: { text: 'done', origin: { kind: 'task-notification' }, isExpanded: false, task: { id, status: 'completed' } },
  }) as const

// Nothing sits beneath the plugin: these hooks stand for the engine (the shared fixture's `engine` reads files too).
// A call whose tool_use_id starts with `b` went to the background and answers with that id as the task id, unless `bash` says otherwise.
const turnEngine = (on: On, bash?: object) => {
  mock.env(on, ICONS)
  on('turn.complete', () => ({ text: '' }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('tool.call', { tool: 'Bash' }, (_, e) => {
    const call = e as { tool_use_id: string }
    const plain = { stdout: '', stderr: '', interrupted: false }

    return { ref: 'r', text: '', result: bash ?? (call.tool_use_id.startsWith('b') ? { ...plain, backgroundTaskId: call.tool_use_id } : plain) } as never
  })
  on('tool.call', { tool: 'TaskStop' }, (_, e) => ({ ref: 'r', text: '', result: { message: 'stopped', task_id: (e as { task_id?: string }).task_id ?? '', task_type: 'shell' } }) as never)
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
}

const finish = ($: Raise, durationMs: number, agentId?: string) =>
  $.turn.complete({ answer: 'done', durationMs, isAborted: false, turnId: 't1', reason: 'answer', agentId })

/** The prompt the engine submits when background task `id` ends. */
const notify = ($: Raise, id: string) =>
  $.prompt.submit({ text: `<task-notification>
<task-id>${id}</task-id>
<status>completed</status>
</task-notification>`, origin: { kind: 'task-notification' } } as never)

const background = ($: Raise, id: string) => $.tool.call({ tool: 'Bash', tool_use_id: id, command: 'sleep 120', run_in_background: true } as never)

const runs = async (ui: { findAll: (q: { type: 'Text' }) => Promise<{ text: string; props: Record<string, unknown> }[]> }) =>
  (await ui.findAll({ type: 'Text' })).filter(t => t.text.trim() !== '')

/** The row's runs as one string (`✻Brewed for 4s · done 12:34 PM`), or `engine`. */
const line = async (ui: Parameters<typeof runs>[0]) => (await ui.findAll({ type: 'Text' })).map(t => t.text).join('')

test('a finished turn is coloured', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await finish($, 1_016_000)

  const ui = await $.ui.mount(ROW('r1'))
  const parts = await runs(ui)
  expect(parts.map(t => t.text)).toEqual(['✻', 'Brewed for', '16m 56s', ' · done 12:34 PM'])
  // The star is a mark; the verb is dimmed in the palette's own grey, not the engine's dim (#321, the owner's Q76).
  expect(parts[0]?.props.color).toBe(INK.claudeMark)
  expect(parts[1]?.props.color).toBe(INK.dim)
  expect(parts[1]?.props.dimColor).toBeFalsy()
  expect(parts[2]?.props.bold).toBe(true)
  expect(parts[2]?.props.color).toBe(INK.text)
  expect(parts[3]?.props.color).toBe(INK.success)
  expect(await ui.find({ type: 'Text', text: /still running/ })).toBeUndefined()

  // The ✻ sits in a cell two wide, in a row a blank line below the reply, as the engine lays it out.
  expect((await ui.find({ type: 'Box' }))?.props.flexDirection).toBe('row')
  expect((await ui.find({ type: 'Box' }))?.props.marginTop).toBe(1)
  await ui.unmount()
})

test('a turn that ended with a shell running is coloured and says so until the shell ends', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await background($, 'b1')
  await finish($, 5_000)

  const ui = await $.ui.mount(ROW('r1', { durationMs: 5_000 }))
  expect(await line(ui)).toBe('✻Brewed for 5s · done 12:34 PM · 1 shell still running')
  expect((await ui.find({ type: 'Text', text: /still running/ }))?.props.color).toBe(INK.dim)

  // A second shell, then each one's notification: the drawn line follows without a remount.
  await background($, 'b2')
  expect(await line(ui)).toBe('✻Brewed for 5s · done 12:34 PM · 2 shells still running')
  await notify($, 'b1')
  expect(await line(ui)).toBe('✻Brewed for 5s · done 12:34 PM · 1 shell still running')
  await notify($, 'b2')
  expect(await line(ui)).toBe('✻Brewed for 5s · done 12:34 PM')
  await ui.unmount()
})

test("a notification that names no running shell changes nothing", async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await background($, 'b1')
  await finish($, 5_000)
  await notify($, 'a7')

  const ui = await $.ui.mount(ROW('r1', { durationMs: 5_000 }))
  expect(await line(ui)).toBe('✻Brewed for 5s · done 12:34 PM · 1 shell still running')
  await ui.unmount()
})

test("a turn that ended while a background agent ran is the engine's line", async ($, on) => {
  // The engine draws `Waiting for 1 background agent to finish` there, and leaves waitingFor out when its counts differ.
  mock.clock(on, { now: AT })
  turnEngine(on)
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'a1' }))
  await $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'worker', tool_use_id: 'tu-a', background: true } as never)
  await finish($, 5_000)

  const waiting = await $.ui.mount(ROW('r1', { durationMs: 5_000 }))
  expect(await line(waiting)).toBe('engine')
  await waiting.unmount()

  // Once it has finished, the line is the mod's again.
  await finish($, 6_000, 'a1')
  const done = await $.ui.mount(ROW('r1', { durationMs: 5_000 }))
  expect(await line(done)).toBe('✻Brewed for 5s · done 12:34 PM')
  await done.unmount()
})

test('no record falls back', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)

  const ui = await $.ui.mount(ROW('r1'))
  expect((await runs(ui)).map(t => t.text)).toEqual(['engine'])
  await ui.unmount()
})

test('expanded and waiting fall back', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await finish($, 1_016_000)

  const expanded = await $.ui.mount(ROW('r1', { isExpanded: true }))
  expect((await runs(expanded)).map(t => t.text)).toEqual(['engine'])
  await expanded.unmount()

  // Since 2.1.332 the engine passes waitingFor as an object ({ agents, workflows }) and refuses a string.
  const waiting = await $.ui.mount(ROW('r2', { waitingFor: { agents: ['worker'], workflows: 0 } }))
  expect((await runs(waiting)).map(t => t.text)).toEqual(['engine'])
  await waiting.unmount()

  const desktop = await $.ui.mount({ ...ROW('r3'), surface: 'desktop' })
  expect((await runs(desktop)).map(t => t.text)).toEqual(['engine'])
  await desktop.unmount()
})

test("a subagent's end stores nothing", async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await finish($, 1_016_000, 'a1')

  const ui = await $.ui.mount(ROW('r1'))
  expect(await line(ui)).toBe('engine')
  await ui.unmount()

  // The main loop's own end of the same length is the one the row draws.
  await finish($, 1_016_000)
  const again = await $.ui.mount(ROW('r2'))
  expect(await line(again)).toBe('✻Brewed for 16m 56s · done 12:34 PM')
  await again.unmount()
})

test('equal durations pair in order', async ($, on) => {
  const time = mock.clock(on, { now: AT })
  turnEngine(on)
  await finish($, 3000)
  await time.advance(60 * 60 * 1000)
  await finish($, 3000)

  const first = await $.ui.mount(ROW('r1', { durationMs: 3000 }))
  const second = await $.ui.mount(ROW('r2', { durationMs: 3000 }))
  const done = async (ui: typeof first) => (await ui.find({ type: 'Text', text: /done/ }))?.text
  expect(await done(first)).toBe(' · done 12:34 PM')
  expect(await done(second)).toBe(' · done 1:34 PM')

  // Drawing the first row again keeps its record and takes no other.
  await first.unmount()
  const again = await $.ui.mount(ROW('r1', { durationMs: 3000 }))
  expect(await done(again)).toBe(' · done 12:34 PM')

  // A third row has no record left.
  const third = await $.ui.mount(ROW('r3', { durationMs: 3000 }))
  expect((await runs(third)).map(t => t.text)).toEqual(['engine'])
  await again.unmount()
  await second.unmount()
  await third.unmount()
})

test('a shell that ends inside its turn is not counted, then or later', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await background($, 'b1')

  // The shell's notification is drawn while the turn still runs.
  const note = await $.ui.mount(NOTE('n1', 'b1'))
  await note.unmount()
  await finish($, 4000)
  await finish($, 5000)

  for (const [id, durationMs] of [['r1', 4000], ['r2', 5000]] as const) {
    const ui = await $.ui.mount(ROW(id, { durationMs }))
    expect(await ui.find({ type: 'Text', text: /still running/ })).toBeUndefined()
    expect((await ui.find({ type: 'Text', text: /done/ }))?.text).toBe(' · done 12:34 PM')
    await ui.unmount()
  }
})

test('stopping a shell ends it', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await background($, 'b1')
  await $.tool.call({ tool: 'TaskStop', tool_use_id: 'tu-s', task_id: 'b1' } as never)
  await finish($, 4000)

  const ui = await $.ui.mount(ROW('r1', { durationMs: 4000 }))
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM')
  await ui.unmount()
})

test("a shell whose notification never came ends when the turn's end no longer lists it", async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  on('classic.Stop', () => ({}))
  await background($, 'b1')
  await background($, 'b2')
  await finish($, 4000)

  const ui = await $.ui.mount(ROW('r1', { durationMs: 4000 }))
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM · 2 shells still running')

  // `background_tasks` is optional: a Stop without it says nothing of the shells, so none ends.
  await $.classic.Stop({ stop_hook_active: false } as never)
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM · 2 shells still running')

  // The engine's Stop lists the background work still in flight: b1 is gone from it, b2 runs on.
  const shell = (id: string) => ({ id, type: 'shell', status: 'running', description: 'sleep 120' })
  await $.classic.Stop({ stop_hook_active: false, background_tasks: [shell('b2')] } as never)
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM · 1 shell still running')

  // A Stop from an engine that does not list its tasks changes nothing.
  await $.classic.Stop({ stop_hook_active: false } as never)
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM · 1 shell still running')

  await $.classic.Stop({ stop_hook_active: false, background_tasks: [] } as never)
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM')
  await ui.unmount()
})

test("a refused agent list at the turn's end still ends the shells the turn's end no longer lists", async ($, on) => {
  const time = mock.clock(on, { now: AT })
  turnEngine(on)
  on('classic.Stop', () => ({}))
  // A background agent that runs, spawned after the turn ended (so its line is the mod's): d.ts 2.1.346
  // AgentSpawnResult's `model` and `agentId`.
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'a1' }))
  // `$.agent.list()` is a hookable op (d.ts 2.1.346, `'agent.list': NoArgs`): a hook above may refuse it, or it throws.
  on('agent.list', () => {
    throw new Error('refused')
  })
  await background($, 'b1')
  await finish($, 4000)
  await time.advance(1000)
  await $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'worker', tool_use_id: 'tu-a', background: true } as never)

  const ui = await $.ui.mount(ROW('r1', { durationMs: 4000 }))
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM · 1 shell still running')

  await $.classic.Stop({ stop_hook_active: false, background_tasks: [] } as never)
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM')
  await ui.unmount()
})

test('a call that did not go to the background is not a running shell', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on)
  await $.tool.call({ tool: 'Bash', tool_use_id: 'tu-f', command: 'ls' } as never)
  await finish($, 4000)

  const ui = await $.ui.mount(ROW('r1', { durationMs: 4000 }))
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM')
  await ui.unmount()
})

test('a call that went to the background by ctrl+b is a running shell', async ($, on) => {
  mock.clock(on, { now: AT })
  turnEngine(on, { stdout: '', stderr: '', interrupted: false, backgroundTaskId: 'b9', backgroundedByUser: true })
  await $.tool.call({ tool: 'Bash', tool_use_id: 'tu-c', command: 'sleep 120' } as never)
  await finish($, 4000)

  const ui = await $.ui.mount(ROW('r1', { durationMs: 4000 }))
  expect(await line(ui)).toBe('✻Brewed for 4s · done 12:34 PM · 1 shell still running')
  await ui.unmount()
})

test('only the last 200 records are kept, and a row keeps its record when the oldest drop', async ($, on) => {
  const time = mock.clock(on, { now: AT })
  turnEngine(on)

  for (let i = 0; i < 205; i++) {
    await finish($, 1000 + i)
    await time.advance(60_000)
  }

  const dropped = await $.ui.mount(ROW('r0', { durationMs: 1004 }))
  expect(await line(dropped)).toBe('engine')
  await dropped.unmount()

  const oldest = await $.ui.mount(ROW('r1', { durationMs: 1005 }))
  expect(await line(oldest)).toBe('✻Brewed for 1s · done 12:39 PM')
  await oldest.unmount()
  const next = await $.ui.mount(ROW('r2', { durationMs: 1006 }))
  expect(await line(next)).toBe('✻Brewed for 1s · done 12:40 PM')
  await next.unmount()

  // One more turn drops the oldest record from the front: r2 still reads its own, r1's is gone.
  await finish($, 9000)
  const again = await $.ui.mount(ROW('r2', { durationMs: 1006 }))
  expect(await line(again)).toBe('✻Brewed for 1s · done 12:40 PM')
  await again.unmount()
  const gone = await $.ui.mount(ROW('r1', { durationMs: 1005 }))
  expect(await line(gone)).toBe('engine')
  await gone.unmount()
})

test("a row whose record dropped out stays the engine's, and never takes a newer record of the same length", async ($, on) => {
  const time = mock.clock(on, { now: AT })
  turnEngine(on)

  await finish($, 5000)
  const old = await $.ui.mount(ROW('old', { durationMs: 5000 }))
  expect(await line(old)).toBe('✻Brewed for 5s · done 12:34 PM')
  await old.unmount()

  // 200 more turns push the old record out; then a turn of the same length ends at 3:55 PM.
  for (let i = 0; i < 200; i++) {
    await time.advance(60_000)
    await finish($, 1000 + i)
  }
  await time.advance(60_000)
  await finish($, 5000)

  const redrawn = await $.ui.mount(ROW('old', { durationMs: 5000 }))
  expect(await line(redrawn)).toBe('engine')
  await redrawn.unmount()

  const newest = await $.ui.mount(ROW('new', { durationMs: 5000 }))
  expect(await line(newest)).toBe('✻Brewed for 5s · done 3:55 PM')
  await newest.unmount()
})

test('capMap drops the oldest entries past the cap, but never one it is told is live', () => {
  // A turn-end row's claim on a kept record is live; a marker of a row whose record dropped out is not.
  const claims = new Map<string, number>([
    ['live-old', 7],
    ['m1', -1],
    ['m2', -1],
    ['live', 8],
    ['m3', -1],
  ])
  expect(capMap(claims, 3, row => claims.get(row) !== -1)).toEqual(['m1', 'm2'])
  expect([...claims.keys()]).toEqual(['live-old', 'live', 'm3'])

  // With nothing live it drops by age alone, a Set's entries too.
  const marks = new Set(['a', 'b', 'c'])
  expect(capMap(marks, 1)).toEqual(['a', 'b'])
  expect([...marks]).toEqual(['c'])
})

/**
 * The welcome logo as the engine asks for it: d.ts 2.1.352 `Welcome` (15707 to 15735), its props the text the logo
 * shows, `requestId` "site:welcome" in the session's own header. The figures are in the shape a probe logged them on
 * 2.1.346, `model` with its effort and `plan` the plan's name (agent-wiki
 * shared/notes/claude-code/2026-12-14-mod-statusline-redraw-text-chain-2.1.346.md: `"model":"Haiku 5.5 with low
 * effort","plan":"Claude Ultra"`), for this session's model and version.
 */
const WELCOME = (props: object = {}, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'Welcome',
    requestId: 'site:welcome',
    props: { version: '2.1.353', model: 'Opus 5.5 with high effort', plan: 'Claude Ultra', cwd: 'C:\\dev\\p1', agent: null, isLive: true, ...props },
    ...extra,
  }) as const

/**
 * The mascot's three rows as 2.1.353 holds them, one string joined by newlines (UTF-16 in the binary, at byte offset
 * 109241768 of versions/2.1.353): 9 cells wide, its eyes the cut quadrants.
 */
const MASCOT = [' \u2590\u259B\u2588\u2588\u2588\u259B\u2588', '\u259D\u259C\u2588\u2588\u2588\u2588\u2588\u2588\u2580', ' \u259D\u259D   \u259D\u259D ']

/** Each Text's own runs: a line's text, and the colour, weight and fill it is drawn in. */
const welcomeRuns = async (ui: { findAll: (q: { type: 'Text' }) => Promise<{ text: string; props: Record<string, unknown> }[]> }) =>
  (await ui.findAll({ type: 'Text' })).map(t => ({ text: t.text, color: t.props.color, bold: t.props.bold === true, fill: t.props.backgroundColor }))

test('the welcome logo is drawn in Claude orange on the dark reference, every line it shows kept', async ($, on) => {
  turnEngine(on)

  const ui = await $.ui.mount(WELCOME())
  const drawn = await welcomeRuns(ui)

  // The mascot in the dark theme's clawd_body (#d77757, measured on 2.1.352: colour.ts REFERENCE_COLOURS), no fill.
  for (const row of MASCOT) {
    expect(drawn.find(r => r.text === row)).toEqual({ text: row, color: '#d77757', bold: false, fill: undefined })
  }

  // The words: the version, model and folder dim, as the engine draws them in the theme's `inactive` (2.1.348: agent-wiki
  // shared/notes/claude-code/2026-12-16-light-bg-grey-text-2.1.348.md, section 3); the name bold in the text colour, as
  // #417's live check of 2026-12-19 passed it (agent-wiki claude-setup/2026-12-18-better-tui-bundled-font.md).
  expect(drawn.find(r => r.text === 'Claude Code')).toEqual({ text: 'Claude Code', color: INK.text, bold: true, fill: undefined })
  expect(drawn.find(r => r.text === ' v2.1.353')?.color).toBe(INK.dim)
  expect(drawn.find(r => r.text === 'Opus 5.5 with high effort · Claude Ultra')?.color).toBe(INK.dim)
  expect(drawn.find(r => r.text === 'C:\\dev\\p1')?.color).toBe(INK.dim)
  expect(drawn.map(r => r.fill).filter(f => f !== undefined)).toEqual([])
  await ui.unmount()
})

test("on a light terminal the mascot takes Anthropic's orange, darkened only as far as 4.5:1 needs", async ($, on) => {
  // The shared world beneath the plugin, its terminal One Half Light's #f6f5f3 as TERMINAL_BACKGROUND gives it.
  engine(on, { env: { TERMINAL_BACKGROUND: '#F6F5F3' } })
  await start($)

  const ui = await $.ui.mount(WELCOME())
  const body = (await welcomeRuns(ui)).find(r => r.text === MASCOT[0])?.color as string

  // As the light generated theme draws clawd_body on #f6f5f3 (measured live on 2.1.353: agent-wiki
  // shared/notes/claude-code/2026-12-19-colours-without-custom-theme.md, section D.2), where built-in light draws #d77757.
  expect(body).toBe('#b35536')
  expect(contrast(body, '#f6f5f3')).toBeGreaterThanOrEqual(4.5)
  expect(contrast(body, '#f6f5f3')).toBeLessThan(4.6)
  expect(hueGap(hueOf(body), hueOf(ANTHROPIC_ORANGE))).toBeLessThan(1)
  expect(hasAnthropicChroma(body)).toBe(true)
  await ui.unmount()
})

test("in a session run as an agent, the logo's folder line starts with the agent's name", async ($, on) => {
  // d.ts 2.1.352 `Welcome.agent` (15726): "The name of the agent the session runs as, or null when it has none". The
  // engine's logo writes it before the folder, `@<agent> · <path>` (2.1.353, live check of 2026-12-19, the owner's Q43
  // on #417); the name in the prompt's border stays the engine's, no Welcome prop.
  turnEngine(on)

  const ui = await $.ui.mount(WELCOME({ agent: 'claude-setup' }))
  const drawn = await welcomeRuns(ui)
  expect(drawn.find(r => r.text === '@claude-setup · C:\\dev\\p1')?.color).toBe(INK.dim)
  expect(drawn.find(r => r.text === MASCOT[0])?.color).toBe('#d77757')
  await ui.unmount()
})

test("a logo drawn off the terminal is the engine's", async ($, on) => {
  turnEngine(on)

  const desktop = await $.ui.mount(WELCOME({}, { surface: 'desktop' }))
  expect(await line(desktop)).toBe('engine')
  await desktop.unmount()
})

test('at start-up, before the model is known, the logo shows the plan alone', async ($, on) => {
  // d.ts `Welcome.model`: "Empty at start-up until the session's model is known".
  turnEngine(on)

  const ui = await $.ui.mount(WELCOME({ model: '' }))
  expect((await welcomeRuns(ui)).map(r => r.text)).toContain('Claude Ultra')
  expect(await line(ui)).not.toContain('·')
  await ui.unmount()
})

test("the spinner is the engine's: its props lack the elapsed time, tokens and effort it shows", async ($, on) => {
  // d.ts 2.1.352 `Spinner` (15575 to 15610): it "reads `word` (or `message`), `suffix`, then what the surface keeps and
  // no prop carries: elapsed time, tokens, effort", and a tree "in place of all of it" would lose those (#417).
  turnEngine(on)

  for (const mode of ['requesting', 'responding', 'thinking', 'tool-input', 'tool-use'] as const) {
    const ui = await $.ui.mount({ plugin: 'better-tui', surface: 'terminal', component: 'Spinner', requestId: 's1', props: { word: 'Sauteing', message: null, suffix: '…', mode } })
    expect(await line(ui)).toBe('engine')
    await ui.unmount()
  }
})

test('turnLine holds the words', () => {
  expect(turnLine({ seq: 0, durationMs: 1_016_000, endedAt: AT })).toEqual({ duration: fmtElapsed(1_016_000), done: '12:34 PM' })
})
