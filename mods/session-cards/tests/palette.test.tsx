import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { conversions, palette, REFERENCE } from '../hooks/register'

const rgb = (hex: string) => [1, 3, 5].map(i => Number.parseInt(hex.slice(i, i + 2), 16))

/**
 * Today's card colours on this PC's dark setup: the `custom:clear` theme, Claude Code's dark base with `background`
 * set to #F2F2F2 (themes/clear.json). The dark base's colours were read from the 2.1.337 binary (agents.test.tsx's
 * PALETTES); each string is still in the 2.1.346 binary (`rg -a -b -F`): rgb(255,255,255) at 117711400,
 * rgb(215,119,87) at 117461125, rgb(78,186,101) at 117831811, rgb(255,107,128) at 117600248, rgb(255,193,7) at
 * 117391632, rgb(177,185,249) at 117596737, rgb(72,150,140) at 117705299, rgb(175,135,255) at 117147758,
 * rgb(71,130,200) at 117795729.
 */
const TODAY = {
  text: '#ffffff', // text
  claude: '#d77757', // claude: Opus, the prompt card, the turn-end star
  success: '#4eba65', // success: low effort, `done` on the turn-end line
  error: '#ff6b80', // error: high effort, max's bolt, a failed row
  warning: '#ffc107', // warning: medium effort, max's letters, the PR badge's mark
  permission: '#b1b9f9', // permission: tool and agent verbs, the command cards
  planMode: '#48968c', // planMode: Haiku
  autoAccept: '#af87ff', // autoAccept: xhigh
  ide: '#4782c8', // ide: Sonnet
  pill: '#f2f2f2', // background, as custom:clear sets it: the background-tasks pill
} as const

/** WCAG 2's relative luminance and contrast ratio, from the spec's formulas. */
const luminance = (hex: string) => {
  const [r, g, b] = rgb(hex).map(c => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4))
  return 0.2126 * (r as number) + 0.7152 * (g as number) + 0.0722 * (b as number)
}
const contrast = (a: string, b: string) => {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => p - q)
  return ((y as number) + 0.05) / ((x as number) + 0.05)
}

// Mid-grey, Solarized dark and light, a warm light background and white (#317's testing decisions).
const OTHERS = ['#808080', '#002b36', '#fdf6e3', '#f6f5f3', '#ffffff'] as const

test('on each other background every colour reads at 4.5:1 or more', () => {
  for (const background of OTHERS) {
    for (const [role, hex] of Object.entries(palette(background))) {
      expect([background, role, contrast(hex, background) >= 4.5]).toEqual([background, role, true])
    }
  }
})

test('the colours flip from lighter to darker than the background at OKLCH lightness 0.5', () => {
  // OKLab lightness 0.4997 and 0.5032 (Ottosson's matrices, worked in Python): the greys either side of 0.5.
  for (const [background, lighter] of [['#636363', true], ['#646464', false], ['#0C0C0C', true], ['#f6f5f3', false]] as const) {
    for (const [role, hex] of Object.entries(palette(background))) {
      expect([background, role, luminance(hex) > luminance(background)]).toEqual([background, role, lighter])
    }
  }
})

/** OKLab from sRGB by Ottosson's published matrices (https://bottosson.github.io/posts/oklab/). */
const oklab = (hex: string) => {
  const [r, g, b] = rgb(hex).map(c => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4)) as [number, number, number]
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s]
}
const distance = (a: string, b: string) => Math.hypot(...oklab(a).map((v, i) => v - (oklab(b)[i] as number)))

test('the distance is OKLab distance', () => {
  // Ottosson's worked value for sRGB red: L 0.62796, a 0.22486, b 0.12585.
  expect(oklab('#ff0000').map(v => Math.round(v * 1e4) / 1e4)).toEqual([0.628, 0.2249, 0.1258])
  expect(Math.round(distance('#ffffff', '#000000') * 1e4) / 1e4).toBe(1)
})

/**
 * How far apart two colours a row draws side by side must be: about 2.5 times OKLab's just-noticeable difference
 * (0.02). The pairs #235 found near-equal sat at 0.017 (light-daltonized Opus rgb(255,153,51) beside medium's
 * rgb(255,153,0)) and 0.093 (dark-daltonized `success` rgb(51,153,255) beside Sonnet's rgb(71,130,200)).
 */
const APART = 0.05

/**
 * On mid-grey a colour reads at 4.5:1 only within the 4.5 to 5.32 the black end leaves, where sRGB holds little
 * chroma: readable comes first there, and the pairs keep only one just-noticeable difference.
 */
const APART_ON = (background: string) => (background === '#808080' ? 0.02 : APART)

const MODEL_ROLES = ['claude', 'ide', 'planMode', 'fable', 'text'] as const // Opus, Sonnet, Haiku, Fable, Mythos
const EFFORT_ROLES = ['success', 'warning', 'error', 'autoAccept'] as const // low, medium, high and max's bolt, xhigh

test('no model is drawn near an effort colour or another model, and Fable is apart from the verb colour', () => {
  for (const background of [REFERENCE, ...OTHERS]) {
    const p = palette(background)
    const apart = APART_ON(background)
    const pairs: [string, string][] = [['fable', 'permission']]

    for (const [i, model] of MODEL_ROLES.entries()) {
      pairs.push(...EFFORT_ROLES.map(effort => [model, effort] as [string, string]))
      pairs.push(...MODEL_ROLES.slice(i + 1).map(other => [model, other] as [string, string]))
    }

    for (const [a, b] of pairs) {
      const d = distance(p[a as keyof typeof p], p[b as keyof typeof p])
      expect([background, a, b, d >= apart ? 'apart' : d]).toEqual([background, a, b, 'apart'])
    }
  }
})

type Raise = Parameters<TestBody>[0]
type On = Parameters<TestBody>[1]
type Drawn = { findAll: (q: { type: 'Text' | 'Box' }) => Promise<{ props: Record<string, unknown> }[]>; unmount: () => Promise<void> }

const MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5', 'claude-fable-5-1', 'claude-mythos-1'] as const
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'] as const
const OVERFLOW = 'C:/Users/me/.claude/statusbar-overflow/s1.json'

/**
 * Draws a row of every kind the mod draws: a turn-end line with a shell still running, a prompt card, a You ran card,
 * command cards, tool rows in each state, an Agent row for each model at each effort, running and done, and hint lines
 * with the PR badge, the pill and the status bar's pieces. Each row's colours (`color`, `borderColor`,
 * `backgroundColor`) go to `colours`. The events and props are in the shapes the d.ts (2.1.346) gives:
 * `AgentSpawnInput` (588), `AgentSpawnResult` (777), `TurnStepInput` (22045), `TurnCompleteInput` (21919), and the
 * render props of `UserMessage` (15170), `ToolUse` (15315), `CommandOutput` (15488), `TurnDuration` (15596) and
 * `PromptHint` (15743).
 */
async function everyRow($: Raise, on: On, env: Record<string, string> = {}): Promise<unknown[]> {
  const colours: unknown[] = []
  let model: string = MODELS[0]
  mock.clock(on)
  mock.env(on, { HOME: 'C:/Users/me', ...env })
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('session.id', () => ({ value: 's1' }))
  on('fs.read', (_, e) => {
    if (e.path.replace(/\\/g, '/') !== OVERFLOW) {
      throw new Error('ENOENT')
    }

    return { value: JSON.stringify({ written_at: 1, columns: 120, pieces: [[{ text: '$1.23', colour: 'green', bold: false }], [{ text: '12m', colour: null, bold: false }]] }) }
  })
  on('command.list', () => ({ value: [{ name: 'compact', description: '', source: 'builtin' as const }] }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('tool.call', { tool: 'Bash' }, (_, e) => ({ ref: 'r', text: '', result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: (e as { tool_use_id: string }).tool_use_id } }) as never)
  on('tool.call', { tool: 'Agent' }, () => ({ ref: 'r', text: '', result: { status: 'completed' } }) as never)
  on('agent.spawn', (_, e) => ({ model, agentId: `a-${e.tool_use_id}` }))
  on('turn.step', async function* () {
    return { turnId: 'u1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const draw = async (mount: Parameters<Raise['ui']['mount']>[0]) => {
    const ui = (await $.ui.mount(mount)) as unknown as Drawn

    for (const node of [...(await ui.findAll({ type: 'Text' })), ...(await ui.findAll({ type: 'Box' }))]) {
      colours.push(node.props.color, node.props.borderColor, node.props.backgroundColor)
    }

    await ui.unmount()
  }
  const terminal = { plugin: 'session-cards', surface: 'terminal' } as const

  await $.tool.call({ tool: 'Bash', tool_use_id: 'b1', command: 'sleep 120', run_in_background: true } as never)
  await $.turn.complete({ answer: 'done', durationMs: 4000, isAborted: false, turnId: 't1', reason: 'answer' })
  await draw({ ...terminal, component: 'TurnDuration', requestId: 'd1', props: { word: 'Brewed', durationMs: 4000, isExpanded: false } })

  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })
  await draw({ ...terminal, component: 'UserMessage', requestId: 'm1', props: { text: 'hello', origin: { kind: 'composer' }, isExpanded: false } })
  await draw({ ...terminal, component: 'UserMessage', requestId: 'm2', props: { text: '/compact', origin: { kind: 'composer' }, isExpanded: false } })

  for (const isErrored of [false, true]) {
    await draw({ ...terminal, component: 'CommandOutput', requestId: 'c1', props: { command: 'review', args: 'ultra', text: 'done', isErrored } })
  }

  for (const state of [{ isRunning: true }, {}, { isErrored: true }, { isInterrupted: true }]) {
    const props = { tool_use_id: 't1', tool: 'Bash', input: { command: 'ls' }, isRunning: false, isErrored: false, isInterrupted: false, ...state }
    await draw({ ...terminal, component: 'ToolUse', requestId: 't1', props })
  }

  for (const m of MODELS) {
    model = m
    const id = `tu-${m}`
    await $.agent.spawn({ prompt: 'Do it', description: 'Do it', subagentType: 'worker', tool_use_id: id, background: false } as never)

    for (const effort of EFFORTS) {
      for await (const _ of $.turn.step({ turnId: 'u1', index: 0, model: m, effort, messageCount: 1, agentId: `a-${id}` })) {
        // the chunks are the engine's
      }

      for (const state of [{ isRunning: true }, { isRunning: false, isErrored: true }, { isRunning: false, isInterrupted: true }]) {
        const props = { tool_use_id: id, tool: 'Agent', input: { description: 'Do it', subagent_type: 'worker' }, isErrored: false, isInterrupted: false, ...state }
        await draw({ ...terminal, component: 'ToolUse', requestId: id, props })
      }
    }
  }

  await draw({ ...terminal, component: 'ToolUse', requestId: 'never', props: { tool_use_id: 'never', tool: 'Agent', input: {}, isRunning: true, isErrored: false, isInterrupted: false } })

  for (const hint of ['? for shortcuts · PR #66', 'PR #66 · 1 shell', '(shift+tab to cycle)']) {
    await draw({ ...terminal, component: 'PromptHint', requestId: 'h1', props: { isDraft: false, isWorking: false, hint }, viewport: { columns: 120, rows: 30 } })
  }

  return colours
}

test('every colour a row draws is one of the palette', async ($, on) => {
  const ink = new Set(Object.values(palette(REFERENCE)))
  // The status bar's own colours come with its pieces, from its record: the bar keeps them until it moves into the mod.
  const bar = new Set(['green'])
  const drawn = (await everyRow($, on)).filter(c => c !== undefined)

  expect(drawn.length).toBeGreaterThan(100)
  expect([...new Set(drawn)].filter(c => !ink.has(c as string) && !bar.has(c as string))).toEqual([])
})

// The counter is this file's copy of the module's: the harness loads the mod's hooks apart from the test's imports
// (a draw's conversions in the harness never reach it, tried 2026-12-14), so it shows what a draw asks for, the built
// palette, at the module's own seam; the test above shows every drawn colour is that palette's.
test('once the palette is built, asking for it again converts no colour; a background change builds again', () => {
  palette(REFERENCE)
  const before = conversions()

  for (let i = 0; i < 1000; i++) {
    palette(REFERENCE)
    palette('#0c0c0c')
  }

  expect(conversions() - before).toBe(0)

  palette('#002b36')
  expect(conversions() - before).toBeGreaterThan(0)
})

test('with NO_COLOR set, no row draws a colour', async ($, on) => {
  expect((await everyRow($, on, { NO_COLOR: '1' })).filter(c => c !== undefined)).toEqual([])
})

test("on #0C0C0C the palette gives today's dark colours, each channel within 1", () => {
  const p = palette('#0C0C0C')

  for (const [role, hex] of Object.entries(TODAY)) {
    const got = rgb(p[role as keyof typeof TODAY])
    const want = rgb(hex)
    expect([role, got.every((c, i) => Math.abs(c - (want[i] as number)) <= 1)]).toEqual([role, true])
  }
})
