import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { conversions, palette, REFERENCE } from '../hooks/register'
import { ICONS } from './engine'

const rgb = (hex: string) => [1, 3, 5].map(i => Number.parseInt(hex.slice(i, i + 2), 16))

/**
 * The card colours on this PC's dark setup before the mod's themes were retired (#339): the `custom:clear` theme,
 * Claude Code's dark base with `background` set to #F2F2F2. The dark base's colours were read from the 2.1.337 binary (agents.test.tsx's
 * PALETTES); each string is still in the 2.1.346 binary (`rg -a -b -F`): rgb(255,255,255) at 117711400,
 * rgb(215,119,87) at 117461125, rgb(78,186,101) at 117831811, rgb(255,107,128) at 117600248, rgb(255,193,7) at
 * 117391632, rgb(177,185,249) at 117596737, rgb(72,150,140) at 117705299, rgb(175,135,255) at 117147758,
 * rgb(71,130,200) at 117795729. Dimmed text is the theme's `inactive`, rgb(153,153,153), whatever colour it is given:
 * measured in a demo window on 2.1.346 (agent-wiki shared/notes/claude-code/2026-12-14-dimcolor-what-reaches-terminal.md).
 */
const TODAY = {
  text: '#ffffff', // text
  dim: '#999999', // dimColor, drawn as inactive: the turn-end line's verb, the hint, the shell count, neon's dim frame
  claude: '#d77757', // claude: Opus, the prompt card, the turn-end star
  success: '#4eba65', // success: low effort, `done` on the turn-end line
  error: '#ff6b80', // error: high effort, max's bolt, a failed row
  warning: '#ffc107', // warning: medium effort, max's letters, the PR badge's mark
  permission: '#b1b9f9', // permission: tool and agent verbs, the command cards
  planMode: '#48968c', // planMode: Haiku
  autoAccept: '#af87ff', // autoAccept: xhigh
  ide: '#4782c8', // ide: Sonnet
  pill: '#f2f2f2', // background, as the retired custom:clear set it: the background-tasks pill
  // statusbar.py's 24-bit effect colours (#322, Q82): xhigh's shimmer light, max's rainbow, Fable's gold gradient.
  autoAcceptShimmer: '#d0b4ff',
  rainbowRed: '#eb5f57',
  rainbowOrange: '#f58b57',
  rainbowYellow: '#fac35f',
  rainbowGreen: '#91c882',
  fableGold1: '#ffd700',
  fableGold3: '#ffb200',
  fableGold5: '#ff8c00',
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

/**
 * The palette's colours drawn on the terminal background: all but a chip's (#348), whose white is read on its fill and
 * which no background changes (the chip test below).
 */
const onBackground = (background: string) => Object.entries(palette(background)).filter(([role]) => !role.startsWith('chip'))

test('on each other background every colour reads at 4.5:1 or more', () => {
  for (const background of OTHERS) {
    for (const [role, hex] of onBackground(background)) {
      expect([background, role, contrast(hex, background) >= 4.5]).toEqual([background, role, true])
    }
  }
})

const LIGHT = ['#fdf6e3', '#f6f5f3', '#ffffff'] as const

/** The roles with a hue, which words and marks are drawn in; text, dim and the pill are greys. */
const HUES = ['claude', 'success', 'error', 'warning', 'permission', 'planMode', 'autoAccept', 'ide', 'fable'] as const

test('on a light background a coloured word reads at the lowest contrast of 7:1 or more, to keep its colour', () => {
  // #321, the owner's Q74: readable but colourful, not the dark side's contrast (warning's 12:1 made a near-black brown).
  for (const background of LIGHT) {
    const p = palette(background)

    for (const role of HUES) {
      const c = contrast(p[role], background)
      expect([background, role, c >= 7 && c < 7.5 ? 'lowest' : c]).toEqual([background, role, 'lowest'])
    }
  }
})

test('a mark (an icon, a card border) reads at the lowest contrast of 4.5:1 or more on a light background, as its word on dark', () => {
  // #321, the owner's Q74: decorations at 4.5:1, words at 7:1, each keeping as much colour as that allows.
  for (const background of LIGHT) {
    const p = palette(background)

    for (const role of HUES) {
      const c = contrast(p[`${role}Mark`], background)
      expect([background, role, c >= 4.5 && c < 4.9 ? 'lowest' : c]).toEqual([background, role, 'lowest'])
    }
  }

  const dark = palette(REFERENCE)
  expect(HUES.filter(role => dark[`${role}Mark`] !== dark[role])).toEqual([])
})

test('the colours flip from lighter to darker at OKLCH lightness 0.5, but where darker cannot read', () => {
  // OKLab lightness (Ottosson's matrices, worked in Python): #636363 0.4997, #646464 0.5032, #767676 0.5658. On
  // #646464 black reads at 3.55:1 and white at 5.92:1, so the colours stay lighter (#321, the owner's Q75); on
  // #767676 black reads at 4.62:1, and from 0.5 the darker side is the one taken.
  const cases = [['#636363', true], ['#646464', true], ['#767676', false], ['#0C0C0C', true], ['#f6f5f3', false]] as const

  for (const [background, lighter] of cases) {
    for (const [role, hex] of onBackground(background)) {
      expect([background, role, luminance(hex) > luminance(background)]).toEqual([background, role, lighter])
      expect([background, role, contrast(hex, background) >= 4.5]).toEqual([background, role, true])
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

    // The words, and the marks beside them (the robot before a model, the bolt before a level; Mythos's is text's).
    for (const tier of ['', 'Mark']) {
      const of = (role: string) => p[(role === 'text' ? role : `${role}${tier}`) as keyof typeof p]

      for (const [a, b] of pairs) {
        const d = distance(of(a), of(b))
        expect([background, tier, a, b, d >= apart ? 'apart' : d]).toEqual([background, tier, a, b, 'apart'])
      }
    }
  }
})

/**
 * The colours an agent's definition may set (`color:`, Claude Code's docs on subagents and the eight
 * `<colour>_FOR_SUBAGENTS_ONLY` theme keys in the 2.1.346 binary, rg -a -b at 106525376: agent-wiki
 * shared/notes/claude-code/2026-12-14-agent-color-frontmatter.md), each with its palette key and the hue (OKLCH,
 * degrees) of the CSS colour of that name, worked from sRGB by Ottosson's matrices as `oklab` here does.
 */
const AGENT_COLOURS = [
  ['red', 'agentRed', 29.23], // #ff0000
  ['blue', 'agentBlue', 264.05], // #0000ff
  ['green', 'agentGreen', 142.5], // #008000
  ['yellow', 'agentYellow', 109.77], // #ffff00
  ['purple', 'agentPurple', 328.36], // #800080
  ['orange', 'agentOrange', 70.67], // #ffa500
  ['pink', 'agentPink', 7.09], // #ffc0cb
  ['cyan', 'agentCyan', 194.77], // #00ffff
] as const

const hueOf = (hex: string) => {
  const [, a, b] = oklab(hex) as [number, number, number]
  return ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360
}

test("each colour an agent's definition may set has a shade of its own: readable, near its name's hue, apart from its row's colours", () => {
  // #331: an agent's name sits on its row beside the verb (permission), the model's robot and name and the effort's
  // bolt and level, so its shade keeps APART from each of those, word and mark; on a light background it takes the
  // lowest contrast of 7:1 or more that does (#321's word target), on the dark reference 4.5:1 or more.
  for (const background of [REFERENCE, '#f6f5f3', '#ffffff']) {
    const p = palette(background) as Record<string, string>
    const light = background !== REFERENCE
    const beside = ['permission', ...MODEL_ROLES, ...EFFORT_ROLES].flatMap(role => (role === 'text' ? [p.text] : [p[role], p[`${role}Mark`]]))

    for (const [name, key, hue] of AGENT_COLOURS) {
      const hex = p[key] as string
      const c = contrast(hex, background)
      const nearest = Math.min(...beside.map(other => distance(hex, other as string)))
      const off = Math.abs(((hueOf(hex) - hue + 540) % 360) - 180)

      expect([background, name, c >= (light ? 7 : 4.5), nearest >= APART, off <= 25]).toEqual([background, name, true, true, true])

      if (light) {
        // The lowest: 7:1 itself, or as little past it as stands apart.
        expect([background, name, c < 7.5 || nearest < APART + 0.01]).toEqual([background, name, true])
      }
    }
  }
})

test("each agent colour has one chip fill on every background: its shade on dark, darkened only as far as white reads on it at 4.5:1", () => {
  // #348, the owner's Q158: the agent's name in white on a block of its colour, the same block on dark and light
  // terminals, so blue stays a blue block and yellow becomes a darker gold.
  const dark = palette(REFERENCE) as Record<string, string>

  for (const [name, key] of AGENT_COLOURS) {
    const chip = `chip${name[0]?.toUpperCase()}${name.slice(1)}`
    const fill = dark[chip] as string
    const shade = dark[key] as string
    const c = contrast('#ffffff', fill)
    const off = Math.abs(((hueOf(fill) - hueOf(shade) + 540) % 360) - 180)

    // Readable, and no darker than that: the shade itself reads below 4.5:1 with white (4.34 at most).
    expect([name, c >= 4.5 && c < 4.6 ? 'lowest' : c, luminance(fill) < luminance(shade), off <= 3 ? 'hue' : off]).toEqual([name, 'lowest', true, 'hue'])

    for (const background of [...OTHERS, '#636363']) {
      expect([name, background, palette(background)[chip as keyof ReturnType<typeof palette>]]).toEqual([name, background, fill])
    }
  }

  for (const background of [REFERENCE, ...OTHERS]) {
    expect([background, palette(background).chipText]).toEqual([background, '#ffffff'])
  }
})

type Raise = Parameters<TestBody>[0]
type On = Parameters<TestBody>[1]
type Drawn = { findAll: (q: { type: 'Text' | 'Box' }) => Promise<{ props: Record<string, unknown> }[]>; unmount: () => Promise<void> }

const MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5', 'claude-fable-5-1', 'claude-mythos-1'] as const
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'] as const

/**
 * Draws a row of every kind the mod draws: a turn-end line with a shell still running, a prompt card, a You ran card,
 * command cards, tool rows in each state, an Agent row for each model at each effort, running and done, and hint lines
 * with the PR badge and the pill (the status bar's own colours are bar.test.tsx's). Each row's colours (`color`, `borderColor`,
 * `backgroundColor`, and `dimColor` as the word `dimColor`) go to `colours`. The events and props are in the shapes the d.ts (2.1.346) gives:
 * `AgentSpawnInput` (588), `AgentSpawnResult` (777), `TurnStepInput` (22045), `TurnCompleteInput` (21919), and the
 * render props of `UserMessage` (15170), `ToolUse` (15315), `CommandOutput` (15488), `TurnDuration` (15596) and
 * `PromptHint` (15743).
 */
async function everyRow($: Raise, on: On, env: Record<string, string> = {}): Promise<unknown[]> {
  const colours: unknown[] = []
  let model: string = MODELS[0]
  mock.clock(on)
  mock.env(on, { HOME: 'C:/Users/me', ...ICONS, ...env })
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('session.id', () => ({ value: 's1' }))
  // The user's agent folder holds the worker's definition, which sets its colour (#331): its rows draw its name on its chip (#348).
  // `fs.list` answers FsEntry rows (d.ts 2.1.346 at 7627), `fs.read` the text, or rejects for a file that is not there.
  const WORKER = 'C:/Users/me/.claude/agents/worker.md'
  on('fs.list', (_, e) => {
    if (e.path.replace(/\\/g, '/') !== 'C:/Users/me/.claude/agents') {
      throw new Error('ENOENT')
    }

    return { value: [{ name: 'worker.md', kind: 'file' as const, size: 60, mtimeMs: 0, isLink: false }] }
  })
  on('fs.read', (_, e) => {
    if (e.path.replace(/\\/g, '/') !== WORKER) {
      throw new Error('ENOENT')
    }

    return { value: '---\nname: worker\ndescription: Does it\ncolor: cyan\n---\n\nYou are the worker.\n' }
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
      // The engine's dim is a colour too, its theme's `inactive`, drawn over any colour given (2.1.346, observed).
      colours.push(node.props.dimColor === true ? 'dimColor' : undefined)
    }

    await ui.unmount()
  }
  const terminal = { plugin: 'better-tui', surface: 'terminal' } as const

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
  const drawn = (await everyRow($, on)).filter(c => c !== undefined)

  expect(drawn.length).toBeGreaterThan(100)
  expect([...new Set(drawn)].filter(c => !ink.has(c as string))).toEqual([])
  expect(drawn).toContain(palette(REFERENCE).chipCyan)
  expect(drawn).toContain(palette(REFERENCE).chipText)
})

// The counter is this file's copy of the module's: the harness loads the mod's hooks apart from the test's imports
// (a draw's conversions in the harness never reach it, tried 2026-12-14), so it shows what a draw asks for, the built
// palette, at the module's own seam; the test above shows every drawn colour is that palette's.
test("on the terminal background TERMINAL_BACKGROUND gives, every colour a row draws is that background's palette", async ($, on) => {
  const ink = new Set(Object.values(palette('#f6f5f3')))
  const drawn = (await everyRow($, on, { TERMINAL_BACKGROUND: '#F6F5F3' })).filter(c => c !== undefined)

  expect(drawn.length).toBeGreaterThan(100)
  expect([...new Set(drawn)].filter(c => !ink.has(c as string))).toEqual([])
  expect(drawn).toContain(palette('#f6f5f3').chipCyan)
  expect(drawn).toContain(palette('#f6f5f3').chipText)
})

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
