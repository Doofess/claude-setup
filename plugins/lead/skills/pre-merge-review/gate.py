"""Gate for the pre-merge-review skill. Stdlib only: the hook runs `gate.py check` with Python's `-I -S`.

check   PreToolUse hook (Bash, PowerShell and Monitor). Refuses a merge unless the PR's current head has a review record
        and the merge pins that head, and refuses `git push` while the branch's open PR has auto-merge on. A merge is
        `gh pr merge` (flags also before `pr`, as gh takes them, a -R/--repo there naming the merge's repo), the REST
        endpoint `repos/<owner>/<repo>/pulls/<n>/merge` (pinned by `-f sha=<head>` in the same `gh api` call), or a
        GraphQL `mergePullRequest`, `enablePullRequestAutoMerge` or `enqueuePullRequest` (the merge queue) with its
        `pullRequestId` written out in its own input (pinned by `expectedHeadOid` there). Refusal = a deny JSON on
        stdout, exit 0.
record  `gate.py record <pr> --head <sha> --summary <file> [-R repo] [--pending | --fixes-of <sha>]`: posts the
        summary as a PR comment and writes the record for the PR's head, provided that head is still the commit --head
        names. --pending (fixes to come) posts the comment only. With --fixes-of, the head adds fix commits to that
        reviewed commit: it must have a review record comment on this PR and be an ancestor of the head, and the
        comment says the fix commits were not reviewed again.
release `gate.py release <base> <head>`, run in the repository: prints a `release missing:` line for each plugin its
        marketplace (`.claude-plugin/marketplace.json`) lists at both commits from a folder of the repository whose
        files the change from `base` to `head` touches while its version is not above the one `base` has.

Choices: a `gh pr merge` or `git push` is found anywhere in the command text, quoted or not, so `bash -c "gh pr merge 3"`
is caught and `grep 'gh pr merge' README.md` is refused too (a false refusal is cheap, a missed merge is not; telling
run commands from quoted text would need a real shell parser: heredocs, here-strings, comments). A merge fails closed
(no answer from gh, a crash, or the time budget used up = refused); a push fails open (a new branch has no PR yet and
must be pushable). A `cd` earlier in the command moves where the PR is looked up, as it moves where gh runs.
"""
import argparse
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
import time

SKILL = "the pre-merge-review skill"
GH_TIMEOUT = 10  # one gh call
GH_BUDGET = 20  # all gh calls of one check, under the hook's own 30 s timeout (a killed hook lets the command run)
RECORD_TIMEOUT = 60  # record has no hook around it; a slow comment that times out would be posted twice on a retry
VIEW_MERGE = "url,number,headRefOid,state"
VIEW_PUSH = "url,number,state,autoMergeRequest"
UNKNOWN = "?"  # a folder the gate cannot resolve (`cd -`, a variable)

_deadline = None  # set by check(); record() has no budget

# One shell word: quoted parts and plain characters. Each option pattern below matches a word in one way only, so a
# failed search cannot backtrack exponentially (`git -c a=b -c a=b ...` with no push would outlast the hook's timeout,
# and a killed hook lets the command run).
ARG = r"""(?:"[^"]*"|'[^']*'|[^\s"'])+"""
# The closing quote of a quoted program path, escaped when the path sits in a quoted command (`bash -c "\"C:/.../gh.exe\"
# pr merge 7"`, PowerShell's `` `" ``). Why: without it such a merge or push goes unchecked.
PATH_END = r"""(?:[\\`]?["'])?"""
# Flag words before gh's command group or its verb, as git_guard.py's gh_command skips them: -R, --repo and
# --hostname spaced take the next word as their value, any other `-` word stands alone (`-Ro/r`, `--repo=o/r`,
# `--squash=true`, `-sd`). A bare `--squash` would take the next word as its value in gh, so it is no working
# spelling. Why: gh takes these there too (`gh -R o/r pr merge 5`, `gh --squash=true pr merge 5`, #469), and without
# it such a merge goes unchecked. The spaced three are kept out of the lone word so each word matches one way only.
GH_FLAGS = r"""(?:\s+(?:(?:-R|--repo|--hostname)\s+%s|-(?!(?:R|-repo|-hostname)(?:\s|$))%s))*""" % (ARG, ARG)
MERGE_RE = re.compile(  # `gh pr merge`, also with quoted words and gh's flags before `pr` or `merge` (gh takes both)
    r"""(?<![A-Za-z0-9_-])gh(?:\.exe)?%s(?P<gh>%s)\s+["']?pr["']?(?P<pre>%s)\s+["']?merge["']?(?![\w-])"""
    % (PATH_END, GH_FLAGS, GH_FLAGS),
    re.IGNORECASE,
)
PUSH_RE = re.compile(
    r"""(?<![A-Za-z0-9_-])git(?:\.exe)?%s""" % PATH_END +
    # -c is -C or -c and -p is -p or -P (IGNORECASE); the generic --name does not take --git-dir and the like spaced
    r"""((?:\s+(?:-c\s+%s|--(?:git-dir|work-tree|namespace)\s+%s"""
    r"""|--(?!(?:git-dir|work-tree|namespace)\s)[A-Za-z][\w-]*(?:=%s)?|-p))*)"""
    r"""\s+push(?![\w-])""" % (ARG, ARG, ARG),
    re.IGNORECASE,
)
# A merge through `gh api`, found anywhere in the text as `gh pr merge` is: the REST endpoint (any method: a GET of it
# is refused too, unless reviewed) and the GraphQL mutations that merge or turn auto-merge on.
GH_API_RE = re.compile(r"""(?<![A-Za-z0-9_-])gh(?:\.exe)?%s%s\s+["']?api["']?(?![\w-])""" % (PATH_END, GH_FLAGS),
                       re.IGNORECASE)
REST_MERGE_RE = re.compile(r"""(?<![\w-])pulls/(?P<number>[^/\s"'`]+)/merge(?![\w-])""", re.IGNORECASE)
REST_REPO_RE = re.compile(r"""(?<![\w-])repos/(?P<owner>[^/\s"'`]+)/(?P<repo>[^/\s"'`]+)/$""", re.IGNORECASE)
REST_PIN_RE = re.compile(r"""(?:(?<![\w-])|(?<=-f)|(?<=-F))sha=(?P<sha>[0-9a-fA-F]{7,64})(?![0-9a-fA-F])""")
GRAPHQL_MERGE_RE = re.compile(r"(?<!\w)(?:mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest)(?!\w)", re.IGNORECASE)
# The pull request's node id and the pinned head, written out in the mutation (a `\"` inside a double-quoted Bash
# command, a `""` or `` `" `` inside a double-quoted PowerShell one)
GRAPHQL_PR_RE = re.compile(r"""(?<!\w)pullRequestId\s*:\s*[\\"`]?"(?P<id>[\w-]+)[\\"`]?\"""")
GRAPHQL_PR_NAME_RE = re.compile(r"(?<!\w)pullRequestId\s*:")  # any value, a literal or not
ARGS_OPEN_RE = re.compile(r"\s*\(")  # a mutation's argument list
GRAPHQL_PIN_RE = re.compile(r"""(?<!\w)expectedHeadOid\s*:\s*[\\"`]?"(?P<sha>[0-9a-fA-F]{7,64})[\\"`]?\"""")
NODE_QUERY = "query($id: ID!) { node(id: $id) { ... on PullRequest { url number headRefOid state } } }"
CD_ARG = r"""(?:"[^"]*"|'[^']*'|[^\s;&|)]+)"""  # stops at a separator: `cd sub; x`
CD_WORDS = r"""cd|chdir|pushd|popd|sl|set-location|push-location|pop-location"""
CD_RE = re.compile(  # a folder change the gate can follow: a plain statement of its own
    r"""(?:^|[;&|\n\r(])\s*(?P<word>cd|chdir|pushd|sl|set-location|push-location)(?![\w./\\-])"""
    r"""(?:\s+/d|\s+-(?:path|literalpath))?(?:\s+(?P<arg>%s))?""" % CD_ARG,
    re.IGNORECASE,
)
CD_WORD_RE = re.compile(r"""(?<![\w.$/\\-])(?:%s)(?![\w./\\-])""" % CD_WORDS, re.IGNORECASE)  # any folder change
CONTINUATION_RE = re.compile(r"(?:\\|`)\r?\n")  # Bash `\` and PowerShell backtick line continuations

# gh pr merge flags that take a value (the next token, or after "=").
VALUE_LONG = {"--repo", "--body", "--body-file", "--subject", "--match-head-commit", "--author-email"}
# gh's own flags that take a value, read before `pr` so the value is no selector. gh rejects `--hostname` on
# `pr merge`, so matching it there is a safe over-catch: such a command never merges.
GH_VALUE_LONG = {"--hostname"}
VALUE_SHORT = {"-R", "-b", "-F", "-t", "-A"}


# ---- shared helpers ----

def record_dir():
    return os.environ.get("PRE_MERGE_REVIEW_DIR") or os.path.join(os.path.expanduser("~"), ".claude", "pre-merge-review")


def record_path(url, sha):
    return os.path.join(record_dir(), "%s-%s.json" % (hashlib.sha256(url.encode("utf-8")).hexdigest()[:16], sha))


def has_record(url, sha):
    try:
        with open(record_path(url, sha), encoding="utf-8") as f:
            data = json.load(f)
        return data.get("url") == url and data.get("sha") == sha
    except (OSError, ValueError, AttributeError):
        return False


def gh_command():
    override = os.environ.get("PRE_MERGE_REVIEW_GH")
    return [sys.executable, override] if override else ["gh"]


def run_gh(args, cwd=None, timeout=GH_TIMEOUT):
    """(returncode, stdout, first stderr line). Any failure to run gh is returncode -1."""
    if _deadline is not None:
        timeout = min(timeout, _deadline - time.monotonic())
        if timeout < 1:
            return -1, "", "the gate's gh calls used up their %d s budget" % GH_BUDGET
    return run_program("gh", gh_command() + list(args), cwd, timeout)


def run_program(name, argv, cwd=None, timeout=GH_TIMEOUT):
    """(returncode, stdout, first stderr line) of `argv`. Any failure to run it is returncode -1.

    Output goes to temporary files, not pipes: on a timeout, subprocess kills the program and then reads its pipes
    with no timeout, which on Windows can hang while a child of it still holds them."""
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = subprocess.run(argv, cwd=cwd or None, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                               timeout=timeout)
            out.seek(0)
            err.seek(0)
            stdout = out.read().decode("utf-8", errors="replace")
            stderr = err.read().decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return -1, "", "%s could not run (%s)" % (name, type(e).__name__)
    lines = [ln.strip() for ln in stderr.splitlines() if ln.strip()]
    return p.returncode, stdout, (lines[0] if lines else "%s exited with code %d" % (name, p.returncode))


def view_pr(selector, repo, fields, cwd=None, timeout=GH_TIMEOUT):
    """(dict, None) or (None, reason)."""
    args = ["pr", "view"] + ([selector] if selector else []) + (["-R", repo] if repo else []) + ["--json", fields]
    code, out, err = run_gh(args, cwd, timeout)
    if code != 0:
        return None, err
    try:
        data = json.loads(out)
    except ValueError:
        return None, "gh printed no JSON"
    if not isinstance(data, dict):
        return None, "gh printed no JSON object"
    return data, None


def valid_sha(sha):
    return isinstance(sha, str) and re.fullmatch(r"[0-9a-fA-F]{7,64}", sha) is not None


# ---- command parsing ----

def scan(text, esc):
    """Per position (and one past the end): (the quote open there or None, the parenthesis depth there). `esc` is
    the shell's escape character (`\\` in Bash, backtick in PowerShell): it makes the next character literal outside
    single quotes, so `\\"` inside `bash -c "..."` does not close the string. Heredocs, here-strings and comments are
    not understood (an apostrophe in one flips the state), so the state never decides whether a merge or a push is
    checked: it bounds a merge's arguments (a wrong selector meets GitHub's `--match-head-commit` check; a
    `--disable-auto` exemption needs the reading past the quote to agree) and makes a folder unknown."""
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


def region_end(text, start, limit, esc, outer=None, groups=None):
    """End of a command's arguments: the first separator, `)` (`"$(gh pr merge 3)"`) or `#` comment outside quotes,
    the closing `outer` quote when the command sits inside a quoted string (`bash -c "gh pr merge 3"`), or `limit`.
    The `&` of a redirect (`2>&1`, `&>file`) is not a separator. With a `groups` list, an unquoted `(...)` or `$(...)`
    opened inside the arguments is one argument (`-f body=$(cat a; cat b)`): its span goes into `groups`, an
    unclosed one running to the end."""
    quote = None
    skip = False
    opens = []
    n = min(len(text), limit)
    for i in range(start, n):
        c = text[i]
        if skip:
            skip = False
        elif c == esc and quote != "'":
            skip = True
        elif quote:
            if c == quote:
                quote = None
        elif c == outer:
            break
        elif c in "\"'":
            quote = c
        elif c == "&" and (text[i - 1] == ">" or text[i + 1:i + 2] == ">"):
            continue
        elif groups is not None and c == "(":
            opens.append(i)
        elif opens and c == ")":
            groups.append((opens.pop(), i + 1))
        elif opens and c in ";|&\n\r#":
            continue
        elif c in ";|&\n\r)" or (c == "#" and text[i - 1].isspace()):
            break
    else:
        i = n
    if groups is not None:
        groups.extend((o, i) for o in opens)
    return i


TOKEN_RE = re.compile(r"""(?:[^\s"']|"[^"]*"|'[^']*')+""")
REDIRECT_RE = re.compile(r"""^(?:[0-9]*|&)(?:>>?|<)&?""")
QUOTED_RE = re.compile(r""""([^"]*)"|'([^']*)'""")


def tokens(region):
    """Shell words, quotes removed, a quoted part inside a word kept whole (`--work-tree="C:\\a b"`). Backslashes stay
    as they are (Windows paths)."""
    out = []
    for t in TOKEN_RE.findall(region):
        t = QUOTED_RE.sub(lambda m: m.group(1) if m.group(1) is not None else m.group(2), t)
        if t:
            out.append(t)
    return out


def parse_merge(region):
    """{selector, repo, disable_only, match_head} from the text after `gh pr merge`. `disable_only`: it has
    `--disable-auto` and nothing that merges or turns auto-merge on (--auto, --merge, --squash, --rebase, --admin)."""
    selector = repo = match_head = None
    disable_auto = merges = False
    toks = tokens(region)
    i = 0
    while i < len(toks):
        t = toks[i]
        i += 1
        redirect = REDIRECT_RE.match(t)
        if redirect:  # `2>&1`, `>out.txt`; a bare `>` or `2>` takes the next word as its file
            if redirect.end() == len(t) and not t.endswith("&"):
                i += 1
            continue
        if t.startswith("--"):
            name, eq, val = t.partition("=")
            if name == "--disable-auto":
                disable_auto = True
            elif name in ("--auto", "--merge", "--squash", "--rebase", "--admin"):
                merges = True
            elif name in VALUE_LONG or name in GH_VALUE_LONG:
                if not eq and i < len(toks):
                    val = toks[i]
                    i += 1
                if name == "--repo":
                    repo = val or repo
                elif name == "--match-head-commit":
                    match_head = val or match_head
        elif t.startswith("-") and len(t) > 1:
            # short flags, alone or in a cluster (`-sd`); a flag that takes a value ends the cluster: the value is
            # the rest of the word (`-tmerge`, `-Ro/r`) or, when the flag is last, the next word
            for k, c in enumerate(t[1:], 1):
                if c in "msr":  # -m, -s, -r
                    merges = True
                elif "-" + c in VALUE_SHORT:
                    if k == len(t) - 1:
                        val = toks[i] if i < len(toks) else ""
                        i += 1
                    else:
                        val = t[k + 1:]
                    if c == "R":
                        repo = val or repo
                    break
        elif selector is None:
            selector = t
    return {"selector": selector, "repo": repo, "disable_only": disable_auto and not merges,
            "pins": [match_head] if match_head else [], "pin": "gh"}


def find_merges(command, states, esc):
    """One dict per `gh pr merge`, with `pos`, where it starts in the command."""
    matches = list(MERGE_RE.finditer(command))
    out = []
    for k, m in enumerate(matches):
        limit = matches[k + 1].start() if k + 1 < len(matches) else len(command)
        # the quote open after `merge`: a quoted command's (`bash -c "gh pr merge 3"`), not a quoted gh.exe path's
        pre = (m.group("gh") or "") + (m.group("pre") or "") + " "  # in gh's order: a later -R wins, as in gh
        outer = states[m.end()][0]
        merge = parse_merge(pre + command[m.end():region_end(command, m.end(), limit, esc, outer)])
        if outer:  # the quote may be misread (an apostrophe in a heredoc or comment): the arguments past it must
            # agree before `--disable-auto` exempts the merge (no pin backs that exemption up, unlike the selector)
            wide = parse_merge(pre + command[m.end():region_end(command, m.end(), limit, esc)])
            merge["disable_only"] = merge["disable_only"] and wide["disable_only"]
        merge["pos"] = m.start()
        out.append(merge)
    return out


def api_call_pins(command, endpoint, states, esc):
    """The `sha=<head>` fields of the `gh api` call that holds the endpoint at `endpoint`: from its `gh api` to the
    call's end, as region_end finds it, past any `$(...)` in a field (`-f commit_message=$(cat msg.txt)`). Why: a
    `sha=` of another call (`gh api .../commits -f sha=<head>; gh api -X PUT .../merge`, or one inside a `$(...)`)
    does not pin the merge. None found (no `gh api` before the endpoint, as with curl) = no pins."""
    calls = list(GH_API_RE.finditer(command, 0, endpoint))
    if not calls:
        return []
    start = calls[-1].end()
    groups = []
    # the quote open after `api`: a quoted command's (`bash -c "gh api ..."`), not a quoted gh.exe path's
    end = region_end(command, start, len(command), esc, states[start][0], groups)
    if end < endpoint or any(o < endpoint < c for o, c in groups):  # the endpoint is not this call's argument
        return []
    return [m.group("sha") for m in REST_PIN_RE.finditer(command, start, end)
            if not any(o < m.start() < c for o, c in groups)]


def find_rest_merges(command, states, esc):
    """One dict per REST merge endpoint (`repos/<owner>/<repo>/pulls/<n>/merge`), as find_merges gives, pinned by a
    `sha=<head>` field of its own `gh api` call. `{owner}/{repo}` is gh's current repository, found where gh runs.
    `unreadable` is set when the gate cannot read the endpoint (a variable in it, no `repos/<owner>/<repo>/` before
    it)."""
    out = []
    for m in REST_MERGE_RE.finditer(command):
        pins = api_call_pins(command, m.start(), states, esc)
        owner_repo = REST_REPO_RE.search(command, 0, m.start())
        owner, repo = owner_repo.group("owner", "repo") if owner_repo else (None, None)
        placeholders = (owner, repo) in (("{owner}", "{repo}"), (":owner", ":repo"))
        plain = all(re.fullmatch(r"[\w.-]+", part or "") for part in (owner, repo))
        out.append({"selector": m.group("number"), "repo": None if placeholders else "%s/%s" % (owner, repo),
                    "pins": pins, "pin": "rest", "pos": m.start(),
                    "unreadable": not m.group("number").isdigit() or not (placeholders or plain)})
    return out


def unquoted(command, start, limit, states, esc):
    """(position, character) of the text from `start` to `limit` as the shell hands it on: its own quotes dropped and
    its escapes undone (`\\"` in a double-quoted Bash string, `` `" `` and a doubled quote, `""` in "..." or `''` in
    '...', in PowerShell), so a GraphQL query reads the same in any quoting."""
    i = start
    while i < limit:
        c, quote = command[i], states[i][0]
        if esc == "`" and quote == c and command[i + 1:i + 2] == c and i + 1 < limit:  # scan reads close, then open
            yield i, c
            i += 2
        elif quote != states[i + 1][0]:  # the shell's own quote, opening or closing
            i += 1
        elif c == esc and quote != "'" and i + 1 < limit and not (
                esc == "\\" and quote == '"' and command[i + 1] not in '"\\$`'):  # Bash keeps `\` before others there
            yield i + 1, command[i + 1]
            i += 2
        else:
            yield i, c
            i += 1


def mutation_args(command, start, limit, states, esc):
    """(start, end) of the parenthesised arguments that open at `start` (spaces before the `(` allowed), up to
    `limit`; None when no `(` opens there. An unclosed list runs to `limit`. Why strings are skipped: a `(` or `)` in
    a value (`commitBody: "1) a"`) would end the list before its `expectedHeadOid`, or run it into the next mutation."""
    m = ARGS_OPEN_RE.match(command, start, limit)
    if not m:
        return None
    depth, string, escaped = 0, False, False
    for i, c in unquoted(command, m.end() - 1, limit, states, esc):
        if string:
            escaped, string = (False, True) if escaped else (c == "\\", c != '"')
        elif c == '"':
            string = True
        elif c in "()":
            depth += 1 if c == "(" else -1
            if depth == 0:
                return m.end(), i
    return m.end(), limit


def find_graphql_merges(command, states, esc):
    """One dict per GraphQL merge or auto-merge mutation: the `pullRequestId` written out as a literal in its own
    arguments (None when there is not exactly one, as with a `$variable` or an `input: $var`) and the
    `expectedHeadOid` pins there. Why its own arguments: another mutation in the query (`updatePullRequestBranch`)
    can name a reviewed pull request and head while the merge names neither."""
    matches = list(GRAPHQL_MERGE_RE.finditer(command))
    out = []
    for k, m in enumerate(matches):
        limit = matches[k + 1].start() if k + 1 < len(matches) else len(command)
        start, end = mutation_args(command, m.end(), limit, states, esc) or (m.end(), m.end())
        ids = [n.group("id") for n in GRAPHQL_PR_RE.finditer(command, start, end)]
        named = len(GRAPHQL_PR_NAME_RE.findall(command[start:end]))
        out.append({"node": ids[0] if len(ids) == 1 and named == 1 else None, "pin": "graphql", "pos": m.start(),
                    "pins": [p.group("sha") for p in GRAPHQL_PIN_RE.finditer(command, start, end)]})
    return out


def mentions_merge(command):
    """Whether the text holds any merge the gate checks: the crash path refuses on this alone."""
    return any(r.search(command) for r in (MERGE_RE, REST_MERGE_RE, GRAPHQL_MERGE_RE))


def norm_dir(path, cwd):
    """A folder argument as a native path: strips quotes, expands ~, maps Git Bash /c/x to C:/x, resolves against cwd.
    UNKNOWN on Windows for a path rooted without a drive (`/tmp/x`: Git Bash maps it under its own install folder,
    PowerShell under the current drive) and for a relative path against an UNKNOWN cwd."""
    path = path.strip("\"'")
    if path == "~" or path.startswith(("~/", "~\\")):
        path = os.path.expanduser(path)
    if os.name == "nt":
        m = re.match(r"^/([A-Za-z])(?:/(.*))?$", path)
        if m:
            path = "%s:/%s" % (m.group(1), m.group(2) or "")
        elif re.match(r"^[/\\](?![/\\])", path):
            return UNKNOWN
    if not os.path.isabs(path) and cwd:
        if cwd == UNKNOWN:
            return UNKNOWN
        path = os.path.join(cwd, path)
    return path


def dir_at(command, pos, cwd, states):
    """The folder a command at `pos` runs in: cwd, moved by each `cd`/`Set-Location` before it. UNKNOWN when one of
    them goes somewhere the gate cannot resolve (`cd -`, a variable, `/tmp` on Windows), or is not a plain statement
    of its own: inside parentheses (a subshell in Bash, not in PowerShell), inside quotes (`bash -c "cd x && ..."`,
    or text such as `git commit -m "cd x"`), `popd`, or a `cd` the gate cannot parse."""
    plain = {m.start("word"): m for m in CD_RE.finditer(command, 0, pos)}
    d = cwd
    for w in CD_WORD_RE.finditer(command, 0, pos):
        m = plain.get(w.start())
        quote, depth = states[w.start()]
        if m is None or quote or depth:
            d = UNKNOWN
            continue
        arg = m.group("arg")
        if arg is None:  # a bare `cd` goes home
            d = os.path.expanduser("~")
        elif arg == "-" or "$" in arg or "%" in arg:
            d = UNKNOWN
        else:
            path = norm_dir(arg, None if d == UNKNOWN else d)
            d = path if path != UNKNOWN and os.path.isabs(path) else UNKNOWN
    return d


def push_dir(options, d):
    """The folder a `git [options] push` works in, from its -C, --work-tree and --git-dir options."""
    toks = tokens(options)
    work_tree = git_dir = None
    i = 0
    while i < len(toks):
        t = toks[i]
        i += 1
        name, eq, val = t.partition("=")
        if t == "-C" and i < len(toks):
            d = norm_dir(toks[i], d)  # several -C stack, as in git
            i += 1
        elif t == "-c":
            i += 1
        elif name in ("--work-tree", "--git-dir", "--namespace"):
            if not eq and i < len(toks):
                val = toks[i]
                i += 1
            if name == "--work-tree" and val:
                work_tree = norm_dir(val, d)
            elif name == "--git-dir" and val:
                git_dir = norm_dir(val, d).rstrip("/\\")
    if work_tree:
        return work_tree
    if git_dir:
        return os.path.dirname(git_dir) if os.path.basename(git_dir).lower() == ".git" else git_dir
    return d


def find_push_dirs(command, cwd, states):
    """One folder per `git push`, deduplicated. A push from a folder the gate cannot resolve is skipped (fail open)."""
    dirs = []
    for m in PUSH_RE.finditer(command):
        d = dir_at(command, m.start(), cwd, states)
        if d == UNKNOWN:
            continue
        d = push_dir(m.group(1) or "", d)
        if d == UNKNOWN:
            continue
        if d not in dirs:
            dirs.append(d)
    return dirs


# ---- check ----

def deny(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
    }}))


PINS = {  # how each spelling names the reviewed head, so GitHub refuses the merge if the head moves after the check
    "gh": ("--match-head-commit %s", "--match-head-commit", "to the merge"),
    "rest": ("-f sha=%s", "the `sha` field", "to the call"),
    "graphql": ('expectedHeadOid: "%s"', "expectedHeadOid", "to the mutation's input"),
}


def pin_problem(pin, pins, sha):
    """Why the merge's pins do not name the reviewed head `sha` in full, or None."""
    if sha.lower() in (p.strip().lower() for p in pins):
        return None
    form, name, where = PINS[pin]
    found = "names %s, not" % pins[0][:7] if pins else "is missing; it must name"
    return ("Merge refused: %s %s the reviewed head. Add `%s` %s, so GitHub refuses it if the head moves after this "
            "check." % (name, found, form % sha, where))


def check_merge(merge, directory, cwd, sets_gh_repo):
    if merge.get("unreadable"):
        return ("Merge refused: the gate cannot read which pull request this `gh api` call merges. Merge with "
                "`gh pr merge <PR url> --match-head-commit <head>` after %s." % SKILL)
    selector, repo = merge["selector"], merge["repo"]
    by_url = bool(selector) and selector.lower().startswith(("http://", "https://"))
    where = "PR %s" % selector if selector else "this branch's PR"
    if not by_url and not repo:
        if sets_gh_repo:
            return ("Merge refused: the command sets GH_REPO, so the gate cannot be sure it checks the PR gh would "
                    "merge. Name the PR by its URL (or -R owner/repo), and use %s before merging." % SKILL)
        if directory == UNKNOWN:
            return ("Merge refused: the command changes folder in a way the gate cannot follow (`cd -`, a variable, a "
                    "subshell or a quoted command), so it cannot tell which repository's PR this is. Name the PR by its "
                    "URL, and use %s before merging." % SKILL)
    pr, err = view_pr(selector, repo, VIEW_MERGE, cwd if directory == UNKNOWN else directory)
    return review_problem(pr, err, where, merge)


def check_graphql_merge(merge, cwd):
    """A GraphQL merge (or auto-merge) of the pull request whose node id the mutation names."""
    if not merge["node"]:
        return ("Merge refused: the gate cannot read which pull request this GraphQL mutation merges: write its "
                "`pullRequestId` out in the mutation, or merge with `gh pr merge <PR url> --match-head-commit <head>`, "
                "after %s." % SKILL)
    code, out, err = run_gh(["api", "graphql", "-f", "query=" + NODE_QUERY, "-f", "id=" + merge["node"]], cwd)
    pr = None
    if code == 0:
        try:
            pr = (json.loads(out).get("data") or {}).get("node")
        except (ValueError, AttributeError):
            pass
        err = "gh printed no pull request"
    return review_problem(pr if isinstance(pr, dict) else None, err, "pull request %s" % merge["node"], merge)


def review_problem(pr, err, where, merge):
    """Why the pull request gh gave (`pr`, or None and `err`) may not merge: no review recorded at its head, or the
    merge does not pin that head. None when it may."""
    if pr is None:
        return ("Merge refused: could not read %s (%s). Fix that or name the PR explicitly, then use %s before merging."
                % (where, err, SKILL))
    url, sha = pr.get("url"), pr.get("headRefOid")
    if not url or not valid_sha(sha):
        return "Merge refused: gh gave no URL or head commit for %s. Use %s before merging." % (where, SKILL)
    if not has_record(url, sha):
        return ("Merge refused: PR #%s (%s) has no pre-merge review at head %s. Use %s: review this head, fix the real "
                "findings, record the review, then merge. A head that adds commits to a recorded one is recorded with "
                "`record --fixes-of <reviewed sha>`."
                % (pr.get("number"), url, sha[:7], SKILL))
    return pin_problem(merge["pin"], merge["pins"], sha)


def check_push(directory):
    pr, _ = view_pr(None, None, VIEW_PUSH, directory)
    if pr is None:  # no PR yet, or gh unavailable: a new branch must be pushable
        return None
    if pr.get("state") == "OPEN" and pr.get("autoMergeRequest"):
        return ("Push refused: PR #%s (%s) is open with auto-merge on, so the new commits would merge without a "
                "review. Run `gh pr merge %s --disable-auto` as its own command first (the gate reads auto-merge "
                "before a command runs, so a disable in the same command does not count), then push, then use %s "
                "and merge." % (pr.get("number"), pr.get("url"), pr.get("url"), SKILL))
    return None


def check_command(command, cwd, esc="\\"):
    """The refusal reasons for one shell command (empty = allowed). `esc`: the shell's escape character."""
    command = CONTINUATION_RE.sub(" ", command)
    states = scan(command, esc)
    reasons = []
    merges = [m for m in find_merges(command, states, esc) if not m["disable_only"]] + find_rest_merges(command, states, esc)
    graphql = find_graphql_merges(command, states, esc)
    if (merges or graphql) and PUSH_RE.search(command):
        reasons.append("Merge refused: a command that pushes and merges together would merge unreviewed commits. "
                       "Push in one command, use %s, then merge in another." % SKILL)
    else:
        sets_gh_repo = "GH_REPO" in command
        seen = set()
        for merge in merges:
            directory = dir_at(command, merge["pos"], cwd, states)
            key = (merge["selector"], merge["repo"], merge["pin"], tuple(merge["pins"]), merge.get("unreadable"),
                   directory)
            if key in seen:
                continue
            seen.add(key)
            reason = check_merge(merge, directory, cwd, sets_gh_repo)
            if reason:
                reasons.append(reason)
        for merge in graphql:
            key = (merge["node"], tuple(merge["pins"]))
            if key in seen:
                continue
            seen.add(key)
            reason = check_graphql_merge(merge, cwd)
            if reason:
                reasons.append(reason)
    for directory in find_push_dirs(command, cwd, states):
        reason = check_push(directory)
        if reason:
            reasons.append(reason)
    return reasons


def check(stdin_bytes):
    global _deadline
    try:
        data = json.loads(stdin_bytes.decode("utf-8-sig", errors="replace"))
        tool = data.get("tool_name")
        command = (data.get("tool_input") or {}).get("command")
        cwd = data.get("cwd") or None
    except (ValueError, AttributeError):
        return 0
    # Why Monitor: it runs a shell command (`command`, in the Bash tool's shell; 2.1.332), so a merge can go through it
    if tool not in ("Bash", "PowerShell", "Monitor") or not isinstance(command, str):
        return 0
    _deadline = time.monotonic() + GH_BUDGET
    command = CONTINUATION_RE.sub(" ", command)  # before the try, so the crash path sees a continued merge too
    try:
        reasons = check_command(command, cwd, "`" if tool == "PowerShell" else "\\")
    except Exception as e:  # a crash would exit 1, which Claude Code takes as allow: never for a merge
        reasons = []
        if mentions_merge(command):
            reasons.append("Merge refused: the pre-merge gate failed (%s: %s). Fix gate.py, or merge after %s with "
                           "the gate working." % (type(e).__name__, e, SKILL))
    if reasons:
        deny(" ".join(reasons))
    return 0


# ---- record ----

def body_posted(comments, body):
    """Whether one of the PR's comments (gh's `comments` list) already has this body, line endings aside."""
    def norm(text):
        return text.replace("\r\n", "\n").strip() if isinstance(text, str) else None
    want = norm(body)
    return isinstance(comments, list) and any(isinstance(c, dict) and norm(c.get("body")) == want for c in comments)


SHA = r"[0-9a-f]{40}|[0-9a-f]{64}"
REVIEW_HEADER = "**Pre-merge review** of %s (built-in `/code-review high` and `/mattpocock-skills:code-review`)"
FIXES_HEADER = "**Pre-merge review** of %s: fixes of the reviewed %s, not reviewed again"
RECORD_RE = re.compile(r"\s*\*\*Pre-merge review\*\* of (%s)(?: \(|: fixes of the reviewed (%s),)" % (SHA, SHA))


def recorded_heads(comments):
    """(the heads reviewed, {head: the reviewed head it fixes}) from the record comments the gh user posted on the PR.
    Why the PR's comments: a pending review writes no record file, and another PC has none of a review recorded here.
    Why the user's own: anyone can comment, and a quoted record would pass for one."""
    reviews, fixes = set(), {}
    for c in comments if isinstance(comments, list) else []:
        if isinstance(c, dict) and c.get("viewerDidAuthor") is True and isinstance(c.get("body"), str):
            m = RECORD_RE.match(c["body"])
            if m and m.group(2):
                fixes[m.group(1)] = m.group(2)
            elif m:
                reviews.add(m.group(1))
    return reviews, fixes


def descends_from(url, reviewed, head):
    """(whether GitHub has `reviewed` among the ancestors of `head`, or as `head`, in the PR's repository, the reason).
    Why GitHub's compare: it is the history GitHub merges, and a PR's commit list stops at 250."""
    m = re.match(r"https?://([^/]+)/([^/]+)/([^/]+)/pull/", url)
    if m is None:
        return False, "cannot read the repository from %s" % url
    code, out, err = run_gh(["api", "--hostname", m.group(1), "repos/%s/%s/compare/%s...%s"
                             % (m.group(2), m.group(3), reviewed, head), "--jq", ".status"], timeout=RECORD_TIMEOUT)
    if code != 0:
        return False, err
    status = out.strip()
    return status in ("ahead", "identical"), "GitHub compares them as %s" % (status or "nothing")


def record(argv):
    ap = argparse.ArgumentParser(prog="gate.py record", description="Post the review summary and record the review.")
    ap.add_argument("pr")
    ap.add_argument("--head", required=True, help="the PR's head this records, the reviewed commit or with --fixes-of "
                    "the fixed one (full SHA or a prefix of 7+ characters)")
    ap.add_argument("--summary", required=True)
    ap.add_argument("-R", "--repo")
    ap.add_argument("--fixes-of", metavar="SHA",
                    help="the reviewed commit, in full: the head only adds commits to it, which are not reviewed again")
    ap.add_argument("--pending", action="store_true",
                    help="fixes are to come: post the review comment, which --fixes-of starts from, with no gate record")
    args = ap.parse_args(argv)
    if args.pending and args.fixes_of:
        ap.error("--pending is for the reviewed head, before its fixes; --fixes-of records them")

    def fail(msg):
        print("record failed: %s" % msg, file=sys.stderr)
        return 1

    try:
        with open(args.summary, encoding="utf-8-sig") as f:
            summary = f.read().strip()
    except (OSError, UnicodeDecodeError) as e:
        return fail("cannot read the summary file (%s)" % e)
    if not summary:
        return fail("the summary file is empty. Write the review's findings and what was done about each, as %s says."
                    % SKILL)
    seen = args.head.strip().lower()
    if re.fullmatch(r"[0-9a-f]{7,64}", seen) is None:  # 40 for SHA-1, 64 for SHA-256 repositories
        return fail("--head must be the PR's head, 7 to 64 hex characters, got %r" % args.head)
    reviewed = (args.fixes_of or "").strip().lower()
    if args.fixes_of is not None and re.fullmatch(SHA, reviewed) is None:
        return fail("--fixes-of must be the reviewed commit's full SHA, as its record comment names it, got %r"
                    % args.fixes_of)
    pr, err = view_pr(args.pr, args.repo, VIEW_MERGE + ",comments", timeout=RECORD_TIMEOUT)
    if pr is None:
        return fail("could not read the PR (%s)" % err)
    url, sha = pr.get("url"), pr.get("headRefOid")
    if not url or not valid_sha(sha):
        return fail("gh gave no URL or head commit")
    if pr.get("state") != "OPEN":
        return fail("PR #%s is %s, not OPEN. Only an open PR is reviewed and recorded (%s)."
                    % (pr.get("number"), pr.get("state"), SKILL))
    if not sha.lower().startswith(seen):
        return fail("the head moved: --head names %s, the PR is now at %s. Record %s as fixes of the reviewed head "
                    "(--fixes-of), or review it with %s." % (seen[:7], sha[:7], sha[:7], SKILL))
    if reviewed:
        reviews, fixes = recorded_heads(pr.get("comments"))
        # Why: the new comment would call it the reviewed head, and no review saw it
        if reviewed in fixes and reviewed not in reviews:
            return fail("%s is itself recorded as fixes of %s: name %s, the head the review saw."
                        % (reviewed[:7], fixes[reviewed][:7], fixes[reviewed][:7]))
        if reviewed not in reviews:
            return fail("PR #%s has no review record of %s. Record the reviewed head before its fixes are pushed, or "
                        "review this head with %s." % (pr.get("number"), reviewed[:7], SKILL))
        descends, why = descends_from(url, reviewed, sha)
        if not descends:
            return fail("the head %s does not descend from the reviewed %s (%s), so its commits are no fixes of that "
                        "review. Review this head with %s." % (sha[:7], reviewed[:7], why, SKILL))
        body = (FIXES_HEADER % (sha, reviewed)) + "\n\n%s\n" % summary
        done = "recorded %s at %s, fixes of %s" % (url, sha[:7], reviewed[:7])
    else:
        body = (REVIEW_HEADER % sha) + "\n\n%s\n" % summary
        done = "recorded %s at %s" % (url, sha[:7])
    if body_posted(pr.get("comments"), body):  # a retry after a timeout or a failed record write: post it once
        print("the same review comment is already on the PR; not posting it again")
    else:
        fd, tmp = tempfile.mkstemp(prefix="pre-merge-review-", suffix=".md")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
            code, _, err = run_gh(["pr", "comment", args.pr] + (["-R", args.repo] if args.repo else [])
                                  + ["--body-file", tmp], timeout=RECORD_TIMEOUT)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        if code != 0:
            return fail("the PR comment was not posted, so nothing is recorded (%s)" % err)
    if args.pending:  # Why: a failed push or a stopped session must not let the head merge without its fixes (#170)
        try:  # an earlier record of this head is withdrawn too
            os.remove(record_path(url, sha))
        except FileNotFoundError:
            pass
        except OSError as e:
            return fail("the comment is posted but the earlier gate record of %s could not be removed (%s)"
                        % (sha[:7], e))
        print("%s at %s, fixes to come: no gate record" % (url, sha[:7]))
        return 0
    try:
        os.makedirs(record_dir(), exist_ok=True)
        path = record_path(url, sha)
        part = path + ".tmp"
        with open(part, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"url": url, "sha": sha, "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}, f)
        os.replace(part, path)
    except OSError as e:
        return fail("the comment is posted but the record could not be written (%s)" % e)
    print(done)
    return 0


# ---- release ----

MARKETPLACE = ".claude-plugin/marketplace.json"  # where Claude Code reads a repository's marketplace
MISSING = "release missing: "  # the start of each finding release prints


class ReleaseError(Exception):
    pass


def git_text(args):
    code, out, err = run_program("git", ["git"] + args, timeout=RECORD_TIMEOUT)
    if code != 0:
        raise ReleaseError("git %s failed (%s)" % (args[0], err))
    return out


def json_at(rev, path):
    """The JSON object in `path` at commit `rev`, or None when the commit has no such file."""
    code, out, _ = run_program("git", ["git", "show", "%s:%s" % (rev, path)], timeout=RECORD_TIMEOUT)
    if code != 0:  # the commit is verified first, so a failed show is a missing file
        return None
    try:
        data = json.loads(out.lstrip("﻿"))
    except ValueError:
        raise ReleaseError("%s at %s is not JSON" % (path, rev)) from None
    if not isinstance(data, dict):
        raise ReleaseError("%s at %s is not a JSON object" % (path, rev))
    return data


def listed(rev):
    """{name: (folder, entry)} for each plugin the marketplace at `rev` lists from a folder of the repository: a
    `./` path from the repository's root, or a bare name under `metadata.pluginRoot`, as Claude Code resolves them.
    The folder is "." for the root itself."""
    market = json_at(rev, MARKETPLACE) or {}
    root = (market.get("metadata") or {}).get("pluginRoot")
    out = {}
    for entry in market.get("plugins") or []:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        source = entry.get("source")
        if isinstance(source, str) and source.startswith("./"):
            out[entry["name"]] = (posixpath.normpath(source), entry)
        elif isinstance(source, str) and isinstance(root, str):
            out[entry["name"]] = (posixpath.normpath(posixpath.join(root, source)), entry)
    return out


def in_folder(path, folder):
    return folder == "." or path.startswith(folder + "/")


def version_of(rev, folder, entry):
    """(version, file it is set in) at `rev`, resolved as Claude Code does: the plugin's manifest, then its marketplace
    entry. (None, None) when neither sets one."""
    # Why normpath: `<rev>:./x` is read from the current folder, `<rev>:x` from the repository's root
    manifest = posixpath.normpath(posixpath.join(folder, ".claude-plugin/plugin.json"))
    for value, where in (((json_at(rev, manifest) or {}).get("version"), manifest), (entry.get("version"), MARKETPLACE)):
        if isinstance(value, str) and value.strip():
            return value.strip(), where
    return None, None


def raised(old, new):
    """Whether `new` is above `old`, part by part when both are dotted numbers (1.0.10 above 1.0.9), else whether it
    differs: Claude Code updates a plugin whenever its version string changes. No `new` version is a release on every
    commit, as Claude Code then versions the plugin by its commit."""
    if new is None:
        return True
    parts = [v.split(".") if v and re.fullmatch(r"\d+(?:\.\d+)*", v) else None for v in (old, new)]
    if None in parts:
        return new != old
    width = max(len(p) for p in parts)
    old_key, new_key = ([int(n) for n in p] + [0] * (width - len(p)) for p in parts)
    return new_key > old_key


def release_findings(base, head):
    """One line per plugin listed at `base` and `head` whose files the change from `base` to `head` touches while its
    version stays where `base` has it. Why both: a plugin the base does not list has no release yet to raise."""
    for rev in (base, head):
        code, _, err = run_program("git", ["git", "rev-parse", "--verify", "--quiet", rev + "^{commit}"],
                                   timeout=RECORD_TIMEOUT)
        if code != 0:
            raise ReleaseError("this repository has no commit %s (%s); fetch it first" % (rev, err))
    # Why --no-renames: a rename lists only its new path, so a file moved out of a plugin would not count as its change
    diff = git_text(["diff", "--name-only", "--no-renames", "-z", "%s...%s" % (base, head)])
    changed = [p for p in diff.split("\0") if p]
    before, after = listed(base), listed(head)
    findings = []
    for name, (folder, entry) in sorted(after.items()):
        touched = [p for p in changed if in_folder(p, folder)]
        if name not in before or not touched:
            continue
        old, _ = version_of(base, *before[name])
        new, where = version_of(head, folder, entry)
        if not raised(old, new):
            more = " and %d more" % (len(touched) - 1) if len(touched) > 1 else ""
            findings.append("%s%s (%s): the change touches %s%s and leaves its version at %s; raise it in %s"
                            % (MISSING, name, folder, touched[0], more, new, where))
    return findings


def release(argv):
    ap = argparse.ArgumentParser(prog="gate.py release", description="Name each plugin the repository's marketplace "
                                 "lists whose files the change touches without raising its version.")
    ap.add_argument("base", help="the base branch's tip, as git names it (origin/main)")
    ap.add_argument("head", help="the PR's head commit")
    args = ap.parse_args(argv)
    try:
        findings = release_findings(args.base, args.head)
    except ReleaseError as e:
        print("release failed: %s" % e, file=sys.stderr)
        return 1
    print("\n".join(findings) or "no release missing")
    return 0


def main(argv):
    if len(argv) >= 2 and argv[1] == "check":
        return check(sys.stdin.buffer.read())
    if len(argv) >= 2 and argv[1] == "record":
        return record(argv[2:])
    if len(argv) >= 2 and argv[1] == "release":
        return release(argv[2:])
    print("usage: gate.py check | gate.py record <pr> --head <sha> --summary <file> [-R repo] "
          "[--pending | --fixes-of <sha>] | "
          "gate.py release <base> <head>", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
