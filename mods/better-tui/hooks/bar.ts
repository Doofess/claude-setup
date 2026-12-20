/**
 * The status bar (#322): its pieces, their drop order, the meters and the auto-compact window, and where the pieces
 * a narrow window drops go on the hint line. Pure: the hooks module gathers the figures (BarData) on events and a
 * minute timer, and lays them out here once per footer width, the one layout the StatusLine and PromptHint draws
 * share. A layout converts no colour: the colours come in as a built palette.
 *
 * The line reads left to right: repo (owner/name), git branch │ model, a bolt, effort │ a context meter with tokens
 * used out of the auto-compact point │ the 5-hour and 7-day plan meters with the time until each resets │ cost │
 * how long the session has run. Each piece has a Nerd Font icon in front, or where the mod recognises no Nerd Font
 * (font.ts) a Symbol icon (#414); the branch, with any font, the word label `Branch →`, but where no icon at all is
 * drawn (no Nerd Font and no ⚷), one arrow after the repo: `Repo → owner/name → main` (#437).
 */

import type { BarData } from '../types'
import type { Level, Palette, Role, Tracks } from './colour'

export type { BarData }

/** One run of one style: `colour` a `#rrggbb` from the palette, or null for none (NO_COLOR). */
export type Span = { text: string; colour: string | null; bold: boolean; underline?: boolean }

/** The colours a layout draws in: the palette and the meter tracks, or none of either under NO_COLOR. */
export type BarInk = { [R in keyof Palette]: string | undefined } & { tracks: { [L in Level]: string | undefined } }

export const barInk = (palette: Palette, levels: Tracks): BarInk => ({ ...palette, tracks: { ...levels } })

/**
 * One piece of the line: priority 0 never drops for room (though `layout` takes some of those off the bar where they
 * cannot fit), a higher number drops sooner; a group's pieces sit together. A `glued` piece follows the one before it
 * with no gap (the branch's arrow after the repo, #437).
 */
type Segment = { spans: Span[]; priority: number; group: number; role: string; glued?: boolean }

// Drop order, least important first (the owner's call: session time, cost, then reset times, then the meters). The
// repo, the branch, the model with its effort and the context meter drop for no priority (0); where they cannot fit even
// so, the repo goes, then the effort, the model and the branch move to the hint line (`layout`), and only the context
// meter always stays.
const P_TIME = 6
const P_COST = 5
const P_7D_RESET = 4
const P_5H_RESET = 3
const P_7D = 2
const P_5H = 1
const [G_PLACE, G_MODEL, G_CONTEXT, G_5H, G_7D, G_COST, G_TIME] = [0, 1, 2, 3, 4, 5, 6]

/** Cells the engine keeps for itself around the status line: the hint line's room is the window less these. */
export const MARGIN = 4
/** Screen column of the status line's first cell, and of the hint line's (measured on 2.1.310). */
const STATUS_X = 2

const SEPARATOR = ' │ '
const BLOCK = '█'

// Every glyph is followed by a space: the non-Mono Nerd Font variants draw it wider than one cell.
const ICONS = {
  github: '\u{F09B}',
  gitlab: '\u{F296}',
  git: '\u{F1D3}',
  model: '\u{F06A9}', // md-robot
  effort: '\u{F0E7}', // fa-flash, not U+26A1, which draws as a colour emoji
  ctx: '\u{F1C0}',
  '5h': '\u{F017}',
  '7d': '\u{F073}',
  time: '\u{F0150}', // md-clock-outline, since fa-clock-o is the 5-hour window's
} as const

/**
 * The Symbol icons (#414, spec #409), where no Nerd Font is recognised: plain Unicode any font shows, one cell each in
 * Claude Code's width count, none with the Emoji property (the scout's notes of 2026-12-19, icons-without-nerd-font).
 * The repo's ⚷ (CHIRON) is in the text colour; the rest take their Nerd Font icons' colours.
 */
const SYMBOLS = {
  repo: '\u26B7', // ⚷
  model: '\u273B', // ✻
  effort: '\u21AF', // ↯
  ctx: '\u2261', // ≡
  '5h': '\u25F7', // ◷
  '7d': '\u25A6', // ▦
  time: '\u25F4', // ◴, not the 5-hour window's ◷
} as const

/** The plan meters' names, after their icons. */
const WINDOWS = { '5h': '5H', '7d': '7D' } as const

/**
 * A word label's arrow (the owner's Q11 and Q17): `Branch → main`, `Repo → owner/name`; alone, the one joining the
 * repo and the branch where no icon is drawn (#437).
 */
const ARROW = ' → '

/** The status bar's model icon (md-robot): the agent rows draw it before an agent's model too. */
export const ROBOT = ICONS.model

/**
 * Each model family's colour, the one map the status bar and the agent rows both draw a model in: every colour is a
 * role of the colour module's palette, worked out from the terminal background. Fable's is its own, apart from the
 * verb's `permission` and from every effort level's (#235, item 2).
 */
const FAMILIES = { opus: 'claude', sonnet: 'ide', haiku: 'planMode', fable: 'fable', mythos: 'text' } as const satisfies Record<string, Role>

/**
 * Each effort level's colour, the one map the status bar and the agent rows both draw a level and its bolt in: high
 * is the red of `bypass permissions on`. xhigh and max are drawn as still frames of the /effort picker's animations,
 * each line its own (the bar's in `segments`, the rows' in register.tsx's `effortLetters`); max's colour here is the
 * rows' bolt and the red its rainbow starts from.
 */
const EFFORTS: Record<string, Role> = { low: 'success', medium: 'warning', high: 'error', xhigh: 'autoAccept', max: 'error' }

/** A model family named in a model name or id (`claude-fable-5-1`, `Sonnet 5`), undefined when none is. */
export const familyOf = (name: string) => (Object.keys(FAMILIES) as (keyof typeof FAMILIES)[]).find(family => name.toLowerCase().includes(family))

/** The palette role of a model name or id, undefined when its family is unknown. */
export const modelRole = (name: string): Role | undefined => {
  const family = familyOf(name)
  return family === undefined ? undefined : FAMILIES[family]
}

/** The palette role of an effort level, undefined when the level is unknown. */
export const effortRole = (level: string): Role | undefined => EFFORTS[level]

// The bar's three effects, still frames of the /effort picker's animations (the owner's Q83, #322): xhigh's shimmer
// light on its middle letter, max's rainbow from the bolt's red on through the word, and Fable's gold gradient in five
// stops.
const RAINBOW: Role[] = ['rainbowRed', 'rainbowOrange', 'rainbowYellow', 'rainbowGreen']
const GOLD: Role[] = ['fableGold1', 'fableGold2', 'fableGold3', 'fableGold4', 'fableGold5']

/** The gold stop (0 to 4) of each of `letters` letters: gold to amber, first letter to last, linear. */
const goldStops = (letters: number): number[] =>
  Array.from({ length: letters }, (_, i) => Math.round((i / Math.max(letters - 1, 1)) * (GOLD.length - 1)))

/** Cells a text takes: one a code point, as a Nerd Font icon past U+FFFF is two UTF-16 units but one cell. */
export const cellsOf = (text: string): number => [...text].length

const width = (spans: Span[]) => spans.reduce((sum, span) => sum + cellsOf(span.text), 0)

const halfUp = (x: number) => Math.floor(x + 0.5)

/** 950, 12k, 1.2M. */
export function fmtTokens(n: number): string {
  if (n < 1000) {
    return String(n)
  }

  if (halfUp(n / 1000) < 1000) {
    return `${halfUp(n / 1000)}k`
  }

  return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, '')}M`
}

/** Time until a window resets, from ms: → 45m, → 2h10m, → 3d4h, → 5d; under a minute or past, →now. */
export function fmtReset(resetsAt: number, now: number): string {
  const minutes = Math.floor(Math.trunc((resetsAt - now) / 1000) / 60)

  if (minutes < 1) {
    return '→now'
  }

  if (minutes < 60) {
    return `→ ${minutes}m`
  }

  const hours = Math.floor(minutes / 60)

  if (hours < 24) {
    return `→ ${hours}h${minutes % 60}m`
  }

  const days = Math.floor(hours / 24)

  return `→ ${days}d${hours % 24 ? `${hours % 24}h` : ''}`
}

/** How long the session has run: 0m, 12m, 1h33m, 1d2h, 1d. */
export function fmtSession(ms: number): string {
  const minutes = Math.floor(Math.floor(ms) / 60_000)

  if (minutes < 60) {
    return `${minutes}m`
  }

  const hours = Math.floor(minutes / 60)

  if (hours < 24) {
    return `${hours}h${minutes % 60}m`
  }

  const days = Math.floor(hours / 24)

  return hours % 24 ? `${days}d${hours % 24}h` : `${days}d`
}

/** The meter level at pct: green below 50, yellow from 50, orange from 70, red from 90. */
const levelOf = (pct: number): Level => (pct >= 90 ? 'max' : pct >= 70 ? 'high' : pct >= 50 ? 'mid' : 'low')
const FILLS: Record<Level, Role> = { low: 'meterLow', mid: 'meterMid', high: 'claude', max: 'error' }

/** The repo in at most `room` cells: whole, then without its owner, then cut with an ellipsis (one letter at least). */
export function shortRepo(repo: string, room: number): string {
  if (cellsOf(repo) <= room) {
    return repo
  }

  const name = repo.split('/').at(-1) ?? repo

  if (cellsOf(name) <= room) {
    return name
  }

  return `${[...name].slice(0, Math.max(room - 1, 1)).join('')}…`
}

/** `text` in at most `room` cells, cut with an ellipsis (one letter at least). */
const cutEnd = (text: string, room: number) => (cellsOf(text) <= room ? text : `${[...text].slice(0, Math.max(room - 1, 1)).join('')}…`)

function segments(data: BarData, ink: BarInk, icons: boolean, shrink: number, repoSymbol: boolean): Segment[] {
  const out: Segment[] = []
  const span = (text: string, colour: string | undefined, bold = false): Span => ({ text, colour: colour ?? null, bold })
  // An icon in front of a piece, and the space after it, in `colour`, the text colour by default.
  const mark = (icon: string, colour?: string): Span[] => [span(`${icon} `, colour ?? ink.text)]
  // A word label in front of a piece: the word in `colour`, the arrow (and the piece) in the text colour.
  const label = (word: string, colour: string | undefined): Span[] => [span(word, colour), span(ARROW, ink.text)]
  let left = shrink

  if (data.repo !== undefined) {
    const colour = data.repo.kind === 'gitlab' ? ink.gitlab : ink.permission
    const icon = data.repo.kind === 'github' ? ICONS.github : data.repo.kind === 'gitlab' ? ICONS.gitlab : ICONS.git
    const repo = left > 0 ? shortRepo(data.repo.path, cellsOf(data.repo.path) - left) : data.repo.path
    left -= cellsOf(data.repo.path) - cellsOf(repo)
    // The Nerd Font icon in the repo's colour; else ⚷ in the text colour, or `Repo →` where ⚷ cannot be drawn.
    const marker = icons ? mark(icon, colour) : repoSymbol ? mark(SYMBOLS.repo) : label('Repo', ink.text)
    out.push({ spans: [...marker, span(repo, colour)], priority: 0, group: G_PLACE, role: '' })
  }

  if (data.branch !== undefined) {
    // What the repo at its shortest cannot give up comes off the branch's end, so the line fits its row: one too wide
    // would be cut by the engine at the row's edge, through the context meter (live check of #322 at 80 columns).
    const branch = left > 0 ? cutEnd(data.branch, cellsOf(data.branch) - left) : data.branch
    // With no icons at all, after the repo, one arrow joins them (#437): `Repo → owner/name → main`, a detached commit
    // aside. Else a word label with any font (#414): `Branch` in the meters' yellow; the arrow and the name in the text
    // colour either way.
    const joined = !icons && !repoSymbol && data.repo !== undefined && data.detached !== true
    const marker = joined ? [span(ARROW, ink.text)] : label('Branch', ink.meterMid)
    out.push({ spans: [...marker, span(branch, ink.text)], priority: 0, group: G_PLACE, role: 'branch', glued: joined })
  }

  if (data.model !== undefined) {
    const role = modelRole(data.model.id) ?? modelRole(data.model.label)
    const icon = icons ? ICONS.model : SYMBOLS.model

    if (role === 'fable') {
      // Fable's name in a gold gradient, gold to amber, bold (goldStops); the robot takes the first letter's colour.
      const stops = goldStops(cellsOf(data.model.label))
      const letters = [...data.model.label].map((c, i) => span(c, ink[GOLD[stops[i] as number] as Role], true))
      out.push({ spans: [...mark(icon, letters[0]?.colour ?? undefined), ...letters], priority: 0, group: G_MODEL, role: 'model' })
    } else {
      const colour = role === undefined ? ink.text : ink[role]
      out.push({ spans: [...mark(icon, colour), span(data.model.label, colour, true)], priority: 0, group: G_MODEL, role: 'model' })
    }

    if (data.effort !== undefined) {
      const level = data.effort.toLowerCase()
      const letters = [...data.effort]
      const role = effortRole(level)
      // xhigh and max held still: xhigh's shimmer light on its middle letter, max's rainbow going on from the bolt's red
      // (orange, yellow, green, and round again past three letters).
      const word =
        level === 'xhigh'
          ? letters.map((c, i) => span(c, i === Math.floor(letters.length / 2) ? ink.autoAcceptShimmer : ink.autoAccept))
          : level === 'max'
            ? letters.map((c, i) => span(c, ink[RAINBOW[1 + (i % 3)] as Role]))
            : [span(data.effort, role === undefined ? ink.text : ink[role])]
      // The bolt takes the level's colour (max's: the rainbow's red).
      const bolt = level === 'max' ? ink.rainbowRed : role === undefined ? ink.text : ink[role]
      out.push({ spans: [...mark(icons ? ICONS.effort : SYMBOLS.effort, bolt), ...word], priority: 0, group: G_MODEL, role: 'effort' })
    }
  }

  const meter = (key: 'ctx' | '5h' | '7d', pct: number, detail: string, name: string) => {
    const level = levelOf(pct)
    const fill = ink[FILLS[level]]
    const filled = Math.max(0, Math.min(8, halfUp((pct / 100) * 8)))

    return [
      ...mark(icons ? ICONS[key] : SYMBOLS[key], fill),
      ...(name !== '' ? [span(name, fill), span(' ', undefined)] : []),
      ...(filled > 0 ? [span(BLOCK.repeat(filled), fill)] : []),
      ...(filled < 8 ? [span(BLOCK.repeat(8 - filled), ink.tracks[level])] : []),
      span(` ${halfUp(pct)}%${detail === '' ? '' : `  ${detail}`}`, fill),
    ]
  }

  // The context meter runs to the point where Claude Code auto-compacts: the window less 33,000 tokens.
  const used = Math.max(0, Math.trunc(data.tokens))
  const limit = data.compact - HEADROOM
  const pct = used > 0 && limit > 0 ? (used / limit) * 100 : 0
  out.push({ spans: meter('ctx', pct, `${fmtTokens(used)}/${fmtTokens(Math.max(limit, 0))}`, ''), priority: 0, group: G_CONTEXT, role: 'meter:ctx' })

  for (const [key, mark5, group, meterPriority, resetPriority] of [
    ['five_hour', '5h', G_5H, P_5H, P_5H_RESET],
    ['seven_day', '7d', G_7D, P_7D, P_7D_RESET],
  ] as const) {
    const plan = data.plans[key]

    if (plan === undefined) {
      continue // no such window reported: the piece is left out
    }

    // Past its reset with no new report, the window is empty again and its reset time unknown.
    const past = plan.resetsAt !== undefined && plan.resetsAt <= data.now
    out.push({ spans: meter(mark5, past ? 0 : plan.percent, '', WINDOWS[mark5]), priority: meterPriority, group, role: `meter:${mark5}` })

    if (plan.resetsAt !== undefined && !past) {
      out.push({ spans: [span(fmtReset(plan.resetsAt, data.now), ink.text)], priority: resetPriority, group, role: `reset:${mark5}` })
    }
  }

  if (data.cost !== undefined) {
    // The dollar sign is the cost's icon: green, with a space after it; the amount is in the text colour.
    out.push({ spans: [span('$ ', ink.success), span(data.cost.toFixed(2), ink.text)], priority: P_COST, group: G_COST, role: '' })
  }

  if (typeof data.startedAt === 'number' && Number.isFinite(data.startedAt) && data.now >= data.startedAt) {
    const time = fmtSession(data.now - data.startedAt)
    // The clock and the time are the repo's violet.
    out.push({ spans: [...mark(icons ? ICONS.time : SYMBOLS.time, ink.permission), span(time, ink.permission)], priority: P_TIME, group: G_TIME, role: '' })
  }

  return out
}

/**
 * The pieces joined: a group's by two spaces (the model and its effort by one, a glued piece by none), groups by the
 * separator.
 */
function join(kept: Segment[], separator: Span): Span[] {
  const groups = new Map<number, Segment[]>()

  for (const s of kept) {
    groups.set(s.group, [...(groups.get(s.group) ?? []), s])
  }

  return [...groups].flatMap(([group, pieces], i) => [
    ...(i === 0 ? [] : [separator]),
    ...pieces.flatMap((s, j) =>
      j === 0 || s.glued === true ? s.spans : [{ text: group === G_MODEL ? ' ' : '  ', colour: null, bold: false }, ...s.spans],
    ),
  ])
}

/**
 * The pieces fitted to `room` cells: drops the highest priority number until the line fits, then puts back, most
 * important first, each dropped piece that still fits (a reset time only beside its meter). Returns what it kept.
 */
function fit(row: Segment[], room: number, separator: Span): Segment[] {
  let kept = [...row]
  const dropped: Segment[] = []

  while (width(join(kept, separator)) > room) {
    const droppable = kept.filter(s => s.priority > 0)

    if (droppable.length === 0) {
      break
    }

    const victim = droppable.reduce((a, b) => (b.priority > a.priority ? b : a))
    kept = kept.filter(s => s !== victim)
    dropped.push(victim)
  }

  for (const candidate of [...dropped].sort((a, b) => a.priority - b.priority)) {
    const [kind, window] = candidate.role.split(':')

    if (kind === 'reset' && !kept.some(s => s.role === `meter:${window}`)) {
      continue
    }

    const trial = row.filter(s => kept.includes(s) || s === candidate)

    if (width(join(trial, separator)) <= room) {
      kept = trial
    }
  }

  return kept
}

/** A moved piece of the bar on the hint line: `col` a screen column, `rank` its drop priority (higher drops first). */
export type Placed = { col: number; spans: Span[] }
export type Ranked = { rank: number; spans: Span[] }

/**
 * The pieces a narrow window dropped, and where the hint line draws each: `under` a kept meter (its reset time without
 * the arrow, at the screen column of the meter's first block), `bars` (a dropped meter with its reset, the first one's
 * first block under the last kept meter's, each next a separator after the one before), `right` (the rest). `pieces`
 * is the flat list, for the engine's dim tail. `pull` is where a pull request's number goes after, in a GitHub repo.
 */
export type Overflow = {
  pieces: Span[][]
  label?: number
  under?: (Placed & Ranked)[]
  bars?: (Placed & Ranked)[]
  right?: Ranked[]
  pull?: string
}

/** The bar laid out at a width: the line it draws, and what the hint line draws of the rest. */
export type Layout = { line: Span[]; overflow: Overflow }

const toBlock = (spans: Span[]) => cellsOf(spans.map(s => s.text).join('').split(BLOCK)[0] ?? '')

function overflowOf(row: Segment[], kept: Segment[], separator: Span, pull: string | undefined): Overflow {
  const dropped = row.filter(s => !kept.includes(s))
  const firstBlock = (meter: Segment) => {
    const upto = kept.slice(0, kept.indexOf(meter) + 1) // a meter is its group's first piece, so this line ends with it
    return STATUS_X + width(join(upto, separator)) - width(meter.spans) + toBlock(meter.spans)
  }
  const meters = new Map(kept.filter(s => s.role.startsWith('meter:')).map(s => [s.role.split(':')[1], s]))
  const last = [...kept].reverse().find(s => s.role.startsWith('meter:'))
  const resets = new Map(dropped.filter(s => s.role.startsWith('reset:')).map(s => [s.role.split(':')[1], s]))
  const under: (Placed & Ranked)[] = []
  const bars: (Placed & Ranked)[] = []
  const right: Ranked[] = []

  for (const s of dropped) {
    const [kind, window = ''] = s.role.split(':')
    const meter = meters.get(window)

    if (kind === 'reset' && meter !== undefined) {
      const spans = s.spans.map(span => ({ ...span, text: span.text.replace(/→ ?/, '') }))
      under.push({ col: firstBlock(meter), rank: s.priority, spans })
    } else if (kind === 'meter' && last !== undefined) {
      const reset = resets.get(window)
      const spans = reset === undefined ? s.spans : [...s.spans, { text: '  ', colour: null, bold: false }, ...reset.spans]
      // The first lines up under the last kept meter, unless that meter's own reset is there: then it starts a
      // separator after the reset times.
      const clear = Math.max(0, ...under.map(u => u.col + width(u.spans) + 3))
      const before = bars.at(-1)
      const col = before !== undefined ? before.col + width(before.spans) + 3 : Math.max(firstBlock(last) - toBlock(s.spans), clear)
      bars.push({ col, rank: s.priority, spans })
    } else if (kind === 'reset' && last !== undefined) {
      // drawn after its meter in bars
    } else {
      right.push({ rank: s.priority, spans: s.spans })
    }
  }

  return { pieces: dropped.map(s => s.spans), under, bars, right, ...(pull === undefined ? {} : { pull }) }
}

/**
 * The bar at `room` cells: the fitted line and the overflow. Where even the pieces that always stay are too wide,
 * the repo gives up the difference: its owner first, then its name is cut with an ellipsis; what is left after that
 * comes off the branch's end. Where the line is too wide even then, the repo goes and the branch takes back what room
 * it leaves (the owner's Q89, #317: the repo does not change in a session, and the branch tells worktrees and pull
 * requests apart), so the model, its effort and the context stay whole where they can. Past that, so the engine never
 * cuts a figure at the row's edge (the owner's Q40), the effort, then the model, then the branch move whole to the hint
 * line, the branch taking back the room each leaves; the context alone stays, cut by the engine only where even it is
 * too wide. `icons`: the Nerd Font icons, else the Symbol icons (#414), with `Repo →` for the repo's ⚷ where
 * `repoSymbol` is false, the font unable to draw it, and then the branch after one arrow, `Repo → owner/name → main` (#437);
 * once the repo has gone, the branch alone reads `Branch → main` again.
 */
export function layout(data: BarData, ink: BarInk, icons: boolean, room: number, repoSymbol = true): Layout {
  const separator: Span = { text: SEPARATOR, colour: ink.text ?? null, bold: false }
  // The pieces of `rowOf`'s row fitted to the room, those whose role `moved` holds left out (to the hint line), and
  // with them every piece that drops sooner, so none comes back to the bar in their room.
  const fitted = (rowOf: (shrink: number) => Segment[], moved: readonly string[] = []) => {
    const fitOf = (row: Segment[]) => fit(row.filter(s => !moved.includes(s.role) && (moved.length === 0 || s.priority === 0)), room, separator)
    let row = rowOf(0)
    let kept = fitOf(row)
    const over = width(join(kept, separator)) - room

    if (over > 0) {
      row = rowOf(over)
      kept = fitOf(row)
    }

    return { row, kept, fits: width(join(kept, separator)) <= room }
  }
  const noRepo = (shrink: number) => segments({ ...data, repo: undefined }, ink, icons, shrink, repoSymbol)
  let laid = fitted(shrink => segments(data, ink, icons, shrink, repoSymbol))

  for (const moved of [[], ['effort'], ['effort', 'model'], ['effort', 'model', 'branch']]) {
    if (laid.fits) {
      break
    }

    laid = fitted(noRepo, moved)
  }

  const { row, kept } = laid

  const pull = data.repo?.kind === 'github' ? `https://github.com/${data.repo.path}/pull/` : undefined

  return { line: join(kept, separator), overflow: overflowOf(row, kept, separator, pull) }
}

// Claude Code compacts at (auto-compact window - 13,000), measured against the context plus the 20,000 tokens it
// keeps for the reply. Counted against the context alone, that is window - 33,000.
export const HEADROOM = 33_000
const MIN_WINDOW = 100_000
const SAFE_INTEGER = Number.MAX_SAFE_INTEGER

/**
 * A model id or modelSettings key as the engine reads it, in its order: lowercase, then a dot right after the major
 * turned into a hyphen (the engine's own rewrite, unanchored, run with any [1m] still in the string), then [1m] and
 * [2m] removed anywhere (agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing-5.md, section 4). A
 * digit is any Unicode decimal digit, as the engine's own `\d` matches (its traces, -5.md section 4).
 */
const canonical = (name: string) => name.toLowerCase().replace(/(claude-(?:[a-z]+-)?\p{Nd}{1,2})\.(?=\p{Nd})/gu, '$1-').replace(/\[[12]m\]/g, '')

const literal = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/**
 * The modelSettings value for the running model, or undefined, by the owner's #168 rule (as engine 2.1.336 matches
 * a key): the canonical key wins; else the first key in file order that contains the
 * canonical id with no digit or version segment right after it. A trailing -YYYYMMDD of the id is dropped first.
 */
export function modelEntry<T>(byModel: ReadonlyMap<string, T>, modelId: string): T | undefined {
  const model = canonical(modelId).replace(/-\p{Nd}{8}$/u, '')

  if (byModel.has(model)) {
    return byModel.get(model)
  }

  const contained = new RegExp(`${literal(model)}(?![0-9]|-[0-9]{1,2}(?![0-9]))`)

  for (const [key, entry] of byModel) {
    const c = canonical(key)

    if (c === model || (model !== '' && contained.test(c))) {
      return entry
    }
  }

  return undefined
}

/** A window from a settings file as Claude Code keeps it: a safe integer of 100,000 or more, or "auto" in an entry. */
function settingWindow(value: unknown, allowAuto = false): number | 'auto' | undefined {
  if (allowAuto && value === 'auto') {
    return 'auto'
  }

  return typeof value === 'number' && Number.isInteger(value) && value >= MIN_WINDOW && value <= SAFE_INTEGER ? value : undefined
}

/** Claude Code's reading of a size without a suffix (engine 2.1.336): an exponent form, digit groups, else the leading integer. */
function envNumber(text: string): number | undefined {
  if (text.length <= 32) {
    if (/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)[eE][+-]?\d+$/.test(text)) {
      const n = Number(text)
      return Number.isInteger(n) ? n : undefined
    }

    if (/^[+-]?\d{1,3}([_,\u00a0\u202f ])\d{3}(?:\1\d{3})*$/.test(text)) {
      return Number(text.replace(/[_,\u00a0\u202f ]/g, ''))
    }
  }

  const lead = /^[ \t\n\r\f\v]*([+-]?\d+)/.exec(text)
  return lead === null ? undefined : Number(lead[1])
}

/**
 * CLAUDE_CODE_AUTO_COMPACT_WINDOW in tokens, as Claude Code reads it: a trailing k or m multiplies the leading number
 * (rounded), a bare number is tokens, the result raised to 100,000; undefined when unusable (abc, 0.5, auto, empty).
 */
function envWindow(value: string | undefined): number | undefined {
  if (value === undefined) {
    return undefined
  }

  const text = value.trim()
  const suffix = text.slice(-1).toLowerCase()
  let number: number | undefined

  if (suffix === 'k' || suffix === 'm') {
    const lead = /^[ \t\n\r\f\v]*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)/.exec(text.slice(0, -1))
    number = lead === null ? undefined : Number(lead[1]) * (suffix === 'k' ? 1_000 : 1_000_000)
  } else {
    number = envNumber(text)
  }

  // "At least 1" is judged before rounding: 0.0007k is 0.7, unusable.
  if (number === undefined || !Number.isFinite(number) || number < 1) {
    return undefined
  }

  const tokens = Math.floor(number + 0.5)
  return tokens > SAFE_INTEGER ? undefined : Math.max(tokens, MIN_WINDOW)
}

const record = (value: unknown): Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : {}

/**
 * The auto-compact window in tokens: the env value, else the settings files' (lowest precedence first; each file picks
 * its own entry for the model, then a later file overrides, and a top-level value discards earlier per-model ones),
 * capped at the model's window; "auto" or nothing is the model's window.
 */
export function compactWindow(modelId: string, windowSize: number, env: string | undefined, files: readonly unknown[]): number {
  let fallback: number | undefined
  let entry: number | 'auto' | undefined

  for (const file of files) {
    const f = record(file)
    const top = settingWindow(f.autoCompactWindow)

    if (top !== undefined) {
      fallback = top as number
      entry = undefined
    }

    const inFile = new Map<string, number | 'auto'>()

    for (const [key, value] of Object.entries(record(f.modelSettings))) {
      const w = settingWindow(record(value).autoCompactWindow, true)

      if (w !== undefined && typeof value === 'object' && value !== null) {
        inFile.set(key, w)
      }
    }

    const found = modelEntry(inFile, modelId)

    if (found !== undefined) {
      entry = found
    }
  }

  const value = envWindow(env) ?? entry ?? fallback
  return value === undefined || value === 'auto' ? windowSize : Math.min(value, windowSize)
}

/**
 * The effort before the first request says it: CLAUDE_CODE_EFFORT_LEVEL, else the settings files' `effortLevel`, a
 * model's own entry over the file's top level, a later file over an earlier one.
 */
export function settingEffort(modelId: string, env: string | undefined, files: readonly unknown[]): string | undefined {
  const levels = ['low', 'medium', 'high', 'xhigh', 'max']

  if (env !== undefined && levels.includes(env.trim().toLowerCase())) {
    return env.trim().toLowerCase()
  }

  let effort: string | undefined

  for (const file of files) {
    const f = record(file)
    const top = f.effortLevel
    const entries = new Map(Object.entries(record(f.modelSettings)).map(([key, value]) => [key, record(value).effortLevel]))
    const own = modelEntry(new Map([...entries].filter(([, v]) => typeof v === 'string')), modelId)
    const level = typeof own === 'string' ? own : typeof top === 'string' ? top : undefined

    if (level !== undefined && levels.includes(level)) {
      effort = level
    }
  }

  return effort
}

/**
 * The settings files in precedence order, lowest first: the user's (`~/.claude/settings.json`), the project's, its
 * local one, and the managed one where the OS keeps it (Windows', macOS's or Linux's, told by the home folder's form).
 */
export function settingsFiles(home: string, project: string): string[] {
  const windows = /^[A-Za-z]:/.test(home)
  const managed = windows
    ? 'C:/ProgramData/ClaudeCode/managed-settings.json'
    : home.startsWith('/Users/')
      ? '/Library/Application Support/ClaudeCode/managed-settings.json'
      : '/etc/claude-code/managed-settings.json'
  const slash = (p: string) => p.replace(/\\/g, '/').replace(/\/+$/, '')

  return [`${slash(home)}/.claude/settings.json`, `${slash(project)}/.claude/settings.json`, `${slash(project)}/.claude/settings.local.json`, managed]
}

/** (host kind, "owner/name") of a remote URL, https or scp style; undefined when it names no path. */
export function remoteRepo(url: string): BarData['repo'] {
  const match = /^[\w+.-]+:\/\/(?:[^@/]*@)?([^/:]+)(?::\d+)?\/(.+)$/.exec(url) ?? /^(?:[^@/:]+@)?([^/:]+):(?!\/\/)(.+)$/.exec(url)

  if (match === null) {
    return undefined
  }

  const host = (match[1] ?? '').toLowerCase()
  const path = (match[2] ?? '').replace(/^\/+|\/+$/g, '').replace(/\.git$/, '')

  if (path === '') {
    return undefined
  }

  return { kind: host === 'github.com' ? 'github' : host === 'gitlab.com' || host.includes('gitlab') ? 'gitlab' : 'other', path }
}
