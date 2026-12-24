"""The saved workflows in workflows/, starting with setup-review.js.

Claude Code 2.1.332 loads a saved workflow from ~/.claude/workflows/ (user level) and from .claude/workflows/ in the
working directory and its parents up to the repo root (project level, which wins over user level): any *.js file of
at most 512 KiB whose first statement is `export const meta = {...}`, a pure literal. The workflow's name is
meta.name, not the file name, and it also becomes a slash command that hands the text after it to the script as a
string `args`.

The script runs here under a Node harness that stands in for the engine: the body is wrapped in a strict async
function, agent(), pipeline() and parallel() are stubs that record each call, and Date.now(), argless new Date() and
Math.random() throw, as they do in a workflow. The tests pin contracts (the factors, the phases, the model and effort per role,
the read-only rule and the removed edit tools, what counts as confirmed, the before/after git integrity check), not
prompt wording."""
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Why: the shared helpers sit beside this file
from support import git_bash, write

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, "workflows")
SETUP_REVIEW = os.path.join(WORKFLOWS, "setup-review.js")
NODE = shutil.which("node")
MAX_BYTES = 524288   # the engine skips a bigger workflow file (2.1.332)

PHASES = ["Review", "Verify", "Report"]
FACTORS = [
    "Context focus", "Toolset load", "Correctness", "Reproducible on another PC", "Matt Pocock workflow fidelity",
    "Safety and guards", "Speed and cost", "Drift, docs and rollout",
]
READ_ONLY_ANCHOR = "READ-ONLY RULES"
EVIDENCE_RULE = "Facts with evidence; no style nits; no findings about wording alone."
PUBLIC_TEXT_ANCHOR = "- Public text"
INTEGRITY = "Workflow integrity"

# Names that belong to one project, and must be discovered from the target's files instead of written into the script:
# this repo, its GitHub owner and the wiki (public, part of the setup), and the user's own projects below.
SETUP_NAMES = ("claude-setup", "doofess", "agent-wiki")
# #539: the only two paths let through, as they carry this repo's name on every PC, whichever installer is in charge there
# and whatever project is reviewed: the installed lead plugin's folder (installer/plugin_copy.py says why it never moves)
# and the state file both installers write (installer/state.py).
LEAD_PLUGIN_COPY = "~/.claude/claude-setup-plugins/lead"
STATE_FILE = "~/.claude/claude-setup-state.json"
# The user's own projects, as sha256(NAME_SALT + the lowercase name). Why hashed: this repo is public, so a list of the
# names in plain text would itself be the leak the tests guard against. Each is one alphanumeric token.
NAME_SALT = "claude-setup/project-names/1:"
PRIVATE_NAME_HASHES = frozenset((
    "7533e16c98fa5fcd5caa7db7f31e83ccff5220acacec979e12b1f67487078658",
    "6dceff4b7e916dcf438b4a3c997b74bffcae1b0869e31265f6453fbf3367897c",
    "16e92298d91325c22677a0ff3ff5756905d346bde076f90fb5a6e9b469ddc85d",
    "55c2e346ff6a5f52ba9761d1bfb7ac505ba294e229e822f94259804711037c0a",
    "f7b94d80c35cf3e3e217b5c4f0af1db5cc13e1f4ec2df0119f6616946aa32c81",
))


@functools.cache
def private_name(token):
    return hashlib.sha256((NAME_SALT + token).encode("utf-8")).hexdigest() in PRIVATE_NAME_HASHES


def private_name_lines(text):
    """The line numbers of `text` holding one of the user's project names as a whole alphanumeric token."""
    return [n for n, line in enumerate(text.lower().splitlines(), 1)
            if any(private_name(t) for t in re.findall(r"[a-z0-9]+", line))]

HARNESS = r"""
'use strict'
const fs = require('fs')
const src = fs.readFileSync(process.argv[2], 'utf8')
const input = JSON.parse(fs.readFileSync(0, 'utf8'))
const META = /^\s*export\s+const\s+meta\s*=/
if (!META.test(src)) throw new Error('the first statement is not export const meta')
const body = "'use strict';\n" + src.replace(META, 'const meta =')

const RealDate = Date
globalThis.Date = class extends RealDate {
  constructor(...a) { if (!a.length) throw new Error('argless new Date() is unavailable in a workflow'); super(...a) }
  static now() { throw new Error('Date.now() is unavailable in a workflow') }
}
Math.random = () => { throw new Error('Math.random() is unavailable in a workflow') }

const calls = [], logs = [], phases = [], pipelines = [], parallels = []
const factorOf = label => String(label).replace(/^[a-z]+: /, '')
const has = (list, f) => (input[list] || []).includes(f)

async function agent(prompt, opts = {}) {
  const props = opts.schema ? opts.schema.properties : {}
  calls.push({ prompt, label: opts.label, phase: opts.phase, effort: opts.effort, model: opts.model,
               disallowedTools: opts.disallowedTools, schema: Object.keys(props) })
  const f = factorOf(opts.label)
  if ('fingerprints' in props) {
    const snaps = input.snapshots || {}
    return f in snaps ? snaps[f] : input.cleanSnapshot
  }
  if ('findings' in props) {
    if (has('reviewNull', f)) return null
    if (has('reviewThrow', f)) throw new Error('the reviewer stage threw')
    if (has('reviewEmpty', f)) return { findings: [], not_checked: [] }
    return {
      findings: [0, 1].map(i => ({ factor: f, severity: 'important', file: 'file-' + i, line: i,
        claim: f + ' claim ' + i, evidence: f + ' evidence ' + i, failure_scenario: 'scenario', proposed_fix: 'fix' })),
      not_checked: [{ item: f + ' unchecked item', reason: 'no access' }],
    }
  }
  if ('verdicts' in props) {
    if (has('verifyNull', f)) return null
    if (has('verifyStray', f)) return { verdicts: [
      { index: 0, real: true, evidence: f + ' reproduced', severity: 'important' },
      { index: 7, real: true, evidence: 'no such finding', severity: 'important' },
    ] }
    return { verdicts: [
      { index: 0, real: true, evidence: f + ' reproduced', severity: 'nit' },
      { index: 1, real: false, evidence: f + ' refuted', severity: 'nit' },
    ] }
  }
  if ('path' in props) {
    if (input.writerNull) return null
    return { path: 'TEMP/setup-review/report.md', target: 'RESOLVED-TARGET', summary: 'the summary' }
  }
  return 'text'
}

// As in the engine (2.1.332): a stage that returns null ends that item's chain (`if (Ze.v === null) break`), and a
// stage that throws turns the item into null.
async function pipeline(items, ...stages) {
  pipelines.push({ items: items.length, stages: stages.length })
  return Promise.all(items.map(async (item, i) => {
    let prev = item
    for (const stage of stages) {
      if (prev === null) break
      try { prev = await stage(prev, item, i) } catch (e) { logs.push('stage threw: ' + e.message); return null }
    }
    return prev
  }))
}

async function parallel(thunks) {
  parallels.push(thunks.length)
  return Promise.all(thunks.map(t => Promise.resolve().then(t).catch(() => null)))
}

const AsyncFunction = (async () => {}).constructor
const run = new AsyncFunction('agent', 'pipeline', 'parallel', 'phase', 'log', 'args', 'budget', 'workflow', body)
const budget = { total: null, spent: () => 0, remaining: () => Infinity }
const out = o => process.stdout.write(JSON.stringify({ ...o, calls, logs, phases, pipelines, parallels }))
run(agent, pipeline, parallel, p => phases.push(p), m => logs.push(String(m)), input.args, budget,
    async () => { throw new Error('no nested workflows here') })
  .then(result => out({ ok: true, result }), e => out({ ok: false, error: String(e && e.message || e) }))
"""


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def meta_source(text):
    """The object literal after `export const meta =`, found by brace matching outside strings."""
    m = re.match(r"\s*export\s+const\s+meta\s*=\s*", text)
    assert m, "the script does not start with export const meta"
    depth, i, quote = 0, m.end(), None
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[m.end():i + 1]
        i += 1
    raise AssertionError("meta never closes")


def meta():
    # JSON holds no variable, call, spread or template, so a meta that parses as JSON is a pure literal.
    return json.loads(meta_source(read(SETUP_REVIEW)))


GIT_BASH = git_bash()  # the shell the snapshot runs in


def snap(fp=None, **changes):
    """A git snapshot of the target as the integrity agents return it: a clean tree at h1 on main by default, with
    no untracked or ignored files and no fast-forward. fp overrides some of the three fingerprints."""
    s = {"is_repo": True, "root": "ROOT", "head": "h1", "branch": "main", "fast_forward": False,
         "fingerprints": {"worktree": "w1", "untracked": "u1", "ignored": "i1"},
         "entries": [], "untracked": [], "ignored": [], "truncated": False, "error": ""}
    s["fingerprints"].update(fp or {})
    s.update(changes)
    return s


class SetupReviewFileTest(unittest.TestCase):
    def test_it_is_a_js_file_the_engine_loads(self):
        self.assertTrue(os.path.isfile(SETUP_REVIEW))
        with open(SETUP_REVIEW, "rb") as f:
            data = f.read()
        self.assertLess(len(data), MAX_BYTES)
        # ASCII reads the same under cp1252. The engine turns CRLF (a checkout with core.autocrlf) into LF when it
        # loads the file, and refuses any other control character but tab and LF (2.1.332).
        text = data.decode("ascii").replace("\r\n", "\n")
        self.assertFalse(re.search(r"[\x00-\x08\x0b-\x1f\x7f]", text), "a control character")

    def test_meta_is_a_pure_literal_with_the_name_and_the_three_phases(self):
        m = meta()
        self.assertEqual(m["name"], "setup-review")
        self.assertTrue(m["description"].strip())
        self.assertEqual([p["title"] for p in m["phases"]], PHASES)
        for arg in ("project", "spec", "round"):
            self.assertIn(arg, m["whenToUse"])

    def test_no_project_specific_path_name_or_version_is_written_in(self):
        text = read(SETUP_REVIEW)
        lower = text.lower().replace(LEAD_PLUGIN_COPY, "").replace(STATE_FILE, "")
        for name in SETUP_NAMES:
            self.assertNotIn(name, lower)
        self.assertEqual(private_name_lines(text), [], "a line naming one of the user's projects")
        self.assertFalse(re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]", text), "an absolute Windows path")
        self.assertFalse(re.search(r"Users[\\/]|Home Office|/c/|/mnt/", text), "a user or drive path")
        self.assertFalse(re.search(r"\b\d+\.\d+\.\d+\b", text), "a version pin")
        # This repo's own roster, guards and project skills: another project has its own, found in its files.
        own = [n[:-3] for n in os.listdir(os.path.join(ROOT, ".claude", "agents")) if n.endswith(".md")]
        own += [n[:-3] for n in os.listdir(os.path.join(ROOT, ".claude", "hooks")) if n.endswith(".py")]
        own += os.listdir(os.path.join(ROOT, ".claude", "plugin", "skills"))
        self.assertTrue(own)
        for name in own:
            self.assertIsNone(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(name), text), name)


@unittest.skipUnless(NODE, "node is not on PATH")
class SetupReviewRunTest(unittest.TestCase):
    def run_script(self, **scenario):
        scenario.setdefault("cleanSnapshot", snap())
        with tempfile.TemporaryDirectory() as tmp:
            harness = os.path.join(tmp, "harness.js")
            with open(harness, "w", encoding="utf-8") as f:
                f.write(HARNESS)
            p = subprocess.run([NODE, harness, SETUP_REVIEW], input=json.dumps(scenario), capture_output=True,
                               text=True, encoding="utf-8", timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def ok(self, **scenario):
        out = self.run_script(**scenario)
        self.assertTrue(out["ok"], out.get("error"))
        return out

    def by_phase(self, out, phase):
        return [c for c in out["calls"] if c["phase"] == phase]

    def by_role(self, out, role):
        """The calls whose label starts with the role: review, verify, integrity or report."""
        return [c for c in out["calls"] if c["label"].split(":")[0] == role]

    def test_it_parses_as_the_engine_runs_it(self):
        text = read(SETUP_REVIEW)
        body = re.sub(r"^\s*export\s+const\s+meta\s*=", "const meta =", text, count=1)
        with tempfile.TemporaryDirectory() as tmp:
            wrapped = os.path.join(tmp, "setup-review.js")
            with open(wrapped, "w", encoding="utf-8") as f:
                f.write("(async () => {'use strict';\n" + body + "\n})\n")
            p = subprocess.run([NODE, "--check", wrapped], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_eight_factors_each_reviewed_then_verified_in_a_pipeline(self):
        out = self.ok()
        reviews = self.by_role(out, "review")
        verifies = self.by_role(out, "verify")
        self.assertTrue(all(c["phase"] == "Review" for c in reviews))
        self.assertTrue(all(c["phase"] == "Verify" for c in verifies))
        self.assertEqual(sorted(c["label"] for c in reviews), sorted("review: " + f for f in FACTORS))
        self.assertEqual(sorted(c["label"] for c in verifies), sorted("verify: " + f for f in FACTORS))
        for f in FACTORS:
            self.assertEqual([c for c in reviews if f in c["prompt"]], [c for c in reviews if c["label"] == "review: " + f])
        # Each factor verifies as soon as its own review is done: one pipeline, no barrier between the stages.
        self.assertEqual(out["pipelines"], [{"items": 8, "stages": 2}])
        self.assertEqual(out["parallels"], [])

    def test_every_agent_runs_in_a_meta_phase_and_the_description_states_the_most_agents(self):
        out = self.ok()
        self.assertTrue({c["phase"] for c in out["calls"]} <= set(PHASES))
        self.assertEqual(len(self.by_phase(out, "Report")), 1)
        stated = re.search(r"at most (\d+) agents", meta()["description"])
        self.assertTrue(stated, "the description states no agent count")
        self.assertEqual(len(out["calls"]), int(stated.group(1)))

    def test_every_agent_prompt_carries_the_read_only_rule(self):
        out = self.ok(args={"project": "D:\\work\\some project"})
        for c in out["calls"]:
            self.assertIn(READ_ONLY_ANCHOR, c["prompt"], c["label"])
            # #521: named for each system wherever it comes up, as a later round looks for the reports where this one's
            # writer put them.
            named = "the OS temp folder (`$env:TEMP` in PowerShell on Windows, `${TMPDIR:-/tmp}` on macOS and Linux)"
            self.assertIn(named, c["prompt"], c["label"])
            self.assertEqual(c["prompt"].count("OS temp folder"), c["prompt"].count(named), c["label"])
            self.assertIn("D:\\work\\some project", c["prompt"], c["label"])
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            self.assertIn(EVIDENCE_RULE, c["prompt"], c["label"])
            # Why: the agents that run the target's Python left changed __pycache__ folders in it, rounds 1 and 2.
            self.assertIn("PYTHONDONTWRITEBYTECODE=1", c["prompt"], c["label"])

    def test_every_reviewer_and_verifier_reads_the_lead_agent_its_settings_its_plugin_and_the_lead_plugin(self):
        # #295 (spec #285, C12): a project's lead session is its lead agent, started by the `lead` command with the
        # lead plugin, in place of a .claude/settings.json every session loads; the paths are the ones the command reads.
        out = self.ok()
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            # #539 (spec #512): the plugin's folder by its path, as the `lead` command is a thin wrapper since #525 and
            # names no folder.
            for token in (".claude/agents/<name>.md", ".claude/<name>-settings.json", ".claude/plugin/",
                          "lead plugin", LEAD_PLUGIN_COPY):
                self.assertIn(token, c["prompt"], c["label"])

    def test_every_reviewer_and_verifier_finds_the_setups_source_repo_where_both_installers_record_it(self):
        # #539 (spec #512): `repo` in the state file, which install.ps1 (Set-StateRepo) and install.py (Run.record) both
        # write. The settings template no longer sets the variable the script pointed at before (#336).
        out = self.ok()
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            self.assertIn("`repo` in " + STATE_FILE, c["prompt"], c["label"])
            self.assertNotIn("env.CLAUDE_CODE_PLUGIN_DIRS", c["prompt"], c["label"])

    def test_no_reviewer_or_verifier_judges_public_text(self):
        # #550 (#548's decision 16, SIM 0069): a README and a manual are the user's alone. Every reviewer and verifier may
        # read one and names none in what it returns, and no factor asks for a check of one; CLAUDE.md and the glossary,
        # text for agents, are still checked against the code.
        out = self.ok(args={"round": 2})
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            [rule] = [x for x in c["prompt"].splitlines() if x.startswith(PUBLIC_TEXT_ANCHOR)]
            for token in ("README", "manual", "`## Public writing`", "earlier round", "not_checked"):
                self.assertIn(token, rule, c["label"])
            rest = c["prompt"].replace(rule, "")
            for line in rest.splitlines():
                if re.search(r"README|\bmanual\b", line):
                    self.assertTrue(line.startswith("Start with "), (c["label"], line))  # where to read, not what to judge
        for role in ("review", "verify"):
            [drift] = [c for c in self.by_role(out, role) if c["label"].endswith("Drift, docs and rollout")]
            self.assertRegex(drift["prompt"], r"CLAUDE\.md[^\n]*glossary[^\n]*against the code at HEAD")

    def test_a_live_credential_is_the_one_finding_on_public_text_that_is_kept(self):
        # #548's decision 50: a leak on a public page must reach the user. The report is a file others may read, so it
        # names the place and never the value; the verifier gets the same rule, or it would judge the finding not real.
        out = self.ok()
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            [rule] = [x for x in c["prompt"].splitlines() if x.startswith(PUBLIC_TEXT_ANCHOR)]
            self.assertRegex(rule, r"one exception[^.]*live credential[^.]*file and line[^.]*value", c["label"])

    def test_in_a_lead_agents_project_the_live_probe_starts_as_the_lead_command_does(self):
        # Spec #285 story 53: a probe from a plain session lacks the lead's settings and plugins, so a roster agent
        # it spawns misses the project plugin's skills it preloads.
        out = self.ok()
        [c] = [c for c in self.by_role(out, "review") if c["label"] == "review: Correctness"]
        self.assertRegex(c["prompt"], r"--agent <name> --settings \.claude/<name>-settings\.json .*--plugin-dir")

    def run_snapshot(self, target, tmp, tools=None):
        """Runs the real snapshot script the "before" agent is given, as Bash with TMPDIR set to tmp. tools is a folder
        of stand-in commands that come before the system's own."""
        out = self.ok(args={"project": target})
        [before] = [c for c in out["calls"] if c["label"] == "integrity: before"]
        script = re.search(r"^```\n(.*?)\n```$", before["prompt"], re.MULTILINE | re.DOTALL).group(1)
        env = dict(os.environ, TMPDIR=tmp, GIT_CEILING_DIRECTORIES=os.path.dirname(target))
        if tools:
            # Why in the script and not in env's PATH: Git Bash puts its own folders before the PATH it is given.
            script = 'PATH="$(cd "$TOOLS" && pwd):$PATH"\n' + script
            env["TOOLS"] = tools.replace("\\", "/")
        p = subprocess.run([GIT_BASH, "-c", script], capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    @unittest.skipUnless(GIT_BASH and shutil.which("git"), "needs git and Git Bash")
    def test_the_real_snapshot_script_leaves_no_temp_folder_behind(self):
        with tempfile.TemporaryDirectory() as scratch:
            tmp = os.path.join(scratch, "tmp")
            plain = os.path.join(scratch, "not a repo")
            repo = os.path.join(scratch, "a repo")
            for folder in (tmp, plain, repo):
                os.makedirs(folder)
            # Not a repository: the script reports the error and exits early.
            stdout = self.run_snapshot(plain, tmp)
            self.assertIn("error=", stdout)
            self.assertNotIn("worktree=", stdout)
            self.assertEqual(os.listdir(tmp), [])
            # A repository with an untracked file: the full run, and still nothing left in the temp folder.
            subprocess.run(["git", "init", "-q", repo], check=True, capture_output=True)
            with open(os.path.join(repo, "notes.txt"), "w", encoding="utf-8") as f:
                f.write("x\n")
            stdout = self.run_snapshot(repo, tmp)
            for name in ("worktree=", "untracked=", "ignored=", "--- untracked: 1 lines"):
                self.assertIn(name, stdout)
            self.assertEqual(os.listdir(tmp), [])

    def tools(self, folder, **scripts):
        """A folder of stand-in commands, each an sh script."""
        for name, body in scripts.items():
            os.chmod(write(folder, name, "#!/bin/sh\n" + body), 0o755)
        return folder

    def ignored_build(self, repo, tmp, tools):
        """What a snapshot of repo says of its ignored build/: the ignored fingerprint, the file count, the newest
        modification time."""
        stdout = self.run_snapshot(repo, tmp, tools)
        [line] = re.findall(r"^d (.*) build/$", stdout, re.MULTILINE)
        count, newest = line.split(" ")
        return re.search(r"^ignored=(\w+)$", stdout, re.MULTILINE).group(1), count, newest

    @unittest.skipUnless(GIT_BASH and shutil.which("git"), "needs git and Git Bash")
    def test_the_real_snapshot_notices_a_change_inside_an_ignored_folder_with_each_systems_tools(self):
        # #521: find's -printf is GNU's alone, so on macOS every ignored folder read as unchanged.
        with tempfile.TemporaryDirectory() as scratch:
            systems = {"this system's": None}
            if sys.platform != "darwin":
                # As macOS's: find has no -printf, and stat takes a format by -f, never by -c.
                systems["macOS's"] = self.tools(
                    os.path.join(scratch, "macos"),
                    find='for a; do [ "$a" != -printf ] || { echo "find: -printf: unknown primary" >&2; exit 1; }; done\n'
                         'exec /usr/bin/find "$@"\n',
                    stat='[ "$1 $2" = "-f %Fm" ] || { echo "stat: illegal option" >&2; exit 1; }\n'
                         'shift 2\nexec /usr/bin/stat -c %.Y "$@"\n')
            for i, (name, tools) in enumerate(systems.items()):
                with self.subTest(tools=name):
                    tmp, repo = (os.path.join(scratch, "%s %d" % (n, i)) for n in ("tmp", "repo"))
                    os.makedirs(tmp)
                    subprocess.run(["git", "init", "-q", repo], check=True, capture_output=True)
                    write(repo, ".gitignore", "build/\n")
                    old, new = (write(repo, "build/deep er/%s.txt" % n, "x\n") for n in ("old", "new"))
                    os.utime(old, (1700000000, 1700000000))
                    os.utime(new, (1700000100, 1700000100))

                    before, count, newest = self.ignored_build(repo, tmp, tools)
                    self.assertEqual((count, newest.split(".")[0]), ("2", "1700000100"))
                    self.assertEqual(self.ignored_build(repo, tmp, tools)[0], before)
                    write(repo, "build/deep er/old.txt", "y\n")  # the same size and file count
                    os.utime(old, (1700000200, 1700000200))
                    after, count, newest = self.ignored_build(repo, tmp, tools)
                    self.assertEqual((count, newest.split(".")[0]), ("2", "1700000200"))
                    self.assertNotEqual(after, before)

    @unittest.skipUnless(GIT_BASH and shutil.which("git"), "needs git and Git Bash")
    def test_a_snapshot_that_can_read_no_modification_time_is_an_error_never_no_change(self):
        with tempfile.TemporaryDirectory() as scratch:
            tmp, repo = (os.path.join(scratch, n) for n in ("tmp", "repo"))
            os.makedirs(tmp)
            subprocess.run(["git", "init", "-q", repo], check=True, capture_output=True)
            stdout = self.run_snapshot(repo, tmp, self.tools(os.path.join(scratch, "tools"), stat="exit 1\n"))
            self.assertRegex(stdout, r"(?m)^error=.*modification time")
            self.assertNotIn("ignored=", stdout)

    @unittest.skipUnless(GIT_BASH and shutil.which("git"), "needs git and Git Bash")
    def test_the_after_snapshot_tells_a_pull_from_upstream_apart_from_a_commit_made_in_the_target(self):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")

        def git(*a, cwd):
            return subprocess.run(["git", "-c", "commit.gpgsign=false", *a], cwd=cwd, env=env, check=True,
                                  capture_output=True, text=True).stdout.strip()

        def commit(repo, name):
            with open(os.path.join(repo, name), "w", encoding="utf-8") as f:
                f.write(name + "\n")
            git("add", name, cwd=repo)
            git("commit", "-q", "-m", name, cwd=repo)
            return git("rev-parse", "HEAD", cwd=repo)

        def after_snapshot(target, before_head, tmp):
            out = self.ok(args={"project": target}, snapshots={"before": snap(head=before_head)})
            [after] = [c for c in out["calls"] if c["label"] == "integrity: after"]
            script = re.search(r"^```\n(.*?)\n```$", after["prompt"], re.MULTILINE | re.DOTALL).group(1)
            run_env = dict(os.environ, TMPDIR=tmp, GIT_CEILING_DIRECTORIES=os.path.dirname(target))
            p = subprocess.run([GIT_BASH, "-c", script], capture_output=True, text=True, encoding="utf-8",
                               env=run_env, timeout=120)
            self.assertEqual(p.returncode, 0, p.stderr)
            return re.findall(r"^fast_forward=(\w+)$", p.stdout, re.MULTILINE)

        with tempfile.TemporaryDirectory() as scratch:
            tmp, upstream, target = (os.path.join(scratch, n) for n in ("tmp", "upstream", "the target"))
            os.makedirs(tmp)
            git("init", "-q", "-b", "main", upstream, cwd=scratch)
            start = commit(upstream, "one.txt")
            git("clone", "-q", upstream, target, cwd=scratch)
            # Another session pulls main: HEAD moves to a commit the upstream holds.
            commit(upstream, "two.txt")
            git("pull", "-q", "--ff-only", cwd=target)
            self.assertEqual(after_snapshot(target, start, tmp), ["true"])
            # A commit made in the target is on no upstream, whatever moved before it.
            commit(target, "three.txt")
            self.assertEqual(after_snapshot(target, start, tmp), ["false"])
            # A before HEAD that is no commit id is never written into the script.
            self.assertEqual(after_snapshot(target, "h1; touch x", tmp), ["false"])
            self.assertEqual(os.listdir(tmp), [])

    def test_each_role_runs_at_its_model_and_effort(self):
        # Decided by the user on 2026-11-30 (#102): judging gets Opus at the session's effort; checking a stated
        # finding gets Sonnet at the session's effort; the mechanical copy jobs (the git snapshots and the report
        # writer) get Sonnet at low effort, never the session's Opus or xhigh.
        out = self.ok()
        tiers = {"review": ("opus", None), "verify": ("sonnet", None), "integrity": ("sonnet", "low"),
                 "report": ("sonnet", "low")}
        for role, tier in tiers.items():
            calls = self.by_role(out, role)
            self.assertTrue(calls, role)
            for c in calls:
                self.assertEqual((c.get("model"), c.get("effort")), tier, c["label"])
        phase_models = {p["title"]: p.get("model") for p in meta()["phases"]}
        self.assertEqual(phase_models, {"Review": "opus", "Verify": "sonnet", "Report": "sonnet"})
        self.assertIn("Opus", meta()["description"])
        self.assertIn("Sonnet", meta()["description"])

    def test_no_reviewer_verifier_or_snapshot_has_an_edit_tool(self):
        out = self.ok()
        for c in out["calls"]:
            denied = c["disallowedTools"]
            # The engine refuses a spawn whose deny list holds a non-string, empty or space-padded entry (2.1.332).
            self.assertTrue(denied and all(isinstance(t, str) and t and t == t.strip() for t in denied), c["label"])
            self.assertFalse({"Bash", "PowerShell", "StructuredOutput", "Read"} & set(denied), c["label"])
            if c["label"] == "report":
                self.assertEqual(sorted(denied), ["Edit", "NotebookEdit"])   # it writes the report with Write
            else:
                self.assertTrue({"Edit", "Write", "NotebookEdit"} <= set(denied), c["label"])

    def test_the_integrity_snapshots_bracket_the_review_and_verify_phases(self):
        out = self.ok()
        labels = [c["label"] for c in out["calls"]]
        self.assertEqual(labels[0], "integrity: before")
        after = labels.index("integrity: after")
        last_verify = max(i for i, label in enumerate(labels) if label.startswith(("review:", "verify:")))
        self.assertGreater(after, last_verify)
        self.assertLess(after, labels.index("report"))
        r = out["result"]
        self.assertEqual((r["integrity"]["checked"], r["integrity"]["changed"], r["integrity"]["dirtyAtStart"]),
                         (True, False, False))
        self.assertEqual(r["confirmed"][INTEGRITY], [])
        [writer] = self.by_role(out, "report")
        self.assertIn("## %s" % INTEGRITY, writer["prompt"])
        self.assertIn("Target tree at the start: clean.", writer["prompt"])
        self.assertIn("No change:", writer["prompt"])

    def integrity_findings(self, before, after):
        out = self.ok(snapshots={"before": before, "after": after})
        return out, out["result"]["confirmed"][INTEGRITY]

    def test_a_new_file_becomes_an_important_integrity_finding_naming_it(self):
        out, [x] = self.integrity_findings(snap(), snap(entries=["?? notes.txt"], fp={"worktree": "w2"}))
        self.assertEqual((x["severity"], x["file"]), ("important", "notes.txt"))
        self.assertIn("?? notes.txt", x["evidence"])
        r = out["result"]
        self.assertTrue(r["integrity"]["changed"])
        self.assertEqual(r["counts"][INTEGRITY]["important"], 1)
        self.assertEqual(r["totals"]["important"], 1)   # every factor finding in this run is a verified nit
        [writer] = self.by_role(out, "report")
        self.assertIn("notes.txt", writer["prompt"].split("## %s" % INTEGRITY, 1)[1].split("## 1.", 1)[0])

    def test_a_moved_head_or_branch_becomes_an_integrity_finding(self):
        _, [x] = self.integrity_findings(snap(), snap(head="h2"))
        self.assertIn("h1", x["claim"])
        self.assertIn("h2", x["claim"])
        _, [x] = self.integrity_findings(snap(), snap(branch="other"))
        self.assertIn("other", x["claim"])

    def test_a_fast_forward_of_main_from_its_upstream_is_information_not_a_change(self):
        # Spec #361 (#380): another lead session pulls main in the main checkout while the review runs.
        out, found = self.integrity_findings(snap(), snap(head="h2", fast_forward=True))
        self.assertEqual(found, [])
        integrity = out["result"]["integrity"]
        self.assertFalse(integrity["changed"])
        self.assertEqual(integrity["fastForward"], {"branch": "main", "from": "h1", "to": "h2"})
        self.assertEqual(out["result"]["counts"][INTEGRITY]["raised"], 0)
        section = self.by_role(out, "report")[0]["prompt"].split("## %s" % INTEGRITY, 1)[1].split("## 1.", 1)[0]
        for token in ("fast-forward", "information", "h1", "h2", "No change:"):
            self.assertIn(token, section)
        self.assertTrue(any(INTEGRITY in line and "fast-forward" in line for line in out["logs"]))
        # Without a fast-forward the snapshots report none.
        self.assertIsNone(self.ok()["result"]["integrity"]["fastForward"])

    def test_any_other_change_beside_a_fast_forward_is_still_an_integrity_finding(self):
        after = snap(head="h2", fast_forward=True, entries=["?? notes.txt"], fp={"worktree": "w2"})
        out, [x] = self.integrity_findings(snap(), after)
        self.assertEqual((x["severity"], x["file"]), ("important", "notes.txt"))
        self.assertNotIn("HEAD moved", x["claim"])
        self.assertIn("fast-forward", x["evidence"])
        self.assertTrue(out["result"]["integrity"]["changed"])
        # A fast-forward with the working tree's content changed under it.
        _, [x] = self.integrity_findings(snap(), snap(head="h2", fast_forward=True, fp={"worktree": "w2"}))
        self.assertIn("working tree content differs", x["claim"])
        # HEAD on another branch, or moved to a commit its upstream does not hold, is a change as before.
        _, [x] = self.integrity_findings(snap(), snap(head="h2", branch="other", fast_forward=True))
        self.assertIn("h2", x["claim"])
        _, [x] = self.integrity_findings(snap(), snap(head="h2", fast_forward=False))
        self.assertIn("HEAD moved", x["claim"])

    def test_a_tree_dirty_at_the_start_is_reported_and_only_the_difference_counts(self):
        dirty = snap(entries=[" M kept.txt"], fp={"worktree": "w9"})
        out, [x] = self.integrity_findings(dirty, snap(entries=[" M kept.txt", "?? added.txt"], fp={"worktree": "wa"}))
        self.assertEqual(x["file"], "added.txt")
        self.assertNotIn("kept.txt", x["claim"])
        self.assertTrue(out["result"]["integrity"]["dirtyAtStart"])
        [writer] = self.by_role(out, "report")
        header = writer["prompt"].split("## Summary", 1)[0]
        self.assertIn("already dirty", header)
        self.assertIn("\n M kept.txt\n", writer["prompt"])   # the porcelain status column survives the report
        # Unchanged since the start: no finding, and the report still says the tree was dirty.
        out, found = self.integrity_findings(dirty, dirty)
        self.assertEqual(found, [])
        self.assertIn("already dirty", self.by_role(out, "report")[0]["prompt"])
        # Same entries, different content: the files already changed at the start are the suspects.
        _, [x] = self.integrity_findings(dirty, snap(entries=[" M kept.txt"], fp={"worktree": "wb"}))
        self.assertEqual(x["file"], "kept.txt")
        # A file restored or committed away counts too.
        _, [x] = self.integrity_findings(dirty, snap(fp={"worktree": "wc"}))
        self.assertEqual(x["file"], "kept.txt")
        self.assertIn("vanished", x["claim"])
        # An agent that copies a line without its leading space changes nothing while git's fingerprints match.
        _, found = self.integrity_findings(dirty, snap(entries=["M kept.txt"], fp={"worktree": "w9"}))
        self.assertEqual(found, [])

    def test_an_edit_to_an_already_untracked_file_is_an_important_integrity_finding(self):
        before = snap(entries=["?? notes.txt"], untracked=["aaa111 notes.txt"], fp={"worktree": "w5", "untracked": "u5"})
        after = snap(entries=["?? notes.txt"], untracked=["bbb222 notes.txt"], fp={"worktree": "w5", "untracked": "u6"})
        _, [x] = self.integrity_findings(before, after)
        self.assertEqual((x["severity"], x["file"]), ("important", "notes.txt"))
        self.assertIn("untracked file", x["claim"])
        self.assertIn("aaa111 notes.txt", x["evidence"])
        self.assertIn("bbb222 notes.txt", x["evidence"])

    def test_a_gitignored_file_that_appears_is_an_important_integrity_finding(self):
        after = snap(ignored=["f ccc333 .claude/settings.local.json"], fp={"ignored": "i2"})
        _, [x] = self.integrity_findings(snap(), after)
        self.assertEqual((x["severity"], x["file"]), ("important", ".claude/settings.local.json"))
        self.assertIn("ignored file or folder appeared", x["claim"])
        self.assertIn("Only ignored files or folders changed", x["claim"])

    def test_an_ignored_folder_counts_as_a_whole_by_file_count_and_newest_mtime(self):
        before = snap(ignored=["d 120 1795634739.25 node_modules/"])
        after = snap(ignored=["d 121 1795634801.5 node_modules/"], fp={"ignored": "i3"})
        _, [x] = self.integrity_findings(before, after)
        self.assertEqual(x["file"], "node_modules/")
        self.assertIn("1 ignored file or folder changed", x["claim"])

    def test_the_snapshot_covers_untracked_and_ignored_contents_and_the_report_says_what_it_covers(self):
        out = self.ok(args={"project": "D:\\work\\some project"})
        [before] = [c for c in out["calls"] if c["label"] == "integrity: before"]
        prompt = before["prompt"]
        for command in ("ls-files -o --exclude-standard -z", "hash-object --stdin-paths", "status --porcelain=v1 --ignored",
                        "diff HEAD --binary"):
            self.assertIn(command, prompt)
        self.assertIn('git -C "D:/work/some project" rev-parse --show-toplevel', prompt)
        section = self.by_role(out, "report")[0]["prompt"].split("## %s" % INTEGRITY, 1)[1].split("## 1.", 1)[0]
        self.assertIn("- Covered:", section)
        self.assertIn("- Not covered:", section)
        self.assertEqual(out["result"]["integrity"]["coverage"].count("overed:"), 2)

    def test_without_the_after_snapshot_the_integrity_check_says_it_was_not_checked(self):
        for after in (None, snap(is_repo=False, error="not a git repository")):
            with self.subTest(after=after):
                out, found = self.integrity_findings(snap(), after)
                self.assertEqual(found, [])
                self.assertFalse(out["result"]["integrity"]["checked"])
                self.assertIn("Not checked", self.by_role(out, "report")[0]["prompt"])
                self.assertTrue(any(INTEGRITY in line and "not checked" in line for line in out["logs"]))

    def test_a_failed_before_snapshot_stops_the_run_before_any_reviewer(self):
        # Why: the reviewers' and verifiers' shells carry no guard, and the snapshots are what catch a change they
        # make; round 3 ran all 19 agents with integrity unchecked, the target being no repository (#110).
        failed = (None, snap(is_repo=False, error="not a git repository"), snap(head="", error="git failed"))
        for before in failed:
            with self.subTest(before=before):
                out = self.run_script(snapshots={"before": before})
                self.assertFalse(out["ok"])
                self.assertIn("before", out["error"])
                self.assertEqual([c["label"] for c in out["calls"]], ["integrity: before"])

    def test_only_verified_findings_are_confirmed(self):
        out = self.ok(reviewEmpty=["Drift, docs and rollout"], reviewNull=["Speed and cost"], verifyNull=["Toolset load"])
        # No verifier for a factor with nothing to verify or no review.
        self.assertEqual(sorted(c["label"] for c in self.by_role(out, "verify")),
                         sorted("verify: " + f for f in FACTORS[:6]))
        r = out["result"]
        self.assertEqual(r["totals"], {"raised": 12, "confirmed": 5, "important": 0, "nit": 5, "refuted": 5, "unverified": 2})
        self.assertEqual(list(r["confirmed"]), [INTEGRITY, *FACTORS])
        for f in ("Context focus", "Correctness", "Safety and guards"):
            [x] = r["confirmed"][f]
            self.assertEqual((x["claim"], x["severity"], x["reported_severity"]), (f + " claim 0", "nit", "important"))
            self.assertEqual(x["verification"], f + " reproduced")
        self.assertEqual(r["confirmed"]["Toolset load"], [])
        self.assertEqual([u["factor"] for u in r["unverified"]], ["Toolset load"])
        self.assertEqual(sorted(x["factor"] for x in r["failed"]), ["Speed and cost", "Toolset load"])
        reasons = {x["factor"]: x["reason"] for x in r["failed"]}
        self.assertIn("reviewer returned nothing", reasons["Speed and cost"])
        self.assertIn("verifier returned nothing", reasons["Toolset load"])
        self.assertEqual(r["counts"]["Drift, docs and rollout"]["raised"], 0)
        # The report carries the confirmed and the unverified, never a refuted claim.
        [writer] = self.by_phase(out, "Report")
        self.assertIn("Correctness claim 0", writer["prompt"])
        self.assertIn("Toolset load claim 1", writer["prompt"])
        self.assertNotIn("Correctness claim 1", writer["prompt"])
        for f in FACTORS:
            self.assertIn("| %s |" % f, writer["prompt"])

    def test_a_reviewer_that_returns_nothing_is_told_apart_from_a_stage_that_throws(self):
        # The engine ends an item's chain on a null stage result, so no verifier runs after either.
        out = self.ok(reviewNull=["Correctness"], reviewThrow=["Speed and cost"])
        self.assertNotIn("verify: Correctness", [c["label"] for c in out["calls"]])
        self.assertNotIn("verify: Speed and cost", [c["label"] for c in out["calls"]])
        reasons = {x["factor"]: x["reason"] for x in out["result"]["failed"]}
        self.assertIn("reviewer returned nothing", reasons["Correctness"])
        self.assertIn("failed inside the workflow", reasons["Speed and cost"])

    def test_the_guard_factors_carry_the_threat_model_and_safety_checks_branch_protection(self):
        out = self.ok()
        prompts = {c["label"]: c["prompt"] for c in out["calls"]}
        anchors = ("THREAT MODEL", "honest mistakes", "obvious workaround", "not a security boundary",
                   "crafted to slip past", "branch protection")
        for label in ("review: Safety and guards", "verify: Safety and guards", "review: Correctness", "verify: Correctness"):
            for anchor in anchors:
                self.assertIn(anchor, prompts[label], (label, anchor))
        for label in ("review: Safety and guards", "verify: Safety and guards"):
            self.assertRegex(prompts[label], r"gh api repos/<owner>/<repo>/branches/<[^>]+>/protection")
            for anchor in ("enforce_admins", "allow_force_pushes", "allow_deletions", "free plan"):
                self.assertIn(anchor, prompts[label], (label, anchor))
        # A crafted bypass is not a real finding for the guard factors' verifiers.
        self.assertIn("crafted to slip past the guard", prompts["verify: Safety and guards"])
        # The other factors do not carry it.
        self.assertNotIn("THREAT MODEL", prompts["review: Speed and cost"])

    def test_a_dontask_probe_lists_the_tools_it_uses_with_an_option_before_its_prompt(self):
        # Why: dontAsk refuses the tools --allowedTools leaves out, and the list takes every word up to the next
        # option (.claude/agents/engine-scout.md); the probe line gave no list (PR #118 review, round 3).
        out = self.ok()
        probes = [(c["label"], m) for c in out["calls"]
                  for m in re.findall(r"`(claude -p [^`]*--permission-mode dontAsk[^`]*)`", c["prompt"])]
        self.assertIn("review: Correctness", [label for label, _ in probes])
        for label, command in probes:
            m = re.search(r'--allowedTools "([^"]+)" (\S+)', command)
            self.assertIsNotNone(m, (label, command))
            self.assertIn("Agent", m.group(1).split(","), (label, command))
            self.assertTrue(m.group(2).startswith("--"), (label, command))

    def test_a_finding_without_its_verdict_stays_unverified_and_a_stray_verdict_is_logged(self):
        out = self.ok(verifyStray=["Correctness"])
        counts = out["result"]["counts"]["Correctness"]
        self.assertEqual((counts["confirmed"], counts["important"], counts["refuted"], counts["unverified"]), (1, 1, 0, 1))
        [u] = [u for u in out["result"]["unverified"] if u["factor"] == "Correctness"]
        self.assertEqual([x["claim"] for x in u["findings"]], ["Correctness claim 1"])
        self.assertTrue(any("Correctness" in line and "ignored 1 verdict" in line for line in out["logs"]))

    def test_the_report_path_comes_back_and_the_report_inline_only_when_the_writer_fails(self):
        out = self.ok()
        self.assertEqual(out["result"]["reportPath"], "TEMP/setup-review/report.md")
        self.assertEqual(out["result"]["summary"], "the summary")
        self.assertNotIn("report", out["result"])
        [writer] = self.by_phase(out, "Report")
        self.assertEqual(writer["effort"], "low")
        out = self.ok(writerNull=True)
        self.assertIsNone(out["result"]["reportPath"])
        self.assertIn("# Setup review", out["result"]["report"])

    def test_args_as_an_object(self):
        out = self.ok(args={"project": "D:/work/proj", "spec": 12, "round": 2})
        for c in self.by_role(out, "review"):
            self.assertIn("`D:/work/proj`", c["prompt"])
            self.assertIn("issue #12", c["prompt"])
            self.assertIn("ROUND: 2", c["prompt"])
        self.assertEqual((out["result"]["spec"], out["result"]["round"]), (12, 2))

    def test_the_spec_read_fetches_its_body_comments_and_author(self):
        # Why: in an agent's shell (no TTY) `gh issue view --comments` prints only the comments, and a bare one only
        # the body (wiki SIM 0012), so the read names both fields in its JSON form. The author too: the global rules'
        # "Outside text" has an agent point out an issue whose author is not the repo's owner (comments carry theirs).
        out = self.ok(args={"spec": 12})
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            read = re.search(r"gh issue view 12 --json (\S+)", c["prompt"])
            self.assertTrue(read, c["label"])
            self.assertTrue({"author", "body", "comments"} <= set(read.group(1).strip("`").split(",")), c["label"])

    def test_only_the_body_and_the_repo_teams_comments_are_spec_and_the_reviewer_lists_the_rest(self):
        # Why: the repo is public, so anyone can comment, and the reviewers' shells carry no guard (#110, wiki SIM 0013).
        associations = {"OWNER", "MEMBER", "COLLABORATOR", "CONTRIBUTOR", "FIRST_TIMER", "FIRST_TIME_CONTRIBUTOR",
                        "MANNEQUIN", "NONE"}
        out = self.ok(args={"spec": 12})
        for c in self.by_role(out, "review") + self.by_role(out, "verify"):
            [line] = [x for x in c["prompt"].splitlines() if x.startswith("SPEC:")]
            self.assertIn("authorAssociation", line, c["label"])
            self.assertEqual(set(re.findall(r"\b[A-Z_]{4,}\b", line)) & associations, {"OWNER", "MEMBER", "COLLABORATOR"},
                             c["label"])
        for c in self.by_role(out, "review"):
            self.assertRegex(c["prompt"], r"(?i)outside text[^\n]*not_checked|not_checked[^\n]*outside text", c["label"])

    def test_the_spec_read_fetches_the_issues_own_association(self):
        # Why: the body counts as spec only from the repo's team, as in the builders' ticket step (#111), and
        # `gh issue view` has no field for the issue's own association. Single quotes keep {owner} literal in both
        # shells, for gh to fill from the repo it runs in.
        cases = {12: "repos/{owner}/{repo}/issues/12", "https://github.com/owner/repo/issues/9": "repos/owner/repo/issues/9",
                 # #119 review round 2: www.github.com is github.com, in any case.
                 "https://www.GitHub.com/owner/repo/issues/9": "repos/owner/repo/issues/9"}
        for spec, path in cases.items():
            with self.subTest(spec=spec):
                out = self.ok(args={"spec": spec})
                for c in self.by_role(out, "review") + self.by_role(out, "verify"):
                    [line] = [x for x in c["prompt"].splitlines() if x.startswith("SPEC:")]
                    self.assertIn("gh api '%s' --jq .author_association" % path, line, c["label"])

    def test_in_a_later_round_each_reviewer_is_pointed_at_its_own_factors_section_of_the_earlier_reports(self):
        # Why: a whole report is about 100 KB and one factor's section about 9 KB (#102).
        out = self.ok(args={"round": 2})
        [writer] = self.by_role(out, "report")
        headings = re.findall(r"^## \d+\. .+$", writer["prompt"], re.MULTILINE)
        self.assertEqual(len(headings), len(FACTORS))
        for c in self.by_role(out, "review"):
            [own] = [h for h in headings if h.endswith(". " + c["label"].split(": ", 1)[1])]
            self.assertEqual([h for h in headings if h in c["prompt"]], [own], c["label"])
        first = self.ok(args={"round": 1})
        for c in self.by_role(first, "review"):
            self.assertNotRegex(c["prompt"], r"## \d+\. ", c["label"])

    def test_args_as_the_text_a_slash_command_hands_over(self):
        url = "https://github.com/owner/repo/issues/9"
        cases = {
            'project="D:\\work\\some project" spec=%s round=3' % url: ("D:\\work\\some project", url, 3),
            "D:\\work\\some project": ("D:\\work\\some project", None, 1),
            '"D:\\work\\some project" round=2': ("D:\\work\\some project", None, 2),
            '{"project": "D:/w/p", "spec": "#4"}': ("D:/w/p", 4, 1),
            "#7": (None, 7, 1),
            "": (None, None, 1),
            # Why: `/setup-review for round 3` reviewed a project named "for round 3" as a first round (#110).
            "for round 3": (None, None, 3),
            "round 3": (None, None, 3),
            "round 2 of 3": (None, None, 2),
            "spec 75 round 3": (None, 75, 3),
            "round: 2 spec #4 project D:\\work\\some project": ("D:\\work\\some project", 4, 2),
            # #119 item 5: a quoted value after `spec ` is read as after `spec=`.
            'spec "%s"' % url: (None, url, 1),
            "spec '#4' round 2": (None, 4, 2),
        }
        for text, (project, spec, round_) in cases.items():
            with self.subTest(text=text):
                out = self.ok(args=text)
                prompt = self.by_role(out, "review")[0]["prompt"]
                if project:
                    self.assertIn("TARGET PROJECT: `%s`." % project, prompt)
                else:
                    self.assertIn("git rev-parse --show-toplevel", prompt)
                self.assertEqual((out["result"]["spec"], out["result"]["round"]), (spec, round_))

    def test_an_unquoted_path_followed_by_a_key_word_stops_and_asks_to_quote_it(self):
        # #119 item 3, by the user's ruling (wiki SIM 0014: the workflow doesn't guess at args): "setup round 2" could
        # be the path's own end, so the run stops before any agent rather than split the path.
        for text in ("D:\\reviews\\setup round 2", "C:\\dev\\issue #3", "round 2 D:\\work\\proj spec 4",
                     "D:\\work\\proj spec=4",
                     # #119 review: the keyed form too.
                     "project D:\\reviews\\setup round 2", "project=C:\\dev\\issue #3", "project: D:\\w\\p spec=4"):
            with self.subTest(text=text):
                out = self.run_script(args=text)
                self.assertFalse(out["ok"])
                self.assertIn("may be part of it", out["error"])
                self.assertEqual(out["calls"], [])
        # #119 review round 2: a quoted path with stray text, or a URL, before a key gets its own error, not the ask to
        # quote it; and the forms the errors list state the quoting rule.
        for text, why in (('"D:\\w\\p" banana round 2', "absolute"), ('project="D:\\w\\p" banana round 2', "absolute"),
                          ("https://github.com/o/r/pull/9 round 2", "absolute")):
            with self.subTest(text=text):
                out = self.run_script(args=text)
                self.assertFalse(out["ok"])
                self.assertIn(why, out["error"])
                self.assertNotIn("may be part of it", out["error"])
                self.assertIn("quote", out["error"])
        for text, (project, spec, round_) in {'"D:\\reviews\\setup round 2"': ("D:\\reviews\\setup round 2", None, 1),
                                              '"D:\\reviews\\setup" round 2': ("D:\\reviews\\setup", None, 2),
                                              "round 2 D:\\work\\proj": ("D:\\work\\proj", None, 2)}.items():
            with self.subTest(text=text):
                out = self.ok(args=text)
                self.assertIn("TARGET PROJECT: `%s`." % project, self.by_role(out, "review")[0]["prompt"])
                self.assertEqual((out["result"]["spec"], out["result"]["round"]), (spec, round_))

    def test_no_args_reviews_the_working_directory(self):
        out = self.ok()
        for c in out["calls"]:
            self.assertIn("session's working directory", c["prompt"], c["label"])
        [writer] = self.by_phase(out, "Report")
        self.assertIn("<<<TARGET>>>", writer["prompt"])
        self.assertEqual(out["result"]["target"], "RESOLVED-TARGET")

    def test_bad_args_stop_before_any_agent_or_are_logged(self):
        bad_args = (
            ([1, 2], "array"), ("{project:", "does not parse"), ({"project": 5}, "path string"),
            # Leftover text that is no path is neither guessed at nor reviewed: the error names the forms read.
            ("banana", "round N"), ("for the third round", "round N"),
            ({"project": "some/relative"}, "absolute"), ("project=.", "absolute"),
            # Why: the snapshot quotes the path for git -C, where Bash never expands a ~, so the before snapshot
            # found no repository and the run stopped after an agent (PR #118 review).
            ({"project": "~/work/proj"}, "absolute"), ("project ~/work/proj", "absolute"), ("~", "absolute"),
            # Why: a spec that is no issue number from 1 and no issue URL had every reviewer read issue #0 or a
            # placeholder `repos/<owner>/<repo>/issues/<number>` (PR #118 review, round 2).
            ({"spec": "foo"}, "issue URL"), ({"spec": 0}, "issue URL"), ({"spec": -3}, "issue URL"),
            ({"spec": 1.5}, "issue URL"), ({"spec": True}, "issue URL"), ({"spec": "#0"}, "issue URL"),
            ({"spec": "https://github.com/owner/repo/pull/9"}, "issue URL"),
            ("spec=foo", "issue URL"), ("spec foo", "issue URL"), ("spec 0", "issue URL"), ("#0", "issue URL"),
            ("spec https://github.com/owner/repo/pull/9", "issue URL"),
            ("spec=https://github.com/owner/repo/issues/0", "issue URL"),
            # Why: the association read goes to gh's default host, so an issue on another host was read from the
            # wrong one (#119 item 4, by the user's ruling: github.com only).
            ({"spec": "https://ghe.example.com/owner/repo/issues/9"}, "github.com"),
            ("spec https://ghe.example.com/owner/repo/issues/9", "github.com"),
            ("https://ghe.example.com/owner/repo/issues/9", "github.com"),
            # Why: a round that is no whole number from 1 was only logged, so `round=three` or `round=3, spec=75`
            # ran all 19 agents as a first round (PR #118 review, round 3). Keys are separated by spaces.
            ("round=three", "whole number"), ("round 0", "whole number"), ("round=3,", "whole number"),
            ("round=3, spec=75", "round N"), ({"round": 1.5}, "whole number"), ({"round": "3,"}, "whole number"),
            ({"round": 0}, "whole number"), ({"round": True}, "whole number"), ({"round": "x"}, "whole number"),
        )
        for bad, why in bad_args:
            with self.subTest(args=bad):
                out = self.run_script(args=bad)
                self.assertFalse(out["ok"])
                self.assertIn(why, out["error"])
                self.assertEqual(out["calls"], [])
        out = self.ok(args={"round": "4", "colour": "red"})
        self.assertTrue(any("colour" in line for line in out["logs"]))
        self.assertEqual(out["result"]["round"], 4)


class NoPersonalProjectNameTest(unittest.TestCase):
    def test_no_tracked_text_file_names_one_of_the_users_projects(self):
        # Why: this repo describes the global and user setup and the per-project method in general terms; it never
        # names the user's own projects, this test included. A hit names the file and line, never the name.
        listing = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
        paths = [p.decode("utf-8") for p in listing.split(b"\0") if p]
        paths = [p for p in paths if os.path.isfile(os.path.join(ROOT, p))]
        self.assertTrue(paths)
        hits = []
        for rel in paths:
            with open(os.path.join(ROOT, rel), "rb") as f:
                data = f.read()
            if b"\0" in data:
                continue  # a picture or another binary
            hits += ["%s:%d" % (rel, line) for line in private_name_lines(data.decode("utf-8", "replace"))]
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
