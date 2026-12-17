#Requires -Version 5.1
<#
.SYNOPSIS
  Applies this repo's Claude Code config to the current machine. Safe to re-run.

.DESCRIPTION
  Every run but -Check runs whole under the lead plugin's machine-wide lock (plugins/lead/scripts/machine_lock.py): it
  runs itself again under the lock, in the same engine with the same parameters, and exits with that run's code, so a
  second install, or a lead's merge to main, waits its turn. A run already under the lock goes straight on.
  1. Backs up ~/.claude/{CLAUDE.md,settings.json,statusbar.py,statusline.py,keybindings.json,claude-setup-state.json,agents/}
     and ~/.claude.json to ~/.claude/backups/claude-setup-<stamp>/
  2. Once per PC (the `cleanSlate` key in ~/.claude/claude-setup-state.json), resets the PC to a clean slate: uninstalls
     every user-scope plugin but Matt Pocock's (project and local scope ones are listed with the command to run in
     their project, but Matt Pocock's, which step 10 uninstalls), removes
     every plugin marketplace but claude-plugins-official, deletes ~/.claude/agents/*, ~/.claude/CLAUDE.md, the
     underwater-photoshop, find-skills and codex skill folders and ~/.claude/photo-edit, removes the Kotlin language
     server (%LOCALAPPDATA%\Programs\kotlin-lsp and its user Path entry), drops claudeInChromeDefaultEnabled and every
     project's disabledMcpServers from ~/.claude.json (clean_slate.py), and writes ~/.claude/settings.json fresh from
     the template. The key is written only when nothing failed
  3. Copies skills/ (each folder with a SKILL.md) and the lead plugin's pre-merge-review, and
     the saved workflows (workflows/*.js, into ~/.claude/workflows/, where a
     workflow the user added stays) into ~/.claude, deletes the retired skill folders ~/.claude/skills/app-icon, the
     five designer-* ones and setup-check (copied into the backup folder's skills\ first) and the retired agent files
     ~/.claude/agents/designer.md and design-critic.md (copied into its agents\ first), copies main's plugins/lead and
     plugins/designer to ~/.claude/claude-setup-plugins\<name>, the copies the launchers load (a file the plugin no
     longer has goes; no __pycache__), writes global/CLAUDE.md as ~/.claude/CLAUDE.md when that
     is missing or differs (after step 2, which deletes the old one once per PC), and clones Doofess/agent-wiki to
     C:\dev\agent-wiki, whatever folder this clone is in, when it is missing or fast-forwards it when it is clean and
     behind, through git with gh's credentials. A wiki with local changes or unpushed commits is reported and left as it is.
     This clone, when it has no user.name or user.email in any config, gets them in its own .git/config from the
     GitHub account gh is signed in to (the name, else the login, and <id>+<login>@users.noreply.github.com), and a
     wiki clone with none gets this clone's, in its own .git/config
  4. Merges settings.json keys into the existing file (env and skillOverrides per key, modelSettings per model and key;
     machine-local keys survive, theme and statusLine among them: the template holds neither). The skill overrides it wrote are recorded in the state file (`skillOverrides`), and
     one the template later drops is removed while the machine still holds the recorded value. Then, with OneDrive on
     the PC ($env:OneDrive), makes and pins <OneDrive>\Claude (attrib -U +P /S /D), shares this clone's auto-memory through
     <OneDrive>\Claude\memory (its memory so far copied in without overwriting, from where Claude Code keeps it now,
     then autoMemoryDirectory in its .claude/settings.local.json, the old file backed up and listed in .git/info/exclude
     when git does not ignore it; never at user level) and keeps ~/.claude/keybindings.json in step with
     <OneDrive>\Claude\keybindings.json, the newer winning and the overwritten side backed up; step 5's change to the
     file is sent on after it. Then installs the designer: ~/.claude/designer-settings.json (effortLevel high, the designer plugins on), the `designer` command (designer.cmd for cmd and both
     PowerShells, designer for Git Bash, each running claude --agent designer:designer --settings <that file>
     --plugin-dir <step 3's designer plugin copy> with the arguments typed after it, or with /designer:loop when none
     were typed) in %LOCALAPPDATA%\designer-tools\bin, put on the user Path, and the taste-notes folder
     <OneDrive>\Claude\designer. Beside designer goes the `lead` command (lead.cmd, and lead for Git Bash): from the
     repo's top level, never a worktree, it finds the one .claude/<name>-settings.json with .claude/agents/<name>.md
     and runs claude --agent <name> --settings <that file> [--plugin-dir .claude\plugin when there] --plugin-dir
     <step 3's lead plugin copy> --name <name>-lead-<a first word @x's x, else 4 random hex> with the other arguments
     typed after it; none, several, a missing agent file, a worktree, a typed --agent, --settings, --plugin-dir, --name
     or -n, or an @ name of anything but lowercase letters, digits and hyphens stops it with one line
  5. Removes the retired visual setup (custom theme, status line, readable-session mod, keybinding, Windows Terminal
     Readable scheme) from the machine, then the retired status bar: our statusLine (statusbar.py, --labels or not),
     ~/.claude/statusbar.py and ~/.claude/statusbar-overflow (both in step 1's backup). Another app's status line stays
     and is named; while its command calls ~/.claude/statusbar.py, that file stays too, and the output says so. A delete
     Windows refuses (a file in use) is a warning naming the path, the install goes on and the next run deletes it
  6. Installs a Nerd Font through winget when the machine has none, and sets terminal/profile.json's font (face and
     cellHeight) as the Windows Terminal default font whenever it differs, and drops a font face or cellHeight set
     on any profile, so every profile looks the same. No colour scheme is set: every profile keeps its own
  7. Clears the mod settings earlier installs wrote: the retired themes become Claude Code's own,
     custom:session-cards:clear and the older custom:clear dark and custom:session-cards:clear-light light, recorded
     in the state file (`replacedTheme`; any other theme stays), SESSION_CARDS_NO_NERD_FONT leaves the settings env,
     and ~/.claude/themes/clear.json is deleted (into step 1's backup's themes\). Full installs only, after the step 4
     merge
  8. Sets the Windows Terminal start folder, adds a profile block that leaves System32 for C:\dev to both the PowerShell 7
     and the Windows PowerShell 5.1 profile, and sets the 5.1 execution policy to RemoteSigned for this user when it is
     stricter and no group policy pins it
  9. Installs PowerShell 7 through winget when `pwsh` is missing, makes it the Windows Terminal default profile (when
     its profile is there or PowerShell 7 is installed) and adds a Git Bash profile unless one, or Git for Windows'
     own Windows Terminal fragment, already exists
 10. Sets VS Code's integrated terminal (and VS Code Insiders' when installed) from terminal/vscode.json in the user
     settings.json: the Nerd Font and a minimum contrast ratio of 1, and takes back Campbell's terminal colours earlier
     installs set (terminal/vscode-retired.json), each only while it still holds that value; every other key stays, then
     installs the linters the builders' check hooks run when missing: ruff (winget) and package.json's Biome (npm ci,
     in the main checkout when this clone is a worktree), then each of the designer's tools that is missing: Python
     3.13 (winget, off PATH), rembg under it (pip), Playwright with Chromium in %LOCALAPPDATA%\designer-tools (npm),
     resvg, ImageMagick 7, Inkscape and pastel (winget; the ImageMagick and Inkscape installers are machine-wide, so
     Windows asks for permission; an ImageMagick 7 already there is upgraded in place), svgo (npm) and the vtracer CLI (its pinned release zip, into
     %LOCALAPPDATA%\designer-tools\bin, added to the user Path); never Photoshop. Then installs Matt Pocock's plugin
     (mattpocock-skills@claude-plugins-official) at user scope when it is missing there, adding the
     claude-plugins-official marketplace first when it is missing, turns it on there (claude plugin enable --scope
     user) when it is off, and uninstalls each install of it at project scope, putting back the clone's
     .claude/settings.json the uninstall rewrites. Then, on every run and after step 2, the designer plugins: a
     checkout of logo-design-skill's repo at the commit read (e9eaddc) in %LOCALAPPDATA%\designer-tools, added as the
     logo-design-skill marketplace (one known from anywhere else is removed first), then logo-design and
     frontend-design installed at user scope and turned off there. Then the mod, better-tui@rotemgrinhut, as any user
     gets it: installed at user scope from this repo's marketplace on GitHub (Doofess/claude-setup, added first when
     Claude Code lacks the rotemgrinhut marketplace) when it is missing, else that marketplace refreshed and the plugin
     updated (`claude plugin update`, which moves it only to a new version), and turned on there when it is off. Step 4
     takes the clone's mod folder, each worktree's and an older clone's out of env.CLAUDE_CODE_PLUGIN_DIRS, where a
     folder of the same plugin name would win over the installed copy; the PC's other entries stay
 11. Prints the `Same experience` table (font, the settings file, Claude Code theme (any but a missing custom one or
     a retired one, custom:clear included), status line (none of ours; another app's reads kept), Opus
     5.5's auto-compact window, tool versions and the native Claude Code install, the global rules file,
     the saved workflows, the agent-wiki clone, this clone's and the wiki's commit identities, the pre-merge gate
     script, no retired skill folder or agent file, the two plugin copies, ruff, Biome, Matt Pocock's plugin and
     better-tui each installed and on at user scope, the designer's tools and the newest Photoshop ProgID, the designer's
     settings file, launcher, the file each shell (Windows PowerShell, PowerShell 7, Git Bash, cmd) runs for
     `designer`, the lead launcher and the file each shell runs for `lead`, the taste-notes folder and the designer
     plugins, and the OneDrive sync's folder, shared memory, keybindings and memory
     conflicts) and fails when a row is FAIL

.PARAMETER SkipFont
  Do not install a Nerd Font or touch the Windows Terminal font (the font rows of the check read `kept`).

.PARAMETER KeepFont
  Keep the machine's own Windows Terminal and VS Code terminal font instead of terminal/profile.json's (its check rows read `kept`).

.PARAMETER KeepScheme
  Retired with #324: no colour scheme is set any more, so it does nothing. Still taken, so an older command line runs.

.PARAMETER Check
  Run only the checks (`Same experience`): nothing is backed up, copied, merged,
  cloned, fetched or installed, and no file changes; it takes no machine-wide lock. Exits 1 when a check fails. A wiki that is only behind its remote
  reads `kept`, since the next full run fast-forwards it.

.PARAMETER Json
  With -Check, print one JSON document {rows: [{name, expected, actual, status}], failures: [...]} to stdout and
  nothing else.

.PARAMETER Project
  A clone of any project (a path). Does only that clone's plugin step, none of the PC's: each plugin its tracked
  .claude/settings.json enables (true in enabledPlugins) and `claude plugin list --json` does not show installed at
  project scope for that clone is installed at project scope from it, its marketplace added first when Claude Code's
  marketplaces lack it (from the clone's extraKnownMarketplaces, its pinned ref as source#ref, or
  anthropics/claude-plugins-official for that marketplace), and the settings file's bytes put back after the install
  rewrites it. Then one row per enabled plugin, a FAIL when its marketplace is known here from another source than
  extraKnownMarketplaces gives, or without a pin it gives (the add cannot take a sub-path or sparsePaths).
  A project with a lead agent (.claude/<name>-settings.json and .claude/agents/<name>.md) has its lead settings file
  read too: each marketplace plugin it turns on is installed at user scope, from no clone, and turned off there on
  every run that finds it on (the lead file turns it on for the lead's sessions), its row a FAIL while it stays on;
  one the user had on at user scope before -Project installed it is theirs and stays on. The `Lead settings` row fails
  a file that is not JSON or sets advisorModel, autoMemoryDirectory or env.CLAUDE_CODE_PLUGIN_DIRS. The tracked
  .claude/settings.json's plugins are still installed at project scope, as above, and one both files turn on only
  that way. The lead file's plugins are recorded under leadPlugins in the state file, for /setup:setup-check. Several
  such files, or one without its agent file, fail that row and install none of a lead file's plugins; the tracked
  file's still are. Matt Pocock's plugin, on at user scope from the
  PC's own run, is never installed by -Project, whichever file names it.
  It first makes step 1's backup, since adding a marketplace and installing rewrite the plugin records.
  It then shares the clone's auto-memory through <OneDrive>\Claude as step 4 does for this clone, records the clone
  in the state file (sharedMemoryClones) so the PC's -Check covers it, and adds the OneDrive folder and Shared memory rows.
  Run it once per PC in every clone that enables a plugin or shares its memory. With -Check it backs up and installs
  nothing and prints only the rows.

#>
[CmdletBinding()]
param([switch]$SkipFont, [switch]$KeepFont, [switch]$KeepScheme, [switch]$Check, [switch]$Json, [string]$Project)

$ErrorActionPreference = 'Stop'
$repo = $PSScriptRoot
$claudeDir = Join-Path $HOME '.claude'
$settingsPath = Join-Path $claudeDir 'settings.json'
$stateFile = Join-Path $claudeDir 'claude-setup-state.json'
$claudeJson = Join-Path $HOME '.claude.json'
$rulesSource = Join-Path $repo 'global\CLAUDE.md'   # the one user-level rules file
$rulesPath = Join-Path $claudeDir 'CLAUDE.md'
$workflowsSource = Join-Path $repo 'workflows'   # the saved workflows, one *.js each
$workflowsDir = Join-Path $claudeDir 'workflows'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backup = Join-Path $claudeDir "backups\claude-setup-$stamp"
$failures = @()
$quiet = [bool]$Json   # -Json: stdout carries the JSON document only, so nothing else is written to the host

# Output colours come from the repo's two palettes, orange and grey (xterm-256 indices):
# 208 orange for steps, 223 peach for success, 228 yellow for warnings, 203 red for failures, 244 grey.
# The 16 Write-Host console colours have no orange, so these are ANSI escapes ([char]27: `e needs PS 6+).
function Write-Color($msg, [int]$color) { if ($quiet) { return }; Write-Host "$([char]27)[38;5;${color}m$msg$([char]27)[0m" }
function Write-Step($msg) { Write-Color "==> $msg" 208 }
# Windows PowerShell 5.1's Get-Content reads a BOM-less file in the ANSI code page (1252 on most PCs), which garbles
# any non-ASCII value in the JSON this script writes back, so every read names UTF-8.
function Read-Utf8($path) { [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8) }
function Write-Utf8NoBom($path, $text) {
  [IO.File]::WriteAllText($path, $text, [Text.UTF8Encoding]::new($false))
}

function Set-StateRepo([string]$statePath, [string]$repoDir, [string[]]$flags = @()) {
  # Records the clone and the keep flags this install ran with (-KeepFont, -SkipFont; /setup:setup-check and
  # shell_matrix.py read them so a check or repair respects them) in the state file. Keeps every other key; writes
  # only on change. `flags` is always written as a JSON array, [] when empty.
  $state = $null
  if (Test-Path $statePath) { $state = Read-Utf8 $statePath | ConvertFrom-Json }
  if ($null -eq $state) { $state = [pscustomobject]@{} }
  $flagList = [string[]]@($flags | Where-Object { $_ })
  $same = $state.PSObject.Properties['repo'] -and $state.repo -ceq $repoDir -and $state.PSObject.Properties['flags'] -and ((@($state.flags) -join ' ') -ceq ($flagList -join ' '))
  if ($same) { return }
  $state | Add-Member -NotePropertyName repo -NotePropertyValue $repoDir -Force
  $state | Add-Member -NotePropertyName flags -NotePropertyValue $flagList -Force
  Write-Utf8NoBom $statePath (($state | ConvertTo-Json -Depth 20) + "`n")
}

# ---- settings.json merge helpers (pure functions on parsed JSON, so they can be tested without a machine) ----
function Test-IsObject($v) { $v -is [System.Management.Automation.PSCustomObject] }
function Test-IsArray($v) { $v -is [System.Array] }

# Recursive merge for keys whose machine-local entries must survive (permissions): objects merge per key,
# arrays are unioned (existing entries first, then new repo entries), any other value is taken from the repo.
function Merge-Json($existing, $incoming) {
  if ((Test-IsObject $existing) -and (Test-IsObject $incoming)) {
    foreach ($p in $incoming.PSObject.Properties) {
      $cur = $existing.PSObject.Properties[$p.Name]
      if ($cur) { $val = Merge-Json $cur.Value $p.Value } else { $val = $p.Value }
      $existing | Add-Member -NotePropertyName $p.Name -NotePropertyValue $val -Force
    }
    return $existing
  }
  if ((Test-IsArray $existing) -and (Test-IsArray $incoming)) {
    $list = [System.Collections.ArrayList]::new()
    $seen = @{}
    foreach ($item in (@($existing) + @($incoming))) {
      $k = ConvertTo-Json -InputObject $item -Compress -Depth 20
      if (-not $seen.ContainsKey($k)) { $seen[$k] = $true; [void]$list.Add($item) }
    }
    return , $list.ToArray()
  }
  if (Test-IsArray $incoming) { return , $incoming }
  return $incoming
}

# A folder path as a key: slash style, trailing slash and case ignored.
function Format-DirKey([string]$d) { ($d.Trim() -replace '\\', '/').TrimEnd('/').ToLowerInvariant() }

# The clone's mod folders out of env.CLAUDE_CODE_PLUGIN_DIRS (';'-separated), #336 (spec #334): the template put this
# clone's there until the mod came from its marketplace, as better-tui@rotemgrinhut, and a folder of the same plugin name
# in the variable would win over that installed copy (2.1.347). An entry goes when it is a folder in a mods folder inside
# $repoDir's main checkout (Get-MainCheckout): the clone's own, or a worktree's under it, one removed since included;
# compared ignoring slash style, trailing slash and case (Test-UnderFolder). So does, anywhere (an older clone's, its
# worktrees'), a folder in a mods folder named as the mod was before it became better-tui ($retired, the whole name in
# any case; the coordinator's ruling of 2026-12-16: nothing loads the mod from a folder any more). It is the retired
# name, data for this step, not the mod's folder now: a rename of that folder leaves it as it is. The PC's other entries
# stay, in their order, and the variable goes when none is left. Changes $settings; returns each entry removed, as it was
# written.
function Remove-ClonePluginDirs($settings, [string]$repoDir, [scriptblock]$git = { & git @args }) {
  $retired = 'session-cards'
  $envProp = $settings.PSObject.Properties['env']
  if (-not $envProp -or -not ($envProp.Value -is [System.Management.Automation.PSCustomObject])) { return @() }
  $pd = $envProp.Value.PSObject.Properties['CLAUDE_CODE_PLUGIN_DIRS']
  if (-not $pd) { return @() }
  $main = Get-MainCheckout $repoDir $git
  $keep = @(); $gone = @()
  foreach ($d in ([string]$pd.Value).Split(';')) {
    $e = $d.Trim()
    if (-not $e) { continue }
    $parts = @(($e -replace '/', '\').Split('\') | Where-Object { $_ })
    $inMods = $parts.Count -ge 2 -and $parts[-2] -ieq 'mods'
    if ($inMods -and ($parts[-1] -ieq $retired -or (Test-UnderFolder $e $main))) { $gone += $e } else { $keep += $e }
  }
  if (-not $gone.Count) { return @() }
  if ($keep.Count) { $envProp.Value | Add-Member -NotePropertyName $pd.Name -NotePropertyValue ($keep -join ';') -Force }
  else { $envProp.Value.PSObject.Properties.Remove($pd.Name) }
  return $gone
}

# Merges the repo's settings.json (template) into the machine's (current). Keys:
#   env             per variable (repo wins)
#   skillOverrides  per skill (repo wins), so a machine's own overrides survive; one the template drops is taken back
#                   by Remove-DroppedSkillOverrides, from the record Save-SkillOverrides keeps
#   permissions     arrays unioned, scalars repo
#   modelSettings   per model and per key (repo wins): other models and the keys the template doesn't set survive;
#                   a key it sets (claude-opus-5-5's autoCompactWindow) is put back on every install
#   everything else replaced wholesale by the repo's value
# A key the template does not hold stays as the PC has it. theme and statusLine left the template with #324: step 5
# takes our own status line out (Remove-RetiredStatusBar, another app's stays, #209). Step 7 moves only the retired
# themes (the mod's two retired plugin themes and the older custom:clear) to dark and light, and takes out the retired SESSION_CARDS_NO_NERD_FONT env
# variable, which no template held (Clear-RetiredModSettings, #337). env.CLAUDE_CODE_PLUGIN_DIRS left it with #336:
# step 4 takes the mod's folders out of the PC's (Remove-ClonePluginDirs), and step 10e installs the mod from its
# marketplace.
# "<repo>" in a template string value stands for this clone's path (forward slashes).
function Merge-ClaudeSettings($current, $template, [string]$repoDir) {
  $repoFwd = $repoDir -replace '\\', '/'
  foreach ($prop in $template.PSObject.Properties) {
    $existing = $current.PSObject.Properties[$prop.Name]
    $hasObj = $existing -and (Test-IsObject $existing.Value)
    if ($prop.Name -eq 'env') {
      $ours = [pscustomobject]@{}   # a copy, so the template object is not changed
      foreach ($v in $prop.Value.PSObject.Properties) {
        $val = $v.Value
        if ($val -is [string]) { $val = $val.Replace('<repo>', $repoFwd) }
        $ours | Add-Member -NotePropertyName $v.Name -NotePropertyValue $val
      }
      if (-not $hasObj) {
        $current | Add-Member -NotePropertyName 'env' -NotePropertyValue $ours -Force
      } else {
        foreach ($v in $ours.PSObject.Properties) {
          $val = $v.Value
          $existing.Value | Add-Member -NotePropertyName $v.Name -NotePropertyValue $val -Force
        }
      }
    } elseif ($prop.Name -eq 'skillOverrides' -and (Test-IsObject $prop.Value)) {
      $target = if ($hasObj) { $existing.Value } else { [pscustomobject]@{} }   # never the template's own object
      foreach ($v in $prop.Value.PSObject.Properties) { $target | Add-Member -NotePropertyName $v.Name -NotePropertyValue $v.Value -Force }
      $current | Add-Member -NotePropertyName 'skillOverrides' -NotePropertyValue $target -Force
    } elseif ($prop.Name -eq 'modelSettings' -and $hasObj -and (Test-IsObject $prop.Value)) {
      # A copy of the template's, so its objects never end up in $current; Merge-Json then goes model by model and key
      # by key: other models and the keys the template doesn't set stay, and the template's own keys win.
      $ours = $prop.Value | ConvertTo-Json -Depth 20 | ConvertFrom-Json
      $current | Add-Member -NotePropertyName 'modelSettings' -NotePropertyValue (Merge-Json $existing.Value $ours) -Force
    } elseif ($prop.Name -eq 'permissions' -and $hasObj) {
      $merged = Merge-Json $existing.Value $prop.Value
      $current | Add-Member -NotePropertyName 'permissions' -NotePropertyValue $merged -Force
    } else {
      $current | Add-Member -NotePropertyName $prop.Name -NotePropertyValue $prop.Value -Force
    }
  }
  return $current
}

# skillOverrides merges per key, so a key the template drops would stay on every machine. $written is the record of the
# overrides an earlier run wrote (the state file's `skillOverrides`, see Save-SkillOverrides). A recorded key the
# template no longer holds is taken out of $current's skillOverrides, but only while the machine still has the value
# the installer wrote: a value the user changed is theirs and stays, and so does every key the record lacks (the
# machine's own, or one from an install before the record). Returns the names it removed.
function Remove-DroppedSkillOverrides($current, $template, $written) {
  $removed = @()
  $cur = $current.PSObject.Properties['skillOverrides']
  if (-not (Test-IsObject $written) -or -not $cur -or -not (Test-IsObject $cur.Value)) { return $removed }
  $tpl = $template.PSObject.Properties['skillOverrides']
  $still = if ($tpl -and (Test-IsObject $tpl.Value)) { @($tpl.Value.PSObject.Properties | ForEach-Object { $_.Name }) } else { @() }
  foreach ($w in @($written.PSObject.Properties)) {
    if ($still -ccontains $w.Name) { continue }
    $have = $cur.Value.PSObject.Properties[$w.Name]
    if ($have -and (ConvertTo-Json -InputObject $have.Value -Depth 5 -Compress) -ceq (ConvertTo-Json -InputObject $w.Value -Depth 5 -Compress)) {
      $cur.Value.PSObject.Properties.Remove($w.Name)
      $removed += $w.Name
    }
  }
  return $removed
}

# Records in the state file, as `skillOverrides`, the overrides this run wrote: the template's, which win on their keys.
# Writes only when the record changes, so a second run leaves the file as it is.
function Save-SkillOverrides([string]$statePath, $template) {
  $tpl = $template.PSObject.Properties['skillOverrides']
  $ours = if ($tpl -and (Test-IsObject $tpl.Value)) { $tpl.Value } else { [pscustomobject]@{} }
  $had = Get-StateValue $statePath 'skillOverrides'
  if ($null -ne $had -and (ConvertTo-Json -InputObject $had -Depth 5 -Compress) -ceq (ConvertTo-Json -InputObject $ours -Depth 5 -Compress)) { return }
  Set-StateValue $statePath 'skillOverrides' $ours
}

# ---- Nerd Font (kept for a later visual rebuild) ----
$nerdFontId = 'DEVCOM.JetBrainsMonoNerdFont'
$terminalLook = Read-Utf8 (Join-Path $repo 'terminal\profile.json') | ConvertFrom-Json   # this PC's measured look
$nerdFontFace = $terminalLook.font.face
$template = Read-Utf8 (Join-Path $repo 'settings.json') | ConvertFrom-Json
function Get-NerdFontFiles {
  foreach ($d in "$env:LOCALAPPDATA\Microsoft\Windows\Fonts", "$env:WINDIR\Fonts") {
    Get-ChildItem $d -Filter '*Nerd*Font*' -ErrorAction SilentlyContinue
  }
}
# The font face may be a comma list (the later faces are Windows Terminal's glyph fallbacks); only the first is a font
# to look for or install. Windows Terminal's setting is compared with and written from the whole string.
function Get-PrimaryFace([string]$face) { ($face -split ',')[0].Trim() }
function Get-FaceFiles([string]$face) {
  $stem = (Get-PrimaryFace $face) -replace '\s*Nerd Font.*$', '' -replace '\s+', ''
  Get-NerdFontFiles | Where-Object { $_.Name -like "$stem*" }
}

# ---- Windows Terminal settings.json ----
# It is JSON with comments, so it is read and edited as text: these helpers scan past strings and comments, find a
# key at the top level of an object, and replace, insert or remove just that key, so comments and layout survive.
# Positions are indexes into the text; a key is { KeyStart; ValueStart; ValueEnd } (ValueEnd is exclusive).
function Skip-JsoncComment([string]$t, [int]$i) {
  if ($t[$i] -ne '/' -or $i + 1 -ge $t.Length) { return $i }
  if ($t[$i + 1] -eq '/') { while ($i -lt $t.Length -and $t[$i] -ne "`n") { $i++ }; return $i }
  if ($t[$i + 1] -eq '*') { $e = $t.IndexOf('*/', $i + 2); if ($e -lt 0) { return $t.Length }; return $e + 2 }
  return $i
}
function Skip-JsoncString([string]$t, [int]$i) {   # $i is at the opening quote; returns the index after the closing one
  $i++
  while ($i -lt $t.Length -and $t[$i] -ne '"') { if ($t[$i] -eq '\') { $i++ }; $i++ }
  return $i + 1
}
function Get-JsoncEnd([string]$t, [int]$open) {   # the bracket that closes the one at $open, or -1
  $depth = 0; $i = $open
  while ($i -lt $t.Length) {
    $c = $t[$i]
    if ($c -eq '"') { $i = Skip-JsoncString $t $i; continue }
    if ($c -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
    if ($c -eq '{' -or $c -eq '[') { $depth++ }
    elseif ($c -eq '}' -or $c -eq ']') { $depth--; if ($depth -eq 0) { return $i } }
    $i++
  }
  return -1
}
function Get-JsoncRoot([string]$t) {
  $i = 0
  while ($i -lt $t.Length) {
    if ($t[$i] -eq '{') { return $i }
    if ($t[$i] -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
    $i++
  }
  return -1
}
function Find-JsoncKey([string]$t, [int]$open, [string]$key) {   # $key at the top level of the object at $open
  $end = Get-JsoncEnd $t $open
  $i = $open + 1
  while ($i -lt $end) {
    $c = $t[$i]
    if ($c -eq '"') {
      $s = $i
      $i = Skip-JsoncString $t $i
      $name = $t.Substring($s + 1, $i - $s - 2)
      $j = $i
      while ($j -lt $end -and [char]::IsWhiteSpace($t[$j])) { $j++ }
      if ($j -lt $end -and $t[$j] -eq ':') {
        $v = $j + 1
        while ($v -lt $end -and [char]::IsWhiteSpace($t[$v])) { $v++ }
        if ($name -eq $key) {
          if ($t[$v] -eq '"') { $e = Skip-JsoncString $t $v }
          elseif ($t[$v] -eq '{' -or $t[$v] -eq '[') { $e = (Get-JsoncEnd $t $v) + 1 }
          else { $e = $v; while ($e -lt $end -and ',}]/'.IndexOf($t[$e]) -lt 0 -and -not [char]::IsWhiteSpace($t[$e])) { $e++ } }
          return [pscustomobject]@{ KeyStart = $s; ValueStart = $v; ValueEnd = $e }
        }
        $i = $v
      }
      continue
    }
    if ($c -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
    if ($c -eq '{' -or $c -eq '[') { $i = (Get-JsoncEnd $t $i) + 1; continue }
    $i++
  }
  return $null
}
function Get-JsoncString([string]$t, $kv) { $t.Substring($kv.ValueStart, $kv.ValueEnd - $kv.ValueStart).Trim('"') }
function Get-JsoncObjects([string]$t, [int]$arrOpen) {   # the start index of each object element of the array at $arrOpen
  $end = Get-JsoncEnd $t $arrOpen
  $i = $arrOpen + 1; $out = @()
  while ($i -lt $end) {
    if ($t[$i] -eq '{') { $out += $i; $i = (Get-JsoncEnd $t $i) + 1; continue }
    if ($t[$i] -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
    $i++
  }
  return $out
}
function Add-JsoncRaw([string]$t, [int]$obj, [string]$key, [string]$raw) {   # new first key of the object at $obj
  $end = Get-JsoncEnd $t $obj
  $empty = Test-JsoncEmpty $t $obj   # comments aside, so a comment-only object takes no comma
  return $t.Insert($obj + 1, ' "' + $key + '": ' + $raw + $(if ($empty) { ' ' } else { ',' }))
}
function Set-JsoncString([string]$t, [int]$obj, [string]$key, [string]$value) {
  $kv = Find-JsoncKey $t $obj $key
  $lit = '"' + $value + '"'
  if ($kv) { return $t.Substring(0, $kv.ValueStart) + $lit + $t.Substring($kv.ValueEnd) }
  return Add-JsoncRaw $t $obj $key $lit
}
function Set-JsoncRaw([string]$t, [int]$obj, [string]$key, [string]$raw) {   # $raw is JSON text: a number, true, an object ...
  $kv = Find-JsoncKey $t $obj $key
  if ($kv) { return $t.Substring(0, $kv.ValueStart) + $raw + $t.Substring($kv.ValueEnd) }
  return Add-JsoncRaw $t $obj $key $raw
}
function Test-JsoncEmpty([string]$t, [int]$obj) {   # true when the object at $obj has no key left (comments aside)
  $end = Get-JsoncEnd $t $obj
  $i = $obj + 1
  while ($i -lt $end) {
    if ($t[$i] -eq '"') { return $false }
    if ($t[$i] -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
    $i++
  }
  return $true
}
function Remove-JsoncKey([string]$t, [int]$obj, [string]$key) {
  $kv = Find-JsoncKey $t $obj $key
  if (-not $kv) { return $t }
  $a = $kv.KeyStart; $b = $kv.ValueEnd
  $j = $b
  while ($j -lt $t.Length -and [char]::IsWhiteSpace($t[$j])) { $j++ }
  if ($j -lt $t.Length -and $t[$j] -eq ',') {
    $j++
    while ($j -lt $t.Length -and [char]::IsWhiteSpace($t[$j])) { $j++ }
    return $t.Substring(0, $a) + $t.Substring($j)
  }
  # Last key: the comma before it goes with it, however many comments sit between the two (the comments stay).
  # Found by scanning forward, since a line comment cannot be told from the text before it by looking back.
  $comma = -1; $i = $obj + 1
  while ($i -lt $a) {
    $c = $t[$i]
    if ($c -eq '"') { $i = Skip-JsoncString $t $i; $comma = -1; continue }
    if ($c -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
    if ($c -eq '{' -or $c -eq '[') { $i = (Get-JsoncEnd $t $i) + 1; $comma = -1; continue }
    if ($c -eq ',') { $comma = $i } elseif (-not [char]::IsWhiteSpace($c)) { $comma = -1 }
    $i++
  }
  if ($comma -ge 0) { return $t.Substring(0, $comma) + $t.Substring($comma + 1, $a - $comma - 1) + $t.Substring($b) }
  return $t.Substring(0, $a) + $t.Substring($b)
}

# Where profiles.defaults, the profiles.list array, the default profile (the one whose guid is defaultProfile) and every
# object in profiles.list start; -1 (Profiles: empty) when absent.
function Get-WtLayout([string]$t) {
  $l = [pscustomobject]@{ Defaults = -1; Profile = -1; List = -1; Profiles = @() }
  $root = Get-JsoncRoot $t
  if ($root -lt 0) { return $l }
  $profiles = Find-JsoncKey $t $root 'profiles'
  if (-not $profiles -or $t[$profiles.ValueStart] -ne '{') { return $l }
  $d = Find-JsoncKey $t $profiles.ValueStart 'defaults'
  if ($d -and $t[$d.ValueStart] -eq '{') { $l.Defaults = $d.ValueStart }
  $dp = Find-JsoncKey $t $root 'defaultProfile'
  $list = Find-JsoncKey $t $profiles.ValueStart 'list'
  if ($list -and $t[$list.ValueStart] -eq '[') {
    $l.List = $list.ValueStart
    $l.Profiles = @(Get-JsoncObjects $t $list.ValueStart)
    if ($dp) {
      $guid = Get-JsoncString $t $dp
      foreach ($o in $l.Profiles) {
        $g = Find-JsoncKey $t $o 'guid'
        if ($g -and (Get-JsoncString $t $g) -eq $guid) { $l.Profile = $o; break }
      }
    }
  }
  return $l
}

# A profile's name for messages: its name, else its guid, else its place in the list.
function Get-WtProfileName([string]$t, [int]$obj, [int]$n) {
  foreach ($k in 'name', 'guid') { $kv = Find-JsoncKey $t $obj $k; if ($kv) { return (Get-JsoncString $t $kv) } }
  return "profile $($n + 1)"
}

# What the file says today (DefaultGuid / DefaultName: the defaultProfile guid and the name of the list profile that has it, $null when none does): profiles.defaults font face and cellHeight, the font face and
# cellHeight set on the default profile itself (each $null when not set), and Overrides: one "<profile name>: <key>
# <value>" for every profile in the list (the default one included) that sets a face or cellHeight. No colour scheme:
# since #324 every profile's is the PC's own, so a light profile stays light.
function Read-TerminalLook([string]$path) {
  $t = [IO.File]::ReadAllText($path)
  $l = Get-WtLayout $t
  $r = [pscustomobject]@{ HasDefaults = ($l.Defaults -ge 0); Face = $null; CellHeight = $null; ProfileFace = $null; ProfileCellHeight = $null; Overrides = [string[]]@(); DefaultGuid = $null; DefaultName = $null }
  $over = @()
  for ($n = 0; $n -lt $l.Profiles.Count; $n++) {
    $o = $l.Profiles[$n]
    $name = Get-WtProfileName $t $o $n
    $f = Find-JsoncKey $t $o 'font'
    if ($f -and $t[$f.ValueStart] -eq '{') {
      foreach ($k in 'face', 'cellHeight') { $x = Find-JsoncKey $t $f.ValueStart $k; if ($x) { $over += "${name}: $k $(Get-JsoncString $t $x)" } }
    }
  }
  $r.Overrides = [string[]]@($over)
  $dpRoot = Get-JsoncRoot $t
  $dpKey = if ($dpRoot -ge 0) { Find-JsoncKey $t $dpRoot 'defaultProfile' } else { $null }
  if ($dpKey) { $r.DefaultGuid = Get-JsoncString $t $dpKey }
  if ($l.Profile -ge 0) { $r.DefaultName = Get-WtProfileName $t $l.Profile 0 }
  if ($l.Defaults -ge 0) {
    $f = Find-JsoncKey $t $l.Defaults 'font'
    if ($f -and $t[$f.ValueStart] -eq '{') {
      $x = Find-JsoncKey $t $f.ValueStart 'face'; if ($x) { $r.Face = Get-JsoncString $t $x }
      $x = Find-JsoncKey $t $f.ValueStart 'cellHeight'; if ($x) { $r.CellHeight = Get-JsoncString $t $x }
    }
  }
  if ($l.Profile -ge 0) {
    $f = Find-JsoncKey $t $l.Profile 'font'
    if ($f -and $t[$f.ValueStart] -eq '{') {
      $x = Find-JsoncKey $t $f.ValueStart 'face'; if ($x) { $r.ProfileFace = Get-JsoncString $t $x }
      $x = Find-JsoncKey $t $f.ValueStart 'cellHeight'; if ($x) { $r.ProfileCellHeight = Get-JsoncString $t $x }
    }
  }
  return $r
}

# The `Terminal profile overrides` row, from Read-TerminalLook's Overrides ("<profile name>: <key> <value>"). A font
# override (face, cellHeight) is the machine's own choice under -KeepFont / -SkipFont ($fontKept), so it is set aside;
# otherwise it must be gone. Ok: nothing left and nothing set aside. Kept: nothing left but something set aside.
# Neither: Actual names what is left. The key is the last ": <key> " in the string, since a profile name may itself
# contain ': '.
function Get-OverridesRow([string[]]$overrides, [bool]$fontKept) {
  $left = @()
  $aside = @()
  foreach ($o in @($overrides)) {
    if (-not $o) { continue }
    $m = [regex]::Match([string]$o, '(?s)^.*: (face|cellHeight) ')
    $key = if ($m.Success) { $m.Groups[1].Value } else { '' }
    if (($key -eq 'face' -or $key -eq 'cellHeight') -and $fontKept) { $aside += $o } else { $left += $o }
  }
  $actual = if ($left.Count) { $left -join '; ' } elseif ($aside.Count) { 'kept: ' + ($aside -join '; ') } else { 'none' }
  return [pscustomobject]@{ Actual = $actual; Ok = (($left.Count -eq 0) -and ($aside.Count -eq 0)); Kept = (($left.Count -eq 0) -and ($aside.Count -gt 0)) }
}

# Sets profiles.defaults.font to the repo's face and cellHeight (other font keys, such as size, stay) and drops face and
# cellHeight from the font of every profile in the list (each would outrank the default, so that profile would look
# different; the whole font goes when nothing else is left in it). Returns the result ('set', 'already set' or 'none':
# no defaults block) and what changed.
function Set-TerminalFont([string]$path, [string]$face, [string]$cellHeight) {
  $t = [IO.File]::ReadAllText($path)
  $l = Get-WtLayout $t
  if ($l.Defaults -lt 0) { return [pscustomobject]@{ Result = 'none'; Changed = @() } }
  $changed = @()
  $f = Find-JsoncKey $t $l.Defaults 'font'
  if (-not $f -or $t[$f.ValueStart] -ne '{') {
    $raw = '{ "face": "' + $face + '", "cellHeight": "' + $cellHeight + '" }'
    if ($f) { $t = $t.Substring(0, $f.ValueStart) + $raw + $t.Substring($f.ValueEnd) } else { $t = Add-JsoncRaw $t $l.Defaults 'font' $raw }
    $changed = @("face -> $face", "cellHeight -> $cellHeight")
  } else {
    foreach ($pair in @(@('face', $face), @('cellHeight', $cellHeight))) {
      $kv = Find-JsoncKey $t $f.ValueStart $pair[0]
      $old = if ($kv) { Get-JsoncString $t $kv } else { 'unset' }
      if ($old -ne $pair[1]) {
        $t = Set-JsoncString $t $f.ValueStart $pair[0] $pair[1]
        $changed += "$($pair[0]) $old -> $($pair[1])"
      }
    }
  }
  $count = (Get-WtLayout $t).Profiles.Count
  for ($n = 0; $n -lt $count; $n++) {
    $l = Get-WtLayout $t   # every edit moved what follows it, so the positions are read again; the count stays
    $o = $l.Profiles[$n]
    $pf = Find-JsoncKey $t $o 'font'
    if (-not $pf -or $t[$pf.ValueStart] -ne '{') { continue }
    $label = (Get-WtProfileName $t $o $n) + $(if ($o -eq $l.Profile) { ' (default profile)' } else { '' })
    $removed = $false
    foreach ($k in 'face', 'cellHeight') {
      $kv = Find-JsoncKey $t $pf.ValueStart $k
      if ($kv) {
        $changed += "removed font $k $(Get-JsoncString $t $kv) from $label"
        $t = Remove-JsoncKey $t $pf.ValueStart $k   # only text after the font's opening brace moves
        $removed = $true
      }
    }
    if ($removed -and (Test-JsoncEmpty $t $pf.ValueStart)) { $t = Remove-JsoncKey $t $o 'font' }
  }
  if ($changed.Count -gt 0) { Write-Utf8NoBom $path $t }
  return [pscustomobject]@{ Result = $(if ($changed.Count -gt 0) { 'set' } else { 'already set' }); Changed = $changed }
}

# Windows Terminal's guid for PowerShell 7 (its generated profile always has this one) and Git for Windows' own fragment
# guid for Git Bash (installer.iss, InstallWindowsTerminalFragment), so a later Git fragment does not duplicate the profile.
$ps7Guid = '{574e775e-4f2a-5b96-ac1e-a2962a402336}'
$gitBashGuid = '{2ece5bfe-50ed-5f3a-ab87-5cd4baafed2b}'

# Makes $guid the profile Windows Terminal opens (defaultProfile at the top of the file). Returns 'set', 'already set' or
# 'missing': no profile in the list has that guid and PowerShell 7 is not installed (Windows Terminal generates its profile
# with $ps7Guid only once it is there), so nothing is written. With -DryRun the same word comes back and nothing is
# written; 'set' then means "would change".
function Set-TerminalDefaultProfile([string]$path, [string]$guid, [bool]$ps7Installed = $false, [switch]$DryRun) {
  $t = [IO.File]::ReadAllText($path)
  $root = Get-JsoncRoot $t
  if ($root -lt 0) { return 'missing' }
  $dp = Find-JsoncKey $t $root 'defaultProfile'
  if ($dp -and (Get-JsoncString $t $dp) -eq $guid) { return 'already set' }
  $known = $false
  foreach ($o in (Get-WtLayout $t).Profiles) {
    $g = Find-JsoncKey $t $o 'guid'
    if ($g -and (Get-JsoncString $t $g) -eq $guid) { $known = $true; break }
  }
  if (-not $known -and -not $ps7Installed) { return 'missing' }
  if (-not $DryRun) { Write-Utf8NoBom $path (Set-JsoncString $t $root 'defaultProfile' $guid) }
  return 'set'
}

function ConvertTo-JsonText([string]$s) { '"' + $s.Replace('\', '\\').Replace('"', '\"') + '"' }   # a JSON string literal

# The leading whitespace of the line that holds position $pos.
function Get-LineIndent([string]$t, [int]$pos) {
  $s = if ($pos -le 0) { 0 } else { $t.LastIndexOf([char]10, $pos - 1) + 1 }
  $e = $s
  while ($e -lt $t.Length -and ($t[$e] -eq ' ' -or $t[$e] -eq "`t")) { $e++ }
  return $t.Substring($s, $e - $s)
}

# Adds a Git Bash profile to profiles.list. Returns 'added', 'present' or 'none' (no profiles.list). It is present when a
# profile in the list has Git for Windows' fragment guid or is named Git Bash, or when a Git folder exists under one of
# $fragmentDirs (Git for Windows' own Windows Terminal fragment, which Windows Terminal turns into that profile). With
# -DryRun the same word comes back and nothing is written; 'added' then means "would add".
function Add-GitBashProfile([string]$path, [string]$bashExe, [string]$gitRoot,
    [string[]]$fragmentDirs = @("$env:ProgramData\Microsoft\Windows Terminal\Fragments", "$env:LOCALAPPDATA\Microsoft\Windows Terminal\Fragments"),
    [switch]$DryRun) {
  $t = [IO.File]::ReadAllText($path)
  $l = Get-WtLayout $t
  if ($l.List -lt 0) { return 'none' }
  foreach ($o in $l.Profiles) {
    $g = Find-JsoncKey $t $o 'guid'; $nm = Find-JsoncKey $t $o 'name'
    if (($g -and (Get-JsoncString $t $g) -eq $gitBashGuid) -or ($nm -and (Get-JsoncString $t $nm) -eq 'Git Bash')) { return 'present' }
  }
  foreach ($d in $fragmentDirs) { if ($d -and (Test-Path (Join-Path $d 'Git'))) { return 'present' } }
  if (-not $DryRun) {
    $raw = '{ "guid": "' + $gitBashGuid + '", "name": "Git Bash", "commandline": ' + (ConvertTo-JsonText ('"' + $bashExe + '" -i -l')) +
      ', "icon": ' + (ConvertTo-JsonText (Join-Path $gitRoot 'mingw64\share\git\git-for-windows.ico')) + ', "hidden": false }'
    $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
    $close = Get-JsoncEnd $t $l.List
    if ($l.Profiles.Count -eq 0) {
      $at = $l.List + 1
      $ins = $nl + (Get-LineIndent $t $l.List) + '    ' + $raw
      # the ] stays on its own line when it already is, else follows the object
      $t = $t.Insert($at, $ins + $(if ($t.Substring($at, $close - $at) -match '\n') { '' } else { $nl + (Get-LineIndent $t $l.List) }))
    } else {
      $last = $l.Profiles[$l.Profiles.Count - 1]
      $at = (Get-JsoncEnd $t $last) + 1
      $indent = Get-LineIndent $t $last
      # a comma already after the last element (a trailing one, comments aside) is reused: the new object goes after it
      $i = $at; $comma = -1
      while ($i -lt $close) {
        if ($t[$i] -eq ',') { $comma = $i; break }
        if ($t[$i] -eq '/') { $n = Skip-JsoncComment $t $i; if ($n -ne $i) { $i = $n; continue } }
        if (-not [char]::IsWhiteSpace($t[$i])) { break }
        $i++
      }
      if ($comma -ge 0) { $t = $t.Insert($comma + 1, $nl + $indent + $raw) }
      else { $t = $t.Insert($at, ',' + $nl + $indent + $raw) }
    }
    Write-Utf8NoBom $path $t
  }
  return 'added'
}

# $v as JSON text: strings quoted, numbers in invariant culture (1, not "1"; 1.25 with a point on every PC).
function ConvertTo-JsonValue($v) {
  if ($v -is [bool]) { return $(if ($v) { 'true' } else { 'false' }) }
  if ($v -is [string]) { return (ConvertTo-JsonText $v) }
  return ([IFormattable]$v).ToString($null, [Globalization.CultureInfo]::InvariantCulture)
}

# True when the value at $kv in $t means the same as $want: a string equal (a hex colour in any case), a number equal
# whatever its spelling (1 and 1.0), or a boolean.
function Test-JsoncValueIs([string]$t, $kv, $want) {
  $raw = $t.Substring($kv.ValueStart, $kv.ValueEnd - $kv.ValueStart).Trim()
  if ($want -is [string]) {
    if ($raw.Length -lt 2 -or $raw[0] -ne '"') { return $false }
    $have = [regex]::Unescape($raw.Substring(1, $raw.Length - 2))
    if ($want -match '^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$') { return $have -ieq $want }
    return $have -ceq $want
  }
  if ($want -is [bool]) { return $raw -ceq $(if ($want) { 'true' } else { 'false' }) }
  $d = 0.0
  if ([double]::TryParse($raw, [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$d)) { return $d -eq [double]$want }
  return $false
}

# Sets the keys of terminal/vscode.json ($want, parsed) in VS Code's user settings.json, which is JSON with comments, so
# it is edited as text: the font family and the contrast ratio (every other key stays). A value already there counts
# as set when it means the same. $keepFont skips the font family. Then it takes back the colours installs before #324
# set (terminal/vscode-retired.json, $retired, parsed): each one inside workbench.colorCustomizations goes only while it
# still holds that value (a hex colour in any case), so a colour the user changed since stays, and the object goes
# when that leaves it empty; a light theme's terminal then stays light (spec #317, story 32). A missing file is
# created as {} (folder included) when VS Code is $installed, else nothing is written ('no VS Code'). Returns the
# result ('set', 'already set' or 'no VS Code') and what changed. With -DryRun the same result comes back and nothing
# is written; 'set' then means "would change".
function Set-VsCodeTerminal([string]$path, $want, $retired, [bool]$installed, [bool]$keepFont, [switch]$DryRun) {
  if (Test-Path -LiteralPath $path) {
    $t = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
    if (-not $t.Trim()) { $t = '{}' }
  } elseif ($installed) {
    $t = '{}'
  } else {
    return [pscustomobject]@{ Result = 'no VS Code'; Changed = [string[]]@() }
  }
  $root = Get-JsoncRoot $t
  if ($root -lt 0) { throw "$path is not a JSON object" }
  $changed = @()
  foreach ($prop in $want.PSObject.Properties) {
    $key = $prop.Name
    if ($keepFont -and $key -eq 'terminal.integrated.fontFamily') { continue }
    $kv = Find-JsoncKey $t $root $key
    if ($kv -and (Test-JsoncValueIs $t $kv $prop.Value)) { continue }
    $t = Set-JsoncRaw $t $root $key (ConvertTo-JsonValue $prop.Value)
    $changed += $key
  }
  $ck = 'workbench.colorCustomizations'
  $old = if ($retired) { $retired.PSObject.Properties[$ck] } else { $null }
  $cc = Find-JsoncKey $t $root $ck
  if ($old -and $cc -and $t[$cc.ValueStart] -eq '{') {   # an object that is no object holds none of ours: it stays
    $removed = $false
    foreach ($c in $old.Value.PSObject.Properties) {
      $kv = Find-JsoncKey $t $cc.ValueStart $c.Name
      if (-not $kv -or -not (Test-JsoncValueIs $t $kv $c.Value)) { continue }
      $t = Remove-JsoncKey $t $cc.ValueStart $c.Name   # only text after the object's opening brace moves
      $changed += "removed $ck $($c.Name) $($c.Value)"
      $removed = $true
    }
    if ($removed -and (Test-JsoncEmpty $t $cc.ValueStart)) {
      $t = Remove-JsoncKey $t $root $ck
      $changed += "removed $ck (left empty)"
    }
  }
  if ($changed.Count -eq 0) { return [pscustomobject]@{ Result = 'already set'; Changed = [string[]]@() } }
  if (-not $DryRun) {
    New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
    Write-Utf8NoBom $path $t
  }
  return [pscustomobject]@{ Result = 'set'; Changed = [string[]]$changed }
}

# Windows Terminal opens in System32 unless the defaults profile names a folder, and sessions started there load
# the wrong project context. Add one only when profiles.defaults has no startingDirectory of its own.
function Set-TerminalStartDir([string]$path, [string]$dir) {
  $text = [IO.File]::ReadAllText($path)
  $m = [regex]::Match($text, '"defaults"\s*:\s*\{')
  if (-not $m.Success) { return 'none' }
  $depth = 1; $i = $m.Index + $m.Length
  while ($i -lt $text.Length -and $depth -gt 0) {
    $c = $text[$i]
    if ($c -eq '{') { $depth++ } elseif ($c -eq '}') { $depth-- }
    $i++
  }
  if ($text.Substring($m.Index, $i - $m.Index) -match '"startingDirectory"\s*:') { return 'kept' }
  Write-Utf8NoBom $path ($text.Insert($m.Index + $m.Length, ' "startingDirectory": "' + $dir.Replace('\', '\\') + '",'))
  return 'set'
}

# Retired: the Readable colour scheme this repo used to add. Edits Windows Terminal settings as text (JSON with
# comments, so no round-trip through ConvertFrom-Json): the scheme object named $name is dropped from "schemes", and
# every "colorScheme": "<name>" key (that value only; other schemes stay) from the defaults and the profiles, with
# the commas around them. Writes only when something changed. Returns what was removed.
function Remove-TerminalScheme([string]$path, [string]$name) {
  $text = [IO.File]::ReadAllText($path)
  $old = $text
  $schemeRemoved = $false
  $s = [regex]::Match($text, '"schemes"\s*:\s*\[')
  if ($s.Success) {
    # The array ends at its matching ']', found skipping strings and comments.
    $start = $s.Index + $s.Length; $i = $start; $depth = 1
    while ($i -lt $text.Length) {
      $c = $text[$i]
      if ($c -eq '"') {
        $i++
        while ($i -lt $text.Length -and $text[$i] -ne '"') { if ($text[$i] -eq '\') { $i++ }; $i++ }
      } elseif ($c -eq '/' -and $i + 1 -lt $text.Length -and $text[$i + 1] -eq '/') {
        while ($i -lt $text.Length -and $text[$i] -ne "`n") { $i++ }
      } elseif ($c -eq '/' -and $i + 1 -lt $text.Length -and $text[$i + 1] -eq '*') {
        $e = $text.IndexOf('*/', $i + 2); $i = if ($e -lt 0) { $text.Length } else { $e + 1 }
      } elseif ($c -eq '[') { $depth++ }
      elseif ($c -eq ']') { $depth--; if ($depth -eq 0) { break } }
      $i++
    }
    $region = $text.Substring($start, $i - $start)
    $obj = '\{[^{}]*"name"\s*:\s*"' + [regex]::Escape($name) + '"[^{}]*\}'
    while (($m = [regex]::Match($region, $obj)).Success) {
      $before = $region.Substring(0, $m.Index)
      $after = $region.Substring($m.Index + $m.Length)
      if ($after.Trim(" `t`r`n,") -eq '') {
        # last element: its separator is the comma before it
        $before = [regex]::Replace($before, ',\s*$', '')
        $after = [regex]::Replace($after, '^\s*,', '')
      } else {
        $after = [regex]::Replace($after, '^\s*,\s*', '')
      }
      $region = $before + $after
      $schemeRemoved = $true
    }
    $text = $text.Substring(0, $start) + $region + $text.Substring($i)
  }
  $key = '"colorScheme"\s*:\s*"' + [regex]::Escape($name) + '"'
  $keys = [regex]::Matches($text, $key).Count
  if ($keys -gt 0) {
    $text = [regex]::Replace($text, "$key\s*,\s*", '')
    $text = [regex]::Replace($text, ",\s*$key", '')
    $text = [regex]::Replace($text, $key, '')
  }
  if ($text -ne $old) { Write-Utf8NoBom $path $text }
  [pscustomobject]@{ Scheme = $schemeRemoved; Keys = $keys }
}

# Windows Terminal keeps settings.json per install (Store, Preview, unpackaged). Each is backed up once per run under
# a name taken from its path below LOCALAPPDATA, so two installs never share a backup file.
$wtSettings = @(
  "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json",
  "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe\LocalState\settings.json",
  "$env:LOCALAPPDATA\Microsoft\Windows Terminal\settings.json"
) | Where-Object { Test-Path $_ }
function Backup-TerminalSettings([string]$path) {
  $name = 'wt' + ($path.Substring($env:LOCALAPPDATA.Length) -replace '[\\/: ]', '_')
  $copy = Join-Path $backup $name
  if (-not (Test-Path $copy)) { Copy-Item $path $copy }
}

# PowerShell 7 and Windows PowerShell 5.1 started from Start or the taskbar open in System32 (Windows Terminal's
# startingDirectory never applies there), and Claude Code started there loads the wrong project. Each of the two
# profiles gets one block between these markers; a re-run replaces it, and the rest of the profile is left alone.
$profileStart = '# >>> claude-setup'
$profileEnd = '# <<< claude-setup'
function Set-ProfileBlock([string]$text, [string]$body) {
  $block = "$profileStart`r`n$body`r`n$profileEnd"
  $pattern = [regex]::Escape($profileStart) + '[\s\S]*?' + [regex]::Escape($profileEnd)
  if ($text -match $pattern) { return [regex]::Replace($text, $pattern, { param($m) $block }) }
  if ($text -and -not $text.EndsWith("`n")) { $text += "`r`n" }
  return $text + $block + "`r`n"
}

# The two profile files that run in a terminal, both under the (possibly OneDrive-redirected) Documents folder:
# PowerShell 7 reads PowerShell\, Windows PowerShell 5.1 reads WindowsPowerShell\.
function Get-PowerShellProfiles {
  $docs = [Environment]::GetFolderPath('MyDocuments')
  [string[]]@(
    (Join-Path $docs 'PowerShell\Microsoft.PowerShell_profile.ps1'),
    (Join-Path $docs 'WindowsPowerShell\Microsoft.PowerShell_profile.ps1')
  )
}

# Windows PowerShell 5.1 ships with Restricted, which refuses the profile block and this script itself. Set-ExecutionPolicy
# from pwsh changes pwsh's own config, so the 5.1 per-user value is written in the registry. A group policy that pins a
# stricter value wins over it and is only reported ('pinned by MachinePolicy' / 'pinned by UserPolicy', nothing written);
# RemoteSigned, Unrestricted and Bypass are left alone. -DryRun returns the same word and writes nothing.
function Set-WindowsPowerShellPolicy(
  [string]$regPath = 'HKCU:\Software\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell',
  [string[]]$policyPaths = @('HKLM:\Software\Policies\Microsoft\Windows\PowerShell', 'HKCU:\Software\Policies\Microsoft\Windows\PowerShell'),
  [switch]$DryRun
) {
  function Get-PolicyValue([string]$path) {
    try {
      $item = Get-ItemProperty -Path $path -Name ExecutionPolicy -ErrorAction SilentlyContinue
      if ($item -and $item.ExecutionPolicy) { return [string]$item.ExecutionPolicy }
    } catch { }
    return ''
  }
  $loose = @('RemoteSigned', 'Unrestricted', 'Bypass')
  $scopes = @('MachinePolicy', 'UserPolicy')
  for ($i = 0; $i -lt $policyPaths.Count; $i++) {
    $pinned = Get-PolicyValue $policyPaths[$i]
    if (-not $pinned) { continue }
    if ($loose -contains $pinned) { return 'already set' }
    if (@('Restricted', 'AllSigned') -contains $pinned) { return "pinned by $($scopes[[Math]::Min($i, 1)])" }
  }
  if ($loose -contains (Get-PolicyValue $regPath)) { return 'already set' }
  if (-not $DryRun) {
    if (-not (Test-Path $regPath)) { New-Item -Path $regPath -Force | Out-Null }
    Set-ItemProperty -Path $regPath -Name ExecutionPolicy -Value 'RemoteSigned' -Type String
  }
  return 'set'
}

# The advisor is switched per project (skills/advisor-switch writes the project's .claude/settings.local.json). A
# user-level advisorModel, which /advisor writes, would turn it on in every session of every project, so it goes.
# Returns what it removed (nothing when the key was not there).
function Remove-UserAdvisor($current) {
  $p = $current.PSObject.Properties['advisorModel']
  if (-not $p) { return @() }
  $current.PSObject.Properties.Remove('advisorModel')
  return @("advisorModel $($p.Value)")
}

# Retired visual setup, as it sits on a machine that installed it. Each function changes the object it is given and
# returns the lines to print (none when there was nothing to remove).
# settings.json: theme only when it is ours, statusLine only when it is the retired one (Get-StatusLineOwner; another
# app's command may name statusline too, #209), and the readable-session
# mod's folder from CLAUDE_CODE_PLUGIN_DIRS (';'-separated; compared ignoring slash style, trailing slash and case).
# Other entries stay, and the variable goes when nothing is left.
function Remove-VisualSettings($current) {
  $done = @()
  $t = $current.PSObject.Properties['theme']
  if ($t -and $t.Value -eq 'custom:readable') { $current.PSObject.Properties.Remove('theme'); $done += 'theme custom:readable' }
  $sl = $current.PSObject.Properties['statusLine']
  if ($sl -and (Get-StatusLineOwner ([string]$sl.Value.command)) -eq 'retired') { $current.PSObject.Properties.Remove('statusLine'); $done += 'statusLine' }
  $envProp = $current.PSObject.Properties['env']
  $pd = if ($envProp -and (Test-IsObject $envProp.Value)) { $envProp.Value.PSObject.Properties['CLAUDE_CODE_PLUGIN_DIRS'] } else { $null }
  if ($pd) {
    $keep = @(); $dropped = 0
    foreach ($d in ([string]$pd.Value).Split(';')) {
      if (-not $d.Trim()) { continue }
      if ((($d.Trim() -replace '\\', '/').TrimEnd('/').ToLowerInvariant()).EndsWith('/mods/readable-session')) { $dropped++ } else { $keep += $d.Trim() }
    }
    if ($dropped -gt 0) {
      if ($keep.Count -gt 0) { $envProp.Value | Add-Member -NotePropertyName CLAUDE_CODE_PLUGIN_DIRS -NotePropertyValue ($keep -join ';') -Force }
      else { $envProp.Value.PSObject.Properties.Remove('CLAUDE_CODE_PLUGIN_DIRS') }
      $done += 'readable-session in CLAUDE_CODE_PLUGIN_DIRS'
    }
  }
  return $done
}

# keybindings.json: the Chat context's "ctrl+x ctrl+a": null (it unbound the panel's collapse shortcut). The context
# block goes when that leaves it empty; other bindings stay.
function Remove-VisualKeybinding($kb) {
  $done = @()
  if (-not $kb.PSObject.Properties['bindings']) { return $done }
  $blocks = @()
  foreach ($b in @($kb.bindings)) {
    $p = if ($b -and $b.context -eq 'Chat' -and $b.PSObject.Properties['bindings'] -and $b.bindings) { $b.bindings.PSObject.Properties['ctrl+x ctrl+a'] } else { $null }
    if ($p -and $null -eq $p.Value) {
      $b.bindings.PSObject.Properties.Remove('ctrl+x ctrl+a')
      $done += 'ctrl+x ctrl+a'
      if (@($b.bindings.PSObject.Properties).Count -eq 0) { continue }
    }
    $blocks += $b
  }
  if ($done.Count -gt 0) { $kb | Add-Member -NotePropertyName bindings -NotePropertyValue $blocks -Force }
  return $done
}

# ---- The better-tui mod as the only status bar (#324, spec #317), and the mod settings it no longer needs (#337) ----
# The retired themes, as Claude Code's `theme` setting names them, each with the built-in theme that replaces it: the
# two the mod shipped as the session-cards plugin, its name before better-tui (#339 dropped them; custom:<plugin>:<file
# name>, observed on 2.1.337), and the older user-level custom:clear, which a PC that never ran #324's install can still
# have (its themes\clear.json is retired too). The one list Clear-RetiredModSettings moves and Get-ThemeRow fails, so
# the two cannot drift apart (the owner's Q162).
function Get-RetiredThemes {
  [pscustomobject]@{ Theme = 'custom:session-cards:clear'; With = 'dark' }
  [pscustomobject]@{ Theme = 'custom:session-cards:clear-light'; With = 'light' }
  [pscustomobject]@{ Theme = 'custom:clear'; With = 'dark' }
}

# The mod settings earlier installs wrote, which the mod no longer needs (#337, spec #334 user stories 17 and 18): it
# ships no themes and recognises a Nerd Font itself. A retired theme (Get-RetiredThemes) becomes the built-in theme
# listed with it: the old plugin's clear and the older custom:clear `dark`, its clear-light `light`. Each name is
# case-sensitive, as Claude Code reads it. The value replaced goes to the
# state file as replacedTheme ({theme: <the old value>, with: <the new one>}), so it can be put back. Any other theme
# is the PC's own pick and stays: the installer maps no theme any more (an unset, dark or light one needs no move).
# SESSION_CARDS_NO_NERD_FONT, #324's no-Nerd-Font switch, leaves the settings env whatever its value; env counts only in
# its exact case, as Claude Code reads it, so a mis-cased Env stays as it is. settings.json is written once, and only
# when something changed. Then the retired copy $claudeDir\themes\clear.json, which custom:clear named, is copied into
# $backup\themes and deleted, whatever the theme; the user's other themes stay. Returns Replaced and Theme (both $null
# when the theme stayed), NoNerdFont (the switch was removed) and Removed (the clear copy was deleted).
function Clear-RetiredModSettings([string]$settingsPath, [string]$statePath, [string]$claudeDir, [string]$backup) {
  $settings = ConvertFrom-JsonExact (Read-Utf8 $settingsPath)
  $p = Get-ExactProperty $settings 'theme'
  $old = $null
  $new = $null
  if ($p -and $p.Value -is [string]) {
    foreach ($t in Get-RetiredThemes) { if ($p.Value -ceq $t.Theme) { $new = $t.With } }
  }
  if ($new) {
    $old = $p.Value
    $settings | Add-Member -NotePropertyName theme -NotePropertyValue $new -Force
  }
  $name = 'SESSION_CARDS_NO_NERD_FONT'
  $envProp = Get-ExactProperty $settings 'env'
  $envObj = if ($envProp -and (Test-IsObject $envProp.Value)) { $envProp.Value } else { $null }
  $switch = [bool]($envObj -and $envObj.PSObject.Properties[$name])
  if ($switch) { $envObj.PSObject.Properties.Remove($name) }
  if ($new -or $switch) {
    Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $settings) + "`n")
  }
  if ($new) { Set-StateValue $statePath 'replacedTheme' ([pscustomobject]@{ theme = $old; with = $new }) }
  $copy = Join-Path $claudeDir 'themes\clear.json'
  $removed = $false
  if (Test-Path -LiteralPath $copy -PathType Leaf) {
    $saved = Join-Path $backup 'themes'
    New-Item -ItemType Directory -Force $saved | Out-Null
    Copy-Item -LiteralPath $copy (Join-Path $saved 'clear.json') -Force
    Remove-Item -LiteralPath $copy -Force
    $removed = $true
  }
  [pscustomobject]@{ Replaced = $old; Theme = $new; NoNerdFont = $switch; Removed = $removed }
}

# statusbar.py retires (user stories 37 to 39): the better-tui mod draws the bar. On every full install this takes
# out of $settings (changed in place) our own status line entry (Get-StatusLineOwner's 'ours', --labels or not; another
# app's stays, #209), deletes $claudeDir\statusbar.py, and deletes the bar's overflow folder, statusbar-overflow, which a
# session still open during an install can write again. The file stays while another app's status line command still
# names a statusbar.py under a .claude folder (a wrapper, a pipe): that app would break without it. Step 1's backup holds
# the file. A delete Windows refuses (a file in use: a session from an earlier install still running the old bar, or
# writing its overflow file) stops nothing (#333, the owner's Q111): it is reported in Failed and the next run deletes
# what is left. Returns StatusLine (the entry was removed), File ('deleted', 'kept', 'failed' or 'none'), Overflow (the
# folder was deleted), KeptFor (the command that keeps the file, else '') and Failed (Path and Error of each delete that
# failed: the file, the overflow folder).
function Remove-RetiredStatusBar($settings, [string]$claudeDir, [string]$homeDir = $HOME) {
  $sl = Get-ExactProperty $settings 'statusLine'
  $c = if ($sl -and (Test-IsObject $sl.Value)) { Get-ExactProperty $sl.Value 'command' } else { $null }
  $line = $false
  if ($c -and $c.Value -is [string] -and (Get-StatusLineOwner $c.Value $homeDir) -eq 'ours') {
    $settings.PSObject.Properties.Remove($sl.Name)
    $line = $true
  }
  $keptFor = ''
  $foreign = Get-ForeignStatusLine $settings $homeDir
  if ($foreign -and $foreign -match '\.claude[\\/]statusbar\.py(?![\w.])') { $keptFor = $foreign }
  $failed = @()
  $file = 'none'
  $bar = Join-Path $claudeDir 'statusbar.py'
  if (Test-Path -LiteralPath $bar -PathType Leaf) {
    if ($keptFor) { $file = 'kept' }
    else {
      try { Remove-Item -LiteralPath $bar -Force -ErrorAction Stop; $file = 'deleted' }
      catch { $file = 'failed'; $failed += [pscustomobject]@{ Path = $bar; Error = $_.Exception.Message } }
    }
  }
  $overflow = Join-Path $claudeDir 'statusbar-overflow'
  $gone = $false
  if (Test-Path -LiteralPath $overflow) {
    try { Remove-Item -LiteralPath $overflow -Recurse -Force -ErrorAction Stop; $gone = $true }
    catch { $failed += [pscustomobject]@{ Path = $overflow; Error = $_.Exception.Message } }
  }
  [pscustomobject]@{ StatusLine = $line; File = $file; Overflow = $gone; KeptFor = $keptFor; Failed = @($failed) }
}

# The `Claude Code theme` row (user story 41): any built-in theme, auto, an unset one or a plugin's
# (custom:<plugin>:<name>) is a real choice and passes; it fails on a user custom theme, custom:<name>, whose
# $claudeDir\themes\<name>.json is not there, as Claude Code then falls back to its default, and on each retired theme
# (Get-RetiredThemes: the mod's two old plugin themes, #337, and custom:clear, even with its themes\clear.json there,
# the owner's Q162), which the next full install moves (Clear-RetiredModSettings). The key counts only in its exact
# case, as Claude Code reads it.
function Get-ThemeRow($settings, [string]$claudeDir) {
  $p = Get-ExactProperty $settings 'theme'
  $theme = if ($p) { [string]$p.Value } else { '' }
  $ok = $true
  $m = [regex]::Match($theme, '^custom:([^:]+)$')
  if ($m.Success) { $ok = Test-Path -LiteralPath (Join-Path $claudeDir "themes\$($m.Groups[1].Value).json") -PathType Leaf }
  foreach ($t in Get-RetiredThemes) { if ($theme -ceq $t.Theme) { $ok = $false } }
  [pscustomobject]@{
    Expected = 'a built-in, plugin or existing custom theme, or unset'
    Actual = $(if ($p) { $theme } else { 'unset' })
    Ok = [bool]$ok
  }
}

# Git Bash, the shell Claude Code runs status lines in: CLAUDE_CODE_GIT_BASH_PATH when set, else bin\bash.exe next to the
# git on PATH. A plain `bash` on PATH is often the WSL launcher in WindowsApps, which has no Windows python.
function Get-GitBash {
  if ($env:CLAUDE_CODE_GIT_BASH_PATH -and (Test-Path $env:CLAUDE_CODE_GIT_BASH_PATH)) { return $env:CLAUDE_CODE_GIT_BASH_PATH }
  $git = (Get-Command git -ErrorAction SilentlyContinue | Select-Object -First 1).Source
  if ($git) {
    $dir = Split-Path $git
    foreach ($root in $dir, (Split-Path $dir), (Split-Path (Split-Path $dir))) {
      if ($root -and (Test-Path (Join-Path $root 'bin\bash.exe'))) { return (Join-Path $root 'bin\bash.exe') }
    }
  }
  return 'bash'
}
# The Git for Windows folder a bash.exe belongs to: bash.exe sits in <root>\bin (Get-GitBash's choice) or <root>\usr\bin.
function Get-GitRoot([string]$bashExe) {
  $dir = Split-Path $bashExe
  if ((Split-Path $dir -Leaf) -eq 'bin') {
    $dir = Split-Path $dir
    if ((Split-Path $dir -Leaf) -eq 'usr') { $dir = Split-Path $dir }
  }
  return $dir
}
# PowerShell 7 is installed when pwsh is on PATH or in its default folder (PATH changes made by a winget install in this
# very run are not in this process's PATH yet).
function Test-Pwsh {
  return [bool]((Get-Command pwsh -ErrorAction SilentlyContinue) -or (Test-Path "$env:ProgramFiles\PowerShell\7\pwsh.exe"))
}

# A VS Code edition is installed when its exe sits in the per-user folder (the user installer's default) or its command
# (`code`, `code-insiders`) is on PATH.
function Test-VsCode([string]$folder, [string]$exe, [string]$command) {
  return [bool]((Test-Path (Join-Path $env:LOCALAPPDATA "Programs\$folder\$exe")) -or (Get-Command $command -ErrorAction SilentlyContinue))
}

# ---- Backup ----
# Step 1's backup, which a run with -Project (not -Check) makes too: the folder $backup, then each of these that exists
# under $claudeDir (CLAUDE.md, settings.json, statusbar.py, statusline.py, keybindings.json, the state file, agents\ and
# the plugin and marketplace records, plugins\known_marketplaces.json and installed_plugins.json, so what the reset
# uninstalls can be looked up and added again) and $claudeJson as claude.json. The plugins themselves are not copied.
function Backup-ClaudeConfig([string]$claudeDir, [string]$claudeJson, [string]$backup) {
  New-Item -ItemType Directory -Force $backup | Out-Null
  foreach ($f in 'CLAUDE.md', 'settings.json', 'statusbar.py', 'statusline.py', 'keybindings.json', 'claude-setup-state.json') {
    $p = Join-Path $claudeDir $f
    if (Test-Path -LiteralPath $p) { Copy-Item -LiteralPath $p $backup }
  }
  $agents = Join-Path $claudeDir 'agents'
  if (Test-Path -LiteralPath $agents) { Copy-Item -LiteralPath $agents (Join-Path $backup 'agents') -Recurse -Force }
  foreach ($f in 'known_marketplaces.json', 'installed_plugins.json') {
    $p = Join-Path $claudeDir "plugins\$f"
    if (Test-Path -LiteralPath $p) { New-Item -ItemType Directory -Force (Join-Path $backup 'plugins') | Out-Null; Copy-Item -LiteralPath $p (Join-Path $backup 'plugins') }
  }
  if (Test-Path -LiteralPath $claudeJson) { Copy-Item -LiteralPath $claudeJson (Join-Path $backup 'claude.json') }
}

# ---- One-time clean slate ----
# Every plugin, marketplace, custom agent, global CLAUDE.md, Kotlin language server and ~/.claude.json toggle this setup once
# installed is taken off the PC, and settings.json is written fresh from the template. It runs once per PC: a finished run
# (no failure) records $cleanSlateId under "cleanSlate" in the state file, and a later run sees it and does nothing; after
# a failure, a later run repeats only the steps that failed (cleanSlateSteps). The pieces are functions with the CLI and
# the paths as parameters, so the tests run them against a fake `claude` and a temp folder. The step-1 backup holds the
# agents, the global CLAUDE.md, settings.json, ~/.claude.json, the state file and the plugin and marketplace records
# (known_marketplaces.json, installed_plugins.json). The plugins themselves, the retired skill folders, ~/.claude/photo-edit
# and the Kotlin server are not backed up.
# Bumping the id runs the clean slate again on every PC, and its fresh settings.json wipes other apps' entries again,
# another app's statusLine included, which every other install keeps (#209).
$cleanSlateId = '2026-11-28'

function Get-StateValue([string]$statePath, [string]$name) {
  if (-not (Test-Path -LiteralPath $statePath)) { return $null }
  try { $state = Read-Utf8 $statePath | ConvertFrom-Json } catch { return $null }
  if ($state -and $state.PSObject.Properties[$name]) { return $state.PSObject.Properties[$name].Value }
  return $null
}

# Sets one key of the state file and keeps every other key.
function Set-StateValue([string]$statePath, [string]$name, $value) {
  $state = $null
  if (Test-Path -LiteralPath $statePath) { $state = Read-Utf8 $statePath | ConvertFrom-Json }
  if ($null -eq $state) { $state = [pscustomobject]@{} }
  $state | Add-Member -NotePropertyName $name -NotePropertyValue $value -Force
  Write-Utf8NoBom $statePath (($state | ConvertTo-Json -Depth 20) + "`n")
}

# Uninstalls every plugin `claude plugin list --json` shows at user scope. Claude Code's own bundled plugins (@builtin) and
# the session (@inline) and claude.ai (@synced) ones are not the setup's, so they stay. A plugin at project or local scope
# is not touched: it comes back as Elsewhere (Id, Scope, Path, Errors: the entry's errors, such as "enabled in project
# settings but isn't installed") for the caller to print. $claude runs the CLI: a scriptblock that gets the arguments,
# so a test can pass a fake. A failed uninstall, or a list that cannot be read, is added to $failed. Plugin $keep at user
# scope is not uninstalled: it comes back in Kept.
function Remove-AllUserPlugins([scriptblock]$claude = { & claude @args }, $failed = $null, [string]$keep = '') {
  $r = [pscustomobject]@{ Removed = @(); Elsewhere = @(); Kept = @() }
  try {
    # An empty string goes through ConvertFrom-Json without an error, so a CLI that failed and printed nothing would read
    # as "no plugins" and the reset would be recorded as done.
    $c = Invoke-Git $claude @('plugin', 'list', '--json')   # UTF-8, as git's output (Invoke-Git)
    $text = ($c.Lines -join "`n").Trim()
    if ($c.Code -ne 0 -or -not $text) { throw 'plugin list failed' }
    $parsed = $text | ConvertFrom-Json
    $listed = @($parsed | ForEach-Object { $_ } | Where-Object { $_ -and $_.id })   # Windows PowerShell 5.1 returns a JSON array as one object
  } catch {
    if ($null -ne $failed) { $failed.Add('plugin list: the claude CLI printed no readable JSON') }
    return $r
  }
  foreach ($p in $listed) {
    $id = [string]$p.id
    if ($id -match '@(builtin|inline|synced)$') { continue }
    if ($p.scope -eq 'user' -and $keep -and $id -eq $keep) { $r.Kept += $id }
    elseif ($p.scope -eq 'user') {
      $global:LASTEXITCODE = 0
      & $claude plugin uninstall $id --scope user 2>&1 | Out-Null
      if ($LASTEXITCODE -eq 0) { $r.Removed += $id } elseif ($null -ne $failed) { $failed.Add("uninstall $id") }
    } elseif ($p.scope -eq 'project' -or $p.scope -eq 'local') {
      $errors = @()
      if ($p.PSObject.Properties['errors']) { $errors = @($p.errors | Where-Object { $_ } | ForEach-Object { [string]$_ }) }
      $r.Elsewhere += [pscustomobject]@{ Id = $id; Scope = [string]$p.scope; Path = [string]$p.projectPath; Errors = $errors }
    }
  }
  return $r
}

# The names of the known plugin marketplaces, from `claude plugin marketplace list --json`; when that prints nothing
# readable, from the keys of $knownPath (~/.claude/plugins/known_marketplaces.json). $null when neither says; an empty
# list when the CLI lists none.
function Get-MarketplaceNames([scriptblock]$claude = { & claude @args }, [string]$knownPath = '') {
  $names = $null
  try {
    $c = Invoke-Git $claude @('plugin', 'marketplace', 'list', '--json')   # UTF-8, as git's output (Invoke-Git)
    $text = ($c.Lines -join "`n").Trim()
    if ($c.Code -eq 0 -and $text) {
      $parsed = $text | ConvertFrom-Json
      $names = @($parsed | ForEach-Object { $_ } | Where-Object { $_ -and $_.name } | ForEach-Object { [string]$_.name })
    }
  } catch { $names = $null }
  if ($null -eq $names -and $knownPath -and (Test-Path -LiteralPath $knownPath)) {
    try { $names = @((Read-Utf8 $knownPath | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $_.Name }) } catch { $names = $null }
  }
  if ($null -eq $names) { return $null }
  return ,$names   # the comma keeps an empty list from reaching the caller as $null
}

# Removes every known plugin marketplace but $keep, the names from Get-MarketplaceNames. Returns the names it removed; a
# failed removal is added to $failed.
function Remove-Marketplaces([scriptblock]$claude = { & claude @args }, [string]$knownPath = '', [string]$keep = 'claude-plugins-official', $failed = $null) {
  $names = Get-MarketplaceNames $claude $knownPath
  $removed = @()
  if ($null -eq $names) {
    # Neither the CLI nor the file said which marketplaces exist: not knowing is a failure, so the reset runs again.
    if ($null -ne $failed) { $failed.Add('marketplace list: the claude CLI printed no readable JSON and known_marketplaces.json gave no names') }
    return $removed
  }
  foreach ($n in @($names)) {
    if (-not $n -or $n -eq $keep) { continue }
    $global:LASTEXITCODE = 0
    & $claude plugin marketplace remove $n 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { $removed += $n } elseif ($null -ne $failed) { $failed.Add("marketplace remove $n") }
  }
  return $removed
}

# Deletes every file under ~/.claude/agents and ~/.claude/CLAUDE.md. Returns what it removed, as paths under $claudeDir.
function Remove-ClaudeAgentsAndRules([string]$claudeDir) {
  $removed = @()
  $agents = Join-Path $claudeDir 'agents'
  if (Test-Path -LiteralPath $agents -PathType Container) {
    $agents = (Get-Item -LiteralPath $agents).FullName   # the resolved spelling, which the children's FullName share
    foreach ($f in @(Get-ChildItem -LiteralPath $agents -File -Recurse -Force)) {
      Remove-Item -LiteralPath $f.FullName -Force
      $removed += 'agents/' + $f.FullName.Substring($agents.Length).TrimStart('\', '/').Replace('\', '/')
    }
  }
  $rules = Join-Path $claudeDir 'CLAUDE.md'
  if (Test-Path -LiteralPath $rules -PathType Leaf) { Remove-Item -LiteralPath $rules -Force; $removed += 'CLAUDE.md' }
  return $removed
}

# Deletes each folder in $names under $parent. Returns the names it removed; every other folder stays.
function Remove-NamedFolders([string[]]$names, [string]$parent) {
  $removed = @()
  foreach ($n in $names) {
    $p = Join-Path $parent $n
    if (Test-Path -LiteralPath $p -PathType Container) { Remove-Item -LiteralPath $p -Recurse -Force; $removed += $n }
  }
  return $removed
}

# The skill folders step 3 copies into ~/.claude/skills: each folder under $repo\skills that holds a SKILL.md, then the
# lead plugin's pre-merge-review, its one source, until its retirement ticket (#292, spec #285, C18). A folder without a
# SKILL.md is no skill: a skill moved out of skills/ survives in an existing clone as its ignored __pycache__ alone, and
# copying that would make a user-level folder of it. Reads only.
function Get-UserSkillSources([string]$repo) {
  $dirs = @(Get-ChildItem -LiteralPath (Join-Path $repo 'skills') -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
  $dirs += @(Get-Item -LiteralPath (Join-Path $repo 'plugins\lead\skills\pre-merge-review') -ErrorAction SilentlyContinue)
  @($dirs | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName 'SKILL.md') -PathType Leaf } | ForEach-Object { $_.FullName })
}

# Copies each skill folder in $sources into $skillsDir\<its name>, file by file (Get-PluginFiles: no __pycache__),
# overwriting only those files, so a skill's own files on the PC (a local .venv) stay. Returns the names it copied.
function Install-UserSkills([string[]]$sources, [string]$skillsDir) {
  foreach ($src in $sources) {
    $name = Split-Path $src -Leaf
    foreach ($f in @(Get-PluginFiles $src)) {
      $d = Join-Path (Join-Path $skillsDir $name) $f
      New-Item -ItemType Directory -Force (Split-Path $d) | Out-Null
      Copy-Item -LiteralPath (Join-Path $src $f) -Destination $d -Force
    }
    $name
  }
}

# Skill folders under ~/.claude/skills that the setup has retired, taken off on every run (not once, as the clean slate's
# are): app-icon, the retired icon-creator agent's, which designer-app-icons replaced (#199). Its override left the
# template with it, so a folder left behind would load as an active skill. Then the five designer skills, which the
# designer plugin holds now as designer:app-icons and so on (#292, spec #285), so no session but the designer's lists them.
# Then setup-check, which claude-setup's project plugin holds now as setup:setup-check, run through `lead` (#296, #298).
$retiredSkills = @('app-icon', 'designer-app-icons', 'designer-brief', 'designer-loop', 'designer-photoshop', 'designer-taste', 'setup-check')

# Copies each folder in $names found under $skillsDir into $backup\skills, then deletes it; every other skill stays.
# -DryRun changes nothing. Returns Removed (the names it deleted) and the `Retired skills` row as the PC is left: ok when
# none of them is there, FAIL when one is.
function Remove-RetiredSkills([string[]]$names, [string]$skillsDir, [string]$backup, [switch]$DryRun) {
  $removed = @()
  foreach ($n in $names) {
    $p = Join-Path $skillsDir $n
    if ($DryRun -or -not (Test-Path -LiteralPath $p -PathType Container)) { continue }
    $saved = Join-Path $backup 'skills'
    New-Item -ItemType Directory -Force $saved | Out-Null
    Copy-Item -LiteralPath $p (Join-Path $saved $n) -Recurse -Force
    Remove-Item -LiteralPath $p -Recurse -Force
    $removed += $n
  }
  $left = @($names | Where-Object { Test-Path -LiteralPath (Join-Path $skillsDir $_) -PathType Container })
  $actual = 'none'
  $status = 'ok'
  if ($left.Count) { $actual = ($left -join ', ') + ' present'; $status = 'FAIL' }
  $row = [pscustomobject]@{ Name = 'Retired skills'; Expected = 'none of ' + ($names -join ', ') + ' in ~/.claude/skills'; Actual = $actual; Status = $status }
  return [pscustomobject]@{ Removed = $removed; Row = $row }
}

# Agent files under ~/.claude/agents that the setup has retired, taken off on every run as the retired skills are: the
# designer and its critic, which the designer plugin holds now (#292, spec #285, C21). The step-1 install wrote them;
# left there they would load in every session.
$retiredAgents = @('designer.md', 'design-critic.md')

# Copies each file in $names found in $agentsDir into $backup\agents, then deletes it; every other agent file stays.
# -DryRun changes nothing. Returns Removed (the names it deleted) and the `Retired agents` row as the PC is left: ok when
# none of them is there, FAIL when one is.
function Remove-RetiredAgents([string[]]$names, [string]$agentsDir, [string]$backup, [switch]$DryRun) {
  $removed = @()
  foreach ($n in $names) {
    $p = Join-Path $agentsDir $n
    if ($DryRun -or -not (Test-Path -LiteralPath $p -PathType Leaf)) { continue }
    $saved = Join-Path $backup 'agents'
    New-Item -ItemType Directory -Force $saved | Out-Null
    Copy-Item -LiteralPath $p (Join-Path $saved $n) -Force
    Remove-Item -LiteralPath $p -Force
    $removed += $n
  }
  $left = @($names | Where-Object { Test-Path -LiteralPath (Join-Path $agentsDir $_) -PathType Leaf })
  $actual = 'none'
  $status = 'ok'
  if ($left.Count) { $actual = ($left -join ', ') + ' present'; $status = 'FAIL' }
  $row = [pscustomobject]@{ Name = 'Retired agents'; Expected = 'none of ' + ($names -join ', ') + ' in ~/.claude/agents'; Actual = $actual; Status = $status }
  return [pscustomobject]@{ Removed = $removed; Row = $row }
}

# Two ';'-separated Paths joined: $first's entries in their order, then each of $more's that $first lacks. Each folder
# comes once (as Format-DirKey compares, %VARS% expanded; an entry is written expanded) and empty entries go, so joining
# the same Path again changes nothing.
function Join-PathEntries([string]$first, [string]$more) {
  $seen = @{}
  $out = New-Object 'System.Collections.Generic.List[string]'
  foreach ($e in @(($first -split ';') + ($more -split ';'))) {
    $full = [Environment]::ExpandEnvironmentVariables($e.Trim())
    if (-not $full) { continue }
    $k = Format-DirKey $full
    if ($seen.ContainsKey($k)) { continue }
    $seen[$k] = $true
    $out.Add($full)
  }
  $out -join ';'
}

# The Path a shell Explorer starts now gets: the registry's machine Path, then its user Path. $machine and $user are
# parameters for the tests. Reads only.
function Get-RegistryPath([string]$machine = [Environment]::GetEnvironmentVariable('Path', 'Machine'), [string]$user = [Environment]::GetEnvironmentVariable('Path', 'User')) {
  Join-PathEntries $machine $user
}

# Refreshes this process's Path after an install changed the registry's: its own entries stay first, in their order (a
# venv or a version manager's shims keep their priority), then each registry entry it lacks. $registryPath is
# Get-RegistryPath's, a parameter for the tests.
function Update-ProcessPath([string]$registryPath = (Get-RegistryPath)) {
  $env:Path = Join-PathEntries $env:Path $registryPath
}

# A ';'-separated Path without $entry: every entry equal to it (ignoring slash style, trailing slash and case, %VARS%
# expanded on both sides) is dropped. Other entries keep their order and spelling; empty ones go.
function Remove-PathEntry([string]$current, [string]$entry) {
  $key = Format-DirKey ([Environment]::ExpandEnvironmentVariables($entry))
  (@(($current -split ';') | Where-Object { $_.Trim() -and (Format-DirKey ([Environment]::ExpandEnvironmentVariables($_))) -ne $key })) -join ';'
}

# The user32 SendMessageTimeout that Send-EnvironmentChange calls, made once per process (C# that compiles under Windows
# PowerShell 5.1 and 7). Returns the type.
function Add-EnvironmentBroadcastType {
  $name = 'ClaudeSetup.EnvironmentBroadcast'
  if (-not ($name -as [type])) {
    $sig = '[DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)] public static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam, uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);'
    Add-Type -Namespace ClaudeSetup -Name EnvironmentBroadcast -MemberDefinition $sig
  }
  return ($name -as [type])
}

# Tells every top-level window the environment changed (WM_SETTINGCHANGE with "Environment"), as Microsoft's docs ask
# after a registry environment write: Explorer reloads it, so a shell started from Start or Win+R sees the new user Path.
# A hung window is skipped (SMTO_ABORTIFHUNG) and each other one gets 5 s. Returns $false when it could not send.
function Send-EnvironmentChange {
  try {
    $t = Add-EnvironmentBroadcastType
    $r = [UIntPtr]::Zero
    return ($t::SendMessageTimeout([IntPtr]0xffff, 0x1A, [UIntPtr]::Zero, 'Environment', 2, 5000, [ref]$r) -ne [IntPtr]::Zero)
  } catch { return $false }
}

# Takes $dir off the USER Path (HKCU\<subKey>\Path, read and written raw, in its own registry kind, so %VARS% in other
# entries stay unexpanded; never the machine Path) and, for the real Environment key, off this process's Path. Returns $true when the
# registry changed. $subKey is a parameter so a test can use a scratch key. A change runs $notify, or with none, for the
# real Environment key only, Send-EnvironmentChange (a test's scratch key never tells every window).
function Remove-UserPathEntry([string]$dir, [string]$subKey = 'Environment', [scriptblock]$notify = $null) {
  $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($subKey, $true)
  if (-not $key) { return $false }
  $changed = $false
  try {
    $cur = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    $want = Format-DirKey ([Environment]::ExpandEnvironmentVariables($dir))
    if (@($cur -split ';' | Where-Object { $_.Trim() -and (Format-DirKey ([Environment]::ExpandEnvironmentVariables($_))) -eq $want }).Count -gt 0) {
      # Written back as the kind it was: a plain string stays one, anything else is the usual ExpandString.
      $kind = $key.GetValueKind('Path')
      if ($kind -ne [Microsoft.Win32.RegistryValueKind]::String) { $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString }
      $key.SetValue('Path', (Remove-PathEntry $cur $dir), $kind)
      $changed = $true
    }
  } finally { $key.Close() }
  if ($subKey -eq 'Environment') { $env:Path = Remove-PathEntry $env:Path $dir }
  if ($changed) { if ($notify) { & $notify } elseif ($subKey -eq 'Environment') { [void](Send-EnvironmentChange) } }
  return $changed
}

# Puts $dir at the end of the USER Path, as Remove-UserPathEntry takes it off: read and written raw in its own kind (a
# missing value is made an ExpandString), never the machine Path, and for the real Environment key this process's Path
# too. An entry equal to it in any slash style, case or trailing slash, or once its %VARS% are expanded, counts as
# there. Returns $true when the registry changed, and tells Windows of a change as Remove-UserPathEntry does.
function Add-UserPathEntry([string]$dir, [string]$subKey = 'Environment', [scriptblock]$notify = $null) {
  $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($subKey)
  $changed = $false
  try {
    $cur = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    $want = Format-DirKey ([Environment]::ExpandEnvironmentVariables($dir))
    if (@($cur -split ';' | Where-Object { $_.Trim() -and (Format-DirKey ([Environment]::ExpandEnvironmentVariables($_))) -eq $want }).Count -eq 0) {
      $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString
      if ($null -ne $key.GetValue('Path') -and $key.GetValueKind('Path') -eq [Microsoft.Win32.RegistryValueKind]::String) { $kind = [Microsoft.Win32.RegistryValueKind]::String }
      $key.SetValue('Path', ((@($cur -split ';' | Where-Object { $_.Trim() }) + $dir) -join ';'), $kind)
      $changed = $true
    }
  } finally { $key.Close() }
  if ($subKey -eq 'Environment' -and @($env:Path -split ';' | Where-Object { $_.Trim() -and (Format-DirKey $_) -eq (Format-DirKey $dir) }).Count -eq 0) { $env:Path = "$env:Path;$dir" }
  if ($changed) { if ($notify) { & $notify } elseif ($subKey -eq 'Environment') { [void](Send-EnvironmentChange) } }
  return $changed
}

# Removes the Kotlin language server the old installer put under $root (<root>\<version>, and the shim folder <root>\bin with
# kotlin-lsp.cmd) and the shim folder from the user Path. Returns what it removed.
function Remove-KotlinLsp([string]$root, [string]$subKey = 'Environment') {
  $done = @()
  if (Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force; $done += $root }
  if (Remove-UserPathEntry (Join-Path $root 'bin') $subKey) { $done += "$(Join-Path $root 'bin') (user Path entry)" }
  return $done
}

# clean_slate.py edits ~/.claude.json (drops claudeInChromeDefaultEnabled and every project's disabledMcpServers) and takes
# the keys the retired mcp_off.py and chrome_off.py kept out of the state file. $python runs Python (a scriptblock that gets
# the arguments). Returns Ok and the lines the script printed.
function Clear-ClaudeJson([string]$script, [string]$claudeJson, [string]$statePath, [scriptblock]$python = { & python -S @args }) {
  $global:LASTEXITCODE = 0
  $out = @(& $python $script $claudeJson $statePath 2>&1 | ForEach-Object { "$_" })
  [pscustomobject]@{ Ok = ($LASTEXITCODE -eq 0); Lines = $out }
}

# Which reset steps are finished: the state file's "cleanSlateSteps" maps a step's name to the reset id. A run that repeats
# the reset after a failure skips the finished steps, so what was added since (a new CLAUDE.md, an agent, a settings key,
# a connector switched off) stays and only the failed steps run again. A finished reset drops the map for "cleanSlate".
function Test-CleanSlateStep([string]$statePath, [string]$id, [string]$name) {
  $steps = Get-StateValue $statePath 'cleanSlateSteps'
  return ($null -ne $steps -and $null -ne $steps.PSObject.Properties[$name] -and [string]$steps.PSObject.Properties[$name].Value -eq $id)
}

function Set-CleanSlateStep([string]$statePath, [string]$id, [string]$name) {
  $steps = Get-StateValue $statePath 'cleanSlateSteps'
  if ($steps -isnot [System.Management.Automation.PSCustomObject]) { $steps = [pscustomobject]@{} }
  $steps | Add-Member -NotePropertyName $name -NotePropertyValue $id -Force
  Set-StateValue $statePath 'cleanSlateSteps' $steps
}

# Removes one key of the state file and keeps every other key.
function Remove-StateValue([string]$statePath, [string]$name) {
  if (-not (Test-Path -LiteralPath $statePath)) { return }
  $state = Read-Utf8 $statePath | ConvertFrom-Json
  if ($state -and $state.PSObject.Properties[$name]) {
    $state.PSObject.Properties.Remove($name)
    Write-Utf8NoBom $statePath (($state | ConvertTo-Json -Depth 20) + "`n")
  }
}

# The whole reset, once per PC. Returns Skipped (the state file already holds $id), Lines (Text, Kind: info, none or warn),
# and Failures. Each step is tried even when an earlier one fails. A step that adds no failure is recorded as done and does
# not run again (Set-CleanSlateStep); "cleanSlate" is written once every step is done.
function Invoke-CleanSlate([string]$id, [string]$claudeDir, [string]$claudeJson, [string]$statePath, [string]$repoDir, $template,
                           [string]$kotlinRoot, [string]$pyScript, [scriptblock]$claude = { & claude @args },
                           [scriptblock]$python = { & python -S @args }, [string]$pathSubKey = 'Environment',
                           [string]$setupPlugin = '') {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  $cleanSlateSkills = @('underwater-photoshop', 'find-skills', 'codex')   # folders under ~/.claude/skills; photo-edit is a folder of ~/.claude itself
  $keepMarketplace = 'claude-plugins-official'
  $r = [pscustomobject]@{ Skipped = $false; Lines = (New-Object 'System.Collections.Generic.List[object]'); Failures = (New-Object 'System.Collections.Generic.List[string]') }
  if ((Get-StateValue $statePath 'cleanSlate') -eq $id) { $r.Skipped = $true; return $r }
  $line = { param([string]$text, [string]$kind = 'info') $r.Lines.Add([pscustomobject]@{ Text = $text; Kind = $kind }) }
  # Runs one step's body unless an earlier run finished it, and records it as done when the body adds no failure.
  $step = {
    param([string]$stepName, [string]$label, [scriptblock]$body)
    if (Test-CleanSlateStep $statePath $id $stepName) { & $line "${label}: done by an earlier run" 'none'; return }
    $before = $r.Failures.Count
    try { & $body } catch { $r.Failures.Add("clean slate: ${label}: $($_.Exception.Message)") }
    if ($r.Failures.Count -eq $before) {
      try { Set-CleanSlateStep $statePath $id $stepName } catch { $r.Failures.Add("clean slate: ${label}: done, but not recorded in the state file: $($_.Exception.Message)") }
    }
  }

  # 1. Plugins at user scope, but $setupPlugin, which the setup keeps on there (Install-UserPlugin); the others are
  # listed with the command to run in their project, but $setupPlugin at project scope, which the setup uninstalls itself.
  & $step 'plugins' 'plugins' {
    $failed = New-Object 'System.Collections.Generic.List[string]'
    $pl = Remove-AllUserPlugins $claude $failed $setupPlugin
    foreach ($p in $pl.Removed) { & $line "uninstalled plugin $p" }
    foreach ($p in $pl.Kept) { & $line "plugin $p is the setup's own, at user scope; kept" 'none' }
    foreach ($e in $pl.Elsewhere) {
      if ($setupPlugin -and $e.Id -eq $setupPlugin -and $e.Scope -eq 'project') {
        & $line "plugin $($e.Id) is the setup's own, at project scope in $($e.Path); the setup uninstalls it there and keeps it at user scope" 'none'
        continue
      }
      & $line "plugin $($e.Id) is installed at $($e.Scope) scope in $($e.Path); not touched, though step 2 removes its marketplace. To remove it: cd `"$($e.Path)`"; claude plugin uninstall $($e.Id) --scope $($e.Scope)" 'warn'
    }
    foreach ($f in $failed) { $r.Failures.Add("clean slate: $f"); & $line "failed: $f" 'warn' }
    if ($pl.Removed.Count -eq 0 -and $pl.Elsewhere.Count -eq 0 -and $pl.Kept.Count -eq 0 -and $failed.Count -eq 0) { & $line 'no user plugins to uninstall' 'none' }
  }

  # 2. Marketplaces
  & $step 'marketplaces' 'marketplaces' {
    $failed = New-Object 'System.Collections.Generic.List[string]'
    $gone = @(Remove-Marketplaces $claude (Join-Path $claudeDir 'plugins\known_marketplaces.json') $keepMarketplace $failed)
    foreach ($n in $gone) { & $line "removed marketplace $n" }
    foreach ($f in $failed) { $r.Failures.Add("clean slate: $f"); & $line "failed: $f" 'warn' }
    if ($gone.Count -eq 0 -and $failed.Count -eq 0) { & $line "no marketplace besides $keepMarketplace" 'none' }
  }

  # 3. Custom agents and the global CLAUDE.md
  & $step 'agents' 'agents and CLAUDE.md' {
    $gone = @(Remove-ClaudeAgentsAndRules $claudeDir)
    foreach ($n in $gone) { & $line "deleted ~/.claude/$n" }
    if ($gone.Count -eq 0) { & $line 'no custom agents or ~/.claude/CLAUDE.md' 'none' }
  }

  # 4. Skill folders of retired things
  & $step 'skills' 'skill folders' {
    $gone = @(Remove-NamedFolders $cleanSlateSkills (Join-Path $claudeDir 'skills') | ForEach-Object { "skills/$_" }) + @(Remove-NamedFolders @('photo-edit') $claudeDir)
    foreach ($n in $gone) { & $line "deleted ~/.claude/$n" }
    if ($gone.Count -eq 0) { & $line 'no retired skill folders' 'none' }
  }

  # 5. Kotlin language server
  & $step 'kotlin' 'Kotlin language server' {
    $gone = @(Remove-KotlinLsp $kotlinRoot $pathSubKey)
    foreach ($n in $gone) { & $line "removed Kotlin language server: $n" }
    if ($gone.Count -eq 0) { & $line 'no Kotlin language server' 'none' }
  }

  # 6. ~/.claude.json and the state file
  & $step 'claudeJson' 'clean_slate.py' {
    $cj = Clear-ClaudeJson $pyScript $claudeJson $statePath $python
    foreach ($l in $cj.Lines) { if ($l.Trim()) { & $line $l.Trim() } }
    if (-not $cj.Ok) { $r.Failures.Add("clean slate: clean_slate.py failed: $($cj.Lines -join ' ')") }
  }

  # 7. settings.json, fresh from the template (the CLI may have rewritten it while uninstalling, so this goes last)
  & $step 'settings' 'settings.json' {
    $fresh = Merge-ClaudeSettings ([pscustomobject]@{}) $template $repoDir
    $settingsFile = Join-Path $claudeDir 'settings.json'
    New-Item -ItemType Directory -Force (Split-Path $settingsFile) | Out-Null
    Write-Utf8NoBom $settingsFile (($fresh | ConvertTo-Json -Depth 20) + "`n")
    & $line 'wrote ~/.claude/settings.json fresh from the template'
  }

  if ($r.Failures.Count -eq 0) {
    Set-StateValue $statePath 'cleanSlate' $id
    Remove-StateValue $statePath 'cleanSlateSteps'
  }
  return $r
}

# ---- The global rules file ----
# The repo's global/CLAUDE.md is the one user-level rules file, written to ~/.claude/CLAUDE.md on every run after the clean
# slate (whose step 3 deletes the old one, once per PC). The installer copies whatever the source holds.

# $dest (~/.claude/CLAUDE.md) against $source (the repo's global/CLAUDE.md), byte for byte: 'same', 'missing' (no $dest),
# 'differs', or 'no source' (the clone has no global/CLAUDE.md). Reads only, so -Check uses it.
function Get-GlobalRulesState([string]$source, [string]$dest) {
  if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { return 'no source' }
  if (-not (Test-Path -LiteralPath $dest -PathType Leaf)) { return 'missing' }
  $want = [Convert]::ToBase64String([IO.File]::ReadAllBytes($source))
  $have = [Convert]::ToBase64String([IO.File]::ReadAllBytes($dest))
  if ($want -ceq $have) { return 'same' }
  return 'differs'
}

# Copies $source over $dest when $dest is missing or differs. The file it replaces goes to $backupDir\CLAUDE.md first (the
# run's backup folder; step 1's copy, when there is one, is the same file and is kept). Returns the state it found (see
# Get-GlobalRulesState): 'same' and 'no source' write nothing.
function Install-GlobalRules([string]$source, [string]$dest, [string]$backupDir) {
  $state = Get-GlobalRulesState $source $dest
  if ($state -eq 'differs') {
    $copy = Join-Path $backupDir 'CLAUDE.md'
    if (-not (Test-Path -LiteralPath $copy)) {
      New-Item -ItemType Directory -Force $backupDir | Out-Null
      Copy-Item -LiteralPath $dest -Destination $copy
    }
  }
  if ($state -eq 'missing' -or $state -eq 'differs') {
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    Copy-Item -LiteralPath $source -Destination $dest -Force
  }
  return $state
}

# ---- Saved workflows ----
# Each workflows/*.js is a saved Claude Code workflow, written to ~/.claude/workflows/ on every run: Claude Code (2.1.332)
# loads a user-level workflow from ~/.claude/workflows/*.js (only .js, at most 512 KiB, named by its meta.name, CRLF
# normalised on load), and a project's .claude/workflows/ wins over it. The installer owns only the files named as the
# repo's: another file there is the user's, and is never changed or deleted.

# Each *.js file at the top of $sourceDir (the repo's workflows/) against $destDir's file of the same name, byte for byte:
# Name, Source, Dest and State ('same', 'missing' or 'differs'). Nothing for a clone with no workflows/. Reads only, so
# -Check uses it.
function Get-WorkflowsState([string]$sourceDir, [string]$destDir) {
  if (-not (Test-Path -LiteralPath $sourceDir -PathType Container)) { return }
  foreach ($f in @(Get-ChildItem -LiteralPath $sourceDir -File | Where-Object { $_.Extension -eq '.js' } | Sort-Object Name)) {
    $dest = Join-Path $destDir $f.Name
    $state = 'missing'
    if (Test-Path -LiteralPath $dest -PathType Leaf) {
      $want = [Convert]::ToBase64String([IO.File]::ReadAllBytes($f.FullName))
      $have = [Convert]::ToBase64String([IO.File]::ReadAllBytes($dest))
      $state = if ($want -ceq $have) { 'same' } else { 'differs' }
    }
    [pscustomobject]@{ Name = $f.Name; Source = $f.FullName; Dest = $dest; State = $state }
  }
}

# Copies each of the repo's workflows that is missing or differs into $destDir (overwriting only that file). Returns the
# states it found (see Get-WorkflowsState): a second run finds them all 'same' and writes nothing.
function Install-Workflows([string]$sourceDir, [string]$destDir) {
  $found = @(Get-WorkflowsState $sourceDir $destDir)
  foreach ($w in $found) {
    if ($w.State -eq 'same') { continue }
    New-Item -ItemType Directory -Force $destDir | Out-Null
    Copy-Item -LiteralPath $w.Source -Destination $w.Dest -Force
  }
  return $found
}

# The `Saved workflows` row from Get-WorkflowsState's list: Actual (each file and its state) and Ok (every one 'same').
function Get-WorkflowsRow([object[]]$states) {
  $list = @($states | Where-Object { $_ })
  if ($list.Count -eq 0) { return [pscustomobject]@{ Actual = 'no workflows/*.js in this clone'; Ok = $true } }
  $actual = @($list | ForEach-Object { "$($_.Name) $($_.State)" }) -join '; '
  [pscustomobject]@{ Actual = $actual; Ok = (@($list | Where-Object { $_.State -ne 'same' }).Count -eq 0) }
}

# ---- git ----
# Runs $git (a scriptblock that gets the arguments, so the tests pass their own) with $gitArgs. Returns Code (the exit
# code), Lines and Text (stdout's lines, and joined: the only output any caller parses), and Message (stdout and stderr
# joined in order, for a failure's reason); never throws. Git for Windows writes warnings to stderr on a clean clone
# (an LF/CRLF notice), so stderr is never read as output: one such line once made a clean wiki read as dirty.
# git and gh write UTF-8, and both engines decode a native command's output in [Console]::OutputEncoding, an OEM code
# page by default, so the call runs with it at UTF-8 and the console's own is put back after: a non-ASCII GitHub name
# was mangled before Set-RepoIdentity stored it, for good, and Get-GitIdentity mangled it again on the way to the wiki.
# The claude CLI's JSON lists are read through it too: under code page 437 a clone path's e-acute came back as two box
# characters, so an installed plugin read missing (#115).
function Invoke-Git([scriptblock]$git, [string[]]$gitArgs) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  $global:LASTEXITCODE = 0
  $savedEnc = [Console]::OutputEncoding
  try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $all = @(& $git @gitArgs 2>&1)   # a native command's stderr lines arrive as ErrorRecords, stdout's as strings
  } finally { [Console]::OutputEncoding = $savedEnc }
  $lines = @($all | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_" })
  [pscustomobject]@{ Code = $LASTEXITCODE; Lines = $lines; Text = ($lines -join ' ').Trim(); Message = (@($all | ForEach-Object { "$_" }) -join ' ').Trim() }
}

# The checkout that owns $repoDir's .git folder: for a worktree (its .git is a file) the main checkout, found through
# git's common dir; otherwise $repoDir itself, as for a folder that is no clone. Reads only.
function Get-MainCheckout([string]$repoDir, [scriptblock]$git = { & git @args }) {
  $main = $repoDir
  if (Test-Path -LiteralPath (Join-Path $repoDir '.git')) {
    $c = Invoke-Git $git @('-C', $repoDir, 'rev-parse', '--path-format=absolute', '--git-common-dir')
    if ($c.Code -eq 0 -and $c.Text) {
      $common = [IO.Path]::GetFullPath($c.Text)
      if ((Split-Path $common -Leaf) -eq '.git') { $main = Split-Path $common }
    }
  }
  return [IO.Path]::GetFullPath($main)
}

# True when $path is $root or a path under it, whatever its case, slashes or trailing slash. Reads nothing on disk, so a
# path that no longer exists (a removed worktree) still matches.
function Test-UnderFolder([string]$path, [string]$root) {
  if (-not $path -or -not $root) { return $false }
  try {
    $p = [IO.Path]::GetFullPath(($path -replace '/', '\')).TrimEnd('\')
    $f = [IO.Path]::GetFullPath(($root -replace '/', '\')).TrimEnd('\')
  } catch { return $false }
  return ($p -ieq $f) -or $p.StartsWith($f + '\', [StringComparison]::OrdinalIgnoreCase)
}

# ---- Lint tools ----
# The builders' check hooks lint every edit: ruff for Python and Biome for the mod's TypeScript, so both are on every PC.
# ruff comes from winget; Biome is the repo's pinned devDependency, installed into node_modules by `npm ci` (the main
# checkout's, which every worktree uses). $ruff, $winget, $npm and $biome run the CLIs (scriptblocks that get the
# arguments; $biome gets the folder whose node_modules it runs first), so the tests pass fakes.

# The version $ruff prints ('ruff 0.17.1' gives '0.17.1'), or '' when ruff is missing or fails.
function Get-RuffVersion([scriptblock]$ruff) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  try {
    $global:LASTEXITCODE = 0
    $out = (& $ruff --version 2>&1 | Out-String).Trim()
  } catch { return '' }
  if ($LASTEXITCODE -ne 0) { return '' }
  $m = [regex]::Match($out, '^ruff (\d+(\.\d+)+)')
  if ($m.Success) { return $m.Groups[1].Value }
  return ''
}

# What a winget install that exits -1978335107 (0x8A15007D, APPINSTALLER_CLI_ERROR_ADMIN_CONTEXT_ACTION_PROHIBITED)
# tells the user about $name, a user-scope package (#197 live check, 2026-12-05; agent-wiki
# shared/notes/windows/2026-12-05-winget-portable-admin-context.md). winget refuses those from an elevated token, so
# the code is matched, never its text (the PC's language). $elevated (this run's own token) picks the wording: an
# elevated run is the user's terminal; otherwise something elevated winget alone (winget-cli #6701). The install never
# skips such a package itself: with UAC off (EnableLUA=0) the token is an administrator's and winget installs it fine.
# No command is named: Claude Code may run the install, or the user from any shell.
function Get-WingetAdminRefusal([string]$name, [bool]$elevated) {
  if ($elevated) {
    return "${name}: the install runs as administrator, and winget installs $name only for your user from a normal terminal: open one without admin and run the install again"
  }
  return "${name}: winget ran as administrator (0x8A15007D) though the install does not (an auto-elevation tool can do that), and winget installs $name only for your user from a normal terminal: run the install again where winget is not elevated"
}

# Installs ruff through winget when $ruff finds none, then runs $refreshPath (winget's PATH entry is only in the
# registry) and reads the version again. Returns Action ('none', 'installed', 'refused' (winget's 0x8A15007D:
# astral-sh.ruff is a user-scope portable, refused from an administrator token) or 'failed'), Version and Error.
# $elevated (this run holds an administrator token) only picks the refusal's wording, Get-WingetAdminRefusal's.
function Install-Ruff([scriptblock]$ruff, [scriptblock]$winget, [scriptblock]$refreshPath = {}, [bool]$elevated = $false) {
  $r = [pscustomobject]@{ Action = 'none'; Version = (Get-RuffVersion $ruff); Error = '' }
  if ($r.Version) { return $r }
  $ErrorActionPreference = 'Continue'
  $code = $null
  try {
    $global:LASTEXITCODE = 0
    $out = @(& $winget install --id astral-sh.ruff -e --silent --accept-package-agreements --accept-source-agreements 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    $code = $LASTEXITCODE
  } catch { $out = @($_.Exception.Message) }
  & $refreshPath
  $r.Version = Get-RuffVersion $ruff
  if ($r.Version) { $r.Action = 'installed' }
  elseif ($code -eq -1978335107) { $r.Action = 'refused'; $r.Error = Get-WingetAdminRefusal 'ruff' $elevated }
  else { $r.Action = 'failed'; $r.Error = "winget install astral-sh.ruff gave no ruff: $(@($out)[-1])" }
  return $r
}

# The folder whose node_modules holds the Biome the edit check runs, found as .claude/hooks/check_edit.py's find_biome
# finds it: the clone's own node_modules\@biomejs\biome\bin\biome, else (a worktree, whose gitignored node_modules is
# empty) the main checkout's. With neither, the main checkout, where `npm ci` belongs, so a worktree never gets one.
function Get-BiomeDir([string]$repoDir, [scriptblock]$git = { & git @args }) {
  $main = Get-MainCheckout $repoDir $git
  foreach ($dir in @($repoDir, $main)) {
    if (Test-Path -LiteralPath (Join-Path $dir 'node_modules\@biomejs\biome\bin\biome') -PathType Leaf) { return $dir }
  }
  return $main
}

# Biome in the folder Get-BiomeDir picks (Dir): the version that folder's package.json pins exactly (Want;
# package-lock.json holds the same one, and its "" key is one ConvertFrom-Json refuses), the one its node_modules runs
# (Have, read from $biome <Dir> --version), and State: 'ok' (both the same, and the script check_edit.py runs is there),
# 'differs' or 'missing'. Reads only, so -Check uses it.
function Get-BiomeState([string]$repoDir, [scriptblock]$biome, [scriptblock]$git = { & git @args }) {
  $dir = Get-BiomeDir $repoDir $git
  $s = [pscustomobject]@{ State = 'missing'; Want = ''; Have = ''; Dir = $dir }
  $deps = (Read-Utf8 (Join-Path $dir 'package.json') | ConvertFrom-Json).devDependencies
  if ($deps -and $deps.PSObject.Properties['@biomejs/biome']) { $s.Want = [string]$deps.'@biomejs/biome' }
  $ErrorActionPreference = 'Continue'
  try {
    $global:LASTEXITCODE = 0
    $out = (& $biome $dir --version 2>&1 | Out-String).Trim()
    $m = [regex]::Match($out, 'Version:\s*(\S+)')
    if ($LASTEXITCODE -eq 0 -and $m.Success) { $s.Have = $m.Groups[1].Value }
  } catch { }
  if (-not $s.Have -or -not (Test-Path -LiteralPath (Join-Path $dir 'node_modules\@biomejs\biome\bin\biome') -PathType Leaf)) { $s.State = 'missing' }
  elseif ($s.Have -ne $s.Want) { $s.State = 'differs' }
  else { $s.State = 'ok' }
  return $s
}

# Runs `npm ci` in Get-BiomeState's Dir when Biome is not the pinned one (a second run runs nothing). Returns the state it
# found (State, Want, Have, Dir), Action ('none', 'installed' or 'failed') and Error.
function Install-Biome([string]$repoDir, [scriptblock]$biome, [scriptblock]$npm, [scriptblock]$git = { & git @args }) {
  $s = Get-BiomeState $repoDir $biome $git
  $r = [pscustomobject]@{ State = $s.State; Want = $s.Want; Have = $s.Have; Dir = $s.Dir; Action = 'none'; Error = '' }
  if ($s.State -eq 'ok') { return $r }
  $ErrorActionPreference = 'Continue'
  Push-Location -LiteralPath $s.Dir
  try {
    $global:LASTEXITCODE = 0
    $out = @(& $npm ci --no-audit --no-fund 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    $code = $LASTEXITCODE
  } catch { $out = @($_.Exception.Message); $code = 1 }
  finally { Pop-Location }
  $after = Get-BiomeState $repoDir $biome $git
  if ($code -eq 0 -and $after.State -eq 'ok') { $r.Action = 'installed' }
  else { $r.Action = 'failed'; $r.Error = "npm ci in $($s.Dir) left Biome $($after.State) (want $($after.Want)): $(@($out)[-1])" }
  return $r
}

# ---- The designer's tools ----
# The command-line tools the designer's skills run (#197): resvg, ImageMagick 7, Inkscape, svgo, pastel and the vtracer
# CLI, each installed when missing and left as it is when present, by the route platform-scout confirmed on 2026-12-04
# (agent-wiki shared/notes/windows/2026-12-04-designer-local-tools-install.md). Photoshop is the user's own install:
# this script only reads which one is newest, and never installs or updates it.

# One entry per tool: Name (its row), Command (looked up on PATH), Paths (where its route puts it, wildcards allowed: a
# process started before the install has a stale PATH, and pastel's winget install makes no link), Route ('winget',
# 'npm' or 'zip'), Id, and Scope ('machine' for the two winget packages that have only a machine installer).
# $localAppData, $programFiles and $appData are the machine's folders, so the tests pass scratch ones.
function Get-DesignerTools([string]$localAppData, [string]$programFiles, [string]$appData) {
  $links = Join-Path $localAppData 'Microsoft\WinGet\Links'
  @(
    [pscustomobject]@{ Name = 'resvg'; Command = 'resvg'; Paths = @(Join-Path $links 'resvg.exe'); Route = 'winget'; Id = 'linebender.resvg'; Scope = '' }
    # Any ImageMagick 7 counts (its folder is ImageMagick-<version>-<build>), whichever package put it there: only this
    # one id is ever installed, so a PC never gets a second copy. One that is there is upgraded in place (Upgrade):
    # `winget upgrade` of this id, never an install beside it.
    [pscustomobject]@{ Name = 'ImageMagick 7'; Command = 'magick'; Paths = @(Join-Path $programFiles 'ImageMagick-7*\magick.exe'); Route = 'winget'; Id = 'ImageMagick.ImageMagick'; Scope = 'machine'; Upgrade = $true }
    # inkscape.com, the console wrapper PowerShell waits for (inkscape.exe returns at once); the install puts it on no PATH.
    [pscustomobject]@{ Name = 'Inkscape'; Command = 'inkscape.com'; Paths = @(Join-Path $programFiles 'Inkscape\bin\inkscape.com'); Route = 'winget'; Id = 'Inkscape.Inkscape'; Scope = 'machine' }
    # pastel's package has no command alias, so winget makes no link: the exe stays in a folder named after its version.
    [pscustomobject]@{ Name = 'pastel'; Command = 'pastel'; Paths = @(Join-Path $localAppData 'Microsoft\WinGet\Packages\sharkdp.pastel_*\*\pastel.exe'); Route = 'winget'; Id = 'sharkdp.pastel'; Scope = '' }
    # A global npm package, in npm's default prefix (%APPDATA%\npm) unless the PATH finds it elsewhere.
    [pscustomobject]@{ Name = 'svgo'; Command = 'svgo'; Paths = @(Join-Path $appData 'npm\svgo.cmd'); Route = 'npm'; Id = 'svgo'; Scope = '' }
    # No winget package, and a fresh PC has no cargo: the release's CLI zip (one vtracer.exe at its root), checked against
    # the SHA-256 GitHub lists for that asset, into designer-tools\bin, which goes on the user Path.
    [pscustomobject]@{ Name = 'vtracer'; Command = 'vtracer'; Paths = @(Join-Path $localAppData 'designer-tools\bin\vtracer.exe'); Route = 'zip'; Id = 'https://github.com/visioncortex/vtracer/releases/download/1.0.0/vtracer-x86_64-pc-windows-msvc.zip'; Scope = ''; Sha256 = '3aa7a15f816c75d551915c743c01a5b44f042c632a193dd1b2738def5cff2008' }
  )
}

# Where $tool is: the first match of its Command on PATH ($which gets the name and returns a path or nothing), else the
# newest match of its Paths. '' when neither finds it. Reads only, so -Check uses it.
# Newest by the numbers in the folder names, compared as numbers (each run of digits padded to 20), so 7.1.10 beats 7.1.9.
function Find-DesignerTool([pscustomobject]$tool, [scriptblock]$which) {
  $onPath = @(& $which $tool.Command | Where-Object { $_ })
  if ($onPath.Count) { return [string]$onPath[0] }
  foreach ($p in @($tool.Paths)) {
    $hit = @(Get-Item -Path $p -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer } |
      Sort-Object { [regex]::Replace($_.FullName, '\d+', { $args[0].Value.PadLeft(20, '0') }) } -Descending)
    if ($hit.Count) { return $hit[0].FullName }
  }
  return ''
}

# Installs $tool by its Route when Find-DesignerTool finds none, or, for a tool marked Upgrade that it finds, runs
# `winget upgrade` of its id; then runs $refreshPath (an installer's PATH entry is only in the registry) and looks again.
# $winget and $npm run the CLIs (scriptblocks that get the arguments). Returns Name, Action ('none', 'installed',
# 'upgraded', 'kept' (an upgrade failed and the copy that was there stays), 'refused' (winget's 0x8A15007D: a
# user-scope package from an administrator token) or 'failed'), Path, Error and Note (why an upgrade changed nothing).
# $elevated (this run holds an administrator token) only picks the refusal's wording, Get-WingetAdminRefusal's: winget
# decides. The user's call: no `--scope machine` for the user-scope tools.
function Install-DesignerTool([pscustomobject]$tool, [scriptblock]$which, [scriptblock]$winget, [scriptblock]$npm,
                              [scriptblock]$download, [scriptblock]$addPath, [scriptblock]$refreshPath = {},
                              [bool]$elevated = $false) {
  $r = [pscustomobject]@{ Name = $tool.Name; Action = 'none'; Path = (Find-DesignerTool $tool $which); Error = ''; Note = '' }
  if ($r.Path -and -not $tool.Upgrade) { return $r }
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  if ($r.Path) {
    # Upgraded in place by its own id, never installed beside: an upgrade that fails keeps the copy that is there.
    $was = $r.Path
    try {
      $global:LASTEXITCODE = 0
      $out = @(& $winget upgrade -e --id $tool.Id --source winget --silent --accept-package-agreements --accept-source-agreements --disable-interactivity 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
      $code = $LASTEXITCODE
    } catch { $out = @($_.Exception.Message); $code = $null }
    # winget's codes on 2026-12-04: no newer version (0x8A15002B), and no install of this id to upgrade (0x8A150014).
    if ($code -eq -1978335189) { $r.Note = 'no newer version'; return $r }
    if ($code -eq -1978335212) { $r.Note = "not from winget's $($tool.Id), so kept as it is"; return $r }
    & $refreshPath
    $r.Path = Find-DesignerTool $tool $which
    if (-not $r.Path) { $r.Action = 'failed'; $r.Error = "winget upgrade $($tool.Id) left no $($tool.Name): $(@($out)[-1])" }
    elseif ($code -eq 0) { $r.Action = 'upgraded' }
    else { $r.Action = 'kept'; $r.Error = "winget upgrade $($tool.Id) failed ($(@($out)[-1])), so $($tool.Name) stays as it was: $was" }
    return $r
  }
  $what = ''
  $code = $null   # winget's exit code; set only by the winget route
  try {
    $global:LASTEXITCODE = 0
    if ($tool.Route -eq 'npm') {
      $what = "npm install -g $($tool.Id)"
      $out = @(& $npm install -g $tool.Id 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    } elseif ($tool.Route -eq 'zip') {
      # Downloaded and unpacked beside the bin folder, which gets the exe only once the hash matches.
      $what = "the $($tool.Name) zip $($tool.Id)"
      $out = @()
      $exe = @($tool.Paths)[0]
      $bin = Split-Path $exe
      $stage = Join-Path (Split-Path $bin) ('download-' + [guid]::NewGuid().ToString('N'))
      New-Item -ItemType Directory -Force -Path $stage -ErrorAction Stop | Out-Null
      try {
        $zip = Join-Path $stage 'tool.zip'
        & $download $tool.Id $zip
        # .NET's SHA-256 and zip reader, not Get-FileHash and Expand-Archive, which are module commands a PC's broken
        # PSModulePath can hide from Windows PowerShell 5.1.
        $sha = [Security.Cryptography.SHA256]::Create()
        $fs = [IO.File]::OpenRead($zip)
        try { $hash = [BitConverter]::ToString($sha.ComputeHash($fs)) -replace '-', '' } finally { $fs.Dispose(); $sha.Dispose() }
        if ($hash -ne $tool.Sha256) { throw "its SHA-256 is $hash, not the pinned $($tool.Sha256)" }   # -ne ignores case
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, (Join-Path $stage 'unpacked'))
        New-Item -ItemType Directory -Force -Path $bin -ErrorAction Stop | Out-Null
        Copy-Item -LiteralPath (Join-Path $stage ('unpacked\' + (Split-Path $exe -Leaf))) -Destination $bin -ErrorAction Stop
        & $addPath $bin
      } finally { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }
    } else {
      $a = @('install', '-e', '--id', $tool.Id)
      if ($tool.Scope) { $a += @('--scope', $tool.Scope) }
      $a += @('--source', 'winget', '--silent', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')
      $what = "winget install $($tool.Id)"
      $out = @(& $winget @a 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
      $code = $LASTEXITCODE
    }
  } catch { $out = @($_.Exception.Message) }
  & $refreshPath
  $r.Path = Find-DesignerTool $tool $which
  if ($r.Path) { $r.Action = 'installed' }
  elseif ($code -eq -1978335107) { $r.Action = 'refused'; $r.Error = Get-WingetAdminRefusal $tool.Name $elevated }
  else { $r.Action = 'failed'; $r.Error = "$what gave no $($tool.Name): $(@($out)[-1])" }
  return $r
}

# The `Same experience` row for $tool, found at $path ('' when Find-DesignerTool found none): a FAIL while it is missing.
function Get-DesignerToolRow([pscustomobject]$tool, [string]$path) {
  [pscustomobject]@{
    Name = $tool.Name; Expected = "$($tool.Command) on PATH, or $(@($tool.Paths)[0])"
    Actual = $(if ($path) { $path } else { 'not found' }); Status = $(if ($path) { 'ok' } else { 'FAIL' })
  }
}

# The Photoshop row: the newest versioned ProgID (Photoshop.Application.<n>, highest n) among $classNames, the key names
# under HKLM's and HKCU's Software\Classes. The designer calls Photoshop through it, since the version-independent key
# can be missing (2026-12-04). A ProgID counts only when its exe is there, by the rule of Get-LatestPhotoshopProgId in
# skills/designer-photoshop/scripts/PsCom.ps1: $serverOf gets the ProgID and returns its CLSID's LocalServer32 command
# (or nothing), which may be quoted and carry switches. A side-by-side uninstall can leave a ProgID whose exe is gone.
# A PC with none reads `kept`: Photoshop is the user's own install, never this script's.
function Get-PhotoshopRow([string[]]$classNames, [scriptblock]$serverOf) {
  $best = $null
  foreach ($n in @($classNames)) {
    $m = [regex]::Match([string]$n, '^Photoshop\.Application\.(\d+)$', 'IgnoreCase')
    if (-not $m.Success -or ($null -ne $best -and [long]$m.Groups[1].Value -le [long]$best.Groups[1].Value)) { continue }
    $server = [string](@(& $serverOf $m.Value) | Select-Object -First 1)
    if ($server -match '^\s*"([^"]+)"') { $exe = $Matches[1] } else { $exe = ($server -split '\s+/')[0].Trim() }
    if ($exe -and (Test-Path -LiteralPath $exe -PathType Leaf)) { $best = $m }
  }
  [pscustomobject]@{
    Name = 'Photoshop'; Expected = 'Photoshop.Application.<n> registered with its exe there (the newest)'
    Actual = $(if ($best) { $best.Value } else { 'not installed' }); Status = $(if ($best) { 'ok' } else { 'kept' })
  }
}

# ---- The designer's local tools ----
# Python 3.13 with rembg under it (background removal), and Playwright with its Chromium (HTML capture) in a designer-tools
# folder, as proven on 2026-12-04 (#198). 3.13 is reached only through the py launcher (`py -3.13`): the setup's `python`
# stays what it was, so the install keeps 3.13 off PATH. $py, $winget, $npm, $npx and $node run the CLIs (scriptblocks
# that get the arguments), so the tests pass fakes. The first rembg run downloads its model, so none is fetched here.

# The version `py -3.13` runs ('3.13.17'), or '' when the launcher or the runtime is missing. '-3.13' is a string, never a
# number for PowerShell to format.
function Get-Py313Version([scriptblock]$py) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  try {
    $global:LASTEXITCODE = 0
    $out = (& $py '-3.13' -c 'import platform;print(platform.python_version())' 2>&1 | Out-String).Trim()
  } catch { return '' }
  if ($LASTEXITCODE -ne 0) { return '' }
  if ($out -match '^3\.13\.\d+$') { return $out }
  return ''
}

# Installs Python 3.13 for this user through winget when `py -3.13` finds none, then runs $refreshPath (a py launcher the
# install adds is only on the registry's PATH) and reads the version again. The override replaces the package's switches
# with its own user-scope ones but PrependPath=0: the default puts Python313 first on PATH, and `python` would become 3.13.
# Returns Action ('none', 'installed' or 'failed'), Version and Error.
function Install-Py313([scriptblock]$py, [scriptblock]$winget, [scriptblock]$refreshPath = {}) {
  $r = [pscustomobject]@{ Action = 'none'; Version = (Get-Py313Version $py); Error = '' }
  if ($r.Version) { return $r }
  $ErrorActionPreference = 'Continue'
  try {
    $global:LASTEXITCODE = 0
    $out = @(& $winget install -e --id Python.Python.3.13 --scope user --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity --override '/quiet InstallAllUsers=0 PrependPath=0' 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
  } catch { $out = @($_.Exception.Message) }
  & $refreshPath
  $r.Version = Get-Py313Version $py
  if ($r.Version) { $r.Action = 'installed' }
  else { $r.Action = 'failed'; $r.Error = "winget install Python.Python.3.13 gave no py -3.13: $(@($out)[-1])" }
  return $r
}

# The rembg version pip shows under `py -3.13` ('2.0.88'), or '' when it is missing or there is no 3.13.
function Get-RembgVersion([scriptblock]$py) {
  $ErrorActionPreference = 'Continue'
  try {
    $global:LASTEXITCODE = 0
    $out = (& $py '-3.13' -m pip show rembg 2>&1 | Out-String)
  } catch { return '' }
  if ($LASTEXITCODE -ne 0) { return '' }
  $m = [regex]::Match($out, '(?m)^Version:\s*(\S+)')
  if ($m.Success) { return $m.Groups[1].Value }
  return ''
}

# Installs rembg with its CPU runtime and its command line under `py -3.13` when pip shows none; never without 3.13.
# Returns Action ('none', 'installed' or 'failed'), Version and Error.
function Install-Rembg([scriptblock]$py) {
  $r = [pscustomobject]@{ Action = 'none'; Version = (Get-RembgVersion $py); Error = '' }
  if ($r.Version) { return $r }
  if (-not (Get-Py313Version $py)) { $r.Action = 'failed'; $r.Error = 'no Python 3.13 (py -3.13) to install rembg under'; return $r }
  $ErrorActionPreference = 'Continue'
  try {
    $global:LASTEXITCODE = 0
    $out = @(& $py '-3.13' -m pip install 'rembg[cpu,cli]' 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
  } catch { $out = @($_.Exception.Message) }
  $r.Version = Get-RembgVersion $py
  if ($r.Version) { $r.Action = 'installed' }
  else { $r.Action = 'failed'; $r.Error = "py -3.13 -m pip install rembg[cpu,cli] gave no rembg: $(@($out)[-1])" }
  return $r
}

# Playwright in $dir (its node_modules) and the Chromium it drives: Version (from its package.json, '' when it is not
# installed there), Browser (the Chromium Playwright names, run in $dir through $node, when that file is there: the shared
# %LOCALAPPDATA%\ms-playwright cache), Dir and State: 'ok', 'no chromium' or 'missing'. Reads only, so -Check uses it.
function Get-PlaywrightState([string]$dir, [scriptblock]$node) {
  $s = [pscustomobject]@{ State = 'missing'; Version = ''; Browser = ''; Dir = $dir }
  $pkg = Join-Path $dir 'node_modules\playwright\package.json'
  if (-not (Test-Path -LiteralPath $pkg -PathType Leaf)) { return $s }
  $s.Version = [string](Read-Utf8 $pkg | ConvertFrom-Json).version
  $s.State = 'no chromium'
  $ErrorActionPreference = 'Continue'
  Push-Location -LiteralPath $dir
  try {
    $global:LASTEXITCODE = 0
    $out = @(& $node -e 'console.log(require(''playwright'').chromium.executablePath())' 2>&1 | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] } | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    $code = $LASTEXITCODE
  } catch { $out = @(); $code = 1 }
  finally { Pop-Location }
  if ($code -eq 0 -and $out.Count -and (Test-Path -LiteralPath $out[-1] -PathType Leaf)) { $s.Browser = $out[-1]; $s.State = 'ok' }
  return $s
}

# Puts Playwright and its Chromium in $dir when Get-PlaywrightState finds them missing: the folder and a private
# package.json when there are none, `npm install playwright` when it is not there, then `npx playwright install chromium`,
# all run in $dir. Returns the state after (State, Version, Browser, Dir), Action ('none', 'installed' or 'failed') and Error.
function Install-Playwright([string]$dir, [scriptblock]$npm, [scriptblock]$npx, [scriptblock]$node) {
  $s = Get-PlaywrightState $dir $node
  $r = [pscustomobject]@{ State = $s.State; Version = $s.Version; Browser = $s.Browser; Dir = $dir; Action = 'none'; Error = '' }
  if ($s.State -eq 'ok') { return $r }
  New-Item -ItemType Directory -Force $dir | Out-Null
  $pkg = Join-Path $dir 'package.json'
  if (-not (Test-Path -LiteralPath $pkg)) { Write-Utf8NoBom $pkg "{`n  `"name`": `"designer-tools`",`n  `"private`": true`n}`n" }
  $ErrorActionPreference = 'Continue'
  $failed = ''
  Push-Location -LiteralPath $dir
  try {
    if ($s.State -eq 'missing') {
      $global:LASTEXITCODE = 0
      $out = @(& $npm install playwright --no-audit --no-fund 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
      if ($LASTEXITCODE -ne 0) { $failed = "npm install playwright in ${dir}: $(@($out)[-1])" }
    }
    if (-not $failed) {
      $global:LASTEXITCODE = 0
      $out = @(& $npx playwright install chromium 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
      if ($LASTEXITCODE -ne 0) { $failed = "npx playwright install chromium in ${dir}: $(@($out)[-1])" }
    }
  } catch { $failed = $_.Exception.Message }
  finally { Pop-Location }
  $after = Get-PlaywrightState $dir $node
  $r.State = $after.State; $r.Version = $after.Version; $r.Browser = $after.Browser
  if (-not $failed -and $after.State -eq 'ok') { $r.Action = 'installed' }
  else {
    $r.Action = 'failed'
    $r.Error = if ($failed) { $failed } else { "Playwright in $dir is still $($after.State) after npm and npx" }
  }
  return $r
}

# The same-experience rows for the three (Name, Expected, Actual, Status), each FAIL while its tool is missing. Reads only.
function Get-DesignerToolRows([scriptblock]$py, [string]$dir, [scriptblock]$node) {
  $rows = @()
  $pyVersion = Get-Py313Version $py
  $pyActual = if ($pyVersion) { $pyVersion } else { 'not found' }
  $rows += [pscustomobject]@{ Name = 'Python 3.13'; Expected = 'py -3.13 runs 3.13'; Actual = $pyActual; Status = $(if ($pyVersion) { 'ok' } else { 'FAIL' }) }
  $rembg = ''
  if ($pyVersion) { $rembg = Get-RembgVersion $py }
  $rembgActual = if ($rembg) { "rembg $rembg" } elseif ($pyVersion) { 'not found' } else { 'no Python 3.13' }
  $rows += [pscustomobject]@{ Name = 'rembg'; Expected = 'rembg under py -3.13'; Actual = $rembgActual; Status = $(if ($rembg) { 'ok' } else { 'FAIL' }) }
  try {
    $pw = Get-PlaywrightState $dir $node
    $pwActual = if ($pw.State -eq 'missing') { 'not found' } elseif ($pw.State -eq 'ok') { "$($pw.Version), Chromium found" } else { "$($pw.Version), no Chromium" }
  } catch { $pw = [pscustomobject]@{ State = 'unreadable' }; $pwActual = "unreadable: $($_.Exception.Message)" }
  $rows += [pscustomobject]@{ Name = 'Playwright'; Expected = "playwright and its Chromium in $dir"; Actual = $pwActual; Status = $(if ($pw.State -eq 'ok') { 'ok' } else { 'FAIL' }) }
  return $rows
}

# ---- The designer launcher ----
# The designer (#196, spec #182): the designer settings file, the `designer` command that starts the designer plugin's
# agent (#292, spec #285) with it, for every shell of the shell matrix, and the taste-notes folder in <OneDrive>\Claude.
# Each function takes the folders as parameters, so the tests run them on scratch ones.

# $path against $text, as UTF-8 without a BOM, byte for byte: 'same', 'missing' or 'differs'. Reads only.
function Get-TextFileState([string]$path, [string]$text) {
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return 'missing' }
  $want = [Convert]::ToBase64String([Text.UTF8Encoding]::new($false).GetBytes($text))
  $have = [Convert]::ToBase64String([IO.File]::ReadAllBytes($path))
  if ($want -ceq $have) { return 'same' }
  return 'differs'
}

# Writes $text to $path (UTF-8, no BOM, its folder made) when the file is missing or differs. Returns the state it found.
function Install-TextFile([string]$path, [string]$text) {
  $state = Get-TextFileState $path $text
  if ($state -ne 'same') {
    New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
    Write-Utf8NoBom $path $text
  }
  return $state
}

# The designer plugins (#201, spec #182), each as <name>@<marketplace>: installed at user scope and turned off there
# (Install-DesignerPlugins), so only a session the designer settings file turns them on in loads them. Matt Pocock's
# plugin left them in #291: it is on at user scope in every session (Install-UserPlugin).
function Get-DesignerPlugins { @('logo-design@logo-design-skill', 'frontend-design@claude-plugins-official') }

# The designer settings file, which the designer command passes to `claude --settings`. Effort comes from here: a main
# session started with --agent ignores the agent's own effort key (2.1.336). It turns the designer plugins on, which
# works over their user-scope off for that session alone (probed on 2.1.336, 2026-12-04).
function Get-DesignerSettingsText {
  $on = @(Get-DesignerPlugins | ForEach-Object { "    `"$_`": true" }) -join ",`n"
  "{`n  `"effortLevel`": `"high`",`n  `"enabledPlugins`": {`n$on`n  }`n}`n"
}

# The `Designer settings` row: $path (~/.claude/designer-settings.json) the same as Get-DesignerSettingsText. Reads only.
function Get-DesignerSettingsRow([string]$path) {
  $state = Get-TextFileState $path (Get-DesignerSettingsText)
  [pscustomobject]@{ Name = 'Designer settings'; Expected = "same as install.ps1 writes it, in $path"; Actual = $state; Status = $(if ($state -eq 'same') { 'ok' } else { 'FAIL' }) }
}

# $p as one POSIX shell word for the launchers' shell scripts: single-quoted, each ' written '\'', and each \ as /, so a
# C:/... path reaches claude.exe as it is.
function ConvertTo-PosixQuoted([string]$p) { "'" + ($p -replace '\\', '/').Replace("'", "'\''") + "'" }

# The two files of the `designer` command in $binDir, a folder on the user Path, each running
# `claude --agent designer:designer --settings <$settingsPath> --plugin-dir <$pluginDir>` (the designer plugin's agent,
# from the install's copy of the plugin, #292) with the arguments typed after it, or with /designer:loop when nothing
# was typed: a plugin agent's initialPrompt is ignored, and that positional prompt runs the skill as the first turn
# (2.1.346). designer.cmd, which cmd and both PowerShells run (a .ps1 would be blocked by a strict execution policy),
# and designer, a shell script Git Bash runs (bash finds no .cmd by its bare name; cmd and PowerShell skip a file with no
# extension). The .cmd jumps rather than using an if block, since a typed `)` would end the block, and never puts a
# typed word in an `if`: a word with its own " (which both PowerShells hand a batch file as it is) breaks the line it
# is compared in, so the .cmd sets the first word unquoted, with its quotes as typed, and tests only that it is
# defined (PR #300 review). Its variable stays local, and delayed expansion stays off, so a typed ! reaches claude.
# Path and Text of each.
function Get-DesignerLauncherFiles([string]$binDir, [string]$settingsPath, [string]$pluginDir) {
  $note = "the designer launcher, written by claude-setup's install.ps1, which overwrites it on its next run"
  $cmdRun = "@claude --agent designer:designer --settings `"$($settingsPath.Replace('%', '%%'))`" --plugin-dir `"$($pluginDir.Replace('%', '%%'))`""   # a batch file reads % as a variable
  $shRun = "exec claude --agent designer:designer --settings $(ConvertTo-PosixQuoted $settingsPath) --plugin-dir $(ConvertTo-PosixQuoted $pluginDir)"
  $cmdText = "@rem $note`r`n@setlocal EnableExtensions DisableDelayedExpansion`r`n@set designer_a=%1`r`n@if defined designer_a goto typed`r`n$cmdRun /designer:loop`r`n@goto :eof`r`n:typed`r`n$cmdRun %*`r`n"
  $shText = "#!/bin/sh`n# $note`nif [ `$# -eq 0 ]; then set -- /designer:loop; fi`n$shRun `"`$@`"`n"
  @(
    [pscustomobject]@{ Path = (Join-Path $binDir 'designer.cmd'); Text = $cmdText }
    [pscustomobject]@{ Path = (Join-Path $binDir 'designer'); Text = $shText }
  )
}

# Writes the launcher's files into $binDir when missing or different, then puts $binDir on the user Path ($addPath gets
# the folder: Add-UserPathEntry, which adds it only once). Returns each file's Path and the State it found.
function Install-DesignerLauncher([string]$binDir, [string]$settingsPath, [string]$pluginDir, [scriptblock]$addPath) {
  $found = @()
  foreach ($f in @(Get-DesignerLauncherFiles $binDir $settingsPath $pluginDir)) {
    $found += [pscustomobject]@{ Path = $f.Path; State = (Install-TextFile $f.Path $f.Text) }
  }
  & $addPath $binDir
  return $found
}

# ---- The lead launcher ----
# The `lead` command (#293, spec #285, stories 7 to 14): run anywhere in a project, it starts that project's lead agent
# from the repo's top level. It refuses a worktree (C17), so a lead never runs another branch's settings, and a typed
# --agent, --settings or --plugin-dir (C29): two --settings do not merge, the last wins whole (2.1.346). Plugins load by
# --plugin-dir alone, never by CLAUDE_CODE_PLUGIN_DIRS, whose value would replace the PC's own user-level one. It lives beside the designer command, in the folder the install puts on the user Path.
# It names the session <agent>-lead-<name> (spec #361, "Naming", #373), <agent> being the lead agent's name, so the
# lead sessions of a project find each other: <name> is a first word @<name>, which never reaches claude, else 4 random
# hex characters. It refuses a typed --name or -n (-nx too, which claude reads as -n x), and a name of anything but
# lowercase letters, digits and hyphens (the live-check scratch folder takes the lead's name as a path part).

# The two files of the `lead` command in $binDir: lead.cmd, which cmd and both PowerShells run, and lead, the bash script
# Git Bash runs (as Get-DesignerLauncherFiles' two). Each finds the git top level, stops on a worktree, finds the one
# lead settings file and its agent file by Get-LeadRule (as Get-LeadSettings does), stops when the lead plugin copy
# $pluginDir is no folder (claude takes a --plugin-dir that is not there without a word, 2.1.346, so the lead would
# start with no merge gate; Install-PluginCopy leaves it missing without git or main's plugins/lead), and runs, from the top level,
# `claude --agent <name> --settings <file> [--plugin-dir <.claude\plugin>] --plugin-dir <$pluginDir> --name <session>`
# with the typed arguments, the @<name> word left out; any stop is one line on stderr, exit 1, nothing started. The .cmd keeps its variables to itself (setlocal,
# which also puts the folder back), jumps rather than using blocks (a `)` in a path would end one) and prints a stop
# with delayed expansion, so a path's & or ) is printed, not run.
# A typed word is never compared as it was typed (PR #300 review): one with its own " (which both PowerShells hand a
# batch file as it is) broke the `if` it stood in. The .cmd sets each word unquoted, with its quotes as typed, then,
# with delayed expansion, which reads a value after the line is parsed, drops its quotes, adds an = and compares its
# start: --agent and --agent=<value> alike, quoted or not (cmd splits an unquoted word at =). It turns delayed
# expansion off again before the next word and the claude line, so a typed ! reaches claude.
# The words typed after @<name> (#373): %* ignores shift, and %2 on would lose the , ; and = cmd splits a word at, so
# the .cmd keeps %* whole, behind a dot (a value never empty), and cuts it up to the end of %1 as typed. It takes @name
# or "@name" only, followed by a space or nothing (cmd's %1 of @a;b is @a), and brings the rest out of the delayed
# expansion through a for /f, which passes an !, a quote or an & on as they are. The claude line then expands it as it
# expanded %* before.
# A non-ASCII path (PR #300): cmd's for /f reads git's UTF-8 output in the console's output code page, so under any
# but 65001 git's top level comes out mangled. The .cmd keeps it only when its .git exists; else it takes %CD% (always
# right) up git's --show-cdup, which is only ../ steps. The worktree test compares git dir and common dir, both mangled
# alike. Only a worktree's stop needs the main checkout's real path: when the common dir read does not exist, the .cmd
# reads it again under chcp 65001 and sets back the page chcp printed. chcp takes effect from the next line on, reads
# the input code page only and sets both, so it is skipped when that page is already 65001 (an output page other than
# UTF-8 there, as a PowerShell profile leaves, which chcp could not put back): the stop then names the mangled path.
# An input page and a different output page, neither UTF-8, come back as the input page for both. Path and Text of each.
function Get-LeadLauncherFiles([string]$binDir, [string]$pluginDir) {
  $rule = Get-LeadRule
  $note = "the lead launcher, written by claude-setup's install.ps1, which overwrites it on its next run"
  $cut = $rule.Suffix.Length
  $cmdText = @'
@rem <NOTE>
@setlocal EnableExtensions DisableDelayedExpansion
@set "lead_top=" & set "lead_gd=" & set "lead_common=" & set "lead_cdup=" & set "lead_cp=" & set "lead_list=" & set "lead_file=" & set "lead_n=0" & set "lead_id="
@set lead_raw=%1
@set lead_rest=.%*
:lead_arg
@set lead_a=%1
@if not defined lead_a goto lead_args_done
@setlocal EnableDelayedExpansion
@set "lead_a=!lead_a:"=!="
@set "lead_f=--agent" & if "!lead_a:~0,8!"=="--agent=" goto lead_typed
@set "lead_f=--settings" & if "!lead_a:~0,11!"=="--settings=" goto lead_typed
@set "lead_f=--plugin-dir" & if "!lead_a:~0,13!"=="--plugin-dir=" goto lead_typed
@set "lead_f=--name" & if "!lead_a:~0,7!"=="--name=" goto lead_typed
@set "lead_f=-n" & if "!lead_a:~0,2!"=="-n" goto lead_typed
@endlocal
@shift
@goto lead_arg
:lead_typed
@set "lead_msg=<TYPED>"
@goto lead_stop
:lead_args_done
@if not defined lead_raw goto lead_random
@setlocal EnableDelayedExpansion
@set "lead_unquoted=!lead_raw:"=!"
@if not "!lead_unquoted:~0,1!"=="@" goto lead_unnamed
@set lead_requoted="!lead_unquoted!"
@set "lead_ok="
@if "!lead_raw!"=="!lead_unquoted!" set "lead_ok=1"
@if "!lead_raw!"=="!lead_requoted!" set "lead_ok=1"
@if not defined lead_ok goto lead_badname
@set "lead_id=!lead_unquoted:~1!"
@if not defined lead_id goto lead_badname
@for /f "eol=- delims=abcdefghijklmnopqrstuvwxyz0123456789-" %%x in ("a!lead_id!") do @goto lead_badname
@for /f "delims=" %%q in ("!lead_raw!") do @set "lead_rest=.!lead_rest:*%%q=!"
@if not "!lead_rest:~1,1!"=="" if not "!lead_rest:~1,1!"==" " goto lead_badname
@for /f "delims=" %%r in ("!lead_rest!") do @endlocal & set "lead_rest=%%r" & set "lead_id=%lead_id%"
@goto lead_named
:lead_badname
@set "lead_msg=<NAME>"
@goto lead_stop
:lead_unnamed
@endlocal
:lead_random
@set "lead_hex=0123456789abcdef"
@for /l %%i in (1,1,4) do @call :lead_digit
:lead_named
@for /f "eol=/ delims=" %%g in ('git rev-parse "--path-format=absolute" --show-toplevel --git-dir --git-common-dir --show-cdup 2^>nul') do @if not defined lead_top (set "lead_top=%%~fg") else if not defined lead_gd (set "lead_gd=%%~fg") else if not defined lead_common (set "lead_common=%%~fg") else set "lead_cdup=%%g"
@if defined lead_common goto lead_repo
@set "lead_msg=<NOREPO>"
@goto lead_stop
:lead_repo
@if exist "%lead_top%\.git" goto lead_top_read
@for %%t in ("%CD%\%lead_cdup%.") do @set "lead_top=%%~ft"
:lead_top_read
@if /i "%lead_gd%"=="%lead_common%" goto lead_main
@if exist "%lead_common%\" goto lead_worktree
@for /f "delims=" %%c in ('chcp') do @for %%d in (%%c) do @set "lead_cp=%%d"
@if defined lead_cp for /f "delims=0123456789." %%x in ("%lead_cp%") do @set "lead_cp="
@if defined lead_cp set "lead_cp=%lead_cp:.=%"
@if not defined lead_cp goto lead_worktree
@if "%lead_cp%"=="65001" goto lead_worktree
@chcp 65001 >nul
@for /f "eol=/ delims=" %%g in ('git rev-parse "--path-format=absolute" --git-common-dir 2^>nul') do @set "lead_common=%%~fg"
@chcp %lead_cp% >nul
:lead_worktree
@for %%m in ("%lead_common%\..") do @set "lead_main=%%~fm"
@set "lead_msg=<WORKTREE>"
@goto lead_stop
:lead_main
@for /f "eol=/ delims=" %%f in ('dir /b /a-d /on "%lead_top%\.claude\*<SUFFIX>" 2^>nul') do @if /i not "%%f"=="<SUFFIX>" call :lead_add "%%f"
@if %lead_n%==0 goto lead_none
@if not %lead_n%==1 goto lead_several
@set "lead_name=%lead_file:~0,-<CUT>%"
@set "lead_agent=%lead_top%\.claude\agents\%lead_name%.md"
@if not exist "%lead_agent%" goto lead_noagent
@if exist "%lead_agent%\" goto lead_noagent
@set "lead_plugin=<LEAD>"
@if not exist "%lead_plugin%\" goto lead_noplugin
@cd /d "%lead_top%"
@if exist "%lead_top%\.claude\plugin\" goto lead_with_plugin
@claude --agent "%lead_name%" --settings "%lead_top%\.claude\%lead_file%" --plugin-dir "<LEAD>" --name "%lead_name%-lead-%lead_id%" %lead_rest:~1%
@goto :eof
:lead_with_plugin
@claude --agent "%lead_name%" --settings "%lead_top%\.claude\%lead_file%" --plugin-dir "%lead_top%\.claude\plugin" --plugin-dir "<LEAD>" --name "%lead_name%-lead-%lead_id%" %lead_rest:~1%
@goto :eof
:lead_digit
@set /a lead_d=%random% %% 16
@call set "lead_id=%%lead_id%%%%lead_hex:~%lead_d%,1%%"
@goto :eof
:lead_none
@set "lead_msg=<NONE>"
@goto lead_stop
:lead_several
@set "lead_msg=<SEVERAL>"
@goto lead_stop
:lead_noagent
@set "lead_msg=<NOAGENT>"
@goto lead_stop
:lead_noplugin
@set "lead_msg=<NOPLUGIN>"
@goto lead_stop
:lead_add
@set /a lead_n+=1
@if defined lead_list (set "lead_list=%lead_list%, %~1") else set "lead_list=%~1"
@set "lead_file=%~1"
@goto :eof
:lead_stop
@setlocal EnableDelayedExpansion
@echo(!lead_msg!>&2
@exit /b 1
'@
  $cmdText = ($cmdText -replace "`r?`n", "`r`n") + "`r`n"
  $cmdText = $cmdText.Replace('<NOTE>', $note).Replace('<SUFFIX>', $rule.Suffix).Replace('<CUT>', "$cut")
  $cmdText = $cmdText.Replace('<TYPED>', ($rule.Typed -f '%lead_f%')).Replace('<NOREPO>', ($rule.NoRepo -f '%CD%'))
  $cmdText = $cmdText.Replace('<WORKTREE>', ($rule.Worktree -f '%lead_top%', '%lead_main%')).Replace('<NONE>', ($rule.None -f '%lead_top%'))
  $cmdText = $cmdText.Replace('<SEVERAL>', ($rule.Several -f '%lead_list%')).Replace('<NOAGENT>', ($rule.NoAgent -f "%lead_top%\.claude\%lead_file%", '%lead_agent%'))
  $cmdText = $cmdText.Replace('<NOPLUGIN>', ($rule.NoPlugin -f '%lead_plugin%')).Replace('<NAME>', $rule.Name)
  $cmdText = $cmdText.Replace('<LEAD>', $pluginDir.Replace('%', '%%'))   # a batch file reads % as a variable
  $shText = @'
#!/bin/bash
# <NOTE>
for a in "$@"; do
  case $a in
    --agent|--agent=*|--settings|--settings=*|--plugin-dir|--plugin-dir=*|--name|--name=*) f=${a%%=*};;
    -n*) f=-n;;
    *) continue;;
  esac
  echo "<TYPED>" >&2; exit 1
done
if [ "${1:0:1}" = @ ]; then
  id=${1:1}
  case $id in ''|*[!abcdefghijklmnopqrstuvwxyz0123456789-]*) echo "<NAME>" >&2; exit 1;; esac
  shift
else
  id=$(printf '%04x' $((RANDOM * 2 + RANDOM % 2)))
fi
w() { cygpath -w "$1"; }
mapfile -t p < <(git rev-parse --path-format=absolute --show-toplevel --git-dir --git-common-dir 2>/dev/null)
if [ ${#p[@]} -ne 3 ]; then echo "<NOREPO>" >&2; exit 1; fi
top=${p[0]}
if [ "${p[1]}" != "${p[2]}" ]; then echo "<WORKTREE>" >&2; exit 1; fi
shopt -s nullglob nocaseglob dotglob
files=()
for f in "$top"/.claude/*<SUFFIX>; do
  b=${f##*/}
  if [ -f "$f" ] && [ ${#b} -gt <CUT> ]; then files+=("$b"); fi
done
if [ ${#files[@]} -eq 0 ]; then echo "<NONE>" >&2; exit 1; fi
if [ ${#files[@]} -gt 1 ]; then list=$(printf ', %s' "${files[@]}"); echo "<SEVERAL>" >&2; exit 1; fi
file=${files[0]}
name=${file:0:${#file}-<CUT>}
agent=$top/.claude/agents/$name.md
if [ ! -f "$agent" ]; then echo "<NOAGENT>" >&2; exit 1; fi
plugin=<LEAD>
if [ ! -d "$plugin" ]; then echo "<NOPLUGIN>" >&2; exit 1; fi
cd "$top" || exit 1
if [ -d .claude/plugin ]; then
  exec claude --agent "$name" --settings "$top/.claude/$file" --plugin-dir "$top/.claude/plugin" --plugin-dir <LEAD> --name "$name-lead-$id" "$@"
fi
exec claude --agent "$name" --settings "$top/.claude/$file" --plugin-dir <LEAD> --name "$name-lead-$id" "$@"
'@
  $shText = ($shText -replace "`r?`n", "`n") + "`n"
  $shText = $shText.Replace('<NOTE>', $note).Replace('<SUFFIX>', $rule.Suffix).Replace('<CUT>', "$cut")
  $shText = $shText.Replace('<TYPED>', ($rule.Typed -f '$f')).Replace('<NAME>', $rule.Name).Replace('<NOREPO>', ($rule.NoRepo -f '$(w "$PWD")'))
  $shText = $shText.Replace('<WORKTREE>', ($rule.Worktree -f '$(w "$top")', '$(w "${p[2]%/*}")')).Replace('<NONE>', ($rule.None -f '$(w "$top")'))
  $shText = $shText.Replace('<SEVERAL>', ($rule.Several -f '${list:2}')).Replace('<NOAGENT>', ($rule.NoAgent -f '$(w "$top/.claude/$file")', '$(w "$agent")'))
  $shText = $shText.Replace('<NOPLUGIN>', ($rule.NoPlugin -f '$(w "$plugin")'))
  $shText = $shText.Replace('<LEAD>', (ConvertTo-PosixQuoted $pluginDir))
  @(
    [pscustomobject]@{ Path = (Join-Path $binDir 'lead.cmd'); Text = $cmdText }
    [pscustomobject]@{ Path = (Join-Path $binDir 'lead'); Text = $shText }
  )
}

# Writes the lead launcher's files into $binDir when missing or different, then puts $binDir on the user Path ($addPath
# gets the folder, as Install-DesignerLauncher's). Returns each file's Path and the State it found.
function Install-LeadLauncher([string]$binDir, [string]$pluginDir, [scriptblock]$addPath) {
  $found = @()
  foreach ($f in @(Get-LeadLauncherFiles $binDir $pluginDir)) {
    $found += [pscustomobject]@{ Path = $f.Path; State = (Install-TextFile $f.Path $f.Text) }
  }
  & $addPath $binDir
  return $found
}

# ---- The plugin copies ----
# The lead plugin and the designer plugin (#292, spec #285, C16): each copied from plugins/<name> on the clone's main
# branch, never its working tree, into ~/.claude/claude-setup-plugins\<name> on every run, and the launchers load that
# copy by --plugin-dir, so no session runs the branch the clone (or the worktree the installer runs from) has checked
# out. main's plugin is read from git archive into memory and compared or written from there, so -Check writes nothing.
# Without git, a main branch or the plugin on main, the copy is left as it is and its row fails, saying which: never a
# copy of the working tree. The copy is the plugin's files and nothing else: a __pycache__ folder is git's ignored cache,
# never part of a plugin, so it is neither copied nor compared (Python writes one beside a script that runs from the copy).

# The files under $dir, as paths relative to it, sorted, leaving out every __pycache__ folder. Reads only.
function Get-PluginFiles([string]$dir) {
  $root = (Get-Item -LiteralPath $dir).FullName.TrimEnd('\') + '\'
  @(Get-ChildItem -LiteralPath $dir -Recurse -File -Force | ForEach-Object { $_.FullName.Substring($root.Length) } |
    Where-Object { @($_ -split '\\') -notcontains '__pycache__' } | Sort-Object)
}

# Runs the program $exe with $argList, each argument quoted as a Windows program parses it, and returns Code, Bytes (its
# stdout as bytes, read from the process itself: the pipeline would decode them as text) and Error (its stderr).
function Invoke-NativeBytes([string]$exe, [string[]]$argList) {
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = $exe
  $psi.Arguments = (@($argList | ForEach-Object { '"' + (($_ -replace '(\\*)"', '$1$1\"') -replace '(\\+)$', '$1$1') + '"' }) -join ' ')
  $psi.UseShellExecute = $false
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $psi.CreateNoWindow = $true
  $p = [Diagnostics.Process]::Start($psi)
  try {
    $err = $p.StandardError.ReadToEndAsync()   # read beside stdout, so neither pipe fills and stalls the other
    $out = New-Object IO.MemoryStream
    $p.StandardOutput.BaseStream.CopyTo($out)
    $p.WaitForExit()
    [pscustomobject]@{ Code = $p.ExitCode; Bytes = $out.ToArray(); Error = $err.Result.Trim() }
  } finally { $p.Dispose() }
}

# $path (plugins/<name>) as the commit refs/heads/main names in the clone at $repo holds it, read from git archive into
# memory, so with main's own checkout filters (core.autocrlf, .gitattributes): the bytes a checkout of main writes.
# Files, a table of each file's path relative to $path (backslashes; no __pycache__) to its bytes, and Reason, why there
# is none ('git not found', no main branch, no $path on main, a failed archive). $gitExe is git's path ('' for none). A
# worktree reads its clone's main. Writes nothing.
function Read-MainPlugin([string]$repo, [string]$path, [string]$gitExe) {
  $r = [pscustomobject]@{ Files = @{}; Reason = '' }
  if (-not $gitExe -or -not (Test-Path -LiteralPath $gitExe -PathType Leaf)) { $r.Reason = 'git not found'; return $r }
  $git = { & $gitExe @args }
  $c = Invoke-Git $git @('--no-optional-locks', '-C', $repo, 'rev-parse', '--verify', '--quiet', 'refs/heads/main^{commit}')
  if ($c.Code -ne 0 -or $c.Text -notmatch '^[0-9a-f]{40}([0-9a-f]{24})?$') { $r.Reason = "no main branch in $repo"; return $r }
  $commit = $c.Text
  $t = Invoke-Git $git @('--no-optional-locks', '-C', $repo, 'cat-file', '-t', "${commit}:$path")
  if ($t.Code -ne 0 -or $t.Text -ne 'tree') { $r.Reason = "no $path on main"; return $r }
  $a = Invoke-NativeBytes $gitExe @('--no-optional-locks', '-C', $repo, 'archive', '--format=zip', $commit, $path)
  if ($a.Code -ne 0) { $r.Reason = "git archive of $path on main failed: $($a.Error)"; return $r }
  Add-Type -AssemblyName System.IO.Compression   # ZipArchive, which Windows PowerShell 5.1 does not load itself
  $zip = [IO.Compression.ZipArchive]::new([IO.MemoryStream]::new($a.Bytes), [IO.Compression.ZipArchiveMode]::Read)
  try {
    foreach ($e in $zip.Entries) {
      if ($e.FullName.EndsWith('/') -or -not $e.FullName.StartsWith("$path/")) { continue }   # a folder's own entry
      $rel = $e.FullName.Substring($path.Length + 1) -replace '/', '\'
      if (@($rel -split '\\') -contains '__pycache__') { continue }
      $s = $e.Open()
      $m = New-Object IO.MemoryStream
      try { $s.CopyTo($m) } finally { $s.Dispose() }
      $r.Files[$rel] = $m.ToArray()
    }
  } finally { $zip.Dispose() }
  return $r
}

# $dest against $want (Read-MainPlugin's Files), file by file: State ('same', 'missing' when $dest is not there, or
# 'differs') and Files, the relative paths that differ (missing, changed or extra in $dest), sorted. Reads only.
function Get-PluginCopyState([hashtable]$want, [string]$dest) {
  if (-not (Test-Path -LiteralPath $dest -PathType Container)) { return [pscustomobject]@{ State = 'missing'; Files = @() } }
  $have = @(Get-PluginFiles $dest)
  $diff = @()
  foreach ($f in @($want.Keys)) {
    $d = Join-Path $dest $f
    if (-not (Test-Path -LiteralPath $d -PathType Leaf)) { $diff += $f; continue }
    if ([Convert]::ToBase64String($want[$f]) -cne [Convert]::ToBase64String([IO.File]::ReadAllBytes($d))) { $diff += $f }
  }
  $diff += @($have | Where-Object { -not $want.ContainsKey($_) })
  $diff = @($diff | Sort-Object)
  $state = 'same'
  if ($diff.Count) { $state = 'differs' }
  [pscustomobject]@{ State = $state; Files = $diff }
}

# Makes $dest a copy of $path's plugin files on main (Read-MainPlugin's) when it is missing or differs: the old copy is
# deleted first, so a file the plugin dropped goes with it. With no main plugin to copy, the copy is left as it is.
# Returns State, the state it found ('no source' when there is none), and Reason, Read-MainPlugin's.
function Install-PluginCopy([string]$repo, [string]$path, [string]$dest, [string]$gitExe) {
  $m = Read-MainPlugin $repo $path $gitExe
  if ($m.Reason) { return [pscustomobject]@{ State = 'no source'; Reason = $m.Reason } }
  $state = (Get-PluginCopyState $m.Files $dest).State
  if ($state -ne 'same') {
    if (Test-Path -LiteralPath $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
    foreach ($f in @($m.Files.Keys)) {
      $d = Join-Path $dest $f
      New-Item -ItemType Directory -Force (Split-Path $d) | Out-Null
      [IO.File]::WriteAllBytes($d, $m.Files[$f])
    }
  }
  return [pscustomobject]@{ State = $state; Reason = '' }
}

# The `<$label> copy` row: ok when $dest holds exactly $path's plugin files on main; without them, Read-MainPlugin's
# reason fails it. Writes nothing.
function Get-PluginCopyRow([string]$label, [string]$repo, [string]$path, [string]$dest, [string]$gitExe) {
  $row = [pscustomobject]@{ Name = "$label copy"; Expected = "the same files as $path on main, in $dest"; Actual = ''; Status = 'FAIL' }
  $m = Read-MainPlugin $repo $path $gitExe
  if ($m.Reason) { $row.Actual = $m.Reason; return $row }
  $s = Get-PluginCopyState $m.Files $dest
  $row.Actual = $s.State
  if ($s.State -eq 'differs') { $row.Actual = 'differs: ' + ($s.Files -join ', ') }
  if ($s.State -eq 'same') { $row.Status = 'ok' }
  return $row
}

# Makes the taste-notes folder, <OneDrive>\Claude\designer ($syncDir is Get-SyncFolder's), when it is missing: the
# designer-taste skill keeps the user's picks and rejections there (taste.md, which it starts itself), so both PCs share
# them. A PC without OneDrive gets none, and its row reads kept. -DryRun changes nothing. Returns Action ('created' or '')
# and the `Taste notes folder` row as the PC is left.
function Install-TasteNotesFolder([string]$syncDir, [switch]$DryRun) {
  $row = [pscustomobject]@{ Name = 'Taste notes folder'; Expected = '<OneDrive>\Claude\designer'; Actual = 'no OneDrive (OneDrive is unset)'; Status = 'kept' }
  $r = [pscustomobject]@{ Action = ''; Row = $row }
  if (-not $syncDir) { return $r }
  $dir = Join-Path $syncDir 'designer'
  $row.Expected = $dir
  if (-not $DryRun -and -not (Test-Path -LiteralPath $dir -PathType Container)) {
    New-Item -ItemType Directory -Force $dir | Out-Null
    $r.Action = 'created'
  }
  $row.Actual = 'missing'; $row.Status = 'FAIL'
  if (Test-Path -LiteralPath $dir -PathType Container) { $row.Actual = 'present'; $row.Status = 'ok' }
  return $r
}

# Runs $exe with $argv, $path as its Path (when given; this process's stays as it is), on this console, and returns its
# stdout's lines, read as UTF-8; its stderr is dropped. Sets $LASTEXITCODE. An argument with a space is double-quoted, so
# none may hold a double quote or end in a backslash. With $path, the child also gets no ORIGINAL_PATH: a login Git Bash
# exports that copy of its PATH as it started, and a login Git Bash under it builds its PATH from the copy (/etc/profile)
# rather than from the Path it was handed.
function Invoke-NativeWithPath([string]$exe, [string]$path, [string[]]$argv) {
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = $exe
  $psi.Arguments = (@($argv | ForEach-Object { if ($_ -eq '' -or $_ -match '\s') { '"' + $_ + '"' } else { $_ } }) -join ' ')
  $psi.UseShellExecute = $false
  $psi.CreateNoWindow = $false
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $psi.StandardOutputEncoding = New-Object System.Text.UTF8Encoding($false)
  if ($path) {
    $psi.EnvironmentVariables['Path'] = $path
    $psi.EnvironmentVariables.Remove('ORIGINAL_PATH')
  }
  $p = [System.Diagnostics.Process]::Start($psi)
  try {
    $err = $p.StandardError.ReadToEndAsync()   # read alongside stdout, so neither pipe fills and stalls the child
    $out = $p.StandardOutput.ReadToEnd()
    $p.WaitForExit()
    [void]$err.Result
    $global:LASTEXITCODE = $p.ExitCode
  } finally { $p.Dispose() }
  $out -split "`r?`n"
}

# The file $shell ('powershell', 'pwsh', 'git-bash' or 'cmd'), started from $exe, runs for the command $name (a bare
# word): its full Windows path, '' when it finds none, or $null when $exe is not there. Each shell looks it up by its own
# rules: PowerShell's Get-Command, Git Bash's `command -v` (a login shell, as Windows Terminal starts it), and for cmd the
# first `where` match whose extension is in PATHEXT (`where` lists a file with no extension too, which cmd never runs).
# No profile or AutoRun runs, so a check runs none of the user's code but Git Bash's login files (/etc/profile, then the
# user's first of ~/.bash_profile, ~/.bash_login and ~/.profile, which can change PATH as in their terminal). The shell starts with
# $path as its Path (Get-RegistryPath's: what a shell opened after the install gets, not this process's older one), set
# on the shell alone, and without a parent login Git Bash's ORIGINAL_PATH (Invoke-NativeWithPath). Changes nothing.
function Resolve-ShellCommand([string]$shell, [string]$exe, [string]$name, [string]$path) {
  if (-not $exe -or -not (Test-Path -LiteralPath $exe -PathType Leaf)) { return $null }
  # No double quote in any argument: Windows PowerShell 5.1 passes one to a native command unescaped.
  if ($shell -eq 'git-bash') { $a = @('-l', '-c', "command -v $name | cygpath -w -f -") }
  elseif ($shell -eq 'cmd') { $a = @('/d', '/c', 'where', $name) }
  else { $a = @('-NoProfile', '-NonInteractive', '-Command', "(Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1).Source") }
  # UTF-8 output, stderr apart, never throws. No GetNewClosure: its module scope keeps the caller's 'Stop', and
  # Windows PowerShell 5.1 then throws on `where`'s stderr; $exe and $path are found up the call stack.
  $c = Invoke-Git { Invoke-NativeWithPath $exe $path $args } $a
  $lines = @($c.Lines | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  if ($shell -eq 'cmd') {
    $exts = @($env:PATHEXT -split ';' | Where-Object { $_ })
    $lines = @($lines | Where-Object { $exts -contains [IO.Path]::GetExtension($_) })
    if ($lines.Count) { return [string]$lines[0] }
    return ''
  }
  if ($lines.Count) { return [string]$lines[-1] }   # the last line: a login file may print before it
  return ''
}

# A launcher's rows, for command $command (a bare word) and its two $files (Get-DesignerLauncherFiles' or
# Get-LeadLauncherFiles': the .cmd, then Git Bash's script) in $binDir: `<$label>` (both files the same as written), then
# one row per shell of the shell matrix, ok when the shell finds the launcher's own file for $command (the .cmd, or the
# script in Git Bash) and not another one before it. $resolve gets a shell's name ('powershell', 'pwsh', 'git-bash' or
# 'cmd') and returns the file it runs for $command, '' when it finds none, or $null when the PC has no such shell (kept:
# that shell's own row fails). Reads only.
function Get-LauncherRows([string]$label, [string]$command, [object[]]$files, [string]$binDir, [scriptblock]$resolve) {
  $states = @($files | ForEach-Object { "$(Split-Path $_.Path -Leaf) $(Get-TextFileState $_.Path $_.Text)" })
  $same = @($states | Where-Object { $_ -notlike '* same' }).Count -eq 0
  $names = @($files | ForEach-Object { Split-Path $_.Path -Leaf }) -join ' and '
  [pscustomobject]@{ Name = $label; Expected = "$names in $binDir"; Actual = ($states -join '; '); Status = $(if ($same) { 'ok' } else { 'FAIL' }) }
  foreach ($s in @(@('powershell', 'Windows PowerShell', 0), @('pwsh', 'PowerShell 7', 0), @('git-bash', 'Git Bash', 1), @('cmd', 'cmd', 0))) {
    $want = $files[$s[2]].Path
    $found = & $resolve $s[0]
    $row = [pscustomobject]@{ Name = "$command in $($s[1])"; Expected = $want; Actual = "no $($s[1])"; Status = 'kept' }
    if ($null -ne $found) {
      $row.Actual = if ("$found") { "$found" } else { 'not found' }
      $row.Status = if ("$found" -and [IO.Path]::GetFullPath("$found") -ieq [IO.Path]::GetFullPath($want)) { 'ok' } else { 'FAIL' }
    }
    $row
  }
}

# The designer launcher's rows (Get-LauncherRows): `Designer launcher`, then `designer in <shell>` for each shell.
function Get-DesignerCommandRows([string]$binDir, [string]$settingsPath, [string]$pluginDir, [scriptblock]$resolve) {
  Get-LauncherRows 'Designer launcher' 'designer' @(Get-DesignerLauncherFiles $binDir $settingsPath $pluginDir) $binDir $resolve
}

# The lead launcher's rows (Get-LauncherRows): `Lead launcher`, then `lead in <shell>` for each shell.
function Get-LeadCommandRows([string]$binDir, [string]$pluginDir, [scriptblock]$resolve) {
  Get-LauncherRows 'Lead launcher' 'lead' @(Get-LeadLauncherFiles $binDir $pluginDir) $binDir $resolve
}

# ---- A plugin at project scope ----
# Claude Code does not download a plugin that only a clone's project settings enable: each clone installs it once, at
# project scope, from the clone (-Project does it; Matt Pocock's plugin is at user scope since #291, Install-UserPlugin).
# One install covers the clone and every worktree of it, whichever of them it ran in (2.1.332). $claude runs the CLI (a
# scriptblock that gets the arguments), so the tests pass a fake.

# Plugin $id as `claude plugin list --json`, run in $repoDir, shows it. State: 'installed' (at project scope for this
# clone, with no error), 'missing' (not listed, listed for another clone, or listed with an error such as "enabled in
# project settings but isn't installed") or 'unreadable'; Detail holds the reason. Reads only, so -Check uses it.
# The list prints one entry per installation (2.1.332), each with the projectPath it was installed from, so an entry is
# this clone's when that path is its main checkout (Get-MainCheckout) or under it: an install from a worktree covers the
# clone, and still does once that worktree is gone. $git runs git (a scriptblock), for the main checkout.
function Get-ProjectPluginState([string]$repoDir, [string]$id, [scriptblock]$claude = { & claude @args }, [scriptblock]$git = { & git @args }) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  $s = [pscustomobject]@{ State = 'unreadable'; Detail = '' }
  Push-Location -LiteralPath $repoDir
  try {
    $c = Invoke-Git $claude @('plugin', 'list', '--json')   # UTF-8, as git's output (Invoke-Git)
    $text = ($c.Lines -join "`n").Trim()
    $code = $c.Code
  } catch { $text = ''; $code = 1 }
  finally { Pop-Location }
  if ($code -ne 0 -or -not $text) { $s.Detail = 'claude plugin list --json printed no readable JSON'; return $s }
  try {
    $listed = @($text | ConvertFrom-Json | ForEach-Object { $_ } | Where-Object { $_ -and $_.id -eq $id })   # 5.1 returns a JSON array as one object
  } catch { $s.Detail = 'claude plugin list --json printed no readable JSON'; return $s }
  $s.State = 'missing'
  if ($listed.Count -eq 0) { return $s }
  # A clean project entry for this clone is its install. Otherwise the Detail is the most telling entry's: this clone's
  # error, then any error, then another clone's install, then another scope.
  $root = Get-MainCheckout $repoDir $git
  $rank = 0
  foreach ($p in $listed) {
    $errors = @()
    if ($p.PSObject.Properties['errors']) { $errors = @($p.errors | Where-Object { $_ }) }
    $path = ''
    if ($p.PSObject.Properties['projectPath']) { $path = [string]$p.projectPath }
    $mine = ($p.scope -eq 'project') -and (Test-UnderFolder $path $root)
    if ($mine -and $errors.Count -eq 0) { $s.State = 'installed'; $s.Detail = ''; return $s }
    if ($errors.Count -and $mine) { $r = 4; $note = [string]$errors[0] }
    elseif ($errors.Count) { $r = 3; $note = [string]$errors[0] }
    elseif ($p.scope -eq 'project') { $r = 2; $note = "installed at project scope for $path, not for $root" }
    else { $r = 1; $note = "installed at $($p.scope) scope" }
    if ($r -gt $rank) { $rank = $r; $s.Detail = $note }
  }
  return $s
}

# Installs plugin $id at project scope from $repoDir when Get-ProjectPluginState does not read 'installed', so a second
# run installs nothing. A fresh config knows no marketplace and the install then fails ("not found in marketplace";
# 2.1.332), so marketplace $marketplace is first added from $source when Get-MarketplaceNames (the CLI's list, else
# $knownPath) lacks it; a readable empty list, as on a fresh config, lacks it. When neither can be read, the install runs
# first, and the add (then the install once more) only when it fails for that reason. Adding a marketplace the config
# has already exits 0 (2.1.332).
# The install rewrites the clone's tracked .claude/settings.json (key order and line endings) though that file already
# enables $id, so its bytes are put back. Returns State (as found), Action ('none', 'installed' or 'failed'), Marketplace
# ('none', 'added' or 'failed'), Error, and after a failure ByHand and Note from Get-PluginByHand (the marketplace add
# when it failed here, or, with Note's condition, when neither list could be read and it was not tried), else empty.
function Install-ProjectPlugin([string]$repoDir, [string]$id, [string]$marketplace, [string]$source, [scriptblock]$claude = { & claude @args }, [string]$knownPath = '', [scriptblock]$git = { & git @args }) {
  $s = Get-ProjectPluginState $repoDir $id $claude $git
  $r = [pscustomobject]@{ State = $s.State; Action = 'none'; Marketplace = 'none'; Error = ''; ByHand = @(); Note = '' }
  $names = $null
  if ($s.State -eq 'installed') { return $r }
  $ErrorActionPreference = 'Continue'
  $projectSettings = Join-Path $repoDir '.claude\settings.json'
  $saved = $null
  if (Test-Path -LiteralPath $projectSettings -PathType Leaf) { $saved = [IO.File]::ReadAllBytes($projectSettings) }
  $code = 0
  $said = @{ Out = @() }   # the last CLI call's output lines
  Push-Location -LiteralPath $repoDir
  # Each returns the CLI's exit code, and on a failure sets $r.Error to its last line. No $source (a project's
  # marketplace its settings give no source for) is a failed add that runs nothing.
  $addMarket = {
    if (-not $source) {
      $r.Marketplace = 'failed'
      $r.Error = "the $marketplace marketplace is not known here, and $projectSettings gives no source for it in extraKnownMarketplaces"
      return 1
    }
    $global:LASTEXITCODE = 0
    $o = @(& $claude plugin marketplace add $source --scope user 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    $c = $LASTEXITCODE
    if ($c -eq 0) { $r.Marketplace = 'added' }
    else { $r.Marketplace = 'failed'; $r.Error = "claude plugin marketplace add $source --scope user failed: $(@($o)[-1])" }
    $c
  }
  $install = {
    $global:LASTEXITCODE = 0
    $o = @(& $claude plugin install $id --scope project 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    $c = $LASTEXITCODE
    $said.Out = $o
    if ($c -ne 0) { $r.Error = "claude plugin install $id --scope project failed: $(@($o)[-1])" } else { $r.Error = '' }
    $c
  }
  try {
    $names = Get-MarketplaceNames $claude $knownPath
    if ($null -ne $names -and @($names) -notcontains $marketplace) { $code = & $addMarket }
    if ($code -eq 0) {
      $code = & $install
      # Names unknown: the install says whether the marketplace is there ("Plugin <id> not found in marketplace <name>"
      # or "Marketplace '<name>' not found"; 2.1.332), so it is added only then, and the install tried once more.
      if ($code -ne 0 -and $null -eq $names -and (@($said.Out) -join ' ') -match '(?i)not found in marketplace|marketplace \S+ not found') {
        $code = & $addMarket
        if ($code -eq 0) { $code = & $install }
      }
    }
  } catch { $code = 1; $r.Error = $_.Exception.Message }
  finally {
    Pop-Location
    if ($null -ne $saved) {
      $now = $null
      if (Test-Path -LiteralPath $projectSettings -PathType Leaf) { $now = [IO.File]::ReadAllBytes($projectSettings) }
      if ($null -eq $now -or [Convert]::ToBase64String($now) -ne [Convert]::ToBase64String($saved)) { [IO.File]::WriteAllBytes($projectSettings, $saved) }
    }
  }
  if ($code -eq 0) {
    $after = Get-ProjectPluginState $repoDir $id $claude $git
    if ($after.State -eq 'installed') { $r.Action = 'installed'; return $r }
    $r.Error = "claude plugin install $id --scope project left it $($after.State): $($after.Detail)"
  }
  $r.Action = 'failed'
  # The add is needed when it failed here, and may be when nothing said whether the marketplace is there.
  $add = 'no'
  if ($r.Marketplace -eq 'failed') { $add = 'yes' } elseif ($null -eq $names -and $r.Marketplace -eq 'none') { $add = 'maybe' }
  $hand = Get-PluginByHand $repoDir $id $marketplace $source $add
  $r.ByHand = $hand.ByHand
  $r.Note = $hand.Note
  return $r
}

# The commands that finish plugin $id's install by hand, in an order that works on a fresh config: into the clone
# $repoDir, the add of marketplace $marketplace from $source when $add is 'yes' or 'maybe', the install, and the restore
# of the tracked .claude/settings.json the install rewrites. Commands only, so they can be pasted. Note: for 'maybe', the
# condition under which the add is needed, for a line of its own; adding a marketplace the config has already exits 0
# (2.1.332), so the add stays in the commands either way. With no $source the add cannot be written out, so Note asks
# for it instead.
function Get-PluginByHand([string]$repoDir, [string]$id, [string]$marketplace, [string]$source, [string]$add) {
  $cmds = @("cd `"$repoDir`"")
  $note = ''
  if (($add -eq 'yes' -or $add -eq 'maybe') -and $source) { $cmds += "claude plugin marketplace add $source --scope user" }
  $cmds += @("claude plugin install $id --scope project", 'git checkout -- .claude/settings.json')
  if ($add -eq 'maybe' -and $source) { $note = "the marketplace add is needed only when ``claude plugin marketplace list`` lacks $marketplace; when it is there, adding it again does no harm" }
  elseif (($add -eq 'yes' -or $add -eq 'maybe') -and -not $source) { $note = "first add the $marketplace marketplace from wherever it comes from: claude plugin marketplace add <its source> --scope user" }
  return [pscustomobject]@{ ByHand = $cmds; Note = $note }
}

# Stands in for Install-ProjectPlugin's result when it threw ($message): nothing says whether the marketplace is there,
# so the by-hand steps hold its add, with the condition, for a fresh PC.
function New-ProjectPluginFailure([string]$repoDir, [string]$id, [string]$marketplace, [string]$source, [string]$message) {
  $hand = Get-PluginByHand $repoDir $id $marketplace $source 'maybe'
  return [pscustomobject]@{ State = 'unreadable'; Action = 'failed'; Marketplace = 'none'; Error = $message; ByHand = $hand.ByHand; Note = $hand.Note }
}

# What step 10c prints for Install-ProjectPlugin's result $r (or New-ProjectPluginFailure's): lines of Text and Color (0:
# plain, else Write-Color's code). The by-hand commands share one line, joined with '; ' so it pastes as one command
# line; Note's condition and the warning about .claude/settings.json are lines of their own.
function Get-ProjectPluginReport($r, [string]$repoDir, [string]$id, [string]$marketplace, [string]$source) {
  $out = @()
  if ($r.Marketplace -eq 'added') { $out += [pscustomobject]@{ Text = "    added the $marketplace marketplace ($source)"; Color = 0 } }
  if ($r.Action -eq 'installed') { $out += [pscustomobject]@{ Text = "    installed $id at project scope for $repoDir"; Color = 0 } }
  elseif ($r.Action -eq 'failed') {
    $out += [pscustomobject]@{ Text = "    $($r.Error)"; Color = 203 }
    $cmds = @($r.ByHand | Where-Object { $_ })
    if ($cmds.Count) {
      $out += [pscustomobject]@{ Text = "    install it by hand: $($cmds -join '; ')"; Color = 203 }
      if ($r.Note) { $out += [pscustomobject]@{ Text = "    ($($r.Note))"; Color = 203 } }
      $out += [pscustomobject]@{ Text = '    (the install rewrites .claude/settings.json and the checkout puts it back, dropping any local edits to that file)'; Color = 203 }
    }
  }
  else { $out += [pscustomobject]@{ Text = "    already installed for $repoDir"; Color = 244 } }
  return $out
}

# ---- -Project <path> ----
# Any clone that enables a plugin in its tracked .claude/settings.json needs that plugin installed once per clone on each
# PC (above); -Project does it for the clone it names. A clone with a lead agent gets its lead file's plugins at user
# scope instead (Invoke-ProjectPlugins).

# The plugins $projectDir's .claude/settings.json turns on (an enabledPlugins value of true), each with Id, Marketplace
# (the part after the last '@') and Source, what `claude plugin marketplace add` takes for it: the github repo, git or
# url URL, or local path its extraKnownMarketplaces entry gives, else anthropics/claude-plugins-official for that
# marketplace, else ''; Declared, that entry's source object itself, else $null. A pinned ref follows after a '#', which 2.1.332's add reads on owner/repo and on a URL it takes
# for git (ending .git, with /_git/, user@host:path, or on github.com). Dropped lists what the entry pins that the add
# cannot take: a ref after any other URL, a repo's sub-path (path) or sparsePaths; Pins all it pins of those three
# (Get-MarketplacePins), for Invoke-ProjectPlugins to compare with the marketplace's record. Settings is the file's
# path; Error is set when the folder is missing or the file unreadable (no file is no plugins). Reads only.
# An id after one of the engine's own sentinels is no marketplace plugin, so it goes to Skipped, not Plugins: @skills-dir
# is a plugin loaded from the project's .claude/skills/, @builtin one bundled with Claude Code, @inline one for the
# session and @synced one from claude.ai (2.1.332). No marketplace of those names exists to add or install from.
# $settingsFile, when given, is read in place of .claude/settings.json: a lead settings file (Get-LeadSettings).
function Get-ProjectPlugins([string]$projectDir, [string]$settingsFile = '') {
  $path = Join-Path $projectDir '.claude\settings.json'
  if ($settingsFile) { $path = $settingsFile }
  $r = [pscustomobject]@{ Settings = $path; Error = ''; Plugins = @(); Skipped = @() }
  if (-not (Test-Path -LiteralPath $projectDir -PathType Container)) { $r.Error = "no folder $projectDir"; return $r }
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $r }
  try { $s = Read-Utf8 $path | ConvertFrom-Json } catch { $r.Error = "unreadable: $path is not JSON"; return $r }
  $enabled = $null
  $markets = $null
  if ($s -is [System.Management.Automation.PSCustomObject]) {
    $enabled = $s.PSObject.Properties['enabledPlugins']
    $markets = $s.PSObject.Properties['extraKnownMarketplaces']
  }
  if (-not $enabled -or $enabled.Value -isnot [System.Management.Automation.PSCustomObject]) { return $r }
  foreach ($p in $enabled.Value.PSObject.Properties) {
    if (-not ($p.Value -is [bool] -and $p.Value)) { continue }
    if ($p.Name -match '@(skills-dir|builtin|inline|synced)$') { $r.Skipped += $p.Name; continue }
    $market = ($p.Name -split '@')[-1]
    $source = ''
    $dropped = @()
    $pins = @()
    $declared = $null
    $entry = $null
    if ($markets -and $markets.Value -is [System.Management.Automation.PSCustomObject]) { $entry = $markets.Value.PSObject.Properties[$market] }
    if ($entry -and $entry.Value -and $entry.Value.PSObject.Properties['source']) {
      $src = $entry.Value.source
      $declared = $src
      foreach ($key in 'repo', 'url', 'path') {
        if (-not $source -and $src -and $src.PSObject.Properties[$key]) { $source = [string]$src.$key }
      }
      $remote = [bool]($src -and ($src.PSObject.Properties['repo'] -or $src.PSObject.Properties['url']))
      if ($remote -and $src.PSObject.Properties['ref'] -and $src.ref) {
        if ($src.PSObject.Properties['repo'] -or $source -match '^[\w.-]+@[^:/]+:|\.git$|/_git/|^https?://(www\.)?github\.com/') { $source += "#$($src.ref)" }
        else { $dropped += "ref $($src.ref)" }
      }
      if ($remote -and $src.PSObject.Properties['path'] -and $src.path) { $dropped += "path $($src.path)" }
      if ($remote -and $src.PSObject.Properties['sparsePaths'] -and @($src.sparsePaths).Count) { $dropped += "sparsePaths $(@(@($src.sparsePaths) | Sort-Object) -join ' ')" }
      if ($remote) { $pins = @(Get-MarketplacePins $src) }
    }
    if (-not $source -and $market -eq 'claude-plugins-official') { $source = 'anthropics/claude-plugins-official' }
    $r.Plugins += [pscustomobject]@{ Id = $p.Name; Marketplace = $market; Source = $source; Dropped = $dropped; Pins = $pins; Declared = $declared }
  }
  return $r
}

# What marketplace source $src (an extraKnownMarketplaces or known_marketplaces.json "source" object) pins: its ref, its
# sub-path (path) and its sparsePaths, each as Key and Text ('ref v2', 'sparsePaths a b'), the paths sorted.
function Get-MarketplacePins($src) {
  $pins = @()
  if ($null -eq $src) { return $pins }
  foreach ($key in 'ref', 'path') {
    if ($src.PSObject.Properties[$key] -and $src.$key) { $pins += [pscustomobject]@{ Key = $key; Text = "$key $($src.$key)" } }
  }
  if ($src.PSObject.Properties['sparsePaths'] -and @($src.sparsePaths).Count) {
    $pins += [pscustomobject]@{ Key = 'sparsePaths'; Text = "sparsePaths $(@(@($src.sparsePaths) | Sort-Object) -join ' ')" }
  }
  return $pins
}

# Where marketplace source $src (an extraKnownMarketplaces or known_marketplaces.json "source" object) points, as one
# line: its kind and its repo, url or path ('github someone/team-tools'); '' when it names neither. A github repo, or a
# git url on github.com (https://, ssh:// and the like, or git@github.com:owner/repo), is 'github owner/repo' in lower
# case, with no .git: Claude Code takes each of those for the same repo when it compares two sources, though it records
# the one it was added from (2.1.332). A directory or file path is made full, one that is not rooted taken from folder
# $base, as the add run there records it (resolved, 2.1.332). Any other place is kept as written.
function Get-MarketplaceSourceName($src, [string]$base = '') {
  if ($src -isnot [System.Management.Automation.PSCustomObject]) { return '' }
  $kind = ''
  if ($src.PSObject.Properties['source']) { $kind = [string]$src.source }
  $at = ''
  foreach ($key in 'repo', 'url', 'path') {
    if (-not $at -and $src.PSObject.Properties[$key] -and $src.$key) { $at = [string]$src.$key }
  }
  if ($kind -ceq 'github' -or $kind -ceq 'git') {
    $rest = $null
    if ($at -match '^(?:https?|git|git\+https?|git\+ssh|ssh)://(?:[^@/?#]*@)?(?:www\.|ssh\.)?github\.com(?::\d+)?/([^?#]*)') { $rest = $Matches[1] }
    elseif ($at -match '^(?:[^/:@]+@)?(?:www\.|ssh\.)?github\.com:/?([^?#]*)$') { $rest = $Matches[1] }
    elseif ($at -notmatch ':') { $rest = $at }
    if ($null -ne $rest) {
      $rest = $rest -replace '/$', '' -replace '(?i)\.git$', ''
      if ($rest -cmatch '^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?/[A-Za-z0-9._-]+$' -and $rest -notmatch '/\.\.?$') { return "github $($rest.ToLowerInvariant())" }
    }
  }
  if (($kind -ceq 'directory' -or $kind -ceq 'file') -and $at) {
    if ($base -and -not [IO.Path]::IsPathRooted($at)) { $at = Join-Path $base $at }
    try { $at = [IO.Path]::GetFullPath($at) } catch { }   # on both sides, as it also expands an 8.3 short name
  }
  return "$kind $at".Trim()
}

# Full path $path with each junction or symbolic link on it replaced by its target, so two names for one folder (C:\dev\a
# a junction to C:\dev\b) come out alike (#132). The part past the last name that exists is kept as written, and a
# path that cannot be read is returned as it is. Reads only.
function Resolve-LinkedPath([string]$path) {
  try { $path = [IO.Path]::GetFullPath($path) } catch { return $path }
  for ($hop = 0; $hop -lt 32; $hop++) {   # a cap, so links that point at each other end
    $root = [IO.Path]::GetPathRoot($path)
    $parts = @($path.Substring($root.Length).Split([char[]]@('\', '/'), [StringSplitOptions]::RemoveEmptyEntries))
    $at = $root
    $next = $null
    for ($i = 0; $i -lt $parts.Count; $i++) {
      $here = [IO.Path]::Combine($at, $parts[$i])
      $item = $null
      try { $item = Get-Item -Force -LiteralPath $here -ErrorAction Stop } catch { return $path }
      $target = ''
      if ($item.LinkType -eq 'Junction' -or $item.LinkType -eq 'SymbolicLink') { $target = [string]@($item.Target)[0] }
      if ($target) {
        if (-not [IO.Path]::IsPathRooted($target)) { $target = [IO.Path]::Combine($at, $target) }
        $rest = @($parts | Select-Object -Skip ($i + 1))
        try { $next = [IO.Path]::GetFullPath([IO.Path]::Combine([string[]](@($target) + $rest))) } catch { return $path }
        break
      }
      $at = $here
    }
    if ($null -eq $next) { return $path }
    $path = $next
  }
  return $path
}

# Whether $a and $b, two Get-MarketplaceSourceName lines, name the same place. Two directory or two file places are
# Windows paths, the same in any case, through a junction or symbolic link, and with or without a trailing separator
# (#132); every other place (a repo, a url) is compared case-sensitively.
function Test-SameMarketplacePlace([string]$a, [string]$b) {
  if ($a -cmatch '^(directory|file) (.+)$') {
    $kind = $Matches[1]
    if ($b.StartsWith("$kind ", [StringComparison]::Ordinal)) {
      $paths = @()
      foreach ($p in $Matches[2], $b.Substring($kind.Length + 1)) {
        $p = Resolve-LinkedPath $p
        $root = ''
        try { $root = [IO.Path]::GetPathRoot($p) } catch { }
        if ($p.Length -gt "$root".Length) { $p = $p.TrimEnd([char[]]@('\', '/')) }   # C:\ keeps its own
        $paths += $p
      }
      return $paths[0] -ieq $paths[1]
    }
  }
  return $a -ceq $b
}

# How marketplace $marketplace's record in $knownPath (~/.claude/plugins/known_marketplaces.json, where Claude Code keeps
# the source it was added from) differs from $declared, the source the project $projectDir's extraKnownMarketplaces
# gives for it: Source, the record's Get-MarketplaceSourceName when it names another place than $declared's (its local
# path taken from $projectDir; Test-SameMarketplacePlace), else ''; and Pins, the pins in $pins (Get-MarketplacePins of
# what the project pins) the record lacks or holds otherwise, as their Text. Refs, sub-paths and urls compare
# case-sensitively; a local directory or file path in any case and through a junction (#132). $null when that record
# cannot be read (no file, not JSON, no entry for $marketplace). Reads only, so -Check uses it.
function Get-MarketplaceGap([string]$knownPath, [string]$marketplace, $declared, $pins, [string]$projectDir = '') {
  if (-not $knownPath -or -not (Test-Path -LiteralPath $knownPath -PathType Leaf)) { return $null }
  try { $known = Read-Utf8 $knownPath | ConvertFrom-Json } catch { return $null }
  if ($known -isnot [System.Management.Automation.PSCustomObject] -or -not $known.PSObject.Properties[$marketplace]) { return $null }
  $entry = $known.$marketplace
  $recorded = $null
  if ($entry -is [System.Management.Automation.PSCustomObject] -and $entry.PSObject.Properties['source']) { $recorded = $entry.source }
  $from = Get-MarketplaceSourceName $recorded
  $source = ''
  if (-not (Test-SameMarketplacePlace $from (Get-MarketplaceSourceName $declared $projectDir))) { $source = $from }
  $has = @(Get-MarketplacePins $recorded | ForEach-Object { $_.Text })
  $gap = @(@($pins) | Where-Object { $_ -and $has -cnotcontains $_.Text } | ForEach-Object { $_.Text })
  return [pscustomobject]@{ Source = $source; Pins = $gap }
}

# ---- A project's lead agent ----
# A project with a lead agent (spec #285, story 46) holds, at its top level, .claude/<name>-settings.json and
# .claude/agents/<name>.md; the `lead` command starts that agent with that file as --settings. -Project reads the lead
# file beside .claude/settings.json, and installs the plugins it turns on at user scope, so no project settings file is
# written back (C26); the tracked file's plugins are installed at project scope as before (Invoke-ProjectPlugins).

# What makes a project one with a lead agent, read by Get-LeadSettings (-Project) and written into the `lead` command
# (Get-LeadLauncherFiles) alike, so the two never disagree: Suffix, the end of a lead settings file's name (<name> is
# the rest, at least one character), and the one-line messages `lead` stops with, each a format string ({0}, {1}: the
# paths or names it names). None holds a character cmd or sh would read: no double quote, $, %, !, ^, & or backtick.
# NoPlugin is the launcher's alone: -Project reads no plugin copy.
function Get-LeadRule {
  [pscustomobject]@{
    Suffix = '-settings.json'
    Typed = 'lead passes its own --agent, --settings, --plugin-dir and --name, so lead starts none with {0} typed'
    Name = 'lead takes a session name after @ of lowercase letters, digits and hyphens only, so lead starts none'
    NoRepo = '{0} is in no git repository, so lead starts none'
    Worktree = '{0} is a worktree, so lead starts none: run lead in the main checkout, {1}'
    None = '{0} has no .claude\<name>-settings.json, so lead starts none'
    Several = 'several lead settings files, so lead starts none: {0}'
    NoAgent = '{0} has no agent file {1}, so lead starts none'
    NoPlugin = '{0} is missing, so lead starts none: run install.ps1 from main, which copies it'
  }
}

# The lead settings file of project $projectDir. Files: each .claude/<name>-settings.json there. File and Name: the one
# such file and its name, when .claude/agents/<name>.md is there too, else ''. Problem: why `lead` starts no lead (story
# 10), with several files or one with no agent file, else ''. No such file is no lead agent: Files empty. Reads only.
function Get-LeadSettings([string]$projectDir) {
  $rule = Get-LeadRule
  $end = [regex]::Escape($rule.Suffix) + '$'
  $r = [pscustomobject]@{ Files = @(); File = ''; Name = ''; Problem = '' }
  $dir = Join-Path $projectDir '.claude'
  if (-not (Test-Path -LiteralPath $dir -PathType Container)) { return $r }
  $r.Files = @(Get-ChildItem -LiteralPath $dir -File -Force | Where-Object { $_.Name -match ('^.+' + $end) } | Sort-Object Name | ForEach-Object { $_.FullName })
  if ($r.Files.Count -eq 0) { return $r }
  if ($r.Files.Count -gt 1) {
    $r.Problem = $rule.Several -f (@($r.Files | ForEach-Object { Split-Path $_ -Leaf }) -join ', ')
    return $r
  }
  $name = (Split-Path $r.Files[0] -Leaf) -replace $end, ''
  $agent = Join-Path $dir "agents\$name.md"
  if (-not (Test-Path -LiteralPath $agent -PathType Leaf)) { $r.Problem = $rule.NoAgent -f $r.Files[0], $agent; return $r }
  $r.File = $r.Files[0]
  $r.Name = $name
  return $r
}

# The `Lead settings` row for Get-LeadSettings' $lead: ok when it found one lead file and that file is a JSON object
# setting none of advisorModel, autoMemoryDirectory and env.CLAUDE_CODE_PLUGIN_DIRS (C15). A --settings file outranks
# .claude/settings.local.json, which keeps the advisor and the shared memory per PC, and its env value of
# CLAUDE_CODE_PLUGIN_DIRS replaces the PC's own user-level one (2.1.346; agent-wiki
# shared/notes/claude-code/2026-12-12-settings-flag-memory-advisor-precedence-2.1.346.md). Settings keys are read in
# their exact case, as Claude Code reads them; an env name in any case, as Windows keeps one variable whatever its case.
function Get-LeadSettingsRow($lead) {
  $keys = 'advisorModel, autoMemoryDirectory, env.CLAUDE_CODE_PLUGIN_DIRS'
  $row = [pscustomobject]@{ Name = 'Lead settings'; Expected = "one .claude/<name>-settings.json, with .claude/agents/<name>.md, that is JSON and sets none of $keys"; Actual = ''; Status = 'FAIL' }
  if ($lead.Problem) { $row.Actual = $lead.Problem; return $row }
  try { $set = ConvertFrom-JsonExact (Read-Utf8 $lead.File) } catch { $row.Actual = "$($lead.File) is not JSON: $($_.Exception.Message)"; return $row }
  if (-not (Test-IsObject $set)) { $row.Actual = "$($lead.File) is not a JSON object"; return $row }
  $found = @()
  foreach ($k in 'advisorModel', 'autoMemoryDirectory') { if (Get-ExactProperty $set $k) { $found += $k } }
  $envProp = Get-ExactProperty $set 'env'
  if ($envProp -and (Test-IsObject $envProp.Value)) {
    foreach ($p in Get-ExactProperties $envProp.Value) { if ($p.Name -ieq 'CLAUDE_CODE_PLUGIN_DIRS') { $found += "env.$($p.Name)" } }
  }
  if ($found.Count) { $row.Actual = "$($lead.File) sets $($found -join ', ')"; return $row }
  $row.Actual = "$($lead.File): JSON, none of those keys"
  $row.Status = 'ok'
  return $row
}

# Installs plugin $id, which a lead settings file turns on, at user scope when `claude plugin list --json` does not show
# it there, then turns it off there: the install turns it on at user scope, where every plain session would load it,
# and the lead file turns it on for the lead's sessions alone, as the designer settings file does the designer plugins.
# One on at user scope that this step installed by an earlier -Project ($recorded: leadPlugins holds it) is turned off
# on every run, so a disable that failed once is tried again (C26: a plain session loads nothing a project added). One
# on there that it never installed is the user's own, put on at user scope on purpose: it stays on (Own), as the owner
# decided on 2026-12-13 (PR #300 review). One off there is left as it is. Invoke-ProjectPlugins never passes a plugin
# the PC's own run keeps on at user scope (Matt Pocock's). Installed: whether this run installed it. Marketplace
# $marketplace is added from $source first when Claude Code's marketplaces (Get-MarketplaceNames) lack it or cannot be
# read; a known list that lacks it with no $source is a failure. The commands run in $runDir, no clone, as
# Install-UserPlugin's do. Returns Done (each change) and Failures (each with its reason).
function Install-LeadPlugin([string]$id, [string]$marketplace, [string]$source, [string]$knownPath, [string]$userSettingsFile, [string]$runDir, [scriptblock]$claude = { & claude @args }, [bool]$recorded = $false) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  $r = [pscustomobject]@{ Done = @(); Failures = @(); Installed = $false; Own = $false }
  # Runs one CLI command; returns whether it worked, and records it in Done or, with its last line, in Failures.
  $run = {
    param([string[]]$a)
    $global:LASTEXITCODE = 0
    $o = @(& $claude @a 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    if ($LASTEXITCODE -eq 0) { $r.Done += "claude $($a -join ' ')"; return $true }
    $r.Failures += "claude $($a -join ' ') failed: $(@($o)[-1])"
    return $false
  }
  New-Item -ItemType Directory -Force $runDir | Out-Null
  Push-Location -LiteralPath $runDir
  try {
    $st = Get-UserPluginState $id $userSettingsFile $claude
    if ($st.State -eq 'unreadable') { $r.Failures += 'claude plugin list --json printed no readable JSON'; return $r }
    if ($st.State -eq 'off') { return $r }
    if ($st.State -eq 'on' -and -not $recorded) { $r.Own = $true; return $r }
    if ($st.State -eq 'missing') {
      $names = Get-MarketplaceNames $claude $knownPath
      $lacks = $null -eq $names -or @($names) -notcontains $marketplace
      if ($lacks -and $source) {
        if (-not (& $run @('plugin', 'marketplace', 'add', $source, '--scope', 'user'))) { return $r }
      } elseif ($lacks -and $null -ne $names) {
        $r.Failures += "the $marketplace marketplace is not known here, and the lead settings file gives no source for it in extraKnownMarketplaces"
        return $r
      }
      if (-not (& $run @('plugin', 'install', $id, '--scope', 'user'))) { return $r }
      $r.Installed = $true
    }
    [void](& $run @('plugin', 'disable', $id, '--scope', 'user'))   # installed just now, or recorded and on
  } finally { Pop-Location }
  return $r
}

# install.ps1 -Project $projectDir. With a lead settings file (Get-LeadSettings) its `Lead settings` row comes first;
# with one, each plugin it turns on is installed at user scope with Install-LeadPlugin; with several or one without its
# agent file, none of a lead file's is, as `lead` would start none (story 10). With or without one, each plugin Get-ProjectPlugins finds
# in the tracked .claude/settings.json, which every session in the clone loads (story 20), is installed with
# Install-ProjectPlugin (so a second run installs nothing, and the tracked settings file keeps its bytes); one both files
# turn on is installed that way alone. Each is then read back for its row; a lead file's plugin fails it while it is on at
# user scope, as a failed disable leaves it, and the next run turns it off, when this step installed it: in this run or
# an earlier one ($recorded, the state file's leadPlugins before the run). One on there that it never installed is the
# user's own: left on, an ok row, and not in LeadPlugins (the ids Update-LeadPluginRecord records). A plugin in $userLevel, one the PC's own run keeps
# on at user scope (Matt Pocock's, #291), is never installed here, whichever file names it. -DryRun (under -Check)
# installs nothing and only reads. $userSettingsFile (~/.claude/settings.json) and $runDir (a folder in no clone) are
# Install-LeadPlugin's. Returns Settings (the files read, the lead file first), Lines (what the run prints, as
# Get-ProjectPluginReport's) and Rows (Name, Expected, Actual, Status, as the check table's): one per plugin, and for a
# file that enables none of its own (the engine's own, Get-ProjectPlugins' Skipped, $userLevel's and those left to the
# tracked file are named there) or cannot be read, one 'Lead plugins' (the lead file) or 'Project plugins' row.
function Invoke-ProjectPlugins([string]$projectDir, [scriptblock]$claude = { & claude @args }, [string]$knownPath = '', [scriptblock]$git = { & git @args }, [switch]$DryRun, [string]$userSettingsFile = '', [string]$runDir = '', [string[]]$userLevel = @(), [string[]]$recorded = @()) {
  $lines = @()
  $rows = @()
  $lead = Get-LeadSettings $projectDir
  if ($lead.Files.Count) { $rows += Get-LeadSettingsRow $lead }
  $tracked = Get-ProjectPlugins $projectDir
  $trackedIds = @($tracked.Plugins | ForEach-Object { $_.Id })
  # Each file's set: the lead file's at user scope, first, then the tracked file's at project scope. A plugin both turn
  # on is the tracked file's alone: that file turns it on for every session in the clone, the lead's included, so the
  # project-scope install is the one they all need, and a user-scope one would add nothing but a switch every other
  # project's sessions read.
  $sets = @()
  if ($lead.File) {
    $sets += [pscustomobject]@{ AtUser = $true; Found = (Get-ProjectPlugins $projectDir $lead.File); Name = 'Lead plugins'
      Want = "each plugin $(Split-Path $lead.File -Leaf) turns on, installed at user scope"; Elsewhere = $trackedIds }
  }
  $sets += [pscustomobject]@{ AtUser = $false; Found = $tracked; Name = 'Project plugins'
    Want = 'each plugin its .claude/settings.json enables, installed'; Elsewhere = @() }
  $plugins = @()
  $leadPlugins = @()
  foreach ($set in $sets) {
    $found = $set.Found
    $mine = @($found.Plugins | Where-Object { $userLevel -notcontains $_.Id -and @($set.Elsewhere) -notcontains $_.Id })
    $kept = @($found.Plugins | Where-Object { $userLevel -contains $_.Id } | ForEach-Object { $_.Id })
    $moved = @($found.Plugins | Where-Object { $userLevel -notcontains $_.Id -and @($set.Elsewhere) -contains $_.Id } | ForEach-Object { $_.Id })
    if ($found.Error) { $rows += [pscustomobject]@{ Name = $set.Name; Expected = $set.Want; Actual = $found.Error; Status = 'FAIL' } }
    elseif ($mine.Count -eq 0) {
      $none = "none enabled in $($found.Settings)"
      if ($found.Skipped.Count) { $none += "; Claude Code loads its own: $($found.Skipped -join ', ')" }
      if ($kept.Count) { $none += "; on at user scope from the PC's own run: $($kept -join ', ')" }
      if ($moved.Count) { $none += "; at project scope, as .claude/settings.json turns it on too: $($moved -join ', ')" }
      $rows += [pscustomobject]@{ Name = $set.Name; Expected = $set.Want; Actual = $none; Status = 'ok' }
    }
    foreach ($p in $mine) { $plugins += [pscustomobject]@{ P = $p; AtUser = $set.AtUser } }
  }
  foreach ($entry in $plugins) {
    $p = $entry.P
    $atUser = $entry.AtUser
    $installedNow = $false
    $unpinned = ''
    if (-not $DryRun) {
      $lines += [pscustomobject]@{ Text = "==> Plugin $($p.Id)"; Color = 208 }
      if ($atUser) {
        # The add runs in $runDir, so a local marketplace's path is made full from the project's folder.
        $source = $p.Source
        $kind = ''
        if ($p.Declared -and $p.Declared.PSObject.Properties['source']) { $kind = [string]$p.Declared.source }
        if (($kind -ceq 'directory' -or $kind -ceq 'file') -and $source -and -not [IO.Path]::IsPathRooted($source)) { $source = [IO.Path]::GetFullPath((Join-Path $projectDir $source)) }
        try { $res = Install-LeadPlugin $p.Id $p.Marketplace $source $knownPath $userSettingsFile $runDir $claude ($recorded -ccontains $p.Id) }
        catch { $res = [pscustomobject]@{ Done = @(); Failures = @($_.Exception.Message); Installed = $false; Own = $false } }
        $installedNow = [bool]$res.Installed
        foreach ($d in @($res.Done)) { $lines += [pscustomobject]@{ Text = "    $d"; Color = 0 } }
        foreach ($f in @($res.Failures)) { $lines += [pscustomobject]@{ Text = "    $f"; Color = 203 } }
        if ($res.Own) { $lines += [pscustomobject]@{ Text = '    on at user scope as your own, which -Project did not install: left on'; Color = 244 } }
        elseif (-not @($res.Done).Count -and -not @($res.Failures).Count) { $lines += [pscustomobject]@{ Text = '    already installed at user scope'; Color = 244 } }
      } else {
        try { $res = Install-ProjectPlugin $projectDir $p.Id $p.Marketplace $p.Source $claude $knownPath $git }
        catch { $res = New-ProjectPluginFailure $projectDir $p.Id $p.Marketplace $p.Source $_.Exception.Message }
        $lines += @(Get-ProjectPluginReport $res $projectDir $p.Id $p.Marketplace $p.Source)
      }
    }
    $leftOn = $false
    if ($atUser) {
      $expected = 'at user scope, off there'
      try { $u = Get-UserPluginState $p.Id $userSettingsFile $claude } catch { $u = [pscustomobject]@{ State = 'unreadable'; Error = $_.Exception.Message } }
      $installed = ($u.State -eq 'on' -or $u.State -eq 'off') -and -not $u.Error
      # The lead's: installed by this step, in this run or an earlier one (leadPlugins). Any other plugin at user scope
      # is the user's own, its switch theirs: neither turned off (Install-LeadPlugin) nor recorded.
      $ours = $installedNow -or ($recorded -ccontains $p.Id)
      $leftOn = $u.State -eq 'on' -and $ours   # every plain session loads it (C26): a FAIL, which the next run's disable clears
      if ($u.State -eq 'on' -or $u.State -eq 'off') { $actual = "installed, $($u.State) at user scope" }
      elseif ($u.State -eq 'unreadable') { $actual = 'unreadable: claude plugin list --json printed no readable JSON' }
      else { $actual = 'missing' }
      if ($leftOn) { $actual += ', so every plain session loads it' }
      elseif ($u.State -eq 'on') { $actual += " as the user's own, which -Project did not install, so it stays on" }
      if ($u.Error) { $actual = "${actual}: $($u.Error)" }
      if ($ours -and ($u.State -eq 'on' -or $u.State -eq 'off')) { $leadPlugins += $p.Id }
    } else {
      $expected = 'at project scope'
      try { $s = Get-ProjectPluginState $projectDir $p.Id $claude $git } catch { $s = [pscustomobject]@{ State = 'unreadable'; Detail = $_.Exception.Message } }
      $installed = $s.State -eq 'installed'
      $actual = $s.State
      if ($s.Detail) { $actual = "$($s.State): $($s.Detail)" }
    }
    # Once the plugin is installed, on every run and under -Check, a marketplace the project gives a source for in
    # extraKnownMarketplaces is compared with the source this PC knows it from (Get-MarketplaceGap): the place it points
    # to, and each ref, path and sparsePaths the project pins. Another place, a pin missing or different, or no readable
    # record fails the row, so neither a pin the add dropped nor a marketplace known from elsewhere is a silent ok (#115).
    # A marketplace the project gives no source for is not compared.
    if ($p.Declared -and $installed) {
      $declaredName = Get-MarketplaceSourceName $p.Declared $projectDir
      $pinTexts = @(@($p.Pins) | ForEach-Object { $_.Text })
      $gap = Get-MarketplaceGap $knownPath $p.Marketplace $p.Declared $p.Pins $projectDir
      if ($null -eq $gap) {
        $unpinned = "no readable record of the $($p.Marketplace) marketplace in $knownPath to show it comes from $declaredName"
        if ($pinTexts.Count) { $unpinned += " with its pinned $($pinTexts -join ', ')" }
      }
      else {
        $parts = @()
        if ($gap.Source) { $parts += "from $($gap.Source), not the project's $declaredName" }
        if (@($gap.Pins).Count) {
          $parts += "without its pinned $(@($gap.Pins) -join ', ')"
          $cannot = @(@($gap.Pins) | Where-Object { @($p.Dropped) -ccontains $_ })
          if ($cannot.Count) { $parts[-1] += " ($($cannot -join ', '): claude plugin marketplace add cannot take it)" }
        }
        if ($parts.Count) { $unpinned = "the $($p.Marketplace) marketplace is known here $($parts -join ', and ')" }
      }
      if ($unpinned -and -not $DryRun) { $lines += [pscustomobject]@{ Text = "    $unpinned"; Color = 203 } }
    }
    $status = 'FAIL'
    if ($installed -and -not $leftOn) { $status = 'ok' }
    if ($unpinned) { $actual = "$actual; $unpinned"; $status = 'FAIL' }
    $rows += [pscustomobject]@{ Name = $p.Id; Expected = $expected; Actual = $actual; Status = $status }
  }
  return [pscustomobject]@{ Settings = (@($sets | ForEach-Object { $_.Found.Settings }) -join ', '); Lines = $lines; Rows = $rows; LeadPlugins = $leadPlugins }
}

# Records under leadPlugins in the state file $statePath (an array of plugin ids) the lead-file plugins a -Project run
# handled, $ids (Invoke-ProjectPlugins' LeadPlugins: installed at user scope, off there), so /setup:setup-check allows
# them at user scope and false in enabledPlugins. A union across projects: an id already recorded stays, unless
# Get-UserPluginState reads it as no longer installed at user scope (a list it cannot read drops nothing). The file is
# written only when the list changes, every other key kept. Not under -Check. Returns the list.
function Update-LeadPluginRecord([string]$statePath, [string[]]$ids, [string]$userSettingsFile, [scriptblock]$claude = { & claude @args }) {
  $had = @(Get-StateValue $statePath 'leadPlugins' | Where-Object { $_ } | ForEach-Object { [string]$_ })
  $list = @()
  foreach ($id in $had) {
    if ($list -ccontains $id) { continue }
    if (@($ids) -cnotcontains $id -and (Get-UserPluginState $id $userSettingsFile $claude).State -eq 'missing') { continue }
    $list += $id
  }
  foreach ($id in @($ids | Where-Object { $_ })) { if ($list -cnotcontains $id) { $list += $id } }
  $known = $null -ne (Get-StateValue $statePath 'leadPlugins')
  if (($list -join "`n") -cne ($had -join "`n") -or (-not $known -and $list.Count)) { Set-StateValue $statePath 'leadPlugins' ([string[]]$list) }
  return $list
}

# ---- The designer plugins ----
# The designer plugins (Get-DesignerPlugins, #201) live at user scope, turned off there; the designer settings file turns
# them on for a designer session alone. logo-design is third-party code, so it runs only at the commit that was read
# before it was installed (agent-wiki claude-setup/2026-12-04-designer-agent.md): the installer keeps a checkout of its
# repo at that commit and adds the checkout as a local marketplace. Claude Code's own pin, a `#<ref>` on the add, cannot
# hold it: 2.1.336 clones a ref with `git clone --branch`, which takes no commit id (a full one only behind a feature
# flag), and the repo has no tag at that commit. The step runs on every run, after the clean slate, which uninstalls
# every user plugin and removes every marketplace but claude-plugins-official once per PC. Each function takes the CLI,
# git and the paths as parameters, so the tests run them on a fake `claude`, a scratch repo and scratch folders.

# logo-design's marketplace, its repo, the commit read on 2026-12-04 and the checkout in $designerTools. Moving the pin
# needs a fresh read of the new commit's scripts first.
function Get-DesignerPin([string]$designerTools) {
  [pscustomobject]@{ Marketplace = 'logo-design-skill'; Url = 'https://github.com/kaankiziltug/logo-design-skill'
    Commit = 'e9eaddc07895575253d6663320354a708f53e955'; Dir = (Join-Path $designerTools 'logo-design-skill') }
}

# Where the checkout $dir stands against commit $commit: State 'same' (HEAD is $commit and its files are the commit's,
# no more), 'missing' (no folder), 'moved' (HEAD is another commit), 'changed' (a tracked file differs, or an untracked
# or ignored file is there: Claude Code copies a directory marketplace's folder whole but for its root .git, 2.1.336,
# so any such file would reach the installed plugin) or 'unreadable' (no git checkout of its own); Head, the commit it
# is at. Reads only: git's optional index refresh is off.
function Get-PinnedCheckoutState([string]$dir, [string]$commit, [scriptblock]$git = { & git @args }) {
  $s = [pscustomobject]@{ State = 'missing'; Head = '' }
  if (-not (Test-Path -LiteralPath $dir)) { return $s }
  $s.State = 'unreadable'
  if (-not (Test-Path -LiteralPath (Join-Path $dir '.git'))) { return $s }
  $h = Invoke-Git $git @('--no-optional-locks', '-C', $dir, 'rev-parse', 'HEAD')
  if ($h.Code -ne 0 -or $h.Text -notmatch '^[0-9a-f]{40}$') { return $s }
  $s.Head = $h.Text
  if ($s.Head -ne $commit) { $s.State = 'moved'; return $s }
  $c = Invoke-Git $git @('--no-optional-locks', '-C', $dir, 'status', '--porcelain', '--untracked-files=all', '--ignored')
  if ($c.Code -ne 0) { return $s }
  if ($c.Text) { $s.State = 'changed' } else { $s.State = 'same' }
  return $s
}

# Puts the checkout $dir at commit $commit of the repo at $url: cloned with no checkout when missing (so no other
# commit's files are written), fetched when it lacks the commit, then switched to it, detached. A checkout 'changed'
# (a changed tracked file, or an untracked or ignored one) or a folder that is no checkout is left as it is, and fails. Returns Action ('', 'cloned', 'moved' or 'failed'),
# Error, and State, the Get-PinnedCheckoutState it leaves.
function Install-PinnedCheckout([string]$dir, [string]$url, [string]$commit, [scriptblock]$git = { & git @args }) {
  $r = [pscustomobject]@{ Action = ''; Error = ''; State = (Get-PinnedCheckoutState $dir $commit $git) }
  $fail = { param([string]$why) $r.Action = 'failed'; $r.Error = "${dir}: $why"; $r }
  if ($r.State.State -eq 'same') { return $r }
  if ($r.State.State -eq 'changed') { return (& $fail "a file differs from commit $commit (changed, untracked or ignored); left as it is") }
  if ($r.State.State -eq 'unreadable') { return (& $fail 'not a git checkout; move it away, then run the installer again') }
  if ($r.State.State -eq 'missing') {
    New-Item -ItemType Directory -Force (Split-Path $dir) | Out-Null
    $c = Invoke-Git $git @('clone', '--quiet', '--no-checkout', '--', $url, $dir)
    if ($c.Code -ne 0) { return (& $fail "git clone $url failed: $($c.Message)") }
    $r.Action = 'cloned'
  } else { $r.Action = 'moved' }
  if ((Invoke-Git $git @('-C', $dir, 'cat-file', '-e', "$commit^{commit}")).Code -ne 0) {
    $f = Invoke-Git $git @('-C', $dir, 'fetch', '--quiet', 'origin')
    if ($f.Code -ne 0) { return (& $fail "git fetch failed: $($f.Message)") }
  }
  $co = Invoke-Git $git @('-C', $dir, 'checkout', '--quiet', '--detach', $commit)
  if ($co.Code -ne 0) { return (& $fail "git checkout $commit failed: $($co.Message)") }
  $r.State = Get-PinnedCheckoutState $dir $commit $git
  if ($r.State.State -ne 'same') { return (& $fail "$($r.State.State) after the checkout of $commit") }
  return $r
}

# The designer plugins as this PC holds them, read only: Checkout (Get-PinnedCheckoutState of $pin's), Market ($pin's
# marketplace record in $knownPath against its checkout, as Get-MarketplaceGap gives it: $null with no record, Source ''
# when it is the checkout), Listed (each of $ids `claude plugin list --json` shows at user scope, but for an entry whose
# errorDetails say it is absent: plugin-not-installed or plugin-cache-miss, 2.1.336), Errors (Id and Error, the first of
# its errors, for each listed one with another error: a load failure or a deprecation warning, which a reinstall would
# not clear; an error with no errorDetails counts here too), Off (each the user settings file $userSettingsFile sets
# false in enabledPlugins, keys in their exact case, as ConvertFrom-JsonExact reads them) and ListError.
function Get-DesignerPluginsState([string[]]$ids, $pin, [string]$knownPath, [string]$userSettingsFile, [scriptblock]$claude = { & claude @args }, [scriptblock]$git = { & git @args }) {
  $s = [pscustomobject]@{ Checkout = (Get-PinnedCheckoutState $pin.Dir $pin.Commit $git); Market = $null; Listed = @(); Errors = @(); Off = @(); ListError = '' }
  $s.Market = Get-MarketplaceGap $knownPath $pin.Marketplace ([pscustomobject]@{ source = 'directory'; path = $pin.Dir }) @()
  $c = Invoke-Git $claude @('plugin', 'list', '--json')   # UTF-8, as git's output (Invoke-Git)
  $text = ($c.Lines -join "`n").Trim()
  $user = @()
  $faults = @()
  try {
    if ($c.Code -ne 0 -or -not $text) { throw 'no list' }
    foreach ($p in @($text | ConvertFrom-Json | ForEach-Object { $_ } | Where-Object { $_ -and $_.id })) {   # 5.1 returns a JSON array as one object
      if ($p.scope -ne 'user') { continue }
      $errors = @()
      if ($p.PSObject.Properties['errors']) { $errors = @($p.errors | Where-Object { $_ }) }
      $kinds = @()
      if ($p.PSObject.Properties['errorDetails']) { $kinds = @($p.errorDetails | Where-Object { $_ -and $_.PSObject.Properties['type'] } | ForEach-Object { [string]$_.type }) }
      if (@($kinds | Where-Object { $_ -eq 'plugin-not-installed' -or $_ -eq 'plugin-cache-miss' }).Count) { continue }
      $user += [string]$p.id
      if ($errors.Count) { $faults += [pscustomobject]@{ Id = [string]$p.id; Error = [string]$errors[0] } }
    }
  } catch { $s.ListError = 'claude plugin list --json printed no readable JSON' }
  $s.Listed = @($ids | Where-Object { $user -ccontains $_ })
  $s.Errors = @($faults | Where-Object { $ids -ccontains $_.Id })
  $set = $null
  if ($userSettingsFile -and (Test-Path -LiteralPath $userSettingsFile -PathType Leaf)) { try { $set = ConvertFrom-JsonExact (Read-Utf8 $userSettingsFile) } catch { $set = $null } }
  $enabled = $null
  if (Test-IsObject $set) { $enabled = Get-ExactProperty $set 'enabledPlugins' }
  if ($enabled -and (Test-IsObject $enabled.Value)) {
    foreach ($id in $ids) {
      $v = Get-ExactProperty $enabled.Value $id
      if ($v -and $v.Value -is [bool] -and -not $v.Value) { $s.Off += $id }
    }
  }
  return $s
}

# Installs the designer plugins $ids at user scope and turns each off there; a second run changes nothing. First $pin's
# checkout (Install-PinnedCheckout). Then the marketplaces: $pin's is added from the checkout, once a record of it from
# anywhere else is removed (the 2026-12-04 probe added it from GitHub, unpinned), and claude-plugins-official from
# anthropics/claude-plugins-official when Claude Code's marketplaces (Get-MarketplaceNames) lack it. A plugin of $pin's
# marketplace installed from anything but the checkout at the pin is uninstalled first, and it is installed only once
# the checkout is at the pin and is its marketplace's record, so unread code is never installed. Then each plugin not at
# user scope is installed (`claude plugin install <id> --scope user`, which turns it on there) and each one not off
# there is turned off (`claude plugin disable <id> --scope user`). The CLI runs in the checkout's parent folder, not the
# folder the install started in: a plugin install in a clone can rewrite its tracked .claude/settings.json, as a
# project-scope one does (2.1.332). Returns Done (each change) and Failures (each with its reason); the
# `Designer plugins` row reads the result.
function Install-DesignerPlugins([string[]]$ids, $pin, [string]$knownPath, [string]$userSettingsFile, [scriptblock]$claude = { & claude @args }, [scriptblock]$git = { & git @args }) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  $r = [pscustomobject]@{ Done = @(); Failures = @() }
  $short = $pin.Commit.Substring(0, 7)
  $here = Split-Path $pin.Dir
  New-Item -ItemType Directory -Force $here | Out-Null
  Push-Location -LiteralPath $here
  try {
    # Runs one CLI command; returns whether it worked, and records it in Done or, with its last line, in Failures.
    $run = {
      param([string[]]$a)
      $global:LASTEXITCODE = 0
      $o = @(& $claude @a 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
      if ($LASTEXITCODE -eq 0) { $r.Done += "claude $($a -join ' ')"; return $true }
      $r.Failures += "claude $($a -join ' ') failed: $(@($o)[-1])"
      return $false
    }
    $co = Install-PinnedCheckout $pin.Dir $pin.Url $pin.Commit $git
    if ($co.Action -eq 'failed') { $r.Failures += $co.Error }
    elseif ($co.Action) { $r.Done += "$($co.Action) $($pin.Dir) at $short" }
    $st = Get-DesignerPluginsState $ids $pin $knownPath $userSettingsFile $claude $git
    if ($st.ListError) { $r.Failures += $st.ListError; return $r }
    $mine = @($ids | Where-Object { ($_ -split '@')[-1] -eq $pin.Marketplace })
    if ($co.Action -eq 'moved' -or $null -eq $st.Market -or $st.Market.Source) {
      foreach ($id in @($mine | Where-Object { $st.Listed -ccontains $_ })) { [void](& $run @('plugin', 'uninstall', $id, '--scope', 'user')) }
    }
    $names = Get-MarketplaceNames $claude $knownPath
    if ($co.State.State -eq 'same') {
      $there = ($null -ne $st.Market) -or ($null -ne $names -and @($names) -ccontains $pin.Marketplace)
      if ($there -and ($null -eq $st.Market -or $st.Market.Source)) {
        if (& $run @('plugin', 'marketplace', 'remove', $pin.Marketplace)) { $there = $false }
      }
      if (-not $there) { [void](& $run @('plugin', 'marketplace', 'add', $pin.Dir, '--scope', 'user')) }
    }
    if (@($ids | Where-Object { $_ -like '*@claude-plugins-official' }).Count -and ($null -eq $names -or @($names) -notcontains 'claude-plugins-official')) {
      [void](& $run @('plugin', 'marketplace', 'add', 'anthropics/claude-plugins-official', '--scope', 'user'))
    }
    $st = Get-DesignerPluginsState $ids $pin $knownPath $userSettingsFile $claude $git
    $pinned = $st.Checkout.State -eq 'same' -and $null -ne $st.Market -and -not $st.Market.Source
    foreach ($id in $ids) {
      if ($st.Listed -ccontains $id) { continue }
      if ($mine -ccontains $id -and -not $pinned) { $r.Failures += "${id}: not installed while the $($pin.Marketplace) marketplace is not $($pin.Dir) at $short"; continue }
      [void](& $run @('plugin', 'install', $id, '--scope', 'user'))
    }
    $st = Get-DesignerPluginsState $ids $pin $knownPath $userSettingsFile $claude $git
    foreach ($id in @($st.Listed | Where-Object { $st.Off -cnotcontains $_ })) { [void](& $run @('plugin', 'disable', $id, '--scope', 'user')) }
  } finally { Pop-Location }
  return $r
}

# The `Designer plugins` row from Get-DesignerPluginsState's $s: ok when each of $ids is installed and off at user scope
# with no error, and $pin's checkout is at its commit with no file changed or added and is its marketplace's record.
# Actual names each gap, a listed plugin's error among them. Reads only.
function Get-DesignerPluginsRow($s, [string[]]$ids, $pin) {
  $short = $pin.Commit.Substring(0, 7)
  $gaps = @()
  if ($s.Checkout.State -eq 'moved') { $gaps += "$($pin.Dir) at $($s.Checkout.Head.Substring(0, 7)), not $short" }
  elseif ($s.Checkout.State -ne 'same') { $gaps += "$($pin.Dir) $($s.Checkout.State)" }
  if ($null -eq $s.Market) { $gaps += "no record of the $($pin.Marketplace) marketplace" }
  elseif ($s.Market.Source) { $gaps += "the $($pin.Marketplace) marketplace is known from $($s.Market.Source), not the checkout" }
  if ($s.ListError) { $gaps += $s.ListError }
  else {
    foreach ($id in $ids) {
      if ($s.Listed -cnotcontains $id) { $gaps += "$id not installed at user scope"; continue }
      foreach ($e in @($s.Errors | Where-Object { $_.Id -ceq $id })) { $gaps += "$id at user scope: $($e.Error)" }
      if ($s.Off -cnotcontains $id) { $gaps += "$id on at user scope" }
    }
  }
  $names = @($ids | ForEach-Object { ($_ -split '@')[0] }) -join ', '
  $actual = "installed and off; $($pin.Marketplace) at $short"
  if ($gaps.Count) { $actual = $gaps -join '; ' }
  $status = 'ok'
  if ($gaps.Count) { $status = 'FAIL' }
  [pscustomobject]@{ Name = 'Designer plugins'; Expected = "$names installed and off at user scope; $($pin.Marketplace) from $($pin.Dir) at $short"; Actual = $actual; Status = $status }
}

# ---- Matt Pocock's plugin ----
# On in every CLI session (spec #285): installed at user scope and turned on there with `claude plugin enable --scope
# user` (C28), never through the template, whose enabledPlugins would replace the PC's whole object and drop the
# designer plugins' off switches (Merge-ClaudeSettings). Each install of it at project scope, the setup's own from before
# #291 and -Project's among them, is uninstalled once it is on at user scope (C25). Each function takes the CLI and the paths as parameters, so the
# tests run them on a fake `claude` and scratch folders.

# Plugin $id at user scope, read only. State: 'on' (listed at user scope and true in $userSettingsFile's enabledPlugins,
# its exact key, as Claude Code reads it), 'off' (listed, and not true there), 'missing' (not listed at user scope, or
# listed with errorDetails that say it is absent: plugin-not-installed or plugin-cache-miss, 2.1.336) or 'unreadable'
# (no readable list). Error: the first error of a listed user-scope entry with another error, a load failure a reinstall
# would not clear. Projects: the projectPath of each project-scope entry with no error, an install; one with an error,
# such as "enabled in project settings but isn't installed", is none.
function Get-UserPluginState([string]$id, [string]$userSettingsFile, [scriptblock]$claude = { & claude @args }) {
  $s = [pscustomobject]@{ State = 'unreadable'; Error = ''; Projects = @() }
  $c = Invoke-Git $claude @('plugin', 'list', '--json')   # UTF-8, as git's output (Invoke-Git)
  $text = ($c.Lines -join "`n").Trim()
  try {
    if ($c.Code -ne 0 -or -not $text) { throw 'no list' }
    $listed = @($text | ConvertFrom-Json | ForEach-Object { $_ } | Where-Object { $_ -and $_.id -ceq $id })   # 5.1 returns a JSON array as one object
  } catch { return $s }
  $s.State = 'missing'
  foreach ($p in $listed) {
    $errors = @()
    if ($p.PSObject.Properties['errors']) { $errors = @($p.errors | Where-Object { $_ }) }
    if ($p.scope -eq 'project') {
      if ($errors.Count -eq 0 -and $p.PSObject.Properties['projectPath'] -and $p.projectPath) { $s.Projects += [string]$p.projectPath }
      continue
    }
    if ($p.scope -ne 'user') { continue }
    $kinds = @()
    if ($p.PSObject.Properties['errorDetails']) { $kinds = @($p.errorDetails | Where-Object { $_ -and $_.PSObject.Properties['type'] } | ForEach-Object { [string]$_.type }) }
    if (@($kinds | Where-Object { $_ -eq 'plugin-not-installed' -or $_ -eq 'plugin-cache-miss' }).Count) { continue }
    $s.State = 'off'
    if ($errors.Count) { $s.Error = [string]$errors[0] }
  }
  if ($s.State -ne 'off') { return $s }
  $set = $null
  if ($userSettingsFile -and (Test-Path -LiteralPath $userSettingsFile -PathType Leaf)) { try { $set = ConvertFrom-JsonExact (Read-Utf8 $userSettingsFile) } catch { $set = $null } }
  $enabled = $null
  if (Test-IsObject $set) { $enabled = Get-ExactProperty $set 'enabledPlugins' }
  if ($enabled -and (Test-IsObject $enabled.Value)) {
    $v = Get-ExactProperty $enabled.Value $id
    if ($v -and $v.Value -is [bool] -and $v.Value) { $s.State = 'on' }
  }
  return $s
}

# Installs plugin $id at user scope and turns it on there, then, once a fresh Get-UserPluginState read shows it on there
# with no error, uninstalls each install of it at project scope; otherwise those stay, and a failure says why (one
# naming the state when no install stays and no command failed). A second run changes nothing. Marketplace $marketplace is added from $source before the install when Claude Code's marketplaces
# (Get-MarketplaceNames: the CLI's list, else $knownPath) lack it or neither says (adding one the config has already
# exits 0, 2.1.332). The user-scope commands run in $runDir, no clone, as Install-DesignerPlugins's do: an install in a
# clone can rewrite its tracked .claude/settings.json (2.1.332). A project-scope uninstall runs in the folder its install
# was made from, as the CLI takes the project from where it runs, and that folder's .claude/settings.json, which the CLI
# rewrites, gets its bytes back: the installer changes no file of a clone. A folder since removed (a worktree) is made
# again, empty, for its uninstall, and removed after it (#370). With -Update (better-tui, #336), a plugin already
# installed at user scope is updated first: its marketplace refreshed, then `claude plugin update`, which moves it only
# to a new version (2.1.347); a failed one leaves the installed copy, on. Returns Done (each change), Failures (each
# with its reason), RunFailures (those of Failures the row cannot show, as it reads user scope alone, so the run fails
# for them: a failed project-scope uninstall, a folder made for one and left, a failed update) and Gone (each
# install's folder that is no longer there and was not made again: while the project-scope installs stay, or when it
# cannot be made; its record stays and loads nothing).
function Install-UserPlugin([string]$id, [string]$marketplace, [string]$source, [string]$knownPath, [string]$userSettingsFile, [string]$runDir, [scriptblock]$claude = { & claude @args }, [switch]$Update) {
  $ErrorActionPreference = 'Continue'   # Windows PowerShell 5.1 throws on a native command's stderr under 'Stop'
  $r = [pscustomobject]@{ Done = @(); Failures = @(); RunFailures = @(); Gone = @() }
  # Records failure $f, in RunFailures too when $failsRun.
  $fail = {
    param([string]$f, [bool]$failsRun)
    $r.Failures += $f
    if ($failsRun) { $r.RunFailures += $f }
  }
  # Runs one CLI command in the current folder; returns whether it worked, and records it in Done or, with its last
  # line, as a failure ($failsRun: one the row cannot show). $where names the folder in the record.
  $run = {
    param([string[]]$a, [string]$where = '', [bool]$failsRun = $false)
    $said = "claude $($a -join ' ')"
    if ($where) { $said = "$said in $where" }
    $global:LASTEXITCODE = 0
    $o = @(& $claude @a 2>&1 | ForEach-Object { "$_".Trim() } | Where-Object { $_ })
    if ($LASTEXITCODE -eq 0) { $r.Done += $said; return $true }
    & $fail "$said failed: $(@($o)[-1])" $failsRun
    return $false
  }
  # Deletes folders $dirs (innermost first), made for an uninstall, each only while empty and never recursively: the
  # first one the uninstall wrote into stays, a failure of the run's.
  $unmake = {
    param([string[]]$dirs)
    foreach ($d in $dirs) {
      try { [IO.Directory]::Delete($d, $false) }
      catch { & $fail "left $d, made for the uninstall of $id there: $($_.Exception.GetBaseException().Message)" $true; return }
    }
  }
  New-Item -ItemType Directory -Force $runDir | Out-Null
  Push-Location -LiteralPath $runDir
  try {
    $st = Get-UserPluginState $id $userSettingsFile $claude
    if ($st.State -eq 'unreadable') { $r.Failures += 'claude plugin list --json printed no readable JSON'; return $r }
    if ($st.State -eq 'missing') {
      $names = Get-MarketplaceNames $claude $knownPath
      if ($null -eq $names -or @($names) -notcontains $marketplace) { [void](& $run @('plugin', 'marketplace', 'add', $source, '--scope', 'user')) }
      [void](& $run @('plugin', 'install', $id, '--scope', 'user'))
      $st = Get-UserPluginState $id $userSettingsFile $claude
    } elseif ($Update) {
      if (& $run @('plugin', 'marketplace', 'update', $marketplace) '' $true) { [void](& $run @('plugin', 'update', $id, '--scope', 'user') '' $true) }
    }
    if ($st.State -eq 'off') { [void](& $run @('plugin', 'enable', $id, '--scope', 'user')) }
    # The project-scope installs go only once a fresh read shows it on at user scope with no error, as the row's ok:
    # offline, or after a failed install or enable, they are the PC's only copy that loads, so they stay.
    $was = $st
    $st = Get-UserPluginState $id $userSettingsFile $claude
    if ($st.State -ne 'on' -or $st.Error) {
      $listed = @($st.Projects)
      if ($st.State -eq 'unreadable') { $listed = @($was.Projects) }
      $kept = @()
      foreach ($path in $listed) {
        if (Test-Path -LiteralPath $path -PathType Container) { $kept += $path } else { $r.Gone += $path }
      }
      $why = 'claude plugin list --json printed no readable JSON'
      if ($st.State -eq 'on') { $why = "it is on at user scope with an error: $($st.Error)" }
      elseif ($st.State -eq 'off') { $why = 'it is off at user scope' }
      elseif ($st.State -eq 'missing') { $why = 'it is not installed at user scope' }
      if ($kept.Count) { $r.Failures += "kept the project-scope installs of $id in $($kept -join ', '): $why" }
      elseif (-not $r.Failures.Count) { $r.Failures += "${id}: $why" }   # else the run would say it is on, in grey
      return $r
    }
    foreach ($path in @($st.Projects)) {
      # An install from a folder since removed (a worktree): the CLI takes the project from the folder it runs in and
      # from nothing else (2.1.350: from another folder it refuses), so that folder, and each missing parent, is made
      # again, empty, for the uninstall, and goes again after it, only while empty (#370). One that cannot be made (no
      # root, a drive since removed) stays in Gone.
      $made = @()   # innermost first
      if (-not (Test-Path -LiteralPath $path -PathType Container)) {
        try {
          if (-not [IO.Path]::IsPathRooted($path)) { throw "$path is not a full path" }
          $missing = @()   # outermost first
          $up = $path
          while ($up -and -not (Test-Path -LiteralPath $up -PathType Container)) { $missing = @($up) + $missing; $up = Split-Path -Parent $up }
          if (-not $up) { throw "no folder of $path is there" }
          foreach ($d in $missing) { [void][IO.Directory]::CreateDirectory($d); $made = @($d) + $made }
        } catch {
          & $unmake $made
          $r.Gone += $path
          continue
        }
      }
      $file = Join-Path $path '.claude\settings.json'
      $saved = $null
      if (Test-Path -LiteralPath $file -PathType Leaf) { $saved = [IO.File]::ReadAllBytes($file) }
      Push-Location -LiteralPath $path
      try { [void](& $run @('plugin', 'uninstall', $id, '--scope', 'project') $path $true) }
      finally {
        Pop-Location
        $now = $null
        if (Test-Path -LiteralPath $file -PathType Leaf) { $now = [IO.File]::ReadAllBytes($file) }
        if ($null -eq $saved -and $null -ne $now) { Remove-Item -LiteralPath $file -Force }
        elseif ($null -ne $saved -and ($null -eq $now -or [Convert]::ToBase64String($now) -ne [Convert]::ToBase64String($saved))) { [IO.File]::WriteAllBytes($file, $saved) }
        if ($made.Count) {
          # In a folder made for it, the .claude folder the uninstall wrote the settings file into is its too.
          $dot = Join-Path $path '.claude'
          if (Test-Path -LiteralPath $dot -PathType Container) { & $unmake (@($dot) + $made) } else { & $unmake $made }
        }
      }
    }
  } finally { Pop-Location }
  return $r
}

# The row $name (`Matt Pocock plugin`, `better-tui plugin`) from Get-UserPluginState's $s: ok when $id is installed and on
# at user scope with no error. Reads only.
function Get-UserPluginRow($s, [string]$id, [string]$name) {
  $actual = 'claude plugin list --json printed no readable JSON'
  if ($s.State -eq 'on') { $actual = 'installed and on at user scope' }
  elseif ($s.State -eq 'off') { $actual = 'off at user scope' }
  elseif ($s.State -eq 'missing') { $actual = 'not installed at user scope' }
  if ($s.Error) { $actual = "${actual}: $($s.Error)" }
  $status = 'FAIL'
  if ($s.State -eq 'on' -and -not $s.Error) { $status = 'ok' }
  [pscustomobject]@{ Name = $name; Expected = "$id installed and on at user scope"; Actual = $actual; Status = $status }
}

# ---- agent-wiki ----
# The private Doofess/agent-wiki repo, cloned to C:\dev\agent-wiki on every PC, whatever folder this clone is in: cloned
# when it is missing, fast-forwarded when it is clean and behind. Local changes and unpushed commits are never touched,
# only reported. Each function takes the folder as $dir and git as $git (a scriptblock that gets the arguments), so the
# tests run them on a scratch folder against a scratch bare remote.

# git with GitHub CLI's credentials and no other credential helper, as gh's own git calls run, and never a password
# prompt: a missing or signed-out gh fails the command instead of waiting.
function Invoke-GhGit {
  $savedPrompt = $env:GIT_TERMINAL_PROMPT
  $env:GIT_TERMINAL_PROMPT = '0'
  try { & git -c credential.helper= -c 'credential.helper=!gh auth git-credential' @args }
  finally { $env:GIT_TERMINAL_PROMPT = $savedPrompt }
}

# The clone at $dir, read without writing anything (no fetch: the remote's tip comes from ls-remote, and status takes no
# lock), so -Check uses it. Returns State, Detail, and the Remote and tracking Ref a fast-forward uses. State, in the
# order it is decided:
#   missing      no folder at $dir
#   not a clone  a folder with no .git
#   dirty        uncommitted changes or untracked files
#   detached     HEAD is on no branch
#   unreachable  ls-remote failed (offline, or gh not signed in)
#   ahead        commits the remote does not have
#   diverged     commits on both sides
#   behind       remote commits this clone does not have
#   clean        the remote's commit (or no commit on either side: an empty wiki)
function Get-WikiState([string]$dir, [scriptblock]$git = { & git @args }) {
  $s = [pscustomobject]@{ State = ''; Detail = ''; Remote = 'origin'; Ref = '' }
  $at = { param([string[]]$a) Invoke-Git $git (@('-C', $dir) + $a) }
  if (-not (Test-Path -LiteralPath $dir)) { $s.State = 'missing'; $s.Detail = "no folder at $dir"; return $s }
  if (-not (Test-Path -LiteralPath (Join-Path $dir '.git'))) { $s.State = 'not a clone'; $s.Detail = "$dir is not a git clone"; return $s }
  $status = & $at @('--no-optional-locks', 'status', '--porcelain')
  if ($status.Code -ne 0) { $s.State = 'not a clone'; $s.Detail = "git status failed: $($status.Message)"; return $s }
  $changes = @($status.Lines | Where-Object { $_.Trim() }).Count
  if ($changes -gt 0) { $s.State = 'dirty'; $s.Detail = "$changes uncommitted or untracked file(s)"; return $s }
  $b = & $at @('symbolic-ref', '-q', '--short', 'HEAD')
  if ($b.Code -ne 0 -or -not $b.Text) { $s.State = 'detached'; $s.Detail = 'HEAD is on no branch'; return $s }
  $branch = $b.Text
  # The branch's upstream when it has one (a clone sets it), else the remote's branch of the same name.
  $cfg = & $at @('config', '--get', "branch.$branch.remote")
  if ($cfg.Code -eq 0 -and $cfg.Text) { $s.Remote = $cfg.Text }
  $cfg = & $at @('config', '--get', "branch.$branch.merge")
  $merge = if ($cfg.Code -eq 0 -and $cfg.Text) { $cfg.Text } else { "refs/heads/$branch" }
  $short = $merge -replace '^refs/heads/', ''
  $s.Ref = "refs/remotes/$($s.Remote)/$short"
  $ls = & $at @('ls-remote', $s.Remote, $merge)
  if ($ls.Code -ne 0) { $s.State = 'unreachable'; $s.Detail = "git ls-remote $($s.Remote) failed: $($ls.Message)"; return $s }
  $tip = ''
  foreach ($l in $ls.Lines) { if ($l -match '^([0-9a-f]{40,64})\s+(\S+)$' -and $Matches[2] -eq $merge) { $tip = $Matches[1] } }
  $h = & $at @('rev-parse', '-q', '--verify', 'HEAD')
  $head = if ($h.Code -eq 0) { $h.Text } else { '' }   # none: an unborn branch, as in a clone of an empty wiki
  $count = { param([string]$range) $c = & $at @('rev-list', '--count', $range); $n = 0; if ($c.Code -eq 0 -and [int]::TryParse($c.Text, [ref]$n)) { $n } else { 0 } }
  if ($tip -eq $head) {
    $s.State = 'clean'
    $s.Detail = if ($head) { "on $branch at $($head.Substring(0, 7)), as on $($s.Remote)" } else { "empty: no commit here or on $($s.Remote)" }
    return $s
  }
  if (-not $tip) { $s.State = 'ahead'; $s.Detail = "$(& $count 'HEAD') commit(s) on $branch that $($s.Remote) has no $short for"; return $s }
  if (-not $head) { $s.State = 'behind'; $s.Detail = "$($s.Remote)/$short has commits and this clone none"; return $s }
  if ((& $at @('cat-file', '-e', "$tip^{commit}")).Code -eq 0) {
    $ahead = & $count "$tip..HEAD"
    $behind = & $count "HEAD..$tip"
  } else {
    # The remote's tip is not fetched yet: it is behind, and every commit past the last fetched tip is unpushed.
    $behind = -1
    $known = (& $at @('rev-parse', '-q', '--verify', $s.Ref)).Code -eq 0
    $ahead = if ($known) { & $count "$($s.Ref)..HEAD" } else { & $count 'HEAD' }
  }
  $behindText = if ($behind -gt 0) { "$behind commit(s)" } else { 'new commits' }
  if ($ahead -gt 0 -and $behind -ne 0) { $s.State = 'diverged'; $s.Detail = "$ahead unpushed commit(s), and $($s.Remote)/$short has $behindText" }
  elseif ($ahead -gt 0) { $s.State = 'ahead'; $s.Detail = "$ahead unpushed commit(s) on $branch" }
  else { $s.State = 'behind'; $s.Detail = "$($s.Remote)/$short has $behindText this clone has not merged" }
  return $s
}

# Clones $url to $dir when the wiki is missing, and fast-forwards it when it is clean and behind; anything else is left as
# it is. Returns the state it found (State, Detail), Action ('cloned', 'fast-forwarded', 'none' or 'failed') and Error.
function Update-Wiki([string]$dir, [string]$url, [scriptblock]$git = { & git @args }) {
  $s = Get-WikiState $dir $git
  $r = [pscustomobject]@{ State = $s.State; Detail = $s.Detail; Action = 'none'; Error = '' }
  if ($s.State -eq 'missing') {
    $c = Invoke-Git $git @('clone', '--quiet', $url, $dir)
    if ($c.Code -eq 0) { $r.Action = 'cloned' } else { $r.Action = 'failed'; $r.Error = "git clone $url failed: $($c.Message)" }
  } elseif ($s.State -eq 'behind') {
    # --ff-only: a merge that is not a fast-forward is refused, so nothing local is ever rewritten.
    foreach ($step in @(@('fetch', '--quiet', $s.Remote), @('merge', '--ff-only', '--quiet', $s.Ref))) {
      $g = Invoke-Git $git (@('-C', $dir) + $step)
      if ($g.Code -ne 0) { $r.Action = 'failed'; $r.Error = "git $($step[0]) in $dir failed: $($g.Message)"; return $r }
    }
    $r.Action = 'fast-forwarded'
  }
  return $r
}

# The agent-wiki row of the `Same experience` table from Get-WikiState's $wiki: Actual, Ok (clean) and Kept. $localWork
# (the user's own work, which the installer leaves) is kept. Under -Check ($checkOnly) a wiki that is only behind is
# kept too, with a note, since the next full run fast-forwards it; after a full run it is a FAIL, as that run's
# fast-forward did not happen. Anything else (missing, not a clone, unreachable) is a FAIL.
function Get-WikiRow($wiki, [string[]]$localWork, [bool]$checkOnly) {
  $behindKept = $checkOnly -and $wiki.State -eq 'behind'
  $actual = "$($wiki.State): $($wiki.Detail)"
  if ($behindKept) { $actual += '; the next full run fast-forwards it' }
  [pscustomobject]@{ Actual = $actual; Ok = ($wiki.State -eq 'clean'); Kept = ($behindKept -or $localWork -contains $wiki.State) }
}

# The commit identity git uses in the clone at $dir: its effective user.name and user.email (local, global or system
# config), '' for one that is unset. Reads only.
function Get-GitIdentity([string]$dir, [scriptblock]$git = { & git @args }) {
  $id = [ordered]@{}
  foreach ($key in 'user.name', 'user.email') {
    $c = Invoke-Git $git @('-C', $dir, 'config', '--get', $key)
    $id[$key] = if ($c.Code -eq 0) { $c.Text } else { '' }
  }
  return [pscustomobject]$id
}

# What the user types when the claude-setup clone at $dir has no identity and gh could not give one: the install as Q112
# decided it (no launcher since #338), which cmd, both PowerShells and Git Bash all run as typed.
function Get-RepoIdentityFix([string]$dir) { "gh auth login, then pwsh -NoProfile -File `"$(Join-Path $dir 'install.ps1')`"" }

# The claude-setup clone's commit identity (#105). A `git clone` writes none and neither PC has a global one, so a
# builder's first commit failed with "Author identity unknown" and the wiki (Set-WikiIdentity) had nothing to copy. Each
# key the clone at $dir has no effective value for is set in its local config from the account $gh (GitHub CLI, a
# scriptblock that gets the arguments) is signed in to: user.name its name, or its login when that is empty, and
# user.email its noreply address, <id>+<login>@users.noreply.github.com. The user's decision, 2026-11-30: never a
# global write or a prompt. A key it has, from any config, is never overwritten, and gh is asked only when one is
# missing. Returns Set (the keys written) and Error (with Get-RepoIdentityFix's commands).
function Set-RepoIdentity([string]$dir, [scriptblock]$gh, [scriptblock]$git = { & git @args }) {
  $r = [pscustomobject]@{ Set = @(); Error = '' }
  if (-not (Test-Path -LiteralPath (Join-Path $dir '.git'))) { return $r }
  $have = Get-GitIdentity $dir $git
  $need = @('user.name', 'user.email' | Where-Object { -not $have.$_ })
  if (-not $need.Count) { return $r }
  $why = ''
  try {
    $u = Invoke-Git $gh @('api', 'user')
    if ($u.Code -ne 0) { $why = "gh api user failed: $($u.Message)" }
    else { $account = $u.Text | ConvertFrom-Json -ErrorAction Stop }
  } catch { $why = "gh api user failed: $($_.Exception.Message)" }
  if (-not $why -and -not ($account -and $account.login -and $account.id)) { $why = "gh api user gave no login and id: $($u.Text)" }
  if ($why) { $r.Error = "$why; type: $(Get-RepoIdentityFix $dir)"; return $r }
  $value = @{
    'user.name' = $(if ([string]$account.name) { [string]$account.name } else { [string]$account.login })
    'user.email' = "$($account.id)+$($account.login)@users.noreply.github.com"
  }
  foreach ($key in $need) {
    $c = Invoke-Git $git @('-C', $dir, 'config', '--local', $key, $value[$key])
    if ($c.Code -eq 0) { $r.Set += $key } else { $r.Error = "git config $key in $dir failed: $($c.Message)"; return $r }
  }
  return $r
}

# The wiki's commit identity. Neither PC has a global user.name or user.email (claude-setup's own .git/config holds
# them, from Set-RepoIdentity), so the lead's first wiki commit failed with "Author identity unknown". Each key the wiki clone at $dir has no
# effective value for is copied from the claude-setup clone at $sourceDir into the wiki's local config; a key it already
# has, from any config, is never overwritten. Returns Set (the keys written), Missing (the keys neither clone has) and
# Error; a folder that is no clone is left alone with nothing in either list (the agent-wiki row reports it).
function Set-WikiIdentity([string]$dir, [string]$sourceDir, [scriptblock]$git = { & git @args }) {
  $r = [pscustomobject]@{ Set = @(); Missing = @(); Error = '' }
  if (-not (Test-Path -LiteralPath (Join-Path $dir '.git'))) { return $r }
  $have = Get-GitIdentity $dir $git
  $from = Get-GitIdentity $sourceDir $git
  foreach ($key in 'user.name', 'user.email') {
    if ($have.$key) { continue }
    if (-not $from.$key) { $r.Missing += $key; continue }
    $c = Invoke-Git $git @('-C', $dir, 'config', '--local', $key, $from.$key)
    if ($c.Code -eq 0) { $r.Set += $key } else { $r.Error = "git config $key in $dir failed: $($c.Message)"; return $r }
  }
  return $r
}

# The `Repo commit identity` and `Wiki commit identity` rows: Actual ("name <email>", or each key that is unset, then
# $fix when one is given) and Ok (both set). Reads only.
function Get-CommitIdentityRow([string]$dir, [scriptblock]$git = { & git @args }, [string]$fix = '') {
  if (-not (Test-Path -LiteralPath (Join-Path $dir '.git'))) { return [pscustomobject]@{ Actual = "no clone at $dir"; Ok = $false } }
  $id = Get-GitIdentity $dir $git
  $unset = @('user.name', 'user.email' | Where-Object { -not $id.$_ } | ForEach-Object { "no $_" })
  if ($unset.Count) {
    $actual = $unset -join ', '
    if ($fix) { $actual += "; to fix: $fix" }
    return [pscustomobject]@{ Actual = $actual; Ok = $false }
  }
  [pscustomobject]@{ Actual = "$($id.'user.name') <$($id.'user.email')>"; Ok = $true }
}

# ---- The checks on a new PC ----
# A JSON value from a case-sensitive parse (an IDictionary for each object) as the pscustomobjects ConvertFrom-Json
# gives, for an object whose keys differ only in case too (ConvertFrom-Json throws on one in both engines; Claude Code's
# settings keys are case-sensitive, so it reads such a file). PowerShell's property names ignore case, so those keys
# share one property, holding the last of them, as Windows keeps one env variable whatever its case (not probed); each
# key in its own case stays in $script:ExactKeyLists, a table keyed by the object, which Get-ExactProperties reads. The
# list is kept off the object, where any member name could be a JSON key's (#177). An array comes back whole, as one
# value.
function ConvertTo-ExactObject($node) {
  if ($node -is [System.Collections.IDictionary]) {
    $o = [pscustomobject]@{}
    $all = @()
    $shared = $false
    foreach ($kv in $node.GetEnumerator()) {   # not .Keys, which a key named "Keys" would hide
      $p = New-Object System.Management.Automation.PSNoteProperty ([string]$kv.Key), (ConvertTo-ExactObject $kv.Value)
      $all += $p
      $have = $o.PSObject.Properties[$p.Name]
      if ($have) { $o.PSObject.Properties.Remove($have.Name); $shared = $true }
      $o.PSObject.Properties.Add($p)
    }
    if ($shared) {
      # Keyed by reference, and dropped with the object. $null -eq, not -not: pwsh's table enumerates, so an empty
      # one is false.
      if ($null -eq $script:ExactKeyLists) {
        $script:ExactKeyLists = New-Object 'System.Runtime.CompilerServices.ConditionalWeakTable[object,object]'
      }
      $script:ExactKeyLists.Add($o, $all)
    }
    return $o
  }
  if ($node -is [System.Collections.IList]) { return ,@(foreach ($item in $node) { ConvertTo-ExactObject $item }) }
  $node
}

# A Newtonsoft JToken as an ordered, case-sensitive dictionary for each object, an array, or its value. pwsh only:
# 5.1 has no Newtonsoft.
function ConvertFrom-JToken($token) {
  if ($token -is [Newtonsoft.Json.Linq.JObject]) {
    $d = New-Object System.Collections.Specialized.OrderedDictionary   # case-sensitive, unlike [ordered]@{}
    foreach ($p in $token.Properties()) { $d[$p.Name] = ConvertFrom-JToken $p.Value }
    return ,$d
  }
  if ($token -is [Newtonsoft.Json.Linq.JArray]) { return ,@(foreach ($item in $token) { ConvertFrom-JToken $item }) }
  $token.Value
}

# JSON text with its keys case-sensitive, as ConvertTo-ExactObject returns it; throws on text that is not JSON. Each
# engine reads with the parser its ConvertFrom-Json uses, so it takes the same text and gives the same numbers: on pwsh
# Newtonsoft's JToken, in file order (ConvertFrom-Json -AsHashtable's Hashtable lost it before 7.3); on Windows
# PowerShell 5.1 the JavaScriptSerializer. Both keep keys that differ only in case.
function ConvertFrom-JsonExact([string]$text) {
  if ($PSVersionTable.PSVersion.Major -ge 6) {
    $reader = New-Object Newtonsoft.Json.JsonTextReader (New-Object System.IO.StringReader $text)
    $reader.MaxDepth = 1024   # ConvertFrom-Json's default -Depth
    $reader.DateParseHandling = [Newtonsoft.Json.DateParseHandling]::None   # a date stays the string it is
    # Past any leading comment, which ReadFrom would take as the whole value (ConvertFrom-Json skips it).
    do { $more = $reader.Read() } while ($more -and $reader.TokenType -eq [Newtonsoft.Json.JsonToken]::Comment)
    $raw = ConvertFrom-JToken ([Newtonsoft.Json.Linq.JToken]::ReadFrom($reader))
    while ($reader.Read()) { if ($reader.TokenType -ne [Newtonsoft.Json.JsonToken]::Comment) { throw 'text after the JSON value' } }
  } else {
    Add-Type -AssemblyName System.Web.Extensions
    $js = New-Object System.Web.Script.Serialization.JavaScriptSerializer
    $js.MaxJsonLength = [int]::MaxValue
    $js.RecursionLimit = 102   # ConvertFrom-Json's own: 101 levels of objects read, 102 do not
    $raw = $js.DeserializeObject($text)
  }
  ConvertTo-ExactObject $raw
}

# The keys of $value, at any depth, that differ only in case from another key of their object: each such group as
# its keys' paths joined by " / " (env / Env, env.A / env.a, permissions.allow[0].x / permissions.allow[0].X).
function Get-CaseDuplicateKeys($value, [string]$path) {
  if (Test-IsArray $value) {
    for ($i = 0; $i -lt $value.Count; $i++) { Get-CaseDuplicateKeys $value[$i] "$path[$i]" }
    return
  }
  if (-not (Test-IsObject $value)) { return }
  $prefix = if ($path) { "$path." } else { '' }
  $props = @(Get-ExactProperties $value)
  # Each case group's paths, keyed ordinal ignoring case as PowerShell's property names are: on Windows PowerShell
  # 5.1 [ordered]@{} compares by the culture, which puts "strasse" with its sharp-s spelling (#177).
  $groups = New-Object System.Collections.Specialized.OrderedDictionary ([StringComparer]::OrdinalIgnoreCase)
  foreach ($p in $props) {
    if (-not $groups.Contains($p.Name)) { $groups[$p.Name] = @() }
    $groups[$p.Name] += $prefix + $p.Name
  }
  # get_Values(), not .Values, which a key named values would hide.
  foreach ($g in $groups.get_Values()) { if ($g.Count -gt 1) { $g -join ' / ' } }
  foreach ($p in $props) { Get-CaseDuplicateKeys $p.Value ($prefix + $p.Name) }
}

# settings.json for the install's merge (an empty object when there is none or it is blank). The merge and its
# clean-ups look keys up ignoring case, so on a file whose keys differ only in case they would merge into, or remove,
# the wrong spelling: such a file is refused, with a throw naming the keys, and left as it is. Claude Code reads it,
# and so does -Check (Read-InstalledSettings). So is a lone mis-cased block of a key the merge merges into (Env, no
# env), each named with its fix, and a file that cannot be read as JSON or is not a JSON object, named.
function Read-SettingsForMerge([string]$path) {
  if (-not (Test-Path -LiteralPath $path)) { return [pscustomobject]@{} }
  $text = Read-Utf8 $path
  # Blank: neither parser reads it (#179). Only JSON's whitespace (space, tab, CR, LF): Trim() would take a no-break
  # space or a line separator for blank too, and the merge would overwrite the file (PR #185).
  if (-not $text.Trim([char[]](32, 9, 13, 10))) { return [pscustomobject]@{} }
  # The parser's own error names no file (PR #185): rethrown with the path, and the innermost message, the parser's.
  # Not every failure is a parse error (a parser's depth limit, a failed Add-Type), so it says "could not be read".
  try {
    $s = ConvertFrom-JsonExact $text
  } catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    throw "$path could not be read ($($e.Message)), so the install leaves the file as it is: if it is not valid JSON, make it so, or delete it; then run the install again."
  }
  if (-not (Test-IsObject $s)) {
    throw "$path is not a JSON object, which is what Claude Code reads settings from, so the install leaves the file as it is: make it an object ({} at the least) or delete it, then run the install again."
  }
  $dup = @(Get-CaseDuplicateKeys $s '')
  if ($dup.Count) {
    throw "$path has keys that differ only in case: $($dup -join '; '). The install merges keys ignoring case, so it leaves the file as it is: keep one spelling of each (Claude Code reads only the one in its own case), then run the install again."
  }
  # Every block at once, as -Check's row names them (PR #185).
  $mis = @(Get-MisCasedMergedKeys $s | ForEach-Object { "$($_.Key) (rename it to $($_.Want))" })
  if ($mis.Count) {
    throw "$path has mis-cased blocks that Claude Code does not read (its settings keys are case-sensitive): $($mis -join '; '). The install would merge into them, so it leaves the file as it is: rename each, or delete it, then run the install again."
  }
  $s
}

# The lone mis-cased blocks of the keys Merge-ClaudeSettings merges into (Env, no env), each as Want (the key Claude
# Code reads) and Key (the file's spelling). The merge would put CLAUDE_CODE_PLUGIN_DIRS into an Env that Claude Code
# does not read (#179), and would read a Permissions, ModelSettings or SkillOverrides block as the user's own and write
# it back under the key in its own case, so rules Claude Code never read would apply (PR #185). A value that is no
# object is replaced by the template's, which fixes the file, so only an object counts. Run it on a file with no keys
# that differ only in case (Get-CaseDuplicateKeys), where the lookup finds the one spelling there is.
function Get-MisCasedMergedKeys($settings) {
  foreach ($want in @('env', 'permissions', 'modelSettings', 'skillOverrides')) {
    $p = $settings.PSObject.Properties[$want]
    if ($p -and $p.Name -cne $want -and (Test-IsObject $p.Value)) { [pscustomobject]@{ Want = $want; Key = $p.Name } }
  }
}

# The installed ~/.claude/settings.json for the checks: Settings (an empty object unless the file is a JSON object) and
# State (ok, missing, unreadable: why, the keys that differ only in case, or a lone mis-cased block the merge would
# merge into). -Check runs before the first install too, when the file is not there yet.
function Read-InstalledSettings([string]$path) {
  $none = [pscustomobject]@{}
  if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return [pscustomobject]@{ Settings = $none; State = 'missing' } }
  try {
    $text = Read-Utf8 $path
    # Only JSON's whitespace (space, tab, CR, LF), as Read-SettingsForMerge: Trim() takes U+00A0 and the like too.
    if (-not $text.Trim([char[]](32, 9, 13, 10))) { return [pscustomobject]@{ Settings = $none; State = 'unreadable: the file is empty' } }
    $s = ConvertFrom-JsonExact $text
  } catch {
    return [pscustomobject]@{ Settings = $none; State = "unreadable: $($_.Exception.Message)" }
  }
  if (-not (Test-IsObject $s)) { return [pscustomobject]@{ Settings = $none; State = 'unreadable: not a JSON object' } }
  # Keys that differ only in case: the install refuses the file (Read-SettingsForMerge), so the State fails while the
  # Settings are still read, as Claude Code reads them.
  $dup = @(Get-CaseDuplicateKeys $s '')
  if ($dup.Count) { return [pscustomobject]@{ Settings = $s; State = "keys that differ only in case, which the install refuses: $($dup -join '; ')" } }
  # So does a lone mis-cased block of a key the merge merges into (PR #185).
  $mis = @(Get-MisCasedMergedKeys $s | ForEach-Object { "$($_.Key) (rename it to $($_.Want))" })
  if ($mis.Count) { return [pscustomobject]@{ Settings = $s; State = "a mis-cased block, which the install refuses: $($mis -join '; ')" } }
  [pscustomobject]@{ Settings = $s; State = 'ok' }
}

# Whose status line command $command is (#209): 'ours' when python (a bare name or a path, quoted when it has a space)
# runs the statusbar.py installs before #324 copied, ~/.claude/statusbar.py or <$homeDir>/.claude/statusbar.py in either
# slash form (quoted or not), with or without --labels: the template's command then, which step 5 now takes out (Remove-RetiredStatusBar); 'retired' for any command of the retired
# visual setup: one naming a statusline.py right under a .claude folder (any interpreter, flags or path form, quoted or
# not), or importing statusline (its own installer's -c form, whatever folder it named), since step 5 deletes that file
# (PR #211 review round 2); else 'other': another app's, a wrapper around statusbar.py, a statusbar.py in any other
# folder and tools whose names only contain statusline (ccstatusline) included, which the install keeps and -Check reads
# as kept. tests/test_install.py's test_the_owner_rule holds the cases.
function Get-StatusLineOwner([string]$command, [string]$homeDir = $HOME) {
  $python = '^\s*("[^"]*[\\/]python[0-9.]*(\.exe)?"|(\S*[\\/])?python[0-9.]*(\.exe)?)(\s+-[A-Za-z]+)*\s+'
  $homes = '~'
  $h = $homeDir.TrimEnd('\', '/')
  if ($h) { $homes += '|' + ([regex]::Escape($h) -replace '\\\\|/', '[\\/]') }
  $bar = '(' + $homes + ')[\\/]\.claude[\\/]statusbar\.py'
  if ($command -match ($python + '("' + $bar + '"|' + $bar + ')(\s+--labels)?\s*$')) { return 'ours' }
  if ($command -match '\.claude[\\/]statusline\.py(?![\w.])|\bimport\s+statusline\b') { return 'retired' }
  'other'
}

# The statusLine.command of another app in $settings (Get-StatusLineOwner's 'other'), or '' when the command is ours,
# retired, or missing (no statusLine object, or no non-empty string command in it). Keys in their exact case, as Claude
# Code reads them.
function Get-ForeignStatusLine($settings, [string]$homeDir = $HOME) {
  $sl = Get-ExactProperty $settings 'statusLine'
  $c = if ($sl -and (Test-IsObject $sl.Value)) { Get-ExactProperty $sl.Value 'command' } else { $null }
  if (-not $c -or -not ($c.Value -is [string]) -or -not $c.Value.Trim()) { return '' }
  if ((Get-StatusLineOwner $c.Value $homeDir) -ne 'other') { return '' }
  $c.Value
}

# The line an install prints for a status line it kept (#209): '' unless $settings hold another app's.
function Get-StatusLineNote($settings) {
  $kept = Get-ForeignStatusLine $settings
  if ($kept) { "kept another app's status line: $kept" } else { '' }
}

# The `Claude Code version` row: new enough, and from the native installer, which updates itself (the template's
# autoUpdatesChannel) and keeps each version's binary in ~/.local/share/claude/versions, where the engine notes search
# it. A winget or npm install does neither. $claudePath is where `claude` resolves on PATH ('' when it does not).
function Get-ClaudeVersionRow([string]$versionText, [string]$claudePath, [string]$homeDir, [version]$min) {
  $have = [regex]::Match($versionText, '\d+\.\d+\.\d+').Value
  $exe = Join-Path $homeDir '.local\bin\claude.exe'
  $native = $have -and $claudePath -and (($claudePath -replace '/', '\') -ieq $exe) -and
    (Test-Path -LiteralPath (Join-Path $homeDir ".local\share\claude\versions\$have"))
  $how = if ($native) { 'native' }
    elseif (-not $claudePath) { 'not the native installer: claude not found' }
    elseif (($claudePath -replace '/', '\') -ieq $exe) { "not the native installer: no ~/.local/share/claude/versions/$have" }
    else { "not the native installer: $claudePath" }
  [pscustomobject]@{
    Expected = ">= $min, native installer"
    Actual = "$(if ($have) { $have } else { 'unknown' }), $how"
    Ok = [bool]($native -and [version]$have -ge $min)
  }
}

# The `Python version` row, from `python --version`: the suite's floor, 3.11 (#250 decision 9), as both PCs run the
# suite and tests/test_devops_manifest.py reads TOML with tomllib. ruff.toml's target follows it (#324, which took
# the status bar check and its 3.10 floor).
function Get-PythonVersionRow([string]$versionText) {
  $min = '3.11'
  $have = [regex]::Match($versionText, '\d+\.\d+(\.\d+)?').Value
  [pscustomobject]@{
    Expected = ">= $min"
    Actual = $(if ($have) { $have } else { 'unknown' })
    Ok = [bool]($have -and [version]$have -ge [version]$min)
  }
}

# An autoCompactWindow value in a settings file as Claude Code 2.1.336 keeps it: an integer from 100000 to 2^53-1, the
# largest safe one (a JSON 400000.0 is that integer), or 'auto' in a modelSettings entry ($perModel). It drops every
# other value, strings such as "400k" or "400000", the integer 400 and 9007199254740993 included, silently and with no
# clamp: $null here. Engine probe, 2026-12-04: agent-wiki shared/notes/claude-code/2026-12-04-auto-compact-window-parsing.md.
function ConvertFrom-SettingsWindow($value, [bool]$perModel) {
  if ($perModel -and $value -is [string] -and $value -ceq 'auto') { return 'auto' }
  if (-not ($value -is [int] -or $value -is [long] -or $value -is [double] -or $value -is [decimal])) { return $null }
  if ($value -lt 100000 -or $value -gt 9007199254740991 -or $value -ne [Math]::Floor($value)) { return $null }
  [long]$value
}

# CLAUDE_CODE_AUTO_COMPACT_WINDOW as Claude Code 2.1.336 reads it (its Dyi, with bareThousands off): Kind 'in_range',
# 'below_minimum' (Tokens is then the 100000 minimum it is raised to, Read the tokens it read) or 'unusable' (ignored).
# A k or m suffix, either case, scales the leading decimal (JavaScript's parseFloat): 400k and 0.4M are 400000. A bare
# value is tokens, never thousands: an integer exponent form (4e5), an integer in groups of three with one kind of
# separator (400,000, 400_000, 400 000), else its leading integer (parseInt, so 400abc is 400). The result is rounded
# (100.0006k is 100001). Probed (same notes as above, with their follow-up table): each of those examples, 400 and
# 99999 raised to 100000, 1000000.0, +400000, 1e6, "400 k" and a trimmed "  400k  " read; abc, 0.5, auto and an empty
# value ignored. The other forms (0, -5, a non-integer exponent form, an infinite 1e400) are read from the binary, not
# observed. The comparison with the minimum is on the unrounded value, as the engine's is: 99.9996k is raised.
function ConvertFrom-EnvWindow([string]$text) {
  $min = 100000
  $t = $text.Trim()
  $suffix = if ($t) { $t.Substring($t.Length - 1).ToLowerInvariant() } else { '' }
  $scale = if ($suffix -ceq 'm') { 1000000 } elseif ($suffix -ceq 'k') { 1000 } else { 0 }
  $inv = [Globalization.CultureInfo]::InvariantCulture
  $float = [Globalization.NumberStyles]::Float
  # TryParse, as Windows PowerShell 5.1's Parse throws on an overflow such as 1e400, where JavaScript gives Infinity.
  $parse = { param($s) $v = 0.0; if ([double]::TryParse($s, $float, $inv, [ref]$v)) { $v } else { [double]::PositiveInfinity } }
  # The separators: _ , space, and the no-break spaces U+00A0 and U+202F, as [char] codes to keep the file ASCII.
  $sep = '_, ' + [char]0xA0 + [char]0x202F
  $n = [double]::NaN
  if ($scale) {
    if ($t -cmatch '^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?') { $n = (& $parse $Matches[0]) * $scale }
  } elseif ($t.Length -le 32 -and $t -cmatch '^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)[eE][+-]?[0-9]+$') {
    $v = & $parse $t
    if ($v -eq [Math]::Floor($v)) { $n = $v }
  } elseif ($t.Length -le 32 -and $t -cmatch ('^[+-]?[0-9]{1,3}([' + $sep + '])[0-9]{3}(?:\1[0-9]{3})*$')) {
    $n = & $parse ($t -replace ('[' + $sep + ']'), '')
  } elseif ($t -cmatch '^[+-]?[0-9]+') {
    $n = & $parse $Matches[0]
  }
  $round = [Math]::Floor($n + 0.5)
  if ([double]::IsNaN($n) -or [double]::IsInfinity($n) -or [Math]::Abs($round) -gt 9007199254740991 -or $n -lt 1) {
    return [pscustomobject]@{ Kind = 'unusable'; Tokens = $null; Read = $null }
  }
  if ($n -lt $min) { return [pscustomobject]@{ Kind = 'below_minimum'; Tokens = [long]$min; Read = [long][Math]::Min($min - 1, $round) } }
  [pscustomobject]@{ Kind = 'in_range'; Tokens = [long]$round; Read = [long]$round }
}

# An integral double or decimal below 1e21 as an integer, so ConvertTo-Json writes its digits (1000000000000000, 50000)
# as JavaScript does, where it writes a double as 1E+15 (5.1) or 50000.0 (pwsh). Anything else comes back as it is, so
# the text is not always JavaScript's: a small fraction or a number from 1e21 keeps .NET's form (1E-07, 1E+21, where
# JavaScript writes 1e-7 and 1e+21), and an integer past 2^53 stays exact (9007199254740993, which JavaScript reads as
# 9007199254740992).
function ConvertTo-JsNumber($n) {
  if (-not ($n -is [double] -or $n -is [decimal])) { return $n }
  if ($n -ne [Math]::Truncate($n) -or [Math]::Abs($n) -ge 1e21) { return $n }
  if ([Math]::Abs($n) -lt 9e18) { return [long]$n }
  # Past a long: pwsh writes a BigInteger as an integer and a decimal with .0; 5.1 a BigInteger as an object.
  if ($PSVersionTable.PSVersion.Major -ge 6) { return [System.Numerics.BigInteger]$n }
  [decimal]::Truncate([decimal]$n)
}

# $value as ConvertTo-Json writes it whole: each object as an ordered, case-sensitive dictionary of its keys in their
# own case (Get-ExactProperties), so keys that differ only in case all appear. $jsNumbers: ConvertTo-JsNumber each number.
function ConvertTo-JsonTree($value, [bool]$jsNumbers) {
  if (Test-IsObject $value) {
    $d = New-Object System.Collections.Specialized.OrderedDictionary   # case-sensitive, unlike [ordered]@{}
    foreach ($p in Get-ExactProperties $value) { $d[$p.Name] = ConvertTo-JsonTree $p.Value $jsNumbers }
    return ,$d
  }
  if (Test-IsArray $value) { return ,@(foreach ($item in $value) { ConvertTo-JsonTree $item $jsNumbers }) }
  if ($jsNumbers) { return ConvertTo-JsNumber $value }
  $value
}

# Settings (from ConvertFrom-JsonExact) as the install writes settings.json: as ConvertTo-Json -Depth 20 wrote them,
# but with every key, those that differ only in case included.
function ConvertTo-SettingsJson($settings) {
  ConvertTo-Json -InputObject (ConvertTo-JsonTree $settings $false) -Depth 20
}

# A settings value in a -Check note, as JSON: whole (ConvertTo-Json's default depth of 2 cuts a nested value off), with
# every key (ConvertTo-JsonTree) and each number as ConvertTo-JsNumber gives it, so an integral one below 1e21 as
# JSON.stringify writes it and any other in .NET's form (1E-07, 1E+21) or exact past 2^53. Windows PowerShell 5.1 writes
# the four characters apostrophe, less-than, greater-than and ampersand as JSON escapes (a backslash, u, then 0027,
# 003c, 003e or 0026), and pwsh writes them as they are; such an escape is turned back into its character here, unless
# its backslash is itself escaped, which makes it text.
function ConvertTo-NoteJson($value) {
  if ($null -eq $value) { return 'null' }   # 5.1's ConvertTo-Json gives nothing for it
  $json = ConvertTo-Json -InputObject (ConvertTo-JsonTree $value $true) -Compress -Depth 20
  $plain = [Text.RegularExpressions.MatchEvaluator] { param($m) $m.Groups[1].Value + [char][Convert]::ToInt32($m.Groups[2].Value, 16) }
  [regex]::Replace($json, '(?<!\\)((?:\\\\)*)\\u(0027|003[cCeE]|0026)', $plain)
}

# A settings.json env value as Claude Code 2.1.336 reads it: its schema makes each value a string, as JavaScript's
# String() does, so null is "null" and true "true" (both then ignored, with a warning at every start) and the number
# 150000 is "150000" (probed: agent-wiki shared/notes/claude-code/2026-12-04-auto-compact-window-parsing-2.md, section
# 1). false and a fraction follow from the rule, not probed. A scalar only: Get-AutoCompactRow fails an object or array.
# The text here is String()'s for null, a bool, a string and an integral number below 1e21 that a double holds exactly,
# not for every number: a small fraction or a number from 1e21 comes out in .NET's form (1E-07, 1E+21, where String()
# gives 1e-7 and 1e+21), and an integer past 2^53 exact (9007199254740993, which String() gives as 9007199254740992).
# ConvertFrom-EnvWindow reads each of those as unusable in either spelling.
function ConvertTo-EnvText($value) {
  if ($null -eq $value) { return 'null' }
  if ($value -is [bool]) { if ($value) { return 'true' } else { return 'false' } }
  $inv = [Globalization.CultureInfo]::InvariantCulture
  # 5.1 reads 400000.0 as the decimal 400000.0 and pwsh as a double; JavaScript writes either as 400000, and 1e15 as
  # 1000000000000000.
  $value = ConvertTo-JsNumber $value
  # From 9e18 to 1e21, an integral number comes back as a decimal on 5.1 (a BigInteger on pwsh): in full, not as 1E+19.
  if ($value -is [decimal] -and $value -eq [decimal]::Truncate($value) -and [Math]::Abs($value) -lt 1e21) { return [decimal]::Truncate($value).ToString($inv) }
  if ($value -is [double] -or $value -is [decimal]) { return ([double]$value).ToString('R', $inv) }
  if ($value -is [IFormattable]) { return $value.ToString($null, $inv) }
  [string]$value
}

# Every key of $object, each in its own case and order, as properties: keys that differ only in case share one
# PowerShell property, and ConvertTo-ExactObject keeps each in $script:ExactKeyLists, keyed by the object.
# A case group's shown key, the last, is the one PowerShell edits (the settings merge replaces it): it comes back as
# the object holds it now, or not at all once removed; the group's other spellings as read; then any key added since.
function Get-ExactProperties($object) {
  $all = $null
  if ($null -eq $object -or $null -eq $script:ExactKeyLists -or -not $script:ExactKeyLists.TryGetValue($object, [ref]$all)) {
    return $object.PSObject.Properties
  }
  $all = @($all)
  # Each case group's last index, keyed ordinal ignoring case as PowerShell's property names are (not @{}, which
  # compares by the culture on Windows PowerShell 5.1; #177).
  $last = New-Object System.Collections.Hashtable ([StringComparer]::OrdinalIgnoreCase)
  for ($i = 0; $i -lt $all.Count; $i++) { $last[$all[$i].Name] = $i }
  for ($i = 0; $i -lt $all.Count; $i++) {
    if ($last[$all[$i].Name] -ne $i) { $all[$i]; continue }
    $now = $object.PSObject.Properties[$all[$i].Name]
    if ($now) { $now }
  }
  foreach ($p in $object.PSObject.Properties) { if (-not $last.ContainsKey($p.Name)) { $p } }
}

# A property of $object whose name is $name in the same case, or $null: PSObject.Properties[...] ignores case, and
# Claude Code's settings keys are case-sensitive, so {"AutoCompactWindow": 400000} is no window to it.
function Get-ExactProperty($object, [string]$name) {
  $found = $null
  foreach ($p in Get-ExactProperties $object) { if ($p.Name -ceq $name) { $found = $p } }
  $found
}

# The `Auto-compact window` row: for each model the template's modelSettings gives an auto-compact window (Opus 5.5's
# 400000), the window the user settings give it. The order, probed on Claude Code 2.1.332:
# CLAUDE_CODE_AUTO_COMPACT_WINDOW (settings.json's env, which Claude Code puts over the shell's $shellEnv), then the
# model's modelSettings entry, then the top-level autoCompactWindow, else auto. Within modelSettings, read from 2.1.336's
# binary and probed on 2.1.336: the key that is the model's canonical id ($modelId) in either file order, else the
# first key in file order that names the model, the model's own spelling (dated, another case) given no preference
# (agent-wiki shared/notes/claude-code/2026-12-04-auto-compact-window-parsing-2.md, sections 3 and 4, -3, sections 2
# and 3, and -5, section 4; the match is the owner's rule of 2026-12-04, below), skipping an entry whose value is
# dropped. Each source is read as 2.1.336 reads it
# (ConvertTo-EnvText, ConvertFrom-EnvWindow, ConvertFrom-SettingsWindow), so 400k passes for 400000 only in the env
# variable. The settings keys (env, modelSettings, autoCompactWindow) count only in their exact case
# (Get-ExactProperty); the variable's name inside env, as Windows reads it, in any case, and the row names it as spelled.
# A value the engine ignores or drops is passed over, as the engine passes over it, and one it raises to the 100000
# minimum is used so; either fails the row, with the reason after the window. An "auto" (or unset) window counts as the
# window 2.1.336 gives it, where probed ($autoWindows: 400000 for Opus 5.5 and Sonnet 5.5); any other model's auto is
# no token count and fails. A project's or local settings file outranks the user file in a session there; those are not
# read.
function Get-AutoCompactRow($settings, $template, [string]$shellEnv) {
  $envName = 'CLAUDE_CODE_AUTO_COMPACT_WINDOW'
  $dropped = 'dropped: not an integer from 100000 to 9007199254740991'
  $droppedModel = 'dropped: not "auto" or an integer from 100000 to 9007199254740991'
  # The window "auto" (or nothing set) gives a model, where probed on 2.1.336: agent-wiki shared/notes/claude-code/
  # 2026-12-04-auto-compact-window-parsing.md (Sonnet) and its -2 notes, section 2 (Opus). Any other model's is unknown.
  $autoWindows = [ordered]@{ 'claude-opus-5-5' = 400000; 'claude-sonnet-5-5' = 400000 }
  $tplModels = $template.PSObject.Properties['modelSettings']
  $models = @(foreach ($m in @(if ($tplModels -and (Test-IsObject $tplModels.Value)) { $tplModels.Value.PSObject.Properties })) {
    if ((Test-IsObject $m.Value) -and $m.Value.PSObject.Properties['autoCompactWindow']) { $m }
  })
  # A model name or key, read in 2.1.336's order (agent-wiki shared/notes/claude-code/
  # 2026-12-04-auto-compact-window-parsing-5.md, section 4 and "Rule for model_entry"): lowercased; then a dot right
  # after the major is a hyphen (claude-sonnet-5.5 is claude-sonnet-5-5, a dot after the minor stays); only then [1m]
  # and [2m] gone, so in claude-sonnet-5[1m].5 the dot follows the [1m], not the major, and stays. Known limit: the
  # engine strips [1m] and [2m] only at the end of a key and the row anywhere (the owner's #168 rule, kept), so the two
  # differ on an inner one both ways (-5 notes, section 2): claude-opus-5-5[1m]5 applies to Opus 5.5 in the engine and
  # not in the row, which sees a digit after the id, and claude-opus-5-[1m]5 goes to Opus 5 in the engine but to Opus
  # 5.5 in the row.
  $readKey = { param([string]$name) ($name.ToLowerInvariant() -creplace '(claude-(?:[a-z]+-)?[0-9]{1,2})\.(?=[0-9])', '$1-') -creplace '\[[12]m\]', '' }
  # Each model's canonical id, as 2.1.336 looks it up: read so, and with a date gone.
  $ids = @(foreach ($m in $models) { (& $readKey $m.Name) -creplace '-[0-9]{8}$', '' })
  # After a model's id in a key: no digit, nor a version segment (see $holds below).
  $idEnd = '(?![0-9])(?!-[0-9]{1,2}(?![0-9]))'
  $want = @(); $have = @(); $ok = $true
  for ($i = 0; $i -lt $models.Count; $i++) {
    $m = $models[$i]; $modelId = $ids[$i]
    $wantWindow = [string]$m.Value.autoCompactWindow
    $window = $null; $source = ''; $tokens = $null; $notes = @()
    $envObj = Get-ExactProperty $settings 'env'
    $envSet = if ($envObj -and (Test-IsObject $envObj.Value)) { $envObj.Value.PSObject.Properties[$envName] } else { $null }
    # An entry in settings.json hides the shell's value, even one the engine ignores, as Claude Code puts it over the
    # shell's. An empty one is then passed over with no warning, so with no fail note (probed on 2.1.336, 2026-12-04:
    # with the shell's 400000 and an empty entry the engine used the top level's 300000).
    $envText = ''; $envFrom = ''
    # An object or array in env is unprobed: it fails the row as ignored, and still hides the shell's value.
    if ($null -ne $envSet) {
      $envFrom = "env.$($envSet.Name)"
      if ((Test-IsObject $envSet.Value) -or (Test-IsArray $envSet.Value)) { $notes += "$envFrom $(ConvertTo-NoteJson $envSet.Value) ignored: not a usable size" }
      else { $envText = ConvertTo-EnvText $envSet.Value }
    }
    elseif ($shellEnv) { $envText = $shellEnv; $envFrom = "$envName in the environment" }
    if ($envText) {
      $read = ConvertFrom-EnvWindow $envText
      if ($read.Kind -ceq 'unusable') { $notes += "$envFrom $(ConvertTo-NoteJson $envText) ignored: not a usable size" }
      else {
        $window = $envText.Trim(); $source = $envFrom; $tokens = $read.Tokens
        if ($read.Kind -ceq 'below_minimum') { $notes += "$($read.Read) tokens raised to the 100000 minimum" }
      }
    }
    if ($null -eq $window) {
      $per = Get-ExactProperty $settings 'modelSettings'
      # A dropped entry is noted only where, kept, it would have been the window: the canonical key, or another
      # spelling ahead of the first kept one, and neither when the canonical key is kept.
      $canon = $null; $alias = $null; $canonValue = $null; $aliasValue = $null; $canonNote = @(); $aliasNotes = @()
      # A key applies when, read as $readKey reads it (lowercased, a dot right after the major a hyphen, [1m] and [2m]
      # gone), it holds the model's id with no digit right after it, nor a version segment (- and one or two digits,
      # then a non-digit or the end): my-claude-opus-5-5, claude-opus-5-5-20251101, CLAUDE-OPUS-5-5[1M], claude-opus-5.5
      # and claude-opus-5-5.1 do; claude-opus-5-50, and for claude-opus-5 claude-opus-5-5 or claude-opus-5.5, do not
      # (probed on 2.1.336: the -2 notes, section 4, the -3 notes, section 1, and the -5 notes, section 1; an inner [1m]
      # aside, $readKey's limit). The engine also resolves a bare alias key (opus, sonnet), and applies the junk keys
      # claude-opus-5-5-1 and claude-opus-5-5-0, none of which the row places. So a window entry that no model of the
      # template claims, that could resolve to this model and whose value the engine keeps fails the row ($unread): the
      # model's family word alone ($family: opus for claude-opus-5-5), or, unless the id ends in a lone major, its id
      # with a version tail ($tail: claude-opus-5-5-1, claude-3-5-sonnet-1; for claude-sonnet-5, claude-sonnet-5-5 is
      # Sonnet 5.5, the engine's exact id read, the -5 notes, section 4, so no note). A dropped value (null, "400k")
      # can never be the window, so it is not noted. Another model's key (claude-sonnet-5-5, sonnet,
      # claude-3-opus-20240229) does not. Neither counts when the canonical key is kept, which wins over every other
      # spelling (the -3 notes, section 2).
      $holds = [regex]::Escape($modelId) + $idEnd
      # Not after a lone major: for claude-sonnet-5 a version tail is the minor, another model.
      $tail = if ($modelId -cmatch '^claude-[a-z]+-[0-9]{1,2}$') { '' } else { [regex]::Escape($modelId) + '-[0-9]{1,2}(?![0-9])' }
      $family = if ($modelId -cmatch '^claude-([a-z]+)-') { $Matches[1] } else { '' }
      $unread = @()
      if ($per -and (Test-IsObject $per.Value)) {
        foreach ($e in Get-ExactProperties $per.Value) {
          if (-not (Test-IsObject $e.Value)) { continue }
          $acw = Get-ExactProperty $e.Value 'autoCompactWindow'
          if (-not $acw) { continue }
          $key = & $readKey $e.Name
          if (-not $modelId -or $key -cnotmatch $holds) {
            $claimed = @($ids | Where-Object { $_ -and $key -cmatch ([regex]::Escape($_) + $idEnd) }).Count
            $couldBe = ($family -and $key -ceq $family) -or ($modelId -and $tail -and $key -cmatch $tail)
            $keptHere = $null -ne (ConvertFrom-SettingsWindow $acw.Value $true)
            if ($couldBe -and $keptHere -and -not $claimed) { $unread += "modelSettings.$($e.Name) $(ConvertTo-NoteJson $acw.Value) not read: Claude Code may apply it" }
            continue
          }
          $value = $acw.Value
          $kept = $null -ne (ConvertFrom-SettingsWindow $value $true)
          $note = "modelSettings.$($e.Name) $(ConvertTo-NoteJson $value) $droppedModel"
          if ($e.Name -ceq $modelId) { if ($kept) { $canon = $e; $canonValue = $value } else { $canonNote = @($note) } }
          elseif ($null -eq $alias) { if ($kept) { $alias = $e; $aliasValue = $value } else { $aliasNotes += $note } }
        }
      }
      if ($null -eq $canon) { $notes += $canonNote + $aliasNotes + $unread }
      $top = Get-ExactProperty $settings 'autoCompactWindow'
      $used = if ($canon) { $canon } else { $alias }
      if ($used) {
        $window = if ($canon) { $canonValue } else { $aliasValue }
        $tokens = ConvertFrom-SettingsWindow $window $true
        $source = if ($used.Name -ceq $m.Name) { 'modelSettings' } else { "modelSettings $($used.Name)" }
      } elseif ($top -and $null -ne (ConvertFrom-SettingsWindow $top.Value $false)) {
        $window = $top.Value; $source = 'top level'; $tokens = ConvertFrom-SettingsWindow $window $false
      } else {
        if ($top) { $notes += "top-level autoCompactWindow $(ConvertTo-NoteJson $top.Value) $dropped" }
        $window = 'auto'; $source = 'unset'; $tokens = 'auto'
      }
    }
    $want += "$($m.Name): $wantWindow"
    $have += (@("$($m.Name): $window ($source)") + $notes) -join ', '
    $wantTokens = ConvertFrom-SettingsWindow $m.Value.autoCompactWindow $true
    if ("$tokens" -ceq 'auto' -and $autoWindows.Contains($modelId)) { $tokens = $autoWindows[$modelId] }
    if ("$wantTokens" -ceq 'auto' -and $autoWindows.Contains($modelId)) { $wantTokens = $autoWindows[$modelId] }
    if ($notes.Count -or $null -eq $wantTokens -or "$tokens" -cne "$wantTokens") { $ok = $false }
  }
  [pscustomobject]@{ Expected = ($want -join '; '); Actual = ($have -join '; '); Ok = $ok }
}

# The `Status line command` row (#324, user story 40): the better-tui mod draws the bar, so no command of ours
# (statusbar.py, --labels or not) and none of the retired visual setup's; the next install takes either out. None, an
# empty one or another app's passes, the last Kept: the mod's bar steps aside while it prints something, and it is
# neither run nor judged here (#209). Its keys count only in their exact case, as Claude Code reads them.
function Get-StatusLineRow($settings, [string]$homeDir = $HOME) {
  $sl = Get-ExactProperty $settings 'statusLine'
  $c = if ($sl -and (Test-IsObject $sl.Value)) { Get-ExactProperty $sl.Value 'command' } else { $null }
  $cmd = if ($c) { [string]$c.Value } else { '' }
  $owner = if ($cmd.Trim()) { Get-StatusLineOwner $cmd $homeDir } else { 'none' }
  [pscustomobject]@{
    Expected = 'none of ours (the better-tui mod draws the bar)'
    Actual = $(if ($cmd) { $cmd } else { 'unset' })
    Ok = [bool]($owner -ne 'ours' -and $owner -ne 'retired')
    Kept = [bool](Get-ForeignStatusLine $settings $homeDir)
  }
}

# ---- OneDrive sync ----
# The user's choice of 2026-12-01 (#143): one folder, <OneDrive>\Claude, carries what the PCs share, the auto-memory of
# this setup's clones (this clone and each clone installed with -Project) and keybindings.json. Repos, the wiki,
# credentials and per-session state stay per PC. A PC without OneDrive skips it, and its rows read kept. Each function
# takes the folders as parameters, so the tests run them on a scratch folder standing for OneDrive.

# <OneDrive>\Claude, or '' when $oneDrive ($env:OneDrive) is unset or no folder.
function Get-SyncFolder([string]$oneDrive) {
  if (-not $oneDrive -or -not (Test-Path -LiteralPath $oneDrive -PathType Container)) { return '' }
  return (Join-Path $oneDrive 'Claude')
}

# True when $path carries the pinned attribute: attrib +P, Explorer's "Always keep on this device".
function Test-Pinned([string]$path) { ([int](Get-Item -LiteralPath $path -Force).Attributes -band 0x80000) -ne 0 }

# Makes $dir (Get-SyncFolder's) when it is missing and pins it, so OneDrive keeps its files on the PC. -DryRun changes
# nothing. Returns Action (created, pinned or '') and the 'OneDrive folder' row as the PC is left.
function Install-SyncFolder([string]$dir, [switch]$DryRun) {
  $action = ''
  $want = '<OneDrive>\Claude, pinned'
  if (-not $dir) { return [pscustomobject]@{ Action = $action; Row = [pscustomobject]@{ Name = 'OneDrive folder'; Expected = $want; Actual = 'no OneDrive (OneDrive is unset)'; Status = 'kept' } } }
  $want = "$dir, pinned"
  if (-not $DryRun) {
    if (-not (Test-Path -LiteralPath $dir -PathType Container)) { New-Item -ItemType Directory -Force $dir | Out-Null; $action = 'created' }
    if (-not (Test-Pinned $dir)) {
      # OneDrive's documented form, -U +P with /S /D: on the folder itself, then on all it holds (a folder path with
      # /S /D pins only the folder, and <dir>\* only its contents). attrib exits 0 even on "File not found", so the
      # pin is read back too (PR #146 review round 3).
      & attrib.exe -U +P $dir /D | Out-Null
      if ($LASTEXITCODE -ne 0) { throw "attrib -U +P $dir exited $LASTEXITCODE" }
      & attrib.exe -U +P (Join-Path $dir '*') /S /D | Out-Null
      if ($LASTEXITCODE -ne 0) { throw "attrib -U +P $dir\* /S /D exited $LASTEXITCODE" }
      if (-not (Test-Pinned $dir)) { throw "attrib -U +P $dir left it unpinned" }
      if (-not $action) { $action = 'pinned' }
    }
  }
  $actual = 'missing'
  if (Test-Path -LiteralPath $dir -PathType Container) { $actual = 'not pinned'; if (Test-Pinned $dir) { $actual = 'pinned' } }
  $status = 'FAIL'
  if ($actual -eq 'pinned') { $status = 'ok' }
  [pscustomobject]@{ Action = $action; Row = [pscustomobject]@{ Name = 'OneDrive folder'; Expected = $want; Actual = $actual; Status = $status } }
}

# $clone's .claude/settings.local.json read as an object ({} when the file is missing or blank), and its path. Local
# settings outrank the user's, and Claude Code ignores autoMemoryDirectory in the tracked project file (2.1.333).
# Throws on a file that is not a JSON object.
function Read-LocalSettings([string]$clone) {
  $path = Join-Path $clone '.claude\settings.local.json'
  $local = [pscustomobject]@{}
  if (Test-Path -LiteralPath $path) {
    $text = Read-Utf8 $path
    if ($text.Trim()) { $local = $text | ConvertFrom-Json }
  }
  if ($local -isnot [System.Management.Automation.PSCustomObject]) { throw "$path is not a JSON object" }
  [pscustomobject]@{ Path = $path; Settings = $local }
}

# The folder Claude Code keeps a project's memory in by default is ~/.claude/projects/<key>/memory, the key being the
# git root with every character but an ASCII letter or digit made '-' (2.1.333): C:\dev\claude-setup gives
# C--dev-claude-setup on any PC.
function Get-ProjectKey([string]$root) { $root -replace '[^a-zA-Z0-9]', '-' }

# The folder Claude Code keys $dir's memory by: its git root (git rev-parse --show-toplevel, so a folder inside a repo
# gives the repo's), else $dir itself, either without a trailing separator (PR #146 review round 3).
function Get-ProjectRoot([string]$dir, [scriptblock]$git = { & git @args }) {
  $d = $dir.TrimEnd('\', '/')
  if ($d -match '^[A-Za-z]:$') { $d += '\' }
  $top = Invoke-Git $git @('-C', $d, 'rev-parse', '--show-toplevel')
  if ($top.Code -eq 0 -and $top.Text) { return [IO.Path]::GetFullPath($top.Text).TrimEnd('\') }
  return $d
}

# The first sync: each file under $source copied into $dest, nothing overwritten. A file $dest already holds with the
# same text (line endings aside) is skipped. Its MEMORY.md, the index, gets each line of $source's it lacks, blank lines
# aside. Any other file of the same name with other text is kept as both: the incoming one as <name>-<$pc><ext> (or
# -<$pc>-2 and on, when that name holds other text too), and a line naming it, the file it clashed with and the PC goes
# into memory-clashes.txt next to $dest, which the 'Memory conflicts' row reads. $source is left as it is. Returns Copied
# and Clashes (paths under $dest) and Merged (the index lines added).
function Copy-MemoryFolder([string]$source, [string]$dest, [string]$pc) {
  $r = [pscustomobject]@{ Copied = @(); Merged = 0; Clashes = @() }
  if (-not (Test-Path -LiteralPath $source -PathType Container)) { return $r }
  $root = (Get-Item -LiteralPath $source -Force).FullName.TrimEnd('\')
  $log = Join-Path (Split-Path $dest) 'memory-clashes.txt'
  $renamed = @{}   # a clashed file's link (as MEMORY.md writes it) -> its clash copy's, for the index, which goes last
  $files = @(Get-ChildItem -LiteralPath $source -File -Recurse -Force | Sort-Object { $_.FullName.Substring($root.Length + 1) -ieq 'MEMORY.md' })
  foreach ($f in $files) {
    $rel = $f.FullName.Substring($root.Length + 1)
    $to = Join-Path $dest $rel
    $text = (Read-Utf8 $f.FullName) -replace "`r`n", "`n"
    if ($rel -ieq 'MEMORY.md') {
      # This PC's lines for a clashed file point at its clash copy (PR #146 review round 2).
      # A link may start ./ or end in a #part (PR #146 review round 3); both stay as they were.
      foreach ($k in $renamed.Keys) {
        $text = [regex]::Replace($text, '\]\((\./)?' + [regex]::Escape($k) + '(#[^)]*)?\)', ('](${1}' + $renamed[$k].Replace('$', '$$') + '${2})'))
      }
      if (-not (Test-Path -LiteralPath $to)) {
        Write-Utf8NoBom $to $text
        $r.Copied += $rel
        continue
      }
    }
    if (-not (Test-Path -LiteralPath $to)) {
      New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
      Copy-Item -LiteralPath $f.FullName $to
      $r.Copied += $rel
      continue
    }
    $have = (Read-Utf8 $to) -replace "`r`n", "`n"
    if ($have -ceq $text) { continue }
    if ($rel -ieq 'MEMORY.md') {
      $seen = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
      foreach ($l in $have -split "`n") { [void]$seen.Add($l.TrimEnd()) }
      $add = @()
      foreach ($l in $text -split "`n") {
        $t = $l.TrimEnd()
        if ($t -and $seen.Add($t)) { $add += $t }
      }
      if ($add.Count) {
        Write-Utf8NoBom $to ($have.TrimEnd("`n") + "`n" + ($add -join "`n") + "`n")
        $r.Merged = $add.Count
      }
      continue
    }
    $stem = [IO.Path]::GetFileNameWithoutExtension($to)
    $ext = [IO.Path]::GetExtension($to)
    $n = 1
    while ($true) {
      $name = "$stem-$pc$ext"
      if ($n -gt 1) { $name = "$stem-$pc-$n$ext" }
      $clash = Join-Path (Split-Path $to) $name
      if (-not (Test-Path -LiteralPath $clash)) { break }
      if (((Read-Utf8 $clash) -replace "`r`n", "`n") -ceq $text) { break }
      $n++
    }
    $clashRel = $clash.Substring($dest.TrimEnd('\').Length + 1)
    $renamed[$rel -replace '\\', '/'] = $clashRel -replace '\\', '/'
    if (Test-Path -LiteralPath $clash) { continue }   # an earlier run's copy of the same text
    Copy-Item -LiteralPath $f.FullName $clash
    [IO.File]::AppendAllText($log, "$clashRel`t$rel`t$pc`t$(Get-Date -Format s)`n", [Text.UTF8Encoding]::new($false))
    $r.Clashes += $clashRel
  }
  return $r
}

# The folder an autoMemoryDirectory value names, as Claude Code reads it (2.1.333): a leading ~/ or ~\ is $homeDir, and
# the rest must be an absolute path. '' when Claude Code would ignore the value.
function Resolve-MemoryDir([string]$value, [string]$homeDir) {
  if (-not $value) { return '' }
  if ($value -match '^~[\\/]') { $value = Join-Path $homeDir $value.Substring(2) }
  if ($value -notmatch '^[A-Za-z]:[\\/]' -and $value -notmatch '^\\\\') { return '' }
  return $value
}

# Points $clone's auto-memory at $memoryDir (<OneDrive>\Claude\memory) in its .claude/settings.local.json, keeping
# every other key. Not at user level, which would move every project's memory: only this setup's clones share it.
# Before it writes the key, the first sync copies the clone's memory so far in (see Copy-MemoryFolder), from where
# Claude Code keeps it now: the clone's own autoMemoryDirectory, else the user-level one ($userMemoryDir, from
# ~/.claude/settings.json), else $projectsDir\<key>\memory. Once the key is there the old folder is stale, so a later
# run copies nothing. A settings.local.json it rewrites is first copied into $backup as settings.local\<key>.json.
# When git does not ignore the file it wrote (Claude Code's own global ignore may be missing), it adds
# .claude/settings.local.json to the clone's .git/info/exclude, so the clone stays clean; a folder that is no clone is
# left alone. A clone that tracks the file is left exactly as it is, no copy and no write, since the installer never
# edits a project's tracked files. Returns Action ('set' when it wrote the key, else ''), From (the old folder),
# Excluded (true when it added that line), Tracked (true when the clone tracks the file) and Copy-MemoryFolder's
# Copied, Merged and Clashes. -DryRun writes nothing.
function Set-SharedMemory([string]$clone, [string]$memoryDir, [string]$projectsDir, [string]$pc, [string]$userMemoryDir = '',
                          [string]$backup = '', [string]$homeDir = $HOME, [scriptblock]$git = { & git @args }, [switch]$DryRun) {
  $clone = $clone.TrimEnd('\', '/')
  $key = Get-ProjectKey (Get-ProjectRoot $clone $git)
  $read = Read-LocalSettings $clone
  $now = $read.Settings.PSObject.Properties['autoMemoryDirectory']
  $from = ''
  if ($now) { $from = Resolve-MemoryDir ([string]$now.Value) $homeDir }   # a bad local value: the default, as Claude Code
  else { $from = Resolve-MemoryDir $userMemoryDir $homeDir }
  $byKey = -not $from
  if ($byKey) { $from = Join-Path $projectsDir "$key\memory" }
  $r = [pscustomobject]@{ Action = ''; From = $from; NoMemory = $false; Excluded = $false; Tracked = $false; Copied = @(); Merged = 0; Clashes = @() }
  if ($now -and (Format-DirKey ([string]$now.Value)) -eq (Format-DirKey $memoryDir)) { return $r }
  $line = '.claude/settings.local.json'
  if ((Invoke-Git $git @('-C', $clone, 'ls-files', '--error-unmatch', '--', $line)).Code -eq 0) {
    $r.Tracked = $true   # the installer never edits a project's tracked file: nothing is written (PR #146 review round 3)
    return $r
  }
  if ($DryRun) { return $r }
  # No folder where the key points, and none configured: a new clone, or a key that is wrong; the report says which.
  $r.NoMemory = $byKey -and -not (Test-Path -LiteralPath $from -PathType Container)
  New-Item -ItemType Directory -Force $memoryDir | Out-Null
  if ((Format-DirKey $from) -ne (Format-DirKey $memoryDir)) {
    $copy = Copy-MemoryFolder $from $memoryDir $pc
    $r.Copied = @($copy.Copied); $r.Merged = $copy.Merged; $r.Clashes = @($copy.Clashes)
  }
  if ($backup -and (Test-Path -LiteralPath $read.Path)) {
    $saved = Join-Path $backup "settings.local\$(Get-ProjectKey $clone).json"   # the folder written, not the git root
    New-Item -ItemType Directory -Force (Split-Path $saved) | Out-Null
    Copy-Item -LiteralPath $read.Path $saved -Force
  }
  $read.Settings | Add-Member -NotePropertyName autoMemoryDirectory -NotePropertyValue $memoryDir -Force
  New-Item -ItemType Directory -Force (Split-Path $read.Path) | Out-Null
  Write-Utf8NoBom $read.Path (($read.Settings | ConvertTo-Json -Depth 20) + "`n")
  $r.Action = 'set'
  if ((Invoke-Git $git @('-C', $clone, 'check-ignore', '-q', $line)).Code -eq 1) {   # 0 ignored, 128 no clone
    $at = Invoke-Git $git @('-C', $clone, 'rev-parse', '--path-format=absolute', '--git-path', 'info/exclude')
    if ($at.Code -eq 0 -and $at.Text) {
      $exclude = [IO.Path]::GetFullPath($at.Text)
      New-Item -ItemType Directory -Force (Split-Path $exclude) | Out-Null
      $add = "$line`n"
      if ((Test-Path -LiteralPath $exclude) -and -not (Read-Utf8 $exclude).EndsWith("`n") -and (Read-Utf8 $exclude)) { $add = "`n$add" }
      [IO.File]::AppendAllText($exclude, $add, [Text.UTF8Encoding]::new($false))
      $r.Excluded = $true
    }
  }
  return $r
}

# What a run prints for Set-SharedMemory's result $r in $clone: one line each (Text, and Color: 0 plain, 228 yellow, 244
# grey). A clash copy is a yellow line, as it waits for the user to merge it.
function Get-SharedMemoryReport($r, [string]$clone) {
  $lines = @()
  if ($r.Tracked) { return [pscustomobject]@{ Text = "    $clone tracks .claude/settings.local.json, so the installer leaves it and the memory is not shared: untrack it (git rm --cached) and run again"; Color = 228 } }
  if ($r.Action -ne 'set') { return [pscustomobject]@{ Text = "    $clone already shares its memory"; Color = 244 } }
  $lines += [pscustomobject]@{ Text = "    autoMemoryDirectory set in $(Join-Path $clone '.claude\settings.local.json')"; Color = 0 }
  if ($r.Excluded) { $lines += [pscustomobject]@{ Text = "    git did not ignore that file, so .git/info/exclude now lists it"; Color = 0 } }
  if ($r.NoMemory) { $lines += [pscustomobject]@{ Text = "    first sync: no memory folder at $($r.From), so nothing was copied; right for a clone with no memory yet, else the clone's path is not the one Claude Code keys it by"; Color = 228 } }
  if (@($r.Copied).Count) { $lines += [pscustomobject]@{ Text = "    first sync: copied $(@($r.Copied).Count) file(s) from $($r.From)"; Color = 0 } }
  if ($r.Merged) { $lines += [pscustomobject]@{ Text = "    first sync: added $($r.Merged) line(s) to MEMORY.md"; Color = 0 } }
  foreach ($c in @($r.Clashes)) {
    $lines += [pscustomobject]@{ Text = "    first sync: this PC's copy of a file the shared memory holds with other text is kept as $c; merge the two by hand, then delete it"; Color = 228 }
  }
  return $lines   # no leading comma: the callers' @() would then hold one element, every line in it (PR #146 review)
}

# Records $clone, shared by a -Project run, under sharedMemoryClones in the state file, once whatever its case or
# trailing slash, so the PC's -Check covers it.
function Add-SyncClone([string]$statePath, [string]$clone) {
  $list = @(Get-StateValue $statePath 'sharedMemoryClones' | Where-Object { $_ })
  foreach ($c in $list) { if ((Format-DirKey $c) -eq (Format-DirKey $clone)) { return } }
  Set-StateValue $statePath 'sharedMemoryClones' ([string[]]($list + $clone))
}

# This setup's clones on this PC: $repoDir (this clone's main checkout), then each recorded one still on the PC.
function Get-SyncClones([string]$statePath, [string]$repoDir) {
  $out = @($repoDir)
  foreach ($c in @(Get-StateValue $statePath 'sharedMemoryClones' | Where-Object { $_ })) {
    if (@($out | Where-Object { (Format-DirKey $_) -eq (Format-DirKey $c) }).Count) { continue }
    if (Test-Path -LiteralPath $c -PathType Container) { $out += [string]$c }
  }
  return $out
}

# True when $clone's .worktreeinclude lists .claude/settings.local.json. A session in a worktree reads only that
# worktree's local settings, and Claude Code copies the file into the worktrees it makes only when the clone's
# .worktreeinclude lists it (2.1.333). The installer never edits a project's tracked files: claude-setup's own lists it,
# and a project's lead adds it.
# The match is git's own (gitignore syntax, so .claude/ or *.local.json count too), over .worktreeinclude's patterns
# alone: ls-files with --exclude-from and no --exclude-standard leaves .gitignore and the global ignore out (PR #146
# review round 2). It needs the file there and untracked, which it is once the key is set; a folder that is no clone
# reads false.
function Test-WorktreeInclude([string]$clone, [scriptblock]$git = { & git @args }) {
  $line = '.claude/settings.local.json'
  if (-not (Test-Path -LiteralPath (Join-Path $clone '.worktreeinclude') -PathType Leaf)) { return $false }
  $m = Invoke-Git $git @('-C', $clone, 'ls-files', '--others', '--ignored', '--exclude-from=.worktreeinclude', '--', $line)
  return ($m.Code -eq 0 -and @($m.Lines) -ccontains $line)
}

# The 'Shared memory' row: each of $clones (this setup's) has autoMemoryDirectory $memoryDir in its local settings, a
# FAIL otherwise, named as tracked when the clone tracks the file (the installer leaves it). With it set everywhere, a
# clone whose .worktreeinclude lacks the file (Test-WorktreeInclude) reads kept and is named, since its worktrees keep
# their own memory. $memoryDir '' (no OneDrive) reads kept. Reads only.
function Get-SharedMemoryRow([string[]]$clones, [string]$memoryDir, [scriptblock]$git = { & git @args }) {
  $row = [pscustomobject]@{ Name = 'Shared memory'; Expected = "autoMemoryDirectory $memoryDir in each setup clone"; Actual = ''; Status = 'FAIL' }
  if (-not $memoryDir) {
    $row.Expected = 'autoMemoryDirectory <OneDrive>\Claude\memory in each setup clone'
    $row.Actual = 'no OneDrive (OneDrive is unset)'; $row.Status = 'kept'
    return $row
  }
  $gaps = @()
  foreach ($c in $clones) {
    try {
      $now = (Read-LocalSettings $c).Settings.PSObject.Properties['autoMemoryDirectory']
      if (-not ($now -and (Format-DirKey ([string]$now.Value)) -eq (Format-DirKey $memoryDir))) {
        if ((Invoke-Git $git @('-C', $c, 'ls-files', '--error-unmatch', '--', '.claude/settings.local.json')).Code -eq 0) {
          $gaps += "not set: .claude/settings.local.json is tracked in $c (the installer never edits it; untrack it)"
        } else { $gaps += "not set in $c" }
      }
    } catch { $gaps += "unreadable in ${c}: $($_.Exception.Message)" }
  }
  if ($gaps.Count) { $row.Actual = $gaps -join '; '; return $row }
  $row.Actual = "set in $(@($clones).Count) clone(s)"; $row.Status = 'ok'
  $bare = @($clones | Where-Object { -not (Test-WorktreeInclude $_) })
  if ($bare.Count) {
    $row.Actual += "; .worktreeinclude lacks .claude/settings.local.json in $($bare -join '; '), so their worktrees keep their own memory"
    $row.Status = 'kept'
  }
  return $row
}

# The name of the file $f is OneDrive's conflict copy of, or ''. OneDrive keeps both sides of a file two PCs changed,
# naming one <stem>-<PC name><ext>. $f counts as a copy only when it ends in -<one of $pcs> (PC names known here: this
# one and those memory-clashes.txt records; a name may hold a hyphen itself, DESKTOP-AB12) and sits beside its
# <stem><ext>. Any other such name (feedback-tests.md beside feedback.md) is a memory of its own, which deleting would
# destroy (PR #146 review round 2).
function Get-ConflictSibling([IO.FileInfo]$f, [string[]]$pcs) {
  $stem = $f.BaseName
  foreach ($pc in @($pcs | Where-Object { $_ })) {
    if ($stem.Length -le $pc.Length + 1 -or -not $stem.EndsWith("-$pc", [StringComparison]::OrdinalIgnoreCase)) { continue }
    $name = $stem.Substring(0, $stem.Length - $pc.Length - 1) + $f.Extension
    if (Test-Path -LiteralPath (Join-Path $f.DirectoryName $name) -PathType Leaf) { return $name }
  }
  return ''
}

# File names sorted case-insensitively by code point, the same on every PC and engine (Sort-Object's culture order
# skips hyphens).
function Get-OrdinalSorted([string[]]$names) {
  $a = [string[]]@($names | Where-Object { $_ })
  [Array]::Sort($a, [StringComparer]::OrdinalIgnoreCase)
  return $a
}

# The 'Memory conflicts' row, over <OneDrive>\Claude ($memoryDir's parent): each OneDrive conflict copy (see
# Get-ConflictSibling; the PC names known are $pc, this one's, and those memory-clashes.txt records) in the memory
# folder, and of keybindings.json and memory-clashes.txt in the folder itself, and each clash copy Copy-MemoryFolder
# flagged in memory-clashes.txt, on either PC, that is still there. They wait for the user to merge them by hand, so
# the row reads kept, not FAIL; deleting the copy clears it. Paths are named from <OneDrive>\Claude. $memoryDir ''
# (no OneDrive) reads kept. Reads only.
function Get-MemoryConflictRow([string]$memoryDir, [string]$pc) {
  $syncDir = ''
  if ($memoryDir) { $syncDir = Split-Path $memoryDir }
  $row = [pscustomobject]@{ Name = 'Memory conflicts'; Expected = "none in $syncDir"; Actual = 'none'; Status = 'ok' }
  if (-not $memoryDir) {
    $row.Expected = 'none in <OneDrive>\Claude'
    $row.Actual = 'no OneDrive (OneDrive is unset)'; $row.Status = 'kept'
    return $row
  }
  if (-not (Test-Path -LiteralPath $syncDir -PathType Container)) { return $row }
  $pcs = @($pc)
  $flagged = @{}
  $log = Join-Path $syncDir 'memory-clashes.txt'
  if (Test-Path -LiteralPath $log) {
    foreach ($line in (Read-Utf8 $log) -split "\r?\n") {
      $parts = $line -split "`t"
      if ($parts.Count -lt 3 -or -not $parts[0]) { continue }
      $pcs += $parts[2]
      $flagged[$parts[0]] = " (clashed with $($parts[1]) from $($parts[2]))"
    }
  }
  $top = @()
  foreach ($f in @(Get-ChildItem -LiteralPath $syncDir -File -Force)) {
    $sibling = Get-ConflictSibling $f $pcs
    if ($sibling -eq 'keybindings.json' -or $sibling -eq 'memory-clashes.txt') { $top += $f.Name }
  }
  $found = @{}
  if (Test-Path -LiteralPath $memoryDir -PathType Container) {
    $root = (Get-Item -LiteralPath $memoryDir -Force).FullName.TrimEnd('\')
    foreach ($f in @(Get-ChildItem -LiteralPath $memoryDir -File -Recurse -Force)) {
      if (Get-ConflictSibling $f $pcs) { $found[$f.FullName.Substring($root.Length + 1)] = '' }
    }
    foreach ($k in $flagged.Keys) {
      if (Test-Path -LiteralPath (Join-Path $memoryDir $k)) { $found[$k] = $flagged[$k] }
    }
  }
  $all = @(Get-OrdinalSorted $top) + @(Get-OrdinalSorted @($found.Keys) | ForEach-Object { "memory\$_$($found[$_])" })
  if ($all.Count) { $row.Actual = $all -join '; '; $row.Status = 'kept' }
  return $row
}

# Keeps $local (~/.claude/keybindings.json) and $shared (<OneDrive>\Claude\keybindings.json) in step: when their text
# differs, the one written last (a tie: $local) is copied over the other, its time with it, and a side with no file
# gets the other's. A file link would need Developer Mode, so it is a copy at each install. The side overwritten is
# backed up into $backup first: $local as keybindings.json (unless step 1's copy, the file as the run found it, is
# already there), $shared as onedrive\keybindings.json. Returns Action ('to OneDrive', 'from OneDrive' or '') and the
# 'Keybindings sync' row as the PC is left; under -DryRun nothing is written and a gap the next install closes reads
# kept. $shared '' (no OneDrive) reads kept.
function Sync-Keybindings([string]$local, [string]$shared, [string]$backup, [switch]$DryRun) {
  $row = [pscustomobject]@{ Name = 'Keybindings sync'; Expected = "~/.claude/keybindings.json the same as $shared"; Actual = 'in step'; Status = 'ok' }
  $r = [pscustomobject]@{ Action = ''; Row = $row }
  if (-not $shared) {
    $row.Expected = '~/.claude/keybindings.json the same as <OneDrive>\Claude\keybindings.json'
    $row.Actual = 'no OneDrive (OneDrive is unset)'; $row.Status = 'kept'
    return $r
  }
  $haveLocal = Test-Path -LiteralPath $local -PathType Leaf
  $haveShared = Test-Path -LiteralPath $shared -PathType Leaf
  if (-not $haveLocal -and -not $haveShared) { $row.Actual = 'neither has one'; return $r }
  if ($haveLocal -and $haveShared) {
    if ((Read-Utf8 $local) -ceq (Read-Utf8 $shared)) { return $r }
    $toShared = (Get-Item -LiteralPath $local -Force).LastWriteTimeUtc -ge (Get-Item -LiteralPath $shared -Force).LastWriteTimeUtc
    $gap = "OneDrive's is newer"
    if ($toShared) { $gap = "~/.claude's is newer" }
  } else {
    $toShared = $haveLocal
    $gap = 'only in OneDrive'
    if ($toShared) { $gap = 'only in ~/.claude' }
  }
  if ($DryRun) { $row.Actual = $gap; $row.Status = 'kept'; return $r }
  if ($toShared) { $from = $local; $to = $shared; $saved = Join-Path $backup 'onedrive\keybindings.json'; $r.Action = 'to OneDrive' }
  else { $from = $shared; $to = $local; $saved = Join-Path $backup 'keybindings.json'; $r.Action = 'from OneDrive' }
  if ((Test-Path -LiteralPath $to) -and -not (Test-Path -LiteralPath $saved)) {
    New-Item -ItemType Directory -Force (Split-Path $saved) | Out-Null
    Copy-Item -LiteralPath $to $saved
  }
  New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
  Copy-Item -LiteralPath $from $to -Force
  return $r
}

# The line a run prints for Sync-Keybindings' result $r (Text, and Color: 0 plain, 244 grey).
function Get-KeybindingsSyncLine($r, [string]$local, [string]$shared, [string]$backup) {
  if ($r.Action -eq 'to OneDrive') { return [pscustomobject]@{ Text = "    keybindings.json: this PC's is newer, copied to $shared"; Color = 0 } }
  if ($r.Action -eq 'from OneDrive') { return [pscustomobject]@{ Text = "    keybindings.json: OneDrive's is newer, copied to $local (the old one is in $backup)"; Color = 0 } }
  return [pscustomobject]@{ Text = "    keybindings.json: $($r.Row.Actual)"; Color = 244 }
}

# The end of every run: the table of $rows (Name, Expected, Actual, Status), each FAIL row added to $failures under
# $label, then the -Json document or the DONE lines. Returns the exit code: 1 when anything failed.
function Complete-Check([object[]]$rows, [string[]]$failures, [string]$label) {
  $failures = @($failures | Where-Object { $_ })
  $wName = ($rows | ForEach-Object { $_.Name.Length } | Measure-Object -Maximum).Maximum
  $wExp = ($rows | ForEach-Object { $_.Expected.Length } | Measure-Object -Maximum).Maximum
  $wAct = ($rows | ForEach-Object { $_.Actual.Length } | Measure-Object -Maximum).Maximum
  Write-Color ("    {0}  {1}  {2}  {3}" -f 'name'.PadRight($wName), 'expected'.PadRight($wExp), 'actual'.PadRight($wAct), 'ok') 244
  foreach ($row in $rows) {
    $color = switch ($row.Status) { 'ok' { 223 } 'kept' { 228 } default { 203 } }
    Write-Color ("    {0}  {1}  {2}  {3}" -f $row.Name.PadRight($wName), $row.Expected.PadRight($wExp), $row.Actual.PadRight($wAct), $row.Status) $color
    if ($row.Status -eq 'FAIL') { $failures += "${label}: $($row.Name): expected $($row.Expected), got $($row.Actual)" }
  }
  if ($Json) {
    $docRows = @($rows | ForEach-Object { [pscustomobject]@{ name = $_.Name; expected = $_.Expected; actual = $_.Actual; status = $_.Status } })
    $doc = [pscustomobject]@{ rows = $docRows; failures = @($failures) } | ConvertTo-Json -Depth 5 -Compress
    # The document goes out as UTF-8, and the console's code page is the caller's: -Check changes nothing (#144).
    $savedEnc = [Console]::OutputEncoding
    try {
      [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
      [Console]::Out.WriteLine($doc)
    } finally { [Console]::OutputEncoding = $savedEnc }
    if ($failures.Count -gt 0) { return 1 }
    return 0
  }
  Write-Host ''
  if ($failures.Count -eq 0) {
    Write-Color 'DONE: all checks passed. Restart Claude Code to load the new config.' 223
    return 0
  }
  Write-Color 'DONE WITH FAILURES:' 203
  $failures | ForEach-Object { Write-Color "  - $_" 203 }
  return 1
}

# ---- The machine-wide lock (#374, spec #361) ----
# Why: an install writes the global layer, so two at once (a lead's and a repair's) would each write over the other.
# Every run but -Check, which changes nothing, runs under the lead plugin's machine-wide lock (machine_lock.py), which a
# lead's merge to main and a live check's Terminal settings edit take too: a second run waits its turn, and the lock
# process says on stderr who holds it. The OS frees the lock when its holder ends, a crash included.

# One argument as Windows' command-line parsers read it back (CommandLineToArgvW's rules): quoted when it holds a space,
# a tab or a quote, or is empty, a quote and the backslashes before it or before the closing quote escaped.
function ConvertTo-ProcessArgument([string]$a) {
  if ($a -and $a -notmatch '[\s"]') { return $a }
  $out = '"'
  $slashes = 0
  foreach ($c in $a.ToCharArray()) {
    if ($c -eq [char]'\') { $slashes++; continue }
    if ($c -eq [char]'"') { $out += ('\' * (2 * $slashes + 1)) + '"' } else { $out += ('\' * $slashes) + $c }
    $slashes = 0
  }
  $out + ('\' * (2 * $slashes)) + '"'
}

# The lock file machine_lock.py takes, as its main() names it: LEAD_MACHINE_LOCK, else its LOCK, made absolute. Read
# from the script itself, so the temp folder is Python's choice, not PowerShell's. JSON, so a non-ASCII path survives
# Python's and PowerShell's differing console code pages.
function Get-MachineLockPath([string]$python, [string]$lockScript) {
  $code = "import importlib.util, json, os, sys; s = importlib.util.spec_from_file_location('machine_lock', sys.argv[1]); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); print(json.dumps(os.path.abspath(os.environ.get('LEAD_MACHINE_LOCK') or m.LOCK)))"
  $out = & $python -I -S -c $code $lockScript
  if ($LASTEXITCODE -ne 0) { throw "could not read the machine-wide lock's path from $lockScript" }
  [string]((@($out) -join '') | ConvertFrom-Json)
}

# Runs this script again, with the parameters it was given ($bound: its $PSBoundParameters), in the engine running it,
# under the lock: python -I -S <lockScript> <engine> -NoProfile -ExecutionPolicy Bypass -File <script> ..., and returns
# that run's exit code. $null, for the caller to go on in this process: under -Check, or when the run already holds the
# lock ($held: LEAD_MACHINE_LOCK_HELD, which machine_lock.py sets for its command, so the run under it and an install a
# lead runs under the lock alike). Why only when $held names the lock machine_lock.py would take: that is the one test
# it goes straight on by, so a caller holding another lock (a test's own) does not let the install skip this PC's.
# Why a process of its own, not `& python`: its output then reaches the console as the install writes it, never through
# this pipeline, and Windows PowerShell 5.1 never turns its stderr into errors.
function Invoke-InstallUnderLock([bool]$check, [string]$held, [string]$python, [string]$lockScript, [string]$script, $bound,
  [string]$engine = [Diagnostics.Process]::GetCurrentProcess().MainModule.FileName) {
  if ($check) { return $null }
  if ($held -and $held -ceq (Get-MachineLockPath $python $lockScript)) { return $null }
  $argv = @('-I', '-S', $lockScript, $engine, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $script)
  foreach ($name in @($bound.Keys)) {
    $v = $bound[$name]
    if ($v -is [System.Management.Automation.SwitchParameter]) {
      if ($v.IsPresent) { $argv += "-$name" }
    } else { $argv += "-$name"; $argv += [string]$v }
  }
  $start = New-Object Diagnostics.ProcessStartInfo $python
  $start.UseShellExecute = $false
  $start.Arguments = @($argv | ForEach-Object { ConvertTo-ProcessArgument $_ }) -join ' '
  $run = [Diagnostics.Process]::Start($start)
  $run.WaitForExit()
  $run.ExitCode
}

foreach ($tool in 'claude', 'git', 'python') {
  if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
    throw "'$tool' not found on PATH. See docs/manual.md, 'Set up a new machine', for the desktop bootstrap list."
  }
}
$pythonExe = [string](Get-Command python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
$machineLock = Join-Path $repo 'plugins\lead\scripts\machine_lock.py'
$locked = Invoke-InstallUnderLock ([bool]$Check) $env:LEAD_MACHINE_LOCK_HELD $pythonExe $machineLock $PSCommandPath $PSBoundParameters
if ($null -ne $locked) { exit $locked }
$wikiUrl = 'https://github.com/Doofess/agent-wiki.git'
$wikiGit = { Invoke-GhGit @args }
$ghCli = { & gh @args }   # GitHub CLI, for the account behind this clone's commit identity (Set-RepoIdentity)
$wikiDir = 'C:\dev\agent-wiki'   # the user's choice, on every PC whatever folder this clone is in
$wikiLocalWork = @('dirty', 'ahead', 'diverged', 'detached')   # left as they are, and the agent-wiki row reads kept
$ruffCli = { & ruff @args }
$wingetCli = { & winget @args }
$npmCli = { & npm.cmd @args }   # npm.cmd, not npm.ps1, which a strict execution policy blocks
$biomeCli = { param([string]$dir) & (Join-Path $dir 'node_modules\.bin\biome.cmd') @args }   # $dir from Get-BiomeDir
# The designer's tools (#197) in this PC's folders, how the install and its rows find one on PATH, and the vtracer download.
$designerCliTools = @(Get-DesignerTools $env:LOCALAPPDATA $env:ProgramFiles $env:APPDATA)
# True when this run holds a full administrator token: an elevated terminal, or any terminal of an administrator with
# UAC off (EnableLUA=0), where winget still installs user-scope packages. Not for mere Administrators membership under
# UAC. It only picks the wording when winget refuses ruff, resvg or pastel (0x8A15007D; Get-WingetAdminRefusal).
$runElevated = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$designerWhich = { param([string]$name) Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source }
$designerDownload = {
  param([string]$url, [string]$out)
  $ProgressPreference = 'SilentlyContinue'   # Windows PowerShell 5.1's progress bar slows the download many times over
  [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
  Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing -ErrorAction Stop
}
# The designer's local tools (#198): Python 3.13 through the py launcher only, and Playwright in its own folder.
$pyCli = { & py @args }
$npxCli = { & npx.cmd @args }   # npx.cmd, as npm.cmd above
$nodeCli = { & node @args }
$designerTools = Join-Path $env:LOCALAPPDATA 'designer-tools'
# The launchers (#196, #293): the designer settings file, and the folder on the user Path that holds the `designer` and
# `lead` commands (vtracer's too). The user agents folder, where the retired designer agent files are taken off (#292).
$agentsDir = Join-Path $claudeDir 'agents'
$designerSettings = Join-Path $claudeDir 'designer-settings.json'
$launcherBin = Join-Path $designerTools 'bin'
# The plugin copies (#292, spec #285, C16): each plugin claude-setup ships, from this clone's main branch into the user
# folder, where the lead launcher and the designer launcher load it; git's path reads main ('' for no git).
$pluginGit = [string](Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
$pluginCopiesDir = Join-Path $claudeDir 'claude-setup-plugins'
$leadPluginCopy = Join-Path $pluginCopiesDir 'lead'
$designerPluginCopy = Join-Path $pluginCopiesDir 'designer'
$pluginCopies = @(
  [pscustomobject]@{ Label = 'Lead plugin'; Path = 'plugins/lead'; Dest = $leadPluginCopy }
  [pscustomobject]@{ Label = 'Designer plugin'; Path = 'plugins/designer'; Dest = $designerPluginCopy }
)
# The designer plugins (#201): logo-design's pin and its checkout in designer-tools, and Claude Code's record of the
# marketplaces, where the row reads where logo-design-skill comes from.
$designerPin = Get-DesignerPin $designerTools
$knownMarketplaces = Join-Path $claudeDir 'plugins\known_marketplaces.json'
# Matt Pocock's plugin, which every run installs and turns on at user scope (spec #285, C28), from the marketplace it
# comes from.
$mattPlugin = 'mattpocock-skills@claude-plugins-official'
$mattMarketplace = 'claude-plugins-official'
$mattMarketplaceSource = 'anthropics/claude-plugins-official'
# The mod (#336, spec #334): the status bar and session cards, which every run installs at user scope from this repo's
# marketplace on GitHub, as any user gets it, and updates.
$tuiPlugin = 'better-tui@rotemgrinhut'
$tuiMarketplace = 'rotemgrinhut'
$tuiMarketplaceSource = 'Doofess/claude-setup'
# The OneDrive sync (#143): <OneDrive>\Claude from the machine's own OneDrive variable ('' when there is none), its
# memory folder and keybindings.json, and this clone's main checkout, the setup clone whose memory is shared.
$syncDir = Get-SyncFolder $env:OneDrive
$syncMemory = ''
$syncKeys = ''
if ($syncDir) { $syncMemory = Join-Path $syncDir 'memory'; $syncKeys = Join-Path $syncDir 'keybindings.json' }
$projectsDir = Join-Path $claudeDir 'projects'
$kbPath = Join-Path $claudeDir 'keybindings.json'
$repoMain = Get-MainCheckout $repo
# A user-level autoMemoryDirectory, where a clone without its own keeps its memory: the first sync's source then.
$userMemory = ''
$userSettings = (Read-InstalledSettings $settingsPath).Settings
$userMemoryProp = Get-ExactProperty $userSettings 'autoMemoryDirectory'   # its exact case, as Claude Code reads it
if ($userMemoryProp) { $userMemory = [string]$userMemoryProp.Value }
# -Project <path>: that clone's plugin step alone (see Invoke-ProjectPlugins), then its rows and the exit code. The rest
# of a run is this PC's, which the run without -Project does; -Check makes it read only.
if ($Project) {
  $projectDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Project)
  if (-not $Check) {   # adding a marketplace and installing rewrite the plugin records: back them up as step 1 does
    Write-Step "Backing up current config to $backup"
    Backup-ClaudeConfig $claudeDir $claudeJson $backup
  }
  $projectRun = Invoke-ProjectPlugins $projectDir -knownPath $knownMarketplaces -DryRun:$Check -userSettingsFile $settingsPath -runDir (Join-Path $claudeDir 'plugins') -userLevel @($mattPlugin) -recorded @(Get-StateValue $stateFile 'leadPlugins' | Where-Object { $_ })
  if (@($projectRun.Lines).Count) { Write-Step "Plugins $($projectRun.Settings) enables" }   # none under -Check
  foreach ($l in @($projectRun.Lines)) {
    if ($l.Color -ne 0) { Write-Color $l.Text $l.Color } elseif (-not $quiet) { Write-Host $l.Text }
  }
  if (-not $Check) {   # the lead-file plugins it handled, which /setup:setup-check allows at user scope (Update-LeadPluginRecord)
    try { [void](Update-LeadPluginRecord $stateFile @($projectRun.LeadPlugins) $settingsPath) }
    catch {
      Write-Color "    could not record the lead plugins in ${stateFile}: $($_.Exception.Message)" 203
      $failures += "lead plugins: could not record them in ${stateFile}: $($_.Exception.Message)"
    }
  }
  # The clone's auto-memory, shared through <OneDrive>\Claude (#143): the folder, the first sync and the key, and the
  # clone recorded so the PC's -Check covers it. It writes only for a clone that is there (a missing one has its FAIL
  # row above), and -Check only reads. -Json keeps stdout to the document, so the plain lines are skipped then.
  $projectRows = @($projectRun.Rows)
  $projectClone = (Get-MainCheckout $projectDir).TrimEnd('\', '/')
  if ($syncMemory -and -not $Check -and (Test-Path -LiteralPath $projectClone -PathType Container)) {
    Write-Step "Shared memory ($projectClone)"
    try {
      Add-SyncClone $stateFile $projectClone   # first, so a failure below still leaves it on the PC's -Check
      $folder = Install-SyncFolder $syncDir
      if ($folder.Action -and -not $quiet) { Write-Host "    $($folder.Action) $syncDir (pinned: always keep on this device)" }
      $mem = Set-SharedMemory $projectClone $syncMemory $projectsDir $env:COMPUTERNAME -userMemoryDir $userMemory -backup $backup
      foreach ($l in @(Get-SharedMemoryReport $mem $projectClone)) { if ($l.Color -ne 0) { Write-Color $l.Text $l.Color } elseif (-not $quiet) { Write-Host $l.Text } }
    } catch { Write-Color "    $($_.Exception.Message)" 203 }   # the rows below fail
  }
  try { $projectRows += (Install-SyncFolder $syncDir -DryRun).Row }
  catch { $projectRows += [pscustomobject]@{ Name = 'OneDrive folder'; Expected = "$syncDir, pinned"; Actual = "unreadable: $($_.Exception.Message)"; Status = 'FAIL' } }
  $projectRows += Get-SharedMemoryRow @($projectClone) $syncMemory
  Write-Step "Project plugins ($projectDir)"
  exit (Complete-Check $projectRows $failures 'project plugins')
}
if (-not $Check) {
  # 1. Backup
  Write-Step "Backing up current config to $backup"
  Backup-ClaudeConfig $claudeDir $claudeJson $backup

  # 2. Clean slate, once per PC (see Invoke-CleanSlate): plugins, marketplaces, agents, the global CLAUDE.md, the Kotlin
  # language server and the ~/.claude.json toggles this setup once installed go; settings.json is written fresh.
  Write-Step 'Clean slate (once per PC)'
  $cs = Invoke-CleanSlate $cleanSlateId $claudeDir $claudeJson (Join-Path $claudeDir 'claude-setup-state.json') $repo $template `
    (Join-Path $env:LOCALAPPDATA 'Programs\kotlin-lsp') (Join-Path $repo 'clean_slate.py') -setupPlugin $mattPlugin
  if ($cs.Skipped) { Write-Color "    already done on this PC ($cleanSlateId)" 244 }
  foreach ($l in $cs.Lines) {
    if ($l.Kind -eq 'none') { Write-Color "    $($l.Text)" 244 }
    elseif ($l.Kind -eq 'warn') { Write-Color "    $($l.Text)" 228 }
    else { Write-Host "    $($l.Text)" }
  }
  foreach ($f in $cs.Failures) { Write-Color "    $f" 203; $failures += $f }

  # 3. Copy files
  # No statusbar.py and no theme any more (#324): the better-tui mod draws the bar.
  Write-Step 'Copying skills/, workflows/, plugins/'
  # Skills: each skills/<name> with a SKILL.md, and the lead plugin's pre-merge-review, become ~/.claude/skills/<name>
  # (Get-UserSkillSources). The copy keeps a skill's local .venv.
  [void](Install-UserSkills @(Get-UserSkillSources $repo) (Join-Path $claudeDir 'skills'))
  # Retired skills (see $retiredSkills), backed up into $backup\skills first. A failure is the `Retired skills` row's.
  try {
    $retired = Remove-RetiredSkills $retiredSkills (Join-Path $claudeDir 'skills') $backup
    foreach ($n in @($retired.Removed)) { Write-Host "    deleted ~/.claude/skills/$n (retired; a copy is in $backup\skills)" }
  } catch { Write-Color "    retired skills: $($_.Exception.Message)" 203 }
  # Retired agent files (see $retiredAgents), backed up into $backup\agents first. A failure is the `Retired agents` row's.
  try {
    $retired = Remove-RetiredAgents $retiredAgents $agentsDir $backup
    foreach ($n in @($retired.Removed)) { Write-Host "    deleted ~/.claude/agents/$n (retired; a copy is in $backup\agents)" }
  } catch { Write-Color "    retired agents: $($_.Exception.Message)" 203 }
  # The plugin copies (#292): plugins/lead and plugins/designer, as main holds them, into ~/.claude/claude-setup-plugins,
  # which the launchers load. A failure is the copy's row's.
  foreach ($p in $pluginCopies) {
    try {
      $copy = Install-PluginCopy $repo $p.Path $p.Dest $pluginGit
      if ($copy.Reason) { Write-Color "    $($p.Label) copy: $($copy.Reason); left as it is" 203 }
      elseif ($copy.State -eq 'missing' -or $copy.State -eq 'differs') { Write-Host "    copied $($p.Path) from main to $($p.Dest)" }
    } catch { Write-Color "    $($p.Label) copy: $($_.Exception.Message)" 203 }
  }
  # Saved workflows: each workflows/*.js becomes ~/.claude/workflows/<file>; a workflow the user added there stays.
  try {
    $workflows = @(Install-Workflows $workflowsSource $workflowsDir)
    foreach ($w in $workflows) {
      if ($w.State -eq 'missing') { Write-Host "    wrote ~/.claude/workflows/$($w.Name)" }
      elseif ($w.State -eq 'differs') { Write-Host "    replaced ~/.claude/workflows/$($w.Name)" }
    }
  } catch {
    $failures += "saved workflows: could not write ${workflowsDir}: $($_.Exception.Message)"
  }

  # 3b. The global rules file, on every run and after the clean slate: its step 3 deletes the old ~/.claude/CLAUDE.md
  # once per PC, so a PC's first run deletes the old file and writes the repo's. A missing source fails the
  # `Global rules file` row below.
  Write-Step 'Global rules file'
  try {
    $rules = Install-GlobalRules $rulesSource $rulesPath $backup
    switch ($rules) {
      'missing' { Write-Host '    wrote ~/.claude/CLAUDE.md from global/CLAUDE.md' }
      'differs' { Write-Host "    replaced ~/.claude/CLAUDE.md with global/CLAUDE.md (the old one is in $backup)" }
      'same' { Write-Color '    ~/.claude/CLAUDE.md already matches global/CLAUDE.md' 244 }
      default { Write-Color "    $rulesSource is missing, so ~/.claude/CLAUDE.md was left as it is" 203 }
    }
  } catch {
    $failures += "global rules: could not write ${rulesPath}: $($_.Exception.Message)"
  }

  # 3c. agent-wiki, in C:\dev\agent-wiki, through git with GitHub CLI's credentials: cloned when missing,
  # fast-forwarded when clean and behind. Local changes and unpushed commits are reported and left as they are.
  Write-Step "agent-wiki ($wikiDir)"
  if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Color '    gh not found on PATH; install GitHub CLI (winget install GitHub.cli), run gh auth login, then this script again' 203
    $failures += 'agent wiki: gh not found on PATH'
  } else {
    try {
      $wiki = Update-Wiki $wikiDir $wikiUrl $wikiGit
    } catch {
      $wiki = [pscustomobject]@{ State = 'error'; Detail = ''; Action = 'failed'; Error = $_.Exception.Message }
    }
    if ($wiki.Action -eq 'cloned') { Write-Host "    cloned $wikiUrl" }
    elseif ($wiki.Action -eq 'fast-forwarded') { Write-Host "    fast-forwarded: $($wiki.Detail)" }
    elseif ($wiki.Action -eq 'failed') { Write-Color "    $($wiki.Error)" 203; $failures += "agent wiki: $($wiki.Error)" }
    elseif ($wiki.State -eq 'clean') { Write-Color "    up to date: $($wiki.Detail)" 244 }
    elseif ($wikiLocalWork -contains $wiki.State) { Write-Color "    $($wiki.State), left as it is: $($wiki.Detail) (git -C $wikiDir status)" 228 }
    else { Write-Color "    $($wiki.State): $($wiki.Detail)" 203 }   # the agent-wiki row below fails
  }
  # 3d. The commit identities. First this clone's: each of user.name and user.email it has no value for, from any
  # config, is set in its local config from the GitHub account gh is signed in to (see Set-RepoIdentity). Then the
  # wiki's: each key the wiki clone has no value for is copied from this clone's effective config (see Set-WikiIdentity).
  try {
    $repoId = Set-RepoIdentity $repo $ghCli
  } catch {
    $repoId = [pscustomobject]@{ Set = @(); Error = $_.Exception.Message }
  }
  foreach ($k in @($repoId.Set)) { Write-Host "    commit identity: set $k in $repo from your GitHub account" }
  # A failure is the `Repo commit identity` row's, which names the commands to type.
  if ($repoId.Error) { Write-Color "    commit identity of ${repo}: $($repoId.Error)" 203 }
  try {
    $wikiId = Set-WikiIdentity $wikiDir $repo $wikiGit
  } catch {
    $wikiId = [pscustomobject]@{ Set = @(); Missing = @(); Error = $_.Exception.Message }
  }
  foreach ($k in @($wikiId.Set)) { Write-Host "    commit identity: copied $k from $repo" }
  if ($wikiId.Error) { Write-Color "    $($wikiId.Error)" 203; $failures += "wiki commit identity: $($wikiId.Error)" }
  elseif (@($wikiId.Missing).Count) {
    # The `Repo commit identity` and `Wiki commit identity` rows below fail.
    Write-Color "    commit identity: neither $wikiDir nor $repo has $(@($wikiId.Missing) -join ' or '); type $(Get-RepoIdentityFix $repo), which sets both clones'" 203
  }

  # 4. Merge settings.json
  Write-Step 'Merging settings.json'
  # Refused, untouched, when its keys differ only in case, a merged block is mis-cased or it is not a JSON object
  # (Read-SettingsForMerge), which ends the install here; the later reads get the file this step writes.
  $current = Read-SettingsForMerge $settingsPath

  # Per-key rules (env and permissions merge; the rest is replaced) live in Merge-ClaudeSettings. A skill override the
  # template has dropped since the last run is taken back while it still holds the value that run wrote.
  $writtenOverrides = Get-StateValue $stateFile 'skillOverrides'
  $current = Merge-ClaudeSettings $current $template $repo
  foreach ($n in @(Remove-DroppedSkillOverrides $current $template $writtenOverrides)) { Write-Host "    removed from settings.json: skillOverrides.$n (the template no longer sets it)" }
  foreach ($d in @(Remove-UserAdvisor $current)) { Write-Host "    removed from settings.json: $d (the advisor is per project: advisor-switch skill)" }
  # The clone's mod folders, which the template once put in CLAUDE_CODE_PLUGIN_DIRS, would win over the marketplace
  # install of step 10e (#336); the PC's other entries stay.
  foreach ($d in @(Remove-ClonePluginDirs $current $repo)) { Write-Host "    removed from settings.json: $d from env.CLAUDE_CODE_PLUGIN_DIRS (the mod is $tuiPlugin, from its marketplace)" }
  Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $current) + "`n")
  Save-SkillOverrides $stateFile $template   # only once settings.json holds them

  # 4b. The OneDrive sync (#143): <OneDrive>\Claude made and pinned, this clone's auto-memory shared through it (the
  # first sync, then the key in its settings.local.json), and keybindings.json kept in step with OneDrive's, the newer
  # winning. It runs before step 5 rewrites keybindings.json, which would make this PC's copy look newest (PR #146
  # review); a change step 5 makes is sent on after it. A PC without OneDrive skips it; the rows below read kept. A
  # failure is its row's.
  Write-Step 'OneDrive sync'
  if (-not $syncDir) {
    Write-Color '    no OneDrive here (OneDrive is unset): memory and keybindings stay on this PC' 228
  } else {
    try {
      $folder = Install-SyncFolder $syncDir
      if ($folder.Action) { Write-Host "    $($folder.Action) $syncDir (pinned: always keep on this device)" }
      $mem = Set-SharedMemory $repoMain $syncMemory $projectsDir $env:COMPUTERNAME -userMemoryDir $userMemory -backup $backup
      foreach ($l in @(Get-SharedMemoryReport $mem $repoMain)) { if ($l.Color -eq 0) { Write-Host $l.Text } else { Write-Color $l.Text $l.Color } }
    } catch { Write-Color "    shared memory: $($_.Exception.Message)" 203 }
    try {
      $kbSync = Sync-Keybindings $kbPath $syncKeys $backup
      $l = Get-KeybindingsSyncLine $kbSync $kbPath $syncKeys $backup
      if ($l.Color -eq 0) { Write-Host $l.Text } else { Write-Color $l.Text $l.Color }
    } catch { Write-Color "    keybindings.json: $($_.Exception.Message)" 203 }
  }

  # 4c. The designer (#196): the designer settings file, the `designer` command in designer-tools\bin, which starts the
  # designer plugin's agent from step 3's copy (#292), put on the user Path, and the taste-notes folder in
  # <OneDrive>\Claude (after 4b makes that folder). A failure is its row's.
  Write-Step 'Designer (settings, launcher, taste notes)'
  try {
    if ((Install-TextFile $designerSettings (Get-DesignerSettingsText)) -ne 'same') { Write-Host "    wrote $designerSettings" }
  } catch { Write-Color "    designer settings: $($_.Exception.Message)" 203 }
  try {
    $pathAdded = $false
    foreach ($f in @(Install-DesignerLauncher $launcherBin $designerSettings $designerPluginCopy { param([string]$dir) $script:pathAdded = Add-UserPathEntry $dir })) {
      if ($f.State -ne 'same') { Write-Host "    wrote $($f.Path)" }
    }
    if ($pathAdded) { Write-Color "    added $launcherBin to your user Path: type designer in a new Windows Terminal tab or a shell started from Start or Win+R (a shell open now keeps its old Path)" 228 }
  } catch { Write-Color "    designer launcher: $($_.Exception.Message)" 203 }
  # The lead launcher (#293): the `lead` command beside designer, which starts a project's lead agent with step 3's lead
  # plugin copy. A failure is its row's.
  try {
    $pathAdded = $false
    foreach ($f in @(Install-LeadLauncher $launcherBin $leadPluginCopy { param([string]$dir) $script:pathAdded = Add-UserPathEntry $dir })) {
      if ($f.State -ne 'same') { Write-Host "    wrote $($f.Path)" }
    }
    if ($pathAdded) { Write-Color "    added $launcherBin to your user Path: type lead in a new Windows Terminal tab or a shell started from Start or Win+R (a shell open now keeps its old Path)" 228 }
  } catch { Write-Color "    lead launcher: $($_.Exception.Message)" 203 }
  try {
    $taste = Install-TasteNotesFolder $syncDir
    if ($taste.Action) { Write-Host "    created $($taste.Row.Expected) (taste notes)" }
    elseif (-not $syncDir) { Write-Color '    no OneDrive here (OneDrive is unset): no taste-notes folder' 228 }
  } catch { Write-Color "    taste notes folder: $($_.Exception.Message)" 203 }

  # 5. The visual setup (theme, status line, readable-session mod, Windows Terminal Readable scheme) is retired, and
  # so is statusbar.py (#324): the better-tui mod draws the bar (Remove-RetiredStatusBar; another app's status line
  # stays, and so does the file while that app's command still runs it). The settings merge keeps machine keys the repo
  # no longer has, so an earlier install is undone here, after the merge. Step 1 backed up settings.json, statusbar.py,
  # statusline.py and keybindings.json; Windows Terminal settings are backed up below.
  Write-Step 'Removing the retired visual setup and statusbar.py'
  $removed = 0
  $cur = ConvertFrom-JsonExact (Read-Utf8 $settingsPath)
  $done = @(Remove-VisualSettings $cur)
  $bar = Remove-RetiredStatusBar $cur $claudeDir
  if ($bar.StatusLine) { $done += 'statusLine (statusbar.py)' }
  if ($done.Count -gt 0) {
    Write-Utf8NoBom $settingsPath ((ConvertTo-SettingsJson $cur) + "`n")
    Write-Host "    removed from settings.json: $($done -join ', ')"; $removed++
  }
  if ($bar.File -eq 'deleted') { Write-Host '    deleted ~/.claude/statusbar.py (retired: the better-tui mod draws the bar)'; $removed++ }
  if ($bar.Overflow) { Write-Host '    deleted ~/.claude/statusbar-overflow (retired with statusbar.py)'; $removed++ }
  if ($bar.KeptFor) { Write-Color "    kept ~/.claude/statusbar.py: another app's status line still runs it: $($bar.KeptFor)" 228; $removed++ }
  # A delete Windows refused (#333: a session still running the old bar holds the file) warns and the run goes on.
  foreach ($f in $bar.Failed) { Write-Color "    warning: could not delete $($f.Path) (the next install deletes it): $($f.Error)" 228; $removed++ }
  # Another app's status line, kept by the merge and here (#209): named, as the mod's bar steps aside while it prints.
  $barNote = Get-StatusLineNote $cur
  if ($barNote) { Write-Color "    $barNote" 228 }
  $gone = @()
  foreach ($f in 'statusline.py', 'themes\readable.json') {
    $p = Join-Path $claudeDir $f
    if (Test-Path $p) { Remove-Item $p -Force; $gone += "~/.claude/$($f -replace '\\', '/')" }
  }
  foreach ($f in Get-ChildItem (Join-Path $claudeDir '__pycache__') -Filter 'statusline*.pyc' -ErrorAction SilentlyContinue) {
    Remove-Item $f.FullName -Force; $gone += "~/.claude/__pycache__/$($f.Name)"
  }
  if ($gone.Count -gt 0) { Write-Host "    deleted: $($gone -join ', ')"; $removed++ }
  if (Test-Path $kbPath) {
    $kb = Read-Utf8 $kbPath | ConvertFrom-Json
    $done = Remove-VisualKeybinding $kb
    if ($done.Count -gt 0) {
      Write-Utf8NoBom $kbPath (($kb | ConvertTo-Json -Depth 10) + "`n")
      Write-Host "    removed from keybindings.json: $($done -join ', ')"; $removed++
      if ($syncKeys) {   # step 4b synced first; the cleaned file is now the newer one, so OneDrive's copy gets it
        try {
          $kbSync = Sync-Keybindings $kbPath $syncKeys $backup
          $l = Get-KeybindingsSyncLine $kbSync $kbPath $syncKeys $backup
          if ($l.Color -eq 0) { Write-Host $l.Text } else { Write-Color $l.Text $l.Color }
        } catch { Write-Color "    keybindings.json: $($_.Exception.Message)" 203 }
      }
    }
  }
  foreach ($wt in $wtSettings) {
    Backup-TerminalSettings $wt
    $r = Remove-TerminalScheme $wt 'Readable'
    if ($r.Scheme -or $r.Keys -gt 0) {
      $what = @(); if ($r.Scheme) { $what += 'the Readable scheme' }; if ($r.Keys -gt 0) { $what += "$($r.Keys) colorScheme setting(s)" }
      Write-Host "    removed $($what -join ' and ') from $wt"; $removed++
    }
  }
  if ($removed -eq 0) { Write-Color '    nothing to remove' 244 }

  $ranWith = @()
  if ($KeepFont) { $ranWith += '-KeepFont' }
  # -KeepScheme is no longer recorded (#324: no scheme is set); a record of it from an earlier run goes on this one.
  if ($SkipFont) { $ranWith += '-SkipFont' }
  Set-StateRepo (Join-Path $claudeDir 'claude-setup-state.json') $repo $ranWith

  # 6. Nerd Font. Best effort: a failure here warns and never fails the install.
  if (-not $SkipFont) {
    Write-Step 'Nerd Font'
    $weInstalled = $false
    if (@(Get-NerdFontFiles).Count -gt 0) {
      Write-Color '    a Nerd Font is already installed' 244
    } elseif (Get-Command winget -ErrorAction SilentlyContinue) {
      $savedEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
      & winget install --id $nerdFontId -e --silent --accept-package-agreements --accept-source-agreements 2>&1 | Out-Null
      $ErrorActionPreference = $savedEap
      $weInstalled = @(Get-NerdFontFiles).Count -gt 0
      if ($weInstalled) { Write-Host "    installed $(Get-PrimaryFace $nerdFontFace)" } else { Write-Color "    winget could not install $nerdFontId; install a Nerd Font by hand (https://www.nerdfonts.com)" 228 }
    } else {
      Write-Color '    winget not found; install a Nerd Font by hand (https://www.nerdfonts.com)' 228
    }
    # Point Windows Terminal's default font at terminal/profile.json's (face and cellHeight) whenever it differs, but only
    # when this run installed the face or the machine has JetBrainsMono; -KeepFont keeps the machine's own.
    $haveFace = $weInstalled -or (@(Get-FaceFiles $nerdFontFace).Count -gt 0)
    if ($KeepFont) {
      Write-Color '    -KeepFont: the Windows Terminal font stays as it is' 244
    } elseif ($haveFace) {
      foreach ($wt in $wtSettings) {
        Backup-TerminalSettings $wt
        $r = Set-TerminalFont $wt $nerdFontFace ([string]$terminalLook.font.cellHeight)
        $msg = switch ($r.Result) { 'set' { "font set in $wt ($($r.Changed -join ', '))" } 'already set' { "font already set in $wt" } default { "no defaults block in $wt; set the font by hand" } }
        Write-Host "    $msg"
      }
      if (@($wtSettings).Count -eq 0) { Write-Color '    Windows Terminal not found; set the terminal font to a Nerd Font by hand' 228 }
    }
  }

  # 7. The mod settings earlier installs wrote and the mod no longer needs (#337): the retired themes
  # (Get-RetiredThemes: the mod's old plugin themes and the older custom:clear) become Claude Code's dark and light; the
  # retired SESSION_CARDS_NO_NERD_FONT
  # leaves the env, and the retired user-level clear copy goes, after a backup (Clear-RetiredModSettings); on full
  # installs only, after the merge, which keeps the PC's theme and env keys. Any other theme stays. The theme replaced
  # is recorded in the state file. A failure is the theme row's.
  Write-Step 'Retired mod settings'
  try {
    $retired = Clear-RetiredModSettings $settingsPath $stateFile $claudeDir $backup
    if ($retired.Theme) { Write-Host "    theme $($retired.Replaced) -> $($retired.Theme) (retired; the replaced value is recorded as replacedTheme in $stateFile)" }
    if ($retired.NoNerdFont) { Write-Host '    removed SESSION_CARDS_NO_NERD_FONT from the settings env (retired: the mod recognises a Nerd Font itself)' }
    if ($retired.Removed) { Write-Host "    deleted ~/.claude/themes/clear.json (retired; a copy is in $backup\themes)" }
    if (-not ($retired.Theme -or $retired.NoNerdFont -or $retired.Removed)) { Write-Color '    nothing to clear' 244 }
  } catch { Write-Color "    retired settings: $($_.Exception.Message)" 203 }
  # No colour scheme is set any more (#324): the better-tui mod works out its colours from the terminal background,
  # so every Windows Terminal profile keeps its own scheme, a light one included.

  # 8. Start folder (independent of the font): Windows Terminal's default, the profile block in both the PowerShell 7
  # and the Windows PowerShell 5.1 profile, and RemoteSigned for 5.1 so that profile can load.
  Write-Step 'Terminal start folder'
  foreach ($wt in $wtSettings) {
    Backup-TerminalSettings $wt
    $r = Set-TerminalStartDir $wt 'C:\dev'
    $msg = switch ($r) { 'set' { "start folder set to C:\dev in $wt" } 'kept' { "a start folder is already set in $wt; left as is" } default { "no defaults block in $wt; set the start folder by hand" } }
    Write-Host "    $msg"
  }
  foreach ($profilePath in Get-PowerShellProfiles) {
    $exists = Test-Path $profilePath
    $old = if ($exists) { Read-Utf8 $profilePath } else { '' }
    # Read-Utf8 drops the BOM; keep it when the file had one. Windows PowerShell 5.1 reads a BOM-less .ps1 in the ANSI
    # code page, so its profile is always written with a BOM.
    $hadBom = $false
    if ($exists) { $head = [IO.File]::ReadAllBytes($profilePath); $hadBom = ($head.Length -ge 3 -and $head[0] -eq 0xEF -and $head[1] -eq 0xBB -and $head[2] -eq 0xBF) }
    if ($exists) { Copy-Item $profilePath (Join-Path $backup ((Split-Path (Split-Path $profilePath) -Leaf) + '.' + (Split-Path $profilePath -Leaf))) -Force }
    $new = Set-ProfileBlock $old 'if ((Get-Location).Path -eq "$env:SystemRoot\System32") { Set-Location C:\dev }'
    if ($new -ne $old) {
      New-Item -ItemType Directory -Force (Split-Path $profilePath) | Out-Null
      if ($hadBom -or (Split-Path (Split-Path $profilePath) -Leaf) -eq 'WindowsPowerShell') { [IO.File]::WriteAllText($profilePath, $new, [Text.UTF8Encoding]::new($true)) }
      else { Write-Utf8NoBom $profilePath $new }
    }
    $label = if ((Split-Path (Split-Path $profilePath) -Leaf) -eq 'WindowsPowerShell') { 'Windows PowerShell profile' } else { 'PowerShell 7 profile' }
    Write-Host "    ${label}: $profilePath"
  }
  $policyReg = 'HKCU:\Software\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell'
  $oldPolicy = [string](Get-ItemProperty -Path $policyReg -Name ExecutionPolicy -ErrorAction SilentlyContinue).ExecutionPolicy
  $r = Set-WindowsPowerShellPolicy
  if ($r -like 'pinned by *') { Write-Color "    Windows PowerShell execution policy is $r; scripts stay blocked until that policy changes" 228 }
  elseif ($r -eq 'set') { Write-Host "    Windows PowerShell execution policy set to RemoteSigned for this user (was: $(if ($oldPolicy) { $oldPolicy } else { 'not set' }))" }
  else { Write-Host '    Windows PowerShell execution policy is already RemoteSigned or looser' }

  # 9. PowerShell 7 (winget; best effort, like the Nerd Font: a failure here warns and never fails the install), then
  # Windows Terminal opens it by default, and a Git Bash profile is added next to the others.
  Write-Step 'PowerShell 7'
  $ps7Installed = Test-Pwsh
  if ($ps7Installed) {
    Write-Color '    PowerShell 7 is already installed' 244
  } elseif (Get-Command winget -ErrorAction SilentlyContinue) {
    $savedEap = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    & winget install --id Microsoft.PowerShell -e --silent --accept-package-agreements --accept-source-agreements 2>&1 | Out-Null
    $ErrorActionPreference = $savedEap
    # winget put it on the PATH in the registry; this process still has the old one
    Update-ProcessPath
    $ps7Installed = Test-Pwsh
    if ($ps7Installed) { Write-Host '    installed PowerShell 7' } else { Write-Color '    winget could not install Microsoft.PowerShell; install PowerShell 7 by hand (https://aka.ms/powershell)' 228 }
  } else {
    Write-Color '    winget not found; install PowerShell 7 by hand (https://aka.ms/powershell)' 228
  }

  Write-Step 'Terminal profiles'
  $wtBash = Get-GitBash
  $haveGitBash = ($wtBash -ne 'bash') -and (Test-Path $wtBash)
  foreach ($wt in $wtSettings) {
    Backup-TerminalSettings $wt
    $r = Set-TerminalDefaultProfile $wt $ps7Guid $ps7Installed
    $msg = switch ($r) {
      'set' { "PowerShell 7 is now the default profile in $wt" }
      'already set' { "PowerShell 7 is already the default profile in $wt" }
      default { "PowerShell 7 is not installed and not in $wt; the default profile stays as it is" }
    }
    Write-Host "    $msg"
    if ($haveGitBash) {
      $r = Add-GitBashProfile $wt $wtBash (Get-GitRoot $wtBash)
      $msg = switch ($r) {
        'added' { "Git Bash profile added to $wt" }
        'present' { "a Git Bash profile is already in $wt" }
        default { "no profiles list in $wt; add Git Bash by hand" }
      }
      Write-Host "    $msg"
    }
  }
  if (@($wtSettings).Count -eq 0) { Write-Color '    Windows Terminal not found; set PowerShell 7 as the default profile and add Git Bash by hand' 228 }
  elseif (-not $haveGitBash) { Write-Color '    Git Bash not found; no Git Bash profile added' 228 }

  # 10. VS Code's integrated terminal (stable, and Insiders when it is installed): the Nerd Font and a contrast ratio of 1
  # from terminal/vscode.json (the mod's colours shown as it draws them); -KeepFont / -SkipFont keep the font. No colours
  # since #324: the ones earlier installs set (terminal/vscode-retired.json) are taken back while they still hold them,
  # so the terminal follows VS Code's own theme, a light one included.
  Write-Step 'VS Code terminal'
  $vsWant = Read-Utf8 (Join-Path $repo 'terminal\vscode.json') | ConvertFrom-Json
  $vsRetired = Read-Utf8 (Join-Path $repo 'terminal\vscode-retired.json') | ConvertFrom-Json
  foreach ($vs in @(@('Code', 'Microsoft VS Code', 'Code.exe', 'code'), @('Code - Insiders', 'Microsoft VS Code Insiders', 'Code - Insiders.exe', 'code-insiders'))) {
    $vsInstalled = Test-VsCode $vs[1] $vs[2] $vs[3]
    if ($vs[0] -ne 'Code' -and -not $vsInstalled) { continue }
    $vsPath = Join-Path $env:APPDATA "$($vs[0])\User\settings.json"
    try {
      if (Test-Path $vsPath) { Copy-Item $vsPath (Join-Path $backup ('vscode-' + ($vs[0] -replace ' ', '') + '-settings.json')) -Force }
      $r = Set-VsCodeTerminal $vsPath $vsWant $vsRetired $vsInstalled ([bool]($KeepFont -or $SkipFont))
      $msg = switch ($r.Result) {
        'set' { "terminal settings changed in $vsPath ($($r.Changed -join ', '))" }
        'already set' { "terminal settings already set in $vsPath" }
        default { "$($vs[0]) is not installed and has no $vsPath; nothing written" }
      }
      Write-Host "    $msg"
    } catch {
      Write-Color "    could not update ${vsPath}: $($_.Exception.Message)" 228
    }
  }

  # 10b. The lint tools the builders' check hooks run on every edit: ruff (winget, when missing) and the repo's pinned
  # Biome (`npm ci`, when node_modules does not hold it: this clone's own, or a worktree's main checkout's, as the edit
  # check finds it). The ruff and Biome rows below fail when either is still missing.
  Write-Step 'Lint tools (ruff, Biome)'
  try {
    $ruffNow = Install-Ruff $ruffCli $wingetCli { Update-ProcessPath } -elevated $runElevated
  } catch {
    $ruffNow = [pscustomobject]@{ Action = 'failed'; Version = ''; Error = $_.Exception.Message }
  }
  if ($ruffNow.Action -eq 'installed') { Write-Host "    installed ruff $($ruffNow.Version)" }
  elseif ($ruffNow.Action -eq 'refused') { Write-Color "    $($ruffNow.Error)" 203 }
  elseif ($ruffNow.Action -eq 'failed') { Write-Color "    $($ruffNow.Error); install it by hand: winget install --id astral-sh.ruff -e" 203 }
  else { Write-Color "    ruff $($ruffNow.Version) is already installed" 244 }
  if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    Write-Color '    npm not found on PATH; install Node (winget install OpenJS.NodeJS), then run this script again' 203
  } else {
    try {
      $biomeNow = Install-Biome $repo $biomeCli $npmCli
    } catch {
      $biomeNow = [pscustomobject]@{ Action = 'failed'; Error = $_.Exception.Message }
    }
    if ($biomeNow.Action -eq 'installed') { Write-Host "    installed Biome $($biomeNow.Want) into $($biomeNow.Dir)\node_modules (npm ci)" }
    elseif ($biomeNow.Action -eq 'failed') { Write-Color "    $($biomeNow.Error)" 203 }
    else { Write-Color "    Biome $($biomeNow.Have) is already installed" 244 }
  }

  # 10b, continued. The designer's local tools (#198), each when missing: Python 3.13 for this user, kept off PATH (winget), rembg
  # under it (pip; its model comes with the first run), and Playwright with Chromium in $designerTools (npm, npx). Their
  # rows below fail while one is still missing.
  Write-Step 'Designer tools (Python 3.13, rembg, Playwright)'
  try {
    $py313Now = Install-Py313 $pyCli $wingetCli { Update-ProcessPath }
  } catch { $py313Now = [pscustomobject]@{ Action = 'failed'; Version = ''; Error = $_.Exception.Message } }
  if ($py313Now.Action -eq 'installed') { Write-Host "    installed Python $($py313Now.Version) (py -3.13)" }
  elseif ($py313Now.Action -eq 'failed') { Write-Color "    $($py313Now.Error)" 203 }
  else { Write-Color "    Python $($py313Now.Version) is already installed (py -3.13)" 244 }
  try { $rembgNow = Install-Rembg $pyCli } catch { $rembgNow = [pscustomobject]@{ Action = 'failed'; Version = ''; Error = $_.Exception.Message } }
  if ($rembgNow.Action -eq 'installed') { Write-Host "    installed rembg $($rembgNow.Version) under py -3.13" }
  elseif ($rembgNow.Action -eq 'failed') { Write-Color "    $($rembgNow.Error)" 203 }
  else { Write-Color "    rembg $($rembgNow.Version) is already installed" 244 }
  if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    Write-Color '    npm not found on PATH; install Node (winget install OpenJS.NodeJS), then run this script again' 203
  } else {
    try { $pwNow = Install-Playwright $designerTools $npmCli $npxCli $nodeCli } catch { $pwNow = [pscustomobject]@{ Action = 'failed'; Error = $_.Exception.Message } }
    if ($pwNow.Action -eq 'installed') { Write-Host "    installed Playwright $($pwNow.Version) and Chromium in $designerTools" }
    elseif ($pwNow.Action -eq 'failed') { Write-Color "    $($pwNow.Error)" 203 }
    else { Write-Color "    Playwright $($pwNow.Version) and Chromium are already installed" 244 }
  }

  # 10b, continued. The designer's command-line tools (#197): each missing one is installed (winget, npm, or vtracer's
  # release zip) and a present one is left as it is, but for ImageMagick 7, which winget upgrades in place. ImageMagick
  # and Inkscape have only a machine installer, so Windows asks for permission (UAC), as for PowerShell 7. Their rows
  # below fail while one is still missing. Photoshop is the user's own: never installed here. winget refuses resvg and
  # pastel, which install only for the user, from an elevated terminal: the red line says why, and the row fails.
  Write-Step 'Designer tools (resvg, ImageMagick, Inkscape, pastel, svgo, vtracer)'
  foreach ($tool in $designerCliTools) {
    $toolThere = Find-DesignerTool $tool $designerWhich
    if ($tool.Scope -eq 'machine' -and -not $toolThere) {
      Write-Color "    $($tool.Name) installs for every user: accept the Windows permission prompt" 228
    } elseif ($tool.Scope -eq 'machine' -and $tool.Upgrade) {
      Write-Color "    $($tool.Name) upgrades for every user when winget has a newer version: accept the Windows permission prompt if one shows" 228
    }
    try {
      $toolNow = Install-DesignerTool $tool $designerWhich $wingetCli $npmCli $designerDownload { param([string]$dir) [void](Add-UserPathEntry $dir) } { Update-ProcessPath } -elevated $runElevated
    } catch {
      $toolNow = [pscustomobject]@{ Name = $tool.Name; Action = 'failed'; Path = ''; Error = $_.Exception.Message }
    }
    if ($toolNow.Action -eq 'installed') { Write-Host "    installed $($tool.Name): $($toolNow.Path)" }
    elseif ($toolNow.Action -eq 'upgraded') { Write-Host "    upgraded $($tool.Name): $($toolNow.Path)" }
    elseif ($toolNow.Action -eq 'kept') { Write-Color "    $($toolNow.Error)" 228 }
    elseif ($toolNow.Action -eq 'refused') { Write-Color "    $($toolNow.Error)" 203 }
    elseif ($toolNow.Action -eq 'failed') { Write-Color "    $($toolNow.Error)" 203 }
    elseif ($toolNow.Note) { Write-Color "    $($tool.Name) is already installed ($($toolNow.Note)): $($toolNow.Path)" 244 }
    else { Write-Color "    $($tool.Name) is already installed: $($toolNow.Path)" 244 }
  }

  # 10c. Matt Pocock's plugin (spec #285), on every run: installed and turned on at user scope (C28), then, once a fresh
  # read shows it on there with no error, each install of it at project scope uninstalled in its clone, whose tracked
  # .claude/settings.json gets its bytes back (C25), or in its folder made again when that is gone (a removed worktree,
  # #370); until then those installs stay, the PC's only copy that loads. After the clean slate (step 2), which writes
  # settings.json fresh once per PC, and after every settings.json write above: adding the marketplace declares it in
  # ~/.claude/settings.json. The CLI runs in ~/.claude/plugins, no clone. The row below fails while it is not on at user
  # scope with no error, and each failure prints in red here; the ones the row cannot show (RunFailures: a failed
  # uninstall, a folder made for one and left) fail the run.
  Write-Step "Matt Pocock's plugin ($mattPlugin)"
  try {
    $mattNow = Install-UserPlugin $mattPlugin $mattMarketplace $mattMarketplaceSource $knownMarketplaces $settingsPath (Join-Path $claudeDir 'plugins')
  } catch {
    $mattNow = [pscustomobject]@{ Done = @(); Failures = @("Matt Pocock's plugin: $($_.Exception.Message)"); RunFailures = @(); Gone = @() }
  }
  foreach ($d in @($mattNow.Done)) { Write-Host "    $d" }
  foreach ($f in @($mattNow.Failures)) { Write-Color "    $f" 203 }
  $failures += @($mattNow.RunFailures)   # the row reads user scope alone
  foreach ($g in @($mattNow.Gone)) { Write-Color "    an install at project scope from $g, which is gone: its record stays and loads nothing" 244 }
  if (-not @($mattNow.Done).Count -and -not @($mattNow.Failures).Count) { Write-Color '    installed and on at user scope' 244 }

  # 10d. The designer plugins (#201), on every run: after the clean slate (step 2), which uninstalls every user plugin,
  # removes every marketplace but claude-plugins-official and writes settings.json fresh once per PC, and after every
  # settings.json write above. logo-design from its checkout at the pin and frontend-design, each installed and off at
  # user scope; the designer settings file turns them on. A failure is the `Designer plugins` row's.
  Write-Step 'Designer plugins (logo-design, frontend-design)'
  try {
    $designerPlugins = Install-DesignerPlugins @(Get-DesignerPlugins) $designerPin $knownMarketplaces $settingsPath
  } catch {
    $designerPlugins = [pscustomobject]@{ Done = @(); Failures = @("designer plugins: $($_.Exception.Message)") }
  }
  foreach ($d in @($designerPlugins.Done)) { Write-Host "    $d" }
  foreach ($f in @($designerPlugins.Failures)) { Write-Color "    $f" 203 }
  if (-not @($designerPlugins.Done).Count -and -not @($designerPlugins.Failures).Count) { Write-Color "    installed and off at user scope; $($designerPin.Marketplace) at $($designerPin.Commit.Substring(0, 7))" 244 }

  # 10e. The mod (#336, spec #334), on every run, as any user gets it: installed at user scope from this repo's
  # marketplace on GitHub when it is missing, else updated, and turned on there (Install-UserPlugin -Update). After the
  # clean slate (step 2), which uninstalls it and removes its marketplace once per PC, and after every settings.json
  # write above. The CLI runs in ~/.claude/plugins, no clone. Its project-scope installs go as Matt Pocock's do in 10c,
  # a gone folder's too (#370, kept for the mod by the owner's decision of 2026-12-17). The row below fails while it is
  # not on at user scope with no error; a failed update, which leaves the installed copy on, fails the run, as do 10c's
  # RunFailures.
  Write-Step "The mod ($tuiPlugin)"
  try {
    $tuiNow = Install-UserPlugin $tuiPlugin $tuiMarketplace $tuiMarketplaceSource $knownMarketplaces $settingsPath (Join-Path $claudeDir 'plugins') -Update
  } catch {
    $tuiNow = [pscustomobject]@{ Done = @(); Failures = @("${tuiPlugin}: $($_.Exception.Message)"); RunFailures = @(); Gone = @() }
  }
  foreach ($d in @($tuiNow.Done)) { Write-Host "    $d" }
  foreach ($f in @($tuiNow.Failures)) { Write-Color "    $f" 203 }
  $failures += @($tuiNow.RunFailures)   # the row reads user scope alone
  foreach ($g in @($tuiNow.Gone)) { Write-Color "    an install at project scope from $g, which is gone: its record stays and loads nothing" 244 }
}

# 11. Verify (help step 11). No status bar check since #324: the better-tui mod draws the bar, and its own tests
# (claude plugin test) prove it. Before the first install there is no settings.json: the checks then read an empty one,
# and its row below fails. The mod is a plugin installed from its marketplace since #336: its row is beside Matt
# Pocock's.
$ErrorActionPreference = 'Continue'
$settingsRead = Read-InstalledSettings $settingsPath
$installed = $settingsRead.Settings
$claudeVersionText = (& claude --version 2>&1 | Out-String).Trim()

# What shapes the screen and the session, checked against what the repo asks for (terminal/profile.json, settings.json,
# global/CLAUDE.md, the wiki's remote) and the minimum tool versions. A FAIL fails the install with the row named; -KeepFont (and -SkipFont for the
# font rows) turn the rows they cover into `kept`.
Write-Step 'Same experience'
$sameRows = @()
function Add-SameRow([string]$name, [string]$expected, [string]$actual, [bool]$ok, [bool]$kept = $false) {
  $status = if ($kept) { 'kept' } elseif ($ok) { 'ok' } else { 'FAIL' }
  $script:sameRows += [pscustomobject]@{ Name = $name; Expected = $expected; Actual = $actual; Status = $status }
}
$fontKept = [bool]($KeepFont -or $SkipFont)
$nerdFile = @(Get-FaceFiles $nerdFontFace | Select-Object -First 1)
Add-SameRow 'Nerd Font file' 'JetBrainsMono*Nerd*Font*' $(if ($nerdFile.Count) { $nerdFile[0].Name } else { 'none' }) ($nerdFile.Count -gt 0) ([bool]$SkipFont)
$wtLook = if (@($wtSettings).Count -gt 0) { Read-TerminalLook @($wtSettings)[0] } else { $null }
$wantHeight = [string]$terminalLook.font.cellHeight
$faceActual = if (-not $wtLook) { 'no Windows Terminal settings' } elseif ($wtLook.ProfileFace) { "$($wtLook.Face); default profile sets $($wtLook.ProfileFace)" } else { "$($wtLook.Face)" }
$heightActual = if (-not $wtLook) { 'no Windows Terminal settings' } elseif ($wtLook.ProfileCellHeight) { "$($wtLook.CellHeight); default profile sets $($wtLook.ProfileCellHeight)" } else { "$($wtLook.CellHeight)" }
Add-SameRow 'Terminal font face' "$nerdFontFace, none on the default profile" $faceActual ([bool]($wtLook -and $wtLook.Face -eq $nerdFontFace -and -not $wtLook.ProfileFace)) $fontKept
Add-SameRow 'Terminal cellHeight' "$wantHeight, none on the default profile" $heightActual ([bool]($wtLook -and $wtLook.CellHeight -eq $wantHeight -and -not $wtLook.ProfileCellHeight)) $fontKept
Add-SameRow 'Claude Code settings' '~/.claude/settings.json, a JSON object' $settingsRead.State ($settingsRead.State -eq 'ok')
try { $themeRow = Get-ThemeRow $installed $claudeDir } catch { $themeRow = [pscustomobject]@{ Expected = 'a built-in, plugin or existing custom theme, or unset'; Actual = "unreadable: $($_.Exception.Message)"; Ok = $false } }
Add-SameRow 'Claude Code theme' $themeRow.Expected $themeRow.Actual $themeRow.Ok
$slRow = Get-StatusLineRow $installed
Add-SameRow 'Status line command' $slRow.Expected $slRow.Actual $slRow.Ok $slRow.Kept
$windowRow = Get-AutoCompactRow $installed $template ([string]$env:CLAUDE_CODE_AUTO_COMPACT_WINDOW)
Add-SameRow 'Auto-compact window' $windowRow.Expected $windowRow.Actual $windowRow.Ok
$claudeCmd = Get-Command claude -ErrorAction SilentlyContinue | Select-Object -First 1
$claudePath = if ($claudeCmd) { [string]$claudeCmd.Source } else { '' }
$claudeVersionRow = Get-ClaudeVersionRow $claudeVersionText $claudePath $HOME '2.1.308'
Add-SameRow 'Claude Code version' $claudeVersionRow.Expected $claudeVersionRow.Actual $claudeVersionRow.Ok
$pythonRow = Get-PythonVersionRow (& python --version 2>&1 | Out-String)
Add-SameRow 'Python version' $pythonRow.Expected $pythonRow.Actual $pythonRow.Ok
$gitBash = Get-GitBash
Add-SameRow 'Git Bash' 'bash.exe found' $(if (Test-Path $gitBash) { $gitBash } else { 'not found' }) (Test-Path $gitBash)
$overridesRow = Get-OverridesRow $(if ($wtLook) { [string[]]@($wtLook.Overrides) } else { [string[]]@() }) $fontKept
Add-SameRow 'Terminal profile overrides' 'no font face or cellHeight on a profile' $(if (-not $wtLook) { 'no Windows Terminal settings' } else { $overridesRow.Actual }) ([bool]($wtLook -and $overridesRow.Ok)) ([bool]($(if ($wtLook) { $overridesRow.Kept } else { $fontKept })))
$defActual = if (-not $wtLook) { 'no Windows Terminal settings' } elseif ($wtLook.DefaultName) { $wtLook.DefaultName } elseif ($wtLook.DefaultGuid) { $wtLook.DefaultGuid } else { 'not set' }
Add-SameRow 'Terminal default profile' 'PowerShell 7' $defActual ([bool]($wtLook -and $wtLook.DefaultGuid -eq $ps7Guid))
$gbActual = 'no Windows Terminal settings'
if ($wtLook) {
  $gbResult = Add-GitBashProfile @($wtSettings)[0] $gitBash $(if (Test-Path $gitBash) { Get-GitRoot $gitBash } else { '' }) -DryRun
  $gbActual = if ($gbResult -eq 'present') { 'present' } elseif ($gbResult -eq 'added') { 'missing' } else { 'no profiles list' }
}
Add-SameRow 'Git Bash profile' 'present' $gbActual ($gbActual -eq 'present')
$pwshCmd = Get-Command pwsh -ErrorAction SilentlyContinue | Select-Object -First 1
$pwshPath = if ($pwshCmd) { [string]$pwshCmd.Source } elseif (Test-Path "$env:ProgramFiles\PowerShell\7\pwsh.exe") { "$env:ProgramFiles\PowerShell\7\pwsh.exe" } else { '' }
Add-SameRow 'PowerShell 7' 'pwsh found' $(if ($pwshPath) { $pwshPath } else { 'not found' }) (Test-Pwsh)
$polReg = 'HKCU:\Software\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell'
$polNow = [string](Get-ItemProperty -Path $polReg -Name ExecutionPolicy -ErrorAction SilentlyContinue).ExecutionPolicy
$polResult = Set-WindowsPowerShellPolicy -DryRun
$polActual = if ($polResult -like 'pinned by *') { $polResult } elseif ($polResult -eq 'set') { $(if ($polNow) { $polNow } else { 'not set' }) } elseif ($polNow) { $polNow } else { 'pinned loose by policy' }
Add-SameRow 'Windows PowerShell policy' 'RemoteSigned or looser' $polActual ($polResult -eq 'already set')
$profMissing = @()
foreach ($pp in (Get-PowerShellProfiles)) {
  $hasBlock = $false
  if (Test-Path $pp) { $pt = Read-Utf8 $pp; $hasBlock = $pt.Contains($profileStart) -and $pt.Contains($profileEnd) }
  if (-not $hasBlock) { $profMissing += $pp }
}
Add-SameRow 'PowerShell profiles' 'block in both' $(if ($profMissing.Count) { 'missing in ' + ($profMissing -join '; ') } else { 'block in both' }) ($profMissing.Count -eq 0)
$vsRowWant = Read-Utf8 (Join-Path $repo 'terminal\vscode.json') | ConvertFrom-Json
$vsRowRetired = Read-Utf8 (Join-Path $repo 'terminal\vscode-retired.json') | ConvertFrom-Json
$vsRowInstalled = Test-VsCode 'Microsoft VS Code' 'Code.exe' 'code'
$vsRowPath = Join-Path $env:APPDATA 'Code\User\settings.json'
$vsStatusKept = $false; $vsOk = $false
try {
  $vsRow = Set-VsCodeTerminal $vsRowPath $vsRowWant $vsRowRetired $vsRowInstalled $fontKept -DryRun
  if ($vsRow.Result -eq 'no VS Code') { $vsActual = 'no VS Code'; $vsStatusKept = $true }
  elseif ($vsRow.Result -eq 'already set') { $vsActual = 'set'; $vsOk = $true }
  else { $vsActual = @($vsRow.Changed) -join '; ' }
} catch { $vsActual = $_.Exception.Message }
Add-SameRow 'VS Code terminal' 'set' $vsActual $vsOk $vsStatusKept
try { $rulesState = Get-GlobalRulesState $rulesSource $rulesPath } catch { $rulesState = "unreadable: $($_.Exception.Message)" }
Add-SameRow 'Global rules file' 'same as global/CLAUDE.md' $(if ($rulesState -eq 'no source') { "no $rulesSource" } else { $rulesState }) ($rulesState -eq 'same')
try { $workflowsRow = Get-WorkflowsRow @(Get-WorkflowsState $workflowsSource $workflowsDir) } catch { $workflowsRow = [pscustomobject]@{ Actual = "unreadable: $($_.Exception.Message)"; Ok = $false } }
Add-SameRow 'Saved workflows' 'each workflows/*.js the same in ~/.claude/workflows' $workflowsRow.Actual $workflowsRow.Ok
try { $wiki = Get-WikiState $wikiDir $wikiGit } catch { $wiki = [pscustomobject]@{ State = 'error'; Detail = $_.Exception.Message } }
$wikiRow = Get-WikiRow $wiki $wikiLocalWork ([bool]$Check)
Add-SameRow 'agent-wiki' "clean clone in $wikiDir" $wikiRow.Actual $wikiRow.Ok $wikiRow.Kept
# Without an identity a builder's commit here, and the lead's in the wiki, fail with "Author identity unknown" (#89,
# #105); a full run sets this clone's from gh, then copies it to the wiki.
try { $repoIdRow = Get-CommitIdentityRow $repo { & git @args } (Get-RepoIdentityFix $repo) } catch { $repoIdRow = [pscustomobject]@{ Actual = "unreadable: $($_.Exception.Message)"; Ok = $false } }
Add-SameRow 'Repo commit identity' 'user.name and user.email set' $repoIdRow.Actual $repoIdRow.Ok
try { $wikiIdRow = Get-CommitIdentityRow $wikiDir $wikiGit } catch { $wikiIdRow = [pscustomobject]@{ Actual = "unreadable: $($_.Exception.Message)"; Ok = $false } }
Add-SameRow 'Wiki commit identity' 'user.name and user.email set' $wikiIdRow.Actual $wikiIdRow.Ok
# The pre-merge gate hook a project adds ends in `; exit 0`, so a missing gate.py lets every merge through unnoticed.
$gate = Join-Path $claudeDir 'skills\pre-merge-review\gate.py'
$gateOk = Test-Path -LiteralPath $gate -PathType Leaf
Add-SameRow 'Pre-merge gate' '~/.claude/skills/pre-merge-review/gate.py' $(if ($gateOk) { 'present' } else { 'missing' }) $gateOk
# A retired skill's folder left on the PC loads as an active skill, since its override left the template (#199).
try { $sameRows += (Remove-RetiredSkills $retiredSkills (Join-Path $claudeDir 'skills') $backup -DryRun).Row } catch { Add-SameRow 'Retired skills' "none of $($retiredSkills -join ', ') in ~/.claude/skills" "unreadable: $($_.Exception.Message)" $false }
# A retired agent file left on the PC loads in every session (#292).
try { $sameRows += (Remove-RetiredAgents $retiredAgents $agentsDir $backup -DryRun).Row } catch { Add-SameRow 'Retired agents' "none of $($retiredAgents -join ', ') in ~/.claude/agents" "unreadable: $($_.Exception.Message)" $false }
# The plugin copies the launchers load (#292): each the same files as plugins/<name> on this clone's main branch.
foreach ($p in $pluginCopies) {
  try { $sameRows += Get-PluginCopyRow $p.Label $repo $p.Path $p.Dest $pluginGit } catch { Add-SameRow "$($p.Label) copy" "the same files as $($p.Path) on main, in $($p.Dest)" "unreadable: $($_.Exception.Message)" $false }
}
# The builders' check hooks lint with these two; without them every edit's check fails.
$ruffVersion = Get-RuffVersion $ruffCli
Add-SameRow 'ruff' 'ruff found' $(if ($ruffVersion) { "ruff $ruffVersion" } else { 'not found' }) ([bool]$ruffVersion)
# Biome is read where the edit check finds it, so a worktree's row reads (and names) its main checkout's node_modules.
try { $biome = Get-BiomeState $repo $biomeCli } catch { $biome = [pscustomobject]@{ State = "unreadable: $($_.Exception.Message)"; Want = ''; Have = ''; Dir = (Get-BiomeDir $repo) } }
Add-SameRow 'Biome' "@biomejs/biome $($biome.Want) in $($biome.Dir)\node_modules" $(if ($biome.State -eq 'ok' -or $biome.State -eq 'differs') { "$($biome.Have)" } else { $biome.State }) ($biome.State -eq 'ok')
# The designer's local tools (#198): Python 3.13 (py -3.13), rembg under it, and Playwright with Chromium.
$sameRows += Get-DesignerToolRows $pyCli $designerTools $nodeCli
# The designer's command-line tools (#197), found as the install step finds them, and the newest Photoshop ProgID from
# both hives' classes (PowerShell 7 has no HKCR: drive). Reads only.
foreach ($tool in $designerCliTools) {
  try { $sameRows += Get-DesignerToolRow $tool (Find-DesignerTool $tool $designerWhich) } catch { Add-SameRow $tool.Name "$($tool.Command) found" "unreadable: $($_.Exception.Message)" $false }
}
try {
  $psClasses = @()
  foreach ($hive in @([Microsoft.Win32.Registry]::LocalMachine, [Microsoft.Win32.Registry]::CurrentUser)) {
    $classesKey = $hive.OpenSubKey('Software\Classes')
    if ($classesKey) { try { $psClasses += @($classesKey.GetSubKeyNames() | Where-Object { $_ -like 'Photoshop.Application*' }) } finally { $classesKey.Close() } }
  }
  # A ProgID's LocalServer32 command, as PsCom.ps1 finds it: <ProgID>\CLSID's default value in either hive's classes,
  # then CLSID\<clsid> or WOW6432Node\CLSID\<clsid> in either hive. A missing key gives nothing; each key opened is closed.
  $psServerOf = {
    param([string]$progId)
    $hives = @([Microsoft.Win32.Registry]::LocalMachine, [Microsoft.Win32.Registry]::CurrentUser)
    $clsid = ''
    foreach ($hive in $hives) {
      $k = $hive.OpenSubKey("Software\Classes\$progId\CLSID")
      if ($k) { try { $clsid = [string]$k.GetValue('') } finally { $k.Close() } }
      if ($clsid) { break }
    }
    if (-not $clsid) { return }
    foreach ($hive in $hives) {
      foreach ($sub in @("Software\Classes\CLSID\$clsid\LocalServer32", "Software\Classes\WOW6432Node\CLSID\$clsid\LocalServer32")) {
        $k = $hive.OpenSubKey($sub)
        $server = ''
        if ($k) { try { $server = [string]$k.GetValue('') } finally { $k.Close() } }
        if ($server) { return $server }
      }
    }
  }
  $sameRows += Get-PhotoshopRow $psClasses $psServerOf
} catch { Add-SameRow 'Photoshop' 'Photoshop.Application.<n> registered with its exe there (the newest)' "unreadable: $($_.Exception.Message)" $false }
# The designer (#196): its settings file, the launcher's files and which file each shell of the shell matrix runs for
# `designer` (each shell started from its exe; one the PC lacks reads kept), and the taste-notes folder.
try { $sameRows += Get-DesignerSettingsRow $designerSettings } catch { Add-SameRow 'Designer settings' $designerSettings "unreadable: $($_.Exception.Message)" $false }
$shellExes = @{
  'powershell' = (Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'); 'pwsh' = $pwshPath
  'git-bash' = $(if (Test-Path -LiteralPath $gitBash -PathType Leaf) { $gitBash } else { '' }); 'cmd' = $env:ComSpec
}
# Each shell of $shellExes is asked with the Path a shell opened now gets, so a check run from a terminal older than the
# install still finds designer and lead; this process's own Path stays as it is.
$newShellPath = Get-RegistryPath
try { $sameRows += Get-DesignerCommandRows $launcherBin $designerSettings $designerPluginCopy { param([string]$shell) Resolve-ShellCommand $shell $shellExes[$shell] 'designer' $newShellPath } } catch { Add-SameRow 'Designer launcher' "designer.cmd and designer in $launcherBin" "unreadable: $($_.Exception.Message)" $false }
# The lead launcher (#293): its files and which file each shell runs for `lead`, asked the same way.
try { $sameRows += Get-LeadCommandRows $launcherBin $leadPluginCopy { param([string]$shell) Resolve-ShellCommand $shell $shellExes[$shell] 'lead' $newShellPath } } catch { Add-SameRow 'Lead launcher' "lead.cmd and lead in $launcherBin" "unreadable: $($_.Exception.Message)" $false }
try { $sameRows += (Install-TasteNotesFolder $syncDir -DryRun).Row } catch { Add-SameRow 'Taste notes folder' "$syncDir\designer" "unreadable: $($_.Exception.Message)" $false }
# The designer plugins (#201): each installed and off at user scope, and logo-design-skill's checkout at the pin and
# known as its marketplace. Reads only.
try { $sameRows += Get-DesignerPluginsRow (Get-DesignerPluginsState @(Get-DesignerPlugins) $designerPin $knownMarketplaces $settingsPath) @(Get-DesignerPlugins) $designerPin } catch { Add-SameRow 'Designer plugins' 'installed and off at user scope' "unreadable: $($_.Exception.Message)" $false }
# Matt Pocock's plugin, installed and on at user scope: without it the builders lose their preloaded tdd and the lead
# its /mattpocock-skills:* commands, with only a debug-log warning. Reads only.
try { $sameRows += Get-UserPluginRow (Get-UserPluginState $mattPlugin $settingsPath) $mattPlugin 'Matt Pocock plugin' } catch { Add-SameRow 'Matt Pocock plugin' "$mattPlugin installed and on at user scope" "unreadable: $($_.Exception.Message)" $false }
# The mod, installed and on at user scope from its marketplace (#336): without it no session draws the status bar or the
# session cards. Reads only.
try { $sameRows += Get-UserPluginRow (Get-UserPluginState $tuiPlugin $settingsPath) $tuiPlugin 'better-tui plugin' } catch { Add-SameRow 'better-tui plugin' "$tuiPlugin installed and on at user scope" "unreadable: $($_.Exception.Message)" $false }
# The OneDrive sync (#143): the folder, each setup clone's memory key, keybindings.json in step (a gap -Check finds is
# kept, as the next install closes it; one left after an install fails), and conflict copies left to merge by hand.
try { $sameRows += (Install-SyncFolder $syncDir -DryRun).Row } catch { Add-SameRow 'OneDrive folder' "$syncDir, pinned" "unreadable: $($_.Exception.Message)" $false }
try { $sameRows += Get-SharedMemoryRow @(Get-SyncClones $stateFile $repoMain) $syncMemory } catch { Add-SameRow 'Shared memory' "autoMemoryDirectory $syncMemory in each setup clone" "unreadable: $($_.Exception.Message)" $false }
try {
  $kbRow = (Sync-Keybindings $kbPath $syncKeys $backup -DryRun).Row
  if (-not $Check -and $syncKeys -and $kbRow.Status -eq 'kept') { $kbRow.Status = 'FAIL' }
  $sameRows += $kbRow
} catch { Add-SameRow 'Keybindings sync' "~/.claude/keybindings.json the same as $syncKeys" "unreadable: $($_.Exception.Message)" $false }
try { $sameRows += Get-MemoryConflictRow $syncMemory $env:COMPUTERNAME } catch { Add-SameRow 'Memory conflicts' "none in $syncDir" "unreadable: $($_.Exception.Message)" $false }
exit (Complete-Check $sameRows $failures 'same experience')
