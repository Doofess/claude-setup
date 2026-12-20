/**
 * The other tool results, a notice and the folded tool line, drawn by the mod in its palette's colours (#419, spec
 * #409), their text and layout as Claude Code draws them: each shape the mod knows, where the engine's own colours are
 * the theme's (unreadable on a theme of the wrong kind) or the terminal's foreground drawn faint (#666666 on Campbell,
 * 3.41:1). Each function answers undefined for a shape it does not know, which Claude Code then draws.
 */
import type { Elements } from 'claude-code'

import { CONNECTOR } from './diff'

/**
 * The colours these draw in: the palette's dim grey, where Claude Code draws its theme's `inactive`. The words Claude
 * Code draws in no colour (a result's text, a tool's name and argument, a bold count) the mod draws in none too: the
 * terminal's own foreground, readable on its own background (agent-wiki
 * shared/notes/claude-code/2026-12-20-tool-result-pictures-2.1.353.md, section 1).
 */
type DimInk = { dim: string }

/** The tools that run a shell command: their rows, results and folded lines are drawn alike. */
export const SHELL_TOOLS: ReadonlySet<string> = new Set(['Bash', 'PowerShell'])

/** A call's input field `key` (or any record's), undefined where the input is no object. */
export const field = (input: unknown, key: string): unknown =>
  typeof input === 'object' && input !== null ? (input as Record<string, unknown>)[key] : undefined

/** A piece of a line: its text, bold or not. */
type Run = { text: string; bold?: boolean }

/** The terminal's Box and Text. */
type El = Pick<Elements['terminal'], 'Box' | 'Text'>

/** A call of a folded group, as much of it as the line reads (d.ts 2.1.353 ToolGroupCall at 21370). */
type Call = { tool: string; input: unknown; isRunning: boolean; isErrored: boolean; isInterrupted: boolean; output?: unknown }

/** The file a Read call names (its input's `file_path`), or undefined. */
const readPath = (input: unknown) => {
  const path = field(input, 'file_path')
  return typeof path === 'string' && path !== '' ? path : undefined
}

/**
 * The fields of a shell result (d.ts 2.1.353 BuiltinToolResults Bash at 30967, PowerShell at 31668) that change
 * nothing Claude Code draws under the row: the output, the run's flags and the notes only the model reads. A result
 * with any other field set, not false (an image, the background, a saved or structured output, an exit code's meaning, a git
 * operation, a time-out) is drawn from more than its output, so it stays the engine's.
 */
const PLAIN = new Set(['stdout', 'stderr', 'interrupted', 'noOutputExpected', 'dangerouslyDisableSandbox', 'staleReadFileStateHint', 'ghRateLimitHint', 'triggeredNote', 'bashEditDiff'])

/**
 * Whether a line holds a character whose cells the mod does not count as one: a control code (a colour's escape, a
 * tab) or a glyph that may be wide (from U+1100, the first wide block).
 */
const uncounted = (line: string) =>
  [...line].some(char => {
    const code = char.codePointAt(0) ?? 0
    return code < 0x20 || (code >= 0x7f && code < 0xa0) || code >= 0x1100
  })

/** Whether every line fits the row after the connector and holds only characters whose cells the mod counts. */
const fits = (lines: readonly string[], columns: number) => lines.every(line => !uncounted(line) && line.length <= columns - CONNECTOR.length)

/**
 * A result block as Claude Code draws it under a tool's row in its full view (2.1.353, the pictures of agent-wiki
 * shared/notes/claude-code/2026-12-20-tool-result-pictures-2.1.353.md, section 2.2): `  ⎿  ` in the dim grey, then the
 * head line, then each line after it five cells in, blank ones kept, all in no colour, the terminal's own foreground,
 * as Claude Code draws them. The head is runs, a bold one drawn bold.
 */
function block(el: El, head: readonly Run[], lines: readonly string[], ink: DimInk) {
  const { Box, Text } = el

  return (
    <Box flexDirection="column">
      <Box flexDirection="row">
        <Text color={ink.dim}>{CONNECTOR}</Text>
        {head.map(run => (run.bold ? <Text bold>{run.text}</Text> : <Text>{run.text}</Text>))}
      </Box>
      {lines.map(line => (
        <Box flexDirection="row">
          <Text>{' '.repeat(CONNECTOR.length)}</Text>
          {line !== '' && <Text>{line}</Text>}
        </Box>
      ))}
    </Box>
  )
}

/**
 * Whether a shell result is plain: its output and flags alone (PLAIN), no standard error, run whole, not a command
 * expected to print nothing, no files changed.
 */
function plainShell(output: unknown): output is { stdout: string } {
  if (typeof output !== 'object' || output === null) {
    return false
  }

  const result = output as Record<string, unknown>
  const edits = result.bashEditDiff as { files?: unknown; moreFiles?: unknown } | undefined

  // A flag stored false (`isImage: false`, on most stored results of 2.1.351 to 2.1.353) is no flag.
  return (
    Object.entries(result).every(([key, value]) => PLAIN.has(key) || value === false || value === undefined) &&
    typeof result.stdout === 'string' &&
    result.stderr === '' &&
    result.interrupted === false &&
    result.noOutputExpected !== true &&
    (edits === undefined || (Array.isArray(edits.files) && edits.files.length === 0 && edits.moreFiles === 0 && Object.keys(edits).length === 2))
  )
}

/**
 * A shell command's result in the full view (ctrl+o), as Claude Code draws it (2.1.353, bash-long-dark-ctrlo.png and
 * ps-long-light-ctrlo.png: all 21 lines of `python -I -m this`, no fold): its output's lines in a block (`block`).
 * Undefined for any other result: not plain (`plainShell`), no output (`(No output)` is in the 2.1.353 binary's string
 * pool at 110068042, but no picture shows it) or a blank first line, a line wider than the row (wrapped or cut, no
 * picture shows), or a character whose width the mod does not count.
 */
export function shellTree(el: El, output: unknown, columns: number, ink: DimInk) {
  if (!plainShell(output)) {
    return undefined
  }

  // A Windows program's line ends (\r\n) are line ends; a lone \r stays, a control code the mod does not draw.
  const stdout = output.stdout.replace(/\r\n/g, '\n').replace(/\n+$/, '')
  const [first, ...rest] = stdout.split('\n')

  if (first === undefined || first === '' || !fits([first, ...rest], columns)) {
    return undefined
  }

  return block(el, [{ text: first }], rest, ink)
}

/** Whether a value is a record whose keys are all among `keys`. */
const only = (value: unknown, keys: readonly string[]): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value) && Object.keys(value).every(key => keys.includes(key))

/**
 * A Read's result in the full view, as Claude Code draws a whole text file's (2.1.353, read-dark-ctrlo.png and
 * read-light-ctrlo.png): `Read 3 lines`, its count bold, in a block (`block`). The count is the content's lines: a
 * three-line file stored with its last line end has `numLines` 4 (the demo's stored record, d.ts 2.1.353 Read at
 * 31845), so the mod draws only a content that ends in one line end, whose count the two readings agree on. Undefined
 * for any other: one line (no picture shows its singular), a last line with no line end or a blank one, part of a file,
 * a file cut at the token cap, not text or an Artifact's, an image, a notebook, a PDF.
 */
export function readTree(el: El, output: unknown, ink: DimInk) {
  if (!only(output, ['type', 'file']) || output.type !== 'text' || !only(output.file, ['filePath', 'content', 'numLines', 'startLine', 'totalLines'])) {
    return undefined
  }

  const { content, numLines, startLine, totalLines } = output.file
  const ends = typeof content === 'string' ? content.split('\n').length - 1 : 0

  if (typeof content !== 'string' || !content.endsWith('\n') || content.endsWith('\n\n') || startLine !== 1 || numLines !== totalLines || numLines !== ends + 1 || ends < 2) {
    return undefined
  }

  return block(el, [{ text: 'Read ' }, { text: String(ends), bold: true }, { text: ' lines' }], [], ink)
}

/** A found count's head line: `Found 2 lines`, the count bold. */
const found = (count: number, noun: string): Run[] => [{ text: 'Found ' }, { text: String(count), bold: true }, { text: ` ${noun}` }]

/**
 * A Grep's or a Glob's result in the full view, as Claude Code draws them (2.1.353, grep-dark-ctrlo.png and
 * glob-dark-ctrlo.png): `Found 2 lines` then each matching line, or `Found 3 files` then each file, in a block
 * (`block`), from the records the demo stored (d.ts 2.1.353 Grep at 31408, in content mode, and Glob at 31390). Undefined
 * for any other: one or none found (no picture shows their words), another mode, a list cut at a limit or a time
 * limit, a count that is a floor or disagrees with the list, a folder of its own (`cwd`), a line that does not fit.
 */
export function searchTree(el: El, tool: string, output: unknown, columns: number, ink: DimInk) {
  if (tool === 'Grep' && only(output, ['mode', 'numFiles', 'filenames', 'content', 'numLines', 'totalLines']) && output.mode === 'content' && typeof output.content === 'string') {
    const lines = output.content.split('\n')

    if (output.numLines === lines.length && output.totalLines === lines.length && lines.length >= 2 && fits(lines, columns)) {
      return block(el, found(lines.length, 'lines'), lines, ink)
    }
  }

  if (tool === 'Glob' && only(output, ['filenames', 'durationMs', 'numFiles', 'truncated', 'totalMatches', 'countIsComplete']) && Array.isArray(output.filenames)) {
    const files = output.filenames.filter(name => typeof name === 'string')
    const whole = output.truncated === false && output.countIsComplete !== false && (output.totalMatches === undefined || output.totalMatches === files.length)

    if (whole && files.length === output.filenames.length && output.numFiles === files.length && files.length >= 2 && fits(files, columns)) {
      return block(el, found(files.length, 'files'), files, ink)
    }
  }

  return undefined
}

/**
 * A WebFetch's result in the folded view, as Claude Code draws it under the call's row (2.1.353,
 * nomod-fetchdirect-dark-collapsed.png and its light picture): `Received 577 bytes (200 OK)`, `577 bytes` bold, in a
 * block (`block`), from the record the demo stored (d.ts 2.1.353 WebFetch at 32400). Undefined for any other: a status
 * but 200 OK, a size from 1000 bytes (whose words no picture shows) or of one byte, any field the demo's record did not
 * hold.
 */
export function fetchTree(el: El, output: unknown, ink: DimInk) {
  if (!only(output, ['bytes', 'code', 'codeText', 'result', 'durationMs', 'url']) || output.code !== 200 || output.codeText !== 'OK') {
    return undefined
  }

  const { bytes } = output

  if (typeof bytes !== 'number' || !Number.isInteger(bytes) || bytes < 2 || bytes > 999) {
    return undefined
  }

  return block(el, [{ text: 'Received ' }, { text: `${bytes} bytes`, bold: true }, { text: ' (200 OK)' }], [], ink)
}

/** The palette's marks a call's row draws its bullet in, where Claude Code draws its theme's `success` or `error`. */
type RowInk = { success: string; error: string }

/**
 * The name and argument Claude Code's full view writes on a call's row, as its pictures show them (2.1.353, section 2.2
 * of the note): `Bash(python --version)`, `PowerShell(…)` (the command alone, its description left out), and for a
 * Grep or a Glob `Search(pattern: "beta")` (a Grep's output mode left out). Undefined for any other call: a Read (its
 * path is a link whose address no picture shows), a fetch (its row writes every field of the input, and a reply is
 * drawn under its result), an input field no picture shows on the row, a command of more than one line, a pattern
 * holding a quote or a backslash (how Claude Code escapes them, no picture shows).
 */
function written(tool: string, input: unknown): { name: string; argument: string } | undefined {
  if (SHELL_TOOLS.has(tool) && only(input, ['command', 'description']) && typeof input.command === 'string' && /^[^\n\r]+$/.test(input.command)) {
    return { name: tool, argument: input.command }
  }

  const pattern = field(input, 'pattern')

  if (isSearch(tool, input) && typeof pattern === 'string' && !/["\\]/.test(pattern)) {
    return { name: 'Search', argument: `pattern: "${pattern}"` }
  }

  return undefined
}

/**
 * A finished call's row in the full view (ctrl+o), as Claude Code draws it (2.1.353, bash-short-dark-ctrlo.png,
 * grep-dark-ctrlo.png, glob-dark-ctrlo.png, bash-exit1-dark-ctrlo.png and their light pictures): `● ` in the success
 * mark, or the error mark for a call that errored, then the tool's name bold and its argument in brackets, both in no
 * colour. Only for a row whose result is its own ToolResult: the caller hands an expanded group's rows, which draw their
 * result inline, to Claude Code. Undefined for a call `written` does not know, one still running or stopped (whose
 * bullet no picture shows), or a row wider than the view (wrapped or cut, no picture shows).
 */
export function callRow(el: El, tool: string, input: unknown, state: { isRunning: boolean; isErrored: boolean; isInterrupted: boolean }, columns: number, ink: RowInk) {
  const { Box, Text } = el
  const words = written(tool, input)

  if (words === undefined || state.isRunning || state.isInterrupted || uncounted(words.argument) || `● ${words.name}(${words.argument})`.length > columns) {
    return undefined
  }

  return (
    <Box flexDirection="row">
      <Text color={state.isErrored ? ink.error : ink.success}>{'● '}</Text>
      <Text bold>{words.name}</Text>
      <Text>{`(${words.argument})`}</Text>
    </Box>
  )
}

/**
 * A notice under the logo (d.ts 2.1.352 InfoNotice, 15665): its text, then its slash command after a dot, all in the dim
 * grey, as the d.ts describes Claude Code's: "one dim status line under the logo (the model source, an experiment
 * enrollment, a settings hint), with a trailing `/command`" (15660). The ` · ` before the command is the separator
 * Claude Code's other dim lines use (the welcome logo's `· /rc`, the turn-end line's `· done`); no picture of a notice
 * shows it yet.
 */
export function noticeTree(el: El, text: string, command: string | null, ink: DimInk) {
  const { Box, Text } = el

  return (
    <Box flexDirection="row">
      <Text color={ink.dim}>{command === null ? text : `${text} · /${command.replace(/^\//, '')}`}</Text>
    </Box>
  )
}

/** Whether a Grep call names a pattern (its input's `pattern`, d.ts 2.1.353 Grep input at 26391). */
const hasPattern = (input: unknown) => {
  const pattern = field(input, 'pattern')
  return typeof pattern === 'string' && pattern !== ''
}

/**
 * Whether a call is a search the folded line counts as Claude Code's pictures show it: a Glob of a pattern alone, or a
 * Grep of a pattern and at most its output mode (2.1.353's demo calls, `{ pattern: '*' }` and `{ pattern: 'beta',
 * output_mode: 'content' }`; d.ts 2.1.353 Glob and Grep input at 26385 and 26391). A folder or a filter of its own the
 * line may name (the d.ts ToolGroup's `isCallsOnly`: the line shows "paths, patterns" from the calls' input).
 */
const isSearch = (tool: string, input: unknown) =>
  ((tool === 'Glob' && only(input, ['pattern'])) || (tool === 'Grep' && only(input, ['pattern', 'output_mode']))) && hasPattern(input)

/**
 * Whether a call is a shell command the folded line counts as Claude Code's pictures show it: a Bash or PowerShell
 * call of a command and its description alone (2.1.353's demo calls; d.ts 2.1.353 Bash input at 26236), whose result is
 * plain (`plainShell`): no background run or time-out, and no git result the line may show.
 */
const isShell = (call: Call) =>
  SHELL_TOOLS.has(call.tool) &&
  only(call.input, ['command', 'description']) &&
  typeof call.input.command === 'string' &&
  call.input.command !== '' &&
  plainShell(call.output)

/** A folded line, two cells in, its runs in the dim grey, a count's bold. */
function line(el: El, runs: readonly Run[], ink: DimInk) {
  const { Box, Text } = el

  return (
    <Box flexDirection="row">
      <Text color={ink.dim}>{'  '}</Text>
      {runs.map(run => (
        <Text color={ink.dim} bold={run.bold}>
          {run.text}
        </Text>
      ))}
    </Box>
  )
}

/**
 * The folded line of a group of calls, two cells in, its counts bold, all in the dim grey, as Claude Code draws it:
 * - `Read 2 files` for reads alone (2.1.348 and 2.1.353 pictures: docs/images/session-cards.png,
 *   read-dark-collapsed.png; the d.ts 2.1.353 ToolGroup's own example, `Read 3 files`, at 15512);
 * - `Searched for 1 pattern, read 1 file` for one Grep then one Read (2.1.353, the live check of 2026-12-19 on #419,
 *   its line measured in agent-wiki shared/notes/claude-code/2026-12-19-tool-result-draw-shapes-2.1.353.md, section 1;
 *   `Searched for` in the binary's string pool at offset 113073453);
 * - `Ran 1 shell command` for Bash or PowerShell calls alone (2.1.353, bash-short-dark-collapsed.png and
 *   ps-short-dark-collapsed.png, light too), `Ran 2 shell commands` for more (the d.ts example's `ran 2 shell
 *   commands`);
 * - `Searched for 1 pattern` for one Glob or one Grep alone (2.1.353, glob-dark-collapsed.png, grep-dark-collapsed.png).
 * Undefined for a group holding any other call or order of calls, more than one search, a search and more than one
 * read, shell commands with other calls (no picture shows their plurals or order), one still running, failed or
 * stopped, reads that do not each name a file of their own (whether Claude Code counts the same file twice, no picture
 * shows), or a call the line may show more of (`isSearch`, `isShell`): its words are the engine's.
 */
export function groupTree(el: El, calls: readonly Call[], ink: DimInk) {
  if (calls.length === 0 || calls.some(call => call.isRunning || call.isErrored || call.isInterrupted)) {
    return undefined
  }

  const count = (n: number): Run => ({ text: String(n), bold: true })
  const [search, read] = calls

  if (calls.length === 2 && search?.tool === 'Grep' && isSearch(search.tool, search.input) && read?.tool === 'Read' && readPath(read.input) !== undefined) {
    return line(el, [{ text: 'Searched for ' }, count(1), { text: ' pattern, read ' }, count(1), { text: ' file' }], ink)
  }

  if (calls.length === 1 && search !== undefined && isSearch(search.tool, search.input)) {
    return line(el, [{ text: 'Searched for ' }, count(1), { text: ' pattern' }], ink)
  }

  if (calls.every(isShell)) {
    return line(el, [{ text: 'Ran ' }, count(calls.length), { text: calls.length === 1 ? ' shell command' : ' shell commands' }], ink)
  }

  const paths = calls.map(call => readPath(call.input))

  if (calls.some(call => call.tool !== 'Read') || paths.some(path => path === undefined) || new Set(paths).size !== paths.length) {
    return undefined
  }

  return line(el, [{ text: 'Read ' }, count(calls.length), { text: calls.length === 1 ? ' file' : ' files' }], ink)
}
