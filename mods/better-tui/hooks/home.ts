import type { EngineInterface } from 'claude-code'

/**
 * The person's home folder and Claude Code's config folder, as the mod reads files under them: home is
 * `USERPROFILE` (Windows), else `HOME`; the config folder is `CLAUDE_CONFIG_DIR`, else `.claude` in the home folder,
 * as Claude Code finds it. Each is `''` where nothing says it (an unset or refused env read counts as unset), so a
 * caller reads no file under it.
 */
export async function folders($: EngineInterface): Promise<{ home: string; config: string }> {
  const home = (await $.env.get('USERPROFILE').catch(() => undefined)) || (await $.env.get('HOME').catch(() => undefined)) || ''
  const config = (await $.env.get('CLAUDE_CONFIG_DIR').catch(() => undefined)) || (home === '' ? '' : `${home}/.claude`)

  return { home, config }
}

/**
 * NO_COLOR (no-color.org): set and not empty, the mod draws no colour and writes no theme. A refused read counts as
 * unset.
 */
export async function noColourIn($: EngineInterface): Promise<boolean> {
  return ((await $.env.get('NO_COLOR').catch(() => undefined)) ?? '') !== ''
}
