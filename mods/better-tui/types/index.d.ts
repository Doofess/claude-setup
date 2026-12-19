/**
 * The composer prompts prompt.submit saw, oldest first, the last 200: each one's number (counting from the session's
 * first), its key (its length and a hash of its text, never the text), when it came (ms since the epoch) and, once its
 * row was appended, that row's uuid (`row`, its `ui.render` `requestId`). `mid` marks one typed over a running turn
 * (prompt.submit's `turnId` set), which is delivered into that turn as a `queued_command` attachment.
 */
export type PromptTimes = { seq: number; key: string; at: number; row?: string; mid?: true }[]

/** One finished main-loop turn: its number (counting from the session's first), how long it ran and when it ended (ms since the epoch). */
export type TurnRecord = { seq: number; durationMs: number; endedAt: number }

/** A plan window as last reported: its use in percent and when it resets (ms since the epoch), when it said. */
export type PlanWindow = { percent: number; resetsAt?: number }

/**
 * What the status bar shows, gathered on events and each minute: the repo (host kind and owner/name), the branch
 * (`detached` where it is a detached commit's short sha), the model (id and display name), the effort (`stepped` once a request or `/effort` said it, after which the
 * settings are not read for it), the context (`tokens` of `window`; `compact` the auto-compact window), the plan
 * windows as last reported, the cost in dollars, when the session began and when these were gathered (ms).
 */
export type BarData = {
  repo?: { kind: 'github' | 'gitlab' | 'other'; path: string }
  branch?: string
  detached?: true
  model?: { id: string; label: string }
  effort?: string
  stepped?: boolean
  tokens: number
  window: number
  compact: number
  plans: { five_hour?: PlanWindow; seven_day?: PlanWindow }
  cost?: number
  startedAt?: number
  now: number
}

declare module 'claude-code' {
  interface PluginState {
    'better-tui': {
      promptTimes: PromptTimes
      /**
       * The terminal background (`#rrggbb`) every colour the mod draws is worked out from: found at the session's start
       * and again when Windows Terminal's settings change; the dark reference, #0C0C0C, until then.
       */
      background: string
      /** The status bar's figures, which its line and the hint line both draw from; null until first gathered. */
      bar: BarData | null
      /**
       * The status line as its last draw found it: the footer's width and whether a status line command printed (the
       * bar then steps aside); the hint line lays out at that width and draws no pieces while it printed. Null until
       * the status line is first drawn.
       */
      footer: { columns: number; aside: boolean } | null
      /** Bumped when an agent record changes and each second while a subagent runs, so Agent rows redraw. */
      agentTick: number
      /** Bumped when a finished agent's record changes (a resume, its end): finished Agent rows redraw on it alone. */
      agentChange: number
      /**
       * Bumped when the font is found after rows drew words for want of it (after a hot reload, as a draw reads no
       * file): those rows redraw with the icons it has.
       */
      fontFound: number
      /** The main loop's finished turns, oldest first, the last 200: what the turn-end line draws. */
      turns: TurnRecord[]
      /** The ids of the background shells that run now, so the turn-end lines redraw as one starts or ends. */
      runningShells: string[]
      /**
       * The theme mismatch hint the status line draws above the bar (#415): its text and until when (ms since the
       * epoch); null where the session's start found no mismatch, and once that time is past.
       */
      themeHint: { text: string; until: number } | null
    }
  }
}
