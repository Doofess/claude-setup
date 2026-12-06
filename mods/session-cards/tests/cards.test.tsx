import { expect, mock, test, type TestBody } from 'claude-code/testing'

import type { PromptOrigin } from 'claude-code'

import { clock, promptText } from '../hooks/register'

const MESSAGE = (requestId: string, text: string, origin: PromptOrigin = { kind: 'composer' }) =>
  ({
    plugin: 'session-cards',
    surface: 'terminal',
    component: 'UserMessage',
    requestId,
    props: { text, origin, isExpanded: false },
  }) as const

// Nothing sits beneath the plugin: these hooks stand for the engine and the session's slash commands.
const engine = (on: Parameters<TestBody>[1], commands: string[] = []) => {
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('command.list', () => ({ value: commands.map(name => ({ name, description: '', source: 'builtin' as const })) }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
}

const HEADER = '\uf007  You prompted'

test('a prompt is an accent card headed You prompted and the time', async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 9, 23, 14, 32).getTime() })
  engine(on)

  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })

  const ui = await $.ui.mount(MESSAGE('m1', 'hello'))
  const box = await ui.find({ type: 'Box' })
  expect(box?.props.borderColor).toBe('claude')
  expect(box?.props.borderStyle).toBe('round')

  const head = await ui.find({ type: 'Text', text: /You prompted/ })
  expect(head?.text).toBe(`${HEADER} · ${clock(time.now())}`)
  expect(head?.text).toMatch(/ · \d\d:\d\d$/)
  expect(head?.props.bold).toBe(true)
  expect(head?.props.color).toBe('claude')

  expect((await ui.find({ type: 'Text', text: /^hello$/ }))?.props.color).toBeUndefined()
  await ui.unmount()
})

test('a prompt that starts with a path is a prompt card', async ($, on) => {
  // The engine draws a typed slash command's row itself, whatever a hook returns: only text it sends on as a prompt reaches here.
  mock.clock(on)
  engine(on)

  const ui = await $.ui.mount(MESSAGE('m1', '/tmp is full, why?'))
  expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe('claude')
  expect((await ui.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(HEADER)
  await ui.unmount()
})

test('a slash command row is a blue You ran card, a path is not', async ($, on) => {
  // Seen live after /compact: the engine draws the kept `/compact` row through UserMessage, where it read as an orange
  // prompt card with no time. A command is the permission blue of the command output cards.
  mock.clock(on)
  engine(on, ['compact'])

  for (const text of ['/compact', '/compact keep the plan']) {
    const ui = await $.ui.mount(MESSAGE('c1', text))
    expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe('permission')
    const head = await ui.find({ type: 'Text', text: /You ran/ })
    expect(head?.text).toBe(`  You ran ${text}`)
    expect(head?.props.color).toBe('permission')
    expect(head?.props.bold).toBe(true)
    expect(await ui.find({ type: 'Text', text: /You prompted/ })).toBeUndefined()
    await ui.unmount()
  }

  const path = await $.ui.mount(MESSAGE('p1', '/tmp is full, why?'))
  expect((await path.find({ type: 'Box' }))?.props.borderColor).toBe('claude')
  await path.unmount()
})

test("the session's command names are asked for once, and again only for a name they lack", async ($, on) => {
  let lists = 0
  const commands = ['compact']
  on('command.list', () => {
    lists++
    return { value: commands.map(name => ({ name, description: '', source: 'builtin' as const })) }
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

  for (const id of ['c1', 'c2', 'c1']) {
    const ui = await $.ui.mount(MESSAGE(id, '/compact'))
    expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe('permission')
    await ui.unmount()
  }
  expect(lists).toBe(1)

  // A command added since (a new skill) is found: a name the kept list lacks asks again.
  commands.push('fresh')
  const fresh = await $.ui.mount(MESSAGE('f1', '/fresh'))
  expect((await fresh.find({ type: 'Box' }))?.props.borderColor).toBe('permission')
  await fresh.unmount()
  expect(lists).toBe(2)
})

test('a path prompt asks for the command names once, and a new session forgets a removed command', async ($, on) => {
  let lists = 0
  const commands = ['compact']
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('command.list', () => {
    lists++
    return { value: commands.map(name => ({ name, description: '', source: 'builtin' as const })) }
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

  // A name already found not to be a command is not asked about again on each redraw.
  for (const id of ['p1', 'p1', 'p2']) {
    const ui = await $.ui.mount(MESSAGE(id, '/tmp is full, why?'))
    expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe('claude')
    await ui.unmount()
  }
  expect(lists).toBe(1)

  const card = await $.ui.mount(MESSAGE('c1', '/compact'))
  expect((await card.find({ type: 'Box' }))?.props.borderColor).toBe('permission')
  await card.unmount()
  expect(lists).toBe(1)

  // The command goes (a plugin turned off), and a session starts (/clear, /resume): the names are asked for again.
  commands.length = 0
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const gone = await $.ui.mount(MESSAGE('c2', '/compact'))
  expect((await gone.find({ type: 'Box' }))?.props.borderColor).toBe('claude')
  await gone.unmount()
  expect(lists).toBe(2)
})

test('a row with no recorded time has no clock', async ($, on) => {
  mock.clock(on)
  engine(on)

  const ui = await $.ui.mount(MESSAGE('m1', 'from before the mod loaded'))
  expect((await ui.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(HEADER)
  await ui.unmount()
})

test('test_repeated_prompt_keeps_both_times', async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 9, 23, 9, 5).getTime() })
  engine(on)

  const first = time.now()
  await $.prompt.submit({ text: 'x', wait: false, origin: { kind: 'composer' } })
  await time.advance(90 * 60 * 1000)
  const second = time.now()
  await $.prompt.submit({ text: 'x', wait: false, origin: { kind: 'composer' } })
  expect(clock(first)).not.toBe(clock(second))

  const one = await $.ui.mount(MESSAGE('m1', 'x'))
  const two = await $.ui.mount(MESSAGE('m2', 'x'))
  const head = async (ui: typeof one) => (await ui.find({ type: 'Text', text: /You prompted/ }))?.text

  expect(await head(one)).toBe(`${HEADER} · ${clock(first)}`)
  expect(await head(two)).toBe(`${HEADER} · ${clock(second)}`)

  // Drawing the first row again must not claim the next time.
  await one.unmount()
  const again = await $.ui.mount(MESSAGE('m1', 'x'))
  expect(await head(again)).toBe(`${HEADER} · ${clock(first)}`)
  await two.unmount()
  await again.unmount()
})

test("a row whose claim went past the cap never takes a newer row's time when it redraws", { timeoutMs: 60_000 }, async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 11, 6, 9, 5).getTime() })
  engine(on)

  await $.prompt.submit({ text: 'again', wait: false, origin: { kind: 'composer' } })
  const old = await $.ui.mount(MESSAGE('old', 'again'))
  await old.unmount()

  // A thousand and more rows drawn since push the old row's claim past the cap.
  for (let i = 0; i < 1100; i++) {
    const row = await $.ui.mount(MESSAGE(`r${i}`, `p${i}`))
    await row.unmount()
  }

  await time.advance(3 * 60 * 60 * 1000)
  const later = time.now()
  await $.prompt.submit({ text: 'again', wait: false, origin: { kind: 'composer' } })

  const head = async (ui: { find: (q: { type: 'Text'; text: RegExp }) => Promise<{ text: string } | undefined> }) =>
    (await ui.find({ type: 'Text', text: /You prompted/ }))?.text
  const redrawn = await $.ui.mount(MESSAGE('old', 'again'))
  expect(await head(redrawn)).not.toBe(`${HEADER} · ${clock(later)}`)
  await redrawn.unmount()

  const newest = await $.ui.mount(MESSAGE('new', 'again'))
  expect(await head(newest)).toBe(`${HEADER} · ${clock(later)}`)
  await newest.unmount()
})

test('only a prompt typed in the composer gives a card its time', async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 11, 6, 9, 5).getTime() })
  engine(on)

  // The same text sent by another origin first (a queued command, a notification) takes no time from the card.
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'task-notification' } } as never)
  await time.advance(60 * 60 * 1000)
  const typed = time.now()
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })

  const ui = await $.ui.mount(MESSAGE('m1', 'go on'))
  expect((await ui.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(`${HEADER} · ${clock(typed)}`)
  await ui.unmount()
})

test('test_paste_wrapper_lines_are_hidden', () => {
  expect(promptText('see:\n<pasted_content id="a1">\nline\n</pasted_content id="a1">\nthanks')).toBe('see:\nline\nthanks')
  expect(promptText('plain')).toBe('plain')
})

test('the body shows the text without the wrapper lines', async ($, on) => {
  mock.clock(on)
  engine(on)

  const ui = await $.ui.mount(MESSAGE('m1', 'see:\n<pasted_content id="a1">\nline\n</pasted_content id="a1">\nthanks'))
  expect((await ui.find({ type: 'Text', text: /thanks/ }))?.text).toBe('see:\nline\nthanks')
  await ui.unmount()
})

test('clock is 24-hour local HH:MM', () => {
  expect(clock(new Date(2026, 9, 23, 14, 32).getTime())).toBe('14:32')
  expect(clock(new Date(2026, 9, 23, 0, 7).getTime())).toBe('00:07')
})

test("other origins and other surfaces are the engine's", async ($, on) => {
  mock.clock(on)
  engine(on)

  const note = await $.ui.mount(MESSAGE('n1', 'task done', { kind: 'task-notification' }))
  expect((await note.find({ type: 'Text', text: /engine/ }))?.text).toBe('engine')
  expect(await note.find({ type: 'Text', text: /You prompted/ })).toBeUndefined()
  await note.unmount()

  const desktop = await $.ui.mount({ ...MESSAGE('d1', 'hello'), surface: 'desktop' })
  expect((await desktop.find({ type: 'Text', text: /engine/ }))?.text).toBe('engine')
  expect(await desktop.find({ type: 'Text', text: /You prompted/ })).toBeUndefined()
  await desktop.unmount()
})

const COMMAND = (props: object = {}) =>
  ({
    plugin: 'session-cards',
    surface: 'terminal',
    component: 'CommandOutput',
    requestId: 'c1',
    props: { command: 'review', args: 'ultra', text: 'done', isErrored: false, ...props },
  }) as const

test('a slash command is a violet card headed by the command and its arguments', async ($, on) => {
  engine(on)

  const ui = await $.ui.mount(COMMAND())
  const box = await ui.find({ type: 'Box' })
  expect(box?.props.borderColor).toBe('permission')
  expect(box?.props.borderStyle).toBe('round')

  const head = await ui.find({ type: 'Text', text: /review/ })
  expect(head?.text).toBe('  /review ultra')
  expect(head?.props.bold).toBe(true)
  expect(head?.props.color).toBe('permission')

  // The engine's own output sits inside the card.
  expect((await ui.find({ type: 'Text', text: /^engine$/ }))?.text).toBe('engine')
  await ui.unmount()
})

test('a command with no arguments has no trailing space', async ($, on) => {
  engine(on)

  const ui = await $.ui.mount(COMMAND({ command: 'compact', args: '' }))
  expect((await ui.find({ type: 'Text', text: /compact/ }))?.text).toBe('  /compact')
  await ui.unmount()
})

test('an errored command is bordered in error', async ($, on) => {
  engine(on)

  const ui = await $.ui.mount(COMMAND({ isErrored: true }))
  expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe('error')
  expect((await ui.find({ type: 'Text', text: /review/ }))?.props.color).toBe('error')
  await ui.unmount()
})

test('a command the engine drew empty stays empty', async ($, on) => {
  on('ui.render', ($, e) => {
    const { Box } = $.ui.resolve(e)

    return <Box />
  })

  const ui = await $.ui.mount(COMMAND())
  expect((await ui.find({ type: 'Box' }))?.props.borderStyle).toBeUndefined()
  expect(await ui.find({ type: 'Text', text: /review/ })).toBeUndefined()
  await ui.unmount()
})
