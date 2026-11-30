"""PreToolUse hook on the shell tools of the roster's builders, merger and scouts: refuse git and gh commands outside
the role.

Usage: git_guard.py builder | merger | scout   (the hook's JSON on stdin; exit 2 with the reason on stderr refuses it)

every profile: gh is read-only. A known read verb passes on any group (`gh pr view|list|diff|checks|status`, `gh
         issue view`, `gh auth status`, `gh run list`); a REST `gh api` passes with GET and no fields. Every other gh
         call is refused: the lead opens pull requests and writes to GitHub. A git or gh call with no subcommand
         after it (`xargs git`, whose subcommand comes at run time) is refused; `git --version`, `gh --help`, a text
         reader's argument (`grep -c gh`) and a locator's program name (`which git`, `Get-Command gh`) pass.
builder: every push: `git push`, `git send-pack`, `git http-push`, `git subtree push`; every `gh api graphql`.
merger:  every push but `git push [-u] origin <branch>` with a plain branch name that is not main (so no `:`
         refspec, --repo, other remote or push option), moving to main (checkout or switch to it, `-` or `@{-N}`,
         `git rebase <upstream> main`), moving main's ref (`git branch -f main`, `git update-ref refs/heads/main`,
         `git fetch origin x:heads/main`, `git filter-branch -- --all`, `git symbolic-ref HEAD refs/heads/main`),
         changing history where main is checked out (`subtree add/pull/merge`, a `notes` write and `stash pop` too),
         changing history in a command that also moves HEAD, and every `gh api graphql`.
scout:   (the scouts and the verifiers) every git call but a read (an allowlist: status, log, show, diff, grep, a
         fetch into remote-tracking refs, the listing forms of branch, tag, stash, remote, config, worktree, reflog),
         in any folder but a scratch repo: `git init` of a folder under the temp folder, and git writes where git acts
         in such a folder on a repo there (asked of git), pass; a push, a clone and a --global or --system config write
         never do. Every git word is a git call but an argument of a known text reader (grep, rg, echo, cat,
         Select-String and the like), quoted or not: `grep -c git README.md` is a grep, and git after a head the guard
         does not know (`$out = git stash`, `find -exec git`) is a call. A `gh api graphql` query passes only written
         out in single quotes (its own `$variables` allowed), with no mutation.

git is git under any spelling: `git.exe`, a full or quoted path to it, and global options before the subcommand
(`-C <path>`, `--git-dir <dir>`, `-c <k=v>`). A history change is judged by the branch of the folder git acts in: the
hook's cwd, moved by each `cd`/`Set-Location`/`pushd` before it in the command, then by git's own -C, --git-dir and
--work-tree (git itself is asked, with those options). When that folder cannot be resolved (`cd -`, a variable, a
subshell, a quoted command, GIT_DIR set), the history change is refused rather than guessed.

It reads the command's text, as the pre-merge gate does, so it also refuses such text inside quotes: write that text
with the file tool. It stops mistakes, not an agent set on getting round it.

Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal.
What it cannot catch (no python, a syntax error) the agent file's `onFailure: block` refuses."""

import bisect
import json
import os
import re
import subprocess
import sys
import tempfile
import time

WHY = {
    "builder": "a builder's branch reaches the remote only through the merger, so nothing unreviewed is published.",
    "merger": "main changes only through a reviewed pull request, and a forced push can destroy another agent's commits.",
    "scout": "a scout is read-only: it reads git and GitHub and writes neither, in this repo or the wiki clone, whose "
             "notes the lead files and commits. Its probes' fixtures go in scratch repos under the temp folder.",
}
MAIN = ("main", "master")
UNKNOWN = "?"  # a folder the guard cannot resolve
GIT_TIMEOUT = 10  # one `git symbolic-ref`
GIT_BUDGET = 20  # all of one check's git calls, under the hook's own 30 s timeout (a killed hook lets the command run)

# Each pattern matches a word in one way only, so a failed search cannot backtrack exponentially (as in gate.py).
# The git program: `git`, `git.exe`, the end of a path to it (`C:/x/git.exe`, `/usr/bin/git`), and the quote that
# closes a quoted path, escaped inside a quoted command too (`"C:\Program Files\Git\cmd\git.exe" push`, `\"`, `` `" ``).
# At the end of the text too: `xargs git` takes its subcommand at run time.
GIT_WORD = re.compile(r"""(?<![\w.$-])git(?:\.exe)?(?:[\\`]?["'])?(?=\s|$)""", re.IGNORECASE)
# For a scout, a git word is data, not a call, only as an argument of a known text reader, quoted or not
# (`grep -c git README.md`, `rg -n "git push" x`). Why an allowlist: reading where a command starts let git through
# after every head the reading missed (`$out = git stash`, `find -exec git`); a reader missing here only refuses a read.
READERS = frozenset((
    "grep", "egrep", "fgrep", "rg", "findstr", "select-string", "sls", "echo", "write-output", "write-host", "printf",
    "cat", "type", "get-content", "gc", "head", "tail", "wc", "ls", "dir", "get-childitem", "gci",
))
# Before the reader: shell keywords, assignments (`LANG=C`), and wrappers that run their arguments as one program, with
# their options that take a value (`env -u X grep -c git x` is a grep). Why: a value read as the program would take a
# reader's name there; one missing here only makes its value the head, which fails closed.
HEAD_KEYWORDS = frozenset(("if", "then", "else", "elif", "do", "while", "until", "!"))
WRAPPERS = {
    "command": (), "builtin": (), "nohup": (), "exec": ("-a",), "time": ("-f", "-o"),
    "sudo": ("-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T", "-R"),
    "env": ("-C", "-u", "-S", "--chdir", "--unset"),
    "timeout": ("-s", "-k", "--signal", "--kill-after"),
    "nice": ("-n", "--adjustment"),
    "xargs": ("-I", "-L", "-n", "-P", "-d", "-E", "-a", "-s"),
}
ASSIGNMENT = re.compile(r"\w+=\S*")
SHELL_WORD = re.compile(r"\S+")
# Why: a shell or eval anywhere runs text as code (`echo git commit | bash`), so no git word in that command is data.
RUNNER = re.compile(r"(?<![\w.$-])(?:bash|sh|zsh|dash|ksh|fish|pwsh|powershell|cmd|iex|invoke-expression|eval|source|"
                    r"parallel)(?:\.exe)?(?![\w.-])", re.IGNORECASE)
GH_WORD = re.compile(r"""(?<![\w.$-])gh(?:\.exe)?(?:[\\`]?["'])?(?=\s|$)""", re.IGNORECASE)  # gh, as git above
# A program locator and its options before a git or gh word, which it takes as a name (`which git`, `command -v gh`,
# `Get-Command -Name git`). Why in a runner's command too (`pwsh -Command "Get-Command git"`): it prints a path and
# never runs the program.
LOCATOR = re.compile(r"""(?<![\w.$-])(?:which|whereis|where(?:\.exe)?|get-command|gcm|command\s+-v)(?:\s+-\w+)*\s+"""
                     r"""(?:[\\`]?["'])?(?=(?:git|gh)\b)""", re.IGNORECASE)
MUTATION = re.compile(r"\bmutation\b")
REDIRECT = re.compile(r"""(?:[0-9]*|&|\*)(?:>>?|<)&?""")  # matched at a word's start; `*>` is PowerShell's all streams
CONTINUATION = re.compile(r"(?:\\|`)\r?\n")  # Bash `\` and PowerShell backtick line continuations
CD_ARG = r"""(?:"[^"]*"|'[^']*'|[^\s;&|)]+)"""  # stops at a separator: `cd sub; x`
CD_RE = re.compile(  # a folder change the guard can follow: a plain statement of its own
    r"""(?:^|[;&|\n\r(])\s*(?P<word>cd|chdir|pushd|sl|set-location|push-location)(?![\w./\\-])"""
    r"""(?:\s+/d|\s+-(?:path|literalpath))?(?:\s+(?P<arg>%s))?""" % CD_ARG,
    re.IGNORECASE,
)
CD_WORD_RE = re.compile(  # any folder change
    r"""(?<![\w.$/\\-])(?:cd|chdir|pushd|popd|sl|set-location|push-location|pop-location)(?![\w./\\-])""", re.IGNORECASE)
ENV_LOCATION = re.compile(r"\bGIT_(?:DIR|WORK_TREE|COMMON_DIR)\s*=", re.IGNORECASE)  # `GIT_DIR=x git`, `$env:GIT_DIR =`

REWRITES = ("merge", "commit", "reset", "pull", "rebase", "cherry-pick", "revert", "am", "filter-branch", "replace")
PLAIN_PUSH = "`git push origin <integration branch>`"
UNKNOWN_BRANCH = ("changing history where the guard cannot tell the branch (a folder from a variable, `cd -`, a "
                  "subshell, a quoted command, GIT_DIR, a folder git cannot read, or a HEAD move in the same command); "
                  "run it on its own in the integration branch's checkout, with a plain path")
GIT_ASKS = {"--version": "version", "-v": "version", "--help": "help", "-h": "help"}  # Why: git runs them as these
NO_SUBCOMMAND = ("a %s call with no subcommand after it (`xargs %s`), which gets one at run time where the guard cannot "
                 "read it; write the subcommand out")
GH_ASKS = ("--version", "--help", "-h")  # gh's options that run on their own
PLAIN_BRANCH = re.compile(r"[\w.-]+(?:/[\w.-]+)*")  # a branch name, segments split by `/`: one way to match
PUSH_PLAIN_FLAGS = ("-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--progress", "--no-progress",
                    "--porcelain")
PREVIOUS = re.compile(r"@\{-\d+\}")  # `@{-1}`: the previous branch
REBASE_VALUE = ("--onto", "-s", "--strategy", "-X", "--strategy-option", "-x", "--exec", "-C")
FILTER_BRANCH_VALUE = ("--setup", "--env-filter", "--tree-filter", "--index-filter", "--parent-filter", "--msg-filter",
                       "--commit-filter", "--tag-name-filter", "--subdirectory-filter", "--original", "-d",
                       "--state-branch")
SUBTREE_VALUE = ("-P", "--prefix", "-m", "--message", "-b", "--branch", "--onto", "--annotate")
# A history change in these forms only, as REWRITES are in every form: subtree's commits, a notes write, a stash pop.
REWRITE_FORMS = {
    "subtree": (SUBTREE_VALUE, ("add", "pull", "merge")),
    "notes": (("--ref", "-m", "--message", "-F", "--file", "-c", "-C"),
              ("add", "append", "copy", "edit", "merge", "remove", "prune")),
    "stash": ((), ("pop",)),
}
GLOBAL_VALUE = ("--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source", "--super-prefix")
BRANCH_VALUE = ("-u", "--set-upstream-to", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at",
                "--format", "--sort")
BRANCH_RENAME = ("-m", "-M", "--move", "-c", "-C", "--copy", "-d", "-D", "--delete")  # every name is written
# Why: git lists only for these, or when no name is given; -v, --sort and --format beside a name still write it.
BRANCH_LIST = ("-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--show-current")
BRANCH_WRITE = BRANCH_RENAME + ("-f", "--force", "-u", "--set-upstream-to", "--unset-upstream", "--edit-description")
CHECKOUT_CREATE = ("-b", "-B", "--orphan")  # take the new branch's name; a word after it is only the start point
SWITCH_CREATE = ("-c", "-C", "--create", "--force-create", "--orphan")

# A scout's git reads. Every other subcommand is refused, but for the read forms of the few below them.
SCOUT_READS = frozenset((
    "status", "log", "show", "diff", "blame", "annotate", "grep", "ls-files", "ls-tree", "ls-remote", "rev-parse",
    "rev-list", "cat-file", "describe", "shortlog", "merge-base", "for-each-ref", "show-ref", "show-branch", "name-rev",
    "count-objects", "check-ignore", "check-attr", "whatchanged", "range-diff", "cherry", "var", "help", "version",
    "verify-commit", "verify-tag", "diff-tree", "diff-files", "diff-index",
))
TAG_VALUE = ("--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--sort", "--format", "-m",
             "--message", "-F", "--file", "-u", "--local-user")
TAG_LIST = ("-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "-n", "-v", "--verify")
TAG_WRITE = ("-d", "--delete", "-a", "--annotate", "-s", "--sign", "-u", "--local-user", "-f", "--force", "-m",
             "--message", "-F", "--file", "-e", "--edit")
CONFIG_VALUE = ("-f", "--file", "--blob", "--type", "--default", "--comment", "--value")
CONFIG_READ = ("--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool", "--list", "-l")
CONFIG_WRITE = ("--unset", "--unset-all", "--add", "--replace-all", "--rename-section", "--remove-section", "-e", "--edit")
CONFIG_OUTSIDE = ("--global", "--system", "-f", "--file", "--blob")  # a config file outside the repo
INIT_VALUE = ("-b", "--initial-branch", "--template", "--separate-git-dir", "--object-format", "--ref-format")
WORKTREE_VALUE = ("-b", "-B", "--reason")

GH_VALUE = ("-R", "--repo", "--hostname")
# Why: gh is read-only for every profile; only known read verbs pass, so a write gh adds later is refused too.
GH_READ_GROUPS = ("search", "browse", "status", "help", "version", "completion")
GH_READ_VERBS = ("list", "view", "status", "diff", "checks", "watch", "verify", "get")
API_NAMES = {"-X": "method", "--method": "method", "-f": "field", "--raw-field": "field", "-F": "field",
             "--field": "field", "--input": "input", "-H": "other", "--header": "other", "-q": "other", "--jq": "other",
             "-t": "other", "--template": "other", "--hostname": "other", "-p": "other", "--preview": "other",
             "--cache": "other"}  # gh api's options that take a value


# ---- reading the command ----

def scan(text, esc):
    """Per position (and one past the end): (the quote open there or None, the parenthesis depth there). `esc` is the
    shell's escape character (`\\` in Bash, backtick in PowerShell). Heredocs and comments are not understood."""
    states = []
    quote = None
    depth = 0
    skip = False
    for c in text:
        states.append((quote, depth))
        if skip:
            skip = False
        elif c == esc and quote != "'":
            skip = True
        elif quote:
            if c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
    states.append((quote, depth))
    return states


def shell_words(text, start, limit, esc, outer):
    """Shell words from `start`, lazily, as (word with its quotes removed, start, end), up to the end of the call: the
    first separator, `)` or `#` comment outside quotes, the closing `outer` quote when the call sits inside a quoted
    string (`bash -c "git push"`), or `limit`. Escapes stay as they are (Windows paths); the `&` of `2>&1` is no
    separator."""
    word, begin = [], None
    quote = None
    skip = False
    i = start
    while i < limit:
        c = text[i]
        if skip:
            skip = False
        elif c == esc and quote != "'":
            skip = True
        elif quote:
            if c == quote:
                quote = None
                i += 1
                continue
        elif (c == outer or c in ";|\n\r)" or (c == "#" and text[i - 1].isspace())
              or (c == "&" and text[i - 1] != ">" and text[i + 1:i + 2] != ">")):
            break
        elif c in "\"'":
            quote = c
            begin = i if begin is None else begin
            i += 1
            continue
        elif c.isspace():
            if begin is not None:
                yield "".join(word), begin, i
                word, begin = [], None
            i += 1
            continue
        begin = i if begin is None else begin
        word.append(c)
        i += 1
    if begin is not None:
        yield "".join(word), begin, i


def call_words(text, start, limit, esc, outer):
    """shell_words without redirections (`2>&1`, `> out.txt`) and empty words."""
    skip = False
    for w, begin, end in shell_words(text, start, limit, esc, outer):
        redirect = None if skip else REDIRECT.match(text, begin, end)
        if skip or redirect:
            skip = bool(redirect) and redirect.end() == end and text[end - 1] != "&"  # `>`, `2>`: next is the file
        elif w:
            yield w, begin, end


def program_calls(command, states, esc, pattern, head_values=None):
    """Each call of the program `pattern` finds, as (its match, its words, each word's raw text with its quotes).

    A program word inside an earlier call's word, at the same quoting and nesting as that call, is part of that word
    when a path character comes before it (`gh api repos/cli/gh`, `git -C C:/src/git reset`), or anywhere among git's
    head words (its global options and subcommand, `head_values` naming the options that take a value). Any other in
    the same statement starts a call of its own and ends the earlier one (`git push git push`). One inside a quoted
    or nested part (`git commit -m "$(git push)"`) is a call of its own too, and the earlier call keeps that word.
    So each part of the text is read about once, and a long command stays inside the hook's timeout."""
    matches = list(pattern.finditer(command))
    starts = [m.start() for m in matches]
    skip = [False] * len(matches)
    calls = []
    for k, m in enumerate(matches):
        if skip[k]:
            continue
        state = states[m.start()]
        words, raws, head, value_next = [], [], head_values is not None, False
        for w, begin, end in call_words(command, m.end(), len(command), esc, states[m.end()][0]):
            j = bisect.bisect_left(starts, begin, k + 1)
            cut = False
            while j < len(starts) and starts[j] < end:
                if states[starts[j]] == state:
                    if head or command[starts[j] - 1] in "/\\:":
                        skip[j] = True
                    else:
                        cut = True
                j += 1
            if cut:
                break
            words.append(w)
            raws.append(command[begin:end])
            if head:
                if value_next:
                    value_next = False
                elif w in ("-C", "-c") or (w.partition("=")[0] in head_values and "=" not in w):
                    value_next = True
                elif not w.startswith("-"):
                    head = False  # that was the subcommand
        calls.append((m, words, raws))
    return calls


def git_calls(command, states, esc):
    """Each git call: {sub (None when no subcommand follows), args, pos, cds (its -C paths in order), locs ([(--git-dir
    | --work-tree, path)])}."""
    calls = []
    for m, words, _ in program_calls(command, states, esc, GIT_WORD, GLOBAL_VALUE):
        cds, locs, sub, value_of = [], [], None, None
        i = 0
        while i < len(words):
            w = words[i]
            i += 1
            if value_of:
                if value_of == "-C":
                    cds.append(w)
                elif value_of in ("--git-dir", "--work-tree"):
                    locs.append((value_of, w))
                value_of = None
                continue
            name, eq, value = w.partition("=")
            if w in ("-C", "-c") or (name in GLOBAL_VALUE and not eq):
                value_of = w  # Why: its value is the next word, not the subcommand (`git --git-dir .git push`)
            elif name in ("--git-dir", "--work-tree"):
                locs.append((name, value))
            elif w in GIT_ASKS or not w.startswith("-"):
                sub = GIT_ASKS.get(w) or w.lower()
                break
        calls.append({"sub": sub, "args": words[i:], "pos": m.start(), "end": m.end(), "cds": cds, "locs": locs})
    return calls


def read_calls(command, calls, esc, data=None):
    """(a refusal or None, the calls with a subcommand). Why: a git call with no subcommand after it gets one at run
    time (`echo push origin x | xargs git`), past the guard's reading, so it is refused unless a text reader takes the
    word as text (`grep -c git`; `data`, the scout's data words, when already read)."""
    bare = {call["pos"] for call in calls if call["sub"] is None}
    if bare and not bare <= (data_words(command, esc) if data is None else data):
        return NO_SUBCOMMAND % ("git", "git"), []
    return None, [call for call in calls if call["sub"] is not None]


def is_main(ref):
    return ref.lower().removeprefix("refs/heads/") in MAIN


def writes_main(ref):
    """A ref that git may write as main: its last segment is main or master (`heads/main` matches refs/heads/main),
    unless it is a remote-tracking ref or a tag."""
    ref = ref.lower()
    return not ref.startswith(("refs/remotes/", "refs/tags/")) and ref.rsplit("/", 1)[-1] in MAIN


def option_parts(args, values):
    """(names, flags) of a subcommand's arguments: `values` take the next word (or `--x=v`, or `-mv` attached); a short
    cluster (`-vf`) gives one flag per letter."""
    names, flags = [], set()
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg.startswith("--"):
            flags.add(arg.split("=", 1)[0])
            if arg in values:
                i += 1
        elif arg.startswith("-") and len(arg) > 1:
            flags.update("-" + c for c in arg[1:])
            if arg in values:
                i += 1
        else:
            names.append(arg)
    return names, flags


# ---- the merger's checks ----

def push_problem(args):
    """The merger pushes one way only: `git push [-u] origin <branch>`, one plain branch name that is not main. Every
    other form is refused (a refspec with `:`, --repo, another remote, push options); the common mistakes get their
    own reason."""
    positional, other = [], None
    for arg in args:
        name = arg.split("=", 1)[0]
        if not arg.startswith("-") or len(arg) == 1:
            positional.append(arg)
        elif name in ("--force", "--force-with-lease", "--force-if-includes", "--mirror") or (
                not arg.startswith("--") and "f" in arg):
            return "a forced push (%s)" % name
        elif name in ("--all", "--branches"):
            return "a push of every branch (%s), main among them" % name
        elif name == "--delete" or (not arg.startswith("--") and "d" in arg):
            return "deleting a remote branch"
        elif arg not in PUSH_PLAIN_FLAGS:
            other = other or name
    if len(positional) < 2:
        return "a push that names no branch; name the branch: " + PLAIN_PUSH
    for spec in positional[1:]:
        src, _, dst = spec.lstrip("+").partition(":")
        if spec.startswith("+"):
            return "a forced push (%s)" % spec
        if spec.startswith(":"):
            return "deleting a remote branch"
        if "*" in spec:
            return "a push of a glob refspec (%s), which pushes main too" % spec
        if writes_main(dst or src) or writes_main(src):
            return "a push of main (%s)" % spec
        if (dst or src).removeprefix("refs/heads/") in ("HEAD", "@"):
            return "a push of %s; name the branch: %s" % (dst or src, PLAIN_PUSH)
    # Why: one plain form leaves nothing to misread; a variant the guard does not know is refused, not parsed.
    if other:
        return "a push with %s; the merger pushes only %s" % (other, PLAIN_PUSH)
    if positional[0] != "origin" or len(positional) != 2 or not PLAIN_BRANCH.fullmatch(positional[1]) \
            or positional[1].startswith("refs/"):
        return "a push of %s; the merger pushes only %s" % (" ".join(positional), PLAIN_PUSH)
    return None


def publishes(sub, args):
    """git calls that publish other than `git push`: send-pack, http-push, `git subtree push`."""
    return sub in ("send-pack", "http-push") or (sub == "subtree" and option_parts(args, SUBTREE_VALUE)[0][:1] == ["push"])


def rewrites(sub, args):
    """A call that changes the history of the branch checked out where it acts."""
    if sub in REWRITE_FORMS:
        values, forms = REWRITE_FORMS[sub]
        return option_parts(args, values)[0][:1] in [[form] for form in forms]
    return sub in REWRITES


def previous_branch(sub, args):
    """`git checkout -`, `git switch @{-1}`: the previous branch, which may be main and cannot be resolved from text.
    Not `git checkout @{-1} -- <paths>`, which only restores files."""
    if "--" in args:
        k = args.index("--")
        if sub == "checkout" and args[k + 1:]:
            return False
        args = args[:k]
    return any(a == "-" or PREVIOUS.fullmatch(a) for a in args)


def rebase_problem(args):
    """`git rebase <upstream> <branch>` (or `--root <branch>`) checks <branch> out first, so a main <branch> is a move to
    main; `-` and `@{-N}` there cannot be resolved. Fires before the history check, as the cwd is not on main yet."""
    names, flags = option_parts(args, REBASE_VALUE)
    branch = names[0:1] if "--root" in flags else names[1:2]
    for name in branch:
        if name == "-" or PREVIOUS.fullmatch(name):
            return "rebasing the previous branch (%s), which the guard cannot resolve; name the branch" % name
        if writes_main(name):
            return "moving to main (git rebase checks out %s first); the merger stays on the integration branch" % name
    return None


def moves_head(sub, args):
    """A call that moves HEAD to another branch or commit: switch, checkout (but a restore of paths), a symbolic-ref
    write, a rebase of a named branch, bisect, `update-ref --no-deref HEAD`."""
    if sub == "checkout":
        return not ("--" in args and args[args.index("--") + 1:])
    if sub == "symbolic-ref":
        return len(option_parts(args, ("-m",))[0]) >= 2
    if sub == "rebase":
        names, flags = option_parts(args, REBASE_VALUE)
        return len(names) >= (1 if "--root" in flags else 2)
    if sub == "update-ref":
        return "--no-deref" in args
    return sub in ("switch", "bisect")


def filter_branch_problem(args):
    """`git filter-branch ... -- --all` or naming main rewrites main from any branch."""
    names, flags = option_parts(args, FILTER_BRANCH_VALUE)
    if flags.intersection(("--all", "--branches")) or any(writes_main(n) for n in names):
        return "rewriting main with git filter-branch"
    return None


def moves_to_main(sub, args):
    """`git checkout main`, `git switch -C master`, `git checkout -b main`; not `git checkout main -- <paths>`, which
    only restores files, nor main as a new branch's start point (`git checkout -b feature main`)."""
    if "--" in args:
        k = args.index("--")
        if sub == "checkout" and args[k + 1:]:
            return False
        args = args[:k]
    create = CHECKOUT_CREATE if sub == "checkout" else SWITCH_CREATE
    for k, arg in enumerate(args):
        name, eq, value = arg.partition("=")
        if arg in create:
            return is_main(args[k + 1]) if k + 1 < len(args) else False
        if name in create and eq and name.startswith("--"):
            return is_main(value)
        if not arg.startswith("--") and arg[:2] in create and len(arg) > 2:  # `-bfeature`
            return is_main(arg[2:])
    return any(is_main(a) for a in args)


def branch_problem(args):
    """`git branch -f main x`, `-m`/`-M`/`-c`/`-C` either side, `-d`/`-D`, or creating main; not listing or a start point."""
    names, flags = option_parts(args, BRANCH_VALUE)
    if flags.intersection(BRANCH_RENAME):
        written = names
    elif flags.intersection(BRANCH_LIST):
        written = []
    else:
        written = names[:1]  # `git branch [-f] <name> [<start>]` writes only <name>
    return "moving main's ref (git branch)" if any(is_main(n) for n in written) else None


def update_ref_target(args):
    """The ref `git update-ref` writes; None for --stdin, whose refs come from stdin, out of the guard's sight."""
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg == "-m":
            i += 1
        elif arg == "--stdin":
            return None
        elif not arg.startswith("-"):
            return arg
    return ""


def fetch_problem(args):
    """A fetch or pull refspec that writes local main (`main:main`, `. HEAD:main`, `refs/heads/*:refs/heads/*`)."""
    for arg in args:
        if arg.startswith("-") or ":" not in arg:
            continue
        dst = arg.rsplit(":", 1)[1]
        if writes_main(dst) or ("*" in dst and not dst.startswith(("refs/remotes/", "refs/tags/"))):
            return "fetching into main (%s)" % arg
    return None


def norm_dir(path, cwd):
    """A folder as a native path: expands ~, maps Git Bash /c/x to C:/x, resolves a relative path against cwd (when
    given). UNKNOWN for a variable or substitution, `-`, a relative path against an UNKNOWN cwd and, on Windows, a
    path rooted without a drive (`/tmp`: Git Bash and PowerShell map it differently) or a drive without a root (`C:x`)."""
    if not path or path == "-" or any(c in path for c in "$%`"):
        return UNKNOWN
    if path == "~" or path.startswith(("~/", "~\\")):
        path = os.path.expanduser(path)
    if os.name == "nt":
        m = re.match(r"^/([A-Za-z])(?:/(.*))?$", path)
        if m:
            path = "%s:/%s" % (m.group(1), m.group(2) or "")
        elif re.match(r"^[/\\](?![/\\])", path) or (os.path.splitdrive(path)[0] and not os.path.isabs(path)):
            return UNKNOWN
    if cwd and not os.path.isabs(path):
        if cwd == UNKNOWN:
            return UNKNOWN
        path = os.path.join(cwd, path)
    return os.path.normpath(path)


def dirs_at(command, positions, cwd, states):
    """The folder each call at `positions` (ascending) runs in: cwd, moved by each `cd`/`Set-Location`/`pushd` before
    it. UNKNOWN from a move the guard cannot resolve, or one that is not a plain statement of its own (inside
    parentheses or quotes, `popd`, a bare `cd`)."""
    plain = {m.start("word"): m for m in CD_RE.finditer(command)}
    moves = list(CD_WORD_RE.finditer(command))
    out, d, k = [], cwd, 0
    for pos in positions:
        while k < len(moves) and moves[k].start() < pos:
            w = moves[k]
            k += 1
            m = plain.get(w.start())
            quote, depth = states[w.start()]
            if m is None or quote or depth or m.group("arg") is None or m.end() > pos:
                d = UNKNOWN
            else:
                d = norm_dir(m.group("arg").strip("\"'"), d)
        out.append(d)
    return out


def branch_at(d, locs, deadline):
    """The branch checked out where a git call acts: git itself is asked, with the call's --git-dir and --work-tree.
    None on a detached HEAD; UNKNOWN when the folder is unresolved or missing, or git gives no clear answer."""
    if d == UNKNOWN or any(v == UNKNOWN for _, v in locs) or not os.path.isdir(d):
        return UNKNOWN
    timeout = min(GIT_TIMEOUT, deadline - time.monotonic())
    if timeout < 1:
        return UNKNOWN
    try:
        p = subprocess.run(["git", *("%s=%s" % loc for loc in locs), "symbolic-ref", "-q", "--short", "HEAD"], cwd=d,
                           stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN
    if p.returncode == 0:
        return p.stdout.strip()
    return None if p.returncode == 1 else UNKNOWN  # 1: a detached HEAD, on no branch


def history_problem(command, cwd, states, calls):
    deadline = time.monotonic() + GIT_BUDGET
    env_moved = ENV_LOCATION.search(command)
    seen = {}
    for call, d in zip(calls, dirs_at(command, [call["pos"] for call in calls], cwd, states)):
        if env_moved:
            d = UNKNOWN
        for path in call["cds"]:
            d = norm_dir(path, d)  # several -C stack, as in git
        locs = tuple((name, norm_dir(value, None)) for name, value in call["locs"])
        if (d, locs) not in seen:
            seen[(d, locs)] = branch_at(d, locs, deadline)
        branch = seen[(d, locs)]
        if branch == UNKNOWN:
            return UNKNOWN_BRANCH
        if branch and is_main(branch):
            return "changing history on main, the branch git acts on from %s; work in the integration branch's checkout" % d
    return None


# ---- gh ----

def gh_calls(command, states, esc):
    """Each gh call as (its start, its words, their raw text) (program_calls: `gh api repos/cli/gh -X DELETE` is one
    call)."""
    return [(m.start(), words, raws) for m, words, raws in program_calls(command, states, esc, GH_WORD)]


def shell_fills(raw):
    """Whether the shell fills in part of a word: a `$` or backtick outside single quotes (`$Q`, `"$Q"`, `$(...)`)."""
    quote = None
    for c in raw:
        if quote == "'":
            quote = None if c == "'" else quote
        elif c in "$`":
            return True
        elif c == quote:
            quote = None
        elif quote is None and c in "\"'":
            quote = c
    return False


def gh_command(words):
    """(group, verb): gh's first two positionals (`pr merge`, `api <endpoint>`), past -R/--repo and its value."""
    found = []
    i = 0
    while i < len(words) and len(found) < 2:
        w = words[i]
        i += 1
        if w in GH_VALUE:
            i += 1
        elif not w.startswith("-"):
            found.append(w.lower())
    return (found + [None, None])[:2]


def api_problem(words, raws, graphql):
    """Why a `gh api` call is refused, or None for a read. REST writes with a method other than GET, else with fields or
    --input (gh then sends POST). GraphQL, always POST, passes only where `graphql` allows it, with every query written
    out: no mutation, no part the shell fills in (`$Q`, `$(...)`), no `-F query=@file` or --input."""
    method, fields, body, positional = None, [], False, []
    i = 0
    while i < len(words):
        w, raw = words[i], raws[i]
        i += 1
        if w.startswith("--"):
            name, eq, value = w.partition("=")
        elif w.startswith("-") and len(w) > 1:
            name, value = w[:2], w[2:].removeprefix("=")
            eq = bool(value)
        else:
            positional.append(w)
            continue
        name = API_NAMES.get(name)
        if name is None:
            continue
        if not eq:
            value, raw = (words[i], raws[i]) if i < len(words) else ("", "")
            i += 1
        if name == "method":
            method = value.upper()
        elif name == "field":
            fields.append((value, raw))
        elif name == "input":
            body = True
    if (positional[1:2] or [""])[0].lower().rstrip("/").endswith("graphql"):
        # Why: a builder or the merger has no use for GraphQL, and a mutation hides in a shell variable (`query=$q`).
        if not graphql:
            return "gh api graphql; a builder or the merger reads GitHub through gh pr, gh issue and a REST GET"
        queries = [(f.partition("=")[2], raw) for f, raw in fields if f.partition("=")[0] == "query"]
        # Why: a GraphQL `$variable` in single quotes is the query's own; anywhere else the shell fills it in.
        if body or any(q.startswith("@") or shell_fills(raw) or MUTATION.search(q) for q, raw in queries):
            return ("a GraphQL query the guard cannot read as a read (a mutation, a shell variable, a file); write the "
                    "query out in single quotes")
        return None
    if (method != "GET") if method else (bool(fields) or body):
        return "a GitHub write through gh api; writes to GitHub are the lead's"
    return None


def gh_problem(words, raws, graphql):
    """gh is read-only for every profile: a known read verb passes, anything else is refused."""
    group, verb = gh_command(words)
    if group == "api":
        # Why: REST and GraphQL reach every write gh pr has, and more (a commit through contents/, a merge into main).
        return api_problem(words, raws, graphql)
    if group is None or verb is None or group in GH_READ_GROUPS or verb in GH_READ_VERBS:
        return None
    if group == "pr" and verb == "merge":
        return "merging a pull request; that is the lead's, after the pre-merge review"
    if group == "pr":
        return "a pull request %s; pull requests are the lead's" % verb
    return "a GitHub write (gh %s %s); gh is read-only here, writes to GitHub are the lead's" % (group, verb)


def first_gh_problem(command, states, esc, graphql=False):
    bare = set()
    for pos, words, raws in gh_calls(command, states, esc):
        if gh_command(words)[0] is None and not set(GH_ASKS).intersection(words):
            bare.add(pos)  # Why: as a git call with no subcommand (read_calls), gh's comes at run time (`xargs gh`)
            continue
        problem = gh_problem(words, raws, graphql)
        if problem:
            return problem
    if bare and not bare <= data_words(command, esc):
        return NO_SUBCOMMAND % ("gh", "gh")
    return None


# ---- the profiles ----

def scout_git_problem(sub, args):
    """None when a git call only reads: an allowlist, so an alias or a subcommand the guard does not know is refused."""
    if sub in SCOUT_READS:
        return None
    first = next((a for a in args if not a.startswith("-")), None)
    if sub == "branch":
        names, flags = option_parts(args, BRANCH_VALUE)
        reads = bool(flags.intersection(BRANCH_LIST)) or not (names or flags.intersection(BRANCH_WRITE))
    elif sub == "tag":
        names, flags = option_parts(args, TAG_VALUE)
        reads = not flags.intersection(TAG_WRITE) and (not names or bool(flags.intersection(TAG_LIST)))
    elif sub == "config":
        names, flags = option_parts(args, CONFIG_VALUE)
        reads = not flags.intersection(CONFIG_WRITE) and (
            bool(flags.intersection(CONFIG_READ)) or names[:1] in (["get"], ["list"])
            or (len(names) == 1 and names[0] not in ("set", "unset", "edit", "rename-section", "remove-section")))
    elif sub == "symbolic-ref":
        names, flags = option_parts(args, ("-m",))
        reads = len(names) == 1 and not flags.intersection(("-d", "--delete"))
    elif sub == "fetch":
        # Why: a fetch updates only remote-tracking refs, unless a refspec names a local ref (`main:main`).
        reads = not any(":" in a for a in args) and not {"-u", "--update-head-ok"}.intersection(args)
    else:
        reads = {"stash": first in ("list", "show"), "worktree": first == "list",
                 "remote": first in (None, "show", "get-url"),
                 "reflog": first not in ("expire", "delete", "drop", "write")}.get(sub, False)
    return None if reads else ("a git write (git %s); a scout changes no repository but a scratch one of its own: "
                               "`git init` it under %s by its full path, and never push" % (sub, scratch_root()))


def scratch_root():
    """The temp folder, the one place a scout's own repos live (the session's scratchpad is inside it)."""
    return os.path.normcase(os.path.realpath(tempfile.gettempdir()))


def in_scratch(path):
    """Whether a folder lies inside the temp folder (not the folder itself), links and 8.3 short names resolved."""
    if not path or path == UNKNOWN:
        return False
    root, real = scratch_root(), os.path.normcase(os.path.realpath(path))
    try:
        return real != root and os.path.commonpath([real, root]) == root
    except ValueError:  # another drive
        return False


def git_dir_at(d, locs, deadline):
    """The repository a git call in folder `d` acts on (git itself is asked, from the nearest folder that exists):
    its git dir, None when there is none yet, UNKNOWN when git gives no clear answer."""
    while not os.path.isdir(d) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    timeout = min(GIT_TIMEOUT, deadline - time.monotonic())
    if timeout < 1:
        return UNKNOWN
    try:
        p = subprocess.run(["git", *("%s=%s" % loc for loc in locs), "rev-parse", "--absolute-git-dir"], cwd=d,
                           stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN
    if p.returncode == 0 and p.stdout.strip():
        return p.stdout.strip()
    return None if "not a git repository" in p.stderr else UNKNOWN


def scratch_write(call, d, deadline):
    """Whether a scout's git write stays inside a scratch repo of its own under the temp folder: the folder git acts in
    (with -C, --git-dir, --work-tree), the repository it finds there, and a new repo's or worktree's folder. Never a
    push or a clone, and never the user's or the system's git config."""
    sub, args = call["sub"], call["args"]
    if sub in ("push", "send-pack", "http-push", "clone") or publishes(sub, args):
        return False  # Why: a scratch repo's remote can be GitHub; a scout publishes nothing
    if sub == "config" and option_parts(args, CONFIG_VALUE)[1].intersection(CONFIG_OUTSIDE):
        return False  # Why: --global and --system write the user's or the PC's git config, outside any scratch repo
    for path in call["cds"]:
        d = norm_dir(path, d)
    locs = tuple((name, norm_dir(value, d)) for name, value in call["locs"])
    if sub == "init":  # the new repo's folder, wherever git starts
        names, flags = option_parts(args, INIT_VALUE)
        return not locs and "--separate-git-dir" not in flags and in_scratch(norm_dir(names[0], d) if names else d)
    if not in_scratch(d) or not all(in_scratch(value) for _, value in locs):
        return False
    if sub == "worktree" and option_parts(args, WORKTREE_VALUE)[0][:1] == ["add"]:
        names = option_parts(args, WORKTREE_VALUE)[0]
        if len(names) < 2 or not in_scratch(norm_dir(names[1], d)):
            return False
    found = git_dir_at(d, locs, deadline)
    # Why: a folder under temp may still belong to a repo elsewhere (a worktree, a parent folder's repo)
    return found is None or (found != UNKNOWN and in_scratch(found))


def reader_head(command, start, end, heads):
    """Whether the command that starts at `start` is a known text reader's, from its words before `end`; `heads`
    caches each found head by its start, so each command's head is read once."""
    if start in heads:
        return heads[start]
    options, value = None, False
    for m in SHELL_WORD.finditer(command, start, end):
        w = m.group()
        if value:
            value = False
        elif options is not None and (w.startswith("-") or w[0].isdigit() or w == "{}"):
            value = w in options
        else:
            options = None
            low = w.lower()
            name = low.removesuffix(".exe")
            if low in HEAD_KEYWORDS or ASSIGNMENT.fullmatch(w):
                continue
            if name in WRAPPERS:
                options = WRAPPERS[name]
                continue
            heads[start] = name in READERS
            return heads[start]
    return False  # no head before the git word: git is the program


def data_words(command, esc):
    """The starts of the git and gh words that are plainly data: a locator's program name (LOCATOR), and arguments of
    a known text reader, in its quotes too, but not in a command nested inside them (`echo "$(git commit)"`) nor in a
    command that runs text as code."""
    located = {m.end() for m in LOCATOR.finditer(command)}
    if RUNNER.search(command):
        return located
    marks = {m.start() for pattern in (GIT_WORD, GH_WORD) for m in pattern.finditer(command)}
    data, heads, stack = located, {}, []
    start, nested, quote, skip = 0, False, None, False
    for i, c in enumerate(command):
        if i in marks and not nested and reader_head(command, start, i, heads):
            data.add(i)
        if skip:
            skip = False
        elif c == esc and quote != "'":
            skip = True
        elif quote:
            if c == quote:
                quote = None
            elif quote == '"' and (c == "`" or command.startswith("$(", i)):
                nested = True  # Why: a command substitution in a double-quoted string runs; the guard does not follow it
        elif c in "\"'":
            quote = c
        elif c in "({":
            stack.append((start, nested))
            start, nested = i + 1, False
        elif c in ")}":
            start, nested = stack.pop() if stack else (i + 1, False)
        elif c in ";|&\n\r`":
            start, nested = i + 1, False
    return data


def scout_problem(command, cwd, esc):
    states = scan(command, esc)
    # Why: a scout's every git subcommand but a read is refused, so a git word a reader takes as text
    # (`grep -c git README.md`) read as git would refuse a read. Every other git word is a call.
    data = data_words(command, esc)
    problem, calls = read_calls(command, git_calls(command, states, esc), esc, data)
    if problem:
        return problem
    calls = [call for call in calls if call["pos"] not in data]
    dirs =dirs_at(command, [call["pos"] for call in calls], cwd, states)
    env_moved = ENV_LOCATION.search(command)
    deadline = time.monotonic() + GIT_BUDGET
    for call, d in zip(calls, dirs):
        problem = scout_git_problem(call["sub"], call["args"])
        if problem and (env_moved or not scratch_write(call, d, deadline)):
            return problem
    return first_gh_problem(command, states, esc, graphql=True)


def builder_problem(command, cwd, esc):
    states = scan(command, esc)
    problem, calls = read_calls(command, git_calls(command, states, esc), esc)
    if problem:
        return problem
    for call in calls:
        if call["sub"] == "push" or publishes(call["sub"], call["args"]):
            return "a push (git %s); commit on your branch and report, the merger carries it" % call["sub"]
    return first_gh_problem(command, states, esc)


def merger_problem(command, cwd, esc):
    states = scan(command, esc)
    problem = first_gh_problem(command, states, esc)
    if not problem:
        problem, calls = read_calls(command, git_calls(command, states, esc), esc)
    if problem:
        return problem
    history, movers = [], []
    for call in calls:
        sub, args = call["sub"], call["args"]
        problem = None
        if sub == "push":
            problem = push_problem(args)
        elif publishes(sub, args):
            problem = "a push (git %s); the merger pushes only %s" % (sub, PLAIN_PUSH)
        elif sub in ("checkout", "switch") and previous_branch(sub, args):
            problem = "switching to the previous branch (`-`, `@{-N}`), which the guard cannot resolve; name the branch"
        elif sub in ("checkout", "switch") and moves_to_main(sub, args):
            problem = "moving to main; the merger stays on the integration branch"
        elif sub == "rebase":
            problem = rebase_problem(args)
        elif sub == "filter-branch":
            problem = filter_branch_problem(args)
        elif sub == "symbolic-ref":
            names = option_parts(args, ("-m",))[0]
            if len(names) >= 2 and writes_main(names[1]):
                problem = "moving to main (git symbolic-ref %s); the merger stays on the integration branch" % names[1]
        elif sub == "branch":
            problem = branch_problem(args)
        elif sub == "update-ref":
            target = update_ref_target(args)
            if target is None:
                problem = "git update-ref --stdin, whose refs the guard cannot see"
            elif writes_main(target):
                problem = "moving main's ref (git update-ref %s)" % target
            elif target.upper() == "HEAD":
                history.append(call)  # moves whichever branch is checked out there
        if sub in ("fetch", "pull"):
            problem = problem or fetch_problem(args)
        if problem:
            return problem
        if rewrites(sub, args):
            history.append(call)
        if moves_head(sub, args):
            movers.append(call)
    # Why: the branch is read before the command runs, so after a HEAD move in it (`git checkout $b && git commit`)
    # the guard cannot tell where a history change lands. Anywhere in the command, as a nested move runs first; a
    # rebase's own checkout of its named branch (never main, refused above) does not count against itself.
    if any(m is not h for m in movers for h in history):
        return UNKNOWN_BRANCH
    return history_problem(command, cwd, states, history)


PROFILES = {"builder": builder_problem, "merger": merger_problem, "scout": scout_problem}


def main(argv):
    profile = argv[1] if len(argv) > 1 else ""
    if profile not in PROFILES:
        print("git_guard: guard error: unknown profile %r (builder, merger or scout). Refusing, to stay safe." % profile,
              file=sys.stderr)
        return 2
    # Why: Claude Code sends UTF-8, and `python -I -S` ignores PYTHONUTF8, so a text stdin decodes with the code page.
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the hook input is not an object")
    command = (data.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return 0  # not a shell call
    esc = "`" if data.get("tool_name") == "PowerShell" else "\\"
    problem = PROFILES[profile](CONTINUATION.sub(" ", command), data.get("cwd") or os.getcwd(), esc)
    if problem:
        print(
            "Refused by git_guard (%s): %s.\nWhy: %s\n"
            "If that was text and not a command, write it with the file tool. If you need the command itself, report it; do not route around the guard."
            % (profile, problem, WHY[profile]),
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.stderr.reconfigure(errors="backslashreplace")  # a reason holding text the code page lacks still prints
        sys.exit(main(sys.argv))
    except Exception as e:  # fail closed: a crash (exit 1) would let the call through
        print("git_guard: guard error (%s: %s). Refusing, to stay safe; report this to the lead." % (type(e).__name__, e), file=sys.stderr)
        sys.exit(2)
