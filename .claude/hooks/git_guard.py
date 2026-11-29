"""PreToolUse hook on the shell tools of the roster's builders and merger: refuse git and gh commands outside the role.

Usage: git_guard.py builder | merger   (the hook's JSON on stdin; exit 2 with the reason on stderr refuses the call)

builder: every `git push` and every write to a pull request.
merger:  a forced push, a push to main or master, a push that names no branch, a remote branch delete, moving to
         main, changing history while on main, and merging a pull request.

It reads the command's text, as the pre-merge gate does, so it also refuses such text inside quotes: write that text
with the file tool. It stops mistakes, not an agent set on getting round it.

Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal."""

import json
import re
import subprocess
import sys

WHY = {
    "builder": "a builder's branch reaches the remote only through the merger, so nothing unreviewed is published.",
    "merger": "main changes only through a reviewed pull request, and a forced push can destroy another agent's commits.",
}
MAIN = ("main", "master")
QUOTED = r'"[^"]*"|\'[^\']*\''
# git, its global options (-C <path>, -c <k=v>, --no-pager, ...), then the subcommand.
GIT = re.compile(r"(?<![\w./\\-])git(?:\.exe)?(?:\s+(?:-[cC]\s+(?:%s|\S+)|--[\w-]+(?:=\S+)?|-\w))*\s+([a-z][\w-]*)" % QUOTED, re.IGNORECASE)
SEPARATOR = re.compile(r"&&|\|\||[;|&\n]")
TOKEN = re.compile(QUOTED + r"|\S+")
PR_WRITE = re.compile(r"\bgh(?:\.exe)?\s+pr\s+(create|merge|close|edit|ready|reopen|review|comment)\b", re.IGNORECASE)
PR_MERGE = re.compile(r"\bgh(?:\.exe)?\s+pr\s+merge\b|\bgh(?:\.exe)?\s+api\b[^\n]*pulls/\d+/merge", re.IGNORECASE)
REWRITES = ("merge", "commit", "reset", "pull", "rebase", "cherry-pick", "revert", "am")
VALUE_OPTIONS = ("-o", "--push-option", "--repo", "--receive-pack", "--exec")


def git_calls(command):
    """Each git call in the text as (subcommand, its arguments up to the next shell separator)."""
    calls = []
    for m in GIT.finditer(command):
        rest = command[m.end():]
        end = SEPARATOR.search(rest)
        args = [t.strip("\"'") for t in TOKEN.findall(rest[: end.start()] if end else rest)]
        calls.append((m.group(1).lower(), args))
    return calls


def branch_of(refspec):
    """The remote branch a refspec writes: `b`, `a:b` and `refs/heads/b` all write `b`."""
    dest = refspec.lstrip("+").rsplit(":", 1)[-1]
    return dest.removeprefix("refs/heads/")


def push_problem(args):
    positional = []
    skip = False
    for arg in args:
        if skip:
            skip = False
        elif arg in VALUE_OPTIONS:
            skip = True
        elif arg.startswith("--"):
            name = arg.split("=", 1)[0]
            if name in ("--force", "--force-with-lease", "--force-if-includes", "--mirror"):
                return "a forced push (%s)" % name
            if name in ("--all", "--branches"):
                return "a push of every branch (%s), main among them" % name
            if name == "--delete":
                return "deleting a remote branch"
        elif arg.startswith("-") and len(arg) > 1:
            if "f" in arg:
                return "a forced push (%s)" % arg
            if "d" in arg:
                return "deleting a remote branch"
        else:
            positional.append(arg)
    refspecs = positional[1:]
    if not refspecs:
        return "a push that names no branch; name the branch: git push origin <integration branch>"
    for spec in refspecs:
        if spec.startswith("+"):
            return "a forced push (%s)" % spec
        if spec.startswith(":"):
            return "deleting a remote branch"
        branch = branch_of(spec)
        if branch in MAIN:
            return "a push to %s" % branch
        if branch in ("HEAD", "@"):
            return "a push of %s; name the branch: git push origin <integration branch>" % branch
    return None


def current_branch(cwd):
    try:
        p = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=cwd or None, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout.strip() if p.returncode == 0 else None


def builder_problem(command, cwd):
    if any(sub == "push" for sub, _ in git_calls(command)):
        return "a push; commit on your branch and report, the merger carries it"
    m = PR_WRITE.search(command)
    if m:
        return "a pull request %s; pull requests are the lead's" % m.group(1).lower()
    return None


def merger_problem(command, cwd):
    if PR_MERGE.search(command):
        return "merging a pull request; that is the lead's, after the pre-merge review"
    calls = git_calls(command)
    for sub, args in calls:
        if sub == "push":
            problem = push_problem(args)
            if problem:
                return problem
        if sub in ("checkout", "switch"):
            before_paths = args[: args.index("--")] if "--" in args else args
            if any(a in MAIN for a in before_paths):
                return "moving to main; the merger stays on the integration branch"
    if any(sub in REWRITES for sub, _ in calls) and current_branch(cwd) in MAIN:
        return "changing history while on main; check out the integration branch first"
    return None


PROFILES = {"builder": builder_problem, "merger": merger_problem}


def main(argv):
    profile = argv[1] if len(argv) > 1 else ""
    if profile not in PROFILES:
        print("git_guard: guard error: unknown profile %r (builder or merger). Refusing, to stay safe." % profile, file=sys.stderr)
        return 2
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("the hook input is not an object")
    command = (data.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return 0  # not a shell call
    problem = PROFILES[profile](command, data.get("cwd"))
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
        sys.exit(main(sys.argv))
    except Exception as e:  # fail closed: a crash (exit 1) would let the call through
        print("git_guard: guard error (%s: %s). Refusing, to stay safe; report this to the lead." % (type(e).__name__, e), file=sys.stderr)
        sys.exit(2)
