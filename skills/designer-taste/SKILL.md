---
name: designer-taste
description: Use in a designer session to read the user's taste notes before the first design step, and to record each pick or rejection the user makes. Where the notes live and how a preference becomes a rule.
---

# Taste notes

The user's taste across projects: what they picked and what they rejected, with their reasons. A project's own decisions (its colours, its font, its metaphor) are in its brand file, `design/BRAND.md`; the taste notes follow the user from project to project.

## Where

One file, `$env:OneDrive\Claude\designer\taste.md`. OneDrive syncs `<OneDrive>\Claude` between the user's PCs, and `install.ps1` creates the `designer` folder in it, so this file is the one both PCs' designers read. Keep every note in it.
- No file yet: copy `template.md` from this skill's folder to that path. It holds the file's three parts: the rules, the avoid list and the dated log.
- `$env:OneDrive` unset, or no `designer` folder: tell the user this PC's install has not set up taste notes (`install.ps1` does), and go on without them.
- A conflict copy beside it (`taste-<PC name>.md`, which OneDrive keeps when both PCs changed the file): read it as well, show the user its entries that `taste.md` lacks, and on their yes merge those into `taste.md` by date and delete the copy.

## Steps

1. **Read**, at the session's start (`designer-loop`'s first step): read the whole file. Where two entries disagree, the newer one wins. Done when you can name the rules and avoid lines that bear on the brief, and this project's earlier log entries. Give `design-critic` the file's path with its finalists.
2. **Record**, each time the user picks or rejects (a concept list, the three-direction sheet, the finalists): append the log entry with the Edit tool, then the avoid lines and rules the protocol below asks for. Done when the entry, an avoid line for each of its rejections and any rule it makes recur are in the file; tell the user in one line what you recorded.

## Protocol

- Every log entry is dated (`yyyy-MM-dd`), names the project and the job, and gives the user's reason in their own words. When they give none, ask once; if they still give none, write "no reason given".
- The log only grows: a changed mind is a new entry, and past entries stay as written.
- A preference becomes a rule only when it recurs, in log entries from two different jobs. Each rule lists the dates of the entries it rests on; a one-off reaction stays in the log.
- Every rejection goes on the avoid list at once, with the user's reason, the date and the project.
- When a new reaction contradicts a rule or an avoid line, ask the user whether their taste has changed or this project is the exception. Changed: rewrite the rule or remove the avoid line, and log why. The exception: log it, naming the project, and leave the rule standing.
