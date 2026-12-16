/**
 * The agent definitions the better-tui mod reads for an agent's colour (#331): the engine gives a mod no agent
 * colour (Claude Code 2.1.346: no `color` on AgentInfo, an AgentRow's props or agent.spawn; agent-wiki
 * shared/notes/claude-code/2026-12-14-agent-color-frontmatter.md), so the mod reads the `color:` the definition's
 * frontmatter sets.
 *
 * An agent type is the `name:` its definition gives, found in the project's `.claude/agents` folder, then the user's
 * (`CLAUDE_CONFIG_DIR`, else `~/.claude`), as Claude Code ranks them; a plugin's (`<plugin>:<name>`, each folder on the
 * way between joined by `:` too) is `agents/<name>.md` under the plugin's root, which the `plugin.register` event names.
 * A type is looked up once and kept, and a folder listed and its definitions read once, so a draw reads no file.
 */
import type { EngineInterface } from 'claude-code'

import { AGENT_COLOURS, type AgentColour } from './colour'
import { folders } from './home'

/** How many agent types' colours the mod keeps, and how many definitions it reads in one folder, at most. */
const KEPT = 1000

/**
 * The `name:` and `color:` an agent definition's frontmatter (YAML between `---` lines at its top) sets, as plain
 * values, quoted or not; a colour that is not one of Claude Code's eight is none.
 */
function frontmatter(text: string): { name?: string; colour?: AgentColour } {
  const lines = text.replace(/^﻿/, '').split(/\r?\n/)

  if (lines[0]?.trim() !== '---') {
    return {}
  }

  const end = lines.findIndex((line, i) => i > 0 && line.trim() === '---')
  const fields = new Map<string, string>()

  for (const line of lines.slice(1, end < 0 ? 1 : end)) {
    const field = /^([A-Za-z_][\w-]*):(.*)$/.exec(line)

    if (field !== null && !fields.has(field[1] as string)) {
      const raw = (field[2] as string).trim()
      const quoted = /^(["'])(.*)\1$/.exec(raw)
      fields.set(field[1] as string, quoted === null ? raw.replace(/\s+#.*$/, '') : (quoted[2] as string))
    }
  }

  const name = fields.get('name')
  const colour = (AGENT_COLOURS as readonly string[]).find(c => c === fields.get('color')) as AgentColour | undefined

  return { ...(name ? { name } : {}), ...(colour === undefined ? {} : { colour }) }
}

/** Adds `key` to `map`, dropping the oldest entry past `cap`. */
function keep<V>(map: Map<string, V>, key: string, value: V, cap = KEPT): V {
  map.set(key, value)

  for (const old of map.keys()) {
    if (map.size <= cap) {
      break
    }

    map.delete(old)
  }

  return value
}

/**
 * What the mod knows of agent definitions in one session: the plugin roots (`plugin.register`), each folder's
 * definitions by type, and each type's colour once looked up. A hot reload starts it over.
 */
export type Definitions = {
  roots: Map<string, string>
  folders: Map<string, Promise<Map<string, AgentColour | undefined>>>
  colours: Map<string, Promise<AgentColour | undefined>>
  /** The types ever looked up this session, the newest LOOKED: one dropped from `colours` is still here. */
  looked: Map<string, true>
}

/**
 * How many looked-up types the mod remembers having looked up: ten times those whose colour it keeps, so a refill of a
 * dropped type is known for one (`lookedUpBefore`) far past what a screen holds.
 */
const LOOKED = 10 * KEPT

export const definitions = (): Definitions => ({ roots: new Map(), folders: new Map(), colours: new Map(), looked: new Map() })

/** A plugin the engine loads: its agents' definitions are under `root`. */
export function addPlugin(defs: Definitions, name: string, root: string): void {
  defs.roots.set(name, root.replace(/\\/g, '/'))
}

/** Each definition in `folder` by the name its frontmatter gives (else its file's), the first file of a name winning. */
async function readFolder($: EngineInterface, folder: string): Promise<Map<string, AgentColour | undefined>> {
  const found = new Map<string, AgentColour | undefined>()
  const entries = await $.fs.list(folder).catch(() => [])
  const md = entries.filter(entry => entry.kind !== 'dir' && entry.name.toLowerCase().endsWith('.md')).slice(0, KEPT)

  for (const entry of md) {
    const text = await $.fs.read(`${folder}/${entry.name}`).catch(() => undefined)
    const { name, colour } = text === undefined ? {} : frontmatter(text)
    const type = name ?? entry.name.slice(0, -'.md'.length)

    if (!found.has(type)) {
      found.set(type, colour)
    }
  }

  return found
}

async function lookUp($: EngineInterface, defs: Definitions, type: string): Promise<AgentColour | undefined> {
  const [plugin, ...rest] = type.split(':')

  if (rest.length > 0) {
    const root = defs.roots.get(plugin as string)
    const text = root === undefined ? undefined : await $.fs.read(`${root}/agents/${rest.join('/')}.md`).catch(() => undefined)

    return text === undefined ? undefined : frontmatter(text).colour
  }

  const project = await $.session.root().catch(() => '')
  const { config } = await folders($)

  for (const path of [project === '' ? '' : `${project}/.claude/agents`, config === '' ? '' : `${config}/agents`]) {
    const folder = path.replace(/\\/g, '/')

    if (folder !== '') {
      const found = await (defs.folders.get(folder) ?? keep(defs.folders, folder, readFolder($, folder)))

      if (found.has(type)) {
        return found.get(type)
      }
    }
  }

  return undefined
}

/**
 * The lookup kept for agent `type` (by `colourOf`, at its spawn or after a row's draw), with no file read: undefined
 * where none is kept (never looked up, or dropped past KEPT), so a draw, which reads no file (#353), draws no chip then.
 */
export function keptColour(defs: Definitions, type: string): Promise<AgentColour | undefined> | undefined {
  return defs.colours.get(type)
}

/** Whether agent `type` was looked up before this session (its colour since dropped, perhaps), with no file read. */
export const lookedUpBefore = (defs: Definitions, type: string): boolean => defs.looked.has(type)

/** The colour the definition of agent `type` sets, or undefined for none: looked up once per type, then kept. */
export function colourOf($: EngineInterface, defs: Definitions, type: string): Promise<AgentColour | undefined> {
  const kept = defs.colours.get(type)

  if (kept !== undefined) {
    return kept
  }

  keep(defs.looked, type, true, LOOKED)
  return keep(defs.colours, type, lookUp($, defs, type).catch(() => undefined))
}
