# claude-setup

My Claude Code setup. A lead session runs each project like a team lead: it agrees the plan with you, hands the building to a roster of specialist agents and keeps a wiki of what they found.

**The problem.** One long session drags every workflow, tool and debug log through every turn. The context fills up, and the rules that matter get lost among the ones that don't.

**The fix.** Split the work the way a team of developers does. Each session loads only what its job uses.

## How it works

- **A Lead Session orchestrates.** Type `lead` in a project and its lead agent starts. It grills the ask, plans, briefs the agents and relays what comes back. It leaves the building to others.
- **A Roster does the work.** Each agent is made for one kind of work, like a developer in a team. It loads only what its own file declares: tools, model and effort, skills, its own MCP server, its guards.
- **Matt Pocock's skills drive the workflow.** `grilling` first: nothing is built until you and the agent share the same understanding. Then `to-spec`, `to-tickets`, `tdd` and `code-review` carry the work from spec to merge.
- **Each project bundles its setup into a plugin.** The project's skills live in `.claude/plugin` in its own repo, beside its lead agent and roster. Only that project's lead and its agents load them. A plain `claude` does not load the plugin.

## Build a Roster for any project

1. **Start from the project's history.** Make an agent for each job that recurs there. No agent for a job that came up once.
2. **Split by kind of work.** Builders write the code. Scouts find facts before a design leans on them. Verifiers run it, look at it and report. A merger brings a finished branch in.
3. **Draw the areas.** Each builder owns one part of the codebase. A ticket stays inside one area, so one builder builds it.
4. **Give each agent only its own capabilities.** Its file declares its tools, its preloaded skills and its guards. An MCP server goes to the one agent that needs it.
5. **Match model and effort to the job.** A strong model at high effort for the hard building. A small one at low effort for running the tests.
6. **Put the know-how in the agent's file.** Its commands, seams and pitfalls live there, so a brief only names the ticket and points at files.

claude-setup's own Roster is the worked example: three builders, two scouts, three verifiers and a merger. Its table is in `CLAUDE.md`, under `## Agents`.

## What it gives you

- **Focused Context.** Grep dumps, stack traces and failed test runs stay in the agent's window. The lead gets the outcome back, so its context fills slowly and early decisions survive.
- **On-Demand Loading.** At user level there are no hooks, MCP servers, language servers or agents. An agent's MCP server starts with that agent and stops with it.
- **Usage Optimization.** Model and effort follow the job: Opus at `high` for the two code builders, Haiku at `low` for the test runner. A skill that is not loaded costs nothing.
- **Parallel Work.** Three to four agents run at once when the work splits. Each builder works in its own worktree, fresh per ticket.
- **Least Privilege.** Builders cannot push. The merger cannot touch `main`. Scouts are read-only. A guard that cannot run refuses the call.
- **Fresh Eyes.** Three verifiers and a pre-merge review check what the builders made, with none of the builder's trial and error in their context.

Note: this pays off on multi-step work, at the cost of a slower start and a lead that must brief well. A lookup or a one-line doc fix the lead still does itself.

## Install

I built this for my own PCs. Clone it and adapt it.

`install.py` sets up a PC on Windows, macOS, Ubuntu or Debian: the global rules, the skills, Matt Pocock's plugin, the `lead` command with the lead plugin, and the wiki's clone. By choice it adds better-tui (a status bar and session cards) and a synced folder for memory and keybindings. It sets no font, colour theme or status line.

To set up a PC, point an agent at [SETUP.md](SETUP.md). Git, Python 3.11 or later and Claude Code must be there first.

Update and check:

```
git pull
python install.py            # python3 on macOS and Linux
python install.py --check    # changes nothing
```

Note: `install.ps1` is the older installer, for Windows only. It stays on a Windows PC that it set up, until `install.py` first runs there.

## Status

- In daily use on Windows, under `install.ps1`. `install.py` is new, and with it the setup on macOS and Linux.
- CI installs the setup for real on Windows, macOS and Ubuntu, on every pull request. Debian has not been run.
- Windows only for now: the terminal setup and the live checker's browser.
- Another Linux is not supported. The setup has no releases.

## Docs

- [SETUP.md](SETUP.md): the guide an agent follows to set up a PC.
- [docs/manual.md](docs/manual.md): daily use, [lead agents](docs/manual.md#lead-agents) and [the roster](docs/manual.md#the-roster). Its setup section describes `install.ps1`.
- `CLAUDE.md`: what lives where in this repo, and its tests.

## License

MIT. See [LICENSE](LICENSE).
