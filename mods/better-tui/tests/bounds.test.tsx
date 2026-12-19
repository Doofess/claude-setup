import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { clock } from '../hooks/register'
import { ICONS } from './engine'

type On = Parameters<TestBody>[1]

/** The engine's cap on one `$.state` value, in characters (2.1.337: `$.state.set: the value is N characters, over the 4194304 limit`). */
const STATE_LIMIT = 4 * 1024 * 1024

/** The size of the last value the plugin wrote to each of its `$.state` keys, seen beneath it as JSON text. */
const stateSizes = (on: On) => {
  const last: Record<string, number> = {}
  const most: Record<string, number> = {}

  on('*', (_, e, next) => {
    if (next.is('state.set', e)) {
      const size = JSON.stringify(e.value ?? null).length
      last[e.key] = size
      most[e.key] = Math.max(most[e.key] ?? 0, size)
    }

    return next(e as never)
  })

  return { last, most, total: () => Object.values(last).reduce((a, b) => a + b, 0) }
}

const MESSAGE = (requestId: string, text: string) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'UserMessage',
    requestId,
    props: { text, origin: { kind: 'composer' }, isExpanded: false },
  }) as const

const engine = (on: On) => {
  mock.env(on, ICONS)
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('command.list', () => ({ value: [] }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
}

const HEADER = '\u{F007}  You prompted'
const header = async (ui: { find: (q: { type: 'Text'; text: RegExp }) => Promise<{ text: string } | undefined> }) =>
  (await ui.find({ type: 'Text', text: /You prompted/ }))?.text

test('thousands of prompts, 20 KB ones among them, keep the prompt store small, and the newest cards keep their time', { timeoutMs: 60_000 }, async ($, on) => {
  const sizes = stateSizes(on)
  const time = mock.clock(on, { now: new Date(2026, 11, 6, 9, 0).getTime() })
  engine(on)
  const big = 'x'.repeat(20_000)
  const text = (i: number) => (i % 4 === 0 ? `p${i} ${big}` : `p${i}`)

  // Each prompt's row is appended by the door `prompt` under a uuid, which its row draws under (d.ts 2.1.346
  // `SessionAppendInput`; engine-scout, agent-wiki `shared/notes/claude-code/2026-12-14-prompt-typed-over-running-
  // turn.md`, item 3). A uuid's full length, so the store holds what it would.
  const uuid = (i: number) => `00000000-0000-4000-8000-${String(i).padStart(12, '0')}`

  for (let i = 0; i < 2000; i++) {
    await $.prompt.submit({ text: text(i), wait: false, origin: { kind: 'composer' } })
    await $.session.append({
      message: { type: 'user', role: 'user', content: [{ type: 'text', text: text(i) }] },
      door: 'prompt',
      origin: { kind: 'composer' },
      uuid: uuid(i),
    })
    await time.advance(60_000)
  }

  // The 200 kept prompts' times, keyed by a hash and a length, are a few KiB whatever the prompts' size.
  expect(sizes.most.promptTimes ?? 0).toBeLessThan(32 * 1024)
  expect(sizes.total()).toBeLessThan(STATE_LIMIT)

  // The last 20 KB prompt, p1996, was submitted four prompts (4 minutes) before the clock's time now.
  const last = await $.ui.mount(MESSAGE(uuid(1996), text(1996)))
  expect(await header(last)).toBe(`${HEADER} · ${clock(time.now() - 4 * 60_000)}`)
  await last.unmount()

  // The oldest prompts have dropped out of the store: their cards have no time.
  const first = await $.ui.mount(MESSAGE(uuid(0), text(0)))
  expect(await header(first)).toBe(HEADER)
  await first.unmount()
})

/**
 * How many `$.clock.every` periods ran beneath the plugin, by their length in ms. A period `refuse` names is refused, as
 * another mod's `clock.every` hook may, and not counted.
 */
const timerPeriods = (on: On, refuse: (ms: number) => boolean = () => false) => {
  const by: Record<number, number> = {}

  on('*', (_, e, next) => {
    if (next.is('clock.every', e)) {
      if (refuse(e.ms)) {
        return { deny: 'not now' } as never
      }

      by[e.ms] = (by[e.ms] ?? 0) + 1
    }

    return next(e as never)
  })

  const clear = () => {
    for (const ms of Object.keys(by)) {
      delete by[Number(ms)]
    }
  }

  return { by, clear }
}

const agentEngine = (on: On, model: string) => {
  mock.env(on, ICONS)
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('agent.spawn', () => ({ model, agentId: 'a1' }))
  on('turn.complete', () => ({ text: '' }))
}

const spawnAgent = ($: Parameters<TestBody>[0]) =>
  $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'worker', tool_use_id: 'tu1', background: false } as never)

test('idle, no second timer runs; it runs while an agent does, a Fable one too, and stops once none does', async ($, on) => {
  const periods = timerPeriods(on)
  const time = mock.clock(on)
  agentEngine(on, 'claude-fable-5-1')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  await time.advance(60_000)
  expect(periods.by[1000] ?? 0).toBe(0)

  // A running Fable agent: its row ticks each second, and that is the only timer; its red is constant (#407), where
  // 1.1.5's neon pulsed it every 500 ms.
  // The periods under the status bar's minute.
  const quick = () => Object.entries(periods.by).filter(([ms]) => Number(ms) < 60_000)
  await spawnAgent($)
  periods.clear()
  await time.advance(3000)
  expect(quick()).toEqual([['1000', 3]])

  // Once it is done, the timer lapses at its next period and none runs after.
  await $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 'u1', reason: 'answer', agentId: 'a1' })
  await time.advance(1000)
  periods.clear()
  await time.advance(60_000)
  expect(quick()).toEqual([])
})

const AGENT_ROW = (toolUseId: string, isRunning: boolean) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'ToolUse',
    requestId: toolUseId,
    props: {
      tool_use_id: toolUseId,
      tool: 'Agent',
      input: { description: 'the call', subagent_type: 'worker' },
      isRunning,
      isErrored: false,
      isInterrupted: false,
    },
  }) as const

const rowText = async (ui: { findAll: (q: { type: 'Text' }) => Promise<{ text: string }[]> }) =>
  (await ui.findAll({ type: 'Text' })).map(t => t.text).join('')

test('past a thousand finished agents only the newest thousand keep their records; a running one keeps its own', { timeoutMs: 60_000 }, async ($, on) => {
  const time = mock.clock(on)
  mock.env(on, ICONS)
  on('agent.spawn', (_, e) => ({ model: 'claude-sonnet-5-5', agentId: `a-${e.tool_use_id}` }))
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
  const spawn = (id: string) =>
    $.agent.spawn({ prompt: 'p', description: `task ${id}`, subagentType: 'worker', tool_use_id: id, background: true } as never)
  const finish = (id: string) =>
    $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 'u1', reason: 'answer', agentId: `a-${id}` })

  await spawn('long')

  for (let i = 0; i < 1100; i++) {
    await spawn(`t${i}`)
    await time.advance(1000)
    await finish(`t${i}`)
  }

  // The oldest finished agent's record is gone: its row is the kind the mod never saw, the call's description alone.
  const oldest = await $.ui.mount(AGENT_ROW('t0', false))
  expect(await rowText(oldest)).toBe('\u{F0C0} Ran Subagent → worker  the call')
  await oldest.unmount()

  // A redraw (a resize redraws the whole transcript) of a row 950 agents back still has its model and time.
  const back = await $.ui.mount(AGENT_ROW('t150', false))
  expect(await rowText(back)).toMatch(/Ran Subagent → worker · .*Sonnet {2}done {3}1s · 0$/)
  await back.unmount()

  const newest = await $.ui.mount(AGENT_ROW('t1099', false))
  expect(await rowText(newest)).toMatch(/Ran Subagent → worker · .*Sonnet {2}done {3}1s · 0$/)
  await newest.unmount()

  // The agent still running from the start keeps its record and its time.
  const running = await $.ui.mount(AGENT_ROW('long', false))
  expect(await rowText(running)).toMatch(/Running Subagent → worker · .*Sonnet {2}task long {3}18m 20s · 0$/)
  await running.unmount()
})

test('an agent resumed late is pruned as one of the newest, not by its first spawn', { timeoutMs: 60_000 }, async ($, on) => {
  const time = mock.clock(on)
  mock.env(on, ICONS)
  on('agent.spawn', (_, e) => ({ model: 'claude-sonnet-5-5', agentId: `a-${e.tool_use_id}` }))
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
  const spawn = (id: string) =>
    $.agent.spawn({ prompt: 'p', description: `task ${id}`, subagentType: 'worker', tool_use_id: id, background: true } as never)
  const finish = (id: string) =>
    $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 'u1', reason: 'answer', agentId: `a-${id}` })
  const run = async (id: string) => {
    await spawn(id)
    await time.advance(1000)
    await finish(id)
  }

  await run('early')

  for (let i = 0; i < 600; i++) {
    await run(`t${i}`)
  }

  // SendMessage resumes it (agent.spawn again with `resume`, 2.1.337, as in agents.test.tsx), and it ends again.
  await $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'worker', tool_use_id: 'send1', background: true, resume: { agentId: 'a-early' } } as never)
  await time.advance(1000)
  await finish('early')

  for (let i = 600; i < 1100; i++) {
    await run(`t${i}`)
  }

  // The last spawn prunes with 1100 finished: the 100 oldest by their last run drop, t0 to t99, and the agent resumed
  // after t599 stays.
  const early = await $.ui.mount(AGENT_ROW('early', false))
  expect(await rowText(early)).toMatch(/Ran Subagent → worker · .*Sonnet {2}done {3}1s · 0$/)
  await early.unmount()

  const gone = await $.ui.mount(AGENT_ROW('t99', false))
  expect(await rowText(gone)).toBe('\u{F0C0} Ran Subagent → worker  the call')
  await gone.unmount()
})

/** The Agent call the model made for `spawnAgent`'s agent, as the engine raises it at `tool.call`. */
const callAgent = ($: Parameters<TestBody>[0]) =>
  $.tool.call({ tool: 'Agent', tool_use_id: 'tu1', description: 'd', prompt: 'p' } as never)

/** Whether the second timer still runs: the 1 s periods over the next ten seconds. */
const secondsAfter = async (periods: ReturnType<typeof timerPeriods>, time: { advance: (ms: number) => Promise<void> }) => {
  await time.advance(1000)
  periods.clear()
  await time.advance(10_000)

  return periods.by[1000] ?? 0
}

// An Agent call ends in one of the ToolCallResult shapes (d.ts 2.1.346, `export type ToolCallResult`): a `{ deny }`, a
// result, or, "when the tool reported an error (it threw, was interrupted, or answered an error)", `{ isError: true }`
// with the stored error, if any, as `result`. Or `next(e)` rejects: a hook beneath threw.
const endings: [string, () => object][] = [
  ['an error', () => ({ ref: 1, isError: true, result: undefined, text: 'the agent failed' })],
  ['a deny', () => ({ deny: 'refused' })],
  [
    'a throw',
    () => {
      throw new Error('the call broke')
    },
  ],
]

for (const [ending, answer] of endings) {
  test(`a foreground agent whose Agent call ends in ${ending} is over: no timer runs on`, async ($, on) => {
    const periods = timerPeriods(on)
    const time = mock.clock(on)
    agentEngine(on, 'claude-fable-5-1')
    on('tool.call', { tool: 'Agent' }, () => answer() as never)
    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

    await spawnAgent($)
    await callAgent($).catch(() => undefined)

    expect(await secondsAfter(periods, time)).toBe(0)
  })
}

// The agent rows' one timer, the second's (the neon's 500 ms one went with #407).
for (const ms of [1000]) {
  test(`a ${ms} ms timer that another hook ended by refusing a period starts again at the next spawn or step`, async ($, on) => {
    // d.ts 2.1.346, `$.clock.every`: "One `clock.every` dispatch per period ... a refused period ends the interval."
    let refusing = false
    const periods = timerPeriods(on, period => refusing && period === ms)
    const time = mock.clock(on)
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('agent.spawn', (_, e) => ({ model: 'claude-fable-5-1', agentId: `a-${e.tool_use_id}` }))
    on('turn.step', async function* () {
      return { turnId: 'u1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
    })
    on('session.cwd', () => ({ value: 'C:/dev' }))
    await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

    await spawnAgent($)
    refusing = true
    await time.advance(5000)
    refusing = false

    // The interval has ended: nothing ticks while the agent runs on.
    periods.clear()
    await time.advance(5000)
    expect(periods.by[ms] ?? 0).toBe(0)

    // The agent's next step starts it again.
    for await (const _ of $.turn.step({ turnId: 'u1', index: 0, model: 'claude-fable-5-1', messageCount: 1, agentId: 'a-tu1' })) {
      // the chunks are the engine's
    }
    periods.clear()
    await time.advance(3000)
    expect(periods.by[ms]).toBe(3000 / ms)

    // Ended again: a second agent's spawn starts it again too.
    refusing = true
    await time.advance(5000)
    refusing = false
    await $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'worker', tool_use_id: 'tu2', background: false } as never)
    periods.clear()
    await time.advance(3000)
    expect(periods.by[ms]).toBe(3000 / ms)
  })
}

// A hot reload runs `register` again with no session.start, so the mod asks the session where it draws: "Empty in a
// plain -p run" (d.ts 2.1.346, `$.session.surfaces`), `terminal` first under the REPL.
for (const [where, surfaces, runsTimers] of [
  ['a -p run', [], false],
  ['the REPL', ['terminal'], true],
] as const) {
  test(`after a hot reload (no session.start), ${where} ${runsTimers ? 'runs' : 'starts no'} timers`, async ($, on) => {
    const periods = timerPeriods(on)
    const time = mock.clock(on)
    agentEngine(on, 'claude-fable-5-1')
    on('session.surfaces', () => ({ value: surfaces }) as never)

    await spawnAgent($)
    periods.clear()
    await time.advance(3000)
    expect(periods.by).toEqual(runsTimers ? { 1000: 3 } : {})
  })
}

test('a session that is not interactive starts no timer', async ($, on) => {
  const periods = timerPeriods(on)
  const time = mock.clock(on)
  agentEngine(on, 'claude-fable-5-1')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: false })
  await spawnAgent($)

  await time.advance(60_000)
  expect(periods.by).toEqual({})
})
