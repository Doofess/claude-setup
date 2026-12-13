import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { clock } from '../hooks/register'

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
    plugin: 'session-cards',
    surface: 'terminal',
    component: 'UserMessage',
    requestId,
    props: { text, origin: { kind: 'composer' }, isExpanded: false },
  }) as const

const engine = (on: On) => {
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

  for (let i = 0; i < 2000; i++) {
    await $.prompt.submit({ text: text(i), wait: false, origin: { kind: 'composer' } })
    await time.advance(60_000)
  }

  // The 200 kept prompts' times, keyed by a hash and a length, are a few KiB whatever the prompts' size.
  expect(sizes.most.promptTimes ?? 0).toBeLessThan(32 * 1024)
  expect(sizes.total()).toBeLessThan(STATE_LIMIT)

  // The last 20 KB prompt, p1996, was submitted four prompts (4 minutes) before the clock's time now.
  const last = await $.ui.mount(MESSAGE('m-last', text(1996)))
  expect(await header(last)).toBe(`${HEADER} · ${clock(time.now() - 4 * 60_000)}`)
  await last.unmount()

  // The oldest prompts have dropped out of the store: their cards have no time.
  const first = await $.ui.mount(MESSAGE('m-first', text(0)))
  expect(await header(first)).toBe(HEADER)
  await first.unmount()
})

/** How many `$.clock.every` periods ran beneath the plugin, by their length in ms. */
const timerPeriods = (on: On) => {
  const by: Record<number, number> = {}

  on('*', (_, e, next) => {
    if (next.is('clock.every', e)) {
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
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('agent.spawn', () => ({ model, agentId: 'a1' }))
  on('turn.complete', () => ({ text: '' }))
}

const spawnAgent = ($: Parameters<TestBody>[0]) =>
  $.agent.spawn({ prompt: 'p', description: 'd', subagentType: 'worker', tool_use_id: 'tu1', background: false } as never)

test('idle, no second or neon timer runs; they run while an agent does and stop once none does', async ($, on) => {
  const periods = timerPeriods(on)
  const time = mock.clock(on)
  agentEngine(on, 'claude-fable-5-1')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  await time.advance(60_000)
  expect(periods.by[1000] ?? 0).toBe(0)
  expect(periods.by[500] ?? 0).toBe(0)

  // A running Fable agent: its row ticks each second and pulses every 500 ms.
  await spawnAgent($)
  periods.clear()
  await time.advance(3000)
  expect(periods.by[1000]).toBe(3)
  expect(periods.by[500]).toBe(6)

  // Once it is done, the timers lapse at their next period and none runs after.
  await $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 'u1', reason: 'answer', agentId: 'a1' })
  await time.advance(1000)
  periods.clear()
  await time.advance(60_000)
  expect(periods.by[1000] ?? 0).toBe(0)
  expect(periods.by[500] ?? 0).toBe(0)
})

const AGENT_ROW = (toolUseId: string, isRunning: boolean) =>
  ({
    plugin: 'session-cards',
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
  expect(await rowText(oldest)).toBe('\u{F0C0} Ran worker  the call')
  await oldest.unmount()

  // A redraw (a resize redraws the whole transcript) of a row 950 agents back still has its model and time.
  const back = await $.ui.mount(AGENT_ROW('t150', false))
  expect(await rowText(back)).toMatch(/Ran worker · .*Sonnet {2}done {3}1s · 0$/)
  await back.unmount()

  const newest = await $.ui.mount(AGENT_ROW('t1099', false))
  expect(await rowText(newest)).toMatch(/Ran worker · .*Sonnet {2}done {3}1s · 0$/)
  await newest.unmount()

  // The agent still running from the start keeps its record and its time.
  const running = await $.ui.mount(AGENT_ROW('long', false))
  expect(await rowText(running)).toMatch(/Running worker · .*Sonnet {2}task long {3}18m 20s · 0$/)
  await running.unmount()
})

test('a session that is not interactive starts no timer', async ($, on) => {
  const periods = timerPeriods(on)
  const time = mock.clock(on)
  agentEngine(on, 'claude-fable-5-1')
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: false })
  await spawnAgent($)

  await time.advance(60_000)
  expect(periods.by).toEqual({})
})
