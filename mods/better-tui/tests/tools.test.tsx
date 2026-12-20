import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { describeTool, palette, REFERENCE, rowText } from '../hooks/register'
import { ICONS } from './engine'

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

test('a call whose output is present reads in the past tense, though isRunning says it runs (#443)', async ($, on) => {
  // The d.ts (2.1.353, line 15441, ToolUse props `output`): "undefined while it runs". Observed on 2.1.353 (agent-wiki
  // shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, follow-up items 3 and 5): with any
  // plugin's `session.append` hook loaded, a finished WebFetch or Edit row comes with `isRunning` true and its output.
  // The outputs are the d.ts's BuiltinToolResults shapes (2.1.353: WebFetch line 32400, Edit line 31192), less their
  // optional keys.
  engine(on)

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
