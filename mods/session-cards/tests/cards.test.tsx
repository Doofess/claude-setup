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
    expect(head?.text).toBe(`\u{F120}  You ran ${text}`)
    expect(head?.props.color).toBe('permission')
    expect(head?.props.bold).toBe(true)
    expect(await ui.find({ type: 'Text', text: /You prompted/ })).toBeUndefined()
    await ui.unmount()
  }

  const path = await $.ui.mount(MESSAGE('p1', '/tmp is full, why?'))
  expect((await path.find({ type: 'Box' }))?.props.borderColor).toBe('claude')
  await path.unmount()
})

test('the command names are asked for at most once a turn, and afresh after each turn ends', async ($, on) => {
  let lists = 0
  const commands = ['compact']
  on('turn.complete', () => ({ text: '' }))
  on('command.list', () => {
    lists++
    return { value: commands.map(name => ({ name, description: '', source: 'builtin' as const })) }
  })
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
  const card = async (id: string, text: string) => {
    const ui = await $.ui.mount(MESSAGE(id, text))
    const colour = (await ui.find({ type: 'Box' }))?.props.borderColor
    await ui.unmount()

    return colour
  }
  const endTurn = () => $.turn.complete({ answer: 'done', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer' })

  // Commands, redrawn, and a path (`/tmp`), redrawn: one list for the whole turn.
  for (const id of ['c1', 'c2', 'c1']) {
    expect(await card(id, '/compact')).toBe('permission')
  }
  for (const id of ['p1', 'p1', 'p2']) {
    expect(await card(id, '/tmp is full, why?')).toBe('claude')
  }
  expect(lists).toBe(1)

  // A command added mid-turn (a new skill) is found once the turn ends: then the names are asked for again.
  commands.push('fresh')
  expect(await card('f1', '/fresh')).toBe('claude')
  expect(lists).toBe(1)
  await endTurn()
  expect(await card('f1', '/fresh')).toBe('permission')
  expect(lists).toBe(2)

  // A command that goes (a plugin turned off; /clear, /resume and /branch start no session.start) is a prompt card
  // after the next turn's end.
  commands.splice(0, commands.length)
  await endTurn()
  expect(await card('c3', '/compact')).toBe('claude')
  expect(lists).toBe(3)
})

test('the command names are asked for afresh after a slash command runs, with no turn between', async ($, on) => {
  const commands = ['compact']
  on('command.list', () => ({ value: commands.map(name => ({ name, description: '', source: 'builtin' as const })) }))
  // Every slash command raises command.run, the engine's own too ("Core is the engine's command", d.ts 2.1.346).
  on('command.run', () => ({ text: '' }) as never)
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
  const card = async (id: string, text: string) => {
    const ui = await $.ui.mount(MESSAGE(id, text))
    const colour = (await ui.find({ type: 'Box' }))?.props.borderColor
    await ui.unmount()

    return colour
  }

  expect(await card('c1', '/compact')).toBe('permission')

  // /plugin, /reload-plugins or /clear change the commands and end no turn: the next row reads the new list.
  commands.splice(0, commands.length, 'fresh')
  await $.command.run({ command: 'reload-plugins' } as never)
  expect(await card('c1', '/compact')).toBe('claude')
  expect(await card('f1', '/fresh')).toBe('permission')
})

test("a prompt never takes the time of another of its length whose 32-bit FNV-1a hash is the same", async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 11, 14, 9, 0).getTime() })
  engine(on)

  // Both hash to 0xe20e47d2 under 32-bit FNV-1a, and both are nine letters long.
  await $.prompt.submit({ text: 'declinate', wait: false, origin: { kind: 'composer' } })
  const declinate = time.now()
  await time.advance(5 * 60_000)

  const other = await $.ui.mount(MESSAGE('m1', 'macallums'))
  expect((await other.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(HEADER)
  await other.unmount()

  const own = await $.ui.mount(MESSAGE('m2', 'declinate'))
  expect((await own.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(`${HEADER} · ${clock(declinate)}`)
  await own.unmount()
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

test('300 rows of one text drawn with no claims (as after a hot reload) pair with their own kept times', { timeoutMs: 60_000 }, async ($, on) => {
  const start = new Date(2026, 11, 6, 8, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)

  // The store keeps the last 200; the module has claimed no row yet, as after a reload, when the whole transcript
  // is drawn again from its first row.
  for (let i = 0; i < 300; i++) {
    await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
    await time.advance(60_000)
  }

  const head = async (id: string) => {
    const ui = await $.ui.mount(MESSAGE(id, 'go on'))
    const text = (await ui.find({ type: 'Text', text: /You prompted/ }))?.text
    await ui.unmount()

    return text
  }
  const heads: (string | undefined)[] = []
  for (let i = 0; i < 300; i++) {
    heads.push(await head(`r${i}`))
  }

  // The first 100 rows' times dropped out: no time, rather than a later row's. The rest are their own.
  expect(heads[0]).toBe(HEADER)
  expect(heads[99]).toBe(HEADER)
  expect(heads[100]).toBe(`${HEADER} · ${clock(start + 100 * 60_000)}`)
  expect(heads[299]).toBe(`${HEADER} · ${clock(start + 299 * 60_000)}`)
})

test('a row with no submitted prompt behind it (claude --continue, an older store) leaves the next one its time', async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 11, 6, 9, 5).getTime() })
  engine(on)
  // What the mod kept before this store, { text: times }, until the mod writes its own: that store starts over.
  let older = true
  on('state.get', (_, e, next) => (older && e.key === 'promptTimes' ? ({ value: { 'go on': [time.now() - 60_000] } } as never) : next(e)))
  on('state.set', (_, e, next) => {
    older &&= e.key !== 'promptTimes'

    return next(e)
  })

  // The earlier session's row is drawn first, with nothing submitted behind it: no time.
  const old = await $.ui.mount(MESSAGE('old', 'go on'))
  expect((await old.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(HEADER)
  await old.unmount()

  // The person types the same text again: its row has its time.
  await time.advance(60_000)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  const typed = await $.ui.mount(MESSAGE('new', 'go on'))
  expect((await typed.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(`${HEADER} · ${clock(time.now())}`)
  await typed.unmount()
})

test("a text whose count was evicted starts again with its rows' count", { timeoutMs: 60_000 }, async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 11, 6, 9, 5).getTime() })
  engine(on)
  const draw = async (id: string, text: string) => {
    const ui = await $.ui.mount(MESSAGE(id, text))
    const head = (await ui.find({ type: 'Text', text: /You prompted/ }))?.text
    await ui.unmount()

    return head
  }

  await $.prompt.submit({ text: 'again', wait: false, origin: { kind: 'composer' } })
  await draw('a0', 'again')

  // A thousand and more other texts, each drawn: 'again' is the least recently used, its count evicted.
  for (let i = 0; i < 1100; i++) {
    await $.prompt.submit({ text: `p${i}`, wait: false, origin: { kind: 'composer' } })
    await draw(`r${i}`, `p${i}`)
  }

  await time.advance(60_000)
  await $.prompt.submit({ text: 'again', wait: false, origin: { kind: 'composer' } })
  expect(await draw('a1', 'again')).toBe(`${HEADER} · ${clock(time.now())}`)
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
  expect(head?.text).toBe('\u{F120}  /review ultra')
  expect(head?.props.bold).toBe(true)
  expect(head?.props.color).toBe('permission')

  // The engine's own output sits inside the card.
  expect((await ui.find({ type: 'Text', text: /^engine$/ }))?.text).toBe('engine')
  await ui.unmount()
})

test('a command with no arguments has no trailing space', async ($, on) => {
  engine(on)

  const ui = await $.ui.mount(COMMAND({ command: 'compact', args: '' }))
  expect((await ui.find({ type: 'Text', text: /compact/ }))?.text).toBe('\u{F120}  /compact')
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
