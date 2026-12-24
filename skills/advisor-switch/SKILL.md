---
name: advisor-switch
description: Use when about to start large work, an implement-spec run or a multi-ticket batch (advisor on, Opus), when Opus at xhigh is stuck on a problem (advisor Fable), or when that work or problem is done (advisor off). Switches Claude Code's advisor for the current project only.
---

# Advisor, per project

The advisor is a second model the session (and every subagent, which inherits it) can consult before it reports
done. It costs an uncached read of the conversation on each call, so it is on only while the work needs it, and only
in this project: the setting lives in the project's `.claude/settings.local.json` (personal, kept out of git), never in
`~/.claude/settings.json`, where it would turn on in every session of every project.

## When

| Situation | Run |
|---|---|
| About to start large work: an `implement-spec` run, or a batch of several tickets for subagents | `opus` |
| Opus at `xhigh` is stuck on the same problem after real attempts | `fable` (its own weekly cap; ask the user for `/model fable` only if that is not enough) |
| The large work is finished, or the stuck problem is solved | `off` |
| Unsure what is set | `status` |

A single ticket, a question or a plan the lead runs itself does without it. Don't ask the user to type `/advisor`: it writes
the user-level file.

With other lead sessions running in the project, which share the setting, switch it when no other lead runs large
work; otherwise ask each one first, by the notice before an advisor switch in the `chief-of-staff` skill's
`lead-sessions.md`.

## How

```bash
python "<this skill's folder>/advisor.py" opus     # or fable, off, status
```

Where the PC has no `python`, run it with `python3`.

It switches the session's own top level (the git top level, or the folder outside git). In a project with a lead
agent, run it from the main checkout (any folder in it), where every lead session runs; in a worktree there it changes
nothing and names the main checkout. It prints one line, for example
`advisor: opus for C:\dev\my-project, from the next prompt`.

- The change is live from the next prompt, not the turn that makes it. On first use, confirm the advisor tool appeared.
- Other sessions open in the same project see it too; sessions in other projects do not.
- Switch it `off` when the work ends, in the same turn as the last task's report.
