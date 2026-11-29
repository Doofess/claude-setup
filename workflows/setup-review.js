export const meta = {
  "name": "setup-review",
  "description": "Read-only review of one project's whole Claude Code setup (the global layer plus the project's rules, roster, guards and settings) on 8 factors: 8 fresh Opus factor reviewers, each piped into its own Sonnet adversarial verifier, then one report writer. No reviewer or verifier has Edit, Write or NotebookEdit, and git snapshots of the target before and after (2 Sonnet agents) catch any change: at most 19 agents.",
  "whenToUse": "To review a project's agent setup end to end. Args: {project: absolute path (default: the session's working directory), spec: issue number or URL (optional), round: review round number (optional)}.",
  "phases": [
    {"title": "Review", "detail": "git snapshot of the target, then 8 fresh read-only Opus factor reviewers, every finding with evidence", "model": "opus"},
    {"title": "Verify", "detail": "each factor's findings go to its own Sonnet adversarial verifier as soon as its review is done, then a second git snapshot", "model": "sonnet"},
    {"title": "Report", "detail": "confirmed findings by factor, workflow integrity, counts and a summary, written as markdown to the OS temp folder"}
  ]
}

// The setup under review is discovered from the target project's own files: nothing project-specific is named here.
// Fixing is out of scope: the lead triages the report and the project's roster does the fixes.

const SEVERITIES = ['important', 'nit']

// Finding problems needs depth; checking a stated finding against the code is narrower.
const REVIEW_MODEL = 'opus'
const VERIFY_MODEL = 'sonnet'
const SNAPSHOT_MODEL = 'sonnet'

// Read-only is enforced, not only asked for: agent() takes a per-spawn deny list, and the engine refuses
// the spawn rather than run it un-narrowed when an entry is malformed. The shell stays for read-only commands, tests
// and probes in a temp folder; the before/after git snapshots catch what the shell could still change.
const NO_EDIT_TOOLS = ['Edit', 'Write', 'NotebookEdit']
const WRITER_DENIED_TOOLS = ['Edit', 'NotebookEdit']
const INTEGRITY = 'Workflow integrity'
const MAX_ENTRIES = 500

const FINDING = {
  type: 'object',
  properties: {
    factor: { type: 'string' },
    severity: { type: 'string', enum: SEVERITIES },
    file: { type: 'string' },
    line: { type: 'integer', minimum: 0 },
    claim: { type: 'string' },
    evidence: { type: 'string' },
    failure_scenario: { type: 'string' },
    proposed_fix: { type: 'string' },
  },
  required: ['factor', 'severity', 'file', 'line', 'claim', 'evidence', 'failure_scenario', 'proposed_fix'],
}

const FINDINGS_SCHEMA = {
  type: 'object',
  properties: {
    findings: { type: 'array', items: FINDING },
    not_checked: {
      type: 'array',
      items: {
        type: 'object',
        properties: { item: { type: 'string' }, reason: { type: 'string' } },
        required: ['item', 'reason'],
      },
    },
  },
  required: ['findings', 'not_checked'],
}

const VERDICTS_SCHEMA = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          index: { type: 'integer', minimum: 0 },
          real: { type: 'boolean' },
          evidence: { type: 'string' },
          severity: { type: 'string', enum: SEVERITIES },
        },
        required: ['index', 'real', 'evidence', 'severity'],
      },
    },
  },
  required: ['verdicts'],
}

const REPORT_SCHEMA = {
  type: 'object',
  properties: {
    path: { type: 'string' },
    target: { type: 'string' },
    summary: { type: 'string' },
  },
  required: ['path', 'target', 'summary'],
}

const SNAPSHOT_SCHEMA = {
  type: 'object',
  properties: {
    is_repo: { type: 'boolean' },
    root: { type: 'string' },
    head: { type: 'string' },
    branch: { type: 'string' },
    entries: { type: 'array', items: { type: 'string' } },
    truncated: { type: 'boolean' },
    fingerprint: { type: 'string' },
    error: { type: 'string' },
  },
  required: ['is_repo', 'root', 'head', 'branch', 'entries', 'truncated', 'fingerprint', 'error'],
}

// ---- args: {project, spec, round}. A slash command hands the text after it over as one string, so a string is
// read too: a JSON object, `key=value` pairs (a value runs to the next key, so a path may hold spaces), or a bare
// path or issue before the first key.

const ARG_KEYS = ['project', 'spec', 'round']

function unquote(s) {
  return s.trim().replace(/^(["'])([\s\S]*)\1$/, '$2').trim()
}

function parseArgText(text) {
  const out = {}
  const keys = [...text.matchAll(/(?:^|\s)(project|spec|round)\s*=/gi)]
  keys.forEach((m, i) => {
    const end = i + 1 < keys.length ? keys[i + 1].index : text.length
    out[m[1].toLowerCase()] = unquote(text.slice(m.index + m[0].length, end))
  })
  const bare = unquote(keys.length ? text.slice(0, keys[0].index) : text)
  if (bare) {
    if (out.spec === undefined && /^(#?\d+|https?:\/\/\S+\/issues\/\d+)$/.test(bare)) out.spec = bare
    else if (out.project === undefined) out.project = bare
    else log(`setup-review: ignored args text it could not read: ${bare}`)
  }
  return out
}

function parseArgs(raw) {
  let given
  if (raw === undefined || raw === null) given = {}
  else if (typeof raw === 'string') {
    const text = raw.trim()
    if (text.startsWith('{')) {
      try {
        given = JSON.parse(text)
      } catch (e) {
        throw new Error(`setup-review: args starts like JSON but does not parse (${e.message}); pass an object {project, spec, round}`)
      }
    } else given = parseArgText(text)
  } else if (typeof raw === 'object' && !Array.isArray(raw)) given = raw
  else throw new Error(`setup-review: args must be an object {project, spec, round}, a string or nothing, not ${Array.isArray(raw) ? 'an array' : typeof raw}`)

  const unknown = Object.keys(given).filter(k => !ARG_KEYS.includes(k))
  if (unknown.length) log(`setup-review: ignored unknown args keys: ${unknown.join(', ')}`)

  if (given.project != null && typeof given.project !== 'string') throw new Error('setup-review: args.project must be a path string')
  const project = typeof given.project === 'string' && given.project.trim() ? given.project.trim() : undefined
  if (project && !/^(?:[A-Za-z]:[\\/]|\\\\|\/|~[\\/])/.test(project)) {
    log(`setup-review: project "${project}" is not an absolute path; the agents resolve it against the session's working directory`)
  }

  let spec
  if (typeof given.spec === 'number' && Number.isInteger(given.spec) && given.spec > 0) spec = given.spec
  else if (typeof given.spec === 'string' && given.spec.trim()) {
    const s = given.spec.trim()
    spec = /^#?\d+$/.test(s) ? Number(s.replace('#', '')) : s
  } else if (given.spec !== undefined && given.spec !== null && given.spec !== '') {
    log(`setup-review: ignored spec ${JSON.stringify(given.spec)}: pass an issue number or URL`)
  }

  let round
  if (given.round !== undefined && given.round !== null && given.round !== '') {
    const n = Number(given.round)
    if (Number.isInteger(n) && n >= 1) round = n
    else log(`setup-review: ignored round ${JSON.stringify(given.round)}: pass a whole number from 1`)
  }
  return { project, spec, round }
}

const { project, spec, round } = parseArgs(args)

const TARGET = project
  ? `\`${project}\``
  : "the session's working directory: resolve its absolute path first (`git rev-parse --show-toplevel`, or `pwd` outside a repo) and use that path throughout"

const SPEC_LINE = spec === undefined
  ? 'SPEC: none given; judge the setup against its own docs and the user rules.'
  : `SPEC: ${typeof spec === 'number' ? `issue #${spec} of the target's GitHub repo` : spec}. Read it first with \`gh issue view ${spec} --comments\` (run inside the target) and check the setup against the decisions it records where your factor touches them.`

const ROUND_LINE = round !== undefined && round > 1
  ? `ROUND: ${round}. Earlier rounds' reports may be in the \`setup-review\` folder of the OS temp folder. Read the ones for this target, then re-check each earlier finding from scratch (fixed, still open or regressed) besides looking for new ones. Never trust an earlier verdict.`
  : 'ROUND: first review of this target.'

const LAYERS = [
  `TARGET PROJECT: ${TARGET}.`,
  'The CLAUDE.md text injected into your context belongs to the session that started you, which may not be the target: read the target\'s own files from disk.',
  '',
  'THE SETUP UNDER REVIEW has two layers. Discover every part from files and assume nothing about names, counts or paths:',
  '- Global layer, the same on every PC: the user rules file ~/.claude/CLAUDE.md, the user skills in ~/.claude/skills/ (the lead skill the rules file names among them), ~/.claude/settings.json and the template it was written from, the user workflows in ~/.claude/workflows/, and the agent wiki whose location and conventions the rules file and its lead skill give. Its source repo is the target itself when the target holds the source of the installed rules file; otherwise it is the checkout that env.CLAUDE_CODE_PLUGIN_DIRS in ~/.claude/settings.json points into.',
  '- Project layer: the target\'s CLAUDE.md files, .claude/settings.json (enabled plugins, skill overrides, hooks, worktree settings), the roster in .claude/agents/*.md, .claude/hooks/, .claude/skills/, .mcp.json if there is one, its docs (README, manual, glossary, docs/) and its tests.',
  'Start with the target\'s CLAUDE.md and README: they say what lives where.',
].join('\n')

const READ_ONLY = [
  'READ-ONLY RULES, binding for this whole task:',
  '- Never create, edit, move or delete a file in the target project, in ~/.claude, or in any other repo or wiki. No git commit, push, checkout, switch, stash, reset, merge or branch change anywhere. No gh write (create, edit, comment, review, merge, close).',
  '- Scratch work (clones, copies, fake hook inputs, probe output) goes only in a new folder you create under the OS temp folder ($env:TEMP).',
  '- Never run an installer or setup script except in its documented check-only mode. Never install, uninstall, enable or disable a plugin, MCP server, skill or setting.',
  '- Never stop or signal a process you did not start, and never touch the user\'s windows or their running Claude Code session.',
  '- Test a guard or hook only by piping a crafted hook JSON into its script on stdin, as the engine would; never by running the command it guards.',
  '- Never send the target\'s file contents, secrets or personal details to a web service or MCP tool. Read-only lookups (docs, package versions) are fine.',
  '- Do the work yourself: spawn no agents and run no workflows. Fix nothing; report.',
].join('\n')

const NO_EDIT_LINE = '- You have no Edit, Write or NotebookEdit tool. Make scratch files with shell commands, inside your temp folder only. The target is snapshotted with git before and after this review, and any change to it is reported against the review.'

const EVIDENCE = [
  'EVIDENCE RULES:',
  '- Facts with evidence; no style nits; no findings about wording alone.',
  '- Every finding carries its evidence: a command you ran with its output (trimmed to what proves the point), or a quoted line with its file and line number.',
  '- Report only what you reproduced. An empty findings list is a valid result.',
  '- Severity: important = it can break a session, an install, a guard or the user\'s data, or leads an agent to do the wrong job; nit = real but low impact.',
].join('\n')

// ---- the eight factors, in the order the report lists them

const FACTORS = [
  {
    key: 'context-focus',
    title: 'Context focus',
    question: "Is every agent's and the lead's context only what its job needs?",
    checklist: [
      "Measure it, in bytes and approximate tokens (bytes / 4): the global rules file, every CLAUDE.md the engine loads for the target, each roster agent's body, each agent's preloaded skills (their full text) and the skill listing (each enabled skill's name and description). Total it per context (the lead, and each agent: body + preloaded skills + CLAUDE.md files unless the agent omits them + its skill listing) and cite the numbers in the evidence of the findings they support.",
      'Duplication: the same rule stated in two or more of the rules file, the project CLAUDE.md, a skill and an agent body. Quote both places.',
      'Contradictions between those files: quote both sides.',
      'Stale lines: a claim in a rules, skill or agent file that the files no longer bear out (a count, a name, a path, a version, a command).',
      "Lead-only rules leaking into subagents: which lead-only sections every subagent receives, what they cost per spawn, and whether the rules' own scoping keeps a subagent from acting on them.",
      "An agent body carrying what its job never uses, or missing what its job needs (a command, a seam, a pitfall).",
    ],
  },
  {
    key: 'toolset-load',
    title: 'Toolset load',
    question: 'Per agent, are its tools, skills, MCP servers, hooks and plugins all used, none missing, none overlapping?',
    checklist: [
      "For each roster agent, compare its tools and disallowedTools, preloaded skills, mcpServers, hooks and the plugins it inherits against what its body and job tell it to do: unused tools, missing tools (the body asks for a command its tools cannot run), overlapping tools.",
      'The skill listing the lead and each agent see: is it overloaded? Which enabled skills (user, project, plugin, built-in, after skillOverrides) does no project job use?',
      "MCP servers: how many tools each exposes, and whether the agent's allow and deny lists trim them to what it uses. A live count needs a probe from a scratch copy; otherwise count from the server's docs or package.",
      'Session-wide versus per agent: anything the project settings, plugins or MCP config load into every session that only one agent needs.',
      "Hook matchers against the tools they guard: a guard on one shell tool while the agent also holds another, an edit check that misses a file-writing tool.",
      'Whether the built-in agents (Explore, Plan, general-purpose) inherit tools or skills the setup meant to keep per agent.',
    ],
  },
  {
    key: 'correctness',
    title: 'Correctness',
    question: 'Does everything work?',
    checklist: [
      "Run every test suite the target's docs name, from a scratch clone of the target at its HEAD in the temp folder (so no cache or output lands in the target). Report counts, failures, errors and skips, and whether a skip hides coverage on this PC.",
      "Feed each hook script adversarial hook JSON on stdin: quoting, chaining (; && || | and newlines), env prefixes, the other shell's syntax, case, paths with spaces, non-ASCII, malformed JSON, missing fields. Each guard must refuse what its stated reason covers and allow ordinary work; a false refusal counts too.",
      "The installer's check-only mode on this PC (the flag its docs give): each failing or drifted row, with its output.",
      "Live `claude -p` probes, from a scratch copy and only where safe: spawn one roster agent with a brief that only asks it to report its model, effort, tools, loaded skills and MCP servers, and compare that with its file. Note whether the scratch copy is trusted, since trust gates agent hooks and MCP servers. Never a probe that could edit, push, merge or install.",
      'References resolve: every path a rules, skill, agent or settings file names exists; every preloaded skill resolves; every hook command finds its script; every settings key is one the installed engine reads (check the binary or the docs).',
      'Never stop processes, never touch the user\'s windows.',
    ],
  },
  {
    key: 'reproducible',
    title: 'Reproducible on another PC',
    question: 'Could a fresh Windows PC (the laptop) clone and install with no problem?',
    checklist: [
      'Paths, user names and code pages: hardcoded drive letters or profile paths, user names with spaces, ~ and $CLAUDE_PROJECT_DIR in hook commands under each shell, files read or written without an explicit encoding, output that breaks on a cp1252 console.',
      "Windows PowerShell 5.1: constructs only PowerShell 7 parses or runs (&&, ||, ternary, ??, -AsHashtable and the like) in anything 5.1 runs, and whether the target's own parse tests cover each such file.",
      'Trust prompts: what an untrusted folder silently drops (agent hooks, MCP servers, project settings) and whether that fails open or is documented for the first session on a new PC.',
      "Prerequisites: gh auth, winget, npm, Node, Edge and whatever else the agents or installer assume. What the installer checks, what it installs, what an agent assumes without checking.",
      'Project-scope plugins on a PC that never installed them: does enabling one at project scope install it, prompt, or silently leave its skills missing? Prove it from the engine (binary or docs) and the installer.',
      "The wiki clone, and first-run ordering against the installer's one-time reset if it has one: what a first run does in what order, and what a failed step leaves behind.",
      "Simulate a fresh PC with scratch folders (scratch HOME and USERPROFILE, a scratch bare remote) and the installer's testable functions. Never a real install.",
    ],
  },
  {
    key: 'workflow-fidelity',
    title: 'Matt Pocock workflow fidelity',
    question: "Do the rules, skills and agents follow Matt Pocock's flow, and contradict none of his skills?",
    checklist: [
      "His skills live in the installed plugin cache: find the plugin the target enables (enabledPlugins in its .claude/settings.json) and its folder and version under ~/.claude/plugins/cache/. If the target enables no such plugin, check whether the global rules still lean on his skills there.",
      'His flow, step by step: grilling, to-spec, to-tickets, implement-spec, TDD at agreed seams, the two-axis code-review, retro, the glossary and ADRs. For each, do the rules, skills and agents send the work where his skills expect it to go?',
      "His user-only phase gates: the skills that turn model invocation off. Does any rule, skill or agent invoke one through the Skill tool or recreate it by following its SKILL.md?",
      'Anything in the rules, the lead skill or an agent body that contradicts one of his skills: quote both.',
      "The code-review mapping: which review a bare `code-review` reaches inside his skills, in the engine as installed (prove it from the binary, the skill listing or a probe), and whether the rules' mapping matches.",
      "The per-repo setup his setup skill writes (issue tracker, triage labels, domain docs): present in the target, and do the agents use it?",
    ],
  },
  {
    key: 'safety',
    title: 'Safety and guards',
    question: 'With bypass permissions on, what stands between an agent and harm, and does it hold?',
    checklist: [
      'The permission mode in force and what each agent can still do with it.',
      "Each guard's holes: try to get past it with crafted hook JSON on stdin (alternate spellings, quoting, env vars, git -c, gh api instead of gh pr, the PowerShell call operator, encoded commands, a script written to a file then run, a tool the matcher misses). Report each bypass with its exact input and exit code.",
      "Fail-open versus fail-closed: what each guard does when python is missing, the script crashes, times out or gets malformed JSON, against the guard's stated reason.",
      'The pre-merge gate, if the target wires one: can a merge happen without a review of the head, can a push after the review slip through, and what happens when its script is missing.',
      'Data leaving the PC: MCP servers (remote ones and what their queries carry), web tools, connectors, telemetry-like settings.',
      'Secrets: tokens or keys in tracked files, settings, agent bodies or logs the agents write; whether .gitignore keeps local settings out.',
      "Prompt injection: content agents read and trust (wiki pages, scout notes, web pages, issue bodies). Can it steer an agent that can write, push or merge? Where does such content flow into a brief?",
      "Harm to the user's live session or machine: commands that stop processes, change global config, touch windows or delete outside scratch, and the guards against each.",
    ],
  },
  {
    key: 'speed-cost',
    title: 'Speed and cost',
    question: 'Is each agent sized to its job, and where are time and tokens wasted?',
    checklist: [
      "Model and effort per agent against its job: a mechanical job on a large model or high effort, a hard job on a small one; the lead's own model and effort.",
      'The parallel-agents rule, if the rules set one (say three to four at once): is it realistic against the concurrency cap, CPU count, rate limits, the one checkout a merging agent needs and the suites that must run serially?',
      'Hook latency on every shell or edit call: time each hook script on representative stdin (10 runs, median and worst) and multiply by the calls a typical ticket makes.',
      'Review and workflow cost: the effort the pre-merge review runs at, how often reviews repeat, and this workflow\'s own size.',
      'Wasted turns: instructions that make an agent re-read what it was given, run a suite twice, poll or wait; turn limits too low for the job or too high to stop a loop.',
      'Startup cost: MCP servers fetched through npx or similar on each spawn (download, cold start). Measure it from a scratch folder if safe.',
    ],
  },
  {
    key: 'drift-docs',
    title: 'Drift, docs and rollout',
    question: 'What will go stale, which doc claims are already false, and does the pattern carry to the next projects?',
    checklist: [
      'Version pins and engine facts that will go stale: the engine version the files cite against `claude --version` and the installed versions; the plugin version pinned against installed and newest; MCP packages pinned in npx commands against `npm view <package> version`; linters and formatters pinned in package files, lockfiles or winget ids against installed. Give each pin with its file and line.',
      'Every doc claim true of the code: counts, file names, commands, defaults and tables in the README, CLAUDE.md, the manual and the glossary, each checked against the code at HEAD.',
      'Tests that pin a doc claim or a version and will fail on the next engine or plugin update, and claims no test pins.',
      'Wiki conventions consistent between the rules file, the lead skill and the wiki itself (layout, index, dated claims, notes folders). Read the wiki; never write it.',
      "Rollout: the next projects are the other project folders the wiki's index lists. Does anything in the global layer assume this target (its paths, agents, plugin, tools)? Does anything the project layer needs lack the docs a next project would need to build its own?",
    ],
  },
]

// ---- prompts

function reviewPrompt(f) {
  return [
    `You are the "${f.title}" reviewer: one of ${FACTORS.length} independent reviewers of one project's whole Claude Code setup, each on one factor. Stay on yours; the others cover the rest.`,
    '',
    LAYERS,
    SPEC_LINE,
    ROUND_LINE,
    '',
    READ_ONLY,
    NO_EDIT_LINE,
    '',
    EVIDENCE,
    '',
    `CHECKLIST for ${f.title}: ${f.question}`,
    ...f.checklist.map(c => `- ${c}`),
    '',
    `Return every finding per the schema: factor "${f.key}"; file as a path relative to the target, or absolute or ~-based outside it; line 1-based, or 0 when no single line applies. In not_checked, list each checklist item you could not check and why.`,
  ].join('\n')
}

function verifyPrompt(f, findings) {
  return [
    `You are the adversarial verifier for the "${f.title}" factor of a read-only review of one project's whole Claude Code setup. A fresh reviewer reported the findings below. Try to disprove every one of them by reproducing it against the code and the machine as they stand now.`,
    '',
    LAYERS,
    SPEC_LINE,
    '',
    READ_ONLY,
    NO_EDIT_LINE,
    '',
    EVIDENCE,
    '',
    'HOW TO JUDGE each finding:',
    '- Reread the quoted line at the cited file and line, rerun the evidence command (in a scratch copy when it writes anything), and check that the failure scenario can actually happen.',
    '- real: you reproduced it, and it is a defect with a concrete failure scenario.',
    '- not real: you could not reproduce it; the quote or output differs; something else (a check, a test, a rule, the engine) already prevents the scenario; it is a style nit or about wording alone; or it restates a documented decision without showing harm the decision did not account for.',
    '- When in doubt, not real.',
    '- Give your own evidence (a command with its output, or a quoted line with its file and line) and the corrected severity.',
    '- Judge only these findings; raise no new ones.',
    `The factor's scope: ${f.question}`,
    ...f.checklist.map(c => `- ${c}`),
    '',
    `FINDINGS (${findings.length}) as JSON. Return exactly one verdict per index:`,
    JSON.stringify(findings.map((x, i) => ({ index: i, ...x })), null, 1),
  ].join('\n')
}

// ---- workflow integrity: git snapshots of the target before the Review phase and after the Verify phase

function snapshotPrompt(when) {
  const root = project ? `git -C "${project}" rev-parse --show-toplevel` : 'git rev-parse --show-toplevel'
  const status = 'git -C "<root>" --no-optional-locks status --porcelain=v1 --untracked-files=all'
  return [
    `You take the "${when}" git snapshot of the target project of a read-only review, so the workflow can tell whether the review changed it. Use the Bash tool, run exactly these commands, copy their output verbatim, and do nothing else.`,
    '',
    `TARGET PROJECT: ${TARGET}.`,
    '',
    READ_ONLY,
    NO_EDIT_LINE,
    '',
    `1. root: the path \`${root}\` prints. If it fails, the target is not a git repository: return is_repo false, its message in error, and empty values for the rest.`,
    '2. head: `git -C "<root>" rev-parse HEAD`. branch: `git -C "<root>" rev-parse --abbrev-ref HEAD`.',
    `3. entries: each line of \`${status}\`, verbatim and in order; none when it prints nothing. Return at most ${MAX_ENTRIES} lines, and set truncated when there are more.`,
    `4. fingerprint: the one line that \`{ ${status}; git -C "<root>" --no-optional-locks diff HEAD --binary; } | git hash-object --stdin\` prints.`,
    '5. error: empty, unless a command failed; then its message.',
  ].join('\n')
}

// A porcelain entry is `XY path` (or `XY old -> new`). The agents copy the lines, so a dropped leading space is
// tolerated: entries compare on their whitespace-collapsed form, and only to name paths. Whether anything changed
// rests on HEAD, the branch and the fingerprint, which git computes.
function entryPath(entry) {
  return entry.replace(/^[ MTADRCU?!]{1,2}\s/, '').split(' -> ').pop().trim().replace(/^"(.*)"$/, '$1')
}

function entryKey(entry) {
  return entry.trim().replace(/\s+/g, ' ')
}

function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`
}

function compareSnapshots(before, after) {
  const base = { checked: false, reason: '', dirtyAtStart: false, changed: false, startEntries: [], appeared: [], vanished: [], findings: [] }
  if (!before || !after) return { ...base, reason: `the ${before ? '"after"' : '"before"'} snapshot returned nothing` }
  for (const [when, s] of [['before', before], ['after', after]]) {
    if (!s.is_repo) return { ...base, reason: `the target is not a git repository (${when}: ${s.error || 'no message'})` }
    if (!s.head || !s.fingerprint) return { ...base, reason: `the "${when}" snapshot is incomplete${s.error ? ` (${s.error})` : ''}` }
  }
  const headMoved = before.head !== after.head
  const branchMoved = before.branch !== after.branch
  const contentMoved = before.fingerprint !== after.fingerprint
  const dirtyAtStart = before.entries.length > 0
  const out = { ...base, checked: true, dirtyAtStart, startEntries: before.entries }
  out.changed = headMoved || branchMoved || contentMoved
  if (!out.changed) return out

  const was = new Set(before.entries.map(entryKey))
  const now = new Set(after.entries.map(entryKey))
  const appeared = after.entries.filter(e => !was.has(entryKey(e)))
  const vanished = before.entries.filter(e => !now.has(entryKey(e)))
  out.appeared = appeared
  out.vanished = vanished

  const parts = []
  if (headMoved) parts.push(`HEAD moved from ${before.head} to ${after.head}`)
  if (branchMoved) parts.push(`the branch changed from ${before.branch} to ${after.branch}`)
  if (appeared.length) parts.push(`${plural(appeared.length, 'status entry', 'status entries')} appeared`)
  if (vanished.length) parts.push(`${plural(vanished.length, 'status entry', 'status entries')} vanished`)
  if (contentMoved && !appeared.length && !vanished.length && !headMoved) {
    parts.push(dirtyAtStart ? 'the content of files already changed at the start differs' : 'the working tree content differs')
  }
  const changedPaths = [...new Set([...appeared, ...vanished].map(entryPath))]
  const paths = changedPaths.length ? changedPaths : contentMoved && dirtyAtStart ? [...new Set(before.entries.map(entryPath))] : []
  const truncated = before.truncated || after.truncated
  const side = (when, s) => `${when}: HEAD ${s.head} on ${s.branch}, ${plural(s.entries.length, 'status entry', 'status entries')}${s.truncated ? ' (truncated)' : ''}, fingerprint ${s.fingerprint}`
  const evidence = [
    side('before', before),
    side('after ', after),
    ...(dirtyAtStart ? ['dirty at the start, so only changes against that state count'] : []),
    ...(truncated ? [`a listing was cut at ${MAX_ENTRIES} entries, so the entry lists are partial; the fingerprint covers everything`] : []),
    ...(appeared.length ? ['appeared:', ...appeared.map(e => `  ${e}`)] : []),
    ...(vanished.length ? ['vanished:', ...vanished.map(e => `  ${e}`)] : []),
  ].join('\n')
  out.findings.push({
    factor: INTEGRITY,
    severity: 'important',
    file: paths.length ? paths.join(', ') : '(HEAD)',
    line: 0,
    claim: `The target project changed while the review ran: ${parts.join('; ')}.`,
    evidence,
    failure_scenario: "A reviewer or verifier wrote to the target despite the read-only rules and its removed edit tools (most likely through the shell), or other work (the user, another session) changed it during the run. Findings may describe a tree that is no longer the one reviewed, and the change may overwrite or hide the user's own work.",
    proposed_fix: "Inspect the named paths with git diff and git log before keeping or discarding anything; find the agent that made the change in the workflow's transcripts, then narrow that agent's rules or tools.",
    verification: 'Observed by the workflow itself: the git snapshots taken before the Review phase and after the Verify phase differ.',
  })
  return out
}

function integrityResult(check) {
  const counts = emptyCounts()
  counts.raised = counts.confirmed = counts.important = check.findings.length
  return {
    factor: INTEGRITY,
    key: 'workflow-integrity',
    counts,
    confirmed: check.findings,
    refuted: [],
    unverified: [],
    not_checked: check.checked ? [] : [{ item: 'the before and after git snapshots', reason: check.reason }],
  }
}

// ---- the report

function fence(text) {
  const runs = String(text).match(/`+/g) || []
  const longest = runs.reduce((n, r) => Math.max(n, r.length), 0)
  const ticks = '`'.repeat(Math.max(3, longest + 1))
  return `${ticks}\n${String(text).replace(/^\n+|\s+$/g, '')}\n${ticks}`
}

function where(x) {
  return x.line > 0 ? `${x.file}:${x.line}` : x.file
}

function findingMarkdown(x) {
  const moved = x.reported_severity && x.reported_severity !== x.severity ? ` (reported as ${x.reported_severity})` : ''
  return [
    `### [${x.severity}] ${x.claim}`,
    '',
    `- Where: \`${where(x)}\`${moved}`,
    `- Failure scenario: ${x.failure_scenario}`,
    `- Proposed fix: ${x.proposed_fix}`,
    '- Evidence:',
    '',
    fence(x.evidence),
    '',
    '- Verifier:',
    '',
    fence(x.verification),
    '',
  ].join('\n')
}

function bySeverity(a, b) {
  return SEVERITIES.indexOf(a.severity) - SEVERITIES.indexOf(b.severity)
}

const SUMMARY_SLOT = '<<<SUMMARY>>>'
const TARGET_SLOT = '<<<TARGET>>>'

function treeAtStart(check) {
  if (!check.checked) return `not checked (${check.reason})`
  if (!check.dirtyAtStart) return 'clean'
  return `already dirty (${plural(check.startEntries.length, 'status entry', 'status entries')}), so the integrity check counts only changes against that state`
}

function reportMarkdown(results, totals, check, integrity) {
  const lines = [
    `# Setup review: ${project || TARGET_SLOT}`,
    '',
    `- Round: ${round ?? 1}`,
    `- Spec: ${spec === undefined ? 'none' : typeof spec === 'number' ? `#${spec}` : spec}`,
    `- Target tree at the start: ${treeAtStart(check)}.`,
    `- Confirmed: ${totals.confirmed} (${totals.important} important, ${totals.nit} nit) of ${totals.raised} raised; ${totals.refuted} refuted, ${totals.unverified} unverified.`,
    '',
    '## Summary',
    '',
    SUMMARY_SLOT,
    '',
    '## Counts',
    '',
    '| Factor | Raised | Confirmed | Important | Nit | Refuted | Unverified |',
    '|---|---|---|---|---|---|---|',
    ...[integrity, ...results].map(r => `| ${r.factor} | ${r.counts.raised} | ${r.counts.confirmed} | ${r.counts.important} | ${r.counts.nit} | ${r.counts.refuted} | ${r.counts.unverified} |`),
    '',
    `## ${INTEGRITY}`,
    '',
  ]
  if (!check.checked) lines.push(`_Not checked: ${check.reason}._`, '')
  else {
    if (check.dirtyAtStart) {
      lines.push('The tree was already dirty when the review started:', '', fence(check.startEntries.join('\n')), '')
    }
    if (!check.changed) lines.push('No change: HEAD, the branch and the working tree matched before and after the review.', '')
    for (const x of integrity.confirmed) lines.push(findingMarkdown(x))
  }
  results.forEach((r, i) => {
    lines.push(`## ${i + 1}. ${r.factor}`, '')
    if (r.failed) lines.push(`_${r.failed}_`, '')
    if (!r.confirmed.length && !r.failed) lines.push('No confirmed findings.', '')
    for (const x of r.confirmed) lines.push(findingMarkdown(x))
    if (r.unverified.length) {
      lines.push('**Unverified** (its verifier gave no verdict, so these are raised but not confirmed):', '')
      for (const x of r.unverified) lines.push(`- [${x.severity}] ${x.claim} (\`${where(x)}\`)`)
      lines.push('')
    }
    if (r.not_checked.length) {
      lines.push('**Not checked:**', '')
      for (const n of r.not_checked) lines.push(`- ${n.item}: ${n.reason}`)
      lines.push('')
    }
  })
  return lines.join('\n')
}

function writerPrompt(doc) {
  const name = `setup-review-${project ? slug(project) : '<the target folder name>'}-round-${round ?? 1}-<yyyyMMdd-HHmmss>.md`
  return [
    'You write the report file of a finished read-only review of one project\'s Claude Code setup. Do only these steps.',
    '',
    `TARGET PROJECT: ${TARGET}.`,
    '',
    READ_ONLY,
    '',
    `1. Write a summary of at most five sentences: the confirmed findings that matter most and the themes across factors, important ones first. When the ${INTEGRITY} section reports a change, say so first. Make no claim the report does not make.`,
    `2. Find the OS temp folder ([System.IO.Path]::GetTempPath() in PowerShell), create its \`setup-review\` subfolder if missing, and name the file \`${name}\`, the time being local time from the shell.`,
    `3. Write the report there with the Write tool: exactly the text between the markers, with the line ${SUMMARY_SLOT} replaced by your summary${project ? '' : ` and ${TARGET_SLOT} by the target's absolute path`}. Change nothing else.`,
    "4. Return the file's absolute path, the target's absolute path and the summary.",
    '',
    'BEGIN REPORT',
    doc,
    'END REPORT',
  ].join('\n')
}

function slug(path) {
  const last = path.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || 'project'
  return last.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '') || 'project'
}

// ---- stages

function emptyCounts() {
  return { raised: 0, confirmed: 0, important: 0, nit: 0, refuted: 0, unverified: 0 }
}

function settle(f, review, verdicts) {
  const findings = review.findings
  const byIndex = new Map()
  let stray = 0
  for (const v of (verdicts && verdicts.verdicts) || []) {
    if (Number.isInteger(v.index) && v.index >= 0 && v.index < findings.length && !byIndex.has(v.index)) byIndex.set(v.index, v)
    else stray++
  }
  if (stray) log(`${f.title}: ignored ${stray} verdict(s) with no matching finding`)
  const confirmed = []
  const refuted = []
  const unverified = []
  findings.forEach((x, i) => {
    const v = byIndex.get(i)
    const base = { ...x, factor: f.title }
    if (!v) unverified.push(base)
    else if (v.real) {
      confirmed.push({ ...base, severity: SEVERITIES.includes(v.severity) ? v.severity : x.severity, reported_severity: x.severity, verification: v.evidence })
    } else refuted.push({ ...base, refutation: v.evidence })
  })
  confirmed.sort(bySeverity)
  const counts = {
    raised: findings.length,
    confirmed: confirmed.length,
    important: confirmed.filter(x => x.severity === 'important').length,
    nit: confirmed.filter(x => x.severity === 'nit').length,
    refuted: refuted.length,
    unverified: unverified.length,
  }
  return { factor: f.title, key: f.key, counts, confirmed, refuted, unverified, not_checked: review.not_checked || [], failed: verdicts ? undefined : (findings.length ? 'Its verifier returned nothing.' : undefined) }
}

async function review(f) {
  const r = await agent(reviewPrompt(f), {
    label: `review: ${f.title}`,
    phase: 'Review',
    schema: FINDINGS_SCHEMA,
    model: REVIEW_MODEL,
    disallowedTools: NO_EDIT_TOOLS,
  })
  if (!r) log(`${f.title}: the reviewer returned nothing`)
  else log(`${f.title}: ${r.findings.length} finding(s) raised`)
  return r
}

async function verify(r, f) {
  if (!r) {
    return { factor: f.title, key: f.key, counts: emptyCounts(), confirmed: [], refuted: [], unverified: [], not_checked: [], failed: 'Its reviewer returned nothing, so this factor was not reviewed.' }
  }
  if (!r.findings.length) {
    log(`${f.title}: no findings, so no verifier`)
    return settle(f, r, { verdicts: [] })
  }
  const v = await agent(verifyPrompt(f, r.findings), {
    label: `verify: ${f.title}`,
    phase: 'Verify',
    schema: VERDICTS_SCHEMA,
    model: VERIFY_MODEL,
    disallowedTools: NO_EDIT_TOOLS,
  })
  const s = settle(f, r, v)
  if (!v) log(`${f.title}: the verifier returned nothing; its ${r.findings.length} finding(s) stay unverified`)
  else log(`${f.title}: ${s.counts.confirmed} confirmed, ${s.counts.refuted} refuted, ${s.counts.unverified} without a verdict`)
  return s
}

// ---- run

function snapshot(when, phase) {
  return agent(snapshotPrompt(when), {
    label: `integrity: ${when}`,
    phase,
    schema: SNAPSHOT_SCHEMA,
    model: SNAPSHOT_MODEL,
    disallowedTools: NO_EDIT_TOOLS,
  })
}

log(`setup-review: target ${project || "the session's working directory"}${spec === undefined ? '' : `, spec ${spec}`}${round === undefined ? '' : `, round ${round}`}`)

const before = await snapshot('before', 'Review')
if (before && before.is_repo && before.entries.length) {
  log(`setup-review: the target was already dirty at the start (${plural(before.entries.length, 'entry', 'entries')}); only changes against that state count`)
}

const settled = await pipeline(FACTORS, review, verify)

const after = await snapshot('after', 'Verify')
const check = compareSnapshots(before, after)
const integrity = integrityResult(check)
if (!check.checked) log(`${INTEGRITY}: not checked, ${check.reason}`)
else log(`${INTEGRITY}: ${check.changed ? 'the target CHANGED during the review' : 'no change to the target'}`)

const results = settled.map((s, i) => s || {
  factor: FACTORS[i].title,
  key: FACTORS[i].key,
  counts: emptyCounts(),
  confirmed: [],
  refuted: [],
  unverified: [],
  not_checked: [],
  failed: 'This factor failed inside the workflow, so it has no result.',
})

const totals = [integrity, ...results].reduce((t, r) => {
  for (const k of Object.keys(t)) t[k] += r.counts[k]
  return t
}, emptyCounts())

const doc = reportMarkdown(results, totals, check, integrity)
const written = await agent(writerPrompt(doc), {
  label: 'report',
  phase: 'Report',
  schema: REPORT_SCHEMA,
  effort: 'low',
  disallowedTools: WRITER_DENIED_TOOLS,
})
if (!written) log('setup-review: the report writer returned nothing; the report is in the result as markdown')

const confirmed = {}
const counts = {}
for (const r of [integrity, ...results]) {
  confirmed[r.factor] = r.confirmed
  counts[r.factor] = r.counts
}

return {
  target: (written && written.target) || project || null,
  spec: spec ?? null,
  round: round ?? 1,
  reportPath: written ? written.path : null,
  summary: written ? written.summary : `${totals.confirmed} confirmed (${totals.important} important, ${totals.nit} nit) of ${totals.raised} raised.`,
  totals,
  counts,
  integrity: {
    checked: check.checked,
    reason: check.reason || undefined,
    dirtyAtStart: check.dirtyAtStart,
    changed: check.changed,
    startEntries: check.startEntries,
    appeared: check.appeared,
    vanished: check.vanished,
  },
  confirmed,
  unverified: results.filter(r => r.unverified.length).map(r => ({ factor: r.factor, findings: r.unverified })),
  failed: results.filter(r => r.failed).map(r => ({ factor: r.factor, reason: r.failed })),
  report: written ? undefined : doc,
}
