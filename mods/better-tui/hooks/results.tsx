/**
 * The other tool results, a notice and the folded tool line, drawn by the mod in its palette's colours (#419, spec
 * #409), their text and layout as Claude Code draws them: each shape the mod knows, where the engine's own colours are
 * the theme's (unreadable on a theme of the wrong kind) or the terminal's foreground drawn faint (#666666 on Campbell,
 * 3.41:1). Each function answers undefined for a shape it does not know, which Claude Code then draws.
 */
import type { Elements } from 'claude-code'

/** The colours these draw in: the palette's text and its dim grey. */
type Ink = { text: string; dim: string }

/** The terminal's Box and Text. */
type El = Pick<Elements['terminal'], 'Box' | 'Text'>

/** A call of a folded group, as much of it as the line reads (d.ts 2.1.352 ToolGroupCall at 21287). */
type Call = { tool: string; isRunning: boolean; isErrored: boolean; isInterrupted: boolean }

/** Cells before a result's line under its tool row: `  ⎿  `, as the diff's line above it (diff.tsx) sits. */
const CONNECTOR = '  \u23BF  '

/** The most lines of a shell result the mod draws: the ones Claude Code shows whole in its folded view. */
const MOST_LINES = 3

/**
 * The fields of a shell result (d.ts 2.1.352 BuiltinToolResults Bash at 30851, PowerShell at 31551) that change
 * nothing Claude Code draws under the row: the output, the run's flags and the notes only the model reads. A result
 * with any other field (an image, the background, a saved or structured output, an exit code's meaning, a git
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

/**
 * A shell command's result under its row, as Claude Code draws a short one in its folded view: `  ⎿  ` in the dim
 * grey, then each line of its output in the text colour, the lines after the first five cells in; `(No output)` in
 * the dim grey for none (the words in the 2.1.353 binary's string pool, offset 110068042). Undefined for any other
 * result: a field the engine draws more from (PLAIN), standard error, a cut run, a command expected to print nothing,
 * output longer than MOST_LINES or with a line wider than the row (which Claude Code folds), or a character whose
 * width the mod does not count.
 */
export function shellTree(el: El, output: unknown, columns: number, ink: Ink) {
  const { Box, Text } = el

  if (typeof output !== 'object' || output === null) {
    return undefined
  }

  const result = output as Record<string, unknown>
  const edits = result.bashEditDiff as { files?: unknown; moreFiles?: unknown } | undefined
  const plain =
    Object.keys(result).every(key => PLAIN.has(key)) &&
    typeof result.stdout === 'string' &&
    result.stderr === '' &&
    result.interrupted === false &&
    result.noOutputExpected !== true &&
    (edits === undefined || (Array.isArray(edits.files) && edits.files.length === 0 && edits.moreFiles === 0 && Object.keys(edits).length === 2))

  if (!plain) {
    return undefined
  }

  const stdout = (result.stdout as string).replace(/\n+$/, '')
  const lines = stdout === '' ? [] : stdout.split('\n')
  const room = columns - CONNECTOR.length

  if (lines.length > MOST_LINES || lines.some(line => uncounted(line) || line.length > room)) {
    return undefined
  }

  if (lines.length === 0) {
    return (
      <Box flexDirection="row">
        <Text color={ink.dim}>{CONNECTOR}</Text>
        <Text color={ink.dim}>(No output)</Text>
      </Box>
    )
  }

  return (
    <Box flexDirection="column">
      {lines.map((line, i) => (
        <Box flexDirection="row">
          <Text color={ink.dim}>{i === 0 ? CONNECTOR : ' '.repeat(CONNECTOR.length)}</Text>
          <Text color={ink.text}>{line}</Text>
        </Box>
      ))}
    </Box>
  )
}

/**
 * A notice under the logo (d.ts 2.1.352 InfoNotice, 15665): its text, then its slash command after a dot, all in the dim
 * grey, as Claude Code's "one dim status line" with a trailing command (`Using Opus 5.5 (from .claude\settings.json) ·
 * /model`, read off the screen on 2.1.337: agent-wiki shared/notes/claude-code/2026-12-06-t1-light-check-which-mod-copy.md).
 */
export function noticeTree(el: El, text: string, command: string | null, ink: Ink) {
  const { Box, Text } = el

  return (
    <Box flexDirection="row">
      <Text color={ink.dim}>{command === null ? text : `${text} · /${command.replace(/^\//, '')}`}</Text>
    </Box>
  )
}

/**
 * The folded line of a group of reads, `Read 2 files`, two cells in, its count bold, all in the dim grey, as Claude
 * Code draws it (2.1.348 and 2.1.353 pictures: docs/images/session-cards.png, the Fable agent's redraw-01.png).
 * Undefined for a group holding any other call, or one still running, failed or stopped: its words are the engine's.
 */
export function groupTree(el: El, calls: readonly Call[], ink: Ink) {
  const { Box, Text } = el

  if (calls.length === 0 || calls.some(call => call.tool !== 'Read' || call.isRunning || call.isErrored || call.isInterrupted)) {
    return undefined
  }

  return (
    <Box flexDirection="row">
      <Text color={ink.dim}>{'  Read '}</Text>
      <Text color={ink.dim} bold>
        {String(calls.length)}
      </Text>
      <Text color={ink.dim}>{calls.length === 1 ? ' file' : ' files'}</Text>
    </Box>
  )
}
