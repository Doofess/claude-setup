# Setting up a PC with claude-setup: a guide for the agent

A person pointed you here to set up their PC with claude-setup, on Windows, macOS, Ubuntu or Debian. `install.py` does the work. Yours is what must be there first, the person's choices, handing over what only they can do, and the check at the end. The installer is safe to run again: a second run repairs the first.

Take the steps in order. For a PC that has the setup already, go to [Updating, and changing a choice](#updating-and-changing-a-choice). Where `~/.claude/claude-setup-state.json` is there and `~/.claude/claude-setup.json` is not, the older installer set the PC up: read [A PC that `install.ps1` set up](#a-pc-that-installps1-set-up) before you run anything.

## Rules

- **Never ask for a password, a token or a one-time code, and never type one.** What needs one is the person's to run, in a terminal of their own. Give them the exact command, wait until they say it is done, then check it.
- **The choices are theirs.** Propose what the installer offers, and pass on only what they said.
- **Run the installer as the person**: never with `sudo`, which it refuses, and on Windows never from a terminal opened as administrator, where winget refuses some of the tools.
- **Give a run time.** It downloads programs, and it waits while another install or a merge holds this PC's lock. Use your longest timeout, or run it in the background. After one that was cut off, run it again.
- **Python is `python` on Windows and `python3` on macOS and Linux.** The commands below say `python`.
- **Give each folder as a full path in quotes.** Git Bash loses the backslashes of an unquoted one.

These commands are the person's to run themselves:

| System | Command | When |
|---|---|---|
| All | `claude`, once, and its sign-in | step 1, if Claude Code has never started on this PC; step 4 where no terminal finds it before |
| All | `gh auth login` | step 1 if the GitHub CLI is there already, else step 4 |
| macOS | Homebrew's install command, from https://brew.sh, and the lines it prints at its end | step 1 |
| Ubuntu, Debian | `sudo apt-get update && sudo apt-get install -y git python3` | step 1, if one is missing |
| Ubuntu, Debian | the `sudo` command the installer prints | step 4 |

## 1. What must be there first

Try each one's command, and install only what is missing.

**Claude Code**, on every system: `claude --version`. It must come from its native installer, which keeps it up to date; the check fails one from winget, Homebrew or npm.
- Windows, in PowerShell: `irm https://claude.ai/install.ps1 | iex`
- macOS, Ubuntu, Debian: `curl -fsSL https://claude.ai/install.sh | bash`
- It may tell you to put `~/.local/bin` on PATH, with a line for the shell's profile. Leave that: `install.py` adds the folder on Windows, asks on macOS (step 3), and on Ubuntu and Debian, whose login files normally have it, names the line for the person if they do not.
- If it has never started on this PC, the person starts it once and signs in, as soon as a new terminal finds it.

**The GitHub sign-in**, on every system, only if the GitHub CLI is there already (`gh --version`): where `gh auth status` says that nobody is signed in, have the person run `gh auth login` now, as step 4 says. Where the GitHub CLI is missing, leave it: the first run gets it, and the sign-in comes after that.

**Windows.** Windows may ask the person for permission during a winget install, so tell them before you start one.
- Git for Windows, with its Git Bash, which Claude Code runs the setup's hooks in: `git --version`. To install: `winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements`
- Python 3.11 or later: `python --version`. To install: `winget install -e --id Python.Python.3.14 --accept-package-agreements --accept-source-agreements`
- Windows Terminal, opened once by the person: it writes its settings file at its first start, and the installer only changes a file that is there.

**macOS**
- Homebrew: `brew --version`. Installing it asks for a password, so it is the person's.
- git, which comes with Homebrew's install: `git --version`
- Python 3.11 or later: `python3 --version`. To install, or where that is an older one: `brew install python3`

**Ubuntu and Debian**
- git and Python 3.11 or later: `git --version` and `python3 --version`. A missing one is the person's to install, by the table above. Ubuntu 22.04's own Python is 3.10, too old: tell the person, and stop there.
- Any other Linux is not supported: the installer gets no tools for it.

A program you just installed may not be found in your own session, which keeps the PATH it started with. If its command still fails, have the person open a new terminal, start Claude Code there and point you here again. On Ubuntu and Debian a new `~/.local/bin` is found only after the next login, so there they log out and in first. If a new terminal does not find `claude` either, go on without it: the first run then fails what needs it, and step 4 makes up for that.

## 2. The clone

Ask the person which folder their projects are in, or are to be in. The installer offers `C:\dev` on Windows and `~/dev` elsewhere. Make the folder if it is missing, and in it run:

```
git clone https://github.com/Doofess/claude-setup
```

Run every command from here on in that clone. The installer takes its files from the main checkout on `main` and refuses to install from a worktree or another branch. Add `--any-checkout` only if the person asks for a commit that is not on `main` yet, and then to every run below, the check too: its repairs then carry it.

## 3. The choices, and the first run

On a new PC, run `python install.py` with none of the choices below. With nobody at a terminal it writes nothing: it names each choice this PC still needs, with its question and what it offers. Ask the person all of them at once.

| Choice | Options | What the person should know |
|---|---|---|
| Projects folder | `--projects-folder FOLDER` | The one from step 2. |
| The wiki | `--wiki-url URL` | Their notes repository on GitHub. It must exist already, and only an address of the form `https://github.com/OWNER/NAME` is taken. |
| The wiki's folder | `--wiki-folder FOLDER` | Where its clone is, or is to be. Propose the repository's name in the projects folder. |
| Synced folder | `--synced-folder FOLDER` or `--no-synced-folder` | A folder that a sync service (OneDrive, Dropbox and the like) keeps the same on all their PCs. Claude's memory goes there, and so do their keybindings, which only PCs on the same system share. It is the same folder as on their other PCs, where `~/.claude/claude-setup.json` names it. The service must be running on this PC first. |
| better-tui | `--better-tui` or `--no-better-tui` | A status bar and session cards for Claude Code. The installer installs it once and never updates it. |
| The designer, asked on Windows only | `--designer` or `--no-designer` | A graphic-designer agent, started with the `designer` command. Its tools, Node among them where the PC has none, are large downloads. It is not supported on macOS and Linux yet. |
| A line in the shell's profile, asked on macOS only, where it is needed | `--shell-profile-line` or `--no-shell-profile-line` | It puts `~/.local/bin` on PATH, so that a terminal finds the `lead` command, and `claude`, which the installer needs. |

On Windows, tell the person to stay at the PC for this run: Windows may ask them for permission for the GitHub CLI and PowerShell 7, and several times more for the designer's tools.

Then run it with every answer, on Windows for example:

```
python install.py --projects-folder "C:\dev" --wiki-url https://github.com/OWNER/NAME --wiki-folder "C:\dev\NAME" --no-synced-folder --better-tui --no-designer
```

Add the person's other projects here too, if they have clones on this PC ([Their projects](#their-projects)). The answers are kept in `~/.claude/claude-setup.json`, so later runs ask nothing.

**If it stops and lists files that are the person's**, it has written nothing. These are files the setup has its own version of. Show the person the list. Only if they agree to replace them, run the same command with `--replace-existing` added: each file is first copied into `~/.claude/backups`. `~/.claude/settings.json` is never on that list, as the setup's settings are merged into it and the keys they do not name stay.

## 4. What is the person's to do, then a second run

On a new PC, expect the first run to end with failures: it says how to repair each. Hand over what is the person's, in this order:

1. **The `sudo` command, on Ubuntu and Debian.** The installer never runs `sudo`. For the tools that need it, it prints one command, several lines long. Give the person all of it, unchanged, to paste into a terminal.
2. **The GitHub sign-in, on every system.** The GitHub CLI must be signed in for two things: to clone and update a private wiki, and to give each clone that lacks a commit identity one from that account, in that clone alone. The account must be allowed to read the wiki. If `gh auth status` says that it is signed in, as after step 1, there is nothing to do. Otherwise the first run has installed the GitHub CLI, or on Ubuntu and Debian the command above has. The person opens a new terminal and runs `gh auth login`, choosing GitHub.com, HTTPS and the web browser.
   - It may also ask whether git should use the GitHub CLI's sign-in. A yes puts credential helpers for github.com and gist.github.com in their global git config, and no name or email (seen on Ubuntu on 2026-12-24). The installer works with either answer.
3. **Claude Code's first start and sign-in**, if step 1 left it: in a new terminal, after a new login on Ubuntu and Debian. They then point you here again from there, as your own session does not find `claude`.

Then run `python install.py` again, without the choices. The wiki and the identities come with this run, and what failed for want of `claude`.

## 5. The check

```
python install.py --check --json
```

It changes nothing, and exits 0 when no row fails. Each of its `rows` has a `status`:
- `ok`: as it should be.
- `kept`: not as the setup would have it, and no failure. It is the person's own or their choice, or it waits for something, such as a new terminal or the next login. `actual` says which. Some are for the person to settle, such as a memory file that is there twice.
- `FAIL`: do what its `repair` says, or give it to the person if it needs their password, their sign-in or their hand. Then run the installer and the check again.

If a row fails the same way after its repair, stop. Tell the person its `expected`, `actual` and `repair`, and do not work around it.

When nothing fails, tell the person:
- what you installed, what they chose, and which rows are `kept` and why;
- to restart Claude Code, which loads the new settings, and to open a new terminal; where a row says "after your next login", to log out and in;
- that `lead`, typed in a project that has a lead agent, starts it.

## Their projects

Ask which of their other projects, cloned on this PC, they want set up too. Then run the installer with one `--project FOLDER` for each:

```
python install.py --project "C:\dev\FIRST" --project "C:\dev\SECOND"
```

It installs the plugins that the project's settings turn on, shares its memory where there is a synced folder, and gives the clone a commit identity if it has none. The clone must be there first. This is a whole run, and it remembers the project: every later run and check covers it. `--no-project FOLDER` leaves a project out from then on, and uninstalls nothing.

## Updating, and changing a choice

To update, in the clone, on `main`:

```
git pull
python install.py
```

It asks nothing. If it stops and names a choice, a newer version has one more: ask the person and add its option. Then do step 5.

To change a choice, run the installer with that option alone. With an option that starts with `--no-`, the installer sets the thing up no more, and removes nothing that is there. `--check` takes none of the choices, as it goes by those already made.

## A PC that `install.ps1` set up

`install.py` takes over from `install.ps1`, the older installer for Windows, at its first run on the PC. Tell the person before that run:
- With nobody at a terminal, it takes over what the PC had without asking: the projects folder, the wiki, the synced folder in OneDrive, the designer, better-tui and the projects set up there. It prints them under "Your choices, as this PC had them before". To have one otherwise, add its option to that run.
- If the PC has no answer to a choice, it writes nothing and names it, as on a new PC: better-tui, say, where that was never installed. Ask the person that one.
- It takes away the old `lead` and `designer` commands, after a copy into `~/.claude/backups`, and writes its own in `~/.local/bin`: `designer` only if they have the designer.
- From then on `install.ps1` refuses every run but `-Check` there, and the check that counts is `python install.py --check`. Its `-Project` is now `--project`, which is a whole run and is needed only once for each project.

If your own session was started with the `lead` command, have the person start a plain `claude` in a new terminal for this, as the run takes that command's old file away. Update the clone with `git pull`, run `python install.py`, show the person the choices it took, and do step 5.
