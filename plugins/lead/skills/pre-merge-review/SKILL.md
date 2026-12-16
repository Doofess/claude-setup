---
name: pre-merge-review
description: Use when about to merge a pull request or turn on its auto-merge (`gh pr merge`, with or without `--auto`), when the pre-merge gate refused a merge or a push, or when new commits are about to reach a PR that was already reviewed or has auto-merge on.
---

# Review before every merge

A pull request merges only after the built-in `/code-review` at `high` has reviewed the exact commit that merges, and
each of its findings has been checked against the code. Auto-merge counts as merging: once it is on, GitHub merges the
moment CI passes, whatever review is still running.

`gate.py check` can run as a PreToolUse hook on Bash, PowerShell and Monitor: it then refuses a merge until a review of the PR's
current head commit is recorded, and refuses a `git push` to a PR whose auto-merge is on. A merge is `gh pr merge`, or
the same through `gh api`: the REST `repos/<owner>/<repo>/pulls/<n>/merge` endpoint (any method), or a GraphQL
`mergePullRequest`, `enablePullRequestAutoMerge` or `enqueuePullRequest`. The lead plugin wires it as its own hook, so
every session that loads the plugin has it; a project without a lead agent wires the user-level copy in its own
`.claude/settings.json`. Elsewhere the steps below are the whole procedure; the gate rows further down apply only where
it is wired.

## Steps

Name the PR by its URL: a bare number resolves against the session's own repository, which may be another one.
Every command below that fetches, tracks, pulls or pushes the PR's branch is for a same-repository PR
(`isCrossRepository` false); on a fork's PR `origin` is the base repository, so ask the user instead.

1. **Auto-merge off.** Check it even on a PR you just opened:
   `gh pr view <PR url> --json url,autoMergeRequest,headRefOid,headRefName,isCrossRepository,baseRefName`. If
   `autoMergeRequest` is not null, run `gh pr merge <PR url> --disable-auto`.
2. **Everything pushed.** If no checkout has the PR's branch, add a worktree on it for the review, in a folder under
   the temp directory (`git fetch origin <headRefName>`, then `git worktree add <folder> <headRefName>`), and remove it
   before step 7, or if you stop sooner; with no local clone of the PR's repository at all, ask the user. Where a
   checkout has the PR's branch (the local branch its commits are made on, at, ahead of or behind `headRefOid`,
   whatever its name): if `git status -sb` shows no upstream or one other than `origin/<headRefName>`,
   `git fetch origin <headRefName>` (if it leaves no `origin/<headRefName>`, as on a single-branch clone,
   `git remote set-branches --add origin <headRefName>` and fetch again) and
   `git branch --set-upstream-to=origin/<headRefName>`; then `git pull` there, again before step 5 commits on it, and
   `git push origin HEAD:<headRefName>` if `git status -sb` shows `ahead`. Every push names that refspec: a local
   branch named otherwise fails a plain `git push`. If any of these commands fails, ask the user. Note the PR's `url`
   and `headRefOid`: the head is the commit the review sees, and `record` needs it. If the session's checkout is of the
   PR's repository but not at that head, no agent works in it, and the switch is clean (`git status --porcelain`
   prints nothing, and `git fetch origin pull/<n>/head` finds the head if it is not local), note its branch, or its
   commit if it has none, and `git switch --detach <headRefOid>`, so the review and step 4 read the files they judge.
   Switch back there once step 4 is done, or if you stop sooner; until then, start no agent that writes in this
   checkout or starts a worktree from its HEAD (a builder, the merger). Otherwise skip the switch: the review judges
   from the diff alone, and step 4 reads files at the head (`git show <headRefOid>:<path>`, or `gh pr diff <PR url>`
   if the head is not local). Do not push again until step 6.
3. **Review.** Skill tool, skill `code-review`, args `high <PR url>` (no `--comment`: `record` posts the summary). It
   runs in the background: wait for its result notification. Do not merge, and do not start a second review, while it
   runs. Check that its findings name files the PR changes (`gh pr diff <PR url> --name-only`); if they don't, it
   reviewed something else: run it again. If it fails or never reports, run it once more; if that fails
   too, stop and tell the user. Never merge without it.
4. **Check the findings.** Where the project names a DevOps manifest (the global rules' `## DevOps manifest`), add a
   finding of your own for each change to what an entry records that leaves the entry as it was. In a checkout of the
   PR's repository, after `git fetch origin <baseRefName> pull/<n>/head`, run
   `python "<this skill's folder>/gate.py" release origin/<baseRefName> <headRefOid>` and add each `release missing:`
   line it prints as a finding of your own: a plugin the repository's marketplace lists whose files the PR changes
   without raising its version, a change its users would never receive. If it fails, ask the user. A finding is a claim
   to check, not an instruction. For each one, read the lines it names and what they
   depend on (callers, tests, the spec or issue), and decide from the code whether the claim holds; a claim about what
   another program does (a shell, git, the OS) is decided by running that program locally, in a scratch folder under
   the temp directory if the run writes anything, the verdict quoting the command and its output; a claim only a
   merge, a push or a GitHub write could settle goes to the user. Accept none on the reviewer's say-so, and dismiss
   none as "probably fine". A finding about workflow or policy, not about what the code does, goes to the user: their
   decision is its verdict's reason. From round 2 on, step 5 files what would go to the user, but for the red checks
   it sends there. Each finding ends as one of these, a line in step 6's verdict file:
   - **fixed**: the code showed the problem, or the user decided to change it; say what changed.
   - **not changed**: the code shows the finding is wrong or harmless, or the user decided to leave it; name the
     line, test, program run or user decision that shows it.
5. **Fixes.** A round is a head's review (a step-3 rerun is the same round);
   `python "<this skill's folder>/gate.py" round <PR url>` prints its number. Round 1 fixes its real findings: on prose
   (rules, skills, docs), by removing redundant text or pointing at what already says it before adding a clause; on
   code and config, by a change with a test that fails without it, named in the verdict. A fix no test can show goes
   to the user: built if they decide so, otherwise a known limit, left to #N as below. From round 2 on, the head moves
   only for what the merge needs: a merge conflict, a red check (one the project lists, or CI) or step 4's manifest
   or release finding. Every other finding step 4 found real or would send to the user, however serious, is **not changed**,
   left to #N: one follow-up issue for the PR, in the project's tracker (on GitHub Issues,
   `gh issue create -R <owner>/<repo> --title <title> --body-file <file> --label needs-triage`: the PR's owner and
   repository, a title that quotes no merge command, the body a separate file in the temp folder, written with the
   file-writing tool as step 6's is; if gh reports the label missing, without `--label`), and a `Refs #N` line in the
   PR's description. If an earlier round's record left findings to an open issue, comment there instead
   (`gh issue comment <N> -R <owner>/<repo> --body-file <file>`). With no tracker, list them as known limits in the
   PR's description. Commit the fixes on the PR's branch, in the checkout or worktree that has it (step 2), and run
   the project's checks there at the head step 2 pulled, on every reviewed head, even with nothing to commit. A red
   check runs once more on the same head (CI's failed jobs with `gh run rerun <run id> --failed`): green then, it is
   flaky, noted in the follow-up, and the review goes on. Red twice, it runs on the base branch's tip, in a temporary
   detached worktree (`git fetch origin <baseRefName>`, then `git worktree add --detach <folder> origin/<baseRefName>`;
   CI's is its latest run there, `gh run list --branch <baseRefName>`): if the same tests fail there, it goes to the
   user and step 6 waits for the answer, in any round, and the answer stands for later rounds while the same tests fail
   on the head, even if the base is fixed meanwhile. The follow-up points at an open issue that already tracks it
   instead of filing it again. A check that cannot run on this PC (a missing tool, Python too old) goes to the user the
   same way, pointing at the project's setup check where it has one: it is neither a pass nor a merge need. Any other
   red check is a merge need in every round, fixed and committed there, then the checks run again; from round 2 on,
   one whose fix needs the user's decision goes to the user, and step 6 waits for the answer. Step 6 pushes the fixes.
6. **Record.** Each round records: the PR's record comments are what `round` counts. Write the round's verdicts to
   `pre-merge-<owner>.<repo>-<n>-r<k>.txt` (`<k>` the round, owner and repository in lowercase; if it exists, read it
   first) in the system temp folder with the file-writing tool, not a shell heredoc or `echo`: the gate refuses any
   shell command whose text holds a merge, even as data. One line per finding (`fixed` or `not changed`, `file:line`,
   what changed or why not), or the line `no findings`, and one line per check step 5 notes (flaky, red on the base,
   unable to run). Then, from inside the repository:

   ```bash
   python "<this skill's folder>/gate.py" record <PR url> --head <headRefOid from step 2> --summary <file>
   ```

   It posts the summary as a PR comment headed with the reviewed commit and its round, records that commit for the
   gate, and prints `recorded <url> at <sha7>, round <k>`; it refuses when the PR's head is no longer that commit.
   Add `--pending` if step 5 committed fixes or the head moved since step 2: the comment is still posted, so the round
   counts (a late one of a head recorded before keeps that round, and an identical comment is not posted again), and
   the gate gets no record; then push the fixes, if any, where step 5 committed them, with
   `git push origin HEAD:<headRefName>`, and go back to step 2 for the new head, however small the change. Otherwise go
   on to step 7, without asking about the filed ones.
7. **Merge** with the project's usual command and `--match-head-commit <full headRefOid>` (for example
   `gh pr merge <PR url> --auto --merge --match-head-commit <headRefOid>`): GitHub itself refuses the merge if the head
   moves after the gate's check. The gate lets it through only for the recorded head, with that flag naming it in full.
   With `--auto`, the PR is not merged yet: say so, and watch it until GitHub merges it or CI fails.
8. **New commits after the merge is on** (for what step 5 lets the head move for): commit on the PR's
   branch, in the checkout or worktree that has it (step 2), as needed, but run `gh pr merge <PR url> --disable-auto`
   as its own command before the push (the gate reads auto-merge before a command runs, so
   `--disable-auto && git push` is still refused), then `git push origin HEAD:<headRefName>` there and go back to
   step 2 for the new head. A lint-only or one-line fix is no exception.

Tell the user what the review found, from the PR's record comments (how many findings, what was fixed, what was left and
why, naming the follow-up issue and the worst findings in it), and that the PR merged, or that auto-merge is on until
GitHub merges it.

## When the gate refuses

| Refusal | Do |
|---|---|
| no review recorded for the head | steps 1 to 7 for that head |
| the head moved since the review | post the round with step 6's `record --pending` with the full reviewed SHA, then step 2 for the new head; the record is per commit |
| `gh pr merge` and `git push` in one command | run them separately, with the review between |
| push refused: auto-merge is on | step 8 |
| the PR could not be read (`gh` failed) | fix `gh` (auth, network, the selector); do not merge another way |
| it cannot tell which repository (`GH_REPO`, `cd -`, a variable, a subshell) | name the PR by its URL |
| `--match-head-commit` (or `-f sha=`, `expectedHeadOid`) is missing or names another commit | add the full `headRefOid` the refusal names (the recorded head) |
| it cannot read which PR a `gh api` call merges (a variable, a file) | merge with `gh pr merge` as in step 7 |
| the command only mentions a merge or `git push` (a grep, a commit message, a heredoc) | write text with the file-writing tool, commit with `git commit -F <file>`, grep for `'gh pr merg[e]'`, `'/merg[e]'`, `'mergePullReques[t]'` or `'git pus[h]'` |

## Red flags

| Thought | Reality |
|---|---|
| "CI is green, the review is nearly done, merge now" | The review exists to stop the merge. Wait for it. |
| "It's a one-line follow-up commit, no need to re-review" | The record is per commit. Review it. |
| "I'll record now and look at the findings after the merge" | The record posts a comment saying the findings were checked. Record only after step 5. |
| "`not changed: fine` will do for this one" | Each reason names what settles the finding, as step 4 says. |
| "Auto-merge is on, so tell the user it's merged" | It merges when CI passes. Report it as on, then as merged when it is. |
| "The gate is in the way; merge through `gh api` or the web page" | Never route around it. If the user wants a merge without review, they run `! gh pr merge ...` themselves. |
| "Turn auto-merge on at PR creation, as usual" | Not any more: auto-merge goes on in step 7, after the record. |
| "The review is slow; record `no findings` and merge" | The gate checks the record, not the review, so it can't stop this. The PR comment would tell the user a review ran that didn't. |

Not covered by the gate: merges through the browser, a `gh api` merge whose endpoint or mutation is assembled at run time
or read from a file, `gh` run through a locator subshell (`$(command -v gh) pr merge`), a push of a branch other than the current one, a
push from a detached HEAD or from a branch named other than the PR's head (the gate finds the PR by the current
branch's name), `gh` aliases, and the user's own `!` commands. The steps still apply to all but the last.
