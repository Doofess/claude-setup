import { atom, derive, read, update } from 'claude-code'
import type { EngineInterface, Register, Timer } from 'claude-code'

import type { BarData, PromptTimes, TurnRecord } from '../types'
import {
  barInk,
  compactWindow,
  effortRole,
  familyOf,
  modelRole,
  ROBOT,
  type BarInk,
  layout,
  type Layout,
  MARGIN,
  type Overflow,
  type Placed,
  type Ranked,
  remoteRepo,
  settingEffort,
  settingsFiles,
  type Span,
} from './bar'
import { envBackground, fragmentFolders, isSettingsText, readBackground, resolveBackground, terminalBackground, terminalSettings, themeBackground, themeFile, themeKind } from './background'
import { nerdFont, terminalFont, vscodeFont, vscodeSettings } from './font'
import { type AgentColour, chipFill, chipOf, conversions, correct, diffInk, kindOf, PILL_COLOUR, palette, REFERENCE, REFERENCE_COLOURS, tracks, type Palette, type Role } from './colour'
import { addPlugin, colourOf, type Definitions, definitions, keptColour, lookedUpBefore } from './definitions'
import { diffTree, patchOf } from './diff'
import { callRow, fetchTree, field, groupTree, noticeTree, readTree, SHELL_TOOLS, searchTree, shellTree } from './results'
import { folders, noColourIn } from './home'
import { type Found, themeFor, type Themed } from './theme'

export type { BarData, Overflow, Palette, Role, TurnRecord }
export { chipFill, compactWindow, conversions, correct, kindOf, PILL_COLOUR, palette, REFERENCE, REFERENCE_COLOURS, tracks }
export { barInk, fmtReset, fmtSession, HEADROOM, layout, remoteRepo, settingsFiles, shortRepo } from './bar'
export { envBackground, resolveBackground, terminalBackground, terminalSettings, themeBackground, themeFile }
export { LIGHT_REFERENCE } from './background'

/**
 * The terminal background the mod draws on (background.ts finds it): every draw reads it, so a new one draws every
 * row again in its colours. REFERENCE, today's dark background, until the session's start finds the terminal's.
 */
const backgroundAtom = atom({ plugin: 'better-tui', key: 'background' } as const, REFERENCE)

/**
 * The colours of the last background asked for: the palette and the status bar's (the palette and the meter tracks),
 * and a diff's (colour.ts `diffInk`, which keeps its own). Built when the background is found, before the draws that read it, so a draw only reads them (after a hot reload,
 * which empties the module, the first draw builds them again).
 */
let inks: { background: string; ink: Palette; bar: BarInk } | undefined

function inkFor(background: string): { ink: Palette; bar: BarInk } {
  if (inks?.background !== background) {
    const ink = palette(background)
    inks = { background, ink, bar: barInk(ink, tracks(background)) }
    // A diff's colours (#416), built with the palette, so a diff's draw only reads them.
    diffInk(background)
  }

  return inks
}

/** What a draw reads under NO_COLOR: no colour for any role. */
const NO_INK = Object.fromEntries(Object.keys(inkFor(REFERENCE).ink).map(role => [role, undefined])) as Readonly<Record<keyof Palette, undefined>>

type Ink = Palette | typeof NO_INK

/** The status bar's colours under NO_COLOR: none. */
const NO_BAR_INK: BarInk = { ...NO_INK, tracks: { low: undefined, mid: undefined, high: undefined, max: undefined } }

/**
 * The palette key a mark (an icon, a card border) of a role's colour is drawn in: its hue's mark, which on a light
 * background reads at 4.5:1 where its word reads at 7:1 (orange's word at 4.5:1 too, #385), and on dark is its word's
 * colour; a grey's is the grey.
 */
const markOf = (role: Role): keyof Palette => (role === 'text' || role === 'dim' ? role : `${role}Mark`)

/**
 * An agent's name on its row, after the verb, as runs of Text (#348): where its definition sets a colour and colour is
 * drawn, a chip (the name in black on its colour's fill, a space each side), else the name in the text colour; before
 * it either way, outside the chip, an arrow with a space each side in the text colour (#363; the arrow for the colon,
 * U+2192, one cell, #408, the owner's: `Running Subagent → <chip>`). A row too narrow for it whole takes `nameCut`
 * cells off the name, which ends in `…` and keeps at least that (#408, Q30, the owner's).
 */
function agentName(ink: Ink, colour: AgentColour | undefined, type: string, nameCut = 0): { text: string; color?: string; backgroundColor?: string }[] {
  const fill = colour === undefined ? undefined : ink[chipOf(colour)]
  const name = nameCut > 0 ? cut(type, Math.max(1, type.length - nameCut)) : type

  return fill === undefined
    ? [{ text: ` → ${name}`, color: ink.text }]
    : [
        { text: ' → ', color: ink.text },
        { text: ` ${name} `, color: ink.chipText, backgroundColor: fill },
      ]
}

/** The spaces between an agent row's head and its activity, the transcript's and the task list's. */
const ACTION_GAP = 2
/** The spaces before an agent row's time and tokens after its activity; in the task list the fewest. */
const TAIL_GAP = 3
/** The fewest spaces before a narrow agent row's time and tokens, its activity gone (#408, Q30, the owner's). */
const NARROW_GAP = 1

/**
 * How a row with no room for its activity fits `spare` cells (its columns less its head and tail, no gap): the gap
 * before the tail, at most `widest` and at least NARROW_GAP, then `nameCut`, the cells the name gives up, at most
 * `nameMax` (it keeps its `…`). Where that is not enough, last of all the token count drops with its separator,
 * `tokenCells` cells (`keepTokens` false), and the name takes back what that frees, before the gap does (#408, the
 * owner's Q30 and Q31). A row whose `tokenCells` is 0 keeps its tokens.
 */
const narrowFit = (spare: number, widest: number, nameMax: number, tokenCells: number): { gap: number; nameCut: number; keepTokens: boolean } => {
  const fit = (cells: number) => {
    const gap = Math.max(NARROW_GAP, Math.min(widest, cells))

    return { gap, nameCut: Math.max(0, gap - cells) }
  }
  const kept = fit(spare)

  if (kept.nameCut <= nameMax || tokenCells === 0) {
    return { gap: kept.gap, nameCut: Math.min(nameMax, kept.nameCut), keepTokens: true }
  }

  const dropped = fit(spare + tokenCells)

  return { gap: dropped.gap, nameCut: Math.min(nameMax, dropped.nameCut), keepTokens: false }
}

/** One run of an agent row's Text: its words, colours and boldness. */
type Run = { text: string; color?: string; backgroundColor?: string; bold?: boolean }

/** Cells a run of Text takes, by code point: a Nerd Font icon past U+FFFF (the robot) is two UTF-16 units but one cell. */
const cellsOf = (runs: readonly Run[]): number => runs.reduce((sum, run) => sum + [...run.text].length, 0)

/** What an agent row is laid out from (`fitAgentRow`). */
type AgentRowParts = {
  /** The cells the row has, the task list's after its nesting; infinite where the engine gives none. */
  columns: number
  /** The cells the row draws whatever its width besides its head and figures: the transcript's icon and mark. */
  fixed: number
  /** The head with its name whole, and the same head with `nameCut` cells off the name. */
  head: Run[]
  cutHead: (nameCut: number) => Promise<Run[]>
  /** The agent's type, the name the head shows. */
  type: string
  /** What the agent does now. */
  activity: string
  /** Its elapsed time; undefined where it has none to keep (a finished agent the mod never saw), its tokens alone. */
  time: string | undefined
  /** Its token figure (`72k`). */
  tokens: string
  /** Whether the gap before the figures reaches the right edge (the task list's) rather than being TAIL_GAP. */
  toEdge: boolean
}

/**
 * An agent row laid out to its columns, the transcript's and the task list's (#408, the owner's Q30 and Q31): the
 * activity cut first, then, with no cell left for it, dropped with its gap, then the gap before the figures narrowed,
 * then the name cut, then last of all the tokens dropped (`narrowFit`), so the row stays one line. `activity` comes
 * with its gap, empty when dropped; `gap` is the spaces before `figures`.
 */
async function fitAgentRow(parts: AgentRowParts): Promise<{ head: Run[]; activity: string; gap: number; figures: string }> {
  const tokenText = parts.time === undefined ? parts.tokens : ` · ${parts.tokens}`
  const whole = `${parts.time ?? ''}${tokenText}`
  // The row's cells but for the activity, its gap and the gap before the figures.
  const spare = parts.columns - parts.fixed - cellsOf(parts.head) - whole.length
  const room = spare - ACTION_GAP - TAIL_GAP

  if (room >= 1) {
    const activity = `${' '.repeat(ACTION_GAP)}${cut(parts.activity, room)}`
    const gap = parts.toEdge && Number.isFinite(spare) ? Math.max(TAIL_GAP, spare - [...activity].length) : TAIL_GAP

    return { head: parts.head, activity, gap, figures: whole }
  }

  const fit = narrowFit(spare, parts.toEdge ? Number.POSITIVE_INFINITY : TAIL_GAP, parts.type.length - 1, parts.time === undefined ? 0 : tokenText.length)

  return {
    head: fit.nameCut > 0 ? await parts.cutHead(fit.nameCut) : parts.head,
    activity: '',
    gap: fit.gap,
    figures: fit.keepTokens ? whole : (parts.time ?? ''),
  }
}

/** Where an agent row is drawn: the transcript's tool row, or the task list under the hint line. */
type AgentPlace = 'transcript' | 'taskList'

/**
 * The head of an agent row, the transcript's or the task list's by `place` (#356): the state word bold in the
 * permission colour, the agent's name (`agentName`), then the robot and the model in its family's colour (Fable's
 * bold, in its constant red, running or finished, #407) and the bolt and the effort level in the level's (without the
 * font the bolt is a dot in the text colour, #389). In the task list the state word is `Subagent` alone, running or
 * finished, in the text colour as the arrow after it (#369, #408, the owner's).
 */
function agentHead(ink: Ink, colour: AgentColour | undefined, row: ReturnType<typeof agentRow>, none: boolean, place: AgentPlace, nameCut = 0): Run[] {
  const modelRole = (row.model === undefined ? undefined : modelColour(row.model)) ?? 'text'
  const effortRole = (row.effort === undefined ? undefined : effortColour(row.effort)) ?? 'text'
  const modelBold = familyOf(row.model ?? '') === 'fable'
  // The bolt between model and effort takes the level's colour; without the font it is the bar's dot, in the text
  // colour as the bar's (#389, the owner's).
  const bolt: Run = none ? { text: ' · ', color: ink.text } : { text: ' \u{F0E7} ', color: ink[markOf(effortRole)] }

  return [
    place === 'taskList' ? { text: 'Subagent', color: ink.text, bold: true } : { text: row.verb, color: ink.permission, bold: true },
    ...agentName(ink, colour, row.type, nameCut),
    ...(row.model === undefined
      ? []
      : [
          { text: ' · ', color: ink.text },
          ...(none ? [] : [{ text: `${ROBOT} `, color: ink[markOf(modelRole)] }]),
          { text: row.model, color: ink[modelRole], bold: modelBold },
        ]),
    ...(row.effort === undefined
      ? []
      : [bolt, ...effortLetters(row.effort).map(run => ({ text: run.text, color: ink[run.color], bold: run.bold }))]),
  ]
}

/** Claude Code's own wrapper lines around a pasted block: `<pasted_content …>` and `</pasted_content …>`. */
const WRAPPER = /^[ \t]*<\/?pasted_content\b[^>\n]*>[ \t]*(?:\r?\n|$)/gm

/** The prompt as typed, with the paste wrapper lines taken out. */
export function promptText(text: string): string {
  return text.replace(WRAPPER, '')
}

/**
 * A prompt's key in the store: its length and the 64-bit FNV-1a hash of its text (one UTF-16 unit a step), so the store
 * never holds the text. Two prompts of one length that share 32 bits of hash (`declinate`, `macallums`) would share
 * records; 64 bits make that about 4e9 times less likely. The sum runs in four 16-bit limbs, lowest first, as no
 * Number holds 64 bits: the prime is 2^40 + 0x1b3.
 */
function promptKey(text: string): string {
  let [v0, v1, v2, v3] = [0x2325, 0x8422, 0x9ce4, 0xcbf2]

  for (let i = 0; i < text.length; i++) {
    v0 ^= text.charCodeAt(i)
    const t0 = v0 * 0x1b3
    const t1 = v1 * 0x1b3 + (t0 >>> 16)
    const t2 = v2 * 0x1b3 + (v0 << 8) + (t1 >>> 16)
    v3 = (v3 * 0x1b3 + (v1 << 8) + (t2 >>> 16)) & 0xffff
    v0 = t0 & 0xffff
    v1 = t1 & 0xffff
    v2 = t2 & 0xffff
  }

  const hex = [v3, v2, v1, v0].map(limb => limb.toString(16).padStart(4, '0')).join('')

  return `${text.length}:${hex}`
}

/** `HH:MM`, 24-hour, in the machine's local time. */
export function clock(ms: number): string {
  const at = new Date(ms)
  const two = (n: number) => String(n).padStart(2, '0')

  return `${two(at.getHours())}:${two(at.getMinutes())}`
}

type Described = { icon: string; verb: [string, string]; detail: string }
type RowState = 'running' | 'done' | 'failed' | 'stopped'

const asString = (value: unknown): string => (typeof value === 'string' ? value : '')

/** Forward slashes, relative to `cwd` when under it, else as given. */
function relative(path: string, cwd: string): string {
  const slashed = path.replace(/\\/g, '/')
  const root = cwd.replace(/\\/g, '/').replace(/\/+$/, '')
  const drive = /^[a-z]:/i.test(slashed)
  const same = (a: string, b: string) => (drive ? a.toLowerCase() === b.toLowerCase() : a === b)

  if (root !== '' && slashed.length > root.length && slashed[root.length] === '/' && same(slashed.slice(0, root.length), root)) {
    return slashed.slice(root.length + 1)
  }

  return slashed
}

/** The cut to `width` cells: the end becomes `…` when anything was dropped. */
function cut(text: string, width: number): string {
  if (text.length <= width) {
    return text
  }

  return width <= 0 ? '' : `${text.slice(0, width - 1)}…`
}

const firstLine = (text: string): string => (text.split(/\r?\n/)[0] ?? '').trim()

/**
 * Drops a map's or set's oldest entries (by first insertion) until it holds `cap`, but none that `live` names: a
 * row's claim on a record still kept, which dropped would let the row claim again. Returns what it dropped.
 */
export function capMap(map: Map<string, unknown> | Set<string>, cap: number, live: (key: string) => boolean = () => false): string[] {
  const dropped: string[] = []

  for (const key of [...map.keys()]) {
    if (map.size <= cap) {
      break
    }

    if (!live(key)) {
      map.delete(key)
      dropped.push(key)
    }
  }

  return dropped
}

/** An icon, a verb pair (present, past) and a detail for one tool call, in plain words. */
export function describeTool(tool: string, input: unknown, cwd: string): Described {
  const path = (value: unknown) => relative(asString(value), cwd)

  switch (tool) {
    case 'Bash':
    case 'PowerShell': {
      const description = firstLine(asString(field(input, 'description')))

      return { icon: '\u{F120}', verb: ['Running', 'Ran'], detail: description !== '' ? description : firstLine(asString(field(input, 'command'))) }
    }
    case 'Edit':
    case 'MultiEdit':
      return { icon: '\u{F040}', verb: ['Editing', 'Edited'], detail: path(field(input, 'file_path')) }
    case 'Write':
      return { icon: '\u{F15C}', verb: ['Writing', 'Wrote'], detail: path(field(input, 'file_path')) }
    case 'NotebookEdit':
      return { icon: '\u{F15C}', verb: ['Editing', 'Edited'], detail: path(field(input, 'notebook_path')) }
    case 'Read':
      return { icon: '\u{F0F6}', verb: ['Reading', 'Read'], detail: path(field(input, 'file_path')) }
    case 'Glob':
    case 'Grep': {
      const where = path(field(input, 'path'))

      return { icon: '\u{F002}', verb: ['Searching', 'Searched'], detail: `${asString(field(input, 'pattern'))}${where === '' ? '' : ` in ${where}`}` }
    }
    case 'Skill':
      return { icon: '\u{F0E7}', verb: ['Using skill', 'Used skill'], detail: asString(field(input, 'skill')) }
    case 'AskUserQuestion': {
      const questions = field(input, 'questions')

      return { icon: '\u{F059}', verb: ['Asking you', 'Asked you'], detail: Array.isArray(questions) ? asString(field(questions[0], 'question')) : '' }
    }
    case 'WebFetch':
      return { icon: '\u{F0AC}', verb: ['Fetching', 'Fetched'], detail: asString(field(input, 'url')) }
    case 'WebSearch':
      return { icon: '\u{F0AC}', verb: ['Searching', 'Searched'], detail: asString(field(input, 'query')) }
  }

  if (tool.startsWith('mcp__')) {
    const split = tool.indexOf('__', 5)
    const detail = split < 0 ? tool.slice(5) : `${tool.slice(5, split)} ${tool.slice(split + 2)}`

    return { icon: '\u{F1E6}', verb: ['Calling', 'Called'], detail }
  }

  const values = typeof input === 'object' && input !== null ? Object.values(input) : []
  const first = values.find((value): value is string => typeof value === 'string' && value !== '' && value.length < 60)

  return { icon: '\u{F111}', verb: ['Using', 'Used'], detail: first === undefined ? tool : `${tool} ${first}` }
}

const MARK = { running: '', done: '', failed: ' ✗', stopped: ' (stopped)' } as const

/** The row as plain text: `<icon> <Verb> <detail>` plus the mark, cut to `width`. */
export function rowText(d: Described, state: RowState, width: number): string {
  const verb = state === 'running' ? d.verb[0] : d.verb[1]

  return cut(`${d.icon} ${verb} ${d.detail}${MARK[state]}`, width)
}

// Every colour the mod draws is a role of the colour module's palette (./colour.ts), worked out from the terminal
// background; the roles are named after the theme keys whose dark colours they keep on REFERENCE. A model's and an
// effort level's come from the one map the status bar draws them by (./bar.ts).

/**
 * A Nerd Font icon and the gap after it, or nothing where the font lacks the glyphs (noGlyphsIn): on
 * the cards each icon stands before words that say the same, so the words alone are the row (#317, user story 33).
 */
const icon = (none: boolean | undefined, glyph: string, gap = ' ') => (none ? '' : `${glyph}${gap}`)
// An agent row's max: yellow and green in turn, after the bolt's red, or in words after the dot in the text colour
// (#389). The row draws every effort colour apart from every model's (palette.test.tsx), so its rainbow leaves out the
// bar's orange (Opus's).
const RAINBOW: Role[] = ['warning', 'success']

/** The palette role for a model name or id, undefined when unknown. */
export const modelColour = modelRole

/** The palette role for an effort level, undefined when unknown. */
export const effortColour = effortRole

/**
 * An effort level as runs of palette roles: xhigh and max letter by letter, as the /effort picker draws them, held
 * still: xhigh's middle letter bold, max's rainbow in the two colours an agent row keeps apart from its model's.
 */
export function effortLetters(level: string): { text: string; color: Role; bold?: true }[] {
  const letters = [...level]

  if (level === 'xhigh') {
    return letters.map((text, i) =>
      i === Math.floor(letters.length / 2) ? { text, color: 'autoAccept', bold: true } : { text, color: 'autoAccept' },
    )
  }

  if (level === 'max') {
    return letters.map((text, i) => ({ text, color: RAINBOW[i % RAINBOW.length] as Role }))
  }

  return [{ text: level, color: effortColour(level) ?? 'text' }]
}

/** The family capitalised (`Sonnet`), or the id as given when the family is unknown. */
function modelName(model: string): string {
  const family = familyOf(model)

  return family === undefined ? model : family.charAt(0).toUpperCase() + family.slice(1)
}

/** `0s`, `48s`, `1m 0s`, `12m 5s`, `1h 2m`. */
export function fmtElapsed(ms: number): string {
  const seconds = Math.max(0, Math.floor(ms / 1000))

  if (seconds < 60) {
    return `${seconds}s`
  }

  const minutes = Math.floor(seconds / 60)

  return minutes < 60 ? `${minutes}m ${seconds % 60}s` : `${Math.floor(minutes / 60)}h ${minutes % 60}m`
}

/** `950`, `72k`, `1.2M`, rounded as the status bar does. */
export function fmtTokens(n: number): string {
  if (n < 1000) {
    return String(n)
  }

  if (Math.floor(n / 1000 + 0.5) < 1000) {
    return `${Math.floor(n / 1000 + 0.5)}k`
  }

  return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}M`
}

/** What the mod knows of one subagent. */
export type AgentRecord = {
  type: string
  description: string
  model?: string
  effort?: string
  background: boolean
  startedAt: number
  finishedAt?: number
  tokens: number
  action?: string
  /** The id of the agent whose loop spawned it (agent.spawn's `parentAgentId`); absent when the main loop did. */
  parent?: string
  /** Ended by a stop, not by its own answer (TaskStop, a kill): its rows read `(stopped)` (#424). */
  stopped?: true
}

/** The task statuses (d.ts AgentInfo.taskStatus) of an agent that still runs: any other has ended. */
const LIVE: ReadonlySet<string> = new Set(['running', 'pending', 'paused'])

/** The task status (d.ts AgentInfo.taskStatus) of an agent that was stopped (TaskStop, a kill): its rows read `(stopped)`. */
const KILLED = 'killed'

/** An agent row's state word (#348, #408, the owner's): `Running Subagent` while it runs, then `Ran Subagent`. */
const agentVerb = (running: boolean) => (running ? 'Running Subagent' : 'Ran Subagent')

/** The words of an agent row: `finishedAt` set means finished. */
export function agentRow(a: AgentRecord, now: number) {
  const finished = a.finishedAt !== undefined

  return {
    verb: agentVerb(!finished),
    type: a.type,
    model: a.model === undefined ? undefined : modelName(a.model),
    effort: a.effort,
    action: finished ? (a.action === 'remote' ? 'remote' : 'done') : a.action ?? a.description,
    elapsed: fmtElapsed((a.finishedAt ?? now) - a.startedAt),
    tokens: fmtTokens(a.tokens),
  }
}

/** The words of a turn-end line: the duration and the time it ended as `12:34 PM`. */
export function turnLine(r: TurnRecord): { duration: string; done: string } {
  return {
    duration: fmtElapsed(r.durationMs),
    // Newer ICU puts a narrow no-break space before PM; the engine's line has a plain one.
    done: new Date(r.endedAt).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }).replace(/ /g, ' '),
  }
}

/** Bumped on every change to an agent record and once a second while one runs. */
const agentTick = atom({ plugin: 'better-tui', key: 'agentTick' } as const, 0)

/**
 * Bumped when a finished agent's record changes (a SendMessage resume brings it new steps and a second end), and
 * at the finish itself. Finished rows read this one, not the tick, so they redraw then and not every second.
 */
const agentChange = atom({ plugin: 'better-tui', key: 'agentChange' } as const, 0)

/**
 * Runs `work` once the draw that asks for it is over, as a draw reads no file (#353): what a draw lacks (a type's
 * colour, the font) is read then, and `work` draws the rows again with it. `pending` holds `key` from the ask to the
 * end of the work, so the draws between ask once. A clock that refuses the wait leaves the rows as drawn.
 */
function afterDraw($: EngineInterface, pending: Set<string>, key: string, work: () => Promise<void>): void {
  if (pending.has(key)) {
    return
  }

  pending.add(key)
  const run = async () => {
    try {
      await work()
    } finally {
      pending.delete(key)
    }
  }

  try {
    $.clock.after(0, () => void run().catch(() => undefined))
  } catch {
    pending.delete(key)
  }
}

/**
 * The colour a draw gives agent `type`: the one kept, read with no file. A type with none kept (a row the mod never
 * saw spawn, as after a hot reload, or one dropped past the thousand kept) is looked up after the draw (`afterDraw`).
 */
function drawnColour($: EngineInterface, defs: Definitions, pending: Set<string>, type: string): Promise<AgentColour | undefined> {
  const kept = keptColour(defs, type)

  if (kept !== undefined) {
    return kept
  }

  afterDraw($, pending, `colour:${type}`, () => lookUpLater($, defs, type))
  return Promise.resolve(undefined)
}

/**
 * Looks agent `type` up after a draw, and draws every agent row, running or finished, again where it has a colour.
 * Not a refill of a type looked up before and since dropped past the thousand kept: that would drop another, whose
 * row's draw would look it up and draw every row again, without end where more than a thousand types are on screen.
 * The refilled type's chip waits for the next redraw.
 */
async function lookUpLater($: EngineInterface, defs: Definitions, type: string): Promise<void> {
  const refill = lookedUpBefore(defs, type)

  if ((await colourOf($, defs, type)) !== undefined && !refill) {
    await update($, agentTick, n => n + 1)
    await update($, agentChange, n => n + 1)
  }
}

/** A record changed: running rows redraw on the tick; a finished record's change reaches its row through agentChange. */
async function bump($: Parameters<typeof update>[0], record: AgentRecord): Promise<void> {
  await update($, agentTick, n => n + 1)

  if (record.finishedAt !== undefined) {
    await update($, agentChange, n => n + 1)
  }
}

/** Ends a record that still runs, as of now. */
async function end($: EngineInterface, record: AgentRecord): Promise<void> {
  if (record.finishedAt === undefined) {
    record.finishedAt = await $.clock.now()
    await bump($, record)
  }
}

/**
 * Binds the row a kept prompt became to it, at the row's `session.append` (which "fires ... before it is stored", with
 * the row's `uuid`, "the same in the transcript file and on every later read"; d.ts 2.1.346). The row's `ui.render`
 * `requestId` is that uuid (engine-scout, 2.1.346: agent-wiki `shared/notes/claude-code/2026-12-14-prompt-typed-over-
 * running-turn.md`).
 *
 * A prompt typed while the session is idle comes in by the door `prompt`, the person's (`composer`, or `unclassified`
 * from a channel the engine cannot attest): it binds the oldest unbound prompt of its text typed while idle, else one
 * typed over a turn that ended before taking it (not probed), else, the person's, the newest typed while idle (a row
 * whose text a later hook rewrote). One typed over a running turn
 * (`mid`) is delivered into it, by the door `delivery`, as a `queued_command` attachment whose text holds the prompt's
 * (its origin is the engine's, d.ts `PromptAttachmentOrigin`, so the text tells it from a notification's): it binds
 * the oldest unbound such prompt whose text (`pending`) the delivery holds. One whose text a hot reload forgot stays
 * unbound, and its row draws by its text (`rowTime`).
 */
async function bindRow(
  $: EngineInterface,
  row: { uuid: string; door: string; name?: string; origin: string; text: string },
  pending: Map<number, string>,
): Promise<void> {
  const delivered = row.door === 'delivery' && row.name === 'queued_command'

  if (!delivered && !(row.door === 'prompt' && (row.origin === 'composer' || row.origin === 'unclassified'))) {
    return
  }

  const ref = { plugin: 'better-tui', key: 'promptTimes' } as const
  const { value } = await $.state.get(ref)
  const kept: PromptTimes = Array.isArray(value) ? value : []
  const open = kept.filter(r => r.row === undefined)
  const idle = open.filter(r => r.mid !== true)
  let bound: PromptTimes[number] | undefined

  if (delivered) {
    bound = open.find(r => {
      const typed = pending.get(r.seq)
      return r.mid === true && typed !== undefined && row.text.includes(typed)
    })
  } else {
    const key = promptKey(row.text)
    bound =
      idle.find(r => r.key === key) ??
      open.find(r => r.mid === true && r.key === key) ??
      (row.origin === 'composer' ? idle.at(-1) : undefined)
  }

  if (bound !== undefined) {
    pending.delete(bound.seq)
    await $.state.set(ref, kept.map(r => (r === bound ? { ...r, row: row.uuid } : r)))
  }
}

/**
 * The time a prompt row draws: its bound prompt's (`bindRow`). A row not bound yet draws the time of the prompt it
 * will be, should the screen show it before its `session.append` (d.ts: "may show the row just before its rewrite"):
 * the newest kept prompt when that is unbound, typed while idle and of its text (a fresh prompt's `placeholder` draws
 * too); a prompt typed over a running turn waiting for its delivery, whose row draws under a new id each time
 * (engine-scout, same note), the oldest unbound such prompt of its text. Any other row has none: an earlier session's
 * (`claude --continue`), or one whose record dropped out. Nothing is cached, so a row draws its time once bound.
 */
export function rowTime(kept: PromptTimes, requestId: string, key: string): number | null {
  const bound = kept.find(r => r.row === requestId)

  if (bound !== undefined) {
    return bound.at
  }

  const newest = kept.at(-1)

  if (newest !== undefined && newest.row === undefined && newest.mid !== true && newest.key === key) {
    return newest.at
  }

  return kept.find(r => r.row === undefined && r.mid === true && r.key === key)?.at ?? null
}

/** Takes back a kept prompt that never entered (a hook's `{ drop }`, a throw beneath): it has no row. */
async function forget($: EngineInterface, seq: number): Promise<void> {
  const ref = { plugin: 'better-tui', key: 'promptTimes' } as const
  const { value } = await $.state.get(ref)
  await $.state.set(ref, (Array.isArray(value) ? value : []).filter(r => r.seq !== seq))
}

/** One of the mod's `$.clock.every` timers, and the time it ticked to: its start plus a period for each tick. */
type Ticker = { timer?: Timer; at: number }

/**
 * Starts `ticker`, every `ms`, while `needed()` holds: each period runs `tick`, and the first that finds nothing
 * needs it cancels it. A refused period ends the interval with no word to the mod (d.ts, `$.clock.every`), so one
 * three periods behind the clock is taken as ended and started again.
 */
async function keepTicking(
  $: EngineInterface,
  ticker: Ticker,
  ms: number,
  needed: () => boolean,
  tick: () => Promise<unknown>,
): Promise<void> {
  if (!needed()) {
    return
  }

  const now = await $.clock.now()

  if (ticker.timer !== undefined && now - ticker.at <= 3 * ms) {
    return
  }

  ticker.timer?.cancel()
  ticker.at = now
  const timer = $.clock.every(ms, () => {
    if (needed()) {
      ticker.at += ms
      return tick()
    }

    timer.cancel()

    if (ticker.timer === timer) {
      ticker.timer = undefined
    }
  })
  ticker.timer = timer
}

/**
 * An agent row's head as a draw makes it, the transcript's or the task list's by `place` (`agentHead`): the agent's
 * name on the chip of the colour kept for its type (`drawnColour`, its lookups pending in `pending`), `nameCut`
 * cells taken off the name.
 */
async function drawnHead(
  $: EngineInterface,
  ink: Ink,
  defs: Definitions,
  pending: Set<string>,
  row: ReturnType<typeof agentRow>,
  none: boolean,
  place: AgentPlace,
  nameCut = 0,
): Promise<Run[]> {
  return agentHead(ink, await drawnColour($, defs, pending, row.type), row, none, place, nameCut)
}

/** The ids of the background shells that run now: the turn-end lines read it, so they redraw as one starts or ends. */
const runningShells = atom({ plugin: 'better-tui', key: 'runningShells' } as const, [] as string[])

/** The status bar's figures, gathered on events and each minute (`gather`); null until first gathered. */
const barAtom = atom({ plugin: 'better-tui', key: 'bar' } as const, null as BarData | null)

/**
 * The status line as its last draw found it: the footer's width (`columns`, the setting's padding among them) and
 * whether a status line command printed (`aside`, its `text` non-null). Only a draw sees them, and a draw cannot write
 * (2.1.346 observed: `state.set: denied ... drawing is pure`), so the status line's draw asks a timer to write them
 * once it has ended (`tell`): the hint line reads them, so it lays out at the status line's own width and drops its
 * pieces as soon as a command prints. Null until the status line is first drawn.
 */
const footerAtom = atom({ plugin: 'better-tui', key: 'footer' } as const, null as { columns: number; aside: boolean } | null)

/** The theme mismatch hint (#415) the status line draws above the bar until `until`; null for none. */
const themeHintAtom = atom({ plugin: 'better-tui', key: 'themeHint' } as const, null as { text: string; until: number } | null)

/** How long the theme mismatch hint shows: it shows as the session starts, maybe before anyone looks. */
const HINT_MS = 15_000

/**
 * The bar's layout at a footer width, drawn in colour or not, with the Nerd Font icons or the Symbol icons, and with
 * the repo's ⚷ or `Repo →`.
 */
type LayoutAt = (columns: number, colourless: boolean, icons: boolean, repoSymbol: boolean) => Layout

/**
 * The bar laid out from the figures and the background, the one layout the status line and the hint line both draw:
 * derived from both atoms, so a gather or a new background draws both lines again. The width is a draw's alone (no
 * other event carries it but `command.run`), so the layout is made once per width asked, and both lines asking at the
 * status line's width share it. Null until the figures are first gathered.
 */
const barLayout = derive([barAtom, backgroundAtom], (data, background): LayoutAt | null => {
  if (data === null) {
    return null
  }

  const made = new Map<string, Layout>()

  return (columns, colourless, icons, repoSymbol) => {
    const key = `${columns} ${colourless} ${icons} ${repoSymbol}`
    let out = made.get(key)

    if (out === undefined) {
      // A resize asks a width at a time; the two lines' widths are all that is ever asked again.
      if (made.size >= 4) {
        made.clear()
      }

      out = layout(data, colourless ? NO_BAR_INK : inkFor(background).bar, icons, columns, repoSymbol)
      made.set(key, out)
    }

    return out
  }
})

/** Tries for `tell`'s write while a draw is still running (refused then), before the next status line draw asks again. */
const TELL_TRIES = 40
const TELL_RETRY_MS = 50

/** Writes what the status line's draw saw, once no draw runs; the readers draw again on the write. */
async function tell($: EngineInterface, seen: { columns: number; aside: boolean }, tries = 1): Promise<void> {
  try {
    const now = await read($, footerAtom)

    if (now?.columns !== seen.columns || now.aside !== seen.aside) {
      await update($, footerAtom, () => seen)
    }
  } catch {
    if (tries < TELL_TRIES) {
      $.clock.after(TELL_RETRY_MS, () => void tell($, seen, tries + 1))
    }
  }
}

/** Cells of the mode label the engine draws before the hint, by the live permission mode (measured on 2.1.310). */
const LABEL_CELLS: Record<string, number> = { default: 0, acceptEdits: 21, auto: 18, bypassPermissions: 27, dontAsk: 18, plan: 17 }

const SEPARATOR = ' │ '

/** Screen column where the engine starts the mode label, or the hint when there is none (measured on 2.1.310). */
const HINT_X = 2

/**
 * Cells of the mode label the engine draws in front of the hint on the same row, the widest one with its
 * separator (`⏵⏵ bypass permissions on · `), where the host serves no permission mode (LABEL_CELLS has the rest).
 * The hint text leaves the label out, so it is reserved in front of every hint but the default mode's own
 * (`? for shortcuts`), which has no label: a background shell's hint is `1 shell` in any mode.
 */
const MODE_LABEL = 27

/**
 * The permissions shield (md-shield_key_outline) that starts the hint behind a mode label. The engine draws the
 * label's ` · ` itself, outside this hook, so the shield follows the dot: `⏵⏵ bypass permissions on · <shield> (…)`.
 * The mode is not on the event, so it is dim like the hint rather than in the mode's colour.
 */
const SHIELD = '\u{F0BC5}'

/**
 * The hints the engine draws as plain text, which the hook may rewrite. Any other hint may hold live pills (`1 shell`,
 * monitors, agents) that the user clicks to see what runs; a rewritten hint or a tree of the hook's own turns them
 * into dead text, so beside those the engine keeps its line and the pieces go in its dim `tail`.
 */
const isPlainHint = (hint: string) => hint.startsWith('? for shortcuts') || hint.startsWith('(shift+tab to cycle)')

/**
 * The background-tasks pill as the engine labels it: shells and monitors, agents, workflows, teams, MCP tasks, a
 * count of tasks, cloud sessions and ultraplan behind a ◇ or ◆, or a lone task with no count (`dreaming`). Read from
 * 2.1.332's label switch on 2026-11-30; `local agents` is 2.1.310's.
 */
const PILL = new RegExp(
  '^(?:' +
    [
      String.raw`\d+ shells?(?:, \d+ monitors?)?`,
      String.raw`\d+ (?:(?:Artifact comment )?monitors?|teams?|(?:local|background) agents?|background dynamic workflows?|MCP tasks?|(?:background|scheduled) tasks?)`,
      String.raw`◇ \d+ cloud (?:sessions?|dynamic workflows?)`,
      String.raw`◇ ultraplan(?: needs your input)?|◆ ultraplan ready`,
      'dreaming|auto-mode scan|saving memories',
    ].join('|') +
    ')$',
  'u',
)

/** The PR badge as the hint line reads it: `PR #12`, or GitLab's `MR !12`. */
const PR_BADGE = /^([PM]R) ([#!])(\d+)$/

/** The PR badge's mark in the palette's yellow, its number in its text colour. */
const BADGE_MARK: Role = 'warning'
const BADGE_NUMBER: Role = 'text'

/** One part of a hint the hook draws: dim text, the PR badge, or the background-tasks pill. */
export type HintPiece =
  | { kind: 'text'; text: string }
  | { kind: 'badge'; word: string; mark: string; number: string }
  | { kind: 'pill'; text: string }

/** The hint's ` · `-separated parts as pieces, with the separators in the text pieces around them. */
export function hintPieces(hint: string): HintPiece[] {
  const pieces: HintPiece[] = []
  const text = (more: string) => {
    const last = pieces[pieces.length - 1]

    if (last?.kind === 'text') {
      last.text += more
    } else if (more !== '') {
      pieces.push({ kind: 'text', text: more })
    }
  }

  hint.split(' · ').forEach((part, i) => {
    text(i === 0 ? '' : ' · ')
    const badge = PR_BADGE.exec(part)

    if (PILL.test(part)) {
      pieces.push({ kind: 'pill', text: part })
    } else if (badge !== null) {
      // The regex's three groups always match; the defaults only satisfy the index type.
      const [, word = '', mark = '', number = ''] = badge
      pieces.push({ kind: 'badge', word, mark, number })
    } else {
      text(part)
    }
  })

  return pieces
}

// By code point: a Nerd Font icon past U+FFFF (the clock, the robot) is two UTF-16 units but one cell.
const widthOf = (piece: Span[]): number => piece.reduce((sum, span) => sum + [...span.text].length, 0)

/**
 * The bar between pieces placeRow joins, and in the hint line's tail. It has no colour of its own: a draw gives it the
 * text colour of the background it draws on (the tail is text alone, in the engine's dim grey).
 */
const separatorSpan: Span = { text: SEPARATOR, colour: null, bold: false }

/** The pieces joined by the separator, as one run of spans. */
const joined = (pieces: Span[][]): Span[] => pieces.flatMap((piece, i) => (i === 0 ? piece : [separatorSpan, ...piece]))

/**
 * Where the second row's pieces go, as offsets inside the hook's tree, which starts after the mode label at screen
 * column `HINT_X + record.label` and opens with `hintCells` of hint and two spaces. Reset times go under their bar
 * (one the hint reaches is not drawn); moved bars go where the record lines them up, or join the right group when
 * one would start inside the hint or run past the margin; the right group ends at the margin of `columns - 4`, or,
 * when a piece there blocks it and it holds no moved bar, in the rightmost gap that fits, a separator before a piece.
 * While the right group reaches the hint or a piece before it, the highest rank among those pieces drops, so a
 * moved bar outranks a reset time it collides with. Null when nothing is left to draw.
 */
export function placeRow(record: Overflow, hintCells: number, columns: number): Placed[] | null {
  const origin = HINT_X + (record.label ?? 0)
  const end = columns - 4 - origin
  const left = hintCells + 2
  const endOf = (piece: Placed) => piece.col + widthOf(piece.spans)
  const inRow = (piece: Placed) => piece.col >= left && endOf(piece) <= end
  let fixed: (Placed & Ranked)[] = []

  for (const piece of record.under ?? []) {
    const at = { ...piece, col: piece.col - origin }
    const before = fixed[fixed.length - 1]

    if (inRow(at) && (!before || at.col >= endOf(before))) {
      fixed.push(at)
    }
  }

  const bars = (record.bars ?? []).map(bar => ({ ...bar, col: bar.col - origin }))
  const clear = (bar: Placed) => fixed.every(piece => endOf(piece) <= bar.col || endOf(bar) <= piece.col)
  let right: Ranked[] = record.right ?? []
  const barsLinedUp = bars.every(bar => inRow(bar) && clear(bar))

  if (barsLinedUp) {
    fixed = [...fixed, ...bars]
  } else {
    right = [...bars.map(({ rank, spans }) => ({ rank, spans })), ...right]
  }

  let group: Placed | null = null

  while (right.length > 0) {
    const spans = joined(right.map(piece => piece.spans))
    const width = widthOf(spans)
    const start = end - width
    // Two spaces between a piece before and the right group, as after the hint.
    const blocking = fixed.filter(piece => endOf(piece) + 2 > start)

    if (start >= left && blocking.length === 0) {
      group = { col: start, spans }
      break
    }

    // With the margin taken, a group of no moved bar (which would leave the meters' order) goes in the rightmost
    // free gap, ending a separator before the piece after it.
    const fits = (col: number) =>
      col >= left && fixed.every(piece => endOf(piece) + 2 <= col || col + width + SEPARATOR.length <= piece.col)
    const gap = barsLinedUp ? Math.max(...fixed.map(piece => piece.col - SEPARATOR.length - width).filter(fits)) : -Infinity

    if (gap > -Infinity) {
      group = { col: gap, spans }
      break
    }

    const contenders: Ranked[] = start < left ? right : [...right, ...blocking]
    // A piece wider than all the room after the hint can never be drawn, so it goes before any that could.
    const never = contenders.filter(piece => widthOf(piece.spans) > end - left)
    const worst = (never.length > 0 ? never : contenders).reduce((a, b) => (b.rank > a.rank ? b : a))
    right = right.filter(piece => piece !== worst)
    fixed = fixed.filter(piece => piece !== worst)
  }

  const placed: Placed[] = []

  for (const piece of [...fixed, ...(group ? [group] : [])].sort((a, b) => a.col - b.col)) {
    const before = placed[placed.length - 1]

    // A piece a separator after the one before it is drawn with the separator, as on the top row.
    if (before && endOf(before) + SEPARATOR.length === piece.col) {
      before.spans = [...before.spans, separatorSpan, ...piece.spans]
    } else {
      placed.push({ col: piece.col, spans: piece.spans })
    }
  }

  return placed.length === 0 ? null : placed
}

/** The leading pieces whose line (`hint`, two spaces, the pieces joined) fits in `room` cells. */
export function fitPieces(pieces: Span[][], hintWidth: number, room: number): Span[][] {
  const fits: Span[][] = []
  let used = hintWidth + 2

  for (const piece of pieces) {
    const next = used + (fits.length === 0 ? 0 : SEPARATOR.length) + widthOf(piece)

    if (next > room) {
      break
    }

    fits.push(piece)
    used = next
  }

  return fits
}

/**
 * Whether the font lacks the Nerd Font glyphs (font.ts): BETTER_TUI_NERD_FONT at 1 or 0 says so either way; else the
 * terminal's font setting, where it names a Nerd Font, has them, and any other font, or one the mod cannot read, not.
 */
async function noGlyphsIn($: EngineInterface, terminal?: TerminalFiles): Promise<boolean> {
  const none = await noGlyphsBySetting($)

  if (none !== undefined) {
    return none
  }

  const font = await fontIn($, terminal)
  return font === undefined || !nerdFont(font)
}

/**
 * Whether the font lacks the glyphs as BETTER_TUI_NERD_FONT says it, with no file read: true at 0, false at 1, else
 * undefined (the font decides).
 */
async function noGlyphsBySetting($: EngineInterface): Promise<boolean | undefined> {
  const set = await envOf($.env.get('BETTER_TUI_NERD_FONT'))

  return set === '1' || set === '0' ? set === '0' : undefined
}

/**
 * Whether the font lacks the Nerd Font glyphs, and whether it draws the repo's Symbol icon ⚷ (`repoSymbol`), as last
 * found; each undefined until found.
 */
type Glyphs = { none?: boolean; repoSymbol?: boolean }

/**
 * Whether the terminal's fonts draw ⚷ (U+26B7), the repo's Symbol icon (#414): not on Linux, whose standard font
 * (DejaVu Sans Mono) has none, the bar drawing `Repo →` there; Windows Terminal draws it from Segoe UI Symbol, under
 * WSL too (the Fable agent's DirectWrite probe of 2026-12-19). The platform is the engine's (d.ts SessionInfo.platform,
 * 2.1.352); where it cannot be read, ⚷.
 */
async function repoSymbolIn($: EngineInterface): Promise<boolean> {
  const info = await $.session.info().catch(() => undefined)
  return info?.platform !== 'linux'
}

/**
 * Whether a bar draw has ⚷: as the session's start found it. After a hot reload, until found, `Repo →`, which any font
 * draws; it is found after the draw, as the font is (drawnGlyphs), and the bar drawn again.
 */
async function drawnRepoSymbol($: EngineInterface, glyphs: Glyphs, pending: Set<string>): Promise<boolean> {
  if (glyphs.repoSymbol !== undefined) {
    return glyphs.repoSymbol
  }

  await read($, fontFound)
  afterDraw($, pending, 'repoSymbol', async () => {
    glyphs.repoSymbol ??= await repoSymbolIn($)
    await update($, fontFound, n => n + 1)
  })

  return false
}

/** Bumped when the font is found after a draw that drew words for want of it (after a hot reload): those rows redraw. */
const fontFound = atom({ plugin: 'better-tui', key: 'fontFound' } as const, 0)

/**
 * Whether a draw goes without the glyphs: as the session's start found it, or BETTER_TUI_NERD_FONT says. Where neither
 * has (after a hot reload, which raises no session.start), words, as a draw reads no file (#353): the font is found
 * after the draw (`afterDraw`), and the rows that drew words are drawn again with it.
 */
async function drawnGlyphs($: EngineInterface, glyphs: Glyphs, pending: Set<string>): Promise<boolean> {
  glyphs.none ??= await noGlyphsBySetting($)

  if (glyphs.none !== undefined) {
    return glyphs.none
  }

  await read($, fontFound)
  afterDraw($, pending, 'font', () => findGlyphs($, glyphs))

  return true
}

async function findGlyphs($: EngineInterface, glyphs: Glyphs): Promise<void> {
  glyphs.none ??= await noGlyphsIn($)
  await update($, fontFound, n => n + 1)
}

/**
 * The terminal's font setting: in VS Code's terminal (TERM_PROGRAM vscode), its terminal font family; in a Windows
 * Terminal window, the face its files (`terminal`, as read already, else read now) give WT_PROFILE_ID's profile
 * (font.ts's terminalFont). Undefined where it cannot be read.
 */
async function fontIn($: EngineInterface, terminal?: TerminalFiles): Promise<string | undefined> {
  if ((await envOf($.env.get('TERM_PROGRAM'))) === 'vscode') {
    const appData = (await envOf($.env.get('APPDATA'))) ?? ''
    const text = appData === '' ? undefined : await $.fs.read(vscodeSettings(appData)).catch(() => undefined)
    return text === undefined ? undefined : vscodeFont(text)
  }

  const { profileId, settings, fragments } = terminal ?? (await readTerminal($))
  return terminalFont(settings.map(file => file.text), profileId, fragments)
}

/** Whether NO_COLOR is set, as last read: at the session's start, or at the first draw after a hot reload (which raises none). */
type Colouring = { none?: boolean }

/** The colours a draw uses: the terminal background's palette, or none under NO_COLOR. */
async function inkOf($: EngineInterface, colouring: Colouring): Promise<Ink> {
  colouring.none ??= await noColourIn($)

  return colouring.none ? NO_INK : inkFor(await read($, backgroundAtom)).ink
}

/**
 * What a gather does not ask the engine for each time: the settings files as last read (at the session's start and
 * each minute), the model whose display name was last asked for, whether anything draws the session, the minute, and
 * the last gather asked for (`queue`), which the next waits for.
 */
type Sources = { settings?: unknown[]; labelled?: { id: string; label: string }; interactive?: boolean; minute: Ticker; queue?: Promise<void> }

/** Reads the settings files again: user, project, local and managed, lowest precedence first (an unreadable one: none). */
async function readSettings($: EngineInterface, sources: Sources): Promise<void> {
  const { home } = await folders($)
  const project = await $.session.root().catch(() => '')
  const files: unknown[] = []

  for (const path of home === '' ? [] : settingsFiles(home, project === '' ? home : project)) {
    try {
      files.push(JSON.parse(await $.fs.read(path)))
    } catch {
      files.push({})
    }
  }

  sources.settings = files
}

/** An env value, or undefined where it is unset or the read is refused. */
const envOf = (value: Promise<string | undefined>) => value.catch(() => undefined)

/** A path as the engine or the mod may spell it, for comparing: forward slashes, one case (Windows' paths are not cased). */
const samePath = (a: string, b: string) => a.replace(/\\/g, '/').toLowerCase() === b.replace(/\\/g, '/').toLowerCase()

/**
 * A Windows Terminal window's profile (WT_PROFILE_ID) and Terminal's settings files, which say how it draws it: none
 * where TERM_PROGRAM says another terminal draws the window (VS Code's, an ssh session), or Terminal is not there.
 */
async function terminalWindow($: EngineInterface) {
  const termProgram = await envOf($.env.get('TERM_PROGRAM'))
  const profileId = (await envOf($.env.get('WT_PROFILE_ID'))) ?? ''
  const local = (await envOf($.env.get('LOCALAPPDATA'))) ?? ''
  const skip = (termProgram ?? '') !== '' || profileId === '' || local === ''
  const programData = skip ? '' : ((await envOf($.env.get('ProgramData'))) ?? '')

  return { termProgram, profileId, files: skip ? [] : terminalSettings(local), fragments: skip ? [] : fragmentFolders(local, programData) }
}

/** The text of each JSON file in Terminal's fragment folders (fragmentFolders): each app's folder, listed, then read. */
async function fragmentTexts($: EngineInterface, roots: readonly string[]): Promise<(string | undefined)[]> {
  const texts: (string | undefined)[] = []

  for (const root of roots) {
    for (const app of await $.fs.list(root).catch(() => [])) {
      if (app.kind !== 'dir') {
        continue
      }

      for (const file of await $.fs.list(`${root}/${app.name}`).catch(() => [])) {
        if (file.kind === 'file' && file.name.toLowerCase().endsWith('.json')) {
          texts.push(await $.fs.read(`${root}/${app.name}/${file.name}`).catch(() => undefined))
        }
      }
    }
  }

  return texts
}

/**
 * What Windows Terminal's files say of the window, read once for the font and the background alike: its profile
 * (WT_PROFILE_ID), each settings file's text by path, and each fragment file's text; no file where Terminal does not
 * draw the window (terminalWindow).
 */
type TerminalFiles = { profileId: string; settings: { path: string; text: string | undefined }[]; fragments: (string | undefined)[] }

async function readTerminal($: EngineInterface): Promise<TerminalFiles> {
  const { profileId, files, fragments } = await terminalWindow($)
  const settings: TerminalFiles['settings'] = []

  for (const path of files) {
    settings.push({ path, text: await $.fs.read(path).catch(() => undefined) })
  }

  return { profileId, settings, fragments: await fragmentTexts($, fragments) }
}

/** Windows Terminal's settings files the background comes from: none where TERMINAL_BACKGROUND sets it. */
async function backgroundFiles($: EngineInterface): Promise<string[]> {
  const own = envBackground(await envOf($.env.get('TERMINAL_BACKGROUND'))) !== undefined
  return own ? [] : (await terminalWindow($)).files
}

/**
 * The terminal background (background.ts): TERMINAL_BACKGROUND, Windows Terminal's settings (`terminal`, as read
 * already, else read now), then the fallback from Claude Code's theme, with whether it was read (not the fallback).
 * Undefined where `changed`, one of Terminal's settings files, cannot be read now (gone, or no longer settings text):
 * the last background stays. A plugin's theme is read under its root in `roots` (`readTheme`).
 */
async function findBackground($: EngineInterface, roots: ReadonlyMap<string, string>, changed?: string, terminal?: TerminalFiles): Promise<Found | undefined> {
  const env = await envOf($.env.get('TERMINAL_BACKGROUND'))
  const termProgram = await envOf($.env.get('TERM_PROGRAM'))
  const { profileId, settings, fragments } = envBackground(env) !== undefined ? { profileId: '', settings: [], fragments: [] } : (terminal ?? (await readTerminal($)))

  for (const { path, text } of settings) {
    if (changed !== undefined && samePath(path, changed) && (text === undefined || !isSettingsText(text))) {
      return undefined
    }
  }

  const read = readBackground({ env, termProgram, profileId, terminal: settings.map(s => s.text), fragments })

  if (read !== undefined) {
    return { background: read, read: true }
  }

  const { setting, file } = await readTheme($, roots)
  return { background: themeBackground(setting, file), read: false }
}

/**
 * Claude Code's theme setting (`/config`'s row) and, for a custom theme, its file's text where it reads: the user's,
 * or a plugin's under its root in `roots` (`themeFile`).
 */
async function readTheme($: EngineInterface, roots: ReadonlyMap<string, string>): Promise<{ setting?: string; file?: string }> {
  const theme = (await $.config.list().catch(() => [])).find(row => row.key === 'theme')?.value
  const setting = typeof theme === 'string' ? theme : undefined
  const { config } = await folders($)
  const path = config === '' ? undefined : themeFile(setting, config, roots)
  const file = path === undefined ? undefined : await $.fs.read(path).catch(() => undefined)

  return { ...(setting === undefined ? {} : { setting }), ...(file === undefined ? {} : { file }) }
}

/**
 * The hint where the drawn theme's kind is not the terminal's (#415, the owner's Q15): one line at the session's start
 * naming the fix, for HINT_MS, which changes no setting. The status line draws it, above the bar, in the palette's text
 * colour: an engine toast is drawn in the theme's grey, which the mismatched theme leaves unreadable (#415's live checks
 * on 2.1.353: 2.18:1 on light, 3.06:1 on dark), and takes no colour. None where the background was not read, as the
 * fallback comes from the theme itself, where the theme's kind is not known (`auto` among them), under NO_COLOR, where
 * no theme draws, nor in a session no one sees (`claude -p`, the SDK).
 */
async function hintTheme($: EngineInterface, roots: ReadonlyMap<string, string>, found: Found | undefined, seen: boolean, colourless: boolean): Promise<void> {
  const { setting, file } = found?.read !== true || !seen || colourless ? {} : await readTheme($, roots)
  const theme = themeKind(setting, file)
  const terminal = found === undefined ? undefined : kindOf(found.background)
  const now = await $.clock.now()
  const hint =
    theme === undefined || theme === terminal
      ? null
      : { text: `better-tui: This terminal is ${terminal} but your theme is ${theme}: pick Auto in /theme`, until: now + HINT_MS }

  if (hint !== null || (await read($, themeHintAtom)) !== null) {
    await update($, themeHintAtom, () => hint)
  }

  if (hint !== null) {
    $.clock.after(HINT_MS, () => void endHint($, hint.until))
  }
}

/**
 * Takes the theme hint off once its time is up, unless a later session's start set another. Tried again while a draw
 * runs, which refuses a write (2.1.346 observed: `drawing is pure`), as `tell` is.
 */
async function endHint($: EngineInterface, until: number, tries = 1): Promise<void> {
  try {
    if ((await read($, themeHintAtom))?.until === until) {
      await update($, themeHintAtom, () => null)
    }
  } catch {
    if (tries < TELL_TRIES) {
      $.clock.after(TELL_RETRY_MS, () => void endHint($, until, tries + 1))
    }
  }
}

/** Draws the mod on `background`: its colours built first, so the draws the change sets off only read them. */
async function useBackground($: EngineInterface, background: string | undefined): Promise<void> {
  if (background === undefined) {
    return
  }

  inkFor(background)
  const { value } = await $.state.get({ plugin: 'better-tui', key: 'background' })

  if (value !== background) {
    await update($, backgroundAtom, () => background)
  }
}

/**
 * Gathers the bar's figures and writes them to `barAtom` when they changed: usage, the model and its display name,
 * the working copy, the auto-compact window, and the effort (`effort` given: a request or `/effort` said it, null for
 * none; not given, the last one, or before any said it the settings'). A plan window keeps its last report. While the
 * session is drawn it keeps one timer going, each minute: the session time and the reset times move with the clock.
 *
 * One gather at a time, in the order they are asked for: each reads the bar, waits on the engine, then writes the bar
 * from what it read, so one running beside another (usage moved as `/effort` ran) would undo the other's write.
 */
function gather($: EngineInterface, sources: Sources, effort?: string | null): Promise<void> {
  const run = (sources.queue ?? Promise.resolve()).then(() => gatherNow($, sources, effort))
  sources.queue = run.catch(() => undefined)

  return run
}

async function gatherNow($: EngineInterface, sources: Sources, effort?: string | null): Promise<void> {
  // After a hot reload no session.start says whether anything draws the session: the session's surfaces do ("Empty
  // in a plain -p run", d.ts `$.session.surfaces`); a call another mod's hook refuses counts as none.
  sources.interactive ??= (await $.session.surfaces().catch(() => [])).length > 0

  if (sources.interactive) {
    await keepTicking($, sources.minute, 60_000, () => true, async () => {
      await readSettings($, sources)
      await gather($, sources)
    })
  }

  const { value: before } = await $.state.get({ plugin: 'better-tui', key: 'bar' })
  const figures = await $.session.usage().catch(() => undefined)
  const id = await $.session.model().catch(() => '')

  if (sources.labelled?.id !== id) {
    const named = await $.session.usage({ breakdown: 'summary' }).catch(() => undefined)
    sources.labelled = { id, label: named?.context.breakdown?.modelLabel ?? id }
  }

  const cwd = await $.session.cwd().catch(() => '')
  const copy = cwd === '' ? null : await $.vcs.detect({ path: cwd }).catch(() => null)

  if (sources.settings === undefined) {
    await readSettings($, sources)
  }

  const files = sources.settings ?? []
  const window = figures?.context.window || 200_000
  const plans = { ...before?.plans }

  for (const limit of figures?.rateLimits ?? []) {
    if (limit.kind === 'five_hour' || limit.kind === 'seven_day') {
      const resetsAt = limit.resetsAt === undefined ? Number.NaN : Date.parse(limit.resetsAt)
      plans[limit.kind] = Number.isFinite(resetsAt) ? { percent: limit.percentUsed, resetsAt } : { percent: limit.percentUsed }
    }
  }

  const stepped = effort !== undefined || before?.stepped === true
  const level =
    effort !== undefined
      ? (effort ?? undefined)
      : stepped
        ? before?.effort
        : settingEffort(id, await $.env.get('CLAUDE_CODE_EFFORT_LEVEL').catch(() => undefined), files)
  const repo = copy?.remote ? remoteRepo(copy.remote) : undefined
  const branch = copy?.branch ?? copy?.revision?.slice(0, 7) ?? undefined
  const data: BarData = {
    ...(repo === undefined ? {} : { repo }),
    ...(branch === undefined ? {} : { branch }),
    // A detached HEAD: the branch is the commit's short sha (#437 keeps its `Branch →`).
    ...(branch !== undefined && !copy?.branch ? { detached: true as const } : {}),
    ...(id === '' ? {} : { model: sources.labelled }),
    ...(level === undefined ? {} : { effort: level }),
    ...(stepped ? { stepped } : {}),
    tokens: figures?.context.tokens ?? 0,
    window,
    compact: compactWindow(id, window, await $.env.get('CLAUDE_CODE_AUTO_COMPACT_WINDOW').catch(() => undefined), files),
    plans,
    ...(figures?.cost === undefined ? {} : { cost: figures.cost.usd }),
    // Only a time: NaN would reach the state as null (JSON), and an infinite start is none.
    ...(figures !== undefined && Number.isFinite(figures.startedAt) ? { startedAt: figures.startedAt } : {}),
    now: await $.clock.now(),
  }

  if (JSON.stringify(data) !== JSON.stringify(before)) {
    await update($, barAtom, () => data)
  }
}

/**
 * The welcome logo's mascot, its three rows as Claude Code 2.1.353 holds them (one string joined by newlines, UTF-16 at
 * byte offset 109241768 of the binary): its eyes are the quadrants the two U+259B cells leave out.
 */
const MASCOT = [' \u2590\u259B\u2588\u2588\u2588\u259B\u2588', '\u259D\u259C\u2588\u2588\u2588\u2588\u2588\u2588\u2580', ' \u259D\u259D   \u259D\u259D '] as const

/** The cells the mascot takes, its widest row. */
const MASCOT_CELLS = 9

export const register: Register = on => {
  const colouring: Colouring = {}

  // What the mod knows of each subagent, by the Agent call's tool_use_id, and
  // the subagent id its loop's events carry, mapped back to that tool_use_id.
  // A hot reload empties both; rows are then the unknown kind until the next spawn.
  const agents = new Map<string, AgentRecord>()
  const byAgentId = new Map<string, string>()
  const runs = (a: AgentRecord) => a.finishedAt === undefined
  const any = (test: (a: AgentRecord) => boolean) => [...agents.values()].some(test)

  // The colour each agent type's definition sets (definitions.ts), read once per type, and the plugin roots its
  // plugin agents' definitions are under. A hot reload empties both: the next spawn of a type, or the lookup after a
  // draw of one (`drawnColour`), reads it again.
  const defs = definitions()
  // What draws have asked to be read once they are over (`afterDraw`: a type's colour, the font), until it is read.
  const waiting = new Set<string>()

  // The newest AGENTS_KEPT finished records stay, and every running one; an older finished row is then drawn as the
  // kind the mod never saw, on a redraw that reaches it (a resize redraws the whole transcript). A record is a few
  // hundred bytes, so a thousand stay small.
  const AGENTS_KEPT = 1000
  const prune = () => {
    let finished = [...agents.values()].filter(a => !runs(a)).length

    for (const [id, a] of agents) {
      if (finished <= AGENTS_KEPT) {
        break
      }

      if (!runs(a)) {
        agents.delete(id)
        finished--
      }
    }

    for (const [agentId, id] of byAgentId) {
      if (!agents.has(id)) {
        byAgentId.delete(agentId)
      }
    }
  }

  // Each timer period is a dispatch through the host, so a timer runs only while something needs it, and none in a
  // session no one sees. `every` stops at a hot reload, which starts these over too. A reload raises no session.start,
  // so `interactive` starts unknown (no timer) and the first spawn or gather asks the session whether anything draws it.
  let interactive: boolean | undefined
  // A running agent's row shows its elapsed time: a tick each second while one runs, which lapses once none does. A
  // spawn starts it, and so does a step, should another mod's hook have ended it by refusing a period.
  const seconds: Ticker = { at: 0 }

  // The status bar's sources (Sources), and whether the font has the Nerd Font glyphs.
  const sources: Sources = { minute: { at: 0 } }
  const glyphs: Glyphs = {}

  // The session's slash command names, asked for at most once a turn: the first row that needs them asks, and they
  // go stale at the main loop's turn end (or a session start), as commands come and go between turns (a skill
  // written, a plugin turned off; /clear, /resume and /branch raise no session.start).
  let commandNames = new Set<string>()
  let commandsFresh = false

  // The background the session last kept its generated theme current for (`themeFor`).
  const themed: Themed = {}

  on('session.start', async ($, e, next) => {
    interactive = e.isInteractive
    colouring.none = await noColourIn($)
    commandsFresh = false
    const result = await next(e)

    // Windows Terminal's files, read once: whether the font has the Nerd Font glyphs, and the terminal background,
    // from which every colour the mod draws comes.
    const terminal = await readTerminal($)
    glyphs.none = await noGlyphsIn($, terminal)
    glyphs.repoSymbol = await repoSymbolIn($)
    const found = await findBackground($, defs.roots, undefined, terminal)
    await useBackground($, found?.background)
    themed.background = undefined
    themed.read = undefined
    await themeFor($, themed, found)
    await hintTheme($, defs.roots, found, e.isInteractive, colouring.none === true)

    // The bar's figures, and from now on each minute: its session time and reset times move with the clock.
    sources.interactive = interactive
    await readSettings($, sources)
    await gather($, sources)

    return result
  })

  // The session watches Windows Terminal's settings files that are there, where the background comes from them: a
  // SessionStart's `watchPaths`, after which each change raises FileChanged (2.1.346, observed for a file outside the
  // folder: agent-wiki shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 2).
  on('classic.SessionStart', async ($, e, next) => {
    const result = await next(e)
    const watched: string[] = []

    for (const path of await backgroundFiles($)) {
      if (await $.fs.exists(path).catch(() => false)) {
        watched.push(path)
      }
    }

    return watched.length === 0 ? result : { ...result, watchPaths: [...(result.watchPaths ?? []), ...watched] }
  })

  // Terminal's settings changed (a scheme picked, a profile's colours): the background again, and the mod drawn in its
  // colours; a file that cannot be read now keeps the last.
  on('classic.FileChanged', async ($, e, next) => {
    const result = await next(e)

    if ((await backgroundFiles($)).some(path => samePath(path, e.file_path))) {
      const found = await findBackground($, defs.roots, e.file_path)
      await useBackground($, found?.background)
      await themeFor($, themed, found)
    }

    return result
  })

  // Usage moved: the first request's and the turn's end (2.1.346, observed; not each request mid-turn).
  on('session.measure', async ($, e, next) => {
    const result = await next(e)
    await gather($, sources)
    return result
  })

  // A prompt's row is bound to its prompt before it goes on, as the screen may draw it before it is stored (`bindRow`).
  // A slash command's result row: `/effort` and `/model` say what they set, the picker's choice too, with no turn
  // (2.1.346, observed: agent-wiki shared/notes/claude-code/2026-12-14-mod-effort-model-live-signals-2.1.346.md, A2).
  // Only the main conversation's own output row, a user row at the door `command` whose text is the output's
  // (observed there: no agentId, door `command`): a response, a tool result or a prompt that quotes one sets nothing.
  on('session.append', async ($, e, next) => {
    const text = e.message.content.map(block => (block.type === 'text' ? block.text : '')).join('')

    if (e.agentId === undefined && (e.door === 'prompt' || e.door === 'delivery')) {
      const row = { uuid: e.uuid, door: e.door, name: e.message.name, origin: e.origin.kind, text }
      await serial(() => bindRow($, row, pending)).catch(() => undefined)
    }

    const result = await next(e)

    if (e.agentId === undefined && e.door === 'command' && e.message.type === 'user' && text.startsWith('<local-command-stdout>')) {
      const effort = /Set effort level to (\w+)/.exec(text)?.[1]

      if (effort !== undefined || /Set model to /.test(text)) {
        await gather($, sources, effort)
      }
    }

    return result
  })

  // The model changed (2.1.346, observed for `/model sonnet`, A3): its id and display name.
  on('classic.PostModelSwitch', async ($, e, next) => {
    const result = await next(e)
    await gather($, sources)
    return result
  })

  // A plugin the engine loads: its agents' definitions are under its root (`<plugin>:<agent>` types). The engine raises
  // this for each plugin loaded after this mod, and its judges are the plugins admitted before it (d.ts 2.1.346,
  // 'plugin.register'); a bundled plugin's root is `builtin`, no folder.
  on('plugin.register', async ($, e, next) => {
    const result = await next(e)

    if (result.refuse === undefined && e.root !== 'builtin') {
      addPlugin(defs, e.name, e.root)
    }

    return result
  })

  const known = (agentId: string | undefined) => {
    const toolUseId = agentId === undefined ? undefined : byAgentId.get(agentId)

    return toolUseId === undefined ? undefined : agents.get(toolUseId)
  }

  // The Agent call wraps the agent's whole run: it returns at completion, or at
  // once when the agent was backgrounded (from the start or by ctrl+b mid-run).
  // Any other end of the call (an error, a deny, a throw beneath) ends the run too:
  // no turn.complete may follow, and a record left running keeps the timers on.
  on('tool.call', { tool: 'Agent' }, async ($, e, next) => {
    let answer: Awaited<ReturnType<typeof next>>

    try {
      answer = await next(e)
    } catch (error) {
      const record = agents.get(e.tool_use_id)

      if (record !== undefined) {
        await end($, record)
      }

      throw error
    }

    const record = agents.get(e.tool_use_id)
    const status = answer.result === undefined ? undefined : (answer.result as { status?: string }).status

    if (record === undefined) {
      return answer
    }

    if (answer.isError === true || answer.deny !== undefined || answer.result === undefined) {
      await end($, record)
    } else if (status !== undefined) {
      const now = await $.clock.now()

      if (status === 'async_launched' || status === 'remote_launched') {
        record.background = true
      }

      // A remote agent has no local loop: no event will ever end its row.
      if (status === 'remote_launched') {
        record.action = 'remote'
        record.finishedAt ??= now
      }

      if (status === 'completed') {
        record.finishedAt ??= now
      }

      await bump($, record)
    }

    return answer
  })

  on('agent.spawn', async ($, e, next) => {
    const result = await next(e)
    const now = await $.clock.now()

    // A SendMessage resume raises the spawn again, with `resume` naming the agent (d.ts, 2.1.337) and, by the resumed
    // run's notification, the SendMessage call's tool_use_id: the run belongs to the record its Agent row already
    // draws, found by the agent id, which runs again from now, in
    // the background (the message's answer comes as a notification). A resume of an agent the mod never saw (spawned
    // before a reload) makes no record: no Agent row of this session would draw it.
    if (e.resume !== undefined) {
      const toolUseId = byAgentId.get(e.resume.agentId)
      const record = toolUseId === undefined ? undefined : agents.get(toolUseId)

      if (toolUseId === undefined || record === undefined) {
        return result
      }

      // The record moves last, so `prune` drops it by this run, not by its first spawn.
      agents.delete(toolUseId)
      agents.set(toolUseId, record)

      // The resumed run has done nothing yet: until its first step ends the row says what the agent was asked to do,
      // not the last run's action. A message to an agent that still runs goes on with its run and keeps its start.
      if (!runs(record)) {
        record.startedAt = now
      }

      record.finishedAt = undefined
      record.background = true
      record.action = undefined
      // A stopped agent a message wakes runs again: its next end is its own (#424).
      delete record.stopped
      // The finished row reads agentChange, not the tick: this draws it again, running, and from then on it reads the tick.
      await update($, agentChange, n => n + 1)
    } else {
      agents.set(e.tool_use_id, {
        type: e.subagentType,
        description: e.description,
        model: result.model,
        background: e.background,
        startedAt: now,
        tokens: 0,
        ...(e.parentAgentId === undefined ? {} : { parent: e.parentAgentId }),
      })

      if (result.agentId !== undefined) {
        byAgentId.set(result.agentId, e.tool_use_id)
      }

      prune()
      // The type's colour, read now (once per type), so its row's first draw reads no file.
      await colourOf($, defs, e.subagentType)
    }

    // "Empty in a plain -p run" (d.ts, `$.session.surfaces`); a call another mod's hook refuses counts as none. A
    // gather may have asked already.
    interactive ??= sources.interactive ?? (await $.session.surfaces().catch(() => [])).length > 0
    sources.interactive = interactive

    if (interactive) {
      await keepTicking($, seconds, 1000, () => any(runs), () => update($, agentTick, n => n + 1))
    }

    await update($, agentTick, n => n + 1)

    return result
  })

  // A subagent's step moves its row. A main-loop step (no agentId) says the effort the request asks for, the
  // authoritative one (a cap or CLAUDE_CODE_EFFORT_LEVEL can differ from what /effort said; d.ts TurnStepInput.effort,
  // absent for none), and moves the usage the bar shows (d.ts: read `$.session.usage()` after the step's `next`).
  on('turn.step', async function* ($, e, next) {
    if (e.agentId === undefined) {
      const effort = e.effort === undefined ? null : String(e.effort)
      const { value: shown } = await $.state.get({ plugin: 'better-tui', key: 'bar' })

      if (shown !== null && shown !== undefined && (shown.effort ?? null) !== effort) {
        await update($, barAtom, d => (d === null ? d : { ...d, effort: effort ?? undefined, stepped: true }))
      }

      const result = yield* next(e)
      await gather($, sources, effort)
      return result
    }

    const record = known(e.agentId)

    if (interactive && record !== undefined && runs(record)) {
      await keepTicking($, seconds, 1000, () => any(runs), () => update($, agentTick, n => n + 1))
    }

    // The effort is the step's own, known before it streams: the row shows it from the first step's start.
    if (record !== undefined && e.effort !== undefined && record.effort !== String(e.effort)) {
      record.effort = String(e.effort)
      await bump($, record)
    }

    const result = yield* next(e)

    if (record === undefined) {
      return result
    }

    const before = `${record.tokens}|${record.action}`

    if (result.usage !== null) {
      const u = result.usage
      // The latest step's counts: each call reads the whole context again, so a sum would count it once per step.
      record.tokens = u.input_tokens + u.output_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens
    }

    // A subagent runs nested inside this mod's own tool.call frame for the Agent
    // call, so its tool.call never reaches a hook: the step's tool uses say what it does.
    const last = result.toolUses.at(-1)

    if (last !== undefined) {
      const d = describeTool(last.name, last.input as Record<string, unknown>, await $.session.cwd())
      record.action = `${d.verb[0]} ${d.detail}`
    }

    // One bump when the step ends, and none when it changed nothing the row shows.
    if (`${record.tokens}|${record.action}` !== before) {
      await bump($, record)
    }

    return result
  })

  on('turn.complete', async ($, e, next) => {
    // A subagent's turn is not the main loop's: no turn-end line, so no record.
    if (e.agentId === undefined) {
      commandsFresh = false

      const key = { plugin: 'better-tui', key: 'turns' } as const
      const { value = [] } = await $.state.get(key)
      const seq = (value.at(-1)?.seq ?? -1) + 1
      const kept = [...value, { seq, durationMs: e.durationMs, endedAt: await $.clock.now() }].slice(-TURNS_KEPT)
      await $.state.set(key, kept)

      // A row whose record dropped out keeps a marker, not nothing: with no claim it would claim again on its next
      // redraw, and take a newer record of the same length. The markers go only past the cap, the oldest first.
      const oldest = kept[0]?.seq ?? 0

      for (const [row, at] of claimedTurns) {
        if (at < oldest && at !== DROPPED) {
          claimedTurns.set(row, DROPPED)
        }
      }

      // A claim on a kept record stays whatever the cap: only markers go, the oldest first. A row whose marker went
      // (past MARKS_KEPT rows) can claim again, and takes a record of its length only while that one's own row has
      // not been drawn.
      capMap(claimedTurns, MARKS_KEPT, row => claimedTurns.get(row) !== DROPPED)
    }

    const record = known(e.agentId)

    if (record !== undefined) {
      // A record already ended keeps its time: a TaskStop result may end it before its aborted run's end comes (#424).
      if (runs(record)) {
        record.finishedAt = await $.clock.now()
      }

      // A run that ended by interruption was stopped (TaskStop, the task list's stop): its rows say so (#424).
      if (e.isAborted) {
        record.stopped = true
      }

      await bump($, record)
    }

    const result = await next(e)

    // The main turn's end: its tools may have moved the branch or the files the bar reads.
    if (e.agentId === undefined) {
      await gather($, sources)
    }

    return result
  })

  // Background shells that run now, by the id the Bash/PowerShell result gave.
  // Event hooks publish the set to `runningShells`, which the turn-end lines
  // read, so they redraw as shells start and end. A ui.render hook may not
  // write $.state but may write the module, so the task-notification row can
  // end one too; the lines count from here and show it on their next redraw.
  const shells = new Set<string>()
  const all = () => [...shells]

  // How each call's row draws its result, as the last group that listed it was drawn (#419): `inline` for an expanded
  // group's (--verbose, a group a hook unfolded), whose rows draw their results inline and get no ToolResult;
  // `standalone` for a folded group's, whose calls the fullscreen full view (ctrl+o) draws as rows of their own, each
  // result its own ToolResult (d.ts 2.1.353 ToolGroup's remark at 15518). A ui.render hook may not write $.state, so the
  // ToolGroup hook keeps them here. Only a `standalone` row takes the mod's full-view row: one whose group the mod has
  // not seen (drawn before its group, or after a hot reload, which empties the map) is the engine's, as nothing says the
  // group is drawn first (engine-scout saw it so in six demos of 2.1.353, no reload or scroll tried: agent-wiki
  // shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, Q2).
  const rowResults = new Map<string, 'inline' | 'standalone'>()
  /** The most ids kept: the oldest go past it, as a row that old has long scrolled away. */
  const ROW_RESULTS_KEPT = 2000

  // A call that went to the background (run_in_background, ctrl+b, a timeout) answers with the task's id.
  const backgrounded = (answer: { result?: unknown }) => {
    const id = answer.result === undefined ? undefined : (answer.result as { backgroundTaskId?: string }).backgroundTaskId

    if (id !== undefined && id !== '') {
      shells.add(id)
    }

    return id !== undefined && id !== ''
  }

  on('tool.call', { tool: 'Bash' }, async ($, e, next) => {
    const answer = await next(e)

    if (backgrounded(answer)) {
      await update($, runningShells, all)
    }

    return answer
  })

  on('tool.call', { tool: 'PowerShell' }, async ($, e, next) => {
    const answer = await next(e)

    if (backgrounded(answer)) {
      await update($, runningShells, all)
    }

    return answer
  })

  on('tool.call', { tool: 'TaskStop' }, async ($, e, next) => {
    const answer = await next(e)
    const id = answer.result === undefined ? undefined : (answer.result as { task_id?: string }).task_id

    if (id !== undefined && shells.delete(id)) {
      await update($, runningShells, all)
    }

    // A background agent's task is its one id (d.ts, AgentInfo.id): the stop ends its record, which then reads
    // `(stopped)` (#424, the owner's Q38). Its aborted run may have ended the record first, as done: still stopped.
    const record = answer.isError === true ? undefined : known(id)

    if (record !== undefined && record.stopped !== true) {
      record.stopped = true

      if (runs(record)) {
        await end($, record)
      } else {
        await bump($, record)
      }
    }

    return answer
  })

  // A shell whose notification never came (the engine lost it, or the mod reloaded between) must not run on here
  // forever: the engine's Stop lists the background work still in flight, so a shell missing there has ended (its
  // `id` is the Bash result's backgroundTaskId, observed on 2.1.337). The field is optional: absent, it says nothing.
  on('classic.Stop', async ($, e, next) => {
    // A background agent stopped with no turn.complete (TaskStop, a kill) would run on here forever: the session's own
    // list says which agents still run, by the id agent.spawn answered (d.ts, AgentInfo). One it no longer lists, or
    // lists as ended, is over; one it lists as `killed` (d.ts 2.1.352, AgentInfo.taskStatus) was stopped, and its rows
    // say so (#424). A list another mod's hook refuses, or one that throws, says nothing: no agent ends.
    const background = [...byAgentId].filter(([, id]) => {
      const a = agents.get(id)
      return a !== undefined && a.background && runs(a)
    })
    const listed = background.length === 0 ? undefined : await $.agent.list().catch(() => undefined)

    if (listed !== undefined) {
      const live = new Set(listed.filter(a => LIVE.has(a.taskStatus)).map(a => a.id))
      const killed = new Set(listed.filter(a => a.taskStatus === KILLED).map(a => a.id))

      for (const [agentId, id] of background) {
        const record = agents.get(id)

        if (record !== undefined && !live.has(agentId)) {
          if (killed.has(agentId)) {
            record.stopped = true
          }

          await end($, record)
        }
      }
    }

    const tasks = e.background_tasks

    if (tasks !== undefined) {
      const live = new Set(tasks.map(task => task.id))
      const gone = all().filter(id => !live.has(id))

      if (gone.length > 0) {
        for (const id of gone) {
          shells.delete(id)
        }

        await update($, runningShells, all)
      }
    }

    return next(e)
  })

  // Rows of the turn-end line pair with `turns` the way prompts pair with their times:
  // `claimedTurns` pins a row (e.requestId) to its record's `seq`, so each row keeps
  // its own record on every redraw, and as the cap drops the oldest.
  const TURNS_KEPT = 200
  const claimedTurns = new Map<string, number>()
  /** The claim of a turn-end row whose record dropped out: the row is the engine's line from then on. */
  const DROPPED = -1

  on('ui.render', { component: 'TurnDuration' }, async ($, e, next) => {
    const { word, durationMs, isExpanded, waitingFor } = e.props

    if (e.surface !== 'terminal' || isExpanded === true || waitingFor !== undefined) {
      return next(e)
    }

    const { value = [] } = await $.state.get({ plugin: 'better-tui', key: 'turns' })
    let at = claimedTurns.get(e.requestId)

    if (at === DROPPED) {
      return next(e)
    }

    if (at === undefined) {
      const used = new Set(claimedTurns.values())
      const found = value.find(r => r.durationMs === durationMs && !used.has(r.seq))

      if (found === undefined) {
        return next(e)
      }

      at = found.seq
      claimedTurns.set(e.requestId, at)
    }

    const record = value.find(r => r.seq === at)

    // A background agent still ran when the turn ended: the engine's line says so
    // (`Waiting for 1 background agent to finish`), and only it knows when one ends.
    const waiting = (r: TurnRecord) => [...agents.values()].some(a => a.background && a.finishedAt === undefined && a.startedAt <= r.endedAt)

    if (record === undefined || waiting(record)) {
      return next(e)
    }

    // As the engine's line does, every turn-end line says while a background shell runs.
    // Reading the state redraws the line when a shell starts or ends; the count is the module's.
    await read($, runningShells)
    const running = shells.size

    const line = turnLine(record)
    const ink = await inkOf($, colouring)
    const { Box, Text } = $.ui.resolve(e)

    // The engine's line keeps a blank line above it; the row it replaces is that whole line.
    return (
      <Box flexDirection="row" width="100%" marginTop={1}>
        <Box minWidth={2}>
          <Text color={ink.claudeMark}>✻</Text>
        </Box>
        <Text color={ink.dim}>{`${word} for`}</Text>
        <Text>{' '}</Text>
        <Text bold color={ink.text}>
          {line.duration}
        </Text>
        <Text color={ink.success}>{` · done ${line.done}`}</Text>
        {running > 0 && <Text color={ink.dim}>{` · ${running} ${running === 1 ? 'shell' : 'shells'} still running`}</Text>}
      </Box>
    )
  })

  // The welcome logo (#417): the engine's, its mascot in Claude orange as the palette moves it to the background (on a
  // light one Anthropic's orange darkened only to 4.5:1, #397), where built-in light draws the dark theme's #d77757 at
  // 2.89:1. The props carry every line the logo shows (d.ts 2.1.352, `Welcome`, 15707); the engine draws its own dim
  // line after the tree for what the person must see (an expired trial, Remote Control's status).
  on('ui.render', { component: 'Welcome' }, async ($, e, next) => {
    const { version, model, plan, cwd, agent } = e.props

    if (e.surface !== 'terminal') {
      return next(e)
    }

    const ink = await inkOf($, colouring)
    const { Box, Text } = $.ui.resolve(e)

    // As the engine's logo lays it out: the mascot, two cells, then the name and version, the model and plan, and the
    // folder, each cut to the width (the d.ts 2.1.353 `Welcome`, 15750: "the mascot, and the version, model, plan and
    // folder lines"). The version, model and folder words dim, as the engine draws them in the theme's `inactive`
    // (2.1.348: agent-wiki shared/notes/claude-code/2026-12-16-light-bg-grey-text-2.1.348.md, section 3), the name bold
    // in the text colour, as #417's live check of 2026-12-19 passed it (agent-wiki
    // claude-setup/2026-12-18-better-tui-bundled-font.md, spec #409). In a session run as an agent the folder line starts
    // `@<agent> · ` (2.1.353, the same live check, #417's Q43); the name in the prompt's border is the engine's.
    return (
      <Box flexDirection="row">
        <Box flexDirection="column" width={MASCOT_CELLS} marginRight={2} flexShrink={0}>
          {MASCOT.map(row => (
            <Text color={ink.claudeMark}>{row}</Text>
          ))}
        </Box>
        <Box flexDirection="column">
          <Text wrap="truncate-end">
            <Text bold color={ink.text}>
              Claude Code
            </Text>
            <Text color={ink.dim}>{` v${version}`}</Text>
          </Text>
          <Text color={ink.dim} wrap="truncate-end">
            {[model, plan].filter(part => part !== '').join(' · ')}
          </Text>
          <Text color={ink.dim} wrap="truncate-end">
            {[agent === null ? '' : `@${agent}`, cwd].filter(part => part !== '').join(' · ')}
          </Text>
        </Box>
      </Box>
    )
  })

  // Each kept prompt is bound to the row it became, by that row's uuid, at its `session.append` (`bindRow`), and a
  // row draws its bound prompt's time (`rowTime`). So identical prompts show their own times whatever order their rows
  // are drawn in (a hot reload's and lazy fullscreen drawing's too: the binding is in $.state), and a row with no kept
  // prompt behind it (an earlier session's, a record that dropped out) shows none.
  //
  // A turn-end row whose record dropped out keeps a marker (above); the markers have a cap of their own, MARKS_KEPT,
  // far past a session's rows.
  const PROMPTS_KEPT = 200
  const MARKS_KEPT = 10_000
  /**
   * The text of each kept prompt typed over a running turn until its delivery binds it, by its `seq`: the delivery's
   * text frames it. In the module alone, as the store never holds a prompt's text; a hot reload empties it.
   */
  const pending = new Map<number, string>()
  /**
   * Runs `work` on the kept prompts once the work before it is done: a prompt kept and a row bound together each read
   * and write the whole store, and one would undo the other.
   */
  let queue: Promise<void> = Promise.resolve()
  const serial = <T,>(work: () => Promise<T>): Promise<T> => {
    const run = queue.then(work)
    queue = run.then(
      () => undefined,
      () => undefined,
    )

    return run
  }

  on('prompt.submit', async ($, e, next) => {
    let stored: number | undefined

    // Only the composer's prompts get a card, so only theirs are kept.
    if (e.origin.kind === 'composer') {
      const at = await $.clock.now()

      stored = await serial(async () => {
        const ref = { plugin: 'better-tui', key: 'promptTimes' } as const
        const { value } = await $.state.get(ref)
        // An older copy of the mod kept { text: times }: that store starts over.
        const kept: PromptTimes = Array.isArray(value) ? value : []
        const seq = (kept.at(-1)?.seq ?? -1) + 1
        // Typed over a running turn (`turnId` set): delivered into it, with no user row of its own (engine-scout,
        // 2.1.346: the same with the queue key). A turn that only waits for a background agent has ended: no `turnId`.
        const mid = e.turnId !== undefined

        if (mid) {
          pending.set(seq, e.text)
        }

        for (const s of pending.keys()) {
          if (s <= seq - PROMPTS_KEPT) {
            pending.delete(s)
          }
        }

        await $.state.set(ref, [...kept, { seq, key: promptKey(e.text), at, ...(mid ? { mid: true as const } : {}) }].slice(-PROMPTS_KEPT))
        return seq
      })
    }

    // A finished background task reaches the session as a notification naming it.
    const ended = e.origin.kind === 'task-notification' ? /<task-id>([^<]+)<\/task-id>/.exec(e.text)?.[1] : undefined

    if (ended !== undefined && shells.delete(ended)) {
      await update($, runningShells, all)
    }

    // The prompt is kept before it goes on, as its row is appended and may draw before `next` resolves. One that does
    // not enter (a hook's `{ drop }`, or a throw beneath) has no row: its record goes.
    let result: Awaited<ReturnType<typeof next>> | undefined

    try {
      result = await next(e)
      return result
    } finally {
      const dropped = stored

      if (dropped !== undefined && (result === undefined || result.drop !== undefined)) {
        pending.delete(dropped)
        await serial(() => forget($, dropped))
      }
    }
  })

  // A slash command may change the commands with no turn to end (/plugin, /reload-plugins, /clear): every one raises
  // command.run, the engine's own too (d.ts), so the names go stale once it has run.
  on('command.run', async (_, e, next) => {
    try {
      return await next(e)
    } finally {
      commandsFresh = false
    }
  })

  on('ui.render', { component: 'UserMessage' }, async ($, e, next) => {
    // The engine reports a finished background task as a notification row: its id ends the shell.
    const ended = e.props.origin.kind === 'task-notification' ? e.props.task?.id : undefined

    if (ended !== undefined) {
      shells.delete(ended)
    }

    if (e.surface !== 'terminal' || e.props.origin.kind !== 'composer') {
      return next(e)
    }

    const { Box, Text } = $.ui.resolve(e)
    const ink = await inkOf($, colouring)
    const { text } = e.props
    // A slash command's row (the one /compact keeps reaches here; a typed one is the engine's echo) is a card in the
    // permission violet of the command output cards. A prompt that starts with a path (`/tmp is full`) names no command.
    const name = /^\/(\S+)/.exec(text)?.[1]

    if (name !== undefined && !commandsFresh) {
      commandNames = new Set((await $.command.list()).map(c => c.name))
      commandsFresh = true
    }

    const none = await drawnGlyphs($, glyphs, waiting)

    if (name !== undefined && commandNames.has(name)) {
      return (
        <Box borderStyle="round" borderColor={ink.permissionMark} paddingX={1}>
          <Text color={ink.permission} bold>
            {`${icon(none, '\u{F120}', '  ')}You ran ${text}`}
          </Text>
        </Box>
      )
    }

    // Read at every draw, so a row the screen showed before its `session.append` draws its time once bound.
    const { value } = await $.state.get({ plugin: 'better-tui', key: 'promptTimes' })
    const at = rowTime(Array.isArray(value) ? value : [], e.requestId, promptKey(text))
    const header = `${icon(none, '\u{F007}', '  ')}You prompted${at === null ? '' : ` · ${clock(at)}`}`

    return (
      <Box flexDirection="column" borderStyle="round" borderColor={ink.claudeMark} paddingX={1}>
        <Text color={ink.claude} bold>
          {header}
        </Text>
        <Text>{promptText(text)}</Text>
      </Box>
    )
  })

  on('ui.render', { component: 'CommandOutput' }, async ($, e, next) => {
    if (e.surface !== 'terminal') {
      return next(e)
    }

    const inner = await next(e)

    // A row the engine drew empty (a Box with no children) stays empty.
    if (inner.type === 'Box' && !inner.children?.length) {
      return inner
    }

    const { Box, Text } = $.ui.resolve(e)
    const ink = await inkOf($, colouring)
    const { command, args, isErrored } = e.props
    const role: Role = isErrored ? 'error' : 'permission'
    const colour = ink[role]
    const none = await drawnGlyphs($, glyphs, waiting)

    return (
      <Box flexDirection="column" borderStyle="round" borderColor={ink[markOf(role)]} paddingX={1}>
        <Text color={colour} bold>
          {`${icon(none, '\u{F120}', '  ')}/${command}${args === '' ? '' : ` ${args}`}`}
        </Text>
        {inner}
      </Box>
    )
  })

  on('ui.render', { component: 'ToolUse' }, async ($, e, next) => {
    const { tool, input, isErrored, isInterrupted, isExpanded } = e.props
    // A call with its output is finished (d.ts: undefined while it runs): any plugin's session.append hook leaves
    // `isRunning` true on a finished call (2.1.353, agent-wiki
    // shared/notes/claude-code/2026-12-20-q419-group-lines-verbose-webfetch-2.1.353.md, #443).
    const stillRunning = e.props.isRunning === true && e.props.output === undefined

    // The full view (ctrl+o) in the fullscreen layout, where each call is a row of its own and its result its own
    // ToolResult (d.ts 2.1.353 ToolGroup, 15518): the rows Claude Code's pictures show, in its words and the palette's
    // colours (`callRow`, #419), for a row a folded group listed (`rowResults`). A row an expanded group listed draws
    // its result inline, and one no group the mod saw listed may: both stay the engine's, as do the main screen's
    // expanded rows, NO_COLOR's and the tasks'.
    if (e.surface === 'terminal' && isExpanded === true && e.viewport?.isFullscreen === true && rowResults.get(e.props.tool_use_id) === 'standalone') {
      const { successMark, errorMark } = await inkOf($, colouring)
      const row =
        successMark === undefined || errorMark === undefined
          ? undefined
          : callRow($.ui.resolve(e), tool, input, { isRunning: stillRunning, isErrored, isInterrupted }, e.viewport.columns, { success: successMark, error: errorMark })

      return row ?? next(e)
    }

    if (e.surface !== 'terminal' || isExpanded === true || tool === 'Task') {
      return next(e)
    }

    const { Box, Text } = $.ui.resolve(e)
    const ink = await inkOf($, colouring)
    const none = await drawnGlyphs($, glyphs, waiting)

    // Every row the mod draws here puts its icon and verb in the permission colour, an Agent row's too. Reads, searches
    // and (in fullscreen) shell commands fold into the engine's ToolGroup count line, which the ToolGroup hook below
    // redraws in Claude Code's words or leaves to the engine.
    if (tool === 'Agent') {
      const columns = e.viewport?.columns ?? 120
      const record = agents.get(e.props.tool_use_id)

      // Only a running row reads the tick, so a finished one is not drawn again each second. A finished row with a
      // record reads agentChange: its end, and any change after it (a SendMessage resume), draw it again.
      // A finished row the mod never saw spawn reads agentChange too: its type's colour, looked up after its draw.
      if (record === undefined ? stillRunning : runs(record)) {
        await read($, agentTick)
      } else {
        await read($, agentChange)
      }

      // A spawn the mod never saw: the call's description and nothing else, the name in its definition's colour.
      if (record === undefined) {
        const type = asString(field(input, 'subagent_type')) || 'general-purpose'
        const verb = agentVerb(stillRunning)
        const colour = await drawnColour($, defs, waiting, type)
        const full = `${icon(none, '\u{F0C0}')}${verb}${agentName(ink, colour, type).map(run => run.text).join('')}`
        const room = columns - full.length - ACTION_GAP
        // With no cell left for the description, it drops whole with its gap, then the name shortens (#408, Q30), as on
        // a seen agent's row.
        const name = agentName(ink, colour, type, Math.max(0, full.length - columns))

        return (
          <Box flexDirection="row">
            {!none && <Text color={ink.permissionMark}>{'\u{F0C0} '}</Text>}
            <Text color={ink.permission} bold>
              {verb}
            </Text>
            {name.map(run => <Text color={run.color} backgroundColor={run.backgroundColor}>{run.text}</Text>)}
            {room >= 1 && <Text color={ink.text}>{`${' '.repeat(ACTION_GAP)}${cut(asString(field(input, 'description')), room)}`}</Text>}
          </Box>
        )
      }

      const now = await $.clock.now()
      // Last resort: a foreground call whose row stopped running without the Agent
      // call's result reaching the mod is over all the same, and the time is kept.
      // A background call's row stops running at launch; its turn.complete ends it.
      if (!stillRunning && !record.background && record.finishedAt === undefined) {
        record.finishedAt = now
      }

      const row = agentRow(record, now)
      // The agent's name on a chip of the colour its definition sets (#331, #348), else in the text colour.
      // A background agent's row never stops running by interruption: its stop is the record's (#424).
      const mark = isInterrupted || record.stopped === true ? ' (stopped)' : isErrored ? ' ✗' : ''
      // Laid out to the row's columns, so it stays one line (`fitAgentRow`: the engine wraps a row wider than its
      // columns, and puts nothing before a ToolUse tree, 2.1.353).
      const fit = await fitAgentRow({
        columns,
        fixed: icon(none, '\u{F0C0}').length + mark.length,
        head: await drawnHead($, ink, defs, waiting, row, none, 'transcript'),
        cutHead: nameCut => drawnHead($, ink, defs, waiting, row, none, 'transcript', nameCut),
        type: row.type,
        activity: row.action,
        time: row.elapsed,
        tokens: row.tokens,
        toEdge: false,
      })

      return (
        <Box flexDirection="row">
          {!none && <Text color={ink.permissionMark}>{'\u{F0C0} '}</Text>}
          {fit.head.map(run => <Text color={run.color} backgroundColor={run.backgroundColor} bold={run.bold}>{run.text}</Text>)}
          {fit.activity !== '' && <Text color={ink.text}>{fit.activity}</Text>}
          {mark === ' ✗' && <Text color={ink.errorMark}>{mark}</Text>}
          {mark === ' (stopped)' && <Text color={ink.text}>{mark}</Text>}
          <Text color={ink.text}>{`${' '.repeat(fit.gap)}${fit.figures}`}</Text>
        </Box>
      )
    }

    const d = describeTool(tool, input, await $.session.cwd())
    const state: RowState = isInterrupted ? 'stopped' : isErrored ? 'failed' : stillRunning ? 'running' : 'done'
    const verb = state === 'running' ? d.verb[0] : d.verb[1]
    const mark = MARK[state]
    const room = (e.viewport?.columns ?? 120) - `${icon(none, d.icon)}${verb} `.length - mark.length

    // The icon and the verb in the permission colour (lavender on the dark reference), the detail in text.
    return (
      <Box flexDirection="row">
        {!none && <Text color={ink.permissionMark}>{`${d.icon} `}</Text>}
        <Text color={ink.permission} bold>
          {verb}
        </Text>
        <Text color={ink.text}>{` ${cut(d.detail, room)}`}</Text>
        {state === 'failed' && <Text color={ink.errorMark}>{mark}</Text>}
        {state === 'stopped' && <Text color={ink.text}>{mark}</Text>}
      </Box>
    )
  })

  // A tool's result block under its row (d.ts 2.1.353 ToolResult, 15468), drawn by the mod in its own colours under any
  // theme: an Edit or Write diff (#416, `diffTree`), and (#419, hooks/results.tsx) a shell's, a whole file's read's and a
  // search's block in the full view and a fetch's line in the folded view. Every other result, and one whose shape the
  // mod does not know, stays the engine's, as do an error's text (the d.ts: an errored result "draws the error text and
  // not `output`", a text no prop holds), the other surfaces and NO_COLOR, under which a diff's fills are its reading.
  on('ui.render', { component: 'ToolResult' }, async ($, e, next) => {
    const { tool, output, isErrored, isExpanded } = e.props
    // The palette's dim grey, which NO_COLOR leaves undefined, as it does every colour.
    const { dim } = e.surface === 'terminal' && !isErrored ? await inkOf($, colouring) : NO_INK

    if (dim === undefined) {
      return next(e)
    }

    const columns = e.viewport?.columns ?? 120
    const hunks = patchOf(tool, output)

    if (hunks !== undefined) {
      const diff = diffInk(await read($, backgroundAtom))

      return diffTree($.ui.resolve(e), hunks, { ...diff, gutter: dim, connector: dim }, columns)
    }

    // Every picture of Claude Code's blocks was taken in the fullscreen layout, where its full view (ctrl+o) draws each
    // call's row and result block apart (d.ts 2.1.353 ToolGroup, 15518) and its folded view folds a shell call, a read
    // or a search into the count line (ToolGroup); the main screen's views, no picture shows.
    if (e.viewport?.isFullscreen !== true) {
      return next(e)
    }

    const el = $.ui.resolve(e)
    const shell = SHELL_TOOLS.has(tool)
    // The folded view's: a fetch's line. The full view's: a shell's, a read's and a search's blocks (a fetch's draws the
    // reply under it, unindented, and no prop says which component draws that).
    const block =
      isExpanded !== true
        ? tool === 'WebFetch'
          ? fetchTree(el, output, { dim })
          : undefined
        : shell
          ? shellTree(el, output, columns, { dim })
          : tool === 'Read'
            ? readTree(el, output, { dim })
            : searchTree(el, tool, output, columns, { dim })

    return block ?? next(e)
  })

  // The folded line of a run of calls (d.ts 2.1.353 ToolGroup, 15523), drawn in the palette's dim grey where its calls
  // are all reads, all shell commands, one search, or one search then one read (`groupTree`): only a finished group of
  // calls alone, folded, takes a tree of the mod's (its `isCallsOnly`, which the d.ts asks of a hook that draws a group
  // its own way, and which a failed call makes false: so ` · 1 failed` and a refused call's `Did not run` stay the
  // engine's); a live group, which can show the current task's summary, an unfolded one, the other surfaces and NO_COLOR
  // are the engine's, as is every other group.
  on('ui.render', { component: 'ToolGroup' }, async ($, e, next) => {
    const { calls, isActive, isExpanded, isCallsOnly } = e.props

    // An expanded group's rows draw their results inline, with no ToolResult (d.ts 2.1.353 ToolUse `output`), a folded
    // group's in the full view their own: each call's kind is kept, the latest draw's, for the ToolUse hook
    // (`rowResults`).
    if (e.surface === 'terminal') {
      for (const call of calls) {
        if (call.tool_use_id !== undefined) {
          rowResults.delete(call.tool_use_id)
          rowResults.set(call.tool_use_id, isExpanded ? 'inline' : 'standalone')
        }
      }

      capMap(rowResults, ROW_RESULTS_KEPT)
    }

    if (e.surface !== 'terminal' || isActive || isExpanded || isCallsOnly !== true) {
      return next(e)
    }

    const { dim } = await inkOf($, colouring)
    const tree = dim === undefined ? undefined : groupTree($.ui.resolve(e), calls, { dim })

    return tree ?? next(e)
  })

  // A notice under the logo (d.ts 2.1.352 InfoNotice, 15665), its text and command in the palette's dim grey
  // (`noticeTree`), where Claude Code draws it in the theme's; NO_COLOR leaves it the engine's.
  on('ui.render', { component: 'InfoNotice' }, async ($, e, next) => {
    const { dim } = e.surface === 'terminal' ? await inkOf($, colouring) : NO_INK

    if (dim === undefined) {
      return next(e)
    }

    return noticeTree($.ui.resolve(e), e.props.text, e.props.command, { dim })
  })

  /** The cells a nested task-list row's connector takes for each level it is nested (d.ts 2.1.348, AgentRow `columns`). */
  const NEST_CELLS = 2
  /** The most levels of nesting a task-list row counts: a bound on the walk up its parents, should their ids loop. */
  const MAX_DEPTH = 16

  // A subagent's row in the task list under the hint line (#356): its agent row, as the transcript draws it but headed
  // `Subagent →` in the text colour, running or finished (#369, #408), after the engine's pointer, connector and bullet, which stay the engine's as the `● main` row does (d.ts 2.1.348 AgentRow: a
  // tree "stands for everything after the row's pointer, connector and bullet"; not raised for `main`). A tree loses the
  // engine's right column (observed, agent-wiki shared/notes/claude-code/2026-12-16-light-bg-grey-text-2.1.348.md,
  // section 3), so the mod draws the time and tokens there itself, at the body's right edge. The draw reads only what
  // the mod holds: the agent's record, the props, the colour its type's lookup kept (`drawnColour`), the palette; no file.
  on('ui.render', { component: 'AgentRow' }, async ($, e, next) => {
    const props = e.props

    // The engine's: a hidden row, one whose `body` the person's settings draw, a teammate's (running between its turns,
    // which no agent row says), and the other surfaces' rows.
    if (e.surface !== 'terminal' || props.isHidden || props.body !== undefined || props.kind !== 'local_agent') {
      return next(e)
    }

    const { Box, Text } = $.ui.resolve(e)
    const ink = await inkOf($, colouring)
    // Whether the font has the icons, as the session's start found it; a draw reads no font setting, so before that
    // (after a hot reload) words, until the font is found after the draw.
    const none = await drawnGlyphs($, glyphs, waiting)
    const now = await $.clock.now()
    // The agent's record; for one the mod never saw spawn (after a hot reload), the same words from its props, whose
    // finished agent's end is not among them.
    const record = known(props.id)

    // A task the engine holds as killed is over, though no word of its stop reached the mod yet (no TaskStop result,
    // its aborted run's end still to come): its record ends here, as stopped, its time fixed now (#424). A draw may
    // write the module, not $.state: its transcript row, running, redraws on the next tick.
    if (record !== undefined && runs(record) && props.taskStatus === KILLED) {
      record.finishedAt = now
      record.stopped = true
    }

    const running = record === undefined ? LIVE.has(props.taskStatus) : runs(record)
    const effort = props.effort ?? props.lastRequest?.effort
    const seen: AgentRecord = record ?? {
      type: props.type,
      description: firstLine(props.label) || props.description,
      ...(props.model === undefined ? {} : { model: props.model }),
      ...(effort === undefined ? {} : { effort: String(effort) }),
      background: true,
      startedAt: props.startTime,
      ...(running ? {} : { finishedAt: now }),
      tokens: props.tokenCount,
    }

    // A running row redraws each second, a finished one only when its record changes (as the transcript's).
    if (running) {
      await read($, agentTick)
    } else {
      await read($, agentChange)
    }

    const row = agentRow(seen, now)
    // `columns` is a top-level row's body; a nested row's connector takes NEST_CELLS of them a level (d.ts 2.1.348,
    // AgentRow). The levels: its parent, then each parent's own as the mod saw it spawn (a parent it never saw ends the
    // count).
    let depth = 0

    for (let parent = props.parentId; parent !== undefined && depth < MAX_DEPTH; parent = known(parent)?.parent) {
      depth++
    }

    // A stopped agent reads `(stopped)` after its activity, as on its transcript row (#424): its record's stop, or the
    // task's own status, `killed` (d.ts 2.1.352, AgentInfo.taskStatus), for one the mod never saw or whose stop it missed.
    const mark = record?.stopped === true || props.taskStatus === KILLED ? ' (stopped)' : ''
    // Laid out as the transcript's row (`fitAgentRow`), but that the gap before the time and tokens reaches the body's
    // right edge. A finished agent the mod never saw has no time to keep: its tokens alone, which then never drop.
    const fit = await fitAgentRow({
      columns: props.columns === undefined ? Number.POSITIVE_INFINITY : props.columns - NEST_CELLS * depth,
      fixed: mark.length,
      head: await drawnHead($, ink, defs, waiting, row, none, 'taskList'),
      cutHead: nameCut => drawnHead($, ink, defs, waiting, row, none, 'taskList', nameCut),
      type: row.type,
      activity: row.action,
      time: record === undefined && !running ? undefined : row.elapsed,
      tokens: row.tokens,
      toEdge: true,
    })

    return (
      <Box flexDirection="row">
        {fit.head.map(run => <Text color={run.color} backgroundColor={run.backgroundColor} bold={run.bold}>{run.text}</Text>)}
        {fit.activity !== '' && <Text color={ink.text}>{fit.activity}</Text>}
        {mark !== '' && <Text color={ink.text}>{mark}</Text>}
        <Text color={ink.text}>{`${' '.repeat(fit.gap)}${fit.figures}`}</Text>
      </Box>
    )
  })

  // The status bar: the bar's figures laid out at the footer's width, or, where the person's status line command
  // printed something (`text` non-null; null with no command, an empty or failing one, and before its first output,
  // 2.1.346 observed), that output untouched, and none of the bar's pieces on the hint line.
  on('ui.render', { component: 'StatusLine' }, async ($, e, next) => {
    if (e.surface !== 'terminal') {
      return next(e)
    }

    // What this draw sees goes to the hint line through `footerAtom`, written by a timer once the draw has ended.
    const seen = { columns: e.props.columns, aside: e.props.text !== null }
    const told = await read($, footerAtom)

    if (told?.columns !== seen.columns || told.aside !== seen.aside) {
      $.clock.after(0, () => void tell($, seen))
    }

    const at = await read($, barLayout)

    if (seen.aside || at === null) {
      return next(e)
    }

    colouring.none ??= await noColourIn($)
    const { line } = at(e.props.columns, colouring.none, !(await drawnGlyphs($, glyphs, waiting)), await drawnRepoSymbol($, glyphs, waiting))
    const { Box, Text } = $.ui.resolve(e)

    // One Text, so a row narrower than the layout cuts its end instead of wrapping onto a second line.
    const row = (
      <Text wrap="truncate-end">
        {line.map(span => (
          <Text color={span.colour ?? undefined} bold={span.bold}>
            {span.text}
          </Text>
        ))}
      </Text>
    )
    // The theme mismatch hint, a row above the bar, so the bar stays next to the hint line its pieces line up on;
    // only where a second row is to spare (`maxRows`, d.ts 2.1.352 StatusLine: fewer where more would push the hint
    // line off the screen). Its time is also held against the bar's last gather, so a hot reload, which drops the
    // timer that ends it, ends it by the next minute's.
    const hint = await read($, themeHintAtom)
    const gathered = (await read($, barAtom))?.now ?? 0

    if (hint === null || gathered >= hint.until || e.props.maxRows < 2) {
      return row
    }

    return (
      <Box flexDirection="column">
        <Text wrap="truncate-end" color={(await inkOf($, colouring)).text}>
          {hint.text}
        </Text>
        {row}
      </Box>
    )
  })

  on('ui.render', { component: 'PromptHint' }, async ($, e, next) => {
    if (e.surface !== 'terminal') {
      return next(e)
    }

    const laidAt = await read($, barLayout)
    const footer = await read($, footerAtom)
    // The live permission mode: a get while drawing redraws the line on Shift+Tab (2.1.346, observed within 4 ms).
    const { value: mode } = await $.state.get({ plugin: 'engine', key: 'mode' })
    const none = await drawnGlyphs($, glyphs, waiting)

    const { hint } = e.props
    const defaultHint = hint.startsWith('? for shortcuts')
    const plain = isPlainHint(hint)
    const withShield = (label: number) => (label === 0 || !plain || none ? hint : `${SHIELD} ${hint}`)
    const pass = (shown: string) => next(shown === hint ? e : { ...e, props: { ...e.props, hint: shown } })
    // The default mode's own hint never has a label in front; where no mode is served, the widest one is reserved.
    const label = defaultHint ? 0 : typeof mode === 'string' ? (LABEL_CELLS[mode] ?? MODE_LABEL) : MODE_LABEL
    const shown = withShield(label)

    if (laidAt === null || footer?.aside === true) {
      return pass(shown)
    }

    const columns = e.viewport?.columns ?? 80
    colouring.none ??= await noColourIn($)
    // The status line's own width, as its last draw found it; before that draw, the footer's as the engine keeps it.
    const repoSymbol = await drawnRepoSymbol($, glyphs, waiting)
    const record: Overflow = { ...laidAt(footer?.columns ?? columns - MARGIN, colouring.none, !none, repoSymbol).overflow, label }
    const cells = [...shown].length

    const overflow: Overflow = record // for the closures below
    const withTail = () => {
      // The engine draws its own ` · ` before the tail and squeezes its spaces, so the pieces cannot line up under
      // their bars: the flat list packs left, the ` · ` counted as the hint's two spaces and one more cell. The tail is
      // one dim grey, so a meter's full and empty blocks look alike: they are left out and its percentage stays.
      const pieces = overflow.pieces.map(piece => piece.map(span => ({ ...span, text: span.text.replace(/█+/g, '') })))
      const fits = fitPieces(pieces, label + cells + 1, columns - 4)
      const tail = joined(fits)
        .map(span => span.text)
        .join('')
        .replace(/ {2,}/g, ' ')
      return fits.length === 0 ? next(e) : next({ ...e, props: { ...e.props, tail } })
    }

    // Idle, a hint of the pill and the PR badge alone is drawn here like a plain one, the pill as the hook's own
    // Button. While a turn runs the engine's pill stays: a plugin's /tasks waits for the turn's end, the engine's opens
    // at once. Any other part may be live too (a cloud session, the bridge), so such a hint keeps the engine's line.
    const parts = hintPieces(shown)
    const hasPill = parts.some(part => part.kind === 'pill')
    const ownPill =
      !e.props.isWorking && hasPill && parts.every(part => part.kind !== 'text' || /^(?: · )+$/.test(part.text))

    if (!plain && !ownPill) {
      return withTail()
    }

    const placed = placeRow(record, cells, columns)

    if (placed === null) {
      return plain ? pass(shown) : withTail()
    }

    const { Box, Text, Link, Button } = $.ui.resolve(e)
    const ink = await inkOf($, colouring)
    const colourless = ink === NO_INK
    let at = cells

    // The pieces keep the bar's own colours, the palette's; under NO_COLOR they have none.
    const rest = placed.map(piece => {
      const gap = piece.col - at
      at = piece.col + widthOf(piece.spans)
      return [
        <Text>{' '.repeat(gap)}</Text>,
        ...piece.spans.map(span => (
          <Text
            color={colourless ? undefined : (span.colour ?? (span === separatorSpan ? ink.text : undefined))}
            bold={span.bold === true}
            underline={span.underline === true}
          >
            {span.text}
          </Text>
        )),
      ]
    })

    // The hint dim, but the PR badge: its mark in the palette's yellow and its number in its text colour, underlined, a
    // link to the PR when the status bar knows the repo (the engine's badge is one, and a rewritten line would lose it).
    const run = (part: Exclude<HintPiece, { kind: 'pill' }>) => {
      if (part.kind === 'text') {
        return <Text color={ink.dim}>{part.text}</Text>
      }

      const number = [
        <Text color={ink[markOf(BADGE_MARK)]}>{part.mark}</Text>,
        <Text color={ink[BADGE_NUMBER]} underline>
          {part.number}
        </Text>,
      ]
      return [
        <Text color={ink.dim}>{`${part.word} `}</Text>,
        overflow.pull !== undefined && part.mark === '#' ? <Link href={`${overflow.pull}${part.number}`}>{number}</Link> : number,
      ]
    }

    if (!hasPill) {
      // One Text, so a row narrower than the estimate cuts its end instead of wrapping onto a second line.
      return (
        <Text wrap="truncate-end">
          {parts.map(part => (part.kind === 'pill' ? null : run(part)))}
          {rest}
        </Text>
      )
    }

    // The pill as the engine draws it at rest (#420): its words in the palette's pill, the engine's cyan (PILL_COLOUR)
    // corrected to the background, with no inverse and no fill; a press opens the background tasks list.
    return (
      <Box flexDirection="row">
        {parts.map(part =>
          part.kind === 'pill' ? (
            <Button key="tasks" plain onPress={() => void $.command.run({ command: 'tasks' })}>
              <Text color={ink.pill}>{part.text}</Text>
            </Button>
          ) : (
            <Text>{run(part)}</Text>
          ),
        )}
        <Text wrap="truncate-end">{rest}</Text>
      </Box>
    )
  })
}
