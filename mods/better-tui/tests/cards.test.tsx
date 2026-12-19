import { expect, mock, test, type TestBody } from 'claude-code/testing'

import type { PromptOrigin } from 'claude-code'

import { clock, palette, promptText, REFERENCE } from '../hooks/register'
import { ICONS } from './engine'

/** The cards' colours: the palette on the dark reference background, which a session that finds no other draws on. */
const INK = palette(REFERENCE)

const MESSAGE = (requestId: string, text: string, origin: PromptOrigin = { kind: 'composer' }) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'UserMessage',
    requestId,
    props: { text, origin, isExpanded: false },
  }) as const

// Nothing sits beneath the plugin: these hooks stand for the engine and the session's slash commands.
const engine = (on: Parameters<TestBody>[1], commands: string[] = []) => {
  mock.env(on, ICONS)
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

test("under Claude Code's dark theme a prompt card has no grey bar: the card is the whole row, with no fill", async ($, on) => {
  // The mod ships no themes (#339), whose one job was clearing the grey behind a prompt. A UserMessage hook's tree is
  // the row: the theme's userMessageBackground belongs to the engine's own row and goes with it (agent-wiki
  // shared/notes/claude-code/2026-12-15-session-cards-grey-bar-and-name-rules.md, F1, observed on 2.1.347 under
  // `dark`). The config row is d.ts ConfigRow's shape, its value the setting as written (background.test.tsx's themeRow).
  mock.clock(on)
  on('config.list', () => ({
    value: [
      {
        key: 'theme',
        label: 'Theme',
        kind: 'choice' as const,
        value: 'dark',
        options: ['auto', 'dark', 'light', 'light-daltonized', 'dark-daltonized', 'light-ansi', 'dark-ansi'],
        provider: { plugin: 'engine' },
        isLocked: false,
      },
    ] as never,
  }))
  on('command.list', () => ({ value: [] }))
  // The engine's own row, a grey bar behind the prompt (the grey stands for dark's userMessageBackground).
  on('ui.render', ($, e) => {
    const { Box, Text } = $.ui.resolve(e)

    return (
      <Box backgroundColor="#373737">
        <Text>engine</Text>
      </Box>
    )
  })

  const ui = await $.ui.mount(MESSAGE('m1', 'hello'))
  expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe(INK.claudeMark)
  expect(await ui.find({ type: 'Text', text: /engine/ })).toBeUndefined()
  const fills = [...(await ui.findAll({ type: 'Box' })), ...(await ui.findAll({ type: 'Text' }))].map(n => n.props.backgroundColor)
  expect(fills.filter(fill => fill !== undefined)).toEqual([])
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
  mock.env(on, ICONS)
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

/**
 * The engine's prompt rows as a mod sees them (engine-scout, 2.1.346, observed: agent-wiki `shared/notes/claude-code/
 * 2026-12-14-prompt-typed-over-running-turn.md`; the event's shape is d.ts 2.1.346 `SessionAppendInput`).
 *
 * `idle`: a prompt typed while no turn runs (`turnId` absent; so too while `Waiting for 1 background agent to finish`
 * shows, as the turn has ended: Run B) is appended by the door `prompt` as a user row; its row draws first as
 * `placeholder`, then under that row's uuid (item 3).
 *
 * `mid`: one typed over a running turn (`turnId` set, plain Enter or the queue key, `wait` either way: Run C, item 4)
 * draws under a new random id on each draw while it waits; `deliver` then appends it by the door `delivery`, as a
 * `queued_command` attachment, whose text holds the prompt's (the transcript keeps it as `"prompt":"MIDTURN-PLAIN say
 * pong"`; the framing here is the test's), and its row draws under that attachment's uuid from then on.
 */
const prompts = ($: Parameters<TestBody>[0]) => {
  let ids = 0

  return {
    idle: async (text: string, append = true) => {
      await $.prompt.submit({ text, wait: false, origin: { kind: 'composer' } })
      const uuid = `user-${ids++}`
      const row = () =>
        $.session.append({
          message: { type: 'user', role: 'user', content: [{ type: 'text', text }] },
          door: 'prompt',
          origin: { kind: 'composer' },
          uuid,
        })

      if (append) {
        await row()
      }

      return { uuid, append: row }
    },
    mid: async (text: string, wait = false) => {
      await $.prompt.submit({ text, wait, turnId: 'turn-1', origin: { kind: 'composer' } })

      return {
        waiting: () => `random-${ids++}`,
        deliver: async (body = `<queued>${text}</queued>`) => {
          const uuid = `delivery-${ids++}`
          await $.session.append({
            message: { type: 'attachment', name: 'queued_command', role: 'user', isMeta: true, content: [{ type: 'text', text: body }] },
            door: 'delivery',
            origin: { kind: 'engine' },
            uuid,
          })

          return uuid
        },
      }
    },
  }
}

const headOf = async ($: Parameters<TestBody>[0], id: string, text: string) => {
  const ui = await $.ui.mount(MESSAGE(id, text))
  const head = (await ui.find({ type: 'Text', text: /You prompted/ }))?.text
  await ui.unmount()

  return head
}

test('test_repeated_prompt_keeps_both_times', async ($, on) => {
  const time = mock.clock(on, { now: new Date(2026, 9, 23, 9, 5).getTime() })
  engine(on)
  const typed = prompts($)

  const first = time.now()
  const one = await typed.idle('x')
  await time.advance(90 * 60 * 1000)
  const second = time.now()
  const two = await typed.idle('x')
  expect(clock(first)).not.toBe(clock(second))

  expect(await headOf($, one.uuid, 'x')).toBe(`${HEADER} · ${clock(first)}`)
  expect(await headOf($, two.uuid, 'x')).toBe(`${HEADER} · ${clock(second)}`)
  // Drawn again, the first row keeps its own time.
  expect(await headOf($, one.uuid, 'x')).toBe(`${HEADER} · ${clock(first)}`)
})

test('rows of one text drawn out of order each take their own time', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)
  const rows: string[] = []

  for (let i = 0; i < 3; i++) {
    rows.push((await typed.idle('go on')).uuid)
    await time.advance(60_000)
  }

  // Lazy fullscreen drawing, or a hot reload, draws the newest row first.
  const [first, second, third] = rows as [string, string, string]
  expect(await headOf($, third, 'go on')).toBe(`${HEADER} · ${clock(start + 2 * 60_000)}`)
  expect(await headOf($, first, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
  expect(await headOf($, second, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test('300 rows of one text, drawn from the first, pair with their own kept times', { timeoutMs: 60_000 }, async ($, on) => {
  const start = new Date(2026, 11, 6, 8, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)
  const rows: string[] = []

  // The store keeps the last 200; a hot reload draws the whole transcript again from its first row.
  for (let i = 0; i < 300; i++) {
    rows.push((await typed.idle('go on')).uuid)
    await time.advance(60_000)
  }

  const heads: (string | undefined)[] = []
  for (const row of rows) {
    heads.push(await headOf($, row, 'go on'))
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

// The owner's case: typed while `Waiting for 1 background agent to finish` showed. That turn has ended, so the prompt
// starts its own (`turnId` absent: Run B), its row drawn as `placeholder`, then under its uuid. The screen may draw it
// under its uuid before the session stores it ("may show the row just before its rewrite", d.ts 2.1.346
// `session.append`): paired by the transcript, a row it did not list yet took no time, and kept none on every redraw.
test('a prompt row drawn under its uuid before its row is appended shows its time, and keeps it after', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  const first = await typed.idle('go on')
  await time.advance(60_000)
  const late = await typed.idle('go on', false)

  expect(await headOf($, 'placeholder', 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, late.uuid, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  await late.append()
  expect(await headOf($, late.uuid, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, first.uuid, 'go on')).toBe(`${HEADER} · ${clock(start)}`)

  // A later prompt of the text takes nothing from either.
  await time.advance(60_000)
  const third = await typed.idle('go on')
  expect(await headOf($, late.uuid, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, third.uuid, 'go on')).toBe(`${HEADER} · ${clock(start + 2 * 60_000)}`)
})

test('a prompt typed over a running turn shows its time while it waits, and on its delivered row', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  const first = await typed.idle('first')
  await time.advance(60_000)
  const over = await typed.mid('and this')

  // A new id on each draw while it waits.
  expect(await headOf($, over.waiting(), 'and this')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, over.waiting(), 'and this')).toBe(`${HEADER} · ${clock(start + 60_000)}`)

  const delivered = await over.deliver()
  expect(await headOf($, delivered, 'and this')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, first.uuid, 'first')).toBe(`${HEADER} · ${clock(start)}`)
})

test('a delivered prompt and a later prompt of the same text each keep their own time', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  const delivered = await (await typed.mid('go on')).deliver()
  await time.advance(60_000)
  const own = await typed.idle('go on')

  // Drawn newest first, as lazy fullscreen drawing may.
  expect(await headOf($, own.uuid, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, delivered, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
})

test('two prompts of one text typed over a running turn, with either key, keep their own times', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  // Plain Enter, then the queue key (`wait`): both absorbed into the running turn, delivered in order (Run C).
  const plain = await typed.mid('go on')
  await time.advance(60_000)
  const queued = await typed.mid('go on', true)

  const [one, two] = [await plain.deliver(), await queued.deliver()]
  expect(await headOf($, two, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, one, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
})

test('a prompt typed as another is delivered keeps its time, and the delivered one its own', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  // The store answers a read late, so the two read it before either writes.
  let late = false
  on('state.get', async (_, e, next) => {
    const read = await next(e)

    if (late) {
      await time.sleep(10)
    }

    return read
  })
  const typed = prompts($)

  const over = await typed.mid('go on')
  await time.advance(60_000)
  late = true
  const both = Promise.all([time.sleep(1).then(() => over.deliver()), typed.idle('and then')])
  await time.advance(100)
  const [delivered, next] = await both
  late = false

  expect(await headOf($, next.uuid, 'and then')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  expect(await headOf($, delivered, 'go on')).toBe(`${HEADER} · ${clock(start)}`)

  // Both were kept: the text typed over the next turn waits with its own time, not the delivered one's.
  await time.advance(60_000)
  const again = await typed.mid('go on')
  expect(await headOf($, again.waiting(), 'go on')).toBe(`${HEADER} · ${clock(time.now())}`)
})

test("a notification delivered into the turn takes no waiting prompt's row", async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  const over = await typed.mid('go on')
  await time.advance(60_000)
  // A background task's notification, delivered by the same door as a `queued_command` (d.ts 2.1.346 `PromptOrigin`
  // `task-notification`: "delivered into a running turn").
  await over.deliver('<task-notification><task-id>b1</task-id></task-notification>')
  const delivered = await over.deliver()

  expect(await headOf($, delivered, 'go on')).toBe(`${HEADER} · ${clock(start)}`)
})

test('a fresh prompt drawn as the placeholder shows its time, its appended row keeps it', async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  const hello = await typed.idle('hello', false)
  expect(await headOf($, 'placeholder', 'hello')).toBe(`${HEADER} · ${clock(start)}`)
  await hello.append()
  await time.advance(60_000)
  const world = await typed.idle('world', false)
  expect(await headOf($, 'placeholder', 'world')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
  await world.append()

  expect(await headOf($, hello.uuid, 'hello')).toBe(`${HEADER} · ${clock(start)}`)
  expect(await headOf($, world.uuid, 'world')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test("an earlier session's row of the same text (claude --continue) takes no time, drawn before or after", async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  const time = mock.clock(on, { now: start })
  engine(on)
  const typed = prompts($)

  // Appended in an earlier session: no hook of this one saw it.
  expect(await headOf($, 'earlier', 'go on')).toBe(HEADER)
  await time.advance(60_000)
  const own = await typed.idle('go on')

  expect(await headOf($, 'earlier', 'go on')).toBe(HEADER)
  expect(await headOf($, own.uuid, 'go on')).toBe(`${HEADER} · ${clock(start + 60_000)}`)
})

test("a row whose stored text differs from the prompt's still takes its time", async ($, on) => {
  const start = new Date(2026, 11, 14, 9, 0).getTime()
  mock.clock(on, { now: start })
  // A later hook rewrote the prompt: the row holds other text than prompt.submit's.
  engine(on)
  await $.prompt.submit({ text: 'go on', wait: false, origin: { kind: 'composer' } })
  await $.session.append({
    message: { type: 'user', role: 'user', content: [{ type: 'text', text: 'go on, please' }] },
    door: 'prompt',
    origin: { kind: 'composer' },
    uuid: 'rewritten',
  })

  expect(await headOf($, 'rewritten', 'go on, please')).toBe(`${HEADER} · ${clock(start)}`)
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
    plugin: 'better-tui',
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
  const terminal = { plugin: 'better-tui', surface: 'terminal' } as const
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

test('with BETTER_TUI_NERD_FONT at 0 the cards draw words and no glyph: the icons go, the bolt is a dot', async ($, on) => {
  const texts = await cardTexts($, on, { BETTER_TUI_NERD_FONT: '0' })

  expect(texts.filter(t => GLYPH.test(t))).toEqual([])
  const [prompt, ran, command, tool, agent, unknown, hint] = texts
  expect(prompt).toStartWith('You prompted · ')
  expect(ran).toBe('You ran /compact')
  expect(command).toStartWith('/review ultra')
  expect(tool).toBe('Running ls')
  expect(agent).toStartWith('Running Subagent : worker · Opus · high  ')
  expect(unknown).toStartWith('Running Subagent : worker  Do it')
  expect(hint).toBe('(shift+tab to cycle)')
})

test('with the Nerd Font, every card keeps its glyph', async ($, on) => {
  const texts = await cardTexts($, on, ICONS)

  expect(texts.map(t => GLYPH.test(t))).toEqual([true, true, true, true, true, true, true])
})
