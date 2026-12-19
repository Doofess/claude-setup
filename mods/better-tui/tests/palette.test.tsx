import { expect, mock, test, type TestBody } from 'claude-code/testing'

import { chipFill, conversions, correct, kindOf, palette, REFERENCE, REFERENCE_COLOURS, tracks } from '../hooks/register'
import { ANTHROPIC_ORANGE, chromaOf, contrast, distance, hasAnthropicChroma, hueGap, hueOf, luminance, oklab, rgb } from './colours'
import { engine, ICONS, start, themeHint, themeSetting } from './engine'

/**
 * The reference colours: Claude Code's dark theme on 2.1.352, every key drawn as `<Text color=key>` and as its
 * `backgroundColor` in a demo window and read off the pixels (agent-wiki
 * shared/notes/claude-code/2026-12-16-mod-colour-reach-dark-table-2.1.348.md, section 1, all 68 on 2.1.348; then
 * shared/notes/claude-code/2026-12-18-dark-table-2.1.352.md, section 1, five of them changed on 2.1.352: diffAdded,
 * diffAddedWord, diffRemovedWord, bashMessageBackgroundColor, selectionBg). Each name is in the 2.1.348 binary
 * (`rg -a -b -F`): inverseText at 105862849, rainbow_red_shimmer at 106256295, bashMessageBackgroundColor at 105875069,
 * rate_limit_fill at 105892910, cyan_FOR_SUBAGENTS_ONLY at 104943148. Each of the five new values is a literal in the
 * 2.1.352 binary, once (`rg -a -b -o -F`): rgb(165,60,75) at 108671557, rgb(20,125,25) at 108672056, rgb(25,76,127) at
 * 108672251, rgb(24,76,25) at 108672315, rgb(50, 50, 50) at 108672455.
 */
const MEASURED: Record<string, readonly [number, number, number]> = {
  text: [255, 255, 255],
  inverseText: [0, 0, 0],
  inactive: [168, 168, 168],
  inactiveShimmer: [193, 193, 193],
  subtle: [80, 80, 80],
  suggestion: [177, 185, 249],
  remember: [177, 185, 249],
  permission: [177, 185, 249],
  permissionShimmer: [207, 215, 255],
  claude: [215, 119, 87],
  claudeShimmer: [235, 159, 127],
  success: [78, 186, 101],
  error: [255, 107, 128],
  warning: [255, 193, 7],
  warningShimmer: [255, 223, 57],
  merged: [175, 135, 255],
  promptBorder: [136, 136, 136],
  promptBorderShimmer: [166, 166, 166],
  planMode: [72, 150, 140],
  autoAccept: [175, 135, 255],
  bashBorder: [253, 93, 177],
  ide: [76, 138, 209],
  fastMode: [255, 120, 20],
  fastModeShimmer: [255, 165, 70],
  effortUltra: [175, 135, 255],
  rainbow_red: [235, 95, 87],
  rainbow_red_shimmer: [250, 155, 147],
  rainbow_orange: [245, 139, 87],
  rainbow_orange_shimmer: [255, 185, 137],
  rainbow_yellow: [250, 195, 95],
  rainbow_yellow_shimmer: [255, 225, 155],
  rainbow_green: [145, 200, 130],
  rainbow_green_shimmer: [185, 230, 180],
  rainbow_blue: [130, 170, 220],
  rainbow_blue_shimmer: [180, 205, 240],
  rainbow_indigo: [155, 130, 200],
  rainbow_indigo_shimmer: [195, 180, 230],
  rainbow_violet: [200, 130, 180],
  rainbow_violet_shimmer: [230, 180, 210],
  diffAdded: [24, 76, 25],
  diffRemoved: [122, 41, 54],
  diffAddedDimmed: [71, 88, 74],
  diffRemovedDimmed: [105, 72, 77],
  diffAddedWord: [20, 125, 25],
  diffRemovedWord: [165, 60, 75],
  userMessageBackground: [50, 50, 50],
  userMessageBackgroundHover: [61, 61, 61],
  bashMessageBackgroundColor: [50, 50, 50],
  memoryBackgroundColor: [55, 65, 70],
  selectionBg: [25, 76, 127],
  composerSidebarBackground: [38, 38, 38],
  rate_limit_fill: [177, 185, 249],
  rate_limit_empty: [80, 83, 112],
  briefLabelYou: [122, 180, 232],
  briefLabelClaude: [215, 119, 87],
  autoAcceptShimmer: [208, 180, 255],
  clawd_body: [215, 119, 87],
  clawd_background: [0, 0, 0],
  professionalBlue: [106, 155, 204],
  chromeYellow: [251, 188, 4],
  red_FOR_SUBAGENTS_ONLY: [240, 71, 71],
  blue_FOR_SUBAGENTS_ONLY: [106, 155, 204],
  green_FOR_SUBAGENTS_ONLY: [22, 163, 74],
  yellow_FOR_SUBAGENTS_ONLY: [202, 138, 4],
  purple_FOR_SUBAGENTS_ONLY: [133, 127, 189],
  orange_FOR_SUBAGENTS_ONLY: [217, 119, 87],
  pink_FOR_SUBAGENTS_ONLY: [199, 102, 138],
  cyan_FOR_SUBAGENTS_ONLY: [8, 145, 178],
}

test("the reference colours are the dark theme's 68 keys as measured on 2.1.352", () => {
  expect(Object.keys(MEASURED).length).toBe(68)
  expect(Object.fromEntries(Object.entries(REFERENCE_COLOURS).map(([key, hex]) => [key, rgb(hex)]))).toEqual(
    Object.fromEntries(Object.entries(MEASURED).map(([key, value]) => [key, [...value]])),
  )
})

test('colour correction changes no reference colour on #0C0C0C, the reference background, in any spelling', () => {
  for (const background of ['#0C0C0C', '#0c0c0c', '#0c0C0c']) {
    for (const [key, hex] of Object.entries(REFERENCE_COLOURS)) {
      expect([background, key, correct(hex, background)]).toEqual([background, key, hex])
    }
  }
})

/**
 * The mod's colours on #0C0C0C: the dark theme's keys they stand for, as measured on 2.1.352 (MEASURED above), and the
 * mod's own. Dimmed text is the theme's `inactive`, whatever colour it is given (measured on 2.1.346 and again on
 * 2.1.348: agent-wiki shared/notes/claude-code/2026-12-16-light-bg-grey-text-2.1.348.md), so `dim` is that grey.
 */
const TODAY = {
  text: '#ffffff', // text
  dim: '#a8a8a8', // dimColor, drawn as inactive: the turn-end line's verb, the hint, the shell count
  claude: '#d77757', // claude: Opus, the prompt card, the turn-end star
  success: '#4eba65', // success: low effort, `done` on the turn-end line
  error: '#ff6b80', // error: high effort, max's bolt, a failed row
  warning: '#ffc107', // warning: medium effort, max's letters, the PR badge's mark
  permission: '#b1b9f9', // permission: tool and agent verbs, the command cards
  planMode: '#48968c', // planMode: Haiku
  autoAccept: '#af87ff', // autoAccept: xhigh
  ide: '#4c8ad1', // ide: Sonnet
  fable: '#ff0b00', // the mod's own red (#407): Fable on an agent row
  pill: '#00cccc', // background: the background-tasks pill's words at rest (#420)
  // statusbar.py's 24-bit effect colours (#322, Q82): xhigh's shimmer light, max's rainbow, Fable's gold gradient.
  autoAcceptShimmer: '#d0b4ff',
  rainbowRed: '#eb5f57',
  rainbowOrange: '#f58b57',
  rainbowYellow: '#fac35f',
  rainbowGreen: '#91c882',
  fableGold1: '#ffd700',
  fableGold3: '#ffb200',
  fableGold5: '#ff8c00',
} as const

// Mid-grey, Solarized dark and light, a warm light background and white (#317's testing decisions).
const OTHERS = ['#808080', '#002b36', '#fdf6e3', '#f6f5f3', '#ffffff'] as const

/**
 * The palette's colours drawn on the terminal background: all but a chip's (#348), whose black is read on its fill and
 * which no background changes (the chip test below).
 */
const onBackground = (background: string) => Object.entries(palette(background)).filter(([role]) => !role.startsWith('chip'))

test("a meter track, a step from the background and no word, keeps the contrast it has on #0C0C0C on every background", () => {
  // bar.test.tsx's tracks on the dark reference (statusbar.py's LEVELS), each its fill's hue at a third of the brightness.
  const atReference = { low: '#194325', mid: '#4e4314', high: '#48281d', max: '#55242b' } as const
  expect(tracks(REFERENCE)).toEqual(atReference)

  for (const background of [...OTHERS, '#fafafa', '#2d2d2d']) {
    for (const [level, hex] of Object.entries(atReference)) {
      const held = Math.abs(contrast(tracks(background)[level as keyof typeof atReference], background) - contrast(hex, REFERENCE))
      expect([background, level, held < 0.03 ? 'held' : held]).toEqual([background, level, 'held'])
    }
  }
})

test('on each other background every colour reads at 4.5:1 or more', () => {
  // #355: One Half Light's #FAFAFA, and a mid-dark grey, beside the others.
  for (const background of [...OTHERS, '#fafafa', '#3a3a3a']) {
    for (const [role, hex] of onBackground(background)) {
      expect([background, role, contrast(hex, background) >= 4.5]).toEqual([background, role, true])
    }
  }
})

const LIGHT = ['#fdf6e3', '#f6f5f3', '#ffffff'] as const

/** The roles with a hue, which words and marks are drawn in; text and dim are greys. */
const HUES = ['claude', 'success', 'error', 'warning', 'permission', 'planMode', 'autoAccept', 'ide', 'fable'] as const

test("on a light background a coloured word but orange and Fable's red reads at the lowest contrast of 7:1 or more, to keep its colour", () => {
  // #321, the owner's Q74: readable but colourful, not the dark side's contrast (warning's 12:1 made a near-black brown).
  // The orange family reads at 4.5:1 instead (#385, the test of it below), and so does Fable's red (#407, its tests above).
  for (const background of LIGHT) {
    const p = palette(background)

    for (const role of HUES.filter(hue => hue !== 'claude' && hue !== 'fable')) {
      const c = contrast(p[role], background)
      expect([background, role, c >= 7 && c < 7.5 ? 'lowest' : c]).toEqual([background, role, 'lowest'])
    }
  }
})

test('a mark (an icon, a card border) reads at the lowest contrast of 4.5:1 or more on a light background, as its word on dark', () => {
  // #321, the owner's Q74: decorations at 4.5:1, words at 7:1, each keeping as much colour as that allows.
  for (const background of LIGHT) {
    const p = palette(background)

    for (const role of HUES) {
      const c = contrast(p[`${role}Mark`], background)
      expect([background, role, c >= 4.5 && c < 4.9 ? 'lowest' : c]).toEqual([background, role, 'lowest'])
    }
  }

  const dark = palette(REFERENCE)
  expect(HUES.filter(role => dark[`${role}Mark`] !== dark[role])).toEqual([])
})

test('the colours flip from lighter to darker at OKLCH lightness 0.5, but where darker cannot read: the kind of background', () => {
  // OKLab lightness (Ottosson's matrices, worked in Python): #636363 0.4997, #646464 0.5032, #767676 0.5658. On
  // #646464 black reads at 3.55:1 and white at 5.92:1, so the colours stay lighter (#321, the owner's Q75); on
  // #767676 black reads at 4.62:1, and from 0.5 the darker side is the one taken.
  const cases = [['#636363', true], ['#646464', true], ['#767676', false], ['#0C0C0C', true], ['#f6f5f3', false], ['#FAFAFA', false]] as const

  for (const [background, lighter] of cases) {
    // The kind of background, which the generated themes go by (#353), is this rule: dark where the colours go lighter.
    expect([background, kindOf(background)]).toEqual([background, lighter ? 'dark' : 'light'])

    for (const [role, hex] of onBackground(background)) {
      expect([background, role, luminance(hex) > luminance(background)]).toEqual([background, role, lighter])
      expect([background, role, contrast(hex, background) >= 4.5]).toEqual([background, role, true])
    }
  }
})

// The theme mismatch hint (#415) goes by this kind too: on the mid-greys either side of the flip, the kind of theme
// that does not fit is told so, in the palette's text colour for that background, which reads at 4.5:1 or more.
for (const [background, theme, terminal] of [
  ['#646464', 'light', 'dark'],
  ['#767676', 'dark', 'light'],
] as const) {
  test(`on ${background}, a ${terminal} background by the palette's rule, a ${theme} theme is hinted at in its text colour`, async ($, on) => {
    themeSetting(on, () => theme)
    engine(on, { env: { TERMINAL_BACKGROUND: background } })
    await start($)

    const hint = await themeHint($)
    expect(hint).toEqual({ text: `better-tui: This terminal is ${terminal} but your theme is ${theme}: pick Auto in /theme`, color: palette(background).text })
    expect(contrast(hint?.color as string, background)).toBeGreaterThanOrEqual(4.5)
  })
}

test('the distance is OKLab distance', () => {
  // Ottosson's worked value for sRGB red: L 0.62796, a 0.22486, b 0.12585.
  expect(oklab('#ff0000').map(v => Math.round(v * 1e4) / 1e4)).toEqual([0.628, 0.2249, 0.1258])
  expect(Math.round(distance('#ffffff', '#000000') * 1e4) / 1e4).toBe(1)
})

/**
 * How far apart two colours a row draws side by side must be: about 2.5 times OKLab's just-noticeable difference
 * (0.02). The pairs #235 found near-equal sat at 0.017 (light-daltonized Opus rgb(255,153,51) beside medium's
 * rgb(255,153,0)) and 0.093 (dark-daltonized `success` rgb(51,153,255) beside Sonnet's rgb(71,130,200)).
 */
const APART = 0.05

/**
 * On mid-grey a colour reads at 4.5:1 only within the 4.5 to 5.32 the black end leaves, where sRGB holds little
 * chroma: readable comes first there, and the pairs keep only one just-noticeable difference.
 */
const APART_ON = (background: string) => (background === '#808080' ? 0.02 : APART)

const MODEL_ROLES = ['claude', 'ide', 'planMode', 'fable', 'text'] as const // Opus, Sonnet, Haiku, Fable, Mythos
const EFFORT_ROLES = ['success', 'warning', 'error', 'autoAccept'] as const // low, medium, high and max's bolt, xhigh

test('no model is drawn near an effort colour or another model, and Fable is apart from the verb colour', () => {
  for (const background of [REFERENCE, ...OTHERS]) {
    const p = palette(background)
    const apart = APART_ON(background)
    const pairs: [string, string][] = [['fable', 'permission']]

    for (const [i, model] of MODEL_ROLES.entries()) {
      pairs.push(...EFFORT_ROLES.map(effort => [model, effort] as [string, string]))
      pairs.push(...MODEL_ROLES.slice(i + 1).map(other => [model, other] as [string, string]))
    }

    // The words, and the marks beside them (the robot before a model, the bolt before a level; Mythos's is text's).
    for (const tier of ['', 'Mark']) {
      const of = (role: string) => p[(role === 'text' ? role : `${role}${tier}`) as keyof typeof p]

      for (const [a, b] of pairs) {
        const d = distance(of(a), of(b))
        expect([background, tier, a, b, d >= apart ? 'apart' : d]).toEqual([background, tier, a, b, 'apart'])
      }
    }
  }
})

/**
 * The colours an agent's definition may set (`color:`, Claude Code's docs on subagents: agent-wiki
 * shared/notes/claude-code/2026-12-14-agent-color-frontmatter.md), each with the fill of its chip in the conversation,
 * which Claude Code draws in the dark theme's `<colour>_FOR_SUBAGENTS_ONLY` key with the name in black (MEASURED above,
 * drawn on 2.1.348 and again on 2.1.349). Each value is in the 2.1.352 binary's colour strings (`rg -a -b`): red's
 * rgb(240,71,71) at 108671856, blue's rgb(106,155,204) at 108671870, green's rgb(22,163,74) at 108672164, yellow's
 * rgb(202,138,4) at 108671707, purple's rgb(133,127,189) at 108671779, orange's rgb(217,119,87) at 108671977, pink's
 * rgb(199,102,138) at 108671736, cyan's rgb(8,145,178) at 108671587; the key each belongs to is compiled, not text.
 */
const AGENT_COLOURS = ['red', 'blue', 'green', 'yellow', 'purple', 'orange', 'pink', 'cyan'] as const

test("each agent colour has one chip fill on every background, the conversation's, its name black on it at 4.5:1 or more", () => {
  // #395, the owner's decisions of 2026-12-18, revising #348's Q158: the agent rows match the conversation's chips,
  // black names on the fill Claude Code draws, lightened by lightness alone only where black would read below 4.5:1.
  // Black reads on each of the eight from 5.7:1 (red, pink, cyan) to 7.2:1 (blue, yellow), so none is lightened.
  for (const name of AGENT_COLOURS) {
    const chip = `chip${name[0]?.toUpperCase()}${name.slice(1)}` as `chip${Capitalize<typeof name>}`
    const conversation = rgb(palette(REFERENCE)[chip])
    expect([name, conversation]).toEqual([name, [...(MEASURED[`${name}_FOR_SUBAGENTS_ONLY`] ?? [])]])
    expect([name, contrast('#000000', palette(REFERENCE)[chip]) >= 4.5]).toEqual([name, true])

    for (const background of [...OTHERS, '#636363']) {
      expect([name, background, palette(background)[chip]]).toEqual([name, background, palette(REFERENCE)[chip]])
    }
  }

  for (const background of [REFERENCE, ...OTHERS]) {
    expect([background, palette(background).chipText]).toEqual([background, '#000000'])
    // The chip is an agent colour's only colour (Q160): no shade of it on the background, word or mark.
    expect([background, Object.keys(palette(background)).filter(role => role.startsWith('agent'))]).toEqual([background, []])
  }
})

test("a chip fill black reads below 4.5:1 on is lightened by lightness alone to the darkest at which it reads, its hue held", () => {
  // #395's review: no agent colour of the dark theme needs it today, so the rule is tried on fills that do. Navy
  // (#1e3a8a) reads at 2.03:1 with black, Campbell's red (#c50f1f) at 3.46:1, a dark teal (#0e4a52) at 2.12:1.
  for (const fill of ['#1e3a8a', '#c50f1f', '#0e4a52']) {
    const lightened = chipFill(fill)
    const c = contrast('#000000', lightened)
    const off = hueGap(hueOf(lightened), hueOf(fill))
    expect([fill, c >= 4.5 && c < 4.6 ? 'darkest' : c, off <= 2 ? 'hue' : off]).toEqual([fill, 'darkest', 'hue'])
  }

  // A fill black already reads on is the fill itself, as each of the conversation's eight.
  for (const fill of ['#f04747', '#0891b2', '#ffffff']) {
    expect(chipFill(fill)).toBe(fill)
  }
})

test("on a light background the orange family, words and marks, takes Anthropic's orange's hue and chroma at the lowest contrast of 4.5:1 or more", () => {
  // #397, the owner's decisions of 2026-12-18, revising #385's vivid orange (about #c8430b on #f6f5f3, at the gamut's
  // edge): Anthropic's #d97757, its lightness lowered only until it reads at 4.5:1, its chroma giving way only to sRGB.
  // It still relaxes Q74's 7:1 words for orange alone.
  for (const background of [...LIGHT, '#fafafa']) {
    const p = palette(background)

    for (const role of ['claude', 'claudeMark'] as const) {
      const hex = p[role]
      const c = contrast(hex, background)
      const off = hueGap(hueOf(hex), hueOf(ANTHROPIC_ORANGE))
      expect([background, role, c >= 4.5 && c < 4.6 ? 'lowest' : c, hasAnthropicChroma(hex) ? 'chroma' : chromaOf(hex), off <= 1 ? 'hue' : off]).toEqual([
        background,
        role,
        'lowest',
        'chroma',
        'hue',
      ])
    }
  }

  // Worked out in Python from the published formulas (WCAG 2, Ottosson's OKLab), apart from the mod: #b35536 on
  // #f6f5f3 at 4.51:1 and #b75839 on #FAFAFA at 4.50:1, each OKLCH chroma 0.131, hue 38.6.
  expect([palette('#f6f5f3').claude, palette('#fafafa').claude]).toEqual(['#b35536', '#b75839'])
})

test('the orange family is chosen by role, not by colour: the reference orange corrected on its own keeps its own hue and chroma', () => {
  // #385's review, held by #397: what takes Anthropic's orange is the `claude` role (and the theme keys drawn from it),
  // not any colour equal to #d77757. On its own, at a mark's aim, #d77757 is 1.1.2's mark (RELEASED below), its own
  // chroma 0.129 and hue 39.1 kept; the role's mark is Anthropic's orange there (worked in Python, the test above).
  expect(correct(REFERENCE_COLOURS.claude, '#f6f5f3', 4.5)).toBe('#b25637')
  expect(correct(REFERENCE_COLOURS.claude, '#fafafa', 4.5)).toBe('#b5593a')
  expect([palette('#f6f5f3').claudeMark, palette('#fafafa').claudeMark]).toEqual(['#b35536', '#b75839'])
})

/**
 * Every terminal background the mod's tests name, dark and light, but the mid-greys, on which no two colours at 4.5:1
 * can be far apart (FABLE_MID_GREYS): this file's (#0C0C0C, OTHERS, #fafafa, #3a3a3a, #2d2d2d), every scheme of
 * Windows Terminal's that background.test.tsx's BUNDLED holds (Dimidium #141414, Campbell Powershell #012456, One Half
 * Dark #282c34, Dark+ #1e1e1e, VSCode Dark Modern #1f1f1f and the rest), the backgrounds its settings files set
 * (#eeeeee, #f8f8f8, #101010, #300a24, #123456) and theme.test.tsx's. Its #abcdef is left out: a background parsed from
 * a settings file there, on which no row is drawn.
 */
const FABLE_ON = [
  REFERENCE, '#000000', '#101010', '#141414', '#1e1e1e', '#1f1f1f', '#2d2d2d', '#3a3a3a', '#002b36', '#012456', '#282c34',
  '#300a24', '#123456', '#eeeeee', '#f6f5f3', '#f8f8f8', '#fafafa', '#fdf6e3', '#ffffff',
] as const

/**
 * The mid-greys the tests draw on: a colour reads at 4.5:1 on them only near white or black, where sRGB holds under
 * 0.1 of OKLCH chroma, so Fable's red and high effort's (each at about 4.5:1) sit 0.012 (#646464) to 0.023 (#808080)
 * OKLab apart, worked in Python by the correction's formulas; readable comes first there, as for every pair on #808080.
 */
const FABLE_MID_GREYS = ['#808080', '#636363', '#646464', '#767676'] as const

test("Fable's red reads at 4.5:1 or more, more saturated than high effort's red and at least 0.07 OKLab from it", () => {
  // #407, the owner's of 2026-12-19: "constant red, a more saturated red than the high effort red". The model name
  // (the word) and its robot (the mark) beside high's letters (`error`'s word) and the bolt (its mark).
  for (const background of [...FABLE_ON, ...FABLE_MID_GREYS]) {
    const p = palette(background)
    const apart = (FABLE_MID_GREYS as readonly string[]).includes(background) ? 0.01 : 0.07

    for (const fable of ['fable', 'fableMark'] as const) {
      const c = contrast(p[fable], background)
      expect([background, fable, c >= 4.5 ? 'reads' : c]).toEqual([background, fable, 'reads'])

      for (const error of ['error', 'errorMark'] as const) {
        const more = chromaOf(p[fable]) - chromaOf(p[error])
        const d = distance(p[fable], p[error])
        expect([background, fable, error, more > 0 ? 'more' : more, d >= apart ? 'apart' : d]).toEqual([background, fable, error, 'more', 'apart'])
      }
    }
  }
})

test("Fable's red is one red, its name and its robot, on every background: sRGB's red at the most chroma that stays apart, on the orange side of high's", () => {
  // On a light background the word aims at 4.5:1, as its mark: at 7:1 it would sit 0.047 OKLab from high's word on
  // #eeeeee whatever its red hue (worked in Python), and only an orange (hue 38, Opus's) would clear 0.07.
  for (const background of [...FABLE_ON, ...FABLE_MID_GREYS]) {
    expect([background, palette(background).fableMark]).toEqual([background, palette(background).fable])
  }

  // Worked in Python from the published formulas (WCAG 2, Ottosson's OKLab) by the correction's rule: #ff0b00, OKLCH
  // chroma 0.256 at hue 29.6, sRGB's red but for 11 of green, 4.94:1 on #0C0C0C.
  expect(['#0C0C0C', '#1e1e1e', '#f6f5f3', '#FAFAFA'].map(background => palette(background).fable)).toEqual(['#ff0b00', '#ff4736', '#e20800', '#e80800'])

  // The more saturated reds on that side, sRGB's own red (#ff0000) and #ff0a00, come within 0.0696 of high's red on
  // #3a3a3a; on the other side of high's hue (14) those that clear 0.07 are pinks, from #ff008c (worked in Python).
  for (const red of ['#ff0000', '#ff0a00']) {
    const d = distance(correct(red, '#3a3a3a', 4.5), palette('#3a3a3a').error)
    expect([red, d < 0.07 ? 'near' : d]).toEqual([red, 'near'])
  }
})

/**
 * 1.1.2's palette on two dark backgrounds and two light ones, as its colour module worked it out in this test kit
 * (2026-12-17, the release's colour.ts), all but the chips, which the chip test above holds.
 */
const RELEASED: Record<string, Record<string, string>> = {
  '#002b36': {
    text: '#ffffff', dim: '#b3b3b3', claude: '#e68564', success: '#5cc771', error: '#ff8492', warning: '#ffca50', permission: '#bac2ff',
    planMode: '#58a69b', autoAccept: '#b998ff', ide: '#5b9ae2', fable: '#e35bff', meterLow: '#59d379', meterMid: '#f2cf45', gitlab: '#ff834e',
    autoAcceptShimmer: '#d6beff', rainbowRed: '#fb6e64', rainbowOrange: '#ff9765', rainbowYellow: '#ffca6c', rainbowGreen: '#9ad28b', fableGold1: '#ffdd50', fableGold2: '#ffcd4f',
    fableGold3: '#ffbd4e', fableGold4: '#ffad4c', fableGold5: '#ff9e4b', pill: '#f4f4f4', claudeMark: '#e68564', successMark: '#5cc771', errorMark: '#ff8492',
    warningMark: '#ffca50', permissionMark: '#bac2ff', planModeMark: '#58a69b', autoAcceptMark: '#b998ff', ideMark: '#5b9ae2', fableMark: '#e35bff', meterLowMark: '#59d379',
    meterMidMark: '#f2cf45', gitlabMark: '#ff834e', autoAcceptShimmerMark: '#d6beff', rainbowRedMark: '#fb6e64', rainbowOrangeMark: '#ff9765', rainbowYellowMark: '#ffca6c', rainbowGreenMark: '#9ad28b',
    fableGold1Mark: '#ffdd50', fableGold2Mark: '#ffcd4f', fableGold3Mark: '#ffbd4e', fableGold4Mark: '#ffad4c', fableGold5Mark: '#ff9e4b',
  },
  '#636363': {
    text: '#ffffff', dim: '#dfdfde', claude: '#ffd7c9', success: '#8bf69d', error: '#ffd5d7', warning: '#ffdc93', permission: '#d8deff',
    planMode: '#9feee2', autoAccept: '#e3daff', ide: '#c9e2ff', fable: '#f7d4ff', meterLow: '#7ef89a', meterMid: '#ffde62', gitlab: '#ffd7c6',
    autoAcceptShimmer: '#e6d9ff', rainbowRed: '#ffd6d0', rainbowOrange: '#ffd7c4', rainbowYellow: '#ffdca1', rainbowGreen: '#b5eea6', fableGold1: '#ffe993', fableGold2: '#ffde93',
    fableGold3: '#ffdaa1', fableGold4: '#ffd9b1', fableGold5: '#ffd8ba', pill: '#f7f7f7', claudeMark: '#ffd7c9', successMark: '#8bf69d', errorMark: '#ffd5d7',
    warningMark: '#ffdc93', permissionMark: '#d8deff', planModeMark: '#9feee2', autoAcceptMark: '#e3daff', ideMark: '#c9e2ff', fableMark: '#f7d4ff', meterLowMark: '#7ef89a',
    meterMidMark: '#ffde62', gitlabMark: '#ffd7c6', autoAcceptShimmerMark: '#e6d9ff', rainbowRedMark: '#ffd6d0', rainbowOrangeMark: '#ffd7c4', rainbowYellowMark: '#ffdca1', rainbowGreenMark: '#b5eea6',
    fableGold1Mark: '#ffe993', fableGold2Mark: '#ffde93', fableGold3Mark: '#ffdaa1', fableGold4Mark: '#ffd9b1', fableGold5Mark: '#ffd8ba',
  },
  '#f6f5f3': {
    text: '#000000', dim: '#4a4a4a', claude: '#903717', success: '#006124', error: '#a60c39', warning: '#6b4f00', permission: '#4a4e86',
    planMode: '#005e56', autoAccept: '#6639ab', ide: '#135497', fable: '#9000a8', meterLow: '#006128', meterMid: '#645200', gitlab: '#923600',
    autoAcceptShimmer: '#624688', rainbowRed: '#a5181d', rainbowOrange: '#8e3900', rainbowYellow: '#6f4d00', rainbowGreen: '#2c5e1c', fableGold1: '#635200', fableGold2: '#6a4f00',
    fableGold3: '#714c00', fableGold4: '#794800', fableGold5: '#804400', pill: '#101010', claudeMark: '#b25637', successMark: '#008232', errorMark: '#cb3a56',
    warningMark: '#8f6b00', permissionMark: '#676ca7', planModeMark: '#2c7c73', autoAcceptMark: '#8359cd', ideMark: '#3572b8', fableMark: '#ba21d6', meterLowMark: '#008238',
    meterMidMark: '#866e00', gitlabMark: '#c24a00', autoAcceptShimmerMark: '#7f63a8', rainbowRedMark: '#c9403b', rainbowOrangeMark: '#b7531a', rainbowYellowMark: '#946900', rainbowGreenMark: '#497d3b',
    fableGold1Mark: '#856f00', fableGold2Mark: '#8e6b00', fableGold3Mark: '#976700', fableGold4Mark: '#a16200', fableGold5Mark: '#ab5c00',
  },
  '#fafafa': {
    text: '#050505', dim: '#4d4d4d', claude: '#933a1a', success: '#006425', error: '#aa133c', warning: '#6e5200', permission: '#4d518a',
    planMode: '#006159', autoAccept: '#693cae', ide: '#17579a', fable: '#9400ad', meterLow: '#006429', meterMid: '#675400', gitlab: '#963800',
    autoAcceptShimmer: '#64498c', rainbowRed: '#a91c20', rainbowOrange: '#933b00', rainbowYellow: '#725000', rainbowGreen: '#2f611f', fableGold1: '#665500', fableGold2: '#6e5200',
    fableGold3: '#744f00', fableGold4: '#7c4b00', fableGold5: '#854600', pill: '#161616', claudeMark: '#b5593a', successMark: '#008634', errorMark: '#ce3e59',
    warningMark: '#936e00', permissionMark: '#6a6faa', planModeMark: '#2f8076', autoAcceptMark: '#865cd0', ideMark: '#3875bb', fableMark: '#bd27da', meterLowMark: '#008639',
    meterMidMark: '#897200', gitlabMark: '#c74c00', autoAcceptShimmerMark: '#8266ab', rainbowRedMark: '#cd433f', rainbowOrangeMark: '#bb561e', rainbowYellowMark: '#986b00', rainbowGreenMark: '#4c803e',
    fableGold1Mark: '#897200', fableGold2Mark: '#926e00', fableGold3Mark: '#9b6a00', fableGold4Mark: '#a56500', fableGold5Mark: '#b05e00',
  },
}

test("1.1.2's colours stay but Fable's and the pill's: every one on a dark background, every one but the orange family's on a light one", () => {
  // #385: only the orange family on a light background changes (TODAY holds #0C0C0C's); #407 makes Fable's magenta a
  // red on every background (its tests above); #420 makes the pill's white grey the engine's cyan.
  for (const [background, colours] of Object.entries(RELEASED)) {
    const p = palette(background) as Record<string, string>
    const changed = ['fable', 'fableMark', 'pill', ...(kindOf(background) === 'light' ? ['claude', 'claudeMark'] : [])]

    for (const [role, hex] of Object.entries(colours)) {
      if (!changed.includes(role)) {
        expect([background, role, p[role]]).toEqual([background, role, hex])
      }
    }
  }
})

const FS_EVENTS = ['fs.read', 'fs.write', 'fs.remove', 'fs.rename', 'fs.copy', 'fs.list', 'fs.exists', 'fs.stat', 'fs.ancestors'] as const

type Raise = Parameters<TestBody>[0]
type On = Parameters<TestBody>[1]
type Drawn = { findAll: (q: { type: 'Text' | 'Box' }) => Promise<{ props: Record<string, unknown> }[]>; unmount: () => Promise<void> }

const MODELS = ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5', 'claude-fable-5-1', 'claude-mythos-1'] as const
const EFFORTS = ['low', 'medium', 'high', 'xhigh', 'max'] as const

/**
 * Draws a row of every kind the mod draws: a turn-end line with a shell still running, a prompt card, a You ran card,
 * command cards, tool rows in each state, an Agent row for each model at each effort, running and done, and hint lines
 * with the PR badge and the pill (the status bar's own colours are bar.test.tsx's). Each row's colours (`color`, `borderColor`,
 * `backgroundColor`, and `dimColor` as the word `dimColor`) go to `colours`. The events and props are in the shapes the d.ts (2.1.346) gives:
 * `AgentSpawnInput` (588), `AgentSpawnResult` (777), `TurnStepInput` (22045), `TurnCompleteInput` (21919), and the
 * render props of `UserMessage` (15170), `ToolUse` (15315), `CommandOutput` (15488), `TurnDuration` (15596) and
 * `PromptHint` (15743).
 */
async function everyRow($: Raise, on: On, env: Record<string, string> = {}, files: string[] = []): Promise<unknown[]> {
  const colours: unknown[] = []
  let model: string = MODELS[0]
  let drawing = false
  // Each file call goes to `files`, as it passes to the fixtures beneath (overflow.test.tsx counts so), marked `draw` or
  // `start` (any other time): the d.ts's file events (2.1.348, 10543 to 10629), every write, remove, rename and copy
  // raising `fs.write` beneath it.
  on('*', (_, e, next) => {
    for (const name of FS_EVENTS) {
      if (next.is(name, e)) {
        files.push(`${drawing ? 'draw' : 'start'} ${name}`)
      }
    }

    return next(e as never)
  })
  mock.clock(on)
  mock.env(on, { HOME: 'C:/Users/me', ...ICONS, ...env })
  on('session.cwd', () => ({ value: 'C:/dev' }))
  on('session.id', () => ({ value: 's1' }))
  // The user's agent folder holds the worker's definition, which sets its colour (#331): its rows draw its name on its chip (#348).
  // `fs.list` answers FsEntry rows (d.ts 2.1.346 at 7627), `fs.read` the text, or rejects for a file that is not there.
  const WORKER = 'C:/Users/me/.claude/agents/worker.md'
  on('fs.list', (_, e) => {
    if (e.path.replace(/\\/g, '/') !== 'C:/Users/me/.claude/agents') {
      throw new Error('ENOENT')
    }

    return { value: [{ name: 'worker.md', kind: 'file' as const, size: 60, mtimeMs: 0, isLink: false }] }
  })
  on('fs.read', (_, e) => {
    if (e.path.replace(/\\/g, '/') !== WORKER) {
      throw new Error('ENOENT')
    }

    return { value: '---\nname: worker\ndescription: Does it\ncolor: cyan\n---\n\nYou are the worker.\n' }
  })
  on('command.list', () => ({ value: [{ name: 'compact', description: '', source: 'builtin' as const }] }))
  on('prompt.submit', (_, e) => ({ text: e.text }))
  on('tool.call', { tool: 'Bash' }, (_, e) => ({ ref: 'r', text: '', result: { stdout: '', stderr: '', interrupted: false, backgroundTaskId: (e as { tool_use_id: string }).tool_use_id } }) as never)
  on('tool.call', { tool: 'Agent' }, () => ({ ref: 'r', text: '', result: { status: 'completed' } }) as never)
  on('agent.spawn', (_, e) => ({ model, agentId: `a-${e.tool_use_id}` }))
  on('turn.step', async function* () {
    return { turnId: 'u1', index: 0, answer: '', toolUses: [], stopReason: 'end_turn', usage: null } as never
  })
  on('turn.complete', () => ({ text: '' }))
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)

    return <Text>engine</Text>
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const draw = async (mount: Parameters<Raise['ui']['mount']>[0]) => {
    drawing = true
    const ui = (await $.ui.mount(mount)) as unknown as Drawn
    drawing = false

    for (const node of [...(await ui.findAll({ type: 'Text' })), ...(await ui.findAll({ type: 'Box' }))]) {
      colours.push(node.props.color, node.props.borderColor, node.props.backgroundColor)
      // The engine's dim is a colour too, its theme's `inactive`, drawn over any colour given (2.1.346, observed).
      colours.push(node.props.dimColor === true ? 'dimColor' : undefined)
    }

    await ui.unmount()
  }
  const terminal = { plugin: 'better-tui', surface: 'terminal' } as const

  await $.tool.call({ tool: 'Bash', tool_use_id: 'b1', command: 'sleep 120', run_in_background: true } as never)
  await $.turn.complete({ answer: 'done', durationMs: 4000, isAborted: false, turnId: 't1', reason: 'answer' })
  await draw({ ...terminal, component: 'TurnDuration', requestId: 'd1', props: { word: 'Brewed', durationMs: 4000, isExpanded: false } })

  await $.prompt.submit({ text: 'hello', wait: false, origin: { kind: 'composer' } })
  await draw({ ...terminal, component: 'UserMessage', requestId: 'm1', props: { text: 'hello', origin: { kind: 'composer' }, isExpanded: false } })
  await draw({ ...terminal, component: 'UserMessage', requestId: 'm2', props: { text: '/compact', origin: { kind: 'composer' }, isExpanded: false } })

  for (const isErrored of [false, true]) {
    await draw({ ...terminal, component: 'CommandOutput', requestId: 'c1', props: { command: 'review', args: 'ultra', text: 'done', isErrored } })
  }

  for (const state of [{ isRunning: true }, {}, { isErrored: true }, { isInterrupted: true }]) {
    const props = { tool_use_id: 't1', tool: 'Bash', input: { command: 'ls' }, isRunning: false, isErrored: false, isInterrupted: false, ...state }
    await draw({ ...terminal, component: 'ToolUse', requestId: 't1', props })
  }

  for (const m of MODELS) {
    model = m
    const id = `tu-${m}`
    await $.agent.spawn({ prompt: 'Do it', description: 'Do it', subagentType: 'worker', tool_use_id: id, background: false } as never)

    for (const effort of EFFORTS) {
      for await (const _ of $.turn.step({ turnId: 'u1', index: 0, model: m, effort, messageCount: 1, agentId: `a-${id}` })) {
        // the chunks are the engine's
      }

      for (const state of [{ isRunning: true }, { isRunning: false, isErrored: true }, { isRunning: false, isInterrupted: true }]) {
        const props = { tool_use_id: id, tool: 'Agent', input: { description: 'Do it', subagent_type: 'worker' }, isErrored: false, isInterrupted: false, ...state }
        await draw({ ...terminal, component: 'ToolUse', requestId: id, props })
      }
    }
  }

  await draw({ ...terminal, component: 'ToolUse', requestId: 'never', props: { tool_use_id: 'never', tool: 'Agent', input: {}, isRunning: true, isErrored: false, isInterrupted: false } })

  for (const hint of ['? for shortcuts · PR #66', 'PR #66 · 1 shell', '(shift+tab to cycle)']) {
    await draw({ ...terminal, component: 'PromptHint', requestId: 'h1', props: { isDraft: false, isWorking: false, hint }, viewport: { columns: 120, rows: 30 } })
  }

  // The welcome logo (#417), its props as the d.ts (2.1.352, `Welcome` at 15707) gives them.
  await draw({ ...terminal, component: 'Welcome', requestId: 'site:welcome', props: { version: '2.1.353', model: 'Opus 5.5', plan: 'Claude Ultra', cwd: 'C:\\dev', agent: null, isLive: true } })

  return colours
}

test('every colour a row draws is one of the palette', async ($, on) => {
  const ink = new Set(Object.values(palette(REFERENCE)))
  const drawn = (await everyRow($, on)).filter(c => c !== undefined)

  expect(drawn.length).toBeGreaterThan(100)
  expect([...new Set(drawn)].filter(c => !ink.has(c as string))).toEqual([])
  expect(drawn).toContain(palette(REFERENCE).chipCyan)
  expect(drawn).toContain(palette(REFERENCE).chipText)
})

// The counter is this file's copy of the module's: the harness loads the mod's hooks apart from the test's imports
// (a draw's conversions in the harness never reach it, tried 2026-12-14), so it shows what a draw asks for, the built
// palette, at the module's own seam; the test above shows every drawn colour is that palette's.
test("on the terminal background TERMINAL_BACKGROUND gives, every colour a row draws is that background's palette", async ($, on) => {
  const ink = new Set(Object.values(palette('#f6f5f3')))
  const drawn = (await everyRow($, on, { TERMINAL_BACKGROUND: '#F6F5F3' })).filter(c => c !== undefined)

  expect(drawn.length).toBeGreaterThan(100)
  expect([...new Set(drawn)].filter(c => !ink.has(c as string))).toEqual([])
  expect(drawn).toContain(palette('#f6f5f3').chipCyan)
  expect(drawn).toContain(palette('#f6f5f3').chipText)
})

for (const [name, env] of [['the reference background', {}], ['a light one', { TERMINAL_BACKGROUND: '#F6F5F3' }]] as const) {
  test(`no row reads or writes a file while it draws, on ${name}`, async ($, on) => {
    const files: string[] = []
    const drawn = await everyRow($, on, env, files)

    expect(drawn.length).toBeGreaterThan(100)
    // The session's start and the agent's spawn read the agent definitions; no draw does.
    expect(files.filter(call => call.startsWith('start ')).length).toBeGreaterThan(0)
    expect(files.filter(call => !call.startsWith('start '))).toEqual([])
  })
}

test('once the palette is built, asking for it again converts no colour; a background change builds again', () => {
  palette(REFERENCE)
  const before = conversions()

  for (let i = 0; i < 1000; i++) {
    palette(REFERENCE)
    palette('#0c0c0c')
  }

  expect(conversions() - before).toBe(0)

  palette('#002b36')
  expect(conversions() - before).toBeGreaterThan(0)
})

test('with NO_COLOR set, no row draws a colour', async ($, on) => {
  expect((await everyRow($, on, { NO_COLOR: '1' })).filter(c => c !== undefined)).toEqual([])
})

test("the background-tasks pill is the engine's cyan on #0C0C0C and reads at 4.5:1 or more on every background the tests name (#420)", () => {
  // The dark theme's `background` key, #00CCCC (PILL_COLOUR), drawn raw on a light terminal reads at about 1.8:1
  // (the scout's 2026-12-19 note: 1.83:1 on #F6F5F3, 1.91:1 on #FAFAFA); corrected as every word, it reads.
  expect(palette(REFERENCE).pill).toBe('#00cccc')

  for (const background of [...FABLE_ON, ...FABLE_MID_GREYS, ...OTHERS]) {
    const c = contrast(palette(background).pill, background)
    expect([background, c >= 4.5 ? 'reads' : c]).toEqual([background, 'reads'])
  }
})

test("on #0C0C0C the palette gives the dark theme's colours exactly, and the mod's own", () => {
  const p = palette('#0C0C0C')

  for (const [role, hex] of Object.entries(TODAY)) {
    expect([role, p[role as keyof typeof TODAY]]).toEqual([role, hex])
  }
})
