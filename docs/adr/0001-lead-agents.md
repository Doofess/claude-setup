# Lead agents replace project settings files

Status: accepted (2026-12-13)

A project's main session is its lead agent, started by the `lead` command as an agent file, a settings file (`.claude/<name>-settings.json`) and a project plugin (`.claude/plugin/`), instead of a `.claude/settings.json` every session in the project loads. The user's goal is focused context: each session loads only what its job uses, so a plain `claude` gets user level alone, and the designer's and each project's skills stay out of sessions that don't use them. claude-setup's shared lead skills (`pre-merge-review` and the gate) and the designer toolset ship the same way, as plugins loaded only by their launchers.

## Considered Options

- **Keep project settings files.** They already scope a project's tools to that project, but every session in it, plain ones included, loads them. Rejected for that.
- **Skill overrides off at user level, on in the launcher's settings file.** It hides skills but not agents, which stay listed in every session. Rejected for the designer toolset.

## Consequences

- A subagent can't take a settings file: it inherits the lead's session (env, hooks, plugins, skill overrides, the connectors switch) and adds only its own frontmatter. The roster stays in `.claude/agents/`, because agents carried by a plugin lose their hooks and MCP servers.
- A skill only the roster uses still shows in the lead's skill listing: no override hides a plugin skill from the main session while a subagent preloads it (2.1.346).
- A plain session in a project with a lead agent has no merge gate; `main`'s protection stays the hard barrier.
- `.claude/settings.local.json` stays for per-PC values (the advisor, shared memory), and lead settings files never set those keys, since a `--settings` file outranks it.
