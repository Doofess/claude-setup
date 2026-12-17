# SIM records

Self-improvement memory, adapted from arXiv 2611.18856 (Yu et al., 2026): one record per root-cause problem, holding every attempt at it. Full records beat problem-only memory in all of the paper's tests. Ours is a markdown adaptation of its JSON schema (Appendix D.3).

- One flat store for every project: `sim/NNNN-<slug>.md` at the wiki root, one file per root-cause problem. `index.md` has one SIM section, a line per problem.
- Only the lead writes SIM files.
- A new record's number is claimed by its push: commit and push the record at once, before any other wiki change. After every `git pull --rebase`, look in `sim/` for another record that now has the number of a new record you have not pushed; renumber yours to the next free number (its file name, its `id`, its index line and every link to it) before the push.
- Read every SIM record, as the paper's proposer sees the whole store, and the component's wiki pages; point the change's brief at both.
- Matching is your judgement, made in the open: add an attempt to an existing record when its root cause explains the friction, and open a new record only when none does; related root causes stay separate records. Note the match in the attempt. When two records prove to be one root cause, both keep their numbers and attempts: the newer one gets `merged_into: <older id>` in its frontmatter and its index line, and new attempts go to the older one.
- Unlike the paper, nothing rewrites itself: every change is offered to the user first. Write the attempt once they accept, with the prediction from your offer; a declined offer goes on the dated wiki page for the work in hand, and its record links that page with one `- [<page>](<path>), "Declined offers": <the offer> (offered <date>).` line per declined offer under `## Declined offers`, a section it gains above the attempts with its first link. For a declined new root cause, open the record anyway: name, date and link, no attempt.

`name` is the root cause. Attempts go newest last.

```markdown
---
id: 0001
name: premature completion
opened: 2026-11-29
---

## Attempt 1 (2026-11-29)
- what: the change, with its files.
- why: the friction or evidence behind it.
- predicted: the expected result and the checkable event that shows it, written before the change, when you offer it.
- accepted: by the user, with the date.
- provenance: project, agent, model, session or commit.
- observed: due at <the predicted event>, until you fill in the result and the date.
- status: current until a later change revises it (revised) or takes it out (removed). Never delete an attempt.
```
