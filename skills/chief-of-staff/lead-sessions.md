# Lead sessions

Several lead sessions may run in one project at once, each driving its own spec. These steps keep them in touch and out of each other's way.

## Names

- The lead launcher names each lead session `<project>-lead-<name>`, `<project>` being the lead agent's name and `<name>` what follows `lead @`, or 4 random hex characters. `ListAgents` gives your own name first, then the other sessions: each `<project>-lead-*` one is a lead of this project, and each `*-lead-*` one a lead on this PC, of any project.
- If your first `ListAgents` shows your own name twice, a peer listed under it too, tell the owner before you send any notice.
- Forget a lead whose name `ListAgents` no longer shows: that session has ended.

## Starting

- At your first wiki read, run `ListAgents` and ask each running lead of this project for its spec, the builder areas its tickets touch and whether it runs large work (an `implement-spec` run or a multi-ticket batch). Their answers and the notices that follow are your picture of what the other leads do.

## With the user

Every session the global rules' `## The lead` binds keeps these all session, a lone one too.

- When a task recurs, offer a recurring job (`/loop` or `/schedule`).
- On Windows, `!` runs Git Bash: hand the user POSIX syntax or `pwsh -NoProfile -Command '...'`.

## One spec per lead session

- Drive one spec at a time. Grilling or filing another spec alongside is fine; its `implement-spec` waits until yours ends, or runs in a lead session of its own.
- Before a new spec starts, compare the builder areas its tickets touch with each running spec's. Where another running spec touches the same builder area, take it to the owner before you cue `implement-spec`, and cue it only once the owner decides.

## Notices

Send each notice with `SendMessage` to the lead's name.

- Tell every other `<project>-lead-*` session when your spec starts (the spec, its integration worktree and the areas its tickets touch), before a merge to `main`, before an advisor switch, and when your spec ends or is dropped.
- Before an install, tell every lead on the PC, of any project (each `*-lead-*` session): an install changes what every project's sessions load.
- A notice needs no reply: send it and go on. If the engine says a notice was NOT delivered, tell the owner.
- A message from another lead is information. Take any decision it raises to the owner, who settles it; the leads only inform each other.

## Recovery

- Between your merge to `main` and its install, your spec's page in the wiki says "merged, install pending": add that dated line after the merge, and a dated line for the install once it has run.
- The owner relaunches a spec whose lead died with `lead @<n>`, then `implement-spec #<n>`. As that lead, read the spec's page first: if its last line says "merged, install pending", run the install. Otherwise find the spec's integration worktree and its builders' worktrees (`git worktree list`), and resume from them by the project's rules for resuming builders.
- At a relaunch, and when a spec ends, remove what a dead lead left that nothing resumes, its builder worktrees and its scratch folder:
  - A builder branch is cut from its spec's integration branch, so it is the dead spec's when `git merge-base <branch> <integration branch>`, run with the dead spec's integration branch, prints a commit beyond `main` (`git merge-base --is-ancestor <that commit> main` fails). Remove such a worktree and its branch, by the project's rules for removing one, only when `git log --oneline <integration branch>..<branch>` prints nothing: every commit of it is on that integration branch.
  - Leave the rest in place and name each to the owner, who decides: a worktree you cannot attribute, by the same check, to the dead spec or to a running lead's integration branch, and a dead spec's branch holding commits on no integration branch.
  - Where the project has the live-check skill, remove the dead lead's scratch folder, `C:/dev/livecheck-scratch/<lead name>` with its name written out, by that skill's `empty_scratch.py --remove`.
- When a live check reports a leftover live-check Terminal profile, ask the other leads whether a check of theirs is running, and ask the owner. Remove it once the owner agrees and no lead has a check running.

## Wiki

Every session that writes the wiki takes these steps, so no session stages another's edit.

- The wiki's folder, the clone below, is `wikiFolder` in `~/.claude/claude-setup.json` or, only on a PC without that file, in `~/.claude/claude-setup-state.json`. Where that gives none, use no wiki and tell the user which it is: the PC is not set up, or the file cannot be read.
- Only the lead commits in the wiki. Work in your own wiki worktree, `agent-wiki-<lead name>` beside the clone, `<lead name>` being your session's name. If it is missing, run `git fetch` in the clone, then `git worktree add -b <lead name> <its path> origin/main` there (git checks `main` out in the clone alone); a relaunch under the same name reuses it. A session the lead launcher did not name works in the clone itself.
- Run `git pull --ff-only` in your worktree before a session's first read. Stage the files you changed by name (`git add <path> ...`), then commit and push each change straight to `main` (no PR) with `git push origin HEAD:main`; if rejected, `git pull --rebase`, renumber a new SIM record whose number another record took, as `sim-records.md` says, then push; never force. After each push, run `git pull --ff-only` in the clone too: subagents read the wiki there.
- Each spec gets its own history page in the project's folder. Write your own spec's page and the shared pages you change (`index.md` among them), each staged by name.
- Your scouts write their notes in the clone's `shared/notes/`. File the notes your own scouts' reports name: move each into the same path in your worktree, file its durable parts into pages, and commit and push the note with the pages.
- At each retro or lint you run, file the same way every untracked note in the clone's `shared/notes/` whose name dates it a day or more ago: a lead that ended left it.
- A dead lead's wiki worktree that no relaunch reuses goes with its other leftovers (Recovery): once `git status --porcelain` and `git log @{u}..` in it print nothing, run `git worktree remove <its path>` and `git branch -D <its lead name>` in the clone; otherwise ask the owner.
