/**
 * Background resolution: the terminal background the mod's colours are worked out from (#317, "Background
 * resolution"), found at the session's start from, in order, TERMINAL_BACKGROUND, Windows Terminal's settings and
 * Claude Code's theme. Each step is a pure helper here; the hooks module reads the env and the files.
 */

import { type Kind, REFERENCE } from './colour'

/** What the resolution reads: the env's values, the text of each of Terminal's settings files, and the fallback. */
export type BackgroundSources = {
  /** TERMINAL_BACKGROUND. */
  env?: string
  /** TERM_PROGRAM: set and not empty, the window is not the Terminal profile's own (VS Code's terminal, ssh). */
  termProgram?: string
  /** WT_PROFILE_ID, which Windows Terminal sets. */
  profileId?: string
  /** The text of each of Terminal's settings files, in order (terminalSettings), undefined where one is unreadable. */
  terminal: readonly (string | undefined)[]
  /** The text of each of Terminal's fragment files (fragmentFolders), undefined where one is unreadable. */
  fragments?: readonly (string | undefined)[]
  /** The fallback from Claude Code's theme (themeBackground). */
  fallback: string
}

/**
 * The terminal background, in #317's order: TERMINAL_BACKGROUND; then, unless TERM_PROGRAM is set, the colour
 * Terminal's settings files give WT_PROFILE_ID's profile (profileValue); then the fallback.
 */
export function resolveBackground(sources: BackgroundSources): string {
  return readBackground(sources) ?? sources.fallback
}

/**
 * The terminal background as read, before any fallback: TERMINAL_BACKGROUND, then, unless TERM_PROGRAM is set, the
 * colour Terminal's settings files give WT_PROFILE_ID's profile; undefined where neither says (the session falls back).
 */
export function readBackground(sources: Omit<BackgroundSources, 'fallback'>): string | undefined {
  const own = envBackground(sources.env)

  if (own !== undefined) {
    return own
  }

  const { profileId } = sources
  const read = (sources.termProgram ?? '') === '' && profileId !== undefined && profileId !== ''

  return read ? profileValue(sources.terminal, profileId, backgroundOf, sources.fragments) : undefined
}

/**
 * A profile as Windows Terminal layers it, setting by setting (microsoft/terminal v1.25.3131.0,
 * CascadiaSettingsSerialization.cpp's FinalizeLayering: agent-wiki shared/notes/windows/2026-12-16-wt-profile-layering.md).
 * `layers`, most important first: the profile's own entry in settings.json, profiles.defaults, the fragments'
 * `updates` aimed at it, the fragment's own profile; below them Terminal's own defaults. `complete`: false where the
 * profile is a fragment's whose own profile was not found (a packaged app's, or none read), so a setting no layer
 * here sets may be the fragment's. `schemes`: the settings file's, then the fragments'.
 */
export type ProfileLayers = { layers: readonly Json[]; complete: boolean; schemes: readonly Json[] }

/**
 * A value Windows Terminal draws the profile `profileId` (WT_PROFILE_ID) with, from the texts of its settings files
 * (terminalSettings) and fragment files (fragmentFolders), undefined where one is unreadable: each settings file's
 * worked out by `value` from the profile's layers (null where they cannot say). Where a file lists the profile, those
 * that do decide; where none does (the profile a tab opened for a bare command line runs as, Terminal's Defaults
 * profile), it is profiles.defaults, so each file read speaks for its defaults alone. Undefined where the files that
 * speak give different values (Stable and Preview share generated profiles' GUIDs) or none says.
 */
export function profileValue(
  texts: readonly (string | undefined)[],
  profileId: string,
  value: (at: ProfileLayers) => string | null | undefined,
  fragmentTexts: readonly (string | undefined)[] = [],
): string | undefined {
  const listed = new Set<string>()
  const unlisted = new Set<string>()
  const fragments = fragmentLayers(fragmentTexts, profileId)
  let holds = false

  for (const text of texts) {
    const read = text === undefined ? undefined : terminalLayers(text)

    if (read === undefined) {
      continue
    }

    const profile = entryOf(read.list, profileId)
    const own = isObject(read.settings) && Array.isArray(read.settings.schemes) ? read.settings.schemes.filter(isObject) : []
    const schemes = [...own, ...fragments.schemes]
    const at: ProfileLayers =
      profile === undefined
        ? { layers: [read.defaults], complete: true, schemes }
        : {
            layers: [profile, read.defaults, ...fragments.updates, ...(fragments.own === undefined ? [] : [fragments.own])],
            complete: !isFragment(profile) || fragments.own !== undefined,
            schemes,
          }

    holds ||= profile !== undefined
    const found = value(at)

    if (typeof found === 'string') {
      ;(profile === undefined ? unlisted : listed).add(found)
    }
  }

  const values = holds ? listed : unlisted
  return values.size === 1 ? [...values][0] : undefined
}

/**
 * Windows Terminal's settings files under `localAppData` (%LOCALAPPDATA%), each read: Stable's and Preview's (each its
 * package's LocalState) and the unpackaged build's.
 */
export function terminalSettings(localAppData: string): string[] {
  return [
    `${localAppData}/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json`,
    `${localAppData}/Packages/Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe/LocalState/settings.json`,
    `${localAppData}/Microsoft/Windows Terminal/settings.json`,
  ]
}

/** Whether a part of a theme's setting names a file in one folder: not empty, no folder separator. */
const plainName = (part: string | undefined): part is string => part !== undefined && part !== '' && !/[\\/]/.test(part)

/**
 * The file of a custom theme the setting `theme` names: `custom:<name>`, the user's, in the config folder's `themes`;
 * `custom:<plugin>:<name>`, a plugin's, `themes/<name>.json` under the plugin's root (`roots`, by plugin name, as
 * `plugin.register` named them: agent-wiki shared/notes/claude-code/2026-12-06-mod-statusline-replacement-2.1.337.md,
 * section 7, observed). Undefined for any other: a plugin whose root the mod never learnt among them. The mod hears
 * `plugin.register` for every plugin with no hooks module of its own (a themes-only one), whatever its order, but not
 * for one with a hooks module ordered before the mod, and the engine replays none (2.1.353, observed: agent-wiki
 * shared/notes/claude-code/2026-12-20-plugin-register-themes-only-2.1.353.md, sections 1 and 2); whether a hot reload
 * of the mod hears them again, no probe shows, and no other API gives a theme's file or base (section 3). Only the
 * `themes/` folder is looked in: a plugin whose manifest's `themes` field names its files elsewhere (which stops
 * `themes/` loading, the same note) has its theme read from there by Claude Code alone.
 */
export function themeFile(theme: string | undefined, configDir: string, roots: ReadonlyMap<string, string> = new Map()): string | undefined {
  const [custom, name, slug, ...more] = theme?.split(':') ?? []

  if (custom !== 'custom' || !plainName(name) || more.length > 0) {
    return undefined
  }

  if (slug === undefined) {
    return `${configDir}/themes/${name}.json`
  }

  const root = roots.get(name)
  return root === undefined || !plainName(slug) ? undefined : `${root}/themes/${slug}.json`
}

/** The fallback for a light Claude Code theme: a light reference background (#317's). */
export const LIGHT_REFERENCE = '#f6f5f3'

/**
 * The fallback from Claude Code's theme setting, read at the session's start (`/theme` gives a mod no signal):
 * LIGHT_REFERENCE for a `light`-prefixed theme, or a custom theme whose file (its text, `file`) says `base: light` (or
 * another light base); REFERENCE for anything else, `auto` and unset included.
 */
export function themeBackground(theme: string | undefined, file?: string): string {
  const custom = theme?.startsWith('custom:') === true
  const read = file === undefined || !custom ? undefined : jsonc(file)
  const base = read !== undefined && isObject(read.value) ? read.value.base : undefined
  const light = custom ? typeof base === 'string' && base.startsWith('light') : (theme ?? '').startsWith('light')

  return light ? LIGHT_REFERENCE : REFERENCE
}

/**
 * The kind of the theme Claude Code draws, from the setting `theme` at the session's start (#415): dark for a
 * `dark`-prefixed one (`$.config.list` gives `dark` where no setting is written: 2.1.346, agent-wiki
 * shared/notes/claude-code/2026-12-13-mod-bg-colour-sources-2.1.346.md, section 4), light for a `light`-prefixed one,
 * and for a custom theme its file's `base` (`file`, its text). Undefined where it cannot say: `auto`, which follows the
 * terminal, a custom theme whose file is not read (a plugin's whose root the mod never learnt among them: themeFile),
 * any other value.
 */
export function themeKind(theme: string | undefined, file?: string): Kind | undefined {
  if (theme?.startsWith('custom:') !== true) {
    return theme?.startsWith('dark') ? 'dark' : theme?.startsWith('light') ? 'light' : undefined
  }

  const read = file === undefined ? undefined : jsonc(file)
  return read === undefined ? undefined : themeBackground(theme, file) === LIGHT_REFERENCE ? 'light' : 'dark'
}

/** TERMINAL_BACKGROUND as `#rrggbb` (lower case), from `#rrggbb` or `rrggbb` in any case; anything else is no value. */
export function envBackground(value: string | undefined): string | undefined {
  const match = /^#?([0-9a-f]{6})$/i.exec(value ?? '')

  return match === null ? undefined : `#${match[1]?.toLowerCase()}`
}

/**
 * The schemes Windows Terminal bundles and their backgrounds, as its defaults.json gives them (Terminal 1.25.3131.0):
 * a profile may name one that its settings file does not define.
 */
const BUNDLED: Readonly<Record<string, string>> = {
  Dimidium: '#141414',
  Ottosson: '#000000',
  Campbell: '#0c0c0c',
  'Campbell Powershell': '#012456',
  Vintage: '#000000',
  'One Half Dark': '#282c34',
  'One Half Light': '#fafafa',
  'Solarized Dark': '#002b36',
  'Solarized Light': '#fdf6e3',
  'Tango Dark': '#000000',
  'Tango Light': '#ffffff',
  'Dark+': '#1e1e1e',
  'VSCode Dark Modern': '#1f1f1f',
  'VSCode Light Modern': '#ffffff',
  CGA: '#000000',
  'IBM 5153': '#000000',
}

type Json = Record<string, unknown>

/**
 * JSON with comments (`//` to the line's end, `/* … *\/`) and trailing commas, as Terminal reads its settings, after
 * a leading UTF-8 byte order mark, which a file saved "with BOM" starts with (the d.ts does not say whether `$.fs.read`
 * drops it): `{ value }`, or undefined where the text is not that.
 */
export function jsonc(text: string): { value: unknown } | undefined {
  // A string is kept whole; a comment, and a comma with only space or comments before a closing bracket, go. The
  // matches run left to right, so a string's `//` or `,]` is inside the string's own match and stays.
  const plain = text.replace(/^\u{FEFF}/u, '').replace(JSONC, (_, string: string | undefined) => string ?? '')

  try {
    return { value: JSON.parse(plain) }
  } catch {
    return undefined
  }
}

const JSONC = /("(?:[^"\\\n]|\\.)*")|\/\/[^\n]*|\/\*[\s\S]*?\*\/|,(?=(?:\s|\/\/[^\n]*|\/\*[\s\S]*?\*\/)*[}\]])/g

const isObject = (value: unknown): value is Json => typeof value === 'object' && value !== null && !Array.isArray(value)

/** Whether a text reads as Windows Terminal's settings text: JSON with comments and trailing commas. */
export const isSettingsText = (text: string) => terminalLayers(text) !== undefined

/** The entry of the profile `profileId` in a settings file's list, its guid matched in any case. */
const entryOf = (list: unknown[], profileId: string) =>
  list.find((p): p is Json => isObject(p) && typeof p.guid === 'string' && p.guid.toLowerCase() === profileId.toLowerCase())

/** A fragment's profile: its `source` an app's, not one of Terminal's own generators (`Windows.Terminal.*`). */
const isFragment = (profile: Json) => typeof profile.source === 'string' && !profile.source.startsWith('Windows.Terminal.')

/**
 * The text of Windows Terminal's settings.json as settings: the whole, its profiles' list and profiles.defaults (`{}`
 * where it has none); undefined where the text cannot be read as settings text.
 */
function terminalLayers(text: string): { settings: unknown; list: unknown[]; defaults: Json } | undefined {
  const read = jsonc(text)

  if (read === undefined) {
    return undefined
  }

  const settings = read.value
  const profiles = isObject(settings) ? settings.profiles : undefined
  // `{ defaults, list }`, or the bare list Terminal's own defaults.json keeps.
  const list = Array.isArray(profiles) ? profiles : isObject(profiles) && Array.isArray(profiles.list) ? profiles.list : []
  const defaults = isObject(profiles) && isObject(profiles.defaults) ? profiles.defaults : {}

  return { settings, list, defaults }
}

/** A colour Terminal's settings give, as `#rrggbb` (lower case), or undefined. */
const hexIn = (value: unknown): string | undefined => (typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value) ? value.toLowerCase() : undefined)

/**
 * The background Windows Terminal draws the profile `profileId` (WT_PROFILE_ID) in, from the text of its
 * settings.json alone (no fragment read): `#rrggbb`, null where the file does not say (it does not hold the profile,
 * or a fragment's profile may take it from its fragment), undefined where the text cannot be read as settings text at
 * all (JSON with comments and trailing commas).
 */
export function terminalBackground(text: string, profileId: string): string | null | undefined {
  const read = terminalLayers(text)
  const profile = read === undefined ? undefined : entryOf(read.list, profileId)

  if (read === undefined || profile === undefined) {
    return read === undefined ? undefined : null
  }

  return profileValue([text], profileId, backgroundOf) ?? null
}

/**
 * The background a profile's layers give it: `#rrggbb`, or null where they do not say. Terminal resolves `background`
 * and `colorScheme` each down the layers, and draws any background over any scheme (TerminalSettings.cpp's
 * _ApplyAppearanceSettings): so the first layer's background, else the first layer's scheme, else Campbell.
 */
function backgroundOf({ layers, complete, schemes }: ProfileLayers): string | null {
  // A scheme by name: the settings file's, a fragment's, else one Terminal bundles.
  const scheme = (name: unknown) =>
    schemes.find(s => s.name === name)?.background ?? (typeof name === 'string' && Object.hasOwn(BUNDLED, name) ? BUNDLED[name] : undefined)
  // A layer's background: its colour, null where it is not one the mod reads, undefined where it sets none.
  const background = (at: Json) => (at.background === undefined ? undefined : (hexIn(at.background) ?? null))
  // A layer's scheme: its background, null for a pair that follows Windows' light or dark mode (or any other form but
  // a name), undefined where it names none or one that matches nothing, which moves on down the layers.
  const schemeOf = (at: Json) =>
    at.colorScheme === undefined ? undefined : typeof at.colorScheme === 'string' ? hexIn(scheme(at.colorScheme)) : null

  for (const found of layers.map(background)) {
    if (found !== undefined) {
      return found
    }
  }

  // A fragment not read may set a background, which any scheme gives way to.
  if (!complete) {
    return null
  }

  for (const found of layers.map(schemeOf)) {
    if (found !== undefined) {
      return found
    }
  }

  return BUNDLED.Campbell as string
}

/**
 * Windows Terminal's fragment folders: under `localAppData` (%LOCALAPPDATA%) and `programData` (%ProgramData%), each
 * an app's folder of JSON files (Learn's "JSON fragment extensions"). A packaged app's fragments are not among them.
 */
export function fragmentFolders(localAppData: string, programData: string): string[] {
  return [
    ...(localAppData === '' ? [] : [`${localAppData}/Microsoft/Windows Terminal/Fragments`]),
    ...(programData === '' ? [] : [`${programData}/Microsoft/Windows Terminal/Fragments`]),
  ]
}

/**
 * What the fragment files (their texts) give the profile `profileId`: the profiles whose `updates` aim at it, its own
 * profile (one whose `guid` is it), and every fragment's schemes.
 */
function fragmentLayers(texts: readonly (string | undefined)[], profileId: string): { updates: Json[]; own?: Json; schemes: Json[] } {
  const updates: Json[] = []
  const schemes: Json[] = []
  let own: Json | undefined
  const same = (guid: unknown) => typeof guid === 'string' && guid.toLowerCase() === profileId.toLowerCase()

  for (const text of texts) {
    const read = text === undefined ? undefined : terminalLayers(text)

    if (read === undefined) {
      continue
    }

    updates.push(...read.list.filter((p): p is Json => isObject(p) && same(p.updates)))
    own ??= read.list.find((p): p is Json => isObject(p) && same(p.guid))

    if (isObject(read.settings) && Array.isArray(read.settings.schemes)) {
      schemes.push(...read.settings.schemes.filter(isObject))
    }
  }

  return own === undefined ? { updates, schemes } : { updates, own, schemes }
}
