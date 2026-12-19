import { expect, test } from 'claude-code/testing'
import { hintPieces, palette, placeRow, REFERENCE } from '../hooks/register'
import { copy, engine, HINT_ROW, measure, NOW, type On, type Raise, STATUS, start, USER_SETTINGS, usage } from './engine'

/** The palette on the dark reference background, which a session that finds no other draws on. */
const INK = palette(REFERENCE)

const HINT = '? for shortcuts'
const BYPASS = '(shift+tab to cycle)'
const SHIELD = '\u{F0BC5}'
const CLOCK = '\u{F0150}'
/** Where the engine starts the status line and the hint line, and the margin it keeps (measured on 2.1.310). */
const HINT_X = 2
const MARGIN = 4

// A turn runs: the engine's pills stay, since a plugin's /tasks would wait for the turn to end.
const WORKING = (hint: string, columns: number) => HINT_ROW(hint, columns, { props: { isDraft: false, isWorking: true, hint } })

type Texts = { findAll: (q: { type: 'Text' }) => Promise<{ text: string }[]> }

// The row is one Text holding the hint and the pieces; its text is the whole line.
const line = async (ui: Texts) => (await ui.findAll({ type: 'Text' }))[0]?.text ?? ''

/** A drawing's whole line, the drawing let go. */
const drawnLine = async ($: Raise, target: Parameters<Raise['ui']['mount']>[0]) => {
  const ui = await $.ui.mount(target)
  const text = await line(ui as never)
  await ui.unmount()
  return text
}

const cellsOf = (text: string) => [...text].length

/** Screen column of the first meter block after `name` on the status line. */
const blockColumn = (bar: string, name: string) => HINT_X + cellsOf(bar.slice(0, bar.indexOf('█', bar.indexOf(name))))

/** Screen column of `text` on the hint line, behind a mode label of `label` cells. */
const hintColumn = (row: string, text: string, label: number) => HINT_X + label + cellsOf(row.slice(0, row.indexOf(text)))

// At a 124-column window the footer has 120 cells: statusbar.py at 120 dropped both reset times, the cost and the
// session time (its test_layout_lists_the_dropped_pieces_in_display_order).
test('the pieces a narrow window drops go on the hint line: each reset time under its bar, the rest in the gap before them', async ($, on) => {
  engine(on)
  await start($)

  const bar = await drawnLine($, STATUS(120))
  const row = await drawnLine($, HINT_ROW(HINT, 124))
  expect(bar).not.toContain('2h10m')
  expect(row).toStartWith(`${HINT}  `)
  expect(hintColumn(row, '2h10m', 0)).toBe(blockColumn(bar, '5H'))
  expect(hintColumn(row, '3d4h', 0)).toBe(blockColumn(bar, '7D'))
  // The 7D reset holds the margin, so the cost and the session time end a separator before the 5H reset.
  expect(row).toContain(`$ 1.23 │ ${CLOCK} 1h33m │ 2h10m`)
  expect(cellsOf(row)).toBeLessThanOrEqual(124 - MARGIN - HINT_X)
})

/** The bar and the hint line at a window of `columns`, the hint the default one (no mode label). */
const both = async ($: Raise, columns: number) => ({
  bar: await drawnLine($, STATUS(columns - MARGIN)),
  row: await drawnLine($, HINT_ROW(HINT, columns)),
})

/** The widest window, from 204 columns down, whose bar and hint line pass `test`. */
const widest = async ($: Raise, test: (bar: string, row: string) => boolean) => {
  for (let columns = 204; columns > 60; columns--) {
    const { bar, row } = await both($, columns)

    if (test(bar, row)) {
      return { columns, bar, row }
    }
  }

  throw new Error('no such width')
}

/** Screen column of the first block after `name` on the hint line (no mode label). */
const hintBlock = (row: string, name: string) => HINT_X + cellsOf(row.slice(0, row.indexOf('█', row.indexOf(name))))

// statusbar.py's test_meter_and_reset_move_together, end to end: the bar's own layout, drawn on both lines.
test('a meter the bar drops moves to the hint line with its reset time, and neither stays behind', async ($, on) => {
  engine(on)
  await start($)

  const { bar, row } = await widest($, bar => !bar.includes('41%'))
  expect(row).toContain('7D ████████ 41%  → 3d4h')
  expect(bar).not.toContain('3d4h')
  // Once only: the reset is not also under a bar or at the margin.
  expect(row.split('3d4h').length).toBe(2)
})

// statusbar.py's test_moved_bar_lines_up_under_the_last_top_bar.
// On screen; bar.test.tsx has the record's columns where two move, and where a reset is under the last bar.
test('a moved meter lines up on the hint line under the last meter left on the bar', async ($, on) => {
  engine(on)
  await start($)

  const { bar, row } = await widest($, bar => !bar.includes('41%'))
  expect(hintBlock(row, '7D')).toBe(blockColumn(bar, '5H'))
})

// statusbar.py's test_put_back_never_keeps_a_reset_without_its_meter, at every width.
test('at no width does the bar keep a reset time without its meter', async ($, on) => {
  engine(on)
  await start($)

  for (let columns = 204; columns > 60; columns--) {
    const bar = await drawnLine($, STATUS(columns - MARGIN))
    expect([columns, bar.includes('2h10m') && !bar.includes('23%'), bar.includes('3d4h') && !bar.includes('41%')]).toEqual([columns, false, false])
  }
})

// The footer's columns are the status line's props (d.ts StatusLine `columns`: "The columns of the footer's row, the
// setting's padding among them"); the hint line has only the window's. Once the status line has drawn, the hint line
// lays out at the status line's width, so the two lines are one layout whatever the footer keeps.
test('the hint line lays out at the width the status line was drawn at', async ($, on) => {
  const time = engine(on)
  await start($)

  const bar = await drawnLine($, STATUS(110))
  await time.advance(100)
  const row = await drawnLine($, HINT_ROW(HINT, 124))
  expect(bar).not.toContain('41%')
  expect(row).toContain('7D ████████ 41%  → 3d4h')
  expect(hintBlock(row, '7D')).toBe(blockColumn(bar, '5H'))
})

// Live at 60 columns in dontAsk mode (c60.png, the live check of f3c5690): the hint line showed none of the dropped
// pieces. The plan meters, which outrank the cost on the bar, can never fit the 12 cells after the hint, yet the cost
// and the session time dropped first, by rank, and then the meters too.
test('a piece too wide for the room after the hint drops first, so the cost still fits at a 60-column window', async ($, on) => {
  const time = engine(on, {
    usage: () => usage({ startedAt: NOW - 20_000, context: { tokens: 37_000, window: 1_000_000 }, cost: { usd: 0.05 } }),
    label: () => 'Opus 5.5',
    vcs: () => copy('https://github.com/Doofess/claude-setup.git', 'worktree-agent-ae6698831d44487a6'),
    files: { [USER_SETTINGS]: { autoCompactWindow: 400_000, effortLevel: 'high' } },
    mode: () => 'dontAsk',
  })
  await start($)

  await drawnLine($, { ...STATUS(56), viewport: { columns: 60, rows: 30 } } as never)
  await time.advance(100)
  const row = await drawnLine($, HINT_ROW(BYPASS, 60))
  // `⏵⏵ don't ask on · ` (18 cells, the engine's) and the shield's hint, then the cost at the margin.
  expect(row).toBe(`${SHIELD} ${BYPASS}        $ 0.05`)
  expect(18 + cellsOf(row)).toBe(60 - MARGIN - HINT_X)
})

test('with only the cost and the session time dropped, they end at the margin', async ($, on) => {
  engine(on, { usage: () => usage({ rateLimits: [] }) })
  await start($)

  const row = await drawnLine($, HINT_ROW(HINT, 80))
  expect(row).toEndWith(`$ 1.23 │ ${CLOCK} 1h33m`)
  expect(cellsOf(row)).toBe(80 - MARGIN - HINT_X)
})

test('the pieces keep the bar\'s colours, and the separator is the text colour', async ($, on) => {
  engine(on)
  await start($)

  const ui = await $.ui.mount(HINT_ROW(HINT, 124))
  expect((await ui.find({ type: 'Text', text: /^\$ $/ }))?.props.color).toBe(INK.success)
  expect((await ui.find({ type: 'Text', text: /^1\.23$/ }))?.props.color).toBe(INK.text)
  expect((await ui.find({ type: 'Text', text: /^ │ $/ }))?.props.color).toBe(INK.text)
  expect((await ui.find({ type: 'Text', text: /^\? for shortcuts$/ }))?.props.color).toBe(INK.dim)
  await ui.unmount()
})

test('the live permission mode says how wide the label in front of the hint is', async ($, on) => {
  // The engine's label (`⏵⏵ bypass permissions on · ` and the like) is left out of the hint: 17 cells in plan mode, 21
  // in acceptEdits, 27 where no mode is served (the widest), measured on 2.1.310.
  let mode: string | undefined = 'plan'
  engine(on, { mode: () => mode })
  await start($)
  const bar = await drawnLine($, STATUS(120))

  for (const [now, label] of [['plan', 17], ['acceptEdits', 21], ['bypassPermissions', 27]] as const) {
    mode = now
    const row = await drawnLine($, HINT_ROW(BYPASS, 124))
    expect([now, row.startsWith(`${SHIELD} ${BYPASS}  `)]).toEqual([now, true])
    expect([now, hintColumn(row, '2h10m', label)]).toEqual([now, blockColumn(bar, '5H')])
  }
})

test('the hint line redraws when the figures change, with no file to read', async ($, on) => {
  let cost = 1.23
  engine(on, { usage: () => usage({ cost: { usd: cost } }) })
  await start($)

  const ui = await $.ui.mount(HINT_ROW(HINT, 124))
  expect(await line(ui as never)).toContain('$ 1.23')

  cost = 2.5
  await measure($, usage({ cost: { usd: cost } }))
  expect(await line(ui as never)).toContain('$ 2.50')
  await ui.unmount()
})

test('no overflow file is written or read: the hint line draws from the layout in memory', async ($, on) => {
  const paths: string[] = []
  on('*', (_, e, next) => {
    for (const name of ['fs.read', 'fs.write'] as const) {
      if (next.is(name, e)) {
        paths.push(`${name} ${e.path}`)
      }
    }

    return next(e as never)
  })
  engine(on)
  await start($)
  await measure($)
  const atStart = paths.length

  await drawnLine($, STATUS(120))
  await drawnLine($, HINT_ROW(HINT, 124))
  await drawnLine($, WORKING('1 shell', 124))
  expect(paths.length).toBe(atStart)
  // The session's start writes its generated theme (#358, theme.test.tsx), and nothing else.
  const theme = /^fs\.write .*[\\/]themes[\\/]better-tui-dark\.json$/
  expect(paths.filter(p => (p.startsWith('fs.write') && !theme.test(p)) || p.includes('statusbar-overflow'))).toEqual([])
})

test('with nothing dropped the engine\'s line stays', async ($, on) => {
  engine(on)
  await start($)

  expect(await drawnLine($, HINT_ROW(HINT, 204))).toBe(`engine ${HINT}`)
})

test('the bar steps aside for a status line command that prints, and the hint line then draws none of its pieces', async ($, on) => {
  const time = engine(on)
  await start($)

  // Non-null `text`: the command's output, untouched, as the engine draws it.
  expect(await drawnLine($, STATUS(120, 'cmd-out'))).toBe('engine cmd-out')
  await time.advance(100)
  expect(await drawnLine($, HINT_ROW(HINT, 124))).toBe(`engine ${HINT}`)

  // Null (no command, an empty or failing one, or none printed yet): the mod's bar, and its pieces on the hint line.
  expect(await drawnLine($, STATUS(120))).toContain('Doofess/claude-setup')
  await time.advance(100)
  expect(await drawnLine($, HINT_ROW(HINT, 124))).toContain('$ 1.23')
})

// Nothing draws the hint line again for the status line's own props, so the status line's draw tells it, through
// state the hint line reads, written once that draw has ended (a draw's own write is refused: agent-wiki
// shared/notes/claude-code/2026-12-14-mod-statusline-redraw-text-chain-2.1.346.md, section 2).
test('a hint line already drawn loses the pieces as soon as a status line command prints, and gets them back when it stops', async ($, on) => {
  const time = engine(on)
  await start($)

  const hint = await $.ui.mount(HINT_ROW(HINT, 124))
  expect(await line(hint as never)).toContain('$ 1.23')

  // The command's first output arrives: the status line is asked again, the hint line is not.
  await drawnLine($, STATUS(120, 'cmd-out'))
  await time.advance(100)
  expect(await line(hint as never)).toBe(`engine ${HINT}`)

  // It prints nothing now (`text` null again): the bar is back, and its pieces with it.
  await drawnLine($, STATUS(120))
  await time.advance(100)
  expect(await line(hint as never)).toContain('$ 1.23')
  await hint.unmount()
})

test('a write refused while a draw still runs is made again a moment later', async ($, on) => {
  const time = engine(on)
  // The engine refuses a state write made while a draw is being dispatched (2.1.346 observed, the note above,
  // section 2: `state.set: denied: it was made while ui.render is being dispatched`); here the next two are refused.
  let refuse = 0
  on('state.set', (_, e, next) => {
    if ((e as { key: string }).key === 'footer' && refuse > 0) {
      refuse--
      return { deny: 'it was made while ui.render is being dispatched, and drawing is pure' } as never
    }

    return next(e)
  })
  await start($)

  const hint = await $.ui.mount(HINT_ROW(HINT, 124))
  refuse = 2
  await drawnLine($, STATUS(120, 'cmd-out'))
  await time.advance(1)
  expect(await line(hint as never)).toContain('$ 1.23')
  await time.advance(200)
  expect(await line(hint as never)).toBe(`engine ${HINT}`)
  await hint.unmount()
})

test('while a turn runs, a pill hint keeps the engine\'s line and the pieces go in its tail, a meter without its blocks', async ($, on) => {
  engine(on)
  await start($)

  // The tail is one dim grey, so a meter's full and empty blocks would look alike: its percentage stays.
  const tail = await drawnLine($, WORKING('1 shell', 90))
  expect(tail.startsWith('engine 1 shell · ')).toBe(true)
  expect(tail).toContain('7D 41%')
  expect(tail).not.toContain('█')
})

test('other surfaces pass', async ($, on) => {
  engine(on)
  await start($)

  expect(await drawnLine($, HINT_ROW(HINT, 124, { surface: 'desktop' }))).toBe(`engine ${HINT}`)
})

test('a mode label is followed by the permissions shield, dim like the hint', async ($, on) => {
  // The engine draws `⏵⏵ bypass permissions on` and its own dim ` · ` before the hint; the shield (md-shield_key_outline)
  // starts the hint, so the row reads `⏵⏵ bypass permissions on · <shield> (shift+tab to cycle)`. The default mode has
  // no label, so no shield.
  engine(on, { mode: () => 'bypassPermissions' })
  await start($)

  expect(await drawnLine($, HINT_ROW(BYPASS, 204))).toBe(`engine ${SHIELD} ${BYPASS}`)
  const ui = await $.ui.mount(HINT_ROW(BYPASS, 124))
  expect((await ui.find({ type: 'Text', text: /^\u{F0BC5} \(shift\+tab to cycle\)$/u }))?.props.color).toBe(INK.dim)
  await ui.unmount()
})

const ran = (on: On) => {
  const commands: string[] = []
  on('command.run', (_, e) => {
    commands.push(e.command)
    return {}
  })
  return commands
}

/**
 * The engine's pill at rest (#420): its words in the theme's `background` key, the dark theme's cyan, inverted only
 * while hovered or selected. Read from 2.1.310's source (the live-check skill's "Engine surfaces a mod cannot change");
 * the retired custom:clear set `background` to #F2F2F2 to make that pill white (agent-wiki
 * shared/notes/claude-code/2026-12-06-theme-light-mode-facts-2.1.337.md). A key the theme holds resolves as a colour
 * (2.1.337, the renderer's palette lookup at offset 307802146: shared/notes/claude-code/2026-12-06-terminal-bg-rgb-mod-reach-2.1.337.md;
 * d.ts 2.1.352 at 2406, `Color`, admits the string). The dark theme's cyan, rgb(0,204,204), is in 2.1.353's colour
 * strings at offset 108951245; 2.1.353's footer code is compiled, not text.
 */
const PILL = 'background'

for (const [name, env] of [['dark', {}], ['light', { TERMINAL_BACKGROUND: '#F6F5F3' }]] as const) {
  test(`idle, a pill hint keeps the placed row, its pill the hook's own Button in the engine's pill colour at rest, on ${name}`, async ($, on) => {
    engine(on, { mode: () => 'bypassPermissions', env })
    const commands = ran(on)
    await start($)

    const ui = await $.ui.mount(HINT_ROW('1 shell', 124))
    expect(await ui.find({ type: 'Text', text: /^engine / })).toBeUndefined()
    const pill = await ui.find({ type: 'Text', text: /^1 shell$/ })
    expect(pill?.props.color).toBe(PILL)
    expect(pill?.props.inverse).toBeUndefined()
    expect(pill?.props.backgroundColor).toBeUndefined()
    expect(await ui.find({ type: 'Text', text: /^1\.23$/ })).toBeDefined()

    await ui.press({ plugin: 'better-tui', key: 'tasks' })
    expect(commands).toEqual(['tasks'])
    await ui.unmount()
  })
}

test('a pill hint beside a part the hook does not know keeps the engine\'s line', async ($, on) => {
  engine(on, { mode: () => 'default' })
  await start($)

  expect((await drawnLine($, HINT_ROW('1 shell · ◉ cloud', 124))).startsWith('engine 1 shell · ◉ cloud · ')).toBe(true)
})

test('the PR badge: its mark in the warning colour, its number in text and underlined, a link to the PR in a GitHub repo', async ($, on) => {
  let remote = 'https://github.com/Doofess/claude-setup.git'
  engine(on, { vcs: () => copy(remote) })
  await start($)

  const ui = await $.ui.mount(HINT_ROW(`${HINT} · PR #66`, 124))
  expect((await ui.find({ type: 'Text', text: /^PR $/ }))?.props.color).toBe(INK.dim)
  expect((await ui.find({ type: 'Text', text: /^#$/ }))?.props.color).toBe(INK.warningMark)
  const number = await ui.find({ type: 'Text', text: /^66$/ })
  expect(number?.props.color).toBe(INK.text)
  expect(number?.props.underline).toBe(true)
  expect((await ui.find({ type: 'Link' }))?.props.href).toBe('https://github.com/Doofess/claude-setup/pull/66')
  await ui.unmount()

  // Beside the pill, idle, too; a repo that is not on GitHub, no link.
  remote = 'https://gitlab.com/grp/proj.git'
  await measure($)
  const pill = await $.ui.mount(HINT_ROW('PR #66 · 1 shell', 124))
  expect((await pill.find({ type: 'Text', text: /^#$/ }))?.props.color).toBe(INK.warningMark)
  expect((await pill.find({ type: 'Text', text: /^1 shell$/ }))?.props.color).toBe(PILL)
  expect(await pill.find({ type: 'Link' })).toBeUndefined()
  await pill.unmount()
})

test('the PR badge comes from Claude Code\'s own hint, so a branch with an open PR shows it at 80 columns too', async ($, on) => {
  // The mod writes no PR piece (statusbar.py has had none since #29): Claude Code adds `· PR #328` to the hint of a
  // branch with an open PR (B80.png in #322's live check), and the mod keeps it, with its link from the remote.
  engine(on, { mode: () => 'dontAsk' })
  await start($)

  // At 80 the cost and the session time fit after it; the badge's number is its link (a Link's text carries its href).
  for (const columns of [80, 124]) {
    const ui = await $.ui.mount(HINT_ROW(`${BYPASS} · PR #328`, columns))
    expect([columns, (await ui.find({ type: 'Link' }))?.props.href]).toEqual([columns, 'https://github.com/Doofess/claude-setup/pull/328'])
    expect([columns, (await ui.find({ type: 'Text', text: /^328$/ }))?.props.underline]).toEqual([columns, true])
    await ui.unmount()
  }
  expect(await drawnLine($, HINT_ROW(`${BYPASS} · PR #328`, 80))).toContain('$ 1.23 │ ')

  // No PR on the branch, no badge: the mod adds none of its own.
  expect(await drawnLine($, HINT_ROW(BYPASS, 80))).not.toContain('PR #')
})

// placeRow lays a layout's overflow out on the hint line: `under` reset times at their bar's screen column, moved
// `bars` lined up under the top row, the `right` group ending at the margin.
const span = (text: string, colour: string | null = null, bold = false) => ({ text, colour, bold })
const record = (extra: object) => ({ pieces: [], label: 27, under: [], bars: [], right: [], ...extra })
const placedText = (placed: { col: number; spans: { text: string }[] }[] | null) => placed?.map(p => ({ col: p.col, text: p.spans.map(s => s.text).join('') }))

test('under piece lands at its column', () => {
  const r = record({ under: [{ col: 60, rank: 4, spans: [span('3d4h')] }] })
  expect(placedText(placeRow(r, 22, 120))).toEqual([{ col: 60 - HINT_X - 27, text: '3d4h' }])
  expect(placedText(placeRow({ ...r, label: 0 }, 15, 120))).toEqual([{ col: 60 - HINT_X, text: '3d4h' }])
})

test('right pieces end at the margin', () => {
  const r = record({ right: [{ rank: 5, spans: [span('$1.23', 'green')] }, { rank: 6, spans: [span('1h 33m')] }] })
  expect(placedText(placeRow(r, 22, 120))).toEqual([{ col: 120 - 4 - HINT_X - 27 - cellsOf('$1.23 │ 1h 33m'), text: '$1.23 │ 1h 33m' }])
})

test('right pieces drop by rank on collision', () => {
  const right = [{ rank: 5, spans: [span('$1.23')] }, { rank: 6, spans: [span('1h 33m')] }]
  // At 83 columns the margin is tree offset 50; an under piece at 34 ends 11 cells before it. `$1.23 │ 1h 33m` (14)
  // fits neither beside it nor in the gap after the 22-cell hint, `$1.23` does beside it.
  const at = (offset: number) => offset + HINT_X + 27
  const one = placedText(placeRow(record({ under: [{ col: at(34), rank: 3, spans: [span('2h10m')] }], right }), 22, 83))
  expect(one).toEqual([{ col: 34, text: '2h10m' }, { col: 45, text: '$1.23' }])
  // Narrower still: the cost goes too, and the reset time keeps its place.
  const none = placedText(placeRow(record({ under: [{ col: at(29), rank: 3, spans: [span('2h10m')] }], right }), 22, 70))
  expect(none).toEqual([{ col: 29, text: '2h10m' }])
})

test('right pieces the margin has no room for go in the gap before the piece there', () => {
  const right = [{ rank: 5, spans: [span('$1.23')] }, { rank: 6, spans: [span('1h 33m')] }]
  const end = 120 - 4 - HINT_X - 27
  const at = (offset: number) => offset + HINT_X + 27
  // A reset time 16 cells before the margin: the pair ends a separator before it and is drawn with the separator.
  const placed = placedText(placeRow(record({ under: [{ col: at(end - 16), rank: 3, spans: [span('2h10m')] }], right }), 22, 120))
  expect(placed).toEqual([{ col: end - 16 - 3 - 14, text: '$1.23 │ 1h 33m │ 2h10m' }])

  // Live at 117 columns: the 7D bar lined up under the 5H bar holds the margin, so the cost and the session time go
  // in the free cells between the hint and the bar.
  const bar = { col: 82, rank: 2, spans: [span(' 7D ████████ 33%  → 4d21h')] }
  const live = record({ bars: [bar], right: [{ rank: 5, spans: [span('$29.73')] }, { rank: 6, spans: [span(`${CLOCK} 1h49m`)] }] })
  const pair = `$29.73 │ ${CLOCK} 1h49m`
  expect(placedText(placeRow(live, 22, 117))).toEqual([{ col: 82 - HINT_X - 27 - 3 - cellsOf(pair), text: `${pair} │  7D ████████ 33%  → 4d21h` }])
})

test('moved bar lines up', () => {
  const seven = '7D ████████ 41%  → 3d4h'
  const bar = { col: 70, rank: 2, spans: [span(seven)] }
  const placed = placedText(placeRow(record({ bars: [bar], right: [{ rank: 6, spans: [span('1h 33m')] }] }), 22, 120))
  expect(placed?.[0]).toEqual({ col: 70 - HINT_X - 27, text: '7D ████████ 41%  → 3d4h' })
  const last = placed?.[placed.length - 1]
  expect(last && last.col + cellsOf(last.text)).toBe(120 - 4 - HINT_X - 27)

  // A second bar a separator after the first is drawn with the separator.
  const second = { col: 70 + cellsOf(seven) + 3, rank: 1, spans: [span('5H ████████ 23%')] }
  expect(placedText(placeRow(record({ bars: [bar, second] }), 22, 140))).toEqual([{ col: 70 - HINT_X - 27, text: '7D ████████ 41%  → 3d4h │ 5H ████████ 23%' }])
})

test('bar that cannot line up goes right', () => {
  const bar = { col: 40, rank: 2, spans: [span('7D ████████ 41%')] } // tree offset 11, inside the 22-cell hint
  const placed = placedText(placeRow(record({ bars: [bar], right: [{ rank: 6, spans: [span('1h 33m')] }] }), 22, 120))
  expect(placed).toEqual([{ col: 120 - 4 - HINT_X - 27 - cellsOf('7D ████████ 41% │ 1h 33m'), text: '7D ████████ 41% │ 1h 33m' }])
  // Ranks are kept: on a narrower row the session time (6) drops before the moved bar (2).
  expect(placedText(placeRow(record({ bars: [bar], right: [{ rank: 6, spans: [span('1h 33m')] }] }), 22, 74))?.map(p => p.text)).toEqual(['7D ████████ 41%'])
})

test('hint wins over an under piece', () => {
  const r = record({ under: [{ col: 20, rank: 3, spans: [span('2h10m')] }, { col: 100, rank: 4, spans: [span('3d4h')] }] })
  expect(placedText(placeRow(r, 50, 120))).toEqual([{ col: 100 - HINT_X - 27, text: '3d4h' }])
})

test('too narrow places nothing', () => {
  const r = record({ under: [{ col: 60, rank: 4, spans: [span('3d4h')] }], right: [{ rank: 6, spans: [span('1h 33m')] }] })
  expect(placeRow(r, 22, 50)).toBeNull()
})

test('rank decides a collision, reset times included', () => {
  // Live at 104 columns: the 5H reset under its bar, a 7D bar too wide to line up, the cost and the session time.
  // The moved 7D bar (rank 2) outranks the 5H reset (3), so the reset gives way and the bar shows on the right.
  const r = record({
    under: [{ col: 87, rank: 3, spans: [span('1h59m')] }],
    bars: [{ col: 95, rank: 2, spans: [span('\u{F073} 7D ████████ 32%  → 4d21h')] }],
    right: [{ rank: 5, spans: [span('$0.12')] }, { rank: 6, spans: [span(`${CLOCK} 0m`)] }],
  })
  const end = 104 - 4 - HINT_X - 27
  const bar = '\u{F073} 7D ████████ 32%  → 4d21h'
  expect(placedText(placeRow(r, 22, 104))).toEqual([{ col: end - cellsOf(bar), text: bar }])
  // With room for both, the reset keeps its place and the bar lines up after it with a separator.
  expect(placedText(placeRow(r, 22, 145))).toEqual([
    { col: 87 - HINT_X - 27, text: `1h59m │ ${bar}` },
    { col: 145 - 4 - HINT_X - 27 - cellsOf(`$0.12 │ ${CLOCK} 0m`), text: `$0.12 │ ${CLOCK} 0m` },
  ])
})

// The hint line with a background shell, idle: live on 2.1.310 its hint read `1 shell`, `PR #66 · 1 shell` with a PR.
test('hint pieces: the pill and the PR badge apart, the separators with the text', () => {
  expect(hintPieces('PR #66 · 1 shell')).toEqual([
    { kind: 'badge', word: 'PR', mark: '#', number: '66' },
    { kind: 'text', text: ' · ' },
    { kind: 'pill', text: '1 shell' },
  ])
  expect(hintPieces('? for shortcuts · MR !7')).toEqual([
    { kind: 'text', text: '? for shortcuts · ' },
    { kind: 'badge', word: 'MR', mark: '!', number: '7' },
  ])
  expect(hintPieces('2 shells, 1 monitor').map(p => p.kind)).toEqual(['pill'])
  expect(hintPieces('3 background tasks').map(p => p.kind)).toEqual(['pill'])
  expect(hintPieces('1 shell to go').map(p => p.kind)).toEqual(['text'])
})

// The pill's labels from 2.1.332's label switch (read 2026-11-30): one count for agents, workflows, teams and scheduled tasks.
test('hint pieces: 2.1.332\'s background labels are the pill', () => {
  for (const label of [
    '1 background agent',
    '2 background agents',
    '1 background dynamic workflow',
    '3 background dynamic workflows',
    '1 team',
    '2 teams',
    '1 scheduled task',
    '2 scheduled tasks',
    '1 Artifact comment monitor',
    '2 Artifact comment monitors',
    '1 MCP task',
  ]) {
    expect(hintPieces(`PR #66 · ${label}`).map(p => p.kind)).toEqual(['badge', 'text', 'pill'])
  }
})

// The same switch's cloud labels, behind its ◇ and ◆ marks, and the three it gives a lone task with no count.
test('hint pieces: 2.1.332\'s cloud and countless labels are the pill', () => {
  for (const label of [
    '◇ 1 cloud session',
    '◇ 2 cloud sessions',
    '◇ 1 cloud dynamic workflow',
    '◇ 2 cloud dynamic workflows',
    '◇ ultraplan',
    '◇ ultraplan needs your input',
    '◆ ultraplan ready',
    'dreaming',
    'auto-mode scan',
    'saving memories',
  ]) {
    expect(hintPieces(`PR #66 · ${label}`).map(p => p.kind)).toEqual(['badge', 'text', 'pill'])
  }
  expect(hintPieces('1 cloud session').map(p => p.kind)).toEqual(['text'])
})
