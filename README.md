# claude-setup

My Claude Code setup for work that is too big for one session. You agree on the plan with a Lead Session. A Roster of specialist agents builds it, checks it and gets it merged.

**The problem.** By the afternoon, a long session has lost what you agreed on in the morning. It drags every tool, workflow and debug log through every turn, and the rules that matter drown in it.

**The fix.** Work like a team of developers. Each agent gets one job, loads only what that job needs, and hands its work to someone else to check.

An LLM is steel. Shape it into an axe and it's at its best cutting trees. This repo is how I shape it: a guard on every agent in the Roster, a gate before the merge, and an installer for Windows, macOS and Linux.

## How it works

1. **You and the Lead agree on the plan** (`grilling`). It questions you, round by round, until you both mean the same thing.
2. **The Lead splits the work into tickets** (`to-spec`, `to-tickets`). Each ticket fits one agent. When the work splits, three to four agents run at once.
3. **Builders build, test first** (`tdd`). Each one gets its own git worktree, so parallel agents stay out of each other's way.
4. **Someone else checks it** (`code-review`). Verifiers run it. Two code reviews read the pull request, and every finding is checked against the code.
5. **The Merge Gate has the last word.** It refuses the Lead's merge until a review is on record. Push one more commit, and it refuses again.

The skills in brackets are [Matt Pocock's](https://github.com/mattpocock/skills). They keep each agent's context focused, and you and the agent on the same page.

## What it has done

I build this repo with it. I make the design decisions, review the code the agents write, and write some of it by hand. The main decision: a session loads only what its job uses ([ADR 0001](docs/adr/0001-lead-agents.md)).

- **A new installer in about a day.** The old one was Windows only. The new one runs on Windows, macOS and Linux: 26 tickets, merged 25 hours after they were filed ([#546](https://github.com/Doofess/claude-setup/pull/546)).
- **Problems stopped before `main`.** In that pull request, review found that a program dropped in the wrong folder could run in place of the real one. Reviews have led to about 1,000 fixes, large and small, across 120 [merged pull requests](https://github.com/Doofess/claude-setup/pulls?q=is%3Apr+is%3Amerged).
- **Installed for real, on every pull request.** CI now does it on a throwaway Windows, macOS and Ubuntu machine. More than 2,000 tests cover the installers, the guards and the agents' files.

## What you get

- **Focused Context.** Stack traces, search dumps and failed test runs stay with the agent that made them. The Lead gets the result, and keeps its context for the plan.
- **The right model for each job.** Opus at high effort writes the code. A test run on its own goes to Haiku at low effort.
- **Small jobs stay light.** A plain `claude` starts with no guards, no MCP servers and no Roster. The browser starts with the one agent that uses it, and stops with it.
- **Mistakes stopped early.** Guards check an agent's commands before they run. Builders can't push. The merger can't touch `main`. If an agent's guard can't run, the command is refused.
- **A memory that lasts.** The Lead keeps a wiki of decisions, findings and lessons. Tomorrow's session picks up from there, on any of your PCs.
- **A team per project.** The Lead, the Roster and a plugin with the project's skills live in the project's own repo.

## When not to use it

A small fix doesn't need a team. The setup starts slower and needs a good brief. It earns that back on work with many steps.

The guards catch honest mistakes. They are not a security boundary.

## Install

I built this for my own PCs. Clone it, then make it yours. You need Git, Python 3.11 or later and Claude Code. [SETUP.md](SETUP.md) names the rest.

```
git clone https://github.com/Doofess/claude-setup
cd claude-setup
claude "Set up this PC with SETUP.md"
```

The agent asks for your choices, runs `install.py` and checks the result. It merges into your Claude Code settings, and backs up a file before it replaces it.

To update:

```
git pull
python install.py            # python3 on macOS and Linux
python install.py --check    # changes nothing
```

## Build a Roster for any project

1. **Start from the project's history.** Make an agent for each job that keeps coming back.
2. **Split by kind of work.** Builders write the code. Scouts find the facts first. Verifiers run it and report. A merger brings the branches together.
3. **Draw the areas.** Each builder owns one part of the codebase, so one ticket needs one builder.
4. **Give each agent only its own tools, skills, guards and model.**
5. **Put the know-how in the agent's file.** Its commands and pitfalls live there, so briefs stay short.

Then add the [lead agent](docs/manual.md#lead-agents) and type `lead` in the project. This repo's own Lead and nine agents are the worked example: [`.claude/agents`](.claude/agents).

## Status

- I use it daily on Windows. A full setup also passed on Ubuntu, in WSL. macOS is proven in CI only.
- Debian has not been run. No other Linux is supported.
- Windows only for now: the terminal setup, and the agent that screenshots windows and web pages.
- `install.ps1` is the older, Windows-only installer. It goes once both my PCs have moved.

## Docs

- [SETUP.md](SETUP.md): the guide your agent follows to set up a PC.
- [docs/manual.md](docs/manual.md): daily use, [lead agents](docs/manual.md#lead-agents) and [the roster](docs/manual.md#the-roster). Parts of it still describe `install.ps1`.

## License

MIT. See [LICENSE](LICENSE).
