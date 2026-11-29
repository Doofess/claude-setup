"""PreToolUse hook on the live checker's shell tools: the only process it may stop is its own demo.

A command that stops a process (Stop-Process, taskkill, kill, Remove-CimInstance, wmic ... delete, a CIM or WMI method,
.Kill() and their kind) passes only when the stop takes its processes from a pipeline that filtered them, before it,
by a CommandLine holding the demo's token: `livecheck-` and more, as capture.ps1 puts it in the demo's command line.
The stop takes the pipeline's objects (`| Stop-Process`) or `$_` (`Stop-Process -Id $_.ProcessId`, `$_.Kill()`).
Comments are not filters. It is always refused when it names Windows Terminal, stops processes by the name claude, or
inverts or widens its filter.

Why: WindowsTerminal.exe hosts every window, the user's own session is a claude.exe, and only the demo carries the
livecheck- token. Stopping anything else closes the user's work.

It reads the command's text, so it stops mistakes, not an agent set on getting round it.
Why it fails closed: a hook that crashes (exit 1) lets the call through, so any trouble of its own is a refusal."""

import json
import re
import sys

WHY = "WindowsTerminal.exe hosts every window and the user's own session is a claude.exe; only the demo, marked by its livecheck- token, may be stopped."
TOKEN = "livecheck-"
# Where a command can start: the text's start, after | ; && || & a line end or an assignment's =, and inside { } ( ) $( ) or ` `.
START = r"(?:^|[|;&\r\n{(`]|=(?=\s))\s*"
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
    r"|(?P<wmic>wmic)(?:\.exe)?\b" + SAME + r"\b(?:terminate|delete)\b)"  # wmic process where ... call terminate
    r"|(?P<method>\.)\s*(?:kill|terminate|closemainwindow)\s*\(",  # $_.Kill(), a WMI object's .Terminate()
    re.IGNORECASE,
)
TERMINAL = re.compile(r"windowsterminal|\bwt(?:\.exe)?\b|openconsole|conhost", re.IGNORECASE)
BY_NAME = re.compile(
    r"\b(?:stop-process|spps|pkill|killall|kill)\b" + SAME + r"\bclaude"  # Stop-Process -Name claude, pkill claude
    r"|\b(?:get-process|gps)\b" + SAME + r"\bclaude"  # Get-Process claude | Stop-Process
    r"|\btaskkill\b" + SAME + r"/im\s+[\"']?claude",  # taskkill /im claude.exe
    re.IGNORECASE,
)
# A filter on CommandLine that holds the token and at least one more letter: .Contains('livecheck-…'),
# -like '*livecheck-…*', -match, WQL LIKE '%livecheck-…%'. A bare livecheck-* matches every demo, other sessions' too.
BY_TOKEN = re.compile(
    r"\bcommandline[\"']?\s*\)?\s*"
    r"(?:\.\s*(?:contains|startswith|endswith)\s*\(\s*|-[ci]?(?:like|match|eq)\s+|like\s+)"
    r"[\"'][^\"']*" + TOKEN + r"[\w$]",
    re.IGNORECASE,
)
# A filter that turns the selection round or adds to it: -notlike, -notmatch, -not, !, -ne, -or, WQL NOT, OR and <>.
INVERTS = re.compile(r"-[ci]?not\w*|-[ci]?ne\b|!|<>|\bnot\b|-x?or\b|\bor\b", re.IGNORECASE)
# The pipeline's object, and what a stop may say beside it: -Id $_.ProcessId, -InputObject $_, -Force, -ErrorAction.
PIPE_VAR = r"\$(?:_|psitem)"
PIPE_OBJECT = PIPE_VAR + r"(?:\.(?:processid|id|handle))?(?![\w.\[])"
ON_PIPE_VAR = re.compile(PIPE_VAR + r"\s*$", re.IGNORECASE)  # what a .Kill() is called on
PIPE_VAR_ALONE = re.compile(r"\s*" + PIPE_VAR + r"\s*", re.IGNORECASE)  # $_ | Remove-CimInstance
STOP_ARGS = re.compile(
    r"(?:\s+(?:-(?:force|passthru|whatif)\b|-confirm(?::\$(?:true|false))?(?![\w:])"
    r"|-(?:erroraction|ea|warningaction|wa)(?::|\s+)\w+"
    r"|-(?:methodname|name)\s+[\"']?terminate\b[\"']?"
    r"|(?P<target>(?:-(?:id|inputobject|ciminstance)\s+)?" + PIPE_OBJECT + r")))*\s*",
    re.IGNORECASE,
)


def without_comments(text):
    """The text without # line comments and <# #> blocks, outside quotes (a `-escaped quote stays in its string)."""
    out, quote, i = [], None, 0
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "`" and quote == '"':
                out.append(text[i : i + 2])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif text.startswith("<#", i):
            end = text.find("#>", i + 2)
            i = len(text) if end < 0 else end + 2
            out.append(" ")
            continue
        elif ch == "#" and (i == 0 or text[i - 1] in " \t\r\n;|&"):
            end = text.find("\n", i)
            i = len(text) if end < 0 else end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def layout(text):
    """Each character's depth in { } and ( ), and whether it sits in quotes. A bracket has the depth outside it."""
    marks, depth, quote, escaped = [], 0, None, False
    for ch in text:
        if quote:
            marks.append((depth, True))
            if escaped:
                escaped = False
            elif ch == "`" and quote == '"':
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in "'\"":
            quote = ch
        elif ch in "})":
            depth = max(depth - 1, 0)
        marks.append((depth, bool(quote)))
        if ch in "{(":
            depth += 1
    return marks


def split_top(text, cut):
    """Split where cut(text, i) gives a separator's length, at characters outside quotes and brackets."""
    marks, parts, start, i = layout(text), [], 0, 0
    while i < len(text):
        n = 0 if marks[i][0] or marks[i][1] else cut(text, i)
        if n:
            parts.append(text[start:i])
            start = i + n
        i += n or 1
    parts.append(text[start:])
    return parts


def statement_end(text, i):
    """; && || and a line end, unless a pipe or a backtick runs the line on."""
    if text.startswith(("&&", "||"), i):
        return 2
    if text[i] == ";":
        return 1
    if text[i] == "\n" and not (text[:i].rstrip().endswith(("|", "`")) or text[i + 1 :].lstrip().startswith("|")):
        return 1
    return 0


def flatten(text):
    """The text with what sits inside { } and ( ) blanked, and each outermost bracket's contents."""
    marks = layout(text)
    top = "".join(" " if depth else ch for ch, (depth, _) in zip(text, marks, strict=True))
    blocks, start = [], None
    for i, (depth, _) in enumerate(marks):
        if depth and start is None:
            start = i
        elif not depth and start is not None:
            blocks.append(text[start:i])
            start = None
    if start is not None:
        blocks.append(text[start:])
    return top, blocks


def fed_stop(stage, top, m, first, fed, outer_fed):
    """Whether the stop m takes only processes the token filter picked."""
    if m.group("wmic"):  # wmic process where "<token filter>" call terminate: the filter is the stop's own
        return bool(BY_TOKEN.search(stage[m.start() : m.end()]))
    if m.group("method"):  # $_.Kill(): the object a block got from the filtered pipeline
        return first and outer_fed and bool(ON_PIPE_VAR.search(top[: m.start()]))
    args = STOP_ARGS.fullmatch(top[m.end() :])
    if not args:
        return False  # -Id 4242, -Id $ids, -Name claude, or anything else the pipeline did not pick
    if args.group("target"):
        return first and outer_fed  # Stop-Process -Id $_.ProcessId, in a block the filtered pipeline feeds
    return not first and fed  # | Stop-Process: the pipeline's own objects


def unfed_stop(text, outer_fed, seen):
    """The first stop in text that does not take its processes from a token-filtered pipeline ahead of it, or None.
    outer_fed: whether $_ here is an object the filtered pipeline picked (the text is a block it feeds)."""
    for statement in split_top(text, statement_end):
        fed = False  # the objects flowing into this stage passed the token filter
        for k, stage in enumerate(split_top(statement, lambda t, i: 1 if t[i] == "|" else 0)):
            top, blocks = flatten(stage)
            for m in STOP.finditer(top):
                seen.append(m)
                if not fed_stop(stage, top, m, k == 0, fed, outer_fed):
                    return m.group().strip()
            for block in blocks:
                bad = unfed_stop(block, fed if k else outer_fed, seen)
                if bad:
                    return bad
            fed = fed or bool(BY_TOKEN.search(stage)) or (k == 0 and outer_fed and bool(PIPE_VAR_ALONE.fullmatch(stage)))
    return None


def problem(command):
    text = without_comments(command)  # a comment filters nothing; a stop can start right after one: <# #> kill 1
    if not (STOP.search(command) or STOP.search(text)):
        return None
    if TERMINAL.search(command):
        return "a stop command that names Windows Terminal"
    if BY_NAME.search(text):
        return "stopping processes by the name claude, which would take the user's own session"
    if INVERTS.search(text):
        return "a stop command whose filter could turn round or widen the selection (a not, an or, a !)"
    seen = []
    bad = unfed_stop(text, False, seen)
    if bad:
        return ("a stop (%s) that does not take its processes from a pipeline filtered, before it, by a CommandLine "
                "holding the demo's whole %s<token>" % (bad, TOKEN))
    if len(seen) < sum(1 for _ in STOP.finditer(command)):  # a stop that only stripping the comments hid
        return "a stop inside a comment or a string the guard cannot place"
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
            "run's livecheck- token, written out in the filter, then stop what that pipeline passes on "
            "(| ForEach-Object { Stop-Process -Id $_.ProcessId }). "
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
