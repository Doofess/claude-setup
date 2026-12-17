# Lead sessions share the main checkout; each spec's integration branch has its own worktree

Status: accepted (2026-12-16)

Several lead sessions may run in one project at once, each driving its own spec. Every lead session starts in the
project's main checkout, as the lead launcher already requires, and that checkout stays on `main`, clean, for the
whole time: a lead's only git writes there are pulling `main` and adding or removing worktrees. Each spec's
integration branch is checked out in its own integration worktree, and its merger works there. A merge to `main`, an
install and an edit of the Terminal settings each run under a machine-wide lock held by the running process, so a
second one waits its turn and a crashed one leaves no lock behind. The lead sessions find each other by name
(`<project>-lead-<name>`) and send each other notices (a spec's start and end, a merge, an install, an advisor switch);
no lead waits on a reply.

## Considered Options

- **One worktree per lead session**, the lead running on its own integration branch. Each lead would then load its own
  branch's agent files, hooks and project plugin, so a spec that changes the roster would run its own unreviewed
  setup, and the launcher's refusal of a worktree (which exists so a lead never runs another branch's settings) would
  have to go. Rejected.
- **One lead session at a time**, as before. Safe, but a second spec waits for the first to end, which the owner did
  not want.
- **"Hold" and "done" messages with a timeout.** First chosen, then rejected (2026-12-16): a lead in a long command
  reads a message only when the command returns, an idle lead is not woken when its wait runs out, and two leads
  announcing at once both go ahead.
- **A lock file a session writes and deletes.** One left by a session that died blocks the others until someone
  removes it. Rejected for an OS lock the running process holds, as the test runner's suite lock already is.

## Consequences

- Every lead session's agents run `main`'s setup, so a spec's change to an agent file, hook or skill takes effect for
  every lead only after it merges and installs; a setup change on `main` reaches a running spec at its next spawn.
- The main checkout must stay clean: a lead's own small fix goes through a worktree and a pull request.
- A lead session needs a name to be found; the launcher names it.
- A lead acts on another lead's message only as information; a decision goes to the owner.
