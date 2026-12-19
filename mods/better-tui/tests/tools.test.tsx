import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { describeTool, palette, REFERENCE, rowText } from '../hooks/register'
import { contrast, distance } from './colours'
import { ICONS, engine as world, start } from './engine'

/** The cards' colours: the palette on the dark reference background, which a session that finds no other draws on. */
const INK = palette(REFERENCE)

const TOOL = (tool: string, input: unknown, props: object = {}, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'ToolUse',
    requestId: 't1',
    props: { tool_use_id: 't1', tool, input, isRunning: false, isErrored: false, isInterrupted: false, ...props },
    ...extra,
  }) as const

// Nothing sits beneath the plugin: this hook stands for the engine.
const engine = (on: Parameters<TestBody>[1]) => {
  mock.env(on, ICONS)
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
}

const BASH = { command: 'git status', description: 'Show status' }

test('describeTool names each tool in plain words', () => {
  expect(describeTool('Bash', BASH, 'C:/dev')).toEqual({ icon: '\uf120', verb: ['Running', 'Ran'], detail: 'Show status' })
  expect(describeTool('Bash', { command: 'git status\nmore' }, 'C:/dev').detail).toBe('git status')
  expect(describeTool('PowerShell', { command: 'ls' }, 'C:/dev')).toEqual({ icon: '\uf120', verb: ['Running', 'Ran'], detail: 'ls' })
  expect(describeTool('Edit', { file_path: 'C:/dev/a/b.py' }, 'C:/dev')).toEqual({ icon: '\uf040', verb: ['Editing', 'Edited'], detail: 'a/b.py' })
  expect(describeTool('Edit', { file_path: 'C:\\dev\\a\\b.py' }, 'C:\\dev').detail).toBe('a/b.py')
  expect(describeTool('MultiEdit', { file_path: 'D:\\other\\b.py' }, 'C:/dev').detail).toBe('D:/other/b.py')
  expect(describeTool('Write', { file_path: 'C:/dev/n.md' }, 'C:/dev')).toEqual({ icon: '\uf15c', verb: ['Writing', 'Wrote'], detail: 'n.md' })
  expect(describeTool('NotebookEdit', { notebook_path: 'C:/dev/n.ipynb' }, 'C:/dev')).toEqual({ icon: '\uf15c', verb: ['Editing', 'Edited'], detail: 'n.ipynb' })
  expect(describeTool('Read', { file_path: 'C:/dev/x/y.ts' }, 'C:/dev')).toEqual({ icon: '\uf0f6', verb: ['Reading', 'Read'], detail: 'x/y.ts' })
  expect(describeTool('Grep', { pattern: 'foo', path: 'src' }, 'C:/dev')).toEqual({ icon: '\uf002', verb: ['Searching', 'Searched'], detail: 'foo in src' })
  expect(describeTool('Glob', { pattern: '**/*.ts' }, 'C:/dev').detail).toBe('**/*.ts')
  expect(describeTool('Skill', { skill: 'plugin-authoring' }, 'C:/dev')).toEqual({ icon: '\uf0e7', verb: ['Using skill', 'Used skill'], detail: 'plugin-authoring' })
  expect(describeTool('AskUserQuestion', { questions: [{ question: 'Which?' }] }, 'C:/dev')).toEqual({ icon: '\uf059', verb: ['Asking you', 'Asked you'], detail: 'Which?' })
  expect(describeTool('WebFetch', { url: 'https://a.b/c' }, 'C:/dev')).toEqual({ icon: '\uf0ac', verb: ['Fetching', 'Fetched'], detail: 'https://a.b/c' })
  expect(describeTool('WebSearch', { query: 'cats' }, 'C:/dev')).toEqual({ icon: '\uf0ac', verb: ['Searching', 'Searched'], detail: 'cats' })
  expect(describeTool('mcp__plugin_context7_context7__query-docs', {}, 'C:/dev')).toEqual({ icon: '\uf1e6', verb: ['Calling', 'Called'], detail: 'plugin_context7_context7 query-docs' })
  expect(describeTool('Mystery', { n: 3, s: 'x'.repeat(80), t: 'short' }, 'C:/dev')).toEqual({ icon: '\uf111', verb: ['Using', 'Used'], detail: 'Mystery short' })
  expect(describeTool('Mystery', null, 'C:/dev').detail).toBe('Mystery')
})

test('describeTool survives input that is not the expected shape', () => {
  expect(describeTool('Bash', undefined, 'C:/dev').detail).toBe('')
  expect(describeTool('Read', {}, 'C:/dev').detail).toBe('')
  expect(describeTool('AskUserQuestion', { questions: [] }, 'C:/dev').detail).toBe('')
})

test('rowText: words per state', () => {
  const d = describeTool('Bash', BASH, 'C:/dev')

  expect(rowText(d, 'running', 80)).toBe('\uf120 Running Show status')
  expect(rowText(d, 'done', 80)).toBe('\uf120 Ran Show status')
  expect(rowText(d, 'failed', 80)).toBe('\uf120 Ran Show status ✗')
  expect(rowText(d, 'stopped', 80)).toBe('\uf120 Ran Show status (stopped)')
})

test('test_long_command_is_cut_to_the_row', () => {
  const d = describeTool('Bash', { command: 'a'.repeat(200) + '\nsecond' }, 'C:/dev')

  expect(rowText(d, 'done', 40).length).toBeLessThanOrEqual(40)
  expect(rowText(d, 'done', 40).endsWith('…')).toBe(true)
  expect(rowText(d, 'done', 40)).not.toContain('second')
})

test('a running row and a done row: the icon and the verb in the permission colour, the detail in text', async ($, on) => {
  engine(on)

  const running = await $.ui.mount(TOOL('Bash', BASH, { isRunning: true }))
  const box = await running.find({ type: 'Box' })
  expect(box?.props.flexDirection).toBe('row')
  expect((await running.find({ type: 'Text', text: /^\uf120 $/ }))?.props.color).toBe(INK.permissionMark)

  const verb = await running.find({ type: 'Text', text: /^Running$/ })
  expect(verb?.props.bold).toBe(true)
  expect(verb?.props.color).toBe(INK.permission)
  expect((await running.find({ type: 'Text', text: /Show status/ }))?.props.color).toBe(INK.text)
  expect(await running.find({ type: 'Text', text: /✗|stopped/ })).toBeUndefined()
  await running.unmount()

  const done = await $.ui.mount(TOOL('Bash', BASH))
  const ran = await done.find({ type: 'Text', text: /^Ran$/ })
  expect(ran?.props.bold).toBe(true)
  expect(ran?.props.color).toBe(INK.permission)
  expect(await done.find({ type: 'Text', text: /^Running$/ })).toBeUndefined()
  await done.unmount()
})

test('rows that never fold into a count line: the icon and the verb in the permission colour', async ($, on) => {
  // Reads, searches and (in fullscreen) shell commands fold into the engine's ToolGroup line, which the mod leaves
  // alone (the user's decision of 2026-12-06); these rows stay the mod's, AskUserQuestion's among them.
  engine(on)

  const rows: [string, unknown, RegExp, RegExp][] = [
    ['AskUserQuestion', { questions: [{ question: 'Which?' }] }, /^\uf059 $/, /^Asked you$/],
    ['Edit', { file_path: 'C:/dev/a.py' }, /^\uf040 $/, /^Edited$/],
    ['Write', { file_path: 'C:/dev/n.md' }, /^\uf15c $/, /^Wrote$/],
    ['Skill', { skill: 'tdd' }, /^\uf0e7 $/, /^Used skill$/],
    ['WebFetch', { url: 'https://a.b/c' }, /^\uf0ac $/, /^Fetched$/],
    // The fallback for a tool with no words of its own, as `Used SendMessage afeff8eb4d7280f44` was drawn.
    ['SendMessage', { to: 'afeff8eb4d7280f44', message: 'x'.repeat(80) }, /^\uf111 $/, /^Used$/],
  ]

  for (const [tool, input, icon, verb] of rows) {
    const ui = await $.ui.mount(TOOL(tool, input))
    expect([tool, (await ui.find({ type: 'Text', text: icon }))?.props.color]).toEqual([tool, INK.permissionMark])
    expect([tool, (await ui.find({ type: 'Text', text: verb }))?.props.color]).toEqual([tool, INK.permission])
    await ui.unmount()
  }
})

test('the detail is cut to the viewport width', async ($, on) => {
  engine(on)

  const ui = await $.ui.mount(TOOL('Bash', { command: 'b'.repeat(300) }, {}, { viewport: { columns: 50, rows: 20 } }))
  const detail = await ui.find({ type: 'Text', text: /b{5}/ })
  expect(detail?.text.endsWith('…')).toBe(true)
  expect(detail?.text.length).toBeLessThan(50)
  await ui.unmount()
})

test('test_failed_call_adds_a_mark', async ($, on) => {
  engine(on)

  const failed = await $.ui.mount(TOOL('Bash', BASH, { isErrored: true }))
  const mark = await failed.find({ type: 'Text', text: /✗/ })
  expect(mark?.text).toBe(' ✗')
  expect(mark?.props.color).toBe(INK.errorMark)
  expect((await failed.find({ type: 'Text', text: /^Ran$/ }))?.props.color).toBe(INK.permission)
  await failed.unmount()

  const stopped = await $.ui.mount(TOOL('Bash', BASH, { isInterrupted: true }))
  const note = await stopped.find({ type: 'Text', text: /stopped/ })
  expect(note?.text).toBe(' (stopped)')
  expect(note?.props.color).toBe(INK.text)
  await stopped.unmount()
})

test("expanded rows, tasks and other surfaces are the engine's", async ($, on) => {
  engine(on)

  const same = async (mount: Parameters<typeof $.ui.mount>[0]) => {
    const ui = await $.ui.mount(mount)
    const own = await ui.find({ type: 'Text', text: /^engine$/ })
    const row = await ui.find({ type: 'Text', text: /Ran|Running/ })
    await ui.unmount()

    return own?.text === 'engine' && row === undefined
  }

  expect(await same(TOOL('Bash', BASH, { isExpanded: true }))).toBe(true)
  expect(await same(TOOL('Task', { description: 'dig' }))).toBe(true)
  expect(await same({ ...TOOL('Bash', BASH), surface: 'desktop' })).toBe(true)
  expect(await same(TOOL('Bash', BASH, { isExpanded: false }))).toBe(false)
})

// The diff redrawn (#416, spec #409): an Edit or Write result's patch drawn by the mod in its own colours, under any
// theme, from the ToolResult render's `output`.

/**
 * An Edit result as the engine hands it to a ToolResult hook: the record d.ts 2.1.352 types as BuiltinToolResults.Edit
 * (31076), whose keys a probe mod read off a live render on 2.1.353 (filePath, oldString, newString, originalFile,
 * structuredPatch, userModified, replaceAll: agent-wiki claude-setup/2026-12-18-better-tui-bundled-font.md, the Fable
 * agent's probe, picture redraw-02.png). Its one hunk is the probe's own edit: `river` to `mountain` on line 2.
 */
const EDIT = {
  filePath: 'C:/dev/a.txt',
  oldString: 'near the river',
  newString: 'near the mountain',
  originalFile: 'line one stays the same\nthe quick brown fox jumps over the lazy dog near the river\nline three stays the same\n',
  structuredPatch: [
    {
      oldStart: 1,
      oldLines: 3,
      newStart: 1,
      newLines: 3,
      lines: [' line one stays the same', '-the quick brown fox jumps over the lazy dog near the river', '+the quick brown fox jumps over the lazy dog near the mountain', ' line three stays the same'],
    },
  ],
  userModified: false,
  replaceAll: false,
}

/** The ToolResult render (d.ts 2.1.352, 15404 to 15446): the call's id, its tool, its `output`, `isErrored`, `isExpanded`. */
const RESULT = (tool: string, output: unknown, props: object = {}, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'ToolResult',
    requestId: 'r1',
    props: { tool_use_id: 'r1', tool, output, isErrored: false, isExpanded: false, ...props },
    viewport: { columns: 120, rows: 40 },
    ...extra,
  }) as const

/** The dark theme's diff fills as Claude Code draws them on #0C0C0C (2.1.352, palette.test.tsx's MEASURED). */
const DARK_FILLS = { added: '#184c19', removed: '#7a2936', addedWord: '#147d19', removedWord: '#a53c4b' }

test('on #0C0C0C an Edit diff draws its changed line on the dark theme fills, the changed word on its word fill', async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  const ui = await $.ui.mount(RESULT('Edit', EDIT))
  // The words both lines share, the removed line's first.
  const [removed, added] = await ui.findAll({ type: 'Text', text: /^the quick brown fox jumps over the lazy dog near the $/ })
  const word = await ui.find({ type: 'Text', text: /^river$/ })
  const newWord = await ui.find({ type: 'Text', text: /^mountain$/ })
  expect([removed?.props.backgroundColor, word?.props.backgroundColor]).toEqual([DARK_FILLS.removed, DARK_FILLS.removedWord])
  expect([added?.props.backgroundColor, newWord?.props.backgroundColor]).toEqual([DARK_FILLS.added, DARK_FILLS.addedWord])

  for (const text of [removed, word, added, newWord]) {
    expect(contrast(text?.props.color as string, text?.props.backgroundColor as string)).toBeGreaterThanOrEqual(4.5)
  }

  await ui.unmount()
})

/**
 * A Write result that updated a file, in the record d.ts 2.1.352 types as BuiltinToolResults.Write (32358): `type`
 * `update`, the path, the content written, its patch against `originalFile`. Its hunk drops the old second line and adds
 * two in its place.
 */
const WRITE = {
  type: 'update',
  filePath: 'C:/dev/n.md',
  content: '# Notes\nfirst new line\nsecond new line\n',
  originalFile: '# Notes\nold line\n',
  structuredPatch: [{ oldStart: 1, oldLines: 2, newStart: 1, newLines: 3, lines: [' # Notes', '-old line', '+first new line', '+second new line'] }],
}

test('a Write that updated a file draws its diff too, each line numbered as Claude Code numbers it', async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  const ui = await $.ui.mount(RESULT('Write', WRITE))
  // The removed line by its number in the old file, the others by theirs in the new.
  const texts = (await ui.findAll({ type: 'Text' })).map(t => t.text)
  expect(texts).toContain('1 ')
  expect((await ui.find({ type: 'Text', text: /^first new line$/ }))?.props.backgroundColor).toBe(DARK_FILLS.added)
  expect((await ui.find({ type: 'Text', text: /^second new line$/ }))?.props.backgroundColor).toBe(DARK_FILLS.added)
  expect((await ui.find({ type: 'Text', text: /^old line$/ }))?.props.backgroundColor).toBe(DARK_FILLS.removed)
  const rows = (await ui.findAll({ type: 'Box' })).map(box => box.text.replace(/\s+$/, ''))
  expect(rows.filter(row => /^\d/.test(row))).toEqual(['1  # Notes', '2 -old line', '2 +first new line', '3 +second new line'])
  await ui.unmount()
})

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} the gutter, the line above the diff and the note under a file's last line read at 4.5:1, never faint`, async ($, on) => {
    // Claude Code draws its gutter and "\ No newline at end of file" in the terminal's foreground, faint: #666666 on
    // Campbell, 3.41:1 (agent-wiki shared/notes/claude-code/2026-12-19-colours-without-custom-theme.md, B).
    world(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const hunk = EDIT.structuredPatch[0] as (typeof EDIT.structuredPatch)[number]
    const ui = await $.ui.mount(RESULT('Edit', { ...EDIT, structuredPatch: [{ ...hunk, lines: [...hunk.lines, '\\ No newline at end of file'] }] }))

    const drawn = [
      await ui.find({ type: 'Text', text: /^1 $/ }),
      await ui.find({ type: 'Text', text: /^3 $/ }),
      await ui.find({ type: 'Text', text: /^Added 1 line, removed 1 line$/ }),
      await ui.find({ type: 'Text', text: /^\\ No newline at end of file$/ }),
    ]

    for (const text of drawn) {
      const colour = text?.props.color as string
      expect([text?.text, contrast(colour, background.toLowerCase()) >= 4.5 ? 'reads' : colour, text?.props.dimColor]).toEqual([text?.text, 'reads', undefined])
    }

    await ui.unmount()
  })
}

/** An Edit that rewrote 60 lines: a long diff, 120 rows. */
const LONG = {
  ...EDIT,
  structuredPatch: [
    {
      oldStart: 1,
      oldLines: 60,
      newStart: 1,
      newLines: 60,
      lines: [...Array.from({ length: 60 }, (_, i) => `-old line ${i + 1}`), ...Array.from({ length: 60 }, (_, i) => `+new line ${i + 1}`)],
    },
  ],
}

test('a long diff folds under its first rows with the count of the rest, and ctrl+o (isExpanded) draws it whole', async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const numbered = async (ui: { findAll: (q: { type: string }) => Promise<{ text: string }[]> }) =>
    (await ui.findAll({ type: 'Box' })).map(box => box.text).filter(text => /^\s*\d+ [-+ ]/.test(text))

  const folded = await $.ui.mount(RESULT('Edit', LONG))
  const shown = (await numbered(folded)).length
  const fold = await folded.find({ type: 'Text', text: /lines \(ctrl\+o to expand\)$/ })
  expect(shown).toBeGreaterThan(0)
  expect(shown).toBeLessThan(120)
  expect(fold?.text).toBe(`… +${120 - shown} lines (ctrl+o to expand)`)
  // What the line above the diff says is the whole diff's.
  expect((await folded.find({ type: 'Text', text: /^Added/ }))?.text).toBe('Added 60 lines, removed 60 lines')
  await folded.unmount()

  const whole = await $.ui.mount(RESULT('Edit', LONG, { isExpanded: true }))
  expect((await numbered(whole)).length).toBe(120)
  expect(await whole.find({ type: 'Text', text: /ctrl\+o to expand/ })).toBeUndefined()
  await whole.unmount()

  // A short diff never folds.
  const short = await $.ui.mount(RESULT('Edit', EDIT))
  expect((await numbered(short)).length).toBe(4)
  expect(await short.find({ type: 'Text', text: /ctrl\+o to expand/ })).toBeUndefined()
  await short.unmount()
})

test('two hunks have a gap between them; a line rewritten, not edited, has no changed words, only its line fill', async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const output = {
    ...EDIT,
    structuredPatch: [
      { oldStart: 2, oldLines: 1, newStart: 2, newLines: 1, lines: ['-alpha beta gamma', '+alpha BETA gamma'] },
      { oldStart: 40, oldLines: 1, newStart: 40, newLines: 1, lines: ['-completely different words here', '+nothing at all alike'] },
    ],
  }
  const ui = await $.ui.mount(RESULT('Edit', output))
  const rows = (await ui.findAll({ type: 'Box' })).map(box => box.text).filter(text => /^(\s*\d+ [-+]|\.\.\.)/.test(text))
  expect(rows).toEqual([' 2 -alpha beta gamma', ' 2 +alpha BETA gamma', '...', '40 -completely different words here', '40 +nothing at all alike'])
  expect((await ui.find({ type: 'Text', text: /^BETA$/ }))?.props.backgroundColor).toBe(DARK_FILLS.addedWord)
  expect((await ui.find({ type: 'Text', text: /^nothing at all alike$/ }))?.props.backgroundColor).toBe(DARK_FILLS.added)
  expect((await ui.find({ type: 'Text', text: /^completely different words here$/ }))?.props.backgroundColor).toBe(DARK_FILLS.removed)
  await ui.unmount()
})

test('a line wider than the viewport is drawn whole, wrapping inside a row as wide as the viewport less the margins', async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const wide = `${'word '.repeat(40)}end`
  const hunk = EDIT.structuredPatch[0] as (typeof EDIT.structuredPatch)[number]
  const output = { ...EDIT, structuredPatch: [{ ...hunk, lines: [` ${wide}`] }] }

  for (const columns of [60, 120]) {
    const ui = await $.ui.mount(RESULT('Edit', output, {}, { viewport: { columns, rows: 40 } }))
    const text = await ui.find({ type: 'Text', text: new RegExp(`^${wide}$`) })
    expect([columns, text?.text, text?.props.wrap ?? 'wrap', text?.props.maxLines]).toEqual([columns, wide, 'wrap', undefined])
    // The row: Claude Code's diff starts 5 cells in and stops 7 short of the edge (2.1.353, Q13's compare-dark.png).
    const row = (await ui.findAll({ type: 'Box' })).find(box => box.text === `1  ${wide}`)
    expect([columns, row?.props.paddingLeft, row?.props.width]).toEqual([columns, 5, columns - 7])
    await ui.unmount()
  }
})

test("a result with no patch, or one whose shape the mod does not know, is Claude Code's", async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  const engine = async (mount: Parameters<typeof $.ui.mount>[0]) => {
    const ui = await $.ui.mount(mount)
    const own = await ui.find({ type: 'Text', text: /^engine$/ })
    await ui.unmount()

    return own !== undefined
  }
  const hunk = EDIT.structuredPatch[0] as (typeof EDIT.structuredPatch)[number]

  expect(await engine(RESULT('Edit', EDIT))).toBe(false)
  // A Write that made a file (Claude Code lists its lines), and one that changed nothing (d.ts: an empty patch).
  expect(await engine(RESULT('Write', { ...WRITE, type: 'create', originalFile: null, structuredPatch: [] }))).toBe(true)
  expect(await engine(RESULT('Write', { ...WRITE, structuredPatch: [] }))).toBe(true)
  // Held for review (d.ts `staged`): the file is unchanged.
  expect(await engine(RESULT('Edit', { ...EDIT, staged: true }))).toBe(true)
  // Shapes the mod does not know.
  expect(await engine(RESULT('Edit', null))).toBe(true)
  expect(await engine(RESULT('Edit', 'Edited the file'))).toBe(true)
  expect(await engine(RESULT('Edit', { ...EDIT, structuredPatch: 'patch' }))).toBe(true)
  expect(await engine(RESULT('Edit', { ...EDIT, structuredPatch: [{ ...hunk, lines: ['?what'] }] }))).toBe(true)
  expect(await engine(RESULT('Edit', { ...EDIT, structuredPatch: [{ ...hunk, newStart: '1' }] }))).toBe(true)
  expect(await engine(RESULT('Edit', { ...EDIT, filePath: undefined }))).toBe(true)
  // An error's text, another tool's result, another surface.
  expect(await engine(RESULT('Edit', EDIT, { isErrored: true }))).toBe(true)
  expect(await engine(RESULT('Bash', { stdout: '', stderr: '', interrupted: false, structuredPatch: EDIT.structuredPatch }))).toBe(true)
  expect(await engine({ ...RESULT('Edit', EDIT), surface: 'desktop' })).toBe(true)
})

test("under NO_COLOR a diff is Claude Code's: its fills are how it reads", async ($, on) => {
  world(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C', NO_COLOR: '1' } })
  await start($)

  const ui = await $.ui.mount(RESULT('Edit', EDIT))
  expect((await ui.find({ type: 'Text', text: /^engine$/ }))?.text).toBe('engine')
  await ui.unmount()
})

/**
 * The least OKLab distance a changed-word fill keeps from its line fill (the owner's ruling of 2026-12-19, #403: the
 * repo's "apart" step; theme.test.tsx's WORD_STEP).
 */
const WORD_STEP = 0.07

/** The four fills an Edit diff draws on a background, each read off the drawn Text, with the text drawn on each. */
async function drawnFills($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], background: string) {
  world(on, { env: { TERMINAL_BACKGROUND: background } })
  await start($)
  const ui = await $.ui.mount(RESULT('Edit', EDIT))
  const [removed, added] = await ui.findAll({ type: 'Text', text: /^the quick brown fox jumps over the lazy dog near the $/ })
  const fill = async (text: RegExp) => {
    const found = await ui.find({ type: 'Text', text })
    return { fill: found?.props.backgroundColor as string, text: found?.props.color as string }
  }
  const drawn = {
    removed: { fill: removed?.props.backgroundColor as string, text: removed?.props.color as string },
    added: { fill: added?.props.backgroundColor as string, text: added?.props.color as string },
    removedWord: await fill(/^river$/),
    addedWord: await fill(/^mountain$/),
  }
  await ui.unmount()

  return drawn
}

/**
 * better-tui-light's four diff fills, which 1.1.6 worked out in Python from the published formulas, apart from the mod
 * (theme.test.tsx's DIFF_WORDS_ON and LINES_ON, the line fills as drawn): the redraw draws the same on light.
 */
const LIGHT_FILLS = {
  '#f6f5f3': { added: '#89c087', removed: '#f3969d', addedWord: '#4eae4d', removedWord: '#e97884' },
  '#FAFAFA': { added: '#8dc48b', removed: '#f598a0', addedWord: '#4fae4e', removedWord: '#e87983' },
  '#d0d0d0': { added: '#79af77', removed: '#f3969e', addedWord: '#4fae4d', removedWord: '#e97884' },
  '#d5ccba': { added: '#79ad76', removed: '#f3969e', addedWord: '#4fae4d', removedWord: '#e97983' },
} as const

for (const [background, fills] of Object.entries(LIGHT_FILLS)) {
  test(`on ${background} the diff's fills are 1.1.6's, the generated light theme's`, async ($, on) => {
    const drawn = await drawnFills($, on, background)

    expect(Object.fromEntries(Object.entries(drawn).map(([name, { fill }]) => [name, fill]))).toEqual(fills)
  })
}

for (const background of ['#0C0C0C', '#1e1e1e', '#002b36', '#3a3a3a', '#f6f5f3', '#FAFAFA', '#ffffff', '#e0e0e0', '#d0d0d0', '#c8c8c8', '#d5ccba']) {
  test(`on ${background} the diff text reads at 4.5:1 on all four fills, each word fill further from the background than its line, ${WORD_STEP} or more from it`, async ($, on) => {
    const drawn = await drawnFills($, on, background)
    const bg = background.toLowerCase()

    for (const [name, { fill, text }] of Object.entries(drawn)) {
      expect([name, /^#[0-9a-f]{6}$/.test(fill), contrast(text, fill) >= 4.5 ? 'reads' : contrast(text, fill)]).toEqual([name, true, 'reads'])
    }

    for (const [line, word] of [['added', 'addedWord'], ['removed', 'removedWord']] as const) {
      const [l, w] = [drawn[line].fill, drawn[word].fill]
      const further = contrast(w, bg) > contrast(l, bg)
      expect([word, further, distance(l, w) >= WORD_STEP ? 'apart' : distance(l, w)]).toEqual([word, true, 'apart'])
    }
  })
}
