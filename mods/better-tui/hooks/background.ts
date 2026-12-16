/**
 * Background resolution: the terminal background the mod's colours are worked out from (#317, "Background
 * resolution"), found at the session's start from, in order, TERMINAL_BACKGROUND, Windows Terminal's settings and
 * Claude Code's theme. Each step is a pure helper here; the hooks module reads the env and the files.
 */

import { REFERENCE } from './colour'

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
  /** The fallback from Claude Code's theme (themeBackground). */
  fallback: string
}

/**
 * The terminal background, in #317's order: TERMINAL_BACKGROUND; then, unless TERM_PROGRAM is set, the colour
 * Terminal's settings files give WT_PROFILE_ID's profile (profileValue); then the fallback.
 */
export function resolveBackground(sources: BackgroundSources): string {
  const own = envBackground(sources.env)

  if (own !== undefined) {
    return own
  }

  const { profileId } = sources
  const read = (sources.termProgram ?? '') === '' && profileId !== undefined && profileId !== ''

  return (read ? profileValue(sources.terminal, profileId, backgroundOf) : undefined) ?? sources.fallback
}

/** A profile as Windows Terminal's settings.json gives it: the file's settings, its own entry and profiles.defaults. */
export type ProfileLayers = { settings: unknown; profile: Json; defaults: Json; fragment: boolean }

/**
 * A value Windows Terminal draws the profile `profileId` (WT_PROFILE_ID) with, from the texts of its settings files
 * (terminalSettings, undefined where one is unreadable), each file's worked out by `value` from the profile's layers
 * (null where the file cannot say). Where a file lists the profile, those that do decide; where none does (the profile
 * a tab opened for a bare command line runs as), the tab is drawn from profiles.defaults, so each file read speaks
 * for its defaults alone. Undefined where the files that speak give different values (Stable and Preview share
 * generated profiles' GUIDs) or none says.
 */
export function profileValue(texts: readonly (string | undefined)[], profileId: string, value: (at: ProfileLayers) => string | null | undefined): string | undefined {
  const listed = new Set<string>()
  const unlisted = new Set<string>()
  let holds = false

  for (const text of texts) {
    const layers = text === undefined ? undefined : terminalLayers(text)

    if (layers === undefined) {
      continue
    }

    const profile = entryOf(layers.list, profileId)
    const { settings, defaults } = layers

    holds ||= profile !== undefined
    const found = value({ settings, profile: profile ?? {}, defaults, fragment: profile !== undefined && isFragment(profile) })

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

/**
 * The file of a custom theme the setting `theme` names: `custom:<name>`, the user's, in the config folder's `themes`.
 * Undefined for any other, a plugin's `custom:<plugin>:<name>` among them: the mod ships no themes (#339) and knows no
 * other plugin's folder.
 */
export function themeFile(theme: string | undefined, configDir: string): string | undefined {
  const parts = theme?.split(':') ?? []

  if (parts.length !== 2 || parts[0] !== 'custom' || parts[1] === '' || /[\\/]/.test(parts[1] ?? '')) {
    return undefined
  }

  return `${configDir}/themes/${parts[1]}.json`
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

/**
 * The profile `profileId` (WT_PROFILE_ID) in the text of Windows Terminal's settings.json, with the file's settings and
 * its profiles.defaults: null where the file does not hold it, undefined where the text cannot be read as settings text
 * at all (JSON with comments and trailing commas). `fragment`: the profile is a fragment's (its `source` an app's, not
 * one of Terminal's own generators, `Windows.Terminal.*`), which may take what this file does not set from the
 * fragment's own file, which is not read.
 */
function terminalProfile(text: string, profileId: string): ProfileLayers | null | undefined {
  const layers = terminalLayers(text)

  if (layers === undefined) {
    return undefined
  }

  const { settings, list, defaults } = layers
  const profile = entryOf(list, profileId)

  return profile === undefined ? null : { settings, profile, defaults, fragment: isFragment(profile) }
}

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
 * settings.json: `#rrggbb`, null where the file does not say, undefined where the text cannot be read as settings
 * text at all (JSON with comments and trailing commas).
 */
export function terminalBackground(text: string, profileId: string): string | null | undefined {
  const found = terminalProfile(text, profileId)

  return found === undefined || found === null ? found : backgroundOf(found)
}

/** The background a profile's layers give it: `#rrggbb`, or null where they do not say. */
function backgroundOf({ settings, profile, defaults, fragment }: ProfileLayers): string | null {
  // A scheme by name: the file's own, else one Terminal bundles.
  const schemes = isObject(settings) && Array.isArray(settings.schemes) ? settings.schemes.filter(isObject) : []
  const scheme = (name: unknown) =>
    schemes.find(s => s.name === name)?.background ?? (typeof name === 'string' && Object.hasOwn(BUNDLED, name) ? BUNDLED[name] : undefined)

  // A fragment's profile that sets no colour in this file may take its colours from the fragment's file.
  if (fragment && profile.background === undefined && profile.colorScheme === undefined) {
    return null
  }

  // A layer's background: its colour, null where it is not one the mod reads, undefined where it sets none.
  const background = (at: Json) => (at.background === undefined ? undefined : (hexIn(at.background) ?? null))
  // A layer's scheme: its background, null for a pair that follows Windows' light or dark mode (or any other form but
  // a name), undefined where it names none or one that matches nothing, which moves on down the list.
  const named = (at: Json) =>
    at.colorScheme === undefined ? undefined : typeof at.colorScheme === 'string' ? hexIn(scheme(at.colorScheme)) : null

  // Terminal resolves `background` and `colorScheme` each from the profile, then profiles.defaults, and draws any
  // background over any scheme (TerminalSettings.cpp's _ApplyAppearanceSettings): so the profile's background, the
  // defaults', the profile's scheme, the defaults', then Terminal's default scheme, Campbell.
  for (const found of [background(profile), background(defaults), named(profile), named(defaults)]) {
    if (found !== undefined) {
      return found
    }
  }

  return BUNDLED.Campbell as string
}
