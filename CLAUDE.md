# claude-setup (this repo)

## What lives where
- The global layer, installed on every PC by `install.ps1`: root `settings.json` (the template), `skills/` (`chief-of-staff` among them), the better-tui mod in `mods/better-tui` (the status bar and the session cards), installed as `better-tui@rotemgrinhut` from this repo's marketplace (`.claude-plugin/marketplace.json`) and updated on every run, the saved workflows in `workflows/` (as `~/.claude/workflows/`), the designer plugin in `plugins/designer/` (the designer toolset: the designer, the design critic, the five `designer:` skills and Recraft in its `.mcp.json`, loaded only by the `designer` command), and `global/CLAUDE.md` as `~/.claude/CLAUDE.md`, the global rules (the team lead, plans, `gh`, outside text, the DevOps manifest, which `code-review`). It also clones the wiki, `Doofess/agent-wiki`, to `C:\dev\agent-wiki`. No hooks, MCP servers, language servers or agents at user level, and no plugins but better-tui and Matt Pocock's (both on at user scope) and the third-party designer plugins (installed at user scope, off there, on only through `~/.claude/designer-settings.json`), so Recraft starts only in a session that loads the designer plugin; `-Project` adds a lead settings file's plugins there too, off (recorded under `leadPlugins` in the state file), on only in that lead's sessions.
- This repo's own project config, never installed: its lead agent `.claude/agents/claude-setup.md`, which the `lead` command starts from the main checkout with `.claude/claude-setup-settings.json` (agent worktrees based on the lead's HEAD, three skill trims, the user-level `pre-merge-review` off while it overlaps the lead plugin's), the project plugin `setup` in `.claude/plugin/` (`setup:live-check` and `setup:setup-check`, which only the lead and its subagents load; not `claude-setup`, as `claude plugin validate` reserves names starting with `claude-`) and the install's copy of the lead plugin; the 10-agent roster in `.claude/agents/` and its hook scripts in `.claude/hooks/` (see Agents). There is no `.mcp.json`: no MCP server starts with a session.
- A plain `claude` here loads user level alone: no gate (`main`'s protection stays the barrier), no project skills, no worktree base; the global rules' Scope says what it does.
- The plugins claude-setup ships, in `plugins/`: `plugins/lead`, the lead plugin, the one source of `pre-merge-review`, with the merge gate as the plugin's own hook (`hooks/hooks.json`); and `plugins/designer`, the designer plugin, above.
- Matt's per-repo setup: the Agent skills block below, `docs/agents/` and `GLOSSARY.md`. Use the glossary's terms.
- The DevOps manifest the global rules keep: `devops-manifest.toml` at the root, checked against `devops-manifest.schema.json` by `tests/test_devops_manifest.py`.

## Tools in this repo
- Web: WebSearch, and WebFetch through the `web-fetch` agent.
- Browser: only the `live-checker` agent has one, the Playwright MCP server written into its own file as `browser` (`@playwright/mcp` at a fixed version through `npx`, headless Edge, profile in memory, no sign-ins). It starts with that agent and stops with it; the lead has no browser tool, so dispatch `live-checker` for a web page or a rendered picture. The first start on a PC downloads it.
- Claude Code's own window is not a web page: `live-checker` screenshots it with the `setup:live-check` skill, never the browser.
- Microsoft's docs: only the `platform-scout` agent has the Microsoft Learn MCP server (remote, no install, no key), written into its own file.
- Skills: the template turns off the 13 skills no project uses (the three `artifact-*` ones among them, beside its `Artifact` tool denies, #302); the lead settings file's `skillOverrides` turns off three more, `built-in-browser` and `chrome-browser` (the browser here is the live checker's Playwright) and `claude-api`. Both levels' overrides apply, key by key (2.1.346), so never repeat a template key in the lead file; no override reaches a plugin skill. A skill takes its bare name (`docx`), except `anthropic-skills:deep-research`, which needs the qualified one (2.1.332). Check a change with `claude -p --disallowedTools Agent --permission-mode dontAsk --agent claude-setup --settings .claude/claude-setup-settings.json --plugin-dir .claude/plugin --plugin-dir plugins/lead "list your skill names"` from the checkout: the arguments `lead` passes, with the checkout's own lead plugin. Print mode leaves out the interactive-only skills, so check those in an interactive session.
- Matt Pocock's skills: the `mattpocock-skills@claude-plugins-official` plugin, which `install.ps1` installs and turns on at user scope on every PC, uninstalling his project-scope installs once that is done; `-Check`'s `Matt Pocock plugin` row fails while it is not on there. Call them by their qualified names (`/mattpocock-skills:to-spec`).

## Agent skills

### Issue tracker

GitHub Issues on `Doofess/claude-setup`, through `gh`; pull requests are not a request surface. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, each named after its role: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the root, and `docs/adr/` from the first ADR on. See `docs/agents/domain.md`.

### Ticket routing
<!-- Why: added for the roster, outside Matt's setup, which rewrites this block in place when re-run: keep this subsection. -->

Each ticket stays inside one builder's area, as the roster table under `## Agents` draws the areas, so one spawn builds it. Its title starts with that area ("Installer:", "better-tui:", "Docs:"). Slice vertically within an area; a slice that crosses areas becomes one ticket per area, each green at its own seams on the integration branch, joined by "Blocked by" edges.
- The slice's end-to-end check is an acceptance criterion of its last ticket, the one the others block, checked at that builder's seams.
- A code ticket's own doc lines stay in that ticket, with its builder.
- So does its new test module's seam line, under that builder's own `## Standing seams`.
- A file no builder owns goes where `NO_BUILDER` in `tests/test_roster.py` sends it, by the reason beside it.
- Research is no ticket: the lead does it or has it done (a scout for a Claude Code or Windows fact, an Explore agent for the codebase, WebSearch or the `web-fetch` agent for the web), and files what lasts in the wiki.

## Tests
- `python tests/run.py`: the tests `python -m unittest discover -s tests` finds, shared out to worker processes, by default the CPU count less six (at least one), so a run leaves six CPUs free; `-j` sets the count. One module: `python -m unittest tests.<module> -q`.
- The suite needs Python 3.11 or later (`tests/test_devops_manifest.py` reads TOML with `tomllib`), the floor `-Check`'s `Python version` row holds and `ruff.toml`'s target follows.
- `python tests/run.py --mod`: the mod suite's whole run, `claude plugin test` on each mod in `mods/` under the machine-wide lock a whole Python run takes, so the two never overlap (#345); each cycle, mod-dev runs `claude plugin test mods/better-tui` unlocked. Then `claude plugin validate --strict mods/better-tui` (it type-checks the mod; a type error or a manifest warning exits 1; its one plugin-directory warning, no icon, does not fail it).
- The marketplace (the repo root, `.claude-plugin/marketplace.json`), each plugin and the project plugin, by the same warning rule, with Bash: `for p in . plugins/*/ .claude/plugin/; do claude plugin validate --strict "$p" || exit 1; done`.
- Releases: every pull request that changes better-tui's shipped files (any file in `mods/better-tui/`, which the marketplace ships whole) raises its `version` in `mods/better-tui/.claude-plugin/plugin.json`, patch for a fix, minor for a feature, as users get a change only through a version bump (ADR 0003).

## Install
- Only from main, after merging: `pwsh -NoProfile -File install.ps1`. A worktree's install puts the branch's skills and rules on the PC.
- `install.ps1` must parse under Windows PowerShell 5.1. The tests check it under both engines (`ParseTest_powershell` and `ParseTest_pwsh` in `tests/test_install.py`).
- The first run on a PC does the one-time clean-slate reset (`cleanSlate` key in `~/.claude/claude-setup-state.json`); `-Check` never changes anything.

## Flow
The lead's section: "you" is the main session, never a subagent.
- Work in worktrees under `.claude/worktrees/`, open a PR, run the lead plugin's `lead:pre-merge-review` skill (one round: the built-in `/code-review high` and Matt's `/mattpocock-skills:code-review` together, the fixes recorded unreviewed), then `gh pr merge <PR url> --squash --delete-branch --match-head-commit <full headRefOid>` (the recorded head, so a commit pushed after the record cannot merge with it).
- The lead plugin's gate hook (`plugins/lead/hooks/hooks.json`, in the copy `lead` loads) refuses that merge until `gate.py record` holds the PR's head, reviewed or as fixes of a reviewed head. It reads every Bash, PowerShell and Monitor command (Monitor runs a shell command too, 2.1.332). It finds a merge anywhere in a command's text, quoted or as data, so write such text with the file tool: `gh pr merge`, and the same through `gh api` (the REST `repos/<owner>/<repo>/pulls/<n>/merge` endpoint, pinned by `-f sha=<head>` in the same call, and a GraphQL `mergePullRequest`, `enablePullRequestAutoMerge` or `enqueuePullRequest` with its `pullRequestId` written out in its own input, pinned by `expectedHeadOid` there). It runs the copy's own `gate.py` (`install.ps1` makes the copy) and needs `python` on PATH; without it the hook lets every command run.
- Leave the worktree directory before merging, or its removal fails.
- Each finding to fix goes back to the builder of the ticket whose change it touches, resumed with SendMessage, in its own worktree; if it cannot be resumed, or stops at its ticket loop's resume check, to a fresh builder of that area whose brief names its branch. Keep each builder worktree of the PR, a replacement's too, until the PR merges or closes unmerged, or its ticket is dropped; then remove it with `git worktree remove --force` (only when its `git status --porcelain` lists only untracked files) and its branch with `git branch -D` (the squash leaves it unmerged).
- Before you resume any stopped builder, whatever stopped it (a question, a report, a guard refusal, a budget stop, under `implement-spec` too), run `git worktree list`: the engine removes a worktree holding no commit, untracked file or edit, and a resume would then run in your own checkout (2.1.341). With no worktree left, post your answer on the issue as a dated comment, delete any branch the stopped builder left with `git branch -D` only when `git log --oneline <integration branch>..<branch>` prints nothing (else stop and ask the user), and send a fresh builder of that area whose brief points at that comment.
- What a builder reports as "needs a live check": when a worktree shows it (the better-tui mod: its status bar and session cards), send `live-checker` to the builder's worktree before the merger takes the branch; otherwise, after the PR merges and `install.ps1` runs from main, send `machine-checker` or `live-checker`. What the PR closes meanwhile: `docs/agents/issue-tracker.md`, "How work closes". A check that fails on the builder's worktree goes back as a review finding does (above); one that fails after the install goes to a fresh builder of that area on the same ticket, on a new integration branch cut from main; then the check runs again.

## Engine facts
- Binary: `$USERPROFILE/.local/share/claude/versions/<version>`, search it with `rg -a -b` (`-b` prints each match's byte offset).
- Mod API types: `$LOCALAPPDATA/Temp/claude/bundled-skills/<version>/*/plugin-authoring/types/claude-code.d.ts`.
- The `setup:live-check` skill does both, plus the demo-window capture.

## Agents
The lead's section: "you" is the main session, never a subagent.

The roster: 10 agents in `.claude/agents/`, each made for a job that recurs in this repo's history. Brief one with the ticket, the integration branch and pointers; its file already holds its area's commands, seams and pitfalls. `tests/test_roster.py` pins what follows.

| Agent | Model, effort | The lead uses it |
|---|---|---|
| `mod-dev` | Opus, high | for a ticket on `mods/better-tui`, the status bar among it, or its marketplace (`.claude-plugin/`) |
| `installer-dev` | Opus, high | for a ticket on `install.ps1`, the template (`settings.json`), `terminal/`, `clean_slate.py`, `shell_matrix.py` or the lint and package pins (`package.json`, `package-lock.json`, `biome.json`, `ruff.toml`) |
| `skill-writer` | Opus, high | for a ticket on a skill or its script (`skills/`, `.claude/`), a plugin (`plugins/`: the lead plugin `plugins/lead/`, the designer plugin `plugins/designer/`), a hook script, a saved workflow (`workflows/`), the suite runner (`tests/run.py`, `tests/test_runner.py`), `global/CLAUDE.md` or this file (`CLAUDE.md`) |
| `docs-writer` | Sonnet, medium | when the docs are the ticket (`README.md`, `docs/`: a rewrite, a restructure, pictures); a code ticket's own doc lines belong to its builder |
| `engine-scout` | Sonnet, medium | before a design leans on something Claude Code does, after an engine update, or when a mod or agent lever misbehaves |
| `platform-scout` | Sonnet, medium | before the installer leans on Windows Terminal, PowerShell, Git Bash, VS Code or winget behaviour, or when the two PCs differ |
| `live-checker` | Sonnet, medium | when a builder reports "needs a live check" (when and where: `## Flow`; one needing a project folder at a time, as `empty_scratch.py` empties all of `C:\dev\livecheck-scratch`), and for docs pictures |
| `machine-checker` | Sonnet, medium | after every install, for a pending live check (`## Flow`), after a merge that touches the installer, or when shells or PCs differ; it repairs only when the brief says "repair" |
| `test-runner` | Haiku, low | for a suite's result when no builder or merger is already running it |
| `merger` | Sonnet, medium | each time a builder reports done and the live checks its worktree shows have passed (`## Flow`): it merges the branch into the integration branch, runs both suites, and pushes only when told |

- **Builders** (the first four) run in a worktree of their own, fresh per ticket: one ticket, one spawn, but for the replacements `## Flow` names. `worktree.baseRef: "head"` in the lead settings file starts that worktree at your HEAD (without it, at the default branch; 2.1.332), and each builder still checks its base first. The three code builders preload Matt's `tdd` and test at their file's standing seams or at seams the brief or ticket names; a seam outside them comes back to you to agree with the user. They commit, merge the integration tip and report; they never push.
- **Scouts** change nothing. Their one file tool, Write, reaches only `C:\dev\agent-wiki\shared\notes\claude-code\` (`engine-scout`) or `...\notes\windows\` (`platform-scout`), and their git and gh calls are read-only, but for git writes in a probe's scratch repo under the temp folder (see `git_guard.py scout` in Guards). Their shells write only scratch files in their own scratchpad subfolder (and engine-scout a probe's dev-mods copy), never the repo or the wiki: their instructions say so, and no guard enforces it. You file the durable parts in the wiki and commit.
- **The merger** works in your checkout, where the integration branch is checked out, so run one merger at a time and keep the tree clean while it runs.
- **The merger and the three verifiers** load neither CLAUDE.md file nor the auto-memory index (`omitClaudeMd`, 2.1.332): their file and preloads carry their job, so a rule they need beyond those goes in the brief.
- An agent's own hooks and MCP servers load only when the repo folder is trusted on that PC.
- **The lead agent**, `claude-setup`, sits outside the roster: the main session `lead` starts, never a subagent, and the one agent file with the Agent tool. It carries no guard, as you push and write to GitHub, behind the gate.
- No roster agent can spawn agents, and none has memory of its own: the wiki is the memory. A shell can still start a `claude` session, which carries none of the agent's guards, so each one the roster documents runs in `dontAsk` (the engine-scout's probes, a `capture.ps1` demo with a prompt, an agent, the designer's launch or a lead launch whose agent has an `initialPrompt`, the skill-name check); what `dontAsk` refuses, and the Agent call it let run, is in the live-probe step of `.claude/agents/engine-scout.md`. Each drops the Agent tool but a `capture.ps1 -Tools` demo, whose tools reach only its scratch folder (the live-check skill). A demo with none of these runs no turn and stays in bypass.

### Guards
Each is a script in `.claude/hooks/` wired in the agent's own file, with its reason beside it there and here. They read command text, as the gate does, and they fail closed: a guard turns its own error into a refusal, and `onFailure: block` on each refuses the call when the guard cannot run at all (no python, a syntax error), which would otherwise let it through (2.1.332, observed in agent frontmatter on 2026-11-30). The pre-merge gate stays fail-open, as above, so a PC without it installed is not blocked. `tests/test_agent_hooks.py` covers them. Before you change one, read its reason.

What a guard promises, decided by the user on 2026-11-29: it catches honest mistakes and plausible wrong commands, including the obvious workaround after a refusal (`gh api` instead of `gh pr`). It is not a security boundary. A command written to slip past it is out of scope, and a review should judge the guards against this promise. Running git or gh through a locator subshell or a property of one (`$(which git) push`, `$(command -v gh) pr merge`, `& (Get-Command git).Source push`) is such a crafted spelling, by the user's ruling of 2026-11-30, for the guards and the gate alike. The hard barrier is on GitHub: `main` is protected (pull requests only, no force-push, no deletion, admins included), so nothing unreviewed lands on it whatever an agent types.

| Script | On | It does | Why |
|---|---|---|---|
| `check_edit.py` | the three code builders and the merger, after each Edit or Write | hands back a `.ps1` that Windows PowerShell 5.1 cannot parse, ruff findings in a `.py`, Biome errors in the mod's `.ts` and `.tsx`; silent when the tool is missing | the agent hears of a finding on the edit that caused it, a merger's conflict resolution included, not at review; no suite lints |
| `git_guard.py builder` | every builder's shells | refuses every push (`send-pack`, `http-push`, `subtree push` and `lfs push` included), every gh call but a read, and every `gh api graphql` | a builder's branch reaches the remote only through the merger, so nothing unreviewed is published |
| `git_guard.py merger` | the merger's shell | allows only `git push [-u] origin <plain branch>` (no refspec, forced push or remote delete); refuses a move to main (checkout or switch to it, `-` or `@{-N}`, `rebase <upstream> main`), any ref write to main, a history change wherever git acts on main (`subtree add/pull/merge`, `subtree split --rejoin`, a `notes` write and `stash pop` included), every `git worktree` call but `list`, a branch delete (`branch -d/-D`), every `update-ref` of a ref under `refs/heads/` (in any case), every gh call but a read, the PR-merge command included, and every `gh api graphql` | main changes only through a reviewed pull request, and a forced push can destroy another agent's commits; a review fix resumes the builder in its worktree on its branch, which the lead removes (`## Flow`) |
| `notes_guard.py` | the scouts' Write | refuses a path outside the scout's notes folder | a scout is read-only; Write exists only for its notes |
| `git_guard.py scout` | the shells of the two scouts and the three verifiers (live-checker, machine-checker, test-runner) | allows only known git and `gh` reads, plus a `git fetch` that writes no local ref: no commit, push or other git-state write, no `gh` write. The one exception is a probe's scratch repo: `git init` of a folder under the temp folder, and git writes where git acts on a repo and work tree there (git is asked which), but never a push, a clone, a `-c` option, a `--global` config write or a config write that points git elsewhere (`core.worktree`, `core.hooksPath`); the verifiers share it with the scouts through the profile. A `gh api graphql` query passes only written out in single quotes, with no mutation. A git or gh word anywhere, in any case, counts as a call, a search's pattern too, so search for it as `g[i]t` / `g[h]`; only a quoted path a locator looks up in a statement of its own (`which "C:/Program Files/Git/cmd/git.exe"`, not inside `$(...)`) is data | they change nothing; only the lead commits, in the wiki and in the repo. A probe's fixture (a repo to test git against) lives in the temp folder, never in a checkout, a worktree or the wiki clone |

No guard refuses a process stop since #286; it is an instruction in every roster agent's file instead. An agent stops only processes it started itself, by their PID, and a live-check demo only through `stop-demo.ps1` with its literal token. It never stops `claude.exe`, `WindowsTerminal.exe`, OpenConsole or conhost, and never uses a port killer (`kill-port`, `fkill`): Windows Terminal hosts every window and the user's own session is a `claude.exe`.

The edit check needs ruff on PATH and Biome in a checkout's `node_modules` (the worktree's, yours or the main one's); `install.ps1` puts both on every PC, and where one is missing that check is silent.
