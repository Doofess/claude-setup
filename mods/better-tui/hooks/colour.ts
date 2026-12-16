/**
 * The colour module: every colour the better-tui mod draws, worked out from the terminal background.
 *
 * Each role is an OKLCH offset from the background (Björn Ottosson's OKLab, in polar form): a lightness step away
 * from it and a chroma and hue held. A background below lightness 0.5 takes the step upwards, any other downwards
 * (but upwards where even black cannot read at READABLE), each scaled to the room between the background and white
 * or black. Then the role's contrast with the background (WCAG 2's ratio) is held between READABLE and the contrast
 * the role has on REFERENCE, by a search along lightness alone, so the hue stays put; where a colour falls outside
 * sRGB only its chroma gives way. On a light background a hue's word takes the lowest contrast at or above WORD and
 * its mark (`claudeMark`: an icon, a card border) the lowest at or above READABLE, the lightness nearest the
 * background, where the most chroma fits (#321, the owner's Q74); an agent colour's shade (#331) the lowest at or above WORD at
 * which it stands APART from every colour its row draws beside it. On REFERENCE every role is today's dark colour
 * again, a mark its word's, and `dim` the grey Claude Code's dimColor draws, which the mod draws instead (Q76). An agent
 * colour's chip (#348), the block its agent's name is drawn on in white, is no background's: its shade on REFERENCE,
 * darkened by lightness only as far as white reads on it at READABLE, the same on every background (the owner's Q158).
 *
 * Building a palette converts colours; asking again for the one built converts nothing, and a draw reads the one
 * the hooks module built when it found the background. `conversions` counts each conversion, so a test can see it.
 */

/**
 * The background today's colours were drawn on, Windows Terminal's Campbell: the mod draws on it until it finds the
 * terminal's (background.ts), and the fallback for a dark or unknown Claude Code theme.
 */
export const REFERENCE = '#0C0C0C'

/** The contrast every role reaches at least, where the background leaves room for it: WCAG 2's AA for text. */
const READABLE = 4.5

/**
 * Each role as its lightness step from REFERENCE, its chroma and its hue (degrees), worked out from the colour it
 * has there today: the dark theme's key it stood for, or for Fable a colour of its own.
 */
const ROLES = {
  text: [0.84566, 0, 89.876], // the dark theme's text, rgb(255,255,255)
  // the dark theme's inactive, rgb(153,153,153), which dimColor draws: dimmed words, drawn as this hex instead
  dim: [0.52861, 0, 89.876],
  claude: [0.51543, 0.12858, 39.083], // claude, rgb(215,119,87): Opus, the prompt card, the turn-end star
  success: [0.55112, 0.15721, 148.081], // success, rgb(78,186,101): low effort, a turn's `done`
  error: [0.56159, 0.18048, 14.254], // error, rgb(255,107,128): high effort, max's bolt, a failure
  warning: [0.68983, 0.17216, 84.934], // warning, rgb(255,193,7): medium effort, max's letters, the PR mark
  permission: [0.64814, 0.09101, 278.615], // permission, rgb(177,185,249): tool and agent verbs, command cards
  planMode: [0.46653, 0.07872, 184.384], // planMode, rgb(72,150,140): Haiku
  autoAccept: [0.55764, 0.17236, 297.202], // autoAccept, rgb(175,135,255): xhigh
  ide: [0.44475, 0.12405, 253.975], // ide, rgb(71,130,200): Sonnet
  // Fable's own: chalk-animation's neon magenta, rgb(213,70,242), whose effect its running row pulses with. The
  // dark theme's `remember` it had was `permission`'s lavender, the verb's beside it (#235, item 2); magenta is the
  // widest hue gap between xhigh's violet and high's red.
  fable: [0.50886, 0.25987, 320.298],
  // The status bar's own (#322), each kept as its colour on the reference: a meter's green and yellow fills (its orange
  // and red are `claude` and `error`), the yellow its branch icon shares, and GitLab's orange for a GitLab repo.
  meterLow: [0.58779, 0.16873, 149.397], // rgb(76,200,110)
  meterMid: [0.68535, 0.15437, 94.354], // rgb(235,200,60)
  gitlab: [0.54734, 0.1913, 42.955], // rgb(252,109,38), #FC6D26
  // The bar's still effects (#322, Q83), still frames of the /effort picker's animations: xhigh's shimmer light on its
  // autoAccept violet, and max's rainbow (red, orange, yellow, green).
  autoAcceptShimmer: [0.66585, 0.10735, 301.198], // rgb(208,180,255)
  rainbowRed: [0.50883, 0.17512, 26.221], // rgb(235,95,87)
  rainbowOrange: [0.587, 0.14545, 45.806], // rgb(245,139,87)
  rainbowYellow: [0.69335, 0.13255, 80.247], // rgb(250,195,95)
  rainbowGreen: [0.62282, 0.11213, 139.081], // rgb(145,200,130)
  // Fable's name on the bar: a gold gradient (#FFD700 to #FF8C00, linear in RGB) in five stops.
  fableGold1: [0.73243, 0.18219, 95.33], // rgb(255,215,0)
  fableGold2: [0.69545, 0.17387, 86.552], // rgb(255,196,0)
  fableGold3: [0.66173, 0.17046, 77.43], // rgb(255,178,0)
  fableGold4: [0.62787, 0.17215, 67.583], // rgb(255,159,0)
  fableGold5: [0.5962, 0.17911, 58.283], // rgb(255,140,0)
  pill: [0.80681, 0, 89.876], // background as the retired custom:clear set it, #F2F2F2: the background-tasks pill
  // The colour an agent's definition sets (#331): the palette's own shades, as the engine gives a mod no agent colour.
  // Each within 25 degrees of the CSS colour of its name, apart from the colours its row draws beside it (AGENT_ROW) on
  // the dark reference with no search; a light background searches (`palette`). The row draws the name on the chip its
  // shade on the reference gives (#348, `chipFills`), not in the shade itself. Each has a mark too, as every hue does,
  // which the row does not draw.
  agentRed: [0.423, 0.215, 30], // rgb(229,52,35)
  agentBlue: [0.392, 0.215, 264], // rgb(55,112,249)
  agentGreen: [0.473, 0.17, 140], // rgb(71,160,49)
  agentYellow: [0.6, 0.16, 100], // rgb(199,176,0)
  agentPurple: [0.403, 0.252, 305], // rgb(167,69,247)
  agentOrange: [0.492, 0.194, 58], // rgb(210,113,0)
  agentPink: [0.437, 0.218, 350], // rgb(217,50,148)
  agentCyan: [0.455, 0.111, 215], // rgb(0,147,171)
} as const satisfies Record<string, readonly [number, number, number]>

/** The colours an agent's definition may set (`color:`), Claude Code's eight. */
export const AGENT_COLOURS = ['red', 'blue', 'green', 'yellow', 'purple', 'orange', 'pink', 'cyan'] as const

/** A colour an agent's definition may set. */
export type AgentColour = (typeof AGENT_COLOURS)[number]

/** The palette role an agent colour's name is drawn in. */
export const agentRole = (colour: AgentColour): Role => `agent${colour[0]?.toUpperCase()}${colour.slice(1)}` as Role

/** The fill of an agent colour's chip (#348): the block its agent's name is drawn on, in `chipText`. */
export type Chip = `chip${Capitalize<AgentColour>}`

/** The palette key of an agent colour's chip fill. */
export const chipOf = (colour: AgentColour): Chip => `chip${colour[0]?.toUpperCase()}${colour.slice(1)}` as Chip

/**
 * The colours an agent row draws beside the agent's name, each as a word and as a mark: the verb (permission), the
 * models' (Opus, Sonnet, Haiku, Fable; Mythos's is text) and the effort levels' (low, medium, high and max's bolt, xhigh).
 */
const AGENT_ROW = ['permission', 'claude', 'ide', 'planMode', 'fable', 'text', 'success', 'warning', 'error', 'autoAccept'] as const

/**
 * How far apart in OKLab two colours a row draws side by side stand at least: about 2.5 times its just-noticeable
 * difference (0.02), as palette.test.tsx holds the model and effort colours.
 */
const APART = 0.05

/**
 * A meter's unfilled cells at each level, each its fill's hue at a third of the brightness on the reference: a step from the background, not a word, so no contrast is sought; the step scales with the room the
 * background leaves, as a role's does.
 */
const TRACKS = {
  low: [0.18972, 0.07024, 150.481], // rgb(25,67,37)
  mid: [0.22967, 0.06602, 95.865], // rgb(78,67,20)
  high: [0.16097, 0.05197, 39.673], // rgb(72,40,29)
  max: [0.17772, 0.07302, 13.035], // rgb(85,36,43)
} as const satisfies Record<string, readonly [number, number, number]>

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

/** The lightness step an agent colour's shade takes past WORD on a light background, until it stands apart: about 0.1:1 of contrast. */
const STEP = 0.005

/**
 * One role on a background: its offset (scaled by the room the background leaves, against REFERENCE's
 * `referenceRoom`), then its contrast held between READABLE and `ceiling` by lightness. On a light background a
 * role with an `aim` takes instead the lowest contrast at or above it (or at or above READABLE, where the aim is out
 * of reach), the lightness nearest the background, where sRGB holds the most chroma; with `apart` too, the lowest
 * from there that `apart` holds for, by steps of STEP away from the background (or the farthest, where none does).
 */
function roleOn(background: Rgb, role: Role, referenceRoom: number, ceiling: number, aim?: number, apart?: (rgb: Rgb) => boolean): Rgb {
  const [step, chroma, hue] = ROLES[role]
  const base = lightness(background)
  const bgLuminance = luminance(background)
  const contrast = (l: number) => ratio(luminance(colourAt(l, chroma, hue)), bgLuminance)
  // Lighter below lightness 0.5, darker from it, unless the darker side cannot read at READABLE even at black (a
  // background from 0.50 to about 0.56): then lighter, as white reads there.
  const up = base < 0.5 || contrast(0) < READABLE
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
    let at = most < target ? far : search(base, far, l => contrast(l) >= target)

    while (apart !== undefined && at > far && !apart(colourAt(at, chroma, hue))) {
      at = Math.max(far, at - STEP)
    }

    return colourAt(at, chroma, hue)
  }

  const now = contrast(start)

  if (now < READABLE) {
    return colourAt(contrast(far) < READABLE ? far : search(start, far, l => contrast(l) >= READABLE), chroma, hue)
  }

  if (now > ceiling) {
    return colourAt(search(start, base, l => contrast(l) <= ceiling), chroma, hue)
  }

  return colourAt(start, chroma, hue)
}

const ROLE_NAMES = Object.keys(ROLES) as Role[]
const AGENT_NAMES: readonly Role[] = AGENT_COLOURS.map(agentRole)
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
      const [, chroma, hue] = ROLES[agentRole(colour)]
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

/**
 * REFERENCE's room above it, each role's contrast there, where it is today's colour (the most it takes anywhere), and
 * the chips, which no background changes.
 */
let reference: { room: number; ceilings: Readonly<Record<Role, number>>; chips: Record<Chip, Rgb> } | undefined
let last: { background: string; palette: Palette; tracks: Tracks } | undefined

/** A track on a background: its step, scaled by the room the background leaves, on the side its words take. */
function trackOn(background: Rgb, level: Level, referenceRoom: number): Rgb {
  const [step, chroma, hue] = TRACKS[level]
  const base = lightness(background)
  const bgLuminance = luminance(background)
  const up = base < 0.5 || ratio(luminance(colourAt(0, 0, 0)), bgLuminance) < READABLE

  return colourAt(up ? base + step * ((1 - base) / referenceRoom) : base - step * (base / referenceRoom), chroma, hue)
}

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

  if (reference === undefined) {
    const rgb = rgbOf(REFERENCE)
    const room = 1 - lightness(rgb)
    const shade = (role: Role) => roleOn(rgb, role, room, Number.POSITIVE_INFINITY)
    const contrast = (role: Role) => ratio(luminance(shade(role)), luminance(rgb))
    reference = {
      room,
      ceilings: Object.fromEntries(ROLE_NAMES.map(role => [role, contrast(role)])) as Record<Role, number>,
      chips: chipFills(colour => shade(agentRole(colour))),
    }
  }

  const { room, ceilings, chips } = reference
  const rgb = rgbOf(key)
  const on = (role: Role, aim?: number, apart?: (c: Rgb) => boolean) => roleOn(rgb, role, room, ceilings[role], aim, apart)
  const built: Record<string, Rgb> = Object.fromEntries([
    ...ROLE_NAMES.filter(role => !AGENT_NAMES.includes(role)).map(role => [role, on(role, (HUES as Role[]).includes(role) ? WORD : undefined)]),
    ...HUES.map(hue => [`${hue}Mark`, on(hue, READABLE)]),
  ])
  // An agent's name stands apart from each colour its row draws beside it, word and mark.
  const beside = AGENT_ROW.flatMap(role => (role === 'text' ? [built.text] : [built[role], built[`${role}Mark`]])).map(c => oklab(c as Rgb))
  const apart = (c: Rgb) => {
    const [l, a, b] = oklab(c)
    return beside.every(other => Math.hypot(l - other[0], a - other[1], b - other[2]) >= APART)
  }

  for (const name of AGENT_NAMES) {
    built[name] = on(name, WORD, apart)
  }

  Object.assign(built, chips, { chipText: CHIP_TEXT })

  const made = Object.fromEntries(Object.entries(built).map(([role, c]) => [role, hexOf(c)])) as Palette
  const levels = Object.fromEntries((Object.keys(TRACKS) as Level[]).map(level => [level, hexOf(trackOn(rgb, level, room))])) as Tracks
  last = { background: key, palette: made, tracks: levels }

  return made
}
