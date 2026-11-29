"""PreToolUse hook on the shell tools of the roster's builders and merger: refuse git and gh commands outside the role.

Usage: git_guard.py builder | merger   (the hook's JSON on stdin; exit 2 with the reason on stderr refuses the call)

builder: every `git push` and every write to a pull request.
merger:  a forced push, a push that names main or master or a `*` refspec, a push that names no branch, a remote
         branch delete, moving to main, moving main's ref (`git branch -f main`, `git update-ref refs/heads/main`,
         `git fetch origin x:main`), changing history where main is checked out, and merging a pull request.

git is git under any spelling: `git.exe`, a full or quoted path to it, and global options before the subcommand
(`-C <path>`, `--git-dir <dir>`, `-c <k=v>`). A history change is judged by the branch of the folder git acts in: the
hook's cwd, moved by each `cd`/`Set-Location`/`pushd` before it in the command, then by git's own -C, --git-dir and
--work-tree (git itself is asked, with those options). When that folder cannot be resolved (`cd -`, a variable, a
subshell, a quoted command, GIT_DIR set), the history change is refused rather than guessed.

It reads the command's text, as the pre-merge gate does, so it also refuses such text inside quotes: write that text
with the file tool. It stops mistakes, not an agent set on getting round it.

Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal."""

import bisect
import json
import os
import re
import subprocess
import sys
import time

WHY = {
    "builder": "a builder's branch reaches the remote only through the merger, so nothing unreviewed is published.",
    "merger": "main changes only through a reviewed pull request, and a forced push can destroy another agent's commits.",
}
MAIN = ("main", "master")
UNKNOWN = "?"  # a folder the guard cannot resolve
GIT_TIMEOUT = 10  # one `git symbolic-ref`
GIT_BUDGET = 20  # all of one check's git calls, under the hook's own 30 s timeout (a killed hook lets the command run)

# Each pattern matches a word in one way only, so a failed search cannot backtrack exponentially (as in gate.py).
# The git program: `git`, `git.exe`, the end of a path to it (`C:/x/git.exe`, `/usr/bin/git`), and the quote that
# closes a quoted path, escaped inside a quoted command too (`"C:\Program Files\Git\cmd\git.exe" push`, `\"`, `` `" ``).
GIT_WORD = re.compile(r"""(?<![\w.$-])git(?:\.exe)?(?:[\\`]?["'])?(?=\s)""", re.IGNORECASE)
GH = r"""\bgh(?:\.exe)?["']?\s+"""
PR_WRITE = re.compile(GH + r"pr\s+(create|merge|close|edit|ready|reopen|review|comment)\b", re.IGNORECASE)
PR_MERGE = re.compile(GH + r"pr\s+merge\b|" + GH + r"api\b[^\n]*pulls/\d+/merge", re.IGNORECASE)
REDIRECT = re.compile(r"""(?:[0-9]*|&)(?:>>?|<)&?""")  # matched at a word's start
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

REWRITES = ("merge", "commit", "reset", "pull", "rebase", "cherry-pick", "revert", "am")
GLOBAL_VALUE = ("--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source", "--super-prefix")
PUSH_VALUE = ("-o", "--push-option", "--repo", "--receive-pack", "--exec")
BRANCH_VALUE = ("-u", "--set-upstream-to", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at",
                "--format", "--sort")
BRANCH_RENAME = ("-m", "-M", "--move", "-c", "-C", "--copy", "-d", "-D", "--delete")  # every name is written
BRANCH_LIST = ("-l", "--list", "-a", "--all", "-r", "--remotes", "-v", "--verbose", "--show-current",
               "--unset-upstream", "--edit-description") + BRANCH_VALUE  # names are patterns or config, not writes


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


def git_calls(command, states, esc):
    """Each git call: {sub, args, pos, cds (its -C paths in order), locs ([(--git-dir | --work-tree, path)])}.

    A call's arguments stop at the next git word, so each part of the text is read once (a long command stays inside
    the hook's timeout); a git word among a call's options is a path in them (`git -C C:/src/git reset`), not a call."""
    matches = list(GIT_WORD.finditer(command))
    starts = [m.start() for m in matches]
    calls = []
    taken = 0
    for k, m in enumerate(matches):
        if m.start() < taken:
            continue
        outer = states[m.end()][0]
        cds, locs, sub, value_of = [], [], None, None
        taken = sub_end = m.end()
        for w, begin, end in call_words(command, m.end(), len(command), esc, outer):
            taken = end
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
            elif not w.startswith("-"):
                sub, taken, sub_end = w.lower(), begin, end
                break
        if sub is None:
            continue
        j = bisect.bisect_left(starts, taken, k + 1)
        limit = starts[j] if j < len(starts) else len(command)
        args = [w for w, _, _ in call_words(command, sub_end, limit, esc, outer)]
        calls.append({"sub": sub, "args": args, "pos": m.start(), "cds": cds, "locs": locs})
    return calls


def is_main(ref):
    return ref.lower().removeprefix("refs/heads/") in MAIN


# ---- the merger's checks ----

def push_problem(args):
    positional = []
    named_repo = False
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        name = arg.split("=", 1)[0]
        if arg in PUSH_VALUE:
            named_repo = named_repo or arg == "--repo"
            i += 1
        elif arg.startswith("--"):
            if name == "--repo":
                named_repo = True
            elif name in ("--force", "--force-with-lease", "--force-if-includes", "--mirror"):
                return "a forced push (%s)" % name
            elif name in ("--all", "--branches"):
                return "a push of every branch (%s), main among them" % name
            elif name == "--delete":
                return "deleting a remote branch"
        elif arg.startswith("-") and len(arg) > 1:
            if "f" in arg:
                return "a forced push (%s)" % arg
            if "d" in arg:
                return "deleting a remote branch"
        else:
            positional.append(arg)
    # Why: --repo names the remote, so every positional is a refspec (`git push --repo origin b`).
    refspecs = positional if named_repo else positional[1:]
    if not refspecs:
        return "a push that names no branch; name the branch: git push origin <integration branch>"
    for spec in refspecs:
        if spec.startswith("+"):
            return "a forced push (%s)" % spec
        if spec.startswith(":"):
            return "deleting a remote branch"
        if "*" in spec:
            return "a push of a glob refspec (%s), which pushes main too" % spec
        src, _, dst = spec.partition(":")
        dst = dst or src
        if is_main(dst):
            return "a push to %s" % dst.removeprefix("refs/heads/")
        if is_main(src):
            return "a push of %s (%s)" % (src.removeprefix("refs/heads/"), spec)
        if dst.removeprefix("refs/heads/") in ("HEAD", "@"):
            return "a push of %s; name the branch: git push origin <integration branch>" % dst
    return None


def moves_to_main(sub, args):
    """`git checkout main`, `git switch -C master`; not `git checkout main -- <paths>`, which only restores files."""
    if "--" in args:
        k = args.index("--")
        if sub == "checkout" and args[k + 1:]:
            return False
        args = args[:k]
    return any(is_main(a) for a in args)


def branch_problem(args):
    """`git branch -f main x`, `-m`/`-M`/`-c`/`-C` either side, `-d`/`-D`, or creating main; not listing or a start point."""
    names, flags = [], set()
    i = 0
    while i < len(args):
        arg = args[i]
        i += 1
        if arg.startswith("--"):
            flags.add(arg.split("=", 1)[0])
            if arg in BRANCH_VALUE:
                i += 1
        elif arg.startswith("-") and len(arg) > 1:
            flags.update("-" + c for c in arg[1:])
            if arg == "-u":
                i += 1
        else:
            names.append(arg)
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
        if is_main(dst) or ("*" in dst and not dst.startswith(("refs/remotes/", "refs/tags/"))):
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
            return ("changing history where the guard cannot tell the branch (a folder from a variable, `cd -`, a "
                    "subshell, a quoted command, GIT_DIR, or a folder git cannot read); run it in the integration "
                    "branch's checkout, with a plain path")
        if branch and is_main(branch):
            return "changing history on main, the branch git acts on from %s; work in the integration branch's checkout" % d
    return None


def builder_problem(command, cwd, esc):
    if any(call["sub"] == "push" for call in git_calls(command, scan(command, esc), esc)):
        return "a push; commit on your branch and report, the merger carries it"
    m = PR_WRITE.search(command)
    if m:
        return "a pull request %s; pull requests are the lead's" % m.group(1).lower()
    return None


def merger_problem(command, cwd, esc):
    if PR_MERGE.search(command):
        return "merging a pull request; that is the lead's, after the pre-merge review"
    states = scan(command, esc)
    history = []
    for call in git_calls(command, states, esc):
        sub, args = call["sub"], call["args"]
        problem = None
        if sub == "push":
            problem = push_problem(args)
        elif sub in ("checkout", "switch") and moves_to_main(sub, args):
            problem = "moving to main; the merger stays on the integration branch"
        elif sub == "branch":
            problem = branch_problem(args)
        elif sub == "update-ref":
            target = update_ref_target(args)
            if target is None:
                problem = "git update-ref --stdin, whose refs the guard cannot see"
            elif is_main(target):
                problem = "moving main's ref (git update-ref %s)" % target
            elif target.upper() == "HEAD":
                history.append(call)  # moves whichever branch is checked out there
        if sub in ("fetch", "pull"):
            problem = problem or fetch_problem(args)
        if problem:
            return problem
        if sub in REWRITES:
            history.append(call)
    return history_problem(command, cwd, states, history)


PROFILES = {"builder": builder_problem, "merger": merger_problem}


def main(argv):
    profile = argv[1] if len(argv) > 1 else ""
    if profile not in PROFILES:
        print("git_guard: guard error: unknown profile %r (builder or merger). Refusing, to stay safe." % profile, file=sys.stderr)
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
