import type { ThemeKey } from 'claude-code'
import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { neon, NEON_MS } from '../hooks/neon'
import { effortColour, effortLetters, fmtElapsed, fmtTokens, modelColour } from '../hooks/register'

type On = Parameters<TestBody>[1]

test('modelColour names the family colour', () => {
  expect(modelColour('claude-opus-5-5')).toBe('claude')
  expect(modelColour('Sonnet')).toBe('ide')
  expect(modelColour('haiku')).toBe('planMode')
  expect(modelColour('claude-fable-5-1')).toBe('remember')
  expect(modelColour('Mythos')).toBe('text')
  expect(modelColour('other')).toBeUndefined()
})

test('effortColour names the level colour', () => {
  expect(effortColour('low')).toBe('success')
  expect(effortColour('medium')).toBe('warning')
  expect(effortColour('high')).toBe('error')
  expect(effortColour('xhigh')).toBe('autoAccept')
  expect(effortColour('max')).toBe('error')
  expect(effortColour('7')).toBeUndefined()
})

test('xhigh and max are the effort picker\'s still frames, letter by letter', () => {
  // The status bar's frames: xhigh's shimmer lit on its middle letter, max's rainbow going on from the bolt's red
  // (yellow and green in turn: orange is Opus's key and blue Fable's, so the rainbow leaves them out).
  expect(effortLetters('xhigh')).toEqual([
    { text: 'x', color: 'autoAccept' },
    { text: 'h', color: 'autoAccept' },
    { text: 'i', color: 'autoAccept', bold: true },
    { text: 'g', color: 'autoAccept' },
    { text: 'h', color: 'autoAccept' },
  ])
  expect(effortLetters('max')).toEqual([
    { text: 'm', color: 'warning' },
    { text: 'a', color: 'success' },
    { text: 'x', color: 'warning' },
  ])
  expect(effortLetters('high')).toEqual([{ text: 'high', color: 'error' }])
  expect(effortLetters('7')).toEqual([{ text: '7', color: 'text' }])
})

test('fmtElapsed', () => {
  expect(fmtElapsed(0)).toBe('0s')
  expect(fmtElapsed(48_000)).toBe('48s')
  expect(fmtElapsed(60_000)).toBe('1m 0s')
  expect(fmtElapsed(12 * 60_000 + 5_000)).toBe('12m 5s')
  expect(fmtElapsed(62 * 60_000)).toBe('1h 2m')
})

test('fmtTokens', () => {
  expect(fmtTokens(950)).toBe('950')
  expect(fmtTokens(72_000)).toBe('72k')
  expect(fmtTokens(1_234_567)).toBe('1.2M')
})

const ROW = (toolUseId: string, props: object = {}, extra: object = {}) =>
  ({
    plugin: 'session-cards',
    surface: 'terminal',
    component: 'ToolUse',
    requestId: toolUseId,
    props: {
      tool_use_id: toolUseId,
      tool: 'Agent',
      input: { description: 'Implement Task 1', subagent_type: 'worker' },
      isRunning: true,
      isErrored: false,
      isInterrupted: false,
      ...props,
    },
    ...extra,
  }) as const

// The Agent call's tool_use_id: the kit does not fill one, so the test gives it.
const TU = 'tu1'

// Nothing sits beneath the plugin: these hooks stand for the engine.
const engine = (
  on: On,
  stepResult: { toolUses?: { name: string; input: unknown }[]; usage?: object | null } = {},
  agentResult: object = { status: 'completed' },
  model = 'claude-sonnet-5-5',
) => {
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('tool.call', { tool: 'Agent' }, () => ({ ref: 'r', text: '', result: agentResult }) as never)
  on('agent.spawn', () => ({ model, agentId: 'a1' }))
  on('turn.step', async function* () {
    return {
      turnId: 'u1',
      index: 0,
      answer: '',
      toolUses: stepResult.toolUses ?? [],
      stopReason: 'end_turn',
      usage:
        stepResult.usage === null
          ? null
          : {
              input_tokens: 40_000,
              output_tokens: 32_000,
              cache_read_input_tokens: 0,
              cache_creation_input_tokens: 0,
              model: 'claude-sonnet-5-5',
              ...stepResult.usage,
            },
    } as never
  })
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

}

type Raise = Parameters<TestBody>[0]

const spawn = ($: Raise, background = false) =>
  $.agent.spawn({
    prompt: 'Do Task 1',
    description: 'Implement Task 1',
    subagentType: 'worker',
    tool_use_id: TU,
    background,
  } as never)

const call = ($: Raise) =>
  $.tool.call({ tool: 'Agent', tool_use_id: TU, description: 'Implement Task 1', prompt: 'Do Task 1' } as never)

const step = async ($: Raise, agentId: string) => {
  for await (const _ of $.turn.step({ turnId: 'u1', index: 0, model: 'claude-sonnet-5-5', effort: 'high', messageCount: 1, agentId })) {
    // the chunks are the engine's; the hook reads the result
  }
}

const finish = ($: Raise, agentId: string) =>
  $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 'u1', reason: 'answer', agentId })

const line = async (ui: { findAll: (q: { type: 'Text' }) => Promise<{ text: string }[]> }) =>
  (await ui.findAll({ type: 'Text' })).map(t => t.text).join('')

test('test_agent_row_shows_type_model_effort_and_action', async ($, on) => {
  const time = mock.clock(on)
  engine(on, { toolUses: [{ name: 'Grep', input: { pattern: 'cwd', path: 'reference.md' } }] })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const { agentId } = await spawn($)
  await step($, agentId as string)
  await time.advance(48_000)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toBe('\uf0c0 Running worker · \u{F06A9} Sonnet \u{F0E7} high  Searching cwd in reference.md   48s · 72k')
  expect((await ui.find({ type: 'Box' }))?.props.flexDirection).toBe('row')

  // An Agent row never folds into the engine's count line, so its icon and verb take the permission key, as the
  // other tool rows do (the user's decision of 2026-12-06).
  expect((await ui.find({ type: 'Text', text: /^\u{F0C0} $/u }))?.props.color).toBe('permission')
  const verb = await ui.find({ type: 'Text', text: /^Running$/ })
  expect(verb?.props.bold).toBe(true)
  expect(verb?.props.color).toBe('permission')
  expect((await ui.find({ type: 'Text', text: /Sonnet/ }))?.props.color).toBe('ide')
  // The status bar's robot (md-robot) goes before the model, in the model's colour.
  expect((await ui.find({ type: 'Text', text: /^\u{F06A9} $/u }))?.props.color).toBe('ide')
  expect((await ui.find({ type: 'Text', text: /^ \u{F0E7} $/u }))?.props.color).toBe('error')
  expect((await ui.find({ type: 'Text', text: /^high$/ }))?.props.color).toBe('error')

  for (const t of await ui.findAll({ type: 'Text' })) {
    if (!/^(\u{F0C0} |Running|\u{F06A9} |Sonnet| \u{F0E7} |high)$/u.test(t.text)) {
      expect(t.props.color).toBe('text')
    }
  }

  // The row redraws as time passes.
  await time.advance(12_000)
  expect(await line(ui)).toMatch(/ {3}1m 0s · 72k$/)
  await ui.unmount()
})

test('before any step or call the row shows the description and no effort', async ($, on) => {
  mock.clock(on)
  engine(on)

  await spawn($)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toBe('\uf0c0 Running worker · \u{F06A9} Sonnet  Implement Task 1   0s · 0')
  await ui.unmount()
})

test('test_finished_agent_row', async ($, on) => {
  const time = mock.clock(on)
  engine(on)
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const { agentId } = await spawn($)
  await step($, agentId as string)
  await time.advance(48_000)
  await finish($, agentId as string)
  await time.advance(30_000)

  const done = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(done)).toBe('\uf0c0 Ran worker · \u{F06A9} Sonnet \u{F0E7} high  done   48s · 72k')
  expect((await done.find({ type: 'Text', text: /^Ran$/ }))?.props.bold).toBe(true)
  await done.unmount()

  const failed = await $.ui.mount(ROW(TU, { isRunning: false, isErrored: true }))
  expect(await line(failed)).toBe('\uf0c0 Ran worker · \u{F06A9} Sonnet \u{F0E7} high  done ✗   48s · 72k')
  expect((await failed.find({ type: 'Text', text: /✗/ }))?.props.color).toBe('error')
  await failed.unmount()

  const stopped = await $.ui.mount(ROW(TU, { isRunning: false, isInterrupted: true }))
  expect(await line(stopped)).toBe('\uf0c0 Ran worker · \u{F06A9} Sonnet \u{F0E7} high  done (stopped)   48s · 72k')
  expect((await stopped.find({ type: 'Text', text: /stopped/ }))?.props.color).toBe('text')
  await stopped.unmount()
})

test('events of an agent the mod never saw spawn change nothing', async ($, on) => {
  mock.clock(on)
  engine(on)

  await spawn($)
  await step($, 'unknown')
  await finish($, 'unknown')

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toBe('\uf0c0 Running worker · \u{F06A9} Sonnet  Implement Task 1   0s · 0')
  await ui.unmount()
})

test('test_unknown_agent_row_shows_the_description', async ($, on) => {
  engine(on)

  const running = await $.ui.mount(ROW('never-seen'))
  expect(await line(running)).toBe('\uf0c0 Running worker  Implement Task 1')
  expect((await running.find({ type: 'Text', text: /^Running$/ }))?.props.bold).toBe(true)
  expect((await running.find({ type: 'Text', text: /^Running$/ }))?.props.color).toBe('permission')
  expect((await running.find({ type: 'Text', text: /^\uf0c0 $/ }))?.props.color).toBe('permission')
  expect((await running.find({ type: 'Text', text: /Implement Task 1/ }))?.props.color).toBe('text')
  await running.unmount()

  const done = await $.ui.mount(ROW('never-seen', { isRunning: false, isErrored: true }))
  expect(await line(done)).toBe('\uf0c0 Ran worker  Implement Task 1')
  expect((await done.find({ type: 'Text', text: /^Ran$/ }))?.props.color).toBe('permission')
  await done.unmount()
})

test('test_other_surfaces_and_expanded_rows_pass', async ($, on) => {
  engine(on)

  const same = async (mount: Parameters<typeof $.ui.mount>[0]) => {
    const ui = await $.ui.mount(mount)
    const own = await ui.find({ type: 'Text', text: /^engine$/ })
    const row = await ui.find({ type: 'Text', text: /Ran|Running/ })
    await ui.unmount()

    return own?.text === 'engine' && row === undefined
  }

  expect(await same(ROW('never-seen', { isExpanded: true }))).toBe(true)
  expect(await same({ ...ROW('never-seen'), surface: 'desktop' })).toBe(true)
  expect(await same(ROW('never-seen', { tool: 'Task' }))).toBe(true)
  expect(await same(ROW('never-seen', { isExpanded: false }))).toBe(false)
})

test('the action comes from the last tool use of the step', async ($, on) => {
  mock.clock(on)
  engine(on, {
    toolUses: [
      { name: 'Read', input: { file_path: 'C:/dev/a.md' } },
      { name: 'Grep', input: { pattern: 'cwd', path: 'reference.md' } },
    ],
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const { agentId } = await spawn($)
  await step($, agentId as string)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toMatch(/ {2}Searching cwd in reference\.md {3}/)
  await ui.unmount()
})

test('the token figure counts cache reads and writes', async ($, on) => {
  mock.clock(on)
  engine(on, {
    usage: { input_tokens: 1000, cache_read_input_tokens: 60_000, cache_creation_input_tokens: 5000, output_tokens: 6000 },
  })

  const { agentId } = await spawn($)
  await step($, agentId as string)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toMatch(/ · 72k$/)
  await ui.unmount()
})

test('a background agent stays running while its row is not', async ($, on) => {
  mock.clock(on)
  engine(on)

  await spawn($, true)

  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  const text = await line(ui)
  expect(text).toMatch(/^\u{F0C0} Running worker/u)
  expect(text).not.toContain('done')
  await ui.unmount()
})

test('a foreground agent whose row stopped running is finished, and its time stays fixed', async ($, on) => {
  const time = mock.clock(on)
  engine(on)

  await spawn($)
  await time.advance(5000)

  const first = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(first)).toMatch(/^\u{F0C0} Ran worker .* done {3}5s · /u)
  await first.unmount()

  await time.advance(10_000)

  const second = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(second)).toMatch(/ done {3}5s · /)
  await second.unmount()
})

test('a foreground agent sent to the background keeps running', async ($, on) => {
  mock.clock(on)
  const res = { usage: {} as object }
  engine(on, res, { status: 'async_launched', agentId: 'a1', description: 'd', prompt: 'p', outputFile: 'o' })

  const { agentId } = await spawn($)
  await call($)
  await step($, agentId as string)

  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  const text = await line(ui)
  expect(text).toMatch(/^\u{F0C0} Running worker/u)
  expect(text).toMatch(/ · 72k$/)
  expect(text).not.toContain('done')
  await ui.unmount()

  res.usage = { input_tokens: 100_000 }

  await step($, agentId as string)

  const again = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(again)).toMatch(/ · 132k$/)
  await again.unmount()
})

test('a background agent is done when its turn completes', async ($, on) => {
  const time = mock.clock(on)
  engine(on)

  const { agentId } = await spawn($, true)
  await time.advance(5000)
  await finish($, agentId as string)
  await time.advance(10_000)

  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(ui)).toMatch(/^\u{F0C0} Ran worker .* done {3}5s · /u)
  await ui.unmount()
})

/** One of `$.agent.list()`'s entries, in AgentInfo's shape (d.ts 2.1.346, `export type AgentInfo`; `'agent.list': AgentInfo[]`). */
const listed = (id: string, taskStatus: 'running' | 'completed' | 'failed' | 'killed') => ({
  id,
  description: 'Implement Task 1',
  type: 'worker',
  status: taskStatus === 'running' ? 'running' : taskStatus,
  kind: 'local_agent',
  taskStatus,
  label: 'Implement Task 1',
  startTime: 0,
  cwd: 'C:/dev',
  tokenCount: 0,
})

test("a background agent the session no longer runs is done at the turn's end, though no turn.complete came", async ($, on) => {
  const time = mock.clock(on)
  engine(on)
  const agents: object[] = []
  on('agent.list', () => ({ value: agents }) as never)
  on('classic.Stop', () => ({}))
  const stop = () => $.classic.Stop({ stop_hook_active: false } as never)

  const { agentId } = await spawn($, true)
  await time.advance(5000)

  // Still listed as running: the row runs on.
  agents.push(listed(agentId as string, 'running'))
  await stop()
  await time.advance(1000)
  const running = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(running)).toMatch(/^\u{F0C0} Running worker .* 6s · /u)
  await running.unmount()

  // Stopped (TaskStop, a kill) with no turn.complete: listed as killed, or not listed at all, it is over.
  agents.splice(0, agents.length, listed(agentId as string, 'killed'))
  await stop()
  await time.advance(10_000)
  const done = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(done)).toMatch(/^\u{F0C0} Ran worker .* done {3}6s · /u)
  await done.unmount()
})

test('a background agent missing from the list is done', async ($, on) => {
  const time = mock.clock(on)
  engine(on)
  on('agent.list', () => ({ value: [] }) as never)
  on('classic.Stop', () => ({}))

  await spawn($, true)
  await time.advance(2000)
  await $.classic.Stop({ stop_hook_active: false } as never)
  await time.advance(10_000)

  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(ui)).toMatch(/^\u{F0C0} Ran worker .* done {3}2s · /u)
  await ui.unmount()
})

test('a remote agent is done at launch, with nothing more to hear', async ($, on) => {
  const time = mock.clock(on)
  engine(on, {}, { status: 'remote_launched', taskId: 't', sessionUrl: 'u', description: 'd', prompt: 'p', outputFile: 'o' })

  await spawn($)
  await time.advance(3000)
  await call($)
  await time.advance(10_000)

  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(ui)).toMatch(/^\u{F0C0} Ran worker .* remote {3}3s · /u)
  await ui.unmount()
})

test('a completed Agent call finishes the row and fixes its time', async ($, on) => {
  const time = mock.clock(on)
  engine(on)

  await spawn($)
  await time.advance(4000)
  await call($)
  await time.advance(10_000)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toMatch(/^\u{F0C0} Ran worker .* done {3}4s · /u)
  await ui.unmount()
})

test('the token figure is the latest step, not a sum of the cached context', async ($, on) => {
  mock.clock(on)
  engine(on, {
    usage: { input_tokens: 1000, cache_read_input_tokens: 60_000, cache_creation_input_tokens: 5000, output_tokens: 6000 },
  })

  const { agentId } = await spawn($)
  await step($, agentId as string)
  await step($, agentId as string)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toMatch(/ · 72k$/)
  await ui.unmount()
})

test('a step without usage or tool uses leaves the row as it was', async ($, on) => {
  mock.clock(on)
  engine(on, { usage: null })

  const { agentId } = await spawn($)
  await step($, agentId as string)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toBe('\u{F0C0} Running worker · \u{F06A9} Sonnet \u{F0E7} high  Implement Task 1   0s · 0')
  await ui.unmount()
})

test('only a running row reads the tick, so a finished one is not redrawn each second', async ($, on) => {
  const reads: string[] = []
  on('*', (_, e, next) => {
    if (next.is('state.get', e)) {
      reads.push(e.key)
    }

    return next(e as never)
  })
  const time = mock.clock(on)
  engine(on)

  const { agentId } = await spawn($)
  const running = await $.ui.mount(ROW(TU))
  expect(reads).toContain('agentTick')
  await running.unmount()

  await time.advance(5000)
  await finish($, agentId as string)
  reads.length = 0
  const done = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(done)).toMatch(/ Ran worker .* done {3}5s · /)
  expect(reads).not.toContain('agentTick')
  await done.unmount()

  // A row the mod never saw spawn reads it while it runs, as its record may come; once stopped, never.
  reads.length = 0
  const stopped = await $.ui.mount(ROW('never-seen', { isRunning: false }))
  expect(reads).not.toContain('agentTick')
  await stopped.unmount()
})

test('a finished row redraws when its agent is resumed (SendMessage), and not each second', async ($, on) => {
  const reads: string[] = []
  on('*', (_, e, next) => {
    if (next.is('state.get', e)) {
      reads.push(e.key)
    }

    return next(e as never)
  })
  const time = mock.clock(on)
  let tokens = 1000
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'a1' }))
  on('turn.step', async function* () {
    return { turnId: 'u1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: { input_tokens: tokens, output_tokens: 0, cache_read_input_tokens: 0, cache_creation_input_tokens: 0, model: 'claude-sonnet-5-5' } } as never
  })
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

  const { agentId } = await spawn($)
  await step($, agentId as string)
  await time.advance(5000)
  await finish($, agentId as string)

  reads.length = 0
  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(ui)).toMatch(/done {3}5s · 1k$/)
  expect(reads).not.toContain('agentTick')

  // A second of nothing: the finished row is not drawn again.
  reads.length = 0
  await time.advance(1000)
  expect(reads).toEqual([])

  // Resumed, as the engine does it (2.1.337): SendMessage raises agent.spawn again with `resume` naming the agent
  // (d.ts), under the SendMessage call's tool_use_id (the one the resumed run's notification names, seen in a live
  // transcript); then the same agent id takes new steps and ends again.
  // The row on screen runs again and then shows the resumed run.
  await $.agent.spawn({
    prompt: 'Reply with the word two, then stop.',
    description: 'Reply one and stop',
    subagentType: 'worker',
    tool_use_id: 'send1',
    background: true,
    resume: { agentId },
  } as never)
  expect(await line(ui)).toMatch(/^\S+ Running worker /)

  tokens = 72_000
  await step($, agentId as string)
  await time.advance(3000)
  await finish($, agentId as string)
  expect(await line(ui)).toMatch(/Ran worker .*done {3}3s · 72k$/)
  await ui.unmount()
})

/** A SendMessage resume as the engine raises it (2.1.337, as in the test above): agent.spawn again, `resume` naming the agent. */
const resume = ($: Raise, agentId: string) =>
  $.agent.spawn({
    prompt: 'Reply with the word two, then stop.',
    description: 'Reply one and stop',
    subagentType: 'worker',
    tool_use_id: 'send1',
    background: true,
    resume: { agentId },
  } as never)

test("a resumed row runs from the resume without the last run's action", async ($, on) => {
  const time = mock.clock(on)
  engine(on, { toolUses: [{ name: 'Grep', input: { pattern: 'cwd', path: 'reference.md' } }] })

  const { agentId } = await spawn($)
  await step($, agentId as string)
  await time.advance(5000)
  await finish($, agentId as string)
  await time.advance(60_000)

  await resume($, agentId as string)
  await time.advance(2000)

  // Until its first step ends the resumed run has done nothing yet: the row says what the agent was asked to do.
  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(ui)).toMatch(/^\u{F0C0} Running worker .* {2}Implement Task 1 {3}2s · /u)
  await ui.unmount()
})

test('a message to an agent that still runs keeps its start', async ($, on) => {
  const time = mock.clock(on)
  engine(on)

  const { agentId } = await spawn($, true)
  await time.advance(5000)
  await resume($, agentId as string)
  await time.advance(2000)

  const ui = await $.ui.mount(ROW(TU, { isRunning: false }))
  expect(await line(ui)).toMatch(/^\u{F0C0} Running worker .* {3}7s · /u)
  await ui.unmount()
})

test("a subagent's effort shows while its first step still streams", async ($, on) => {
  mock.clock(on)
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('agent.spawn', () => ({ model: 'claude-sonnet-5-5', agentId: 'a1' }))
  on('turn.step', async function* () {
    yield { kind: 'text', index: 0, text: 'thinking it over' }

    return { turnId: 'u1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

  const { agentId } = await spawn($)
  const stream = $.turn.step({ turnId: 'u1', index: 0, model: 'claude-sonnet-5-5', effort: 'high', messageCount: 1, agentId: agentId as string })
  const first = await stream[Symbol.asyncIterator]().next()
  expect(first.done).toBe(false)

  // The step has not ended: the row already carries the effort the step was asked for.
  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toMatch(/Sonnet .*high {2}Implement Task 1 {3}0s · 0$/)
  await ui.unmount()
})

test('a step bumps the tick once at its end, and once more at its start when it brings a new effort', async ($, on) => {
  let writes = 0
  on('*', (_, e, next) => {
    if (next.is('state.set', e) && e.key === 'agentTick') {
      writes++
    }

    return next(e as never)
  })
  mock.clock(on)
  engine(on, { toolUses: [{ name: 'Grep', input: { pattern: 'cwd', path: 'reference.md' } }] })

  const { agentId } = await spawn($)
  writes = 0
  // The first step sets the effort as it starts, then the tokens and the action as it ends.
  await step($, agentId as string)
  expect(writes).toBe(2)

  // The same effort again, and the same tokens and action: nothing the row shows changed.
  writes = 0
  await step($, agentId as string)
  expect(writes).toBe(0)

  // A step with no agentId (the main loop's) writes nothing. Whether the hook's `{ agentId: /./ }` matcher keeps it
  // from the hook at all is not visible from here: the hook would find no record for it either way.
  await step($, undefined as never)
  expect(writes).toBe(0)

  const ui = await $.ui.mount(ROW(TU))
  expect(await line(ui)).toMatch(/Sonnet .*high {2}Searching cwd in reference\.md {3}0s · 72k$/)
  await ui.unmount()
})

/** ThemeKey in claude-code.d.ts (2.1.337): the colours that follow the person's theme, light, dark, daltonized or ansi. */
const THEME_KEYS = new Set([
  'text', 'inverseText', 'inactive', 'subtle', 'suggestion', 'remember', 'success', 'error', 'warning', 'merged', 'claude',
  'permission', 'planMode', 'autoAccept', 'promptBorder', 'bashBorder', 'ide', 'diffAdded', 'diffRemoved',
  'diffAddedDimmed', 'diffRemovedDimmed', 'diffAddedWord', 'diffRemovedWord',
])

const MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5', 'claude-fable-5-1', 'claude-mythos-1'] as const
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'] as const

for (const model of MODELS) {
  test(`every colour on a ${model} row is a theme key, at each effort, running and done`, async ($, on) => {
    mock.clock(on)
    engine(on, {}, { status: 'completed' }, model)

    const { agentId } = await spawn($)
    const colours = new Set<unknown>()

    for (const effort of EFFORTS) {
      for await (const _ of $.turn.step({ turnId: 'u1', index: 0, model, effort, messageCount: 1, agentId: agentId as string })) {
        // the chunks are the engine's
      }

      for (const isRunning of [true, false]) {
        const ui = await $.ui.mount(ROW(TU, { isRunning, isErrored: !isRunning }))
        for (const t of await ui.findAll({ type: 'Text' })) {
          colours.add(t.props.color)
        }
        await ui.unmount()
      }
    }

    expect([...colours].filter(c => c !== undefined && !THEME_KEYS.has(c as string))).toEqual([])
  })
}

test('each model and effort level has a colour of its own beside its neighbours', () => {
  const models = MODELS.map(modelColour)
  expect(new Set(models).size).toBe(models.length)

  // Each level's runs as one picture: the colour, or the run of colours and bold letters.
  const looks = EFFORTS.map(level => JSON.stringify(effortLetters(level).map(run => [run.color, run.bold === true])))
  for (let i = 1; i < looks.length; i++) {
    expect(looks[i]).not.toBe(looks[i - 1])
  }

})

/**
 * The built-in themes' colours for the keys an agent row uses, read from the Claude Code 2.1.337 binary: the theme
 * objects `cce()` returns (`case "light": return k`, "light-ansi" A, "dark-ansi" R, "light-daltonized" y,
 * "dark-daltonized" E, any other name u, the dark theme).
 */
const PALETTES: Record<string, Partial<Record<ThemeKey, string>>> = {
  light: { text: 'rgb(0,0,0)', success: 'rgb(44,122,57)', error: 'rgb(171,43,63)', warning: 'rgb(150,108,30)', claude: 'rgb(215,119,87)', permission: 'rgb(87,105,247)', planMode: 'rgb(0,102,102)', autoAccept: 'rgb(135,0,255)', ide: 'rgb(71,130,200)', remember: 'rgb(0,0,255)', bashBorder: 'rgb(255,0,135)' },
  dark: { text: 'rgb(255,255,255)', success: 'rgb(78,186,101)', error: 'rgb(255,107,128)', warning: 'rgb(255,193,7)', claude: 'rgb(215,119,87)', permission: 'rgb(177,185,249)', planMode: 'rgb(72,150,140)', autoAccept: 'rgb(175,135,255)', ide: 'rgb(71,130,200)', remember: 'rgb(177,185,249)', bashBorder: 'rgb(253,93,177)' },
  'light-daltonized': { text: 'rgb(0,0,0)', success: 'rgb(0,102,153)', error: 'rgb(204,0,0)', warning: 'rgb(255,153,0)', claude: 'rgb(255,153,51)', permission: 'rgb(51,102,255)', planMode: 'rgb(51,102,102)', autoAccept: 'rgb(135,0,255)', ide: 'rgb(71,130,200)', remember: 'rgb(51,102,255)', bashBorder: 'rgb(0,102,204)' },
  'dark-daltonized': { text: 'rgb(255,255,255)', success: 'rgb(51,153,255)', error: 'rgb(255,102,102)', warning: 'rgb(255,204,0)', claude: 'rgb(255,153,51)', permission: 'rgb(153,204,255)', planMode: 'rgb(102,153,153)', autoAccept: 'rgb(175,135,255)', ide: 'rgb(71,130,200)', remember: 'rgb(153,204,255)', bashBorder: 'rgb(51,153,255)' },
  'light-ansi': { text: 'ansi:black', success: 'ansi:green', error: 'ansi:red', warning: 'ansi:yellow', claude: 'ansi:redBright', permission: 'ansi:blue', planMode: 'ansi:cyan', autoAccept: 'ansi:magenta', ide: 'ansi:blueBright', remember: 'ansi:blue', bashBorder: 'ansi:magenta' },
  'dark-ansi': { text: 'ansi:whiteBright', success: 'ansi:greenBright', error: 'ansi:redBright', warning: 'ansi:yellowBright', claude: 'ansi:redBright', permission: 'ansi:blueBright', planMode: 'ansi:cyanBright', autoAccept: 'ansi:magentaBright', ide: 'ansi:blue', remember: 'ansi:blueBright', bashBorder: 'ansi:magentaBright' },
}

// The one pair no key choice can part: dark-ansi draws `claude` and `error` both as redBright, and has no other red,
// so Opus beside high's bolt (or max's) is one colour there. The colour module, which draws exact colours, ends it.
const SAME_IN = (theme: string, model: string, colour: string) =>
  theme === 'dark-ansi' && model === 'claude-opus-5-5' && colour === 'ansi:redBright'

test('in every built-in theme, no model is drawn in a colour of any effort level, nor of another model', () => {
  for (const [theme, palette] of Object.entries(PALETTES)) {
    const resolve = (key: ThemeKey | undefined) => {
      const colour = palette[key ?? 'text']
      expect([theme, key, colour === undefined]).toEqual([theme, key, false])

      return colour as string
    }

    const models = MODELS.map(model => resolve(modelColour(model)))
    expect([theme, new Set(models).size]).toEqual([theme, models.length])

    for (const model of MODELS) {
      const own = resolve(modelColour(model))

      for (const level of EFFORTS) {
        // The bolt and each letter of the level: a row reads model, bolt and effort side by side.
        const colours = [effortColour(level), ...effortLetters(level).map(run => run.color)].map(resolve)
        const clash = colours.some(colour => colour === own && !SAME_IN(theme, model, colour))
        expect([theme, model, level, clash]).toEqual([theme, model, level, false])
      }
    }
  }
})

test('neon is the chalk-animation neon effect in the Fable family key', () => {
  expect(NEON_MS).toBe(500)
  expect(neon(0)).toEqual({ color: 'remember', bold: false, dimColor: true })
  expect(neon(1)).toEqual({ color: 'remember', bold: true, dimColor: false })
  expect(neon(2)).toEqual(neon(0))
})

const modelText = async (ui: { find: (q: { type: 'Text'; text: RegExp }) => Promise<{ props: Record<string, unknown> } | undefined> }, name: RegExp) => (await ui.find({ type: 'Text', text: name }))?.props

test('a running Fable row pulses dim and bold, a finished one is plain bold, Opus is unaffected', async ($, on) => {
  const time = mock.clock(on)
  engine(on, {}, { status: 'completed' }, 'claude-fable-5-1')
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const { agentId } = await spawn($)
  await step($, agentId as string)

  const at0 = await $.ui.mount(ROW(TU))
  expect(await modelText(at0, /Fable/)).toMatchObject({ color: 'remember', dimColor: true })
  await at0.unmount()

  await time.advance(NEON_MS)
  const at1 = await $.ui.mount(ROW(TU))
  expect(await modelText(at1, /Fable/)).toMatchObject({ color: 'remember', bold: true })
  expect((await modelText(at1, /Fable/))?.dimColor).toBeFalsy()
  await at1.unmount()

  await finish($, agentId as string)
  for (let i = 0; i < 2; i++) {
    await time.advance(NEON_MS)
    const done = await $.ui.mount(ROW(TU, { isRunning: false }))
    const props = await modelText(done, /Fable/)
    expect(props).toMatchObject({ color: 'remember', bold: true })
    expect(props?.dimColor).toBeFalsy()
    await done.unmount()
  }
})

test('an Opus row does not pulse', async ($, on) => {
  const time = mock.clock(on)
  engine(on, {}, { status: 'completed' }, 'claude-opus-5-5')
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const { agentId } = await spawn($)
  await step($, agentId as string)
  for (const n of [0, 1]) {
    if (n) await time.advance(NEON_MS)
    const ui = await $.ui.mount(ROW(TU))
    const props = await modelText(ui, /Opus/)
    expect(props?.color).toBe('claude')
    expect(props?.dimColor).toBeFalsy()
    expect(props?.bold).toBeFalsy()
    await ui.unmount()
  }
})
