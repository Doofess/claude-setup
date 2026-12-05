"""PreToolUse hook on the shells of every roster agent: a demo is stopped only by its stop script.

An allowlist. Any process-stopping verb anywhere in the command is refused: Stop-Process, taskkill, kill, pkill, pskill,
the port killers (kill-port, fkill), Terminate, CloseMainWindow, wmic, Remove-CimInstance, Invoke-CimMethod and their kind, through any wrapper. The one stop
that passes is the whole command `pwsh -NoProfile -File .claude/skills/live-check/stop-demo.ps1 -Token livecheck-<32 hex>`,
by that repo path or an absolute one ending in it, with the token written out as capture.ps1 printed it. Running capture.ps1 passes: its own stop is not in the command.

Why: WindowsTerminal.exe hosts every window, the user's own session is a claude.exe, and only the demo carries the
livecheck- token. Stopping anything else closes the user's work. Reading pipelines for the right filter kept leaking
(the demo's parent, a regex alternation, an empty $token), so the one stop is a script that checks for itself.

It reads the command's text, so it stops mistakes, not an agent set on getting round it.
Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal.
What it cannot catch (no python, a syntax error) the agent file's `onFailure: block` refuses."""

import json
import re
import sys

WHY = "WindowsTerminal.exe hosts every window and the user's own session is a claude.exe; a demo is stopped only by stop-demo.ps1, which stops the one claude.exe carrying its literal token."
STOP_SCRIPT = ".claude/skills/live-check/stop-demo.ps1"
# The one stop: the script run straight or through pwsh -File, and a literal token (capture.ps1's
# [guid]::NewGuid().ToString('N'): 32 lowercase hex). No $ anywhere: shell state does not carry between calls.
# The script by its repo path from the repo root, or by an absolute path ending in it: any drive (C:\ or Git Bash's /c/),
# either slash, any case; quoted, the path may hold spaces and any character but the closing quote, `$` and the
# backtick (`Program Files (x86)`), as neither shell runs anything else inside quotes.
# Why the curly quotes (U+2018 to U+201E) too: PowerShell ends a string at them as at a straight quote.
CURLY = "‘-„"
SCRIPT = r"\.claude[\\/]skills[\\/]live-check[\\/]stop-demo\.ps1"
DRIVE = r"(?:[a-z]:[\\/]|/[a-z]/)"
BARE_PATH = r"(?:\.[\\/])?" + SCRIPT + r"|" + DRIVE + r"(?:[^\s\"'`$;|&<>(){}\\/" + CURLY + r"]+[\\/])*" + SCRIPT


def quoted_path(quote):
    return r"(?:\.[\\/])?" + SCRIPT + r"|" + DRIVE + r"(?:[^" + quote + CURLY + r"`$\r\n\\/]+[\\/])*" + SCRIPT


STOP_DEMO = re.compile(
    r"(?:(?:pwsh|powershell)(?:\.exe)?(?:\s+-(?:noprofile|nologo|noninteractive|executionpolicy\s+\w+))*\s+-file\s+|&\s*)?"
    r"(?:\"(?:" + quoted_path('"') + r")\"|'(?:" + quoted_path("'") + r")'|(?:" + BARE_PATH + r"))"
    r"\s+-token\s+([\"']?)(?-i:livecheck-[0-9a-f]{32})\1(?:\s+2>&1)?\s*",
    re.IGNORECASE,
)
# Any other mention of the stop script: another way to run it (cd first, a variable, the token by position). It is
# read with the Read tool.
STOP_DEMO_RUN = re.compile(r"stop-demo\.ps1", re.IGNORECASE)
# A process-stopping verb anywhere: a hyphenated word (kill-switch) is not one.
# Why each program by name: a word boundary keeps `kill` from matching inside pskill (Sysinternals) or gkill (Git Bash).
# Why bare words for the methods: `% Terminate` and `ForEach-Object CloseMainWindow` call them with no `.` or `(`.
# Why the port killers by full name (#113): `npx kill-port` is the usual retry after a refused stop, and it stops
# whatever holds the port, another agent's server or the user's own.
STOP = re.compile(
    r"(?<![\w-])(?:stop-process|spps|taskkill|tskill|kill|pkill|killall|gkill|pskill|pskill64|kill-port|killport|fkill|fkill-cli"
    r"|wmic|stop-service|spsv|remove-ciminstance|rcim"
    r"|remove-wmiobject|rwmi|invoke-cimmethod|icim|invoke-wmimethod|iwmi|terminate|closemainwindow)(?![\w-])",
    re.IGNORECASE,
)
# A command whose text the guard cannot read: pwsh -EncodedCommand, -enc, -ec, -e, among pwsh's own options.
# Why only there: from -Command or -File (or the first word that is no option) on, an `-e...` (`-Encoding`) is the
# command's or the script's. Only pwsh's options that take a value take the next word (`-ExecutionPolicy Bypass`); a
# switch takes none, so in `pwsh -NoProfile script.ps1 -Encoding utf8` the script ends pwsh's options.
# pwsh by a quoted path too: the quote that closes it, escaped inside a quoted command too (`"C:\...\pwsh.exe" -enc`).
# Why `--` and `/` too: pwsh takes `--EncodedCommand` and `/enc` as it takes `-enc`. A word with a second slash
# (`/c/x.ps1`, Git Bash's path) is a script, not an option.
DASH = r"(?:--?|/)"
PWSH_VALUED = DASH + r"(?:ex\w*|ep|con\w*|cu\w*|inp\w*|if|o|of|output\w*|settings\w*|w\w*|v\w*|ps\w*|ea|encodeda\w*)(?=\s)"
PWSH_OPTION = (r"\s+(?:" + PWSH_VALUED + r"\s+(?:\"[^\"]*\"|'[^']*'|\S+)"
               r"|(?!" + PWSH_VALUED + r"|" + DASH + r"(?:c(?:o(?:m(?:m(?:a(?:n(?:d)?)?)?)?)?)?|f(?:i(?:l(?:e)?)?)?)(?=[\s:]|$))"
               r"(?:-\S+|/\w+(?::\S*)?(?=\s|$)))")
ENCODED = re.compile(r"\b(?:pwsh|powershell)(?:\.exe)?\b(?:[\\`]?[\"'" + CURLY + r"])?(?:" + PWSH_OPTION + r")*?\s+"
                     + DASH + r"e(?:c|n\w*)?(?=\s|$)", re.IGNORECASE)


def problem(command):
    if STOP_DEMO.fullmatch(command.strip()):
        return None
    if STOP_DEMO_RUN.search(command):
        return ("the stop script's name, stop-demo.ps1, outside the whole stop command. Where the name is data, write it as "
                "stop-demo[.]ps1 where a pattern is read (an rg pattern, a glob; a git pathspec takes "
                "':(top).claude/skills/live-check/stop-demo[.]ps1'), read the script with the Read or Grep tool, and commit a message "
                "naming it with git commit -F and a message file")
    found = STOP.search(command)
    if found:
        return "a command that stops processes (%s)" % found.group().strip()
    if ENCODED.search(command):
        return "an encoded command, whose text the guard cannot read"
    return None


def main():
    # Why bytes: python -I -S ignores PYTHONUTF8, so sys.stdin would decode Claude Code's UTF-8 with the code page.
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the hook input is not an object")
    command = (data.get("tool_input") or {}).get("command")
    if not isinstance(command, str) or not command.strip():
        return 0  # not a shell call
    found = problem(command)
    if found:
        print(
            "Refused by demo_guard: %s.\nWhy: %s\n"
            "Stop a kept demo only with the command capture.ps1 -Keep printed: its stop script, by its repo or absolute "
            "path, as the whole command, with the literal token:\n"
            "  pwsh -NoProfile -File %s -Token livecheck-<32 hex>\n"
            "Write the token out: shell state does not carry between calls, so a $token is empty, and a wildcard matches "
            "every demo. If you need something else, report it; do not route around the guard." % (found, WHY, STOP_SCRIPT),
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # fail closed: a crash (exit 1) would let the call through
        print("demo_guard: guard error (%s: %s). Refusing, to stay safe; report this to the lead." % (type(e).__name__, e), file=sys.stderr)
        sys.exit(2)
