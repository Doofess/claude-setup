param([Parameter(Mandatory)][string]$Out, [int]$Columns = 120, [int]$Rows = 30, [string]$Prompt = '',
      [string]$Worktree = '', [string]$Mode = '', [int]$Wait = 20, [string]$PluginDir = '', [string]$Agent = '',
      [string]$Then = '', [int]$TurnWait = 180, [string]$Project = '', [string]$Lead = '',
      [ValidateSet('lead', 'designer')][string]$Launcher = '',
      [string]$Background = '', [string]$Theme = '', [switch]$Tools, [switch]$Keep)
# Starts a demo claude.exe in its own Windows Terminal window, captures it with PrintWindow, then stops only that
# claude.exe through stop-demo.ps1 (with -Keep, prints the stop command instead).
$ErrorActionPreference = 'Stop'
# Why -Out read once, as PowerShell reads a path (PR #498 review): .NET and GDI+ read one against .NET's current folder,
# not the caller's location, and take ~ or a drive such as HKCU: as a folder's name, so the picture's folder, made as it
# is saved, would land where no one asked. $picture is the one path the folder and the save come from.
$outProvider = $null; $outDrive = $null
$picture = try {
  $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out, [ref]$outProvider, [ref]$outDrive)
} catch { $null }
if (-not $picture -or "$($outProvider.Name)" -cne 'FileSystem') {
  Write-Output "refused: -Out takes a file path, as PowerShell reads one (~, a relative path or a drive's), not '$Out'."
  exit 1
}
$pictureFolder = [IO.Path]::GetDirectoryName($picture)
# Why not both (spec #285, C31): a launcher names its own agent, as `lead` and `designer` refuse a typed --agent.
if ($Launcher -and $Agent) {
  Write-Output "refused: -Launcher $Launcher starts its own agent, as the $Launcher command does. Drop -Agent."
  exit 1
}
# Why no leading !, &, # or - (PR #225 review; #226): a typed ! runs a shell command no permission mode gates, & and #
# are refused unprobed as TUI prefixes too, and claude.exe reads a -Prompt's leading - as an option and does not start.
if ($Prompt.TrimStart() -match '^[!&#-]' -or $Then.TrimStart() -match '^[!&#-]') {
  Write-Output ('refused: a -Prompt or -Then that starts with !, &, # or - is not sent: ! runs a shell command, which ' +
    'dontAsk cannot refuse, & and # are the TUI''s own prefixes, and claude.exe reads a leading - as an option.')
  exit 1
}
# Why no trailing \ (#226): typed last, it makes Enter a new line, so -Then is never sent and its wait runs out.
if ($Then.EndsWith('\')) {
  Write-Output 'refused: a -Then that ends in \ is never sent: the \ makes Enter a new line.'
  exit 1
}
# Why no control character (PR #225 review round 2; DEL and C1, #226): type_prompt.py types each one as a key, so a
# line break submits what comes before it and types the rest into an empty prompt, past the leading-! check.
if ("$Prompt$Then" -match '[\x00-\x1f\x7f-\x9f]') {
  Write-Output 'refused: a -Prompt or -Then holds a control character (a line break, a tab): pass one line of plain text.'
  exit 1
}
# Why only /context (PR #225 review round 2): a built-in command runs in no turn, so no permission mode gates it, and
# some save to the user's own config (/theme, /config), which reaches their real sessions. /context only reads, and
# its output row ends its wait; /cost opens a dialog that writes none (live check, 2.1.337).
foreach ($typed in $Prompt, $Then) {
  if ($typed.Trim().StartsWith('/') -and $typed.Trim() -cne '/context') {
    Write-Output ("refused: '$($typed.Trim())' runs as a command, which no permission mode gates. Of the slash commands " +
      'only /context, which only reads and whose end shows in the transcript, is sent; prompt a skill in words.')
    exit 1
  }
}
# Why each one-word -Prompt is asked first (PR #230 review): claude.exe runs one that names a subcommand, listed or
# hidden (update, rc for Remote Control), as that subcommand (2.1.337); only the top-level usage marks a prompt.
$word = $Prompt.Trim()
if ($word -and $word -notmatch '\s') {
  $first = try { @(& claude $word --help 2>$null | Where-Object { "$_".Trim() })[0] } catch { '' }
  if ("$first".Trim() -cne 'Usage: claude [options] [command] [prompt]') {
    Write-Output "refused: claude.exe may run a -Prompt of '$word' as a subcommand, not a prompt. Say it in more words."
    exit 1
  }
}
# Why a plain name (#224): a demo's project folder is a subfolder of the one standing scratch folder the owner trusted,
# so a check never starts in, or makes, a folder anywhere else under C:\dev.
if ($Project -and $Project -cnotmatch '^[A-Za-z0-9][A-Za-z0-9_-]*$') {
  Write-Output "refused: -Project takes a subfolder name of C:\dev\livecheck-scratch\<lead name> (letters, digits, - and _), not '$Project'."
  exit 1
}
# Why the lead's own folder (#375, spec #361): each lead's checks work in C:\dev\livecheck-scratch\<lead name>, which
# empty_scratch.py empties whole, so one lead's check never wipes another's. A lead name is a plain folder name.
if (($Project -or $Lead) -and $Lead -cnotmatch '^[a-z0-9-]+\z') {
  Write-Output ("refused: -Project needs -Lead, the name of the lead your brief names (lowercase letters, digits and " +
    "hyphens), whose folder C:\dev\livecheck-scratch\<lead name> holds the project; not '$Lead'.")
  exit 1
}
# Why -Lead needs -Project: -Lead only places the -Project folder, so alone it would change nothing the picture shows.
if ($Lead -and -not $Project) {
  Write-Output 'refused: -Lead names the lead whose scratch folder holds the demo''s -Project: pass -Project <name> too.'
  exit 1
}
# Why a hex colour only (#320): the window's scheme is picked as the one whose background is nearest that colour.
if ($Background -and $Background -notmatch '^#?[0-9A-Fa-f]{6}\z') {
  Write-Output "refused: -Background takes a colour as #rrggbb or rrggbb, not '$Background'."
  exit 1
}
# Why a plain name (#357): the setting takes a built-in theme's name or custom:<slug>, the slug a theme file's name
# in the config folder's themes, so anything else is a typo no demo could draw.
if ($Theme -and $Theme -cnotmatch '^(custom:)?[A-Za-z0-9][A-Za-z0-9_-]*\z') {
  Write-Output "refused: -Theme takes a built-in theme's name (dark, light) or custom:<slug>, not '$Theme'."
  exit 1
}
$token = [guid]::NewGuid().ToString('N')
$scheme = ''
if ($Background) {
  # Why these (#320): Windows Terminal's bundled schemes since 1.0 (its defaults.json), so each name exists on any PC.
  # The nearest background wins, the first of a tie; none is #f6f5f3, which gets One Half Light (#FAFAFA).
  $schemes = [ordered]@{ 'Campbell' = '0C0C0C'; 'Campbell Powershell' = '012456'; 'Vintage' = '000000';
    'One Half Dark' = '282C34'; 'One Half Light' = 'FAFAFA'; 'Solarized Dark' = '002B36'; 'Solarized Light' = 'FDF6E3';
    'Tango Dark' = '000000'; 'Tango Light' = 'FFFFFF' }
  $want = $Background.TrimStart('#')
  $best = [double]::MaxValue
  foreach ($name in $schemes.Keys) {
    $distance = 0
    foreach ($i in 0, 2, 4) {
      $distance += [Math]::Pow([Convert]::ToInt32($want.Substring($i, 2), 16) - [Convert]::ToInt32($schemes[$name].Substring($i, 2), 16), 2)
    }
    if ($distance -lt $best) { $best = $distance; $scheme = $name }
  }
  Write-Output "background ${Background}: Windows Terminal scheme $scheme (#$($schemes[$scheme]))"
}
# Why the tab's look and title in a temporary profile (#440): each write to Terminal's settings reloads them, and the
# reload rebuilds every open tab from its profile alone, dropping the --colorScheme and --suppressApplicationTitle wt
# started it with (Terminal 1.25.3131.0's TerminalPaneContent::UpdateSettings; the wiki's
# shared/notes/windows/2026-12-20-wt-reload-open-tab.md), so claude.exe's own title replaced the one this capture
# finds the window by. A -Background capture (PR #465 review) opens its tab in a profile of its own holding them, but
# beside -Keep, whose demo would outlive it (its tab then keeps wt's flags alone).
$tempProfile = [bool]($Background -and -not $Keep)
# Windows Terminal's settings.json is JSON with comments and trailing commas (JSONC). One scanner, the functions below,
# both reads it and edits it, so the two never disagree. The index past the string or comment that starts at $i, or $i
# where none does.
function Skip-WtText([string]$t, [int]$i) {
  if ($t[$i] -eq '"') {
    $i++
    while ($i -lt $t.Length -and $t[$i] -ne '"') { if ($t[$i] -eq '\') { $i++ }; $i++ }
    return $i + 1
  }
  if ($t[$i] -eq '/' -and $i + 1 -lt $t.Length) {
    if ($t[$i + 1] -eq '/') { $e = $t.IndexOf("`n", $i); if ($e -lt 0) { return $t.Length }; return $e }
    if ($t[$i + 1] -eq '*') { $e = $t.IndexOf('*/', $i + 2); if ($e -lt 0) { return $t.Length }; return $e + 2 }
  }
  return $i
}
# The index past the whitespace and comments from $i on.
function Skip-WtSpace([string]$t, [int]$i) {
  while ($i -lt $t.Length) {
    if ([char]::IsWhiteSpace($t[$i])) { $i++; continue }
    if ($t[$i] -eq '"') { break }
    $n = Skip-WtText $t $i
    if ($n -eq $i) { break }
    $i = $n
  }
  return $i
}
# The settings as objects: the text without its comments and trailing commas, which 5.1's ConvertFrom-Json refuses.
function ConvertFrom-Wt([string]$t) {
  $plain = New-Object Text.StringBuilder
  $i = 0
  while ($i -lt $t.Length) {
    $n = Skip-WtText $t $i
    if ($n -ne $i) {
      if ($t[$i] -eq '"') { [void]$plain.Append($t, $i, [Math]::Min($n, $t.Length) - $i) }
      $i = $n; continue
    }
    $c = $t[$i]; $i++
    if ($c -eq ',') { $j = Skip-WtSpace $t $i; if ($j -lt $t.Length -and '}]'.IndexOf($t[$j]) -ge 0) { continue } }
    [void]$plain.Append($c)
  }
  return $plain.ToString() | ConvertFrom-Json
}
# The index of the bracket that closes the one at $open, or the text's end.
function Get-WtEnd([string]$t, [int]$open) {
  $depth = 0; $i = $open
  while ($i -lt $t.Length) {
    $n = Skip-WtText $t $i
    if ($n -ne $i) { $i = $n; continue }
    if ('{['.IndexOf($t[$i]) -ge 0) { $depth++ } elseif ('}]'.IndexOf($t[$i]) -ge 0) { $depth--; if (-not $depth) { return $i } }
    $i++
  }
  return $t.Length
}
# The lists a capture adds to: profiles.list, or profiles itself in the older layout.
$profileLists = '/profiles/list', '/profiles'
# The index of the [ that opens the first of the lists $paths names that the text holds; -1 where it holds none.
function Find-WtList([string]$t, [string[]]$paths) {
  $path = New-Object Collections.Generic.List[string]
  $str = ''; $key = ''; $i = 0
  while ($i -lt $t.Length) {
    $n = Skip-WtText $t $i
    if ($n -ne $i) { if ($t[$i] -eq '"') { $str = $t.Substring($i + 1, $n - $i - 2) }; $i = $n; continue }
    $c = $t[$i]
    if ($c -eq ':') { $key = $str }
    elseif ($c -eq ',') { $key = '' }
    elseif ($c -eq '{' -or $c -eq '[') {
      $path.Add($key); $key = ''
      if ($c -eq '[' -and $paths -ccontains ($path -join '/')) { return $i }
    }
    elseif (($c -eq '}' -or $c -eq ']') -and $path.Count) { $path.RemoveAt($path.Count - 1) }
    $i++
  }
  return -1
}
# The text without the entry of the list $paths names whose $key is $value (a profile's guid, a scheme's name), and the
# whitespace and comma that set it apart, as the capture added it; $null where no entry there has it.
function Remove-WtEntry([string]$t, [string[]]$paths, [string]$key, [string]$value) {
  $open = Find-WtList $t $paths
  if ($open -lt 0) { return $null }
  $end = Get-WtEnd $t $open
  $i = $open + 1
  while ($i -lt $end) {
    $n = Skip-WtText $t $i
    if ($n -ne $i) { $i = $n; continue }
    if ($t[$i] -ne '{') { $i++; continue }
    $close = Get-WtEnd $t $i
    if ($t.Substring($i, $close - $i + 1) -match ('"' + $key + '"\s*:\s*"' + [regex]::Escape($value) + '"')) {
      return Remove-WtSpan $t $i $close
    }
    $i = $close + 1
  }
  return $null
}
# The text without the span from $i to $close, the whitespace before it and the comma that sets it apart.
function Remove-WtSpan([string]$t, [int]$i, [int]$close) {
  $a = $i; while ($a -gt 0 -and [char]::IsWhiteSpace($t[$a - 1])) { $a-- }
  $b = $close + 1; $j = $b; while ($j -lt $t.Length -and [char]::IsWhiteSpace($t[$j])) { $j++ }
  if ($j -lt $t.Length -and $t[$j] -eq ',') { $b = $j + 1 } elseif ($a -gt 0 -and $t[$a - 1] -eq ',') { $a-- }
  return $t.Substring(0, $a) + $t.Substring($b)
}
# Hands the text of Terminal's settings file ($wtFile) to $edit, which returns what it did with the new text as Text
# ($null for none), writes that back, keeping the file's UTF-8 BOM or its lack of one, and returns what $edit returned.
function Update-WtFile([scriptblock]$edit) {
  $bytes = [IO.File]::ReadAllBytes($wtFile)
  $skip = if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) { 3 } else { 0 }
  $done = & $edit ((New-Object Text.UTF8Encoding $false).GetString($bytes, $skip, $bytes.Length - $skip))
  if ($null -ne $done.Text) { [IO.File]::WriteAllText($wtFile, $done.Text, (New-Object Text.UTF8Encoding ([bool]$skip))) }
  return $done
}
# Each temporary entry a capture adds to Terminal's settings is one record (#440): its Kind (a profile), the Lists it
# goes in (the first of them the file holds), the Key and Value it is found by, its Text and the Indent before it, its
# Name in what the capture says, and as the capture goes whether it was Added and whether it stays in the file (Left).
function New-WtRecord([string]$kind, [string[]]$lists, [string]$key, [string]$value, [string]$text, [string]$indent,
    [string]$name) {
  [pscustomobject]@{ Kind = $kind; Lists = $lists; Key = $key; Value = $value; Text = $text; Indent = $indent
    Name = $name; Added = $false; Left = $false }
}
# The text $t with each record's entry added where its list opens, the later first so an earlier one's index holds, as
# Text; or no Text and the list the file lacks as Missing. The list is found in the very text the entry goes into, so a
# file changed since it was read gets nothing outside a list.
function Add-WtEntries([string]$t, [object[]]$records) {
  $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
  $inserts = @{}   # each list's opening index: the text to insert after it
  foreach ($record in $records) {
    $open = Find-WtList $t $record.Lists
    if ($open -lt 0) { return @{ Missing = "$($record.Kind)s list" } }
    $inserts[$open] = $nl + $record.Indent + $record.Text + ','
  }
  foreach ($open in @($inserts.Keys | Sort-Object -Descending)) { $t = $t.Insert($open + 1, $inserts[$open]) }
  return @{ Text = $t }
}
# The text $t without each record's entry, as the capture added it, as Text ($null where nothing changed); the records
# no entry there matches any more as Gone (someone took it out or changed it).
function Remove-WtEntries([string]$t, [object[]]$records) {
  $u = $t; $gone = @()
  foreach ($record in $records) {
    $v = Remove-WtEntry $u $record.Lists $record.Key $record.Value
    if ($null -eq $v) { $gone += $record } else { $u = $v }
  }
  return @{ Text = $(if ($u -cne $t) { $u }); Gone = $gone }
}
# Why the Terminal wt starts, and only its file (PR #352 review): Stable, Preview and an unpackaged build each keep a
# settings.json, and wt opens only the one it belongs to: the package its app alias names (the reparse data's first
# string, its package family) or whose install folder holds it, or the unpackaged build beside it.
# The Terminal wt starts: its wt (Exe), its settings file (File) and that file read (Doc), or Why they cannot be told.
function Find-WtSettings {
  if (-not ('WtAlias' -as [type])) {
    Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public static class WtAlias {
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
  static extern IntPtr CreateFileW(string p, uint a, uint s, IntPtr sa, uint d, uint f, IntPtr t);
  [DllImport("kernel32.dll", SetLastError=true)]
  static extern bool DeviceIoControl(IntPtr h, uint c, IntPtr i, uint il, byte[] o, uint ol, out uint r, IntPtr ov);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  public static string Package(string path) {
    IntPtr h = CreateFileW(path, 0x80000000, 7, IntPtr.Zero, 3, 0x02200000, IntPtr.Zero);
    if (h == new IntPtr(-1)) return null;
    try {
      byte[] b = new byte[16384]; uint n;
      if (!DeviceIoControl(h, 0x900A8, IntPtr.Zero, 0, b, (uint)b.Length, out n, IntPtr.Zero)) return null;
      if (n < 12 || BitConverter.ToUInt32(b, 0) != 0x8000001B) return null;
      string s = Encoding.Unicode.GetString(b, 12, (int)n - 12);
      int z = s.IndexOf('\0');
      return z > 0 ? s.Substring(0, z) : null;
    } finally { CloseHandle(h); }
  }
}
"@
  }
  $exe = 'wt'; $file = ''; $doc = $null; $why = ''
  $found = @(Get-Command wt -CommandType Application -ErrorAction SilentlyContinue)
  if (-not $found.Count) { $why = 'no wt is on PATH' }
  else {
    $exe = $found[0].Source
    $item = Get-Item -LiteralPath $exe -Force
    $folder = $item.Directory
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
      $package = [WtAlias]::Package($exe)
      if ($package) { $file = "$env:LOCALAPPDATA\Packages\$package\LocalState\settings.json" }
      else { $why = "$exe is a link but no app alias, so which Terminal it starts cannot be told" }
    } elseif ($folder.Parent -and $folder.Parent.Name -eq 'WindowsApps' -and
      $folder.Name -match '^([^_]+)_[^_]*_[^_]*_[^_]*_([^_]+)$') {
      # A package's own wt.exe: its folder is the package's full name, <name>_<version>_<arch>_<resource>_<publisher>.
      $file = "$env:LOCALAPPDATA\Packages\$($Matches[1])_$($Matches[2])\LocalState\settings.json"
    } elseif (-not (Test-Path -LiteralPath (Join-Path $folder.FullName 'WindowsTerminal.exe'))) {
      $why = "$exe is no app alias, no package's and has no WindowsTerminal.exe beside it, so which Terminal it starts cannot be told"
    } elseif (Test-Path -LiteralPath (Join-Path $folder.FullName '.portable')) {
      $why = "$exe is a portable build, whose settings beside it this does not read"
    } else { $file = "$env:LOCALAPPDATA\Microsoft\Windows Terminal\settings.json" }
  }
  if ($file) {
    $doc = try { ConvertFrom-Wt ([IO.File]::ReadAllText($file)) } catch { $null }
    if ($doc -isnot [Management.Automation.PSCustomObject]) { $why = "$file, the settings of the Terminal $exe starts, cannot be read" }
  }
  return @{ Exe = $exe; File = $file; Doc = $doc; Why = $why }
}
# profiles.defaults in Terminal's settings $doc, or $null where it has none (the older layout's profiles is the list).
function Get-WtDefaults($doc) { if ($doc -and $doc.profiles -isnot [array]) { $doc.profiles.defaults } else { $null } }
$wtExe = 'wt'
$wtFile = ''
$expectGuid = ''   # the Terminal profile the demo's tab must report, checked once its window is up
if ($tempProfile) {
  $terminal = Find-WtSettings
  $wtExe = $terminal.Exe; $wtFile = $terminal.File; $wtDoc = $terminal.Doc; $why = $terminal.Why
  if ($why) {
    Write-Output "refused: -Background '$Background' needs the settings of the Terminal wt starts, and $why."
    exit 1
  }
}
$projectDir = if ($Project) { 'C:\dev\livecheck-scratch\' + $Lead + '\' + $Project } else { '' }
# Why a project folder (#236): the tools' file rules reach that fresh scratch folder alone, never a checkout's files.
if ($Tools -and -not $Project) {
  Write-Output 'refused: -Tools confines the demo''s tools to its project folder: pass -Project <name>.'
  exit 1
}
# Why refused when missing: Windows Terminal would open the window on an error, and the capture would show that.
if ($projectDir -and -not (Test-Path -LiteralPath $projectDir -PathType Container)) {
  Write-Output ("refused: $projectDir is missing. Empty your lead's scratch folder with empty_scratch.py, then make " +
    'the subfolder: the skill says how.')
  exit 1
}
$dir = if ($projectDir) { $projectDir } elseif ($Worktree) { (Resolve-Path $Worktree).Path } else { (Get-Location).Path }
# The probe plugin folder the demo loads (--plugin-dir), beside a launcher's plugins in $launch below.
$probeDir = if ($PluginDir) { (Resolve-Path $PluginDir).Path } else { '' }
# Why a launch built as the launchers build it (spec #285, C31): a demo of a lead or the designer shows what `lead` or
# `designer` starts. Its plugin is the install's copy, which the launcher loads, or a -Worktree's own plugins\<name>,
# to check a branch; its settings file goes under the demo's own keys, since two --settings do not merge (2.1.346).
# The value of key $key in the frontmatter of the file at $path, in any case: the text after its colon with the indented
# lines after it (a block's), '' where it is empty; $false where the frontmatter ends without it; $null where the file
# cannot be read or has no frontmatter that ends.
function Read-FrontKey([string]$path, [string]$key) {
  try {
    $lines = [IO.File]::ReadAllLines($path)
    if (-not $lines.Count -or $lines[0].Trim() -cne '---') { return $null }
    $found = $null
    foreach ($line in ($lines | Select-Object -Skip 1)) {
      if ($null -ne $found) {
        if ($line.Trim() -cne '---' -and ($line -match '^\s' -or -not $line.Trim())) { $found += "`n$line"; continue }
        break
      }
      if ($line -match ('^\s*[''"]?' + [regex]::Escape($key) + '[''"]?\s*:(.*)$')) { $found = $Matches[1]; continue }
      if ($line.Trim() -ceq '---') { return $false }
    }
    if ($null -ne $found) { return "$found" }
  } catch { }
  return $null
}
$launch = @()
$launchSettings = ''
$firstPrompt = $Prompt
$leadTurn = $false
if ($Launcher) {
  $plugin = if ($Worktree) { Join-Path (Resolve-Path $Worktree).Path "plugins\$Launcher" } else { Join-Path $HOME ".claude\claude-setup-plugins\$Launcher" }
  if (-not (Test-Path -LiteralPath $plugin -PathType Container)) {
    Write-Output "refused: $plugin is missing. install.ps1 from main copies it; -Worktree loads a checkout's plugins\$Launcher."
    exit 1
  }
}
if ($Launcher -eq 'designer') {
  $launch = @('--agent', 'designer:designer', '--plugin-dir', $plugin)
  $launchSettings = Join-Path $HOME '.claude\designer-settings.json'
  if (-not $Prompt) { $firstPrompt = '/designer:loop' }   # as `designer` with nothing typed
}
if ($Launcher -eq 'lead') {
  # The lead agent of the folder the demo starts in, found as `lead` finds it (story 10): one .claude\<name>-settings.json,
  # <name> at least one character, with .claude\agents\<name>.md beside it.
  $suffix = '-settings.json'
  $leadFiles = @(Get-ChildItem -LiteralPath (Join-Path $dir '.claude') -File -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "?*$suffix" } | Sort-Object Name)
  if ($leadFiles.Count -ne 1) {
    Write-Output "refused: lead starts one lead agent, from one .claude\<name>$suffix, and $dir has $($leadFiles.Count)."
    exit 1
  }
  $leadName = $leadFiles[0].Name.Substring(0, $leadFiles[0].Name.Length - $suffix.Length)
  $leadAgent = Join-Path $dir ".claude\agents\$leadName.md"
  if (-not (Test-Path -LiteralPath $leadAgent -PathType Leaf)) {
    Write-Output "refused: $($leadFiles[0].FullName) has no agent file $leadAgent, so lead starts none."
    exit 1
  }
  $launch = @('--agent', $leadName)
  $projectPlugin = Join-Path $dir '.claude\plugin'
  if (Test-Path -LiteralPath $projectPlugin -PathType Container) { $launch += '--plugin-dir', $projectPlugin }
  $launch += '--plugin-dir', $plugin
  $launchSettings = $leadFiles[0].FullName
  # Why read from its file (PR #300 review round 2): `lead` starts --agent <name> as -Agent does, so the lead agent's
  # initialPrompt runs a turn. Only a frontmatter that ends and names no initialPrompt runs none; a file that cannot be
  # read, or has no such frontmatter, counts as a turn.
  $leadTurn = (Read-FrontKey $leadAgent 'initialPrompt') -isnot [bool]
}
$configDir = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { Join-Path $HOME '.claude' }
# The JSON object in the file at $path, or $null where there is none or it cannot be read.
function Read-JsonObject([string]$path) {
  try {
    if (Test-Path -LiteralPath $path -PathType Leaf) {
      $raw = [IO.File]::ReadAllText($path)
      if ($raw.Trim().StartsWith('{')) { return $raw | ConvertFrom-Json }
    }
  } catch { }
  return $null
}
# Why dontAsk, and only dontAsk, when a turn runs (#113): the turn runs in a session with none of the calling agent's
# guards, so it refuses every tool call it would ask about (a plan-mode demo with a prompt acted as the lead in the real
# checkout on 2026-11-30). An -Agent counts (#223): its initialPrompt runs a turn; so does the designer's launch, whose
# first turn is /designer:loop when no -Prompt is given, and a lead launch whose agent has an initialPrompt. -Agent
# always counts, as it may name an agent from any folder or plugin; the lead's file is the one found above. With none
# no turn runs, and -Mode draws any mode's label.
$turns = [bool]($Prompt -or $Agent -or $Launcher -eq 'designer' -or $leadTurn)
# Why -Then needs a first turn (#223): it is typed once the first turn ends, so with none it would wait out -TurnWait.
if ($Then -and -not $turns) {
  Write-Output ('refused: -Then is typed once the first turn ends, and a demo with no -Prompt, -Agent, -Launcher ' +
    'designer or lead agent with an initialPrompt runs none. Pass the prompt as -Prompt.')
  exit 1
}
# Why not with both (#226): whether an agent's initialPrompt and -Prompt run as two first turns is unprobed; if they do,
# -Then is typed into a busy session. A lead agent's initialPrompt is the same case.
if ($Then -and $Prompt -and ($Agent -or $leadTurn)) {
  Write-Output ('refused: -Then waits for one first turn, and -Prompt beside an agent''s initialPrompt (-Agent, or a ' +
    'lead agent that has one) may run two. Drop -Prompt, or -Agent.')
  exit 1
}
# Why -Tools needs a turn (#236): the tools are the turn's; with none, -Tools would change nothing the picture shows.
if ($Tools -and -not $turns) {
  Write-Output ('refused: -Tools gives a turn its tools, and a demo with no -Prompt, -Agent, -Launcher designer or ' +
    'lead agent with an initialPrompt runs none. Pass the prompt as -Prompt.')
  exit 1
}
if (-not $Mode) { $Mode = if ($turns) { 'dontAsk' } else { 'bypassPermissions' } }
if ($turns -and $Mode -cne 'dontAsk') {
  Write-Output ("refused: a demo that runs a turn (-Prompt, -Agent, -Then, -Launcher designer, or a lead agent with " +
    "an initialPrompt) runs only in dontAsk, not '$Mode'. Drop -Mode, or drop those to draw another mode's label.")
  exit 1
}
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public static class LiveW {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  // The most common colour, as 0xRRGGBB, of 32-bit pixels in BGRA order; the first to reach the top count wins a tie.
  public static int Common(byte[] p) { var n = new System.Collections.Generic.Dictionary<int, int>(); int best = 0, most = 0;
    for (int i = 0; i + 3 < p.Length; i += 4) { int c = (p[i + 2] << 16) | (p[i + 1] << 8) | p[i]; int k;
      n.TryGetValue(c, out k); n[c] = ++k; if (k > most) { most = k; best = c; } }
    return best; }
  public static IntPtr Find(string t) { IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { var s = new StringBuilder(256); GetWindowText(h, s, 256); if (s.ToString() == t) { found = h; return false; } return true; }, IntPtr.Zero);
    return found; }
}
"@
# Why the tool shell's session env is stripped: with it the demo is colourless and warns about transcripts.
foreach ($v in 'NO_COLOR', 'CLAUDECODE', 'CLAUDE_PID') { Remove-Item "env:$v" -ErrorAction SilentlyContinue }
Get-ChildItem env: | Where-Object { $_.Name -like 'CLAUDE_CODE_*' } | ForEach-Object { Remove-Item "env:$($_.Name)" -ErrorAction SilentlyContinue }
$title = "LIVECHK$($token.Substring(0, 8))"
$settings = Join-Path ([IO.Path]::GetTempPath()) "livecheck-$token.json"   # the token also marks the demo's command line
$cfg = [ordered]@{}
# Why off (#448, wiki SIM 0066): under the owner's remoteControlAtStartup true each demo registered as a Remote Control
# peer; a --settings false outranks user settings for this demo alone, over a launcher's too (2.1.353, probed
# 2026-12-20: the demo's transcript held no bridge-session line, where each earlier demo's held two or three).
$cfg['remoteControlAtStartup'] = $false
# Why the demo's settings file (#357): a --settings file's theme wins over the user's for that session alone (2.1.348,
# observed), so the demo draws in that theme and the user's settings stay as they are.
if ($Theme) { $cfg['theme'] = $Theme }
# Why a Stop hook for -Then (#223): the engine runs it at each turn's end, with the transcript's path (2.1.337, probed
# from a --settings file in a dontAsk print session), so -Then is typed once the first turn has ended, not after a guess.
# Why a SessionStart hook too (PR #225 review round 2): a first prompt that is a built-in command runs no turn, so its
# end is its output row in the transcript, whose path only a hook's input gives (its input is built as Stop's: read
# from 2.1.337's binary, not probed).
$marker = Join-Path ([IO.Path]::GetTempPath()) "livecheck-$token.turns"
$startMarker = [IO.Path]::ChangeExtension($marker, '.start')
function New-TurnHook([string]$file) {
  $script = (Join-Path $PSScriptRoot 'turn_end.py').Replace([string][char]92, '/')
  [ordered]@{ type = 'command'; command = ('python -I -S "{0}" "{1}"' -f $script, $file.Replace([string][char]92, '/')) }
}
$hooks = [ordered]@{}
if ($Then) {
  $hooks['SessionStart'] = @([ordered]@{ matcher = 'startup'; hooks = @(New-TurnHook $startMarker) })
  $hooks['Stop'] = @([ordered]@{ hooks = @(New-TurnHook $marker) })
}
# Why a hold for -Tools (#236 live check on cdf068f): an agent with no shell cannot wait, so it had finished and its row
# was gone by the capture. A Read of livecheck-hold.txt waits in hold.py until stop-demo.ps1 removes the settings file
# (at most 300 s, so the timeout is past it), and its marker tells Send-Then the agent is running.
$holdMarker = [IO.Path]::ChangeExtension($marker, '.hold')
if ($Tools) {
  $hold = (Join-Path $PSScriptRoot 'hold.py').Replace([string][char]92, '/')
  $holdCommand = 'python -I -S "{0}" "{1}" "{2}"' -f $hold, $holdMarker.Replace([string][char]92, '/'),
    $settings.Replace([string][char]92, '/')
  $hooks['PreToolUse'] = @([ordered]@{ matcher = 'Read'; hooks = @([ordered]@{ type = 'command'; command = $holdCommand; timeout = 330 }) })
}
# Why a SessionStart hook for a temporary profile (PR #352 review): it notes the tab's WT_PROFILE_ID, the profile the
# session sees, so a tab that missed its profile is told apart from what the session draws.
$profileMarker = [IO.Path]::ChangeExtension($marker, '.profile')
if ($tempProfile) {
  $note = 'python -I -S "{0}" "{1}"' -f (Join-Path $PSScriptRoot 'profile_id.py').Replace([string][char]92, '/'),
    $profileMarker.Replace([string][char]92, '/')
  $noteEntry = [ordered]@{ matcher = 'startup'; hooks = @([ordered]@{ type = 'command'; command = $note }) }
  if ($hooks.Contains('SessionStart')) { $hooks['SessionStart'] += $noteEntry } else { $hooks['SessionStart'] = @($noteEntry) }
}
if ($hooks.Count) { $cfg['hooks'] = $hooks }
# Why the launcher's settings (PR #225 review round 2): `designer` and `lead` each pass their own file as --settings, so
# a demo without its keys measures less than the real session. The demo's own keys win a clash.
if ($launchSettings) {
  # Why caught, and only an object (#226, PR #230 review): a missing or malformed file, or JSON that is no object (a
  # string's Length would merge as a key; pwsh 7 unrolls a [{...}] into its object), is reported, and the demo starts.
  $launched = Read-JsonObject $launchSettings
  if ($launched -is [Management.Automation.PSCustomObject]) {
    foreach ($key in $launched.PSObject.Properties) {
      if (-not $cfg.Contains($key.Name)) { $cfg[$key.Name] = $key.Value }
    }
  } else { Write-Output "$launchSettings is missing or not a JSON object: the demo runs without the $Launcher's settings" }
}
# The transcript path of each turn that ended, one line each, as turn_end.py wrote them; none while the hook writes.
function Read-Turns {
  try { if (Test-Path -LiteralPath $marker) { return , @([IO.File]::ReadAllLines($marker)) } } catch { }
  return , @()
}
# How many Reads of livecheck-hold.txt hold.py has held.
function Read-Held {
  try { if (Test-Path -LiteralPath $holdMarker) { return @([IO.File]::ReadAllLines($holdMarker)).Count } } catch { }
  return 0
}
# The transcript path the SessionStart hook noted, or '' while it has none.
function Read-Started {
  try { if (Test-Path -LiteralPath $startMarker) { return [string][IO.File]::ReadAllLines($startMarker)[0] } } catch { }
  return ''
}
# Whether a command's output row (`<local-command-stdout>`, or `-stderr` for one that fails, 2.1.337) reached the
# transcript past byte $from: a built-in command such as /context runs no turn, so no Stop hook marks its end.
function Test-CommandOutput([string]$path, [long]$from) { (Read-TranscriptPast $path $from) -cmatch '<local-command-std(out|err)>' }
# The transcript at $path past byte $from, or '' where there is none or it cannot be read.
function Read-TranscriptPast([string]$path, [long]$from) {
  if (-not $path -or -not (Test-Path -LiteralPath $path)) { return '' }
  try {
    $fs = [IO.File]::Open($path, 'Open', 'Read', 'ReadWrite')
    try {
      if ($fs.Length -le $from) { return '' }
      [void]$fs.Seek($from, 'Begin')
      return (New-Object IO.StreamReader $fs, ([Text.Encoding]::UTF8)).ReadToEnd()
    } finally { $fs.Dispose() }
  } catch { return '' }
}
# Whether a prompt names a wait file, so its turn waits, then stops its held agent with TaskStop (#411, Q34): that turn's
# Stop comes once TaskStop has ended the agent, the picture it is for, so its hold ends no wait.
# Why anchored (PR #422 review): hold.py waits only when the whole file name is one, in any case, so the name here
# starts the text or follows a space, a quote or a path separator, and ends it or comes before one, or a sentence's end.
function Test-WaitFile([string]$text) {
  $text -match '(?<![^\s/\\"''`(])livecheck-wait-\d{1,6}\.txt(?=\.?(?:$|[\s"''`),;:!?]))'
}
# Waits at most -TurnWait s for the first turn's end. Returns the transcript path the SessionStart hook noted (Started)
# and the turns' ends noted so far (Ended), or $null when the first turn did not end.
function Wait-FirstTurn {
  $deadline = (Get-Date).AddSeconds($TurnWait)
  $started = ''
  # Why a command's output row ends only a /context step (PR #225 review round 5; the second's, #226, in Send-Then):
  # during an ordinary first turn an early row would have -Then typed mid-turn, and that turn's own Stop counted as the
  # second turn's end.
  $noTurn = $Prompt.Trim() -ceq '/context'
  while ((Read-Turns).Count -lt 1 -and (Get-Date) -lt $deadline) {
    if (-not $started) { $started = Read-Started }
    if ($noTurn -and (Test-CommandOutput $started 0)) { break }
    Start-Sleep -Milliseconds 500
  }
  # Why read once more (PR #230 review): the wait may have ended before the start marker was read.
  if (-not $started) { $started = Read-Started }
  $ended = Read-Turns
  if ($ended.Count -lt 1 -and -not ($noTurn -and (Test-CommandOutput $started 0))) { return $null }
  return @{ Started = $started; Ended = $ended }
}
# The demo's claude.exe: each process whose command line carries this run's settings file. Why typed into only when it
# is exactly one: typing into any other claude.exe could reach the owner's own session.
function Get-Demo {
  , @(Get-CimInstance Win32_Process -Filter "Name='claude.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine.Contains("livecheck-$token.json") })
}
# Types -Then into the demo once its first turn has ended, then waits for the second turn's end ($thenEnded).
function Send-Then {
  $first = Wait-FirstTurn
  if (-not $first) { Write-Output "the first turn did not end within $TurnWait s: -Then was not typed"; return }
  $started = $first.Started; $ended = $first.Ended
  $thenNoTurn = $Then.Trim() -ceq '/context'
  $demo = Get-Demo
  if ($demo.Count -ne 1) { Write-Output "-Then was not typed: $($demo.Count) claude.exe processes carry livecheck-$token.json"; return }
  # Why the fallback (#226): a Stop hook given an empty transcript_path notes '', where no output row is ever found.
  $transcript = if ($ended.Count -and $ended[-1]) { $ended[-1] } else { $started }
  $from = if ($transcript -and (Test-Path -LiteralPath $transcript)) { (Get-Item -LiteralPath $transcript).Length } else { 0 }
  Write-Output "first turn ended: typing -Then into claude.exe $($demo[0].ProcessId)"
  $heldBefore = Read-Held
  $text = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Then))
  & python -I -S (Join-Path $PSScriptRoot 'type_prompt.py') $demo[0].ProcessId $text
  if ($LASTEXITCODE -ne 0) { Write-Output "-Then was not typed: type_prompt.py exited $LASTEXITCODE"; return }
  $stopsItsAgent = Test-WaitFile $Then
  $deadline = (Get-Date).AddSeconds($TurnWait)
  while ((Get-Date) -lt $deadline) {
    if ((Read-Turns).Count -gt $ended.Count) { Write-Output 'second turn ended: its Stop hook ran'; $script:thenEnded = $true; return }
    # Why a hold ends it (#236): the engine ends a turn only once its background agents finish, so a held agent's
    # turn has no Stop before the capture.
    if ($Tools -and -not $stopsItsAgent -and (Read-Held) -gt $heldBefore) {
      Write-Output "second turn's agent is held: its Read of livecheck-hold.txt waits for the capture"
      $script:thenEnded = $true; return
    }
    if ($thenNoTurn -and (Test-CommandOutput $transcript $from)) { Write-Output 'second turn ended: its command output reached the transcript'; $script:thenEnded = $true; return }
    Start-Sleep -Milliseconds 500
  }
  Write-Output "the second turn did not end within $TurnWait s"
}
# One verbatim command line: Start-Process would join an array without quoting, and wt treats ';' as its own separator.
function ConvertTo-WtArg([string]$a) {
  $bs = [string][char]92; $q = [string][char]34
  $a = $a.Replace(';', $bs + ';')
  if ($a -ne '' -and $a -notmatch '[\s"]') { return $a }
  $a = [regex]::Replace($a, '(\\*)"', { param($m) ($bs * (2 * $m.Groups[1].Length)) + $bs + $q })
  $a = [regex]::Replace($a, '(\\+)$', { param($m) $bs * (2 * $m.Groups[1].Length) })
  return $q + $a + $q
}
$stopScript = Join-Path $PSScriptRoot 'stop-demo.ps1'
$saved = $false
$thenEnded = $false
$tabMissed = $false
$offBack = ''   # with -Background, the picture's most common colour where it is not the scheme's background
$rowsShort = $false   # whether Windows cut the window short of the -Rows asked (#435)
# The settings in profiles.defaults of the settings file read ($wtDoc), which every tab takes, that draw over a scheme's
# background, as "profiles.defaults <key> <value>", comma-separated; '' where there are none, or no file was read. Why
# named (PR #439 review): a picture off its scheme is then them, not a miss.
function Get-OverBackground {
  $defaults = Get-WtDefaults $wtDoc
  if (-not $defaults) { return '' }
  $found = foreach ($key in 'opacity', 'useAcrylic', 'background', 'backgroundImage') {
    $value = $defaults.$key
    if ($null -eq $value -or ($key -eq 'opacity' -and ($value -as [double]) -ge 100) -or ($key -eq 'useAcrylic' -and -not $value)) { continue }
    "profiles.defaults $key $value"
  }
  return (@($found) -join ', ')
}
$cfgJson = $cfg | ConvertTo-Json -Depth 10
# Writes the demo's settings file, opens its tab ($wtLine), finds its window ($h) and lets the TUI draw.
function Open-Demo {
  [IO.File]::WriteAllText($settings, $cfgJson, (New-Object Text.UTF8Encoding $false))
  Start-Process $wtExe -ArgumentList $wtLine
  $script:h = [IntPtr]::Zero
  for ($i = 0; $i -lt [Math]::Max(15, $Wait) -and $script:h -eq [IntPtr]::Zero; $i++) {
    Start-Sleep -Seconds 1; $script:h = [LiveW]::Find($title) }
  $script:opened = Get-Date
  # Let the TUI draw: 5 s at least. Why under 15 s (#440): a line a session shows only for its first seconds was gone by
  # a capture at 15 s; Wait-BootCanary holds the stop instead.
  Start-Sleep -Seconds ([Math]::Max(5, [Math]::Min($Wait, 60)))
}
# Why held: a launch killed within 10 s of its first frame is a strike, and two strikes turn fullscreen off on this
# machine until /tui fullscreen or an update (2.1.310), so a demo stops only once it has run 15 s from its window.
function Wait-BootCanary {
  if (-not $script:opened) { return }
  $left = [int][Math]::Ceiling(15 - ((Get-Date) - $script:opened).TotalSeconds)
  if ($left -gt 0) {
    Write-Output "holding the demo $left s more before its stop, past the fullscreen boot canary"
    Start-Sleep -Seconds $left
  }
}
# The Terminal profile the demo's tab reported (profile_id.py), or '' while it reported none.
function Read-TabProfile {
  try { if (Test-Path -LiteralPath $profileMarker) { return ([IO.File]::ReadAllText($profileMarker)).Trim() } } catch { }
  return ''
}
# Why a profile of the capture's own (PR #352 review): -Background adds one entry to the list, a fresh guid with the token as
# its name, as text, so the file's comments stay, and the finally below takes out that entry alone, so anyone's edits
# meanwhile stay too. The guid opens the tab, and Terminal hands it to the session as WT_PROFILE_ID. Added just before
# the try, so nothing that can fail comes between the add and the finally that takes it out.
# Why the theme files are saved and put back (PR #360 review; the owner's decision of 2026-12-21, #488): a plugin the
# demo loads, the user's own installed ones among them, may write theme files in the user's own config folder for the
# demo's background, and every user session on such a theme redraws in it. Each file's bytes in themes\, or its
# absence, are saved here, before the demo, and the finally below puts each back as it was, however the capture ends,
# whatever plugin wrote it. The folder ($configDir) is the one the demo's engine and plugins read.
# Why a new file stays (PR #493 review): the owner may make a theme file in his own session while a capture runs, which
# the capture cannot tell from the demo's, so it leaves each file that was not there before and names it.
$themeDir = Join-Path $configDir 'themes'
# The theme files in $themeDir now.
function Get-ThemeFiles {
  @(Get-ChildItem -LiteralPath $themeDir -File -Force -ErrorAction SilentlyContinue)
}
$themesBefore = @{}
try { foreach ($file in Get-ThemeFiles) { $themesBefore[$file.Name] = [IO.File]::ReadAllBytes($file.FullName) } }
catch {
  Write-Output "refused: the theme files in $themeDir cannot be saved to put back after the demo: $($_.Exception.Message)"
  exit 1
}
# Puts each theme file that was there before the demo back as it was, setting $themesLeft when one could not be, and
# names each new one, left in place.
function Restore-ThemeFiles {
  $now = @(Get-ThemeFiles)
  $names = @(@($now | ForEach-Object { $_.Name }) + @($themesBefore.Keys) | Sort-Object -Unique)
  foreach ($themeName in $names) {
    $path = Join-Path $themeDir $themeName
    try {
      if (-not $themesBefore.ContainsKey($themeName)) {
        Write-Output "left $themeName in ${themeDir}: it was not there before the demo"
        continue
      }
      $was = $themesBefore[$themeName]
      $is = if (Test-Path -LiteralPath $path -PathType Leaf) { [IO.File]::ReadAllBytes($path) } else { $null }
      if ($null -eq $is -or [Convert]::ToBase64String($is) -cne [Convert]::ToBase64String($was)) {
        if (-not (Test-Path -LiteralPath $themeDir -PathType Container)) { [void](New-Item -ItemType Directory -Path $themeDir) }
        [IO.File]::WriteAllBytes($path, $was)
        Write-Output "put back $themeName in $themeDir as it was before the demo"
      }
    } catch {
      $script:themesLeft = $true
      Write-Output "could not put back $themeName in ${themeDir}: $($_.Exception.Message). Report it to the lead."
    }
  }
}
$themesLeft = $false
# Why under the machine-wide lock (#375, spec #361): an install and other captures edit Terminal's settings too, so a
# capture holds the lead plugin's lock for each of its two edits, the add and the removal, and one that comes second
# waits its turn. Why only while it edits (#431, C16; a profile too since #440): a merge or an install waits for an
# edit, never a whole capture, and captures started together run together, each in entries of its own.
# lock_hold.py, run under machine_lock.py, holds it until its input closes: here, once the edit is done, or as this
# process ends, a crash included.
$lockProcess = $null
# Takes the lock, waiting while another command holds it (machine_lock.py says so on stderr), at most $seconds when
# that is above 0; '' once it is held, else why not.
function Lock-Terminal([int]$seconds = 0) {
  $python = @(Get-Command python -CommandType Application -ErrorAction SilentlyContinue)
  if (-not $python.Count) { return 'no python is on PATH' }
  $lock = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..\..\plugins\lead\scripts\machine_lock.py'))
  $psi = New-Object Diagnostics.ProcessStartInfo $python[0].Source
  $psi.Arguments = '-I -S "{0}" "{1}" -I -S "{2}" livecheck-{3}' -f $lock, $python[0].Source,
    (Join-Path $PSScriptRoot 'lock_hold.py'), $token
  $psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true
  try { $script:lockProcess = [Diagnostics.Process]::Start($psi) } catch { return "python did not start: $($_.Exception.Message)" }
  $read = $script:lockProcess.StandardOutput.ReadLineAsync()
  if ($seconds -gt 0 -and -not $read.Wait($seconds * 1000)) {
    # Given up by closing its input, as Unlock-Terminal releases a held lock, without waiting for it: lock_hold.py
    # then ends the moment machine_lock.py runs it, so a lock taken later is freed at once, and machine_lock.py gives
    # up its wait itself once this process is gone. No stray holder is left.
    try { $script:lockProcess.StandardInput.Close() } catch { }
    $script:lockProcess = $null
    return "the machine-wide lock was not free within $seconds s"
  }
  $said = $read.Result
  if ($said -cne 'held') { Unlock-Terminal; return "$lock did not take it (its error is above)" }
  return ''
}
function Unlock-Terminal {
  if (-not $script:lockProcess) { return }
  try { $script:lockProcess.StandardInput.Close(); [void]$script:lockProcess.WaitForExit(10000) } catch { }
  $script:lockProcess = $null
}
# Why a note per capture (#431, the owner's case 2; its profile, #440): livecheck-<token>.owner in the temp folder holds
# the pid and start time of the capture whose profile is named livecheck-<token>, so another capture tells one still
# running (that process, started then) from a leftover (none, or the pid used again). stop-demo.ps1 leaves it, as the
# profile outlives the demo's stop. Why a second line, "left" (PR #465 review): a removal that could not run (the lock
# not free within its wait, the file unwritable) leaves the profile as the capture added it, so the note stays, saying
# so, and the next capture takes it out rather than refusing every capture after it.
function Get-OwnerNote([string]$name) { Join-Path ([IO.Path]::GetTempPath()) "$name.owner" }
$ownerNote = Get-OwnerNote "livecheck-$token"
# A capture's own profile name: livecheck- and its 32-hex token.
$captureName = '^livecheck-[0-9a-f]{32}$'
# The lines of the note of the capture whose entries are named $name, or none.
function Read-OwnerNote([string]$name) {
  try { return @(([IO.File]::ReadAllText((Get-OwnerNote $name))).Trim() -split '\r?\n') } catch { return @() }
}
function Test-InUse([string]$name) {
  try {
    $said = "$(@(Read-OwnerNote $name)[0])".Trim() -split ' '
    $them = Get-Process -Id ([int]$said[0]) -ErrorAction Stop
    return "$($them.StartTime.ToUniversalTime().Ticks)" -ceq $said[1]
  } catch { return $false }   # no note, a pid no process has, or one whose start cannot be read: a leftover
}
# Whether a gone capture's note says its removal left its profile in (a second line, "left").
function Test-LeftByNote([string]$name) { "$(@(Read-OwnerNote $name)[1])" -match '^left\b' }
# The temporary profiles in Terminal's settings $doc, each as @{ Kind; Name }, whose names are a capture's: those whose
# capture still runs (InUse), else those whose capture's note says its removal left them (Stranded), else the rest.
function Get-WtCaptureEntries($doc) {
  if (-not $doc) { return @() }
  $found = @(@(if ($doc.profiles -is [array]) { $doc.profiles } else { $doc.profiles.list }) |
    ForEach-Object { @{ Kind = 'profile'; Name = "$($_.name)" } })
  return @($found | Where-Object { $_.Name -cmatch $captureName } | ForEach-Object {
    $_.InUse = Test-InUse $_.Name
    $_.Stranded = -not $_.InUse -and (Test-LeftByNote $_.Name)
    $_ })
}
$tabProfile = ''
$entries = @()   # the records of the temporary entries this capture adds (New-WtRecord)
if ($tempProfile) {
  Write-Output "-Background edits ${wtFile}: taking this PC's machine-wide lock first"
  $why = Lock-Terminal
  if ($why) {
    Write-Output "refused: -Background edits Terminal's settings only under this PC's machine-wide lock, and $why."
    exit 1
  }
  $wtDoc = try { ConvertFrom-Wt ([IO.File]::ReadAllText($wtFile)) } catch { $null }   # unread, the add below fails
  $found = @(Get-WtCaptureEntries $wtDoc)
  # Why refused (PR #352 review): another capture's profile whose capture is gone, and whose note does not say its
  # removal left it, stopped before taking it out (killed, or cut off), and is named for the lead to take out. Why
  # another running capture's is no refusal (#440, over the owner's case 2 of 2026-12-19): each tab draws from a
  # profile of its own, so captures started together run together.
  $left = @($found | Where-Object { -not $_.InUse -and -not $_.Stranded })
  if ($left.Count) {
    Unlock-Terminal
    Write-Output ("refused: $wtFile already holds a capture's temporary $($left[0].Kind) $($left[0].Name), whose capture " +
      'is gone: it stopped before taking it out. Report it to the lead.')
    exit 1
  }
  # The profiles a gone capture's removal left in, taken out in this capture's own write (Test-LeftByNote).
  $stranded = @($found | Where-Object { $_.Stranded } | ForEach-Object {
    New-WtRecord $_.Kind $profileLists 'name' $_.Name '' '' $_.Name })
  # Noted before the add, under the lock, so no other capture sees a profile without its note.
  $me = Get-Process -Id $PID
  [IO.File]::WriteAllText($ownerNote, "$PID $($me.StartTime.ToUniversalTime().Ticks)")
  $profileGuid = '{' + [guid]::NewGuid().ToString() + '}'
  # The temporary profile: the picked scheme and the title's suppression, as the tab keeps them (#440).
  $ownTab = [ordered]@{ guid = $profileGuid; name = "livecheck-$token"; colorScheme = $scheme
    tabTitle = $title   # the title the capture and stop-demo.ps1 find the window by, should wt's --title go
    suppressApplicationTitle = $true }
  $entries += New-WtRecord 'profile' $profileLists 'guid' $profileGuid ($ownTab | ConvertTo-Json -Compress) `
    '            ' "livecheck-$token ($profileGuid)"
  # Why refused here (PR #352 review): a file without a profiles list, or changed since it was read above, gets nothing
  # written rather than an entry outside any list, and wt is never asked for a profile its settings lack. The leftovers'
  # removal and the add go in one write.
  $added = Update-WtFile {
    param($t)
    $taken = Remove-WtEntries $t $stranded
    $done = Add-WtEntries $(if ($null -ne $taken.Text) { $taken.Text } else { $t }) $entries
    $done.Taken = $taken
    return $done
  }
  if ($null -eq $added.Text) {
    Remove-Item -LiteralPath $ownerNote -ErrorAction SilentlyContinue
    Unlock-Terminal
    Write-Output "refused: $wtFile has no $($added.Missing) for -Background to add its temporary entry to; nothing was written."
    exit 1
  }
  foreach ($record in $stranded) {
    if (@($added.Taken.Gone) -contains $record) { continue }   # someone else took it out meanwhile
    Write-Output ("took temporary $($record.Kind) $($record.Name) out of ${wtFile}: a capture's removal had left it, " +
      'its note said')
  }
  foreach ($name in @($stranded | ForEach-Object { $_.Name } | Select-Object -Unique)) {
    Remove-Item -LiteralPath (Get-OwnerNote $name) -ErrorAction SilentlyContinue
  }
  foreach ($record in $entries) { $record.Added = $true }
  $tabProfile = $profileGuid
  $expectGuid = $profileGuid
  Write-Output "temporary profile livecheck-$token, scheme $scheme, in $wtFile"
  Unlock-Terminal
}
# Why one try from the settings file on: whatever fails after it, the demo is stopped and the file removed.
try {
  # Why --no-chrome (2026-11-30): outside bypass, startup stops on the Claude in Chrome dialog, and its answer is
  # written to the global ~/.claude.json, so a demo could turn Chrome on in the user's own sessions.
  $wtArgs = @('-w', 'new', '--size', "$Columns,$Rows", '--title', $title, '--suppressApplicationTitle', '-d', $dir)
  # Why --profile (#351): a bare tab takes profiles.defaults, whatever defaultProfile names.
  if ($tabProfile) { $wtArgs += '--profile', $tabProfile }   # new-tab options, so before the command line
  if ($scheme) { $wtArgs += '--colorScheme', $scheme }
  $wtArgs += 'claude.exe', '--no-chrome', '--permission-mode', $Mode, '--settings', $settings
  if ($probeDir) { $wtArgs += '--plugin-dir', $probeDir }   # a probe plugin, beside the installed ones
  if ($Agent) { $wtArgs += '--agent', $Agent }
  $wtArgs += $launch
  # Why the appended prompt (2026-11-30): a prompted demo loaded the rules of the folder it ran in and took up that
  # session's work. It answers in one line, so the screenshot shows the turn and nothing else runs.
  # Why --disallowedTools Agent (#119): dontAsk let an unlisted Agent call run (2.1.332), its subagent unguarded; the
  # list takes every word up to the next option, so it stays before --append-system-prompt.
  # Why these rules for -Tools (#236): dontAsk refuses a Read or Edit no allow rule lists (2.1.332), so the file tools
  # reach the project folder alone, and a subagent inherits the session's rules; Agent and SendMessage are what an
  # agent row's check needs. Deny rules hold in any permission mode: no shell, so no push, and no web.
  # Why TaskStop (#411): a turn ends an agent it started, so the picture shows a subagent ended by it; it is no shell,
  # web or file tool, so the demo still reads and writes its project folder alone.
  if ($turns -and $Tools) {
    $folder = "//c/dev/livecheck-scratch/$Lead/$Project/**"
    $wtArgs += '--allowedTools', 'Agent', 'SendMessage', 'TaskStop', "Read($folder)", "Edit($folder)"
    $wtArgs += '--disallowedTools', 'Bash', 'PowerShell', 'Monitor', 'WebFetch', 'WebSearch'
    $wtArgs += '--append-system-prompt', ('This session is a screenshot demo in a scratch folder. Do what the ' +
      'user''s prompt asks with the tools it names, then end your turn with one line of plain text. ' +
      'Load no skill and ask no question.')
  } elseif ($turns) {
    $wtArgs += '--disallowedTools', 'Agent'
    $wtArgs += '--append-system-prompt', ('This session is a screenshot demo. Answer the user''s prompt in one line ' +
      'of plain text and end your turn. Call no tool, load no skill and ask no question.')
  }
  if ($firstPrompt) { $wtArgs += $firstPrompt }
  $wtLine = ($wtArgs | ForEach-Object { ConvertTo-WtArg $_ }) -join ' '
  Open-Demo
  # Why checked (PR #352 review): a tab that missed its profile draws in profiles.defaults, which reads as what the
  # demo draws. One more tab after 10 s, as a running Terminal reloads a changed settings.json after a delay; with no
  # wait at all, a tab took its temporary profile at once in 3 of 3 runs (Terminal 1.25.3131.0, 2026-12-16).
  if ($h -ne [IntPtr]::Zero -and $expectGuid) {
    $got = Read-TabProfile
    if ($got -ne $expectGuid) {
      Write-Output "the demo tab reported Terminal profile '$got', not ${expectGuid}: opening it once more in 10 s"
      Wait-BootCanary
      try { & $stopScript -Token "livecheck-$token" } catch { Write-Output "stop-demo.ps1 failed: $($_.Exception.Message)" }
      Start-Sleep -Seconds 10
      Open-Demo
      $got = Read-TabProfile
    }
    if ($h -ne [IntPtr]::Zero -and $got -ne $expectGuid) {
      $tabMissed = $true
      Write-Output ("capture failed: the demo tab reported Terminal profile '$got', not $expectGuid (-Background " +
        "'$Background'), twice. " +
        'Terminal did not open it in that profile, so no picture was taken: this is the capture failing, not the demo.')
    } elseif ($h -ne [IntPtr]::Zero) { Write-Output "the demo tab is in Terminal profile $got, as asked" }
  }
  if ($h -eq [IntPtr]::Zero) { Write-Output 'window not found' }
  elseif (-not $tabMissed) {
    if ($Then) { Send-Then; if ($thenEnded) { Start-Sleep -Seconds 2 } }   # 2 s for the TUI to draw the second turn
    [void][LiveW]::ShowWindow($h, 4)   # SW_SHOWNOACTIVATE
    # Why checked (#435, C20): wt sizes the window for -Rows (the wiki's shared/notes/windows/2026-12-19-wt-size-row-cap.md,
    # item 1), but Windows caps its height at the tallest this screen allows (SM_CYMAXTRACK), so a window cut there
    # holds fewer rows than asked, and the capture fails rather than pass a short picture.
    $windowRect = New-Object LiveW+RECT; [void][LiveW]::GetWindowRect($h, [ref]$windowRect)
    $windowHeight = $windowRect.B - $windowRect.T
    if ($windowHeight -ge [LiveW]::GetSystemMetrics(60)) {   # SM_CYMAXTRACK
      $rowsShort = $true
      # Why said (PR #460 review): a -Keep capture that exits 1 leaves its demo running, as every -Keep exit does.
      $kept = if ($Keep) { ' The -Keep demo is still running: stop it with the line below.' } else { '' }
      Write-Output ("capture short: Windows cut the window at $windowHeight px, the tallest this screen allows, and it " +
        "holds fewer than the $Rows -Rows asked. Ask fewer rows. The PNG is kept, to look at.$kept")
    }
    # Why made here (#496): GDI+ saves into no folder that is not there, and two live checks lost a run to it; only once
    # a picture is to be taken, so a refused capture, or one whose window or tab profile was missed, makes none.
    if ($pictureFolder) { [void][IO.Directory]::CreateDirectory($pictureFolder) }
    $r = New-Object LiveW+RECT; [void][LiveW]::GetWindowRect($h, [ref]$r)
    $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
    $g = [System.Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
    [void][LiveW]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose()
    if ($Background) {
      $data = $bmp.LockBits((New-Object Drawing.Rectangle 0, 0, $bmp.Width, $bmp.Height), 'ReadOnly', 'Format32bppArgb')
      $pixels = New-Object byte[] ($data.Stride * $data.Height)
      [Runtime.InteropServices.Marshal]::Copy($data.Scan0, $pixels, 0, $pixels.Length); $bmp.UnlockBits($data)
      $common = '{0:X6}' -f [LiveW]::Common($pixels)
      if ($common -cne $schemes[$scheme]) { $offBack = "#$common" }
    }
    $bmp.Save($picture); $bmp.Dispose()
    Write-Output "saved $picture $($r.R - $r.L)x$($r.B - $r.T)"
    # Why only a warning (PR #439 review): a profile's own settings may draw over any scheme's background by design,
    # which failed no capture before.
    if ($offBack) {
      $off = "the picture's most common colour is $offBack, not #$($schemes[$scheme]), the background of Windows " +
        "Terminal scheme $scheme"
      $over = Get-OverBackground
      $cause = if ($over) { "the profile settings $over draw over it" } else {
        "a profile's opacity, acrylic, own background or image may draw over it" }
      Write-Output "warning: ${off}: $cause. Measure with contrast.py against the colour the window shows."
    }
    $saved = $true
  }
} finally {
  Remove-Item -LiteralPath $startMarker -ErrorAction SilentlyContinue   # read only by Send-Then, kept demo or not
  # One stop for the demo, the script's: only the claude.exe carrying this token, then WM_CLOSE to its window.
  # The absolute path, so the kept demo's stop command works from any folder.
  if ($Keep) { Write-Output "kept: stop it with pwsh -NoProfile -File '$stopScript' -Token livecheck-$token" }
  else {
    Wait-BootCanary
    # Why caught: the PNG is the result. A stop that goes wrong is reported, and the capture still counts.
    try { & $stopScript -Token "livecheck-$token" } catch { Write-Output "stop-demo.ps1 failed: $($_.Exception.Message)" }
  }
  # After the stop, so the demo never draws without its entries; all of them in one write, under the lock again.
  $added = @($entries | Where-Object { $_.Added })
  if ($added.Count) {
    # Why bounded (PR #439 review): a merge or an install can hold the lock past the caller's tool timeout, which would
    # kill this capture mid-wait with nothing said; the skill states the bound, so a caller sets its timeout past it.
    # Why 900 s (PR #493 review): a whole python tests/run.py holds the lock its run (#487), up to about 10 minutes under
    # load, so the removal outlasts one with margin. LIVECHECK_LOCK_WAIT, in seconds, sets another (the tests' short one).
    $lockWait = if ("$env:LIVECHECK_LOCK_WAIT" -match '^[1-9][0-9]{0,4}$') { [int]$env:LIVECHECK_LOCK_WAIT } else { 900 }
    $names = @($added | ForEach-Object { "temporary $($_.Kind) $($_.Name)" }) -join ' and '
    Write-Output "taking this PC's machine-wide lock, waiting at most $lockWait s, to take $names out of $wtFile"
    $why = Lock-Terminal $lockWait
    $taken = @{ Gone = @() }
    if (-not $why) { try { $taken = Update-WtFile { param($t) Remove-WtEntries $t $added } } catch { $why = $_.Exception.Message } }
    foreach ($record in $added) {
      $named = "temporary $($record.Kind) $($record.Name)"
      # Why a miss a failure, said as it is (PR #352 review; PR #439 review): this capture wrote the entry, so where it
      # is not found someone took it out or changed it, which leaves nothing of the capture's, so "stays in" is said
      # only of an entry that does.
      if ($why) {
        $record.Left = $true
        Write-Output ("$named stays in ${wtFile}: $why. The next capture that edits Terminal's settings takes it out, " +
          'as this capture notes; report it to the lead.')
      } elseif (@($taken.Gone) -contains $record) {
        $record.Left = $true
        Write-Output ("$named is not in $wtFile any more: someone took it out or changed its $($record.Key), so the " +
          "capture took no $($record.Kind) out. Report it to the lead.")
      } else { Write-Output "took $named out of $wtFile" }
    }
    if ($why) {
      # Noted for the next capture (Test-LeftByNote): the profile stays in, as added.
      try { [IO.File]::AppendAllText($ownerNote, "`nleft profile") } catch { }
    } else { Remove-Item -LiteralPath $ownerNote -ErrorAction SilentlyContinue }   # an entry left now is a leftover
  }
  Unlock-Terminal   # after the removals, so no entry outlives the lock
  # After the stop, so the demo writes no theme after the files are put back; a kept demo runs on, and draws in them.
  Restore-ThemeFiles
  if ($Keep) { Write-Output 'the kept demo now draws in the theme files as they were before it, and in those it left' }
}
if (-not $saved -or ($Then -and -not $thenEnded) -or $rowsShort -or @($entries | Where-Object { $_.Left }).Count -or $themesLeft) { exit 1 }
exit 0
