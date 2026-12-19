"""The PreToolUse hook on Bash, PowerShell and WebFetch that capture.ps1 writes into a -Shell demo's settings:
python -I -S shell_gate.py <list file>, the file capture.ps1 writes beside the demo's settings (livecheck-<token>.shell):
a JSON object, each tool's name to its exact strings.

A Bash or PowerShell call passes only when its command is one of that tool's strings, a WebFetch only when its url is,
each written exactly: so a chain of listed parts, a redirect, a variable or an extra argument is refused, and so is a
listed command run in the background.
It passes with no output, so the demo's exact allow rules still decide the call too. Every other call, and any input
or list it cannot read (stop-demo.ps1 removes the file), is refused: exit 2, with the reason on stderr, which the demo
shows as the tool's error.
"""

import json
import sys

FIELDS = {"Bash": "command", "PowerShell": "command", "WebFetch": "url"}


def read_lists(argv):
    """The lists in the file capture.ps1 named: each tool's name to its strings."""
    if len(argv) != 2:
        raise ValueError("one argument, the list file")
    with open(argv[1], encoding="utf-8-sig") as f:
        lists = json.load(f)
    if not isinstance(lists, dict) or not all(
            isinstance(v, list) and all(isinstance(s, str) for s in v) for v in lists.values()):
        raise ValueError("the lists are no object of string lists")
    return lists


def verdict(raw, lists):
    """'' when the call is one listed, else why it is refused."""
    call = json.loads(raw.decode("utf-8"))
    tool = call.get("tool_name") if isinstance(call, dict) else None
    field = FIELDS.get(tool)
    if not field:
        return "%s is no tool this demo runs" % tool
    given = call.get("tool_input")
    given = given.get(field) if isinstance(given, dict) else None
    if not isinstance(given, str):
        return "the call names no %s" % field
    # Why (#430, PR #439 review): a -Shell demo runs no background command; the background-tasks pill is its own ticket.
    if call["tool_input"].get("run_in_background", False) not in (None, False):
        return "this demo runs no command in the background"
    if given in lists.get(tool, []):
        return ""
    if tool == "WebFetch":
        return "this demo fetches only https://example.com/, written exactly"
    return "this demo runs only its listed commands, each alone and written exactly as listed"


def main(argv):
    # Why every error is a refusal (#430, C1): a hook that crashes lets the call through, and this one is the guard
    # that keeps a -Shell demo's shell to its listed commands.
    try:
        why = verdict(sys.stdin.buffer.read(), read_lists(argv))
    except Exception as e:
        why = "the demo's shell gate could not read the call or its list (%s)" % type(e).__name__
    if not why:
        return 0
    sys.stderr.write("refused by the live-check demo's shell gate: %s.\n" % why)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
