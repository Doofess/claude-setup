"""PreToolUse hook on the live checker's shell tools: the only process it may stop is its own demo.

A command with a stop verb (Stop-Process, taskkill, kill, .Kill() and their kind) is refused unless it carries the
`livecheck-` token that capture.ps1 puts in the demo's command line, and always when it names Windows Terminal or
stops processes by the name claude.

Why: WindowsTerminal.exe hosts every window, the user's own session is a claude.exe, and only the demo carries the
livecheck- token. Stopping anything else closes the user's work.

It reads the command's text, so it stops mistakes, not an agent set on getting round it.
Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal."""

import json
import re
import sys

WHY = "WindowsTerminal.exe hosts every window and the user's own session is a claude.exe; only the demo, marked by its livecheck- token, may be stopped."
TOKEN = "livecheck-"
STOP = re.compile(
    r"\bstop-process\b|\bspps\b|\btaskkill\b|\btskill\b|\bp?kill\b|\bkillall\b|\.kill\(|\.closemainwindow\(|\bterminate\b",
    re.IGNORECASE,
)
TERMINAL = re.compile(r"windowsterminal|\bwt(?:\.exe)?\b|openconsole|conhost", re.IGNORECASE)
SAME = r"[^|;&\n]*"  # the rest of one command, up to the next separator
BY_NAME = re.compile(
    r"\b(?:stop-process|spps|pkill|killall|kill)\b" + SAME + r"\bclaude"  # Stop-Process -Name claude, pkill claude
    r"|\b(?:get-process|gps)\b" + SAME + r"\bclaude"  # Get-Process claude | Stop-Process
    r"|\btaskkill\b" + SAME + r"/im\s+[\"']?claude",  # taskkill /im claude.exe
    re.IGNORECASE,
)


def problem(command):
    if not STOP.search(command):
        return None
    if TERMINAL.search(command):
        return "a stop command that names Windows Terminal"
    if BY_NAME.search(command):
        return "stopping processes by the name claude, which would take the user's own session"
    if TOKEN not in command:
        return "a stop command without the demo's %s token" % TOKEN
    return None


def main():
    data = json.load(sys.stdin)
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
            "run's livecheck- token, then stop that process id. If you need something else, report it; do not route around the guard."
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
