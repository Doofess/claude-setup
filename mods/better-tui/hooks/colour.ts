/**
 * The colour module: every colour the better-tui mod draws, worked out from the terminal background.
 *
 * Every colour starts as a reference colour (REFERENCE_COLOURS, Claude Code's dark theme, or one of the mod's own as
 * it is on REFERENCE) and is moved to the background by colour correction (`correct`, #355). The colour becomes an
 * OKLCH offset from REFERENCE (Björn Ottosson's OKLab, in polar form): a lightness step away from it and a chroma and
 * hue held, but for the orange family on a light background (below). On the background, a dark one (`kindOf`: below
 * lightness 0.5, or where even black cannot read at READABLE) takes the step upwards, a light one downwards, each
 * scaled to the room between the background and white or black. Then the colour's contrast with the background (WCAG
 * 2's ratio) is held between READABLE and the contrast it has on REFERENCE (a colour below READABLE there, which no
 * word is drawn in, keeps that contrast), by a search along lightness alone, so the hue stays put; where a colour falls
 * outside sRGB only its chroma gives way. On a light background a hue's word takes the lowest contrast at or above
 * WORD and its mark (`claudeMark`: an icon, a card border) the lowest at or above READABLE, the lightness nearest the
 * background, where the most chroma fits (#321, the owner's Q74). The orange family (ORANGE_FAMILY, #385: Claude
 * orange's words and marks, and the theme keys drawn from `claude`) is the one whose chroma changes: on a light
 * background it is raised to the most sRGB holds at that lightness and its hue (`vivid`), the hue held, Claude orange
 * at READABLE and its shimmer at WORD. On REFERENCE every colour is its reference colour, a mark its word's, and `dim`
 * the grey Claude Code's dimColor draws, the dark theme's `inactive`, which the mod draws instead (Q76). An agent
 * colour's chip (#348), the block its agent's name is drawn on in white, is no background's: its shade on REFERENCE
 * (AGENT_SHADES), darkened by lightness only as far as white reads on it at READABLE, the same on every background
 * (the owner's Q158); the agent colour has no other (Q160).
 *
 * Building a palette converts colours; asking again for the one built converts nothing, and a draw reads the one
 * the hooks module built when it found the background. `conversions` counts each conversion, so a test can see it.
 */

/**
 * The background today's colours were drawn on, Windows Terminal's Campbell: the mod draws on it until it finds the
 * terminal's (background.ts), and the fallback for a dark or unknown Claude Code theme.
 */
export const REFERENCE = '#0C0C0C'

/**
 * The reference colours: every key of Claude Code's dark theme as it draws on 2.1.348, on REFERENCE, measured by
 * drawing each one (no API returns a theme's colours; agent-wiki
 * shared/notes/claude-code/2026-12-16-mod-colour-reach-dark-table-2.1.348.md). Every colour the mod draws starts here
 * but the few that are the mod's own (MOD_OWN, TRACKS) and the agent chips' shades (AGENT_SHADES). Measured again after each
 * Claude Code update.
 */
export const REFERENCE_COLOURS = {
  text: '#ffffff',
  inverseText: '#000000',
  inactive: '#a8a8a8',
  inactiveShimmer: '#c1c1c1',
  subtle: '#505050',
  suggestion: '#b1b9f9',
  remember: '#b1b9f9',
  permission: '#b1b9f9',
  permissionShimmer: '#cfd7ff',
  claude: '#d77757',
  claudeShimmer: '#eb9f7f',
  success: '#4eba65',
  error: '#ff6b80',
  warning: '#ffc107',
  warningShimmer: '#ffdf39',
  merged: '#af87ff',
  promptBorder: '#888888',
  promptBorderShimmer: '#a6a6a6',
  planMode: '#48968c',
  autoAccept: '#af87ff',
  bashBorder: '#fd5db1',
  ide: '#4c8ad1',
  fastMode: '#ff7814',
  fastModeShimmer: '#ffa546',
  effortUltra: '#af87ff',
  rainbow_red: '#eb5f57',
  rainbow_red_shimmer: '#fa9b93',
  rainbow_orange: '#f58b57',
  rainbow_orange_shimmer: '#ffb989',
  rainbow_yellow: '#fac35f',
  rainbow_yellow_shimmer: '#ffe19b',
  rainbow_green: '#91c882',
  rainbow_green_shimmer: '#b9e6b4',
  rainbow_blue: '#82aadc',
  rainbow_blue_shimmer: '#b4cdf0',
  rainbow_indigo: '#9b82c8',
  rainbow_indigo_shimmer: '#c3b4e6',
  rainbow_violet: '#c882b4',
  rainbow_violet_shimmer: '#e6b4d2',
  diffAdded: '#225c2b',
  diffRemoved: '#7a2936',
  diffAddedDimmed: '#47584a',
  diffRemovedDimmed: '#69484d',
  diffAddedWord: '#38a660',
  diffRemovedWord: '#b3596b',
  userMessageBackground: '#323232',
  userMessageBackgroundHover: '#3d3d3d',
  bashMessageBackgroundColor: '#413c41',
  memoryBackgroundColor: '#374146',
  selectionBg: '#264f78',
  composerSidebarBackground: '#262626',
  rate_limit_fill: '#b1b9f9',
  rate_limit_empty: '#505370',
  briefLabelYou: '#7ab4e8',
  briefLabelClaude: '#d77757',
  autoAcceptShimmer: '#d0b4ff',
  clawd_body: '#d77757',
  clawd_background: '#000000',
  professionalBlue: '#6a9bcc',
  chromeYellow: '#fbbc04',
  red_FOR_SUBAGENTS_ONLY: '#f04747',
  blue_FOR_SUBAGENTS_ONLY: '#6a9bcc',
  green_FOR_SUBAGENTS_ONLY: '#16a34a',
  yellow_FOR_SUBAGENTS_ONLY: '#ca8a04',
  purple_FOR_SUBAGENTS_ONLY: '#857fbd',
  orange_FOR_SUBAGENTS_ONLY: '#d97757',
  pink_FOR_SUBAGENTS_ONLY: '#c7668a',
  cyan_FOR_SUBAGENTS_ONLY: '#0891b2',
} as const satisfies Record<string, string>

/** A key of the dark theme: a reference colour's name, as a Claude Code theme names it. */
export type ReferenceKey = keyof typeof REFERENCE_COLOURS

/** The contrast every role reaches at least, where the background leaves room for it: WCAG 2's AA for text. */
const READABLE = 4.5

/**
 * The colours the mod draws that are no key of the dark theme, each as it is on REFERENCE: they are corrected as the
 * reference colours are.
 */
const MOD_OWN = {
  // Fable's own: chalk-animation's neon magenta, whose effect its running row pulses with. The dark theme's `remember`
  // it had was `permission`'s lavender, the verb's beside it (#235, item 2); magenta is the widest hue gap between
  // xhigh's violet and high's red.
  fable: '#d546f2',
  // The status bar's own (#322): a meter's green and yellow fills (its orange and red are `claude` and `error`), the
  // yellow its branch icon shares, and GitLab's orange for a GitLab repo.
  meterLow: '#4cc86e',
  meterMid: '#ebc83c',
  gitlab: '#fc6d26',
  // Fable's name on the bar: a gold gradient (#FFD700 to #FF8C00, linear in RGB) in five stops.
  fableGold1: '#ffd700',
  fableGold2: '#ffc400',
  fableGold3: '#ffb200',
  fableGold4: '#ff9f00',
  fableGold5: '#ff8c00',
  pill: '#f2f2f2', // background as the retired custom:clear set it: the background-tasks pill
} as const satisfies Record<string, string>

/** Each role's colour on REFERENCE: the dark theme's key it stands for, or one of the mod's own. */
const ROLES = {
  text: REFERENCE_COLOURS.text,
  dim: REFERENCE_COLOURS.inactive, // which dimColor draws: dimmed words, drawn as this hex instead
  claude: REFERENCE_COLOURS.claude, // Opus, the prompt card, the turn-end star
  success: REFERENCE_COLOURS.success, // low effort, a turn's `done`
  error: REFERENCE_COLOURS.error, // high effort, max's bolt, a failure
  warning: REFERENCE_COLOURS.warning, // medium effort, max's letters, the PR mark
  permission: REFERENCE_COLOURS.permission, // tool and agent verbs, command cards
  planMode: REFERENCE_COLOURS.planMode, // Haiku
  autoAccept: REFERENCE_COLOURS.autoAccept, // xhigh
  ide: REFERENCE_COLOURS.ide, // Sonnet
  fable: MOD_OWN.fable,
  meterLow: MOD_OWN.meterLow,
  meterMid: MOD_OWN.meterMid,
  gitlab: MOD_OWN.gitlab,
  // The bar's still effects (#322, Q83), still frames of the /effort picker's animations: xhigh's shimmer light on its
  // autoAccept violet, and max's rainbow (red, orange, yellow, green).
  autoAcceptShimmer: REFERENCE_COLOURS.autoAcceptShimmer,
  rainbowRed: REFERENCE_COLOURS.rainbow_red,
  rainbowOrange: REFERENCE_COLOURS.rainbow_orange,
  rainbowYellow: REFERENCE_COLOURS.rainbow_yellow,
  rainbowGreen: REFERENCE_COLOURS.rainbow_green,
  fableGold1: MOD_OWN.fableGold1,
  fableGold2: MOD_OWN.fableGold2,
  fableGold3: MOD_OWN.fableGold3,
  fableGold4: MOD_OWN.fableGold4,
  fableGold5: MOD_OWN.fableGold5,
  pill: MOD_OWN.pill,
} as const satisfies Record<string, string>

/** The colours an agent's definition may set (`color:`), Claude Code's eight. */
export const AGENT_COLOURS = ['red', 'blue', 'green', 'yellow', 'purple', 'orange', 'pink', 'cyan'] as const

/** A colour an agent's definition may set. */
export type AgentColour = (typeof AGENT_COLOURS)[number]

/**
 * Each agent colour's shade on REFERENCE, as a role's offset there (#331: the mod's own, as the engine gives a mod no
 * agent colour), each within 25 degrees of the CSS colour of its name: where its chip starts (`chipFills`). The shade
 * itself is drawn nowhere (Q160).
 */
const AGENT_SHADES = {
  red: [0.423, 0.215, 30], // rgb(229,52,35)
  blue: [0.392, 0.215, 264], // rgb(55,112,249)
  green: [0.473, 0.17, 140], // rgb(71,160,49)
  yellow: [0.6, 0.16, 100], // rgb(199,176,0)
  purple: [0.403, 0.252, 305], // rgb(167,69,247)
  orange: [0.492, 0.194, 58], // rgb(210,113,0)
  pink: [0.437, 0.218, 350], // rgb(217,50,148)
  cyan: [0.455, 0.111, 215], // rgb(0,147,171)
} as const satisfies Record<AgentColour, readonly [number, number, number]>

/** The fill of an agent colour's chip (#348): the block its agent's name is drawn on, in `chipText`. */
export type Chip = `chip${Capitalize<AgentColour>}`

/** The palette key of an agent colour's chip fill. */
export const chipOf = (colour: AgentColour): Chip => `chip${colour[0]?.toUpperCase()}${colour.slice(1)}` as Chip

/**
 * A meter's unfilled cells at each level on REFERENCE (the mod's own), each its fill's hue at a third of the
 * brightness: a step from the background, not a word, so below READABLE there; corrected, it keeps that contrast.
 */
const TRACKS = {
  low: '#194325',
  mid: '#4e4314',
  high: '#48281d',
  max: '#55242b',
} as const satisfies Record<string, string>

/** A meter level: below 50%, from 50, from 70, from 90. */
export type Level = keyof typeof TRACKS

/** A `#rrggbb` colour for each level's unfilled meter cells. */
export type Tracks = Readonly<Record<Level, string>>

/** The greys: text, dimmed text and the pill keep the contrast they have on REFERENCE on every background. */
const GREYS = ['text', 'dim', 'pill'] as const

/** A role a word is drawn in. */
export type Role = keyof typeof ROLES

/** A role with a hue: on a light background a word in it aims at WORD, a mark (an icon, a card border) at READABLE. */
export type Hue = Exclude<Role, (typeof GREYS)[number]>

/**
 * A `#rrggbb` colour for each role's words, and for each hue's marks (`claudeMark`), one with its word on dark; and
 * each agent colour's chip fill with the white its name takes on it (`chipText`), the same on every background.
 */
export type Palette = Readonly<Record<Role | `${Hue}Mark` | Chip | 'chipText', string>>

type Rgb = readonly [number, number, number]

let converted = 0

const count = () => {
  converted++
}

/** How many colour conversions the module has made so far. */
export const conversions = (): number => converted

const toLinear = (c: number) => {
  const v = c / 255
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
}

const toGamma = (v: number) => 255 * (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055)

/** `#rrggbb` or `#rgb`, any case, as 0 to 255 a channel. */
function rgbOf(hex: string): Rgb {
  const digits = hex.replace(/^#/, '')
  const full = digits.length === 3 ? [...digits].map(d => d + d).join('') : digits
  const n = Number.parseInt(full, 16)

  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

const hexOf = (rgb: Rgb) => `#${rgb.map(c => c.toString(16).padStart(2, '0')).join('')}`

/** OKLab of an sRGB colour (Ottosson's matrices): lightness, then a and b. */
function oklab(rgb: Rgb): Rgb {
  count()
  const [r, g, b] = rgb.map(toLinear) as unknown as Rgb
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)

  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

/** OKLab's lightness of an sRGB colour. */
const lightness = (rgb: Rgb): number => oklab(rgb)[0]

/** WCAG 2's relative luminance. */
function luminance(rgb: Rgb): number {
  count()
  const [r, g, b] = rgb.map(toLinear) as unknown as Rgb

  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** WCAG 2's contrast ratio of two luminances, 1 to 21. */
const ratio = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)

/** Linear sRGB of an OKLCH colour, each channel possibly outside 0 to 1. */
function linearOf(l: number, c: number, h: number): Rgb {
  count()
  const a = c * Math.cos((h * Math.PI) / 180)
  const b = c * Math.sin((h * Math.PI) / 180)
  const l3 = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3
  const m3 = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3
  const s3 = (l - 0.0894841775 * a - 1.291485548 * b) ** 3

  return [
    4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3,
    -1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3,
    -0.0041960863 * l3 - 0.7034186147 * m3 + 1.707614701 * s3,
  ]
}

const inGamut = (rgb: Rgb) => rgb.every(v => v >= -1e-4 && v <= 1 + 1e-4)

/** The sRGB colour at lightness `l` and hue `h`, with chroma `c` or, where that falls outside sRGB, the most that fits. */
function colourAt(l: number, c: number, h: number): Rgb {
  const at = Math.min(1, Math.max(0, l))
  let linear = linearOf(at, c, h)

  if (!inGamut(linear)) {
    let [lo, hi] = [0, c]

    for (let i = 0; i < 16; i++) {
      const mid = (lo + hi) / 2
      ;[lo, hi] = inGamut(linearOf(at, mid, h)) ? [mid, hi] : [lo, mid]
    }

    linear = linearOf(at, lo, h)
  }

  return linear.map(v => Math.round(toGamma(Math.min(1, Math.max(0, v))))) as unknown as Rgb
}

/** The contrast a coloured word aims at on a light background: the lowest at or above it, keeping the most colour. */
const WORD = 7

/**
 * The orange family (#385): the reference keys drawn from `claude` (the palette's `claude` role, its words and marks
 * alike, and these keys of the generated themes), each with the contrast it aims at on a light background, where it
 * takes the lowest contrast at or above that aim at the most chroma sRGB holds at that lightness and its hue (`vivid`):
 * Claude orange, where its own chroma at that lightness is a brown (the owner's pick of 2026-12-17, about #c8430b on
 * #f6f5f3). Claude orange aims at READABLE, not WORD; its shimmer at WORD, a darker step, so the shimmer between the
 * two shows (the owner's decision, same day).
 */
const ORANGE_FAMILY = {
  claude: READABLE,
  briefLabelClaude: READABLE,
  clawd_body: READABLE,
  claudeShimmer: WORD,
} as const satisfies Partial<Record<ReferenceKey, number>>

/** A chroma beyond any sRGB holds (about 0.32 at most): from it, `colourAt` gives way to the gamut's edge. */
const VIVID = 0.4

/**
 * Whether colours on a background go lighter than it: below OKLab lightness 0.5, and from it where even black cannot
 * read at READABLE (a background from 0.50 to about 0.56), as white reads there.
 */
const isDark = (background: Rgb): boolean => lightness(background) < 0.5 || ratio(luminance([0, 0, 0]), luminance(background)) < READABLE

/** A kind of background: dark or light, as `kindOf` decides, and the base of the generated theme for it. */
export type Kind = 'dark' | 'light'

/** The kind of a background (`#rrggbb` or `#rgb`): dark where colour correction moves colours lighter than it, else light. */
export const kindOf = (background: string): Kind => (isDark(rgbOf(background)) ? 'dark' : 'light')

/** A colour as an offset from REFERENCE: its lightness step from it, its chroma and its hue (degrees). */
type Offset = readonly [number, number, number]

/**
 * One colour on a background, by its `offset` (a reference colour's, or an agent shade's): the step scaled by the room
 * the background leaves, against REFERENCE's `referenceRoom`, then its contrast held by lightness between READABLE (or
 * `ceiling`, where that is lower: a colour no word is drawn in keeps its contrast) and `ceiling`. On a light background a
 * colour with an `aim` takes instead the lowest contrast at or above it (or at or above READABLE, where the aim is out of
 * reach), the lightness nearest the background, where sRGB holds the most chroma.
 */
function colourOn(background: Rgb, offset: Offset, referenceRoom: number, ceiling: number, aim?: number): Rgb {
  const [step, chroma, hue] = offset
  const floor = Math.min(READABLE, ceiling)
  const base = lightness(background)
  const bgLuminance = luminance(background)
  const contrast = (l: number) => ratio(luminance(colourAt(l, chroma, hue)), bgLuminance)
  const up = isDark(background)
  const room = (up ? 1 - base : base) / referenceRoom
  const start = up ? base + step * room : base - step * room
  // Bisects lightness between a value that breaks the bound and one that keeps it, ending on the one that keeps it.
  const search = (breaks: number, keeps: number, ok: (l: number) => boolean) => {
    for (let i = 0; i < 20; i++) {
      const mid = (breaks + keeps) / 2
      ;[breaks, keeps] = ok(mid) ? [breaks, mid] : [mid, keeps]
    }

    return keeps
  }
  const far = up ? 1 : 0

  if (!up && aim !== undefined) {
    const most = contrast(far)
    const target = most >= aim ? aim : READABLE
    return colourAt(most < target ? far : search(base, far, l => contrast(l) >= target), chroma, hue)
  }

  const now = contrast(start)

  if (now < floor) {
    return colourAt(contrast(far) < floor ? far : search(start, far, l => contrast(l) >= floor), chroma, hue)
  }

  if (now > ceiling) {
    return colourAt(search(start, base, l => contrast(l) <= ceiling), chroma, hue)
  }

  return colourAt(start, chroma, hue)
}

const ROLE_NAMES = Object.keys(ROLES) as Role[]
const HUES = ROLE_NAMES.filter((role): role is Hue => !(GREYS as readonly Role[]).includes(role))

/** The text of every chip: white, on light terminals too (#348, the owner's Q158). */
const CHIP_TEXT: Rgb = [255, 255, 255]

/**
 * Each agent colour's chip fill: its `shade` on REFERENCE (the colour its name had there), darkened by lightness
 * alone, its chroma giving way only where sRGB has no room, to the lightest at which CHIP_TEXT reads on it at READABLE.
 */
function chipFills(shade: (colour: AgentColour) => Rgb): Record<Chip, Rgb> {
  const text = luminance(CHIP_TEXT)

  return Object.fromEntries(
    AGENT_COLOURS.map(colour => {
      const [, chroma, hue] = AGENT_SHADES[colour]
      const reads = (l: number) => ratio(text, luminance(colourAt(l, chroma, hue))) >= READABLE
      let [breaks, keeps] = [lightness(shade(colour)), 0]

      if (reads(breaks)) {
        keeps = breaks
      } else {
        for (let i = 0; i < 20; i++) {
          const mid = (breaks + keeps) / 2
          ;[breaks, keeps] = reads(mid) ? [breaks, mid] : [mid, keeps]
        }
      }

      return [chipOf(colour), colourAt(keeps, chroma, hue)]
    }),
  ) as Record<Chip, Rgb>
}

const REFERENCE_RGB = rgbOf(REFERENCE)

/** REFERENCE's lightness and room above it, worked out once. */
let reference: { base: number; room: number } | undefined

const onReference = () => {
  if (reference === undefined) {
    const base = lightness(REFERENCE_RGB)
    reference = { base, room: 1 - base }
  }

  return reference
}

/**
 * Each colour asked for, as its offset from REFERENCE and its contrast there, where it is the reference colour (the
 * most contrast it takes anywhere): worked out once a colour.
 */
const offsets = new Map<string, { offset: Offset; ceiling: number }>()

function offsetOf(rgb: Rgb): { offset: Offset; ceiling: number } {
  const key = hexOf(rgb)
  let found = offsets.get(key)

  if (found === undefined) {
    const [l, a, b] = oklab(rgb)
    const hue = ((Math.atan2(b, a) * 180) / Math.PI + 360) % 360
    found = { offset: [l - onReference().base, Math.hypot(a, b), hue], ceiling: ratio(luminance(rgb), luminance(REFERENCE_RGB)) }
    offsets.set(key, found)
  }

  return found
}

/**
 * Colour correction: a reference colour (`#rrggbb` or `#rgb`, as it is on REFERENCE) moved to `background`. On
 * REFERENCE it is unchanged; on any other background it keeps its hue, and its contrast is held between READABLE
 * (or its contrast on REFERENCE, where that is lower) and its contrast on REFERENCE. With an `aim`, on a light
 * background it takes the lowest contrast at or above the aim instead, keeping the most chroma (the palette's words
 * aim at WORD, its marks at READABLE).
 */
export function correct(colour: string, background: string, aim?: number): string {
  const rgb = rgbOf(colour)
  const on = rgbOf(background)

  if (on.every((c, i) => c === REFERENCE_RGB[i])) {
    return hexOf(rgb)
  }

  const { offset, ceiling } = offsetOf(rgb)

  return hexOf(colourOn(on, offset, onReference().room, ceiling, aim))
}

/**
 * An orange family colour (ORANGE_FAMILY) moved to `background`: on a dark one as `correct` moves it; on a light one at
 * the lowest contrast at or above `aim`, its chroma raised to the most sRGB holds at that lightness and its hue.
 */
function vivid(colour: string, background: string, aim: number): string {
  const on = rgbOf(background)

  if (isDark(on)) {
    return correct(colour, background)
  }

  const {
    offset: [step, , hue],
    ceiling,
  } = offsetOf(rgbOf(colour))

  return hexOf(colourOn(on, [step, VIVID, hue], onReference().room, ceiling, aim))
}

/**
 * A reference key's colour on `background`, as the generated themes draw it: an orange family key (ORANGE_FAMILY) as
 * `vivid` moves it at its aim; any other as the palette moves a word drawn in its colour, where a hue's word
 * (`permission`, a rainbow step) is that colour, at that word's aim (WORD on a light background), else by `correct`
 * alone. So the themes agree with the mod's own rows wherever the two share a colour.
 */
export function correctKey(key: ReferenceKey, background: string): string {
  const hex = REFERENCE_COLOURS[key]

  if (key in ORANGE_FAMILY) {
    return vivid(hex, background, ORANGE_FAMILY[key as keyof typeof ORANGE_FAMILY])
  }

  return correct(hex, background, HUES.some(hue => ROLES[hue] === hex) ? WORD : undefined)
}

/** The chips, which no background changes, built once. */
let chips: Record<Chip, Rgb> | undefined
let last: { background: string; palette: Palette; tracks: Tracks } | undefined

/** Each meter level's unfilled cells on `background`, built with its palette (`palette`), kept as it is. */
export function tracks(background: string): Tracks {
  palette(background)

  return (last as NonNullable<typeof last>).tracks
}

/** Every role's colour on `background` (`#rrggbb` or `#rgb`): built once per background, kept until another is asked for. */
export function palette(background: string): Palette {
  const key = background.toLowerCase()

  if (last?.background === key) {
    return last.palette
  }

  const { room } = onReference()

  if (chips === undefined) {
    chips = chipFills(colour => colourOn(REFERENCE_RGB, AGENT_SHADES[colour], room, Number.POSITIVE_INFINITY))
  }

  // The `claude` role is the reference key `claude`, of the orange family: its words and marks alike at its aim.
  const on = (role: Role, aim?: number) => (role === 'claude' ? vivid(ROLES.claude, key, ORANGE_FAMILY.claude) : correct(ROLES[role], key, aim))
  const made = Object.fromEntries([
    ...ROLE_NAMES.map(role => [role, on(role, (HUES as Role[]).includes(role) ? WORD : undefined)]),
    ...HUES.map(hue => [`${hue}Mark`, on(hue, READABLE)]),
    ...Object.entries(chips).map(([chip, c]) => [chip, hexOf(c)]),
    ['chipText', hexOf(CHIP_TEXT)],
  ]) as Palette
  const levels = Object.fromEntries((Object.keys(TRACKS) as Level[]).map(level => [level, correct(TRACKS[level], key)])) as Tracks
  last = { background: key, palette: made, tracks: levels }

  return made
}
