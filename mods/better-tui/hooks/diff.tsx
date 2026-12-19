/**
 * The diff the mod draws itself (#416, spec #409): an Edit or Write result's patch, the `structuredPatch` its ToolResult
 * render carries, drawn in the mod's own colours (colour.ts `diffInk`) under any theme, where Claude Code's own diff
 * takes the theme's. The tool-row path (register.tsx's ToolResult hook) asks `patchOf` whether a result is one it
 * draws; any it does not recognise stays Claude Code's.
 */
import type { Elements } from 'claude-code'

import type { DiffInk } from './colour'

/**
 * One hunk of a patch as an Edit or Write result carries it (d.ts 2.1.352 BuiltinToolResults: Edit's
 * `structuredPatch` at 31086, Write's at 32366): where it starts and how many lines it spans in the old file and the
 * new, and its lines, each a unified diff's (` `, `+` or `-` then the line, or `\ No newline at end of file`).
 */
type Hunk = { oldStart: number; oldLines: number; newStart: number; newLines: number; lines: string[] }

/** A line a hunk may hold: context, added, removed, or the note that a file ends with no newline. */
const LINE = /^[ +\-\\]/

const isHunk = (hunk: unknown): hunk is Hunk => {
  const h = hunk as Partial<Record<keyof Hunk, unknown>> | null

  return (
    typeof h === 'object' &&
    h !== null &&
    [h.oldStart, h.oldLines, h.newStart, h.newLines].every(n => Number.isInteger(n)) &&
    Array.isArray(h.lines) &&
    h.lines.every(line => typeof line === 'string' && LINE.test(line))
  )
}

/**
 * The patch of a result the mod draws: an Edit's, or a Write's that updated a file, where it is a list of hunks in the
 * shape above, none empty. Undefined for anything else, which Claude Code draws: another tool's result, a Write that
 * made a file (Claude Code lists its lines, no diff), one held for review (`staged`), a patch that is empty (nothing
 * changed, or the diff timed out) or of a shape this does not know.
 */
export function patchOf(tool: string, output: unknown): readonly Hunk[] | undefined {
  if ((tool !== 'Edit' && tool !== 'Write') || typeof output !== 'object' || output === null) {
    return undefined
  }

  const result = output as { filePath?: unknown; type?: unknown; staged?: unknown; structuredPatch?: unknown }
  const patch = result.structuredPatch

  if (typeof result.filePath !== 'string' || result.staged === true || (tool === 'Write' && result.type !== 'update')) {
    return undefined
  }

  return Array.isArray(patch) && patch.length > 0 && patch.every(isHunk) ? patch : undefined
}

/** A run of a diff line's text, and whether it is a changed word, drawn on the word fill. */
type Span = { text: string; changed: boolean }

/** A row of the diff: a line with its number, the note under a file's last line, or the gap between two hunks. */
type Row = { kind: 'context' | 'added' | 'removed'; number: number; spans: Span[] } | { kind: 'note'; text: string } | { kind: 'gap' }

/** The words, the runs of spaces and each other character of a line: what a changed word is made of. */
const TOKENS = /\s+|[\p{L}\p{N}_]+|[^\s\p{L}\p{N}_]/gu

/** The most token pairs a line pair is compared over; a longer pair is drawn with no changed words. */
const MOST_PAIRS = 40_000

/**
 * The share of a line pair's characters past which it has no changed words: lines that different were rewritten, not
 * edited, and a fill over most of each would hide what stayed (Claude Code's word diff draws them so too).
 */
const REWRITTEN = 0.4

/** A line's runs, each changed or not, against the line it replaced or was replaced by (`other`). */
function spansOf(text: string, other: string): Span[] {
  const a = text.match(TOKENS) ?? []
  const b = other.match(TOKENS) ?? []
  const whole = [{ text, changed: false }]

  if (a.length * b.length > MOST_PAIRS) {
    return whole
  }

  // The most tokens the two share in order, for a's tokens from i and b's from j (`shared(i, j)`).
  const across = b.length + 1
  const table = new Array<number>((a.length + 1) * across).fill(0)
  const shared = (i: number, j: number) => table[i * across + j] ?? 0

  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i * across + j] = a[i] === b[j] ? shared(i + 1, j + 1) + 1 : Math.max(shared(i + 1, j), shared(i, j + 1))
    }
  }

  const spans: Span[] = []
  const push = (token: string, changed: boolean) => {
    const last = spans[spans.length - 1]

    if (last !== undefined && last.changed === changed) {
      last.text += token
    } else {
      spans.push({ text: token, changed })
    }
  }
  let [i, j, kept] = [0, 0, 0]

  while (i < a.length) {
    const token = a[i] as string

    if (j < b.length && token === b[j]) {
      kept += token.length
      push(token, false)
      i++
      j++
    } else if (j < b.length && shared(i, j + 1) >= shared(i + 1, j)) {
      j++
    } else {
      push(token, true)
      i++
    }
  }

  const changed = text.length + other.length - 2 * kept

  return changed / Math.max(1, text.length + other.length) > REWRITTEN ? whole : spans
}

/**
 * A patch's rows: each line numbered as Claude Code numbers it (a removed line by the old file, the others by the new),
 * a gap between hunks, and each removed line paired with the added line in the same place of the run that follows it,
 * whose changed words both draw.
 */
function rowsOf(hunks: readonly Hunk[]): Row[] {
  const rows: Row[] = []

  hunks.forEach((hunk, h) => {
    if (h > 0) {
      rows.push({ kind: 'gap' })
    }

    let [old, now] = [hunk.oldStart, hunk.newStart]
    const lines = hunk.lines

    for (let at = 0; at < lines.length; ) {
      const line = lines[at] as string

      if (line.startsWith('\\')) {
        rows.push({ kind: 'note', text: line })
        at++
        continue
      }

      if (!line.startsWith('-')) {
        const added = line.startsWith('+')
        rows.push({ kind: added ? 'added' : 'context', number: now++, spans: [{ text: line.slice(1), changed: false }] })
        old += added ? 0 : 1
        at++
        continue
      }

      // A run of removed lines, then the added lines that replace it, notes between them kept in place.
      const run = (mark: string, from: number) => {
        let end = from

        while (end < lines.length && ((lines[end] as string).startsWith(mark) || (lines[end] as string).startsWith('\\'))) {
          end++
        }

        return end
      }
      const removedEnd = run('-', at)
      const addedEnd = run('+', removedEnd)
      const texts = (from: number, to: number) => lines.slice(from, to).filter(l => !l.startsWith('\\')).map(l => l.slice(1))
      const [gone, come] = [texts(at, removedEnd), texts(removedEnd, addedEnd)]
      let [g, c] = [0, 0]

      for (let k = at; k < addedEnd; k++) {
        const l = lines[k] as string

        if (l.startsWith('\\')) {
          rows.push({ kind: 'note', text: l })
        } else if (k < removedEnd) {
          const pair = come[g]
          rows.push({ kind: 'removed', number: old++, spans: pair === undefined ? [{ text: l.slice(1), changed: false }] : spansOf(l.slice(1), pair) })
          g++
        } else {
          const pair = gone[c]
          rows.push({ kind: 'added', number: now++, spans: pair === undefined ? [{ text: l.slice(1), changed: false }] : spansOf(l.slice(1), pair) })
          c++
        }
      }

      at = addedEnd
    }
  })

  return rows
}

/** The diff's colours, with the gutter's: its line numbers, the gap, the note and the fold line. */
type Ink = DiffInk & { gutter: string; connector: string }

/** Cells before a diff row, under the tool row: as Claude Code's own diff sits (2.1.353, compare-dark.png of Q13). */
const INDENT = 5
/** Cells Claude Code's diff leaves at its right, past its fills (the same picture). */
const RIGHT = 7

/**
 * The rows a diff shows before it folds, outside the full view: the rest is counted on one line, `… +N lines (ctrl+o to
 * expand)`, as Claude Code folds a long result, and ctrl+o's full view (the render's `isExpanded`) draws them all. The
 * number is the mod's: how many rows Claude Code's own diff shows before it folds was not found in the d.ts or the
 * binary (2.1.353).
 */
const FOLD_ROWS = 20

/** `1 line`, `2 lines`. */
const lines = (n: number) => `${n} ${n === 1 ? 'line' : 'lines'}`

/** What a diff did, as Claude Code's line above its diff says it: `Added 1 line, removed 1 line`. */
function summaryOf(rows: readonly Row[]): string {
  const added = rows.filter(row => row.kind === 'added').length
  const removed = rows.filter(row => row.kind === 'removed').length
  const words = [added > 0 ? `added ${lines(added)}` : '', removed > 0 ? `removed ${lines(removed)}` : ''].filter(w => w !== '').join(', ')

  return `${words.charAt(0).toUpperCase()}${words.slice(1)}`
}

/**
 * The diff of `hunks` as a tree of `Box` and `Text` (`el`, the terminal's), in `ink`, in a viewport `columns` wide:
 * the line saying what changed, then each row, its number in the gutter colour and its text on its line's fill,
 * its changed words on the word fill, wrapping to the width; folded after FOLD_ROWS rows unless `expanded`.
 */
export function diffTree(el: Pick<Elements['terminal'], 'Box' | 'Text'>, hunks: readonly Hunk[], ink: Ink, columns: number, expanded: boolean) {
  const { Box, Text } = el
  const all = rowsOf(hunks)
  const rows = expanded || all.length <= FOLD_ROWS ? all : all.slice(0, FOLD_ROWS)
  const hidden = all.length - rows.length
  const numbers = rows.map(row => ('number' in row ? row.number : 0))
  const digits = String(Math.max(...numbers, 1)).length
  const width = Math.max(1, columns - INDENT - RIGHT)
  const fills = { added: [ink.added, ink.addedWord], removed: [ink.removed, ink.removedWord], context: [undefined, undefined] } as const
  const marks = { added: '+', removed: '-', context: ' ' } as const

  return (
    <Box flexDirection="column">
      <Text>
        <Text color={ink.connector}>{'  \u23BF  '}</Text>
        <Text color={ink.text}>{summaryOf(all)}</Text>
      </Text>
      {rows.map(row => {
        if (row.kind === 'gap' || row.kind === 'note') {
          return (
            <Box paddingLeft={INDENT + digits + 2} width={INDENT + width}>
              <Text color={ink.gutter}>{row.kind === 'gap' ? '...' : row.text}</Text>
            </Box>
          )
        }

        const [line, word] = fills[row.kind]

        return (
          <Box flexDirection="row" paddingLeft={INDENT} width={INDENT + width}>
            <Text color={ink.gutter}>{`${String(row.number).padStart(digits)} `}</Text>
            <Box flexGrow={1} backgroundColor={line}>
              <Text>
                <Text color={ink.text} backgroundColor={line}>
                  {marks[row.kind]}
                </Text>
                {row.spans.map(span => (
                  <Text color={ink.text} backgroundColor={span.changed ? word : line}>
                    {span.text}
                  </Text>
                ))}
              </Text>
            </Box>
          </Box>
        )
      })}
      {hidden > 0 && (
        <Box paddingLeft={INDENT}>
          <Text color={ink.gutter}>{`… +${lines(hidden)} (ctrl+o to expand)`}</Text>
        </Box>
      )}
    </Box>
  )
}
