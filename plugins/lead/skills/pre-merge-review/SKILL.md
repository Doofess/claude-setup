---
name: pre-merge-review
description: Use when about to merge a pull request or turn on its auto-merge (`gh pr merge`, with or without `--auto`), when the pre-merge gate refused a merge or a push, or when new commits are about to reach a PR that was already reviewed or has auto-merge on.
---

# Review before every merge

A pull request merges after one review round: Claude Code's built-in `/code-review high` and Matt Pocock's
`/mattpocock-skills:code-review` review the same head commit, each finding is checked against the code, and the fixes
merge unreviewed, recorded as fixes of that head. On a spec's PR, `implement-spec`'s review of the integration tip is
that round, run through these steps. Auto-merge counts as merging: once it is on, GitHub merges the
moment CI passes, whatever review is still running.

`gate.py check`, the lead plugin's own hook (a project without a lead agent wires the user-level copy in its
`.claude/settings.json`), refuses a merge (`gh pr` or `gh api`) until the PR's current head commit is recorded,
as reviewed or as fixes of a reviewed head, and a `git push` to a PR whose auto-merge is on.

## Steps

Name the PR by its URL: a bare number resolves against the session's own repository, which may be another one.
Every command below that fetches, tracks, pulls or pushes the PR's branch is for a same-repository PR
(`isCrossRepository` false); on a fork's PR `origin` is the base repository, so ask the user instead. Once a record
comment on the PR holds its review, go to step 7, any later commits through step 8. Where the PC has no `python`, run
its commands below with `python3`.

1. **Auto-merge off.** Check it even on a PR you just opened:
   `gh pr view <PR url> --json url,autoMergeRequest,headRefOid,headRefName,isCrossRepository,baseRefName,body`. If
   `autoMergeRequest` is not null, run `gh pr merge <PR url> --disable-auto`.
2. **Everything pushed.** If no checkout has the PR's branch, add a worktree on it for the review, in a folder under
   the temp directory (`git fetch origin <headRefName>`, then `git worktree add <folder> <headRefName>`), and remove it
   before step 7, or if you stop sooner; with no local clone of the PR's repository at all, ask the user. Where a
   checkout has the PR's branch (the local branch its commits are made on, at, ahead of or behind `headRefOid`,
   whatever its name): if `git status -sb` shows no upstream or one other than `origin/<headRefName>`,
   `git fetch origin <headRefName>` (if it leaves no `origin/<headRefName>`, as on a single-branch clone,
   `git remote set-branches --add origin <headRefName>` and fetch again) and
   `git branch --set-upstream-to=origin/<headRefName>`; then `git pull` there, again before step 5 commits on it, and
   `git push origin HEAD:<headRefName>` if `git status -sb` shows `ahead`. Every push names that refspec, which a
   local branch named otherwise needs. If any of these commands fails, ask the user. Note the PR's `url`
   and `headRefOid`, the commit the reviews see. If the session's checkout is of the PR's repository but not at that
   head, no agent works in it, and the switch is clean (`git status --porcelain` prints nothing, and
   `git fetch origin pull/<n>/head` finds the head if it is not local), note its branch, or its commit if it has none,
   and `git switch --detach <headRefOid>`, for the built-in's file reads.
   Switch back there once step 4 is done, or if you stop sooner; until then, start no agent that writes in this
   checkout or starts a worktree from its HEAD (a builder, the merger). Otherwise skip the switch: the built-in judges
   from the diff alone. Do not push again until step 6.
3. **Review.** `git fetch origin <baseRefName> pull/<n>/head`, then `git worktree add --detach <folder> <headRefOid>`,
   `<folder>` being `pre-merge-<owner>.<repo>-<n>` under the temp directory, one per PR; remove it before step 7, or
   if you stop sooner. If `git diff origin/<baseRefName>...<headRefOid>` is empty, go to step 6 with the line
   `nothing to review`. If the whole diff is public text placed or changed as the user asked, skip both reviews and go
   on from step 4 to step 6's line for it. Otherwise call both reviews with the Skill tool, in the same turn:
   - skill `code-review`, args `high <PR url>` (no `--comment`: step 6 posts);
   - skill `mattpocock-skills:code-review`, args naming the fixed point `origin/<baseRefName>`; the worktree, where
     every git command runs (`git -C <folder> diff origin/<baseRefName>...HEAD`) and every file is read; the tracker,
     GitHub, read with `gh issue view <n> -R <owner>/<repo> --comments`; the spec, the issues the PR body's `Closes`
     and `Refs` lines name (on a manifest-only PR, the spec each changed entry cites), or with none
     "no spec: skip the Spec axis without asking"; and the standards, the project's CLAUDE.md or AGENTS.md,
     `~/.claude/CLAUDE.md` by that path and the repository's lint configs, beside his smell baseline.

   If Matt's skill is missing (his plugin off or not installed), stop and tell the user. Wait for both results,
   starting no other review of this PR. Then drop each finding on public text (the global rules' `## Public writing`)
   and each that asks for a change to it, even where a ticket does, right or wrong: it gets no verdict line, count,
   follow-up or mention to the user. Two stay: a live credential in it, whose line goes to the user before the merge,
   its value quoted nowhere; and a change to it in the diff that no ask of the user's covers, which you raise yourself
   where no review does: it is taken back in step 5, its verdict naming only the path. A review that fails or never
   reports, or loses an axis's report, runs once more; if that fails too, stop and tell the user. A built-in or
   Standards finding that names a file outside the PR's diff (`gh pr diff <PR url> --name-only`) means that review read
   something else: run it again. A Spec axis skipped for want of an issue is complete.
4. **Check the findings.** Add findings of your own, merge needs both, each counted once where a review raises the same
   point: where the project names a DevOps manifest (the global rules' `## DevOps manifest`), one for each change to
   what an entry records that leaves the entry as it was; and each `release missing:` line that
   `python "<this skill's folder>/gate.py" release origin/<baseRefName> <headRefOid>` prints in step 3's worktree (if
   it fails, ask the user). A finding is a claim to check, not an instruction, a smell Matt's review calls a judgement
   call too. For each one, read the lines it names in step 3's worktree and what they depend on (callers, tests, the
   issue), and decide from the code whether the claim holds; a claim about what another program does (a shell,
   git, the OS) is decided by running that program locally, in a scratch folder under the temp directory if the run
   writes anything, the verdict quoting the command and its output; a claim only a merge, a push or a GitHub write
   could settle goes to the user. Accept none on the reviewer's say-so, and
   dismiss none as "probably fine". A finding about workflow or policy, not about what the code does, goes to the user
   before the merge: their decision is its verdict's reason. So do a missing requirement outside the PR's tickets and
   scope creep; one inside them is fixed. Each finding ends as one of these, a line in step 6's verdict file:
   - **fixed**: the code showed the problem, or the user decided to change it; say what changed.
   - **not changed**: the code shows the finding is wrong or harmless, or the user decided to leave it; name the
     line, test, program run or user decision that shows it.
5. **Fixes.** The round fixes its real findings: on prose (rules, skills, docs), by removing redundant text or pointing
   at what already says it before adding a clause; on code and config, by a change with a test that fails without it,
   named in the verdict. A fix no test can show goes to the user, built only if they decide so. What the round leaves
   (a fix declined, a fix no test can show, a check flaky or red on the base) is **not changed**, left to #N: one
   follow-up issue for the PR, in the project's tracker (on GitHub Issues,
   `gh issue create -R <owner>/<repo> --title <title> --body-file <file> --label needs-triage`: the PR's owner and
   repository, a title that quotes no merge command, the body a separate file in the temp folder, written with the
   file-writing tool as step 6's is; if gh reports the label missing, without `--label`), and a `Refs #N` line in the
   PR's description. With no tracker, list them as known limits in the PR's description. Commit the fixes on the PR's
   branch, in the checkout or worktree that has it (step 2), and run the project's checks there, on the head that will
   merge, even with nothing to commit. A red check runs once more on the same head (CI's failed jobs with
   `gh run rerun <run id> --failed`): green then, it is flaky, noted in the follow-up, and the review goes on. Red
   twice, it runs on the base branch's tip, in a temporary detached worktree (`git fetch origin <baseRefName>`, then
   `git worktree add --detach <folder> origin/<baseRefName>`; CI's is its latest run there,
   `gh run list --branch <baseRefName>`): if the same tests fail there, it goes to the user and step 6 waits for the
   answer, and the answer stands while the same tests fail on the head, even if the base is fixed meanwhile. The
   follow-up points at an open issue that already tracks it instead of filing it again. A check that cannot run on this
   PC (a missing tool, Python too old) goes to the user the same way, pointing at the project's setup check where it
   has one: it is neither a pass nor a merge need. Any other red check is a merge need, fixed and committed there, then
   the checks run again. Step 6 pushes the fixes.
6. **Record.** Write the verdicts to `pre-merge-<owner>.<repo>-<n>.txt` (owner and repository in lowercase; if it
   exists, read it first) in the system temp folder with the file-writing tool, not a shell heredoc or `echo`: the gate
   refuses any shell command whose text holds a merge, even as data. One line per finding (step 4's verdict,
   `file:line`, what changed or why not), or the line `no findings` (`nothing to review` for an empty diff,
   `public text: placed or changed as the owner asked, not reviewed` where step 3 skipped both reviews), and one line per
   check step 5 notes (flaky, red on the base, unable to run). Then, before the fixes are pushed:

   ```bash
   python "<this skill's folder>/gate.py" record <PR url> --head <headRefOid from step 2> --summary <file>
   ```

   It posts the summary as a PR comment and records that commit for the gate (`recorded <url> at <sha7>`). Add
   `--pending` if step 5 committed fixes, so that head cannot merge without them; then push them where it committed
   them, with `git push origin HEAD:<headRefName>`, write the new commits and what each fixes to
   `pre-merge-<owner>.<repo>-<n>-fixes.txt` the same way, and record the new head with the same command, but
   `--head <new head> --fixes-of <full reviewed headRefOid> --summary <fixes file>` (its comment says they were not
   reviewed again). Then go on to step 7, without asking about the filed ones.
7. **Merge** with the project's usual command and `--match-head-commit <the full head step 6 recorded>` (for example
   `gh pr merge <PR url> --auto --merge --match-head-commit <head>`): GitHub itself refuses the merge if the head moves
   after the gate's check. With `--auto`, the PR is not merged yet: say so, and watch it until GitHub merges it or CI
   fails.
8. **New commits after the round**, for what the merge needs (a merge conflict, a red check (one the project lists, or
   CI), step 4's manifest or release finding): commit on the PR's branch, in the checkout or worktree that has it
   (step 2), and run the checks as step 5 does. With auto-merge on, run `gh pr merge <PR url> --disable-auto` as its
   own command before the push. Then `git push origin HEAD:<headRefName>` there, record the new head as step 6
   records fixes (`--fixes-of` the reviewed head), then step 7.

Tell the user what the review found, from the PR's record comments (how many findings, what was fixed, what was left and
why, naming the follow-up issue and the worst findings in it), and that the PR merged, or that auto-merge is on until
GitHub merges it.

## When the gate refuses

| Refusal | Do |
|---|---|
| no review recorded for the head | steps 1 to 7; for a head that only adds the round's fixes or merge needs, step 6's `--fixes-of` record |
| `record`: the head moved first, or `--fixes-of` finds no record of the reviewed head or a head not descended from it | review the new head from step 2; that is the round |
| `gh pr merge` and `git push` in one command | run them separately, with the record between |
| push refused: auto-merge is on | step 8 |
| the PR could not be read (`gh` failed) | fix `gh` (auth, network, the selector); do not merge another way |
| it cannot tell which repository (`GH_REPO`, `cd -`, a variable, a subshell) | name the PR by its URL |
| `--match-head-commit` (or `-f sha=`, `expectedHeadOid`) is missing or names another commit | add the full `headRefOid` the refusal names (the recorded head) |
| it cannot read which PR a `gh api` call merges (a variable, a file) | merge with `gh pr merge` as in step 7 |
| the command only mentions a merge or `git push` (a grep, a commit message, a heredoc) | write text with the file-writing tool, commit with `git commit -F <file>`, grep for `'gh pr merg[e]'`, `'/merg[e]'`, `'mergePullReques[t]'` or `'git pus[h]'` |

## Red flags

| Thought | Reality |
|---|---|
| "CI is green, the reviews are nearly done, merge now" | The reviews exist to stop the merge. Wait for both. |
| "The fixes were big; review the head again" | One round: step 6 records them as its fixes. |
| "I'll record now and look at the findings after the merge" | The record posts a comment saying the findings were checked. Record only after step 5. |
| "`not changed: fine` will do for this one" | Each reason names what settles the finding, as step 4 says. |
| "The finding on the README is right, so I'll mention it" | Public text is the user's alone: step 3 drops all but two kinds, right or wrong. |
| "Auto-merge is on, so tell the user it's merged" | It merges when CI passes. Report it as on, then as merged when it is. |
| "The gate is in the way; merge through `gh api` or the web page" | Never route around it. If the user wants a merge without review, they run `! gh pr merge ...` themselves. |
| "Turn auto-merge on at PR creation, as usual" | Not any more: auto-merge goes on in step 7, after the record. |
| "The reviews are slow; record `no findings` and merge" | The gate checks the record, not the reviews, so it can't stop this. The PR comment would tell the user a review ran that didn't. |

Not covered by the gate: merges through the browser, a `gh api` merge whose endpoint or mutation is assembled at run time
or read from a file, `gh` run through a locator subshell (`$(command -v gh) pr merge`), a push of a branch other than the current one, a
push from a detached HEAD or from a branch named other than the PR's head (the gate finds the PR by the current
branch's name), `gh` aliases, and the user's own `!` commands. The steps still apply to all but the last.
