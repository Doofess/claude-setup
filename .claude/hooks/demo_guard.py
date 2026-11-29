"""PreToolUse hook on the live checker's shell tools: the only process it may stop is its own demo.

A command that stops a process (Stop-Process, taskkill, kill, Remove-CimInstance, wmic ... delete, a CIM or WMI method,
.Kill() and their kind) passes only when it selects the process by a CommandLine that holds the `livecheck-` token
capture.ps1 puts in the demo's command line. It is always refused when it names Windows Terminal, stops processes by
the name claude, or inverts or widens its filter.

Why: WindowsTerminal.exe hosts every window, the user's own session is a claude.exe, and only the demo carries the
livecheck- token. Stopping anything else closes the user's work.

It reads the command's text, so it stops mistakes, not an agent set on getting round it.
Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal."""

import json
import re
import sys

WHY = "WindowsTerminal.exe hosts every window and the user's own session is a claude.exe; only the demo, marked by its livecheck- token, may be stopped."
TOKEN = "livecheck-"
# Where a command can start: the text's start, after | ; && || & or a line end, and inside { } ( ) $( ) or ` `.
START = r"(?:^|[|;&\r\n{(`])\s*"
# What can stand before the command it runs: FOO=1, sudo, xargs -n 1, timeout 5, do, % or ForEach-Object, cmd /c,
# pwsh -Command.
RUNNER = (
    r"(?:(?:\w+=\S*"
    r"|(?:sudo|nohup|nice|exec|env|time|command|xargs|timeout|then|do|else|elif|if|while|until"
    r"|start|start-process|saps|iex|invoke-expression|%|foreach|foreach-object)(?:\s+(?:-\S+|\d+|\w+=\S*))*"
    r"|(?:bash|sh|zsh|cmd|pwsh|powershell)(?:\.exe)?(?:\s+-\S+)*?\s+(?:-c|-command|/c|/k)"
    r")\s+[\"']?)*"
)
VERB = (
    r"(?:stop-process|spps|taskkill|tskill|kill|pkill|killall|stop-service|spsv|remove-ciminstance|rcim"
    r"|remove-wmiobject|rwmi|invoke-cimmethod|icim|invoke-wmimethod|iwmi)"
)
SAME = r"[^|;&\r\n]*"  # the rest of one command, up to the next separator
STOP = re.compile(
    START + RUNNER + r"[\"']?(?:[^\s|;&{}()\"'`]*[\\/])?"  # an optional quote and folder: & 'C:\...\taskkill.exe'
    r"(?:" + VERB + r"(?:\.exe)?(?![\w.\\/-])"  # a word in a search or a folder name (kill-switch) is not a stop
    r"|wmic(?:\.exe)?\b" + SAME + r"\b(?:terminate|delete)\b)"  # wmic process where ... call terminate | delete
    r"|\.\s*(?:kill|terminate|closemainwindow)\s*\(",  # (Get-Process -Id 1).Kill(), a WMI object's .Terminate()
    re.IGNORECASE,
)
TERMINAL = re.compile(r"windowsterminal|\bwt(?:\.exe)?\b|openconsole|conhost", re.IGNORECASE)
BY_NAME = re.compile(
    r"\b(?:stop-process|spps|pkill|killall|kill)\b" + SAME + r"\bclaude"  # Stop-Process -Name claude, pkill claude
    r"|\b(?:get-process|gps)\b" + SAME + r"\bclaude"  # Get-Process claude | Stop-Process
    r"|\btaskkill\b" + SAME + r"/im\s+[\"']?claude",  # taskkill /im claude.exe
    re.IGNORECASE,
)
# The selection itself holds the token: .Contains('livecheck-…'), -like '*livecheck-…*', -match, WQL LIKE '%livecheck-…%'.
BY_TOKEN = re.compile(
    r"\bcommandline[\"']?\s*\)?\s*"
    r"(?:\.\s*(?:contains|startswith|endswith)\s*\(\s*|-[ci]?(?:like|match|eq)\s+|like\s+)"
    r"[\"'][^\"']*" + TOKEN,
    re.IGNORECASE,
)
# A filter that turns the selection round or adds to it: -notlike, -notmatch, -not, !, -ne, -or, WQL NOT, OR and <>.
INVERTS = re.compile(r"-[ci]?not\w*|-[ci]?ne\b|!|<>|\bnot\b|-x?or\b|\bor\b", re.IGNORECASE)


def statements(command):
    """Split at ; && || and line ends outside quotes, { } and ( ), except where a pipe or backtick runs the line on."""
    parts, start, depth, quote, i = [], 0, 0, None, 0
    while i < len(command):
        ch, cut = command[i], 0
        if quote:
            quote = None if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch in "{(":
            depth += 1
        elif ch in "})":
            depth = max(depth - 1, 0)
        elif depth == 0 and command.startswith(("&&", "||"), i):
            cut = 2
        elif depth == 0 and ch == ";":
            cut = 1
        elif depth == 0 and ch == "\n":
            runs_on = command[start:i].rstrip().endswith(("|", "`")) or command[i + 1 :].lstrip().startswith("|")
            cut = 0 if runs_on else 1
        if cut:
            parts.append(command[start:i])
            start = i + cut
        i += cut or 1
    parts.append(command[start:])
    return parts


def problem(command):
    if not STOP.search(command):
        return None
    if TERMINAL.search(command):
        return "a stop command that names Windows Terminal"
    if BY_NAME.search(command):
        return "stopping processes by the name claude, which would take the user's own session"
    if INVERTS.search(command):
        return "a stop command whose filter could turn round or widen the selection (a not, an or, a !)"
    # The token must sit in the stop's own statement: Stop-Process -Id 4242; <a token filter> stops 4242.
    if not BY_TOKEN.search(command) or any(STOP.search(s) and not BY_TOKEN.search(s) for s in statements(command)):
        return "a stop whose own process selection does not hold the demo's %s token in a CommandLine filter" % TOKEN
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
            "Stop a kept demo as capture.ps1 does, in one command: select claude.exe by a CommandLine that contains the "
            "run's livecheck- token, written out in the filter, then stop that process id. "
            "If you need something else, report it; do not route around the guard."
            % (found, WHY),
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
