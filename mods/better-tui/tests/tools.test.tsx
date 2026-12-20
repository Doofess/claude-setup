import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { describeTool, palette, REFERENCE, rowText } from '../hooks/register'
import { contrast, distance } from './colours'
import { engine, ICONS, start } from './engine'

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

// Nothing sits beneath the plugin: this hook stands for the engine (the shared fixture's `engine` reads files too).
const toolEngine = (on: Parameters<TestBody>[1]) => {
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
  toolEngine(on)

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

test('a call whose output is present reads in the past tense, though isRunning says it runs (#443)', async ($, on) => {
  // The d.ts (2.1.353, line 15441, ToolUse props `output`): "undefined while it runs". Observed on 2.1.353 (agent-wiki
  // shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, follow-up items 3 and 5): with any
  // plugin's `session.append` hook loaded, a finished WebFetch or Edit row comes with `isRunning` true and its output.
  // The outputs are the d.ts's BuiltinToolResults shapes (2.1.353: WebFetch line 32400, Edit line 31192), less their
  // optional keys.
  toolEngine(on)

  const FETCHED = { bytes: 577, code: 200, codeText: 'OK', result: 'Example Domain', durationMs: 300, url: 'https://example.com/' }
  const EDITED = {
    filePath: 'C:/dev/a.txt',
    oldString: 'alpha line',
    newString: 'ALPHA line',
    originalFile: 'alpha line\n',
    structuredPatch: [],
    userModified: false,
    replaceAll: false,
  }
  const rows: [string, unknown, unknown, string, string][] = [
    ['WebFetch', { url: 'https://example.com/', prompt: 'title' }, FETCHED, 'Fetched', 'Fetching'],
    ['Edit', { file_path: 'C:/dev/a.txt', old_string: 'alpha line', new_string: 'ALPHA line' }, EDITED, 'Edited', 'Editing'],
  ]
  const verbs = /^(Fetched|Fetching|Edited|Editing)$/

  for (const [tool, input, output, past, present] of rows) {
    const finished = await $.ui.mount(TOOL(tool, input, { isRunning: true, output }))
    expect([tool, (await finished.find({ type: 'Text', text: verbs }))?.text]).toEqual([tool, past])
    await finished.unmount()

    // Still running: no output yet, the present tense.
    const running = await $.ui.mount(TOOL(tool, input, { isRunning: true }))
    expect([tool, (await running.find({ type: 'Text', text: verbs }))?.text]).toEqual([tool, present])
    await running.unmount()
  }
})

test('rows that never fold into a count line: the icon and the verb in the permission colour', async ($, on) => {
  // Reads, searches and (in fullscreen) shell commands fold into the engine's ToolGroup line, which the mod redraws
  // only in Claude Code's words (#419); these rows stay the mod's, AskUserQuestion's among them.
  toolEngine(on)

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
  toolEngine(on)

  const ui = await $.ui.mount(TOOL('Bash', { command: 'b'.repeat(300) }, {}, { viewport: { columns: 50, rows: 20 } }))
  const detail = await ui.find({ type: 'Text', text: /b{5}/ })
  expect(detail?.text.endsWith('…')).toBe(true)
  expect(detail?.text.length).toBeLessThan(50)
  await ui.unmount()
})

test('test_failed_call_adds_a_mark', async ($, on) => {
  toolEngine(on)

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
  toolEngine(on)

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

/**
 * The full view's row (ctrl+o) in the fullscreen layout, where every picture of agent-wiki
 * shared/notes/claude-code/2026-12-20-tool-result-pictures-2.1.353.md was taken: the ToolUse's `isExpanded` (d.ts
 * 2.1.353 at 15400) and the viewport's `isFullscreen` (16650).
 */
const EXPANDED = (tool: string, input: unknown, props: object = {}) => TOOL(tool, input, { isExpanded: true, ...props }, { viewport: { columns: 120, rows: 45, isFullscreen: true } })

/**
 * The folded view's group of call `id` (d.ts 2.1.353 ToolGroup at 15523, `isExpanded` false), as the main screen draws
 * it before the full view opens. In the fullscreen layout ctrl+o folds no run: each call the group listed is a row of
 * its own there, its result its own ToolResult (the ToolGroup's remark at 15518), so its row is one the mod may draw.
 */
const foldedFirst = async ($: Parameters<TestBody>[0], id = 't1') => {
  const call = { tool_use_id: id, tool: 'Bash', input: BASH, isRunning: false, isErrored: false, isInterrupted: false, output: {} }
  const group = { plugin: 'better-tui', surface: 'terminal', component: 'ToolGroup', requestId: `g-${id}`, viewport: { columns: 120, rows: 45, isFullscreen: true } } as const

  await (await $.ui.mount({ ...group, props: { calls: [call], isActive: false, isExpanded: false, isCallsOnly: true } })).unmount()
}

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} a call's row in the full view keeps Claude Code's words, its bullet in the palette's success or error`, async ($, on) => {
    // Claude Code's rows (2.1.353, bash-short-dark-ctrlo.png, ps-long-light-ctrlo.png, grep-dark-ctrlo.png,
    // glob-dark-ctrlo.png, bash-exit1-dark-ctrlo.png and their light pictures): `● Bash(python --version)`, the bullet in
    // the theme's `success` or, for a call that errored, `error`, the tool's name bold and the rest in no colour. Grep
    // and Glob both read `Search(pattern: "…")`; the inputs are the demo's (sessions 02886780-..., 228bc76a-...,
    // 0ed1f8de-..., 067e6442-...).
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    await foldedFirst($)
    const ink = palette(background.toLowerCase())

    for (const [tool, input, props, row, name, mark] of [
      ['Bash', { command: 'python --version', description: 'Show Python version' }, {}, '● Bash(python --version)', 'Bash', ink.successMark],
      ['PowerShell', { command: 'python -I -m this', description: 'Print the Zen of Python' }, {}, '● PowerShell(python -I -m this)', 'PowerShell', ink.successMark],
      ['Grep', { pattern: 'beta', output_mode: 'content' }, {}, '● Search(pattern: "beta")', 'Search', ink.successMark],
      ['Glob', { pattern: '*' }, {}, '● Search(pattern: "*")', 'Search', ink.successMark],
      ['Bash', { command: 'python -I -c raise' }, { isErrored: true }, '● Bash(python -I -c raise)', 'Bash', ink.errorMark],
    ] as const) {
      const ui = await $.ui.mount(EXPANDED(tool, input, props))
      expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
      expect([tool, (await ui.find({ type: 'Box' }))?.text]).toEqual([tool, row])
      const bullet = await ui.find({ type: 'Text', text: /^● $/ })
      expect([row, bullet?.props.color, contrast(bullet?.props.color as string, background.toLowerCase()) >= 3]).toEqual([row, mark, true])
      const bold = await ui.find({ type: 'Text', text: new RegExp(`^${name}$`) })
      expect([row, bold?.props.bold, bold?.props.color]).toEqual([row, true, undefined])
      expect([row, (await ui.find({ type: 'Text', text: /^\(/ }))?.props.color]).toEqual([row, undefined])
      await ui.unmount()
    }
  })
}

test("a row an expanded group listed draws its result inline, so it is Claude Code's", async ($, on) => {
  // Under --verbose (fullscreen too) 2.1.353 raises the ToolGroup first, `isExpanded` true and its calls' ids in
  // `calls[].tool_use_id`, then a ToolUse per call that draws its result inline, with no ToolResult; in ctrl+o no
  // group is raised and each result is its own ToolResult (agent-wiki
  // shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, Q2: p-verbose.png, p-ctrlo.png;
  // d.ts 2.1.353 ToolUse `output` and ToolGroupCall `tool_use_id` at 21370). A row of the mod's there would drop it.
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const bash = { command: 'python --version', description: 'Show Python version' }
  const output = { stdout: 'Python 3.13.15', stderr: '', interrupted: false, isImage: false }
  const group = (isExpanded: boolean, id: string) =>
    ({
      plugin: 'better-tui',
      surface: 'terminal',
      component: 'ToolGroup',
      requestId: `g-${id}`,
      props: { calls: [{ tool_use_id: id, tool: 'Bash', input: bash, isRunning: false, isErrored: false, isInterrupted: false, output }], isActive: false, isExpanded, isCallsOnly: true },
      viewport: { columns: 120, rows: 45, isFullscreen: true },
    }) as const
  const row = (id: string) => ({ ...EXPANDED('Bash', bash, { tool_use_id: id }), requestId: id })

  // A folded group lists its calls too: their rows in ctrl+o are standalone, the mod's.
  await (await $.ui.mount(group(false, 'folded'))).unmount()
  expect(await drawnByEngine($, row('folded'))).toBe(false)

  await (await $.ui.mount(group(true, 't1'))).unmount()
  expect(await drawnByEngine($, row('t1'))).toBe(true)

  // A group drawn again unfolded (a hook unfolded it) makes its rows inline: the latest draw wins.
  await (await $.ui.mount(group(true, 'folded'))).unmount()
  expect(await drawnByEngine($, row('folded'))).toBe(true)
})

test("a row drawn before any group that lists it is Claude Code's, inline or not, until a group tells", async ($, on) => {
  // Nothing promises the group is drawn before its rows: engine-scout saw it so in six demos of 2.1.353 but tried no
  // reload or scroll (agent-wiki shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, Q2),
  // and lazy fullscreen drawing draws the newest row first (cards.test.tsx's rows drawn out of order).
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const bash = { command: 'python --version', description: 'Show Python version' }
  const output = { stdout: 'Python 3.13.15', stderr: '', interrupted: false, isImage: false }
  const call = { tool_use_id: 'x', tool: 'Bash', input: bash, isRunning: false, isErrored: false, isInterrupted: false, output }
  const group = (isExpanded: boolean) =>
    ({
      plugin: 'better-tui',
      surface: 'terminal',
      component: 'ToolGroup',
      requestId: 'g-x',
      props: { calls: [call], isActive: false, isExpanded, isCallsOnly: true },
      viewport: { columns: 120, rows: 45, isFullscreen: true },
    }) as const
  const row = { ...EXPANDED('Bash', bash, { tool_use_id: 'x', output }), requestId: 'x' }

  // Before its expanded group (--verbose): its result is inline, so Claude Code's, before the group and after.
  expect(await drawnByEngine($, row)).toBe(true)
  await (await $.ui.mount(group(true))).unmount()
  expect(await drawnByEngine($, row)).toBe(true)
})

test("after a hot reload, which forgets every group, a row in the full view is Claude Code's until its group is drawn again", async ($, on) => {
  // A reload runs `register` again with no session.start, the module's own variables starting over (the plugin-authoring
  // skill's reference.md, 2.1.353), as each test's fresh mod does: no group seen, no session started.
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  const bash = { command: 'python --version', description: 'Show Python version' }

  expect(await drawnByEngine($, EXPANDED('Bash', bash))).toBe(true)

  // The main screen's folded group drawn again: the row is the mod's.
  await foldedFirst($)
  expect(await drawnByEngine($, EXPANDED('Bash', bash))).toBe(false)
})

test("a call's row in the full view the mod has no picture of is Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  await foldedFirst($)
  const bash = { command: 'python --version' }

  expect(await drawnByEngine($, EXPANDED('Bash', bash))).toBe(false)
  // The main screen's full view (no picture).
  expect(await drawnByEngine($, TOOL('Bash', bash, { isExpanded: true }, { viewport: { columns: 120, rows: 45, isFullscreen: false } }))).toBe(true)
  expect(await drawnByEngine($, TOOL('Bash', bash, { isExpanded: true }))).toBe(true)
  // Running or stopped, a Read (its path a link whose address no picture shows), a fetch (its row names every field of
  // the input, nomod-fetchdirect-dark-ctrlo.png, with a reply drawn under its result), another tool.
  expect(await drawnByEngine($, EXPANDED('Bash', bash, { isRunning: true }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Bash', bash, { isInterrupted: true }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Read', { file_path: 'C:\\dev\\a.txt' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('WebFetch', { url: 'https://example.com/', prompt: 'Title?' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Mystery', bash))).toBe(true)
  // An input field no picture shows on the row, a command of two lines, a pattern holding a quote or a backslash, a row
  // wider than the view.
  expect(await drawnByEngine($, EXPANDED('Bash', { ...bash, run_in_background: true }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Bash', { command: 'a\nb' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Grep', { pattern: 'beta', path: 'src' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Glob', { pattern: '*', path: 'src' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Grep', { pattern: 'say "hi"' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Grep', { pattern: '\\d+' }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Bash', { command: 'x'.repeat(115) }))).toBe(true)
  expect(await drawnByEngine($, EXPANDED('Bash', { command: 'x'.repeat(112) }))).toBe(false)
})

test("a call's row in the full view whose output has come is the mod's, though isRunning says it runs (#443)", async ($, on) => {
  // The d.ts (2.1.353, line 15441, ToolUse props `output`): "undefined while it runs". Observed on 2.1.353 (agent-wiki
  // shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, follow-up items 3 and 5): with any
  // plugin's `session.append` hook loaded, a finished row comes with `isRunning` true and its output. The output is the
  // d.ts's BuiltinToolResults Bash shape (2.1.353, line 30967), less its optional keys, as the inline test above holds.
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  await foldedFirst($)
  const bash = { command: 'python --version', description: 'Show Python version' }
  const output = { stdout: 'Python 3.13.15', stderr: '', interrupted: false, isImage: false }

  const ui = await $.ui.mount(EXPANDED('Bash', bash, { isRunning: true, output }))
  expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
  expect((await ui.find({ type: 'Box' }))?.text).toBe('● Bash(python --version)')
  await ui.unmount()

  // Still running: no output yet, Claude Code's.
  expect(await drawnByEngine($, EXPANDED('Bash', bash, { isRunning: true }))).toBe(true)
})

test("under NO_COLOR a call's row in the full view is Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C', NO_COLOR: '1' } })
  await start($)
  await foldedFirst($)

  expect(await drawnByEngine($, EXPANDED('Bash', { command: 'python --version' }))).toBe(true)
})

// The diff redrawn (#416, spec #409): an Edit or Write result's patch drawn by the mod in its own colours, under any
// theme, from the ToolResult render's `output`.

/**
 * An Edit result as the engine hands it to a ToolResult hook: the record d.ts 2.1.352 types as BuiltinToolResults.Edit
 * (31076), whose keys a probe mod read off a live render on 2.1.353 (filePath, oldString, newString, originalFile,
 * structuredPatch, userModified, replaceAll: the Fable agent's probe of 2026-12-19, agent-wiki
 * claude-setup/2026-12-18-better-tui-bundled-font.md). Its one hunk is the probe's own edit: `river` to `mountain` on
 * line 2.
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
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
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
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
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
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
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

test('a long diff draws every row, folded view or full, as Claude Code does', async ($, on) => {
  // Claude Code 2.1.353 drew every row of a 60-line Edit and folded nothing (the live check of 2026-12-19, #416: the
  // diff redraw "with no fold" merged on it, agent-wiki claude-setup/2026-12-18-better-tui-bundled-font.md, spec #409).
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const numbered = async (ui: { findAll: (q: { type: string }) => Promise<{ text: string }[]> }) =>
    (await ui.findAll({ type: 'Box' })).map(box => box.text).filter(text => /^\s*\d+ [-+ ]/.test(text))

  for (const isExpanded of [false, true]) {
    const ui = await $.ui.mount(RESULT('Edit', LONG, { isExpanded }))
    expect([isExpanded, (await numbered(ui)).length]).toEqual([isExpanded, 120])
    expect(await ui.find({ type: 'Text', text: /ctrl\+o|…/ })).toBeUndefined()
    expect((await ui.find({ type: 'Text', text: /^Added/ }))?.text).toBe('Added 60 lines, removed 60 lines')
    await ui.unmount()
  }
})

test('two hunks have a gap between them; a line rewritten, not edited, has no changed words, only its line fill', async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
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
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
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
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  const hunk = EDIT.structuredPatch[0] as (typeof EDIT.structuredPatch)[number]

  expect(await drawnByEngine($,RESULT('Edit', EDIT))).toBe(false)
  // A Write that made a file (Claude Code lists its lines), and one that changed nothing (d.ts: an empty patch).
  expect(await drawnByEngine($,RESULT('Write', { ...WRITE, type: 'create', originalFile: null, structuredPatch: [] }))).toBe(true)
  expect(await drawnByEngine($,RESULT('Write', { ...WRITE, structuredPatch: [] }))).toBe(true)
  // Held for review (d.ts `staged`): the file is unchanged.
  expect(await drawnByEngine($,RESULT('Edit', { ...EDIT, staged: true }))).toBe(true)
  // Shapes the mod does not know.
  expect(await drawnByEngine($,RESULT('Edit', null))).toBe(true)
  expect(await drawnByEngine($,RESULT('Edit', 'Edited the file'))).toBe(true)
  expect(await drawnByEngine($,RESULT('Edit', { ...EDIT, structuredPatch: 'patch' }))).toBe(true)
  expect(await drawnByEngine($,RESULT('Edit', { ...EDIT, structuredPatch: [{ ...hunk, lines: ['?what'] }] }))).toBe(true)
  expect(await drawnByEngine($,RESULT('Edit', { ...EDIT, structuredPatch: [{ ...hunk, newStart: '1' }] }))).toBe(true)
  expect(await drawnByEngine($,RESULT('Edit', { ...EDIT, filePath: undefined }))).toBe(true)
  // An error's text, another tool's result, another surface.
  expect(await drawnByEngine($,RESULT('Edit', EDIT, { isErrored: true }))).toBe(true)
  expect(await drawnByEngine($,RESULT('Bash', { stdout: '', stderr: '', interrupted: false, structuredPatch: EDIT.structuredPatch }))).toBe(true)
  expect(await drawnByEngine($,{ ...RESULT('Edit', EDIT), surface: 'desktop' })).toBe(true)
})

test("under NO_COLOR a diff is Claude Code's: its fills are how it reads", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C', NO_COLOR: '1' } })
  await start($)

  const ui = await $.ui.mount(RESULT('Edit', EDIT))
  expect((await ui.find({ type: 'Text', text: /^engine$/ }))?.text).toBe('engine')
  await ui.unmount()
})

// The other tool results, a notice and the folded line redrawn (#419, spec #409): the mod draws each shape it knows in
// its palette's colours, its text and layout as Claude Code draws them, and hands every other back.

/**
 * One call of a ToolGroup as `ui.render` sees it under `calls` (d.ts 2.1.352 ToolGroupCall at 21287: `tool_use_id`,
 * `tool`, `input`, `isRunning`, `isErrored`, `isInterrupted`, `output`).
 */
const CALL = (tool: string, input: unknown, props: object = {}) => ({
  tool_use_id: `c-${JSON.stringify(input)}`,
  tool,
  input,
  isRunning: false,
  isErrored: false,
  isInterrupted: false,
  output: {},
  ...props,
})

/** The ToolGroup render (d.ts 2.1.352 at 15459 to 15498): its `calls`, `isActive`, `isExpanded` and `isCallsOnly`. */
const GROUP = (calls: ReturnType<typeof CALL>[], props: object = {}, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'ToolGroup',
    requestId: 'g1',
    props: { calls, isActive: false, isExpanded: false, isCallsOnly: true, ...props },
    viewport: { columns: 120, rows: 40 },
    ...extra,
  }) as const

const READS = [CALL('Read', { file_path: 'C:/dev/a.ts' }), CALL('Read', { file_path: 'C:/dev/b.ts' })]

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} the folded line of reads keeps Claude Code's words, its count bold, in the palette's dim grey at 4.5:1`, async ($, on) => {
    // Claude Code's line: two cells in, `Read 1 file` with the count bold, in the theme's inactive grey (2.1.348, #a8a8a8
    // on #0C0C0C, 2.28:1 on #FAFAFA: agent-wiki shared/notes/claude-code/2026-12-16-light-bg-grey-text-2.1.348.md,
    // section 3; the picture docs/images/session-cards.png; the d.ts 2.1.352 ToolGroup's example, `Read 3 files, ran 2
    // shell commands`, at 15448).
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ink = palette(background.toLowerCase())

    for (const [calls, words] of [
      [READS.slice(0, 1), '  Read 1 file'],
      [READS, '  Read 2 files'],
    ] as const) {
      const ui = await $.ui.mount(GROUP([...calls]))
      expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
      expect((await ui.find({ type: 'Box' }))?.text).toBe(words)
      const count = await ui.find({ type: 'Text', text: /^\d$/ })
      expect([count?.props.bold, count?.props.color]).toEqual([true, ink.dim])

      for (const text of await ui.findAll({ type: 'Text' })) {
        expect([text.text, text.props.dimColor, contrast(text.props.color as string, background.toLowerCase()) >= 4.5]).toEqual([text.text, undefined, true])
      }

      await ui.unmount()
    }
  })
}

/**
 * The search Claude Code drew folded with a read: one Grep, then one Read (2.1.353, the live check of 2026-12-19 on
 * #419, after "grep this folder for beta, then read d.txt alone": agent-wiki
 * shared/notes/claude-code/2026-12-19-tool-result-draw-shapes-2.1.353.md, section 1). Each call's input is the d.ts
 * 2.1.353 tool input (Grep at 26391, `pattern`; Read's `file_path`), its call the ToolGroupCall at 21370.
 */
const SEARCH_THEN_READ = [CALL('Grep', { pattern: 'beta' }), CALL('Read', { file_path: 'C:/dev/d.txt' })]

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} the folded line of a search then a read keeps Claude Code's words, its counts bold, in the palette's dim grey at 4.5:1`, async ($, on) => {
    // Claude Code's line (2.1.353, the note above): `Searched for 1 pattern, read 1 file`, two cells in, its two counts
    // bold, all in #a8a8a8 on #0C0C0C, which reads 2.18:1 on a light terminal (agent-wiki
    // claude-setup/2026-12-18-better-tui-bundled-font.md, the live check of 2026-12-19). `Searched for` is in the 2.1.353
    // binary's string pool at offset 113073453; its JS is no text there, so no plural, order or other count wording is.
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ink = palette(background.toLowerCase())

    const ui = await $.ui.mount(GROUP(SEARCH_THEN_READ))
    expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
    expect((await ui.find({ type: 'Box' }))?.text).toBe('  Searched for 1 pattern, read 1 file')
    const counts = await ui.findAll({ type: 'Text', text: /^\d$/ })
    expect(counts.map(count => [count.props.bold, count.props.color])).toEqual([
      [true, ink.dim],
      [true, ink.dim],
    ])

    for (const text of await ui.findAll({ type: 'Text' })) {
      expect([text.text, text.props.color, text.props.dimColor, contrast(text.props.color as string, background.toLowerCase()) >= 4.5]).toEqual([text.text, ink.dim, undefined, true])
    }

    await ui.unmount()
  })
}

/**
 * The calls 2.1.353 folded alone in the demo of 2026-12-20, each with the input the model sent and the result the
 * demo stored (sessions 02886780-... and 1ef6cb41-... for `python --version` by Bash and by PowerShell, 0ed1f8de-...
 * for the Glob, 228bc76a-... for the Grep).
 */
const SHELL_CALL = (tool: string, more: object = {}) =>
  CALL(tool, { command: 'python --version', description: 'Show Python version' }, { output: { stdout: 'Python 3.13.15', stderr: '', interrupted: false, isImage: false }, ...more })
const GLOB_CALL = CALL('Glob', { pattern: '*' }, { output: { filenames: ['a.txt', 'b.txt', 'c.md'], durationMs: 10, numFiles: 3, truncated: false } })
const GREP_CALL = CALL('Grep', { pattern: 'beta', output_mode: 'content' }, { output: { mode: 'content', numFiles: 0, filenames: [], content: 'a.txt:2:beta line', numLines: 1 } })

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} the folded line of shell commands or of one search keeps Claude Code's words, its count bold, in the palette's dim grey`, async ($, on) => {
    // Claude Code's lines (2.1.353, bash-short-dark-collapsed.png, ps-short-*, glob-* and grep-*-collapsed.png, dark and
    // light): `Ran 1 shell command` and `Searched for 1 pattern`, two cells in, the count bold, all in the theme's
    // `inactive`. The plural is the d.ts 2.1.353 ToolGroup's own example, `Read 3 files, ran 2 shell commands` (15512).
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ink = palette(background.toLowerCase())

    for (const [calls, words] of [
      [[SHELL_CALL('Bash')], '  Ran 1 shell command'],
      [[SHELL_CALL('PowerShell')], '  Ran 1 shell command'],
      [[SHELL_CALL('Bash'), { ...SHELL_CALL('PowerShell'), tool_use_id: 'c-2' }], '  Ran 2 shell commands'],
      [[GLOB_CALL], '  Searched for 1 pattern'],
      [[GREP_CALL], '  Searched for 1 pattern'],
    ] as const) {
      const ui = await $.ui.mount(GROUP([...calls]))
      expect([words, (await ui.find({ type: 'Box' }))?.text]).toEqual([words, words])
      const count = await ui.find({ type: 'Text', text: /^\d$/ })
      expect([words, count?.props.bold]).toEqual([words, true])

      for (const text of await ui.findAll({ type: 'Text' })) {
        expect([text.text, text.props.color, text.props.dimColor]).toEqual([text.text, ink.dim, undefined])
      }

      await ui.unmount()
    }
  })
}

test("a folded line of shell commands or searches the mod has no picture of is Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const bash = SHELL_CALL('Bash')

  expect(await drawnByEngine($, GROUP([bash]))).toBe(false)
  // A call in the background, with a time-out, or whose result the line may show more of (a git operation), standard
  // error, a cut run, or no result yet.
  expect(await drawnByEngine($, GROUP([CALL('Bash', { command: 'ls', run_in_background: true }, { output: bash.output })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Bash', { command: 'ls', timeout: 5000 }, { output: bash.output })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([SHELL_CALL('Bash', { output: { ...bash.output, gitOperation: { commit: { sha: 'abc1234', kind: 'committed' } } } })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([SHELL_CALL('Bash', { output: { ...bash.output, stderr: 'warning' } })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([SHELL_CALL('Bash', { output: { ...bash.output, interrupted: true } })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([SHELL_CALL('Bash', { output: undefined })]))).toBe(true)
  // Shell commands with reads or searches (no picture shows their order), two searches (`patterns`, no picture shows),
  // a search with a folder or a filter of its own.
  expect(await drawnByEngine($, GROUP([bash, ...READS]))).toBe(true)
  expect(await drawnByEngine($, GROUP([GLOB_CALL, bash]))).toBe(true)
  expect(await drawnByEngine($, GROUP([GLOB_CALL, { ...GREP_CALL, tool_use_id: 'c-2' }]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Glob', { pattern: '*', path: 'src' })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Grep', { pattern: 'beta', glob: '*.ts' })]))).toBe(true)
  // A failed call: the group then holds more than its calls (`isCallsOnly` false, d.ts 2.1.353 at 15552), and 2.1.353
  // draws a refused call as `Did not run 1 call` and its reason, a failed one as `Ran 1 shell command · 1 failed`
  // (refused-dark-collapsed.png, bash-exit1-dark-collapsed.png), which no prop tells apart.
  expect(await drawnByEngine($, GROUP([SHELL_CALL('Bash', { isErrored: true })], { isCallsOnly: false }))).toBe(true)
})

/** Whether the engine's own drawing (the fixture's `engine` Text) stands where `mount` draws. */
const drawnByEngine = async ($: Parameters<TestBody>[0], mount: Parameters<Parameters<TestBody>[0]['ui']['mount']>[0]) => {
  const ui = await $.ui.mount(mount)
  const own = await ui.find({ type: 'Text', text: /^engine$/ })
  await ui.unmount()

  return own !== undefined
}

test("a folded line the mod does not know is Claude Code's: other calls, a live, unfolded or mixed group, a failure", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  expect(await drawnByEngine($, GROUP(READS))).toBe(false)
  expect(await drawnByEngine($, GROUP(SEARCH_THEN_READ))).toBe(false)
  // Searches with reads but one search then one read: words, plurals and orders the mod has no picture of.
  const [grep, read] = SEARCH_THEN_READ as [(typeof SEARCH_THEN_READ)[number], (typeof SEARCH_THEN_READ)[number]]
  expect(await drawnByEngine($, GROUP([grep]))).toBe(false)
  expect(await drawnByEngine($, GROUP([read, grep]))).toBe(true)
  expect(await drawnByEngine($, GROUP([grep, ...READS]))).toBe(true)
  expect(await drawnByEngine($, GROUP([grep, CALL('Grep', { pattern: 'gamma' }), read]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Glob', { pattern: '*.txt' }), read]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Grep', {}), read]))).toBe(true)
  expect(await drawnByEngine($, GROUP([grep, CALL('Read', {})]))).toBe(true)
  // A search then a read whose search has a folder or a filter of its own, which the line may name (as `isSearch` turns
  // away for a search alone): the Grep input's `path`, `glob`, `type` and `-i` (d.ts 2.1.353 Grep input at 26391).
  for (const filter of [{ path: 'src' }, { glob: '*.ts' }, { type: 'ts' }, { '-i': true }]) {
    expect([filter, await drawnByEngine($, GROUP([CALL('Grep', { pattern: 'beta', ...filter }), read]))]).toEqual([filter, true])
  }
  expect(await drawnByEngine($, GROUP([...READS, CALL('Bash', { command: 'ls' })]))).toBe(true)
  // A search still running, failed or stopped beside its read.
  for (const state of [{ isRunning: true }, { isErrored: true }, { isInterrupted: true }]) {
    expect([state, await drawnByEngine($, GROUP([{ ...grep, ...state }, read]))]).toEqual([state, true])
  }
  // The live group (it can show the current task's summary), an unfolded one, one holding more than its calls.
  expect(await drawnByEngine($, GROUP(READS, { isActive: true }))).toBe(true)
  expect(await drawnByEngine($, GROUP(READS, { isExpanded: true }))).toBe(true)
  expect(await drawnByEngine($, GROUP(READS, { isCallsOnly: false }))).toBe(true)
  expect(await drawnByEngine($, GROUP(READS, { isCallsOnly: undefined }))).toBe(true)
  // A read still running, failed or stopped: the line's words then say so.
  expect(await drawnByEngine($, GROUP([CALL('Read', { file_path: 'a' }, { isRunning: true })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Read', { file_path: 'a' }, { isErrored: true })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Read', { file_path: 'a' }, { isInterrupted: true })]))).toBe(true)
  expect(await drawnByEngine($, GROUP([]))).toBe(true)
  expect(await drawnByEngine($, { ...GROUP(READS), surface: 'desktop' })).toBe(true)
  // The same file read twice, or a read with no path: whether Claude Code counts it as one file or two, no picture shows.
  const again = READS[0] as (typeof READS)[number]
  expect(await drawnByEngine($, GROUP([again, { ...again, tool_use_id: 'c-again' }]))).toBe(true)
  expect(await drawnByEngine($, GROUP([CALL('Read', {})]))).toBe(true)
})

test("under NO_COLOR the folded line is Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C', NO_COLOR: '1' } })
  await start($)

  expect(await drawnByEngine($, GROUP(READS))).toBe(true)
})

/**
 * The InfoNotice render (d.ts 2.1.352 at 15665 to 15684): "one dim status line under the logo", its `text` flattened to
 * one string and the slash `command` appended after it, or null; the d.ts names "the model source" among them (15660).
 * The text is a model-source line as a light-terminal check saw one on 2.1.337, `Using Opus 5.5 (from
 * .claude\settings.json) · /model` (agent-wiki shared/notes/claude-code/2026-12-06-t1-light-check-which-mod-copy.md,
 * section 2, where it was not told apart from a command's echo).
 */
const NOTICE = (text: string, command: string | null, extra: object = {}) =>
  ({
    plugin: 'better-tui',
    surface: 'terminal',
    component: 'InfoNotice',
    requestId: 'n1',
    props: { text, command },
    viewport: { columns: 120, rows: 40 },
    ...extra,
  }) as const

const SOURCE = 'Using Opus 5.5 (from .claude\\settings.json)'

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} a notice keeps its words and its command after a dot, in the palette's dim grey at 4.5:1`, async ($, on) => {
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ink = palette(background.toLowerCase())

    for (const [command, line] of [
      ['model', `${SOURCE} · /model`],
      ['/model', `${SOURCE} · /model`],
      [null, SOURCE],
    ] as const) {
      const ui = await $.ui.mount(NOTICE(SOURCE, command))
      expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
      expect([command, (await ui.find({ type: 'Box' }))?.text]).toEqual([command, line])

      for (const text of await ui.findAll({ type: 'Text' })) {
        expect([text.text, text.props.color, text.props.dimColor]).toEqual([text.text, ink.dim, undefined])
        expect(contrast(text.props.color as string, background.toLowerCase())).toBeGreaterThanOrEqual(4.5)
      }

      await ui.unmount()
    }
  })
}

test("a notice off the terminal or under NO_COLOR is Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C', NO_COLOR: '1' } })
  await start($)

  expect(await drawnByEngine($, NOTICE(SOURCE, 'model'))).toBe(true)
  expect(await drawnByEngine($, { ...NOTICE(SOURCE, 'model'), surface: 'desktop' })).toBe(true)
})

/**
 * A shell command's result as the engine hands it to a ToolResult hook: the record d.ts 2.1.353 types as
 * BuiltinToolResults.Bash (30967: `stdout`, `stderr`, `interrupted` and optional fields) and PowerShell (31668, the
 * same three).
 */
const SHELL = (stdout: string, more: object = {}) => ({ stdout, stderr: '', interrupted: false, ...more })

/**
 * The full view's draw (ctrl+o) in the fullscreen layout, where every picture of agent-wiki
 * shared/notes/claude-code/2026-12-20-tool-result-pictures-2.1.353.md was taken: the ToolResult's `isExpanded` (d.ts
 * 2.1.353 at 15468) and the viewport's `isFullscreen` (16650), 120 columns as those pictures.
 */
const FULL = { viewport: { columns: 120, rows: 45, isFullscreen: true } } as const

/**
 * `python -I -m this` as 2.1.353 stored its PowerShell result in the demo of 2026-12-20 (the session
 * 73eeb084-b416-4516-96d5-ef884141eb1e's `toolUseResult`): 21 lines with Windows line ends, a blank one second, as
 * agent-wiki shared/notes/claude-code/2026-12-20-tool-result-pictures/ps-long-dark-ctrlo.png and ps-long-light-ctrlo.png
 * draw them.
 */
const ZEN =
  "The Zen of Python, by Tim Peters\r\n\r\nBeautiful is better than ugly.\r\nExplicit is better than implicit.\r\nSimple is better than complex.\r\nComplex is better than complicated.\r\nFlat is better than nested.\r\nSparse is better than dense.\r\nReadability counts.\r\nSpecial cases aren't special enough to break the rules.\r\nAlthough practicality beats purity.\r\nErrors should never pass silently.\r\nUnless explicitly silenced.\r\nIn the face of ambiguity, refuse the temptation to guess.\r\nThere should be one-- and preferably only one --obvious way to do it.\r\nAlthough that way may not be obvious at first unless you're Dutch.\r\nNow is better than never.\r\nAlthough never is often better than *right* now.\r\nIf the implementation is hard to explain, it's a bad idea.\r\nIf the implementation is easy to explain, it may be a good idea.\r\nNamespaces are one honking great idea -- let's do more of those!"

/** The rows a tree draws, each row Box's text, its trailing spaces cut. */
const rowsOf = async (ui: { findAll: (q: { type: string }) => Promise<{ text: string; props: Record<string, unknown> }[]> }) =>
  (await ui.findAll({ type: 'Box' })).filter(box => box.props.flexDirection === 'row').map(box => box.text.replace(/\s+$/, ''))

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} a shell result in the full view keeps every line under the connector, the connector in the palette's dim grey`, async ($, on) => {
    // Claude Code's (2.1.353, ps-long-dark-ctrlo.png and ps-long-light-ctrlo.png, bash-long-*): `  ⎿  ` then the first
    // line, the rest five cells in, the blank line kept, all 21 lines with no fold; the connector in the theme's
    // `inactive`, the output in no colour, the terminal's own foreground (the note's section 1).
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ink = palette(background.toLowerCase())
    const stored = { stdout: ZEN, stderr: '', interrupted: false, isImage: false }
    const lines = ZEN.split('\r\n')

    for (const tool of ['Bash', 'PowerShell']) {
      const ui = await $.ui.mount(RESULT(tool, stored, { isExpanded: true }, FULL))
      expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
      expect([tool, await rowsOf(ui)]).toEqual([tool, [`  \u23BF  ${lines[0]}`, '', ...lines.slice(2).map(line => `     ${line}`)]])
      expect((await ui.find({ type: 'Text', text: /^ {2}\u23BF {2}$/ }))?.props.color).toBe(ink.dim)
      expect(contrast(ink.dim, background.toLowerCase())).toBeGreaterThanOrEqual(4.5)

      for (const line of lines.filter(line => line !== '')) {
        const text = await ui.find({ type: 'Text', text: new RegExp(`^${line.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`) })
        expect([line, text?.props.color, text?.props.dimColor]).toEqual([line, undefined, undefined])
      }

      await ui.unmount()
    }
  })
}

test("a shell result's folded view is Claude Code's: in the fullscreen layout it folds into the count line", async ($, on) => {
  // 2.1.353 draws no result block under a shell call in its default view, only `Ran 1 shell command` (the note's
  // bash-short-dark-collapsed.png and the rest); the main screen's, no picture shows.
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)

  expect(await drawnByEngine($, RESULT('Bash', SHELL('one\ntwo'), {}, FULL))).toBe(true)
  expect(await drawnByEngine($, RESULT('Bash', SHELL('one\ntwo')))).toBe(true)
  expect(await drawnByEngine($, RESULT('Bash', SHELL('one\ntwo'), { isExpanded: true }))).toBe(true)
  expect(await drawnByEngine($, RESULT('Bash', SHELL('one\ntwo'), { isExpanded: true }, { viewport: { columns: 120, rows: 45, isFullscreen: false } }))).toBe(true)
  expect(await drawnByEngine($, RESULT('Bash', SHELL('one\ntwo'), { isExpanded: true }, FULL))).toBe(false)
})

test('a shell result as Claude Code stores it, its optional flags false and Windows line ends, is drawn by the mod', async ($, on) => {
  // `python --version` as 2.1.353 stored it in the demo of 2026-12-20 (sessions 02886780-... for Bash, with
  // `noOutputExpected`, and 1ef6cb41-... for PowerShell, without): its flags false, its one line with no line end
  // (bash-short-dark-ctrlo.png: `  ⎿  Python 3.13.15`). The keys of the results 2.1.351 and 2.1.352 stored on this PC
  // agree, and about one in four of their stdouts ends its lines with \r\n, as a Windows program writes them.
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const bash = { stdout: 'Python 3.13.15', stderr: '', interrupted: false, isImage: false, noOutputExpected: false }
  const powershell = { stdout: 'Python 3.13.15', stderr: '', interrupted: false, isImage: false }

  for (const [tool, stored] of [
    ['Bash', bash],
    ['PowerShell', powershell],
  ] as const) {
    const ui = await $.ui.mount(RESULT(tool, stored, { isExpanded: true }, FULL))
    expect([tool, await rowsOf(ui)]).toEqual([tool, ['  \u23BF  Python 3.13.15']])
    await ui.unmount()
  }

  const ends = await $.ui.mount(RESULT('Bash', { ...bash, stdout: 'first\r\nsecond\r\n' }, { isExpanded: true }, FULL))
  expect(await rowsOf(ends)).toEqual(['  \u23BF  first', '     second'])
  await ends.unmount()

  // A false flag is no flag; a true one is still the engine's, as is a lone carriage return.
  expect(await drawnByEngine($, RESULT('Bash', { ...bash, isImage: true }, { isExpanded: true }, FULL))).toBe(true)
  expect(await drawnByEngine($, RESULT('Bash', { ...bash, stdout: 'a\rb' }, { isExpanded: true }, FULL))).toBe(true)
})

test("a shell result the mod does not know is Claude Code's: wide or coloured output, none, errors, the background, images", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const shell = (output: unknown, props: object = {}, extra: object = FULL) => drawnByEngine($, RESULT('Bash', output, { isExpanded: true, ...props }, extra))

  expect(await shell(SHELL('one\ntwo\nthree\nfour'))).toBe(false)
  // A line wider than its row (whether Claude Code wraps or cuts it, no picture shows), a wide glyph, a control code.
  expect(await shell(SHELL('x'.repeat(116)))).toBe(true)
  expect(await shell(SHELL('x'.repeat(115)))).toBe(false)
  // No output: `(No output)` is in the 2.1.353 binary's string pool (offset 110068042), but no picture shows it.
  expect(await shell(SHELL(''))).toBe(true)
  expect(await shell(SHELL('\u5B57'))).toBe(true)
  expect(await shell(SHELL('\u001b[31mred\u001b[0m'))).toBe(true)
  expect(await shell(SHELL('a\tb'))).toBe(true)
  // Standard error (the demo's "stderr" calls stored theirs in `stdout`, so no picture shows a stored one), a cut run, a
  // command expected to print nothing.
  expect(await shell(SHELL('', { stderr: 'warning: x' }))).toBe(true)
  expect(await shell(SHELL('partial', { interrupted: true }))).toBe(true)
  expect(await shell(SHELL('', { noOutputExpected: true }))).toBe(true)
  // The fields Claude Code draws more from (d.ts 2.1.353 Bash, 30967): an image, the background, a saved or structured
  // output, an exit code's meaning, a git operation, the files the command changed.
  for (const more of [
    { isImage: true },
    { backgroundTaskId: 'b1' },
    { persistedOutputPath: 'C:/t/out.txt', persistedOutputSize: 90_000 },
    { structuredContent: [{ type: 'text', text: 'x' }] },
    { returnCodeInterpretation: 'No matches found' },
    { gitOperation: { commit: { sha: 'abc1234', kind: 'committed' } } },
    { bashEditDiff: { files: [{ filePath: 'C:/dev/a.txt', hunks: [] }], moreFiles: 0 } },
    { timedOutAfterMs: 120_000 },
  ]) {
    expect([more, await shell(SHELL('done', more))]).toEqual([more, true])
  }
  // An error's text (d.ts 2.1.353 ToolResult `isErrored`, 15489: "draws the error text and not `output`", a text no
  // prop shows), another tool, a shape the mod does not know, another surface.
  expect(await shell(SHELL('done'), { isErrored: true })).toBe(true)
  expect(await drawnByEngine($, RESULT('Mystery', SHELL('done'), { isExpanded: true }, FULL))).toBe(true)
  expect(await shell('done')).toBe(true)
  expect(await shell(null)).toBe(true)
  expect(await shell({ stdout: 3, stderr: '', interrupted: false })).toBe(true)
  expect(await drawnByEngine($, { ...RESULT('Bash', SHELL('done'), { isExpanded: true }, FULL), surface: 'desktop' })).toBe(true)
})

/**
 * A Read of a three-line file as 2.1.353 stored it in the demo of 2026-12-20 (session 30dc205b-...'s `toolUseResult`),
 * the record d.ts 2.1.353 types as BuiltinToolResults.Read (31845): its content ends with a line end, so its
 * `numLines` is 4 where Claude Code says `Read 3 lines` (read-dark-ctrlo.png, read-light-ctrlo.png).
 */
const READ = {
  type: 'text',
  file: { filePath: 'C:\\dev\\livecheck-scratch\\lc-shell\\a.txt', content: 'alpha line\nbeta line\ngamma line\n', numLines: 4, startLine: 1, totalLines: 4 },
}

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} a whole file's Read in the full view says how many lines it read, its count bold, in no colour`, async ($, on) => {
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ui = await $.ui.mount(RESULT('Read', READ, { isExpanded: true }, FULL))
    expect(await ui.find({ type: 'Text', text: /^engine$/ })).toBeUndefined()
    expect(await rowsOf(ui)).toEqual(['  \u23BF  Read 3 lines'])
    expect((await ui.find({ type: 'Text', text: /^ {2}\u23BF {2}$/ }))?.props.color).toBe(palette(background.toLowerCase()).dim)
    const count = await ui.find({ type: 'Text', text: /^3$/ })
    expect([count?.props.bold, count?.props.color]).toEqual([true, undefined])
    expect((await ui.find({ type: 'Text', text: /^Read $/ }))?.props.color).toBeUndefined()
    await ui.unmount()
  })
}

test("a Read the mod has no picture of is Claude Code's: one line, no last line end, a part, an image, its folded view", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const read = (output: unknown, props: object = { isExpanded: true }) => drawnByEngine($, RESULT('Read', output, props, FULL))
  const file = (more: object) => ({ ...READ, file: { ...READ.file, ...more } })

  expect(await read(READ)).toBe(false)
  expect(await read(file({ content: 'one\ntwo\n', numLines: 3, totalLines: 3 }))).toBe(false)
  // One line (`1 line` or `1 lines`, no picture shows), none, a last line with no line end, a blank last line.
  expect(await read(file({ content: 'one\n', numLines: 2, totalLines: 2 }))).toBe(true)
  expect(await read(file({ content: '', numLines: 1, totalLines: 1 }))).toBe(true)
  expect(await read(file({ content: 'one\ntwo', numLines: 2, totalLines: 2 }))).toBe(true)
  expect(await read(file({ content: 'one\ntwo\n\n', numLines: 4, totalLines: 4 }))).toBe(true)
  // A count that disagrees with the content, part of a file, a file cut at the token cap or not text.
  expect(await read(file({ numLines: 9, totalLines: 9 }))).toBe(true)
  expect(await read(file({ startLine: 2 }))).toBe(true)
  expect(await read(file({ totalLines: 40 }))).toBe(true)
  expect(await read(file({ truncatedByTokenCap: true }))).toBe(true)
  expect(await read(file({ notText: 'nul' }))).toBe(true)
  expect(await read({ ...READ, artifactRead: { slug: 's', ver: '1' } })).toBe(true)
  expect(await read({ type: 'image', file: { base64: '', type: 'image/png', originalSize: 1 } })).toBe(true)
  expect(await read(null)).toBe(true)
  // The folded view (a read folds into the count line), an error's text.
  expect(await read(READ, {})).toBe(true)
  expect(await read(READ, { isExpanded: true, isErrored: true })).toBe(true)
})

/**
 * A Grep for `beta` in content mode and a Glob of `*`, as 2.1.353 stored them in the demo of 2026-12-20 (sessions
 * 228bc76a-... and 0ed1f8de-...'s `toolUseResult`), the records d.ts 2.1.353 types as BuiltinToolResults.Grep (31408)
 * and Glob (31390).
 */
const GREP = { mode: 'content', numFiles: 0, filenames: [], content: 'a.txt:2:beta line\nb.txt:1:beta again', numLines: 2, totalLines: 2 }
const GLOB = { filenames: ['a.txt', 'b.txt', 'c.md'], durationMs: 10, numFiles: 3, truncated: false, totalMatches: 3, countIsComplete: true }

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} a search in the full view says what it found, its count bold, then each line or file five cells in`, async ($, on) => {
    // Claude Code's (2.1.353, grep-dark-ctrlo.png and glob-dark-ctrlo.png, their light pictures): `Found 2 lines` and
    // `Found 3 files`, each count bold, in no colour, the lines and the files under them.
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const dim = palette(background.toLowerCase()).dim

    for (const [tool, output, rows, count] of [
      ['Grep', GREP, ['  \u23BF  Found 2 lines', '     a.txt:2:beta line', '     b.txt:1:beta again'], /^2$/],
      ['Glob', GLOB, ['  \u23BF  Found 3 files', '     a.txt', '     b.txt', '     c.md'], /^3$/],
    ] as const) {
      const ui = await $.ui.mount(RESULT(tool, output, { isExpanded: true }, FULL))
      expect([tool, await rowsOf(ui)]).toEqual([tool, rows])
      expect([tool, (await ui.find({ type: 'Text', text: /^ {2}\u23BF {2}$/ }))?.props.color]).toEqual([tool, dim])
      const bold = await ui.find({ type: 'Text', text: count })
      expect([tool, bold?.props.bold, bold?.props.color]).toEqual([tool, true, undefined])
      await ui.unmount()
    }
  })
}

test("a search the mod has no picture of is Claude Code's: one or none found, another mode, a cut list, its folded view", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const found = (tool: string, output: unknown, props: object = { isExpanded: true }) => drawnByEngine($, RESULT(tool, output, props, FULL))

  expect(await found('Grep', GREP)).toBe(false)
  expect(await found('Glob', GLOB)).toBe(false)
  // One or none (no picture shows their words), counts that disagree with the list, a line wider than its row.
  expect(await found('Grep', { ...GREP, content: 'a.txt:2:beta line', numLines: 1, totalLines: 1 })).toBe(true)
  expect(await found('Grep', { ...GREP, numLines: 3 })).toBe(true)
  expect(await found('Grep', { ...GREP, totalLines: 9 })).toBe(true)
  expect(await found('Grep', { ...GREP, content: `${GREP.content}\n` })).toBe(true)
  expect(await found('Grep', { ...GREP, content: `a.txt:2:${'x'.repeat(120)}\nb` })).toBe(true)
  expect(await found('Glob', { ...GLOB, filenames: ['a.txt'], numFiles: 1, totalMatches: 1 })).toBe(true)
  expect(await found('Glob', { ...GLOB, filenames: [], numFiles: 0, totalMatches: 0 })).toBe(true)
  expect(await found('Glob', { ...GLOB, numFiles: 4 })).toBe(true)
  // Another mode, a list cut at a limit or a time limit, a count that is a floor, a folder of its own.
  expect(await found('Grep', { mode: 'files_with_matches', numFiles: 2, filenames: ['a.txt', 'b.txt'] })).toBe(true)
  expect(await found('Grep', { ...GREP, mode: 'count' })).toBe(true)
  expect(await found('Grep', { ...GREP, appliedLimit: 250 })).toBe(true)
  expect(await found('Grep', { ...GREP, timedOut: true })).toBe(true)
  expect(await found('Glob', { ...GLOB, truncated: true })).toBe(true)
  expect(await found('Glob', { ...GLOB, countIsComplete: false })).toBe(true)
  expect(await found('Glob', { ...GLOB, totalMatches: 900 })).toBe(true)
  expect(await found('Glob', { ...GLOB, cwd: 'C:/other' })).toBe(true)
  expect(await found('Glob', { ...GLOB, filenames: ['a.txt', 3, 'c.md'] })).toBe(true)
  // The folded view, an error's text.
  expect(await found('Grep', GREP, {})).toBe(true)
  expect(await found('Glob', GLOB, { isExpanded: true, isErrored: true })).toBe(true)
})

/**
 * A WebFetch of example.com as 2.1.353 stored it in the demo of 2026-12-20 (session 3997d634-...'s `toolUseResult`),
 * the record d.ts 2.1.353 types as BuiltinToolResults.WebFetch (32400).
 */
const FETCH = { bytes: 577, code: 200, codeText: 'OK', result: 'Example Domain', durationMs: 1132, url: 'https://example.com/' }

for (const background of ['#0C0C0C', '#f6f5f3']) {
  test(`on ${background} a fetch's result in the folded view says what it received, its size bold, in no colour`, async ($, on) => {
    // Claude Code's (2.1.353, nomod-fetchdirect-dark-collapsed.png and its light picture; under better-tui's row in
    // fetchdirect-dark-collapsed.png): `  ⎿  Received 577 bytes (200 OK)`, `577 bytes` bold.
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)
    const ui = await $.ui.mount(RESULT('WebFetch', FETCH, {}, FULL))
    expect(await rowsOf(ui)).toEqual(['  \u23BF  Received 577 bytes (200 OK)'])
    expect((await ui.find({ type: 'Text', text: /^ {2}\u23BF {2}$/ }))?.props.color).toBe(palette(background.toLowerCase()).dim)
    const size = await ui.find({ type: 'Text', text: /^577 bytes$/ })
    expect([size?.props.bold, size?.props.color]).toEqual([true, undefined])
    await ui.unmount()
  })
}

test("a fetch the mod has no picture of is Claude Code's: its full view, another status, a size past 999 bytes", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const fetch = (output: unknown, props: object = {}, extra: object = FULL) => drawnByEngine($, RESULT('WebFetch', output, props, extra))

  expect(await fetch(FETCH)).toBe(false)
  expect(await fetch({ ...FETCH, bytes: 14 })).toBe(false)
  // The full view draws the reply under the line, unindented (nomod-fetchdirect-dark-ctrlo.png): no prop says which
  // component draws it.
  expect(await fetch(FETCH, { isExpanded: true })).toBe(true)
  // The main screen, another status, a size whose words no picture shows (a kilobyte, one byte), a field of more.
  expect(await fetch(FETCH, {}, { viewport: { columns: 120, rows: 45, isFullscreen: false } })).toBe(true)
  expect(await fetch({ ...FETCH, code: 404, codeText: 'Not Found' })).toBe(true)
  expect(await fetch({ ...FETCH, bytes: 1000 })).toBe(true)
  expect(await fetch({ ...FETCH, bytes: 1 })).toBe(true)
  expect(await fetch({ ...FETCH, bytes: 5.5 })).toBe(true)
  expect(await fetch({ ...FETCH, siteStatus: 403 })).toBe(true)
  expect(await fetch('Received')).toBe(true)
  expect(await fetch(FETCH, { isErrored: true })).toBe(true)
})

test("Claude's own text, its markdown and code blocks, and a tool's progress pill are Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C' } })
  await start($)
  const at = (component: string, props: object) => ({ plugin: 'better-tui', surface: 'terminal', component, requestId: 'x1', props }) as never

  // AssistantMessage (d.ts 2.1.352 at 15251: `text`, `isFirstOfReply`), CodeBlock (15300: `language`, `source`,
  // `isClosed`), ToolProgress (15553: `tool_use_id`, `kind`, `hint`).
  expect(await drawnByEngine($, at('AssistantMessage', { text: '## Done\n\n- **one**', isFirstOfReply: true }))).toBe(true)
  expect(await drawnByEngine($, at('CodeBlock', { language: 'js', source: 'const x = 1', isClosed: true }))).toBe(true)
  expect(await drawnByEngine($, at('ToolProgress', { tool_use_id: 't1', kind: 'background_hint', hint: '(ctrl+b to run in background)' }))).toBe(true)
})

test("under NO_COLOR a shell result is Claude Code's", async ($, on) => {
  engine(on, { env: { TERMINAL_BACKGROUND: '#0C0C0C', NO_COLOR: '1' } })
  await start($)

  expect(await drawnByEngine($, RESULT('Bash', SHELL('done'), { isExpanded: true }, FULL))).toBe(true)
})

/**
 * The least OKLab distance a changed-word fill keeps from its line fill (the owner's ruling of 2026-12-19, #403: the
 * repo's "apart" step; theme.test.tsx's WORD_STEP).
 */
const WORD_STEP = 0.07

/** The four fills an Edit diff draws on a background, each read off the drawn Text, with the text drawn on each. */
async function drawnFills($: Parameters<TestBody>[0], on: Parameters<TestBody>[1], background: string) {
  engine(on, { env: { TERMINAL_BACKGROUND: background } })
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
