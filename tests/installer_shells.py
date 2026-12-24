"""The setup's commands, `lead` and `designer`, typed in each shell of this PC on a scratch PC
(tests/installer_harness.py), and what the `claude` they start got: for the tests of both."""
import json
import os
import re
import shlex
import shutil
import subprocess

import support
from installer_harness import WINDOWS, Ran

# What `claude` notes beside its arguments: where it was started and what of its environment a test asks about.
CLAUDE = """
import os
names = ('PWD', 'CLAUDE_CODE_PLUGIN_DIRS')
with open(%r, 'a', encoding='utf-8') as f:
    f.write(json.dumps({'args': args, 'cwd': os.getcwd(), 'env': {name: os.environ.get(name) for name in names},
                        'lead': [name for name in os.environ if name.lower() in ('lead_py', 'lead_typed')]}) + '\\n')
"""


def shells():
    """Each shell of this PC a person types a command in: its name and the command line that runs one line in it."""
    if not WINDOWS:
        found = {name: shutil.which(name) for name in ("sh", "bash", "zsh")}
        return {name: [path, "-c"] for name, path in found.items() if path}
    found = {"cmd": [os.environ["COMSPEC"], "/d", "/c"]}
    for name in ("powershell", "pwsh"):
        if shutil.which(name):
            found[name] = [shutil.which(name), "-NoProfile", "-NonInteractive", "-Command"]
    if support.git_bash():
        found["git-bash"] = [support.git_bash(), "-c"]
    return found


SHELLS = shells()


def typed(shell, words):
    """The words as a person types them in the shell, each one kept whole."""
    if shell == "cmd":
        # In quotes, with each quote in the word as \" and a backslash before a quote doubled, as a C program reads it.
        return " ".join('"%s"' % re.sub(r'(\\*)(?:(")|\Z)', lambda at: at[1] * 2 + ('\\"' if at[2] else ""), word)
                        if re.search(r'[\s"&|()]', word) else word for word in words)
    if shell in ("powershell", "pwsh"):
        return " ".join("'%s'" % word.replace("'", "''") for word in words)
    return shlex.join(words)


def notes(pc):
    return pc.folder / "started.jsonl"


def make_claude(pc):
    """Have the PC's `claude` note how it was started, in each call that none of its other answers takes."""
    pc.answer("claude", (), CLAUDE % str(notes(pc)))


def started(pc):
    """What the last `claude` that noted it got: its arguments, and where it was."""
    last = json.loads(notes(pc).read_text("utf-8").splitlines()[-1])
    return last.pop("args"), last


def run(pc, command, *words, at, shell=None, env=None, before=""):
    """The command and the words, typed in the shell in the folder `at`, in a terminal where the setup's commands are on
    PATH; before is typed first, on the same line."""
    shell = shell or next(iter(SHELLS))
    env = {**pc.env, "PATH": os.pathsep.join([str(pc.home / ".local/bin"), pc.env["PATH"]]), **(env or {})}
    line = before + ("%s %s" % (command, typed(shell, words))).strip()
    if shell in ("powershell", "pwsh"):
        line += "; exit $LASTEXITCODE"  # -Command alone makes every failure a 1
    # cmd reads the line itself: a list would have its quotes escaped as a C program wants them.
    call = '"%s" /d /c %s' % (SHELLS[shell][0], line) if shell == "cmd" else [*SHELLS[shell], line]
    done = subprocess.run(call, env=env, cwd=at, capture_output=True, text=True, encoding="utf-8", timeout=120,
                          stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return Ran(done.returncode, done.stdout, done.stderr)
