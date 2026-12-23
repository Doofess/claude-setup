import ast
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import zipfile

if sys.platform == "win32":
    import winreg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def setUpModule():
    # Why here and not by a SkipTest on import: every module must import by its dotted name and each id the runner lists
    # must load, on every system (test_runner).
    if sys.platform != "win32":
        raise unittest.SkipTest("install.ps1 runs on Windows alone: its tests need PowerShell and the registry there")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


# The start of install.ps1's install block (steps 1 on, all skipped by -Check), in read()'s newlines: -Project's
# backup opens an `if (-not $Check) {` of its own above it.
INSTALL_BLOCK = "if (-not $Check) {\n  # 1. Backup"

# The keys the retired one-time reset (#452) wrote to ~/.claude/claude-setup-state.json, as this PC's state file holds
# them: a finished reset's id, and the step record an earlier, failed run left beside it.
RESET_KEYS = {"cleanSlate": "2026-11-28",
              "cleanSlateSteps": {"plugins": "2026-11-28", "marketplaces": "2026-11-28", "kotlin": "2026-11-28"}}


class TerminalFolderTest(unittest.TestCase):
    def test_terminal_holds_only_what_an_install_still_reads(self):
        # #418 (spec #409): no font is set, so profile.json (Windows Terminal's font) and vscode.json (VS Code's font and
        # contrast) went; vscode-retired.json stays for the colours an install still takes back.
        self.assertEqual(sorted(os.listdir(os.path.join(ROOT, "terminal"))), ["README.md", "vscode-retired.json"])


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.settings = json.loads(read("settings.json"))

    def test_the_template_sets_no_theme(self):
        # #324: the PC's theme is its own pick; #337: the install maps none, it only moves the retired themes.
        self.assertNotIn("theme", self.settings)


class InstallerTest(unittest.TestCase):
    def test_each_plugin_command_names_its_scope_and_only_matts_step_enables_one(self):
        # The plugin commands the installer runs, each with --scope, since without it the CLI would pick a project's scope
        # when run inside a repo that has one. -Project installs a clone's at project scope; the one-time reset, which
        # uninstalled user-scope plugins and removed marketplaces, went with #452. Spec #182 (2026-12-04) adds the designer plugins: Install-DesignerPlugins
        # alone installs, uninstalls and turns off those, each at user scope (DesignerPluginsTest). Spec #285 (C25, C28):
        # Install-UserPlugin alone turns a plugin on, Matt Pocock's at user scope, and uninstalls his project-scope
        # installs (MattPluginTest). Install-LeadPlugin installs a lead settings file's plugins at user scope and turns
        # off there each one on there, on every run (LeadProjectTest). None updates one since #418, which took out the
        # mod's install and update (#336).
        text = read("install.ps1")
        flat = text.replace("\r\n", "\n")

        def function(intro, name):
            start = flat.index(intro)
            return start, flat.index("\n}\n", flat.index("function %s(" % name, start))
        l0, l1 = function("# Installs plugin $id, which a lead settings file turns on", "Install-LeadPlugin")
        d0, d1 = function("# Installs the designer plugins $ids at user scope", "Install-DesignerPlugins")
        m0, m1 = function("# Installs plugin $id at user scope and turns it on there", "Install-UserPlugin")
        self.assertLess(l1, d0)
        designer, matt, lead = flat[d0:d1], flat[m0:m1], flat[l0:l1]
        rest = flat[:l0] + flat[l1:d0] + flat[d1:m0] + flat[m1:]
        rest = rest[rest.index("\n#>\n"):]   # past the help text
        code = "\n".join(l for l in rest.splitlines() if not l.lstrip().startswith("#"))
        self.assertNotRegex(flat, r"plugin (marketplace )?update\b|'plugin', ('marketplace', )?'update'")
        self.assertNotRegex(code, r"claude plugin (disable|enable)\b|'plugin', '(disable|enable)'")
        runs = re.findall(r"& \$run @\('plugin', ([^)]*)\)", designer)
        self.assertEqual(sorted({a.split(", ")[0].strip("'") for a in runs}), ["disable", "install", "marketplace", "uninstall"])
        for args in runs:
            if not args.startswith("'marketplace'"):
                self.assertTrue(args.endswith("'--scope', 'user'"), args)
        runs = re.findall(r"& \$run @\('plugin', ([^)]*)\)", matt)
        self.assertEqual(sorted(runs), ["'enable', $id, '--scope', 'user'", "'install', $id, '--scope', 'user'",
                                        "'marketplace', 'add', $source, '--scope', 'user'",
                                        "'uninstall', $id, '--scope', 'project'"])
        runs = re.findall(r"& \$run @\('plugin', ([^)]*)\)", lead)
        self.assertEqual(sorted(runs), ["'disable', $id, '--scope', 'user'", "'install', $id, '--scope', 'user'",
                                        "'marketplace', 'add', $source, '--scope', 'user'"])
        lines = text.splitlines()
        # Every plugin command runs through a $claude scriptblock: the JSON lists through Invoke-Git, which reads them as
        # UTF-8 whatever the console's code page (#115).
        self.assertEqual(re.findall(r"& claude plugin (\w+)", text), [])
        run = set(re.findall(r"& \$claude plugin ((?:marketplace )?\w+)", text))
        lists = {m.replace("', '", " ") for m in re.findall(r"Invoke-Git \$claude @\('plugin', '((?:marketplace', ')?\w+)', '--json'\)", text)}
        self.assertEqual(sorted(run), ["install", "marketplace add"])
        self.assertEqual(sorted(lists), ["list", "marketplace list"])
        [install] = [l for l in lines if re.search(r"& \$claude plugin install ", l)]
        self.assertIn("& $claude plugin install $id --scope project 2>&1", install)
        [add] = [l for l in lines if re.search(r"& \$claude plugin marketplace add ", l)]
        self.assertIn("& $claude plugin marketplace add $source --scope user 2>&1", add)

    def test_every_run_turns_matt_on_at_user_scope_and_the_check_only_reads_it(self):
        # Spec #285 (C25, C28): the full run, never -Project, installs Matt Pocock's plugin at user scope and turns it
        # on there; the template never does (TemplatePolicyTest), so the merge keeps the designer plugins' off switches.
        text = read("install.ps1")
        self.assertIn("$mattPlugin = '%s'" % MATT, text)
        self.assertIn("$mattMarketplace = 'claude-plugins-official'", text)
        self.assertIn("$mattMarketplaceSource = 'anthropics/claude-plugins-official'", text)
        start, tail_at = text.index(INSTALL_BLOCK), text.index("Write-Step 'Same experience'")
        block, tail = text[start:tail_at], text[tail_at:]
        call = "Install-UserPlugin $mattPlugin $mattMarketplace $mattMarketplaceSource $knownMarketplaces $settingsPath (Join-Path $claudeDir 'plugins')"
        self.assertEqual(re.findall(r"(?m)^\s*\$\w+ = (Install-UserPlugin \$matt.*)$", text), [call])
        self.assertLess(block.index("Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $current)"), block.index(call))
        self.assertNotIn("Install-ProjectPlugin", block)   # -Project's alone now
        self.assertNotIn("Install-UserPlugin", tail)   # -Check only reads
        self.assertIn("$sameRows += Get-UserPluginRow (Get-UserPluginState $mattPlugin $settingsPath) $mattPlugin 'Matt Pocock plugin'", tail)

    def test_no_run_does_anything_for_better_tui_its_font_or_the_terminal_fonts(self):
        # #418 (spec #409, the owner's Q27 and Q29): the owner uses better-tui as any user does, so no step installs or
        # updates it, installs a Nerd Font, or sets Windows Terminal's or VS Code's font, cell height or contrast; since
        # #452 no step names it at all (the one-time reset named it to keep it). The plugin dirs cleanup stays (#336).
        text = read("install.ps1")
        for gone in ("$tuiPlugin", "$tuiMarketplace", "Doofess/claude-setup", "-Update", "$nerdFontId",
                     "JetBrainsMonoNerdFont", "winget install --id $nerd", "Set-TerminalFont", "Get-NerdFontFiles",
                     "Get-FaceFiles", "Get-PrimaryFace", "Get-OverridesRow", "terminal\\profile.json", "terminal\\vscode.json",
                     "Set-VsCodeTerminal", "minimumContrastRatio", "fontFamily", "Write-Step 'Nerd Font'"):
            self.assertNotIn(gone, text)
        block = text[text.index(INSTALL_BLOCK):text.index("Write-Step 'Same experience'")]
        self.assertIn("Remove-ClonePluginDirs $current $repo", block)
        self.assertEqual(text.count("'better-tui@rotemgrinhut'"), 0)
        # The plugin dirs are no longer the check's: the folder row and its validate are gone.
        self.assertNotIn("CLAUDE_CODE_PLUGIN_DIRS", text[text.index("Write-Step 'Same experience'"):])
        self.assertNotIn("plugin validate", text)

    # #418: the -Check rows of what the installer no longer does (CheckModeTest runs -Check -Json without them).
    DROPPED_ROWS = ("better-tui plugin", "Nerd Font file", "Terminal font face", "Terminal cellHeight",
                    "Terminal profile overrides", "VS Code terminal", "Claude Code theme")

    def test_keep_font_and_skip_font_are_taken_and_do_nothing(self):
        # #418, as -KeepScheme since #324: still in param(), so an older command line runs, and named nowhere else, so
        # they change nothing and are never recorded.
        text = read("install.ps1")
        for flag in ("KeepFont", "SkipFont", "KeepScheme"):
            self.assertRegex(text, r"(?m)^param\(.*\[switch\]\$%s\b" % flag)
            self.assertEqual(re.findall(r"\$%s\b" % flag, text), ["$" + flag])

    def test_project_runs_only_the_named_clones_plugins_and_their_rows(self):
        # -Project <path> (the user's decision, 2026-11-30): the per-clone plugin step for any clone, alone; under -Check
        # it only reads (ProjectSwitchTest runs Invoke-ProjectPlugins against a fake CLI).
        text = read("install.ps1")
        self.assertRegex(text, r"(?m)^param\(.*\[string\]\$Project\b.*\)$")
        self.assertIn(".PARAMETER Project", text)
        start, main = text.index("if ($Project) {"), text.index(INSTALL_BLOCK)
        self.assertLess(start, main)
        branch = text[start:main]
        self.assertIn("$projectDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Project)", branch)
        # A lead file's plugins go to user scope from a folder in no clone (Install-UserPlugin's), and Matt Pocock's
        # plugin, on at user scope from the PC's own run (#291), is never installed here (LeadProjectTest).
        self.assertEqual(re.findall(r"(?m)^\s*\$\w+ = Invoke-ProjectPlugins (.*)$", branch),
                         [("$projectDir -knownPath $knownMarketplaces -DryRun:$Check -userSettingsFile $settingsPath "
                           "-runDir (Join-Path $claudeDir 'plugins') -userLevel @($mattPlugin) "
                           "-recorded @(Get-StateValue $stateFile 'leadPlugins' | Where-Object { $_ })")])
        # The lead-file plugins it handled go to the state file's leadPlugins, outside -Check alone (LeadProjectTest).
        self.assertRegex(branch, r"(?m)^\s*if \(-not \$Check\) \{[^\n]*\n\s*try \{ \[void\]\(Update-LeadPluginRecord "
                                 r"\$stateFile @\(\$projectRun\.LeadPlugins\) \$settingsPath\) \}")
        self.assertEqual(branch.count("Update-LeadPluginRecord $"), 1)
        # Nothing of the PC's run follows; the clone's shared-memory rows (#143) join its plugin rows.
        self.assertIn("$projectRows = @($projectRun.Rows)", branch)
        self.assertRegex(branch, r"(?m)^\s*exit \(Complete-Check \$projectRows ")
        self.assertNotRegex(branch, r"Install-ProjectPlugin\b")
        self.assertIn("exit (Complete-Check $sameRows ", text[text.index("Write-Step 'Same experience'"):])
        # Adding a marketplace and installing rewrite ~/.claude's plugin records, so a run that can install backs up first,
        # with step 1's own backup (ClaudeConfigBackupTest); -Check writes nothing, not even a backup folder.
        backup = "Backup-ClaudeConfig $claudeDir $claudeJson $backup"
        self.assertRegex(branch, r"(?m)^\s*if \(-not \$Check\) \{[^\n]*\n[^\n]*\n\s*%s\n\s*\}$" % re.escape(backup))
        self.assertLess(branch.index(backup), branch.index("Invoke-ProjectPlugins"))
        step1 = text[main:text.index("# 2. No reset step")]
        self.assertEqual(re.findall(r"(?m)^\s*Backup-ClaudeConfig .*$", step1), ["  " + backup])
        self.assertEqual(text.count("Copy-Item -LiteralPath $claudeJson"), 1)   # one backup code, in the function

    def test_json_files_are_read_as_utf8(self):
        # Windows PowerShell 5.1's Get-Content reads a BOM-less file in the ANSI code page, so on a PC whose code
        # page is 1252 (not 65001, as on this one) a non-ASCII value in settings.json is garbled and written back.
        text = read("install.ps1")
        self.assertNotRegex(text, r"Get-Content [^\n|]*-Raw")
        self.assertIn("[IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)", text)

    def test_installer_names_the_checks_and_switches(self):
        text = read("install.ps1")
        for needle in ("Same experience", "Matt Pocock plugin", "-Check", "-Json"):
            self.assertIn(needle, text)
        # #324: no colour scheme to set or check, and no status bar to run.
        for gone in ("Write-Step 'Terminal scheme'", "Add-SameRow 'Terminal colour scheme'", "Write-Step 'Status bar check'"):
            self.assertNotIn(gone, text)

    def test_installer_copies_no_theme_and_the_repo_has_none(self):
        # #324: the repo's own themes/ is gone and nothing is copied into ~/.claude/themes; step 7 deletes the clear.json
        # copy there. #418 took out the theme row (InstallerTest.DROPPED_ROWS).
        text = read("install.ps1")
        self.assertNotIn("Join-Path $repo 'themes", text)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "themes")))

    def test_there_is_no_launcher_and_nothing_of_the_installer_names_one(self):
        # #338 (spec #334, Q112): the owner clones or pulls and has Claude Code run install.ps1, or runs it with
        # PowerShell; the shell matrix runs install.ps1 itself in each shell.
        launchers = ("install.cmd", "install.sh")
        for name in launchers:
            self.assertFalse(os.path.exists(os.path.join(ROOT, name)), name)
        owned = ["install.ps1", "shell_matrix.py", "settings.json", "ruff.toml",
                 os.path.join("tests", "test_shell_matrix.py")]
        owned += [os.path.join("terminal", f) for f in os.listdir(os.path.join(ROOT, "terminal"))]
        for path in owned:
            text = read(path)
            for name in launchers:
                self.assertNotIn(name, text, path)

    def test_installer_copies_the_global_rules_file_and_no_agents_or_presets(self):
        text = read("install.ps1")
        # agents/ held the designer's two agent files from #190 to #290, which moved them into the designer plugin; #292
        # stopped installing any agent file at user level, so the installer reads no agents/ of the repo's.
        for gone in ("mcp-presets", os.path.join("plugins", "photo-edit"), "mcp_off.py", "chrome_off.py"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, gone)), gone)
        # The root has no .claude-plugin: its marketplace left with better-tui for Doofess/better-tui (#491, spec #480),
        # so the repo itself is neither a plugin nor a marketplace. plugins/ is back since spec #285 for the plugins only
        # a launcher loads, by --plugin-dir (the lead's, the designer's): it holds no marketplace, so neither can be
        # installed as a plugin.
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".claude-plugin")))
        for dirpath, _, files in os.walk(os.path.join(ROOT, "plugins")):
            self.assertNotIn("marketplace.json", files, dirpath)
        # From global/, only the rules file: the rest of the folder (if any) is not the installer's.
        self.assertEqual(re.findall(r"Join-Path \$repo 'global[^']*'", text), ["Join-Path $repo 'global\\CLAUDE.md'"])
        self.assertEqual(re.findall(r"Join-Path \$repo 'agents[^']*'", text), [])
        # From plugins/ in the working tree, only the lead plugin's pre-merge-review, copied to user level until its
        # retirement ticket (UserSkillsBase): the two plugins the launchers load come from main (PluginCopiesBase). The
        # lead plugin's lock script is run, never copied: the run takes the machine-wide lock with it (LockedRunBase),
        # which a first run's PC has no plugin copy of yet.
        self.assertEqual(sorted(re.findall(r"Join-Path \$repo 'plugins[^']*'", text)), [
            "Join-Path $repo 'plugins\\lead\\scripts\\machine_lock.py'",
            "Join-Path $repo 'plugins\\lead\\skills\\pre-merge-review'"])
        for flag in ("SkipPlugins", "SkipLsp", "SkipKotlinLsp"):
            self.assertNotIn(flag, text)

    NEW_ROWS = ("Terminal default profile", "Git Bash profile", "PowerShell 7", "Windows PowerShell policy",
                "PowerShell profiles")

    def test_same_experience_has_the_shell_rows(self):
        lines = [l for l in read("install.ps1").splitlines() if l.startswith("Add-SameRow ")]
        for name in self.NEW_ROWS:
            self.assertTrue(any(l.startswith("Add-SameRow '%s' " % name) for l in lines), name)

    def test_same_experience_rows_never_write(self):
        text = read("install.ps1")
        tail = text[text.index("Write-Step 'Same experience'"):]
        for fn in ("Set-WindowsPowerShellPolicy", "Set-TerminalDefaultProfile", "Add-GitBashProfile"):
            calls = [l for l in tail.splitlines() if re.search(r"(?<![\w-])%s(?![\w-])" % fn, l)]
            for l in calls:
                self.assertIn("-DryRun", l, l)
        # The global layer's rows read only: the writers have no dry run, so they never appear after the install block;
        # nor does the VS Code colour take-back, which has no row since #418.
        for fn in ("Install-GlobalRules", "Update-Wiki", "Set-RepoIdentity", "Set-WikiIdentity", "Install-Workflows",
                   "Remove-VsCodeRetiredColours", "Clear-RetiredModSettings"):
            self.assertNotRegex(tail, r"(?<![\w-])%s(?![\w-])" % fn)
        self.assertIn("Get-GlobalRulesState $rulesSource $rulesPath", tail)
        self.assertIn("Get-WikiState $wikiDir $wikiGit", tail)
        self.assertIn("$repoIdRow = Get-CommitIdentityRow $repo { & git @args } (Get-RepoIdentityFix $repo)", tail)
        self.assertIn("$wikiIdRow = Get-CommitIdentityRow $wikiDir $wikiGit", tail)
        self.assertIn("Get-WorkflowsState $workflowsSource $workflowsDir", tail)

    def test_the_saved_workflows_are_copied_on_every_run_from_workflows(self):
        # Claude Code 2.1.332 loads user-level saved workflows from ~/.claude/workflows/*.js.
        text = read("install.ps1")
        self.assertIn("$workflowsSource = Join-Path $repo 'workflows'", text)
        self.assertIn("$workflowsDir = Join-Path $claudeDir 'workflows'", text)
        block = text[text.index(INSTALL_BLOCK):text.index("Write-Step 'Same experience'")]
        self.assertEqual(re.findall(r"(?m)^\s*\$\w+ = @\(Install-Workflows (.*)\)$", block), ["$workflowsSource $workflowsDir"])
        row = next(l for l in text.splitlines() if l.startswith("Add-SameRow 'Saved workflows' "))
        self.assertIn("$workflowsRow.Actual $workflowsRow.Ok", row)

    def test_the_global_layer_has_its_rows(self):
        lines = [l for l in read("install.ps1").splitlines() if l.startswith("Add-SameRow ")]
        for name in ("Global rules file", "Saved workflows", "agent-wiki", "Repo commit identity", "Wiki commit identity",
                     "Pre-merge gate"):
            self.assertEqual(len([l for l in lines if l.startswith("Add-SameRow '%s' " % name)]), 1, name)
        wiki = next(l for l in lines if l.startswith("Add-SameRow 'agent-wiki' "))
        self.assertIn("$wikiRow.Actual $wikiRow.Ok $wikiRow.Kept", wiki)   # local work reads kept, and behind under -Check
        self.assertIn("$wikiRow = Get-WikiRow $wiki $wikiLocalWork ([bool]$Check)", read("install.ps1"))
        gate = next(l for l in lines if l.startswith("Add-SameRow 'Pre-merge gate' "))
        self.assertIn("$gateOk", gate)
        self.assertIn("$gate = Join-Path $claudeDir 'skills\\pre-merge-review\\gate.py'", read("install.ps1"))

    def test_the_settings_merge_takes_back_dropped_skill_overrides_and_records_its_own(self):
        # The record is read before the merge, the take-back runs after it, and the record is written only once
        # settings.json is, all in the install block (so -Check never writes either).
        text = read("install.ps1")
        block = text[text.index(INSTALL_BLOCK):text.index("Write-Step 'Same experience'")]
        self.assertIn("$stateFile = Join-Path $claudeDir 'claude-setup-state.json'", text)
        steps = ["$writtenOverrides = Get-StateValue $stateFile 'skillOverrides'",
                 "$current = Merge-ClaudeSettings $current $template $repo",
                 "@(Remove-DroppedSkillOverrides $current $template $writtenOverrides)",
                 "Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $current) + \"`n\")",
                 "Save-SkillOverrides $stateFile $template"]
        at = [block.index(s) for s in steps]
        self.assertEqual(at, sorted(at))
        tail = text[text.index("Write-Step 'Same experience'"):]
        for fn in ("Remove-DroppedSkillOverrides", "Save-SkillOverrides"):
            self.assertNotIn(fn, tail)

    def test_the_settings_step_takes_the_clones_mod_folders_out_of_the_plugin_dirs(self):
        # #336: after the merge, before settings.json is written (ClonePluginDirsTest); -Check never calls it.
        text = read("install.ps1")
        block = text[text.index(INSTALL_BLOCK):text.index("Write-Step 'Same experience'")]
        steps = ["$current = Merge-ClaudeSettings $current $template $repo",
                 "foreach ($d in @(Remove-ClonePluginDirs $current $repo)) {",
                 "Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $current) + \"`n\")"]
        at = [block.index(s) for s in steps]
        self.assertEqual(at, sorted(at))
        self.assertEqual(text.count("Remove-ClonePluginDirs $"), 1)

    def test_the_lint_tool_is_installed_once_and_checked_read_only(self):
        text = read("install.ps1")
        for cli in ("$ruffCli = { & ruff @args }", "$wingetCli = { & winget @args }"):
            self.assertIn(cli, text)
        start, tail_at = text.index(INSTALL_BLOCK), text.index("Write-Step 'Same experience'")
        block, tail = text[start:tail_at], text[tail_at:]
        self.assertEqual(len(re.findall(r"(?m)^\s*\$\w+ = Install-Ruff \$ruffCli \$wingetCli \{", block)), 1)
        self.assertNotRegex(tail, r"(?<![\w-])Install-Ruff(?![\w-])")
        self.assertIn("Get-RuffVersion $ruffCli", tail)
        rows = [l for l in tail.splitlines() if l.startswith("Add-SameRow ")]
        self.assertEqual(len([l for l in rows if l.startswith("Add-SameRow 'ruff' ")]), 1)

    def test_the_clone_holds_no_node_package_and_the_installer_runs_no_npm_ci(self):
        # #489 (spec #480): the clone's one Node package, the TypeScript linter of the mod, left with the mod for
        # Doofess/better-tui, so the clone has no package or lockfile, no install runs `npm ci` and no row reads a
        # node_modules folder. npm stays for the designer's tools, in their own folder.
        for name in ("package.json", "package-lock.json"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, name)), name)
        text = read("install.ps1")
        self.assertNotIn("npm ci", text)
        self.assertNotIn("node_modules", text[text.index("Write-Step 'Same experience'"):])
        self.assertIn("$npmCli = { & npm.cmd @args }", text)

    def test_the_wiki_is_doofess_agent_wiki_through_gh_in_c_dev_wherever_the_clone_is(self):
        # The user chose C:\dev\agent-wiki: one value, whatever folder the claude-setup clone is in. Every function takes
        # it as its $dir parameter, so the tests pass a scratch folder.
        text = read("install.ps1")
        self.assertIn("$wikiUrl = 'https://github.com/Doofess/agent-wiki.git'", text)
        self.assertIn("$wikiGit = { Invoke-GhGit @args }", text)
        self.assertIn("$wikiDir = 'C:\\dev\\agent-wiki'", text)
        self.assertEqual(text.count("'C:\\dev\\agent-wiki'"), 1)
        self.assertNotIn("Get-WikiDir", text)
        self.assertNotRegex(text, r"(?i)wiki[^\n]*beside|beside[^\n]*(clone|checkout)[^\n]*wiki")
        self.assertIn("$wikiLocalWork = @('dirty', 'ahead', 'diverged', 'detached')", text)
        block = text[text.index(INSTALL_BLOCK):text.index("Write-Step 'Same experience'")]
        self.assertEqual(re.findall(r"(?m)^\s*\$\w+ = Update-Wiki (.*)$", block), ["$wikiDir $wikiUrl $wikiGit"])
        # The identity comes from this clone's effective config, after the clone or fast-forward (#89), and this clone's
        # own from gh before that (#105).
        self.assertEqual(re.findall(r"(?m)^\s*\$\w+ = Set-WikiIdentity (.*)$", block), ["$wikiDir $repo $wikiGit"])
        self.assertEqual(re.findall(r"(?m)^\s*\$\w+ = Set-RepoIdentity (.*)$", block), ["$repo $ghCli"])
        self.assertIn("$ghCli = { & gh @args }", text)
        self.assertLess(block.index("= Update-Wiki "), block.index("= Set-RepoIdentity "))
        self.assertLess(block.index("= Set-RepoIdentity "), block.index("= Set-WikiIdentity "))

    def test_no_installer_file_runs_the_clean_slate(self):
        # #452 (the owner's removal of 2026-12-20): the one-time reset ran once per PC and is gone, with its script and
        # its tests. No code runs it or writes its keys; the cleanSlate and cleanSlateSteps keys an earlier run wrote
        # stay in the state file, unread (RetiredResetKeysTest and CheckModeTest run with them there). Comments may
        # still name it.
        for gone in ("clean_slate.py", os.path.join("tests", "test_clean_slate.py")):
            self.assertFalse(os.path.exists(os.path.join(ROOT, gone)), gone)
        for path in ("install.ps1", "shell_matrix.py"):
            code = "\n".join(l for l in read(path).splitlines() if not l.lstrip().startswith("#"))
            for gone in ("clean_slate.py", "Invoke-CleanSlate", "$cleanSlateId", "Remove-AllUserPlugins",
                         "Remove-Marketplaces", "Remove-ClaudeAgentsAndRules", "Remove-KotlinLsp", "Clear-ClaudeJson"):
                self.assertNotIn(gone, code, path)
            self.assertEqual(re.findall(r"""['"]cleanSlate(?:Steps)?['"]""", code), [], path)


FIXTURES = os.path.join(ROOT, "tests", "fixtures", "terminal")
PWSH = shutil.which("pwsh")
POWERSHELL = shutil.which("powershell")
_GIT = shutil.which("git")
# Git Bash as shell_matrix.py finds it: bin\bash.exe beside git, or up to two folders above it.
GIT_BASH = next((os.path.join(d, "bin", "bash.exe") for d in
                 ([os.path.dirname(_GIT), os.path.dirname(os.path.dirname(_GIT)),
                   os.path.dirname(os.path.dirname(os.path.dirname(_GIT)))] if _GIT else [])
                 if os.path.exists(os.path.join(d, "bin", "bash.exe"))), None)
ENGINE_SPECS = [
    ("pwsh", PWSH, ["-NoProfile", "-NonInteractive", "-File"]),
    ("powershell", POWERSHELL, ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]),
]
# One entry per engine found: (name, command prefix that ends before the script path).
ENGINES = [(n, [str(path)] + args) for n, path, args in ENGINE_SPECS if path]


def engine_env(name):
    """Child environment for an engine. Windows PowerShell 5.1 loses module autoload when a parent pwsh's PSModulePath leaks in."""
    env = dict(os.environ)
    if name == "powershell":
        env.pop("PSModulePath", None)
    return env


# Why a console of its own for every engine run (#141): a console's code pages belong to the whole console, so a test
# that sets one (FAKE_CONSOLE_CP's 437, the status bar's input 437, -Check's UTF-8) changed them for every engine run
# beside it in tests/run.py's pool. pwsh then wrote an e-acute as 437's 0x82, the reader thread's UTF-8 decode died, and
# the test met r.stdout None. CREATE_NO_WINDOW gives the child a new hidden console, at the PC's default code pages
# (its OEM one: 65001 on a PC set to UTF-8, 437 on a typical en-US one), so the drivers write UTF-8 whatever it is.
OWN_CONSOLE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_ps(argv, env=None, code_page=None):
    """Every engine run in this file, in a console of its own. code_page sets that console's code page before the engine
    starts, as a PC whose OEM code page it is would. A wrong decode shows as \\x escapes in a normal failure."""
    if code_page:
        argv = 'cmd /d /s /c "chcp %d >nul && %s"' % (code_page, subprocess.list2cmdline(argv))
    return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="backslashreplace", env=env,
                          creationflags=OWN_CONSOLE)


def run_engine(engine, script, *args, code_page=None):
    name, cmd = engine
    return run_ps(cmd + [script] + list(args), engine_env(name), code_page)


def per_engine(base, module_globals):
    """One TestCase subclass of the mixin `base` per known engine, named <Base>_<engine>; skipped when the engine is missing."""
    for name, path, args in ENGINE_SPECS:
        engine = (name, [str(path)] + args) if path else None
        cls = type("%s_%s" % (base.__name__.replace("Base", "Test"), name), (base, unittest.TestCase),
                   {"engine": engine, "__module__": module_globals["__name__"]})
        module_globals[cls.__name__] = unittest.skipUnless(path, "%s is not on PATH" % name)(cls)


# Sets the console's output and input code pages to those given, and leaves them so; prints both as "out,in".
CONSOLE_CP_DRIVER = """param([string]$Out, [string]$In)
$ErrorActionPreference = 'Stop'
if ($Out) { [Console]::OutputEncoding = [Text.Encoding]::GetEncoding([int]$Out) }
if ($In) { [Console]::InputEncoding = [Text.Encoding]::GetEncoding([int]$In) }
[Console]::Out.Write(('{0},{1}' -f [Console]::OutputEncoding.CodePage, [Console]::InputEncoding.CodePage))
"""


class EngineConsoleBase:
    """A console's code pages are the whole console's: the tests that set one (FAKE_CONSOLE_CP, the status bar's 437)
    garbled the output of an engine run beside them in tests/run.py's pool when all shared the runner's console (#141)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.script = os.path.join(self.tmp, "cp.ps1")
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(CONSOLE_CP_DRIVER)

    def code_pages(self, out="", in_=""):
        r = run_engine(self.engine, self.script, out, in_)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        return r.stdout

    def test_a_code_page_one_engine_run_sets_does_not_reach_the_next(self):
        before = self.code_pages()
        halves = before.split(",")
        other = next(cp for cp in ("437", "850", "1252") if cp not in halves)
        self.addCleanup(self.code_pages, *halves)  # puts a shared console's two pages back, should one be shared
        self.assertEqual(self.code_pages(other, other), "%s,%s" % (other, other))
        self.assertEqual(self.code_pages(), before)


per_engine(EngineConsoleBase, globals())


class EngineCallsTest(unittest.TestCase):
    """EngineConsoleBase runs only run_ps; an engine run that calls subprocess itself, in any test file, needs the flag
    too, or the flake returns with that test still green (#141)."""

    def test_every_engine_call_in_the_tests_runs_in_a_console_of_its_own(self):
        engine = re.compile(r"(?i)pwsh|powershell|\bengine")
        named = []
        for path in sorted(glob.glob(os.path.join(ROOT, "tests", "*.py"))):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            named += [(os.path.basename(path), node) for node in ast.walk(tree) if isinstance(node, ast.Call)
                      and isinstance(node.func, ast.Attribute) and ast.unparse(node.func.value) == "subprocess"
                      and engine.search(ast.unparse(node))]
        self.assertTrue(named)
        for name, call in named:
            with self.subTest(file=name, line=call.lineno):
                flags = [ast.unparse(k.value) for k in call.keywords if k.arg == "creationflags"]
                self.assertEqual(len(flags), 1, "no creationflags")
                self.assertRegex(flags[0], r"\b(OWN_CONSOLE|CREATE_NO_WINDOW)\b")


# The colours installs before #324 set in VS Code's terminal (Campbell's), which an install now takes back.
VSCODE_RETIRED = os.path.join(ROOT, "terminal", "vscode-retired.json")
CAMPBELL = {"terminal.background": "#0C0C0C", "terminal.foreground": "#CCCCCC", "terminal.ansiBlack": "#0C0C0C",
            "terminal.ansiRed": "#C50F1F", "terminal.ansiGreen": "#13A10E", "terminal.ansiYellow": "#C19C00",
            "terminal.ansiBlue": "#0037DA", "terminal.ansiMagenta": "#881798", "terminal.ansiCyan": "#3A96DD",
            "terminal.ansiWhite": "#CCCCCC", "terminal.ansiBrightBlack": "#767676", "terminal.ansiBrightRed": "#E74856",
            "terminal.ansiBrightGreen": "#16C60C", "terminal.ansiBrightYellow": "#F9F1A5",
            "terminal.ansiBrightBlue": "#3B78FF", "terminal.ansiBrightMagenta": "#B4009E",
            "terminal.ansiBrightCyan": "#61D6D6", "terminal.ansiBrightWhite": "#F2F2F2"}
VSCODE_FIXTURES = os.path.join(ROOT, "tests", "fixtures", "vscode")


def strip_jsonc(text):
    """Drop // and /* */ comments that sit outside strings. Strict: a trailing comma stays and json.loads rejects it."""
    out, i, n = [], 0, len(text)

    def skip_comment(j):
        if text.startswith("//", j):
            while j < n and text[j] != "\n":
                j += 1
            return j
        return text.index("*/", j + 2) + 2

    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith(("//", "/*"), i):
            i = skip_comment(i)
        else:
            out.append(c)
            i += 1
    return "".join(out)


def load_jsonc(path):
    with open(path, encoding="utf-8") as f:
        return json.loads(strip_jsonc(f.read()))


def load_jsonc_lenient(path):
    """load_jsonc that also accepts the trailing commas VS Code's settings may carry (comments are dropped first)."""
    with open(path, encoding="utf-8") as f:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", strip_jsonc(f.read())))


def installer_helpers():
    """PowerShell source of the Windows Terminal JSONC helpers in install.ps1 (the whole section, from its header up
    to Set-TerminalStartDir, since Find-JsoncKey and friends call the scanners above them) and Write-Utf8NoBom."""
    source = read("install.ps1").replace("\r\n", "\n")
    lines = source.split("\n")
    start = next(i for i, l in enumerate(lines) if l.startswith("# ---- Windows Terminal settings.json ----"))
    end = next(i for i, l in enumerate(lines) if l.startswith("function Set-TerminalStartDir"))
    while lines[end - 1].startswith("#") or not lines[end - 1].strip():
        end -= 1
    block = "\n".join(lines[start:end])
    for name in ("Find-JsoncKey", "Read-TerminalLook", "Set-TerminalDefaultProfile", "Add-GitBashProfile", "Remove-VsCodeRetiredColours"):
        assert "function %s" % name in block, name
    m = re.search(r"^function Write-Utf8NoBom.*?^}", source, re.DOTALL | re.MULTILINE)
    assert m is not None, "Write-Utf8NoBom"
    writer = m.group(0)
    return writer + "\n" + block


DRIVER = """param([string]$Mode, [string]$Path, [string]$Guid, [string]$Bash, [string]$GitRoot, [string]$Frag, [string]$Flags, [string]$RetiredPath)
$ErrorActionPreference = 'Stop'
{HELPERS}
if ($Mode -eq 'look') {
  Read-TerminalLook $Path | ConvertTo-Json -Depth 5 -Compress
} elseif ($Mode -eq 'defaultprofile') {
  Set-TerminalDefaultProfile $Path $Guid ($Flags -match 'ps7') -DryRun:($Flags -match 'dry') | ConvertTo-Json -Compress
} elseif ($Mode -eq 'gitbash') {
  Add-GitBashProfile $Path $Bash $GitRoot ([string[]]@($Frag)) -DryRun:($Flags -match 'dry') | ConvertTo-Json -Compress
} elseif ($Mode -eq 'vscode') {
  $retiredDoc = [IO.File]::ReadAllText($RetiredPath, [Text.Encoding]::UTF8) | ConvertFrom-Json
  [pscustomobject]@{ Changed = @(Remove-VsCodeRetiredColours $Path $retiredDoc) } | ConvertTo-Json -Compress
}
"""


PARSE_SCRIPT = r"""
param([string]$Path)
$errors = $null
[void][System.Management.Automation.Language.Parser]::ParseFile($Path, [ref]$null, [ref]$errors)
foreach ($e in $errors) { [Console]::Out.WriteLine(('{0}:{1}: {2}' -f $e.Extent.StartLineNumber, $e.Extent.StartColumnNumber, $e.Message)) }
[Console]::Out.WriteLine('parsed')
"""


class ParseBase:
    """install.ps1 must parse under Windows PowerShell 5.1 as well as pwsh 7; this is the check that guards it."""

    def test_install_ps1_parses(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        script = os.path.join(tmp, "parse.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(PARSE_SCRIPT)
        r = run_engine(self.engine, script, os.path.join(ROOT, "install.ps1"))
        self.assertEqual(r.returncode, 0, r.stderr)
        # "parsed" alone: ParseFile ran to the end (a throw would skip the line) and reported no error.
        self.assertEqual(r.stdout.strip(), "parsed", "parse errors:\n" + r.stdout + r.stderr)


per_engine(ParseBase, globals())


class AsciiTest(unittest.TestCase):
    """install.ps1 is ASCII: the bytes alone, so it runs once, not per engine."""

    def test_install_ps1_is_ascii(self):
        # Windows PowerShell 5.1 reads a file without a BOM in the PC's ANSI code page, so a non-ASCII character parses
        # as something else on most PCs, though not on one whose ANSI code page is UTF-8, where the parse test runs fine.
        with open(os.path.join(ROOT, "install.ps1"), "rb") as f:
            lines = f.read().split(b"\n")
        bad = [n for n, line in enumerate(lines, 1) if any(b > 0x7F for b in line)]
        self.assertEqual(bad, [], "non-ASCII bytes on these lines of install.ps1")


class TerminalHelpersBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "driver.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(DRIVER.replace("{HELPERS}", installer_helpers()))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def fixture_copy(self, name):
        dest = os.path.join(self.tmp, "%s-%s.json" % (self._testMethodName, name))
        shutil.copyfile(os.path.join(FIXTURES, name + ".json"), dest)
        return dest

    def run_driver(self, mode, path, guid="x", bash="x", root="x", frag="x", flags="x"):
        r = run_engine(self.engine, self.script, mode, path, guid, bash, root, frag, flags, VSCODE_RETIRED)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def schemes(self, doc):
        """Every colorScheme the file sets: profiles.defaults' and each profile's, by name."""
        found = {"defaults": doc["profiles"]["defaults"].get("colorScheme")}
        found.update({p.get("name", p["guid"]): p.get("colorScheme") for p in doc["profiles"]["list"]})
        return found

    def digest(self, path):
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def text(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def default_profile(self, doc):
        return next(p for p in doc["profiles"]["list"] if p["guid"] == doc["defaultProfile"])

    def fonts(self, doc):
        """Every font the file sets: profiles.defaults' and each profile's, by name."""
        found = {"defaults": doc["profiles"]["defaults"].get("font")}
        found.update({p.get("name", p["guid"]): p.get("font") for p in doc["profiles"]["list"]})
        return found

    def check_fixture(self, name):
        # #418 (spec #409, the owner's Q29): the install's Windows Terminal edits (here the Git Bash profile, which every
        # fixture lacks) leave every font, a profile's own face and cellHeight included, and every colour scheme (#324)
        # as the PC has them, and keep the file's comments and layout; a second run changes nothing.
        path = self.fixture_copy(name)
        before = load_jsonc(path)
        self.assertEqual(self.add_git_bash(path), "added")
        doc = load_jsonc(path)
        self.assertEqual(self.fonts(doc), dict(self.fonts(before), **{"Git Bash": None}))
        self.assertEqual(self.schemes(doc), dict(self.schemes(before), **{"Git Bash": None}))
        written = self.digest(path)
        self.assertEqual(self.add_git_bash(path), "present")
        self.assertEqual(self.digest(path), written, "a second run changed the file")
        return path

    def test_a_realistic(self):
        path = self.check_fixture("A_realistic")
        self.assertIn("// font for everything", self.text(path))
        self.assertEqual(load_jsonc(path)["profiles"]["defaults"]["font"]["size"], 11)

    def test_b_empty_defaults(self):
        self.check_fixture("B_empty_defaults")

    def test_c_comment_only_defaults(self):
        path = self.check_fixture("C_comment_only_defaults")
        self.assertIn("// Put settings here", self.text(path))

    def test_d_last_key_after_comment(self):
        path = self.check_fixture("D_last_key_after_comment")
        self.assertIn("// mine", self.text(path))

    def test_e_profile_font_override(self):
        path = self.check_fixture("E_profile_font_override")
        self.assertEqual(self.default_profile(load_jsonc(path))["font"], {"face": "Cascadia Mono"})

    def test_f_scheme_object_on_profile_last(self):
        self.check_fixture("F_scheme_object_on_profile_last")

    def test_g_comment_with_quote(self):
        text = self.text(self.check_fixture("G_comment_with_quote"))
        self.assertIn('the user\'s "favourite" setup', text)
        self.assertIn('block "comment" with { brace', text)

    def test_h_overrides_on_other_profiles(self):
        path = self.check_fixture("H_overrides_on_other_profiles")
        by_name = {p["name"]: p for p in load_jsonc(path)["profiles"]["list"]}
        self.assertEqual(by_name["Command Prompt"]["colorScheme"], "Vintage")   # the profile's own scheme stays
        self.assertIn("// classic prompt", self.text(path))

    def test_look_reads_the_default_profile_alone(self):
        # The `Terminal default profile` row's read: no font since #418, no colour scheme since #324.
        self.assertEqual(self.run_driver("look", self.fixture_copy("H_overrides_on_other_profiles")),
                         {"DefaultGuid": "{574e775e-4f2a-5b96-ac1e-a2962a402336}", "DefaultName": "PowerShell"})

    PS7 = "{574e775e-4f2a-5b96-ac1e-a2962a402336}"
    WINPS = "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}"

    def test_default_profile_set_to_ps7(self):
        path = self.fixture_copy("A_realistic")
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.WINPS), "set")
        self.assertEqual(load_jsonc(path)["defaultProfile"], self.WINPS)
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.PS7), "set")
        self.assertEqual(load_jsonc(path)["defaultProfile"], self.PS7)
        self.assertIn("// This file was initially generated", self.text(path))
        before = self.digest(path)
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.PS7), "already set")
        self.assertEqual(self.digest(path), before)

    def test_default_profile_missing_only_without_ps7(self):
        path = self.fixture_copy("I_no_git_bash")
        before = self.digest(path)
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.PS7), "missing")
        self.assertEqual(self.digest(path), before)
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.PS7, flags="ps7"), "set")
        self.assertEqual(load_jsonc(path)["defaultProfile"], self.PS7)

    def test_default_profile_dry_run_writes_nothing(self):
        path = self.fixture_copy("A_realistic")
        before = self.digest(path)
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.WINPS, flags="dry"), "set")
        self.assertEqual(self.digest(path), before)
        self.assertEqual(self.run_driver("defaultprofile", path, guid="{nope}", flags="dry"), "missing")
        self.assertEqual(self.run_driver("defaultprofile", path, guid=self.PS7, flags="dry"), "already set")

    BASH = "C:\\Program Files\\Git\\bin\\bash.exe"
    GITROOT = "C:\\Program Files\\Git"
    GITBASH = "{2ece5bfe-50ed-5f3a-ab87-5cd4baafed2b}"

    def add_git_bash(self, path, flags="x"):
        frag = os.path.join(self.tmp, "no-fragments")   # a folder that does not exist: this PC's fragments don't matter
        return self.run_driver("gitbash", path, bash=self.BASH, root=self.GITROOT, frag=frag, flags=flags)

    def git_bash_profiles(self, doc):
        return [p for p in doc["profiles"]["list"] if p["guid"] == self.GITBASH]

    def rewrite(self, path, text):
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def test_git_bash_added_once(self):
        path = self.fixture_copy("I_no_git_bash")
        self.assertEqual(self.add_git_bash(path), "added")
        doc = load_jsonc(path)
        added = self.git_bash_profiles(doc)
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0]["name"], "Git Bash")
        self.assertEqual(added[0]["commandline"], '"C:\\Program Files\\Git\\bin\\bash.exe" -i -l')
        self.assertEqual(added[0]["icon"], "C:\\Program Files\\Git\\mingw64\\share\\git\\git-for-windows.ico")
        self.assertIs(added[0]["hidden"], False)
        self.assertEqual([p["name"] for p in doc["profiles"]["list"]], ["Windows PowerShell", "Command Prompt", "Git Bash"])
        self.assertIn("// last profile", self.text(path))
        self.assertIn(r'"commandline": "\"C:\\Program Files\\Git\\bin\\bash.exe\" -i -l"', self.text(path))
        before = self.digest(path)
        self.assertEqual(self.add_git_bash(path), "present")
        self.assertEqual(self.digest(path), before)

    def test_git_bash_after_a_trailing_comma(self):
        path = self.fixture_copy("I_no_git_bash")
        self.rewrite(path, self.text(path).replace("} // last profile", "}, // last profile"))
        self.assertEqual(self.add_git_bash(path), "added")
        self.assertEqual(len(self.git_bash_profiles(load_jsonc(path))), 1)
        self.assertIn("// last profile", self.text(path))

    def test_git_bash_in_an_empty_list(self):
        path = self.fixture_copy("I_no_git_bash")
        self.rewrite(path, re.sub(r'"list": \[.*?\n        \]', '"list": [ // none yet\n        ]', self.text(path), flags=re.DOTALL))
        self.assertEqual(load_jsonc(path)["profiles"]["list"], [])
        self.assertEqual(self.add_git_bash(path), "added")
        self.assertEqual([p["name"] for p in load_jsonc(path)["profiles"]["list"]], ["Git Bash"])
        self.assertIn("// none yet", self.text(path))

    def test_git_bash_present_by_name_or_fragment(self):
        path = self.fixture_copy("I_no_git_bash")
        self.rewrite(path, self.text(path).replace('"Command Prompt"', '"Git Bash"'))
        before = self.digest(path)
        self.assertEqual(self.add_git_bash(path), "present")
        self.assertEqual(self.digest(path), before)
        other = self.fixture_copy("I_no_git_bash")
        frag = os.path.join(self.tmp, "fragments-%s" % self._testMethodName)
        os.makedirs(os.path.join(frag, "Git"))
        r = self.run_driver("gitbash", other, bash=self.BASH, root=self.GITROOT, frag=frag)
        self.assertEqual(r, "present")
        self.assertEqual(self.digest(other), self.digest(os.path.join(FIXTURES, "I_no_git_bash.json")))

    def test_git_bash_dry_run_writes_nothing(self):
        path = self.fixture_copy("I_no_git_bash")
        before = self.digest(path)
        self.assertEqual(self.add_git_bash(path, flags="dry"), "added")
        self.assertEqual(self.digest(path), before)

    def test_git_bash_none_without_a_list(self):
        path = self.fixture_copy("I_no_git_bash")
        self.rewrite(path, '{ "profiles": { "defaults": {} } }')
        self.assertEqual(self.add_git_bash(path), "none")

    # ---- VS Code's terminal ----
    def vscode_copy(self, name):
        dest = os.path.join(self.tmp, "%s-%s.json" % (self._testMethodName, name))
        shutil.copyfile(os.path.join(VSCODE_FIXTURES, name + ".json"), dest)
        return dest

    def vscode_run(self, path):
        return self.run_driver("vscode", path)["Changed"] or []

    def test_vscode_retired_holds_campbells_colours(self):
        self.assertEqual(load_jsonc(VSCODE_RETIRED), {"workbench.colorCustomizations": CAMPBELL})

    def test_vscode_takes_back_the_colours_an_earlier_install_set_and_nothing_else(self):
        # Story 32: a light theme's terminal stays light, so Campbell's colours an install set before #324 go, each
        # only while it still holds that value (in any hex case); the user's own colours and comments stay. #418 (spec
        # #409, the owner's Q32): the font and contrast an earlier install set stay as they are too.
        path = self.vscode_copy("C_campbell_from_an_install")
        self.rewrite(path, self.text(path).replace('"#C50F1F"', '"#123456"'))   # a red the user changed since
        changed = self.vscode_run(path)
        self.assertEqual(len([c for c in changed if "removed" in c]), 17, changed)
        doc = load_jsonc(path)
        self.assertEqual(doc["workbench.colorCustomizations"], {"editor.background": "#1E1E1E", "terminal.ansiRed": "#123456"})
        self.assertEqual(doc["terminal.integrated.fontFamily"], "JetBrainsMono Nerd Font")
        self.assertEqual(doc["terminal.integrated.minimumContrastRatio"], 1)
        self.assertIn("// mine", self.text(path))
        before = self.digest(path)
        self.assertEqual(self.vscode_run(path), [])
        self.assertEqual(self.digest(path), before, "a second run changed the file")

    def test_vscode_sets_no_font_or_contrast(self):
        # #418: nothing of ours to take back leaves the file as it is, byte for byte, whatever font and colours it has.
        for name in ("A_has_other_keys", "B_missing"):
            with self.subTest(name=name):
                path = self.vscode_copy(name)
                before = self.digest(path)
                self.assertEqual(self.vscode_run(path), [])
                self.assertEqual(self.digest(path), before)

    def test_vscode_drops_a_colour_block_the_take_back_empties(self):
        path = self.vscode_copy("C_campbell_from_an_install")
        self.rewrite(path, self.text(path).replace('"editor.background": "#1E1E1E", // mine', ""))
        self.vscode_run(path)
        doc = load_jsonc(path)
        self.assertEqual(doc, {"terminal.integrated.fontFamily": "JetBrainsMono Nerd Font",
                               "terminal.integrated.minimumContrastRatio": 1})
        self.assertIn("// What an install before #324 left", self.text(path))

    def test_vscode_without_a_settings_file_writes_nothing(self):
        path = os.path.join(self.tmp, self._testMethodName, "User", "settings.json")
        self.assertEqual(self.vscode_run(path), [])
        self.assertFalse(os.path.exists(os.path.dirname(path)))

    def test_vscode_a_colour_block_that_is_no_object_stays(self):
        path = self.vscode_copy("B_missing")
        self.rewrite(path, '{ "workbench.colorCustomizations": [] }')
        before = self.digest(path)
        self.assertEqual(self.vscode_run(path), [])   # not ours to judge: nothing to take back
        self.assertEqual(self.digest(path), before)


if __name__ == "__main__":
    unittest.main()


per_engine(TerminalHelpersBase, globals())


def policy_helpers():
    source = read("install.ps1").replace("\r\n", "\n")
    out = []
    for name in ("Get-PowerShellProfiles", "Set-WindowsPowerShellPolicy"):
        m = re.search(r"^function %s.*?^}" % name, source, re.DOTALL | re.MULTILINE)
        assert m is not None, name
        out.append(m.group(0))
    return "\n".join(out)


POLICY_DRIVER = """param([string]$RegPath, [string]$Policies, [string]$Dry)
$ErrorActionPreference = 'Stop'
{HELPERS}
$p = @($Policies -split ';' | Where-Object { $_ })
if ($Dry -eq '1') { Set-WindowsPowerShellPolicy $RegPath $p -DryRun } else { Set-WindowsPowerShellPolicy $RegPath $p }
"""
POLICY_ROOT = "Software\\claude-setup-test"


class PolicyBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "policy.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(POLICY_DRIVER.replace("{HELPERS}", policy_helpers()))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.key = POLICY_ROOT + "\\" + uuid.uuid4().hex
        self.addCleanup(self.drop_keys)
        # the value the function writes lives under .../target; the policy test keys are .../pin0 and .../pin1
        self.target = self.key + "\\target"
        self.pins = [self.key + "\\pin0", self.key + "\\pin1"]

    def drop_keys(self):
        subprocess.run(["reg", "delete", "HKCU\\" + self.key, "/f"], capture_output=True)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, POLICY_ROOT)   # only succeeds when no sibling test key is left
        except OSError:
            pass

    def put(self, path, value):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
            winreg.SetValueEx(k, "ExecutionPolicy", 0, winreg.REG_SZ, value)

    def get(self, path):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
                return winreg.QueryValueEx(k, "ExecutionPolicy")[0]
        except FileNotFoundError:
            return None

    def run_policy(self, dry=False):
        paths = ";".join("HKCU:\\" + p for p in self.pins)
        r = run_engine(self.engine, self.script, "HKCU:\\" + self.target, paths, "1" if dry else "0")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def test_policy_set_when_missing(self):
        self.assertEqual(self.run_policy(), "set")
        self.assertEqual(self.get(self.target), "RemoteSigned")
        self.assertEqual(self.run_policy(), "already set")

    def test_policy_left_when_looser(self):
        self.put(self.target, "Unrestricted")
        self.assertEqual(self.run_policy(), "already set")
        self.assertEqual(self.get(self.target), "Unrestricted")

    def test_policy_replaces_all_signed(self):
        for old in ("AllSigned", "Restricted", "Undefined"):
            self.put(self.target, old)
            self.assertEqual(self.run_policy(), "set", old)
            self.assertEqual(self.get(self.target), "RemoteSigned", old)

    def test_policy_reports_pin(self):
        for index, scope in enumerate(("MachinePolicy", "UserPolicy")):
            for strict in ("Restricted", "AllSigned"):
                self.put(self.pins[index], strict)
                self.assertEqual(self.run_policy(), "pinned by " + scope)
                self.assertIsNone(self.get(self.target))
            subprocess.run(["reg", "delete", "HKCU\\" + self.pins[index], "/f"], capture_output=True)

    def test_policy_loose_pin_is_already_set(self):
        for loose in ("RemoteSigned", "Unrestricted", "Bypass"):
            self.put(self.pins[0], loose)
            self.assertEqual(self.run_policy(), "already set", loose)
            self.assertIsNone(self.get(self.target))

    def test_policy_dry_run_writes_nothing(self):
        self.assertEqual(self.run_policy(dry=True), "set")
        self.assertIsNone(self.get(self.target))

    def test_profiles_come_from_my_documents(self):
        body = re.search(r"^function Get-PowerShellProfiles.*?^}", read("install.ps1").replace("\r\n", "\n"), re.DOTALL | re.MULTILINE)
        self.assertIsNotNone(body)
        self.assertIn("GetFolderPath('MyDocuments')", body.group(0))
        self.assertIn("'PowerShell\\Microsoft.PowerShell_profile.ps1'", body.group(0))
        self.assertIn("'WindowsPowerShell\\Microsoft.PowerShell_profile.ps1'", body.group(0))
        self.assertNotIn("$HOME", body.group(0))


per_engine(PolicyBase, globals())


MERGE_FIXTURE = os.path.join(ROOT, "tests", "fixtures", "settings", "current.json")


def merge_helpers():
    source = read("install.ps1").replace("\r\n", "\n")
    out = []
    for name in ("Test-IsObject", "Test-IsArray", "Merge-Json", "Format-DirKey", "Get-ExactProperties",
                 "Get-ExactProperty", "Get-StatusLineOwner", "Get-ForeignStatusLine", "Merge-ClaudeSettings"):
        m = re.search(r"^function %s.*?(?:^}|\Z)" % name, source, re.DOTALL | re.MULTILINE)
        assert m is not None, name
        out.append(m.group(0))
    return "\n".join(out)


MERGE_DRIVER = """param([string]$Current, [string]$Template, [string]$Repo, [string]$Out)
$ErrorActionPreference = 'Stop'
{HELPERS}
$cur = [IO.File]::ReadAllText($Current, [Text.Encoding]::UTF8) | ConvertFrom-Json   # as Read-Utf8 does: 5.1's
$tpl = [IO.File]::ReadAllText($Template, [Text.Encoding]::UTF8) | ConvertFrom-Json  # Get-Content reads ANSI
$merged = Merge-ClaudeSettings $cur $tpl $Repo
[IO.File]::WriteAllText($Out, ($merged | ConvertTo-Json -Depth 20), [Text.UTF8Encoding]::new($false))
"""


@unittest.skipUnless(ENGINES, "no PowerShell engine on PATH")
class MergeParityTest(unittest.TestCase):
    def test_merge_is_the_same_on_both_engines(self):
        results = {}
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "merge.ps1")
            with open(script, "w", encoding="utf-8") as f:
                f.write(MERGE_DRIVER.replace("{HELPERS}", merge_helpers()))
            for engine in ENGINES:
                out = os.path.join(tmp, engine[0] + ".json")
                r = run_engine(engine, script, MERGE_FIXTURE, os.path.join(ROOT, "settings.json"), ROOT, out)
                self.assertEqual(r.returncode, 0, engine[0] + ": " + r.stdout + r.stderr)
                with open(out, encoding="utf-8") as f:
                    results[engine[0]] = json.loads(f.read())
        first = next(iter(results.values()))
        for name, doc in results.items():
            self.assertEqual(doc, first, name)
            self.assertIsInstance(doc["permissions"]["allow"], list, name)
            self.assertIn("Bash(ls:*)", doc["permissions"]["allow"], name)
            self.assertEqual(doc["env"]["MACHINE_ONLY_KEY"], "Home Office ✔", name)


OVERRIDES_DRIVER = """param([string]$InFile)
$ErrorActionPreference = 'Stop'
{HELPERS}
$in = [IO.File]::ReadAllText($InFile, [Text.Encoding]::UTF8) | ConvertFrom-Json
$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json
$before = $tpl | ConvertTo-Json -Depth 20 -Compress
$merged = Merge-ClaudeSettings $in.current $tpl 'C:\\r'
[Console]::Out.Write(([pscustomobject]@{ Merged = $merged; TemplateChanged = (($tpl | ConvertTo-Json -Depth 20 -Compress) -ne $before) } | ConvertTo-Json -Depth 20 -Compress))
"""


class SkillOverridesMergeBase:
    """skillOverrides merges per key like env: the repo's keys win, the machine's other overrides survive."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "overrides.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(OVERRIDES_DRIVER.replace("{HELPERS}", merge_helpers()))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def merge(self, current):
        path = os.path.join(self.tmp, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"current": current, "template": os.path.join(ROOT, "settings.json")}, f)
        r = run_engine(self.engine, self.script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        out = json.loads(r.stdout)
        self.assertFalse(out["TemplateChanged"])
        return out["Merged"]

    def template_overrides(self):
        return json.loads(read("settings.json"))["skillOverrides"]

    def test_a_machine_only_override_survives_and_the_repo_wins_on_its_own_keys(self):
        merged = self.merge({"skillOverrides": {"docx": "on", "my-own-skill": "off", "claude-api": "name-only"}})
        want = dict(self.template_overrides(), **{"my-own-skill": "off", "claude-api": "name-only"})
        self.assertEqual(merged["skillOverrides"], want)
        self.assertEqual(merged["skillOverrides"]["docx"], "off")

    def test_a_machine_without_overrides_gets_the_templates(self):
        self.assertEqual(self.merge({"theme": "x"})["skillOverrides"], self.template_overrides())

    def test_a_second_merge_changes_nothing(self):
        once = self.merge({"skillOverrides": {"mine": "off"}})
        self.assertEqual(self.merge(once), once)


per_engine(SkillOverridesMergeBase, globals())


ARTIFACT_DENIES = ["Artifact", "ArtifactComments", "ArtifactData", "ArtifactCheck"]
ARTIFACT_SKILLS = ["artifact-design", "artifact-diagramming", "artifact-capabilities"]


class ArtifactsOffMergeBase:
    """The repo's template turns Claude artifacts off (#302): its permissions.deny joins the PC's own, and its artifact-*
    overrides win, on every run."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "overrides.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(OVERRIDES_DRIVER.replace("{HELPERS}", merge_helpers()))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    merge = SkillOverridesMergeBase.merge

    def test_the_deny_joins_the_pcs_own_and_default_mode_stays_bypass(self):
        merged = self.merge({"permissions": {"defaultMode": "bypassPermissions", "allow": ["Bash(ls:*)"],
                                             "deny": ["Bash(rm:*)", "Read(./.env)"]}})
        self.assertEqual(merged["permissions"], {
            "defaultMode": "bypassPermissions", "allow": ["Bash(ls:*)"],
            "deny": ["Bash(rm:*)", "Read(./.env)"] + ARTIFACT_DENIES})

    def test_a_deny_the_pc_dropped_comes_back_once(self):
        merged = self.merge({"permissions": {"deny": ["ArtifactData", "Bash(rm:*)"]}})
        self.assertEqual(merged["permissions"]["deny"], ["ArtifactData", "Bash(rm:*)", "Artifact", "ArtifactComments",
                                                         "ArtifactCheck"])
        self.assertEqual(merged["permissions"]["defaultMode"], "bypassPermissions")

    def test_a_pc_without_permissions_gets_the_four_denies(self):
        merged = self.merge({"theme": "x"})
        self.assertEqual(merged["permissions"], {"defaultMode": "bypassPermissions", "deny": ARTIFACT_DENIES})

    def test_an_artifact_skill_turned_back_on_is_off_again(self):
        merged = self.merge({"skillOverrides": {"artifact-design": "on", "mine": "off"}})
        for name in ARTIFACT_SKILLS:
            self.assertEqual(merged["skillOverrides"][name], "off", name)
        self.assertEqual(merged["skillOverrides"]["mine"], "off")

    def test_a_second_merge_changes_nothing(self):
        once = self.merge({"permissions": {"deny": ["Bash(rm:*)"]}, "skillOverrides": {"mine": "off"}})
        self.assertEqual(self.merge(once), once)


per_engine(ArtifactsOffMergeBase, globals())


RETRACT_DRIVER = """param([string]$SettingsFile, [string]$TemplateFile, [string]$StateFile)
$ErrorActionPreference = 'Stop'
{HELPERS}
# install.ps1's step 4, as far as skillOverrides go: read the record, merge, take back, write, record.
$writtenOverrides = Get-StateValue $StateFile 'skillOverrides'
$current = if (Test-Path $SettingsFile) { Read-Utf8 $SettingsFile | ConvertFrom-Json } else { [pscustomobject]@{} }
$template = Read-Utf8 $TemplateFile | ConvertFrom-Json
$current = Merge-ClaudeSettings $current $template 'C:\\r'
$removed = @(Remove-DroppedSkillOverrides $current $template $writtenOverrides)
Write-Utf8NoBom $SettingsFile (($current | ConvertTo-Json -Depth 20) + "`n")
Save-SkillOverrides $StateFile $template
[Console]::Out.Write((ConvertTo-Json -InputObject $removed -Compress))
"""


class SkillOverridesRetractBase:
    """A skill override the template drops is taken back from the machine, unless the user has changed its value."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "retract.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(RETRACT_DRIVER.replace("{HELPERS}", merge_helpers() + "\n" + ps_functions(
                "Read-Utf8", "Write-Utf8NoBom", "Get-StateValue", "Set-StateValue", "Remove-DroppedSkillOverrides",
                "Save-SkillOverrides")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.settings = os.path.join(self.work, "settings.json")
        self.state = os.path.join(self.work, "claude-setup-state.json")
        self.write_state({"repo": "C:\\dev\\claude-setup", "flags": []})   # another key the record must keep

    def write_json(self, path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def read_json(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def write_state(self, data):
        self.write_json(self.state, data)

    def install(self, overrides):
        """One run of the installer whose template holds these skillOverrides; the overrides it took back."""
        template = os.path.join(self.work, "template.json")
        self.write_json(template, {"theme": "dark", "skillOverrides": overrides})
        r = run_engine(self.engine, self.script, self.settings, template, self.state)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def overrides(self):
        return self.read_json(self.settings)["skillOverrides"]

    def test_a_key_the_template_drops_is_taken_back_and_the_record_follows(self):
        self.assertEqual(self.install({"docx": "off", "pdf": "off"}), [])
        self.assertEqual(self.read_json(self.state)["skillOverrides"], {"docx": "off", "pdf": "off"})
        self.assertEqual(self.install({"docx": "off"}), ["pdf"])
        self.assertEqual(self.overrides(), {"docx": "off"})
        state = self.read_json(self.state)
        self.assertEqual(state["skillOverrides"], {"docx": "off"})
        self.assertEqual(state["repo"], "C:\\dev\\claude-setup")

    def test_a_value_the_user_changed_stays(self):
        self.install({"docx": "off", "pdf": "off"})
        settings = self.read_json(self.settings)
        settings["skillOverrides"]["pdf"] = "on"
        self.write_json(self.settings, settings)
        self.assertEqual(self.install({"docx": "off"}), [])
        self.assertEqual(self.overrides(), {"docx": "off", "pdf": "on"})
        self.assertEqual(self.install({"docx": "off"}), [])   # no longer the installer's: never taken back later
        self.assertEqual(self.overrides()["pdf"], "on")

    def test_the_machines_own_overrides_and_unrecorded_keys_stay(self):
        # Without a record (an install from before it), nothing tells the installer's keys from the user's.
        self.write_json(self.settings, {"skillOverrides": {"mine": "off", "pdf": "off"}})
        self.assertEqual(self.install({"docx": "off"}), [])
        self.assertEqual(self.overrides(), {"mine": "off", "pdf": "off", "docx": "off"})
        self.assertEqual(self.install({}), ["docx"])
        self.assertEqual(self.overrides(), {"mine": "off", "pdf": "off"})

    def test_a_second_run_changes_nothing(self):
        self.install({"docx": "off", "pdf": "off"})
        self.install({"docx": "off"})
        with open(self.settings, "rb") as f:
            settings = f.read()
        before = snapshot(self.work)
        self.assertEqual(self.install({"docx": "off"}), [])
        with open(self.settings, "rb") as f:
            self.assertEqual(f.read(), settings)
        # The state file is not even rewritten (bytes and time); settings.json is rewritten by every run, byte for byte.
        self.assertEqual(snapshot(self.work)["claude-setup-state.json"], before["claude-setup-state.json"])

    def test_the_repos_template_is_what_gets_recorded(self):
        template = json.loads(read("settings.json"))
        r = run_engine(self.engine, self.script, self.settings, os.path.join(ROOT, "settings.json"), self.state)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.read_json(self.state)["skillOverrides"], template["skillOverrides"])

    def test_the_repos_template_takes_back_the_app_icon_override_an_earlier_install_wrote(self):
        # app-icon is retired (#199): designer-app-icons replaced it, and the install deletes its folder.
        self.install({"docx": "off", "app-icon": "off"})
        r = run_engine(self.engine, self.script, self.settings, os.path.join(ROOT, "settings.json"), self.state)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout), ["app-icon"])
        self.assertNotIn("app-icon", self.overrides())
        self.assertNotIn("app-icon", self.read_json(self.state)["skillOverrides"])


per_engine(SkillOverridesRetractBase, globals())


# Skill folders the setup retired (#199: app-icon, which designer-app-icons replaced), run on a scratch ~/.claude/skills
# and a scratch backup folder: never the PC's own.
class RetiredSkillsBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.skills = os.path.join(self.work, ".claude", "skills")
        self.backup = os.path.join(self.work, ".claude", "backups", "claude-setup-stamp")
        self.icon = os.path.join(self.skills, "app-icon")
        for rel, data in (("SKILL.md", b"---\nname: app-icon\n---\n"), (os.path.join("scripts", "make.py"), b"print(1)\n")):
            os.makedirs(os.path.dirname(os.path.join(self.icon, rel)), exist_ok=True)
            with open(os.path.join(self.icon, rel), "wb") as f:
                f.write(data)
        for name in ("designer-app-icons", "mine"):
            os.makedirs(os.path.join(self.skills, name))
            with open(os.path.join(self.skills, name, "SKILL.md"), "wb") as f:
                f.write(b"---\nname: %s\n---\n" % name.encode())

    def retire(self, dry=False):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        body = "Remove-RetiredSkills @('app-icon', 'gone-already') $in.skills $in.backup -DryRun:([bool]$in.dry)"
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions("Remove-RetiredSkills")).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"skills": self.skills, "backup": self.backup, "dry": dry}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        out = json.loads(r.stdout)
        return out["Removed"], (out["Row"]["Name"], out["Row"]["Actual"], out["Row"]["Status"])

    def test_a_retired_skill_folder_is_backed_up_then_deleted_and_every_other_skill_stays(self):
        others = {n: snapshot(os.path.join(self.skills, n)) for n in ("designer-app-icons", "mine")}
        icon = snapshot(self.icon)
        removed, row = self.retire()
        self.assertEqual(removed, ["app-icon"])
        self.assertFalse(os.path.exists(self.icon))
        self.assertEqual(sorted(os.listdir(self.skills)), ["designer-app-icons", "mine"])
        self.assertEqual({n: snapshot(os.path.join(self.skills, n)) for n in others}, others)
        saved = snapshot(os.path.join(self.backup, "skills", "app-icon"))
        self.assertEqual({k: v[0] for k, v in saved.items() if not k.endswith(os.sep)},
                         {k: v[0] for k, v in icon.items() if not k.endswith(os.sep)})
        self.assertEqual(row, ("Retired skills", "none", "ok"))
        before = snapshot(self.work)
        self.assertEqual(self.retire(), ([], ("Retired skills", "none", "ok")))
        self.assertEqual(snapshot(self.work), before)   # a second run writes nothing

    def test_the_check_reads_a_retired_skill_left_on_the_pc_as_a_fail_and_writes_nothing(self):
        before = snapshot(self.work)
        self.assertEqual(self.retire(dry=True), ([], ("Retired skills", "app-icon present", "FAIL")))
        self.assertEqual(snapshot(self.work), before)
        shutil.rmtree(self.skills)
        self.assertEqual(self.retire(dry=True), ([], ("Retired skills", "none", "ok")))   # no skills folder at all

    def retire_agents(self, agents, dry=False):
        driver = tempfile.mkdtemp(dir=self.tmp)
        script = os.path.join(driver, "case.ps1")
        body = "Remove-RetiredAgents @('designer.md', 'design-critic.md') $in.agents $in.backup -DryRun:([bool]$in.dry)"
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions("Remove-RetiredAgents")).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"agents": agents, "backup": self.backup, "dry": dry}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        out = json.loads(r.stdout)
        return out["Removed"], (out["Row"]["Name"], out["Row"]["Actual"], out["Row"]["Status"])

    def test_the_old_designer_agent_files_are_backed_up_then_deleted_and_the_users_own_stay(self):
        # #292 (spec #285, C21): the designer and its critic are the designer plugin's now; the user-level copies go.
        agents = os.path.join(self.work, ".claude", "agents")
        designer = b"---\r\nname: designer\r\n---\r\n"
        for name, data in (("designer.md", designer), ("mine.md", b"---\nname: mine\n---\n")):
            os.makedirs(agents, exist_ok=True)
            with open(os.path.join(agents, name), "wb") as f:
                f.write(data)
        before = snapshot(self.work)
        self.assertEqual(self.retire_agents(agents, dry=True), ([], ("Retired agents", "designer.md present", "FAIL")))
        self.assertEqual(snapshot(self.work), before)   # the check writes nothing
        self.assertEqual(self.retire_agents(agents), (["designer.md"], ("Retired agents", "none", "ok")))
        self.assertEqual(os.listdir(agents), ["mine.md"])
        with open(os.path.join(self.backup, "agents", "designer.md"), "rb") as f:
            self.assertEqual(f.read(), designer)
        self.assertEqual(self.retire_agents(agents), ([], ("Retired agents", "none", "ok")))
        shutil.rmtree(agents)
        self.assertEqual(self.retire_agents(agents, dry=True), ([], ("Retired agents", "none", "ok")))   # no agents folder


per_engine(RetiredSkillsBase, globals())


class RetiredSkillsStaticTest(unittest.TestCase):
    def test_the_install_retires_app_icon_after_the_skills_copy_and_the_check_only_reads(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        # #292 (spec #285): the five designer skills are the designer plugin's now, under new names; #298: setup-check
        # is the project plugin's setup:setup-check, so the user-level copy goes too.
        self.assertIn("$retiredSkills = @('app-icon', 'designer-app-icons', 'designer-brief', 'designer-loop', "
                      "'designer-photoshop', 'designer-taste', 'setup-check')\n", text[:start])
        block = text[start:text.index("# 11. Verify")]
        call = "Remove-RetiredSkills $retiredSkills (Join-Path $claudeDir 'skills') $backup"
        self.assertLess(block.index("Install-UserSkills @(Get-UserSkillSources $repo) (Join-Path $claudeDir 'skills')"),
                        block.index(call + "\n"))
        tail = text[text.index("# 11. Verify"):]
        self.assertIn("(%s -DryRun).Row" % call, tail)
        self.assertEqual(re.findall(r"Remove-RetiredSkills \$retiredSkills .*\$backup(?! -DryRun)", tail), [])

    def test_the_install_retires_the_old_designer_agent_files_and_the_check_only_reads(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        self.assertIn("$retiredAgents = @('designer.md', 'design-critic.md')\n", text[:start])
        block = text[start:text.index("# 11. Verify")]
        call = "Remove-RetiredAgents $retiredAgents $agentsDir $backup"
        # After the step-1 backup, which also copies ~/.claude/agents.
        self.assertLess(block.index("Backup-ClaudeConfig $claudeDir $claudeJson $backup"), block.index(call + "\n"))
        tail = text[text.index("# 11. Verify"):]
        self.assertIn("(%s -DryRun).Row" % call, tail)
        self.assertEqual(re.findall(r"Remove-RetiredAgents \$retiredAgents .*\$backup(?! -DryRun)", tail), [])
        self.assertFalse(os.path.exists(os.path.join(ROOT, "agents")))   # no user-level agent the repo installs

    def test_no_retired_skill_is_one_the_repo_installs(self):
        names = re.search(r"^\$retiredSkills = @\((.*)\)$", read("install.ps1"), re.MULTILINE).group(1)
        for name in re.findall(r"'([^']+)'", names):
            self.assertFalse(os.path.exists(os.path.join(ROOT, "skills", name)), name)


def ps_functions(*names):
    """The source of each named install.ps1 function (a one-line function, or up to its closing brace at column 0)."""
    source = read("install.ps1").replace("\r\n", "\n")
    out = []
    for name in names:
        m = re.search(r"^function %s\b.*$" % re.escape(name), source, re.MULTILINE)
        assert m is not None, name
        first = m.group(0)
        if first.count("{") == first.count("}") and first.rstrip().endswith("}"):
            out.append(first)
        else:
            end = re.compile(r"^}", re.MULTILINE).search(source, m.end())
            out.append(source[m.start():end.end()])
    return "\n".join(out)


def snapshot(root):
    """Every file and folder under root (root included) with its bytes and mtime: equal snapshots mean nothing was written."""
    if not os.path.exists(root):
        return None
    out = {}
    for d, dirs, files in os.walk(root):
        out[os.path.relpath(d, root) + os.sep] = os.stat(d).st_mtime_ns
        for name in files:
            p = os.path.join(d, name)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root)] = (f.read(), os.stat(p).st_mtime_ns)
    return out


RULES_FIXTURE = os.path.join(ROOT, "tests", "fixtures", "rules", "CLAUDE.md")
RULES_DRIVER = """param([string]$Mode, [string]$Source, [string]$Dest, [string]$Backup)
$ErrorActionPreference = 'Stop'
{HELPERS}
if ($Mode -eq 'check') { [Console]::Out.Write((Get-GlobalRulesState $Source $Dest)) }
else { [Console]::Out.Write((Install-GlobalRules $Source $Dest $Backup)) }
"""


class GlobalRulesBase:
    """~/.claude/CLAUDE.md is the repo's global/CLAUDE.md after every run; the replaced file goes to the run's backup."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "rules.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(RULES_DRIVER.replace("{HELPERS}", ps_functions("Get-GlobalRulesState", "Install-GlobalRules")))
        with open(RULES_FIXTURE, "rb") as f:
            cls.rules = f.read()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.claude = os.path.join(self.work, ".claude")
        self.dest = os.path.join(self.claude, "CLAUDE.md")
        self.backup = os.path.join(self.claude, "backups", "claude-setup-1")

    def run_rules(self, mode, source=RULES_FIXTURE):
        r = run_engine(self.engine, self.script, mode, source, self.dest, self.backup)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def get(self, path):
        with open(path, "rb") as f:
            return f.read()

    def test_a_missing_file_is_written_byte_for_byte(self):
        self.assertEqual(self.run_rules("install"), "missing")
        self.assertEqual(self.get(self.dest), self.rules)
        self.assertFalse(os.path.exists(self.backup))   # nothing was replaced

    def test_a_different_file_is_backed_up_then_replaced(self):
        self.put(self.dest, "old rules ✔\r\n".encode())
        self.assertEqual(self.run_rules("install"), "differs")
        self.assertEqual(self.get(self.dest), self.rules)
        self.assertEqual(self.get(os.path.join(self.backup, "CLAUDE.md")), "old rules ✔\r\n".encode())

    def test_a_second_run_changes_nothing(self):
        self.run_rules("install")
        before = snapshot(self.claude)
        self.assertEqual(self.run_rules("install"), "same")
        self.assertEqual(snapshot(self.claude), before)

    def test_a_missing_source_writes_nothing_and_says_so(self):
        self.put(self.dest, b"old")
        before = snapshot(self.claude)
        self.assertEqual(self.run_rules("install", os.path.join(self.work, "global", "CLAUDE.md")), "no source")
        self.assertEqual(snapshot(self.claude), before)

    def test_the_check_reports_and_writes_nothing(self):
        self.assertEqual(self.run_rules("check"), "missing")
        self.assertFalse(os.path.exists(self.claude))
        self.put(self.dest, b"old")
        before = snapshot(self.claude)
        self.assertEqual(self.run_rules("check"), "differs")
        self.assertEqual(snapshot(self.claude), before)
        self.put(self.dest, self.rules)
        self.assertEqual(self.run_rules("check"), "same")
        self.assertEqual(self.run_rules("check", os.path.join(self.work, "nope.md")), "no source")


per_engine(GlobalRulesBase, globals())


BACKUP_DRIVER = """param([string]$ClaudeDir, [string]$ClaudeJson, [string]$Backup)
$ErrorActionPreference = 'Stop'
{HELPERS}
Backup-ClaudeConfig $ClaudeDir $ClaudeJson $Backup
"""


class ClaudeConfigBackupBase:
    """Step 1's backup, which a -Project run makes too: the files a run can change, copied into the run's folder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "backup.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(BACKUP_DRIVER.replace("{HELPERS}", ps_functions("Backup-ClaudeConfig")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.claude = os.path.join(self.work, ".claude")
        self.claude_json = os.path.join(self.work, ".claude.json")
        self.backup = os.path.join(self.claude, "backups", "claude-setup-1")

    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def run_backup(self):
        r = run_engine(self.engine, self.script, self.claude, self.claude_json, self.backup)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def files(self, root):
        return {k.replace(os.sep, "/"): v[0] for k, v in (snapshot(root) or {}).items() if not k.endswith(os.sep)}

    def test_the_config_the_plugin_records_and_claude_json_are_copied(self):
        held = {"CLAUDE.md": b"rules", "settings.json": b"{}", "statusbar.py": b"bar", "statusline.py": b"line",
                "keybindings.json": b"[]", "claude-setup-state.json": b"{}", "agents/old.md": b"agent",
                "plugins/known_marketplaces.json": b"{\"m\":1}", "plugins/installed_plugins.json": b"{\"p\":1}"}
        for name, data in held.items():
            self.put(os.path.join(self.claude, *name.split("/")), data)
        self.put(os.path.join(self.claude, "plugins", "cache", "big.bin"), b"plugin")   # the plugins themselves stay out
        self.put(os.path.join(self.claude, "skills", "s", "SKILL.md"), b"skill")
        self.put(self.claude_json, b"{\"numStartups\":1}")
        self.run_backup()
        self.assertEqual(self.files(self.backup), dict(held, **{"claude.json": b"{\"numStartups\":1}"}))

    def test_a_pc_with_none_of_them_gets_an_empty_folder(self):
        os.makedirs(self.claude)
        self.run_backup()
        self.assertEqual(self.files(self.backup), {})
        self.assertTrue(os.path.isdir(self.backup))


per_engine(ClaudeConfigBackupBase, globals())


WORKFLOWS_DRIVER = """param([string]$Mode, [string]$Source, [string]$Dest)
$ErrorActionPreference = 'Stop'
{HELPERS}
$files = if ($Mode -eq 'check') { @(Get-WorkflowsState $Source $Dest) } else { @(Install-Workflows $Source $Dest) }
$row = Get-WorkflowsRow (Get-WorkflowsState $Source $Dest)   # the table reads again after the install, as the installer's
[Console]::Out.Write((ConvertTo-Json -InputObject ([pscustomobject]@{ Files = @($files | ForEach-Object { [pscustomobject]@{ Name = $_.Name; State = $_.State } }); Row = $row }) -Compress -Depth 5))
"""


class WorkflowsBase:
    """Each workflows/*.js is in ~/.claude/workflows/ after every run, byte for byte; a workflow the user added there stays."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "workflows.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(WORKFLOWS_DRIVER.replace("{HELPERS}", ps_functions("Get-WorkflowsState", "Install-Workflows", "Get-WorkflowsRow")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.source = os.path.join(self.work, "claude-setup", "workflows")
        self.dest = os.path.join(self.work, ".claude", "workflows")
        self.a = "export const meta = {\"name\": \"a\"}\r\n// ✔ CRLF and UTF-8 stay as they are\r\n".encode()
        self.b = b"export const meta = {\"name\": \"b\"}\n"
        self.put(os.path.join(self.source, "a.js"), self.a)
        self.put(os.path.join(self.source, "b.js"), self.b)

    def run_workflows(self, mode, source=None):
        r = run_engine(self.engine, self.script, mode, source or self.source, self.dest)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def states(self, out):
        return {f["Name"]: f["State"] for f in out["Files"]}

    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def get(self, path):
        with open(path, "rb") as f:
            return f.read()

    def test_each_workflow_is_copied_byte_for_byte(self):
        out = self.run_workflows("install")
        self.assertEqual(self.states(out), {"a.js": "missing", "b.js": "missing"})
        self.assertEqual(self.get(os.path.join(self.dest, "a.js")), self.a)
        self.assertEqual(self.get(os.path.join(self.dest, "b.js")), self.b)
        self.assertEqual(out["Row"], {"Actual": "a.js same; b.js same", "Ok": True})

    def test_a_second_run_changes_nothing(self):
        self.run_workflows("install")
        before = snapshot(self.dest)
        out = self.run_workflows("install")
        self.assertEqual(self.states(out), {"a.js": "same", "b.js": "same"})
        self.assertEqual(snapshot(self.dest), before)

    def test_a_changed_workflow_is_overwritten_and_the_users_own_files_stay(self):
        self.put(os.path.join(self.dest, "a.js"), b"// an older a.js\n")
        mine = os.path.join(self.dest, "mine.js")
        self.put(mine, b"export const meta = {\"name\": \"mine\"}\n")
        self.put(os.path.join(self.dest, "notes.txt"), b"mine too\n")
        out = self.run_workflows("install")
        self.assertEqual(self.states(out), {"a.js": "differs", "b.js": "missing"})   # only ours are reported
        self.assertEqual(self.get(os.path.join(self.dest, "a.js")), self.a)
        self.assertEqual(self.get(mine), b"export const meta = {\"name\": \"mine\"}\n")
        self.assertEqual(sorted(os.listdir(self.dest)), ["a.js", "b.js", "mine.js", "notes.txt"])
        self.assertEqual(out["Row"]["Ok"], True)

    def test_only_the_js_files_at_the_top_of_workflows_are_ours(self):
        # The engine loads only *.js from the folder itself.
        self.put(os.path.join(self.source, "README.md"), b"about\n")
        self.put(os.path.join(self.source, "a.json"), b"{}\n")
        self.put(os.path.join(self.source, "lib", "c.js"), b"// a helper\n")
        out = self.run_workflows("install")
        self.assertEqual(sorted(self.states(out)), ["a.js", "b.js"])
        self.assertEqual(sorted(os.listdir(self.dest)), ["a.js", "b.js"])

    def test_the_check_reports_missing_and_different_files_and_writes_nothing(self):
        out = self.run_workflows("check")
        self.assertEqual(self.states(out), {"a.js": "missing", "b.js": "missing"})
        self.assertEqual(out["Row"], {"Actual": "a.js missing; b.js missing", "Ok": False})
        self.assertFalse(os.path.exists(self.dest))
        self.put(os.path.join(self.dest, "a.js"), self.a.replace(b"\r\n", b"\n"))   # the same text, other line ends
        self.put(os.path.join(self.dest, "b.js"), self.b)
        before = snapshot(self.dest)
        out = self.run_workflows("check")
        self.assertEqual(out["Row"], {"Actual": "a.js differs; b.js same", "Ok": False})
        self.assertEqual(snapshot(self.dest), before)

    def test_a_clone_without_workflows_copies_nothing(self):
        out = self.run_workflows("install", os.path.join(self.work, "nope"))
        self.assertEqual(out["Files"], [])
        self.assertEqual(out["Row"]["Ok"], True)
        self.assertFalse(os.path.exists(self.dest))

    def test_the_repos_workflows_are_what_ships(self):
        out = self.run_workflows("check", os.path.join(ROOT, "workflows"))
        ours = sorted(n for n in os.listdir(os.path.join(ROOT, "workflows")) if n.endswith(".js"))
        self.assertIn("setup-review.js", ours)
        self.assertEqual(sorted(self.states(out)), ours)
        self.assertFalse(os.path.exists(self.dest))


per_engine(WorkflowsBase, globals())


LINT_DRIVER = r"""param([string]$Mode)
$ErrorActionPreference = 'Stop'
{HELPERS}
function Write-Log($line) { Add-Content -LiteralPath $env:FAKE_LOG -Value $line }
$fakeRuff = {
  Write-Log ('ruff ' + ($args -join ' '))
  if (Test-Path -LiteralPath $env:FAKE_RUFF_MARK) { Write-Output ('ruff ' + (Get-Content -LiteralPath $env:FAKE_RUFF_MARK)); $global:LASTEXITCODE = 0; return }
  if ($env:FAKE_RUFF -eq 'exit1') { $global:LASTEXITCODE = 1; return }
  throw [System.Management.Automation.CommandNotFoundException]::new('ruff')   # as & ruff does when it is not installed
}
$fakeWinget = {
  Write-Log ('winget ' + ($args -join ' '))
  if ($env:FAKE_WINGET -eq 'missing') { throw [System.Management.Automation.CommandNotFoundException]::new('winget') }
  # winget refusing a user-scope package from an administrator token, in words the install must not read.
  if ($env:FAKE_WINGET -eq 'admin') { Write-Output 'Vorgang nicht zulaessig'; $global:LASTEXITCODE = -1978335107; return }
  if ($env:FAKE_WINGET -eq 'ok') { Set-Content -LiteralPath $env:FAKE_RUFF_MARK -Value '0.17.1'; $global:LASTEXITCODE = 0 } else { Write-Output 'No package found'; $global:LASTEXITCODE = 1 }
}
$r = switch ($Mode) {
  'ruff-version' { [pscustomobject]@{ Version = (Get-RuffVersion $fakeRuff) } }
  'ruff-install' { Install-Ruff $fakeRuff $fakeWinget { Write-Log 'refresh path' } -elevated ($env:FAKE_ELEVATED -eq '1') }
}
[Console]::Out.Write(($r | ConvertTo-Json -Compress))
"""


class LintTargetTest(unittest.TestCase):
    def test_ruff_targets_the_oldest_python_the_python_row_accepts(self):
        # #115 item 4: ruff at py313 let 3.12-only syntax (a reused quote inside an f-string) past the edit check, while
        # the installer accepted an older Python, where the code would then fail to parse. The status bar check that
        # held 3.10 went with #324 (spec #317, Q46), so ruff follows the `Python version` row's floor, the suite's
        # 3.11 since #250 decision 9.
        text = read("install.ps1")
        self.assertNotRegex(text, r"sys\.version_info")
        floor = re.search(r"(?ms)^function Get-PythonVersionRow\b.*?^  \$min = '(\d+)\.(\d+)'$", text)
        self.assertIsNotNone(floor)
        target = re.search(r'(?m)^target-version = "py(\d+)"$', read("ruff.toml"))
        self.assertIsNotNone(target)
        self.assertEqual(target.group(1), floor.group(1) + floor.group(2))


class LintToolsBase:
    """ruff, which the builders' check hooks run on every PC: installed when missing, left when present."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "lint.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(LINT_DRIVER.replace("{HELPERS}", ps_functions(
                "Get-RuffVersion", "Get-WingetAdminRefusal", "Install-Ruff")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.log = os.path.join(self.work, "calls.log")
        open(self.log, "w").close()
        self.env = dict(engine_env(self.engine[0]), FAKE_LOG=self.log,
                        FAKE_RUFF_MARK=os.path.join(self.work, "ruff-installed"))

    def run_lint(self, mode, **fakes):
        env = dict(self.env, **fakes)
        r = run_ps(self.engine[1] + [self.script, mode], env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def calls(self, prefix):
        with open(self.log, encoding="utf-8") as f:
            return [l.strip() for l in f if l.startswith(prefix)]

    def test_ruffs_version_is_read_and_a_missing_or_failing_ruff_has_none(self):
        self.assertEqual(self.run_lint("ruff-version")["Version"], "")
        self.assertEqual(self.run_lint("ruff-version", FAKE_RUFF="exit1")["Version"], "")
        with open(self.env["FAKE_RUFF_MARK"], "w", encoding="utf-8") as f:
            f.write("0.17.1\n")
        self.assertEqual(self.run_lint("ruff-version")["Version"], "0.17.1")

    def test_a_missing_ruff_is_installed_through_winget_once(self):
        out = self.run_lint("ruff-install", FAKE_WINGET="ok")
        self.assertEqual((out["Action"], out["Version"]), ("installed", "0.17.1"), out)
        self.assertEqual(self.calls("winget"), [
            "winget install --id astral-sh.ruff -e --silent --accept-package-agreements --accept-source-agreements"])
        self.assertEqual(self.calls("refresh"), ["refresh path"])
        out = self.run_lint("ruff-install", FAKE_WINGET="ok")
        self.assertEqual(out["Action"], "none", out)
        self.assertEqual(len(self.calls("winget")), 1)   # the second run calls no winget

    def test_a_failed_or_missing_winget_is_a_failure_with_its_reason(self):
        for winget in ("fail", "missing"):
            with self.subTest(winget=winget):
                out = self.run_lint("ruff-install", FAKE_WINGET=winget)
                self.assertEqual((out["Action"], out["Version"]), ("failed", ""), out)
                self.assertTrue(out["Error"], out)

    def test_winget_refusing_ruff_from_an_administrator_token_names_the_cause(self):
        # astral-sh.ruff is a user-scope portable, as resvg and pastel are (#197 review): winget's 0x8A15007D, matched by
        # the code, gets the designer tools' wording, by whether this run is elevated. An elevated run with UAC off still
        # lets winget try, and install.
        for elevated, start in (("1", ("ruff: the install runs as administrator, and winget installs ruff only for your "
                                       "user from a normal terminal: open one without admin and run the install again")),
                                ("", "ruff: winget ran as administrator (0x8A15007D) though the install does not")):
            with self.subTest(elevated=elevated):
                out = self.run_lint("ruff-install", FAKE_WINGET="admin", FAKE_ELEVATED=elevated)
                self.assertEqual((out["Action"], out["Version"]), ("refused", ""), out)
                self.assertTrue(out["Error"].startswith(start), out)
        out = self.run_lint("ruff-install", FAKE_WINGET="ok", FAKE_ELEVATED="1")
        self.assertEqual((out["Action"], out["Version"]), ("installed", "0.17.1"), out)
        self.assertEqual(len(self.calls("winget")), 3)


per_engine(LintToolsBase, globals())


# The designer's local tools (#198): Python 3.13 (winget, reached only through `py -3.13`), rembg under it (pip), and
# Playwright with its Chromium in a designer-tools folder (npm, then npx). Each fake CLI logs its call and keeps its state
# as marks in FAKE_STATE: 'py313' (Python 3.13 is there), 'rembg' (pip installed it), 'chrome.exe' (npx's Chromium).
DESIGNER_DRIVER = r"""param([string]$Mode, [string]$Dir)
$ErrorActionPreference = 'Stop'
{HELPERS}
function Write-Log($line) { Add-Content -LiteralPath $env:FAKE_LOG -Value $line }
function Get-Mark($name) { Join-Path $env:FAKE_STATE $name }
$fakePy = {
  Write-Log ('py ' + ($args -join ' '))
  if ($env:FAKE_PY -eq 'missing') { throw [System.Management.Automation.CommandNotFoundException]::new('py') }
  $cmd = $args -join ' '
  $global:LASTEXITCODE = 0
  if (-not (Test-Path -LiteralPath (Get-Mark 'py313'))) {
    # What the launcher prints for a minor it has no runtime for (seen for 3.12 on 2026-12-04).
    Write-Output 'No runtime installed that matches 3.13'; $global:LASTEXITCODE = -1610612730; return
  }
  if ($cmd -like '-3.13 -c *') { Write-Output '3.13.17' }
  elseif ($cmd -eq '-3.13 -m pip show rembg') {
    if (Test-Path -LiteralPath (Get-Mark 'rembg')) { Write-Output 'Name: rembg'; Write-Output 'Version: 2.0.88' }
    else { Write-Output 'WARNING: Package(s) not found: rembg'; $global:LASTEXITCODE = 1 }
  } elseif ($cmd -eq '-3.13 -m pip install rembg[cpu,cli]') {
    if ($env:FAKE_PIP -eq 'fail') { Write-Output 'ERROR: No matching distribution found'; $global:LASTEXITCODE = 1; return }
    Set-Content -LiteralPath (Get-Mark 'rembg') -Value 'x'
  } else { Write-Output "unknown command: $cmd"; $global:LASTEXITCODE = 2 }
}
$fakeWinget = {
  Write-Log ('winget ' + ($args -join ' '))
  if ($env:FAKE_WINGET -eq 'missing') { throw [System.Management.Automation.CommandNotFoundException]::new('winget') }
  if ($env:FAKE_WINGET -eq 'ok') { Set-Content -LiteralPath (Get-Mark 'py313') -Value 'x'; $global:LASTEXITCODE = 0 }
  else { Write-Output 'Installer failed with exit code: 1602'; $global:LASTEXITCODE = 1 }
}
# npm, npx and node work in the folder they are run in, as the real ones do.
$fakeNpm = {
  Write-Log ('npm ' + ($args -join ' ') + ' in ' + (Get-Location).Path)
  if ($env:FAKE_NPM -eq 'fail') { Write-Output 'npm ERR! network'; $global:LASTEXITCODE = 1; return }
  New-Item -ItemType Directory -Force 'node_modules\playwright' | Out-Null
  Set-Content -LiteralPath 'node_modules\playwright\package.json' -Value '{"name":"playwright","version":"1.65.2"}'
  $global:LASTEXITCODE = 0
}
$fakeNpx = {
  Write-Log ('npx ' + ($args -join ' ') + ' in ' + (Get-Location).Path)
  if ($env:FAKE_NPX -eq 'fail') { Write-Output 'Error: Download failed: server returned code 503'; $global:LASTEXITCODE = 1; return }
  Set-Content -LiteralPath (Get-Mark 'chrome.exe') -Value 'x'
  $global:LASTEXITCODE = 0
}
$fakeNode = {
  Write-Log ('node ' + ($args -join ' ') + ' in ' + (Get-Location).Path)
  if ($env:FAKE_NODE -eq 'missing') { throw [System.Management.Automation.CommandNotFoundException]::new('node') }
  if (-not (Test-Path -LiteralPath 'node_modules\playwright')) { Write-Output "Error: Cannot find module 'playwright'"; $global:LASTEXITCODE = 1; return }
  Write-Output (Get-Mark 'chrome.exe'); $global:LASTEXITCODE = 0   # where Chromium belongs, there or not
}
$r = switch ($Mode) {
  'pw-state' { Get-PlaywrightState $Dir $fakeNode }
  'pw-install' { Install-Playwright $Dir $fakeNpm $fakeNpx $fakeNode }
  'rows' { ,@(Get-DesignerToolRows $fakePy $Dir $fakeNode) }
  'py-version' { [pscustomobject]@{ Version = (Get-Py313Version $fakePy) } }
  'py-install' { Install-Py313 $fakePy $fakeWinget { Write-Log 'refresh path' } }
  'rembg-version' { [pscustomobject]@{ Version = (Get-RembgVersion $fakePy) } }
  'rembg-install' { Install-Rembg $fakePy }
}
[Console]::Out.Write(($r | ConvertTo-Json -Compress))
"""


class DesignerToolsBase:
    """The designer's local tools on a fresh PC: each installed when missing and left when present, with -Check rows."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "designer.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(DESIGNER_DRIVER.replace("{HELPERS}", ps_functions(
                "Read-Utf8", "Write-Utf8NoBom", "Get-Py313Version", "Install-Py313", "Get-RembgVersion", "Install-Rembg",
                "Get-PlaywrightState", "Install-Playwright", "Get-DesignerToolRows")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.state = os.path.join(self.work, "state")
        os.makedirs(self.state)
        self.dir = os.path.join(self.work, "designer-tools")   # not there yet, as on a fresh PC
        self.log = os.path.join(self.work, "calls.log")
        open(self.log, "w").close()
        self.env = dict(engine_env(self.engine[0]), FAKE_LOG=self.log, FAKE_STATE=self.state)

    def run_tools(self, mode, **fakes):
        r = run_ps(self.engine[1] + [self.script, mode, self.dir], dict(self.env, **fakes))
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        return json.loads(r.stdout)

    def calls(self, prefix):
        with open(self.log, encoding="utf-8") as f:
            return [l.strip() for l in f if l.startswith(prefix)]

    def test_a_missing_python_313_is_installed_through_winget_once_without_touching_path(self):
        self.assertEqual(self.run_tools("py-version")["Version"], "")
        out = self.run_tools("py-install", FAKE_WINGET="ok")
        self.assertEqual((out["Action"], out["Version"]), ("installed", "3.13.17"), out)
        # The default installer prepends Python313 to PATH, so `python` would become 3.13 for every tool the setup runs
        # (the hooks and tests call `python`): the override keeps the user-scope switches with PrependPath=0.
        self.assertEqual(self.calls("winget"), [(
            "winget install -e --id Python.Python.3.13 --scope user --source winget --accept-package-agreements"
            " --accept-source-agreements --disable-interactivity --override /quiet InstallAllUsers=0 PrependPath=0")])
        self.assertEqual(self.calls("refresh"), ["refresh path"])
        out = self.run_tools("py-install", FAKE_WINGET="ok")
        self.assertEqual((out["Action"], out["Version"]), ("none", "3.13.17"), out)
        self.assertEqual(len(self.calls("winget")), 1)   # the second run calls no winget

    def test_a_failed_winget_or_a_missing_launcher_is_a_failure_with_its_reason(self):
        cases = (({"FAKE_WINGET": "fail"}, "1602"), ({"FAKE_WINGET": "missing"}, "winget"),
                 ({"FAKE_WINGET": "ok", "FAKE_PY": "missing"}, "Python.Python.3.13"))   # the last leaves 3.13 installed
        for fakes, reason in cases:
            with self.subTest(**fakes):
                out = self.run_tools("py-install", **fakes)
                self.assertEqual((out["Action"], out["Version"]), ("failed", ""), out)
                self.assertIn("Python.Python.3.13", out["Error"])
                self.assertIn(reason, out["Error"])

    def test_rembg_is_installed_under_python_313_once_and_no_model_is_fetched(self):
        open(os.path.join(self.state, "py313"), "w").close()
        self.assertEqual(self.run_tools("rembg-version")["Version"], "")
        out = self.run_tools("rembg-install")
        self.assertEqual((out["Action"], out["Version"]), ("installed", "2.0.88"), out)
        self.assertIn("py -3.13 -m pip install rembg[cpu,cli]", self.calls("py"))
        self.assertEqual([c for c in self.calls("py") if "rembg d" in c or "birefnet" in c], [])   # the first run fetches it
        out = self.run_tools("rembg-install")
        self.assertEqual((out["Action"], out["Version"]), ("none", "2.0.88"), out)
        self.assertEqual(len([c for c in self.calls("py") if " install " in c]), 1)   # the second run installs nothing

    def test_rembg_without_python_313_or_with_a_failed_pip_is_a_failure_with_its_reason(self):
        out = self.run_tools("rembg-install")
        self.assertEqual((out["Action"], out["Version"]), ("failed", ""), out)
        self.assertIn("no Python 3.13", out["Error"])
        self.assertEqual([c for c in self.calls("py") if " install " in c], [])
        open(os.path.join(self.state, "py313"), "w").close()
        out = self.run_tools("rembg-install", FAKE_PIP="fail")
        self.assertEqual((out["Action"], out["Version"]), ("failed", ""), out)
        self.assertIn("No matching distribution", out["Error"])

    def assertSamePath(self, got, want):
        self.assertEqual(os.path.normcase(os.path.realpath(got)), os.path.normcase(os.path.realpath(want)))

    def in_dir(self, call):
        """A call's arguments, after checking it ran in the designer-tools folder."""
        args, cwd = call.split(" in ", 1)
        self.assertSamePath(cwd, self.dir)
        return args

    def test_a_fresh_pc_gets_playwright_and_chromium_in_the_designer_tools_folder_once(self):
        out = self.run_tools("pw-state")
        self.assertEqual((out["State"], out["Version"], out["Browser"]), ("missing", "", ""), out)
        out = self.run_tools("pw-install")
        self.assertEqual((out["Action"], out["State"], out["Version"]), ("installed", "ok", "1.65.2"), out)
        self.assertSamePath(out["Browser"], os.path.join(self.state, "chrome.exe"))
        self.assertEqual([self.in_dir(c) for c in self.calls("npm")], ["npm install playwright --no-audit --no-fund"])
        self.assertEqual([self.in_dir(c) for c in self.calls("npx")], ["npx playwright install chromium"])
        with open(os.path.join(self.dir, "package.json"), encoding="utf-8") as f:
            self.assertTrue(json.load(f)["private"])   # npm's own project file, so npm install keeps to the folder
        out = self.run_tools("pw-install")
        self.assertEqual((out["Action"], out["State"]), ("none", "ok"), out)
        self.assertEqual((len(self.calls("npm")), len(self.calls("npx"))), (1, 1))   # the second run installs nothing

    def test_playwright_without_its_chromium_gets_only_the_browser_and_keeps_its_package_json(self):
        self.run_tools("pw-install", FAKE_NPX="fail")
        pkg = os.path.join(self.dir, "package.json")
        with open(pkg, "w", encoding="utf-8") as f:
            f.write('{"dependencies": {"playwright": "^1.65.2"}}\n')   # this PC's own, from the 2026-12-04 probe
        out = self.run_tools("pw-state")
        self.assertEqual((out["State"], out["Version"], out["Browser"]), ("no chromium", "1.65.2", ""), out)
        out = self.run_tools("pw-install")
        self.assertEqual((out["Action"], out["State"]), ("installed", "ok"), out)
        self.assertEqual(len(self.calls("npm")), 1)   # the first run's: the second ran only npx
        self.assertEqual(len(self.calls("npx")), 2)
        with open(pkg, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"dependencies": {"playwright": "^1.65.2"}}\n')

    def test_a_failed_npm_or_npx_is_a_failure_with_its_reason(self):
        out = self.run_tools("pw-install", FAKE_NPM="fail")
        self.assertEqual((out["Action"], out["State"]), ("failed", "missing"), out)
        self.assertIn("npm ERR! network", out["Error"])
        self.assertEqual(self.calls("npx"), [])   # no browser for a Playwright that is not there
        out = self.run_tools("pw-install", FAKE_NPX="fail")
        self.assertEqual((out["Action"], out["State"]), ("failed", "no chromium"), out)
        self.assertIn("503", out["Error"])
        out = self.run_tools("pw-state", FAKE_NODE="missing")
        self.assertEqual(out["State"], "no chromium", out)

    def test_reading_the_state_writes_nothing(self):
        self.assertEqual(self.run_tools("pw-state")["State"], "missing")
        self.assertFalse(os.path.exists(self.dir))
        self.run_tools("pw-install")
        before = snapshot(self.dir)
        self.assertEqual(self.run_tools("pw-state")["State"], "ok")
        self.assertEqual(snapshot(self.dir), before)

    def rows(self, **fakes):
        return {r["Name"]: (r["Actual"], r["Status"]) for r in self.run_tools("rows", **fakes)}

    def test_the_check_has_a_row_for_each_tool_that_fails_while_it_is_missing(self):
        self.assertEqual(self.rows(), {"Python 3.13": ("not found", "FAIL"), "rembg": ("no Python 3.13", "FAIL"),
                                       "Playwright": ("not found", "FAIL")})
        open(os.path.join(self.state, "py313"), "w").close()
        self.run_tools("pw-install", FAKE_NPX="fail")
        self.assertEqual(self.rows(), {"Python 3.13": ("3.13.17", "ok"), "rembg": ("not found", "FAIL"),
                                       "Playwright": ("1.65.2, no Chromium", "FAIL")})
        self.run_tools("rembg-install")
        self.run_tools("pw-install")
        before = (snapshot(self.dir), snapshot(self.state), len(self.calls("npm")), len(self.calls("npx")))
        self.assertEqual(self.rows(), {"Python 3.13": ("3.13.17", "ok"), "rembg": ("rembg 2.0.88", "ok"),
                                       "Playwright": ("1.65.2, Chromium found", "ok")})
        self.assertEqual((snapshot(self.dir), snapshot(self.state), len(self.calls("npm")), len(self.calls("npx"))), before)
        self.assertEqual([c for c in self.calls("py") if " install " in c], ["py -3.13 -m pip install rembg[cpu,cli]"])
        [expected] = [r["Expected"] for r in self.run_tools("rows") if r["Name"] == "Playwright"]
        self.assertIn(self.dir, expected)   # the row names the folder it reads


per_engine(DesignerToolsBase, globals())


class DesignerToolsStaticTest(unittest.TestCase):
    def test_the_install_puts_the_tools_in_and_the_check_only_reads_them(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        block = text[start:text.index("# 11. Verify")]
        self.assertIn("$designerTools = Join-Path $env:LOCALAPPDATA 'designer-tools'\n", text[:start])
        py = block.index("= Install-Py313 $pyCli $wingetCli ")
        self.assertLess(py, block.index("= Install-Rembg $pyCli"))   # rembg goes under the 3.13 the step before installs
        self.assertIn("= Install-Playwright $designerTools $npmCli $npxCli $nodeCli", block)
        tail = text[text.index("# 11. Verify"):]
        self.assertIn("$sameRows += Get-DesignerToolRows $pyCli $designerTools $nodeCli", tail)
        for name in ("Install-Py313", "Install-Rembg", "Install-Playwright"):
            self.assertNotIn(name, tail)   # -Check writes nothing



# The designer's command-line tools (#197): each case lifts these functions, gives them scratch folders for
# %LOCALAPPDATA%, %ProgramFiles% and %APPDATA%, and fakes for winget, npm, the download, the PATH lookup and the user
# Path. The fake winget puts each id's exe where $in.lands says that id's real install puts it.
DESIGNER_CLI_FUNCTIONS = ("Format-DirKey", "Add-UserPathEntry", "Add-EnvironmentBroadcastType", "Get-DesignerTools", "Find-DesignerTool",
                      "Get-WingetAdminRefusal", "Install-DesignerTool", "Get-DesignerToolRow", "Get-PhotoshopRow")
DESIGNER_CLI_FAKES = r"""
$fakeWinget = {
  Add-Content -LiteralPath $in.log -Value ('winget ' + ($args -join ' '))
  if ($in.winget -eq 'missing') { throw [System.Management.Automation.CommandNotFoundException]::new('winget') }
  if ($in.winget -eq 'fail') { Write-Output 'Installer failed with exit code: 1602'; $global:LASTEXITCODE = 1602; return }
  # winget refusing a user-scope package from an administrator token, in words the install must not read.
  if ($in.winget -eq 'admin') { Write-Output 'Vorgang nicht zulaessig'; $global:LASTEXITCODE = -1978335107; return }
  if ($args[0] -eq 'upgrade') {
    # The exit codes winget gave on this PC on 2026-12-04 (agent-wiki shared/notes/windows, designer local tools).
    if ($in.upgrade -eq 'current') { Write-Output 'No available upgrade found.'; $global:LASTEXITCODE = -1978335189; return }
    if ($in.upgrade -eq 'other') { Write-Output 'No installed package found matching input criteria.'; $global:LASTEXITCODE = -1978335212; return }
    if ($in.upgrade -eq 'fail') { Write-Output 'Installer failed with exit code: 1602'; $global:LASTEXITCODE = 1602; return }
    # A newer version: its installer takes the old version's folder away and puts the new one where $in.lands says.
    Get-ChildItem -LiteralPath $in.pf -Directory -Filter 'ImageMagick-*' | Remove-Item -Recurse -Force
  }
  $id = $args[[array]::IndexOf($args, '--id') + 1]
  $file = [string]$in.lands.$id
  New-Item -ItemType Directory -Force -Path (Split-Path $file) | Out-Null
  Set-Content -LiteralPath $file -Value 'x'
  $global:LASTEXITCODE = 0
}
$fakeNpm = {
  Add-Content -LiteralPath $in.log -Value ('npm ' + ($args -join ' '))
  if ($in.npm -eq 'missing') { throw [System.Management.Automation.CommandNotFoundException]::new('npm.cmd') }
  if ($in.npm -eq 'fail') { Write-Output 'npm ERR! network'; $global:LASTEXITCODE = 1; return }
  New-Item -ItemType Directory -Force -Path (Join-Path $in.ad 'npm') | Out-Null
  Set-Content -LiteralPath (Join-Path $in.ad 'npm\svgo.cmd') -Value 'x'
  $global:LASTEXITCODE = 0
}
$fakeDownload = {
  param([string]$url, [string]$out)
  Add-Content -LiteralPath $in.log -Value ('download ' + $url)
  if ($in.download -eq 'fail') { throw 'The remote name could not be resolved' }
  Copy-Item -LiteralPath $in.zip -Destination $out
}
$fakeWhich = { param([string]$name) if ($in.which -and $in.which.PSObject.Properties[$name]) { [string]$in.which.$name } }
$fakePath = { param([string]$dir) Add-Content -LiteralPath $in.log -Value ('path ' + $dir) }
$tools = @(Get-DesignerTools $in.lad $in.pf $in.ad)
if ($in.sha) { ($tools | Where-Object { $_.Route -eq 'zip' }).Sha256 = $in.sha }
function Invoke-Tool([string]$name) {
  $t = $tools | Where-Object { $_.Name -eq $name }
  Install-DesignerTool $t -which $fakeWhich -winget $fakeWinget -npm $fakeNpm -download $fakeDownload -addPath $fakePath -elevated ([bool]$in.elevated)
}
"""


class DesignerCliToolsBase:
    """resvg, ImageMagick 7, Inkscape, svgo, pastel and vtracer: installed when missing, skipped when present."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.lad, self.pf, self.ad = (os.path.join(self.work, n) for n in ("LocalAppData", "ProgramFiles", "AppData"))
        for d in (self.lad, self.pf, self.ad):
            os.makedirs(d)
        self.log = os.path.join(self.work, "calls.log")
        open(self.log, "w").close()
        self.lands = {
            "linebender.resvg": os.path.join(self.lad, "Microsoft", "WinGet", "Links", "resvg.exe"),
            "ImageMagick.ImageMagick": os.path.join(self.pf, "ImageMagick-7.1.2-Q16-HDRI", "magick.exe"),
            "Inkscape.Inkscape": os.path.join(self.pf, "Inkscape", "bin", "inkscape.com"),
            # No link for pastel: its exe stays in a folder named after the version, under the package's (2026-12-04).
            "sharkdp.pastel": os.path.join(self.lad, "Microsoft", "WinGet", "Packages",
                                           "sharkdp.pastel_Microsoft.Winget.Source_8wekyb3d8bbwe",
                                           "pastel-v0.12.0-x86_64-pc-windows-msvc", "pastel.exe"),
        }

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*DESIGNER_CLI_FUNCTIONS)).replace("{BODY}", DESIGNER_CLI_FAKES + body))
        path = os.path.join(driver, "in.json")
        inputs = {"log": self.log, "lad": self.lad, "pf": self.pf, "ad": self.ad, "lands": self.lands, **inputs}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def install(self, name, **inputs):
        return self.run_fn("Invoke-Tool %s" % json.dumps(name).replace('"', "'"), **inputs)

    def calls(self):
        with open(self.log, encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]

    @staticmethod
    def files(root):
        """The files under root, relative to it and sorted; [] when root is missing."""
        return sorted(os.path.relpath(os.path.join(d, n), root) for d, _, names in os.walk(root) for n in names)

    def winget(self, tool_id, scope=""):
        return ("winget install -e --id %s%s --source winget --silent --accept-package-agreements "
                "--accept-source-agreements --disable-interactivity" % (tool_id, " --scope " + scope if scope else ""))

    def test_a_missing_resvg_is_installed_through_winget_once(self):
        out = self.install("resvg")
        self.assertEqual((out["Action"], out["Path"], out["Error"]), ("installed", self.lands["linebender.resvg"], ""), out)
        self.assertEqual(self.calls(), [self.winget("linebender.resvg")])
        out = self.install("resvg")
        self.assertEqual((out["Action"], out["Path"]), ("none", self.lands["linebender.resvg"]), out)
        self.assertEqual(len(self.calls()), 1)   # the second run calls no winget

    def test_imagemagick_and_inkscape_install_at_machine_scope(self):
        # Both have only a machine installer, so winget runs it through the UAC prompt, as PowerShell 7's install does.
        for name, tool_id, exe in (("ImageMagick 7", "ImageMagick.ImageMagick", "magick.exe"),
                                   ("Inkscape", "Inkscape.Inkscape", "inkscape.com")):
            with self.subTest(name=name):
                out = self.install(name)
                self.assertEqual((out["Action"], out["Path"]), ("installed", self.lands[tool_id]), out)
                self.assertEqual(os.path.basename(out["Path"]), exe)
                self.assertEqual(self.calls()[-1], self.winget(tool_id, "machine"))

    def old_magick(self):
        """An ImageMagick 7 older than winget's, in its own version's folder."""
        magick = os.path.join(self.pf, "ImageMagick-7.1.1-Q16-HDRI", "magick.exe")
        os.makedirs(os.path.dirname(magick))
        open(magick, "w").close()
        return magick

    def upgrade(self, tool_id):
        return ("winget upgrade -e --id %s --source winget --silent --accept-package-agreements "
                "--accept-source-agreements --disable-interactivity" % tool_id)

    def test_an_older_imagemagick_7_is_upgraded_in_place_never_installed_beside(self):
        # The spec: ImageMagick 7 upgraded in place, never a second copy, by the command proven on 2026-12-04.
        self.old_magick()
        out = self.install("ImageMagick 7")
        self.assertEqual((out["Action"], out["Path"], out["Error"]),
                         ("upgraded", self.lands["ImageMagick.ImageMagick"], ""), out)
        self.assertEqual(self.calls(), [self.upgrade("ImageMagick.ImageMagick")])
        self.assertEqual(self.files(self.pf), [os.path.join("ImageMagick-7.1.2-Q16-HDRI", "magick.exe")])

    def test_an_imagemagick_7_with_nothing_newer_or_from_another_package_is_kept_not_installed_twice(self):
        # ImageMagick.Q16 (or a hand install) is still ImageMagick 7; winget has no upgrade of its id for it, and an
        # install of this id would add a second copy.
        magick = self.old_magick()
        for upgrade, note in (("current", "no newer version"), ("other", "not from winget's ImageMagick.ImageMagick")):
            with self.subTest(upgrade=upgrade):
                out = self.install("ImageMagick 7", upgrade=upgrade)
                self.assertEqual((out["Action"], out["Path"], out["Error"]), ("none", magick, ""), out)
                self.assertIn(note, out["Note"])
                self.assertEqual(self.calls()[-1], self.upgrade("ImageMagick.ImageMagick"))
        self.assertEqual(len(self.calls()), 2)
        self.assertEqual(self.files(self.pf), [os.path.join("ImageMagick-7.1.1-Q16-HDRI", "magick.exe")])

    def test_a_failed_imagemagick_upgrade_keeps_the_copy_with_its_reason(self):
        # A refused permission prompt (1602) or no winget: the old copy still works, so it stays, and the install says why.
        magick = self.old_magick()
        for inputs, reason in (({"upgrade": "fail"}, "1602"), ({"winget": "missing"}, "winget")):
            with self.subTest(**inputs):
                out = self.install("ImageMagick 7", **inputs)
                self.assertEqual((out["Action"], out["Path"]), ("kept", magick), out)
                self.assertIn("winget upgrade ImageMagick.ImageMagick", out["Error"])
                self.assertIn(reason, out["Error"])
                self.assertIn(magick, out["Error"])
        self.assertEqual(self.calls(), [self.upgrade("ImageMagick.ImageMagick")] * 2)
        self.assertEqual(self.files(self.pf), [os.path.join("ImageMagick-7.1.1-Q16-HDRI", "magick.exe")])

    def test_an_upgrade_that_leaves_no_imagemagick_7_is_a_failure(self):
        # The id's next major would take version 7's place: the skills are written for 7, so its row fails and says so.
        self.old_magick()
        self.lands["ImageMagick.ImageMagick"] = os.path.join(self.pf, "ImageMagick-8.0.0-Q16-HDRI", "magick.exe")
        out = self.install("ImageMagick 7")
        self.assertEqual((out["Action"], out["Path"]), ("failed", ""), out)
        self.assertIn("winget upgrade ImageMagick.ImageMagick left no ImageMagick 7", out["Error"])

    def test_pastel_is_found_in_its_package_folder_which_has_no_link(self):
        out = self.install("pastel")
        self.assertEqual((out["Action"], out["Path"]), ("installed", self.lands["sharkdp.pastel"]), out)
        self.assertEqual(self.calls(), [self.winget("sharkdp.pastel")])
        self.assertEqual(self.install("pastel")["Action"], "none")
        self.assertEqual(len(self.calls()), 1)

    def test_the_newest_versioned_folder_is_found_by_its_numbers_not_its_text(self):
        # As text, 7.1.9 sorts after 7.1.10; the versions are compared as numbers (one Sort-Object covers pastel's too).
        for version in ("7.1.9-Q16-HDRI", "7.1.10-Q16-HDRI", "7.0.11-Q16-HDRI"):
            magick = os.path.join(self.pf, "ImageMagick-" + version, "magick.exe")
            os.makedirs(os.path.dirname(magick))
            open(magick, "w").close()
        found = self.run_fn("Find-DesignerTool ($tools | Where-Object { $_.Name -eq 'ImageMagick 7' }) $fakeWhich")
        self.assertEqual(found, os.path.join(self.pf, "ImageMagick-7.1.10-Q16-HDRI", "magick.exe"))
        self.assertEqual(self.calls(), [])

    def test_a_tool_on_path_is_kept_whatever_installed_it(self):
        # This PC's resvg and vtracer are cargo copies in ~\.cargo\bin.
        cargo = os.path.join(self.work, "cargo", "resvg.exe")
        out = self.install("resvg", which={"resvg": cargo})
        self.assertEqual((out["Action"], out["Path"]), ("none", cargo), out)
        self.assertEqual(self.calls(), [])

    def test_a_failed_or_missing_winget_is_a_failure_with_its_reason(self):
        for winget, reason in (("fail", "1602"), ("missing", "winget")):
            with self.subTest(winget=winget):
                out = self.install("Inkscape", winget=winget)
                self.assertEqual((out["Action"], out["Path"]), ("failed", ""), out)
                self.assertIn("Inkscape.Inkscape", out["Error"])
                self.assertIn(reason, out["Error"])

    # The run from an elevated terminal (#197 live check, 2026-12-05): winget refuses a user-scope portable there
    # (0x8A15007D), and the install says how to get it. winget decides: with UAC off (EnableLUA=0) the token is an
    # administrator's too, and winget installs portables there.
    def test_an_elevated_run_still_lets_winget_install_a_user_scope_tool(self):
        out = self.install("resvg", elevated=True)
        self.assertEqual((out["Action"], out["Path"], out["Error"]), ("installed", self.lands["linebender.resvg"], ""), out)
        self.assertEqual(self.calls(), [self.winget("linebender.resvg")])

    def test_winget_refusing_an_elevated_run_says_to_run_the_install_from_a_normal_terminal(self):
        for name, tool_id in (("resvg", "linebender.resvg"), ("pastel", "sharkdp.pastel")):
            with self.subTest(name=name):
                out = self.install(name, elevated=True, winget="admin")
                self.assertEqual((out["Action"], out["Path"]), ("refused", ""), out)
                self.assertEqual(out["Error"], "%s: the install runs as administrator, and winget installs %s only for "
                                 "your user from a normal terminal: open one without admin and run the install again"
                                 % (name, name))
                self.assertEqual(self.calls()[-1], self.winget(tool_id))

    def test_an_elevated_run_keeps_a_found_tool_and_installs_the_others_as_before(self):
        # The machine installers, npm and the zip run elevated as they do from a normal terminal.
        resvg = self.lands["linebender.resvg"]
        os.makedirs(os.path.dirname(resvg))
        open(resvg, "w").close()
        out = self.install("resvg", elevated=True)
        self.assertEqual((out["Action"], out["Path"], out["Error"]), ("none", resvg, ""), out)
        self.assertEqual(self.calls(), [])
        out = self.install("Inkscape", elevated=True)
        self.assertEqual((out["Action"], out["Path"]), ("installed", self.lands["Inkscape.Inkscape"]), out)
        self.assertEqual(self.install("svgo", elevated=True)["Action"], "installed")
        zip_path, digest = self.vtracer_zip()
        self.assertEqual(self.install("vtracer", zip=zip_path, sha=digest, elevated=True)["Action"], "installed")
        bin_dir = os.path.join(self.lad, "designer-tools", "bin")
        self.assertEqual(self.calls(), [self.winget("Inkscape.Inkscape", "machine"), "npm install -g svgo",
                                        "download " + self.VTRACER_ZIP, "path " + bin_dir])

    def test_winget_refusing_an_admin_context_in_a_normal_run_names_the_cause(self):
        # winget-cli #6701: an auto-elevation tool runs winget elevated from a terminal that is not. Matched by the
        # exit code (0x8A15007D), whatever language winget prints in.
        out = self.install("pastel", winget="admin")
        self.assertEqual((out["Action"], out["Path"]), ("refused", ""), out)
        self.assertEqual(out["Error"], "pastel: winget ran as administrator (0x8A15007D) though the install does not "
                         "(an auto-elevation tool can do that), and winget installs pastel only for your user from a "
                         "normal terminal: run the install again where winget is not elevated")
        self.assertEqual(self.calls(), [self.winget("sharkdp.pastel")])

    def test_a_missing_svgo_is_installed_through_npm_once(self):
        out = self.install("svgo")
        svgo = os.path.join(self.ad, "npm", "svgo.cmd")
        self.assertEqual((out["Action"], out["Path"]), ("installed", svgo), out)
        self.assertEqual(self.calls(), ["npm install -g svgo"])
        self.assertEqual(self.install("svgo")["Action"], "none")
        self.assertEqual(len(self.calls()), 1)
        os.remove(svgo)
        for npm, reason in (("fail", "npm ERR! network"), ("missing", "npm.cmd")):
            with self.subTest(npm=npm):
                out = self.install("svgo", npm=npm)
                self.assertEqual(out["Action"], "failed", out)
                self.assertIn(reason, out["Error"])

    VTRACER_ZIP = "https://github.com/visioncortex/vtracer/releases/download/1.0.0/vtracer-x86_64-pc-windows-msvc.zip"

    def vtracer_zip(self):
        """A release-shaped zip (one vtracer.exe at its root) and its SHA-256."""
        path = os.path.join(tempfile.mkdtemp(dir=self.tmp), "vtracer.zip")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("vtracer.exe", b"MZ vtracer 1.0.0")
        return path, sha(path)

    def test_a_missing_vtracer_comes_from_the_pinned_release_zip_once(self):
        # No winget package and no cargo on a fresh PC: the release's CLI zip, checked against its SHA-256.
        zip_path, digest = self.vtracer_zip()
        out = self.install("vtracer", zip=zip_path, sha=digest)
        bin_dir = os.path.join(self.lad, "designer-tools", "bin")
        exe = os.path.join(bin_dir, "vtracer.exe")
        self.assertEqual((out["Action"], out["Path"], out["Error"]), ("installed", exe, ""), out)
        with open(exe, "rb") as f:
            self.assertEqual(f.read(), b"MZ vtracer 1.0.0")
        # The folder goes on the user Path, so a new shell runs `vtracer`; the download leaves nothing behind.
        self.assertEqual(self.calls(), ["download " + self.VTRACER_ZIP, "path " + bin_dir])
        self.assertEqual(self.files(os.path.join(self.lad, "designer-tools")), [os.path.join("bin", "vtracer.exe")])
        self.assertEqual(self.install("vtracer", zip=zip_path, sha=digest)["Action"], "none")
        self.assertEqual(len(self.calls()), 2)

    def test_a_vtracer_zip_that_is_not_the_pinned_one_installs_nothing(self):
        zip_path, _ = self.vtracer_zip()
        for download in ("ok", "fail"):
            with self.subTest(download=download):
                out = self.install("vtracer", zip=zip_path, sha="0" * 64, download=download)
                self.assertEqual((out["Action"], out["Path"]), ("failed", ""), out)
                self.assertIn("SHA-256" if download == "ok" else "could not be resolved", out["Error"])
                self.assertEqual(self.files(os.path.join(self.lad, "designer-tools")), [])
                self.assertFalse(any(c.startswith("path ") for c in self.calls()))

    def scratch_key(self, path=None, kind=None):
        """A scratch HKCU key standing in for HKCU\\Environment, with a Path value (REG_EXPAND_SZ unless kind says
        otherwise) when one is given."""
        sub = r"Software\claude-setup-test-%s" % uuid.uuid4().hex
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
            if path is not None:
                winreg.SetValueEx(k, "Path", 0, winreg.REG_EXPAND_SZ if kind is None else kind, path)
        self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, sub)
        return sub

    def user_path(self, sub):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub) as k:
            return winreg.QueryValueEx(k, "Path")

    # A fake for the WM_SETTINGCHANGE broadcast: it logs, so a test never tells every window the Path changed.
    NOTIFY = "{ Add-Content -LiteralPath $in.log -Value 'notify' }"

    def add_path(self, sub, entry, **inputs):
        return self.run_fn("Add-UserPathEntry $in.entry $in.subKey " + self.NOTIFY, entry=entry, subKey=sub, **inputs)

    def test_a_path_write_tells_windows_once_and_a_no_op_does_not(self):
        sub = self.scratch_key(r"C:\Tools")
        self.assertIs(self.add_path(sub, r"C:\b"), True)
        self.assertEqual(self.calls(), ["notify"])
        self.assertIs(self.add_path(sub, r"C:\b"), False)
        self.assertEqual(self.calls(), ["notify"])

    # An entry written with a %VARIABLE% is the folder it expands to (here CS_T, set to the scratch %LOCALAPPDATA%).
    SET_VAR = "$env:CS_T = $in.lad; "

    def test_an_entry_spelled_with_a_variable_counts_as_there(self):
        sub = self.scratch_key(r"C:\a;%CS_T%\designer-tools\bin")
        tools = os.path.join(self.lad, "designer-tools", "bin")
        self.assertIs(self.run_fn(self.SET_VAR + "Add-UserPathEntry $in.entry $in.subKey " + self.NOTIFY,
                                  entry=tools, subKey=sub), False)
        self.assertEqual(self.user_path(sub), (r"C:\a;%CS_T%\designer-tools\bin", winreg.REG_EXPAND_SZ))
        self.assertEqual(self.calls(), [])

    def test_the_broadcast_compiles_in_this_engine(self):
        # Only the type is made; nothing is sent. Twice, as one run adds more than one folder.
        body = ("$t = Add-EnvironmentBroadcastType; $u = Add-EnvironmentBroadcastType; "
                "[pscustomobject]@{ Same = [object]::ReferenceEquals($t, $u); "
                "Params = @($t.GetMethod('SendMessageTimeout').GetParameters() | ForEach-Object { $_.ParameterType.Name }) }")
        out = self.run_fn(body)
        self.assertEqual(out, {"Same": True, "Params": ["IntPtr", "UInt32", "UIntPtr", "String", "UInt32", "UInt32", "UIntPtr&"]})

    def test_the_tools_folder_joins_the_user_path_once(self):
        sub = self.scratch_key(r"%USERPROFILE%\bin;C:\Tools")
        tools = os.path.join(self.lad, "designer-tools", "bin")
        self.assertIs(self.add_path(sub, tools), True)
        self.assertEqual(self.user_path(sub), (r"%USERPROFILE%\bin;C:\Tools;" + tools, winreg.REG_EXPAND_SZ))
        # Already there, in any slash style, case or trailing slash: no write.
        self.assertIs(self.add_path(sub, tools.upper().replace("\\", "/") + "/"), False)
        self.assertEqual(self.user_path(sub), (r"%USERPROFILE%\bin;C:\Tools;" + tools, winreg.REG_EXPAND_SZ))

    def test_a_plain_string_path_stays_one_and_a_missing_path_is_made(self):
        sub = self.scratch_key("C:\\a;", winreg.REG_SZ)
        self.add_path(sub, r"C:\b")
        self.assertEqual(self.user_path(sub), (r"C:\a;C:\b", winreg.REG_SZ))
        sub = self.scratch_key()
        self.add_path(sub, r"C:\b")
        self.assertEqual(self.user_path(sub), (r"C:\b", winreg.REG_EXPAND_SZ))

    ROWS = "@($tools | ForEach-Object { Get-DesignerToolRow $_ (Find-DesignerTool $_ $fakeWhich) })"

    def test_the_check_has_a_row_per_tool_that_fails_while_it_is_missing_and_writes_nothing(self):
        before = snapshot(self.work)
        rows = self.run_fn(self.ROWS)
        self.assertEqual(snapshot(self.work), before)
        self.assertEqual([r["Name"] for r in rows], ["resvg", "ImageMagick 7", "Inkscape", "pastel", "svgo", "vtracer"])
        self.assertEqual({(r["Actual"], r["Status"]) for r in rows}, {("not found", "FAIL")})
        self.assertEqual(self.calls(), [])
        cargo = os.path.join(self.work, "cargo", "vtracer.exe")
        for exe in self.lands.values():   # where each winget install puts its exe
            os.makedirs(os.path.dirname(exe))
            open(exe, "w").close()
        rows = self.run_fn(self.ROWS, which={"vtracer": cargo})
        self.assertEqual([(r["Name"], r["Actual"], r["Status"]) for r in rows if r["Name"] != "svgo"], [
            ("resvg", self.lands["linebender.resvg"], "ok"), ("ImageMagick 7", self.lands["ImageMagick.ImageMagick"], "ok"),
            ("Inkscape", self.lands["Inkscape.Inkscape"], "ok"), ("pastel", self.lands["sharkdp.pastel"], "ok"),
            ("vtracer", cargo, "ok")])
        self.assertTrue(all(r["Expected"] for r in rows), rows)

    def photoshop_row(self, names, servers=None):
        """The row for these class key names; servers maps a ProgID to its LocalServer32 command (none: no server)."""
        lookup = "{ param([string]$progId) if ($in.servers.PSObject.Properties[$progId]) { [string]$in.servers.$progId } }"
        return self.run_fn("Get-PhotoshopRow @($in.names) %s" % lookup, names=names, servers=servers or {})

    def photoshop_exe(self, version):
        """A scratch Photoshop.exe in its own version's folder."""
        exe = os.path.join(self.pf, "Adobe", "Adobe Photoshop %s" % version, "Photoshop.exe")
        os.makedirs(os.path.dirname(exe))
        open(exe, "w").close()
        return exe

    def test_the_photoshop_row_names_the_newest_versioned_progid(self):
        # This PC's HKLM classes on 2026-12-04, plus an older side-by-side install's: the number, not the text, decides.
        names = ["PhotoDraw", "Photoshop.Application", "Photoshop.Application.99", "Photoshop.Application.210",
                 "Photoshop.Application.210.1", "Photoshop.Application.200", "Photoshop.Application.200"]
        servers = {"Photoshop.Application.99": self.photoshop_exe("2018"),
                   "Photoshop.Application.210": '"%s" /automation' % self.photoshop_exe("2026"),
                   "Photoshop.Application.200": self.photoshop_exe("2025")}
        row = self.photoshop_row(names, servers)
        self.assertEqual((row["Name"], row["Actual"], row["Status"]), ("Photoshop", "Photoshop.Application.210", "ok"), row)

    def test_a_progid_whose_exe_is_gone_is_passed_over(self):
        # A side-by-side uninstall can leave the newer ProgID registered with no exe; the designer, as PsCom.ps1 does,
        # drives the newest one whose LocalServer32 exe is there.
        gone = os.path.join(self.pf, "Adobe", "Adobe Photoshop 2026", "Photoshop.exe")
        servers = {"Photoshop.Application.210": '"%s" /automation' % gone,
                   "Photoshop.Application.200": '"%s" /automation' % self.photoshop_exe("2025")}
        row = self.photoshop_row(["Photoshop.Application.210", "Photoshop.Application.200"], servers)
        self.assertEqual((row["Actual"], row["Status"]), ("Photoshop.Application.200", "ok"), row)

    def test_a_pc_without_photoshop_keeps_its_row_and_installs_nothing(self):
        # Photoshop is the user's own install: its absence is no failure the install could fix. Stale entries alone
        # (an exe that is gone, a ProgID with no server) are no Photoshop either.
        gone = os.path.join(self.pf, "Adobe", "Adobe Photoshop 2026", "Photoshop.exe")
        for names, servers in (([], {}), (["Photoshop.Application", "Photoshop.Application.210.1", "PhotoDraw"], {}),
                               (["Photoshop.Application.210", "Photoshop.Application.220"],
                                {"Photoshop.Application.210": gone + " /automation"})):
            with self.subTest(names=names):
                row = self.photoshop_row(names, servers)
                self.assertEqual((row["Actual"], row["Status"]), ("not installed", "kept"), row)
        self.assertEqual(self.calls(), [])


per_engine(DesignerCliToolsBase, globals())


class DesignerCliToolsStaticTest(unittest.TestCase):
    def test_the_install_runs_only_without_check_and_the_rows_in_both(self):
        text = read("install.ps1")
        start = text.index(INSTALL_BLOCK)
        table = text.index("Write-Step 'Same experience'")
        self.assertTrue(start < text.index("Install-DesignerTool $", start) < table)
        tail = text[table:]
        self.assertIn("Get-DesignerToolRow $", tail)
        self.assertIn("Get-PhotoshopRow ", tail)

    def test_the_run_passes_its_own_elevation_and_prints_each_refusal_once(self):
        # The real run reads its token (true for any full administrator one, UAC off included) and hands it to the
        # winget installs of user-scope packages, for the refusal's wording. A refusal is printed in red above the
        # tool's row, which fails on its own: DONE WITH FAILURES lists each missing tool once (#220 review).
        text = read("install.ps1")
        self.assertIn("$runElevated = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]"
                      "::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)", text)
        block = text[text.index(INSTALL_BLOCK):text.index("Write-Step 'Same experience'")]
        start = block.index("Install-DesignerTool $")
        step = block[start:block.index("\n  }", start)]
        self.assertIn("-elevated $runElevated", step)
        self.assertIn("elseif ($toolNow.Action -eq 'refused') { Write-Color \"    $($toolNow.Error)\" 203 }", step)
        self.assertNotIn("$failures", step)
        self.assertIn("$ruffNow = Install-Ruff $ruffCli $wingetCli { Update-ProcessPath } -elevated $runElevated", block)
        # Not "install it by hand": winget refuses that the same way.
        self.assertIn("elseif ($ruffNow.Action -eq 'refused') { Write-Color \"    $($ruffNow.Error)\" 203 }", block)

    def test_a_real_path_write_is_broadcast_and_a_scratch_one_is_not(self):
        # The tests' scratch keys and fake notifiers keep every test from telling every window the Path changed.
        text = read("install.ps1")
        send = text.split("function Send-EnvironmentChange")[1].split("\n}")[0]
        self.assertIn("::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'Environment', 2, 5000, [ref]", send)
        body = text.split("function Add-UserPathEntry")[1].split("\n}")[0]
        self.assertIn("if ($changed) { if ($notify) { & $notify } "
                      "elseif ($subKey -eq 'Environment') { [void](Send-EnvironmentChange) } }", body)

    def test_nothing_installs_or_updates_photoshop(self):
        code = [line for line in read("install.ps1").splitlines() if not line.lstrip().startswith("#")]
        hits = [line for line in code if re.search(r"(?i)\b(winget|npm|download)\b.*\b(photoshop|adobe)", line)]
        self.assertEqual(hits, [])


# The process PATH after an install (#204 review): rebuilt from a scratch machine and user Path, never the real ones.
class ProcessPathBase:
    def refresh(self, process, machine, user, times=1, **env):
        body = ("foreach ($p in $in.env.PSObject.Properties) { Set-Item -LiteralPath ('env:' + $p.Name) -Value $p.Value }; "
                "$env:Path = $in.process; "
                "@(1..$in.times | ForEach-Object { Update-ProcessPath (Get-RegistryPath $in.machine $in.user); $env:Path })")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        script, path = os.path.join(d, "case.ps1"), os.path.join(d, "in.json")
        helpers = ps_functions("Format-DirKey", "Join-PathEntries", "Get-RegistryPath", "Update-ProcessPath")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", helpers).replace("{BODY}", body))
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"process": process, "machine": machine, "user": user, "times": times, "env": env}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        out = json.loads(r.stdout)   # the Path after each call; one call's comes back unwrapped
        return out if isinstance(out, list) else [out]

    def test_the_process_entries_keep_their_place_and_the_registry_ones_follow(self):
        # A venv or a version manager's shims at the front of the PATH stay in front of what winget put on it.
        out = self.refresh(r"C:\venv\Scripts;C:\Windows;C:\Users\u\bin", r"C:\Windows;C:\Tools", r"C:\Users\u\bin;C:\New")
        self.assertEqual(out, [r"C:\venv\Scripts;C:\Windows;C:\Users\u\bin;C:\Tools;C:\New"])

    def test_repeated_calls_leave_the_path_as_it_was(self):
        out = self.refresh(r"C:\Own;C:\Windows", r"C:\Windows;C:\Tools;", r"C:\New", times=8)
        self.assertEqual(set(out), {r"C:\Own;C:\Windows;C:\Tools;C:\New"})

    def test_an_entry_in_any_spelling_is_there_once(self):
        # Slash style, case, trailing slash, an empty entry, a %VARIABLE%: each counts as the folder it names.
        out = self.refresh(r"c:/tools/;C:\Own;;c:\own", r"%CS_T%\Tools;C:\Windows\\", r"C:\windows;C:\New", CS_T="C:")
        self.assertEqual(out, [r"c:/tools/;C:\Own;C:\Windows\\;C:\New"])


per_engine(ProcessPathBase, globals())


class ProcessPathStaticTest(unittest.TestCase):
    def test_every_refresh_after_an_install_rebuilds_the_path(self):
        code = [line for line in read("install.ps1").splitlines() if not line.lstrip().startswith("#")]
        self.assertEqual([line for line in code if '"$env:Path;" +' in line], [])
        self.assertEqual(len([line for line in code if re.search(r"\{ Update-ProcessPath \}", line)]), 3)


# The designer launcher (#196): the designer settings file, the `designer` command for every shell of the shell matrix,
# and the taste-notes folder. Each case runs the named install.ps1 functions on a scratch ~/.claude, a scratch bin folder
# and a scratch OneDrive folder.
DESIGNER_FUNCTIONS = ("Read-Utf8", "Write-Utf8NoBom", "Invoke-Git",
                      "Get-TextFileState", "Install-TextFile", "Get-DesignerPlugins", "Get-DesignerSettingsText",
                      "Get-DesignerSettingsRow", "ConvertTo-PosixQuoted", "Get-DesignerLauncherFiles", "Install-DesignerLauncher",
                      "Get-LauncherRows", "Get-DesignerCommandRows", "Resolve-ShellCommand", "Get-SyncFolder", "Install-TasteNotesFolder",
                      "Format-DirKey", "Join-PathEntries", "Get-RegistryPath", "Invoke-NativeWithPath")
SHELLS = (("cmd", True), ("powershell", POWERSHELL), ("pwsh", PWSH), ("git-bash", GIT_BASH))
# A first prompt with a quoted phrase and each character cmd reads as syntax (PR #300 review): a launcher that read a
# word in an `if` stopped before claude started.
PROMPT = ['make the "hello world" logo', "fix x & (y) | z", "100% done! ^ a=b", "a)b c"]
# Words with no space, which both PowerShells hand a batch file unquoted, as cmd does here. A bare ^ is not among them:
# the cmd line that runs any batch file eats it before the launcher starts.
SPACELESS = ["hi!", "a)b", "x=y", "100%", "a,b;c"]


def shell_words(shell, words):
    """words as typed in the shell: in cmd, a word with a space or a quote in quotes, each " as \\" (claude.exe's C
    runtime reads it so); in PowerShell and Git Bash, each word in single quotes."""
    if shell == "cmd":
        return " ".join('"%s"' % w.replace('"', '\\"') if not w or " " in w or '"' in w else w for w in words)
    if shell == "git-bash":
        return " ".join("'%s'" % w.replace("'", "'\\''") for w in words)
    return " ".join("'%s'" % w.replace("'", "''") for w in words)


class DesignerLauncherBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.claude = os.path.join(self.work, ".claude")

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*DESIGNER_FUNCTIONS)).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    @staticmethod
    def put(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    @staticmethod
    def get(path):
        with open(path, "rb") as f:
            return f.read()

    def row(self, r):
        return (r["Name"], r["Actual"], r["Status"])

    def settings(self, check=False):
        """What the install step found (none under check) and the `Designer settings` row after it."""
        path = os.path.join(self.claude, "designer-settings.json")
        step = "''" if check else "Install-TextFile $in.path (Get-DesignerSettingsText)"
        return path, self.run_fn("[pscustomobject]@{ Found = %s; Row = Get-DesignerSettingsRow $in.path }" % step, path=path)

    def test_the_designer_settings_file_sets_high_effort_and_turns_the_designer_plugins_on(self):
        # effort in the agent's frontmatter is ignored in --agent mode, so the settings file sets it (2.1.336). The
        # designer plugins are off at user scope (#201): this file, which only a designer session loads, turns them on.
        # Matt Pocock's plugin is not among them since #291: it is on at user scope in every session.
        path, out = self.settings()
        self.assertEqual(out["Found"], "missing")
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"effortLevel": "high", "enabledPlugins": {
                "logo-design@logo-design-skill": True, "frontend-design@claude-plugins-official": True}})
        self.assertEqual(self.row(out["Row"]), ("Designer settings", "same", "ok"))
        before = snapshot(self.claude)
        _, out = self.settings()
        self.assertEqual(out["Found"], "same")
        self.assertEqual(snapshot(self.claude), before)

    def test_a_changed_settings_file_fails_the_check_and_the_install_puts_it_back(self):
        path, out = self.settings(check=True)
        self.assertEqual(self.row(out["Row"]), ("Designer settings", "missing", "FAIL"))
        self.assertFalse(os.path.exists(self.claude))
        self.put(path, b'{"effortLevel": "medium"}\n')
        before = snapshot(self.claude)
        _, out = self.settings(check=True)
        self.assertEqual(self.row(out["Row"]), ("Designer settings", "differs", "FAIL"))
        self.assertEqual(snapshot(self.claude), before)
        _, out = self.settings()
        self.assertEqual((out["Found"], self.row(out["Row"])[2]), ("differs", "ok"))

    def launcher(self):
        """Installs the launcher into a scratch bin folder; returns the bin folder and what the step found."""
        bin_dir = os.path.join(self.work, "designer-tools", "bin")
        self.log = os.path.join(self.work, "calls.log")
        open(self.log, "w").close()
        out = self.run_fn("Install-DesignerLauncher $in.bin $in.settings $in.plugin { param([string]$dir) Add-Content -LiteralPath $in.log -Value ('path ' + $dir) }",
                          bin=bin_dir, settings=os.path.join(self.claude, "designer-settings.json"), plugin=self.plugin_copy(),
                          log=self.log)
        return bin_dir, out

    def plugin_copy(self):
        """Where the install copies the designer plugin (a scratch one, with a space and a % in its path)."""
        return os.path.join(self.claude, "claude-setup plugins 100%", "designer")

    def calls(self):
        with open(self.log, encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]

    def typed(self, shell, bin_dir, words, command="designer"):
        """The arguments a stand-in claude, first on PATH, receives when `designer <words>` (or `<command> <words>`)
        is typed in the shell. It hands them to Python, a native exe as claude.exe is, so each shell's own quoting (and
        Git Bash's argument conversion for a native program) is what is measured; words are typed as shell_words
        quotes them."""
        fake = os.path.join(self.work, "fake claude")
        record = os.path.join(fake, "record.py")
        self.put(record, b"import json, sys\nprint('ARGV ' + json.dumps(sys.argv[1:]))\n")
        self.put(os.path.join(fake, "claude.cmd"), ('@"%s" -I "%s" %%*\r\n' % (sys.executable, record)).encode())
        self.put(os.path.join(fake, "claude"), ('#!/bin/sh\nexec "%s" -I "%s" "$@"\n' % (
            sys.executable.replace("\\", "/"), record.replace("\\", "/"))).encode())
        env = dict(engine_env("powershell"), PATH=os.pathsep.join([fake, bin_dir, os.environ["PATH"]]))
        line = (command + " " + shell_words(shell, words)).rstrip()
        argv = {"cmd": '"%s" /d /c %s' % (os.environ["ComSpec"], line),
                "powershell": [POWERSHELL, "-NoProfile", "-Command", line],
                "pwsh": [PWSH, "-NoProfile", "-Command", line],
                "git-bash": [GIT_BASH, "-l", "-c", line]}[shell]
        r = run_ps(argv, env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = [line for line in r.stdout.splitlines() if line.startswith("ARGV ")]
        self.assertEqual(len(lines), 1, r.stdout + r.stderr)
        return json.loads(lines[0][5:])

    def test_typing_designer_in_each_shell_starts_the_designer_plugins_agent_with_its_settings_and_plugin(self):
        # #292 (spec #285, C22): the designer is the designer plugin's agent, loaded from the install's copy of it by
        # --plugin-dir; typed words follow as they were typed, and no /designer:loop is added after a typed prompt.
        bin_dir, out = self.launcher()
        settings = os.path.join(self.claude, "designer-settings.json")
        self.assertEqual(self.calls(), ["path " + bin_dir])   # the folder goes on the user Path
        for shell, exe in (("cmd", True), ("powershell", POWERSHELL), ("pwsh", PWSH), ("git-bash", GIT_BASH)):
            with self.subTest(shell=shell):
                if not exe:
                    self.skipTest("%s is not on this PC" % shell)
                got = self.typed(shell, bin_dir, ["a", "b c"])
                self.assertEqual(got, ["--agent", "designer:designer", "--settings", self.as_sent(shell, settings),
                                       "--plugin-dir", self.as_sent(shell, self.plugin_copy()), "a", "b c"])

    @staticmethod
    def as_sent(shell, path):
        """A path as the launcher hands it to claude: Git Bash's script writes C:/..., which claude.exe reads as it is."""
        return path.replace("\\", "/") if shell == "git-bash" else path

    def test_typing_designer_alone_in_each_shell_sends_the_loop_skill_as_the_first_turn(self):
        # A plugin agent's initialPrompt is ignored (2.1.346): the launcher sends /designer:loop, which ran as the
        # interactive first turn there, only when nothing was typed after `designer`.
        bin_dir, out = self.launcher()
        settings = os.path.join(self.claude, "designer-settings.json")
        for shell, exe in (("cmd", True), ("powershell", POWERSHELL), ("pwsh", PWSH), ("git-bash", GIT_BASH)):
            with self.subTest(shell=shell):
                if not exe:
                    self.skipTest("%s is not on this PC" % shell)
                self.assertEqual(self.typed(shell, bin_dir, []), [
                    "--agent", "designer:designer", "--settings", self.as_sent(shell, settings),
                    "--plugin-dir", self.as_sent(shell, self.plugin_copy()), "/designer:loop"])
                self.assertEqual(self.typed(shell, bin_dir, ["--continue"])[-2:],
                                 [self.as_sent(shell, self.plugin_copy()), "--continue"])

    def test_a_prompt_with_a_quoted_phrase_and_cmds_syntax_characters_reaches_claude_as_the_shell_sent_it(self):
        # PR #300 review: designer.cmd read the first word in an `if`, so a quoted phrase typed from PowerShell stopped
        # it with "The syntax of the command is incorrect." before claude started. cmd and Git Bash hand every word on
        # whole. Both PowerShells hand a batch file a word's own " as it is, which claude reads as two words: designer
        # passes on what typing the (batch file) claude itself there gives. An empty word is a typed prompt, as in bash.
        bin_dir, _ = self.launcher()
        for shell, exe in SHELLS:
            with self.subTest(shell=shell):
                if not exe:
                    self.skipTest("%s is not on this PC" % shell)
                want = PROMPT if shell in ("cmd", "git-bash") else self.typed(shell, bin_dir, PROMPT, command="claude")
                self.assertEqual(self.typed(shell, bin_dir, PROMPT)[6:], want)
                self.assertEqual(self.typed(shell, bin_dir, SPACELESS)[6:], SPACELESS)
                if shell in ("cmd", "git-bash"):   # both PowerShells drop an empty word on its way to a batch file
                    self.assertEqual(self.typed(shell, bin_dir, [""])[6:], [""])

    def command_rows(self, bin_dir, resolved):
        """The launcher's rows, each shell's lookup faked: resolved maps a shell to the path it finds ('' none, None no shell)."""
        body = ("Get-DesignerCommandRows $in.bin $in.settings $in.plugin { param([string]$shell) "
                "$p = $in.resolved.PSObject.Properties[$shell]; if ($p) { $p.Value } }")
        rows = self.run_fn(body, bin=bin_dir, settings=os.path.join(self.claude, "designer-settings.json"),
                           plugin=self.plugin_copy(), resolved=resolved)
        return {r["Name"]: (r["Expected"], r["Actual"], r["Status"]) for r in rows}

    def test_each_shell_has_a_row_that_is_ok_only_when_designer_resolves_to_the_launcher(self):
        bin_dir, _ = self.launcher()
        cmd, sh = os.path.join(bin_dir, "designer.cmd"), os.path.join(bin_dir, "designer")
        other = os.path.join(self.work, "elsewhere", "designer.cmd")
        rows = self.command_rows(bin_dir, {"powershell": cmd.upper(), "pwsh": other, "git-bash": sh, "cmd": ""})
        self.assertEqual(rows["Designer launcher"][1:], ("designer.cmd same; designer same", "ok"))
        self.assertEqual(rows["designer in Windows PowerShell"], (cmd, cmd.upper(), "ok"))   # Windows paths ignore case
        self.assertEqual(rows["designer in PowerShell 7"], (cmd, other, "FAIL"))   # another designer comes first
        self.assertEqual(rows["designer in Git Bash"], (sh, sh, "ok"))
        self.assertEqual(rows["designer in cmd"], (cmd, "not found", "FAIL"))
        self.assertEqual(len(rows), 5)

    def test_a_shell_the_pc_lacks_reads_kept_and_a_stale_launcher_fails(self):
        bin_dir, _ = self.launcher()
        self.put(os.path.join(bin_dir, "designer"), b"#!/bin/sh\nexec claude \"$@\"\n")
        before = snapshot(self.work)
        rows = self.command_rows(bin_dir, {"git-bash": None})
        self.assertEqual(rows["designer in Git Bash"][1:], ("no Git Bash", "kept"))   # its own row is the Git Bash row's
        self.assertEqual(rows["Designer launcher"][1:], ("designer.cmd same; designer differs", "FAIL"))
        self.assertEqual(snapshot(self.work), before)   # the rows read only

    def test_each_shell_is_asked_which_file_it_runs_for_designer(self):
        # Each shell starts with the Path a new shell gets from the registry (here a fake one: System32 for cmd's
        # `where`, then the launcher's folder as the user Path), not this process's, which -Check never changes.
        bin_dir, _ = self.launcher()
        exes = {"powershell": POWERSHELL, "pwsh": PWSH, "git-bash": GIT_BASH, "cmd": os.environ["ComSpec"]}
        body = ("$before = $env:Path; $probe = Get-RegistryPath $in.machine $in.bin; $r = [ordered]@{}; "
                "foreach ($s in 'powershell', 'pwsh', 'git-bash', 'cmd') { "
                "$r[$s] = Resolve-ShellCommand $s $in.exes.$s 'designer' $probe; "
                "$r[$s + ' none'] = Resolve-ShellCommand $s $in.exes.$s 'no-such-designer' $probe }; "
                "$r['no shell'] = Resolve-ShellCommand 'pwsh' (Join-Path $in.bin 'nope.exe') 'designer' $probe; "
                "$r['same'] = $env:Path -ceq $before; "
                # Only this process has the folder: a new shell would not find designer, so neither does the probe.
                "$env:Path = $in.bin + ';' + $before; $mine = $env:Path; "
                "foreach ($s in 'powershell', 'pwsh', 'git-bash', 'cmd') { $r[$s + ' process only'] = Resolve-ShellCommand $s $in.exes.$s 'designer' $in.machine }; "
                "$r['same after'] = $env:Path -ceq $mine; [pscustomobject]$r")
        out = self.run_fn(body, bin=bin_dir, exes=exes, machine=r"%SystemRoot%\System32")
        cmd, sh = os.path.join(bin_dir, "designer.cmd"), os.path.join(bin_dir, "designer")
        self.assertEqual((out["same"], out["same after"]), (True, True))
        self.assertIsNone(out["no shell"])
        for shell, want in (("powershell", cmd), ("pwsh", cmd), ("git-bash", sh), ("cmd", cmd)):
            with self.subTest(shell=shell):
                if not exes[shell]:
                    self.skipTest("%s is not on this PC" % shell)
                self.assertEqual(os.path.normcase(out[shell]), os.path.normcase(want))
                self.assertEqual(out[shell + " none"], "")
                self.assertEqual(out[shell + " process only"], "")

    @unittest.skipUnless(GIT_BASH, "Git Bash is not on this PC")
    def test_git_bash_finds_designer_on_the_given_path_under_a_login_git_bash_parent(self):
        # A login Git Bash exports ORIGINAL_PATH, its PATH as it started, and a nested login one's /etc/profile builds
        # its PATH from that copy, not from the Path it was handed. The shell matrix runs -Check from such a shell, which
        # predates the install, so the probe found no designer there (#196 live check, 2026-12-05).
        bin_dir, _ = self.launcher()
        stale = os.path.expandvars(r"%SystemRoot%\System32")
        body = ("$env:ORIGINAL_PATH = $in.stale; "
                "$found = Resolve-ShellCommand 'git-bash' $in.bash 'designer' (Get-RegistryPath $in.machine $in.bin); "
                "[pscustomobject]@{ Found = $found; Mine = $env:ORIGINAL_PATH }")
        out = self.run_fn(body, bin=bin_dir, bash=GIT_BASH, stale=stale, machine=r"%SystemRoot%\System32")
        self.assertEqual(os.path.normcase(out["Found"]), os.path.normcase(os.path.join(bin_dir, "designer")))
        self.assertEqual(out["Mine"], stale)   # this process's own copy stays

    def taste(self, onedrive, dry=False):
        return self.run_fn("Install-TasteNotesFolder (Get-SyncFolder $in.od) -DryRun:([bool]$in.dry)", od=onedrive, dry=dry)

    def test_the_taste_notes_folder_is_made_in_the_synced_claude_folder(self):
        # designer-taste (#193) keeps <OneDrive>\Claude\designer\taste.md, started from its template: only the folder is ours.
        onedrive = os.path.join(self.work, "OneDrive")
        os.makedirs(onedrive)
        folder = os.path.join(onedrive, "Claude", "designer")
        out = self.taste(onedrive, dry=True)
        self.assertEqual((out["Action"], out["Row"]["Name"], out["Row"]["Expected"], out["Row"]["Actual"], out["Row"]["Status"]),
                         ("", "Taste notes folder", folder, "missing", "FAIL"))
        self.assertEqual(os.listdir(onedrive), [])   # the check makes nothing
        out = self.taste(onedrive)
        self.assertEqual((out["Action"], out["Row"]["Actual"], out["Row"]["Status"]), ("created", "present", "ok"))
        self.assertEqual(os.listdir(folder), [])
        out = self.taste(onedrive)
        self.assertEqual((out["Action"], out["Row"]["Status"]), ("", "ok"))

    def test_a_pc_without_onedrive_makes_no_taste_notes_folder_and_reads_kept(self):
        out = self.taste(os.path.join(self.work, "no OneDrive"))
        self.assertEqual((out["Action"], out["Row"]["Actual"], out["Row"]["Status"]), ("", "no OneDrive (OneDrive is unset)", "kept"))
        self.assertFalse(os.path.exists(os.path.join(self.work, "no OneDrive")))


per_engine(DesignerLauncherBase, globals())


class DesignerLauncherStaticTest(unittest.TestCase):
    def test_the_install_puts_the_designer_in_and_the_check_only_reads_it(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        block = text[start:text.index("# 11. Verify")]
        for line in ("$designerSettings = Join-Path $claudeDir 'designer-settings.json'\n",
                     "$launcherBin = Join-Path $designerTools 'bin'\n",
                     "$designerPluginCopy = Join-Path $pluginCopiesDir 'designer'\n"):
            self.assertIn(line, text[:start])
        # Step 3 copies the designer plugin the launcher loads, and step 4b makes <OneDrive>\Claude: both come first.
        steps = [block.index(s) for s in ("Install-PluginCopy $repo $p.Path $p.Dest",
                                          "$folder = Install-SyncFolder $syncDir\n",
                                          "Install-TextFile $designerSettings (Get-DesignerSettingsText)",
                                          "Install-DesignerLauncher $launcherBin $designerSettings $designerPluginCopy ",
                                          "Install-TasteNotesFolder $syncDir\n")]
        self.assertEqual(steps, sorted(steps))
        tail = text[text.index("# 11. Verify"):]
        for call in ("Get-DesignerSettingsRow $designerSettings",
                     "Get-DesignerCommandRows $launcherBin $designerSettings $designerPluginCopy ",
                     # each shell gets the Path a new shell would, from the registry (#204 review)
                     "$newShellPath = Get-RegistryPath\n",
                     "Resolve-ShellCommand $shell $shellExes[$shell] 'designer' $newShellPath }",
                     "(Install-TasteNotesFolder $syncDir -DryRun).Row"):
            self.assertIn(call, tail)
        for name in ("Install-TextFile", "Install-DesignerLauncher", "Install-PluginCopy"):
            self.assertNotIn(name, tail)   # -Check writes nothing
        self.assertEqual(re.findall(r"Install-TasteNotesFolder \$syncDir(?! -DryRun)", tail), [])
        # #292 (C21): no agent file is installed at user level any more, and its row is gone.
        for gone in ("Install-AgentFiles", "Get-AgentFilesRow", "$agentsSource", "'Agent files'"):
            self.assertNotIn(gone, text)

    def test_both_plugins_are_copied_from_this_clones_main_into_the_user_folder_and_the_check_reads_each(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        for line in ("$pluginCopiesDir = Join-Path $claudeDir 'claude-setup-plugins'\n",
                     "$leadPluginCopy = Join-Path $pluginCopiesDir 'lead'\n",
                     "[pscustomobject]@{ Label = 'Lead plugin'; Path = 'plugins/lead'; Dest = $leadPluginCopy }\n",
                     "[pscustomobject]@{ Label = 'Designer plugin'; Path = 'plugins/designer'; Dest = $designerPluginCopy }\n"):
            self.assertIn(line, text[:start])
        block = text[start:text.index("# 11. Verify")]
        self.assertIn("foreach ($p in $pluginCopies) {\n    try {\n      $copy = Install-PluginCopy $repo $p.Path $p.Dest $pluginGit\n", block)
        tail = text[text.index("# 11. Verify"):]
        self.assertIn("foreach ($p in $pluginCopies) {\n  try { $sameRows += Get-PluginCopyRow $p.Label $repo $p.Path $p.Dest $pluginGit }", tail)
        self.assertIn("$pluginGit = [string](Get-Command git -CommandType Application ", text[:start])
        # No copy's source is a folder of the clone's working tree.
        self.assertNotIn("Source = (Join-Path $repo 'plugins", text)


# The lead launcher (#293, spec #285, stories 7 to 14 and 46): the `lead` command, run for real in a scratch git repo in
# each shell, with a stand-in claude first on PATH that records its arguments, its folder and CLAUDE_CODE_PLUGIN_DIRS.
# The files are written once, by install.ps1's own function under one engine; the shells, not the engine, run them.
LEAD_FUNCTIONS = DESIGNER_FUNCTIONS + ("Get-LeadRule", "Get-LeadSettings", "Get-LeadLauncherFiles", "Install-LeadLauncher",
                                       "Get-LeadCommandRows")


def run_lead_fn(body, **inputs):
    """Runs body after LEAD_FUNCTIONS under the first engine found, as DesignerLauncherBase.run_fn does."""
    driver = tempfile.mkdtemp()
    try:
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*LEAD_FUNCTIONS)).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        r = run_engine(ENGINES[0], script, path)
        assert r.returncode == 0 and r.stderr == "", r.stdout + r.stderr
        return json.loads(r.stdout)
    finally:
        shutil.rmtree(driver, ignore_errors=True)


@unittest.skipUnless(ENGINES and _GIT, "needs a PowerShell engine and git")
class LeadLauncherShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp(prefix="lead test "))
        cls.bin = os.path.join(cls.tmp, "designer-tools", "bin")
        cls.plugin = os.path.join(cls.tmp, "claude-setup plugins 100%", "lead")   # a space and a % in its path
        os.makedirs(cls.plugin)   # the install's copy, which lead loads
        run_lead_fn("Install-LeadLauncher $in.bin $in.plugin { param([string]$dir) }", bin=cls.bin, plugin=cls.plugin)
        # A second lead, written for a lead plugin copy that is not there (Install-PluginCopy leaves it missing without
        # git, a main branch or plugins/lead on main).
        cls.bare_bin = os.path.join(cls.tmp, "bare tools", "bin")
        cls.no_plugin = os.path.join(cls.tmp, "no copy 100%", "lead")
        run_lead_fn("Install-LeadLauncher $in.bin $in.plugin { param([string]$dir) }", bin=cls.bare_bin, plugin=cls.no_plugin)
        cls.fake = os.path.join(cls.tmp, "fake claude")
        record = os.path.join(cls.fake, "record.py")
        os.makedirs(cls.fake)
        with open(record, "w", encoding="utf-8") as f:
            # JSON keeps a non-ASCII cwd printable whatever the pipe's encoding; CP is the console's output code page
            # claude starts under, which lead must leave as it found it.
            f.write("import ctypes, json, os, sys\nprint('ARGV ' + json.dumps(sys.argv[1:]))\n"
                    "print('CWD ' + json.dumps(os.getcwd()))\n"
                    "print('DIRS ' + os.environ.get('CLAUDE_CODE_PLUGIN_DIRS', ''))\n"
                    "print('CP %d' % ctypes.windll.kernel32.GetConsoleOutputCP())\n")
        with open(os.path.join(cls.fake, "pages.py"), "w", encoding="utf-8") as f:   # the console's two code pages
            f.write("import ctypes\nk = ctypes.windll.kernel32\nprint('PAGES %d,%d' % (k.GetConsoleCP(), k.GetConsoleOutputCP()))\n")
        with open(os.path.join(cls.fake, "claude.cmd"), "wb") as f:
            f.write(('@"%s" -I "%s" %%*\r\n' % (sys.executable, record)).encode())
        with open(os.path.join(cls.fake, "claude"), "wb") as f:
            f.write(('#!/bin/sh\nexec "%s" -I "%s" "$@"\n' % (sys.executable.replace("\\", "/"), record.replace("\\", "/"))).encode())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.top = os.path.join(self.work, "acme (project) & co")   # cmd would read a bare ) or & as syntax
        os.makedirs(self.top)
        self.git("init", "-q")

    def git(self, *args, cwd=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd or self.top,
                       check=True, capture_output=True)

    def put(self, rel, data=b"{}\n"):
        path = os.path.join(self.top, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def lead_files(self, name="acme", agent=True):
        self.put(".claude/%s-settings.json" % name)
        if agent:
            self.put(".claude/agents/%s.md" % name, b"---\nname: %s\n---\n" % name.encode())

    def lead(self, shell, words, cwd=None, code_page=None, first="", then="", bin=None):
        """Types `lead <words>` in the shell, in cwd (the repo's top level by default), in a console set to code_page
        first when given (as run_ps does), with `first` typed before it and `then` after it on the same line, the lead
        in bin (self.bin by default) first on PATH after the stand-in. Returns the exit code, the output's lines other
        than the stand-in's, and what the stand-in recorded (None when claude did not run). cmd writes a line to a pipe
        in the console's code page, so the output is read in it; bash writes UTF-8."""
        env = dict(engine_env("powershell"), PATH=os.pathsep.join([self.fake, bin or self.bin, os.environ["PATH"]]),
                   CLAUDE_CODE_PLUGIN_DIRS=r"C:\given mods", GIT_CEILING_DIRECTORIES=self.tmp, CHERE_INVOKING="1")
        quoted = first + ("lead " + shell_words(shell, words)).rstrip() + then
        argv = {"cmd": '"%s" /d /c %s' % (os.environ["ComSpec"], quoted),
                "powershell": [POWERSHELL, "-NoProfile", "-Command", quoted],
                "pwsh": [PWSH, "-NoProfile", "-Command", quoted],
                "git-bash": [GIT_BASH, "-l", "-c", quoted]}[shell]
        encoding = "utf-8"
        if code_page:
            argv = '"%s" /d /s /c "chcp %d >nul && %s"' % (
                os.environ["ComSpec"], code_page, argv if isinstance(argv, str) else subprocess.list2cmdline(argv))
            if shell != "git-bash" and code_page != 65001:
                encoding = "cp%d" % code_page
        r = subprocess.run(argv, capture_output=True, text=True, encoding=encoding, errors="backslashreplace", env=env,
                           cwd=cwd or self.top, creationflags=OWN_CONSOLE)
        lines = (r.stdout + r.stderr).splitlines()
        keys = ("ARGV", "CWD", "DIRS", "CP")
        rec = {line.split(" ", 1)[0]: line.split(" ", 1)[1] if " " in line else "" for line in lines
               if line.split(" ", 1)[0] in keys}
        other = [line for line in lines if line.strip() and line.split(" ", 1)[0] not in keys]
        if rec:
            rec["ARGV"] = json.loads(rec["ARGV"])
            rec["CWD"] = json.loads(rec["CWD"])
            return r.returncode, other, rec
        return r.returncode, other, None

    @staticmethod
    def as_sent(shell, path):
        """A path as the launcher hands it to claude: Git Bash's script writes C:/..., which claude.exe reads as it is."""
        return path.replace("\\", "/") if shell == "git-bash" else path

    def unnamed(self, argv, agent="acme"):
        """argv without the `--name <agent>-lead-<4 hex>` a bare lead passes before the words typed (#373)."""
        i = argv.index("--name")
        self.assertRegex(argv[i + 1], r"\A%s-lead-[0-9a-f]{4}\Z" % re.escape(agent))
        return argv[:i] + argv[i + 2:]

    def each_shell(self):
        for shell, exe in SHELLS:
            with self.subTest(shell=shell):
                if not exe:
                    self.skipTest("%s is not on this PC" % shell)
                yield shell

    def test_lead_in_a_subfolder_starts_the_projects_lead_agent_at_the_top_level_with_the_words_typed(self):
        # Stories 7 to 9 and 14: the one lead file names the agent, the session starts at the repo's top level, the
        # project plugin and then the installed lead plugin load by --plugin-dir, and typed words follow as typed.
        self.lead_files()
        self.put(".claude/plugin/.claude-plugin/plugin.json", b'{"name": "acme"}\n')
        sub = os.path.join(self.top, "src", "deep")
        os.makedirs(sub)
        for shell in self.each_shell():
            code, other, rec = self.lead(shell, ["a", "b c", "fix x & (y)", "--continue"], cwd=sub)
            self.assertIsNotNone(rec, other)
            self.assertEqual(self.unnamed(rec["ARGV"]), [
                "--agent", "acme", "--settings", self.as_sent(shell, os.path.join(self.top, ".claude", "acme-settings.json")),
                "--plugin-dir", self.as_sent(shell, os.path.join(self.top, ".claude", "plugin")),
                "--plugin-dir", self.as_sent(shell, self.plugin), "a", "b c", "fix x & (y)", "--continue"])
            self.assertEqual(os.path.normcase(rec["CWD"]), os.path.normcase(self.top))
            # The PC's own user-level value reaches claude as it was: lead sets none.
            self.assertEqual(rec["DIRS"], r"C:\given mods")
            self.assertEqual((code, other), (0, []))

    def test_lead_at_a_name_names_the_session_and_drops_the_at_word(self):
        # Spec #361, "Naming" (#373): `lead @353` names the session <project>-lead-353, <project> being the lead agent's
        # name, and the @ word never reaches claude; the words after it reach claude as a bare lead passes them on.
        self.lead_files()
        for shell in self.each_shell():
            code, other, bare = self.lead(shell, PROMPT + SPACELESS + ["@x"])
            self.assertIsNotNone(bare, other)
            code, other, rec = self.lead(shell, ["@353"] + PROMPT + SPACELESS + ["@x"])
            self.assertIsNotNone(rec, other)
            self.assertEqual((code, other), (0, []))
            self.assertEqual(rec["ARGV"][:8], [
                "--agent", "acme", "--settings", self.as_sent(shell, os.path.join(self.top, ".claude", "acme-settings.json")),
                "--plugin-dir", self.as_sent(shell, self.plugin), "--name", "acme-lead-353"])
            self.assertEqual(rec["ARGV"][8:], bare["ARGV"][8:])
            self.assertEqual(rec["ARGV"][-len(SPACELESS) - 1:], SPACELESS + ["@x"])

    def test_a_bare_lead_names_the_session_with_four_random_hex_characters(self):
        # Spec #361, "Naming" (#373): every lead session has a name the other leads can find it by.
        self.lead_files()
        for shell in self.each_shell():
            code, other, rec = self.lead(shell, ["hi"])
            self.assertIsNotNone(rec, other)
            self.assertEqual((code, other), (0, []))
            self.assertEqual(rec["ARGV"][4:6], ["--plugin-dir", self.as_sent(shell, self.plugin)])
            self.assertEqual(rec["ARGV"][6], "--name")
            self.assertRegex(rec["ARGV"][7], r"\Aacme-lead-[0-9a-f]{4}\Z")
            self.assertEqual(rec["ARGV"][8:], ["hi"])

    def test_a_name_outside_lowercase_letters_digits_and_hyphens_stops_lead(self):
        # Spec #361, "Naming" (#373): a lead's name is <project>-lead-<name>, and the live-check scratch folder takes the
        # lead's name as a path part. cmd splits a word at , ; and =, so @a;b reaches lead.cmd as @a and b: stopped too.
        self.lead_files()
        want = "lead takes a session name after @ of lowercase letters, digits and hyphens only, so lead starts none"
        for shell in self.each_shell():
            for words in (["@"], ["@Abc"], ["@a_b"], ["@a.b"], ["@a b"], ["@a!b", "hi"], ["@a;b"], ["@a,b"], ["@a=b"],
                          ["@a)b"], ['@a"b'], ["@\u05e9"]):
                with self.subTest(words=words):
                    self.assertEqual(self.refused(shell, words), want)
            code, other, rec = self.lead(shell, ["@0-a9", "hi"])   # each character the name takes
            self.assertIsNotNone(rec, other)
            self.assertEqual(rec["ARGV"][6:], ["--name", "acme-lead-0-a9", "hi"])

    def test_a_project_without_a_project_plugin_gets_only_the_lead_plugin(self):
        # Story 11: a project with no skills of its own still gets a lead. A file named plugin is no plugin folder.
        self.lead_files("acme-lead")
        self.put(".claude/plugin", b"not a folder\n")
        for shell in self.each_shell():
            code, other, rec = self.lead(shell, [])
            self.assertIsNotNone(rec, other)
            self.assertEqual(self.unnamed(rec["ARGV"], "acme-lead"), [
                "--agent", "acme-lead", "--settings",
                self.as_sent(shell, os.path.join(self.top, ".claude", "acme-lead-settings.json")),
                "--plugin-dir", self.as_sent(shell, self.plugin)])
            self.assertEqual((code, other), (0, []))

    def refused(self, shell, words=(), cwd=None, bin=None):
        """The one line `lead <words>` stops with: claude never ran, and the exit code is 1."""
        code, other, rec = self.lead(shell, list(words), cwd=cwd, bin=bin)
        self.assertIsNone(rec, other)
        self.assertEqual(len(other), 1, other)
        self.assertEqual(code, 1, other)
        return other[0]

    def problem(self):
        """Get-LeadSettings' Problem for this project: -Project's reason why lead starts none."""
        return run_lead_fn("(Get-LeadSettings $in.top).Problem", top=self.top)

    def test_several_lead_files_or_one_without_its_agent_file_stop_lead_as_they_fail_the_project_row(self):
        # Story 10 (C24), one definition with -Project's `Lead settings` row: the same line, from Get-LeadRule.
        self.lead_files("acme")
        self.lead_files("other")
        want = "several lead settings files, so lead starts none: acme-settings.json, other-settings.json"
        self.assertEqual(self.problem(), want)
        for shell in self.each_shell():
            self.assertEqual(self.refused(shell, ["hi"]), want)
        os.remove(os.path.join(self.top, ".claude", "other-settings.json"))
        os.remove(os.path.join(self.top, ".claude", "agents", "acme.md"))
        want = "%s has no agent file %s, so lead starts none" % (
            os.path.join(self.top, ".claude", "acme-settings.json"), os.path.join(self.top, ".claude", "agents", "acme.md"))
        self.assertEqual(self.problem(), want)
        for shell in self.each_shell():
            self.assertEqual(self.refused(shell, cwd=os.path.join(self.top, ".claude")), want)

    def test_a_project_without_a_lead_file_or_a_folder_in_no_repo_stops_lead(self):
        # Story 10: settings.json and a name that is only the suffix are no lead files.
        self.put(".claude/settings.json")
        self.put(".claude/-settings.json")
        self.put(".claude/agents/acme.md")
        outside = os.path.join(self.work, "no repo")
        os.makedirs(outside)
        for shell in self.each_shell():
            self.assertEqual(self.refused(shell), "%s has no .claude\\<name>-settings.json, so lead starts none" % self.top)
            self.assertEqual(self.refused(shell, cwd=outside), "%s is in no git repository, so lead starts none" % outside)

    def test_a_missing_lead_plugin_copy_stops_lead_and_says_to_run_the_install_from_main(self):
        # PR #300 review: claude takes a --plugin-dir that does not exist without a word (2.1.346), so lead started a
        # lead with no merge gate and no lead:pre-merge-review. The project's own stops still come first.
        want = "%s is missing, so lead starts none: run install.ps1 from main, which copies it" % self.no_plugin
        for shell in self.each_shell():
            self.assertEqual(self.refused(shell, bin=self.bare_bin),
                             "%s has no .claude\\<name>-settings.json, so lead starts none" % self.top)
        self.lead_files()
        for shell in self.each_shell():
            self.assertEqual(self.refused(shell, ["hi"], bin=self.bare_bin), want)

    def test_a_worktree_stops_lead_and_names_the_main_checkout(self):
        # Story 12 (C17): a worktree holds another branch's settings, so lead points at the main checkout. Its top
        # level has both lead files, so it is a project with a lead agent all the same (story 46).
        self.lead_files()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "lead files")
        tree = os.path.join(self.work, "acme wt")
        self.git("worktree", "add", "-q", "-b", "side", tree)
        sub = os.path.join(tree, "src")
        os.makedirs(sub)
        for shell in self.each_shell():
            self.assertEqual(self.refused(shell, cwd=sub),
                             "%s is a worktree, so lead starts none: run lead in the main checkout, %s" % (tree, self.top))

    # The console code pages a non-ASCII top level is tried under: a typical en-US PC's (437), Hebrew's OEM and ANSI
    # ones (862, 1255) and UTF-8's (65001, this PC's).
    CODE_PAGES = (437, 862, 1255, 65001)

    def hebrew_top(self):
        """Makes the repo's top level a folder named in Hebrew (with the space, ) and & cmd would misread)."""
        self.top = os.path.join(self.work, "פרויקט (x) & co")
        os.makedirs(self.top)
        self.git("init", "-q")

    def test_a_project_in_a_non_ascii_folder_starts_its_lead_agent_under_each_console_code_page(self):
        # cmd reads a program's output in the console's output code page, and git writes UTF-8, so a Hebrew top level
        # read from git came out mangled under every code page but 65001 and lead found no lead file there (PR #300).
        self.hebrew_top()
        self.lead_files()
        sub = os.path.join(self.top, "src")
        os.makedirs(sub)
        for shell in self.each_shell():
            for cp in self.CODE_PAGES:
                with self.subTest(code_page=cp):
                    code, other, rec = self.lead(shell, ["hi"], cwd=sub, code_page=cp)
                    self.assertIsNotNone(rec, other)
                    self.assertEqual(self.unnamed(rec["ARGV"]), [
                        "--agent", "acme", "--settings", self.as_sent(shell, os.path.join(self.top, ".claude", "acme-settings.json")),
                        "--plugin-dir", self.as_sent(shell, self.plugin), "hi"])
                    self.assertEqual(os.path.normcase(rec["CWD"]), os.path.normcase(self.top))
                    self.assertEqual(rec["CP"], str(cp))   # claude starts in the console as lead found it
                    self.assertEqual((code, other), (0, []))

    def test_a_worktree_of_a_non_ascii_checkout_names_the_main_checkout_under_each_console_code_page(self):
        # The worktree sits beside the main checkout, so no path to it from the worktree is ASCII. The line is read in
        # the console's code page, as cmd wrote it: 437 has no Hebrew, so it shows ? there, as it would on screen.
        self.hebrew_top()
        self.lead_files()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "lead files")
        tree = os.path.join(self.work, "עץ wt")
        self.git("worktree", "add", "-q", "-b", "side", tree)
        want = "%s is a worktree, so lead starts none: run lead in the main checkout, %s" % (tree, self.top)
        for shell in self.each_shell():
            for cp in self.CODE_PAGES:
                with self.subTest(code_page=cp):
                    seen = want if shell == "git-bash" or cp == 65001 else want.encode("cp%d" % cp, "replace").decode("cp%d" % cp)
                    if shell == "cmd":
                        # chcp after lead, in the same console, prints the code page lead left it in (on stdout, so
                        # the two lines' order is lost).
                        code, other, rec = self.lead(shell, [], cwd=tree, code_page=cp, then=" & chcp")
                        self.assertIsNone(rec, other)
                        self.assertIn(seen, other)
                        rest = [line for line in other if line != seen]
                        self.assertEqual(len(rest), 1, other)
                        self.assertTrue(rest[0].endswith(" %d" % cp), other)
                    else:
                        code, other, rec = self.lead(shell, [], cwd=tree, code_page=cp)
                        self.assertIsNone(rec, other)
                        self.assertEqual((code, other), (1, [seen]))

    def test_lead_leaves_a_console_with_two_code_pages_as_it_found_it(self):
        # A PowerShell profile that sets [Console]::OutputEncoding gives the console an input code page and another
        # output one. chcp reads only the input one and sets both, so lead, which can restore only what chcp reads,
        # must change neither then: cmd reads a program's output in the output code page, which is UTF-8 here (git's
        # output reads right) or not, with UTF-8 input (lead keeps git's reading of the main checkout).
        shell = next((s for s, exe in SHELLS if s in ("pwsh", "powershell") and exe), None)
        if not shell:
            self.skipTest("no PowerShell on this PC")
        self.hebrew_top()
        self.lead_files()
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "lead files")
        tree = os.path.join(self.work, "עץ wt")
        self.git("worktree", "add", "-q", "-b", "side", tree)
        pages = "; & '%s' -I '%s'" % (sys.executable, os.path.join(self.fake, "pages.py"))
        for given, out in ((437, 65001), (65001, 437)):
            first = ("[Console]::InputEncoding = [Text.Encoding]::GetEncoding(%d); "
                     "[Console]::OutputEncoding = [Text.Encoding]::GetEncoding(%d); " % (given, out))
            with self.subTest(input=given, output=out):
                code, other, rec = self.lead(shell, ["hi"], first=first, then=pages)
                self.assertIsNotNone(rec, other)
                self.assertEqual(rec["CP"], str(out))
                self.assertEqual(os.path.normcase(rec["CWD"]), os.path.normcase(self.top))
                self.assertIn("PAGES %d,%d" % (given, out), other)
                code, other, rec = self.lead(shell, [], cwd=tree, first=first, then=pages)
                self.assertIsNone(rec, other)
                self.assertIn("PAGES %d,%d" % (given, out), other)

    def test_a_typed_agent_settings_plugin_dir_or_name_stops_lead_and_other_words_pass_on(self):
        # Story 13 (C29): a second --settings would replace the lead's file whole (2.1.346). A word that only holds one,
        # and --agents (another flag), pass on as typed. A value with a space is a quoted word in cmd and from both
        # PowerShells, which lead.cmd once let through (PR #300 review). Spec #361 (#373): lead names the session, so a
        # typed --name or -n (-nx too, which claude reads as -n x) would take another name.
        self.lead_files()
        for shell in self.each_shell():
            for words, flag in ((["--settings", "x.json"], "--settings"), (["hi", "--agent=other"], "--agent"),
                                (["--plugin-dir", "C:\\p"], "--plugin-dir"), (["--plugin-dir=C:\\p"], "--plugin-dir"),
                                (["--settings=C:\\my dir\\x.json"], "--settings"), (["hi", "--agent=a b"], "--agent"),
                                (["--plugin-dir=C:\\p q", "hi"], "--plugin-dir"), (['make the "x y" logo', "--agent"], "--agent"),
                                (["--name", "x"], "--name"), (["@353", "--name=x y"], "--name"), (["hi", "-n", "x"], "-n"),
                                (["-n=x"], "-n"), (["-nx"], "-n")):
                with self.subTest(words=words):
                    self.assertEqual(self.refused(shell, words), "lead passes its own --agent, --settings, "
                                     "--plugin-dir and --name, so lead starts none with %s typed" % flag)
            code, other, rec = self.lead(shell, ["use --settings=x here", "--agents", "{}", "use -n here", "--names"])
            self.assertIsNotNone(rec, other)
            self.assertEqual(rec["ARGV"][-5:], ["use --settings=x here", "--agents", "{}", "use -n here", "--names"])

    def test_a_prompt_with_a_quoted_phrase_and_cmds_syntax_characters_reaches_claude_as_the_shell_sent_it(self):
        # PR #300 review: lead.cmd compared each word in an `if`, so a quoted phrase typed from PowerShell stopped it
        # with "The syntax of the command is incorrect." before claude started. cmd and Git Bash hand every word on
        # whole; both PowerShells hand a batch file a word's own " as it is, which claude reads as two words, so lead
        # passes on what typing the (batch file) claude itself there gives.
        self.lead_files()
        for shell in self.each_shell():
            code, other, rec = self.lead(shell, PROMPT + SPACELESS)
            self.assertIsNotNone(rec, other)
            self.assertEqual((code, other), (0, []))
            self.assertEqual(rec["ARGV"][-len(SPACELESS):], SPACELESS)
            want = PROMPT + SPACELESS
            if shell not in ("cmd", "git-bash"):
                direct = run_ps([{"powershell": POWERSHELL, "pwsh": PWSH}[shell], "-NoProfile", "-Command",
                                 "claude " + shell_words(shell, want)],
                                dict(engine_env("powershell"), PATH=os.pathsep.join([self.fake, os.environ["PATH"]])))
                want = json.loads(next(line[5:] for line in direct.stdout.splitlines() if line.startswith("ARGV ")))
            self.assertEqual(rec["ARGV"][8:], want)


class LeadLauncherBase:
    """The install step and the -Check rows of the lead launcher, under each engine, on a scratch bin folder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.bin = os.path.join(self.work, "designer-tools", "bin")
        self.plugin = os.path.join(self.work, ".claude", "claude-setup-plugins", "lead")

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*LEAD_FUNCTIONS)).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def install(self):
        log = os.path.join(tempfile.mkdtemp(dir=self.tmp), "calls.log")   # outside self.work, which the tests snapshot
        open(log, "w").close()
        out = self.run_fn("Install-LeadLauncher $in.bin $in.plugin { param([string]$dir) Add-Content -LiteralPath $in.log -Value ('path ' + $dir) }",
                          bin=self.bin, plugin=self.plugin, log=log)
        with open(log, encoding="utf-8") as f:
            return out, [line.strip() for line in f if line.strip()]

    def test_the_install_writes_both_files_once_and_puts_their_folder_on_the_path(self):
        out, calls = self.install()
        cmd, sh = os.path.join(self.bin, "lead.cmd"), os.path.join(self.bin, "lead")
        self.assertEqual([(f["Path"], f["State"]) for f in out], [(cmd, "missing"), (sh, "missing")])
        self.assertEqual(calls, ["path " + self.bin])
        with open(cmd, "rb") as f:
            self.assertNotIn(b"\n", f.read().replace(b"\r\n", b""))   # cmd reads CRLF
        with open(sh, "rb") as f:
            text = f.read()
        self.assertTrue(text.startswith(b"#!/bin/bash\n"))
        self.assertNotIn(b"\r", text)   # bash reads LF
        before = snapshot(self.work)
        out, _ = self.install()
        self.assertEqual([f["State"] for f in out], ["same", "same"])
        self.assertEqual(snapshot(self.work), before)

    def rows(self, resolved):
        """The launcher's rows, each shell's lookup faked: resolved maps a shell to the path it finds ('' none, None no shell)."""
        body = ("Get-LeadCommandRows $in.bin $in.plugin { param([string]$shell) "
                "$p = $in.resolved.PSObject.Properties[$shell]; if ($p) { $p.Value } }")
        rows = self.run_fn(body, bin=self.bin, plugin=self.plugin, resolved=resolved)
        return {r["Name"]: (r["Expected"], r["Actual"], r["Status"]) for r in rows}

    def test_each_shell_has_a_row_that_is_ok_only_when_lead_resolves_to_the_launcher(self):
        before = snapshot(self.work)
        rows = self.rows({})
        self.assertEqual(rows["Lead launcher"][1:], ("lead.cmd missing; lead missing", "FAIL"))
        self.assertEqual(snapshot(self.work), before)   # the rows read only
        self.install()
        cmd, sh = os.path.join(self.bin, "lead.cmd"), os.path.join(self.bin, "lead")
        other = os.path.join(self.work, "elsewhere", "lead.cmd")
        rows = self.rows({"powershell": cmd.upper(), "pwsh": other, "git-bash": None, "cmd": ""})
        self.assertEqual(rows["Lead launcher"], ("lead.cmd and lead in " + self.bin, "lead.cmd same; lead same", "ok"))
        self.assertEqual(rows["lead in Windows PowerShell"], (cmd, cmd.upper(), "ok"))   # Windows paths ignore case
        self.assertEqual(rows["lead in PowerShell 7"], (cmd, other, "FAIL"))   # another lead comes first
        self.assertEqual(rows["lead in Git Bash"], (sh, "no Git Bash", "kept"))
        self.assertEqual(rows["lead in cmd"], (cmd, "not found", "FAIL"))
        self.assertEqual(len(rows), 5)
        with open(sh, "ab") as f:
            f.write(b"# changed\n")
        self.assertEqual(self.rows({"git-bash": sh})["Lead launcher"][1:], ("lead.cmd same; lead differs", "FAIL"))


per_engine(LeadLauncherBase, globals())


class LeadLauncherStaticTest(unittest.TestCase):
    def test_the_install_writes_lead_after_the_lead_plugin_copy_and_the_check_only_reads_it(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        block = text[start:text.index("# 11. Verify")]
        # Step 3 copies the lead plugin the launcher loads; lead sits beside designer, in the folder on the user Path.
        steps = [block.index(s) for s in ("Install-PluginCopy $repo $p.Path $p.Dest",
                                          "Install-LeadLauncher $launcherBin $leadPluginCopy ")]
        self.assertEqual(steps, sorted(steps))
        tail = text[text.index("# 11. Verify"):]
        self.assertIn("Get-LeadCommandRows $launcherBin $leadPluginCopy { param([string]$shell) "
                      "Resolve-ShellCommand $shell $shellExes[$shell] 'lead' $newShellPath }", tail)
        self.assertNotIn("Install-LeadLauncher", tail)   # -Check writes nothing

    @unittest.skipUnless(len(ENGINES) == 2, "needs both engines")
    def test_both_engines_write_the_same_files(self):
        # The shell tests run what the first engine writes; Windows PowerShell 5.1 must write the same bytes.
        body = "@(Get-LeadLauncherFiles 'C:\\b in' 'C:\\p 100%' | ForEach-Object { $_.Text })"
        texts = []
        for engine in ENGINES:
            driver = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, driver, ignore_errors=True)
            script = os.path.join(driver, "case.ps1")
            with open(script, "w", encoding="utf-8") as f:
                f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*LEAD_FUNCTIONS)).replace("{BODY}", body))
            path = os.path.join(driver, "in.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({}, f)
            r = run_engine(engine, script, path)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            texts.append(json.loads(r.stdout))
        self.assertEqual(texts[0], texts[1])
        self.assertIn('--plugin-dir "C:\\p 100%%" --name "%lead_name%-lead-%lead_id%" %lead_rest:~1%\r\n',
                      texts[0][0])   # a batch file reads % as a variable
        self.assertIn("--plugin-dir 'C:/p 100%' --name \"$name-lead-$id\" \"$@\"\n", texts[0][1])


# The plugin copies (#292, spec #285, C16): the lead plugin and the designer plugin copied from the clone's main branch
# into the user folder, which the launchers load, so no session runs the branch the clone has checked out. Run on a
# scratch clone checked out on another branch, with changes of its own, and a scratch ~/.claude.
PLUGIN_COPY_FUNCTIONS = ("Invoke-Git", "Get-PluginFiles", "Invoke-NativeBytes", "Read-MainPlugin", "Get-PluginCopyState",
                         "Install-PluginCopy", "Get-PluginCopyRow")


class PluginCopiesBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())
        # The PC's own git config stays out: core.autocrlf=true here would turn main's LF bytes into CRLF on the way out.
        gitconfig, ignore = os.path.join(cls.tmp, "gitconfig"), os.path.join(cls.tmp, "ignore")
        open(ignore, "w").close()
        with open(gitconfig, "w", encoding="utf-8") as f:
            f.write("[user]\n\tname = t\n\temail = t@example.invalid\n[init]\n\tdefaultBranch = main\n"
                    "[core]\n\tautocrlf = false\n\texcludesFile = %s\n" % ignore.replace("\\", "/"))
        env = {k: v for k, v in engine_env(cls.engine[0] if cls.engine else "pwsh").items() if not k.upper().startswith("GIT_")}
        cls.env = dict(env, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=gitconfig)
        cls.git_exe = shutil.which("git")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.repo = os.path.join(self.work, "claude-setup")
        self.source = os.path.join(self.repo, "plugins", "designer")
        self.dest = os.path.join(self.work, ".claude", "claude-setup-plugins", "designer")
        self.files = {
            os.path.join(".claude-plugin", "plugin.json"): b'{"name": "designer"}\n',
            ".mcp.json": b"{}\n",
            os.path.join("agents", "designer.md"): "---\r\nname: designer\r\n---\r\n✔ bytes as they are\r\n".encode(),
            os.path.join("skills", "loop", "SKILL.md"): b"---\nname: loop\n---\n",
            os.path.join("skills", "loop", "scripts", "render.py"): b"print(1)\n",
        }
        # main: first the ignore file alone, then the plugin.
        self.git("init", "-q", self.repo)
        self.put(os.path.join(self.repo, ".gitignore"), b"__pycache__/\n")
        self.git("-C", self.repo, "add", "-A")
        self.git("-C", self.repo, "commit", "-q", "-m", "root")
        self.root = self.git("-C", self.repo, "rev-parse", "HEAD").strip()
        for rel, data in self.files.items():
            self.put(os.path.join(self.source, rel), data)
        self.git("-C", self.repo, "add", "-A")
        self.git("-C", self.repo, "commit", "-q", "-m", "designer plugin")
        # The branch the clone has checked out: a commit of its own and an uncommitted change on top.
        self.git("-C", self.repo, "checkout", "-q", "-b", "feature")
        self.put(os.path.join(self.source, "agents", "designer.md"), b"the branch's designer\n")
        self.put(os.path.join(self.source, "skills", "branch-only", "SKILL.md"), b"---\nname: branch-only\n---\n")
        self.git("-C", self.repo, "add", "-A")
        self.git("-C", self.repo, "commit", "-q", "-m", "branch work")
        self.put(os.path.join(self.source, ".mcp.json"), b'{"uncommitted": true}\n')
        # Ignored leftovers an existing clone keeps: a script's cache, and a moved skill that survives as its cache only.
        self.put(os.path.join(self.source, "skills", "loop", "scripts", "__pycache__", "render.cpython-313.pyc"), b"\0pyc")
        self.put(os.path.join(self.source, "skills", "designer-old", "__pycache__", "x.cpython-313.pyc"), b"\0pyc")

    def git(self, *args):
        r = subprocess.run(["git", *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    @staticmethod
    def put(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*PLUGIN_COPY_FUNCTIONS)).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"repo": self.repo, "dest": self.dest, **inputs}, f)
        # A temp folder of the run's own, so a case can show nothing is written there either.
        self.temp = os.path.join(driver, "temp")
        os.mkdir(self.temp)
        r = run_ps(self.engine[1] + [script, path], dict(self.env, TEMP=self.temp, TMP=self.temp))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def copy(self, check=False, git=None):
        """What the install step found (none under check) and the row after it."""
        git = self.git_exe if git is None else git
        step = "''" if check else "(Install-PluginCopy $in.repo 'plugins/designer' $in.dest $in.git)"
        out = self.run_fn("[pscustomobject]@{ Found = %s; Row = Get-PluginCopyRow 'Designer plugin' $in.repo 'plugins/designer' $in.dest $in.git }"
                          % step, git=git)
        if check:
            self.assertEqual(os.listdir(self.temp), [])   # -Check writes nothing, in the temp folder either
        row = out["Row"]
        self.assertEqual(row["Expected"], "the same files as plugins/designer on main, in %s" % self.dest)
        found = out["Found"]
        if isinstance(found, dict):
            found = found["State"] if not found["Reason"] else (found["State"], found["Reason"])
        return found, (row["Name"], row["Actual"], row["Status"])

    def copied(self):
        return {rel: data for rel, (data, _) in self.files_under(self.dest).items()}

    @staticmethod
    def files_under(root):
        return {k: v for k, v in (snapshot(root) or {}).items() if not k.endswith(os.sep)}

    def test_the_copy_is_mains_plugin_byte_for_byte_whatever_branch_the_clone_has_checked_out(self):
        found, row = self.copy()
        self.assertEqual(found, "missing")
        # main's files: not the branch's designer.md, its branch-only skill or its uncommitted .mcp.json
        self.assertEqual(self.copied(), self.files)   # no __pycache__, and no folder for the cache-only skill
        self.assertFalse(os.path.exists(os.path.join(self.dest, "skills", "designer-old")))
        self.assertEqual(row, ("Designer plugin copy", "same", "ok"))
        before = snapshot(self.dest)
        self.assertEqual(self.copy()[0], "same")
        self.assertEqual(snapshot(self.dest), before)   # a second run writes nothing

    def test_the_check_fails_a_missing_or_different_copy_and_writes_nothing(self):
        self.assertEqual(self.copy(check=True), ("", ("Designer plugin copy", "missing", "FAIL")))
        self.assertFalse(os.path.exists(self.dest))
        self.copy()
        self.put(os.path.join(self.dest, "agents", "designer.md"), b"an older designer\n")
        os.remove(os.path.join(self.dest, ".mcp.json"))
        self.put(os.path.join(self.dest, "skills", "gone", "SKILL.md"), b"a skill the plugin dropped\n")
        before = snapshot(self.work)
        _, row = self.copy(check=True)
        self.assertEqual(row, ("Designer plugin copy", "differs: .mcp.json, agents\\designer.md, skills\\gone\\SKILL.md", "FAIL"))
        self.assertEqual(snapshot(self.work), before)

    def test_the_install_puts_a_different_copy_back_and_drops_what_the_plugin_no_longer_has(self):
        self.copy()
        self.put(os.path.join(self.dest, "agents", "designer.md"), b"an older designer\n")
        self.put(os.path.join(self.dest, "skills", "gone", "SKILL.md"), b"a skill the plugin dropped\n")
        found, row = self.copy()
        self.assertEqual((found, row), ("differs", ("Designer plugin copy", "same", "ok")))
        self.assertEqual(self.copied(), self.files)

    def test_a_cache_python_writes_in_the_copy_is_no_difference(self):
        # The designer's scripts run from the copy, and Python writes __pycache__ beside them.
        self.copy()
        self.put(os.path.join(self.dest, "skills", "loop", "scripts", "__pycache__", "render.cpython-313.pyc"), b"\0")
        self.assertEqual(self.copy(check=True)[1], ("Designer plugin copy", "same", "ok"))

    def test_the_check_on_a_branch_that_changes_the_plugin_still_passes_a_copy_of_main(self):
        self.copy()
        self.assertEqual(self.copy(check=True)[1], ("Designer plugin copy", "same", "ok"))

    def test_with_autocrlf_the_copy_is_what_a_checkout_of_main_writes_and_the_check_passes_it(self):
        # core.autocrlf=true, as on this PC: an LF blob comes out CRLF, a blob committed with CRLF stays as it is (the
        # branch's index holds designer.md as LF, which must not matter).
        self.git("-C", self.repo, "config", "core.autocrlf", "true")
        self.assertEqual(self.copy(), ("missing", ("Designer plugin copy", "same", "ok")))
        want = {rel: data.replace(b"\n", b"\r\n") if b"\r\n" not in data else data for rel, data in self.files.items()}
        self.assertEqual(self.copied(), want)
        self.assertEqual(self.copy(check=True)[1], ("Designer plugin copy", "same", "ok"))
        before = snapshot(self.dest)
        self.assertEqual(self.copy()[0], "same")
        self.assertEqual(snapshot(self.dest), before)

    def test_main_without_the_plugin_fails_the_row_and_keeps_the_copy(self):
        self.copy()
        self.git("-C", self.repo, "branch", "-f", "main", self.root)
        before = snapshot(self.work)
        found, row = self.copy()
        self.assertEqual(found, ("no source", "no plugins/designer on main"))
        self.assertEqual(row, ("Designer plugin copy", "no plugins/designer on main", "FAIL"))
        self.assertEqual(snapshot(self.work), before)

    def test_a_clone_without_main_fails_the_row_and_never_copies_its_branch(self):
        self.git("-C", self.repo, "branch", "-D", "main")
        before = snapshot(self.work)
        found, row = self.copy()
        self.assertEqual(found, ("no source", "no main branch in %s" % self.repo))
        self.assertEqual(row, ("Designer plugin copy", "no main branch in %s" % self.repo, "FAIL"))
        self.assertEqual(snapshot(self.work), before)
        self.assertFalse(os.path.exists(self.dest))

    def test_without_git_the_row_fails_and_the_copy_stays(self):
        self.copy()
        before = snapshot(self.work)
        found, row = self.copy(git="C:\\no git here\\git.exe")
        self.assertEqual(found, ("no source", "git not found"))
        found, row = self.copy(git="")   # Get-Command found none
        self.assertEqual(found, ("no source", "git not found"))
        self.assertEqual(row, ("Designer plugin copy", "git not found", "FAIL"))
        self.assertEqual(snapshot(self.work), before)


per_engine(PluginCopiesBase, globals())


# The user-level skills (#292): each skills/<name> with a SKILL.md, and pre-merge-review from the lead plugin's source
# until its retirement ticket (spec #285, C18), copied into ~/.claude/skills. Run on a scratch clone and ~/.claude.
class UserSkillsBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.repo = os.path.join(self.work, "claude-setup")
        self.skills = os.path.join(self.work, ".claude", "skills")
        put = PluginCopiesBase.put
        put(os.path.join(self.repo, "skills", "chief-of-staff", "SKILL.md"), b"---\nname: chief-of-staff\n---\n")
        self.gate = b"# the lead plugin's gate\r\n"
        put(os.path.join(self.repo, "plugins", "lead", "skills", "pre-merge-review", "SKILL.md"), b"---\nname: pre-merge-review\n---\n")
        put(os.path.join(self.repo, "plugins", "lead", "skills", "pre-merge-review", "gate.py"), self.gate)
        # What a pull leaves in an existing clone of a moved skill: its ignored cache alone (seen twice on 2026-12-13).
        for old in ("pre-merge-review", "designer-loop"):
            put(os.path.join(self.repo, "skills", old, "__pycache__", "x.cpython-313.pyc"), b"\0pyc")

    def run_fn(self, body):
        driver = tempfile.mkdtemp(dir=self.tmp)
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions("Get-PluginFiles", "Get-UserSkillSources", "Install-UserSkills")).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"repo": self.repo, "skills": self.skills}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def test_pre_merge_review_comes_from_the_lead_plugin_and_a_cache_only_folder_is_no_skill(self):
        out = self.run_fn("@(Install-UserSkills @(Get-UserSkillSources $in.repo) $in.skills)")
        self.assertEqual(sorted(out), ["chief-of-staff", "pre-merge-review"])
        self.assertEqual(sorted(os.listdir(self.skills)), ["chief-of-staff", "pre-merge-review"])
        with open(os.path.join(self.skills, "pre-merge-review", "gate.py"), "rb") as f:
            self.assertEqual(f.read(), self.gate)
        self.assertFalse(os.path.exists(os.path.join(self.skills, "pre-merge-review", "__pycache__")))

    def test_a_skills_own_files_on_the_pc_stay(self):
        venv = os.path.join(self.skills, "chief-of-staff", ".venv", "pyvenv.cfg")
        PluginCopiesBase.put(venv, b"home = x\n")
        self.run_fn("@(Install-UserSkills @(Get-UserSkillSources $in.repo) $in.skills)")
        self.assertTrue(os.path.isfile(venv))


per_engine(UserSkillsBase, globals())


# The designer plugins (#201): install.ps1's functions on a scratch ~/.claude, a fake claude CLI
# and a scratch git repo standing in for logo-design-skill's.
DESIGNER_PLUGIN_FUNCTIONS = (
    "Read-Utf8", "Write-Utf8NoBom", "Test-IsObject", "Test-IsArray", "Invoke-Git", "Get-ExactProperties",
    "Get-ExactProperty", "ConvertTo-ExactObject", "ConvertFrom-JToken", "ConvertFrom-JsonExact", "Get-MarketplaceNames", "Get-MarketplacePins", "Get-MarketplaceSourceName", "Resolve-LinkedPath",
    "Test-SameMarketplacePlace", "Get-MarketplaceGap", "Get-DesignerPlugins", "Get-DesignerPin", "Get-PinnedCheckoutState",
    "Install-PinnedCheckout", "Get-DesignerPluginsState", "Install-DesignerPlugins", "Get-DesignerPluginsRow",
    # Matt Pocock's plugin at user scope (MattPluginTest)
    "Get-UserPluginState", "Install-UserPlugin", "Get-UserPluginRow",
    # the settings merge, the state file and the clone's main checkout
    "Merge-Json", "Format-DirKey", "Get-StatusLineOwner", "Get-ForeignStatusLine", "Merge-ClaudeSettings", "Get-StateValue", "Set-StateValue",
    "Get-MainCheckout", "Test-UnderFolder")
# Matt Pocock's plugin left them in #291: it is on at user scope in every session (MattPluginTest).
DESIGNER_IDS = ("logo-design@logo-design-skill", "frontend-design@claude-plugins-official")
# A fake claude CLI with 2.1.336's plugin commands, its state in $in.state (known_marketplaces.json and plugins.json, the
# list `plugin list --json` prints) and the user settings file $in.settings, which install, uninstall and disable edit as
# the real CLI does. A marketplace added from a folder takes the name its .claude-plugin/marketplace.json gives; one
# from owner/repo, the repo's. Adding a name the config has already changes nothing and exits 0 (2.1.332).
FAKE_PLUGIN_CLI = r"""
$fakeClaude = {
  Add-Content -LiteralPath $in.log -Value ('claude ' + ($args -join ' '))
  Add-Content -LiteralPath $in.cwdLog -Value (Get-Location).Path
  $knownFile = Join-Path $in.state 'known_marketplaces.json'
  $listFile = Join-Path $in.state 'plugins.json'
  $known = [pscustomobject]@{}
  if (Test-Path -LiteralPath $knownFile) { $known = [IO.File]::ReadAllText($knownFile) | ConvertFrom-Json }
  $list = @()
  if (Test-Path -LiteralPath $listFile) { $list = @([IO.File]::ReadAllText($listFile) | ConvertFrom-Json | ForEach-Object { $_ }) }
  $turn = {
    param([string]$id, $on)
    $set = [pscustomobject]@{}
    if (Test-Path -LiteralPath $in.settings) { $set = [IO.File]::ReadAllText($in.settings) | ConvertFrom-Json }
    if (-not $set.PSObject.Properties['enabledPlugins']) { $set | Add-Member -NotePropertyName enabledPlugins -NotePropertyValue ([pscustomobject]@{}) }
    if ($null -eq $on) { $set.enabledPlugins.PSObject.Properties.Remove($id) }
    else { $set.enabledPlugins | Add-Member -NotePropertyName $id -NotePropertyValue $on -Force }
    [IO.File]::WriteAllText($in.settings, (ConvertTo-Json -InputObject $set -Depth 5))
  }
  $saveList = { param($l) [IO.File]::WriteAllText($listFile, (ConvertTo-Json -InputObject @($l) -Depth 5)) }
  $cmd = $args -join ' '
  $global:LASTEXITCODE = 0
  if ($cmd -eq 'plugin list --json') {
    if ($in.listFail) { $global:LASTEXITCODE = 1; return }
    Write-Output (ConvertTo-Json -InputObject @(@($list) + [pscustomobject]@{ id = 'cc-plugin-privacy@builtin'; scope = 'user'; enabled = $true }) -Depth 5 -Compress)
  } elseif ($cmd -eq 'plugin marketplace list --json') {
    Write-Output (ConvertTo-Json -InputObject @($known.PSObject.Properties | ForEach-Object { [pscustomobject]@{ name = [string]$_.Name } }) -Compress)
  } elseif ($args.Count -eq 6 -and $cmd -like 'plugin marketplace add * --scope user') {
    $at = $args[3]
    if ($at -match '^[\w.-]+/[\w.-]+$') {
      # The name the repo's marketplace.json gives ($in.marketNames), else the repo's.
      $name = ($at -split '/')[-1]
      if ($in.PSObject.Properties['marketNames'] -and $in.marketNames.PSObject.Properties[$at]) { $name = $in.marketNames.$at }
      $src = [pscustomobject]@{ source = 'github'; repo = $at }
    }
    else {
      $manifest = Join-Path $at '.claude-plugin\marketplace.json'
      if (-not (Test-Path -LiteralPath $manifest)) { Write-Output "no marketplace.json in $at"; $global:LASTEXITCODE = 1; return }
      $name = ([IO.File]::ReadAllText($manifest) | ConvertFrom-Json).name
      $src = [pscustomobject]@{ source = 'directory'; path = [IO.Path]::GetFullPath($at) }
    }
    if ($known.PSObject.Properties[$name]) { return }
    $known | Add-Member -NotePropertyName $name -NotePropertyValue ([pscustomobject]@{ source = $src })
    [IO.File]::WriteAllText($knownFile, (ConvertTo-Json -InputObject $known -Depth 5))
  } elseif ($args.Count -eq 4 -and $cmd -like 'plugin marketplace remove *') {
    if (-not $known.PSObject.Properties[$args[3]]) { Write-Output "Marketplace '$($args[3])' not found"; $global:LASTEXITCODE = 1; return }
    $known.PSObject.Properties.Remove($args[3])
    [IO.File]::WriteAllText($knownFile, (ConvertTo-Json -InputObject $known -Depth 5))
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin install * --scope user') {
    $id = $args[2]
    $m = ($id -split '@')[-1]
    if ($in.installFail -and $id -eq $in.installFail) { Write-Output 'Failed to install plugin: request timed out'; $global:LASTEXITCODE = 1; return }
    if (-not $known.PSObject.Properties[$m]) { Write-Output "Plugin $id not found in marketplace $m"; $global:LASTEXITCODE = 1; return }
    $entry = [pscustomobject]@{ id = $id; scope = 'user'; enabled = $true }
    if ($known.$m.source.source -eq 'directory') {
      # What it was installed from: the checkout's commit then, as installed_plugins.json's gitCommitSha would say.
      $entry | Add-Member -NotePropertyName from -NotePropertyValue ((& git -C $known.$m.source.path rev-parse HEAD) -join '')
    }
    & $saveList (@($list | Where-Object { -not ($_.id -eq $id -and $_.scope -eq 'user') }) + $entry)
    & $turn $id $true
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin uninstall * --scope user') {
    $id = $args[2]   # a scriptblock below has $args of its own
    & $saveList @($list | Where-Object { -not ($_.id -eq $id -and $_.scope -eq 'user') })
    & $turn $id $null
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin disable * --scope user') {
    if ($in.disableFail -and $args[2] -eq $in.disableFail) { Write-Output 'Failed to disable plugin: settings.json is locked'; $global:LASTEXITCODE = 1; return }
    & $turn $args[2] $false
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin enable * --scope user') {
    if ($in.enableFail) { Write-Output 'Failed to enable plugin: settings.json is locked'; $global:LASTEXITCODE = 1; return }
    & $turn $args[2] $true
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin install * --scope project') {
    # An install for the folder it runs in; it rewrites that folder's .claude/settings.json, as the real one does.
    $id = $args[2]
    $here = (Get-Location).Path
    if (-not $known.PSObject.Properties[($id -split '@')[-1]]) { Write-Output "Plugin $id not found in marketplace"; $global:LASTEXITCODE = 1; return }
    & $saveList (@($list) + [pscustomobject]@{ id = $id; scope = 'project'; projectPath = $here; enabled = $true })
    [IO.File]::WriteAllText((Join-Path $here '.claude\settings.json'), "{`n  `"enabledPlugins`": {}`n}`n")
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin uninstall * --scope project') {
    # The install made from the folder it runs in, and no other (from elsewhere 2.1.350 refuses: "installed in user
    # scope, not project"); it rewrites that folder's .claude/settings.json when there is one, as an install does, and
    # writes nothing in a folder without one (2.1.350, #370).
    $id = $args[2]
    $here = (Get-Location).Path
    $mine = { param($p) $p.id -eq $id -and $p.scope -eq 'project' -and $p.projectPath -and ([IO.Path]::GetFullPath($p.projectPath).TrimEnd('\') -ieq $here.TrimEnd('\')) }
    if (-not @($list | Where-Object { & $mine $_ }).Count) { Write-Output "Plugin $id is not installed at project scope here"; $global:LASTEXITCODE = 1; return }
    if ($in.uninstallFail) { Write-Output 'Failed to uninstall plugin: busy'; $global:LASTEXITCODE = 1; return }
    & $saveList @($list | Where-Object { -not (& $mine $_) })
    # uninstallWrites: a CLI that writes the settings file into a folder without one; uninstallLeaves: one that leaves
    # a file the installer knows nothing of.
    if ($in.uninstallWrites) { [void][IO.Directory]::CreateDirectory((Join-Path $here '.claude')) }
    $projectSettings = Join-Path $here '.claude\settings.json'
    if ($in.uninstallWrites -or (Test-Path -LiteralPath $projectSettings)) { [IO.File]::WriteAllText($projectSettings, "{`n  `"enabledPlugins`": {}`n}`n") }
    if ($in.uninstallLeaves) { [IO.File]::WriteAllText((Join-Path $here 'stray.txt'), "x`n") }
  } else { Write-Output "unknown command: $cmd"; $global:LASTEXITCODE = 2 }
}
$ids = [string[]]@(Get-DesignerPlugins)
"""


class DesignerPluginsBase:
    """The designer plugins (#201): logo-design from a checkout pinned at the commit read and frontend-design, each
    installed and off at user scope, and the -Check row."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())
        # logo-design-skill's repo, with the commit that was read and a later one that was not.
        cls.remote = os.path.join(cls.tmp, "logo-design-skill")
        os.makedirs(os.path.join(cls.remote, ".claude-plugin"))
        with open(os.path.join(cls.remote, ".claude-plugin", "marketplace.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "logo-design-skill", "plugins": [{"name": "logo-design", "source": "./"}]}, f)
        cls.git(cls.remote, "init", "-q")
        cls.git(cls.remote, "add", ".")
        cls.git(cls.remote, "commit", "-q", "-m", "read")
        cls.pinned = cls.git(cls.remote, "rev-parse", "HEAD")
        with open(os.path.join(cls.remote, "unread.py"), "w", encoding="utf-8") as f:
            f.write("print('not read')\n")
        cls.git(cls.remote, "add", ".")
        cls.git(cls.remote, "commit", "-q", "-m", "unread")
        cls.unread = cls.git(cls.remote, "rev-parse", "HEAD")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def git(repo, *args):
        r = subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t"] + list(args),
                           check=True, capture_output=True, text=True)
        return r.stdout.strip()

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.claude = os.path.join(self.work, ".claude")
        self.state = os.path.join(self.work, "cli")
        os.makedirs(self.state)
        os.makedirs(self.claude)
        self.settings = os.path.join(self.claude, "settings.json")
        self.known = os.path.join(self.state, "known_marketplaces.json")
        self.checkout = os.path.join(self.work, "designer tools", "logo-design-skill")
        self.pin = {"Marketplace": "logo-design-skill", "Url": self.remote, "Commit": self.pinned, "Dir": self.checkout}
        self.log = os.path.join(self.work, "calls.log")
        self.cwd_log = os.path.join(self.work, "cwd.log")   # where each CLI call ran
        for log in (self.log, self.cwd_log):
            open(log, "w").close()

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*DESIGNER_PLUGIN_FUNCTIONS))
                    .replace("{BODY}", FAKE_PLUGIN_CLI + body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"state": self.state, "settings": self.settings, "known": self.known, "log": self.log,
                       "cwdLog": self.cwd_log, "pin": self.pin, **inputs}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def install(self, **inputs):
        return self.run_fn("Install-DesignerPlugins $ids $in.pin $in.known $in.settings $fakeClaude", **inputs)

    def row(self, **inputs):
        r = self.run_fn("Get-DesignerPluginsRow (Get-DesignerPluginsState $ids $in.pin $in.known $in.settings $fakeClaude) $ids $in.pin",
                        **inputs)
        return r["Actual"], r["Status"]

    def calls(self, writes_only=True):
        with open(self.log, encoding="utf-8") as f:
            calls = [line.strip() for line in f if line.strip()]
        open(self.log, "w").close()
        return [c for c in calls if not (writes_only and c.endswith("list --json"))]

    def load(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def test_a_fresh_pc_gets_the_pinned_checkout_and_both_plugins_off_at_user_scope(self):
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        self.assertEqual(self.git(self.checkout, "rev-parse", "HEAD"), self.pinned)   # the commit read, not the tip
        self.assertEqual(self.calls(), [
            "claude plugin marketplace add %s --scope user" % self.checkout,
            "claude plugin marketplace add anthropics/claude-plugins-official --scope user"]
            + ["claude plugin install %s --scope user" % i for i in DESIGNER_IDS]
            + ["claude plugin disable %s --scope user" % i for i in DESIGNER_IDS])
        self.assertEqual(self.load(self.settings)["enabledPlugins"], {i: False for i in DESIGNER_IDS})
        logo = [p for p in self.load(os.path.join(self.state, "plugins.json")) if p["id"] == DESIGNER_IDS[0]]
        self.assertEqual([p["from"] for p in logo], [self.pinned])
        self.assertEqual(self.row()[1], "ok")
        before = snapshot(self.work)
        out = self.install()
        self.assertEqual((out["Failures"], self.calls()), ([], []))   # a second run changes nothing
        self.assertEqual({k: v for k, v in snapshot(self.work).items() if not k.endswith(".log")},
                         {k: v for k, v in before.items() if not k.endswith(".log")})

    def test_the_cli_runs_in_the_designer_tools_folder_not_in_the_folder_the_install_started_in(self):
        # The installer runs from the claude-setup clone, and an install there could rewrite its tracked
        # .claude/settings.json, as `--scope project` does (2.1.332): the designer step runs the CLI in a folder of its own.
        clone = os.path.join(self.work, "claude-setup")
        os.makedirs(clone)
        self.run_fn("Push-Location -LiteralPath $in.clone; try { Install-DesignerPlugins $ids $in.pin $in.known $in.settings $fakeClaude } finally { Pop-Location }",
                    clone=clone)
        with open(self.cwd_log, encoding="utf-8") as f:
            cwds = {os.path.normcase(line.strip()) for line in f if line.strip()}
        self.assertEqual(cwds, {os.path.normcase(os.path.dirname(self.checkout))})

    def assert_row_reads_only(self, want):
        self.calls()
        before = snapshot(self.work)
        actual, status = self.row()
        self.assertEqual((actual, status), (want, "FAIL"))
        self.assertEqual(self.calls(writes_only=False), ["claude plugin list --json"])
        self.assertEqual({k: v for k, v in snapshot(self.work).items() if not k.endswith(".log")},
                         {k: v for k, v in before.items() if not k.endswith(".log")})

    def test_the_row_names_each_gap_and_reads_only(self):
        short, unread = self.pinned[:7], self.unread[:7]
        self.assert_row_reads_only("; ".join(["%s missing" % self.checkout, "no record of the logo-design-skill marketplace"]
                                             + ["%s not installed at user scope" % i for i in DESIGNER_IDS]))
        self.install()
        self.calls()
        self.assertEqual(self.row(), ("installed and off; logo-design-skill at %s" % short, "ok"))
        self.git(self.checkout, "checkout", "-q", "--detach", self.unread)   # code nobody read
        self.assert_row_reads_only("%s at %s, not %s" % (self.checkout, unread, short))
        self.git(self.checkout, "checkout", "-q", "--detach", self.pinned)
        with open(os.path.join(self.checkout, ".claude-plugin", "marketplace.json"), "a", encoding="utf-8") as f:
            f.write("\n")
        self.assert_row_reads_only("%s changed" % self.checkout)
        self.git(self.checkout, "checkout", "-q", "--", ".")
        settings = self.load(self.settings)
        settings["enabledPlugins"][DESIGNER_IDS[1]] = True   # on in every session
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump(settings, f)
        self.assert_row_reads_only("%s on at user scope" % DESIGNER_IDS[1])
        self.assert_row_reads_only_with_list_failure()

    def drop_logo_design(self):
        listed = os.path.join(self.state, "plugins.json")
        kept = [p for p in self.load(listed) if p["id"] != DESIGNER_IDS[0]]
        with open(listed, "w", encoding="utf-8") as f:
            json.dump(kept, f)

    def test_an_untracked_or_ignored_file_in_the_checkout_is_a_change_and_logo_design_is_not_installed_from_it(self):
        # Claude Code copies a directory marketplace's folder whole but for its root .git (2.1.336), so a file git does
        # not track would reach the installed plugin unread.
        self.install()
        refused = "%s: a file differs from commit %s (changed, untracked or ignored); left as it is" % (self.checkout, self.pinned)
        stray = os.path.join(self.checkout, "notes.py")
        with open(stray, "w", encoding="utf-8") as f:
            f.write("print('not read')\n")
        self.assert_row_reads_only("%s changed" % self.checkout)
        self.drop_logo_design()
        out = self.install()
        self.assertIn(refused, out["Failures"])
        self.assertEqual([c for c in self.calls() if " install " in c], [])
        os.remove(stray)
        self.install()
        self.assertEqual(self.row()[1], "ok")
        with open(os.path.join(self.checkout, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write("secret.env\n")
        with open(os.path.join(self.checkout, "secret.env"), "w", encoding="utf-8") as f:
            f.write("KEY=1\n")
        self.assert_row_reads_only("%s changed" % self.checkout)
        self.drop_logo_design()
        out = self.install()
        self.assertIn(refused, out["Failures"])
        self.assertEqual([c for c in self.calls() if " install " in c], [])

    def give_error(self, id, message, kind):
        listed = os.path.join(self.state, "plugins.json")
        entries = self.load(listed)
        for p in entries:
            if p["id"] == id:
                p["errors"], p["errorDetails"] = [message], [{"type": kind}]
        with open(listed, "w", encoding="utf-8") as f:
            json.dump(entries, f)

    def test_a_plugin_with_an_error_is_installed_and_named_in_the_row_and_only_an_absent_one_is_installed_again(self):
        # 2.1.336 lists a load failure (generic-error) or a deprecation warning as an error of an installed plugin: a
        # reinstall would not clear it, so the row names it. Only plugin-not-installed and plugin-cache-miss mean absent.
        self.install()
        failed = "Plugin frontend-design failed to load: hooks.json is not valid JSON"
        self.give_error(DESIGNER_IDS[1], failed, "generic-error")
        self.assert_row_reads_only("%s at user scope: %s" % (DESIGNER_IDS[1], failed))
        out = self.install()
        self.assertEqual((out["Failures"], self.calls()), ([], []))
        self.give_error(DESIGNER_IDS[1], "Plugin frontend-design is not loaded: not in the cache", "plugin-cache-miss")
        self.assert_row_reads_only("%s not installed at user scope" % DESIGNER_IDS[1])
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        self.assertEqual(self.calls(), ["claude plugin install %s --scope user" % DESIGNER_IDS[1],
                                        "claude plugin disable %s --scope user" % DESIGNER_IDS[1]])
        self.assertEqual(self.row()[1], "ok")

    def test_the_off_switches_are_read_in_their_exact_case_as_claude_code_reads_them(self):
        # ConvertFrom-Json throws on keys that differ only in case (PR #172), and Claude Code reads only the exact key.
        self.install()
        off = {i: False for i in DESIGNER_IDS}
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write(json.dumps({"EnabledPlugins": {i: True for i in DESIGNER_IDS}, "enabledPlugins": off}))
        self.assertEqual(self.row()[1], "ok")
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write(json.dumps({"EnabledPlugins": off}))
        self.assertEqual(self.row()[0], "; ".join("%s on at user scope" % i for i in DESIGNER_IDS))

    def assert_row_reads_only_with_list_failure(self):
        actual, status = self.row(listFail=True)
        self.assertEqual((actual, status), ("claude plugin list --json printed no readable JSON", "FAIL"))

    def test_a_marketplace_known_from_elsewhere_and_its_plugin_are_replaced_by_the_pinned_checkout(self):
        # The 2026-12-04 probe added logo-design-skill from GitHub with no pin, and installed logo-design from its tip.
        with open(self.known, "w", encoding="utf-8") as f:
            json.dump({"logo-design-skill": {"source": {"source": "github", "repo": "kaankiziltug/logo-design-skill"}},
                       "claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}}, f)
        with open(os.path.join(self.state, "plugins.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": DESIGNER_IDS[0], "scope": "user", "enabled": False, "from": self.unread}], f)
        self.assertEqual(self.row()[0].split("; ")[1],
                         "the logo-design-skill marketplace is known from github kaankiziltug/logo-design-skill, not the checkout")
        self.calls()
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        writes = self.calls()
        self.assertEqual(writes[:3], ["claude plugin uninstall %s --scope user" % DESIGNER_IDS[0],
                                      "claude plugin marketplace remove logo-design-skill",
                                      "claude plugin marketplace add %s --scope user" % self.checkout])
        self.assertNotIn("claude plugin marketplace add anthropics/claude-plugins-official --scope user", writes)
        logo = [p for p in self.load(os.path.join(self.state, "plugins.json")) if p["id"] == DESIGNER_IDS[0]]
        self.assertEqual([p["from"] for p in logo], [self.pinned])
        self.assertEqual(self.row()[1], "ok")

    def test_a_checkout_that_fails_installs_no_logo_design_and_frontend_design_still_installs(self):
        self.pin["Url"] = os.path.join(self.work, "no such repo")
        out = self.install()
        self.assertTrue(any(f.startswith(self.checkout + ": git clone ") for f in out["Failures"]), out)
        self.assertIn("%s: not installed while the logo-design-skill marketplace is not %s at %s"
                      % (DESIGNER_IDS[0], self.checkout, self.pinned[:7]), out["Failures"])
        writes = self.calls()
        self.assertEqual([c for c in writes if "logo-design" in c], [])
        self.assertEqual([c for c in writes if " install " in c],
                         ["claude plugin install %s --scope user" % i for i in DESIGNER_IDS[1:]])
        self.assertEqual(self.load(self.settings)["enabledPlugins"], {i: False for i in DESIGNER_IDS[1:]})
        self.assertEqual(self.row()[1], "FAIL")

    def test_a_moved_pin_moves_the_checkout_and_installs_logo_design_again_from_it(self):
        self.pin["Commit"] = self.unread   # as if the pin moved on, after a fresh read
        self.install()
        self.pin["Commit"] = self.pinned
        self.calls()
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        self.assertEqual(self.git(self.checkout, "rev-parse", "HEAD"), self.pinned)
        self.assertEqual(self.calls(), ["claude plugin uninstall %s --scope user" % DESIGNER_IDS[0],
                                        "claude plugin install %s --scope user" % DESIGNER_IDS[0],
                                        "claude plugin disable %s --scope user" % DESIGNER_IDS[0]])
        logo = [p for p in self.load(os.path.join(self.state, "plugins.json")) if p["id"] == DESIGNER_IDS[0]]
        self.assertEqual([p["from"] for p in logo], [self.pinned])

    def test_the_pin_is_the_commit_read_in_logo_design_skills_repo(self):
        pin = self.run_fn("Get-DesignerPin 'C:\\Users\\me\\AppData\\Local\\designer-tools'")
        self.assertEqual(pin, {"Marketplace": "logo-design-skill", "Url": "https://github.com/kaankiziltug/logo-design-skill",
                               "Commit": "e9eaddc07895575253d6663320354a708f53e955",
                               "Dir": "C:\\Users\\me\\AppData\\Local\\designer-tools\\logo-design-skill"})


per_engine(DesignerPluginsBase, globals())


class DesignerPluginsStaticTest(unittest.TestCase):
    def test_every_run_installs_the_designer_plugins_and_the_check_only_reads_them(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        block = text[start:text.index("# 11. Verify")]
        self.assertIn("$designerPin = Get-DesignerPin $designerTools\n", text[:start])
        self.assertIn("$knownMarketplaces = Join-Path $claudeDir 'plugins\\known_marketplaces.json'\n", text[:start])
        call = "Install-DesignerPlugins @(Get-DesignerPlugins) $designerPin $knownMarketplaces $settingsPath"
        self.assertEqual(block.count(call), 1)
        self.assertLess(block.index("Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $current)"), block.index(call))
        tail = text[text.index("# 11. Verify"):]
        self.assertIn("Get-DesignerPluginsRow (Get-DesignerPluginsState @(Get-DesignerPlugins) $designerPin $knownMarketplaces"
                      " $settingsPath) @(Get-DesignerPlugins) $designerPin", tail)
        for name in ("Install-DesignerPlugins", "Install-PinnedCheckout"):
            self.assertNotIn(name, tail)   # -Check writes nothing


MATT ="mattpocock-skills@claude-plugins-official"
# A fake claude CLI with 2.1.332's output shapes: a fresh config lists no marketplace and no plugin, and an install without
# the marketplace fails. FAKE_STATE holds 'marketplace' and 'installed' marks; the install rewrites the clone's
# .claude/settings.json, as the real CLI does (key order, LF).
PLUGIN_DRIVER = r"""param([string]$Mode, [string]$Repo)
$ErrorActionPreference = 'Stop'
{HELPERS}
# Each project entry names the checkout it was installed from (projectPath), as 2.1.332 prints it.
$here = ',"projectPath":' + ($(if ($env:FAKE_PROJECT) { $env:FAKE_PROJECT } else { $Repo }) | ConvertTo-Json)
$gone = ',"projectPath":' + ((Join-Path $Repo '.claude\worktrees\gone') | ConvertTo-Json)
$other = ',"projectPath":"C:\\elsewhere\\claude-setup"'
$notHere = ',"errors":["Plugin is enabled in project settings but isn''t installed"],"errorDetails":[{"type":"plugin-not-installed"}]'
$fakeClaude = {
  Add-Content -LiteralPath $env:FAKE_LOG -Value ('claude ' + ($args -join ' ') + ' in ' + (Get-Location).Path)
  $market = Join-Path $env:FAKE_STATE 'marketplace'
  $installed = Join-Path $env:FAKE_STATE 'installed'
  $cmd = $args -join ' '
  $global:LASTEXITCODE = 0
  if ($cmd -eq 'plugin list --json') {
    if ($env:FAKE_LIST -eq 'fail') { $global:LASTEXITCODE = 1; return }
    # The file $env:FAKE_LIST_FILE names, as UTF-8 bytes from a native process, as the real CLI writes its list.
    if ($env:FAKE_LIST_FILE) { & $env:ComSpec /d /c type $env:FAKE_LIST_FILE; return }
    $b ='{"id":"cc-plugin-privacy@builtin","version":"unknown","scope":"user","enabled":true}'
    $p = '{"id":"' + $env:FAKE_ID + '","version":"1.3.1","scope":"project","enabled":true,"projectEnabled":true'
    if ($env:FAKE_LIST -eq 'userfirst') { Write-Output ('[{"id":"' + $env:FAKE_ID + '","version":"1.3.1","scope":"user","enabled":true},' + $p + $here + '},' + $b + ']') }
    elseif ($env:FAKE_LIST -eq 'otherclone') { Write-Output ('[' + $p + $other + '},' + $p + $here + $notHere + '},' + $b + ']') }
    elseif ($env:FAKE_LIST -eq 'goneworktree') { Write-Output ('[' + $p + $gone + '},' + $b + ']') }
    elseif (Test-Path -LiteralPath $installed) { Write-Output ('[' + $p + $here + '},' + $b + ']') }
    elseif ($env:FAKE_LIST -eq 'elsewhere') { Write-Output ('[' + $p + $other + $notHere + '},' + $b + ']') }
    else { Write-Output "[$b]" }
  } elseif ($cmd -eq 'plugin marketplace list --json') {
    if ($env:FAKE_MLIST -eq 'garbage') { Write-Output 'Loading marketplaces...'; return }
    if (Test-Path -LiteralPath $market) { Write-Output '[{"name":"claude-plugins-official","source":"github","repo":"anthropics/claude-plugins-official"}]' } else { Write-Output '[]' }
  } elseif ($cmd -eq 'plugin marketplace add anthropics/claude-plugins-official --scope user') {
    if ($env:FAKE_ADD -eq 'fail') { Write-Output 'clone failed: network'; $global:LASTEXITCODE = 1; return }
    Set-Content -LiteralPath $market -Value 'x'
  } elseif ($cmd -eq "plugin install $env:FAKE_ID --scope project") {
    if ($env:FAKE_INSTALL -eq 'fail') { Write-Output 'Failed to install plugin: request timed out'; $global:LASTEXITCODE = 1; return }
    if (-not (Test-Path -LiteralPath $market)) {
      # 2.1.332 has both wordings: the plugin not found in a marketplace, and the marketplace itself not found.
      if ($env:FAKE_INSTALL -eq 'nomarket') { Write-Output "Marketplace 'claude-plugins-official' not found. Available marketplaces: " }
      else { Write-Output "Failed to install plugin: not found in marketplace" }
      $global:LASTEXITCODE = 1; return
    }
    Set-Content -LiteralPath $installed -Value 'x'
    [IO.File]::WriteAllText((Join-Path (Get-Location).Path '.claude\settings.json'), "{`n  `"enabledPlugins`": {}`n}`n")
  } else { Write-Output "unknown command: $cmd"; $global:LASTEXITCODE = 2 }
}
# $env:FAKE_CONSOLE_CP: the console's output code page during the call (an OEM one, as both engines start with), put back after.
$savedCp = [Console]::OutputEncoding
if ($env:FAKE_CONSOLE_CP) { [Console]::OutputEncoding = [Text.Encoding]::GetEncoding([int]$env:FAKE_CONSOLE_CP) }
try { $r = switch ($Mode) {
  'state' { Get-ProjectPluginState $Repo $env:FAKE_ID $fakeClaude }
  'install' { Install-ProjectPlugin $Repo $env:FAKE_ID 'claude-plugins-official' 'anthropics/claude-plugins-official' $fakeClaude $env:FAKE_KNOWN }
  # What step 10c prints: for the install's result, or for the fallback when Install-ProjectPlugin throws.
  'report' {
    $res = Install-ProjectPlugin $Repo $env:FAKE_ID 'claude-plugins-official' 'anthropics/claude-plugins-official' $fakeClaude $env:FAKE_KNOWN
    ,@(Get-ProjectPluginReport $res $Repo $env:FAKE_ID 'claude-plugins-official' 'anthropics/claude-plugins-official')
  }
  'thrown' {
    $res = New-ProjectPluginFailure $Repo $env:FAKE_ID 'claude-plugins-official' 'anthropics/claude-plugins-official' 'boom'
    ,@(Get-ProjectPluginReport $res $Repo $env:FAKE_ID 'claude-plugins-official' 'anthropics/claude-plugins-official')
  }
} } finally { [Console]::OutputEncoding = $savedCp }
# UTF-8 bytes straight to stdout, whatever the console's code page: a detail may hold a non-ASCII path.
$bytes = [Text.Encoding]::UTF8.GetBytes(($r | ConvertTo-Json -Compress))
$stdout = [Console]::OpenStandardOutput()
$stdout.Write($bytes, 0, $bytes.Length)
$stdout.Flush()
"""


class ProjectPluginBase:
    """A clone's plugin, installed once per clone at project scope from the clone (-Project runs it per plugin), and its
    state as -Check reads it. Matt Pocock's plugin stands in as the example; since #291 it is at user scope
    (MattPluginTest)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "plugin.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(PLUGIN_DRIVER.replace("{HELPERS}", ps_functions(
                "Read-Utf8", "Invoke-Git", "Get-MainCheckout", "Test-UnderFolder", "Get-MarketplaceNames",
                "Get-ProjectPluginState", "Get-PluginByHand", "Install-ProjectPlugin", "New-ProjectPluginFailure",
                "Get-ProjectPluginReport")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @staticmethod
    def put_project_settings(folder):
        # A project without a lead file (#294): its tracked .claude/settings.json enables the plugin, and nothing else
        # in .claude names a lead. Written here, not copied from this repo, whose own config has moved to its lead (#296).
        os.makedirs(os.path.join(folder, ".claude"))
        with open(os.path.join(folder, ".claude", "settings.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"enabledPlugins": {MATT: True}}, f, indent=2)
            f.write("\n")

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.repo = os.path.join(self.work, "claude-setup")
        self.put_project_settings(self.repo)
        self.state = os.path.join(self.work, "state")
        os.makedirs(self.state)
        self.log = os.path.join(self.work, "calls.log")
        open(self.log, "w").close()
        self.env = dict(engine_env(self.engine[0]), FAKE_LOG=self.log, FAKE_STATE=self.state, FAKE_ID=MATT)

    def run_plugin(self, mode, repo=None, **fakes):
        r = run_ps(self.engine[1] + [self.script, mode, repo or self.repo], dict(self.env, **fakes))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def calls(self):
        with open(self.log, encoding="utf-8") as f:
            return [l.strip().split(" in ", 1)[0] for l in f if l.strip()]

    def test_a_fresh_config_gets_the_marketplace_then_the_plugin_once(self):
        out = self.run_plugin("install")
        self.assertEqual((out["State"], out["Action"], out["Marketplace"]), ("missing", "installed", "added"), out)
        self.assertEqual(self.calls(), [
            "claude plugin list --json",
            "claude plugin marketplace list --json",
            "claude plugin marketplace add anthropics/claude-plugins-official --scope user",
            "claude plugin install %s --scope project" % MATT,
            "claude plugin list --json"])
        open(self.log, "w").close()
        out = self.run_plugin("install")
        self.assertEqual((out["State"], out["Action"], out["Marketplace"]), ("installed", "none", "none"), out)
        self.assertEqual(self.calls(), ["claude plugin list --json"])   # the second run installs nothing

    def test_the_install_runs_in_the_clone_and_leaves_its_tracked_settings_as_they_were(self):
        # The real CLI rewrites .claude/settings.json on install (2.1.332), which would leave the main checkout dirty.
        before = snapshot(os.path.join(self.repo, ".claude"))
        self.run_plugin("install")
        with open(self.log, encoding="utf-8") as f:
            cwds = [l.strip().split(" in ", 1)[1] for l in f if l.strip()]
        for cwd in cwds:
            self.assertEqual(os.path.normcase(os.path.realpath(cwd)), os.path.normcase(os.path.realpath(self.repo)))
        after = snapshot(os.path.join(self.repo, ".claude"))
        self.assertEqual({k: v[0] for k, v in after.items() if isinstance(v, tuple)},
                         {k: v[0] for k, v in before.items() if isinstance(v, tuple)})

    def test_a_known_marketplace_is_not_added_again(self):
        open(os.path.join(self.state, "marketplace"), "w").close()
        out = self.run_plugin("install")
        self.assertEqual((out["Action"], out["Marketplace"]), ("installed", "none"), out)
        self.assertNotIn("claude plugin marketplace add anthropics/claude-plugins-official --scope user", self.calls())

    def test_an_unreadable_marketplace_list_falls_back_to_known_marketplaces_json(self):
        # Get-MarketplaceNames' fallback: the file's keys name the marketplaces the CLI would have listed.
        open(os.path.join(self.state, "marketplace"), "w").close()
        known = os.path.join(self.work, "known_marketplaces.json")
        with open(known, "w", encoding="utf-8") as f:
            json.dump({"claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}}, f)
        out = self.run_plugin("install", FAKE_MLIST="garbage", FAKE_KNOWN=known)
        self.assertEqual((out["Action"], out["Marketplace"]), ("installed", "none"), out)
        self.assertNotIn("claude plugin marketplace add anthropics/claude-plugins-official --scope user", self.calls())

    def test_unknown_marketplaces_try_the_install_first_and_add_only_when_it_lacks_the_marketplace(self):
        # No readable list and no known_marketplaces.json: the install itself says whether the marketplace is there.
        install = "claude plugin install %s --scope project" % MATT
        add = "claude plugin marketplace add anthropics/claude-plugins-official --scope user"
        open(os.path.join(self.state, "marketplace"), "w").close()
        out = self.run_plugin("install", FAKE_MLIST="garbage")
        self.assertEqual((out["Action"], out["Marketplace"]), ("installed", "none"), out)
        self.assertEqual(self.calls(), ["claude plugin list --json", "claude plugin marketplace list --json", install,
                                        "claude plugin list --json"])
        os.remove(os.path.join(self.state, "marketplace"))
        os.remove(os.path.join(self.state, "installed"))
        open(self.log, "w").close()
        out = self.run_plugin("install", FAKE_MLIST="garbage")
        self.assertEqual((out["Action"], out["Marketplace"]), ("installed", "added"), out)
        self.assertEqual(self.calls(), ["claude plugin list --json", "claude plugin marketplace list --json", install, add,
                                        install, "claude plugin list --json"])

    def test_a_project_entry_counts_whichever_entry_is_listed_first(self):
        # plugin list --json prints one entry per installation (2.1.332): a user-scope one may come before the project's.
        open(os.path.join(self.state, "installed"), "w").close()
        out = self.run_plugin("state", FAKE_LIST="userfirst")
        self.assertEqual(out["State"], "installed", out)
        out = self.run_plugin("install", FAKE_LIST="userfirst")
        self.assertEqual((out["State"], out["Action"]), ("installed", "none"), out)

    def test_an_install_for_another_clone_counts_as_missing_here(self):
        # The record of a clone at another path lists the plugin with "enabled in project settings but isn't installed".
        out = self.run_plugin("state", FAKE_LIST="elsewhere")
        self.assertEqual(out["State"], "missing", out)
        self.assertIn("isn't installed", out["Detail"])
        out = self.run_plugin("install", FAKE_LIST="elsewhere")
        self.assertEqual(out["Action"], "installed", out)

    def test_a_clean_install_for_another_path_does_not_count_here(self):
        # The list prints one entry per installation (2.1.332), so another clone's clean entry sits beside this one's.
        out = self.run_plugin("state", FAKE_LIST="otherclone")
        self.assertEqual(out["State"], "missing", out)
        self.assertIn("isn't installed", out["Detail"])

    def test_an_install_from_a_worktree_since_removed_still_counts(self):
        # The desktop's record names C:\dev\claude-setup\.claude\worktrees\matt-bootstrap, gone, and it covers the clone.
        self.assertEqual(self.run_plugin("state", FAKE_LIST="goneworktree")["State"], "installed")

    def test_a_worktree_reads_the_main_checkouts_install_whatever_its_case_or_slashes(self):
        for args in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "x"],
                     ["worktree", "add", "-q", os.path.join(".claude", "worktrees", "wt")]):
            subprocess.run(["git", "-C", self.repo] + args, check=True, capture_output=True)
        wt = os.path.join(self.repo, ".claude", "worktrees", "wt")
        self.put_project_settings(wt)
        open(os.path.join(self.state, "installed"), "w").close()
        out = self.run_plugin("state", repo=wt, FAKE_PROJECT=self.repo.upper().replace("\\", "/") + "/")
        self.assertEqual(out["State"], "installed", out)
        out = self.run_plugin("state", repo=wt, FAKE_PROJECT=self.repo + "-other")   # a sibling folder is not under it
        self.assertEqual(out["State"], "missing", out)

    def test_a_failed_marketplace_add_or_install_is_a_failure_with_its_reason(self):
        out = self.run_plugin("install", FAKE_ADD="fail")
        self.assertEqual(out["Action"], "failed", out)
        self.assertIn("clone failed: network", out["Error"])
        self.assertFalse([c for c in self.calls() if c.startswith("claude plugin install")])   # no install after a failed add
        open(os.path.join(self.state, "marketplace"), "w").close()
        out = self.run_plugin("install", FAKE_LIST="fail")   # the list never reads it installed
        self.assertEqual(out["Action"], "failed", out)
        self.assertTrue(out["Error"], out)

    def test_a_failure_hands_back_the_commands_that_finish_it_by_hand(self):
        # The by-hand install rewrites the tracked .claude/settings.json as the installer's own does, so the restore is
        # part of it; the marketplace add only when the installer could not add it.
        restore = "git checkout -- .claude/settings.json"
        out = self.run_plugin("install", FAKE_ADD="fail")
        self.assertEqual(out["Marketplace"], "failed", out)
        self.assertEqual(out["ByHand"], [
            'cd "%s"' % self.repo,
            "claude plugin marketplace add anthropics/claude-plugins-official --scope user",
            "claude plugin install %s --scope project" % MATT,
            restore], out)
        open(os.path.join(self.state, "marketplace"), "w").close()
        out = self.run_plugin("install", FAKE_LIST="fail")
        self.assertEqual(out["ByHand"], ['cd "%s"' % self.repo, "claude plugin install %s --scope project" % MATT, restore], out)
        os.remove(os.path.join(self.state, "installed"))
        self.assertEqual(self.run_plugin("install")["ByHand"], [])

    def test_unknown_marketplaces_and_an_install_that_fails_otherwise_hand_back_the_add_with_its_condition(self):
        # Nothing said whether the marketplace is there and no add was tried, so a fresh config needs it by hand; adding
        # a marketplace the config has already exits 0 (2.1.332), so the add sits in the commands and the note says when.
        out = self.run_plugin("install", FAKE_MLIST="garbage", FAKE_INSTALL="fail")
        self.assertEqual((out["Action"], out["Marketplace"]), ("failed", "none"), out)
        self.assertEqual(out["ByHand"], [
            'cd "%s"' % self.repo,
            "claude plugin marketplace add anthropics/claude-plugins-official --scope user",
            "claude plugin install %s --scope project" % MATT,
            "git checkout -- .claude/settings.json"], out)
        self.assertIn("claude-plugins-official", out["Note"])
        self.assertIn("claude plugin marketplace list", out["Note"])

    def test_a_known_marketplace_or_a_failed_add_needs_no_condition(self):
        out = self.run_plugin("install", FAKE_ADD="fail")
        self.assertEqual(out["Note"], "", out)
        open(os.path.join(self.state, "marketplace"), "w").close()
        out = self.run_plugin("install", FAKE_INSTALL="fail")
        self.assertEqual((out["Action"], out["Note"]), ("failed", ""), out)
        self.assertNotIn("claude plugin marketplace add anthropics/claude-plugins-official --scope user", out["ByHand"])

    def report(self, mode, **fakes):
        out = self.run_plugin(mode, **fakes)
        return [l["Text"] for l in (out if isinstance(out, list) else [out])]

    def assert_by_hand_line(self, lines, want):
        # The one "install it by hand:" line is commands only, joined so it pastes as one line.
        [hand] = [l for l in lines if "by hand" in l]
        self.assertEqual(hand, "    install it by hand: " + "; ".join(want), lines)

    def test_the_printed_by_hand_line_is_commands_only_with_the_condition_on_its_own_line(self):
        add = "claude plugin marketplace add anthropics/claude-plugins-official --scope user"
        cmds = ['cd "%s"' % self.repo, add, "claude plugin install %s --scope project" % MATT,
                "git checkout -- .claude/settings.json"]
        for mode, fakes in (("thrown", {}), ("report", {"FAKE_MLIST": "garbage", "FAKE_INSTALL": "fail"})):
            with self.subTest(mode=mode):
                lines = self.report(mode, **fakes)
                self.assert_by_hand_line(lines, cmds)
                [note] = [l for l in lines if "marketplace list" in l]
                self.assertNotIn("by hand", note)
                self.assertIn("claude-plugins-official", note)
        lines = self.report("report", FAKE_ADD="fail")   # the add failed: no condition to state
        self.assert_by_hand_line(lines, cmds)
        self.assertEqual([l for l in lines if "marketplace list" in l], [], lines)

    def test_unknown_marketplaces_and_the_marketplace_not_found_wording_add_it(self):
        out = self.run_plugin("install", FAKE_MLIST="garbage", FAKE_INSTALL="nomarket")
        self.assertEqual((out["Action"], out["Marketplace"]), ("installed", "added"), out)

    def test_the_check_reads_only(self):
        for fakes, want in (({}, "missing"), ({"FAKE_LIST": "fail"}, "unreadable")):
            with self.subTest(fakes=fakes):
                before = snapshot(self.work)
                self.assertEqual(self.run_plugin("state", **fakes)["State"], want)
                self.assertEqual(self.calls(), ["claude plugin list --json"])
                open(self.log, "w").close()
                self.assertEqual({k: v for k, v in snapshot(self.work).items() if k != "calls.log"},
                                 {k: v for k, v in before.items() if k != "calls.log"})
        open(os.path.join(self.state, "installed"), "w").close()
        self.assertEqual(self.run_plugin("state")["State"], "installed")

    def test_the_list_is_read_as_utf8_whatever_the_console_code_page(self):
        # #115 item 2: the CLI writes UTF-8, and an OEM code page (437, as on a PC that is not set to 65001) read the
        # é of a clone's path as two other characters, so an installed plugin read missing on every run.
        repo = os.path.join(self.work, "café")
        shutil.copytree(os.path.join(self.repo, ".claude"), os.path.join(repo, ".claude"))
        listed = os.path.join(self.work, "list.json")
        with open(listed, "w", encoding="utf-8") as f:
            json.dump([{"id": MATT, "scope": "project", "enabled": True, "projectPath": repo}], f, ensure_ascii=False)
        for cp in ("437", "850", ""):
            with self.subTest(cp=cp):
                out = self.run_plugin("state", repo=repo, FAKE_LIST_FILE=listed, FAKE_CONSOLE_CP=cp)
                self.assertEqual(out["State"], "installed", out)


per_engine(ProjectPluginBase, globals())


class MattPluginBase:
    """Matt Pocock's plugin on in every CLI session (spec #285, C25, C28): installed and turned on at user scope with
    `claude plugin enable --scope user`, each project-scope install of it uninstalled, and the -Check row."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.claude = os.path.join(self.work, ".claude")
        self.state = os.path.join(self.work, "cli")
        self.run_dir = os.path.join(self.claude, "plugins")
        os.makedirs(self.state)
        os.makedirs(self.claude)
        self.settings = os.path.join(self.claude, "settings.json")
        self.known = os.path.join(self.state, "known_marketplaces.json")
        self.log = os.path.join(self.work, "calls.log")
        self.cwd_log = os.path.join(self.work, "cwd.log")
        for log in (self.log, self.cwd_log):
            open(log, "w").close()

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*DESIGNER_PLUGIN_FUNCTIONS))
                    .replace("{BODY}", FAKE_PLUGIN_CLI + body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"state": self.state, "settings": self.settings, "known": self.known, "log": self.log,
                       "cwdLog": self.cwd_log, "runDir": self.run_dir, "id": MATT, **inputs}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def install(self, **inputs):
        return self.run_fn("Install-UserPlugin $in.id 'claude-plugins-official' 'anthropics/claude-plugins-official' "
                           "$in.known $in.settings $in.runDir $fakeClaude", **inputs)

    def row(self, **inputs):
        r = self.run_fn("Get-UserPluginRow (Get-UserPluginState $in.id $in.settings $fakeClaude) $in.id 'Matt Pocock plugin'", **inputs)
        self.assertEqual(r["Name"], "Matt Pocock plugin")
        return r["Actual"], r["Status"]

    def calls(self, writes_only=True):
        with open(self.log, encoding="utf-8") as f:
            calls = [line.strip() for line in f if line.strip()]
        open(self.log, "w").close()
        return [c for c in calls if not (writes_only and c.endswith("list --json"))]

    def load(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def save(self, path, value):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(value, f)

    def test_a_fresh_pc_gets_the_marketplace_then_matt_on_at_user_scope_once(self):
        self.save(self.settings, {"enabledPlugins": {"frontend-design@claude-plugins-official": False}})
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        self.assertEqual(self.calls(), ["claude plugin marketplace add anthropics/claude-plugins-official --scope user",
                                        "claude plugin install %s --scope user" % MATT])
        # The designer plugins' off switch stays beside it.
        self.assertEqual(self.load(self.settings)["enabledPlugins"],
                         {"frontend-design@claude-plugins-official": False, MATT: True})
        self.assertEqual(self.row(), ("installed and on at user scope", "ok"))
        before = snapshot(self.work)
        out = self.install()
        self.assertEqual((out["Failures"], self.calls()), ([], []))   # a second run changes nothing
        self.assertEqual({k: v for k, v in snapshot(self.work).items() if not k.endswith(".log")},
                         {k: v for k, v in before.items() if not k.endswith(".log")})

    def assert_row_reads_only(self, want, **inputs):
        self.calls()
        before = snapshot(self.work)
        self.assertEqual(self.row(**inputs), (want, "FAIL"))
        self.assertEqual(self.calls(writes_only=False), ["claude plugin list --json"])
        self.assertEqual({k: v for k, v in snapshot(self.work).items() if not k.endswith(".log")},
                         {k: v for k, v in before.items() if not k.endswith(".log")})

    def test_matt_off_at_user_scope_is_turned_on_with_the_enable_command(self):
        # Before #291 the designer step installed Matt at user scope and turned him off there.
        self.save(self.known, {"claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}})
        self.save(os.path.join(self.state, "plugins.json"), [{"id": MATT, "scope": "user", "enabled": False}])
        self.save(self.settings, {"enabledPlugins": {MATT: False, "logo-design@logo-design-skill": False}})
        self.assert_row_reads_only("off at user scope")
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        self.assertEqual(self.calls(), ["claude plugin enable %s --scope user" % MATT])
        self.assertEqual(self.load(self.settings)["enabledPlugins"], {MATT: True, "logo-design@logo-design-skill": False})
        self.assertEqual(self.row(), ("installed and on at user scope", "ok"))

    def test_the_row_names_each_gap_and_reads_only(self):
        self.assert_row_reads_only("not installed at user scope")
        self.assert_row_reads_only("claude plugin list --json printed no readable JSON", listFail=True)
        self.save(os.path.join(self.state, "plugins.json"), [{"id": MATT, "scope": "user", "enabled": True,
                                                              "errors": ["Plugin failed to load: bad hooks.json"],
                                                              "errorDetails": [{"type": "generic-error"}]}])
        self.save(self.settings, {"enabledPlugins": {MATT: True}})
        self.assert_row_reads_only("installed and on at user scope: Plugin failed to load: bad hooks.json")
        self.save(self.settings, {"EnabledPlugins": {MATT: True}})   # Claude Code reads only the exact key
        self.assert_row_reads_only("off at user scope: Plugin failed to load: bad hooks.json")

    @staticmethod
    def files(clone):
        """The bytes of each file under the clone's .claude folder: a put-back file has new times, not new bytes."""
        return {k: v[0] for k, v in snapshot(os.path.join(clone, ".claude")).items() if isinstance(v, tuple)}

    def clones(self):
        """Matt installed at project scope for two clones, enabled but not installed in a third, and installed from a
        worktree since removed, its parent folder too; each clone's tracked .claude/settings.json enables him. Returns
        the four folders."""
        folders = [os.path.join(self.work, *n) for n in (["claude-setup"], ["my project"], ["other"], ["worktrees", "gone"])]
        for d in folders[:3]:
            os.makedirs(os.path.join(d, ".claude"))
            with open(os.path.join(d, ".claude", "settings.json"), "w", encoding="utf-8", newline="\r\n") as f:
                f.write('{\n    "enabledPlugins": { "%s": true }\n}\n' % MATT)
        entry = lambda d, **more: {"id": MATT, "scope": "project", "enabled": True, "projectPath": d, **more}
        self.save(os.path.join(self.state, "plugins.json"), [
            entry(folders[0]), entry(folders[1]),
            entry(folders[2], errors=["Plugin is enabled in project settings but isn't installed"],
                  errorDetails=[{"type": "plugin-not-installed"}]),
            entry(folders[3])])
        self.save(self.known, {"claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}})
        return folders

    def test_each_project_scope_install_is_uninstalled_in_its_clone_and_its_settings_put_back(self):
        folders = self.clones()
        tracked = {d: self.files(d) for d in folders[:3]}
        out = self.install()
        self.assertEqual(out["Failures"], [], out)
        self.assertEqual(out["Gone"], [])
        self.assertEqual(self.calls(), ["claude plugin install %s --scope user" % MATT]
                         + ["claude plugin uninstall %s --scope project" % MATT] * 3)
        uninstalled = [folders[0], folders[1], folders[3]]
        self.assertEqual(out["Done"][1:], ["claude plugin uninstall %s --scope project in %s" % (MATT, d) for d in uninstalled])
        with open(self.cwd_log, encoding="utf-8") as f:
            where = [os.path.normcase(l.strip()) for l in f if l.strip()]
        self.assertEqual(where.count(os.path.normcase(self.run_dir)), len(where) - 3)   # the user-scope calls and lists
        self.assertEqual(where[-3:], [os.path.normcase(d) for d in uninstalled])
        for d in folders[:3]:
            self.assertEqual(self.files(d), tracked[d], d)
        # #370: the CLI takes the project from the folder it runs in, so the worktree's folder is made again, empty, for
        # its uninstall, and goes again with the parent made for it.
        self.assertFalse(os.path.exists(os.path.join(self.work, "worktrees")))
        listed = self.load(os.path.join(self.state, "plugins.json"))
        self.assertEqual(sorted((p["scope"], p.get("projectPath", "")) for p in listed),
                         sorted([("project", folders[2]), ("user", "")]))
        self.assertEqual(self.row(), ("installed and on at user scope", "ok"))
        out = self.install()
        self.assertEqual((out["Failures"], out["Gone"], self.calls()), ([], [], []))

    def test_a_failed_uninstall_is_a_failure_with_its_reason_and_the_settings_still_put_back(self):
        folders = self.clones()
        tracked = self.files(folders[0])
        out = self.install(uninstallFail=True)
        self.assertEqual(out["Failures"], ["claude plugin uninstall %s --scope project in %s failed: Failed to uninstall plugin: busy"
                                           % (MATT, d) for d in (folders[0], folders[1], folders[3])])
        self.assertEqual(self.files(folders[0]), tracked)
        self.assertFalse(os.path.exists(os.path.join(self.work, "worktrees")))   # the folders made for it go all the same
        self.assertEqual(self.row()[1], "ok")   # the row reads user scope alone,
        self.assertEqual(out["RunFailures"], out["Failures"])   # so each fails the run

    def gone_worktree(self):
        """Matt on at user scope, and installed at project scope from a worktree since removed, its parent too."""
        gone = os.path.join(self.work, "worktrees", "gone")
        self.save(self.known, {"claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}})
        self.save(os.path.join(self.state, "plugins.json"), [{"id": MATT, "scope": "user", "enabled": True},
                                                             {"id": MATT, "scope": "project", "enabled": True, "projectPath": gone}])
        self.save(self.settings, {"enabledPlugins": {MATT: True}})
        return gone

    def test_a_settings_file_the_uninstall_writes_in_a_folder_made_for_it_goes_with_its_folder(self):
        gone = self.gone_worktree()
        out = self.install(uninstallWrites=True)
        self.assertEqual((out["Failures"], out["RunFailures"], out["Gone"]), ([], [], []), out)
        self.assertEqual(out["Done"], ["claude plugin uninstall %s --scope project in %s" % (MATT, gone)])
        self.assertFalse(os.path.exists(os.path.join(self.work, "worktrees")))

    def test_a_folder_made_for_the_uninstall_that_it_wrote_into_stays_and_fails_the_run(self):
        gone = self.gone_worktree()
        out = self.install(uninstallLeaves=True)
        self.assertEqual(len(out["Failures"]), 1, out)
        self.assertTrue(out["Failures"][0].startswith("left %s, made for the uninstall of %s there: " % (gone, MATT)), out)
        self.assertEqual(out["RunFailures"], out["Failures"])   # red, and the run ends with failures
        self.assertEqual(os.listdir(gone), ["stray.txt"])   # never a recursive delete
        self.assertEqual(self.row()[1], "ok")

    def test_an_install_from_a_folder_that_cannot_be_made_again_stays_and_loads_nothing(self):
        # Here a file stands where its parent was; on a PC, a drive since removed.
        blocker = os.path.join(self.work, "a file")
        with open(blocker, "w", encoding="utf-8") as f:
            f.write("kept\n")
        gone = os.path.join(blocker, "gone")
        self.save(self.known, {"claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}})
        self.save(os.path.join(self.state, "plugins.json"), [{"id": MATT, "scope": "project", "enabled": True, "projectPath": gone}])
        out = self.install()
        self.assertEqual((out["Failures"], out["Gone"]), ([], [gone]), out)
        self.assertEqual(self.calls(), ["claude plugin install %s --scope user" % MATT])
        with open(blocker, encoding="utf-8") as f:
            self.assertEqual(f.read(), "kept\n")
        listed = self.load(os.path.join(self.state, "plugins.json"))
        self.assertEqual(sorted((p["scope"], p.get("projectPath", "")) for p in listed), [("project", gone), ("user", "")])

    def assert_project_installs_kept(self, out, folders, tracked, failure, state):
        """No project-scope uninstall ran: the failure, then why the installs stay; each clone's files and the CLI's
        project-scope records as they were, and the row failing."""
        self.assertEqual(out["Failures"], [failure, "kept the project-scope installs of %s in %s: it is %s at user scope"
                                           % (MATT, ", ".join(folders[:2]), state)])
        self.assertEqual(out["RunFailures"], [])   # the row fails for them
        self.assertEqual(out["Gone"], [folders[3]])   # it loads nothing, so it is no copy to keep
        self.assertFalse(os.path.exists(os.path.join(self.work, "worktrees")))   # nor made again
        self.assertNotIn("claude plugin uninstall %s --scope project" % MATT, self.calls())
        for d in folders[:3]:
            self.assertEqual(self.files(d), tracked[d], d)
        listed = self.load(os.path.join(self.state, "plugins.json"))
        self.assertEqual(sorted(p.get("projectPath", "") for p in listed if p["scope"] == "project"), sorted(folders))
        self.assertEqual(self.row()[1], "FAIL")

    def test_a_failed_user_scope_install_keeps_each_project_scope_install(self):
        # Offline, the install fails: the project-scope installs are the PC's only copy of Matt, so builders keep tdd.
        folders = self.clones()
        tracked = {d: self.files(d) for d in folders[:3]}
        out = self.install(installFail=MATT)
        self.assert_project_installs_kept(
            out, folders, tracked,
            "claude plugin install %s --scope user failed: Failed to install plugin: request timed out" % MATT, "not installed")

    def matt_off_at_user_scope(self):
        """Matt installed and off at user scope beside the clones' project-scope installs, as before #291."""
        listed = self.load(os.path.join(self.state, "plugins.json"))
        self.save(os.path.join(self.state, "plugins.json"), listed + [{"id": MATT, "scope": "user", "enabled": False}])
        self.save(self.settings, {"enabledPlugins": {MATT: False}})

    def test_a_failed_enable_keeps_each_project_scope_install(self):
        folders = self.clones()
        self.matt_off_at_user_scope()
        tracked = {d: self.files(d) for d in folders[:3]}
        out = self.install(enableFail=True)
        self.assert_project_installs_kept(
            out, folders, tracked,
            "claude plugin enable %s --scope user failed: Failed to enable plugin: settings.json is locked" % MATT, "off")

    def test_once_the_enable_turns_matt_on_each_project_scope_install_is_uninstalled(self):
        folders = self.clones()
        self.matt_off_at_user_scope()
        out = self.install()
        self.assertEqual((out["Failures"], out["Gone"]), ([], []), out)
        self.assertEqual(self.calls(), ["claude plugin enable %s --scope user" % MATT]
                         + ["claude plugin uninstall %s --scope project" % MATT] * 3)
        listed = self.load(os.path.join(self.state, "plugins.json"))
        self.assertEqual([p["projectPath"] for p in listed if p["scope"] == "project"], [folders[2]])
        self.assertEqual(self.row(), ("installed and on at user scope", "ok"))

    def test_matt_on_at_user_scope_with_a_load_error_keeps_each_project_scope_install(self):
        # The row's ok is the bar: a user-scope copy that fails to load gives no session his skills either.
        folders = self.clones()
        listed = self.load(os.path.join(self.state, "plugins.json"))
        self.save(os.path.join(self.state, "plugins.json"), listed + [{
            "id": MATT, "scope": "user", "enabled": True, "errors": ["Plugin failed to load: bad hooks.json"],
            "errorDetails": [{"type": "generic-error"}]}])
        self.save(self.settings, {"enabledPlugins": {MATT: True}})
        tracked = {d: self.files(d) for d in folders[:3]}
        out = self.install()
        self.assertEqual(out["Failures"], ["kept the project-scope installs of %s in %s: it is on at user scope with an "
                                           "error: Plugin failed to load: bad hooks.json"
                                           % (MATT, ", ".join(folders[:2]))])
        self.assertEqual(out["Gone"], [folders[3]])
        self.assertEqual(self.calls(), [])
        for d in folders[:3]:
            self.assertEqual(self.files(d), tracked[d], d)
        self.assertEqual(self.row()[1], "FAIL")

    def test_matt_on_with_a_load_error_and_no_project_install_is_a_failure(self):
        # The run prints a failure in red; with neither Done nor Failures it would print "installed and on" in grey.
        self.save(self.known, {"claude-plugins-official": {"source": {"source": "github", "repo": "anthropics/claude-plugins-official"}}})
        self.save(os.path.join(self.state, "plugins.json"), [{
            "id": MATT, "scope": "user", "enabled": True, "errors": ["Plugin failed to load: bad hooks.json"],
            "errorDetails": [{"type": "generic-error"}]}])
        self.save(self.settings, {"enabledPlugins": {MATT: True}})
        out = self.install()
        self.assertEqual((out["Done"], out["Failures"], out["Gone"]),
                         ([], ["%s: it is on at user scope with an error: Plugin failed to load: bad hooks.json" % MATT], []))
        self.assertEqual(self.calls(), [])


per_engine(MattPluginBase, globals())


class UserPluginRunStaticTest(unittest.TestCase):
    def test_each_failure_the_row_does_not_show_fails_the_run(self):
        # The row reads user scope alone, so a failed project-scope uninstall and a folder made for one and left behind
        # fail the run through Install-UserPlugin's RunFailures, not a pattern over the wording (#370 review).
        text = read("install.ps1")
        self.assertIn("$failures += @($mattNow.RunFailures)", text)
        self.assertNotIn("$f -like '* --scope project *'", text)


# A fake claude CLI for -Project, with several plugins: FAKE_STATE\known_marketplaces.json is the known marketplaces'
# record, as ~/.claude/plugins holds it (name: {source: {...}}), and FAKE_STATE\installs one "<id>|<projectPath>" line
# per installation. A marketplace added from owner/repo[#ref] is recorded as github, any other source as a git url, and
# named after its last segment, as 2.1.332 parses the add; an install without its marketplace fails with 2.1.332's
# wording, and one that works rewrites the project's .claude/settings.json (key order, LF), as the real CLI does.
PROJECT_DRIVER = r"""param([string]$Mode, [string]$Dir)
$ErrorActionPreference = 'Stop'
{HELPERS}
$knownFile = Join-Path $env:FAKE_STATE 'known_marketplaces.json'
$fakeClaude = {
  Add-Content -LiteralPath $env:FAKE_LOG -Value ('claude ' + ($args -join ' ') + ' in ' + (Get-Location).Path)
  $installs = Join-Path $env:FAKE_STATE 'installs'
  $record = [pscustomobject]@{}
  if (Test-Path -LiteralPath $knownFile) { $record = [IO.File]::ReadAllText($knownFile) | ConvertFrom-Json }
  $known = @($record.PSObject.Properties | ForEach-Object { $_.Name })
  $done = @(if (Test-Path -LiteralPath $installs) { Get-Content -LiteralPath $installs })
  $cmd = $args -join ' '
  $global:LASTEXITCODE = 0
  if ($cmd -eq 'plugin list --json') {
    $list = @([pscustomobject]@{ id = 'cc-plugin-privacy@builtin'; scope = 'user'; enabled = $true })
    # $env:FAKE_SKILLS_DIR: ids the engine loads from the project's .claude/skills/, listed as 2.1.332 lists them.
    foreach ($s in @(if ($env:FAKE_SKILLS_DIR) { $env:FAKE_SKILLS_DIR -split ',' })) {
      $list += [pscustomobject]@{ id = $s; scope = 'project'; enabled = $true; projectPath = $null; errors = $null }
    }
    foreach ($d in $done) {
      $parts = $d -split '\|', 2
      $list += [pscustomobject]@{ id = $parts[0]; scope = 'project'; enabled = $true; projectPath = $parts[1] }
    }
    Write-Output (ConvertTo-Json -InputObject $list -Compress)
  } elseif ($cmd -eq 'plugin marketplace list --json') {
    # [string]: 5.1's ConvertTo-Json writes Get-Content's note properties (PSPath and the rest) into a line it is given.
    Write-Output (ConvertTo-Json -InputObject @($known | ForEach-Object { [pscustomobject]@{ name = [string]$_ } }) -Compress)
  } elseif ($args.Count -eq 6 -and $cmd -like 'plugin marketplace add * --scope user' -and $args[3]) {
    $at, $ref = $args[3] -split '#', 2
    if ($at -match '^[\w.-]+/[\w.-]+$') { $src = [ordered]@{ source = 'github'; repo = $at } } else { $src = [ordered]@{ source = 'git'; url = $at } }
    if ($ref) { $src.ref = $ref }
    $record | Add-Member -NotePropertyName (($at -split '/')[-1] -replace '\.git$', '') -NotePropertyValue ([pscustomobject]@{ source = [pscustomobject]$src }) -Force
    [IO.File]::WriteAllText($knownFile, (ConvertTo-Json -InputObject $record -Depth 5))
  } elseif ($args.Count -eq 5 -and $cmd -like 'plugin install * --scope project') {
    $id = $args[2]
    $m = ($id -split '@')[-1]
    if ($known -notcontains $m) { Write-Output "Plugin $id not found in marketplace $m"; $global:LASTEXITCODE = 1; return }
    Add-Content -LiteralPath $installs -Value ($id + '|' + (Get-Location).Path)
    [IO.File]::WriteAllText((Join-Path (Get-Location).Path '.claude\settings.json'), "{`n  `"enabledPlugins`": {}`n}`n")
  } else { Write-Output "unknown command: $cmd"; $global:LASTEXITCODE = 2 }
}
$r = switch ($Mode) {
  'install' { Invoke-ProjectPlugins $Dir $fakeClaude $knownFile -userLevel @($env:FAKE_MATT) }   # install.ps1 -Project <path>
  'check' { Invoke-ProjectPlugins $Dir $fakeClaude $knownFile -DryRun -userLevel @($env:FAKE_MATT) }   # install.ps1 -Check -Project <path>
}
[Console]::Out.Write(($r | ConvertTo-Json -Compress -Depth 5))
"""

ALPHA, BETA, GAMMA = "alpha@claude-plugins-official", "beta@team-tools", "gamma@claude-plugins-official"
# A project's tracked settings: two plugins on, one off, and the source of the one marketplace that is not the official
# one. CRLF, so a rewrite that keeps the JSON but not the bytes shows.
PROJECT_SETTINGS = json.dumps({
    "enabledPlugins": {ALPHA: True, BETA: True, GAMMA: False},
    "extraKnownMarketplaces": {"team-tools": {"source": {"source": "github", "repo": "someone/team-tools"}}},
}, indent=2).replace("\n", "\r\n").encode("utf-8") + b"\r\n"


class ProjectSwitchBase:
    """install.ps1 -Project <path>: each plugin a clone's .claude/settings.json enables, installed at project scope from
    that clone when it is missing there, and one -Check row each."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "project.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(PROJECT_DRIVER.replace("{HELPERS}", ps_functions(
                "Read-Utf8", "Invoke-Git", "Get-MainCheckout", "Test-UnderFolder", "Get-MarketplaceNames",
                "Get-ProjectPluginState", "Get-PluginByHand", "Install-ProjectPlugin", "New-ProjectPluginFailure",
                "Get-ProjectPluginReport", "Get-ProjectPlugins", "Get-MarketplacePins", "Get-MarketplaceSourceName", "Resolve-LinkedPath", "Test-SameMarketplacePlace",
                "Get-MarketplaceGap", "Get-LeadRule", "Get-LeadSettings", "Get-LeadSettingsRow", "Install-LeadPlugin",
                "Invoke-ProjectPlugins")))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.project = os.path.join(self.work, "some-project")
        self.settings = os.path.join(self.project, ".claude", "settings.json")
        self.write_settings(PROJECT_SETTINGS)
        self.state = os.path.join(self.work, "state")
        os.makedirs(self.state)
        self.log = os.path.join(self.work, "calls.log")
        open(self.log, "w").close()
        self.env = dict(engine_env(self.engine[0]), FAKE_LOG=self.log, FAKE_STATE=self.state, FAKE_MATT=MATT)

    def write_settings(self, data):
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "wb") as f:
            f.write(data)

    def run_project(self, mode, **fakes):
        r = run_ps(self.engine[1] + [self.script, mode, self.project], dict(self.env, **fakes))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def calls(self):
        with open(self.log, encoding="utf-8") as f:
            return [l.strip().split(" in ", 1) for l in f if l.strip()]

    def rows(self, out):
        return {r["Name"]: (r["Status"], r["Actual"]) for r in out["Rows"]}

    def test_each_enabled_plugin_is_installed_from_the_project_with_its_marketplace_first(self):
        out = self.run_project("install")
        self.assertEqual(self.rows(out), {ALPHA: ("ok", "installed"), BETA: ("ok", "installed")}, out)
        commands = [c for c, _ in self.calls() if "list --json" not in c]
        self.assertEqual(commands, [
            "claude plugin marketplace add anthropics/claude-plugins-official --scope user",
            "claude plugin install %s --scope project" % ALPHA,
            "claude plugin marketplace add someone/team-tools --scope user",
            "claude plugin install %s --scope project" % BETA])
        for _, cwd in self.calls():
            self.assertEqual(os.path.normcase(os.path.realpath(cwd)), os.path.normcase(os.path.realpath(self.project)))
        self.assertTrue(any("installed %s at project scope" % ALPHA in l["Text"] for l in out["Lines"]), out)

    def test_a_second_run_installs_nothing(self):
        self.run_project("install")
        open(self.log, "w").close()
        out = self.run_project("install")
        self.assertEqual(self.rows(out), {ALPHA: ("ok", "installed"), BETA: ("ok", "installed")}, out)
        self.assertEqual({c for c, _ in self.calls()}, {"claude plugin list --json"})
        self.assertTrue(any("already installed" in l["Text"] for l in out["Lines"]), out)

    def test_the_projects_tracked_settings_keep_their_bytes(self):
        # The real CLI rewrites .claude/settings.json on install (2.1.332), which would leave the clone dirty.
        self.run_project("install")
        with open(self.settings, "rb") as f:
            self.assertEqual(f.read(), PROJECT_SETTINGS)

    def test_the_check_has_one_row_per_enabled_plugin_and_writes_nothing(self):
        before = snapshot(self.work)
        out = self.run_project("check")
        self.assertEqual(self.rows(out), {ALPHA: ("FAIL", "missing"), BETA: ("FAIL", "missing")}, out)
        self.assertEqual(out["Lines"], [], out)
        self.assertEqual({c for c, _ in self.calls()}, {"claude plugin list --json"})
        self.assertEqual({k: v for k, v in snapshot(self.work).items() if k != "calls.log"},
                         {k: v for k, v in before.items() if k != "calls.log"})
        with open(os.path.join(self.state, "installs"), "w", encoding="utf-8") as f:
            f.write("%s|%s\n" % (ALPHA, self.project))
        self.assertEqual(self.rows(self.run_project("check")), {ALPHA: ("ok", "installed"), BETA: ("FAIL", "missing")})

    def test_a_project_that_enables_none_has_one_ok_row_and_an_unreadable_file_a_fail(self):
        for data, status, actual in ((b'{"enabledPlugins": {"x@claude-plugins-official": false}}', "ok", "none enabled in "),
                                     (None, "ok", "none enabled in "),
                                     (b"{ not json", "FAIL", "unreadable: ")):
            with self.subTest(data=data):
                if data is None:
                    os.remove(self.settings)
                else:
                    self.write_settings(data)
                [row] = self.run_project("check")["Rows"]
                self.assertEqual((row["Name"], row["Status"]), ("Project plugins", status), row)
                self.assertTrue(row["Actual"].startswith(actual), row)
        shutil.rmtree(self.project)
        [row] = self.run_project("check")["Rows"]
        self.assertEqual((row["Status"], row["Actual"]), ("FAIL", "no folder " + self.project), row)

    def test_the_engines_own_plugins_are_not_marketplace_plugins_and_are_left_alone(self):
        # #115 item 1: `@skills-dir` names a plugin the engine loads from the project's .claude/skills/ (2.1.332), listed
        # enabled with no projectPath and no errors; there is no skills-dir marketplace to add or install it from.
        own = ["superpowers@skills-dir", "tool@builtin", "cli@inline", "web@synced"]
        self.write_settings(json.dumps({"enabledPlugins": dict.fromkeys([ALPHA, *own], True)}).encode("utf-8"))
        fakes = {"FAKE_SKILLS_DIR": ",".join(own)}
        self.assertEqual(self.rows(self.run_project("check", **fakes)), {ALPHA: ("FAIL", "missing")})
        out = self.run_project("install", **fakes)
        self.assertEqual(self.rows(out), {ALPHA: ("ok", "installed")}, out)
        self.assertFalse([c for c, _ in self.calls() if any(o in c or o.split("@")[1] in c for o in own)], self.calls())
        self.write_settings(json.dumps({"enabledPlugins": dict.fromkeys(own, True)}).encode("utf-8"))
        [row] = self.run_project("check", **fakes)["Rows"]
        self.assertEqual((row["Name"], row["Status"]), ("Project plugins", "ok"), row)
        self.assertIn("superpowers@skills-dir", row["Actual"])

    def test_matt_is_never_installed_at_project_scope(self):
        # #291 put Matt Pocock's plugin on at user scope, and its run uninstalls each project-scope install of him; a
        # -Project install of him there would bounce on every run.
        self.write_settings(json.dumps({"enabledPlugins": {MATT: True, ALPHA: True}}).encode("utf-8"))
        out = self.run_project("install")
        self.assertEqual(self.rows(out), {ALPHA: ("ok", "installed")}, out)
        self.assertFalse([c for c, _ in self.calls() if MATT in c], self.calls())
        self.write_settings(json.dumps({"enabledPlugins": {MATT: True}}).encode("utf-8"))
        [row] = self.run_project("check")["Rows"]
        self.assertEqual((row["Name"], row["Status"]), ("Project plugins", "ok"), row)
        self.assertIn("on at user scope from the PC's own run: " + MATT, row["Actual"])

    def test_a_marketplace_with_no_known_source_is_not_added_and_the_failure_says_so(self):
        # Nothing says where team-tools comes from, so no add is tried and the by-hand line holds no empty add.
        self.write_settings(json.dumps({"enabledPlugins": {BETA: True}}).encode("utf-8"))
        out = self.run_project("install")
        self.assertEqual(self.rows(out)[BETA][0], "FAIL", out)
        self.assertFalse([c for c, _ in self.calls() if "marketplace add" in c], self.calls())
        texts = [l["Text"] for l in out["Lines"]]
        self.assertTrue(any("team-tools" in t and "extraKnownMarketplaces" in t for t in texts), texts)
        [hand] = [t for t in texts if "by hand" in t]
        self.assertNotIn("marketplace add", hand)
        self.assertIn("claude plugin install %s --scope project" % BETA, hand)

    def forget(self):
        """A fresh config again: no marketplace known, nothing installed, no calls logged."""
        for name in ("known_marketplaces.json", "installs"):
            if os.path.exists(os.path.join(self.state, name)):
                os.remove(os.path.join(self.state, name))
        open(self.log, "w").close()

    def team_tools(self, source):
        self.write_settings(json.dumps({"enabledPlugins": {BETA: True},
                                        "extraKnownMarketplaces": {"team-tools": {"source": source}}}).encode("utf-8"))
        out = self.run_project("install")
        return out, [c for c, _ in self.calls() if "marketplace add" in c]

    def test_a_pinned_ref_goes_to_the_add_after_a_hash(self):
        # PR #108 review round 2: the add took the default branch. 2.1.332's add reads owner/repo#ref and <git url>#ref.
        for source, add in (({"source": "github", "repo": "someone/team-tools", "ref": "v2"}, "someone/team-tools#v2"),
                            ({"source": "git", "url": "https://example.com/team-tools.git", "ref": "stable"},
                             "https://example.com/team-tools.git#stable"),
                            ({"source": "git", "url": "git@example.com:someone/team-tools.git", "ref": "stable"},
                             "git@example.com:someone/team-tools.git#stable")):
            with self.subTest(source=source):
                self.forget()
                out, adds = self.team_tools(source)
                self.assertEqual(adds, ["claude plugin marketplace add %s --scope user" % add])
                self.assertEqual(self.rows(out), {BETA: ("ok", "installed")}, out)

    def test_a_pin_the_add_cannot_take_is_added_without_it_and_the_row_says_so(self):
        # The add has no form for a sub-path (path, the marketplace.json in the repo), nor for a ref after a URL the CLI
        # does not read as git (2.1.332), so the row fails and names what was dropped rather than reading ok.
        for source, add, dropped in (
                ({"source": "github", "repo": "someone/team-tools", "path": "alt/marketplace.json"}, "someone/team-tools",
                 "path alt/marketplace.json"),
                ({"source": "git", "url": "https://example.com/team-tools", "ref": "stable"}, "https://example.com/team-tools",
                 "ref stable")):
            with self.subTest(source=source):
                self.forget()
                out, adds = self.team_tools(source)
                self.assertEqual(adds, ["claude plugin marketplace add %s --scope user" % add])
                status, actual = self.rows(out)[BETA]
                self.assertEqual(status, "FAIL", out)
                self.assertIn("installed", actual)
                self.assertIn(dropped, actual)
                self.assertTrue(any(dropped in l["Text"] for l in out["Lines"]), out)

    def know(self, source):
        """The team-tools marketplace already known here, recorded with `source`."""
        with open(os.path.join(self.state, "known_marketplaces.json"), "w", encoding="utf-8") as f:
            json.dump({"team-tools": {"source": source, "installLocation": "C:\\x", "lastUpdated": "2026-11-30T00:00:00Z"}}, f)

    def test_a_marketplace_known_with_its_pins_is_ok(self):
        pinned = {"source": "github", "repo": "someone/team-tools", "ref": "v2", "path": "alt/marketplace.json",
                  "sparsePaths": ["plugins", "alt"]}
        self.know(dict(pinned, sparsePaths=["alt", "plugins"]))   # the same paths, in another order
        out, adds = self.team_tools(pinned)
        self.assertEqual(adds, [])
        self.assertEqual(self.rows(out), {BETA: ("ok", "installed")}, out)
        self.assertEqual(self.rows(self.run_project("check")), {BETA: ("ok", "installed")})

    def test_a_marketplace_known_from_another_source_fails_the_row_on_every_run(self):
        # #115 item 5 (#109 item 5): the install returned early once the plugin was there, so a second run and the check
        # read ok while the marketplace stayed unpinned; and a marketplace already known from elsewhere was never compared.
        for pinned, dropped in (({"source": "github", "repo": "someone/team-tools", "ref": "v2"}, "ref v2"),
                                ({"source": "github", "repo": "someone/team-tools", "path": "alt/marketplace.json"},
                                 "path alt/marketplace.json"),
                                ({"source": "github", "repo": "someone/team-tools", "sparsePaths": ["plugins"]},
                                 "sparsePaths plugins")):
            with self.subTest(pinned=pinned):
                self.forget()
                self.know({"source": "github", "repo": "someone/team-tools", "ref": "v1"})
                out, adds = self.team_tools(pinned)
                self.assertEqual(adds, [])
                for run in (out, self.run_project("install"), self.run_project("check")):
                    status, actual = self.rows(run)[BETA]
                    self.assertEqual(status, "FAIL", run)
                    self.assertTrue(actual.startswith("installed; "), actual)
                    self.assertIn(dropped, actual)

    def test_a_pin_the_add_dropped_still_fails_the_second_run_and_the_check(self):
        out, adds = self.team_tools({"source": "github", "repo": "someone/team-tools", "path": "alt/marketplace.json"})
        self.assertEqual(adds, ["claude plugin marketplace add someone/team-tools --scope user"])
        for run in (out, self.run_project("install"), self.run_project("check")):
            status, actual = self.rows(run)[BETA]
            self.assertEqual(status, "FAIL", run)
            self.assertIn("path alt/marketplace.json", actual)

    def test_a_marketplace_known_from_another_repo_fails_the_row_though_nothing_is_pinned(self):
        # PR #118 review round 3, finding 4: only the pins were compared, and only when the project pinned something.
        self.know({"source": "github", "repo": "other/team-tools"})
        out, adds = self.team_tools({"source": "github", "repo": "someone/team-tools"})
        self.assertEqual(adds, [])
        for run in (out, self.run_project("install"), self.run_project("check")):
            status, actual = self.rows(run)[BETA]
            self.assertEqual(status, "FAIL", run)
            self.assertTrue(actual.startswith("installed; "), actual)
            self.assertIn("other/team-tools", actual)
            self.assertIn("someone/team-tools", actual)

    def test_a_marketplace_known_from_the_same_repo_is_ok_in_any_form_the_engine_takes_for_it(self):
        # 2.1.332 records the source as added (`owner/repo` as github, a github.com URL as git), and takes a github.com
        # git URL, with or without .git, for its owner/repo, the owner and repo in any case, when it compares two sources.
        for known in ({"source": "github", "repo": "someone/team-tools"},
                      {"source": "github", "repo": "Someone/Team-Tools"},
                      {"source": "git", "url": "https://github.com/someone/team-tools.git"},
                      {"source": "git", "url": "https://github.com/Someone/team-tools"},
                      {"source": "git", "url": "git@github.com:someone/team-tools.git"}):
            with self.subTest(known=known):
                self.forget()
                self.know(known)
                out, adds = self.team_tools({"source": "github", "repo": "someone/team-tools"})
                self.assertEqual(adds, [])
                self.assertEqual(self.rows(out), {BETA: ("ok", "installed")}, out)
                self.assertEqual(self.rows(self.run_project("check")), {BETA: ("ok", "installed")})

    def test_a_pin_known_in_another_case_is_a_gap(self):
        # PR #118 review round 3, finding 7: refs and paths are case-sensitive, so V2 is not v2.
        for known, pinned, gap in (({"ref": "V2"}, {"ref": "v2"}, "ref v2"),
                                   ({"path": "Alt/marketplace.json"}, {"path": "alt/marketplace.json"},
                                    "path alt/marketplace.json")):
            with self.subTest(pinned=pinned):
                self.forget()
                self.know(dict({"source": "github", "repo": "someone/team-tools"}, **known))
                out, _ = self.team_tools(dict({"source": "github", "repo": "someone/team-tools"}, **pinned))
                for run in (out, self.run_project("check")):
                    status, actual = self.rows(run)[BETA]
                    self.assertEqual(status, "FAIL", run)
                    self.assertIn(gap, actual)

    def test_a_local_marketplace_is_compared_by_its_full_path_from_the_project(self):
        # The add runs in the clone and 2.1.332 records a local path resolved, so ./team-tools there is that full path.
        here = os.path.join(self.project, "team-tools")
        for known, status in ((here, "ok"), (os.path.join(self.work, "team-tools"), "FAIL")):
            with self.subTest(known=known):
                self.forget()
                self.know({"source": "directory", "path": known})
                out, adds = self.team_tools({"source": "directory", "path": "./team-tools"})
                self.assertEqual(adds, [])
                for run in (out, self.run_project("check")):
                    self.assertEqual(self.rows(run)[BETA][0], status, run)

    def test_a_local_marketplace_is_the_same_place_in_another_case(self):
        # #132 (#119 item 1): `-Check -Project c:\dev\proj` failed a marketplace recorded as C:\dev\proj\team-tools, as
        # the places were compared case-sensitively; Windows paths are not.
        here = os.path.join(self.project, "team-tools")
        for kind, declared, known, status in (
                ("directory", "./team-tools", here.swapcase(), "ok"),
                ("file", "./team-tools/marketplace.json", os.path.join(here, "marketplace.json").swapcase(), "ok"),
                ("directory", "./team-tools", os.path.join(self.work, "team-tools").swapcase(), "FAIL")):
            with self.subTest(kind=kind, known=known):
                self.forget()
                self.know({"source": kind, "path": known})
                out, _ = self.team_tools({"source": kind, "path": declared})
                for run in (out, self.run_project("check")):
                    self.assertEqual(self.rows(run)[BETA][0], status, run)

    def test_a_local_marketplace_is_the_same_place_through_a_junction(self):
        # #132: a project reached through a junction (C:\dev\a pointing to C:\dev\b) against a record of the target path,
        # and the other way round; a junction to another folder is still another place.
        real = self.project
        link, elsewhere = os.path.join(self.work, "link"), os.path.join(self.work, "elsewhere")
        os.makedirs(os.path.join(elsewhere, "team-tools"))
        for name, target in ((link, real), (os.path.join(self.work, "other-link"), elsewhere)):
            subprocess.run(["cmd", "/c", "mklink", "/J", name, target], check=True, capture_output=True)
            self.addCleanup(os.rmdir, name)   # the junction only, never its target
        # PR #133 review: a trailing separator, kept when no link is on the path, is still the same folder.
        for project, declared, known, status in (
                (link, "./team-tools", os.path.join(real, "team-tools"), "ok"),
                (real, "./team-tools", os.path.join(link, "team-tools"), "ok"),
                (link, "./team-tools/", os.path.join(real, "team-tools"), "ok"),
                (real, "./team-tools/", os.path.join(real, "team-tools"), "ok"),
                (real, "./team-tools", os.path.join(link, "team-tools") + "\\", "ok"),
                (link, "./team-tools", os.path.join(self.work, "other-link", "team-tools"), "FAIL")):
            with self.subTest(project=project, declared=declared, known=known):
                self.project = project
                self.forget()
                self.know({"source": "directory", "path": known})
                out, _ = self.team_tools({"source": "directory", "path": declared})
                for run in (out, self.run_project("check")):
                    self.assertEqual(self.rows(run)[BETA][0], status, run)


per_engine(ProjectSwitchBase, globals())


# install.ps1 -Project on a project with a lead agent (spec #285, stories 23 to 26 and 46): the fake CLI of the designer
# plugins' tests (FAKE_PLUGIN_CLI), which installs, enables and disables at user scope and installs at project scope.
LEAD_PROJECT_FUNCTIONS = DESIGNER_PLUGIN_FUNCTIONS + (
    "Get-ProjectPluginState", "Get-PluginByHand", "Install-ProjectPlugin", "New-ProjectPluginFailure",
    "Get-ProjectPluginReport", "Get-ProjectPlugins", "Get-LeadRule", "Get-LeadSettings", "Get-LeadSettingsRow", "Install-LeadPlugin",
    "Invoke-ProjectPlugins", "Get-StateValue", "Set-StateValue", "Update-LeadPluginRecord")


class LeadProjectBase:
    """install.ps1 -Project <path> on a project whose top level holds .claude/<name>-settings.json and
    .claude/agents/<name>.md: the lead file's marketplace plugins are installed at user scope (so no project settings
    file is written back, C26), the tracked .claude/settings.json's at project scope beside them (story 20), and the
    `Lead settings` row checks the lead file (C15)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.claude = os.path.join(self.work, "home", ".claude")
        self.state = os.path.join(self.work, "cli")
        self.run_dir = os.path.join(self.claude, "plugins")
        for d in (self.state, self.claude):
            os.makedirs(d)
        self.settings = os.path.join(self.claude, "settings.json")
        self.known = os.path.join(self.state, "known_marketplaces.json")
        self.log = os.path.join(self.work, "calls.log")
        self.cwd_log = os.path.join(self.work, "cwd.log")
        for log in (self.log, self.cwd_log):
            open(log, "w").close()
        self.project = os.path.join(self.work, "acme project")
        # The plain sessions' file enables GAMMA; the lead file ALPHA and BETA. CRLF, so a rewrite shows.
        self.write(".claude/settings.json", {"enabledPlugins": {GAMMA: True}})
        self.lead("acme", {"enabledPlugins": {ALPHA: True, BETA: True},
                           "extraKnownMarketplaces": {"team-tools": {"source": {"source": "github", "repo": "someone/team-tools"}}}})

    def write(self, rel, value):
        path = os.path.join(self.project, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = value if isinstance(value, bytes) else json.dumps(value, indent=2).replace("\n", "\r\n").encode("utf-8")
        with open(path, "wb") as f:
            f.write(data)

    def lead(self, name, settings, agent=True):
        self.write(".claude/%s-settings.json" % name, settings)
        if agent:
            self.write(".claude/agents/%s.md" % name, b"---\r\nname: %s\r\n---\r\n" % name.encode())

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*LEAD_PROJECT_FUNCTIONS))
                    .replace("{BODY}", FAKE_PLUGIN_CLI + body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"state": self.state, "settings": self.settings, "known": self.known, "log": self.log,
                       "cwdLog": self.cwd_log, "runDir": self.run_dir, "project": self.project, "matt": MATT,
                       **inputs}, f)
        r = run_engine(self.engine, script, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def run_project(self, dry=False, **inputs):
        """install.ps1 -Project <path>, or with dry -Check -Project <path>, as its main block runs it: with the
        leadPlugins the state file records before the run, which the run then records anew outside -Check."""
        body = ("$r = Invoke-ProjectPlugins $in.project $fakeClaude $in.known -userSettingsFile $in.settings "
                "-runDir $in.runDir -userLevel @($in.matt) -recorded @(Get-StateValue $in.stateFile 'leadPlugins' | "
                "Where-Object { $_ })%s; " % (" -DryRun" if dry else ""))
        if not dry:
            body += "[void](Update-LeadPluginRecord $in.stateFile @($r.LeadPlugins) $in.settings $fakeClaude); "
        return self.run_fn(body + "$r", stateFile=self.state_file, **inputs)

    @property
    def state_file(self):
        return os.path.join(self.claude, "claude-setup-state.json")

    def state_now(self):
        if not os.path.exists(self.state_file):
            return None
        with open(self.state_file, encoding="utf-8") as f:
            return json.load(f)

    def rows(self, out):
        return {r["Name"]: (r["Status"], r["Actual"]) for r in out["Rows"]}

    def calls(self, writes_only=True):
        with open(self.log, encoding="utf-8") as f:
            calls = [line.strip() for line in f if line.strip()]
        open(self.log, "w").close()
        return [c for c in calls if not (writes_only and c.endswith("list --json"))]

    def project_files(self):
        return {k: v[0] for k, v in snapshot(self.project).items() if isinstance(v, tuple)}

    def test_the_lead_files_plugins_go_to_user_scope_off_there_and_the_clone_is_not_written(self):
        before = self.project_files()
        out = self.run_project()
        with open(self.log, encoding="utf-8") as f, open(self.cwd_log, encoding="utf-8") as g:
            where = {os.path.normcase(d.strip()) for c, d in zip(f, g) if not c.strip().endswith(("list --json", "--scope project"))}
        self.assertEqual(where, {os.path.normcase(self.run_dir)})   # every user-scope write from a folder in no clone
        self.assertEqual(self.calls(), [
            "claude plugin marketplace add anthropics/claude-plugins-official --scope user",
            "claude plugin install %s --scope user" % ALPHA,
            "claude plugin disable %s --scope user" % ALPHA,
            "claude plugin marketplace add someone/team-tools --scope user",
            "claude plugin install %s --scope user" % BETA,
            "claude plugin disable %s --scope user" % BETA,
            "claude plugin install %s --scope project" % GAMMA])   # the tracked file's (story 20)
        # Off at user scope, so a plain session loads neither; the lead file turns them on for the lead's sessions.
        with open(self.settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["enabledPlugins"], {ALPHA: False, BETA: False})
        self.assertEqual(self.project_files(), before)
        rows = self.rows(out)
        self.assertEqual(rows["Lead settings"][0], "ok", out)
        self.assertEqual({k: v[0] for k, v in rows.items()}, {"Lead settings": "ok", ALPHA: "ok", BETA: "ok", GAMMA: "ok"}, out)
        self.assertEqual(rows[ALPHA][1], "installed, off at user scope")
        self.assertTrue(any("disable %s" % BETA in l["Text"] for l in out["Lines"]), out)
        self.assertEqual(self.rows(self.run_project()), rows)
        self.assertEqual(self.calls(), [])   # a second run changes nothing

    def test_a_lead_plugin_left_on_at_user_scope_fails_its_row_until_a_later_run_turns_it_off(self):
        # C26: a plain session loads nothing a project added. A disable that fails leaves the plugin on at user scope,
        # where every plain session loads it; the row fails (so the run does), -Check says so without changing anything,
        # and the next run turns it off rather than taking an installed plugin as done.
        out = self.run_project(disableFail=ALPHA)
        self.assertEqual(self.calls()[:2], ["claude plugin marketplace add anthropics/claude-plugins-official --scope user",
                                            "claude plugin install %s --scope user" % ALPHA])
        self.assertEqual(self.rows(out)[ALPHA][0], "FAIL", out)
        self.assertIn("on at user scope", self.rows(out)[ALPHA][1])
        self.assertTrue(any("disable %s --scope user failed: Failed to disable plugin" % ALPHA in l["Text"] for l in out["Lines"]), out)
        self.assertEqual(self.rows(out)[BETA], ("ok", "installed, off at user scope"), out)
        self.assertEqual(self.check()[ALPHA][0], "FAIL")
        out = self.run_project()
        self.assertEqual(self.calls(), ["claude plugin disable %s --scope user" % ALPHA])
        self.assertEqual(self.rows(out)[ALPHA], ("ok", "installed, off at user scope"), out)
        with open(self.settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["enabledPlugins"], {ALPHA: False, BETA: False})

    def test_the_tracked_settings_plugins_are_installed_at_project_scope_beside_the_lead_files(self):
        # Story 20: .claude/settings.json stays for what every session in the clone needs, so its plugins are installed
        # as in a clone with no lead file, at project scope with the file's bytes put back; the lead file's go to user
        # scope, off there. Each has its row.
        self.assertEqual(self.check()[GAMMA], ("FAIL", "missing"))
        before = self.project_files()
        out = self.run_project()
        self.assertIn("claude plugin install %s --scope project" % GAMMA, self.calls())
        rows = self.rows(out)
        self.assertEqual(rows[GAMMA], ("ok", "installed"), out)
        self.assertEqual((rows[ALPHA], rows[BETA]), (("ok", "installed, off at user scope"),) * 2, out)
        self.assertEqual(self.project_files(), before)   # the tracked file keeps its bytes
        with open(self.settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["enabledPlugins"], {ALPHA: False, BETA: False})
        self.assertEqual(self.rows(self.run_project()), rows)
        self.assertEqual(self.calls(), [])   # a second run changes nothing

    def test_a_plugin_in_both_files_is_installed_at_project_scope_alone(self):
        # The tracked file turns it on for every session in the clone, the lead's included, so its project-scope install
        # is the one they need; a user-scope one would add nothing for the lead and touch every other project's scope.
        self.lead("acme", {"enabledPlugins": {ALPHA: True, GAMMA: True}})
        out = self.run_project()
        calls = self.calls()
        self.assertIn("claude plugin install %s --scope project" % GAMMA, calls)
        self.assertEqual([c for c in calls if GAMMA in c and c.endswith("--scope user")], [], calls)
        self.assertEqual([r["Name"] for r in out["Rows"]].count(GAMMA), 1, out)
        self.assertEqual(self.rows(out)[GAMMA], ("ok", "installed"), out)
        with open(self.settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["enabledPlugins"], {ALPHA: False})
        self.assertEqual([r["Name"] for r in self.run_project(dry=True)["Rows"]].count(GAMMA), 1)

    def record(self, state):
        """install.ps1 -Project outside -Check, with the state file starting as $state: the state file after."""
        with open(self.state_file, "w", encoding="utf-8") as f:
            json.dump(state, f)
        self.run_project()
        return self.state_now()

    def user_plugin(self, plugin_id, on):
        """Plugin $plugin_id installed at user scope before the run, on or off there in ~/.claude/settings.json."""
        with open(os.path.join(self.state, "plugins.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": plugin_id, "scope": "user", "enabled": on}], f)
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump({"enabledPlugins": {plugin_id: on}}, f)

    def test_a_plugin_the_user_turned_on_at_user_scope_is_left_on_and_not_recorded(self):
        # The owner's decision of 2026-12-13 (PR #300 review): a lead file naming a plugin the user installed and
        # turned on at user scope on purpose does not switch it off everywhere. Only one this step installed, now or
        # by an earlier -Project (leadPlugins), is turned off.
        self.user_plugin(ALPHA, True)
        self.assertEqual(self.check()[ALPHA][0], "ok")
        out = self.run_project()
        self.assertEqual([c for c in self.calls() if ALPHA in c], [])
        with open(self.settings, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["enabledPlugins"], {ALPHA: True, BETA: False})   # BETA: installed now, off
        status, actual = self.rows(out)[ALPHA]
        self.assertEqual(status, "ok", out)
        self.assertIn("on at user scope as the user's own", actual)
        self.assertEqual(self.rows(out)[BETA], ("ok", "installed, off at user scope"), out)
        self.assertEqual(self.state_now(), {"leadPlugins": [BETA]})
        self.run_project()
        self.assertEqual(self.calls(), [])   # a second run leaves it on too

    def test_a_recorded_lead_plugin_found_on_is_turned_off(self):
        # Installed by an earlier -Project, so the lead's: turned back off when something turned it on.
        self.user_plugin(ALPHA, True)
        state = self.record({"leadPlugins": [ALPHA]})
        self.assertIn("claude plugin disable %s --scope user" % ALPHA, self.calls())
        with open(self.settings, encoding="utf-8") as f:
            self.assertIs(json.load(f)["enabledPlugins"][ALPHA], False)
        self.assertEqual(state, {"leadPlugins": [ALPHA, BETA]})

    def test_each_run_records_the_lead_files_plugins_beside_those_still_at_user_scope(self):
        # setup-check allows a lead file's plugins at user scope, false in enabledPlugins, by this record (PR #300
        # review): a union across projects, an id dropped only once it is no longer installed at user scope. A plugin
        # left to the tracked file (project scope) or to the PC's own run (Matt's) is no lead file's.
        with open(os.path.join(self.state, "plugins.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": "old@team-tools", "scope": "user", "enabled": False}], f)
        self.lead("acme", {"enabledPlugins": {ALPHA: True, BETA: True, GAMMA: True, MATT: True},
                           "extraKnownMarketplaces": {"team-tools": {"source": {"source": "github", "repo": "someone/team-tools"}}}})
        state = self.record({"cleanSlate": "2026-11-28", "leadPlugins": ["old@team-tools", "gone@team-tools"]})
        self.assertEqual(state, {"cleanSlate": "2026-11-28", "leadPlugins": ["old@team-tools", ALPHA, BETA]})
        self.assertEqual(self.record(state), state)   # a second run records the same
        # One entry is still a list, as setup-check reads it. ALPHA, off at user scope but in no record, is no longer
        # known as this step's install, so it is the user's and stays out: recorded, a later switch-on would be undone.
        delta = "delta@claude-plugins-official"
        self.lead("acme", {"enabledPlugins": {ALPHA: True, delta: True}})
        self.assertEqual(self.record({})["leadPlugins"], [delta])

    def check(self):
        """-Check -Project: the rows, after asserting it ran only the list commands and wrote nothing."""
        self.calls()
        before = snapshot(self.work)
        out = self.run_project(dry=True)
        self.assertEqual(out["Lines"], [], out)
        self.assertEqual(set(self.calls(writes_only=False)) - {"claude plugin list --json", "claude plugin marketplace list --json"}, set())
        self.assertEqual({k: v for k, v in snapshot(self.work).items() if not k.endswith(".log")},
                         {k: v for k, v in before.items() if not k.endswith(".log")})
        return self.rows(out)

    def test_the_check_reads_the_lead_file_and_writes_nothing(self):
        lead_file = os.path.join(self.project, ".claude", "acme-settings.json")
        self.assertEqual(self.check(), {"Lead settings": ("ok", lead_file + ": JSON, none of those keys"),
                                        ALPHA: ("FAIL", "missing"), BETA: ("FAIL", "missing"), GAMMA: ("FAIL", "missing")})

    def test_the_lead_settings_row_fails_a_file_that_is_not_json_or_sets_a_per_pc_key(self):
        # C15: a --settings file outranks .claude/settings.local.json, which keeps the advisor and the shared memory, and
        # its CLAUDE_CODE_PLUGIN_DIRS replaces the PC's own user-level one (2.1.346).
        lead_file = os.path.join(self.project, ".claude", "acme-settings.json")
        for data, actual in (
                (b"{ not json", lead_file + " is not JSON: "),
                (b"[]", lead_file + " is not a JSON object"),
                ({"advisorModel": "opus"}, lead_file + " sets advisorModel"),
                ({"autoMemoryDirectory": "C:/x", "env": {"CLAUDE_CODE_PLUGIN_DIRS": "C:/y"}},
                 lead_file + " sets autoMemoryDirectory, env.CLAUDE_CODE_PLUGIN_DIRS"),
                ({"env": {"claude_code_plugin_dirs": "C:/y"}}, lead_file + " sets env.claude_code_plugin_dirs"),
                # Claude Code reads settings keys in their exact case, so these set nothing.
                ({"AdvisorModel": "opus", "Env": {"CLAUDE_CODE_PLUGIN_DIRS": "C:/y"}, "env": {"OTHER": "1"}},
                 lead_file + ": JSON, none of those keys")):
            with self.subTest(data=data):
                self.write(".claude/acme-settings.json", data)
                status, got = self.check()["Lead settings"]
                self.assertTrue(got.startswith(actual), got)
                self.assertEqual(status, "ok" if actual.endswith("none of those keys") else "FAIL", got)

    def test_a_lead_that_lead_would_not_start_fails_its_row_and_only_the_tracked_files_plugins_are_installed(self):
        # Story 10: `lead` starts nothing with several lead files, or one without its agent file; -Project installs
        # nothing from any lead file either, rather than guess which one the project means. The tracked
        # .claude/settings.json is no lead file: its plugins are installed and checked as in a clone with none, so a
        # stray old-settings.json never costs every session there its plugins.
        for name, agent, actual in (("other", True, "several lead settings files, so lead starts none: acme-settings.json, other-settings.json"),
                                    (None, False, "has no agent file ")):
            with self.subTest(actual=actual):
                if name:
                    self.lead(name, {"enabledPlugins": {DESIGNER_IDS[1]: True}})
                else:
                    os.remove(os.path.join(self.project, ".claude", "other-settings.json"))
                    os.remove(os.path.join(self.project, ".claude", "agents", "acme.md"))
                self.assertEqual(list(self.check()), ["Lead settings", GAMMA])
                before = self.project_files()
                out = self.run_project()
                # The first pass installs GAMMA; the second finds it installed.
                self.assertLessEqual(set(self.calls()), {"claude plugin marketplace add anthropics/claude-plugins-official --scope user",
                                                         "claude plugin install %s --scope project" % GAMMA})
                self.assertEqual(self.project_files(), before)
                self.assertEqual([r["Name"] for r in out["Rows"]], ["Lead settings", GAMMA], out)
                row = out["Rows"][0]
                self.assertEqual(row["Status"], "FAIL", row)
                self.assertIn(actual, row["Actual"])
                self.assertEqual(out["Rows"][1]["Status"], "ok", out)
        self.assertFalse(os.path.exists(self.settings))   # no lead file's plugin reached user scope

    def test_matt_named_in_either_file_is_left_to_the_pcs_own_run(self):
        # #291 put Matt Pocock's plugin on at user scope on every run; -Project never installs or turns him off,
        # whether the lead file or the tracked one names him.
        self.lead("acme", {"enabledPlugins": {MATT: True}})
        self.write(".claude/settings.json", {"enabledPlugins": {MATT: True}})
        for out in (self.run_project(dry=True), self.run_project()):
            self.assertEqual(self.calls(), [])
            for name in ("Lead plugins", "Project plugins"):
                self.assertEqual(self.rows(out)[name][0], "ok", out)
                self.assertIn("on at user scope from the PC's own run: " + MATT, self.rows(out)[name][1])
        self.assertFalse(os.path.exists(self.settings))

    def test_a_local_marketplace_is_added_from_its_full_path_in_the_project(self):
        # The add runs in no clone, so a path the lead file gives from the project's folder is made full from there.
        market = os.path.join(self.project, "local-tools")
        self.write("local-tools/.claude-plugin/marketplace.json", {"name": "local-tools", "plugins": []})
        subprocess.run(["git", "init", "-q", market], check=True)
        subprocess.run(["git", "-C", market, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
                        "--allow-empty", "-m", "x"], check=True)
        self.lead("acme", {"enabledPlugins": {"delta@local-tools": True},
                           "extraKnownMarketplaces": {"local-tools": {"source": {"source": "directory", "path": "./local-tools"}}}})
        out = self.run_project()
        self.assertEqual(self.calls()[0], "claude plugin marketplace add %s --scope user" % market)
        self.assertEqual(self.rows(out)["delta@local-tools"], ("ok", "installed, off at user scope"), out)


per_engine(LeadProjectBase, globals())


WIKI_FUNCTIONS = ("Invoke-GhGit", "Invoke-Git", "Get-WikiState", "Update-Wiki", "Get-WikiRow", "Get-GitIdentity",
                  "Get-RepoIdentityFix", "Set-RepoIdentity", "Set-WikiIdentity", "Get-CommitIdentityRow")
WIKI_DRIVER = """param([string]$Mode, [string]$Dir, [string]$Url, [string]$Gh, [string]$Source)
$ErrorActionPreference = 'Stop'
{HELPERS}
{LOCALWORK}
# $Gh = '1': the installer's own git, with GitHub CLI's credentials (a local remote never asks for any).
# $Gh = 'warn': git, then a native stderr warning such as Git for Windows prints on a clean clone, git's exit code kept.
$git = switch ($Gh) {
  '1' { { Invoke-GhGit @args } }
  'warn' { {WARN_GIT} }
  default { { & git @args } }
}
# GitHub CLI, stubbed ($ghCli: $Gh above is another variable only by case, which PowerShell ignores): `gh api user`
# prints the file $env:FAKE_GH names (the account's JSON, UTF-8 bytes from a native process, as gh writes them), or with
# 'signed-out' fails as gh does when no one is signed in (its advice on stderr, exit 4). Each call is logged to $env:FAKE_GH_LOG.
$ghCli = {
  Add-Content -LiteralPath $env:FAKE_GH_LOG -Value ('gh ' + ($args -join ' '))
  if ($env:FAKE_GH -eq 'signed-out') { & $env:ComSpec /d /c 'echo To get started with GitHub CLI, please run:  gh auth login 1>&2 & exit 4'; return }
  & $env:ComSpec /d /c type $env:FAKE_GH
}
# $env:FAKE_CONSOLE_CP: the console's output code page during the call (an OEM one, as both engines start with), put back after.
$savedCp = [Console]::OutputEncoding
if ($env:FAKE_CONSOLE_CP) { [Console]::OutputEncoding = [Text.Encoding]::GetEncoding([int]$env:FAKE_CONSOLE_CP) }
try { $r = switch ($Mode) {
  'state' { Get-WikiState $Dir $git }
  'update' { Update-Wiki $Dir $Url $git }
  'row' { Get-WikiRow (Get-WikiState $Dir $git) $wikiLocalWork $false }   # the table after a full run
  'check-row' { Get-WikiRow (Get-WikiState $Dir $git) $wikiLocalWork $true }   # the table under -Check
  'identity' { Set-WikiIdentity $Dir $Source $git }   # $Source: the claude-setup clone
  'identity-row' { Get-CommitIdentityRow $Dir $git }
  'repo-identity' { Set-RepoIdentity $Dir $ghCli $git }   # $Dir: the claude-setup clone
  'repo-identity-row' { Get-CommitIdentityRow $Dir $git (Get-RepoIdentityFix $Dir) }
} } finally { [Console]::OutputEncoding = $savedCp }
# UTF-8 bytes straight to stdout, whatever the console's code page: a row may hold a non-ASCII name.
$bytes = [Text.Encoding]::UTF8.GetBytes(($r | ConvertTo-Json -Compress))
$stdout = [Console]::OpenStandardOutput()
$stdout.Write($bytes, 0, $bytes.Length)
$stdout.Flush()
"""


# git, then a warning on stderr from a native process (as git's own LF/CRLF notice reaches PowerShell), keeping git's exit
# code. Every call warns, so each parse (status lines, branch, HEAD, counts, the common dir) meets one.
WARN_GIT = ("{ & git @args; $code = $LASTEXITCODE; & $env:ComSpec /d /c \"echo warning: in the working copy of 'index.md', "
            "LF will be replaced by CRLF the next time Git touches it 1>&2\"; $global:LASTEXITCODE = $code }")


def wiki_local_work():
    """install.ps1's own $wikiLocalWork line, so the row tests use the installer's list."""
    m = re.search(r"(?m)^\$wikiLocalWork = .*$", read("install.ps1"))
    assert m is not None, "$wikiLocalWork"
    return m.group(0)


class WikiBase:
    """agent-wiki against a scratch bare remote: cloned when missing, fast-forwarded when clean, local work never touched."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "wiki.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(WIKI_DRIVER.replace("{HELPERS}", ps_functions(*WIKI_FUNCTIONS)).replace("{LOCALWORK}", wiki_local_work())
                    .replace("{WARN_GIT}", WARN_GIT))
        # The machine's git config stays out (this PC's system config sets init.defaultBranch master and autocrlf).
        gitconfig = os.path.join(cls.tmp, "gitconfig")
        with open(gitconfig, "w", encoding="utf-8") as f:
            f.write("[user]\n\tname = Wiki Test\n\temail = wiki@example.invalid\n[init]\n\tdefaultBranch = main\n")
        cls.env = {k: v for k, v in engine_env(cls.engine[0]).items() if not k.upper().startswith("GIT_")}
        cls.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=gitconfig)
        # Both PCs: no global user.name or user.email; claude-setup's own .git/config holds the identity.
        anonymous = os.path.join(cls.tmp, "gitconfig-anonymous")
        with open(anonymous, "w", encoding="utf-8") as f:
            f.write("[init]\n\tdefaultBranch = main\n")
        cls.anon_env = dict(cls.env, GIT_CONFIG_GLOBAL=anonymous)
        # A new PC (#105): the global config an empty file, no system config, and no EMAIL for git to fall back on.
        empty = os.path.join(cls.tmp, "gitconfig-empty")
        open(empty, "w").close()
        cls.fresh_env = {k: v for k, v in dict(cls.env, GIT_CONFIG_GLOBAL=empty).items() if k.upper() != "EMAIL"}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.remote = os.path.join(self.work, "agent-wiki.git")
        self.git("init", "-q", "--bare", "-b", "main", self.remote)
        self.wiki = os.path.join(self.work, "dev", "agent-wiki")
        self.other = os.path.join(self.work, "laptop", "agent-wiki")   # the other PC's clone
        self.gh_log = os.path.join(self.work, "gh.log")
        open(self.gh_log, "w").close()

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.work, capture_output=True, text=True, encoding="utf-8", env=self.env)
        self.assertEqual(r.returncode, 0, "git %s: %s%s" % (" ".join(args), r.stdout, r.stderr))
        return r.stdout.strip()

    def push_page(self, name, text="page\n"):
        """The other PC writes a page and pushes it."""
        if not os.path.exists(self.other):
            self.git("clone", "-q", self.remote, self.other)
        with open(os.path.join(self.other, name), "w", encoding="utf-8") as f:
            f.write(text)
        self.git("add", name, cwd=self.other)
        self.git("commit", "-q", "-m", "add " + name, cwd=self.other)
        self.git("push", "-q", "origin", "HEAD:main", cwd=self.other)
        return self.git("rev-parse", "HEAD", cwd=self.other)

    def head(self, path=None):
        return self.git("rev-parse", "HEAD", cwd=path or self.wiki)

    def run_wiki(self, mode, path=None, gh=False, warn=False, source="", anon=False, fresh=False, account="signed-out",
                 code_page=None):
        env = self.fresh_env if fresh else self.anon_env if anon else self.env
        if not isinstance(account, str):
            gh_out = os.path.join(self.work, "gh-api-user.json")
            with open(gh_out, "w", encoding="utf-8") as f:
                f.write(json.dumps(account, ensure_ascii=False))
            account = gh_out
        env = dict(env, FAKE_GH_LOG=self.gh_log, FAKE_GH=account, FAKE_CONSOLE_CP=str(code_page or ""))
        r = run_ps(self.engine[1] + [self.script, mode, path or self.wiki, self.remote, "warn" if warn else "1" if gh else "0"]
                   + ([source] if source else []), env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_a_missing_wiki_is_cloned(self):
        tip = self.push_page("index.md")
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("missing", "cloned"), out)
        self.assertEqual(self.head(), tip)
        self.assertEqual(self.run_wiki("state")["State"], "clean")

    def test_a_clean_wiki_that_is_behind_is_fast_forwarded(self):
        self.push_page("index.md")
        self.run_wiki("update")
        tip = self.push_page("decisions.md")
        self.assertEqual(self.run_wiki("state")["State"], "behind")
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("behind", "fast-forwarded"), out)
        self.assertEqual(self.head(), tip)
        self.assertEqual(self.run_wiki("state")["State"], "clean")

    def test_a_second_run_writes_nothing(self):
        self.push_page("index.md")
        self.run_wiki("update")
        before = snapshot(self.wiki)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("clean", "none"), out)
        self.assertEqual(snapshot(self.wiki), before)   # not even FETCH_HEAD

    def test_an_empty_remote_is_cloned_and_followed_once_it_has_a_page(self):
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("missing", "cloned"), out)
        self.assertEqual(self.run_wiki("state")["State"], "clean")
        self.assertEqual(self.run_wiki("update")["Action"], "none")
        tip = self.push_page("index.md")
        self.assertEqual(self.run_wiki("state")["State"], "behind")
        self.assertEqual(self.run_wiki("update")["Action"], "fast-forwarded")
        self.assertEqual(self.head(), tip)

    def local_commit(self, name):
        with open(os.path.join(self.wiki, name), "w", encoding="utf-8") as f:
            f.write("mine\n")
        self.git("add", name, cwd=self.wiki)
        self.git("commit", "-q", "-m", "local " + name, cwd=self.wiki)
        return self.head()

    def assert_left_alone(self, state):
        """The remote moves on, then the update leaves the clone exactly as it was and names its state."""
        self.push_page("remote-news.md")
        before = snapshot(self.wiki)
        self.assertEqual(self.run_wiki("state")["State"], state)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), (state, "none"), out)
        self.assertTrue(out["Detail"], out)
        self.assertEqual(snapshot(self.wiki), before)

    def cloned(self):
        self.push_page("index.md")
        self.run_wiki("update")

    def test_uncommitted_changes_are_left_and_reported(self):
        self.cloned()
        with open(os.path.join(self.wiki, "index.md"), "w", encoding="utf-8") as f:
            f.write("my edit\n")
        self.assert_left_alone("dirty")

    def test_an_untracked_page_is_local_work_too(self):
        self.cloned()
        with open(os.path.join(self.wiki, "draft.md"), "w", encoding="utf-8") as f:
            f.write("draft\n")
        self.assert_left_alone("dirty")

    def test_unpushed_commits_are_left_and_reported(self):
        self.cloned()
        self.local_commit("lesson.md")
        self.push_page("remote-news.md")   # the remote moves too: ahead and behind
        before = snapshot(self.wiki)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("diverged", "none"), out)
        self.assertEqual(snapshot(self.wiki), before)

    def test_unpushed_commits_on_an_unchanged_remote_are_ahead(self):
        self.cloned()
        mine = self.local_commit("lesson.md")
        before = snapshot(self.wiki)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("ahead", "none"), out)
        self.assertIn("1", out["Detail"])
        self.assertEqual(snapshot(self.wiki), before)
        self.assertEqual(self.head(), mine)

    def test_ahead_of_a_fetched_remote_is_still_diverged(self):
        # The remote's new commit is already fetched (by hand, say), so the clone knows both sides.
        self.cloned()
        self.local_commit("lesson.md")
        self.push_page("remote-news.md")
        self.git("fetch", "-q", "origin", cwd=self.wiki)
        before = snapshot(self.wiki)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("diverged", "none"), out)
        self.assertEqual(snapshot(self.wiki), before)

    def test_a_detached_head_is_left(self):
        self.cloned()
        self.git("checkout", "-q", "--detach", cwd=self.wiki)
        self.assert_left_alone("detached")

    def test_a_folder_that_is_not_a_clone_is_left(self):
        os.makedirs(self.wiki)
        with open(os.path.join(self.wiki, "notes.md"), "w", encoding="utf-8") as f:
            f.write("not git\n")
        before = snapshot(self.wiki)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("not a clone", "none"), out)
        self.assertEqual(snapshot(self.wiki), before)

    def test_the_check_writes_nothing(self):
        self.assertEqual(self.run_wiki("state")["State"], "missing")
        self.assertFalse(os.path.exists(self.wiki))
        self.cloned()
        self.push_page("remote-news.md")
        page = os.path.join(self.wiki, "index.md")
        later = os.stat(page).st_mtime + 60
        os.utime(page, (later, later))   # same bytes, new time: a plain `git status` would rewrite the index
        before = snapshot(self.wiki)
        self.assertEqual(self.run_wiki("state")["State"], "behind")
        self.assertEqual(snapshot(self.wiki), before)

    def test_the_installers_gh_git_passes_every_argument_through(self):
        # Invoke-GhGit adds GitHub CLI's credential helper; a local remote never asks for credentials.
        tip = self.push_page("index.md")
        out = self.run_wiki("update", gh=True)
        self.assertEqual((out["State"], out["Action"]), ("missing", "cloned"), out)
        self.assertEqual(self.head(), tip)
        tip = self.push_page("decisions.md")
        self.assertEqual(self.run_wiki("update", gh=True)["Action"], "fast-forwarded")
        self.assertEqual(self.head(), tip)
        self.assertEqual(self.run_wiki("state", gh=True)["State"], "clean")

    def row_status(self, mode, path=None, warn=False):
        """The agent-wiki row's status as Add-SameRow gives it, and its actual text."""
        row = self.run_wiki(mode, path, warn=warn)
        return ("kept" if row["Kept"] else "ok" if row["Ok"] else "FAIL"), row["Actual"]

    def test_a_stderr_warning_from_git_is_not_read_as_its_output(self):
        # Git for Windows prints LF/CRLF notices on stderr for a clean clone. Read as output, one made the clean wiki
        # `dirty: 1 uncommitted or untracked file(s)`, so it was never fast-forwarded and read kept on every run.
        out = self.run_wiki("update", warn=True)
        self.assertEqual((out["State"], out["Action"]), ("missing", "cloned"), out)
        self.assertEqual(self.run_wiki("state", warn=True)["State"], "clean")
        tip = self.push_page("decisions.md")
        out = self.run_wiki("state", warn=True)
        self.assertEqual(out["State"], "behind", out)
        self.assertNotIn("warning", out["Detail"])
        out = self.run_wiki("update", warn=True)
        self.assertEqual((out["State"], out["Action"]), ("behind", "fast-forwarded"), out)
        self.assertEqual(self.head(), tip)
        status, actual = self.row_status("check-row", warn=True)
        self.assertEqual(status, "ok", actual)
        self.assertTrue(actual.startswith("clean: on main at "), actual)
        self.local_commit("lesson.md")
        out = self.run_wiki("state", warn=True)
        self.assertEqual((out["State"], out["Detail"]), ("ahead", "1 unpushed commit(s) on main"), out)

    def test_a_failing_git_still_reports_what_it_said_on_stderr(self):
        self.cloned()
        os.rename(self.remote, self.remote + ".gone")
        out = self.run_wiki("state")
        self.assertEqual(out["State"], "unreachable", out)
        self.assertRegex(out["Detail"], r"failed: .*\S")   # git's own reason, which it writes to stderr

    def test_a_wiki_that_is_only_behind_is_kept_under_check_and_fast_forwarded_by_a_full_run(self):
        # The other PC's push must not turn this PC's -Check red: the next full run fast-forwards the clone.
        self.cloned()
        tip = self.push_page("decisions.md")
        before = snapshot(self.wiki)
        status, actual = self.row_status("check-row")
        self.assertEqual(status, "kept", actual)
        self.assertTrue(actual.startswith("behind: "), actual)
        self.assertIn("the next full run fast-forwards it", actual)
        self.assertEqual(snapshot(self.wiki), before)
        # After a full run the table reads the wiki again: still behind there means the fast-forward failed.
        self.assertEqual(self.row_status("row")[0], "FAIL")
        self.assertEqual(self.run_wiki("update")["Action"], "fast-forwarded")
        self.assertEqual(self.head(), tip)
        self.assertEqual(self.row_status("check-row"), ("ok", self.row_status("row")[1]))

    def test_missing_not_a_clone_and_unreachable_fail_the_check(self):
        status, actual = self.row_status("check-row")
        self.assertEqual(status, "FAIL", actual)
        self.assertTrue(actual.startswith("missing: "), actual)
        plain = os.path.join(self.work, "plain", "agent-wiki")
        os.makedirs(plain)
        status, actual = self.row_status("check-row", plain)
        self.assertEqual(status, "FAIL", actual)
        self.assertTrue(actual.startswith("not a clone: "), actual)
        self.cloned()
        os.rename(self.remote, self.remote + ".gone")
        status, actual = self.row_status("check-row")
        self.assertEqual(status, "FAIL", actual)
        self.assertTrue(actual.startswith("unreachable: "), actual)
        self.assertNotIn("fast-forwards", actual)

    def test_local_work_is_kept_in_both_tables(self):
        self.cloned()
        self.assertEqual(self.row_status("check-row")[0], "ok")
        self.local_commit("lesson.md")
        self.push_page("remote-news.md")   # diverged: behind too, but the clone holds work of its own
        for mode in ("row", "check-row"):
            status, actual = self.row_status(mode)
            self.assertEqual(status, "kept", actual)
            self.assertTrue(actual.startswith("diverged: "), actual)
            self.assertNotIn("fast-forwards", actual)

    def test_an_unreachable_remote_is_reported_and_nothing_changes(self):
        self.cloned()
        os.rename(self.remote, self.remote + ".gone")
        before = snapshot(self.wiki)
        out = self.run_wiki("update")
        self.assertEqual((out["State"], out["Action"]), ("unreachable", "none"), out)
        self.assertTrue(out["Detail"], out)
        self.assertEqual(snapshot(self.wiki), before)

    # The wiki's commit identity: on a PC with no global identity, the lead's first wiki commit failed with "Author
    # identity unknown" (#89). The installer copies claude-setup's own identity into the wiki clone's local config.

    def setup_clone(self, name="Setup User", email="setup@example.invalid"):
        """A scratch claude-setup clone whose identity lives only in its own .git/config, as on both PCs."""
        path = os.path.join(self.work, "claude-setup")
        self.git("init", "-q", path)
        for key, value in (("user.name", name), ("user.email", email)):
            if value:
                self.git("config", "--local", key, value, cwd=path)
        return path

    def wiki_config(self, key):
        r = subprocess.run(["git", "-C", self.wiki, "config", "--local", "--get", key], capture_output=True, text=True,
                           encoding="utf-8", env=self.anon_env)
        return r.stdout.strip()

    def commit_as_the_lead(self):
        """The lead's wiki commit on a PC with no global identity: git's exit code and what it said."""
        with open(os.path.join(self.wiki, "lesson.md"), "w", encoding="utf-8") as f:
            f.write("lesson\n")
        r = subprocess.run(["git", "-C", self.wiki, "add", "lesson.md"], capture_output=True, env=self.anon_env)
        self.assertEqual(r.returncode, 0)
        r = subprocess.run(["git", "-C", self.wiki, "commit", "-q", "-m", "lesson"], capture_output=True, text=True,
                           encoding="utf-8", env=self.anon_env)
        return r.returncode, r.stdout + r.stderr

    def test_a_wiki_with_no_identity_takes_the_setup_clones(self):
        source = self.setup_clone()
        self.push_page("index.md")
        self.assertEqual(self.run_wiki("update", anon=True)["Action"], "cloned")
        code, said = self.commit_as_the_lead()
        self.assertNotEqual(code, 0, said)   # the failure the ticket found
        out = self.run_wiki("identity", source=source, anon=True)
        self.assertEqual(out["Set"], ["user.name", "user.email"], out)
        self.assertEqual((self.wiki_config("user.name"), self.wiki_config("user.email")), ("Setup User", "setup@example.invalid"))
        code, said = self.commit_as_the_lead()
        self.assertEqual(code, 0, said)

    def test_an_identity_the_wiki_has_is_never_overwritten(self):
        source = self.setup_clone()
        self.cloned()
        self.git("config", "--local", "user.name", "Wiki Owner", cwd=self.wiki)   # an email of its own it has not
        out = self.run_wiki("identity", source=source, anon=True)
        self.assertEqual(out["Set"], ["user.email"], out)
        self.assertEqual((self.wiki_config("user.name"), self.wiki_config("user.email")), ("Wiki Owner", "setup@example.invalid"))
        before = snapshot(self.wiki)
        self.assertEqual(self.run_wiki("identity", source=source, anon=True)["Set"], [])   # a second run writes nothing
        self.assertEqual(snapshot(self.wiki), before)

    def test_a_global_identity_is_the_wikis_own(self):
        source = self.setup_clone()
        self.cloned()
        before = snapshot(self.wiki)
        out = self.run_wiki("identity", source=source)   # this PC's global config has user.name and user.email
        self.assertEqual((out["Set"], out["Missing"]), ([], []), out)
        self.assertEqual(snapshot(self.wiki), before)
        self.assertEqual(self.wiki_config("user.name"), "")

    def test_a_setup_clone_with_no_identity_leaves_the_wiki_and_says_so(self):
        source = self.setup_clone(name="", email="")
        self.cloned()
        before = snapshot(self.wiki)
        out = self.run_wiki("identity", source=source, anon=True)
        self.assertEqual((out["Set"], out["Missing"]), ([], ["user.name", "user.email"]), out)
        self.assertEqual(snapshot(self.wiki), before)

    def test_the_identity_row_fails_a_wiki_that_commits_as_no_one_and_writes_nothing(self):
        row = self.run_wiki("identity-row", anon=True)
        self.assertFalse(row["Ok"], row)
        self.assertTrue(row["Actual"].startswith("no clone"), row)
        source = self.setup_clone()
        self.cloned()
        before = snapshot(self.wiki)
        row = self.run_wiki("identity-row", anon=True)
        self.assertFalse(row["Ok"], row)
        self.assertEqual(row["Actual"], "no user.name, no user.email", row)
        self.assertEqual(snapshot(self.wiki), before)
        self.run_wiki("identity", source=source, anon=True)
        row = self.run_wiki("identity-row", anon=True)
        self.assertEqual((row["Ok"], row["Actual"]), (True, "Setup User <setup@example.invalid>"), row)
        self.assertEqual(self.run_wiki("identity-row")["Actual"], "Setup User <setup@example.invalid>")   # local wins

    # The claude-setup clone's own identity (#105): a fresh `git clone` writes none and neither PC has a global one, so
    # builders' commits failed and the wiki had nothing to copy. The installer sets it from the account gh is signed in
    # to, with GitHub's noreply address. A made-up account: no real name or email goes into this public repo.
    ACCOUNT = {"login": "octo-test", "id": 4242, "name": "Octo Test"}
    NOREPLY = "4242+octo-test@users.noreply.github.com"

    def fresh_setup_clone(self):
        """A fresh `git clone` of claude-setup on a new PC: no global or system config, so no identity anywhere."""
        origin = os.path.join(self.work, "origin", "claude-setup")
        self.git("init", "-q", origin)
        self.git("commit", "-q", "--allow-empty", "-m", "root", cwd=origin)
        path = os.path.join(self.work, "dev", "claude-setup")
        r = subprocess.run(["git", "clone", "-q", origin, path], capture_output=True, text=True, env=self.fresh_env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return path

    def commit_on_a_new_pc(self, path):
        """A builder's commit in the clone on a new PC: git's exit code and what it said."""
        r = subprocess.run(["git", "-C", path, "commit", "-q", "--allow-empty", "-m", "work"], capture_output=True, text=True,
                           encoding="utf-8", env=self.fresh_env)
        return r.returncode, r.stdout + r.stderr

    def local_identity(self, path):
        return tuple(subprocess.run(["git", "-C", path, "config", "--local", "--get", key], capture_output=True, text=True,
                                    encoding="utf-8", env=self.fresh_env).stdout.strip() for key in ("user.name", "user.email"))

    def gh_calls(self):
        with open(self.gh_log, encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip()]

    def test_a_fresh_clone_with_no_global_identity_takes_one_from_gh_and_hands_it_to_the_wiki(self):
        setup = self.fresh_setup_clone()
        code, said = self.commit_on_a_new_pc(setup)
        self.assertNotEqual(code, 0, said)   # the failure the review found
        row = self.run_wiki("repo-identity-row", setup, fresh=True)
        self.assertFalse(row["Ok"], row)
        out = self.run_wiki("repo-identity", setup, fresh=True, account=self.ACCOUNT)
        self.assertEqual((out["Set"], out["Error"]), (["user.name", "user.email"], ""), out)
        self.assertEqual(self.gh_calls(), ["gh api user"])
        self.assertEqual(self.local_identity(setup), ("Octo Test", self.NOREPLY))
        code, said = self.commit_on_a_new_pc(setup)
        self.assertEqual(code, 0, said)
        row = self.run_wiki("repo-identity-row", setup, fresh=True)
        self.assertEqual((row["Ok"], row["Actual"]), (True, "Octo Test <%s>" % self.NOREPLY), row)
        # Step 3d then has an identity to copy into the wiki.
        self.push_page("index.md")
        self.assertEqual(self.run_wiki("update", fresh=True)["Action"], "cloned")
        self.assertEqual(self.run_wiki("identity", source=setup, fresh=True)["Set"], ["user.name", "user.email"])
        self.assertEqual(self.local_identity(self.wiki), ("Octo Test", self.NOREPLY))

    def test_an_account_with_no_name_commits_as_its_login(self):
        setup = self.fresh_setup_clone()
        for name in (None, ""):
            with self.subTest(name=name):
                for key in ("user.name", "user.email"):
                    subprocess.run(["git", "-C", setup, "config", "--local", "--unset", key], env=self.fresh_env)
                out = self.run_wiki("repo-identity", setup, fresh=True, account=dict(self.ACCOUNT, name=name))
                self.assertEqual(out["Set"], ["user.name", "user.email"], out)
                self.assertEqual(self.local_identity(setup), ("octo-test", self.NOREPLY))

    def test_a_non_ascii_name_reaches_the_clone_the_wiki_and_the_row_exactly_at_an_oem_code_page(self):
        # gh and git write UTF-8; both engines decode a native command's output in [Console]::OutputEncoding, an OEM code
        # page by default, so the name was mangled before git stored it, and kept for good. A made-up name: accented
        # Latin and Hebrew.
        name = "Zoë Tëst בדיקה"
        setup = self.fresh_setup_clone()
        out = self.run_wiki("repo-identity", setup, fresh=True, account=dict(self.ACCOUNT, name=name), code_page=437)
        self.assertEqual((out["Set"], out["Error"]), (["user.name", "user.email"], ""), out)
        self.assertEqual(self.local_identity(setup), (name, self.NOREPLY))
        row = self.run_wiki("repo-identity-row", setup, fresh=True, code_page=437)
        self.assertEqual(row["Actual"], "%s <%s>" % (name, self.NOREPLY), row)
        self.push_page("index.md")
        self.run_wiki("update", fresh=True)
        self.assertEqual(self.run_wiki("identity", source=setup, fresh=True, code_page=437)["Set"], ["user.name", "user.email"])
        self.assertEqual(self.local_identity(self.wiki), (name, self.NOREPLY))

    def test_a_signed_out_gh_writes_nothing_and_the_row_names_the_commands_to_type(self):
        setup = self.fresh_setup_clone()
        before = snapshot(setup)
        out = self.run_wiki("repo-identity", setup, fresh=True, account="signed-out")
        self.assertEqual(out["Set"], [], out)
        # No launcher since #338: the fix names install.ps1 under PowerShell 7, which any shell runs as typed.
        fix = 'gh auth login, then pwsh -NoProfile -File "%s"' % os.path.join(setup, "install.ps1")
        self.assertIn("gh auth login", out["Error"])   # gh's own advice, from its stderr
        self.assertTrue(out["Error"].endswith("; type: " + fix), out)
        self.assertEqual(snapshot(setup), before)
        row = self.run_wiki("repo-identity-row", setup, fresh=True)
        self.assertEqual((row["Ok"], row["Actual"]), (False, "no user.name, no user.email; to fix: " + fix), row)
        # The wiki's row names no fix of its own: it copies the clone's.
        self.assertEqual(self.run_wiki("identity-row", setup, fresh=True)["Actual"], "no user.name, no user.email")

    def test_an_identity_the_clone_has_is_kept_and_gh_is_asked_only_for_what_is_missing(self):
        setup = self.fresh_setup_clone()
        subprocess.run(["git", "-C", setup, "config", "--local", "user.name", "Own Name"], env=self.fresh_env)
        out = self.run_wiki("repo-identity", setup, fresh=True, account=self.ACCOUNT)
        self.assertEqual(out["Set"], ["user.email"], out)
        self.assertEqual(self.local_identity(setup), ("Own Name", self.NOREPLY))
        before = snapshot(setup)
        out = self.run_wiki("repo-identity", setup, fresh=True, account=self.ACCOUNT)   # a second run
        self.assertEqual((out["Set"], out["Error"]), ([], ""), out)
        self.assertEqual(snapshot(setup), before)
        self.assertEqual(self.gh_calls(), ["gh api user"])

    def test_a_global_identity_is_the_clones_own_and_gh_is_never_asked(self):
        setup = self.fresh_setup_clone()
        before = snapshot(setup)
        out = self.run_wiki("repo-identity", setup, account=self.ACCOUNT)   # self.env's global config has an identity
        self.assertEqual((out["Set"], out["Error"]), ([], ""), out)
        self.assertEqual(snapshot(setup), before)
        self.assertEqual(self.gh_calls(), [])


per_engine(WikiBase, globals())


@unittest.skipUnless(PWSH, "pwsh is not on PATH")
class UserAdvisorTest(unittest.TestCase):
    """The advisor is per project (skills/advisor-switch); the installer takes it out of the user settings."""

    def run_remove(self, settings):
        source = read("install.ps1").replace("\r\n", "\n")
        m = re.search(r"^function Remove-UserAdvisor.*?^}", source, re.DOTALL | re.MULTILINE)
        self.assertIsNotNone(m, "Remove-UserAdvisor")
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "remove.ps1")
            with open(script, "w", encoding="utf-8") as f:
                f.write("param([string]$Json)\n%s\n$c = $Json | ConvertFrom-Json\n$done = Remove-UserAdvisor $c\n"
                        "[pscustomobject]@{ Settings = $c; Done = @($done) } | ConvertTo-Json -Depth 10 -Compress\n" % m.group(0))
            r = run_ps([str(PWSH), "-NoProfile", "-NonInteractive", "-File", script, json.dumps(settings)])
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return json.loads(r.stdout)

    def test_user_advisor_is_removed(self):
        out = self.run_remove({"advisorModel": "opus", "theme": "custom:clear"})
        self.assertEqual(out["Settings"], {"theme": "custom:clear"})
        self.assertEqual(out["Done"], ["advisorModel opus"])

    def test_nothing_to_remove(self):
        out = self.run_remove({"theme": "custom:clear"})
        self.assertEqual(out["Settings"], {"theme": "custom:clear"})
        self.assertEqual(out["Done"], [])

    def test_the_template_has_no_advisor(self):
        self.assertNotIn("advisorModel", json.loads(read("settings.json")))
        self.assertIn("Remove-UserAdvisor $current", read("install.ps1"))


LIVE = os.environ.get("CLAUDE_SETUP_LIVE") == "1"


def wt_and_claude_settings():
    home = os.path.expanduser("~")
    paths = [os.path.join(home, ".claude", "settings.json")]
    local = os.environ.get("LOCALAPPDATA", "")
    for pattern in ("Packages/Microsoft.WindowsTerminal*/LocalState/settings.json", "Microsoft/Windows Terminal/settings.json"):
        paths += glob.glob(os.path.join(local, pattern))
    return [p for p in paths if os.path.exists(p)]


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class CheckModeTest(unittest.TestCase):
    def run_check(self):
        return run_ps([PWSH, "-NoProfile", "-File", os.path.join(ROOT, "install.ps1"), "-Check", "-Json"])

    @unittest.skipUnless(LIVE and PWSH, "reads the real machine: set CLAUDE_SETUP_LIVE=1")
    def test_check_changes_nothing(self):
        before = {p: sha(p) for p in wt_and_claude_settings()}
        self.run_check()
        self.assertEqual(before, {p: sha(p) for p in before})

    @unittest.skipUnless(LIVE and PWSH, "reads the real machine: set CLAUDE_SETUP_LIVE=1")
    def test_json_is_one_document(self):
        doc = json.loads(self.run_check().stdout)
        names = [r["name"] for r in doc["rows"]]
        self.assertIn("Terminal default profile", names)
        self.assertIn("Python version", names)
        for name in InstallerTest.DROPPED_ROWS:   # #418
            self.assertNotIn(name, names)
        for r in doc["rows"]:
            self.assertIn(r["status"], ("ok", "kept", "FAIL"))

    @unittest.skipUnless(PWSH, "pwsh is not on PATH")
    def test_json_on_a_scratch_pc_has_no_dropped_row_and_its_exit_code_is_its_rows(self):
        # #418 (spec #409): the real install.ps1 -Check -Json, run as the shell matrix and the machine checker run it, on
        # a scratch home, LOCALAPPDATA and APPDATA (so ~/.claude, Windows Terminal's and VS Code's settings are scratch
        # files), holding what the dropped rows read and would have failed on: a retired mod theme, no better-tui, no Nerd
        # Font face in Windows Terminal, Consolas in VS Code. The other rows read this PC (claude, git, python, the wiki
        # clone, the registry) and only read. None of the dropped rows is there, and the exit code is the rows' alone:
        # 1 exactly when a row fails, each failure being a FAIL row, so a PC where only the dropped rows failed passes.
        # #452: once with a state file holding the keys the retired reset wrote, once with none; the rows are the same.
        names = {}
        for case, state in (("no state file", None), ("the reset's keys", RESET_KEYS)):
            with self.subTest(case=case):
                names[case] = self.check_scratch_pc(state)
        self.assertEqual(names["the reset's keys"], names["no state file"])

    def check_scratch_pc(self, state):
        """install.ps1 -Check -Json on a scratch PC whose state file holds state (none when it is None): its row names."""
        tmp = tempfile.mkdtemp(prefix="_check_json_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        home, local, roaming = (os.path.join(tmp, n) for n in ("home", "local", "roaming"))
        # The profiles' Documents folder, as GetFolderPath finds it under this home: the PC's own raw value (OneDrive's
        # Known Folder Move puts it under OneDrive), which must exist, or it reads as none. One outside the home is real.
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            docs = str(winreg.QueryValueEx(k, "Personal")[0])
        if docs.upper().startswith("%USERPROFILE%"):
            os.makedirs(home + docs[len("%USERPROFILE%"):])
        seeded = {
            os.path.join(home, ".claude", "settings.json"): '{"theme": "custom:session-cards:clear"}\n',
            os.path.join(local, "Microsoft", "Windows Terminal", "settings.json"):
                '{"profiles": {"defaults": {"font": {"face": "Cascadia Mono"}}, "list": []}}\n',
            os.path.join(roaming, "Code", "User", "settings.json"): '{"terminal.integrated.fontFamily": "Consolas"}\n',
        }
        if state is not None:
            seeded[os.path.join(home, ".claude", "claude-setup-state.json")] = json.dumps(state, indent=2) + "\n"
        for path, text in seeded.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        # #494: Claude Code's own file, without the key that turns the language-server recommendation off. Not among
        # the seeded files: the claude CLI that -Check runs (claude --version) writes it itself, on this home.
        claude_json = os.path.join(home, ".claude.json")
        with open(claude_json, "w", encoding="utf-8") as f:
            f.write('{\n  "numStartups": 1\n}\n')
        env = dict(os.environ, USERPROFILE=home, HOME=home, LOCALAPPDATA=local, APPDATA=roaming)
        for name in ("OneDrive", "CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_CONFIG_DIR", "LEAD_MACHINE_LOCK_HELD"):
            env.pop(name, None)
        r = run_ps([PWSH, "-NoProfile", "-NonInteractive", "-File", os.path.join(ROOT, "install.ps1"), "-Check", "-Json"], env)
        self.assertEqual(r.stderr, "")
        doc = json.loads(r.stdout)
        names = [row["name"] for row in doc["rows"]]
        self.assertIn("Claude Code settings", names)
        lsp = [(row["status"], row["actual"]) for row in doc["rows"] if row["name"] == "LSP recommendation"]
        self.assertEqual(lsp, [("FAIL", "no lspRecommendationDisabled")])
        for name in InstallerTest.DROPPED_ROWS:
            self.assertNotIn(name, names)
            self.assertFalse([f for f in doc["failures"] if name in f], name)
        # #489: no row reads a Node package in the clone (or its main checkout) since the mod's linter left with it.
        self.assertEqual([row["name"] for row in doc["rows"] if "node_modules" in row["expected"]], [])
        failed =["same experience: %s: expected %s, got %s" % (row["name"], row["expected"], row["actual"])
                  for row in doc["rows"] if row["status"] == "FAIL"]
        self.assertEqual(doc["failures"], failed)
        self.assertEqual(r.returncode, 1 if failed else 0, r.stdout)
        for path, text in seeded.items():   # -Check writes nothing, the state file included
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), text)
        with open(claude_json, encoding="utf-8") as f:   # nor the key, which only a full run sets
            self.assertNotIn("lspRecommendationDisabled", json.load(f))
        return names

    def test_check_skips_the_install_steps(self):
        text = read("install.ps1")
        start = text.index(INSTALL_BLOCK)
        depth, end = 0, None
        for j in range(text.index("{", start), len(text)):
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
        self.assertIsNotNone(end)
        self.assertTrue(start < text.index("Write-Step 'Merging settings.json'") < end)
        self.assertGreater(text.index("Write-Step 'Same experience'"), end)


# -Check -Json's end (#144): Complete-Check with $Json set, then the console's output code page and the exit code on a
# line of their own. -Check changes nothing, the caller's console included.
CHECK_JSON_DRIVER = """param([string]$Actual)
$ErrorActionPreference = 'Stop'
$Json = $true
$quiet = $true
{HELPERS}
$rows = @([pscustomobject]@{ Name = 'Probe'; Expected = 'x'; Actual = $Actual; Status = 'ok' })
$code = Complete-Check $rows @() 'Check'
[Console]::Out.WriteLine(('{0},{1}' -f [Console]::OutputEncoding.CodePage, $code))
"""


class CheckJsonBase:
    def test_json_leaves_the_console_code_page_as_it_found_it(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        script = os.path.join(tmp, "check.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(CHECK_JSON_DRIVER.replace("{HELPERS}", ps_functions("Write-Color", "Complete-Check")))
        r = run_engine(self.engine, script, "café", code_page=437)
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        doc, after = r.stdout.splitlines()
        self.assertEqual(json.loads(doc)["rows"][0]["actual"], "café")  # the document is still UTF-8
        self.assertEqual(after, "437,0")


per_engine(CheckJsonBase, globals())


# The machine-wide lock (#374, spec #361): an install shaped like install.ps1's start, its own two lines of it
# (lock_glue()) after its helpers, then a log line that says whether it runs under the lock, a pause and its exit code.
MACHINE_LOCK = os.path.join(ROOT, "plugins", "lead", "scripts", "machine_lock.py")
LOCKED_RUN_DRIVER = """param([switch]$Check, [switch]$SkipFont, [string]$Project, [string]$Log, [string]$Id, [int]$Code,
  [int]$Pause, [string]$Python, [string]$LockScript)
$ErrorActionPreference = 'Stop'
{HELPERS}
$pythonExe = $Python
$machineLock = $LockScript
{GLUE}
$held = [bool]$env:LEAD_MACHINE_LOCK_HELD -and $env:LEAD_MACHINE_LOCK_HELD -eq $env:LEAD_MACHINE_LOCK
Add-Content -LiteralPath $Log "start $Id held=$held skip=$SkipFont project=$Project"
[Console]::Out.WriteLine("ran $Id")
Start-Sleep -Seconds $Pause
Add-Content -LiteralPath $Log "end $Id"
exit $Code
"""


def lock_glue():
    """install.ps1's own lines that take the lock: the call and the exit after it."""
    text = read("install.ps1")
    m = re.search(r"^\$locked = Invoke-InstallUnderLock .*\n.*\n", text, re.MULTILINE)
    assert m is not None, "install.ps1 does not call Invoke-InstallUnderLock"
    return m.group(0)


class LockedRunBase:
    """install.ps1 runs itself again under the lead plugin's machine-wide lock, so a second install waits its turn."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="_locked_run_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.script = os.path.join(self.tmp, "install.ps1")
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(LOCKED_RUN_DRIVER.replace("{HELPERS}", ps_functions("ConvertTo-ProcessArgument", "Get-MachineLockPath",
                                                                                "Invoke-InstallUnderLock"))
                    .replace("{GLUE}", lock_glue()))
        self.log = os.path.join(self.tmp, "log.txt")
        # A lock of this test's own, so a test never waits on a real merge or install on this PC.
        self.env = engine_env(self.engine[0])
        self.env["LEAD_MACHINE_LOCK"] = os.path.join(self.tmp, "machine.lock")
        self.env.pop("LEAD_MACHINE_LOCK_HELD", None)

    def argv(self, run_id, *more, pause=0, code=0):
        return self.engine[1] + [self.script, "-Log", self.log, "-Id", run_id, "-Code", str(code), "-Pause", str(pause),
                                 "-Python", sys.executable, "-LockScript", MACHINE_LOCK, *more]

    def run_install(self, run_id, *more, pause=0, code=0, timeout=120):
        return subprocess.run(self.argv(run_id, *more, pause=pause, code=code), capture_output=True, text=True,
                              encoding="utf-8", errors="backslashreplace", env=self.env, creationflags=OWN_CONSOLE,
                              timeout=timeout)

    def log_lines(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8-sig") as f:
            return f.read().splitlines()

    def test_a_second_install_waits_for_the_first_which_holds_the_lock_from_start_to_end(self):
        first = subprocess.Popen(self.argv("A", pause=4), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                 encoding="utf-8", errors="backslashreplace", env=self.env, creationflags=OWN_CONSOLE)
        self.addCleanup(lambda: first.poll() is None and first.kill())
        for _ in range(600):
            if self.log_lines() or first.poll() is not None:
                break
            time.sleep(0.1)
        second = self.run_install("B")
        out, err = first.communicate(timeout=120)
        self.assertEqual((first.returncode, out.strip()), (0, "ran A"), out + err)
        self.assertEqual((second.returncode, second.stdout.strip()), (0, "ran B"), second.stdout + second.stderr)
        self.assertIn("machine_lock: waiting", second.stderr)
        self.assertEqual(self.log_lines(), ["start A held=True skip=False project=", "end A",
                                            "start B held=True skip=False project=", "end B"])

    def hold(self):
        """Another command under the test's lock, as a lead's merge would be, holding it until the test ends."""
        started, go = os.path.join(self.tmp, "started"), os.path.join(self.tmp, "go")
        source = ("import os, sys, time\nopen(%r, 'w').close()\nfor _ in range(1200):\n    if os.path.exists(%r):\n"
                  "        sys.exit(0)\n    time.sleep(0.1)\n") % (started, go)
        holder = subprocess.Popen([sys.executable, "-I", "-S", MACHINE_LOCK, sys.executable, "-I", "-S", "-c", source],
                                  env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def release():
            open(go, "w").close()
            try:
                holder.wait(timeout=60)
            except subprocess.TimeoutExpired:
                holder.kill()

        self.addCleanup(release)
        for _ in range(600):
            if os.path.exists(started):
                return holder
            time.sleep(0.1)
        self.fail("the holding command never started")

    def test_check_runs_without_the_lock_while_another_command_holds_it(self):
        holder = self.hold()
        try:
            r = self.run_install("C", "-Check", code=5, timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("-Check waited on the lock")
        self.assertIsNone(holder.poll())
        self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (5, "ran C", ""), r.stdout + r.stderr)
        self.assertEqual(self.log_lines(), ["start C held=False skip=False project=", "end C"])

    def test_the_run_under_the_lock_gets_the_parameters_given_and_its_exit_code_is_the_installs(self):
        project = os.path.join(self.tmp, 'a "b" c\\')
        r = self.run_install("D", "-SkipFont", "-Project", project, code=3)
        self.assertEqual((r.returncode, r.stdout.strip()), (3, "ran D"), r.stdout + r.stderr)
        self.assertEqual(self.log_lines(), ["start D held=True skip=True project=" + project, "end D"])

    def test_an_install_under_another_lock_than_this_pcs_still_waits_for_this_one(self):
        # machine_lock.py goes straight on only when the lock its caller holds is the one it would take (PR #386).
        self.hold()
        env = dict(self.env, LEAD_MACHINE_LOCK_HELD=os.path.join(self.tmp, "other.lock"))
        p = subprocess.Popen(self.argv("F"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             encoding="utf-8", errors="backslashreplace", env=env, creationflags=OWN_CONSOLE)
        try:
            said = p.stderr.readline()
            waited = p.poll() is None and self.log_lines() == []
            open(os.path.join(self.tmp, "go"), "w").close()
            out, err = p.communicate(timeout=120)
        finally:
            if p.poll() is None:
                p.kill()
        self.assertTrue(waited, said + str(self.log_lines()))
        self.assertIn("machine_lock: waiting", said)
        self.assertEqual((p.returncode, out.strip()), (0, "ran F"), out + said + err)
        self.assertEqual(self.log_lines(), ["start F held=True skip=False project=", "end F"])

    def test_an_install_a_lead_runs_under_the_lock_goes_straight_on(self):
        # A lead may run the install under the lock itself; the install must not wait on its own caller.
        argv = [sys.executable, "-I", "-S", MACHINE_LOCK] + self.argv("E", code=4)
        try:
            r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="backslashreplace",
                               env=self.env, creationflags=OWN_CONSOLE, timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("the install waited on the lock its caller holds")
        self.assertEqual((r.returncode, r.stdout.strip()), (4, "ran E"), r.stdout + r.stderr)
        self.assertEqual(self.log_lines(), ["start E held=True skip=False project=", "end E"])


per_engine(LockedRunBase, globals())


class LockedRunStaticTest(unittest.TestCase):
    def test_the_lock_is_taken_before_the_first_step_that_writes_from_the_repos_own_lock_script(self):
        text = read("install.ps1")
        glue = text.index(lock_glue())
        self.assertLess(glue, text.index("if ($Project) {"))
        self.assertLess(glue, text.index(INSTALL_BLOCK))
        self.assertEqual(len(re.findall(r"(?m)^\s*Backup-ClaudeConfig ", text[:glue])), 0)
        self.assertIn("$machineLock = Join-Path $repo 'plugins\\lead\\scripts\\machine_lock.py'", text)
        self.assertTrue(os.path.exists(MACHINE_LOCK))


# A full install only from the main checkout on main (#470): install.ps1 copies its own folder's rules, skills and
# plugins onto the PC, so a run from a worktree, or a checkout on another branch, would install unreviewed work. An
# install shaped like install.ps1's start, with its own refusal lines (source_glue()) after its helpers, then a line
# that says it went on.
INSTALL_SOURCE_DRIVER = """param([switch]$Check, [switch]$AnyCheckout, [string]$Project, [string]$Repo)
$ErrorActionPreference = 'Stop'
$quiet = $false
{HELPERS}
$repo = $Repo
{GLUE}
[Console]::Out.WriteLine('went on')
exit 0
"""


def source_glue():
    """install.ps1's own lines that refuse a full install from anywhere but the main checkout on main."""
    m = re.search(r"^\$sourceRefusal = .*\n.*\n", read("install.ps1"), re.MULTILINE)
    assert m is not None, "install.ps1 has no $sourceRefusal lines"
    return m.group(0)


class InstallSourceBase:
    """A full run refuses a worktree and a checkout off main; -Check runs anywhere, and -AnyCheckout overrides."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="_install_source_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.script = os.path.join(self.tmp, "install.ps1")
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(INSTALL_SOURCE_DRIVER.replace("{HELPERS}", ps_functions(
                "Write-Color", "Invoke-Git", "Get-MainCheckout", "Get-InstallSourceRefusal")).replace("{GLUE}", source_glue()))
        # The machine's git config stays out, as in LintToolsBase.
        gitconfig = os.path.join(self.tmp, "gitconfig")
        with open(gitconfig, "w", encoding="utf-8") as f:
            f.write("[user]\n\tname = Source Test\n\temail = source@example.invalid\n[init]\n\tdefaultBranch = main\n")
        env = {k: v for k, v in engine_env(self.engine[0]).items() if not k.upper().startswith("GIT_")}
        self.env = dict(env, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=gitconfig)
        self.main = os.path.join(self.tmp, "claude-setup")
        os.makedirs(self.main)
        self.git("init", "-q", self.main)
        with open(os.path.join(self.main, "README.md"), "w", encoding="utf-8") as f:
            f.write("x\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "root")

    def git(self, *args, cwd=None):
        r = subprocess.run(["git", *args], cwd=cwd or self.main, capture_output=True, text=True, encoding="utf-8",
                           env=self.env)
        self.assertEqual(r.returncode, 0, "git %s: %s%s" % (" ".join(args), r.stdout, r.stderr))

    def run_install(self, repo, *more):
        return run_ps(self.engine[1] + [self.script, "-Repo", repo, *more], self.env)

    def assertWentOn(self, r):
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "went on"), r.stdout + r.stderr)

    def assertRefused(self, r, *words):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        self.assertEqual(len(lines), 1, r.stdout)   # one line saying why, and how to run it from the main checkout
        for w in words:
            self.assertIn(w, lines[0])
        self.assertNotIn("went on", r.stdout)
        return lines[0]

    def test_the_main_checkout_on_main_installs(self):
        self.assertWentOn(self.run_install(self.main))

    def test_a_worktree_refuses_and_names_the_main_checkouts_install(self):
        tree = os.path.join(self.main, ".claude", "worktrees", "t1")
        self.git("worktree", "add", "-q", "-b", "t1", tree)
        line = self.assertRefused(self.run_install(tree), "worktree", "-AnyCheckout")
        main = os.path.realpath(self.main)
        self.assertIn('pwsh -NoProfile -File "%s"' % os.path.join(main, "install.ps1"), line)

    def test_a_worktree_on_main_still_refuses(self):
        # The main checkout on another branch leaves main free for a worktree: its git dir is still not the common one.
        self.git("switch", "-q", "-c", "other")
        tree = os.path.join(self.tmp, "tree-on-main")
        self.git("worktree", "add", "-q", tree, "main")
        self.assertRefused(self.run_install(tree), "worktree")

    def test_the_main_checkout_off_main_refuses_and_names_its_branch(self):
        self.git("switch", "-q", "-c", "feature")
        self.assertRefused(self.run_install(self.main), "feature", "main", "-AnyCheckout")

    def test_a_detached_head_refuses(self):
        self.git("switch", "-q", "--detach")
        self.assertRefused(self.run_install(self.main), "detached", "-AnyCheckout")

    def test_a_folder_that_is_no_git_clone_refuses(self):
        plain = os.path.join(self.tmp, "plain")
        os.makedirs(plain)
        self.assertRefused(self.run_install(plain), "git", "-AnyCheckout")

    def test_check_runs_anywhere(self):
        tree = os.path.join(self.main, ".claude", "worktrees", "t1")
        self.git("worktree", "add", "-q", "-b", "t1", tree)
        self.assertWentOn(self.run_install(tree, "-Check"))
        self.assertWentOn(self.run_install(tree, "-Check", "-Project", self.main))

    def test_a_project_run_from_a_worktree_refuses_too(self):
        # -Project runs this folder's install code, which writes the PC's plugin records and state file: every run but
        # -Check, as with the machine-wide lock.
        tree = os.path.join(self.main, ".claude", "worktrees", "t1")
        self.git("worktree", "add", "-q", "-b", "t1", tree)
        self.assertRefused(self.run_install(tree, "-Project", self.main), "worktree")

    def test_any_checkout_is_the_deliberate_override(self):
        tree = os.path.join(self.main, ".claude", "worktrees", "t1")
        self.git("worktree", "add", "-q", "-b", "t1", tree)
        self.assertWentOn(self.run_install(tree, "-AnyCheckout"))
        self.git("switch", "-q", "--detach", cwd=tree)
        self.assertWentOn(self.run_install(tree, "-AnyCheckout"))


per_engine(InstallSourceBase, globals())


class InstallSourceStaticTest(unittest.TestCase):
    def test_the_refusal_comes_before_the_lock_and_every_step_that_writes(self):
        # Before the lock, so a refused run never waits on another install; the locked rerun gets -AnyCheckout with
        # the other parameters it was given ($PSBoundParameters).
        text = read("install.ps1")
        glue = text.index(source_glue())
        self.assertLess(text.index("foreach ($tool in 'claude', 'git', 'python') {"), glue)   # git is on PATH
        self.assertLess(glue, text.index(lock_glue()))
        self.assertLess(glue, text.index("if ($Project) {"))
        self.assertLess(glue, text.index(INSTALL_BLOCK))
        self.assertEqual(len(re.findall(r"(?m)^\s*Backup-ClaudeConfig ", text[:glue])), 0)
        param = text[text.index("\nparam("):text.index("$ErrorActionPreference = 'Stop'")]
        self.assertIn("[switch]$AnyCheckout)", param)
        self.assertIn(".PARAMETER AnyCheckout", text)


# ---- Standing down for install.py (#534, spec #512) ----
# An install shaped like install.ps1's start, with its own lines that stand down, then a line that says it went on. Why
# never the script itself without -Check: a scratch home does not hold it, as it also writes the registry and C:\dev.
STAND_DOWN_DRIVER = """param([switch]$Check, [switch]$Json, [switch]$AnyCheckout, [string]$Project, [string]$ClaudeDir)
$ErrorActionPreference = 'Stop'
$repo = 'C:\\some where\\claude-setup'
$claudeDir = $ClaudeDir
$quiet = [bool]$Json
{HELPERS}
{GLUE}
[Console]::Out.WriteLine('went on')
exit 0
"""


def stand_down_glue():
    """install.ps1's own lines that stop a run on a PC install.py has set up."""
    m = re.search(r"^\$standDown = .*\n.*\n", read("install.ps1"), re.MULTILINE)
    assert m is not None, "install.ps1 has no $standDown lines"
    return m.group(0)


class StandDownBase:
    """Once install.py has a config on the PC, install.ps1 does nothing there but -Check, and names install.py's command."""

    COMMAND = 'python "C:\\some where\\claude-setup\\install.py"'

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="_stand_down_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.script = os.path.join(self.tmp, "install.ps1")
        with open(self.script, "w", encoding="utf-8") as f:
            f.write(STAND_DOWN_DRIVER.replace("{HELPERS}", ps_functions("Write-Color", "Get-StandDownLine"))
                    .replace("{GLUE}", stand_down_glue()))

    def run_install(self, *args):
        """Its exit code and the lines it said, without their colours."""
        r = run_ps(self.engine[1] + [self.script, "-ClaudeDir", self.tmp, *args], dict(engine_env(self.engine[0])))
        self.assertEqual(r.stderr.strip(), "", r.stdout)
        return r.returncode, re.sub(r"\x1b\[[0-9;]*m", "", r.stdout).splitlines()

    def moved(self):
        with open(os.path.join(self.tmp, "claude-setup.json"), "w", encoding="utf-8") as f:
            f.write("{}")

    def test_a_pc_without_the_config_keeps_this_installer(self):
        with open(os.path.join(self.tmp, "claude-setup-state.json"), "w", encoding="utf-8") as f:
            f.write('{"repo": "C:\\\\dev\\\\claude-setup"}')
        for args in ((), ("-Check",), ("-Project", self.tmp), ("-AnyCheckout",)):
            self.assertEqual(self.run_install(*args), (0, ["went on"]), args)

    def test_with_it_every_run_but_check_refuses_and_names_the_new_command(self):
        self.moved()
        for args, command in (((), self.COMMAND), (("-AnyCheckout",), self.COMMAND + " --any-checkout"),
                              (("-Project", "C:\\my dir\\site\\"), self.COMMAND + ' --project "C:\\my dir\\site"'),
                              (("-Project", "C:\\site", "-AnyCheckout"),
                               self.COMMAND + ' --project "C:\\site" --any-checkout')):
            with self.subTest(args):
                code, said = self.run_install(*args)
                self.assertEqual((code, len(said)), (1, 1), said)
                self.assertTrue(said[0].endswith(": run " + command), said)

    def test_a_project_named_from_the_folder_one_is_in_is_named_in_full(self):
        self.moved()
        r = run_ps(self.engine[1] + [self.script, "-ClaudeDir", self.tmp, "-Project", "."],
                   dict(engine_env(self.engine[0])))
        self.assertIn(' --project "%s"' % os.getcwd(), r.stdout)

    def test_a_check_goes_on_and_says_whose_check_counts(self):
        self.moved()
        code, said = self.run_install("-Check")
        self.assertEqual((code, said[-1], len(said)), (0, "went on", 2), said)
        self.assertTrue(said[0].endswith(self.COMMAND + " --check"), said)
        self.assertEqual(self.run_install("-Check", "-Json"), (0, ["went on"]))


per_engine(StandDownBase, globals())


class StandDownStaticTest(unittest.TestCase):
    def test_it_comes_before_all_the_rest_of_a_run(self):
        # Before the tools too, which install.py's PC may lack, and the lock: the run under it stands down as well.
        text = read("install.ps1")
        glue = text.index(stand_down_glue())
        self.assertLess(glue, text.index("foreach ($tool in 'claude', 'git', 'python') {"))
        self.assertLess(glue, text.index(source_glue()))
        self.assertLess(glue, text.index(lock_glue()))
        self.assertLess(glue, text.index("if ($Project) {"))
        self.assertLess(glue, text.index(INSTALL_BLOCK))
        self.assertIn("(Join-Path $claudeDir 'claude-setup.json')", stand_down_glue())


# The setup-check skill lives in this repo's project plugin since #296, no longer in the global layer's skills/.
SETUP_CHECK = (".claude", "plugin", "skills", "setup-check", "SKILL.md")


class SetupCheckStaticTest(unittest.TestCase):
    def test_skill_exists_with_name_and_references(self):
        text = read(*SETUP_CHECK)
        self.assertRegex(text, r"\A---\n(?:.*\n)*?name: setup-check\n(?:.*\n)*?---\n")
        for word in ("shell_matrix.py", "install.ps1", "claude-setup-state.json"):   # no launcher since #338
            self.assertIn(word, text)
        self.assertLess(len(text.splitlines()), 90)

    def test_every_name_it_reads_in_install_ps1_is_there(self):
        # #455: #452 removed the reset and its id, and the step that compared a state-file key to that id read a
        # name the installer no longer has, so a machine check misread it.
        text = " ".join(read(*SETUP_CHECK).split())
        installer = read("install.ps1")
        names = re.findall(r"`(\$\w+|[A-Z][a-z]+-\w+)` in (?:the clone's )?`install\.ps1`", text)
        self.assertIn("Get-DesignerPlugins", names)
        for name in names:
            with self.subTest(name=name):
                defined = r"(?m)^\s*%s\s*=" % re.escape(name) if name.startswith("$") else r"(?m)^function %s\b" % name
                self.assertTrue(re.search(defined, installer), name)

    def steps(self):
        text = read(*SETUP_CHECK)
        return {n: text[text.index("\n%d. " % n):text.index("\n%d. " % (n + 1))] for n in (4, 5)}

    def test_matrix_path_is_quoted_and_long_steps_get_a_long_timeout(self):
        steps = self.steps()
        self.assertIn('python -I "<repo>\\shell_matrix.py"', steps[4])
        for n in (4, 5):
            self.assertIn("600000", steps[n])

    def test_repair_runs_the_installer_plain(self):
        # #425 (spec #409): every keep flag is a no-op (-KeepScheme since #324, -KeepFont and -SkipFont since #418) and
        # the state file records no `flags`, so the skill reads no flags and the repair runs install.ps1 plain.
        text = read(*SETUP_CHECK)
        self.assertNotRegex(text, r"\)\.flags")
        for word in ("-KeepFont", "-SkipFont", "-KeepScheme"):
            self.assertNotIn(word, text)
        step5 = self.steps()[5]
        self.assertNotIn("flags", step5)
        self.assertEqual(re.findall(r"`([^`]*\"<repo>\\install\.ps1\"[^`]*)`", step5),
                         ['pwsh -NoProfile -File "<repo>\\install.ps1"'])

    @unittest.skipUnless(PWSH, "pwsh is not on PATH")
    def test_each_install_command_runs_install_ps1_itself_with_its_arguments(self):
        # #341 (spec #334, Q112, Q123): no launcher, so the repair and step 8's -Check -Project run the clone's
        # install.ps1 under PowerShell 7, as Get-RepoIdentityFix tells the user, with no -ExecutionPolicy Bypass. Each
        # runs here as the PowerShell tool runs it, on a clone path with a space, against a stand-in install.ps1.
        text = read(*SETUP_CHECK)
        runs = re.findall(r"`([^`]*\"<repo>\\install\.ps1\"[^`]*)`", text)
        self.assertGreaterEqual(len(runs), 2, runs)
        for run in runs:
            self.assertTrue(run.startswith('pwsh -NoProfile -File "<repo>\\install.ps1"'), run)
        repair = re.findall(r"`([^`]*\"<repo>\\install\.ps1\"[^`]*)`", self.steps()[5])
        self.assertEqual(len(repair), 1, repair)
        check = [r for r in runs if "-Check -Project" in r]
        self.assertEqual(len(check), 1, runs)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        repo = os.path.join(tmp, "my clone")
        os.makedirs(repo)
        with open(os.path.join(repo, "install.ps1"), "w", encoding="utf-8") as f:
            f.write("param([switch]$Check, [string]$Project)\n\"ran Check=$Check Project=$Project\"\n")
        pwsh = next(e for e in ENGINES if e[0] == "pwsh")
        for line, expected in ((repair[0], "ran Check=False Project="),   # #425: the repair passes no flag
                               (check[0], "ran Check=True Project=%s" % repo)):
            with self.subTest(line=line):
                script = os.path.join(tmp, "run.ps1")
                with open(script, "w", encoding="utf-8-sig") as f:
                    f.write(line.replace("<repo>", repo) + "\nexit $LASTEXITCODE\n")
                r = run_engine(pwsh, script)
                self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (0, expected, ""))

    def test_the_global_layer_is_expected_not_absent(self):
        text = read(*SETUP_CHECK)
        self.assertNotRegex(text, r"CLAUDE\.md` must not\s+exist")   # the rule before the global rules file
        layer = text[text.index("**Global layer.**"):]
        layer = layer[:layer.index("\n9. ")]
        for needle in ("<repo>\\global\\CLAUDE.md", "~/.claude/CLAUDE.md", "agent-wiki", "git -C",
                       "~/.claude/skills/pre-merge-review/gate.py", "; exit 0", "<repo>\\workflows", "~/.claude/workflows"):
            self.assertIn(needle, layer)
        # Every row the installer adds for the layer is named, so a FAIL in the matrix leads here.
        for row in ("Global rules file", "Saved workflows", "agent-wiki", "Repo commit identity", "Wiki commit identity",
                    "Pre-merge gate", "Matt Pocock plugin",
                    # #145 item 1: #143's OneDrive sync rows.
                    "OneDrive folder", "Shared memory", "Keybindings sync", "Memory conflicts"):
            self.assertIn("`%s`" % row, layer)
        # The plugin row is repaired only by the installer: the skill never edits the repo, so it hands the user no
        # install of its own.
        self.assertIn("mattpocock-skills@claude-plugins-official", layer)
        self.assertNotIn("claude plugin install", layer)
        self.assertNotIn("checkout --", layer)

    def user_level_step(self):
        text = read(*SETUP_CHECK)
        return " ".join(text[text.index("**User level.**"):text.index("\n8. ")].split())

    def user_level_rows(self):
        # Step 7's table, one (what, expected, repair) per row: what the check reads, what it must find, and what closes
        # a gap. The repair is "step 5" (the plain install), a command, or none (the row is fine as it is, or theirs).
        text = read(*SETUP_CHECK)
        step = text[text.index("**User level.**"):text.index("\n8. ")]
        rows = []
        for line in step.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
            if line.strip().startswith("|") and len(cells) == 3 and not set(cells[0]) <= set("-"):
                rows.append(tuple(cells))
        self.assertGreater(len(rows), 1, step)
        return rows[1:]   # the header goes

    def rows_naming(self, token):
        rows = [r for r in self.user_level_rows() if token in r[0]]
        self.assertEqual(len(rows), 1, (token, self.user_level_rows()))
        return rows[0]

    @staticmethod
    def repair_kind(repair):
        # "step 5" (the plain install), "command" (an install.ps1 run of its own), or None (no repair: fine or theirs).
        if "step 5" in repair:
            return "step 5"
        return "command" if re.search(r"`[^`]*\"<repo>\\install\.ps1\"[^`]*`", repair) else None

    def test_every_row_names_one_repair_or_none(self):
        command = r"`[^`]*\"<repo>\\install\.ps1\"[^`]*`"
        both = [r[0] for r in self.user_level_rows() if "step 5" in r[2] and re.search(command, r[2])]
        self.assertEqual(both, [])
        self.assertEqual({self.repair_kind(r[2]) for r in self.user_level_rows()}, {"step 5", "command", None})

    def test_what_every_run_sets_is_required_and_repaired_by_the_plain_install(self):
        # A plain run (step 5) installs Matt's plugin and turns it on at user scope, installs the designer plugins and
        # turns them off there, copies the skills and removes the retired skills and agents, every run.
        for token, expected in (("`mattpocock-skills@claude-plugins-official`", "`true`"),
                                ("`Get-DesignerPlugins`", "`false`"), ("`pre-merge-review`", None)):
            with self.subTest(token=token):
                _, found, repair = self.rows_naming(token)
                self.assertEqual(self.repair_kind(repair), "step 5")
                if expected:
                    self.assertIn(expected, found)

    def test_lead_plugins_are_required_off_and_repaired_by_a_project_run(self):
        # PR #300 review 3: -Project installs each plugin a lead settings file turns on at user scope, off there, and
        # records its id in the state file's `leadPlugins`; a check calling it a leftover sent it to a repair that keeps
        # it. PR #457 review: only `install.ps1 -Project <clone>` installs and turns off those plugins (Invoke-ProjectPlugins,
        # inside `if ($Project)`), so a plain run (step 5) never closed a `leadPlugins` gap and the check failed on every
        # run. With the clone unknown, the gap is the user's to hear of.
        what, expected, repair = self.rows_naming("`leadPlugins`")
        self.assertRegex(what, r"(?i)missing means none")
        self.assertIn("`false`", expected)
        self.assertEqual(self.repair_kind(repair), "command")
        self.assertIn("report", repair)

    @unittest.skipUnless(PWSH, "pwsh is not on PATH")
    def test_the_lead_plugin_repair_runs_install_ps1_with_project_set_to_the_clone(self):
        repair = self.rows_naming("`leadPlugins`")[2]
        runs = re.findall(r"`([^`]*\"<repo>\\install\.ps1\"[^`]*)`", repair)
        self.assertEqual(len(runs), 1, repair)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        repo, clone = os.path.join(tmp, "my clone"), os.path.join(tmp, "a project")
        os.makedirs(repo)
        with open(os.path.join(repo, "install.ps1"), "w", encoding="utf-8") as f:
            f.write("param([switch]$Check, [string]$Project)\n\"ran Check=$Check Project=$Project\"\n")
        script = os.path.join(tmp, "run.ps1")
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(runs[0].replace("<repo>", repo).replace("<clone>", clone) + "\nexit $LASTEXITCODE\n")
        r = run_engine(next(e for e in ENGINES if e[0] == "pwsh"), script)
        self.assertEqual((r.returncode, r.stdout.strip(), r.stderr), (0, "ran Check=False Project=%s" % clone, ""))

    def test_claude_ais_synced_skills_and_plugins_and_the_engines_own_are_allowed_never_repaired(self):
        # The template sets syncClaudeAiSkills and syncClaudeAiPlugins false, so a correct install has neither; the
        # engine's own and session plugins are none of the installer's.
        for token in ("`synced`", "`@synced`", "`@builtin`", "`@inline`"):
            with self.subTest(token=token):
                self.assertIsNone(self.repair_kind(self.rows_naming(token)[2]))

    def test_the_users_own_mod_is_allowed_never_repaired(self):
        # #341, then #418: the user's own better-tui, which the installer neither installs nor updates, so the check
        # allows it at user scope and on, and sends it to no repair.
        _, _, repair = self.rows_naming("`better-tui@rotemgrinhut`")
        self.assertIsNone(self.repair_kind(repair))
        self.assertNotIn("report", repair)

    def test_every_skill_folder_and_agent_file_the_installer_removes_is_named_and_repaired_by_the_plain_install(self):
        # #199 review 4: the retired skills (`Retired skills` row) must be absent, so the step names each one where a
        # plain run removes it; the same for the retired agent files (`Retired agents`).
        text = read("install.ps1")
        names = re.findall(r"'([^']+)'", re.search(r"\$retiredSkills = @\(([^)]*)\)", text).group(1))
        self.assertIn("app-icon", names)
        for name in names + ["designer.md", "design-critic.md"]:
            with self.subTest(name=name):
                self.assertEqual(self.repair_kind(self.rows_naming("`%s`" % name)[2]), "step 5")

    def test_what_the_installer_does_not_set_is_reported_as_theirs_never_repaired(self):
        # #210: another app's hooks entries are the user's: a normal install keeps them, so calling them a leftover failed
        # every check and the repair never cleared it. #455: since #452, nothing removes another plugin, an agent or a
        # deniedMcpServers list either, so each is theirs too.
        for token in ("`hooks`", "`deniedMcpServers`", "`enabledPlugins` entry"):
            with self.subTest(token=token):
                _, _, repair = self.rows_naming(token)
                self.assertIsNone(self.repair_kind(repair))
                self.assertIn("report", repair)

    @unittest.skipUnless(ENGINES, "no PowerShell engine on PATH")
    def test_the_hooks_command_prints_each_hooks_event_matcher_and_command(self):
        # #211 review: the skill's listing ran through PowerShell's default formatting, which prints a nested hook as
        # `hooks=System.Object[]`, so the commands never showed; review 3: ConvertTo-Json in Windows PowerShell 5.1
        # escapes ' < > & as ' and the like. The skill names no engine, so its own command runs in each one here.
        listing = re.search(r"`(\([^`]*\.hooks[^`]*)`", self.user_level_step()).group(1)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, ".claude"))
        command = "bash -c 'guard' && echo ok"
        with open(os.path.join(tmp, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": command}]}]}}, f)
        self.assertIn("$HOME", listing)
        # #211 review 2: Windows PowerShell 5.1 reads a BOM-less file in the ANSI code page, so a non-ASCII command
        # garbles. Pinned as text: on a PC whose ANSI code page is UTF-8 (65001) a run cannot show the difference.
        self.assertIn("-Encoding UTF8", listing)
        script = os.path.join(tmp, "listing.ps1")
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(listing.replace("$HOME", tmp))
        for engine in ENGINES:
            with self.subTest(engine=engine[0]):
                r = run_engine(engine, script)
                self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout)
                line = next((l for l in r.stdout.splitlines() if command in l), None)
                self.assertIsNotNone(line, r.stdout)   # the command in full, on one line with its event and matcher
                self.assertIn("PreToolUse", line)
                self.assertIn("Bash", line)

    def test_a_kept_status_line_is_fine_and_named(self):
        # #210, with #209: the installer keeps another app's statusLine and its row reads `kept`, the command in the
        # row's Actual. The matrix passes a kept row; the skill names that command and repairs nothing.
        text = read(*SETUP_CHECK)
        rows = [l for l in text.splitlines() if l.lstrip().startswith("|") and "`Status line command`" in l and "`kept`" in l]
        self.assertEqual(len(rows), 1, "one handover row for a kept status line")
        handover = rows[0].rstrip(" |").rsplit("|", 1)[1]
        self.assertIn("Actual", handover)
        self.assertNotIn("step 5", handover)

    def test_installer_records_repo_inside_the_write_block(self):
        text = read("install.ps1").replace("\r\n", "\n")
        start = text.index(INSTALL_BLOCK)
        end = text.index("# 6. No font step")
        block = text[start:end]
        self.assertRegex(block, r"(?m)^\s*Set-StateRepo\b.*\$repo")

    def test_installer_records_no_flag_so_an_earlier_record_goes(self):
        # #324 retired -KeepScheme, #418 -KeepFont and -SkipFont: each a no-op, still taken so an older command line
        # runs, but never recorded, so the state file holds no `flags` and the next run drops an old record
        # (StateRepoBase; InstallerTest.test_keep_font_and_skip_font_are_taken_and_do_nothing).
        text = read("install.ps1")
        self.assertEqual(re.findall(r"(?m)^\s*Set-StateRepo\b.*$", text), ["  Set-StateRepo (Join-Path $claudeDir 'claude-setup-state.json') $repo"])
        self.assertNotIn("$ranWith", text)

    def test_docs(self):
        self.assertIn("/setup:setup-check", read("docs", "manual.md"))
        self.assertIn("Check a machine", read("docs", "manual.md"))


STATE_DRIVER = """param([string]$State, [string]$Repo)
$ErrorActionPreference = 'Stop'
{HELPERS}
Set-StateRepo $State $Repo
"""


def state_helpers():
    source = read("install.ps1").replace("\r\n", "\n")
    out = []
    for name in ("Read-Utf8", "Write-Utf8NoBom", "Set-StateRepo"):
        m = re.search(r"^function %s.*?^}" % name, source, re.DOTALL | re.MULTILINE)
        assert m is not None, name
        out.append(m.group(0))
    return "\n".join(out)


class StateRepoBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "state.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(STATE_DRIVER.replace("{HELPERS}", state_helpers()))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_sets_repo_keeps_one_element_list_and_is_idempotent(self):
        path = os.path.join(self.tmp, "state.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"claude.ai Adobe": ["C:/x"]}')
        repo = "C:\\dev\\claude-setup"
        r = run_engine(self.engine, self.script, path, repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(path, "rb") as f:
            first = f.read()
        data = json.loads(first.decode("utf-8"))
        self.assertEqual(data["claude.ai Adobe"], ["C:/x"])
        self.assertEqual(data["repo"], repo)
        self.assertFalse(first.startswith(b"\xef\xbb\xbf"))
        r = run_engine(self.engine, self.script, path, repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), first)

    def test_missing_file_is_created(self):
        path = os.path.join(self.tmp, "new.json")
        r = run_engine(self.engine, self.script, path, "C:\\r")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"repo": "C:\\r"})

    def test_an_older_runs_flags_record_goes_once_and_the_other_keys_stay(self):
        # #418 retired the keep flags and #425 the repair's read of them, so nothing reads `flags`: the record goes on the
        # next run, which writes once, and a run after it writes nothing.
        for old in ('["-KeepFont", "-SkipFont"]', "[]"):
            with self.subTest(flags=old):
                path = os.path.join(self.tmp, "old.json")
                with open(path, "w", encoding="utf-8") as f:
                    f.write('{"repo": "C:\\\\r", "flags": %s, "claude.ai Adobe": ["C:/x"]}' % old)
                r = run_engine(self.engine, self.script, path, "C:\\r")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                with open(path, "rb") as f:
                    first = f.read()
                self.assertEqual(json.loads(first.decode("utf-8")), {"repo": "C:\\r", "claude.ai Adobe": ["C:/x"]})
                r = run_engine(self.engine, self.script, path, "C:\\r")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), first)


per_engine(StateRepoBase, globals())


WIKI_FOLDER_DRIVER = """param([string]$State, [string]$Dir)
$ErrorActionPreference = 'Stop'
{HELPERS}
Save-WikiFolder $State $Dir
"""


class WikiFolderRecordBase:
    """#528: the state file names the wiki's folder, for the skills and guards of a PC with no config of install.py's."""

    def record(self, path, folder):
        script = os.path.join(os.path.dirname(path), "wiki-folder.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(WIKI_FOLDER_DRIVER.replace("{HELPERS}", ps_functions(
                "Read-Utf8", "Write-Utf8NoBom", "Get-StateValue", "Set-StateValue", "Save-WikiFolder")))
        r = run_engine(self.engine, script, path, folder)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        with open(path, "rb") as f:
            return json.loads(f.read().decode("utf-8")), os.stat(path).st_mtime_ns

    def test_the_folder_is_recorded_beside_the_other_keys_and_written_only_when_it_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "state.json")
            self.assertEqual(self.record(path, "C:\\dev\\agent-wiki")[0], {"wikiFolder": "C:\\dev\\agent-wiki"})
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"repo": "C:\\\\r", "leadPlugins": ["a@b"], "wikiFolder": "D:\\\\old"}')
            state, written = self.record(path, "C:\\dev\\agent-wiki")
            self.assertEqual(state, {"repo": "C:\\r", "leadPlugins": ["a@b"], "wikiFolder": "C:\\dev\\agent-wiki"})
            self.assertEqual(self.record(path, "C:\\dev\\agent-wiki"), (state, written))

    def test_an_install_records_it_and_a_check_does_not(self):
        text = read("install.ps1").replace("\r\n", "\n")
        [call] = re.findall(r"(?m)^\s*Save-WikiFolder\b.*$", text)
        self.assertEqual(call, "  Save-WikiFolder $stateFile $wikiDir")
        self.assertTrue(text.index(INSTALL_BLOCK) < text.index(call) < text.index("# 6. No font step"))


per_engine(WikiFolderRecordBase, globals())


# The new-PC path (#92): each case lifts the named install.ps1 functions into a script of its own, hands it scratch
# settings files or folders, and reads back one JSON result.
NEWPC_DRIVER = """param([string]$InFile)
$ErrorActionPreference = 'Stop'
{HELPERS}
$in = [IO.File]::ReadAllText($InFile, [Text.Encoding]::UTF8) | ConvertFrom-Json
$r = & { {BODY} }
# UTF-8 bytes straight to stdout, whatever the console's code page (#141).
$bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json -InputObject $r -Compress -Depth 20))
$stdout = [Console]::OpenStandardOutput()
$stdout.Write($bytes, 0, $bytes.Length)
$stdout.Flush()
"""


class ScratchFunctionsBase:
    """A class-wide scratch folder, and run_fn: the named install.ps1 functions and a body through NEWPC_DRIVER."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_fn(self, names, body, code_page=None, **inputs):
        work = tempfile.mkdtemp(dir=self.tmp)
        script = os.path.join(work, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*names)).replace("{BODY}", body))
        path = os.path.join(work, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        r = run_engine(self.engine, script, path, code_page=code_page)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def scratch(self, name, text=None):
        """A path in a fresh scratch folder, holding text when it is given."""
        path = os.path.join(tempfile.mkdtemp(dir=self.tmp), name)
        if text is not None:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        return path


class RetiredResetKeysBase(ScratchFunctionsBase):
    """#452: the one-time reset is gone, and the keys it wrote (RESET_KEYS) stay in the state file, unread. A full
    install's state-file steps, in its order (step 4's read of the skill-override record and its write, then the clone's
    path), and the shared-memory clones -Check reads, come out the same on a state file with them as on one without,
    and leave them as they were. CheckModeTest runs -Check itself on both."""

    FUNCTIONS = ("Read-Utf8", "Write-Utf8NoBom", "Test-IsObject", "Format-DirKey", "Get-StateValue", "Set-StateValue",
                 "Save-SkillOverrides", "Set-StateRepo", "Get-SyncClones")
    BODY = ("$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
            "$written = Get-StateValue $in.state 'skillOverrides'; "
            "Save-SkillOverrides $in.state $tpl; "
            "Set-StateRepo $in.state $in.repo; "
            "[pscustomobject]@{ Written = $written; Clones = @(Get-SyncClones $in.state $in.repo) }")

    def install(self, path, repo):
        out = self.run_fn(self.FUNCTIONS, self.BODY, state=path, repo=repo, template=os.path.join(ROOT, "settings.json"))
        with open(path, encoding="utf-8") as f:
            return out, json.load(f)

    def test_a_full_installs_state_steps_leave_the_reset_keys_alone_and_read_the_rest_the_same(self):
        repo = tempfile.mkdtemp(dir=self.tmp)
        clone = tempfile.mkdtemp(dir=self.tmp)   # a clone -Project shared memory for, still on the PC
        before = {"repo": "C:\\old\\clone", "skillOverrides": {"gone-skill": "off"}, "sharedMemoryClones": [clone]}
        runs = {}
        for case, state in (("without", before), ("with", dict(before, **RESET_KEYS))):
            with self.subTest(case=case):
                path = self.scratch("claude-setup-state.json", json.dumps(state))
                out, after = self.install(path, repo)
                self.assertEqual(out, {"Written": {"gone-skill": "off"}, "Clones": [repo, clone]})
                self.assertEqual(after["repo"], repo)
                with open(path, "rb") as f:
                    first = f.read()
                self.install(path, repo)   # a second run writes nothing
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), first)
                runs[case] = after
        self.assertEqual({k: runs["with"][k] for k in RESET_KEYS}, RESET_KEYS)
        self.assertEqual({k: v for k, v in runs["with"].items() if k not in RESET_KEYS}, runs["without"])


per_engine(RetiredResetKeysBase, globals())


class LspRecommendationBase(ScratchFunctionsBase):
    """#494: a full install turns Claude Code's language-server plugin recommendation off for the whole PC, with
    lspRecommendationDisabled true in ~/.claude.json, Claude Code's own live file: only that key changes, the rest of
    the file keeps its other keys unchanged, the write replaces the file whole under Claude Code's own lock, and a file
    JSON.parse would not read as an object is refused and left as it is. The `LSP recommendation` row reads the file
    and writes nothing."""

    FUNCTIONS = ("Test-StrictJson", "Find-JsonTopKeys", "Get-JsonTopValue", "Write-FileReplacing", "Enter-ConfigLock",
                 "Exit-ConfigLock", "Get-LspRecommendationState", "Format-LspOutcome", "Set-LspRecommendationOff",
                 "Get-LspRecommendationRow")

    def run_fn(self, names, body, code_page=None, **inputs):
        # The key is install.ps1's one script-level constant, which every function here reads.
        m = re.search(r"(?m)^\$lspKey = .*$", read("install.ps1"))
        self.assertIsNotNone(m)
        return super().run_fn(names, m.group(0).strip() + "\n" + body, code_page=code_page, **inputs)
    # As Claude Code writes it (JSON.stringify with an indent of 2), with a project path that is not ASCII.
    CONFIG = ('{\n  "numStartups": 12,\n  "projects": {\n    "C:/dev/caf\u00e9": {\n      "allowedTools": [],\n'
              '      "lspRecommendationDisabled": false\n    }\n  },\n  "lspRecommendationIgnoredCount": 3\n}\n')
    LINE = '  "lspRecommendationDisabled": true,'

    def put(self, data):
        """A ~/.claude.json holding exactly these bytes, alone in a fresh folder."""
        path = self.scratch(".claude.json")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def install(self, path, code_page=None):
        return self.run_fn(self.FUNCTIONS, "Set-LspRecommendationOff $in.path", code_page=code_page, path=path)

    def row(self, path):
        return self.run_fn(self.FUNCTIONS, "Get-LspRecommendationRow $in.path", path=path)

    def bytes_of(self, path):
        with open(path, "rb") as f:
            return f.read()

    def test_a_missing_key_is_added_and_every_other_byte_stays(self):
        for nl in ("\n", "\r\n"):
            with self.subTest(newline=repr(nl)):
                before = self.CONFIG.replace("\n", nl).encode("utf-8")
                path = self.put(before)
                self.assertEqual(self.install(path, code_page=437)["Action"], "set")
                after = self.bytes_of(path)
                # The key's own line, as the file's first key, in the file's indent and newline; nothing else moves.
                head = ("{" + nl).encode()
                self.assertEqual(after, before.replace(head, head + (self.LINE + nl).encode(), 1))
                self.assertEqual(json.loads(after), dict(json.loads(before), lspRecommendationDisabled=True))
                self.assertEqual(os.listdir(os.path.dirname(path)), [".claude.json"])   # no temp file left

    def test_a_second_run_writes_nothing(self):
        path = self.put(self.CONFIG.encode("utf-8"))
        self.install(path)
        first = snapshot(os.path.dirname(path))
        self.assertEqual(self.install(path)["Action"], "same")
        self.assertEqual(snapshot(os.path.dirname(path)), first)

    def test_a_value_that_is_not_true_becomes_true(self):
        for value in ("false", "null", '"yes"', "0", "{}"):
            with self.subTest(value=value):
                before = '{"a": 1, "lspRecommendationDisabled": %s, "b": [2]}' % value
                path = self.put(before.encode())
                self.assertEqual(self.install(path)["Action"], "set")
                self.assertEqual(self.bytes_of(path), b'{"a": 1, "lspRecommendationDisabled": true, "b": [2]}')

    def test_every_form_json_parse_takes_is_read(self):
        before = ('\t{ "s": "a\\"b\\\\c\\/d\\u00e9\\n", "n": [0, -1, 1.5, -0.25e+3, 2E-2, 10], "l": [true, false, null],'
                  ' "o": {"": {}, "x": [[], [{}]]} }\r\n')
        path = self.put(before.encode())
        self.assertEqual(self.install(path)["Action"], "set")
        self.assertEqual(json.loads(self.bytes_of(path)), dict(json.loads(before), lspRecommendationDisabled=True))

    def test_an_empty_object_gets_the_key(self):
        path = self.put(b"{}")
        self.assertEqual(self.install(path)["Action"], "set")
        self.assertEqual(json.loads(self.bytes_of(path)), {"lspRecommendationDisabled": True})

    def test_a_key_in_another_case_is_not_the_key_and_stays(self):
        # Claude Code's config keys are case-sensitive: LspRecommendationDisabled turns nothing off.
        path = self.put(b'{"LspRecommendationDisabled": false}')
        self.assertEqual(self.install(path)["Action"], "set")
        self.assertEqual(json.loads(self.bytes_of(path)),
                         {"lspRecommendationDisabled": True, "LspRecommendationDisabled": False})

    def test_a_byte_order_mark_stays(self):
        before = b"\xef\xbb\xbf" + self.CONFIG.encode("utf-8")
        path = self.put(before)
        self.install(path)
        self.assertEqual(self.bytes_of(path), before.replace(b"{\n", ("{\n" + self.LINE + "\n").encode(), 1))

    def test_a_file_that_is_not_a_json_object_is_refused_and_left_as_it_is(self):
        # Claude Code reads it with JSON.parse, so what only a lenient parser takes is no JSON either: a trailing comma,
        # a comment, a single-quoted string or name, an unquoted name.
        for text in ('{"numStartups": 1', "", " \n", "[]", '"x"', "{} {}", '{"a": 1,}', '{"a": [1,]}', "{'a': 1}",
                     '{"a": \'x\'}', '{a: 1}', '{"a": 1 /* c */}', '// c\n{"a": 1}', '{"a": 1}\n// c', '{"a": NaN}',
                     '{"a": 01}', '{"a": "\t"}'):
            with self.subTest(text=text):
                path = self.put(text.encode())
                before = snapshot(os.path.dirname(path))
                out = self.install(path)
                self.assertEqual(out["Action"], "refused")
                self.assertEqual(snapshot(os.path.dirname(path)), before)
                row = self.row(path)
                self.assertEqual(row["Status"], "FAIL")
                self.assertTrue(row["Actual"].startswith("unreadable: "), row)

    def test_a_missing_file_is_not_made(self):
        # Claude Code makes its own file on its first run, which the manual puts before the install.
        path = self.scratch(".claude.json")
        self.assertEqual(self.install(path)["Action"], "missing")
        self.assertFalse(os.path.exists(path))
        row = self.row(path)
        self.assertEqual(row["Status"], "FAIL")
        self.assertIn("run claude once", row["Actual"])

    def test_a_file_windows_will_not_replace_is_left_as_it_is_with_no_temp_file(self):
        path = self.put(b'{"a": 1}')
        os.chmod(path, 0o444)
        self.addCleanup(os.chmod, path, 0o666)
        out = self.install(path)
        self.assertEqual(out["Action"], "failed")
        self.assertTrue(out["Detail"], out)
        self.assertEqual(self.bytes_of(path), b'{"a": 1}')
        self.assertEqual(os.listdir(os.path.dirname(path)), [".claude.json"])

    def test_the_row_is_ok_only_when_the_key_is_true_and_reads_only(self):
        cases = (('{"lspRecommendationDisabled": true}', "ok", "lspRecommendationDisabled true"),
                 ('{"a": 1}', "FAIL", "no lspRecommendationDisabled"),
                 ('{"lspRecommendationDisabled": false}', "FAIL", "lspRecommendationDisabled false"),
                 ('{"LspRecommendationDisabled": true}', "FAIL", "no lspRecommendationDisabled"))
        for text, status, actual in cases:
            with self.subTest(text=text):
                path = self.put(text.encode())
                before = snapshot(os.path.dirname(path))
                row = self.row(path)
                self.assertEqual((row["Name"], row["Status"], row["Actual"]), ("LSP recommendation", status, actual))
                self.assertEqual(row["Expected"], "lspRecommendationDisabled true in ~/.claude.json")
                self.assertEqual(snapshot(os.path.dirname(path)), before)

    # Claude Code saves ~/.claude.json under proper-lockfile's lock, the directory ~/.claude.json.lock, stale after 10 s.
    LOCKED_RUN = ("$w = [Diagnostics.Stopwatch]::StartNew(); "
                  "$run = Set-LspRecommendationOff $in.path -lockTries 4 -lockWaitMs 150; "
                  "[pscustomobject]@{ Action = $run.Action; Ms = $w.ElapsedMilliseconds; Row = (Get-LspRecommendationRow $in.path $run) }")

    def test_a_lock_a_session_holds_makes_it_wait_then_leave_the_file(self):
        path = self.put(b'{"a": 1}')
        os.mkdir(path + ".lock")   # just taken: fresh
        out = self.run_fn(self.FUNCTIONS, self.LOCKED_RUN, path=path)
        self.assertEqual(out["Action"], "locked")
        self.assertGreaterEqual(out["Ms"], 450)   # three waits of 150 ms between four tries
        self.assertEqual(self.bytes_of(path), b'{"a": 1}')
        self.assertTrue(os.path.isdir(path + ".lock"))   # the session's lock stays
        self.assertEqual(out["Row"]["Status"], "FAIL")
        self.assertIn("locked", out["Row"]["Actual"])
        self.assertIn(path + ".lock", out["Row"]["Actual"])

    def test_a_stale_lock_is_taken_over_and_the_lock_is_released(self):
        path = self.put(b'{"a": 1}')
        lock = path + ".lock"
        os.mkdir(lock)
        old = time.time() - 30   # proper-lockfile refreshes a held lock's mtime: one this old was left behind
        os.utime(lock, (old, old))
        out = self.run_fn(self.FUNCTIONS, self.LOCKED_RUN, path=path)
        self.assertEqual(out["Action"], "set")
        self.assertEqual(json.loads(self.bytes_of(path)), {"lspRecommendationDisabled": True, "a": 1})
        self.assertEqual(os.listdir(os.path.dirname(path)), [".claude.json"])
        self.assertEqual(out["Row"]["Status"], "ok")


per_engine(LspRecommendationBase, globals())


class LspRecommendationStaticTest(unittest.TestCase):
    def test_a_full_run_sets_it_after_the_backup_and_every_run_shows_its_row(self):
        # #494: step 1 backs ~/.claude.json up first; -Check only reads it (CheckModeTest runs it on a scratch PC).
        text = read("install.ps1")
        block = text[text.index(INSTALL_BLOCK):text.index("# 11. Verify")]
        self.assertEqual(re.findall(r"Set-LspRecommendationOff (\S+)", block), ["$claudeJson"])
        self.assertLess(block.index("Backup-ClaudeConfig $claudeDir $claudeJson $backup"),
                        block.index("Set-LspRecommendationOff $claudeJson"))
        self.assertNotIn("Set-LspRecommendationOff", verify_tail())
        # The row hears what step 4d did ($lspRun, $null under -Check), so a lock that stayed held is named there.
        self.assertEqual(re.findall(r"Get-LspRecommendationRow (\$\w+ \$\w+)", verify_tail()), ["$claudeJson $lspRun"])

    def test_the_key_is_written_once(self):
        # PR #495 review: one script-level constant, which the functions, the row and step 4d's lines read.
        text = read("install.ps1")
        code = [l for l in text[text.index("[CmdletBinding()]"):].splitlines() if not l.lstrip().startswith("#")]   # past the help
        self.assertEqual([l for l in code if "lspRecommendationDisabled" in l],
                         ["$lspKey = 'lspRecommendationDisabled'   # the ~/.claude.json key that turns the language-server recommendation off (#494)"])
        self.assertEqual(len([l for l in code if "run claude once" in l]), 1)


class NewPcBase(ScratchFunctionsBase):
    # -Check before the first install: no ~/.claude/settings.json yet (item 4).
    READER = ("Read-Utf8", "ConvertTo-ExactObject", "ConvertFrom-JToken", "ConvertFrom-JsonExact", "Test-IsObject",
              "Test-IsArray", "Get-ExactProperties", "Get-CaseDuplicateKeys", "Get-MisCasedMergedKeys",
              "Read-InstalledSettings")

    def read_settings(self, path, code_page=None):
        return self.run_fn(self.READER + ("Test-IsObject",), "Read-InstalledSettings $in.path", code_page=code_page, path=path)

    def test_a_missing_settings_file_reads_as_missing_with_no_settings(self):
        path = self.scratch("settings.json")
        r = self.read_settings(path)
        self.assertEqual((r["State"], r["Settings"]), ("missing", {}))
        self.assertFalse(os.path.exists(path))

    def test_an_unparsable_or_empty_settings_file_reads_as_unreadable(self):
        for text in ('{"theme": ', ""):
            with self.subTest(text=text):
                r = self.read_settings(self.scratch("settings.json", text))
                self.assertTrue(r["State"].startswith("unreadable"), r)
                self.assertEqual(r["Settings"], {})

    def test_a_settings_file_of_whitespace_json_does_not_take_is_not_empty(self):
        # PR #185 round 1: Trim() took a no-break space or a line separator for blank, so the row said it was empty.
        for text in (" ", " ", "  \n", "　", "\x0b", "\x0c"):
            with self.subTest(text=text):
                r = self.read_settings(self.scratch("settings.json", text))
                self.assertTrue(r["State"].startswith("unreadable: "), r)
                self.assertNotEqual(r["State"], "unreadable: the file is empty")
        r = self.read_settings(self.scratch("settings.json", " \t\n"))
        self.assertEqual(r["State"], "unreadable: the file is empty")

    def test_a_settings_file_that_is_not_an_object_reads_as_unreadable(self):
        for text in ("[1, 2]", "[]", '[{"a": 1}]', "5", "null", '"x"'):
            with self.subTest(text=text):
                r = self.read_settings(self.scratch("settings.json", text))
                self.assertEqual(r, {"State": "unreadable: not a JSON object", "Settings": {}})

    def test_a_settings_file_keeps_its_value_types_and_key_order(self):
        text = '{"z": [1, [2, 3], [], [{"a": null}]], "b": true, "a": 400000.5, "s": "", "o": {"Keys": 1}}'
        r = self.read_settings(self.scratch("settings.json", text))
        self.assertEqual(r["State"], "ok")
        self.assertEqual(list(r["Settings"]), ["z", "b", "a", "s", "o"])
        self.assertEqual(r["Settings"], json.loads(text))

    def test_the_reader_keeps_file_order_with_keys_that_differ_only_in_case(self):
        # PR #172 round 1: pwsh's ConvertFrom-Json -AsHashtable keeps file order only from 7.3 (a Hashtable before), and
        # the window row's first-key rule reads file order. ExactKeys: the object's keys in their own case and order.
        keys = [f"k{i}" for i in range(40, 0, -1)] + ["Ab", "aB", "AB"]
        text = json.dumps({k: i for i, k in enumerate(keys)})
        r = self.run_fn(self.READER + ("Test-IsObject", "Get-ExactProperties"),
                        "$s = (Read-InstalledSettings $in.path).Settings; @(Get-ExactProperties $s | ForEach-Object { $_.Name })",
                        path=self.scratch("settings.json", text))
        self.assertEqual(r, keys)

    def test_the_reader_takes_what_each_engines_convertfrom_json_takes(self):
        # pwsh's ConvertFrom-Json takes comments, trailing commas and single quotes, and refuses text after the value;
        # Windows PowerShell 5.1's takes single quotes and unquoted names only. A date stays a string.
        lenient = '{\n  // a note\n  "a": [1, 2,], /* b */ \'b\': {"c": "2026-12-04T10:00:00Z",},\n}'
        r = self.read_settings(self.scratch("settings.json", lenient))
        if self.engine[0] == "pwsh":
            self.assertEqual(r, {"State": "ok", "Settings": {"a": [1, 2], "b": {"c": "2026-12-04T10:00:00Z"}}})
        else:
            self.assertTrue(r["State"].startswith("unreadable"), r)
        r = self.read_settings(self.scratch("settings.json", "{'a': 1, b: \"2026-12-04T10:00:00Z\"}"))
        self.assertEqual(r, {"State": "ok", "Settings": {"a": 1, "b": "2026-12-04T10:00:00Z"}})
        for text in ('{"a": 1} x', '{"a": 1} {"b": 2}'):
            with self.subTest(text=text):
                self.assertTrue(self.read_settings(self.scratch("settings.json", text))["State"].startswith("unreadable"))

    def test_keys_that_differ_only_in_case_fail_the_settings_state_and_are_still_read(self):
        # PR #172 round 3: the install refuses such a file (Read-SettingsForMerge), so -Check's Claude Code settings row
        # fails it, naming the keys; the other rows still read it, as Claude Code does.
        text = '{"env":{"A":"1"},"Env":{"B":"2"},"permissions":{"allow":["mine"]},"Permissions":{"deny":["j"]}}'
        r = self.read_settings(self.scratch("settings.json", text))
        self.assertEqual(r["State"], "keys that differ only in case, which the install refuses: env / Env; "
                                     "permissions / Permissions")
        self.assertEqual(r["Settings"], {"Env": {"B": "2"}, "Permissions": {"deny": ["j"]}})

    def test_a_lone_mis_cased_merged_block_fails_the_settings_state_and_is_still_read(self):
        # PR #185 round 2: the install refuses such a file (Read-SettingsForMerge), so -Check's Claude Code settings
        # row fails it, naming each key with the spelling Claude Code reads; the other rows still read it.
        text = ('{"Env": {"A": "1"}, "theme": "x", "PERMISSIONS": {"allow": ["m"]}, "modelsettings": {"m": {}}, '
                '"SkillOverrides": {"s": "off"}}')
        r = self.read_settings(self.scratch("settings.json", text))
        self.assertEqual(r["State"], "a mis-cased block, which the install refuses: Env (rename it to env); "
                                     "PERMISSIONS (rename it to permissions); modelsettings (rename it to modelSettings); "
                                     "SkillOverrides (rename it to skillOverrides)")
        self.assertEqual(r["Settings"], json.loads(text))
        # One that holds no object the install replaces, so it passes.
        r = self.read_settings(self.scratch("settings.json", '{"Env": "x", "Permissions": null}'))
        self.assertEqual(r["State"], "ok")

    def test_keys_that_differ_only_by_culture_are_not_case_duplicates(self):
        # #177: PowerShell's property names compare ordinal, ignoring case, and so must the case groups. Windows
        # PowerShell 5.1's [ordered]@{} compared by the culture, where "straße" is "strasse", so it alone refused them.
        text = '{"straße": 1, "strasse": 2, "env": {"straße": 3, "STRASSE": 4}}'
        r = self.read_settings(self.scratch("settings.json", text))
        self.assertEqual(r, {"State": "ok", "Settings": json.loads(text)})

    def test_a_case_group_edits_its_own_key_whatever_the_culture(self):
        # #177: Get-ExactProperties' case groups compare ordinal too. On 5.1 the culture put "straße" in the
        # group of "strasse", so after an edit it came back as read, not as the object now holds it.
        text = '{"a": 1, "A": 2, "straße": 3, "strasse": 4}'
        r = self.run_fn(self.READER, "$s = (Read-InstalledSettings $in.path).Settings; $s.('stra' + [char]0xDF + 'e') = 9; "
                        "@(Get-ExactProperties $s | ForEach-Object { ,@($_.Name, $_.Value) })",
                        path=self.scratch("settings.json", text))
        self.assertEqual(r, [["a", 1], ["A", 2], ["straße", 9], ["strasse", 4]])

    def test_a_key_named_like_the_exact_key_list_is_kept(self):
        # #177: the keys in their own case were a member set named ExactProperties, which took the place of a key of
        # that name; any name could be a JSON key, so the list is kept off the object.
        for name in ("ExactProperties", "exactproperties"):
            with self.subTest(name=name):
                text = '{"%s": 1, "b": 1, "B": 2, "o": {"%s": {"x": 1}, "c": 1, "C": 2}}' % (name, name)
                r = self.run_fn(self.READER, "$s = (Read-InstalledSettings $in.path).Settings; "
                                "@(Get-ExactProperties $s | ForEach-Object { ,@($_.Name, $_.Value) }) + "
                                "@(Get-ExactProperties $s.o | ForEach-Object { ,@($_.Name, $_.Value) })",
                                path=self.scratch("settings.json", text))
                self.assertEqual(r, [[name, 1], ["b", 1], ["B", 2], ["o", {name: {"x": 1}, "C": 2}],
                                     [name, {"x": 1}], ["c", 1], ["C", 2]])

    def test_the_reader_takes_a_leading_comment_where_convertfrom_json_does(self):
        # PR #172 round 2: on pwsh, JToken.ReadFrom took a leading comment as the whole value, then refused the object
        # after it, which pwsh's ConvertFrom-Json reads; Windows PowerShell 5.1's refuses a comment anywhere.
        for text in ('// my settings\n{"a": 1}', '/* x */ /* y */\n{"a": 1}'):
            with self.subTest(text=text):
                r = self.read_settings(self.scratch("settings.json", text))
                if self.engine[0] == "pwsh":
                    self.assertEqual(r, {"State": "ok", "Settings": {"a": 1}})
                else:
                    self.assertTrue(r["State"].startswith("unreadable"), r)

    def test_the_reader_takes_the_nesting_convertfrom_json_takes(self):
        # PR #172 round 1: Windows PowerShell 5.1's ConvertFrom-Json reads 101 levels of objects (its serializer's
        # RecursionLimit is 102), so the case-sensitive reader must too; the bare serializer stopped at 100.
        text = '{"a":' * 101 + "1" + "}" * 101
        r = self.run_fn(self.READER + ("Test-IsObject",), "(Read-InstalledSettings $in.path).State",
                        path=self.scratch("settings.json", text))
        self.assertEqual(r, "ok")

    def test_a_settings_file_reads_as_ok(self):
        r = self.read_settings(self.scratch("settings.json", '{"theme": "custom:clear", "env": {"A": "\u00e9"}}'))
        self.assertEqual(r, {"State": "ok", "Settings": {"theme": "custom:clear", "env": {"A": "\u00e9"}}})

    def test_the_driver_writes_utf8_on_a_pc_whose_oem_code_page_is_437(self):
        # #141: each engine run's own console starts at the PC's OEM code page, 437 on a typical en-US PC.
        r = self.read_settings(self.scratch("settings.json", '{"env": {"A": "\u00e9"}}'), code_page=437)
        self.assertEqual(r, {"State": "ok", "Settings": {"env": {"A": "\u00e9"}}})

    BAR = "python -I -S ~/.claude/statusbar.py"

    def test_the_retired_visual_setup_takes_only_its_own_status_line(self):
        # Step 5 runs after the merge: a match on "statusline" anywhere took another app's (ccstatusline) too.
        def remove(settings):
            return self.run_fn(self.STATUS_LINE + ("Remove-VisualSettings",), "$s = $in.settings; $d = @(Remove-VisualSettings $s); "
                               "[pscustomobject]@{ Done = $d; Settings = $s }", settings=settings)
        for command in self.FOREIGN:
            with self.subTest(command=command):
                self.assertEqual(remove({"statusLine": {"command": command}}),
                                 {"Done": [], "Settings": {"statusLine": {"command": command}}})
        for command in ("python -S ~/.claude/statusline.py --icons nerd",
                        "python -I -S -c \"import sys;import statusline;statusline.main()\" --icons nerd"):
            with self.subTest(command=command):
                self.assertEqual(remove({"statusLine": {"command": command}, "x": 1}), {"Done": ["statusLine"], "Settings": {"x": 1}})

    STATUS_LINE = ("Test-IsObject", "Get-ExactProperties", "Get-ExactProperty", "Get-StatusLineOwner", "Get-ForeignStatusLine")

    # #209: another app's statusLine (one an app's onboarding wrote) is kept, and -Check reads it as kept, never FAIL.
    # Its command may wrap statusbar.py; only python running statusbar.py itself is ours.
    FOREIGN = ('other-app statusline --wrap "python -I -S ~/.claude/statusbar.py"', "npx -y ccstatusline@latest",
               "python -I -S ~/.claude/statusbar.py | tee -a C:\\\\log\\\\bar.txt", "bash ~/.claude/statusline.sh",
               "python C:/tools/mybar/statusbar.py")   # PR #211 review: a statusbar.py of the user's own

    def test_the_status_line_row_reads_its_keys_in_their_exact_case(self):
        # PR #172 round 1: keys that differ only in case share one property holding the last, so a later StatusLine
        # hid statusLine. Claude Code reads only statusLine and its command. Since #324 ours fails the row.
        bar = '{"command": "%s"}' % self.BAR
        cases = [('{"statusLine": %s, "StatusLine": {"command": "foo"}}' % bar, self.BAR, False),
                 ('{"StatusLine": {"command": "foo"}, "statusLine": %s}' % bar, self.BAR, False),
                 ('{"statusLine": {"command": "%s", "Command": "foo"}}' % self.BAR, self.BAR, False),
                 ('{"StatusLine": %s}' % bar, "unset", True),
                 ('{"statusLine": {"Command": "%s"}}' % self.BAR, "unset", True)]
        out = self.run_fn(self.READER + self.STATUS_LINE + ("Get-StatusLineRow",),
                          "@(foreach ($p in $in.paths) { Get-StatusLineRow (Read-InstalledSettings $p).Settings })",
                          paths=[self.scratch("settings.json", t) for t, _, _ in cases])
        for (text, actual, ok), r in zip(cases, out, strict=True):
            self.assertEqual((r["Actual"], r["Ok"]), (actual, ok), text)

    # The native installer: it updates itself, and keeps each version in ~/.local/share/claude/versions (item 1).
    def native_home(self, versions=("2.1.332",)):
        home = tempfile.mkdtemp(dir=self.tmp)
        os.makedirs(os.path.join(home, ".local", "bin"))
        open(os.path.join(home, ".local", "bin", "claude.exe"), "w").close()
        os.makedirs(os.path.join(home, ".local", "share", "claude", "versions"))
        for v in versions:
            open(os.path.join(home, ".local", "share", "claude", "versions", v), "w").close()
        return home

    def version_row(self, text, path, home):
        return self.run_fn(("Get-ClaudeVersionRow",), "Get-ClaudeVersionRow $in.text $in.path $in.home '2.1.308'",
                           text=text, path=path, home=home)

    def test_a_native_install_of_a_new_enough_version_is_ok(self):
        home = self.native_home()
        r = self.version_row("2.1.332 (Claude Code)", os.path.join(home, ".local", "bin", "claude.exe"), home)
        self.assertEqual(r, {"Expected": ">= 2.1.308, native installer", "Actual": "2.1.332, native", "Ok": True})

    def test_a_winget_or_npm_install_fails_and_names_its_path(self):
        home = self.native_home(versions=())
        for path in (os.path.join(home, "AppData", "Local", "Microsoft", "WinGet", "Links", "claude.exe"),
                     os.path.join(home, "AppData", "Roaming", "npm", "claude.cmd")):
            with self.subTest(path=path):
                r = self.version_row("2.1.332 (Claude Code)", path, home)
                self.assertFalse(r["Ok"])
                self.assertEqual(r["Actual"], "2.1.332, not the native installer: " + path)

    def test_a_native_path_without_the_versions_folder_entry_is_not_native(self):
        home = self.native_home(versions=("2.1.330",))
        r = self.version_row("2.1.332 (Claude Code)", os.path.join(home, ".local", "bin", "claude.exe"), home)
        self.assertFalse(r["Ok"])
        self.assertTrue(r["Actual"].startswith("2.1.332, not the native installer"), r)

    def test_an_old_or_unknown_version_fails(self):
        home = self.native_home(versions=("2.1.300",))
        exe = os.path.join(home, ".local", "bin", "claude.exe")
        self.assertEqual(self.version_row("2.1.300 (Claude Code)", exe, home)["Ok"], False)
        r = self.version_row("", "", home)
        self.assertEqual((r["Actual"], r["Ok"]), ("unknown, not the native installer: claude not found", False))

    # The `Python version` row holds the suite's floor, 3.11 (decision 9 on #250): tests/test_devops_manifest.py reads
    # TOML with tomllib, new in 3.11. ruff's target-version follows it (LintTargetTest).
    def test_the_python_row_holds_the_suites_floor(self):
        cases = [("Python 3.11.0", "3.11.0", True), ("Python 3.13.1\r\n", "3.13.1", True), ("Python 3.11", "3.11", True),
                 ("Python 3.10.11", "3.10.11", False), ("Python 3.10", "3.10", False),
                 ("Python 3.9.13", "3.9.13", False),   # a version compare: as text, 3.9 sorts after 3.11
                 ("", "unknown", False),
                 ("Python was not found; run without arguments to install from the Microsoft Store", "unknown", False)]
        out = self.run_fn(("Get-PythonVersionRow",), "@(foreach ($t in $in.texts) { Get-PythonVersionRow $t })",
                          texts=[t for t, _, _ in cases])
        for (text, actual, ok), r in zip(cases, out, strict=True):
            with self.subTest(text=text):
                self.assertEqual(r, {"Expected": ">= 3.11", "Actual": actual, "Ok": ok})

    # Opus 5.5's 400k auto-compact window, a modelSettings entry beside the user's own per-model keys (item 6).
    MERGE = ("Test-IsObject", "Test-IsArray", "Merge-Json", "Format-DirKey", "Get-ExactProperties",
             "Get-ExactProperty", "Get-StatusLineOwner", "Get-ForeignStatusLine", "Merge-ClaudeSettings")

    def merge(self, current):
        out = self.run_fn(self.MERGE, "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                          "$before = $tpl | ConvertTo-Json -Depth 20 -Compress; $m = Merge-ClaudeSettings $in.current $tpl 'C:\\r'; "
                          "[pscustomobject]@{ Merged = $m; TemplateChanged = (($tpl | ConvertTo-Json -Depth 20 -Compress) -ne $before) }",
                          current=current, template=os.path.join(ROOT, "settings.json"))
        self.assertFalse(out["TemplateChanged"])
        return out["Merged"]

    def test_the_merge_keeps_another_apps_status_line(self):
        for command in self.FOREIGN:
            with self.subTest(command=command):
                mine = {"padding": 2, "command": command, "type": "command"}
                self.assertEqual(self.merge({"statusLine": mine})["statusLine"], mine)

    def test_the_merge_adds_no_status_line_or_theme_and_leaves_the_pcs_as_they_are(self):
        # #324: the template holds neither; step 5 takes our status line out and step 7 maps the theme.
        self.assertNotIn("statusLine", self.merge({}))
        self.assertNotIn("theme", self.merge({}))
        for current in ({"statusLine": {"type": "command", "command": self.BAR, "refreshInterval": 1}},
                        {"statusLine": "x"}, {"theme": "light"}, {"theme": "custom:clear"}):
            with self.subTest(current=current):
                merged = self.merge(current)
                for key, value in current.items():
                    self.assertEqual(merged[key], value)

    # PR #172 round 1: the install read settings.json with ConvertFrom-Json, which throws on keys that differ only in
    # case, and wrote it with ConvertTo-Json, which writes one of them. It reads and writes them all now.
    SETTINGS_IO = READER + MERGE + ("Get-ExactProperties", "ConvertTo-JsNumber", "ConvertTo-JsonTree", "ConvertTo-SettingsJson")

    def test_the_settings_writer_gives_a_merged_file_as_convertto_json_did(self):
        text = json.dumps({"z": 1, "env": {"CLAUDE_CODE_PLUGIN_DIRS": "C:/x", "B": "2"}, "theme": "x", "a": [1, [2], {}],
                           "permissions": {"allow": ["Bash(ls)"]}, "n": 400000.0, "s": "it's <a> & \u00e9",
                           "modelSettings": {"claude-sonnet-5-5": {"effortLevel": "high"}}})
        r = self.run_fn(self.SETTINGS_IO,
                        "$tpl = { [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json }; "
                        "$old = ConvertTo-Json -InputObject (Merge-ClaudeSettings ($in.text | ConvertFrom-Json) (& $tpl) 'C:\\r') -Depth 20; "
                        "$new = ConvertTo-SettingsJson (Merge-ClaudeSettings (ConvertFrom-JsonExact $in.text) (& $tpl) 'C:\\r'); "
                        "[pscustomobject]@{ Same = ($old -ceq $new); New = $new }",
                        text=text, template=os.path.join(ROOT, "settings.json"))
        self.assertTrue(r["Same"], r["New"])

    def test_another_apps_status_line_survives_an_install_byte_for_byte_and_is_named(self):
        # #209: steps 4 (merge), 5 (the retired visual setup and status bar, in a scratch ~/.claude) and 7 (the retired
        # mod settings, with and without one to take out, on a scratch settings.json), each reading the file the step
        # before wrote, as the install does; then the line the install prints.
        mine = {"refreshInterval": 5, "command": 'other-app bar --wrap "python -I -S C:\\Users\\\u00e9\\.claude\\statusbar.py"',
                "padding": 0, "type": "command"}
        for settings in ({"theme": "x", "statusLine": mine},
                         {"theme": "custom:session-cards:clear", "statusLine": mine, "env": {"SESSION_CARDS_NO_NERD_FONT": "1"}}):
            with self.subTest(settings=settings):
                claude = tempfile.mkdtemp(dir=self.tmp)
                r = self.run_fn(self.SETTINGS_IO + ("Remove-VisualSettings", "Remove-RetiredStatusBar", "Write-Utf8NoBom",
                                                    "Clear-RetiredModSettings", "Get-StatusLineNote"),
                                "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                                "$before = ConvertTo-SettingsJson (ConvertFrom-JsonExact $in.text); "
                                "$t = ConvertTo-SettingsJson (Merge-ClaudeSettings (ConvertFrom-JsonExact $before) $tpl 'C:\\r'); "
                                "$s = ConvertFrom-JsonExact $t; [void](Remove-VisualSettings $s); "
                                "[void](Remove-RetiredStatusBar $s $in.claude 'C:\\Users\\Home Office'); "
                                "$path = Join-Path $in.claude 'settings.json'; Write-Utf8NoBom $path ((ConvertTo-SettingsJson $s) + \"`n\"); "
                                "[void](Clear-RetiredModSettings $path $in.claude (Join-Path $in.claude 'backup')); "
                                "$t = Read-Utf8 $path; "
                                "[pscustomobject]@{ Before = $before; After = $t; Note = Get-StatusLineNote (ConvertFrom-JsonExact $t) }",
                                text=json.dumps(settings), template=os.path.join(ROOT, "settings.json"), claude=claude)

                def block(t):
                    at = re.search(r'"statusLine":\s*\{', t).start()   # 5.1's writer puts two spaces after the colon
                    return t[at:t.index("}", at) + 1]
                self.assertEqual(block(r["After"]), block(r["Before"]))
                after = dict(json.loads(r["After"], object_pairs_hook=lambda kv: kv))
                self.assertEqual(after["statusLine"], list(mine.items()))
                self.assertEqual(r["Note"], "kept another app's status line: " + mine["command"])
        r = self.run_fn(self.STATUS_LINE + ("Get-StatusLineNote",), "@(foreach ($s in $in.all) { Get-StatusLineNote $s })",
                        all=[{}, {"statusLine": {"command": self.BAR}}, {"statusLine": {"command": self.BAR + " --labels"}}])
        self.assertEqual(r, ["", "", ""])

    def test_keys_that_differ_only_in_case_survive_the_merge(self):
        # Each case group's shown key (its last) is the one the merge reads and replaces; the other spellings are
        # written back as they were read.
        text = '{"Foo": 1, "foo": {"a": 1, "A": 2}, "theme": "old", "Theme": "junk", "env": {"X": "1", "x": "2", "Y": "3"}}'
        template = self.scratch("template.json", '{"theme": "new", "env": {"X": "t"}, "added": true}')
        r = self.run_fn(self.SETTINGS_IO,
                        "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                        "ConvertTo-SettingsJson (Merge-ClaudeSettings (ConvertFrom-JsonExact $in.text) $tpl 'C:\\r')",
                        text=text, template=template)
        self.assertEqual(list(json.loads(r, object_pairs_hook=lambda kv: kv)),
                         [("Foo", 1), ("foo", [("a", 1), ("A", 2)]), ("theme", "new"),
                          ("env", [("X", "t"), ("Y", "3")]), ("added", True)])

    def test_the_claude_ai_switches_land_as_booleans_and_a_rerun_keeps_them(self):
        # The template's top-level booleans through step 4's read, merge and write: over an empty object (a new PC's
        # missing settings.json reads as {}), over the opposite values (the repo wins), and again over the result.
        # disableClaudeAiConnectors is back in the template by the owner's overrule of 2026-12-13 (spec #285, C33), so
        # every install puts it back on, a PC's false included.
        body = ("$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                "$once = ConvertTo-SettingsJson (Merge-ClaudeSettings (ConvertFrom-JsonExact $in.text) $tpl 'C:\\r'); "
                "$twice = ConvertTo-SettingsJson (Merge-ClaudeSettings (ConvertFrom-JsonExact $once) $tpl 'C:\\r'); "
                "[pscustomobject]@{ Once = $once; Twice = $twice }")
        for current in ({}, {"theme": "x", "disableClaudeAiConnectors": True, "syncClaudeAiPlugins": True,
                             "syncClaudeAiSkills": True},
                        {"disableClaudeAiConnectors": False}):
            with self.subTest(current=current):
                r = self.run_fn(self.SETTINGS_IO, body, text=json.dumps(current), template=os.path.join(ROOT, "settings.json"))
                # Parsed, not byte for byte: a rerun replaces each template key, which moves it to the end.
                self.assertEqual(json.loads(r["Twice"]), json.loads(r["Once"]))
                written = json.loads(r["Once"])
                self.assertIs(written["disableClaudeAiConnectors"], True)
                self.assertIs(written["syncClaudeAiPlugins"], False)
                self.assertIs(written["syncClaudeAiSkills"], False)

    def test_the_merge_keeps_every_plugin_switch_on_the_pc(self):
        # C28 of spec #285: Matt Pocock's plugin is turned on by `claude plugin enable --scope user`, never through the
        # template, because a template enabledPlugins would replace the PC's whole object and wipe the designer
        # plugins' off entries, which keep them out of every session but a designer one.
        plugins = {"logo-design@logo-design-skill": False, "frontend-design@claude-plugins-official": False,
                   "mattpocock-skills@claude-plugins-official": True}
        r = self.run_fn(self.SETTINGS_IO,
                        "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                        "ConvertTo-SettingsJson (Merge-ClaudeSettings (ConvertFrom-JsonExact $in.text) $tpl 'C:\\r')",
                        text=json.dumps({"enabledPlugins": plugins}), template=os.path.join(ROOT, "settings.json"))
        self.assertEqual(json.loads(r)["enabledPlugins"], plugins)

    # PR #172 round 2: the merge and its clean-ups look keys up ignoring case, so on a file whose keys differ only in
    # case they merged into the wrong spelling and dropped the user's keys. The install refuses such a file, untouched.
    MERGE_READ = READER + ("Test-IsObject", "Test-IsArray", "Get-ExactProperties", "Get-CaseDuplicateKeys", "Read-SettingsForMerge")

    def read_for_merge(self, text):
        path = self.scratch("settings.json", text)
        r = self.run_fn(self.MERGE_READ, "try { [pscustomobject]@{ Settings = Read-SettingsForMerge $in.path; Error = '' } } "
                        "catch { [pscustomobject]@{ Settings = $null; Error = $_.Exception.Message } }", path=path)
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), text)
        return r, path

    def test_the_install_refuses_a_settings_file_whose_keys_differ_only_in_case(self):
        text = '{"env":{"A":"1"},"Env":{"B":"2"},"permissions":{"allow":["mine"]},"Permissions":{"deny":["j"]}}'
        r, path = self.read_for_merge(text)
        self.assertIsNone(r["Settings"])
        self.assertIn(path, r["Error"])
        self.assertIn("differ only in case: env / Env; permissions / Permissions.", r["Error"])

    def test_the_install_refuses_keys_that_differ_only_in_case_at_any_depth(self):
        text = ('{"env": {"A": "1", "a": "2"}, "modelSettings": {"m": {"autoCompactWindow": 1, "AutoCompactWindow": 2}}, '
                '"permissions": {"allow": [{"x": 1, "X": 2}]}}')
        r, _ = self.read_for_merge(text)
        self.assertIn("differ only in case: env.A / env.a; modelSettings.m.autoCompactWindow / "
                      "modelSettings.m.AutoCompactWindow; permissions.allow[0].x / permissions.allow[0].X.", r["Error"])

    def test_the_install_refuses_case_duplicates_beside_a_key_named_like_a_dictionary_member(self):
        # PR #172 round 4: $groups.Values read the dictionary's entry "values", not its values, so the env / Env pair
        # beside a "values" key went unreported and the install merged the file.
        for key in ("values", "Values", "keys", "Count"):
            with self.subTest(key=key):
                r, _ = self.read_for_merge('{"%s": 1, "env": {"A": "1"}, "Env": {"B": "2"}}' % key)
                self.assertIn("differ only in case: env / Env.", r["Error"])

    def test_the_install_refuses_a_lone_mis_cased_env_block(self):
        # #179 (#176 item 3): with no env beside it, Env held no case duplicate, so the merge put CLAUDE_CODE_PLUGIN_DIRS
        # into Env, which Claude Code does not read, and -Check failed the Session cards mod row after every install.
        for key in ("Env", "ENV"):
            with self.subTest(key=key):
                r, path = self.read_for_merge('{"theme": "x", "%s": {"A": "1"}}' % key)
                self.assertIsNone(r["Settings"])
                self.assertIn(path, r["Error"])
                self.assertIn("mis-cased blocks that Claude Code does not read", r["Error"])
                self.assertIn(": %s (rename it to env)." % key, r["Error"])

    def test_the_install_refuses_every_lone_mis_cased_key_the_merge_merges_into(self):
        # PR #185 round 1: the merge reads a lone Permissions, ModelSettings or SkillOverrides block as its own and
        # writes the result under the key in its own case, so rules Claude Code never read would start to apply.
        for key, want in (("Permissions", "permissions"), ("PERMISSIONS", "permissions"),
                          ("ModelSettings", "modelSettings"), ("modelsettings", "modelSettings"),
                          ("SkillOverrides", "skillOverrides"), ("skilloverrides", "skillOverrides")):
            with self.subTest(key=key):
                r, path = self.read_for_merge('{"theme": "x", "%s": {"a": ["b"]}}' % key)
                self.assertIsNone(r["Settings"])
                self.assertIn(path, r["Error"])
                self.assertIn("mis-cased blocks that Claude Code does not read", r["Error"])
                self.assertIn(": %s (rename it to %s)." % (key, want), r["Error"])

    def test_the_install_names_every_lone_mis_cased_block_at_once(self):
        # PR #185 round 3: the refusal named only the first block, while -Check's row named them all.
        r, path = self.read_for_merge('{"Env": {"A": "1"}, "theme": "x", "Permissions": {"allow": ["m"]}}')
        self.assertIsNone(r["Settings"])
        self.assertIn(path, r["Error"])
        self.assertIn("Env (rename it to env); Permissions (rename it to permissions).", r["Error"])

    def test_the_install_reads_a_lone_mis_cased_merged_key_that_holds_no_object(self):
        # PR #185 round 1: the merge replaces a value that is no object with the template's, under the key in its own
        # case (Add-Member -Force renames it), so the install fixes such a file and must not refuse it.
        for key, value in (("Env", '"x"'), ("ENV", "3"), ("Env", "null"), ("Permissions", "[1]"),
                           ("ModelSettings", "true"), ("SkillOverrides", '"off"')):
            with self.subTest(key=key, value=value):
                text = '{"theme": "x", "%s": %s}' % (key, value)
                r, _ = self.read_for_merge(text)
                self.assertEqual(r, {"Settings": json.loads(text), "Error": ""})

    def test_the_install_reads_a_blank_settings_file_as_an_empty_object(self):
        # #179 (#176 item 4): a blank file crashed the merge ($null on 5.1, a raw Newtonsoft message on pwsh).
        for text in ("", "  \n\t\n "):
            with self.subTest(text=text):
                r, _ = self.read_for_merge(text)
                self.assertEqual(r, {"Settings": {}, "Error": ""})

    # Characters .NET's Trim() removes and JSON does not take as whitespace: no-break space, line and paragraph
    # separators, ideographic space, vertical tab, form feed.
    NON_JSON_SPACE = (" ", " ", "  \n", "　", "\x0b", "\x0c")

    def test_the_install_refuses_a_settings_file_of_whitespace_json_does_not_take(self):
        # PR #185 round 1: Trim() read such a file as blank, so the install merged into {} and overwrote it.
        for text in self.NON_JSON_SPACE:
            with self.subTest(text=text):
                r, path = self.read_for_merge(text)
                self.assertIsNone(r["Settings"])
                self.assertIn(path, r["Error"])

    def test_the_install_refuses_text_that_is_not_json_naming_the_file(self):
        # PR #185 round 2: the parser's own error (a raw Newtonsoft message on pwsh) did not name the file.
        for text in ('{"theme": ', '{"a": 1} x', "{,}"):
            with self.subTest(text=text):
                r, path = self.read_for_merge(text)
                self.assertIsNone(r["Settings"])
                self.assertIn("%s could not be read (" % path, r["Error"])
                self.assertIn("if it is not valid JSON, make it so, or delete it", r["Error"])
        # A trailing comma: each engine's parser reads it as its ConvertFrom-Json does, or refuses it, named.
        r, path = self.read_for_merge('{"theme": "x",}')
        if r["Error"]:
            self.assertIn("%s could not be read (" % path, r["Error"])
        else:
            self.assertEqual(r["Settings"], {"theme": "x"})

    def test_the_install_refuses_json_too_deep_to_read_without_calling_it_invalid(self):
        # PR #185 round 3: a parser's own limit (5.1's RecursionLimit, pwsh's MaxDepth) is no parse error, but the
        # refusal called it "not valid JSON".
        r, path = self.read_for_merge('{"a": %s%s}' % ("[" * 1100, "]" * 1100))
        self.assertIsNone(r["Settings"])
        self.assertIn("%s could not be read (" % path, r["Error"])
        self.assertNotIn("not valid JSON (", r["Error"])

    def test_the_install_refuses_a_settings_file_that_is_not_an_object(self):
        # #179 (#176 item 4): a non-object crashed the merge with an error that did not name the file.
        for text in ("[1, 2]", "[]", '"x"', "3", "true", "null"):
            with self.subTest(text=text):
                r, path = self.read_for_merge(text)
                self.assertIsNone(r["Settings"])
                self.assertIn("%s is not a JSON object" % path, r["Error"])

    def test_the_install_reads_a_settings_file_whose_keys_differ_in_more_than_case(self):
        text = '{"env": {"A": "1", "B": "2"}, "theme": "x", "z": [{"a": 1}, {"a": 2}]}'
        r, _ = self.read_for_merge(text)
        self.assertEqual(r, {"Settings": json.loads(text), "Error": ""})
        r = self.run_fn(self.MERGE_READ, "Read-SettingsForMerge $in.path", path=self.scratch("settings.json"))
        self.assertEqual(r, {})

    def test_the_merge_sets_opus_effort_and_window_and_keeps_the_users_other_per_model_keys(self):
        # The effort too since #524, over one the user saved with /effort; install.py leaves theirs.
        merged = self.merge({"modelSettings": {
            "claude-opus-5-5": {"effortLevel": "low", "maxEffortLevel": "xhigh", "autoCompactWindow": 300000},
            "claude-sonnet-5-5": {"effortLevel": "medium", "autoCompactWindow": 500000}}})
        self.assertEqual(merged["modelSettings"], {
            "opus": {"effortLevel": "high", "autoCompactWindow": 400000},
            "claude-opus-5-5": {"effortLevel": "high", "maxEffortLevel": "xhigh", "autoCompactWindow": 400000},
            "claude-sonnet-5-5": {"effortLevel": "medium", "autoCompactWindow": 500000}})
        self.assertEqual(merged["autoCompactWindow"], 300000)

    def test_a_pc_without_model_settings_gets_the_templates_and_a_second_merge_changes_nothing(self):
        once = self.merge({"theme": "x"})
        opus = {"effortLevel": "high", "autoCompactWindow": 400000}
        self.assertEqual(once["modelSettings"], {"opus": opus, "claude-opus-5-5": opus})
        self.assertEqual(self.merge(once), once)
        twice = self.merge({"modelSettings": {"claude-opus-5-5": {"effortLevel": "low"}}})
        self.assertEqual(self.merge(twice), twice)

    WINDOW = ("Test-IsObject", "Get-ExactProperties", "Get-ExactProperty","ConvertFrom-SettingsWindow", "ConvertFrom-EnvWindow", "Test-IsArray", "ConvertTo-JsNumber", "ConvertTo-JsonTree",
              "ConvertTo-NoteJson", "ConvertTo-EnvText",
              "Get-AutoCompactRow")

    def template_for(self, model):
        """A scratch template whose modelSettings gives only `model`, Opus 5.5 where None, the window 400000."""
        model = model or "claude-opus-5-5"
        return self.scratch("settings.json", json.dumps({"modelSettings": {model: {"autoCompactWindow": 400000}}}))

    def window_rows(self, cases, model=None):
        """The row for each (settings, shell_env) case, in one engine process."""
        out = self.run_fn(self.WINDOW, "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                          "@(foreach ($c in $in.cases) { Get-AutoCompactRow $c.settings $tpl ([string]$c.shell) })",
                          cases=[{"settings": s, "shell": e} for s, e in cases], template=self.template_for(model))
        return out if isinstance(out, list) else [out]

    def window_row(self, settings, shell_env=""):
        return self.window_rows([(settings, shell_env)])[0]

    def assert_window_rows(self, cases, model=None):
        """cases: (settings, shell_env, Actual, Ok); an Actual of None checks only Ok. model: the template's one model."""
        rows = self.window_rows([(s, e) for s, e, _, _ in cases], model)
        self.assertEqual(len(rows), len(cases))
        for (settings, shell, actual, ok), r in zip(cases, rows, strict=True):
            got = (r["Actual"], r["Ok"]) if actual is not None else (None, r["Ok"])
            self.assertEqual(got, (actual, ok), (settings, shell))

    def test_the_window_row_reads_opus_window_from_its_model_settings(self):
        r = self.window_row({"autoCompactWindow": 300000, "modelSettings": {"claude-opus-5-5": {"effortLevel": "xhigh", "autoCompactWindow": 400000}}})
        self.assertEqual(r, {"Expected": "claude-opus-5-5: 400000", "Actual": "claude-opus-5-5: 400000 (modelSettings)", "Ok": True})

    def test_the_window_row_reads_the_repos_template_whose_opus_entry_is_keyed_by_the_alias(self):
        # #524: the template's entry for whichever Opus runs is keyed opus. Known limit, as the row reads the template's
        # own keys: a PC's own window for one exact Opus, which wins where that one runs, passes (install.py names it).
        repos = json.loads(read("settings.json"))["modelSettings"]
        own = dict(repos, **{"claude-opus-5-6": {"effortLevel": "high", "autoCompactWindow": 200000}})
        rows = self.run_fn(self.WINDOW, "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                           "@(foreach ($s in $in.settings) { Get-AutoCompactRow $s $tpl '' })",
                           settings=[{"modelSettings": m} for m in (repos, own, {"claude-opus-5-5": repos["claude-opus-5-5"]})],
                           template=os.path.join(ROOT, "settings.json"))
        both = "opus: 400000 (modelSettings); claude-opus-5-5: 400000 (modelSettings)"
        self.assertEqual([(r["Actual"], r["Ok"]) for r in rows], [
            (both, True), (both, True), ("opus: auto (unset); claude-opus-5-5: 400000 (modelSettings)", False)])

    def test_the_window_row_falls_back_to_the_top_level_then_auto(self):
        r = self.window_row({"autoCompactWindow": 300000, "modelSettings": {"claude-sonnet-5-5": {"autoCompactWindow": 1000000}}})
        self.assertEqual((r["Actual"], r["Ok"]), ("claude-opus-5-5: 300000 (top level)", False))
        r = self.window_row({})
        self.assertEqual((r["Actual"], r["Ok"]), ("claude-opus-5-5: auto (unset)", True))

    def test_opus_auto_window_is_400000(self):
        # #166 item 2, probed on 2.1.336 (the -2 notes, section 2): Opus 5.5's window is 400000 with its entry "auto" and
        # with nothing set, so either passes the row; a dropped top level still fails it.
        self.assert_window_rows([
            ({"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "auto"}}}, "", "claude-opus-5-5: auto (modelSettings)", True),
            ({"autoCompactWindow": 300000, "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "auto"}}}, "",
             "claude-opus-5-5: auto (modelSettings)", True),
            ({"modelSettings": {"claude-opus-5-5[1m]": {"autoCompactWindow": "auto"}}}, "",
             "claude-opus-5-5: auto (modelSettings claude-opus-5-5[1m])", True),
            ({}, "", "claude-opus-5-5: auto (unset)", True),
            ({"autoCompactWindow": "auto"}, "",
             f'claude-opus-5-5: auto (unset), top-level autoCompactWindow "auto" {self.DROPPED}', False)])

    def test_the_canonical_model_key_beats_a_dated_or_1m_spelling(self):
        r = self.window_row({"modelSettings": {"claude-opus-5-5[1m]": {"autoCompactWindow": 400000}}})
        self.assertEqual((r["Actual"], r["Ok"]), ("claude-opus-5-5: 400000 (modelSettings claude-opus-5-5[1m])", True))
        r = self.window_row({"modelSettings": {"claude-opus-5-5-20261101": {"autoCompactWindow": 400000},
                                               "claude-opus-5-5": {"autoCompactWindow": 1000000}}})
        self.assertEqual((r["Actual"], r["Ok"]), ("claude-opus-5-5: 1000000 (modelSettings)", False))

    def test_a_model_key_matches_as_the_engine_resolves_it(self):
        # #166 items 3 and 4, probed on 2.1.336 (the -2 notes, sections 3 and 4): the engine lowercases a key, strips
        # [1m] and [2m] anywhere in any case, and finds the model inside it. By the owner's rule (2026-12-04) a key applies
        # when it holds the model's id with no digit right after it. Each key below gives 300000, so an applied one shows.
        applied = ["claude-opus-5-5[1m]", "claude-opus-5-5[1M]", "claude-opus-5-5[2m]", "CLAUDE-OPUS-5-5",
                   "Claude-Opus-5-5[1m]", "claude-opus-5-5-20251101", "claude-opus-5-5-20991231",
                   "claude-opus-5-5-２０２５１１０１",
                   "claude-opus-5-5-٢٠٢٥١١٠١", "claude-opus-5-5-2025110",
                   "claude-opus-5-5-202511011", "claude-opus-5-5-foo", "my-claude-opus-5-5", "claude-opus-5-5[1m",
                   "claude-[1m]opus-5-5"]
        not_applied = ["claude-opus-5-50", "claude-opus-5", "claude-opus-4-5"]
        cases = [({"modelSettings": {key: {"autoCompactWindow": 300000}}}, "", f"claude-opus-5-5: 300000 (modelSettings {key})", False)
                 for key in applied]
        cases += [({"modelSettings": {key: {"autoCompactWindow": 300000}}}, "", "claude-opus-5-5: auto (unset)", True)
                  for key in not_applied]
        # The alias opus the row does not apply, so it fails it (PR #172 round 2): the engine resolves it to Opus 5.5.
        cases.append(({"modelSettings": {"opus": {"autoCompactWindow": 300000}}}, "",
                      f"claude-opus-5-5: auto (unset), modelSettings.opus 300000 {self.UNREAD}", False))
        self.assert_window_rows(cases)

    UNREAD = "not read: Claude Code may apply it"

    def test_a_window_entry_no_template_model_claims_fails_the_row_unless_the_canonical_key_is_kept(self):
        # PR #172 round 2: the row passed {"opus": {"autoCompactWindow": 300000}} as unset, where the engine applies it.
        # A kept canonical key wins over every other spelling (the -3 notes, section 2), so beside one no other key can
        # be the window; nor beside a settings.json env value, which beats modelSettings.
        opus = {"claude-opus-5-5": {"autoCompactWindow": 400000}}
        self.assert_window_rows([
            ({"modelSettings": {"opus": {"autoCompactWindow": 300000}}}, "",
             f"claude-opus-5-5: auto (unset), modelSettings.opus 300000 {self.UNREAD}", False),
            ({"modelSettings": {"opus": {"autoCompactWindow": "400k"}, "claude-opus-5-5-1": {"autoCompactWindow": 400000}}}, "",
             f"claude-opus-5-5: auto (unset), modelSettings.claude-opus-5-5-1 400000 {self.UNREAD}", False),
            ({"modelSettings": {"opus": {"autoCompactWindow": 300000}, "claude-opus-5-5[1m]": {"autoCompactWindow": 400000}}}, "",
             f"claude-opus-5-5: 400000 (modelSettings claude-opus-5-5[1m]), modelSettings.opus 300000 {self.UNREAD}", False),
            ({"modelSettings": {"sonnet": {"effortLevel": "high"}, "opus": {"autoCompactWindow": "auto"}}}, "",
             f'claude-opus-5-5: auto (unset), modelSettings.opus "auto" {self.UNREAD}', False),
            # PR #172 rounds 3 and 4: only a key that could resolve to the model counts, its family word (opus for
            # claude-opus-5-5) or its id with a tail the row cannot read; a key naming another model does not.
            ({"modelSettings": {"claude-sonnet-5-5": {"autoCompactWindow": 1000000}, "claude-opus-4-5": {"autoCompactWindow": 1},
                                "sonnet": {"autoCompactWindow": 1}, "haiku": {"autoCompactWindow": 1},
                                "claude-3-opus-20240229": {"autoCompactWindow": 1},
                                "My-Claude-Opus-5-5-0[1M]": {"autoCompactWindow": 300000}}}, "",
             f"claude-opus-5-5: auto (unset), modelSettings.My-Claude-Opus-5-5-0[1M] 300000 {self.UNREAD}", False),
            ({"modelSettings": dict(opus, opus={"autoCompactWindow": 300000}, **{"claude-sonnet-5-5": {"autoCompactWindow": 500000}})}, "",
             "claude-opus-5-5: 400000 (modelSettings)", True),
            ({"modelSettings": {"opus": {"autoCompactWindow": 300000}}, "env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "400000"}}, "",
             "claude-opus-5-5: 400000 (env.CLAUDE_CODE_AUTO_COMPACT_WINDOW)", True)])

    def test_an_unclaimed_entry_the_engine_drops_is_not_noted(self):
        # #178 (#176 item 5): an entry whose value the engine drops (null, "400k", 50000) can never be the window, so the
        # family word or a version-tailed id holding one does not fail the row; a kept value ("auto" included) still does.
        self.assert_window_rows([
            ({"modelSettings": {"opus": {"autoCompactWindow": "400k"}}}, "", "claude-opus-5-5: auto (unset)", True),
            ({"modelSettings": {"opus": {"autoCompactWindow": None}, "claude-opus-5-5-1": {"autoCompactWindow": 50000}}}, "",
             "claude-opus-5-5: auto (unset)", True),
            ({"modelSettings": {"opus": {"autoCompactWindow": "400k"}, "claude-opus-5-5-1": {"autoCompactWindow": "auto"}}}, "",
             f'claude-opus-5-5: auto (unset), modelSettings.claude-opus-5-5-1 "auto" {self.UNREAD}', False)])

    def test_an_entry_another_template_model_claims_is_not_noted(self):
        template = self.scratch("settings.json", json.dumps({"modelSettings": {
            "claude-opus-5-5": {"autoCompactWindow": 400000}, "claude-sonnet-5-5": {"autoCompactWindow": 400000}}}))
        r = self.run_fn(self.WINDOW, "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                        "Get-AutoCompactRow $in.settings $tpl ''",
                        settings={"modelSettings": {"claude-sonnet-5-5[1m]": {"autoCompactWindow": 400000}}}, template=template)
        self.assertEqual((r["Actual"], r["Ok"]),
                         ("claude-opus-5-5: auto (unset); claude-sonnet-5-5: 400000 (modelSettings claude-sonnet-5-5[1m])", True))

    def test_a_version_segment_after_the_id_is_another_model(self):
        # Probed on 2.1.336 (the -3 notes, section 1): claude-opus-4-1 does not apply to claude-opus-4, nor
        # claude-sonnet-4-5 to claude-sonnet-4, nor claude-opus-5-5 to claude-opus-5. The row reads a - and one or two
        # digits right after the id as a version; an 8-digit date is not one. For an id with only a major that version
        # is the minor, so the key names another model and is no note (PR #185 round 1: the engine's path A reads it
        # so, the -5 notes, section 4). Known limit: the engine applies the junk keys claude-opus-5-5-1 and
        # claude-opus-5-5-0, which the row reads as versions too, so, past the minor, with no model of the template
        # claiming them, they fail the row (PR #172 round 2).
        def entry(key):
            return {"modelSettings": {key: {"autoCompactWindow": 300000}}}
        for model, key in (("claude-opus-4", "claude-opus-4-1"), ("claude-sonnet-4", "claude-sonnet-4-5"),
                           ("claude-opus-5", "claude-opus-5-5"), ("claude-opus-5", "claude-opus-5-55"),
                           ("claude-opus-5", "claude-opus-5-5[1m]"), ("claude-opus-5", "claude-opus-5-5-20251101")):
            with self.subTest(model=model, key=key):
                self.assert_window_rows([(entry(key), "", f"{model}: auto (unset)", False)], model)
        for model, key in (("claude-opus-5-5", "claude-opus-5-5-1"), ("claude-opus-5-5", "claude-opus-5-5-0"),
                           ("claude-sonnet-4-5", "claude-sonnet-4-5-12"),
                           # PR #185 round 2: only an id ending in a lone major loses the note, not one of another shape.
                           ("claude-3-5-sonnet", "claude-3-5-sonnet-1")):
            with self.subTest(model=model, key=key):
                self.assert_window_rows([(entry(key), "", f"{model}: auto (unset), modelSettings.{key} 300000 {self.UNREAD}",
                                          False)], model)
        for model, key in (("claude-opus-4", "claude-opus-4"), ("claude-opus-5", "claude-opus-5-20251101"),
                           ("claude-opus-5", "claude-opus-5-foo"), ("claude-opus-5", "claude-opus-5-555")):
            with self.subTest(model=model, key=key):
                self.assert_window_rows([(entry(key), "", f"{model}: 300000 (modelSettings{'' if key == model else ' ' + key})",
                                          False)], model)

    def test_a_dot_right_after_the_major_is_a_hyphen(self):
        # #180, probed on 2.1.336 (the -5 notes, section 1 and "Rule for model_entry"): the engine lowercases a key, then
        # reads a dot right after the major as a hyphen, and only then strips [1m] and [2m]. So claude-sonnet-5.5 is
        # Sonnet 5.5, another model from Sonnet 5 and no note on its row, and claude-opus-5.5 is Opus 5.5. A dot after
        # the minor is a tail; one behind a [1m] is not right after the major.
        def entry(key):
            return {"modelSettings": {key: {"autoCompactWindow": 300000}}}
        for model, key, actual in (
                ("claude-sonnet-5", "claude-sonnet-5.5", "claude-sonnet-5: auto (unset)"),
                ("claude-opus-5-5", "claude-opus-5.5", "claude-opus-5-5: 300000 (modelSettings claude-opus-5.5)"),
                ("claude-opus-5-5", "Claude-Opus-5.5[1m]", "claude-opus-5-5: 300000 (modelSettings Claude-Opus-5.5[1m])"),
                ("claude-opus-5-5", "claude-opus-5-5.1", "claude-opus-5-5: 300000 (modelSettings claude-opus-5-5.1)"),
                ("claude-sonnet-5", "claude-sonnet-5[1m].5", "claude-sonnet-5: 300000 (modelSettings claude-sonnet-5[1m].5)"),
                # The template's own model ids are read the same way.
                ("claude-opus-5.5", "claude-opus-5-5", "claude-opus-5.5: 300000 (modelSettings claude-opus-5-5)")):
            with self.subTest(model=model, key=key):
                self.assert_window_rows([(entry(key), "", actual, False)], model)

    def assert_key_order(self, model, cases, reversed_too=True):
        """cases: (entries in file order, Actual, Ok), each also run in the reverse order with the same result unless
        reversed_too is False. Read from a file, as the driver's ConvertFrom-Json refuses keys that differ only in case."""
        def per(entries):
            return json.dumps({"modelSettings": {k: {"autoCompactWindow": v} for k, v in entries}})
        orders = (lambda e: (e, e[::-1])) if reversed_too else (lambda e: (e,))
        runs = [(per(order), actual, ok) for entries, actual, ok in cases for order in orders(entries)]
        rows = self.read_window_rows([t for t, _, _ in runs], model)
        for (text, actual, ok), r in zip(runs, rows, strict=True):
            # Read: ok, or keys that differ only in case (CLAUDE-OPUS-5-5 beside claude-opus-5-5), which the row reads.
            self.assertFalse(r["State"].startswith(("missing", "unreadable")), text)
            self.assertEqual((r["Actual"], r["Ok"]), (actual, ok), text)

    def test_the_canonical_key_wins_in_either_order(self):
        # Probed on 2.1.336 (the -3 notes, section 2): running claude-opus-5-5[1m], the key claude-opus-5-5 beat the
        # key claude-opus-5-5[1m] in both file orders. A key that is the model's id lowercased, with [1m], [2m] and a
        # date gone, wins over every other spelling.
        self.assert_key_order("claude-opus-5-5[1m]", [
            ([("claude-opus-5-5[1m]", 300000), ("claude-opus-5-5", 400000)],
             "claude-opus-5-5[1m]: 400000 (modelSettings claude-opus-5-5)", True)])
        self.assert_key_order("claude-opus-5-5-20251101", [
            ([("claude-opus-5-5-20251101", 300000), ("claude-opus-5-5", 400000)],
             "claude-opus-5-5-20251101: 400000 (modelSettings claude-opus-5-5)", True)])
        self.assert_key_order(None, [
            ([("CLAUDE-OPUS-5-5", 300000), ("claude-opus-5-5", 400000)], "claude-opus-5-5: 400000 (modelSettings)", True),
            ([("claude-opus-5-5[1m]", 300000), ("claude-opus-5-5", 400000)], "claude-opus-5-5: 400000 (modelSettings)", True)])

    def test_else_the_first_key_that_applies_wins_and_the_models_own_spelling_gets_no_preference(self):
        # Probed on 2.1.336 (the -3 notes, section 3): running claude-opus-5-5-20251101, with my-claude-opus-5-5 and
        # Claude-Opus-5-5-20251101, the first in file order won, in both orders.
        def first_wins(model, a, b):
            cases = [([(first, 400000), (second, 300000)],
                      f"{model}: 400000 (modelSettings{'' if first == model else ' ' + first})", True)
                     for first, second in ((a, b), (b, a))]
            self.assert_key_order(model, cases, reversed_too=False)
        first_wins("claude-opus-5-5-20251101", "my-claude-opus-5-5", "Claude-Opus-5-5-20251101")
        first_wins("claude-opus-5-5-20251101", "my-claude-opus-5-5", "claude-opus-5-5-20251101")
        first_wins("claude-opus-5-5", "my-claude-opus-5-5", "Claude-Opus-5-5")
        self.assert_key_order(None, [([("claude-opus-5-50", 300000), ("claude-opus-5-5-foo", 400000)],
                                      "claude-opus-5-5: 400000 (modelSettings claude-opus-5-5-foo)", True)])

    # The value forms, as Claude Code 2.1.336 reads them (engine probe, 2026-12-04: C:\dev\agent-wiki\shared\notes\
    # claude-code\2026-12-04-auto-compact-window-parsing.md). A model entry of "auto": test_opus_auto_window_is_400000.
    DROPPED = "dropped: not an integer from 100000 to 9007199254740991"
    DROPPED_MODEL = 'dropped: not "auto" or an integer from 100000 to 9007199254740991'

    def test_a_mis_cased_settings_key_is_not_read(self):
        # The engine's settings keys are case-sensitive; PowerShell's property lookup is not, so the row checks the case.
        # Each value is 300000, which would fail the row were it read; unset, Opus 5.5's window is 400000. A model's key
        # inside modelSettings is matched in any case (test_a_model_key_matches_as_the_engine_resolves_it).
        self.assert_window_rows([
            ({"AutoCompactWindow": 300000}, "", "claude-opus-5-5: auto (unset)", True),
            ({"modelSettings": {"claude-opus-5-5": {"AutoCompactWindow": 300000}}}, "", "claude-opus-5-5: auto (unset)", True),
            ({"ModelSettings": {"claude-opus-5-5": {"autoCompactWindow": 300000}}}, "", "claude-opus-5-5: auto (unset)", True)])

    def test_a_mis_cased_env_block_is_not_read_though_the_variable_name_is_any_case(self):
        # "Env" is no env block to the engine, so it neither feeds the row nor hides the shell's value; inside "env"
        # the variable's name counts in any case, as Windows reads it, and the row names it as settings.json spells it
        # (#166 item 7).
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        self.assert_window_rows([
            (dict(opus, Env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "500000"}), "", "claude-opus-5-5: 400000 (modelSettings)", True),
            ({"Env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "300000"}}, "400000",
             "claude-opus-5-5: 400000 (CLAUDE_CODE_AUTO_COMPACT_WINDOW in the environment)", True),
            (dict(opus, env={"claude_code_auto_compact_window": "500000"}), "",
             "claude-opus-5-5: 500000 (env.claude_code_auto_compact_window)", False),
            (dict(opus, env={"Claude_Code_Auto_Compact_Window": "abc"}), "",
             'claude-opus-5-5: 400000 (modelSettings), env.Claude_Code_Auto_Compact_Window "abc" ignored: not a usable size',
             False)])

    def test_a_settings_file_keeps_only_an_integer_of_at_least_100000(self):
        # Probed: a model entry's "400k", "0.4M" and "400000" fall back to the top level; so does the integer 400, with
        # no clamp. A value the engine drops fails the row, even where the top level it falls back to is right.
        def opus(value, top):
            return {"autoCompactWindow": top, "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": value}}}
        cases = [(opus(400000, 300000), "", "claude-opus-5-5: 400000 (modelSettings)", True),
                 (opus(400000.0, 300000), "", None, True),
                 (opus(1000000, 300000), "", "claude-opus-5-5: 1000000 (modelSettings)", False)]
        for value, shown in (("400k", '"400k"'), ("0.4M", '"0.4M"'), ("400000", '"400000"'), (400, "400"),
                             (99999, "99999"), ("1M", '"1M"'), (True, "true"), (None, "null")):
            cases.append((opus(value, 300000), "",
                           f"claude-opus-5-5: 300000 (top level), modelSettings.claude-opus-5-5 {shown} {self.DROPPED_MODEL}", False))
        cases.append((opus("400k", 400000), "",
                      f'claude-opus-5-5: 400000 (top level), modelSettings.claude-opus-5-5 "400k" {self.DROPPED_MODEL}', False))
        self.assert_window_rows(cases)

    def test_the_top_level_drops_auto_and_every_string(self):
        # Probed: a top-level "400k", "auto", "400000" or 400 is dropped, as in a model entry; the top level takes no "auto".
        cases = [({"autoCompactWindow": 400000}, "", "claude-opus-5-5: 400000 (top level)", True)]
        for value, shown in (("400k", '"400k"'), ("auto", '"auto"'), ("400000", '"400000"'), (400, "400")):
            cases.append(({"autoCompactWindow": value}, "",
                          f"claude-opus-5-5: auto (unset), top-level autoCompactWindow {shown} {self.DROPPED}", False))
        self.assert_window_rows(cases)

    def read_window_rows(self, texts, model=None):
        """For each settings.json text: Read-InstalledSettings's State, its statusLine.command and the window row."""
        out = self.run_fn(self.READER + self.WINDOW,
                          "$tpl = [IO.File]::ReadAllText($in.template, [Text.Encoding]::UTF8) | ConvertFrom-Json; "
                          "@(foreach ($p in $in.paths) { $read = Read-InstalledSettings $p; $row = Get-AutoCompactRow $read.Settings $tpl ''; "
                          "[pscustomobject]@{ State = $read.State; Command = $read.Settings.statusLine.command; Actual = $row.Actual; Ok = $row.Ok } })",
                          paths=[self.scratch("settings.json", t) for t in texts], template=self.template_for(model))
        return out if isinstance(out, list) else [out]

    def test_keys_that_differ_only_in_case_load_and_each_counts_in_its_own_case(self):
        # #166 item 6: ConvertFrom-Json throws on such a file in both engines, which failed every settings row, while
        # Claude Code reads it, its settings keys case-sensitive. The other rows still read the file.
        bar = '"statusLine": {"command": "bar"}'
        cases = [
            ('{"AutoCompactWindow": 1, "autoCompactWindow": 400000, %s}' % bar, "claude-opus-5-5: 400000 (top level)", True),
            ('{"autoCompactWindow": 400000, "AutoCompactWindow": 1, %s}' % bar, "claude-opus-5-5: 400000 (top level)", True),
            ('{"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000, "AutoCompactWindow": "x"}, '
             '"Claude-Opus-5-5": {"autoCompactWindow": 1}}, "ModelSettings": {}, %s}' % bar,
             "claude-opus-5-5: 400000 (modelSettings)", True),
            ('{"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "300000", "claude_code_auto_compact_window": "400k"}, '
             '"Env": {}, "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 1000000}}, %s}' % bar,
             "claude-opus-5-5: 400k (env.claude_code_auto_compact_window)", True)]
        # The Claude Code settings row fails each (PR #172 round 3: the install refuses them).
        rows = self.read_window_rows([t for t, _, _ in cases])
        for (text, actual, ok), r in zip(cases, rows, strict=True):
            self.assertTrue(r.pop("State").startswith("keys that differ only in case, which the install refuses: "), text)
            self.assertEqual(r, {"Command": "bar", "Actual": actual, "Ok": ok}, text)

    def test_a_value_is_shown_with_every_key_and_an_integral_number_as_an_integer(self):
        # PR #172 round 1: a note showed an object by its last key of those that differ only in case, and an integral
        # double as 1E+15 or 50000.0, where JSON.stringify writes 1000000000000000 and 50000; the env text likewise.
        rows = self.read_window_rows(['{"autoCompactWindow": {"a": 1, "A": [2, {"b": 3, "B": 4}]}}'])
        self.assertEqual(rows[0]["Actual"],
                         f'claude-opus-5-5: auto (unset), top-level autoCompactWindow {{"a":1,"A":[2,{{"b":3,"B":4}}]}} {self.DROPPED}')
        self.assert_window_rows([
            ({"autoCompactWindow": 300000, "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 5e4}}}, "",
             f"claude-opus-5-5: 300000 (top level), modelSettings.claude-opus-5-5 50000 {self.DROPPED_MODEL}", False),
            ({"autoCompactWindow": 1e20}, "",
             f"claude-opus-5-5: auto (unset), top-level autoCompactWindow 100000000000000000000 {self.DROPPED}", False),
            ({"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": 1e15}}, "",
             "claude-opus-5-5: 1000000000000000 (env.CLAUDE_CODE_AUTO_COMPACT_WINDOW)", False)])

    def test_a_dropped_value_is_shown_whole_and_the_same_on_both_engines(self):
        # #166 item 8: ConvertTo-Json's default depth cut a nested value off (with a warning on pwsh), and Windows
        # PowerShell 5.1 wrote ' < > & as \\u escapes where pwsh wrote them as they are. The note shows the value as
        # JSON.stringify would; an escaped backslash before a u stays escaped.
        deep = {"a": {"b": {"c": {"d": [1, {"e": "f"}]}}}}
        deep_shown = '{"a":{"b":{"c":{"d":[1,{"e":"f"}]}}}}'
        text = "it's <a&b> \\u0027"
        text_shown = '"it\'s <a&b> \\\\u0027"'
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        self.assert_window_rows([
            ({"autoCompactWindow": deep}, "",
             f"claude-opus-5-5: auto (unset), top-level autoCompactWindow {deep_shown} {self.DROPPED}", False),
            ({"autoCompactWindow": text}, "",
             f"claude-opus-5-5: auto (unset), top-level autoCompactWindow {text_shown} {self.DROPPED}", False),
            ({"autoCompactWindow": 400000, "modelSettings": {"claude-opus-5-5": {"autoCompactWindow": deep}}}, "",
             f"claude-opus-5-5: 400000 (top level), modelSettings.claude-opus-5-5 {deep_shown} {self.DROPPED_MODEL}", False),
            (dict(opus, env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": text}), "",
             f"claude-opus-5-5: 400000 (modelSettings), env.CLAUDE_CODE_AUTO_COMPACT_WINDOW {text_shown} ignored: not a usable size",
             False)])

    def test_a_dropped_model_entry_falls_to_its_1m_or_dated_spelling(self):
        # Read from 2.1.336's binary, not observed: the lookup skips a dropped entry, so another spelling of the model's
        # key still counts.
        self.assert_window_rows([({"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": "400k"},
                                                     "claude-opus-5-5[1m]": {"autoCompactWindow": 400000}}}, "",
                                  ("claude-opus-5-5: 400000 (modelSettings claude-opus-5-5[1m]), "
                                   f'modelSettings.claude-opus-5-5 "400k" {self.DROPPED_MODEL}'), False)])

    def test_a_dropped_spelling_counts_only_where_it_would_have_been_used(self):
        # Read from 2.1.336's binary: the canonical key wins, else the first other spelling with a kept value. A dropped
        # entry fails the row only where, kept, it would have been the window, as a dropped top level does.
        def per(entries):
            return {"modelSettings": {k: {"autoCompactWindow": v} for k, v in entries}}
        self.assert_window_rows([
            (per([("claude-opus-5-5", 400000), ("claude-opus-5-5[1m]", "400k")]), "", "claude-opus-5-5: 400000 (modelSettings)", True),
            (per([("claude-opus-5-5[1m]", "400k"), ("claude-opus-5-5", 400000)]), "", "claude-opus-5-5: 400000 (modelSettings)", True),
            (per([("claude-opus-5-5[1m]", 400000), ("claude-opus-5-5-20261101", "400k")]), "",
             "claude-opus-5-5: 400000 (modelSettings claude-opus-5-5[1m])", True),
            (per([("claude-opus-5-5[1m]", "400k"), ("claude-opus-5-5-20261101", 400000)]), "",
             f'claude-opus-5-5: 400000 (modelSettings claude-opus-5-5-20261101), modelSettings.claude-opus-5-5[1m] "400k" {self.DROPPED_MODEL}',
             False)])

    def test_the_env_variable_reads_suffixes_and_a_bare_number_as_tokens(self):
        # Probed: 400k and 0.4M are 400000 and 1000000.0 is 1000000; a bare 400 or 99999 is that many tokens, raised to
        # the 100000 minimum. 400K is read from the binary (it lowercases the suffix).
        env = "CLAUDE_CODE_AUTO_COMPACT_WINDOW in the environment"
        cases = [({}, value, f"claude-opus-5-5: {value} ({env})", True) for value in ("400k", "0.4M", "400K", "400000")]
        cases += [({}, "1000000.0", f"claude-opus-5-5: 1000000.0 ({env})", False),
                  ({}, "400", f"claude-opus-5-5: 400 ({env}), 400 tokens raised to the 100000 minimum", False),
                  ({}, "99999", f"claude-opus-5-5: 99999 ({env}), 99999 tokens raised to the 100000 minimum", False)]
        self.assert_window_rows(cases)

    def test_the_env_variable_reads_separators_and_exponents_as_the_engine_does(self):
        # Probed (the notes' follow-up table): a bare value takes an exponent or one kind of thousands separator, else
        # its leading integer, as JavaScript's parseInt (400abc is 400); a suffixed one its leading decimal, as
        # parseFloat ("400 k"), rounded (100.0006k is 100001); the value is trimmed. 0.5k, 4.5e4 and 400000abc are read
        # from the binary, not observed.
        env = "CLAUDE_CODE_AUTO_COMPACT_WINDOW in the environment"
        # The no-break spaces (U+00A0, U+202F) are read from the binary too; under Windows PowerShell 5.1 they match only
        # if install.ps1 spells them in ASCII, as it reads a file without a BOM as ANSI.
        cases = [({}, value, f"claude-opus-5-5: {value} ({env})", True)
                 for value in ("400,000", "400_000", "400 000", "400 000", "400 000", "4e5", "+400000", "400 k",
                               "400000abc")]
        cases += [({}, "  400k  ", f"claude-opus-5-5: 400k ({env})", True),
                  ({}, "1e6", f"claude-opus-5-5: 1e6 ({env})", False),
                  ({}, "100.0006k", f"claude-opus-5-5: 100.0006k ({env})", False),
                  ({}, "400abc", f"claude-opus-5-5: 400abc ({env}), 400 tokens raised to the 100000 minimum", False),
                  ({}, "0.5k", f"claude-opus-5-5: 0.5k ({env}), 500 tokens raised to the 100000 minimum", False),
                  ({}, "4.5e4", f"claude-opus-5-5: 4.5e4 ({env}), 45000 tokens raised to the 100000 minimum", False)]
        self.assert_window_rows(cases)

    def test_the_env_variable_rounds_a_fraction(self):
        # Probed: the engine rounds a fraction rather than truncating it, so 399.9996k is the template's 400000.
        env = "CLAUDE_CODE_AUTO_COMPACT_WINDOW in the environment"
        self.assert_window_rows([({}, "399.9996k", f"claude-opus-5-5: 399.9996k ({env})", True)])

    def test_a_non_string_env_value_is_read_as_its_string(self):
        # #166 item 1, probed on 2.1.336 (agent-wiki shared/notes/claude-code/2026-12-04-auto-compact-window-parsing-2.md,
        # section 1): the env schema makes each value a string, so null and true are "null" and "true", ignored with a
        # warning at every start, and the number 150000 is "150000". false and 400000.0 follow the same rule (not probed).
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        where = "env.CLAUDE_CODE_AUTO_COMPACT_WINDOW"
        cases = [(dict(opus, env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": value}), "",
                  f'claude-opus-5-5: 400000 (modelSettings), {where} "{shown}" ignored: not a usable size', False)
                 for value, shown in ((None, "null"), (True, "true"), (False, "false"))]
        cases += [(dict(opus, env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": None}), "400000",
                   f'claude-opus-5-5: 400000 (modelSettings), {where} "null" ignored: not a usable size', False),
                  ({"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": 150000}}, "", f"claude-opus-5-5: 150000 ({where})", False),
                  ({"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": 400000}}, "", f"claude-opus-5-5: 400000 ({where})", True),
                  ({"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": 400000.0}}, "", f"claude-opus-5-5: 400000 ({where})", True)]
        self.assert_window_rows(cases)

    def test_a_large_integral_env_value_is_read_in_full_on_both_engines(self):
        # PR #172 round 2: from 9e18 on, Windows PowerShell 5.1 wrote the env text as 1E+19 where pwsh wrote it in full;
        # JavaScript's String() writes an integral number below 1e21 in full.
        where = "env.CLAUDE_CODE_AUTO_COMPACT_WINDOW"
        self.assert_window_rows([({"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": value}}, "",
                                   f'claude-opus-5-5: auto (unset), {where} "{shown}" ignored: not a usable size', False)
                                  for value, shown in ((1e19, "10000000000000000000"), (9e18, "9000000000000000000"),
                                                       (9.5e18, "9500000000000000000"), (10**19, "10000000000000000000"))])

    def test_an_object_or_array_env_value_fails_the_row_and_still_hides_the_shells(self):
        # PR #172 round 1: [string] made {} an empty text, passed over with no note while it hid the shell's value. What
        # the engine does with one is unprobed, so the row fails it as ignored.
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        where = "env.CLAUDE_CODE_AUTO_COMPACT_WINDOW"
        cases = []
        for value, shown in (({}, "{}"), ([], "[]"), ({"a": 400000}, '{"a":400000}'), ([400000], "[400000]")):
            for shell in ("", "500000"):
                cases.append((dict(opus, env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": value}), shell,
                              f"claude-opus-5-5: 400000 (modelSettings), {where} {shown} ignored: not a usable size", False))
        self.assert_window_rows(cases)

    def test_an_empty_env_value_is_passed_over_silently_and_still_hides_the_shells(self):
        # Probed: the engine ignores an empty value with no warning, so the row reads on with no fail note. An empty
        # settings.json entry still hides the shell's value: with the shell's 400000 and the top level's 300000, the
        # engine used 300000.
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        empty = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": ""}
        self.assert_window_rows([(opus, "", "claude-opus-5-5: 400000 (modelSettings)", True),
                                 (dict(opus, env=empty), "", "claude-opus-5-5: 400000 (modelSettings)", True),
                                 (dict(opus, env=empty), "500000", "claude-opus-5-5: 400000 (modelSettings)", True),
                                 ({"autoCompactWindow": 300000, "env": empty}, "400000", "claude-opus-5-5: 300000 (top level)", False)])

    def test_a_settings_integer_above_the_safe_limit_is_dropped(self):
        # Probed at the top level: 9007199254740991 (2**53 - 1) is kept (the model clamps it), 9007199254740993 and
        # 10**20 are dropped.
        self.assert_window_rows([
            ({"autoCompactWindow": 2**53 - 1}, "", "claude-opus-5-5: 9007199254740991 (top level)", False),
            ({"autoCompactWindow": 2**53 + 1}, "",
             f"claude-opus-5-5: auto (unset), top-level autoCompactWindow 9007199254740993 {self.DROPPED}", False)])
        r = self.window_row({"autoCompactWindow": 10**20})
        self.assertTrue(r["Actual"].startswith("claude-opus-5-5: auto (unset), top-level autoCompactWindow "), r)
        self.assertTrue(r["Actual"].endswith(self.DROPPED), r)
        self.assertFalse(r["Ok"])

    def test_the_env_variable_beats_every_setting_and_settings_env_beats_the_shells(self):
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        r = self.window_row(opus, "500000")
        self.assertEqual((r["Actual"], r["Ok"]), ("claude-opus-5-5: 500000 (CLAUDE_CODE_AUTO_COMPACT_WINDOW in the environment)", False))
        r = self.window_row(dict(opus, env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "300000"}), "400000")
        self.assertEqual((r["Actual"], r["Ok"]), ("claude-opus-5-5: 300000 (env.CLAUDE_CODE_AUTO_COMPACT_WINDOW)", False))

    def test_an_env_value_the_engine_ignores_falls_back_and_fails_the_row(self):
        # Probed: Claude Code ignores "abc", "0.5" and "auto" ("isn't a usable size") and reads modelSettings; so too a
        # non-integer exponent form ("1.5e0", "4.00005e4": no fall-through to parseInt) and a suffixed value under 1
        # before rounding ("0.0007k", "0.0004k"), probed on 2.1.336, 2026-12-04. "0", "-5"
        # and the infinite "1e400" and "1e400k" are read from the binary (under 1, or not a safe integer, is unusable;
        # Windows PowerShell 5.1's [double]::Parse throws on 1e400, which must not end the check). A settings.json env
        # value still hides the shell's, as Claude Code puts it over the shell's.
        opus = {"modelSettings": {"claude-opus-5-5": {"autoCompactWindow": 400000}}}
        cases = []
        for value in ("abc", "0.5", "auto", "1.5e0", "4.00005e4", "0.0007k", "0.0004k", "0", "-5", "1e400", "1e400k"):
            in_env = dict(opus, env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": value})
            for settings, shell, where in ((in_env, "", "env.CLAUDE_CODE_AUTO_COMPACT_WINDOW"),
                                           (in_env, "500000", "env.CLAUDE_CODE_AUTO_COMPACT_WINDOW"),
                                           (opus, value, "CLAUDE_CODE_AUTO_COMPACT_WINDOW in the environment")):
                cases.append((settings, shell,
                              f'claude-opus-5-5: 400000 (modelSettings), {where} "{value}" ignored: not a usable size', False))
        self.assert_window_rows(cases)


per_engine(NewPcBase, globals())


# The retired plugin themes as Claude Code's `theme` setting named them: custom:<plugin>:<file name> (observed on
# 2.1.337, agent-wiki shared/notes/claude-code/2026-12-06-mod-statusline-replacement-2.1.337.md). #324's install set
# them; spec #334 drops them (the owner's Q114), and no test needs the files to exist.
CLEAR, CLEAR_LIGHT = "custom:session-cards:clear", "custom:session-cards:clear-light"
NO_NERD_FONT = "SESSION_CARDS_NO_NERD_FONT"   # #324's no-Nerd-Font switch, retired by spec #334 (Q109)


class ModBarInstallBase:
    """#324 (spec #317, user stories 37 to 42): the install leaves the mod (better-tui) as the only status bar; #337
    (spec #334, user stories 17 to 19) takes out the mod settings earlier installs wrote. Each case lifts the named
    install.ps1 functions and hands them scratch files."""

    setUpClass = classmethod(NewPcBase.setUpClass.__func__)
    tearDownClass = classmethod(NewPcBase.tearDownClass.__func__)
    run_fn = NewPcBase.run_fn
    scratch = NewPcBase.scratch
    SETTINGS_IO = NewPcBase.SETTINGS_IO + ("Write-Utf8NoBom",)

    def claude_dir(self, settings=None, files=()):
        """A scratch ~/.claude holding settings.json (when settings is given) and each file in files ({relative path: text})."""
        claude = os.path.join(tempfile.mkdtemp(dir=self.tmp), ".claude")
        os.makedirs(claude)
        if settings is not None:
            with open(os.path.join(claude, "settings.json"), "w", encoding="utf-8") as f:
                f.write(settings if isinstance(settings, str) else json.dumps(settings))
        for rel, text in dict(files).items():
            path = os.path.join(claude, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        return claude

    def read_json(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    # ---- the retired mod settings (#337, spec #334 user stories 17 and 18) ----
    RETIRED = SETTINGS_IO + ("Clear-RetiredModSettings",)

    def clear_retired(self, claude):
        return self.run_fn(self.RETIRED, "Clear-RetiredModSettings (Join-Path $in.claude 'settings.json') "
                           "$in.claude (Join-Path $in.claude 'backup')", claude=claude)

    def test_every_theme_is_left_alone_and_nothing_is_written(self):
        # #418 (spec #409, the owner's Q32): the installer moves no theme any more, the retired ones included (the mod's
        # two old plugin themes and the older custom:clear, which #337 moved to dark and light), and writes no
        # replacedTheme; an unset theme, a built-in one, the user's own (its file too) and another plugin's stay too. The
        # state file is not touched.
        for theme in (None, "dark", "light", "auto", "light-daltonized", "dark-ansi", "Dark", "custom:mine", "custom:Clear",
                      "custom:other:clear", CLEAR, CLEAR_LIGHT, "custom:clear"):
            with self.subTest(theme=theme):
                settings = '{"x": 1}' if theme is None else '{"theme": "%s", "x": 1}' % theme
                state = '{"replacedTheme": {"theme": "dark", "with": "%s"}}' % CLEAR
                claude = self.claude_dir(settings, {"claude-setup-state.json": state, "themes/mine.json": "{}"})
                before = snapshot(claude)
                r = self.clear_retired(claude)
                self.assertEqual(r, {"NoNerdFont": False, "Removed": False, "Kept": False})
                self.assertEqual(snapshot(claude), before)

    def test_the_retired_no_nerd_font_switch_leaves_the_settings_env(self):
        # Q109: the mod recognises a Nerd Font itself, so the switch goes whatever its value and is never written; the
        # PC's other variables stay. env counts only in its exact case, as Claude Code reads it: a mis-cased Env is no
        # block to it, and stays as it is.
        env = {"CLAUDE_CODE_PLUGIN_DIRS": "C:/r/mods/any-mod", "MINE": "x"}
        for value in ("1", "yes", ""):
            with self.subTest(value=value):
                claude = self.claude_dir({"theme": "auto", "env": dict(env, **{NO_NERD_FONT: value})})
                r = self.clear_retired(claude)
                self.assertEqual(r, {"NoNerdFont": True, "Removed": False, "Kept": False})
                self.assertEqual(self.read_json(os.path.join(claude, "settings.json")), {"theme": "auto", "env": env})
                self.assertFalse(os.path.exists(os.path.join(claude, "claude-setup-state.json")))
        for text in ('{"Env": {"%s": "1"}, "env": {"%s": "1", "B": "2"}}' % (NO_NERD_FONT, NO_NERD_FONT),
                     '{"env": {"%s": "1", "B": "2"}, "Env": {"%s": "1"}}' % (NO_NERD_FONT, NO_NERD_FONT)):
            with self.subTest(text=text):
                claude = self.claude_dir(text)
                self.assertTrue(self.clear_retired(claude)["NoNerdFont"])
                with open(os.path.join(claude, "settings.json"), encoding="utf-8") as f:
                    after = json.load(f, object_pairs_hook=lambda kv: kv)
                self.assertEqual(sorted(after), [("Env", [(NO_NERD_FONT, "1")]), ("env", [("B", "2")])])
        for settings in ({"env": env}, {"Env": {NO_NERD_FONT: "1"}}, {"x": 1}, {"env": "not a block"}):
            with self.subTest(settings=settings):
                claude = self.claude_dir(settings)
                before = snapshot(claude)
                self.assertFalse(self.clear_retired(claude)["NoNerdFont"])
                self.assertEqual(snapshot(claude), before)

    def test_the_user_level_clear_copy_is_backed_up_and_deleted_and_other_themes_stay(self):
        # #324's Q31, kept by #337: the retired copy custom:clear named goes after a copy into the run's backup, while
        # no theme setting names it (the theme in its exact key and value, as Claude Code reads it); a theme of the
        # user's own in the same folder stays.
        old = '{"name": "Clear", "base": "dark"}'
        for settings in ({"theme": "auto"}, {"x": 1}, {"theme": "custom:Clear"}, {"Theme": "custom:clear"},
                         {"theme": ["custom:clear"]}, {"theme": CLEAR}):
            with self.subTest(settings=settings):
                claude = self.claude_dir(settings, {"themes/clear.json": old, "themes/mine.json": "{}"})
                self.assertEqual(self.clear_retired(claude), {"NoNerdFont": False, "Removed": True, "Kept": False})
                self.assertEqual(sorted(os.listdir(os.path.join(claude, "themes"))), ["mine.json"])
                with open(os.path.join(claude, "backup", "themes", "clear.json"), encoding="utf-8") as f:
                    self.assertEqual(f.read(), old)
        claude = self.claude_dir({"theme": "auto"})
        before = snapshot(claude)
        self.assertEqual(self.clear_retired(claude), {"NoNerdFont": False, "Removed": False, "Kept": False})
        self.assertEqual(snapshot(claude), before)

    def test_the_clear_copy_stays_while_the_theme_names_it(self):
        # Spec #409 never changes a setting, and since #418 no theme is moved: a theme of custom:clear (its exact case)
        # still names the copy, and Claude Code would fall back to its default theme without it. So the copy stays, no
        # backup is taken, and Kept says so for the run's output; the env switch's cleanup still runs beside it.
        old = '{"name": "Clear", "base": "dark"}'
        claude = self.claude_dir({"theme": "custom:clear"}, {"themes/clear.json": old})
        before = snapshot(claude)
        self.assertEqual(self.clear_retired(claude), {"NoNerdFont": False, "Removed": False, "Kept": True})
        self.assertEqual(snapshot(claude), before)
        claude = self.claude_dir({"theme": "custom:clear", "env": {NO_NERD_FONT: "1"}}, {"themes/clear.json": old})
        self.assertEqual(self.clear_retired(claude), {"NoNerdFont": True, "Removed": False, "Kept": True})
        self.assertEqual(self.read_json(os.path.join(claude, "settings.json")), {"theme": "custom:clear", "env": {}})
        self.assertEqual(sorted(os.listdir(os.path.join(claude, "themes"))), ["clear.json"])
        # No copy to keep: Kept stays false.
        claude = self.claude_dir({"theme": "custom:clear"})
        self.assertEqual(self.clear_retired(claude), {"NoNerdFont": False, "Removed": False, "Kept": False})

    def test_the_switch_goes_and_a_retired_theme_stays(self):
        # #418: the switch's cleanup still runs beside a retired theme, which stays as the user has it.
        claude = self.claude_dir({"theme": CLEAR_LIGHT, "env": {NO_NERD_FONT: "1", "A": "1"}})
        self.assertEqual(self.clear_retired(claude), {"NoNerdFont": True, "Removed": False, "Kept": False})
        self.assertEqual(self.read_json(os.path.join(claude, "settings.json")), {"theme": CLEAR_LIGHT, "env": {"A": "1"}})
        self.assertFalse(os.path.exists(os.path.join(claude, "claude-setup-state.json")))

    # ---- statusbar.py retires (user stories 37 to 39) ----
    BAR = "python -I -S ~/.claude/statusbar.py"
    STATUS_LINE = ("Test-IsObject", "Get-ExactProperties", "Get-ExactProperty", "Get-StatusLineOwner", "Get-ForeignStatusLine")
    # Another app's commands (#209): one still calls ~/.claude/statusbar.py (a wrapper, a pipe), the others do not.
    CALLS_OURS = ('other-app statusline --wrap "python -I -S ~/.claude/statusbar.py"',
                  "python -I -S ~/.claude/statusbar.py | tee -a C:\\\\log\\\\bar.txt",
                  'other-app --bar "C:\\Users\\Home Office\\.claude\\statusbar.py"')
    FOREIGN = ("npx -y ccstatusline@latest", "bash ~/.claude/statusline.sh", "python C:/tools/mybar/statusbar.py")

    def retire(self, settings, overflow=True, bar=True):
        files = {"statusbar.py": "# bar"} if bar else {}
        if overflow:
            files.update({"statusbar-overflow/a.json": "{}", "statusbar-overflow/b.json.123.tmp": "{"})
        claude = self.claude_dir(files=files)
        r, after = self.retire_in(claude, settings)
        return r, after, claude

    def retire_in(self, claude, settings):
        """Remove-RetiredStatusBar on the scratch ~/.claude claude: its result and the settings it leaves."""
        r = self.run_fn(self.STATUS_LINE + ("Remove-RetiredStatusBar",),
                        "$s = $in.settings; $r = Remove-RetiredStatusBar $s $in.claude 'C:\\Users\\Home Office'; "
                        "[pscustomobject]@{ Result = $r; Settings = $s }", settings=settings, claude=claude)
        return r["Result"], r["Settings"]

    def test_a_retired_file_that_cannot_be_deleted_is_reported_and_the_next_run_deletes_it(self):
        # #333 (the owner's Q111): a session still running the old bar can hold statusbar.py, or a file in its overflow
        # folder, open. Each delete Windows refuses is reported with its path and the step goes on (our status line still
        # leaves settings.json); the next run deletes what is left. The test holds its own scratch files open.
        files = {"statusbar.py": "# bar", "statusbar-overflow/a.json": "{}", "statusbar-overflow/b.json": "{}"}
        claude = self.claude_dir(files=files)
        bar, overflow = os.path.join(claude, "statusbar.py"), os.path.join(claude, "statusbar-overflow")
        settings = {"statusLine": {"type": "command", "command": self.BAR}, "x": 1}
        with open(bar, encoding="utf-8"), open(os.path.join(overflow, "a.json"), encoding="utf-8"):
            r, after = self.retire_in(claude, settings)
        self.assertEqual(after, {"x": 1})
        self.assertEqual((r["StatusLine"], r["File"], r["Overflow"], r["KeptFor"]), (True, "failed", False, ""))
        self.assertEqual([f["Path"] for f in r["Failed"]], [bar, overflow])
        for f in r["Failed"]:
            self.assertTrue(f["Error"], f)
        self.assertTrue(os.path.isfile(bar))
        r, after = self.retire_in(claude, {"x": 1})
        self.assertEqual((r["StatusLine"], r["File"], r["Overflow"], r["Failed"]), (False, "deleted", True, []))
        self.assertEqual(os.listdir(claude), [])

    def test_our_status_line_the_copy_and_the_overflow_folder_go(self):
        for command in (self.BAR, self.BAR + " --labels", "python ~/.claude/statusbar.py",
                        'python -I -S "C:/Users/Home Office/.claude/statusbar.py"'):
            with self.subTest(command=command):
                r, settings, claude = self.retire({"statusLine": {"type": "command", "command": command}, "x": 1})
                self.assertEqual(settings, {"x": 1})
                self.assertEqual((r["StatusLine"], r["File"], r["Overflow"], r["KeptFor"]), (True, "deleted", True, ""))
                self.assertEqual(r["Failed"], [])
                self.assertEqual(os.listdir(claude), [])

    def test_another_apps_status_line_stays_and_keeps_the_file_only_while_it_calls_it(self):
        # User story 38: an app whose command still runs ~/.claude/statusbar.py keeps it, with a note; the overflow
        # folder goes on every install all the same (story 39).
        for command in self.CALLS_OURS + self.FOREIGN:
            with self.subTest(command=command):
                line = {"type": "command", "command": command, "padding": 0}
                r, settings, claude = self.retire({"statusLine": line})
                self.assertEqual(settings, {"statusLine": line})
                calls = command in self.CALLS_OURS
                self.assertEqual((r["StatusLine"], r["File"], r["Overflow"], r["KeptFor"]),
                                 (False, "kept" if calls else "deleted", True, command if calls else ""))
                self.assertEqual(os.listdir(claude), ["statusbar.py"] if calls else [])

    def test_nothing_left_is_nothing_to_do(self):
        for settings in ({}, {"statusLine": {"type": "command", "command": ""}}):
            with self.subTest(settings=settings):
                r, after, claude = self.retire(settings, overflow=False, bar=False)
                self.assertEqual(after, settings)
                self.assertEqual((r["StatusLine"], r["File"], r["Overflow"], r["KeptFor"]), (False, "none", False, ""))

    def test_the_status_line_row_expects_none_of_ours_and_reads_another_apps_as_kept(self):
        # User story 40: ours or the retired visual setup's fails (the next install takes it out); none, an empty
        # command (a session-only way to drop one) or another app's passes, the last kept with its command (#209).
        home = "C:\\Users\\Home Office"
        cases = [({}, "unset", True, False), ({"statusLine": "x"}, "unset", True, False),
                 ({"statusLine": {"type": "command", "command": ""}}, "unset", True, False),
                 ({"StatusLine": {"command": self.BAR}}, "unset", True, False)]   # Claude Code reads only statusLine
        for command in (self.BAR, self.BAR + " --labels", 'python -I -S "C:/Users/Home Office/.claude/statusbar.py"',
                        "python -S ~/.claude/statusline.py --icons nerd"):
            cases.append(({"statusLine": {"command": command}}, command, False, False))
        for command in self.CALLS_OURS + self.FOREIGN:
            cases.append(({"statusLine": {"type": "command", "command": command}}, command, True, True))
        out = self.run_fn(self.STATUS_LINE + ("Get-StatusLineRow",),
                          "@(foreach ($s in $in.all) { Get-StatusLineRow $s $in.home })", all=[c[0] for c in cases], home=home)
        for (settings, actual, ok, kept), r in zip(cases, out, strict=True):
            with self.subTest(settings=settings):
                self.assertEqual((r["Actual"], r["Ok"], r["Kept"]), (actual, ok, kept))
                self.assertEqual(r["Expected"], "none of ours (the better-tui mod draws the bar)")

    # Which status line is ours (step 5 takes it out, the row fails it), the retired visual setup's, or another app's
    # (kept, #209). These cases lived in tests/test_shell_matrix.py until #324 took the matrix's copy of the rule.
    OWNER_HOME = "C:\\Users\\Home Office"   # a space in it, as on the dev PC, so an expanded path must be quoted
    RETIRED_CODE = "import os,sys;sys.path.insert(0,os.path.expanduser('~/.claude'));import statusline;statusline.main()"
    OWNER_CASES = (
        ("python -I -S ~/.claude/statusbar.py", "ours"),
        ("python -I -S ~/.claude/statusbar.py --labels", "ours"),
        ("python ~/.claude/statusbar.py", "ours"),
        ("python -I -S ~\\.claude\\statusbar.py", "ours"),   # Git Bash could not run it, but ours all the same
        ('C:/Python313/python.exe -I -S "C:\\Users\\Home Office\\.claude\\statusbar.py"', "ours"),
        ('python -I -S "c:/users/home office/.claude/statusbar.py" --labels', "ours"),
        ('"C:\\Program Files\\Python313\\python.exe" -I -S ~/.claude/statusbar.py', "ours"),
        # PR #211 review: a statusbar.py anywhere else is the user's own, never ours.
        ("python C:/tools/mybar/statusbar.py", "other"),
        ("python -I -S statusbar.py", "other"),
        ('python "C:\\Users\\Someone Else\\.claude\\statusbar.py"', "other"),
        ("python ~/.claude/x/statusbar.py", "other"),
        ("python -S ~/.claude/statusline.py --icons nerd", "retired"),
        ("python -I -S -c \"import sys;import statusline;statusline.main()\" --icons nerd", "retired"),
        # PR #211 review: the retired installer wrote its interpreter quoted when the path had a space (_find_python).
        ('"C:\\Program Files\\Python313\\python.exe" -S -c "%s" --icons nerd' % RETIRED_CODE, "retired"),
        ('"C:\\Program Files\\Python313\\python.exe" -S -c "%s"' % RETIRED_CODE, "retired"),
        ("python3 -S -c \"%s\"" % RETIRED_CODE, "retired"),
        # PR #211 review round 2: any command naming a statusline.py under .claude, or importing statusline, is retired.
        ('python "C:/Users/Home Office/.claude/statusline.py" --icons nerd', "retired"),
        ("python -X utf8 ~/.claude/statusline.py", "retired"),
        ("py -3 ~/.claude/statusline.py", "retired"),
        ("python ~\\.claude\\statusline.py --icons none", "retired"),
        ("python -S -c \"import os,sys;sys.path.insert(0,'D:/cfg');import statusline;statusline.main()\"", "retired"),
        ("python ~/.claude/ccstatusline.py", "other"),
        ("python ~/.claude/statusline.pyc", "other"),
        ("python -c \"import statusline_extra\"", "other"),
        ('other-app statusline --wrap "python -I -S ~/.claude/statusbar.py"', "other"),
        ("python -I -S ~/.claude/statusbar.py | tee bar.txt", "other"),
        ("python ~/wrap.py ~/.claude/statusbar.py", "other"),
        ("npx -y ccstatusline@latest", "other"),
        ("bash ~/.claude/statusline.sh", "other"),
        ("python ~/.claude/mystatusbar.py", "other"),
    )

    def test_the_owner_rule(self):
        out = self.run_fn(("Get-StatusLineOwner",), "@(foreach ($c in $in.cases) { Get-StatusLineOwner $c $in.home })",
                          cases=[c for c, _ in self.OWNER_CASES], home=self.OWNER_HOME)
        self.assertEqual(list(zip([c for c, _ in self.OWNER_CASES], out, strict=True)), list(self.OWNER_CASES))


per_engine(ModBarInstallBase, globals())


def install_block():
    """install.ps1's full install (steps 1 to 10), which neither -Check nor -Project runs, and the -Check tail after it."""
    text = read("install.ps1")
    start, tail_at = text.index(INSTALL_BLOCK), text.index("# 11. Verify")
    return text[start:tail_at], text[tail_at:]


class ModBarInstallStaticTest(unittest.TestCase):
    """Where #324's steps run: the full install only, after the settings merge, with -Check reading."""

    def test_the_retired_mod_settings_go_on_full_installs_only_after_the_merge(self):
        # #337: full installs only, so -Check writes nothing and -Project leaves the PC's settings alone; after the merge,
        # which keeps the PC's env keys.
        block, tail = install_block()
        call = "$retired = Clear-RetiredModSettings $settingsPath $claudeDir $backup"
        self.assertEqual(re.findall(r"(?m)^\s*(\$\w+ = Clear-RetiredModSettings .*)$", read("install.ps1")), [call])
        self.assertLess(block.index("Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $current)"), block.index(call))
        step = block[block.index("# 7. "):block.index("# 8. ")]
        self.assertIn(call, step)
        self.assertNotIn("$SkipFont", step)
        self.assertNotIn("Clear-RetiredModSettings", tail)

    def test_no_theme_is_mapped_and_the_no_nerd_font_switch_is_never_written(self):
        # #337 (Q109, Q114): the installer's theme mapping and no-Nerd-Font switch retire, the switch's row with them.
        text = read("install.ps1")
        for gone in ("Install-PluginTheme", "Set-NoNerdFontEnv", "Get-NoNerdFontRow", "'No-Nerd-Font switch'"):
            self.assertNotIn(gone, text)
        _block, tail = install_block()
        self.assertNotIn("SESSION_CARDS_NO_NERD_FONT", tail)

    def test_no_theme_is_moved_or_checked(self):
        # #418 (spec #409, the owner's Q32): the theme move and the `Claude Code theme` row went; nothing names a
        # retired theme or records a replaced one (step 5 still takes out the retired visual setup's custom:readable).
        # custom:clear is read once, by Clear-RetiredModSettings, to keep the copy it names (ModBarInstallBase).
        text = read("install.ps1")
        for gone in (CLEAR, CLEAR_LIGHT, "Get-RetiredThemes", "Get-ThemeRow", "replacedTheme", "'Claude Code theme'"):
            self.assertNotIn(gone, text)
        self.assertEqual(text.count("'custom:clear'"), 1)
        self.assertIn("$themeProp.Value -ceq 'custom:clear'", ps_functions("Clear-RetiredModSettings"))

    def test_the_mod_goes_by_its_name_better_tui(self):
        # GLOSSARY.md: "session-cards mod" was its name before the first release. The retired values the installer must
        # still match (custom:session-cards:*, SESSION_CARDS_NO_NERD_FONT, a mods/session-cards folder) keep theirs.
        for path in ("install.ps1", "shell_matrix.py"):
            lines = [l for l in read(path).splitlines() if re.search(r"(?i)session-cards mod", l)]
            self.assertEqual(lines, [], path)

    def test_statusbar_py_retires_in_step_5_and_is_never_copied_run_or_checked(self):
        # User stories 37 to 39: on every full install, in step 5's own read and write of settings.json, after the
        # merge; the note names a command that keeps the file. Nothing copies, runs or checks the bar any more.
        text = read("install.ps1")
        block, tail = install_block()
        step5 = block[block.index("# 5. "):block.index("# 6. ")]
        call = "$bar = Remove-RetiredStatusBar $cur $claudeDir"
        self.assertEqual(re.findall(r"(?m)^\s*(\$\w+ = Remove-RetiredStatusBar .*)$", text), [call])
        self.assertLess(step5.index("$cur = ConvertFrom-JsonExact (Read-Utf8 $settingsPath)"), step5.index(call))
        self.assertLess(step5.index(call), step5.index("Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $cur)"))
        self.assertIn("$bar.KeptFor", step5)
        # #333: a delete that failed is a warning naming the path, and the run goes on to the next step.
        self.assertIn("foreach ($f in $bar.Failed) { Write-Color", step5)
        for gone in ("Join-Path $repo 'statusbar.py'", "Test-StatusBar", "Set-StatusLineLabels", "Test-BashRunnable",
                     "Write-Step 'Status bar check'", "--demo-json", "$barSettings"):
            self.assertNotIn(gone, text)
        self.assertNotIn("Remove-RetiredStatusBar", tail)


# The bare name of the folder the mod was loaded from before it became better-tui@rotemgrinhut: data for its
# retirement (Remove-ClonePluginDirs). #489 (spec #480) deleted the guard that no installer file or test named the
# clone's mods/ folders: the mod moved to Doofess/better-tui with them, so there is no folder left to rename, and the
# tests below prove the cleanup takes any folder in a mods folder (any-mod, other-mod), never one it names.
RETIRED_MOD = "session-cards"


class ClonePluginDirsBase:
    """#336 (spec #334): better-tui loads from its marketplace install, and a folder of the same plugin name in
    env.CLAUDE_CODE_PLUGIN_DIRS would win over that copy (2.1.347), so the install takes the clone's mod folder, and each
    worktree's, out of the variable, from the clone or a worktree alike, and an older clone's folder of the mod's retired
    name (RETIRED_MOD). The PC's other entries stay. Any folder in the clone's mods/ is one, so no test names the mod's
    own folder."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.script = os.path.join(cls.tmp, "dirs.ps1")
        with open(cls.script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions("Invoke-Git", "Get-MainCheckout", "Test-UnderFolder",
                                                                   "Remove-ClonePluginDirs"))
                    .replace("{BODY}", "$s = $in.settings; $d = @(Remove-ClonePluginDirs $s $in.repo); "
                                       "[pscustomobject]@{ Removed = $d; Settings = $s }"))
        # The machine's git config stays out, as in WikiBase.
        gitconfig = os.path.join(cls.tmp, "gitconfig")
        with open(gitconfig, "w", encoding="utf-8") as f:
            f.write("[user]\n\tname = Dirs Test\n\temail = dirs@example.invalid\n[init]\n\tdefaultBranch = main\n")
        env = {k: v for k, v in engine_env(cls.engine[0]).items() if not k.upper().startswith("GIT_")}
        cls.env = dict(env, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=gitconfig)
        # The long path, as $PSScriptRoot and git give it (the temp folder can come as an 8.3 short one).
        cls.main = os.path.join(os.path.realpath(cls.tmp), "claude-setup")
        cls.tree = os.path.join(cls.main, ".claude", "worktrees", "t1")
        for args in (("init", "-q", cls.main), ("-C", cls.main, "commit", "-q", "--allow-empty", "-m", "root"),
                     ("-C", cls.main, "worktree", "add", "-q", cls.tree)):
            r = subprocess.run(["git", *args], capture_output=True, text=True, env=cls.env)
            assert r.returncode == 0, r.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def remove(self, repo, settings):
        path = os.path.join(tempfile.mkdtemp(dir=self.tmp), "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"repo": repo, "settings": settings}, f)
        r = run_ps(self.engine[1] + [self.script, path], self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    @staticmethod
    def fwd(*parts):
        return os.path.join(*parts).replace("\\", "/")

    def test_the_clones_and_each_worktrees_mod_folder_go_and_the_pcs_other_entries_stay(self):
        ours = [self.fwd(self.main, "mods", "any-mod"), self.fwd(self.tree, "mods", "any-mod"),
                # a worktree removed since, and the clone's folder in another spelling
                self.fwd(self.main, ".claude", "worktrees", "gone", "mods", "any-mod"),
                os.path.join(self.main, "mods", "other-mod").upper() + "\\"]
        others = ["D:/other/plugin", "D:/elsewhere/claude-setup/mods/any-mod", self.fwd(self.main, "plugins", "lead")]
        dirs = ";".join([others[0], ours[0], ours[1], others[1], ours[2], others[2], ours[3]])
        for repo in (self.main, self.tree):
            with self.subTest(repo=repo):
                got = self.remove(repo, {"env": {"CLAUDE_CODE_PLUGIN_DIRS": dirs, "MINE": "x"}, "model": "opus"})
                self.assertEqual(got["Removed"], ours)
                self.assertEqual(got["Settings"], {"env": {"CLAUDE_CODE_PLUGIN_DIRS": ";".join(others), "MINE": "x"},
                                                   "model": "opus"})

    def test_an_older_clones_folder_of_the_mods_retired_name_goes_anywhere(self):
        # The coordinator's ruling of 2026-12-16 (spec #334's intent): nothing loads the mod from a folder any more, so
        # a folder named as the mod was before it became better-tui (RETIRED_MOD), in a mods folder of any clone or
        # worktree, goes too. The whole segment must match, under a mods folder.
        old = ["D:/elsewhere/claude-setup/mods/" + RETIRED_MOD,
               "E:\\OLD\\CLAUDE-SETUP\\.claude\\worktrees\\x\\MODS\\" + RETIRED_MOD.upper() + "\\"]
        others = ["D:/other/plugin", "D:/elsewhere/claude-setup/mods/" + RETIRED_MOD + "-extra",
                  "D:/x/" + RETIRED_MOD, "D:/elsewhere/claude-setup/mods/any-mod"]
        dirs = ";".join([others[0], old[0], others[1], others[2], old[1], others[3]])
        got = self.remove(self.main, {"env": {"CLAUDE_CODE_PLUGIN_DIRS": dirs}})
        self.assertEqual(got["Removed"], old)
        self.assertEqual(got["Settings"], {"env": {"CLAUDE_CODE_PLUGIN_DIRS": ";".join(others)}})

    def test_the_variable_goes_when_only_the_clones_folders_were_in_it(self):
        dirs = self.fwd(self.main, "mods", "any-mod") + ";" + self.fwd(self.tree, "mods", "any-mod")
        got = self.remove(self.tree, {"env": {"CLAUDE_CODE_PLUGIN_DIRS": dirs, "MINE": "x"}})
        self.assertEqual(got["Settings"], {"env": {"MINE": "x"}})
        got = self.remove(self.main, {"env": {"CLAUDE_CODE_PLUGIN_DIRS": dirs}})
        self.assertEqual(got["Settings"], {"env": {}})

    def test_settings_without_the_clones_folders_are_left_as_they_are(self):
        for settings in ({}, {"env": {"MINE": "x"}}, {"env": {"CLAUDE_CODE_PLUGIN_DIRS": "D:/other/plugin;D:/x/mods/y"}}):
            with self.subTest(settings=settings):
                self.assertEqual(self.remove(self.main, settings), {"Removed": [], "Settings": settings})


per_engine(ClonePluginDirsBase, globals())


# #143: the setup's auto-memory and keybindings.json, shared between the PCs through <OneDrive>\Claude. Each case runs the
# named install.ps1 functions against a scratch folder standing for OneDrive, a scratch ~/.claude and scratch clones.
SYNC_FUNCTIONS = ("Read-Utf8", "Write-Utf8NoBom", "Format-DirKey", "Get-SyncFolder", "Test-Pinned", "Install-SyncFolder",
                  "Invoke-Git", "Read-LocalSettings", "Get-ProjectKey", "Get-ProjectRoot", "Copy-MemoryFolder", "Resolve-MemoryDir", "Set-SharedMemory",
                  "Test-WorktreeInclude", "Get-SharedMemoryRow", "Get-ConflictSibling", "Get-OrdinalSorted", "Get-MemoryConflictRow", "Sync-Keybindings", "Get-StateValue", "Set-StateValue",
                  "Add-SyncClone", "Get-SyncClones", "Get-SharedMemoryReport", "Get-KeybindingsSyncLine")
PINNED = 0x80000   # FILE_ATTRIBUTE_PINNED, what attrib +P sets (it takes on a plain NTFS folder too)


class OneDriveSyncBase:
    @classmethod
    def setUpClass(cls):
        cls.tmp = os.path.realpath(tempfile.mkdtemp())
        # The machine's git config stays out, as in WikiBase: its global ignore (Claude Code's
        # **/.claude/settings.local.json) would hide a clone that does not ignore the file.
        # git reads ~/.config/git/ignore whatever GIT_CONFIG_GLOBAL says, so excludesFile names an empty one.
        gitconfig, ignore = os.path.join(cls.tmp, "gitconfig"), os.path.join(cls.tmp, "ignore")
        open(ignore, "w").close()
        with open(gitconfig, "w", encoding="utf-8") as f:
            f.write("[user]\n\tname = Sync Test\n\temail = sync@example.invalid\n[init]\n\tdefaultBranch = main\n"
                    "[core]\n\texcludesFile = %s\n" % ignore.replace("\\", "/"))
        env = {k: v for k, v in engine_env(cls.engine[0] if cls.engine else "pwsh").items() if not k.upper().startswith("GIT_")}
        cls.env = dict(env, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=gitconfig)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(dir=self.tmp)
        self.onedrive = os.path.join(self.work, "OneDrive")
        os.makedirs(self.onedrive)
        self.sync = os.path.join(self.onedrive, "Claude")

    def git(self, *args):
        r = subprocess.run(["git", *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def run_fn(self, body, **inputs):
        driver = tempfile.mkdtemp(dir=self.tmp)   # outside self.work, which the tests snapshot
        script = os.path.join(driver, "case.ps1")
        with open(script, "w", encoding="utf-8") as f:
            f.write(NEWPC_DRIVER.replace("{HELPERS}", ps_functions(*SYNC_FUNCTIONS)).replace("{BODY}", body))
        path = os.path.join(driver, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        r = run_ps(self.engine[1] + [script, path], self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "")
        return json.loads(r.stdout)

    def pinned(self, path):
        return bool(os.stat(path).st_file_attributes & PINNED)

    def folder(self, dry=False):
        return self.run_fn("Install-SyncFolder (Get-SyncFolder $in.od) -DryRun:([bool]$in.dry)", od=self.onedrive, dry=dry)

    def test_the_folder_is_made_in_onedrive_and_pinned(self):
        r = self.folder()
        self.assertEqual(r["Action"], "created")
        self.assertTrue(os.path.isdir(self.sync))
        self.assertTrue(self.pinned(self.sync))
        self.assertEqual(r["Row"], {"Name": "OneDrive folder", "Expected": self.sync + ", pinned", "Actual": "pinned", "Status": "ok"})

    def test_the_check_reads_a_missing_or_unpinned_folder_as_a_fail_and_writes_nothing(self):
        before = snapshot(self.onedrive)
        r = self.folder(dry=True)
        self.assertEqual((r["Action"], r["Row"]["Actual"], r["Row"]["Status"]), ("", "missing", "FAIL"))
        self.assertEqual(snapshot(self.onedrive), before)
        os.makedirs(os.path.join(self.sync, "memory"))
        with open(os.path.join(self.sync, "memory", "a.md"), "w", encoding="utf-8") as f:
            f.write("a")
        r = self.folder(dry=True)
        self.assertEqual((r["Row"]["Actual"], r["Row"]["Status"]), ("not pinned", "FAIL"))
        self.assertFalse(self.pinned(self.sync))
        self.assertEqual(self.folder()["Action"], "pinned")   # a full run pins a folder that is there
        # What it holds too, as OneDrive's documented attrib -U +P /S /D does (PR #146 review round 3).
        for p in (os.path.join(self.sync, "memory"), os.path.join(self.sync, "memory", "a.md")):
            self.assertTrue(self.pinned(p), p)
        self.assertEqual(self.folder()["Action"], "")

    def test_a_pc_without_onedrive_is_a_warning_not_a_failure(self):
        for od in ("", os.path.join(self.work, "no-such-folder")):
            with self.subTest(od=od):
                r = self.run_fn("Install-SyncFolder (Get-SyncFolder $in.od)", od=od)
                self.assertEqual((r["Action"], r["Row"]["Status"]), ("", "kept"))
                self.assertIn("no OneDrive", r["Row"]["Actual"])
        self.assertFalse(os.path.exists(os.path.join(self.work, "no-such-folder")))

    # Item 2: a setup clone's own .claude/settings.local.json points its auto-memory at <OneDrive>\Claude\memory.
    def clone(self, name="proj", local=None):
        path = os.path.join(self.work, "dev", name)
        os.makedirs(os.path.join(path, ".claude"))
        if local is not None:
            with open(os.path.join(path, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
                f.write(local)
        return path

    def local(self, clone):
        with open(os.path.join(clone, ".claude", "settings.local.json"), encoding="utf-8") as f:
            return json.load(f)

    def share(self, clone, dry=False, pc="DESK"):
        return self.run_fn("Set-SharedMemory $in.clone (Join-Path (Get-SyncFolder $in.od) 'memory') $in.projects $in.pc -DryRun:([bool]$in.dry)",
                           clone=clone, od=self.onedrive, projects=os.path.join(self.work, ".claude", "projects"), pc=pc, dry=dry)

    def test_the_clone_s_local_settings_get_the_shared_memory_folder_and_keep_their_keys(self):
        clone = self.clone(local='{"permissions": {"allow": ["Bash(ls)"]}, "autoMemoryDirectory": "D:\\\\old", "x": []}')
        r = self.share(clone)
        self.assertEqual(r["Action"], "set")
        self.assertEqual(self.local(clone), {"permissions": {"allow": ["Bash(ls)"]}, "x": [],
                                             "autoMemoryDirectory": os.path.join(self.sync, "memory")})
        self.assertEqual(self.share(clone)["Action"], "")
        bare = self.clone("bare")
        self.assertEqual(self.share(bare)["Action"], "set")
        self.assertEqual(self.local(bare), {"autoMemoryDirectory": os.path.join(self.sync, "memory")})
        plain = os.path.join(self.work, "dev", "plain")   # a clone with no .claude folder yet
        os.makedirs(plain)
        self.assertEqual(self.share(plain)["Action"], "set")
        self.assertEqual(self.local(plain), {"autoMemoryDirectory": os.path.join(self.sync, "memory")})

    # Item 3: the first sync, from ~/.claude/projects/<key>/memory, the key being the git root with each character but
    # a letter or digit made '-' (Claude Code 2.1.333).
    def files(self, root):
        out = {}
        for d, _dirs, names in os.walk(root):
            for n in names:
                with open(os.path.join(d, n), "rb") as f:
                    out[os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")] = f.read().decode("utf-8")
        return out

    def put_files(self, root, files):
        for name, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
            with open(os.path.join(root, name), "wb") as f:
                f.write(text.encode("utf-8"))

    def old_memory(self, clone):
        return os.path.join(self.work, ".claude", "projects", re.sub(r"[^a-zA-Z0-9]", "-", clone), "memory")

    def test_the_first_sync_copies_the_old_memory_without_overwriting_and_merges_the_index(self):
        clone = self.clone()
        old = {"MEMORY.md": "- [A](a.md) — a\n- [B](b.md) — b\n- [C](c.md) — c\n\n", "a.md": "same\r\n",
               "b.md": "mine\n", "c.md": "new\n"}
        self.put_files(self.old_memory(clone), old)
        shared = os.path.join(self.sync, "memory")
        self.put_files(shared, {"MEMORY.md": "# Memory\n- [A](a.md) — a\n- [B](b.md) — b\n", "a.md": "same\n",
                                "b.md": "theirs\n"})
        r = self.share(clone)
        self.assertEqual((r["Action"], sorted(r["Copied"]), r["Clashes"]), ("set", ["c.md"], ["b-DESK.md"]), r)
        # This PC's index line for the clashed b.md points at its clash copy (PR #146 review round 2).
        self.assertEqual(self.files(shared), {
            "MEMORY.md": "# Memory\n- [A](a.md) — a\n- [B](b.md) — b\n- [B](b-DESK.md) — b\n- [C](c.md) — c\n",
            "a.md": "same\n", "b.md": "theirs\n", "b-DESK.md": "mine\n", "c.md": "new\n"})
        self.assertEqual(self.files(self.old_memory(clone)), old)   # left in place
        with open(os.path.join(self.sync, "memory-clashes.txt"), encoding="utf-8") as f:
            self.assertEqual([l.split("\t")[:2] for l in f.read().splitlines()], [["b-DESK.md", "b.md"]])
        for lines in self.printed(r, clone):
            self.assertEqual([c for _, c in lines], [0, 0, 0, 228], lines)
            self.assertIn(os.path.join(clone, ".claude", "settings.local.json"), lines[0][0])
            self.assertIn("1 file(s)", lines[1][0])
            self.assertIn("2 line(s)", lines[2][0])
            self.assertIn("b-DESK.md", lines[3][0])
        # Once the key is set, the old folder is stale: a later run copies nothing from it.
        self.put_files(self.old_memory(clone), {"a.md": "edited after\n"})
        r = self.share(clone)
        self.assertEqual((r["Action"], r["Copied"], r["Clashes"]), ("", [], []))
        self.assertEqual(self.files(shared)["a.md"], "same\n")

    def test_an_index_copied_whole_points_at_this_pc_s_clash_copies(self):
        clone = self.clone()
        # A link may start ./ or carry a #part (PR #146 review round 3); bb.md is another file.
        self.put_files(self.old_memory(clone), {"MEMORY.md": "- [B](b.md) — mine\n- [B2](./b.md#why) — part\n"
                                                             "- [BB](bb.md) — other\n", "b.md": "mine\n", "bb.md": "bb\n"})
        shared = os.path.join(self.sync, "memory")
        self.put_files(shared, {"b.md": "theirs\n"})
        self.share(clone)
        self.assertEqual(self.files(shared), {
            "MEMORY.md": "- [B](b-DESK.md) — mine\n- [B2](./b-DESK.md#why) — part\n- [BB](bb.md) — other\n",
            "b.md": "theirs\n", "b-DESK.md": "mine\n", "bb.md": "bb\n"})

    def test_the_old_memory_is_found_by_the_git_root_whatever_folder_or_slash_is_given(self):
        # PR #146 review round 3: Claude Code keys by the git root, so a trailing separator or a folder inside the repo
        # gave a key with no memory, and the clone was repointed away from its real one.
        mono = self.clone("mono")
        self.git("init", "-q", mono)
        pkg = os.path.join(mono, "pkg")
        os.makedirs(pkg)
        self.put_files(self.old_memory(mono), {"m.md": "the monorepo's memory\n"})
        r = self.share(pkg + "\\")
        self.assertEqual((r["From"], r["Copied"]), (self.old_memory(mono), ["m.md"]), r)
        self.assertEqual(self.local(pkg), {"autoMemoryDirectory": os.path.join(self.sync, "memory")})
        plain = self.clone("plain")
        self.put_files(self.old_memory(plain), {"p.md": "plain\n"})
        r = self.share(plain + "\\")
        self.assertEqual((r["From"], r["Copied"]), (self.old_memory(plain), ["p.md"]), r)
        # No memory folder where the key points: the report says so, so a wrong key shows.
        empty = self.clone("empty")
        r = self.share(empty)
        [note] = [t for t, c in self.printed(r, empty)[0] if c == 228]
        self.assertIn(self.old_memory(empty), note)

    def test_a_clone_that_sets_its_own_memory_folder_syncs_from_it_and_its_file_is_backed_up(self):
        # PR #146 review: a set autoMemoryDirectory was overwritten with no copy from its folder and no backup.
        shared = os.path.join(self.sync, "memory")
        backup = os.path.join(self.work, ".claude", "backups", "claude-setup-1")
        body = ("Set-SharedMemory $in.clone (Join-Path (Get-SyncFolder $in.od) 'memory') $in.projects $in.pc "
                "-userMemoryDir $in.user -backup $in.backup -homeDir $in.home")
        own = os.path.join(self.work, "own")
        local = '{"autoMemoryDirectory": %s, "x": 1}' % json.dumps(own)
        clone = self.clone("mine", local=local)
        self.put_files(own, {"e.md": "own folder\n"})
        self.put_files(self.old_memory(clone), {"d.md": "the stale default\n"})
        args = {"clone": clone, "od": self.onedrive, "projects": os.path.join(self.work, ".claude", "projects"), "pc": "DESK",
                "user": os.path.join(self.work, "user-level"), "backup": backup, "home": self.work}
        r = self.run_fn(body, **args)
        self.assertEqual((r["Action"], r["From"], r["Copied"]), ("set", own, ["e.md"]), r)
        self.assertEqual(sorted(self.files(shared)), ["e.md"])
        [saved] = [p for p in self.files(backup)]
        self.assertEqual(self.files(backup)[saved], local)
        # No local key: the user-level one, a leading ~/ taken from the home folder as Claude Code takes it.
        self.put_files(os.path.join(self.work, "umem"), {"u.md": "user level\n"})
        r = self.run_fn(body, **dict(args, clone=self.clone("plain"), user="~/umem"))
        self.assertEqual((r["From"], r["Copied"]), (os.path.join(self.work, "umem"), ["u.md"]), r)
        # A value Claude Code ignores (not absolute) leaves the default folder.
        # A local value Claude Code ignores (not absolute) leaves the default folder, not the user-level one: the engine
        # takes the local value and drops it (PR #146 review round 2).
        quiet = self.clone("quiet", local='{"autoMemoryDirectory": "relative"}')
        r = self.run_fn(body, **dict(args, clone=quiet, user="~/umem"))
        self.assertEqual(r["From"], self.old_memory(quiet))

    def test_a_git_clone_that_does_not_ignore_the_file_gets_it_in_its_own_exclude(self):
        # PR #146 review: the ignore came only from Claude Code's global one, which another PC may not have.
        clone = self.clone("repo")
        self.git("init", "-q", clone)
        exclude = os.path.join(clone, ".git", "info", "exclude")
        r = self.share(clone)
        self.assertTrue(r["Excluded"], r)
        self.assertIn(".claude/settings.local.json", self.text(exclude).splitlines())
        self.assertEqual(self.git("-C", clone, "status", "--porcelain", "--untracked-files=all"), "")
        before = self.text(exclude)
        os.remove(os.path.join(clone, ".claude", "settings.local.json"))
        self.assertFalse(self.share(clone)["Excluded"])   # ignored now: written once
        self.assertEqual(self.text(exclude), before)
        ignored = self.clone("ignored")
        self.git("init", "-q", ignored)
        self.put_files(ignored, {".gitignore": ".claude/settings.local.json\n"})
        exclude = os.path.join(ignored, ".git", "info", "exclude")
        before = self.text(exclude)
        self.assertFalse(self.share(ignored)["Excluded"])
        self.assertEqual(self.text(exclude), before)
        self.assertFalse(self.share(self.clone("no-git"))["Excluded"])
        # A clone that tracks the file: an exclude line would do nothing, so the run warns (PR #146 review round 2).
        tracked = self.clone("tracked", local='{"x": 1}')
        self.git("init", "-q", tracked)
        self.git("-C", tracked, "add", ".claude/settings.local.json")
        self.git("-C", tracked, "commit", "-q", "-m", "local settings")
        before = snapshot(tracked)
        r = self.share(tracked)
        # The installer never edits a project's tracked file: nothing is written there (PR #146 review round 3).
        self.assertEqual((r["Action"], r["Excluded"], r["Tracked"], r["Copied"]), ("", False, True, []), r)
        self.assertEqual(snapshot(tracked), before)
        [warn] = [t for t, c in self.printed(r, tracked)[0] if c == 228]
        self.assertIn("tracks", warn)
        row = self.memory_row([tracked])
        self.assertEqual(row["Status"], "FAIL")
        self.assertIn("tracked in " + tracked, row["Actual"])
        lines = [l for l in self.printed(self.share(self.clone("again")), clone)[0]]
        self.assertFalse(any("exclude" in t for t, _ in lines), lines)

    def printed(self, r, clone):
        """What each of install.ps1's two report loops (the full run's and -Project's) prints for Set-SharedMemory's result
        r: the loop line itself, run with Write-Host and Write-Color recording one (text, colour) per call (review of
        PR #146: a report returned with a leading comma printed as one plain line)."""
        text = read("install.ps1")
        loops = re.findall(r"(?m)^\s*(foreach \(\$l in @\(Get-SharedMemoryReport \$mem (\$\w+)\)\) .*)$", text)
        self.assertEqual([v for _, v in loops], ["$projectClone", "$repoMain"])
        out = []
        for loop, var in loops:
            body = ("$script:seen = @(); function Write-Host($t) { $script:seen += ,@([string]$t, 0) }; "
                    "function Write-Color($t, $c) { $script:seen += ,@([string]$t, [int]$c) }; "
                    "$mem = $in.r; %s = $in.clone; %s; ,$script:seen" % (var, loop))
            out.append([tuple(x) for x in self.run_fn(body, r=r, clone=clone)])
        return out

    # Item 5: the rows.
    def memory_row(self, clones, od=None):
        return self.run_fn("$d = Get-SyncFolder $in.od; $m = ''; if ($d) { $m = Join-Path $d 'memory' }; "
                           "Get-SharedMemoryRow @($in.clones) $m", clones=clones, od=self.onedrive if od is None else od)

    def test_the_memory_row_wants_every_setup_clone_pointed_at_the_shared_folder(self):
        done, todo = self.clone("done"), self.clone("todo", local='{"x": 1}')
        for c in (done, todo):
            self.git("init", "-q", c)
            self.put_files(c, {".worktreeinclude": "# copied into new worktrees\n.claude/settings.local.json\n",
                               ".gitignore": ".claude/settings.local.json\n"})
        before = snapshot(self.work)
        self.assertEqual(self.share(todo, dry=True)["Action"], "")   # the check's dry run writes nothing
        self.assertEqual(snapshot(self.work), before)
        self.share(done)
        r = self.memory_row([done, todo])
        self.assertEqual((r["Name"], r["Expected"], r["Status"]),
                         ("Shared memory", "autoMemoryDirectory %s in each setup clone" % os.path.join(self.sync, "memory"), "FAIL"))
        self.assertEqual(r["Actual"], "not set in " + todo)
        self.share(todo)
        self.assertEqual((self.memory_row([done, todo])["Actual"], self.memory_row([done, todo])["Status"]), ("set in 2 clone(s)", "ok"))
        with open(os.path.join(todo, ".claude", "settings.local.json"), "w", encoding="utf-8") as f:
            f.write("{ not json")
        r = self.memory_row([done, todo])
        self.assertEqual(r["Status"], "FAIL")
        self.assertTrue(r["Actual"].startswith("unreadable in " + todo), r)
        r = self.memory_row([done], od="")
        self.assertEqual((r["Status"], r["Actual"]), ("kept", "no OneDrive (OneDrive is unset)"))

    def test_the_memory_row_names_a_clone_whose_worktrees_would_not_get_the_setting(self):
        # Claude Code 2.1.333: a session in a worktree reads only that worktree's settings.local.json, and copies a
        # gitignored file into the worktrees it makes only when the clone's .worktreeinclude lists it. The installer
        # never edits a project's tracked files, so the row says so and the project's lead adds the line.
        # The match is git's own, over .worktreeinclude's patterns alone (PR #146 review round 2): a broader pattern
        # counts, and a .gitignore that ignores the file does not.
        names = ("lacks", "listed", "other", "folder", "glob", "ignored")
        lacks, listed, other, folder, glob_, ignored = clones = [self.clone(n) for n in names]
        for c in clones:
            self.git("init", "-q", c)
            self.put_files(c, {".gitignore": ".claude/settings.local.json\n"})
        self.put_files(listed, {".worktreeinclude": "/.claude/settings.local.json\r\n"})
        self.put_files(other, {".worktreeinclude": "node_modules/\n"})
        self.put_files(folder, {".worktreeinclude": ".claude/\n"})
        self.put_files(glob_, {".worktreeinclude": "# local settings\n*.local.json\n"})
        self.put_files(ignored, {".worktreeinclude": ""})
        for c in clones:
            self.share(c)
        r = self.memory_row(clones)
        self.assertEqual(r["Status"], "kept", r)
        self.assertEqual(r["Actual"], "set in 6 clone(s); .worktreeinclude lacks .claude/settings.local.json in %s; %s; %s, "
                                      "so their worktrees keep their own memory" % (lacks, other, ignored))
        self.assertEqual(self.memory_row([listed, folder, glob_])["Status"], "ok")
        self.assertFalse(os.path.exists(os.path.join(lacks, ".worktreeinclude")))   # never written

    def conflict_row(self, od=None):
        return self.run_fn("$d = Get-SyncFolder $in.od; $m = ''; if ($d) { $m = Join-Path $d 'memory' }; "
                           "Get-MemoryConflictRow $m $in.pc", od=self.onedrive if od is None else od, pc="DESK")

    def test_the_conflict_row_reports_onedrive_s_copies_and_the_flagged_clashes_left(self):
        memory = os.path.join(self.sync, "memory")
        self.assertEqual(self.conflict_row(), {"Name": "Memory conflicts", "Expected": "none in " + self.sync,
                                               "Actual": "none", "Status": "ok"})   # no folder yet
        # A copy is <stem>-<PC><ext> beside its <stem><ext>, the PC being one known here: this one (DESK) or one
        # memory-clashes.txt names. Any other such name is a memory of its own, which deleting would destroy (PR #146
        # review round 2), and a stem may start with a hyphen.
        self.put_files(memory, {"a.md": "a", "a-DESK.md": "OneDrive's copy", "c.md": "c",
                                "c-DESKTOP-AB12.md": "the laptop's copy", "b-LAPTOP.md": "the laptop's clash",
                                "gone-LAPTOP.md": "x", "my-DESKTOP.md": "a topic of its own", "feedback.md": "f",
                                "feedback-tests.md": "a topic of its own", "-x.md": "x", "-x-desk.md": "a copy"})
        self.assertEqual(self.conflict_row()["Actual"], "memory\\-x-desk.md; memory\\a-DESK.md")
        with open(os.path.join(self.sync, "memory-clashes.txt"), "w", encoding="utf-8") as f:
            f.write("b-LAPTOP.md\tb.md\tLAPTOP\t2026-12-01T10:00:00\nresolved-LAPTOP.md\tresolved.md\tLAPTOP\t2026-12-01T10:00:00\n"
                    "z-DESKTOP-AB12.md\tz.md\tDESKTOP-AB12\t2026-12-01T10:00:00\n")
        r = self.conflict_row()
        self.assertEqual((r["Actual"], r["Status"]), (
            ("memory\\-x-desk.md; memory\\a-DESK.md; memory\\b-LAPTOP.md (clashed with b.md from LAPTOP); "
             "memory\\c-DESKTOP-AB12.md"), "kept"))
        # The folder itself: OneDrive's copies of keybindings.json and memory-clashes.txt, and nothing else there.
        self.put_files(self.sync, {"keybindings.json": "{}", "keybindings-LAPTOP.json": "{}",
                                   "memory-clashes-LAPTOP.txt": "", "notes.txt": "", "notes-LAPTOP.txt": ""})
        self.assertEqual(self.conflict_row()["Actual"].split("; ")[:3],
                         ["keybindings-LAPTOP.json", "memory-clashes-LAPTOP.txt", "memory\\-x-desk.md"])
        r = self.conflict_row(od="")
        self.assertEqual((r["Status"], r["Actual"]), ("kept", "no OneDrive (OneDrive is unset)"))

    # Item 4: ~/.claude/keybindings.json and <OneDrive>\Claude\keybindings.json, the newer winning at each install.
    def keys(self, local=None, shared=None, dry=False, od=None):
        """Writes each side given as (text, mtime), runs Sync-Keybindings, returns its result."""
        self.kb_local = os.path.join(self.work, ".claude", "keybindings.json")
        self.kb_shared = os.path.join(self.sync, "keybindings.json")
        self.kb_backup = os.path.join(self.work, ".claude", "backups", "claude-setup-1")
        for path, side in ((self.kb_local, local), (self.kb_shared, shared)):
            if side is not None:
                self.put_files(os.path.dirname(path), {os.path.basename(path): side[0]})
                os.utime(path, (side[1], side[1]))
        return self.run_fn("$d = Get-SyncFolder $in.od; $s = ''; if ($d) { $s = Join-Path $d 'keybindings.json' }; "
                           "Sync-Keybindings $in.local $s $in.backup -DryRun:([bool]$in.dry)",
                           od=self.onedrive if od is None else od, local=self.kb_local, backup=self.kb_backup, dry=dry)

    def text(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_the_newer_keybindings_win_and_the_overwritten_side_is_backed_up(self):
        r = self.keys(local=("old\n", 1_700_000_000), shared=("newer\n", 1_800_000_000))
        self.assertEqual((r["Action"], r["Row"]["Actual"], r["Row"]["Status"]), ("from OneDrive", "in step", "ok"))
        self.assertEqual(self.text(self.kb_local), "newer\n")
        self.assertEqual(self.text(os.path.join(self.kb_backup, "keybindings.json")), "old\n")
        self.assertEqual(self.keys()["Action"], "")   # in step now
        r = self.keys(local=("mine\n", 1_900_000_000))
        self.assertEqual(r["Action"], "to OneDrive")
        self.assertEqual(self.text(self.kb_shared), "mine\n")
        self.assertEqual(self.text(os.path.join(self.kb_backup, "onedrive", "keybindings.json")), "newer\n")
        # Step 1's backup of ~/.claude/keybindings.json, the PC's as the run found it, stays.
        self.keys(shared=("from the laptop\n", 2_000_000_000))
        self.assertEqual(self.text(os.path.join(self.kb_backup, "keybindings.json")), "old\n")

    def test_the_run_prints_one_line_for_the_keybindings_sync(self):
        body = "Get-KeybindingsSyncLine (Sync-Keybindings $in.local $in.shared $in.backup) $in.local $in.shared $in.backup"
        args = {"local": os.path.join(self.work, "kb.json"), "shared": os.path.join(self.sync, "keybindings.json"),
                "backup": os.path.join(self.work, "backup")}
        r = self.run_fn(body, **args)
        self.assertEqual((r["Text"], r["Color"]), ("    keybindings.json: neither has one", 244))
        self.put_files(self.sync, {"keybindings.json": "theirs\n"})
        r = self.run_fn(body, **args)
        self.assertEqual(r["Color"], 0)
        self.assertIn("OneDrive's is newer, copied to " + args["local"], r["Text"])

    def test_a_side_that_has_none_gets_the_other_s(self):
        self.assertEqual(self.keys(local=("mine\n", 1_700_000_000))["Action"], "to OneDrive")
        self.assertEqual(self.text(self.kb_shared), "mine\n")
        shutil.rmtree(os.path.join(self.work, ".claude"))
        self.assertEqual(self.keys()["Action"], "from OneDrive")
        self.assertEqual(self.text(self.kb_local), "mine\n")
        shutil.rmtree(self.onedrive)
        os.makedirs(self.onedrive)
        os.remove(self.kb_local)
        r = self.keys()
        self.assertEqual((r["Action"], r["Row"]["Actual"], r["Row"]["Status"]), ("", "neither has one", "ok"))

    def test_the_check_writes_nothing_and_a_gap_the_next_install_closes_reads_kept(self):
        self.keys(local=("old\n", 1_700_000_000), shared=("newer\n", 1_800_000_000), dry=True)
        before = snapshot(self.work)
        r = self.keys(dry=True)
        self.assertEqual(snapshot(self.work), before)
        self.assertEqual((r["Action"], r["Row"]["Actual"], r["Row"]["Status"]), ("", "OneDrive's is newer", "kept"))
        r = self.keys(od="")
        self.assertEqual((r["Action"], r["Row"]["Status"], r["Row"]["Actual"]), ("", "kept", "no OneDrive (OneDrive is unset)"))
        self.assertEqual(self.text(self.kb_local), "old\n")

    # Which clones are this setup's: this one, and each one a -Project run shared, recorded in the state file.
    def test_a_project_clone_is_recorded_once_and_the_pc_s_clones_are_this_one_and_the_recorded_ones(self):
        state = os.path.join(self.work, ".claude", "claude-setup-state.json")
        self.put_files(os.path.dirname(state), {"claude-setup-state.json": '{"repo": "C:\\\\r"}'})
        repo, proj, gone = self.clone("claude-setup"), self.clone("proj"), os.path.join(self.work, "dev", "gone")
        body = "foreach ($c in @($in.add)) { Add-SyncClone $in.state $c }; ,@(Get-SyncClones $in.state $in.repo)"
        got = self.run_fn(body, state=state, repo=repo, add=[proj, proj.upper() + "\\", gone, repo])
        self.assertEqual(got, [repo, proj])   # a recorded clone no longer on the PC is left out
        with open(state, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data, {"repo": "C:\\r", "sharedMemoryClones": [proj, gone, repo]})
        self.assertEqual(self.run_fn(body, state=os.path.join(self.work, "none.json"), repo=repo, add=[]), [repo])


per_engine(OneDriveSyncBase, globals())


class OneDriveSyncStaticTest(unittest.TestCase):
    """-Check writes nothing: the sync's writes run in the install block or behind -Project's own -not $Check, and the
    check rows call each function with -DryRun or read only."""

    def test_the_writes_are_outside_the_check_and_the_rows_are_dry(self):
        text = read("install.ps1").replace("\r\n", "\n")
        block = text[text.index(INSTALL_BLOCK):text.index("# 11. Verify")]
        self.assertIn("Write-Step 'OneDrive sync'", block)
        project = text[text.index("if ($Project) {"):text.index(INSTALL_BLOCK)]
        guard = project.index("if ($syncMemory -and -not $Check ")
        for call in ("Set-SharedMemory $projectClone", "Add-SyncClone $stateFile $projectClone"):
            self.assertGreater(project.index(call), guard, call)
        # PR #146 review round 2: a clone path that does not exist made and pinned the folder silently. The write is
        # inside the guard, and the row reads the folder dry.
        writes = [m.start() for m in re.finditer(r"Install-SyncFolder \$syncDir(?! -DryRun)", project)]
        self.assertEqual(len(writes), 1, writes)
        self.assertGreater(writes[0], guard)
        self.assertIn("$projectRows += (Install-SyncFolder $syncDir -DryRun).Row", project)
        tail = verify_tail()
        self.assertIn("(Install-SyncFolder $syncDir -DryRun).Row", tail)
        self.assertIn("(Sync-Keybindings $kbPath $syncKeys $backup -DryRun).Row", tail)
        self.assertNotIn("Set-SharedMemory", tail)
        self.assertNotIn("Add-SyncClone", tail)

    def test_the_keybindings_sync_comes_before_the_legacy_cleanup_and_sends_its_change_on(self):
        # PR #146 review: synced after step 5's cleanup, which rewrites the file, the local copy always looked newest.
        block = read("install.ps1").replace("\r\n", "\n")
        block = block[block.index(INSTALL_BLOCK):block.index("# 11. Verify")]
        syncs = [m.start() for m in re.finditer(r"= Sync-Keybindings \$kbPath \$syncKeys \$backup\n", block)]
        self.assertEqual(len(syncs), 2, syncs)
        cleanup = block.index("$done = Remove-VisualKeybinding $kb")
        self.assertLess(syncs[0], cleanup)
        self.assertGreater(syncs[1], cleanup)
        resync = block[cleanup:syncs[1]]
        self.assertIn("$done.Count -gt 0", resync)   # only when the cleanup changed the file

    def test_both_runs_sync_from_where_the_clone_keeps_its_memory_now_and_back_up_its_file(self):
        text = read("install.ps1").replace("\r\n", "\n")
        calls = re.findall(r"(?m)^\s*\$mem = Set-SharedMemory (.*)$", text)
        self.assertEqual(calls, ["$projectClone $syncMemory $projectsDir $env:COMPUTERNAME -userMemoryDir $userMemory -backup $backup",
                                 "$repoMain $syncMemory $projectsDir $env:COMPUTERNAME -userMemoryDir $userMemory -backup $backup"])
        self.assertIn("$userMemory = ", text[:text.index("if ($Project) {")])

    def test_this_repo_s_worktrees_get_the_shared_memory_setting(self):
        # Claude Code copies a gitignored file listed in .worktreeinclude into each worktree it makes (2.1.333).
        self.assertIn(".claude/settings.local.json", read(".worktreeinclude").splitlines())

    def test_the_code_s_step_labels_are_the_help_s_numbers(self):
        # PR #146 review round 2: the help put the sync under 4 and the keybinding removal under 5, the code under 3b
        # and 4. One numbering: the help's 1 to 11 (13 until #324 took the status bar check, 12 until #336 took the mod
        # folder check), and the code's labels under them.
        text = read("install.ps1").replace("\r\n", "\n")
        helps = re.findall(r"(?m)^ {1,2}(\d+)\. (\w+)", text[:text.index(".PARAMETER")])
        self.assertEqual([int(n) for n, _ in helps], list(range(1, 12)))
        labels = re.findall(r"(?m)^ {0,2}# (\d+[a-z]?)\. ", text[text.index(INSTALL_BLOCK):])
        # 6b, the no-Nerd-Font switch, went with #337; 10e, the mod from its marketplace, came with #336 and went with
        # #418, which left 6 a step that says there is none, so the numbers stay.
        # 4d, the language-server recommendation in ~/.claude.json, came with #494.
        self.assertEqual(labels, ["1", "2", "3", "3b", "3c", "3d", "4", "4b", "4c", "4d", "5", "6", "7", "8", "9", "10",
                                  "10b", "10c", "10d", "11"])
        block = text[text.index(INSTALL_BLOCK):]
        for label, words in (("2", "No reset step"), ("4", "Merge settings.json"), ("4b", "The OneDrive sync"), ("4c", "The designer"),
                             ("4d", "The language-server plugin recommendation"), ("5", "The visual setup"),
                             ("6", "No font step"), ("11", "Verify")):
            self.assertIn("# %s. %s" % (label, words), block)
        help4 = text[text.index("\n  4. "):text.index("\n  5. ")]
        help5 = text[text.index("\n  5. "):text.index("\n  6. ")]
        self.assertIn("OneDrive", help4)
        self.assertIn("retired visual setup", help5)
        self.assertNotRegex(text, r"step (3b|4i|4d1?)\b|\(4d1\)")

    def test_project_json_writes_nothing_but_the_document(self):
        # PR #146 review round 2: -Project -Json (no -Check) printed the sync's plain lines ahead of the JSON.
        project = read("install.ps1").replace("\r\n", "\n")
        project = project[project.index("if ($Project) {"):project.index(INSTALL_BLOCK)]
        bare = [l for l in project.splitlines() if "Write-Host" in l and "-not $quiet" not in l]
        self.assertEqual(bare, [])

    def test_a_project_clone_is_recorded_before_its_memory_is_shared(self):
        # PR #146 review: recorded after Set-SharedMemory in one try, a failure there left the clone off the PC's -Check.
        project = read("install.ps1").replace("\r\n", "\n")
        project = project[project.index("if ($Project) {"):project.index(INSTALL_BLOCK)]
        self.assertLess(project.index("Add-SyncClone $stateFile $projectClone"), project.index("Set-SharedMemory $projectClone"))
        # Before the folder's write too, as the manual says (PR #146 review round 3), and recorded without a trailing
        # separator (-Project C:\dev\proj\).
        write = re.search(r"Install-SyncFolder \$syncDir(?! -DryRun)", project).start()
        self.assertLess(project.index("Add-SyncClone $stateFile $projectClone"), write)
        self.assertIn("$projectClone = (Get-MainCheckout $projectDir).TrimEnd('\\', '/')", project)


def verify_tail():
    """install.ps1's checks: everything after the install block, which -Check runs alone."""
    text = read("install.ps1")
    return text[text.index("# 11. Verify"):]


class NewPcStaticTest(unittest.TestCase):
    def test_the_installed_settings_are_read_by_their_keys_exact_case(self):
        # PR #172 round 1: keys that differ only in case share one property holding the last, so a case-insensitive
        # read can take a key Claude Code never reads (StatusLine for statusLine). The script's reads of the installed
        # settings go through Get-ExactProperty.
        text = read("install.ps1")
        for name in ("installed", "userSettings"):
            with self.subTest(name=name):
                self.assertEqual(re.findall(r"\$%s\.PSObject\.Properties\[[^\]]*\]" % name, text), [])
                self.assertEqual(re.findall(r"\$%s\.(?!PSObject)\w+" % name, text), [])
        # statusLine goes through its row function (Get-StatusLineRow), which reads it so; no row reads the theme (#418).
        for line in ("$userMemoryProp = Get-ExactProperty $userSettings 'autoMemoryDirectory'",
                     "$slRow = Get-StatusLineRow $installed"):
            self.assertTrue(line in text, line)

    def test_the_install_reads_and_writes_settings_json_with_every_key(self):
        # PR #172 round 1: ConvertFrom-Json throws on keys that differ only in case, which -Check reads as fine.
        text = read("install.ps1")
        self.assertEqual(re.findall(r"Read-Utf8 \$settingsPath \| ConvertFrom-Json", text), [])
        reads = re.findall(r"ConvertFrom-JsonExact \(Read-Utf8 \$settingsPath\)", text)
        self.assertEqual(len(reads), 2)   # step 5's and Clear-RetiredModSettings' (step 7)
        # PR #172 round 2: the merge's read refuses keys that differ only in case; the later reads get its output.
        self.assertIn("$current = Read-SettingsForMerge $settingsPath\n", text.replace("\r\n", "\n"))
        writes = re.findall(r"Write-Utf8NoBom \$settingsPath (.*)", text)
        self.assertEqual(writes, ['((ConvertTo-SettingsJson $settings) + "`n")', '((ConvertTo-SettingsJson $current) + "`n")',
                                  '((ConvertTo-SettingsJson $cur) + "`n")'])

    def test_the_checks_read_the_settings_once_and_never_unguarded(self):
        # Before the first install there is no ~/.claude/settings.json: a raw read would print .NET exceptions (#92).
        tail = verify_tail()
        self.assertNotIn("Read-Utf8 $settingsPath", tail)
        self.assertEqual(re.findall(r"(?m)^\$\w+ = Read-InstalledSettings (.*)$", tail), ["$settingsPath"])
        row = [l for l in tail.splitlines() if l.startswith("Add-SameRow 'Claude Code settings' ")]
        self.assertEqual(len(row), 1)
        self.assertIn("-eq 'ok'", row[0])

    def test_the_merge_touches_no_status_line(self):
        # Step 5 takes our own status line out after the merge (ModBarInstallStaticTest pins where).
        text = read("install.ps1")
        block = text[text.index(INSTALL_BLOCK):text.index("# 11. Verify")]
        merge = block[block.index("Write-Step 'Merging settings.json'"):block.index("Write-Step 'Removing the retired visual setup")]
        self.assertNotIn("statusLine", merge)

    def test_another_apps_status_line_is_neither_run_nor_failed(self):
        # #209: the row reads kept with the command; nothing runs a status line any more (#324). The install names
        # the kept command at step 5, from the file it leaves.
        tail = verify_tail()
        rows = [l for l in tail.splitlines() if l.startswith("Add-SameRow 'Status line command' ")]
        self.assertEqual(rows, ["Add-SameRow 'Status line command' $slRow.Expected $slRow.Actual $slRow.Ok $slRow.Kept"])
        self.assertNotIn("statusLine", tail[:tail.index("Write-Step 'Same experience'")])
        text = read("install.ps1").replace("\r\n", "\n")
        block = text[text.index(INSTALL_BLOCK):text.index("# 11. Verify")]
        step = block[block.index("# 5. "):block.index("# 6. No font step")]
        self.assertIn("$barNote = Get-StatusLineNote $cur\n", step)
        self.assertIn('if ($barNote) { Write-Color "    $barNote" 228 }', step)
        self.assertEqual(block.count("Get-StatusLineNote"), 1)

    def test_the_version_row_checks_where_claude_resolves(self):
        # #470: the floor is the newest engine fact the setup leans on, skill overrides key by key (2.1.346), past
        # 2.1.332's onFailure: block, worktree.baseRef, omitClaudeMd and the gate reading Monitor.
        tail = verify_tail()
        self.assertIn("$claudeVersionRow = Get-ClaudeVersionRow $claudeVersionText $claudePath $HOME '2.1.346'", tail)
        rows = [l for l in tail.splitlines() if l.startswith("Add-SameRow 'Claude Code version' ")]
        self.assertEqual(rows, ["Add-SameRow 'Claude Code version' $claudeVersionRow.Expected $claudeVersionRow.Actual $claudeVersionRow.Ok"])

    def test_the_python_row_reads_python_on_path(self):
        tail = verify_tail()
        self.assertIn("$pythonRow = Get-PythonVersionRow (& python --version 2>&1 | Out-String)", tail)
        rows = [l for l in tail.splitlines() if l.startswith("Add-SameRow 'Python version' ")]
        self.assertEqual(rows, ["Add-SameRow 'Python version' $pythonRow.Expected $pythonRow.Actual $pythonRow.Ok"])

    def test_the_window_row_reads_the_installed_settings_and_the_shells_variable(self):
        tail = verify_tail()
        self.assertIn("$windowRow = Get-AutoCompactRow $installed $template ([string]$env:CLAUDE_CODE_AUTO_COMPACT_WINDOW)", tail)
        rows = [l for l in tail.splitlines() if l.startswith("Add-SameRow 'Auto-compact window' ")]
        self.assertEqual(rows, ["Add-SameRow 'Auto-compact window' $windowRow.Expected $windowRow.Actual $windowRow.Ok"])
