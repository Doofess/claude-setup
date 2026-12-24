"""The lead plugin's pre-merge-review: gate.py's PreToolUse gate and record command against a fake `gh`, the gate as the
plugin's hook, and the skill's rules."""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Why: the shared helpers sit beside this file
from support import git_bash, hook_shells, load, python_folder, pythons_ran, section

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# #289: the lead plugin is the skill's one source; the installer copies it to the user level from there (#292).
PLUGIN = os.path.join(ROOT, "plugins", "lead")
SKILL_DIR = os.path.join(PLUGIN, "skills", "pre-merge-review")
GATE = os.path.join(SKILL_DIR, "gate.py")

SHA_A = "a" * 40
SHA_B = "b" * 40
URL = "https://github.com/o/r/pull/7"
PIN = " --match-head-commit " + SHA_A  # every allowed merge names the reviewed head

# The fake gh. State (PRs, switches) is a JSON file the test rewrites; every call is appended to calls.jsonl.
FAKE_GH = r'''
import json, os, sys

state_path = os.environ["FAKE_GH_STATE"]
with open(state_path, encoding="utf-8") as f:
    state = json.load(f)
args = sys.argv[1:]
call = {"args": args, "cwd": os.getcwd()}
if args[:2] == ["pr", "comment"]:
    with open(args[args.index("--body-file") + 1], encoding="utf-8") as f:
        call["body"] = f.read()
with open(os.path.join(os.path.dirname(state_path), "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps(call) + "\n")
if state.get("fail"):
    sys.stderr.write("gh: network down\nsecond line\n")
    sys.exit(1)
if args[:2] == ["pr", "view"]:
    rest = args[2:]
    selector = None
    i = 0
    while i < len(rest):
        if rest[i] in ("-R", "--json"):
            i += 2
            continue
        selector = rest[i]
        i += 1
    fields = rest[rest.index("--json") + 1].split(",")
    for pr in state["prs"]:
        if selector is None and pr.get("current") or selector in (str(pr["number"]), pr["url"], pr.get("branch")):
            print(json.dumps({k: pr.get(k) for k in fields}))
            sys.exit(0)
    sys.stderr.write('no pull requests found for "%s"\n' % selector)
    sys.exit(1)
if args[:2] == ["api", "graphql"]:  # the gate looks a pull request up by its node id
    node_id = [a.split("=", 1)[1] for a in args if a.startswith("id=")][0]
    for pr in state["prs"]:
        if pr["id"] == node_id:
            print(json.dumps({"data": {"node": {k: pr[k] for k in ("url", "number", "headRefOid", "state")}}}))
            sys.exit(0)
    sys.stderr.write("GraphQL: Could not resolve to a node with the global id of '%s'\n" % node_id)
    sys.exit(1)
compare_paths = [a for a in args if a.startswith("repos/") and "/compare/" in a]
if args[:1] == ["api"] and compare_paths:  # how the head stands to the base, from the [ancestor, descendant] pairs
    base, head = compare_paths[0].rsplit("/", 1)[1].split("...")
    if base not in state.get("known_commits", [base]):
        sys.stderr.write("gh: Not Found (HTTP 404)\n")
        sys.exit(1)
    status = "identical" if base == head else "ahead" if [base, head] in state.get("ancestors", []) else "diverged"
    print(status if args[-2:] == ["--jq", ".status"] else json.dumps({"status": status}))
    sys.exit(0)
if args[:2] == ["pr", "comment"]:
    if state.get("comment_fail"):
        sys.stderr.write("gh: comment refused\n")
        sys.exit(1)
    for pr in state["prs"]:  # GitHub keeps the comment: later views list it
        if args[2] in (str(pr["number"]), pr["url"]):
            pr.setdefault("comments", []).append({"body": call["body"].replace("\n", "\r\n"), "viewerDidAuthor": True})
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f)
    sys.exit(0)
sys.stderr.write("fake gh: unexpected %r\n" % args)
sys.exit(2)
'''


def pr(number=7, sha=SHA_A, state="OPEN", auto=None, current=True, branch="feat/x", url=None):
    return {"number": number, "url": url or "https://github.com/o/r/pull/%d" % number, "headRefOid": sha,
            "state": state, "autoMergeRequest": auto, "current": current, "branch": branch, "id": "PR_kw%d" % number}


def load_gate():
    return load(GATE, "pre_merge_gate")


class GateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pre merge ")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.records = os.path.join(self.tmp, "records")
        self.cwd = os.path.join(self.tmp, "my repo")
        os.makedirs(self.cwd)
        self.state_path = os.path.join(self.tmp, "state.json")
        self.calls_path = os.path.join(self.tmp, "calls.jsonl")
        self.fake = os.path.join(self.tmp, "fake_gh.py")
        with open(self.fake, "w", encoding="utf-8") as f:
            f.write(FAKE_GH)
        self.set_state([pr()])

    def set_state(self, prs, **extra):
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(dict(prs=prs, **extra), f)

    def env(self):
        env = dict(os.environ)
        env.update(PRE_MERGE_REVIEW_DIR=self.records, PRE_MERGE_REVIEW_GH=self.fake, FAKE_GH_STATE=self.state_path,
                   HOME=self.tmp, USERPROFILE=self.tmp)  # `~` in a command is the test folder
        return env

    def run_gate(self, argv, stdin=None):
        return subprocess.run([sys.executable, "-I", "-S", GATE] + argv, input=stdin, capture_output=True, text=True,
                              encoding="utf-8", env=self.env())

    def check(self, command, tool="Bash", cwd=None):
        payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": cwd or self.cwd}
        p = self.run_gate(["check"], json.dumps(payload))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout) if p.stdout.strip() else None

    def denial(self, command, **kw):
        out = self.check(command, **kw)
        self.assertIsNotNone(out, "expected a refusal for: " + command)
        hso = out["hookSpecificOutput"]
        self.assertEqual(hso["hookEventName"], "PreToolUse")
        self.assertEqual(hso["permissionDecision"], "deny")
        return hso["permissionDecisionReason"]

    def calls(self):
        if not os.path.exists(self.calls_path):
            return []
        with open(self.calls_path, encoding="utf-8") as f:
            return [json.loads(ln) for ln in f if ln.strip()]

    def view_calls(self):
        return [c for c in self.calls() if c["args"][:2] == ["pr", "view"]]

    def write_summary(self, text="Two findings, both fixed."):
        path = os.path.join(self.tmp, "summary.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def record(self, pr_ref="7", head=SHA_A, summary=None, *extra):
        return self.run_gate(["record", pr_ref, "--head", head, "--summary", summary or self.write_summary(), *extra])

    def record_files(self):
        return sorted(os.listdir(self.records)) if os.path.isdir(self.records) else []


class MergeTest(GateCase):
    def test_refused_without_a_record(self):
        reason = self.denial("gh pr merge --auto --merge")
        self.assertIn("#7", reason)
        self.assertIn(URL, reason)
        self.assertIn("aaaaaaa", reason)
        self.assertNotIn("a" * 8, reason)
        self.assertIn("pre-merge-review skill", reason)

    def test_allowed_with_a_record_and_refused_again_after_the_head_moves(self):
        p = self.record()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIsNone(self.check("gh pr merge 7 --squash --delete-branch" + PIN))
        self.set_state([pr(sha=SHA_B)])
        reason = self.denial("gh pr merge 7 --squash --delete-branch")
        self.assertIn("bbbbbbb", reason)

    def test_gh_level_repo_flag_before_pr(self):
        # #469: gh takes its repo flag, and merge's own flags with `=` or bundled, before the command group (and
        # between `pr` and `merge`) too, so these merge as `gh pr merge` does
        cmds = ("gh -R o/r pr merge 7 --squash", "gh --repo o/r pr merge 7", "gh --repo=o/r pr merge 7",
                "gh --squash=true pr merge 7", "gh --auto=true pr merge 7", "gh --admin=true pr merge 7",
                "gh -sd pr merge 7", "gh --repo o/r --delete-branch=true pr merge 7", "gh pr --squash=true merge 7",
                "gh --hostname github.com -sd pr -R o/r --admin=true merge 7")
        for cmd in cmds:
            self.assertIn("no pre-merge review", self.denial(cmd), cmd)
        self.record()
        for cmd in cmds:
            self.assertIsNone(self.check(cmd + PIN), cmd)
            self.assertIn("is missing", self.denial(cmd), cmd)

    def test_the_record_belongs_to_one_pr(self):
        self.record()
        self.set_state([pr(), pr(number=8, current=False)])
        self.assertIn("#8", self.denial("gh pr merge 8"))

    def test_disable_auto_passes_without_asking_gh(self):
        self.assertIsNone(self.check("gh pr merge 7 --disable-auto"))
        self.assertIsNone(self.check("gh pr merge --disable-auto"))
        self.assertEqual(self.calls(), [])

    def test_merge_chained_with_a_push_is_refused(self):
        self.record()
        for cmd in ("git push && gh pr merge 7 --auto", "gh pr merge 7; git push origin HEAD",
                    "git -C . push | gh pr merge 7"):
            self.assertIn("pushes and merges", self.denial(cmd), cmd)

    def test_selector_forms(self):
        self.set_state([pr(), pr(number=8, current=False, branch="fix/y")])
        self.record()
        cases = [
            ("gh pr merge", None, None),
            ("gh pr merge --squash", None, None),
            ("gh pr merge 8", "8", None),
            ("gh pr merge --squash 8 --delete-branch", "8", None),
            ("gh pr merge https://github.com/o/r/pull/8", "https://github.com/o/r/pull/8", None),
            ("gh pr merge fix/y", "fix/y", None),
            ("gh pr merge 8 -R o/r", "8", "o/r"),
            ("gh pr merge -R o/r 8", "8", "o/r"),
            ("gh pr merge 8 --repo o/r", "8", "o/r"),
            ("gh pr merge 8 --repo=o/r", "8", "o/r"),
            ("gh pr merge -Ro/r 8", "8", "o/r"),
            ("gh pr merge --body 'two words' 8", "8", None),
            ("gh pr merge --body \"a; b\" 8", "8", None),
            ("gh.exe pr merge 8", "8", None),
            ('"C:\\Program Files\\GitHub CLI\\gh.exe" pr merge 8', "8", None),
            # `pr`'s own -R/--repo before `merge`, and quoted words: gh takes them all
            ("gh pr -R o/r merge 8 --auto", "8", "o/r"),
            ("gh pr -Ro/r merge 8", "8", "o/r"),
            ("gh pr --repo o/r merge 8", "8", "o/r"),
            ("gh pr --repo=o/r merge 8", "8", "o/r"),
            # gh's own flags before `pr` (#469); a later -R wins, as in gh
            ("gh -R o/r pr merge 8", "8", "o/r"),
            ("gh -Ro/r pr merge 8", "8", "o/r"),
            ("gh --repo o/r pr merge 8", "8", "o/r"),
            ("gh --repo=o/r pr merge 8", "8", "o/r"),
            ("gh --hostname github.com pr merge 8", "8", None),
            ("gh --hostname=github.com -R o/r pr merge 8", "8", "o/r"),
            ("gh -R a/b pr -R o/r merge 8", "8", "o/r"),
            ('"C:\\Program Files\\GitHub CLI\\gh.exe" -R o/r pr merge 8', "8", "o/r"),
            ('bash -c "gh -R o/r pr merge 8"', "8", "o/r"),
            ('gh "pr" merge 8', "8", None),
            ("gh pr 'merge' 8", "8", None),
            # a redirect's & does not end the arguments; an escaped quote does not end a quoted command
            ("gh pr merge 2>&1 8 -R o/r", "8", "o/r"),
            ('bash -c "gh pr merge 8 --subject \\"a b\\" -R o/r"', "8", "o/r"),
        ]
        for cmd, selector, repo in cases:
            with self.subTest(cmd=cmd):
                os.path.exists(self.calls_path) and os.remove(self.calls_path)
                self.check(cmd)
                views = self.view_calls()
                self.assertEqual(len(views), 1)
                args = views[0]["args"]
                self.assertEqual(args[:2], ["pr", "view"])
                self.assertEqual(args[2] if selector else None, selector)
                self.assertEqual(args[args.index("-R") + 1] if "-R" in args else None, repo)
                self.assertEqual(args[args.index("--json") + 1], "url,number,headRefOid,state")

    def test_the_current_branch_pr_is_resolved_in_cwd(self):
        self.check("gh pr merge")
        self.assertEqual(os.path.normcase(self.view_calls()[0]["cwd"]), os.path.normcase(self.cwd))

    def test_several_merges_in_one_command(self):
        self.set_state([pr(), pr(number=8, current=False)])
        self.record("7")
        reason = self.denial("gh pr merge 7 --squash && gh pr merge 8 --squash")
        self.assertIn("#8", reason)
        self.assertNotIn("#7 ", reason)
        self.record("8")
        self.assertIsNone(self.check("gh pr merge 7 --squash" + PIN + " && gh pr merge 8 --squash" + PIN))
        self.assertIsNone(self.check("gh pr merge 7" + PIN + "\ngh pr merge 8" + PIN))
        # a disable-auto on one does not excuse the other
        self.set_state([pr(number=9, current=False), pr(number=10, current=False)])
        self.assertIn("#9", self.denial("gh pr merge 9 && gh pr merge 10 --disable-auto"))
        self.assertIn("#10", self.denial("gh pr merge 9 --disable-auto; gh pr merge 10"))

    def test_merge_inside_a_powershell_command(self):
        self.assertIn("#7", self.denial("& gh.exe pr merge 7 --auto --merge", tool="PowerShell"))
        self.assertIn("#7", self.denial("gh pr create --fill; gh pr merge --auto --merge", tool="PowerShell"))
        self.record()
        self.assertIsNone(self.check("gh pr merge 7 --squash" + PIN, tool="PowerShell"))

    def test_gh_failing_refuses_the_merge(self):
        self.record()
        self.set_state([pr()], fail=True)
        reason = self.denial("gh pr merge 7")
        self.assertIn("network down", reason)
        self.assertNotIn("second line", reason)
        self.assertIn("pre-merge-review skill", reason)

    def test_an_unknown_pr_refuses_the_merge(self):
        self.assertIn("no pull requests found", self.denial("gh pr merge 99"))

    def test_a_missing_gh_refuses_the_merge(self):
        env = self.env()
        env["PRE_MERGE_REVIEW_GH"] = os.path.join(self.tmp, "nope.py")
        p = subprocess.run([sys.executable, "-I", "-S", GATE, "check"], capture_output=True, text=True, env=env,
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "gh pr merge 7"},
                                             "cwd": self.cwd}))
        self.assertEqual(json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_a_nonexistent_cwd_refuses_the_merge(self):
        self.assertIn("pre-merge-review skill", self.denial("gh pr merge 7", cwd=os.path.join(self.tmp, "gone")))

    def test_a_merge_inside_another_command_or_quotes_is_still_caught(self):
        # the choice: a false refusal is acceptable, a missed merge is not
        for cmd, tool in (('bash -c "gh pr merge 7 --auto"', "Bash"), ('cmd /c "gh pr merge 7"', "Bash"),
                          ("bash -lc 'gh pr merge 7'", "Bash"), ('eval "gh pr merge 7"', "Bash"),
                          ('echo "$(gh pr merge 7)"', "Bash"), ('echo "`gh pr merge 7`"', "Bash"),
                          ('"C:\\Program Files\\GitHub CLI\\gh.exe" pr merge 7', "Bash"),
                          ("pwsh -Command 'gh pr merge 7'", "PowerShell"),
                          ("& 'C:\\Program Files\\GitHub CLI\\gh.exe' pr merge 7", "PowerShell"),
                          # a quoted path inside a quoted command, its quotes escaped
                          ('bash -c "\\"C:/Program Files/GitHub CLI/gh.exe\\" pr merge 7"', "Bash"),
                          ('pwsh -Command "& `"C:/Program Files/GitHub CLI/gh.exe`" pr merge 7"', "PowerShell"),
                          ('Invoke-Expression "gh pr merge 7"', "PowerShell"),
                          ('echo "now gh pr merge 7"', "Bash"), ('echo "$(true && gh pr merge 7 --squash)"', "Bash"),
                          # an apostrophe in a heredoc, here-string or comment must not hide what follows
                          ("git commit -F - <<'EOF'\nit's done\nEOF\ngh pr merge 7 --squash", "Bash"),
                          ("echo hi # it's\ngh pr merge 7 --squash", "Bash"),
                          ("git commit -m @'\nit's fixed\n'@; gh pr merge 7", "PowerShell")):
            self.assertIn("Merge refused", self.denial(cmd, tool=tool), cmd)

    def test_quoted_text_counts_too(self):
        # the choice: telling run commands from text needs a real shell parser, so a mention is refused as well
        for cmd in ("grep -n 'gh pr merge' README.md", 'git commit -m "docs: gh pr merge needs a review"'):
            self.assertIn("Merge refused", self.denial(cmd), cmd)

    def test_a_misread_quote_cannot_cut_a_disable_auto_merge_short(self):
        self.assertIn("#7", self.denial("echo hi # it's\ngh pr merge 7 --disable-auto --body 'x' --auto"))
        self.assertIsNone(self.check("echo hi # it's\ngh pr merge 7 --disable-auto"))

    def test_a_corrupt_record_does_not_count(self):
        self.record()
        (name,) = self.record_files()
        with open(os.path.join(self.records, name), "w") as f:
            f.write("{not json")
        self.assertIn("#7", self.denial("gh pr merge 7"))

    def test_a_cd_in_the_command_moves_where_the_pr_is_looked_up(self):
        other = os.path.join(self.tmp, "other repo")
        os.makedirs(os.path.join(other, "sub"))
        self.record()
        cases = [
            ('cd "%s" && gh pr merge 7 --squash' % other, other),
            ("cd '../other repo' && gh pr merge 7", other),
            ('cd "%s"; cd sub; gh pr merge 7' % other, os.path.join(other, "sub")),
            ("Set-Location -Path '%s'; gh pr merge 7" % other, other),
            ('cd /d "%s" && gh pr merge 7' % other, other),
            ("gh pr merge 7 && cd '%s'" % other, self.cwd),
            ("cd && gh pr merge 7", self.tmp),
        ]
        for cmd, where in cases:
            with self.subTest(cmd=cmd):
                os.path.exists(self.calls_path) and os.remove(self.calls_path)
                self.assertIsNone(self.check(cmd.replace("gh pr merge 7", "gh pr merge 7" + PIN)))
                self.assertEqual(os.path.normcase(os.path.normpath(self.view_calls()[0]["cwd"])),
                                 os.path.normcase(os.path.normpath(where)))

    def test_a_cd_the_gate_cannot_follow_needs_the_pr_url(self):
        self.record()
        os.remove(self.calls_path)
        for cmd in ("cd - && gh pr merge 7", 'cd "$REPO" && gh pr merge', "cd $env:X; gh pr merge 7"):
            self.assertIn("by its URL", self.denial(cmd), cmd)
        self.assertEqual(self.calls(), [])
        self.assertIsNone(self.check("cd - && gh pr merge %s --squash" % URL + PIN))
        self.assertEqual(os.path.normcase(self.view_calls()[0]["cwd"]), os.path.normcase(self.cwd))

    def test_line_continuations_keep_the_selector_and_the_repo(self):
        self.set_state([pr(), pr(number=8, current=False)])
        self.record()
        for cmd, tool in (("gh pr merge \\\n  8 --squash", "Bash"), ("gh pr merge `\r\n  8 -R o/r", "PowerShell")):
            with self.subTest(cmd=cmd):
                os.path.exists(self.calls_path) and os.remove(self.calls_path)
                self.assertIn("#8", self.denial(cmd, tool=tool))
                self.assertEqual(self.view_calls()[0]["args"][2], "8")

    def test_gh_repo_in_the_command_needs_a_url_or_repo(self):
        self.record()
        os.remove(self.calls_path)
        self.assertIn("GH_REPO", self.denial("GH_REPO=a/b gh pr merge 7"))
        self.assertIn("GH_REPO", self.denial("$env:GH_REPO = 'a/b'; gh pr merge", tool="PowerShell"))
        self.assertEqual(self.calls(), [])
        self.assertIsNone(self.check("GH_REPO=o/r gh pr merge 7 -R o/r" + PIN))
        self.assertIsNone(self.check("GH_REPO=o/r gh pr merge %s" % URL + PIN))

    def test_match_head_commit_must_name_the_full_reviewed_head(self):
        self.record()
        self.assertIsNone(self.check("gh pr merge 7 --auto --merge --match-head-commit " + SHA_A.upper()))
        self.assertIsNone(self.check("gh pr merge 7 --match-head-commit=" + SHA_A))
        for cmd, said in (("gh pr merge 7 --auto --merge", "is missing"),
                          ("gh pr merge 7 --match-head-commit aaaaaaa", "names aaaaaaa, not"),
                          ("gh pr merge 7 --match-head-commit bbbbbbb", "names bbbbbbb, not")):
            reason = self.denial(cmd)
            self.assertIn(said, reason, cmd)
            self.assertIn("--match-head-commit " + SHA_A, reason, cmd)
        # with no record, the missing review comes first
        self.set_state([pr(sha=SHA_B)])
        self.assertIn("no pre-merge review", self.denial("gh pr merge 7"))

    def test_a_disable_auto_counts_only_on_a_merge_that_does_nothing_else(self):
        for cmd in ("gh pr merge 7 --auto --merge # --disable-auto", "gh pr merge 7 --squash --disable-auto",
                    "gh pr merge 7 -s --disable-auto", "gh pr merge 7 --disable-auto --admin",
                    'bash -c "gh pr merge 7 --auto" && echo x --disable-auto',
                    "gh pr merge 7 --disable-auto 2>&1 --auto"):
            self.assertIn("#7", self.denial(cmd), cmd)
        self.assertIsNone(self.check("gh pr merge 7 --disable-auto -d"))

    def test_short_flag_clusters_and_attached_values(self):
        # a value flag (-t, -b, -F, -A, -R) ends its cluster: `-tmerge` is a subject, not -m
        for cmd in ("gh pr merge 7 --disable-auto -tmerge", "gh pr merge 7 --disable-auto -bsquash",
                    "gh pr merge 7 --disable-auto -dt rsm"):
            self.assertIsNone(self.check(cmd), cmd)
        self.assertEqual(self.calls(), [])
        for cmd in ("gh pr merge 7 --disable-auto -sd", "gh pr merge 7 --disable-auto -dm"):
            self.assertIn("#7", self.denial(cmd), cmd)
        self.set_state([pr(), pr(number=8, current=False)])
        for cmd in ("gh pr merge 8 -sRo/r", "gh pr merge 8 -sR o/r"):
            os.path.exists(self.calls_path) and os.remove(self.calls_path)
            self.assertIn("#8", self.denial(cmd), cmd)
            self.assertEqual(self.view_calls()[0]["args"][2:5], ["8", "-R", "o/r"], cmd)

    def test_a_powershell_backtick_escape_does_not_end_a_quoted_command(self):
        reason = self.denial('bash -c "gh pr merge 8 --subject `"a b`" -R o/r"', tool="PowerShell")
        self.assertIn("no pull requests found", reason)  # the fake gh was asked for 8 in o/r: the -R was seen
        self.assertEqual(self.view_calls()[0]["args"][2:5], ["8", "-R", "o/r"])

    def test_a_cd_in_a_subshell_or_quotes_needs_the_pr_url(self):
        other = os.path.join(self.tmp, "other repo")
        os.makedirs(other)
        self.record()
        os.remove(self.calls_path)
        for cmd in ('(cd "%s"); gh pr merge 7' % other, "bash -c \"cd '%s' && gh pr merge 7\"" % other,
                    "popd; gh pr merge 7", "echo cd; gh pr merge 7"):
            self.assertIn("by its URL", self.denial(cmd + PIN), cmd)
        self.assertEqual(self.calls(), [])
        self.assertIsNone(self.check('(cd "%s"); gh pr merge %s' % (other, URL) + PIN))

    def test_a_cd_in_quoted_text_needs_the_pr_url(self):
        self.record()
        os.remove(self.calls_path)
        self.assertIn("by its URL", self.denial('git commit -m "cd elsewhere" && gh pr merge 7' + PIN))
        self.assertEqual(self.calls(), [])
        self.assertIsNone(self.check('git commit -m "cd elsewhere" && gh pr merge %s' % URL + PIN))

    @unittest.skipUnless(os.name == "nt", "a drive-less rooted path is Windows-only")
    def test_a_rooted_path_without_a_drive_needs_the_pr_url(self):
        self.record()
        os.remove(self.calls_path)
        for cmd in ("cd /tmp/x && gh pr merge 7", "cd \\x; gh pr merge 7"):
            self.assertIn("by its URL", self.denial(cmd + PIN), cmd)
        self.assertEqual(self.calls(), [])


API = "gh api "  # gh's REST and GraphQL spellings of a merge (#95 item 3): the obvious next try after a refusal
REST = API + "-X PUT repos/o/r/pulls/7/merge -f merge_method=squash"


class RestMergeTest(GateCase):
    def test_refused_without_a_record_in_each_spelling(self):
        for cmd, tool in ((REST, "Bash"), (REST, "PowerShell"),
                          (API + "--method PUT /repos/o/r/pulls/7/merge", "Bash"),
                          (API + "--method=PUT https://api.github.com/repos/o/r/pulls/7/merge", "Bash"),
                          (API + "-XPUT 'repos/o/r/pulls/7/merge' -F merge_method=merge", "Bash"),
                          ('bash -c "' + REST + '"', "Bash"),
                          ("& gh.exe api -X PUT repos/o/r/pulls/7/merge", "PowerShell")):
            with self.subTest(cmd=cmd, tool=tool):
                os.path.exists(self.calls_path) and os.remove(self.calls_path)
                reason = self.denial(cmd, tool=tool)
                self.assertIn("no pre-merge review", reason)
                self.assertIn(URL, reason)
                (view,) = self.view_calls()
                self.assertEqual(view["args"][2:5], ["7", "-R", "o/r"])

    def test_placeholders_resolve_in_the_folder_gh_runs_in(self):
        for endpoint in ("repos/{owner}/{repo}/pulls/7/merge", "repos/:owner/:repo/pulls/7/merge"):
            os.path.exists(self.calls_path) and os.remove(self.calls_path)
            self.assertIn("#7", self.denial(API + "-X PUT " + endpoint))
            (view,) = self.view_calls()
            self.assertNotIn("-R", view["args"])
            self.assertEqual(os.path.normcase(view["cwd"]), os.path.normcase(self.cwd))

    def test_allowed_for_the_recorded_head_named_in_the_sha_field(self):
        self.record()
        for pin in (" -f sha=" + SHA_A, " -F sha=" + SHA_A.upper(), " --raw-field sha=" + SHA_A, " -fsha=" + SHA_A,
                    ' -f "sha=' + SHA_A + '"'):
            self.assertIsNone(self.check(REST + pin), pin)
        for cmd, said in ((REST, "is missing"), (REST + " -f sha=bbbbbbb", "names bbbbbbb, not")):
            reason = self.denial(cmd)
            self.assertIn(said, reason, cmd)
            self.assertIn("-f sha=" + SHA_A, reason, cmd)
        self.set_state([pr(sha=SHA_B)])
        self.assertIn("bbbbbbb", self.denial(REST + " -f sha=" + SHA_A))

    def test_only_the_merge_calls_own_sha_field_pins_it(self):
        self.record()
        for pin_first in (API + "-f sha=%s -X PUT repos/o/r/pulls/7/merge" % SHA_A,
                          'bash -c "' + REST + ' -f sha=' + SHA_A + '"'):
            self.assertIsNone(self.check(pin_first), pin_first)
        for cmd in (API + "-X GET repos/o/r/commits -f sha=%s; %s" % (SHA_A, REST),
                    REST + " && " + API + "repos/o/r/commits -f sha=" + SHA_A,
                    'bash -c "' + REST + '" -f sha=' + SHA_A,
                    API + "-X GET repos/o/r/commits -f m=$(cat msg.txt) -f sha=%s; %s" % (SHA_A, REST),
                    REST + " -f commit_message=$(" + API + "repos/o/r/commits -f sha=" + SHA_A + ")",
                    REST + " -f commit_message=$(" + API + "repos/o/r/commits -f sha=" + SHA_A,
                    "echo sha=%s; curl -X PUT https://api.github.com/repos/o/r/pulls/7/merge" % SHA_A):
            self.assertIn("is missing", self.denial(cmd), cmd)

    def test_gh_level_flags_before_api_keep_the_sha_field(self):
        # #469: gh takes --hostname before `api` too (and refuses -R there, which the gate reads alike)
        cmds = ["gh %s api -X PUT repos/o/r/pulls/7/merge" % flags
                for flags in ("--hostname github.com", "--hostname=github.com", "-R o/r", "--cache=1h")]
        for cmd in cmds:
            self.assertIn("no pre-merge review", self.denial(cmd + " -f sha=" + SHA_A), cmd)
        self.record()
        for cmd in cmds:
            self.assertIsNone(self.check(cmd + " -f sha=" + SHA_A), cmd)
            self.assertIn("is missing", self.denial(cmd), cmd)

    def test_a_command_substitution_in_an_earlier_field_keeps_the_sha_field(self):
        self.record()
        for field in (" -f commit_message=$(cat msg.txt)", " -f commit_message=$(cat $(ls msg*.txt))"):
            self.assertIsNone(self.check(REST + field + " -f sha=" + SHA_A), field)

    def test_a_quoted_gh_path_keeps_its_own_sha_field(self):
        self.record()
        tail = "api -X PUT repos/o/r/pulls/7/merge -f sha=" + SHA_A
        for cmd, tool in (('"C:/Program Files/GitHub CLI/gh.exe" ' + tail, "Bash"),
                          ("& 'C:/Program Files/GitHub CLI/gh.exe' " + tail, "PowerShell"),
                          ('bash -c "\'C:/Program Files/GitHub CLI/gh.exe\' ' + tail + '"', "Bash"),
                          ('bash -c "\\"C:/Program Files/GitHub CLI/gh.exe\\" ' + tail + '"', "Bash")):
            self.assertIsNone(self.check(cmd, tool=tool), cmd)
        quoted = '"C:/Program Files/GitHub CLI/gh.exe" api '
        for cmd in (quoted + "-X GET repos/o/r/commits -f sha=%s; %s" % (SHA_A, quoted + REST[len(API):]),
                    quoted + REST[len(API):] + " && " + quoted + "repos/o/r/commits -f sha=" + SHA_A):
            self.assertIn("is missing", self.denial(cmd), cmd)

    def test_an_endpoint_it_cannot_read_is_refused(self):
        for cmd in (API + "-X PUT repos/o/r/pulls/$n/merge", API + "-X PUT $base/pulls/7/merge",
                    API + "-X PUT repos/$o/r/pulls/7/merge", API + "-X PUT repos/{owner}/r/pulls/7/merge"):
            self.assertIn("Merge refused", self.denial(cmd), cmd)
        self.assertEqual(self.calls(), [])

    def test_with_a_push_in_the_same_command_it_is_refused(self):
        self.record()
        self.assertIn("pushes and merges", self.denial("git push && " + REST + " -f sha=" + SHA_A))

    def test_other_pull_request_endpoints_pass(self):
        for cmd in (API + "repos/o/r/pulls/7", API + "repos/o/r/pulls/7/merges", API + "repos/o/r/pulls/7/files",
                    API + "-X PUT repos/o/r/pulls/7/update-branch"):
            self.assertIsNone(self.check(cmd), cmd)
        self.assertEqual(self.calls(), [])


def mutation(name="mergePullRequest", node="PR_kw7", head=None):
    pin = ', expectedHeadOid: "%s"' % head if head else ""
    return 'mutation { %s(input: {pullRequestId: "%s"%s}) { clientMutationId } }' % (name, node, pin)


class GraphqlMergeTest(GateCase):
    def test_refused_without_a_record_in_each_spelling(self):
        for cmd, tool in ((API + "graphql -f query='" + mutation() + "'", "Bash"),
                          (API + "graphql -f query='" + mutation() + "'", "PowerShell"),
                          (API + 'graphql -f query="' + mutation().replace('"', '\\"') + '"', "Bash"),
                          (API + "graphql -f query='" + mutation("enablePullRequestAutoMerge") + "'", "Bash"),
                          (API + "graphql -f query='" + mutation("enqueuePullRequest") + "'", "Bash")):
            with self.subTest(cmd=cmd, tool=tool):
                reason = self.denial(cmd, tool=tool)
                self.assertIn("no pre-merge review", reason)
                self.assertIn(URL, reason)

    def test_allowed_for_the_recorded_head_named_in_expected_head_oid(self):
        self.record()
        self.assertIsNone(self.check(API + "graphql -f query='" + mutation(head=SHA_A) + "'"))
        self.assertIsNone(self.check(API + "graphql -f query='" + mutation("enqueuePullRequest", head=SHA_A) + "'"))
        for head, said in ((None, "is missing"), ("bbbbbbb", "names bbbbbbb, not")):
            reason = self.denial(API + "graphql -f query='" + mutation(head=head) + "'")
            self.assertIn(said, reason)
            self.assertIn('expectedHeadOid: "%s"' % SHA_A, reason)
        self.set_state([pr(sha=SHA_B)])
        self.assertIn("bbbbbbb", self.denial(API + "graphql -f query='" + mutation(head=SHA_A) + "'"))

    def test_a_pull_request_it_cannot_read_is_refused(self):
        for cmd in (API + "graphql -f query='" + mutation(node="$id") + "' -f id=PR_kw7",
                    API + "graphql -f query='mutation($i: MergePullRequestInput!) { mergePullRequest(input: $i) { clientMutationId } }'",
                    API + "graphql -f query='" + mutation(node="PR_kw99") + "'"):
            self.assertIn("Merge refused", self.denial(cmd), cmd)

    def test_only_the_merge_mutations_own_input_names_the_pull_request_and_the_head(self):
        self.record()
        other = 'updatePullRequestBranch(input: {pullRequestId: "PR_kw7", expectedHeadOid: "%s"}) { clientMutationId }'
        cases = (
            ('mergePullRequest(input: {pullRequestId: $id, expectedHeadOid: "%s"}) { clientMutationId } ' % SHA_A
             + other % SHA_A, "cannot read which pull request"),
            ('mergePullRequest(input: $input) { clientMutationId } ' + other % SHA_A, "cannot read which pull request"),
            ('mergePullRequest(input: {pullRequestId: "PR_kw7"}) { clientMutationId } ' + other % SHA_A, "is missing"),
        )
        for body, said in cases:
            cmd = API + "graphql -f query='mutation($id: ID!) { " + body + " }' -f id=PR_kw7"
            self.assertIn(said, self.denial(cmd), cmd)

    def test_with_a_push_in_the_same_command_it_is_refused(self):
        self.record()
        self.assertIn("pushes and merges",
                      self.denial("git push; " + API + "graphql -f query='" + mutation(head=SHA_A) + "'"))

    def test_a_parenthesis_inside_a_string_keeps_the_pin(self):
        # #112 item 4: a `)` in a string value ended the arguments before expectedHeadOid, and an unclosed `(` ran them
        # into the next mutation, whose pullRequestId made the merge's unreadable.
        self.record()
        merge = ('mergePullRequest(input: {pullRequestId: "PR_kw7", commitBody: "1) a \\" (b", expectedHeadOid: "%s"})'
                 ' { clientMutationId } ' % SHA_A)
        other = 'updatePullRequestBranch(input: {pullRequestId: "PR_kw8"}) { clientMutationId }'
        body = "mutation { " + merge + other + " }"
        for cmd, tool in ((API + "graphql -f query='" + body + "'", "Bash"),
                          (API + "graphql -f query='" + body + "'", "PowerShell"),
                          (API + 'graphql -f query="' + body.replace("\\", "\\\\").replace('"', '\\"') + '"', "Bash")):
            self.assertIsNone(self.check(cmd, tool=tool), cmd)
        self.assertIn("is missing", self.denial(API + "graphql -f query='mutation { mergePullRequest(input: {"
                                                "pullRequestId: \"PR_kw7\", commitBody: \"(\"}) { x } " + other
                                                + " expectedHeadOid: \"%s\" }'" % SHA_A))

    def test_a_powershell_doubled_quote_is_one_quote_in_the_query(self):
        # PR #118 review round 2 item 8: in PowerShell `""` inside "..." (and `''` inside '...') is one literal quote,
        # so the GraphQL strings still hold the `)` of commitBody and the merge keeps its pin.
        self.record()
        merge = ('mergePullRequest(input: {pullRequestId: "PR_kw7", commitBody: "it\'s 1) a", expectedHeadOid: "%s"})'
                 ' { clientMutationId }' % SHA_A)
        body = "mutation { " + merge + " }"
        for cmd in (API + 'graphql -f query="' + body.replace('"', '""') + '"',
                    API + "graphql -f query='" + body.replace("'", "''") + "'"):
            self.assertIsNone(self.check(cmd, tool="PowerShell"), cmd)
        unpinned = body.replace(', expectedHeadOid: "%s"' % SHA_A, "")
        self.assertIn("is missing", self.denial(API + 'graphql -f query="' + unpinned.replace('"', '""') + '"',
                                                tool="PowerShell"))

    def test_a_powershell_backtick_escaped_quote_keeps_the_pin(self):
        # #119 item 7: inside "..." PowerShell's `" is one literal quote, so a merge pinned that way was refused as
        # unreadable.
        self.record()
        body = mutation(head=SHA_A).replace('"', '`"')
        self.assertIsNone(self.check(API + 'graphql -f query="' + body + '"', tool="PowerShell"))
        unpinned = mutation().replace('"', '`"')
        self.assertIn("is missing", self.denial(API + 'graphql -f query="' + unpinned + '"', tool="PowerShell"))

    def test_other_mutations_and_queries_pass(self):
        for cmd in (API + "graphql -f query='query { viewer { login } }'",
                    API + "graphql -f query='mutation { addComment(input: {subjectId: \"PR_kw7\", body: \"x\"}) { clientMutationId } }'"):
            self.assertIsNone(self.check(cmd), cmd)
        self.assertEqual(self.calls(), [])


class PushTest(GateCase):
    def test_refused_for_an_open_pr_with_auto_merge_on(self):
        self.set_state([pr(auto={"enabledBy": {"login": "x"}, "mergeMethod": "MERGE"})])
        reason = self.denial("git push")
        self.assertIn("gh pr merge %s --disable-auto" % URL, reason)  # PR #170 round 2: the skill names PRs by URL
        self.assertIn("pre-merge-review skill", reason)
        self.assertEqual(self.view_calls()[0]["args"][-1], "url,number,state,autoMergeRequest")

    def test_allowed_when_auto_merge_is_null_off_or_the_pr_is_not_open(self):
        self.set_state([pr(auto=None)])
        self.assertIsNone(self.check("git push -u origin feat/x"))
        self.set_state([pr(state="MERGED", auto={"mergeMethod": "MERGE"})])
        self.assertIsNone(self.check("git push"))
        self.set_state([pr(state="CLOSED", auto={"mergeMethod": "MERGE"})])
        self.assertIsNone(self.check("git push"))
        self.assertEqual(len(self.view_calls()), 3)

    def test_allowed_when_gh_fails_or_there_is_no_pr(self):
        self.set_state([pr(auto={"mergeMethod": "MERGE"})], fail=True)
        self.assertIsNone(self.check("git push"))
        self.set_state([])
        self.assertIsNone(self.check("git push -u origin new-branch"))

    def test_git_dash_C_and_dash_c_before_push(self):
        other = os.path.join(self.tmp, "other repo")
        os.makedirs(other)
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        for cmd in ('git -C "%s" push' % other, "git -C '%s' push origin x" % other):
            with self.subTest(cmd=cmd):
                os.path.exists(self.calls_path) and os.remove(self.calls_path)
                self.assertIn("--disable-auto", self.denial(cmd))
                self.assertEqual(os.path.normcase(self.view_calls()[0]["cwd"]), os.path.normcase(other))
        os.remove(self.calls_path)
        self.assertIn("--disable-auto", self.denial("git -c push.default=current push"))
        self.assertEqual(os.path.normcase(self.view_calls()[0]["cwd"]), os.path.normcase(self.cwd))
        os.remove(self.calls_path)
        os.makedirs(os.path.join(self.cwd, "sub"))
        self.denial("git -C sub -c k=v push")
        self.assertEqual(os.path.normcase(self.view_calls()[0]["cwd"]), os.path.normcase(os.path.join(self.cwd, "sub")))

    def test_tilde_git_dir_work_tree_and_cd_place_the_push(self):
        other = os.path.join(self.tmp, "other repo")
        os.makedirs(other)
        os.makedirs(os.path.join(self.tmp, "plain"))
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        cases = [
            ("git -C ~/plain push", os.path.join(self.tmp, "plain")),
            ('git --git-dir "%s" push' % os.path.join(other, ".git"), other),
            ('git --work-tree="%s" push' % other, other),
            ('cd "%s" && git push' % other, other),
            ("Set-Location '%s'; git push" % other, other),
        ]
        for cmd, where in cases:
            with self.subTest(cmd=cmd):
                os.path.exists(self.calls_path) and os.remove(self.calls_path)
                self.assertIn("as its own command", self.denial(cmd))
                self.assertEqual(os.path.normcase(os.path.normpath(self.view_calls()[0]["cwd"])),
                                 os.path.normcase(os.path.normpath(where)))

    def test_a_push_from_a_folder_the_gate_cannot_follow_passes(self):
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        self.assertIsNone(self.check("cd - && git push"))
        self.assertEqual(self.calls(), [])

    def test_a_disable_in_the_same_command_does_not_count(self):
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        reason = self.denial("gh pr merge 7 --disable-auto && git push")
        self.assertIn("as its own command", reason)

    def test_the_push_is_in_a_chain_or_powershell(self):
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        self.assertIn("--disable-auto", self.denial("git add -A && git commit -m x && git push"))
        self.assertIn("--disable-auto", self.denial("git commit -m x; git push", tool="PowerShell"))

    def test_other_git_commands_are_not_pushes(self):
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        for cmd in ("git status", "git pull", "git pushd", "git log --oneline", "echo git-push"):
            self.assertIsNone(self.check(cmd), cmd)
        self.assertEqual(self.calls(), [])

    def test_a_quoted_push_or_one_after_a_here_string_is_checked(self):
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        for cmd, tool in (("bash -c 'git push'", "Bash"), ("git commit -m @'\nit's fixed\n'@; git push", "PowerShell"),
                          ("git commit -F - <<'EOF'\nit's done\nEOF\ngit push", "Bash"),
                          ('bash -c "\\"C:/Program Files/Git/cmd/git.exe\\" push"', "Bash")):
            self.assertIn("--disable-auto", self.denial(cmd, tool=tool), cmd)

    def test_a_push_in_quoted_text_still_joins_a_merge(self):
        self.record()
        self.assertIn("pushes and merges together",
                      self.denial('git commit -m "push with git push" && gh pr merge 7' + PIN))

    def test_norm_dir(self):
        gate = load_gate()
        self.assertEqual(gate.norm_dir('"C:\\a b"', "X:\\cwd"), "C:\\a b" if os.name == "nt" else os.path.join("X:\\cwd", "C:\\a b"))
        if os.name == "nt":
            self.assertEqual(gate.norm_dir("/c/dev/x", "C:\\cwd"), "c:/dev/x")
            self.assertEqual(gate.norm_dir("sub", "C:\\cwd"), os.path.join("C:\\cwd", "sub"))
            self.assertEqual(gate.norm_dir("/tmp/x", "C:\\cwd"), gate.UNKNOWN)
            self.assertEqual(gate.norm_dir("\\x", "C:\\cwd"), gate.UNKNOWN)
            self.assertEqual(gate.norm_dir("//server/share", "C:\\cwd"), "//server/share")
        else:  # a rooted path is one folder in every shell there, and /c is a folder like any other (#518)
            self.assertEqual(gate.norm_dir("/c/dev/x", "/cwd"), "/c/dev/x")
            self.assertEqual(gate.norm_dir("'/tmp/a b'", "/cwd"), "/tmp/a b")
            self.assertEqual(gate.norm_dir("sub", "/cwd"), "/cwd/sub")
        self.assertEqual(gate.norm_dir("sub", gate.UNKNOWN), gate.UNKNOWN)


class MonitorTest(GateCase):
    """Monitor runs a shell command too (`tool_input.command`, the Bash tool's shell, 2.1.332), so the gate reads it."""

    def monitor(self, tool_input):
        p = self.run_gate(["check"], json.dumps({"tool_name": "Monitor", "tool_input": tool_input, "cwd": self.cwd}))
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if p.stdout.strip() else None

    def test_a_merge_or_a_push_from_monitor_is_checked(self):
        watch = {"description": "watch the merge", "persistent": False}
        self.assertIn("no pre-merge review", self.monitor(dict(watch, command="gh pr merge 7 --squash")))
        self.assertIn("no pre-merge review", self.monitor(dict(watch, command=REST)))
        self.record()
        self.assertIsNone(self.monitor(dict(watch, command="gh pr merge 7 --squash" + PIN)))
        self.set_state([pr(auto={"mergeMethod": "MERGE"})])
        self.assertIn("--disable-auto", self.monitor(dict(watch, command="git push; tail -f log")))

    def test_its_command_is_read_with_bash_escapes(self):
        # a backtick is no escape in Bash: the quoted command ends at the second `"`, so `-R o/r` is not the merge's
        self.assertIn("no pre-merge review", self.monitor({"command": 'bash -c "gh pr merge 7 `" -R o/r"'}))
        self.assertNotIn("-R", self.view_calls()[0]["args"])

    def test_a_websocket_monitor_passes(self):
        self.assertIsNone(self.monitor({"ws": {"url": "wss://example.test/gh pr merge 7"}, "description": "x"}))
        self.assertEqual(self.calls(), [])


def flow():
    """The project's merge flow, in the lead agent's own file (#505)."""
    with open(os.path.join(ROOT, ".claude", "agents", "claude-setup.md"), encoding="utf-8") as f:
        return section(f.read(), "Flow")


def flow_command(holding):
    """The Flow's one command that holds these words."""
    (command,) = [c for c in re.findall(r"`([^`]+)`", flow()) if holding in c]
    return command


class LockedMergeTest(GateCase):
    """#376 (spec #361): the merge the project's Flow gives runs under the lead plugin's machine-wide lock, so two leads'
    merges to main take turns, and the gate still finds, checks and pins the merge the lock command wraps."""

    def flow_merge(self):
        return flow_command("gh pr merge <PR url>")

    def test_the_flows_merge_runs_under_the_lock_of_the_lead_plugin_copy_by_whichever_python_name_the_pc_has(self):
        # #539 (spec #512): by either name, `python` first, as the hooks pick theirs (#519).
        lock, _, merge = self.flow_merge().partition(" gh pr merge <PR url> ")
        self.assertTrue(merge, self.flow_merge())
        # The copy `lead` loads (the installer copies plugins/lead there), so the path resolves on every PC.
        copy = "~/.claude/claude-setup-plugins/lead"
        self.assertIn(" %s/scripts/machine_lock.py" % copy, lock)
        shutil.copytree(PLUGIN, copy.replace("~", self.tmp), ignore=shutil.ignore_patterns("__pycache__"))
        command = '%s "%s" -c "print(\'merged\')"' % (lock, sys.executable.replace("\\", "/"))
        env = dict(self.env(), LEAD_MACHINE_LOCK=os.path.join(self.tmp, "machine.lock"))
        env.pop("LEAD_MACHINE_LOCK_HELD", None)
        for shell, exe in hook_shells(self):
            for names, stub, ran in ((["python3"], [], "python3"), (["python", "python3"], ["python3"], "python")):
                with self.subTest(shell=shell, names=names):
                    path = python_folder(os.path.join(self.tmp, "%s with %s" % (shell, " and ".join(names))), names, stub)
                    p = subprocess.run([exe, "-c", command], capture_output=True, text=True, encoding="utf-8",
                                       env=dict(env, PATH=path), timeout=60)
                    self.assertEqual((p.returncode, p.stdout.strip(), pythons_ran(path)), (0, "merged", [ran]), p.stderr)

    def test_the_gate_checks_and_pins_the_merge_inside_the_lock_command(self):
        command = self.flow_merge().replace("<PR url>", URL).replace("<full headRefOid>", SHA_A)
        self.assertIn("#7", self.denial(command))
        self.record()
        self.assertIsNone(self.check(command))
        self.set_state([pr(sha=SHA_B)])  # a commit pushed after the record
        self.assertIn("bbbbbbb", self.denial(command))


class WaitForChecksTest(GateCase):
    """#539 (spec #512, N15): the Flow's command that waits for the pull request's checks, before the merge takes the
    lock, so other leads are not held up. Run as given, with a stand-in `gh` whose exit codes are gh 2.101's: 0 all done,
    1 one failed or none reported, 8 some still running."""

    # Why an empty body for sleep: the command looks once a minute. Why the sum: macOS's wc pads its number with spaces.
    STAND_IN = """sleep() { :; }
gh() {
  echo "$*" >> "$LOOKS"
  case $(($(wc -l < "$LOOKS"))) in %s esac
}
"""

    def flow_wait(self):
        return flow_command("gh pr checks <PR url>")

    def wait(self, looks):
        """Run the command with a gh that answers by looks, the cases of a shell `case` on how many times it was asked;
        returns the exit code, what was printed and how often it asked."""
        if not GIT_BASH:
            self.skipTest("needs bash (Git Bash on Windows), which this PC lacks")
        path = os.path.join(self.tmp, "looks")
        script = self.STAND_IN % looks + self.flow_wait().replace("<PR url>", URL)
        p = subprocess.run([GIT_BASH, "-c", script], capture_output=True, text=True, encoding="utf-8",
                           env=dict(self.env(), LOOKS=path.replace("\\", "/")), timeout=120)
        self.assertEqual(p.stderr, "")
        with open(path, encoding="utf-8") as f:
            asked = f.read().splitlines()
        self.assertEqual(set(asked), {"pr checks " + URL})  # every check: `--required` finds none until main requires CI
        return p.returncode, p.stdout.strip(), len(asked)

    def test_it_comes_before_the_merge_and_outside_the_lock(self):
        steps = ["`lead:pre-merge-review`", self.flow_wait(), flow_command("gh pr merge <PR url>")]
        at = [flow().index(step) for step in steps]
        self.assertEqual(at, sorted(at))
        self.assertNotIn("machine_lock", self.flow_wait())
        self.assertIsNone(self.check(self.flow_wait().replace("<PR url>", URL)))

    def test_it_looks_again_while_checks_run_and_prints_them_once_all_are_done(self):
        looks = "1|2) echo 'test pending'; return 8;; *) echo 'test pass';;"
        self.assertEqual(self.wait(looks), (0, "test pass", 3))

    def test_a_failed_check_or_none_at_all_ends_it_at_once(self):
        self.assertEqual(self.wait("*) echo 'test fail'; return 1;;"), (1, "test fail", 1))

    def test_no_checks_reported_ends_it_with_ghs_words(self):
        self.assertEqual(self.wait("*) echo 'no checks reported' >&2; return 1;;"), (1, "no checks reported", 1))

    def test_a_check_that_never_ends_ends_it_after_an_hour_of_looks(self):
        self.assertEqual(self.wait("*) echo 'test pending'; return 8;;"), (8, "test pending", 60))


class PassThroughTest(GateCase):
    def test_non_shell_tools_pass_with_no_output(self):
        for tool in ("Read", "Edit", "Task", ""):
            p = self.run_gate(["check"], json.dumps({"tool_name": tool, "tool_input": {"command": "gh pr merge 7"},
                                                     "cwd": self.cwd}))
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""), tool)

    def test_unrelated_commands_pass_with_no_output(self):
        for cmd in ("ls -la", "gh pr view 7", "gh pr create --fill", "gh pr checks 7", "gh pr comment 7 -b merge",
                    "gh issue merge", "echo gh pr", "git status && git diff", "mygh pr merge 7", "python -m unittest"):
            p = self.run_gate(["check"], json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd},
                                                     "cwd": self.cwd}))
            self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""), cmd)
        self.assertEqual(self.calls(), [])

    def test_bad_input_passes(self):
        for stdin in ("", "not json", "[]", "{}", json.dumps({"tool_name": "Bash"}),
                      json.dumps({"tool_name": "Bash", "tool_input": {"command": None}})):
            p = self.run_gate(["check"], stdin)
            self.assertEqual((p.returncode, p.stdout), (0, ""), stdin)


GIT_BASH = git_bash()  # the shell Claude Code runs a plugin's command hook in


class PluginHookTest(GateCase):
    """#289: the gate as the lead plugin's own hook, so a session that loads the plugin gets it with no settings file
    naming a path. Run as Claude Code runs a plugin's command hook: through Git Bash, with CLAUDE_PLUGIN_ROOT set."""

    def setUp(self):
        super().setUp()
        with open(os.path.join(PLUGIN, "hooks", "hooks.json"), encoding="utf-8") as f:
            self.config = json.load(f)
        entries = self.config["hooks"]["PreToolUse"]
        self.assertEqual(len(entries), 1)
        self.entry = entries[0]

    def run_hook(self, command, path=None, shell=GIT_BASH):
        if not shell:  # here and not in setUp, so the tests that name a shell still run (#518)
            self.skipTest("needs bash (Git Bash on Windows), which this PC lacks")
        (hook,) = self.entry["hooks"]
        self.assertEqual(hook["type"], "command")
        env = self.env()
        env["CLAUDE_PLUGIN_ROOT"] = PLUGIN
        if path is not None:
            env["PATH"] = path
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.cwd}
        return subprocess.run([shell, "-c", hook["command"]], input=json.dumps(payload), capture_output=True,
                              text=True, encoding="utf-8", env=env, timeout=60)

    def test_it_meets_every_tool_that_runs_a_shell_command(self):
        # Why Monitor: it runs a shell command too (2.1.332), so a merge through it must meet the gate as well.
        self.assertEqual(set(self.entry["matcher"].split("|")), {"Bash", "PowerShell", "Monitor"})
        # Under the gate's own gh budget (GH_BUDGET), so the hook is not killed mid-check: a killed hook lets it run.
        self.assertEqual(self.entry["hooks"][0]["timeout"], 30)

    def test_it_carries_its_reason(self):
        self.assertTrue(self.config.get("description", "").strip())

    def test_it_refuses_an_unreviewed_merge_and_lets_a_reviewed_one_through(self):
        p = self.run_hook("gh pr merge 7 --squash" + PIN)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self.record().returncode, 0)
        p = self.run_hook("gh pr merge 7 --squash" + PIN)
        self.assertEqual((p.returncode, p.stdout), (0, ""), p.stderr)

    def test_it_refuses_an_unreviewed_merge_by_whichever_python_name_the_pc_has(self):
        # #519 (spec #512): Ubuntu and macOS may have `python3` alone, where the gate let every merge through. `python`
        # comes first, as `python3` may be the Microsoft Store's stub on Windows.
        for shell, exe in hook_shells(self):
            for names, stub, ran in ((["python3"], [], "python3"), (["python"], [], "python"),
                                     (["python", "python3"], ["python3"], "python")):
                with self.subTest(shell=shell, names=names):
                    path = python_folder(os.path.join(self.tmp, "%s with %s" % (shell, " and ".join(names))), names, stub)
                    p = self.run_hook("gh pr merge 7 --squash" + PIN, path, exe)
                    self.assertEqual((p.returncode, pythons_ran(path)), (0, [ran]), p.stderr)
                    self.assertEqual(json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_with_neither_python_name_it_lets_every_command_run(self):
        for shell, exe in hook_shells(self):
            with self.subTest(shell=shell):
                p = self.run_hook("gh pr merge 7 --squash", python_folder(os.path.join(self.tmp, "none"), []), exe)
                self.assertEqual((p.returncode, p.stdout), (0, ""), p.stderr)


class RecordTest(GateCase):
    def test_posts_the_comment_and_writes_the_record(self):
        p = self.record("7", SHA_A, self.write_summary("Found two things.\nBoth fixed."))
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(p.stdout.strip(), "recorded %s at aaaaaaa" % URL)
        (comment,) = [c for c in self.calls() if c["args"][:2] == ["pr", "comment"]]
        self.assertEqual(comment["args"][2], "7")
        first, _, rest = comment["body"].partition("\n")
        # #347 (Q141): the one round is both reviews.
        self.assertEqual(first, "**Pre-merge review** of %s (built-in `/code-review high` and "
                         "`/mattpocock-skills:code-review`)" % SHA_A)
        self.assertIn("Found two things.\nBoth fixed.", rest)
        name = "%s-%s.json" % (hashlib.sha256(URL.encode()).hexdigest()[:16], SHA_A)
        self.assertEqual(self.record_files(), [name])
        with open(os.path.join(self.records, name), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual((data["url"], data["sha"]), (URL, SHA_A))
        self.assertIn("recorded_at", data)

    def test_a_retry_does_not_post_the_same_comment_twice(self):
        # the first try posted the comment and failed after it (a timeout, an unwritable record folder)
        self.assertEqual(self.record().returncode, 0)
        os.remove(os.path.join(self.records, self.record_files()[0]))
        p = self.record()
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIn("already on the PR", p.stdout)
        self.assertIn("recorded %s at aaaaaaa" % URL, p.stdout)
        self.assertEqual(len([c for c in self.calls() if c["args"][:2] == ["pr", "comment"]]), 1)
        self.assertEqual(len(self.record_files()), 1)
        # a changed summary is a new comment
        self.assertEqual(self.record("7", SHA_A, self.write_summary("One more fix.")).returncode, 0)
        self.assertEqual(len([c for c in self.calls() if c["args"][:2] == ["pr", "comment"]]), 2)

    def test_the_comment_goes_through_the_repo_flag(self):
        self.assertEqual(self.record("7", SHA_A, None, "-R", "o/r").returncode, 0)
        for c in self.calls():
            self.assertEqual(c["args"][c["args"].index("-R") + 1], "o/r")

    def test_a_matching_full_sha_and_a_short_prefix_both_work(self):
        self.assertEqual(self.record("7", SHA_A).returncode, 0)
        os.remove(os.path.join(self.records, self.record_files()[0]))
        p = self.record("7", SHA_A[:7].upper())
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        # the record and the comment carry the PR's full head, not the prefix
        self.assertEqual(len(self.record_files()), 1)
        self.assertIn(SHA_A, self.record_files()[0])
        self.assertIn(SHA_A, [c for c in self.calls() if "body" in c][-1]["body"].splitlines()[0])
        self.assertIsNone(self.check("gh pr merge 7" + PIN))

    def test_a_moved_head_is_refused_with_no_comment_and_no_record(self):
        self.set_state([pr(sha=SHA_B)])
        for head in (SHA_A, SHA_A[:7]):
            p = self.record("7", head)
            self.assertEqual(p.returncode, 1)
            self.assertIn("head moved", p.stderr)
            self.assertIn("pre-merge-review skill", p.stderr)
        self.assertEqual([c for c in self.calls() if c["args"][:2] == ["pr", "comment"]], [])
        self.assertEqual(self.record_files(), [])

    def test_a_sha256_head_can_be_recorded(self):
        sha256 = "c" * 64
        self.set_state([pr(sha=sha256)])
        p = self.record("7", sha256)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIsNone(self.check("gh pr merge 7 --match-head-commit " + sha256))

    def test_a_prefix_shorter_than_seven_is_refused(self):
        p = self.record("7", SHA_A[:6])
        self.assertEqual(p.returncode, 1)
        self.assertIn("--head", p.stderr)
        self.assertEqual(self.calls(), [])
        self.assertEqual(self.record_files(), [])

    def test_head_is_required_and_must_be_hex(self):
        p = self.run_gate(["record", "7", "--summary", self.write_summary()])
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.record("7", "zzzzzzzz").returncode, 1)
        self.assertEqual(self.record_files(), [])

    def test_a_closed_pr_is_refused(self):
        for state in ("CLOSED", "MERGED"):
            self.set_state([pr(state=state)])
            p = self.record()
            self.assertEqual(p.returncode, 1, state)
            self.assertIn(state, p.stderr)
            self.assertIn("pre-merge-review skill", p.stderr)
        self.assertEqual(self.record_files(), [])
        self.assertEqual([c for c in self.calls() if c["args"][:2] == ["pr", "comment"]], [])

    def test_an_empty_summary_is_refused(self):
        for text in ("", "  \n\n"):
            p = self.record("7", SHA_A, self.write_summary(text))
            self.assertEqual(p.returncode, 1)
            self.assertIn("pre-merge-review skill", p.stderr)
        p = self.record("7", SHA_A, os.path.join(self.tmp, "missing.md"))
        self.assertEqual(p.returncode, 1)
        self.assertEqual(self.record_files(), [])
        self.assertEqual(self.calls(), [])

    def test_nothing_is_recorded_when_the_comment_fails(self):
        self.set_state([pr()], comment_fail=True)
        p = self.record()
        self.assertEqual(p.returncode, 1)
        self.assertIn("comment refused", p.stderr)
        self.assertEqual(self.record_files(), [])
        self.assertIn("#7", self.denial("gh pr merge 7"))

    def test_round_counting_is_gone(self):
        # #347 (Q127): one round per PR, so nothing counts rounds.
        p = self.run_gate(["round", URL])
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("round", p.stderr)
        self.assertEqual((self.calls(), self.record_files()), ([], []))

    def test_gh_failing_on_the_view_records_nothing(self):
        self.set_state([pr()], fail=True)
        p = self.record()
        self.assertEqual(p.returncode, 1)
        self.assertIn("network down", p.stderr)
        self.assertEqual(self.record_files(), [])


class FixesOfTest(GateCase):
    """#347 (Q125, Q126): a PR gets one review round. The commits that fix its findings, and those the merge needs
    after it, are recorded as fixes of the reviewed head, whose own record comes first, and are not reviewed again."""

    def move_head(self, sha, ancestors=(), **extra):
        """The PR's head moves to `sha`; the comments gh keeps on it stay."""
        with open(self.state_path, encoding="utf-8") as f:
            state = json.load(f)
        state["prs"][0]["headRefOid"] = sha
        state.update(ancestors=[list(a) for a in ancestors], **extra)
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(state, f)

    def reviewed_then_fixed(self):
        self.assertEqual(self.record(URL, SHA_A).returncode, 0)
        self.move_head(SHA_B, [(SHA_A, SHA_B)])

    def fixes(self, reviewed=SHA_A, head=SHA_B, summary=None):
        return self.record(URL, head, summary, "--fixes-of", reviewed)

    def comments(self):
        return [c for c in self.calls() if c["args"][:2] == ["pr", "comment"]]

    def test_refused_when_the_reviewed_head_has_no_record(self):
        self.set_state([pr(sha=SHA_B)], ancestors=[[SHA_A, SHA_B]])
        p = self.fixes()
        self.assertEqual(p.returncode, 1)
        self.assertIn("no review record of aaaaaaa", p.stderr)
        self.assertEqual((self.comments(), self.record_files()), ([], []))
        self.assertIn("#7", self.denial("gh pr merge 7 --match-head-commit " + SHA_B))

    def test_the_review_record_is_the_prs_own_comment_so_another_pc_or_session_finds_it(self):
        # #347 (AC1: a review record on the PR): the review's record comment, as the skill reads the round from the
        # PR's record comments (#167: a file on one PC loses it to the other PC). Only the gh user's own comment
        # counts, as anyone can comment.
        review = {"body": "**Pre-merge review** of %s (built-in `/code-review high` and "
                          "`/mattpocock-skills:code-review`)\n\nno findings\n" % SHA_A, "viewerDidAuthor": False}
        moved = pr(sha=SHA_B)
        moved["comments"] = [review]
        self.set_state([moved], ancestors=[[SHA_A, SHA_B]])
        p = self.fixes()
        self.assertEqual(p.returncode, 1)
        self.assertIn("no review record of aaaaaaa", p.stderr)
        review["viewerDidAuthor"] = True
        self.set_state([moved], ancestors=[[SHA_A, SHA_B]])
        p = self.fixes()
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIsNone(self.check("gh pr merge 7 --match-head-commit " + SHA_B))

    def test_a_pending_review_keeps_its_head_from_merging_and_its_fixes_head_records(self):
        # #347 (Q127's other use, the coordinator's ruling): with fixes to come, the reviewed head's comment is posted
        # with no gate record, so a failed push or a stopped session cannot merge that head without its fixes (#170).
        p = self.record(URL, SHA_A, None, "--pending")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIn("no gate record", p.stdout)
        self.assertEqual(self.record_files(), [])
        self.assertIn("#7", self.denial("gh pr merge 7" + PIN))
        self.move_head(SHA_B, [(SHA_A, SHA_B)])
        p = self.fixes()
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIsNone(self.check("gh pr merge 7 --match-head-commit " + SHA_B))

    def test_a_pending_review_withdraws_an_earlier_gate_record_of_its_head(self):
        # PR #170 round 2, again on PR #344: a record at A, then fixes found at A, left A mergeable.
        self.assertEqual(self.record(URL, SHA_A).returncode, 0)
        self.assertIsNone(self.check("gh pr merge 7" + PIN))
        p = self.record(URL, SHA_A, self.write_summary("fixed: x.py:1, fixes to come."), "--pending")
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(self.record_files(), [])
        self.assertIn("#7", self.denial("gh pr merge 7" + PIN))

    def test_records_the_fixed_head_says_it_was_not_reviewed_again_and_lets_its_merge_through(self):
        self.reviewed_then_fixed()
        p = self.fixes(summary=self.write_summary("bbbbbbb fixes x.py:3."))
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertEqual(p.stdout.strip(), "recorded %s at bbbbbbb, fixes of aaaaaaa" % URL)
        first, _, rest = self.comments()[-1]["body"].partition("\n")
        self.assertEqual(first, "**Pre-merge review** of %s: fixes of the reviewed %s, not reviewed again"
                         % (SHA_B, SHA_A))
        self.assertIn("bbbbbbb fixes x.py:3.", rest)
        self.assertIsNone(self.check("gh pr merge 7 --match-head-commit " + SHA_B))
        self.assertIn("names aaaaaaa, not the reviewed head", self.denial("gh pr merge 7" + PIN))

    def test_the_reviewed_head_is_named_in_full_and_was_reviewed_itself(self):
        # A record is kept by the full SHA; a fixes record names a head no review saw, so the comment's "the reviewed"
        # would be false of it: later commits the merge needs are fixes of the reviewed head too (Q126).
        self.reviewed_then_fixed()
        p = self.fixes(reviewed=SHA_A[:7])
        self.assertEqual(p.returncode, 1)
        self.assertIn("full", p.stderr)
        self.assertEqual(self.fixes().returncode, 0)
        sha_c = "c" * 40
        self.move_head(sha_c, [(SHA_A, sha_c), (SHA_B, sha_c)])
        p = self.fixes(reviewed=SHA_B, head=sha_c)
        self.assertEqual(p.returncode, 1)
        self.assertIn("bbbbbbb is itself recorded as fixes of aaaaaaa: name aaaaaaa", p.stderr)
        p = self.fixes(head=sha_c)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        self.assertIsNone(self.check("gh pr merge 7 --match-head-commit " + sha_c))

    def test_refused_when_the_head_does_not_descend_from_the_reviewed_one(self):
        # A rebase or a force-push drops the reviewed commit from the head's history, so nothing of it was reviewed.
        self.assertEqual(self.record(URL, SHA_A).returncode, 0)
        self.move_head(SHA_B)
        p = self.fixes()
        self.assertEqual(p.returncode, 1)
        self.assertIn("bbbbbbb does not descend from the reviewed aaaaaaa", p.stderr)
        (call,) = [c for c in self.calls() if c["args"][:1] == ["api"]]
        self.assertIn("repos/o/r/compare/%s...%s" % (SHA_A, SHA_B), call["args"])
        self.assertEqual(len(self.comments()), 1)  # the reviewed head's own
        self.assertIn("#7", self.denial("gh pr merge 7 --match-head-commit " + SHA_B))
        self.move_head(SHA_B, [(SHA_A, SHA_B)], known_commits=[])  # GitHub cannot compare them
        p = self.fixes()
        self.assertEqual(p.returncode, 1)
        self.assertIn("Not Found", p.stderr)
        self.assertEqual(self.record_files(), ["%s-%s.json" % (hashlib.sha256(URL.encode()).hexdigest()[:16], SHA_A)])


MISSING = "release missing: "  # the start of each finding `gate.py release` prints


class ReleaseTest(unittest.TestCase):
    """#342: `gate.py release <base> <head>` names each plugin the repository's marketplace lists whose files the pull
    request changes without raising its version, in a fixture repository: the base branch `main`, the PR's `pr`."""

    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="release ")
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.git("init", "-q", "-b", "main")
        self.write(".claude-plugin/marketplace.json", {"name": "m", "owner": {"name": "o"},
                                                       "plugins": [{"name": "tui", "source": "./mods/tui"}]})
        self.write("mods/tui/.claude-plugin/plugin.json", {"name": "tui", "version": "1.0.0"})
        self.write("mods/tui/hooks/a.ts", "a")
        self.write("README.md", "r")
        self.commit()
        self.root = self.git("rev-parse", "HEAD").strip()
        self.git("switch", "-q", "-c", "pr")

    def git(self, *args):
        p = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                           cwd=self.repo, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def write(self, path, content):
        full = os.path.join(self.repo, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(content) if isinstance(content, dict) else content)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")

    def release(self, base="main", head="pr", cwd=None):
        return subprocess.run([sys.executable, "-I", "-S", GATE, "release", base, head], cwd=cwd or self.repo,
                              capture_output=True, text=True, encoding="utf-8")

    def missing(self, base="main", head="pr", cwd=None):
        """The plugins `gate.py release` names, each line's first word after MISSING."""
        p = self.release(base, head, cwd)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        lines = p.stdout.splitlines()
        self.assertTrue(lines, "gate.py release printed nothing")
        return [ln[len(MISSING):].split()[0] for ln in lines if ln.startswith(MISSING)]

    def test_a_change_to_a_listed_plugins_files_without_a_version_raise_is_a_finding(self):
        self.write("mods/tui/hooks/a.ts", "b")
        self.commit()
        self.assertEqual(self.missing(), ["tui"])

    def test_a_change_with_its_version_raised_or_outside_every_listed_plugin_is_no_finding(self):
        self.write("mods/tui/hooks/a.ts", "b")
        self.write("mods/tui/.claude-plugin/plugin.json", {"name": "tui", "version": "1.0.1"})
        self.write("README.md", "s")
        self.write("mods/other/x.ts", "x")  # a folder the marketplace does not list
        self.commit()
        self.assertEqual(self.missing(), [])

    def test_a_plugin_the_base_does_not_list_has_no_release_to_raise(self):
        # Its first release reaches users as whatever version it has.
        self.write(".claude-plugin/marketplace.json", {"name": "m", "owner": {"name": "o"}, "plugins": [
            {"name": "tui", "source": "./mods/tui"}, {"name": "new", "source": "./mods/new"}]})
        self.write("mods/new/.claude-plugin/plugin.json", {"name": "new", "version": "1.0.0"})
        self.commit()
        self.assertEqual(self.missing(), [])

    def test_the_version_is_raised_above_the_base_branchs_tip(self):
        # Another PR's release on the base since this one branched: users already have that version.
        for pr_version, finding in (("1.0.0", ["tui"]), ("1.0.1", ["tui"]), ("1.1.0", []), ("1.0.10", [])):
            with self.subTest(pr_version=pr_version):
                self.git("switch", "-q", "-C", "main", self.root)
                self.write("mods/tui/.claude-plugin/plugin.json", {"name": "tui", "version": "1.0.1"})
                self.commit()
                self.git("switch", "-q", "-C", "pr", self.root)
                self.write("mods/tui/hooks/a.ts", "b")
                self.write("mods/tui/.claude-plugin/plugin.json", {"name": "tui", "version": pr_version})
                self.commit()
                self.assertEqual(self.missing(), finding)

    def test_the_version_is_the_manifests_else_the_marketplace_entrys_else_the_commit(self):
        # Claude Code's order (wiki, 2026-12-15-marketplace-distribution-of-mods): with neither set, each commit is a
        # version of its own, so every change reaches users.
        for base_entry, pr_entry, finding in (
                ({"version": "2.0.0"}, {"version": "2.0.0"}, ["tui"]),
                ({"version": "2.0.0"}, {"version": "2.0.1"}, []),
                ({"version": "1.0.0-beta.1"}, {"version": "1.0.0-beta.1"}, ["tui"]),
                ({"version": "1.0.0-beta.1"}, {"version": "1.0.0-beta.2"}, []),
                ({}, {}, [])):
            with self.subTest(base_entry=base_entry, pr_entry=pr_entry):
                for branch, entry in (("main", base_entry), ("pr", pr_entry)):
                    self.git("switch", "-q", "-C", branch, self.root if branch == "main" else "main")
                    self.write(".claude-plugin/marketplace.json", {"name": "m", "owner": {"name": "o"}, "plugins": [
                        dict(name="tui", source="./mods/tui", **entry)]})
                    self.write("mods/tui/.claude-plugin/plugin.json", {"name": "tui"})
                    self.write("mods/tui/hooks/a.ts", branch)
                    self.commit()
                self.assertEqual(self.missing(), finding)
                if finding:
                    self.assertIn(".claude-plugin/marketplace.json", self.release().stdout)

    def test_a_plugin_is_listed_by_a_relative_path_or_a_bare_name_under_the_plugin_root(self):
        # Claude Code 2.1.348 resolves a bare source name under `metadata.pluginRoot`, and `./` from the marketplace's
        # root, the repository's; a source object (github, url, npm) has no files here.
        github = {"name": "ext", "source": {"source": "github", "repo": "o/ext"}}
        for market, change, finding in (
                ({"metadata": {"pluginRoot": "./mods"}, "plugins": [{"name": "tui", "source": "tui"}, github]},
                 "mods/tui/hooks/a.ts", ["tui"]),
                ({"plugins": [{"name": "tui", "source": "tui"}]}, "mods/tui/hooks/a.ts", []),
                ({"plugins": [{"name": "tui", "source": "./", "version": "1.0.0"}]}, "README.md", ["tui"])):
            with self.subTest(market=market):
                for branch in ("main", "pr"):
                    self.git("switch", "-q", "-C", branch, self.root if branch == "main" else "main")
                    self.write(".claude-plugin/marketplace.json", dict(name="m", owner={"name": "o"}, **market))
                    self.write(change, branch)
                    self.commit()
                self.assertEqual(self.missing(), finding)

    def test_it_reads_the_repository_from_any_folder_in_it(self):
        self.write(".claude-plugin/marketplace.json", {"name": "m", "owner": {"name": "o"},
                                                       "plugins": [{"name": "tui", "source": "./"}]})
        self.write(".claude-plugin/plugin.json", {"name": "tui", "version": "1.0.0"})
        self.git("switch", "-q", "-C", "main")
        self.commit()
        self.git("switch", "-q", "-C", "pr")
        self.write("mods/tui/hooks/a.ts", "b")
        self.commit()
        self.assertEqual(self.missing(cwd=os.path.join(self.repo, "mods", "tui")), ["tui"])

    def test_a_repository_without_a_marketplace_has_no_finding(self):
        self.git("rm", "-q", ".claude-plugin/marketplace.json")
        self.git("switch", "-q", "-C", "main")
        self.commit()
        self.git("switch", "-q", "-C", "pr")
        self.write("mods/tui/hooks/a.ts", "b")
        self.commit()
        self.assertEqual(self.missing(), [])

    def test_a_commit_or_marketplace_it_cannot_read_fails_with_the_reason(self):
        self.write(".claude-plugin/marketplace.json", "{ not json")
        self.commit()
        for base, head, reason in (("nosuch", "pr", "nosuch"), ("main", "pr", "marketplace.json")):
            with self.subTest(base=base):
                p = self.release(base, head)
                self.assertEqual((p.returncode, p.stdout), (1, ""))
                self.assertIn("release failed", p.stderr)
                self.assertIn(reason, p.stderr)

    def test_a_file_moved_out_of_a_listed_plugin_changes_its_files(self):
        self.git("mv", "mods/tui/hooks/a.ts", "docs-a.ts")
        self.commit()
        self.assertEqual(self.missing(), ["tui"])


class PatternTimeTest(unittest.TestCase):
    """A failed search must stay fast: a hook killed at its timeout lets the command run. 24 repeats took the old,
    ambiguous patterns about 5 s (doubling with each one), so a regression fails here instead of hanging."""

    def test_repeated_options_do_not_backtrack(self):
        gate = load_gate()
        n = 24
        cases = [(gate.PUSH_RE, "git" + opt * n, " push") for opt in
                 (" -c a=b", " -C 'x'", ' -c "a b"', " -C x", " --git-dir --x", " --a=b", " -p", " -P")]
        gh_flags = (' -R "x"', " -R x", " -Rx", " --repo x", " --repo=x", " -r 'x'", " --hostname x", " --hostname=x",
                    " -R -x", " --squash=true", " -sd")
        cases += [(gate.MERGE_RE, "gh pr" + opt * n, " merge 3") for opt in gh_flags]
        cases += [(gate.MERGE_RE, "gh" + opt * n, " pr merge 3") for opt in gh_flags]
        cases += [(gate.GH_API_RE, "gh" + opt * n, " api x") for opt in gh_flags]
        for regex, head, tail in cases:
            with self.subTest(text=head[:24]):
                for text, found in ((head + " commit", False), (head + tail, True)):
                    start = time.perf_counter()
                    match = regex.search(text)
                    self.assertLess(time.perf_counter() - start, 0.5)
                    self.assertEqual(match is not None, found)


class FailClosedTest(unittest.TestCase):
    """In-process: a crash or the gh time budget refuses a merge and lets a push through."""

    def run_check(self, gate, command):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": ROOT}).encode()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gate.check(payload), 0)
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    def test_a_crash_refuses_a_merge_and_lets_a_push_through(self):
        gate = load_gate()

        def boom(*_):
            raise RuntimeError("parser bug")

        gate.find_merges = boom
        for command in ("gh pr merge 7 --squash", "gh pr \\\n  merge 7", "gh pr -R o/r merge 7", REST,
                        API + "graphql -f query='" + mutation() + "'"):
            out = self.run_check(gate, command)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny", command)
            self.assertIn("RuntimeError: parser bug", out["hookSpecificOutput"]["permissionDecisionReason"])
        gate = load_gate()
        gate.find_push_dirs = boom
        self.assertIsNone(self.run_check(gate, "git push"))

    def test_the_time_budget_refuses_a_merge_and_lets_a_push_through(self):
        gate = load_gate()
        gate.GH_BUDGET = 0
        gate.subprocess = None  # any gh call would crash, and a crash would show a different reason
        out = self.run_check(gate, "gh pr merge 7")
        self.assertIn("budget", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.run_check(gate, "git push"))


class FixStepTest(unittest.TestCase):
    """The skill's own rules, pinned by their anchors: prose may change freely around them."""

    def text(self):
        with open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8") as f:
            return f.read()

    def flat(self, text):
        return " ".join(text.split()).lower()

    def step(self, heading):
        text = self.text()
        start = text.index("\n" + heading)
        # A step runs to the next unindented numbered step or section heading, so the last step reads too.
        end = re.compile(r"\n(\d+\. \*\*|## )").search(text, start + 1)
        return self.flat(text[start:end.start() if end else len(text)])

    def test_its_python_commands_hold_on_a_pc_with_python3_alone(self):
        # #519 (spec #512): said once, before the first step that runs one.
        text = self.text()
        self.assertEqual(text.count("`python3`"), 1)
        self.assertLess(text.index("`python3`"), text.index('python "<this skill\'s folder>'))

    def test_a_prose_finding_is_fixed_by_removing_redundant_text_or_pointing_before_adding(self):
        # SIM 0016 (#126): on prose rules, each clause added to answer a finding drew new findings the next round;
        # removing redundant text and pointing at what already says it converged.
        fixes = self.step("5. **Fixes.**")
        for anchor in ("prose", "removing redundant text", "pointing at what already says it", "before adding"):
            self.assertIn(anchor, fixes)

    def test_a_workflow_or_policy_finding_is_settled_by_the_users_decision(self):
        # SIM 0016 (#126): a hidden process question converged only once the user answered it. Its verdict's reason
        # is that decision, so step 4 and its not-changed reason admit it, and the Red flags row points at step 4.
        check = self.step("4. **Check the findings.**")
        self.assertIn("workflow or policy", check)
        not_changed = check[check.index("**not changed**"):]
        # #152: step 4's program rule settles a claim by a run, so a run is a reason too.
        for anchor in ("or the user decided to leave it", "the line, test, program run or user decision"):
            self.assertIn(anchor, not_changed)
        # #347 (Q129): with one round, the user decides before the merge, never in a later round's filing.
        self.assertIn("workflow or policy, not about what the code does, goes to the user before the merge", check)
        row = [line for line in self.text().splitlines() if line.startswith("| \"`not changed: fine`")]
        self.assertEqual(len(row), 1)
        self.assertIn("each reason names what settles the finding, as step 4 says", self.flat(row[0]))

    def test_a_feature_change_without_its_manifest_update_is_a_finding_where_the_project_keeps_one(self):
        # #246 item 4 (the owner's decision of 2026-12-09): the built-in review knows nothing of the DevOps manifest,
        # so the session adds the finding itself, before step 4 checks every finding; a project without one has none.
        # PR #247 review round 1: the project names its manifest where the global rule says. #347 (Q142): a merge need,
        # as the release finding (the test below).
        check = self.step("4. **Check the findings.**")
        self.assertIn("where the project names a devops manifest", check)
        self.assertLess(check.index("devops manifest"), check.index("a finding is a claim to check"))
        # Round 2, the owner's decision: only a change to what an entry records needs its update.
        for anchor in ("`## devops manifest`", "what an entry records"):
            self.assertIn(anchor, check[:check.index("a finding is a claim to check")])

    def test_a_listed_plugins_change_without_a_release_is_a_finding_the_merge_needs(self):
        # #342 (spec #334, the owner's Q103): the reviews know nothing of a marketplace's releases, so the session adds
        # each finding `gate.py release` prints (ReleaseTest) as its own, beside the manifest one, before step 4 checks
        # every finding. #347 (Q142): both are merge needs, counted once where a review raises the same point, and a
        # commit after the round may still fix them (step 8).
        check = self.step("4. **Check the findings.**")
        before = check[:check.index("a finding is a claim to check")]
        for anchor in ('gate.py" release origin/<baserefname> <headrefoid>', "`" + MISSING.strip() + "`",
                       "merge needs", "counted once where a review raises the same point"):
            self.assertIn(anchor, before)
        self.assertIn("step 4's manifest or release finding", self.step("8. **New commits after the round**"))

    def test_a_claim_about_another_program_is_settled_by_running_it(self):
        # SIM 0024 (#148): a finding's claim about how bash reads a quote was "verified" by reading the guard, never
        # by running bash, and the fix built on it reopened a bypass. The run is local: what it writes stays out of the
        # checkout, and a claim only a merge, a push or a GitHub write could settle goes to the user (#152: a read is a
        # run, as steps 1 and 3 make).
        check = self.step("4. **Check the findings.**")
        for anchor in ("another program", "running that program locally", "the command and its output",
                       "scratch folder under the temp directory", "a merge, a push or a github write"):
            self.assertIn(anchor, check)

    def test_a_code_finding_is_fixed_only_by_a_change_a_failing_test_shows(self):
        # SIM 0016 attempt 3 (#148): a round-1 code fix no test could show (it never fired on Windows) drew every
        # important finding of round 2, which removed it. A fix no test shows goes to the user. Fixes land on the PR's
        # branch, as step 2 may have returned the checkout elsewhere.
        fixes = self.step("5. **Fixes.**")
        for anchor in ("a test that fails without it", "no test can show goes to the user", "known limit",
                       "commit the fixes on the pr's branch, in the checkout or worktree that has it"):
            self.assertIn(anchor, fixes)

    def test_one_round_fixes_its_findings_and_records_the_fixes_unreviewed(self):
        # SIM 0016 attempt 8 (#347, the owner's decisions of 2026-12-16): attempt 7 still ran a second review, whose
        # defects, most from round 1's fixes, went to a follow-up. Now a PR gets one round (Q124): it fixes its real
        # findings, and the fix commits are recorded as fixes of the reviewed head, not reviewed again (Q125). The
        # reviewed head's record comes first, while the PR's head is still that commit, as `--fixes-of` needs it.
        # One follow-up issue keeps what the round does not fix (Q128).
        intro = self.flat(self.text().split("## Steps", 1)[0])
        self.assertIn("one review round", intro)
        # Q146: on a spec's PR, implement-spec's review of the integration tip is the round.
        self.assertIn("`implement-spec`'s review of the integration tip is that round", intro)
        fixes = self.step("5. **Fixes.**")
        for anchor in ("the round fixes its real findings", "a fix declined", "no test can show", "flaky",
                       "red on the base", "**not changed**, left to #n", "one follow-up issue", "needs-triage",
                       "refs #n", "no tracker", "known limit"):
            self.assertIn(anchor, fixes)
        record = self.step("6. **Record.**")
        for anchor in ("before the fixes are pushed", "--fixes-of <full reviewed headrefoid>",
                       "not reviewed again", "go on to step 7, without asking about the filed ones",
                       # the coordinator's ruling on Q127: the reviewed head with fixes to come gets no gate record
                       "add `--pending` if step 5 committed fixes"):
            self.assertIn(anchor, record)
        self.assertLess(record.index("--pending"), record.index("git push origin"))
        self.assertLess(record.index("record <pr url> --head <headrefoid"), record.index("git push origin"))
        self.assertLess(record.index("git push origin"), record.index("--fixes-of"))
        # Q127: nothing counts rounds any more, and no verdict file is per round.
        text = self.flat(self.text())
        for gone in ('gate.py" round', "-r<k>", "round 2", "round <k>"):
            self.assertNotIn(gone, text)
        # Q126: commits the merge needs, and pushes after auto-merge is on, are recorded the same way.
        new = self.step("8. **New commits after the round**")
        for anchor in ("merge conflict", "a red check (one the project lists, or ci)", "--disable-auto",
                       "as step 6 records fixes"):
            self.assertIn(anchor, new)
        # #306 decision 3: the user hears of the worst filed findings when the merge is reported, and of none before it.
        # PR #307 round 1: this repo merges without `--auto`, so the report holds for every merge, not only auto-merge.
        tell = self.flat(self.text().split("\nTell the user", 1)[1].split("\n\n", 1)[0])
        for anchor in ("follow-up", "worst"):
            self.assertIn(anchor, tell.split("auto-merge", 1)[0])

    def test_both_reviews_run_in_one_turn_and_matts_reads_a_worktree_at_the_head(self):
        # #347 (Q141, Q147): the built-in's correctness hunt stays beside Matt's two axes; the lead calls both itself,
        # as no roster agent can spawn agents. The built-in takes the PR URL (it reviews `gh pr diff`); Matt's reads a
        # worktree detached at the reviewed head, against the fetched base (Q137), a folder per PR so two reviews at
        # once do not share one. Q135: no fallback to the built-in alone.
        review = self.step("3. **Review.**")
        for anchor in ("git fetch origin <baserefname> pull/<n>/head",
                       "git worktree add --detach <folder> <headrefoid>", "pre-merge-<owner>.<repo>-<n>",
                       "in the same turn", "skill `code-review`, args `high <pr url>`",
                       "skill `mattpocock-skills:code-review`", "origin/<baserefname>",
                       "git -c <folder> diff origin/<baserefname>...head",
                       "if matt's skill is missing (his plugin off or not installed), stop and tell the user"):
            self.assertIn(anchor, review)
        self.assertLess(review.index("git fetch"), review.index("git worktree add"))
        self.assertIn("remove it before step 7, or if you stop sooner", review)

    def test_matts_review_gets_its_tracker_spec_and_standards_as_arguments(self):
        # #347 (Q132 to Q134): it runs without Matt's per-repo setup, so the skill passes the tracker and the issues;
        # the spec is what the PR closes or refers to, skipped without asking when there is none; the standards add the
        # global rules by path and the lint configs to his smell baseline.
        review = self.step("3. **Review.**")
        for anchor in ("gh issue view <n> -r <owner>/<repo>", "`closes` and `refs` lines",
                       "on a manifest-only pr, the spec each changed entry cites",
                       "no spec: skip the spec axis without asking", "the project's claude.md or agents.md",
                       "`~/.claude/claude.md` by that path", "lint configs", "smell baseline"):
            self.assertIn(anchor, review)

    def test_a_review_that_reads_something_else_or_is_lost_runs_once_more(self):
        # #347 (Q138): a lost sub-agent reruns once, then the session stops; a Standards finding (or the built-in's)
        # outside the diff means it read something else; a Spec axis skipped for want of an issue is complete; an empty
        # diff has nothing to review, and the record says so.
        review = self.step("3. **Review.**")
        for anchor in ("runs once more; if that fails too, stop and tell the user",
                       "a built-in or standards finding that names a file outside the pr's diff",
                       "gh pr diff <pr url> --name-only", "a spec axis skipped for want of an issue is complete",
                       "`nothing to review`"):
            self.assertIn(anchor, review)
        self.assertIn("`nothing to review`", self.step("6. **Record.**"))

    def test_a_finding_on_public_text_is_dropped_before_anything_counts_it(self):
        # #550 (#548's decision 4, SIM 0069): public text is the user's alone, so a finding on it, real or not, never
        # reaches the verdict file. It goes before the rerun rule, as a page the diff leaves alone would read as a review
        # of something else, and a ticket's missing line on such a page is a finding on it too (decision 2).
        review = self.step("3. **Review.**")
        drop = review.index("drop each finding on public text")
        self.assertLess(review.index("wait for both results"), drop)
        self.assertLess(drop, review.index("names a file outside the pr's diff"))
        rule = review[drop:review.index("a review that fails or never reports")]
        for anchor in ("`## public writing`", "asks for a change to it", "a ticket", "no verdict line", "count",
                       "follow-up", "mention to the user"):
            self.assertIn(anchor, rule)

    def test_a_credential_in_public_text_and_a_change_nobody_asked_for_are_kept(self):
        # #548's decision 43: a leak reaches the user, and an unasked change to his page is a fault of the pull request.
        # No review knows what he asked for, so the session raises that one itself; its verdict names the path alone, as
        # the wording is his.
        review = self.step("3. **Review.**")
        kept = review[review.index("two stay"):review.index("a review that fails or never reports")]
        self.assertLess(review.index("drop each finding on public text"), review.index("two stay"))
        self.assertRegex(kept, r"live credential[^;]*user[^;]*;")
        for anchor in ("a change to it in the diff that no ask of the user's covers", "raise yourself", "taken back",
                       "only the path"):
            self.assertIn(anchor, kept.split(";", 1)[1])

    def test_a_pull_request_of_public_text_the_user_asked_for_alone_is_recorded_with_one_fixed_line(self):
        # #550 (#548's decisions 11 and 41): the gate still wants a record of the head, and a review of the page would be
        # work on it unasked. The two review calls alone are skipped, as "not reviewed" says; step 5's checks still run.
        fixed = "public text: placed or changed as the owner asked, not reviewed"
        review = self.step("3. **Review.**")
        placed = review[review.index("whole diff is public text placed or changed as the user asked"):
                        review.index("otherwise call both")]
        for anchor in ("skip both", "step 4", "step 6"):
            self.assertIn(anchor, placed)
        self.assertIn("`%s`" % fixed, self.step("6. **Record.**"))
        self.assertEqual(self.flat(self.text()).count(fixed), 1)

    def test_smells_and_spec_findings_are_checked_like_any_other(self):
        # #347 (Q139, Q140): a smell is judged on the code; a missing requirement is fixed inside the PR's tickets and
        # goes to the user outside them, as scope creep does.
        check = self.step("4. **Check the findings.**")
        for anchor in ("a smell", "a missing requirement outside the pr's tickets", "scope creep",
                       "one inside them is fixed"):
            self.assertIn(anchor, check)
        self.assertLess(check.index("a smell"), check.index("for each one"))

    def test_every_red_check_on_the_head_that_merges_is_a_merge_need(self):
        # #308 (the owner's decisions of 2026-12-13): this repo has no CI, so a round-1 fix that broke another test
        # module, found in round 2, was filed and the PR merged red. Step 5 runs the project's checks on every reviewed
        # head, round 1's and one with nothing to commit too (PR #309 round 1, the owner's decision), and any red check,
        # listed or CI, moves the head. Step 8 points at step 5 instead of listing the causes again.
        # #347: one round, so the checks run once, on the head that will merge (the reviewed head and its fixes).
        fixes = self.step("5. **Fixes.**")
        for anchor in ("run the project's checks there, on the head that will merge, even with nothing to commit",
                       "any other red check is a merge need"):
            self.assertIn(anchor, fixes)
        # PR #309 round 1: a red check is fixed, committed and checked again.
        for anchor in ("in the checkout or worktree that has it",
                       "fixed and committed there, then the checks run again", "step 6 pushes the fixes"):
            self.assertIn(anchor, fixes)
        # #310 decision 1: after step 2's detached switch (unchanged) no checkout may hold the PR's branch, so asking
        # stopped every round. The checks run where the branch is; with no checkout of it, step 2 adds a worktree,
        # which its pull covers; only a review with no clone of the repository asks.
        self.assertIn("in the checkout or worktree that has it (step 2), and run the project's checks there", fixes)
        self.assertNotIn("with none, ask the user", fixes)
        pushed = self.step("2. **Everything pushed.**")
        for anchor in ("if no checkout has the pr's branch, add a worktree on it", "temp directory",
                       "`git fetch origin <headrefname>`", "`git worktree add <folder> <headrefname>`",
                       "remove it before step 7, or if you stop sooner", "no local clone of the pr's repository"):
            self.assertIn(anchor, pushed)
        # PR #311 round 1: `--delete-branch` makes gh delete the local branch, which git refuses while a worktree has it
        # checked out ("cannot delete branch ... used by worktree"), so the worktree goes before the merge; step 8 adds
        # it again through step 2.
        self.assertNotIn("once the pr merges", pushed)
        self.assertIn("in the checkout or worktree that has it (step 2)", self.step("8. **New commits after the round**"))
        self.assertLess(pushed.index("git worktree add"), pushed.index("then `git pull` there"))

    def test_a_red_check_the_pr_may_not_have_caused_goes_to_the_user(self):
        # #310 (the owner's decisions of 2026-12-13): "a red one is a merge need in every round" left a check red on
        # main too no route but a fix outside the PR's scope. Decision 2: a check red on the base branch's tip too goes
        # to the user, CI's too, in any round, and the answer holds while the same tests fail.
        fixes = self.step("5. **Fixes.**")
        # PR #311 round 1: CI cannot run in a local worktree, so it reruns on GitHub and reads the base's own run; the
        # base is fetched by the name step 1 reads.
        self.assertIn("baserefname", self.step("1. **Auto-merge off.**"))
        for anchor in ("a red check runs once more on the same head", "`gh run rerun <run id> --failed`",
                       "red twice, it runs on the base branch's tip", "`git fetch origin <baserefname>`",
                       "`git worktree add --detach <folder> origin/<baserefname>`",
                       "`gh run list --branch <baserefname>`",
                       # PR #311 round 1: a wait before only the merge still let step 6 record and go on to step 7.
                       "goes to the user and step 6 waits for the answer",
                       "the answer stands while the same tests fail on the head",
                       "an open issue that already tracks it"):
            self.assertIn(anchor, fixes)
        self.assertLess(fixes.index("the base branch's tip"), fixes.index("any other red check is a merge need"))
        # Decision 3: a flaky check goes green on one rerun of the same head; red twice is red.
        self.assertIn("green then, it is flaky, noted in the follow-up, and the review goes on", fixes)
        # PR #311 round 1: step 6's verdict file held only findings or `no findings`; it holds step 5's check notes
        # too, the one place that says so.
        self.assertIn("and one line per check step 5 notes (flaky, red on the base, unable to run)",
                      self.step("6. **Record.**"))
        self.assertNotIn("verdict", fixes[fixes.index("a red check runs"):])
        self.assertLess(fixes.index("runs once more"), fixes.index("red twice"))
        # Decision 4: a check this PC cannot run says nothing of the PR either way.
        # PR #311 round 1: the lead plugin ships to every project, and `setup:setup-check` is only claude-setup's.
        for anchor in ("a check that cannot run on this pc", "the project's setup check",
                       "neither a pass nor a merge need"):
            self.assertIn(anchor, fixes)
        self.assertNotIn("setup:setup-check", self.flat(self.text()))
        self.assertNotIn("the merge waits", fixes)

    def test_the_follow_up_issue_is_filed_in_the_prs_repository_from_a_body_file(self):
        # #160: a session reviewing another repository's PR, as step 3 allows, filed in its own repository; and a body
        # quoting a merge command, written in the shell, was refused by the gate. The project's tracker may be other
        # than GitHub Issues (docs/agents/issue-tracker.md), so the `gh` form is for that tracker only. Without a TTY,
        # gh refuses the call without `--title` (gh 2.101.0, PR #164 round 3), and the gate reads that title (#167).
        fixes = self.step("5. **Fixes.**")
        for anchor in ("in the project's tracker (on github issues",
                       "gh issue create -r <owner>/<repo> --title <title> --body-file <file>",
                       "the pr's owner and repository", "a title that quotes no merge command",
                       "a separate file in the temp folder", "written with the file-writing tool",
                       # PR #307 round 1: a repository without the label refuses the call.
                       "without `--label`"):
            self.assertIn(anchor, fixes)

    def test_the_review_reads_a_checkout_at_the_prs_head(self):
        # SIM 0026 (#148): reviews ran in a checkout at an older commit, so one judged from the diff alone and
        # another searched the old files. The checkout returns to its branch after triage, as a detached HEAD hides
        # `ahead` from `git status -sb` and the gate's push check. The switch carries untracked files along, so the
        # clean-tree condition comes before it.
        # #152 (the user's decision of 2026-12-04): a detached checkout misleads an agent that starts from its HEAD or
        # works in it (a builder's worktree based on HEAD, a merger in this checkout), so none starts until the switch
        # back; step 3's review agent still runs. A switch that cannot be made cleanly (a dirty tree, a fork's origin
        # without the PR's ref) is skipped, and the review judges from the diff alone. A checkout merely behind its
        # upstream switches and returns cleanly, and skipping it would bring the stale checkout back (PR #164 round 1).
        # PR #164 round 2: the ban names what an agent does to this checkout, so the review agent plainly still runs;
        # a skipped switch leaves the checkout's files stale, so step 4 reads the head's; a branch behind or diverged
        # (#152 items 1 and 5) is pulled before step 2 pushes it and before step 5 commits on it.
        # PR #164 round 3: the switch back is an order of its own, not implied by the ban; the pull runs only where a
        # checkout has the PR's branch, and a conflict goes to the user; a head that is not local is read by its diff.
        # #167: a pull fails without a conflict too (diverged with no pull.rebase, no upstream, local changes), a
        # branch with no upstream shows no `ahead`, and a merger running in this checkout leaves its tree clean
        # between commands, so the switch waits for it.
        # PR #170 round 1: `git pull` with no upstream fails, so the upstream comes first. Round 2: a local name other
        # than the PR's head branch would push a new remote branch, so the push names the head branch.
        # #175 item 2 (the owner's decision of 2026-12-04): on a fork's PR `origin` is the base repository, so that
        # push makes a stray branch there and the head never moves; the line is for a same-repository PR only.
        # #175 item 4: a branch behind its remote one was refused at that push before the pull ran, so the upstream
        # is set without a push. Item 3: an upstream named other than the local branch fails a plain `git push`
        # under push.default=simple, so every push names the head branch.
        # PR #184 round 1: steps 6 and 8 pushed on a fork's PR too, so the fork rule covers every pull and push; and
        # the fetch and upstream commands fail too (a single-branch clone), so any failing command goes to the user.
        for field in ("headrefname", "iscrossrepository"):
            self.assertIn(field, self.step("1. **Auto-merge off.**"))
        steps = self.flat(self.text().split("## Steps", 1)[1].split("\n1. **", 1)[0])
        # PR #184 round 4: step 2's fetch and upstream commands would retarget a fork's branch too.
        for anchor in ("fetches, tracks, pulls or pushes the pr's branch", "(`iscrossrepository` false)",
                       "on a fork's pr `origin` is the base repository", "ask the user instead"):
            self.assertIn(anchor, steps)
        pushed = self.step("2. **Everything pushed.**")
        push = "`git push origin head:<headrefname>`"
        # PR #184 round 2: a branch tracking another remote branch (`worktree add -b x <p> origin/main`) pulled main
        # and counted `ahead` against it, so any other upstream is replaced too. Round 3: on a single-branch clone a
        # plain fetch writes only FETCH_HEAD, and `--set-upstream-to` refuses a tracking ref the remote's fetch
        # refspec does not cover (git 2.55), so the branch is added to that refspec there; elsewhere that line would
        # be redundant. Round 4: a local name may differ from the head's, so the PR's branch is told by its commits.
        for anchor in ("whatever its name", "if `git status -sb` shows no upstream", "`git fetch origin <headrefname>`",
                       "single-branch clone", "`git remote set-branches --add origin <headrefname>`",
                       "`git branch --set-upstream-to=origin/<headrefname>`",
                       "then `git pull` there, again before step 5 commits on it", push, "shows `ahead`",
                       "if any of these commands fails, ask the user",
                       "of the pr's repository but not at that head, no agent works in it,",
                       "`git status --porcelain` prints nothing", "git fetch origin pull/<n>/head",
                       "note its branch", "its commit if it has none", "git switch --detach <headrefoid>",
                       "switch back there once step 4 is done, or if you stop sooner",
                       "start no agent that writes in this checkout or starts a worktree from its head",
                       "otherwise skip the switch", "the diff alone"):
            self.assertIn(anchor, pushed)
        # #347: step 3's worktree is detached at the head, so step 4 reads the head's files there.
        self.assertIn("read the lines it names in step 3's worktree", self.step("4. **Check the findings.**"))
        self.assertLess(pushed.index("prints nothing"), pushed.index("git switch --detach"))
        for gone in ("otherwise ask the user how to go on", "`behind`", "stops on a conflict", "push -u"):
            self.assertNotIn(gone, pushed)
        # PR #184 round 2: a push from another checkout (detached, or the integration branch) pushes the wrong HEAD,
        # so steps 6 and 8 push where the PR's branch is.
        self.assertIn("push them where it committed them, with " + push, self.step("6. **Record.**"))
        new = self.step("8. **New commits after the round**")
        self.assertIn("commit on the pr's branch, in the checkout or worktree that has it", new)
        self.assertIn("then " + push + " there", new)
        # PR #184 round 1: the gate's push check finds the PR by the current branch, so this push escapes it; round 2:
        # so does one from a detached HEAD. Round 4: gh 2.101 finds no PR for a branch named otherwise even when it
        # tracks the head branch (the lead's probe), so the upstream does not matter.
        uncovered = self.flat(self.text().split("\nNot covered by the gate:", 1)[1])
        for anchor in ("a push from a detached head", "a branch named other than the pr's head",
                       "the gate finds the pr by the current branch's name"):
            self.assertIn(anchor, uncovered)
        self.assertNotIn("no upstream", uncovered)

    def test_the_record_comments_hold_the_round_and_the_refusals_lead_back_to_it(self):
        # PR #170 round 1: the verdicts go in a file in the temp folder, which the file-writing tool overwrites only once
        # read (a rerun in a new session finds it), and the closing report reads the round from the PR's record
        # comments. #347: one file per PR, and a second one for the fix commits' record.
        record = self.step("6. **Record.**")
        for anchor in ("pre-merge-<owner>.<repo>-<n>.txt", "pre-merge-<owner>.<repo>-<n>-fixes.txt",
                       "recorded <url> at <sha7>", "owner and repository in lowercase", "if it exists, read it first"):
            self.assertIn(anchor, record)
        tell = self.flat(self.text().split("\nTell the user", 1)[1].split("\n\n", 1)[0])
        self.assertIn("from the pr's record comments", tell)
        self.assertIn("do not push again until step 6", self.step("2. **Everything pushed.**"))
        # #347 (Q125): a head the reviewed one's record cannot reach is reviewed from step 2, and that is the round.
        rows = {line.split("|")[1].strip(): self.flat(line.split("|")[2]) for line in self.text().splitlines()
                if line.startswith("| ") and line.count("|") == 3}
        moved = [v for k, v in rows.items() if "head moved" in k]
        self.assertEqual(moved, ["review the new head from step 2; that is the round"])
        refused = [v for k, v in rows.items() if "--fixes-of" in k]
        self.assertEqual(refused, ["review the new head from step 2; that is the round"])
        self.assertIn("step 6's `--fixes-of` record", rows["no review recorded for the head"])
        # Q124: no second review, whatever the fixes.
        self.assertIn("review the head again", " ".join(rows).lower())

    def test_every_gh_pr_call_names_the_pr_by_its_url(self):
        # PR #164 round 2 and #167 item 1: a bare number resolves against the session's own repository, which may be
        # another one, so it reads or changes that repository's PR of the number.
        text = self.flat(self.text())
        for anchor in ("gh pr view <pr url> --json", "gh pr merge <pr url> --disable-auto",
                       "gh pr diff <pr url> --name-only", "record <pr url> --head"):
            self.assertIn(anchor, text)
        self.assertIsNone(re.search(r"(gh pr \w+|record) <n>", text))


if __name__ == "__main__":
    unittest.main()
