import { expect, mock, test, type TestBody } from 'claude-code/testing'

import type { PromptOrigin } from 'claude-code'

import { clock, palette, promptText, REFERENCE } from '../hooks/register'

/** The cards' colours: the palette on the dark reference background, which a session that finds no other draws on. */
const INK = palette(REFERENCE)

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
  expect(box?.props.borderColor).toBe(INK.claudeMark)
  expect(box?.props.borderStyle).toBe('round')

  const head = await ui.find({ type: 'Text', text: /You prompted/ })
  expect(head?.text).toBe(`${HEADER} · ${clock(time.now())}`)
  expect(head?.text).toMatch(/ · \d\d:\d\d$/)
  expect(head?.props.bold).toBe(true)
  expect(head?.props.color).toBe(INK.claude)

  expect((await ui.find({ type: 'Text', text: /^hello$/ }))?.props.color).toBeUndefined()
  await ui.unmount()
})

test('a prompt that starts with a path is a prompt card', async ($, on) => {
  // The engine draws a typed slash command's row itself, whatever a hook returns: only text it sends on as a prompt reaches here.
  mock.clock(on)
  engine(on)

  const ui = await $.ui.mount(MESSAGE('m1', '/tmp is full, why?'))
  expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe(INK.claudeMark)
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
    expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe(INK.permissionMark)
    const head = await ui.find({ type: 'Text', text: /You ran/ })
    expect(head?.text).toBe(`\u{F120}  You ran ${text}`)
    expect(head?.props.color).toBe(INK.permission)
    expect(head?.props.bold).toBe(true)
    expect(await ui.find({ type: 'Text', text: /You prompted/ })).toBeUndefined()
    await ui.unmount()
  }

  const path = await $.ui.mount(MESSAGE('p1', '/tmp is full, why?'))
  expect((await path.find({ type: 'Box' }))?.props.borderColor).toBe(INK.claudeMark)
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
    expect(await card(id, '/compact')).toBe(INK.permissionMark)
  }
  for (const id of ['p1', 'p1', 'p2']) {
    expect(await card(id, '/tmp is full, why?')).toBe(INK.claudeMark)
  }
  expect(lists).toBe(1)

  // A command added mid-turn (a new skill) is found once the turn ends: then the names are asked for again.
  commands.push('fresh')
  expect(await card('f1', '/fresh')).toBe(INK.claudeMark)
  expect(lists).toBe(1)
  await endTurn()
  expect(await card('f1', '/fresh')).toBe(INK.permissionMark)
  expect(lists).toBe(2)

  // A command that goes (a plugin turned off; /clear, /resume and /branch start no session.start) is a prompt card
  // after the next turn's end.
  commands.splice(0, commands.length)
  await endTurn()
  expect(await card('c3', '/compact')).toBe(INK.claudeMark)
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

  expect(await card('c1', '/compact')).toBe(INK.permissionMark)

  // /plugin, /reload-plugins or /clear change the commands and end no turn: the next row reads the new list.
  commands.splice(0, commands.length, 'fresh')
  await $.command.run({ command: 'reload-plugins' } as never)
  expect(await card('c1', '/compact')).toBe(INK.claudeMark)
  expect(await card('f1', '/fresh')).toBe(INK.permissionMark)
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

test("a prompt a hook refused takes no number: the next one of its text keeps its own time", async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 11, 14, 9, 0).getTime() })
  // What `next(e)` resolves to for a refused prompt: `{ drop: reason }` (d.ts 2.1.346, `PromptSubmitResult`).
  let refuse = true
  on('prompt.submit', (_, e) => (refuse ? ({ drop: 'blocked' } as never) : { text: e.text }))
  on('command.list', () => ({ value: [] }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

  await $.prompt.submit({ text: 'deploy', wait: false, origin: { kind: 'composer' } })
  await time.advance(5 * 60_000)
  refuse = false
  await $.prompt.submit({ text: 'deploy', wait: false, origin: { kind: 'composer' } })
  const sent = time.now()

  const ui = await $.ui.mount(MESSAGE('m1', 'deploy'))
  expect((await ui.find({ type: 'Text', text: /You prompted/ }))?.text).toBe(`${HEADER} · ${clock(sent)}`)
  await ui.unmount()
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

/**
 * The engine with a transcript behind it. Each prompt that enters is stored as a user message, then answered; a row's
 * `requestId` is its message's uuid (engine-scout, 2.1.346: agent-wiki `shared/notes/claude-code/
 * 2026-12-14-stop-background-tasks-and-row-ids.md`), and a fresh prompt's row first draws as `placeholder`.
 * `$.session.messages` answers as the d.ts says (2.1.346, `messages: SessionMessagesCall`): the newest `last`, or the
 * oldest 4096 `after` a row's uuid, each with its `uuid` on such a ranged read; `{ deny }` for an `after` that is gone.
 */
const transcribed = (on: Parameters<TestBody>[1]) => {
  const rows: { role: 'user' | 'assistant' | 'attachment'; text: string; toolUses: never[]; uuid: string }[] = []
  let ids = 0
  const add = (role: 'user' | 'assistant' | 'attachment', text: string) => {
    const uuid = `${role.charAt(0)}${ids++}`
    rows.push({ role, text, toolUses: [], uuid })

    return uuid
  }
  const uuids: string[] = []
  // /clear binds a new session id (observed on 2.1.346, same note).
  let session = 1
  on('session.id', () => ({ value: `s${session}` }))

  // A prompt typed over a running turn (`turnId` set, d.ts 2.1.346 `PromptSubmitInput.turnId`) without asking to wait
  // its turn is delivered into that turn: the engine's own framing ("a prompt or notification delivered into a running
  // turn are the engine's too", `PromptAttachmentOrigin`), filed as a `queued_command` attachment (`SessionAppendMessage
  // .name`), which `$.session.messages` does not list ("one SessionMessage per user or assistant message"). Its row
  // still draws as the person's prompt, under the attachment's uuid. One that waits starts a turn of its own.
  on('prompt.submit', (_, e) => {
    if (e.turnId !== undefined && !e.wait) {
      uuids.push(add('attachment', e.text))
    } else {
      uuids.push(add('user', e.text))
      add('assistant', 'ok')
    }

    return { text: e.text }
  })
  on('session.messages', (_, e) => {
    const args = e as { last?: number; after?: string }
    const messages = rows.filter(r => r.role !== 'attachment')

    if (args.after !== undefined) {
      const at = messages.findIndex(r => r.uuid === args.after)

      return { value: at < 0 ? { deny: `no row ${args.after}` } : messages.slice(at + 1, at + 1 + 4096) } as never
    }

    return { value: messages.slice(-(args.last ?? 4096)) } as never
  })
  on('command.list', () => ({ value: [] }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })

  return {
    /** The uuid of each prompt that entered, in order. */
    uuids,
    /** A row of an earlier session (`claude --continue`) or one no hook of this mod saw submitted. */
    old: (text: string) => add('user', text),
    /** `/clear`: a new, empty transcript. */
    clear: () => {
      rows.splice(0, rows.length)
      session++
    },
  }
}

const headOf = async ($: Parameters<TestBody>[0], id: string, text: string) => {
  const ui = await $.ui.mount(MESSAGE(id, text))
  const head = (await ui.find({ type: 'Text', text: /You prompted/ }))?.text
  await ui.unmount()

  return head
}

// The owner's case: the turn before had ended `Waiting for 1 background agent to finish`, which keeps it running (the
// engine ends a turn once its background agents finish), so the prompt typed then is delivered into that turn.
test('a prompt typed while a background agent keeps the turn running shows its time', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  await $.prompt.submit({ text: 'first', wait: false, origin: { kind: 'composer' } })
  await time.advance(60_000)
  await $.prompt.submit({ text: 'and this', wait: false, turnId: 't1', origin: { kind: 'composer' } })

  const [first, delivered] = engine.uuids as [string, string]
  expect(await headOf($, first, 'first')).toBe(`${HEADER} · ${clock(start)}`)
  expect(await headOf($, delivered, 'and this')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test('a delivered prompt and a later prompt of the same text each keep their own time', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  await $.prompt.submit({ text: 'go on', wait: false, turnId: 't1', origin: { kind: 'composer' } })
  await time.advance(60_000)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })

  const [delivered, own] = engine.uuids as [string, string]
  // Drawn newest first, as lazy fullscreen drawing may.
  expect(await headOf($, own, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, delivered, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
})

test('a prompt typed mid-turn that waits its turn has a row of its own, and its time', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  await time.advance(60_000)
  await $.prompt.submit({ text: 'go on', wait: true, turnId: 't1', origin: { kind: 'composer' } })

  const [first, waited] = engine.uuids as [string, string]
  expect(await headOf($, waited, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, first, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
})

test('rows of one text drawn out of order each take their own time, by their place in the transcript', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  for (let i = 0; i < 3; i++) {
    await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
    await time.advance(60_000)
  }

  // Lazy fullscreen drawing, or a hot reload, draws the newest row first.
  const [first, second, third] = engine.uuids as [string, string, string]
  expect(await headOf($, third, 'go on')).toBe(`${HEADER} · ${clock(start + 2 * 60_000)}`)
  expect(await headOf($, first, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
  expect(await headOf($, second, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test('a fresh prompt drawn as the placeholder shows its time and claims nothing, its stored row keeps it', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })
  expect(await headOf($, 'placeholder', 'hello')).toBe(`${HEADER} · ${clock(start)}`)
  await time.advance(60_000)
  await $.prompt.submit({ text: 'world', wait: false, origin: { kind: 'composer' } })
  expect(await headOf($, 'placeholder', 'world')).toBe(`${HEADER} · ${clock(start + 60_000)}`)

  const [hello, world] = engine.uuids as [string, string]
  expect(await headOf($, hello, 'hello')).toBe(`${HEADER} · ${clock(start)}`)
  expect(await headOf($, world, 'world')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test("an earlier session's row of the same text (claude --continue) takes no time, drawn before or after", async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)
  const before = engine.old('go on')

  await time.advance(60_000)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  const [typed] = engine.uuids as [string]

  // Drawn after the prompt was kept (as after a hot reload empties the module's claims): it takes nothing.
  expect(await headOf($, before, 'go on')).toBe(HEADER)
  expect(await headOf($, typed, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test('after /clear, a prompt of an earlier text pairs in the new transcript with its own time', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  engine.clear()
  await time.advance(60_000)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })

  expect(await headOf($, engine.uuids[1] as string, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test('a row whose claim went past the cap pairs again by the transcript, with its own time', { timeoutMs: 60_000 }, async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  const engine = transcribed(on)

  await $.prompt.submit({ text: 'again', wait: false, origin: { kind: 'composer' } })
  const [old] = engine.uuids as [string]
  expect(await headOf($, old, 'again')).toBe(`${HEADER} · ${clock(start)}`)

  // A thousand and more rows drawn since push the old row's claim past the cap.
  for (let i = 0; i < 1100; i++) {
    await headOf($, engine.old(`p${i}`), `p${i}`)
  }

  await time.advance(3 * 60 * 60 * 1000)
  await $.prompt.submit({ text: 'again', wait: false, origin: { kind: 'composer' } })

  expect(await headOf($, old, 'again')).toBe(`${HEADER} · ${clock(start)}`)
  expect(await headOf($, engine.uuids[1] as string, 'again')).toBe(`${HEADER} · ${clock(time.now())}`)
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
  expect(box?.props.borderColor).toBe(INK.permissionMark)
  expect(box?.props.borderStyle).toBe('round')

  const head = await ui.find({ type: 'Text', text: /review/ })
  expect(head?.text).toBe('\u{F120}  /review ultra')
  expect(head?.props.bold).toBe(true)
  expect(head?.props.color).toBe(INK.permission)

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
  expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe(INK.errorMark)
  expect((await ui.find({ type: 'Text', text: /review/ }))?.props.color).toBe(INK.error)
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

/** A Nerd Font glyph: the private-use planes, where its icons sit. */
const GLYPH = /[\u{E000}-\u{F8FF}\u{F0000}-\u{FFFFD}]/u

/**
 * Each card's text with the env given: a prompt card, a You ran card, a command card, a tool row, an Agent row with
 * its model and effort, and a hint line in a mode with a label. The events and props are in the d.ts's shapes
 * (2.1.346): `AgentSpawnInput` (588), `AgentSpawnResult` (777), `TurnStepInput` (22045), and the render props of
 * `UserMessage` (15170), `ToolUse` (15315), `CommandOutput` (15488) and `PromptHint` (15743); the engine's mode is
 * `EngineState.mode` (7312).
 */
async function cardTexts($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], env: Record<string, string>): Promise<string[]> {
  mock.clock(on)
  mock.env(on, env)
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('command.list', () => ({ value: [{ name: 'compact', description: '', source: 'builtin' as const }] }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>{e.component === 'PromptHint' ? (e.props as { hint: string }).hint : 'engine'}</Text>
  })
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('agent.spawn', (_, e) => ({ model: 'claude-opus-5-5', agentId: `a-${e.tool_use_id}` }))
  on('turn.step', async function* () {
    return { turnId: 'u1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  on('state.get', (_, e, next) => {
    const at = e as { plugin: string; key: string }
    return at.plugin === 'engine' && at.key === 'mode' ? { value: { value: 'bypassPermissions', version: 1 } as never } : next(e)
  })
  await $.session.start({ cwd: 'C:/dev', surface: 'terminal', isInteractive: true })
  await $.agent.spawn({ prompt: 'Do it', description: 'Do it', subagentType: 'worker', tool_use_id: 'tu1', background: false } as never)

  for await (const _ of $.turn.step({ turnId: 'u1', index: 0, model: 'claude-opus-5-5', effort: 'high', messageCount: 1, agentId: 'a-tu1' })) {
    // the chunks are the engine's
  }

  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })
  const terminal = { plugin: 'session-cards', surface: 'terminal' } as const
  const texts: string[] = []

  for (const target of [
    MESSAGE('m1', 'hello'),
    MESSAGE('m2', '/compact'),
    COMMAND(),
    { ...terminal, component: 'ToolUse', requestId: 't1', props: { tool_use_id: 't1', tool: 'Bash', input: { command: 'ls' }, isRunning: true, isErrored: false, isInterrupted: false } },
    { ...terminal, component: 'ToolUse', requestId: 'tu1', props: { tool_use_id: 'tu1', tool: 'Agent', input: { description: 'Do it', subagent_type: 'worker' }, isRunning: true, isErrored: false, isInterrupted: false } },
    { ...terminal, component: 'ToolUse', requestId: 'tu2', props: { tool_use_id: 'tu2', tool: 'Agent', input: { description: 'Do it', subagent_type: 'worker' }, isRunning: true, isErrored: false, isInterrupted: false } },
    { ...terminal, component: 'PromptHint', requestId: 'h1', props: { isDraft: false, isWorking: false, hint: '(shift+tab to cycle)' }, viewport: { columns: 200, rows: 30 } },
  ] as const) {
    const ui = await $.ui.mount(target as never)
    texts.push((await ui.findAll({ type: 'Text' })).map(t => t.text).join(''))
    await ui.unmount()
  }

  return texts
}

test('with SESSION_CARDS_NO_NERD_FONT set the cards draw words and no glyph: the icons go, the bolt is a dot', async ($, on) => {
  const texts = await cardTexts($, on, { SESSION_CARDS_NO_NERD_FONT: '1' })

  expect(texts.filter(t => GLYPH.test(t))).toEqual([])
  const [prompt, ran, command, tool, agent, unknown, hint] = texts
  expect(prompt).toStartWith('You prompted · ')
  expect(ran).toBe('You ran /compact')
  expect(command).toStartWith('/review ultra')
  expect(tool).toBe('Running ls')
  expect(agent).toStartWith('Running worker · Opus · high  ')
  expect(unknown).toStartWith('Running worker  Do it')
  expect(hint).toBe('(shift+tab to cycle)')
})

test('with the Nerd Font, every card keeps its glyph', async ($, on) => {
  const texts = await cardTexts($, on, {})

  expect(texts.map(t => GLYPH.test(t))).toEqual([true, true, true, true, true, true, true])
})
