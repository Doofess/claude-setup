param([Parameter(Mandatory)][string]$Out, [int]$Columns = 120, [int]$Rows = 30, [string]$Prompt = '',
      [string]$Worktree = '', [string]$Mode = '', [int]$Wait = 20, [string]$PluginDir = '', [string]$Agent = '',
      [string]$Then = '', [int]$TurnWait = 180, [string]$Project = '', [string]$Lead = '',
      [ValidateSet('lead', 'designer')][string]$Launcher = '',
      [string]$Background = '', [string]$Profile = '', [string]$Font = '', [int]$FontSize = 0, [string]$Theme = '',
      [switch]$ForegroundAgents,
      [switch]$NoColor, [switch]$Tools, [switch]$Shell, [switch]$Keep, [int]$Frames = 1, [int]$Interval = 200,
      [int]$BurstAfter = 0, [string]$Keys = '', [string]$Flags = '')
# Starts a demo claude.exe in its own Windows Terminal window, captures it with PrintWindow, then stops only that
# claude.exe through stop-demo.ps1 (with -Keep, prints the stop command instead).
$ErrorActionPreference = 'Stop'
# Why -Out read once, as PowerShell reads a path (PR #498 review): .NET and GDI+ read one against .NET's current folder,
# not the caller's location, and take ~ or a drive such as HKCU: as a folder's name, so the picture's folder, made as it
# is saved, would land where no one asked. $picture is the one path the folder, the save and a burst's frames come from.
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
# in the config folder's themes, so anything else is a typo no demo could draw. Why custom:<plugin>:<slug> (#434,
# C18): a plugin's <slug>.json, under the name the engine gives the plugin, kebab-case as --strict wants, and no
# marketplace name (2.1.353, probed: the wiki's shared/notes/claude-code/2026-12-20-plugin-theme-id-2.1.353.md).
if ($Theme -and $Theme -cnotmatch '^(custom:([a-z0-9]+(-[a-z0-9]+)*:)?)?[A-Za-z0-9][A-Za-z0-9_-]*\z') {
  Write-Output ("refused: -Theme takes a built-in theme's name (dark, light), custom:<slug> or a plugin's " +
    "custom:<plugin>:<slug>, not '$Theme'.")
  exit 1
}
# Why not both (#364): no theme applies under NO_COLOR, so the picture could not show it.
if ($NoColor -and $Theme) {
  Write-Output 'refused: no theme applies under NO_COLOR, so -NoColor draws none: pass -NoColor or -Theme, not both.'
  exit 1
}
# Why a size (#435, C19): Windows caps a window's height (SM_CYMAXTRACK), so a taller capture fits more rows in that
# height with a smaller font, in -Font's temporary profile. Whole points from 6 to 36: Terminal's docs give the size
# as a whole number, and a smaller one reads as no text.
$sized = $PSBoundParameters.ContainsKey('FontSize')
if ($sized -and ($FontSize -lt 6 -or $FontSize -gt 36)) {
  Write-Output "refused: -FontSize takes a font size of 6 to 36 points, not $FontSize."
  exit 1
}
# The words given, the empty ones left out, joined with $with: the options a message names, of those passed.
function Join-Given([string]$with) { @($args | Where-Object { "$_" }) -join $with }
$ownProfile = [bool]($Font -or $sized)   # whether the tab draws in a font of its own, in a temporary profile
$ownName = Join-Given ' and ' $(if ($Font) { '-Font' }) $(if ($sized) { '-FontSize' })
# Why one of the two (#351): -Font and -FontSize open the tab in a profile of their own.
if ($ownProfile -and $Profile) {
  Write-Output "refused: $ownName opens the demo in a temporary profile of its own: pass $ownName or -Profile, not both."
  exit 1
}
# Why not with -Keep (PR #352 review): the temporary profile goes as the capture ends, and a kept demo would outlive it.
if ($ownProfile -and $Keep) {
  Write-Output "refused: $ownName takes its temporary profile out as the capture ends, so a -Keep demo would outlive it."
  exit 1
}
# Why bounded (#388): a burst of an animation runs inside a held turn (hold.py ends a hold after 300 s) and inside the
# capture's tool timeout, so it lasts at most 29 x 2 s; frames closer than 50 ms are closer than saving one takes.
if ($Frames -lt 1 -or $Frames -gt 30) {
  Write-Output "refused: -Frames takes 1 to 30 frames, not $Frames."
  exit 1
}
if ($Interval -lt 50 -or $Interval -gt 2000) {
  Write-Output "refused: -Interval takes 50 to 2000 ms between a burst's frames, not $Interval."
  exit 1
}
# Why -Interval needs a burst: it spaces frames, so with one frame it would change nothing the capture shows.
if ($PSBoundParameters.ContainsKey('Interval') -and $Frames -lt 2) {
  Write-Output 'refused: -Interval spaces a burst''s frames: pass -Frames 2 or more with it.'
  exit 1
}
# Why -BurstAfter (#388 live check on c3a6cdf): a burst that follows the second turn's end shows no frame of it running,
# so -BurstAfter starts the burst that many seconds after -Then is typed, while the turn runs. It times a burst from a
# typed turn, so it needs both, and a -Then that runs a turn (/context runs none); bounded as -TurnWait's share of it.
$burstEarly = $PSBoundParameters.ContainsKey('BurstAfter')
if ($burstEarly -and ($Frames -lt 2 -or -not $Then -or $Then.Trim() -ceq '/context' -or $BurstAfter -lt 0 -or
    $BurstAfter -gt 60)) {
  Write-Output ('refused: -BurstAfter starts a burst 0 to 60 s after -Then is typed, during the turn it runs: pass ' +
    "-Frames 2 or more and a -Then that runs a turn (not /context) with it, and 0 to 60, not $BurstAfter.")
  exit 1
}
# Why a list (#444): a claude flag can widen what the demo reaches, so -Flags passes only the ones listed here, each
# probed to change what the window draws and nothing else; --verbose shows the transcript in full (2.1.353, observed).
$launchFlags = @('--verbose')
# Why each of these is refused, the reason printed beside it; any other flag is off the list until probed. A reason
# several flags share is one variable, named for what they do.
$allowList = 'the capture sets the demo''s tool rules itself (-Tools, -Shell), and an allow rule widens a turn'
$denyList = 'the capture sets the demo''s tool rules itself, and a tool list takes the words after it'
$printSession = 'a print session draws no window to capture, and runs past the turn checks'
$pastSession = 'it opens a past session of the folder, someone''s real work, in the demo'
$flagRefusals = [ordered]@{
  '--dangerously-skip-permissions' = 'it runs every tool call unasked, past the dontAsk mode a turn runs in'
  '--allow-dangerously-skip-permissions' = 'it lets the session switch to bypassing every permission check'
  '--permission-mode' = 'the capture sets the permission mode itself (-Mode), and holds a turn to dontAsk'
  '--add-dir' = 'it gives the file tools a folder past the demo''s own'
  '--settings' = 'the capture writes the demo''s one settings file; another would add hooks, allow rules or env'
  '--setting-sources' = 'it changes which settings files load, the capture''s own among them'
  '--mcp-config' = 'it starts MCP servers, tools past the demo''s own'
  '--plugin-dir' = 'it loads a plugin with its hooks and tools: pass a probe plugin as -PluginDir, a branch''s launcher plugins with -Worktree'
  '--allowedTools' = $allowList
  '--allowed-tools' = $allowList
  '--disallowedTools' = $denyList
  '--disallowed-tools' = $denyList
  '--tools' = 'the capture sets the demo''s tool rules itself (-Tools, -Shell)'
  '--agent' = 'the capture starts an agent itself (-Agent, -Launcher), and counts its first turn'
  '--agents' = 'it defines agents a turn could start, with tools and modes of their own'
  '--system-prompt' = 'it replaces the system prompt, the capture''s note that keeps a turn to one line among it'
  '--append-system-prompt' = 'the capture appends the demo''s own system prompt, which keeps a turn to one line'
  '--chrome' = 'it undoes --no-chrome, and the Chrome dialog writes its answer to the user''s ~/.claude.json'
  '--ide' = 'it connects the demo to an IDE, a reach past its window'
  '-p' = $printSession
  '--print' = $printSession
  '--resume' = $pastSession
  '-r' = $pastSession
  '--continue' = $pastSession
  '-c' = $pastSession
  '--fork-session' = $pastSession
}
# Why a name without its -- counts as the flag: under pwsh -File, -Flags --verbose binds --verbose as a parameter.
$flagList = @($Flags -split '[\s,]+' | Where-Object { $_ } | ForEach-Object { if ($_.StartsWith('-')) { $_ } else { "--$_" } })
foreach ($flag in $flagList) {
  if ($launchFlags -ccontains $flag) { continue }
  $name = ($flag -split '=', 2)[0]
  $why = if ($flagRefusals.Contains($name)) { $flagRefusals[$name] } else {
    "it is not on the list of flags a demo takes ($($launchFlags -join ', ')); a flag joins it once probed to widen nothing" }
  Write-Output "refused: -Flags $flag is not passed: $why."
  exit 1
}
# Why named keys alone (#444): type_prompt.py holds the list, so a key that could type a prompt or change the demo's
# mode is refused here, with the keys it takes, before a window starts. Why its names (PR #446 review): it is the one
# parser of them, and prints each it takes, lowercased, one a line.
$keyList = @()
if ($PSBoundParameters.ContainsKey('Keys')) {
  $keyCheck = @(& python -I -S (Join-Path $PSScriptRoot 'type_prompt.py') --check $Keys)
  if ($LASTEXITCODE -ne 0) { Write-Output "$keyCheck"; exit 1 }
  $keyList = @($keyCheck | Where-Object { $_ })
}
# Why not with -BurstAfter (#444): that burst is taken while -Then's turn runs, and keys follow a turn's end.
if ($keyList.Count -and $burstEarly) {
  Write-Output 'refused: -Keys are pressed once the last turn ends, and -BurstAfter captures while it runs: pass one.'
  exit 1
}
$token = [guid]::NewGuid().ToString('N')
$scheme = ''
$ownScheme = "livecheck-$token"
$addScheme = $false   # whether the pick is the capture's own scheme, added to Terminal's settings for this run
if ($Background) {
  # Why these (#320): Windows Terminal's bundled schemes since 1.0 (its defaults.json), so each name exists on any PC.
  # The nearest background wins, the first of a tie; none is #f6f5f3, which gets One Half Light (#FAFAFA).
  # Why one of the capture's own, last (#431, C15, C17): no bundled scheme is near #d0d0d0 (Solarized Light's #FDF6E3
  # was its pick), so the capture adds one for the run, named by its token as -Font names its profile; last, so a tie
  # goes to a bundled one.
  $schemes = [ordered]@{ 'Campbell' = '0C0C0C'; 'Campbell Powershell' = '012456'; 'Vintage' = '000000';
    'One Half Dark' = '282C34'; 'One Half Light' = 'FAFAFA'; 'Solarized Dark' = '002B36'; 'Solarized Light' = 'FDF6E3';
    'Tango Dark' = '000000'; 'Tango Light' = 'FFFFFF'; $ownScheme = 'D0D0D0' }
  $want = $Background.TrimStart('#')
  $best = [double]::MaxValue
  foreach ($name in $schemes.Keys) {
    $distance = 0
    foreach ($i in 0, 2, 4) {
      $distance += [Math]::Pow([Convert]::ToInt32($want.Substring($i, 2), 16) - [Convert]::ToInt32($schemes[$name].Substring($i, 2), 16), 2)
    }
    if ($distance -lt $best) { $best = $distance; $scheme = $name }
  }
  $addScheme = $scheme -ceq $ownScheme
  $whose = if ($addScheme) { ", the capture's own, added to Terminal's settings for this run" } else { '' }
  Write-Output "background ${Background}: Windows Terminal scheme $scheme (#$($schemes[$scheme]))$whose"
}
# Why not with -Keep (#431, C16): the capture's own scheme goes as the capture ends, and a kept demo would outlive it.
if ($addScheme -and $Keep) {
  Write-Output ("refused: -Background $Background draws on a scheme of the capture's own, which it takes out as it " +
    'ends, so a -Keep demo would outlive it.')
  exit 1
}
# Why the tab's look and title in a temporary profile (#440): each write to Terminal's settings reloads them, and the
# reload rebuilds every open tab from its profile alone, dropping the --colorScheme and --suppressApplicationTitle wt
# started it with (Terminal 1.25.3131.0's TerminalPaneContent::UpdateSettings; the wiki's
# shared/notes/windows/2026-12-20-wt-reload-open-tab.md), so claude.exe's own title replaced the one this capture
# finds the window by. A -Font, -FontSize or -Background capture (PR #465 review: a bundled scheme's
# too) opens its tab in a profile of its own holding them, but beside -Profile, whose tab is that profile's, and beside
# -Keep, whose demo would outlive it (a bundled scheme's tab then keeps wt's flags alone).
$tempProfile = [bool]($ownProfile -or ($Background -and -not $Profile -and -not $Keep))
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
# The lists a capture adds to: profiles.list, or profiles itself in the older layout, and schemes.
$profileLists = '/profiles/list', '/profiles'
$schemeLists = , '/schemes'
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
# The text without the member whose value is the list $paths names, key and all, as the capture added it; $null where
# there is none, or the list holds anything, as an entry or a comment there is someone else's.
function Remove-WtMember([string]$t, [string[]]$paths) {
  $open = Find-WtList $t $paths
  if ($open -lt 0) { return $null }
  $end = Get-WtEnd $t $open
  if ($end -ge $t.Length -or $t.Substring($open + 1, $end - $open - 1).Trim()) { return $null }
  # Back from the [ over the colon to the key's opening quote: a key the capture wrote holds no quote of its own.
  $k = $open - 1; while ($k -ge 0 -and [char]::IsWhiteSpace($t[$k])) { $k-- }
  if ($k -lt 0 -or $t[$k] -ne ':') { return $null }
  $k--; while ($k -ge 0 -and [char]::IsWhiteSpace($t[$k])) { $k-- }
  if ($k -lt 1 -or $t[$k] -ne '"') { return $null }
  $k = $t.LastIndexOf('"', $k - 1)
  if ($k -lt 0) { return $null }
  return Remove-WtSpan $t $k $end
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
# Each temporary entry a capture adds to Terminal's settings is one record (#440): its Kind (profile or scheme), the
# Lists it goes in (the first of them the file holds), the Key and Value it is found by, its Text and the Indent before
# it, its Name in what the capture says, and as the capture goes whether it was Added, whether the add made its list
# (Made) and whether it stays in the file (Left).
function New-WtRecord([string]$kind, [string[]]$lists, [string]$key, [string]$value, [string]$text, [string]$indent,
    [string]$name) {
  [pscustomobject]@{ Kind = $kind; Lists = $lists; Key = $key; Value = $value; Text = $text; Indent = $indent
    Name = $name; Added = $false; Made = $false; Left = $false }
}
# The text $t with each record's entry added where its list opens, the later first so an earlier one's index holds, as
# Text, and the kinds whose list the add made as Made; or no Text and the place the file lacks as Missing. The place is
# found in the very text the entry goes into, so a file changed since it was read gets nothing outside a list.
function Add-WtEntries([string]$t, [object[]]$records) {
  $nl = if ($t.Contains("`r`n")) { "`r`n" } else { "`n" }
  $inserts = @{}   # each list's opening index: the text to insert after it
  $made = @()
  foreach ($record in $records) {
    $open = Find-WtList $t $record.Lists
    if ($open -ge 0) { $inserts[$open] = $nl + $record.Indent + $record.Text + ','; continue }
    if ($record.Kind -cne 'scheme') { return @{ Missing = "$($record.Kind)s list" } }
    # Why a list of its own (#431, the owner's case 1): a file with no schemes gets one, first in the settings object,
    # which the removal takes out again while it holds nothing else.
    $open = Skip-WtSpace $t 0
    if ($open -ge $t.Length -or $t[$open] -ne '{') { return @{ Missing = 'settings object' } }
    $inserts[$open] = $nl + '    "schemes": [' + $nl + $record.Indent + $record.Text + $nl + '    ],'
    $made += $record.Kind
  }
  foreach ($open in @($inserts.Keys | Sort-Object -Descending)) { $t = $t.Insert($open + 1, $inserts[$open]) }
  return @{ Text = $t; Made = $made }
}
# The text $t without each record's entry, as the capture added it, and without a list the add made while nothing else
# is in it, as Text ($null where nothing changed); the records no entry there matches any more as Gone (someone took it
# out or changed it), and the kinds whose made list went as Emptied.
function Remove-WtEntries([string]$t, [object[]]$records) {
  $u = $t; $gone = @(); $emptied = @()
  foreach ($record in $records) {
    $v = Remove-WtEntry $u $record.Lists $record.Key $record.Value
    if ($null -eq $v) { $gone += $record } else { $u = $v }
    if ($record.Made) { $v = Remove-WtMember $u $record.Lists; if ($null -ne $v) { $u = $v; $emptied += $record.Kind } }
  }
  return @{ Text = $(if ($u -cne $t) { $u }); Gone = $gone; Emptied = $emptied }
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
if ($Profile -or $tempProfile -or $addScheme) {
  $asked = if ($ownProfile) { Join-Given ' ' $(if ($Font) { "-Font '$Font'" }) $(if ($sized) { "-FontSize $FontSize" }) }
  elseif ($Profile) { "-Profile '$Profile'" } else { "-Background '$Background'" }
  $terminal = Find-WtSettings
  $wtExe = $terminal.Exe; $wtFile = $terminal.File; $wtDoc = $terminal.Doc; $why = $terminal.Why
  if ($why) {
    Write-Output "refused: $asked needs the settings of the Terminal wt starts, and $why."
    exit 1
  }
  # profiles is an object holding list, or in the older layout the list itself.
  $wtList = @(if ($wtDoc.profiles -is [array]) { $wtDoc.profiles } else { $wtDoc.profiles.list })
  # Why checked first (#351): wt opens a tab whose --profile it does not know in its default profile, so the check
  # would draw in the wrong font unseen. Known: a profile has that name, or that guid in any case, as wt -p takes either.
  if ($Profile) {
    $known = @($wtList | Where-Object { "$($_.name)" -ceq $Profile -or ("$($_.guid)" -and "$($_.guid)" -eq $Profile) })
    if (-not $known.Count) {
      Write-Output ("refused: no profile in $wtFile, the settings of the Terminal wt starts, is named '$Profile' or has " +
        'it as its guid, and wt would open the tab in its default profile.')
      exit 1
    }
    # Why a guid (PR #352 review): the tab's profile is checked by the guid Terminal hands it as WT_PROFILE_ID.
    $expectGuid = "$($known[0].guid)"
    if (-not $expectGuid) {
      Write-Output ("refused: '$Profile' has no guid in $wtFile, so this check cannot tell the tab is in it. Give the " +
        'profile a guid, or use -Font.')
      exit 1
    }
  }
}
# Why -Shell needs -Tools (#430, C4, C11): it adds the shells and one fetch to -Tools' rules, whose Read rule is what
# lets Glob and Grep reach the project folder, and whose refusals (no project folder, no turn) hold for it too.
if ($Shell -and -not $Tools) {
  Write-Output 'refused: -Shell adds a narrow shell and one fetch to a -Tools demo: pass -Tools with it.'
  exit 1
}
# Why -ForegroundAgents needs -Tools (#463): only a -Tools turn may start an agent (any other turn denies Agent), so
# elsewhere it would change nothing the picture shows.
if ($ForegroundAgents -and -not $Tools) {
  Write-Output 'refused: -ForegroundAgents runs the agents a -Tools demo starts in the foreground: pass -Tools with it.'
  exit 1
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
# The probe plugin folder the demo loads (--plugin-dir), resolved once, for the theme check and the launch; a
# launcher's plugins join it in $launch below.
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
# The file of the agent named $name: the first *.md, by file name, whose frontmatter's name is $name, in the demo's
# .claude\agents, else the config folder's agents (the order the engine's docs give, which rank a project's agent over a
# user's), or '' where neither holds one. Each folder's top level alone: whether the engine reads subfolders is unprobed.
function Find-AgentFile([string]$name) {
  foreach ($folder in (Join-Path $dir '.claude\agents'), (Join-Path $configDir 'agents')) {
    $files = @(Get-ChildItem -LiteralPath $folder -Filter '*.md' -File -ErrorAction SilentlyContinue |
      Where-Object { $_.Extension -eq '.md' } | Sort-Object Name)
    foreach ($file in $files) {
      $named = Read-FrontKey $file.FullName 'name'
      if ($named -is [string] -and $named.Trim().Trim('"', "'") -ceq $name) { return $file.FullName }
    }
  }
  return ''
}
# The demo agent's initialPrompt, which runs the first turn: the lead agent's, or an -Agent's from its file (a plugin's
# agent, <plugin>:<name>, runs none); '' where it has none.
# Why read (#447): a first turn that names a wait file stops its held agent itself, so its Stop, not the hold, is its end.
$agentFile = ''
if ($Launcher -eq 'lead') { $agentFile = $leadAgent }
elseif ($Agent -and -not $Agent.Contains(':')) { $agentFile = Find-AgentFile $Agent }
$agentPrompt = if ($agentFile) { Read-FrontKey $agentFile 'initialPrompt' } else { '' }
if ($agentPrompt -isnot [string]) { $agentPrompt = '' }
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
# The engine facts the plugin theme check below rests on (2.1.353, probed in dontAsk): the wiki's
# shared/notes/claude-code/2026-12-20-plugin-theme-id-2.1.353.md.
# The name the engine gives the plugin in folder $root: its manifest's, or its folder's where it has no manifest; ''
# where the manifest names none, as such a plugin fails to load.
function Get-PluginName([string]$root) {
  $file = Join-Path $root '.claude-plugin\plugin.json'
  if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { return (Split-Path -Leaf $root) }
  return "$((Read-JsonObject $file).name)"
}
# Whether the plugin in folder $root loads a theme file $slug.json: from themes/, or where its manifest lists themes
# (experimental.themes over themes, either a path or a list of them) from a listed file of that name or a listed folder
# holding one, as a list stops themes/ loading by itself.
function Test-PluginTheme([string]$root, [string]$slug) {
  $manifest = Read-JsonObject (Join-Path $root '.claude-plugin\plugin.json')
  $list = if ($null -ne $manifest.experimental.themes) { $manifest.experimental.themes } else { $manifest.themes }
  if ($null -eq $list) { return (Test-Path -LiteralPath (Join-Path $root "themes\$slug.json") -PathType Leaf) }
  foreach ($entry in @($list)) {
    $path = Join-Path $root "$entry"
    if ((Split-Path -Leaf $path) -eq "$slug.json" -and (Test-Path -LiteralPath $path -PathType Leaf)) { return $true }
    if (Test-Path -LiteralPath (Join-Path $path "$slug.json") -PathType Leaf) { return $true }
  }
  return $false
}
# Whether two folder paths name the same folder.
function Test-SameFolder([string]$a, [string]$b) {
  if (-not $a -or -not $b) { return $false }
  try { return [IO.Path]::GetFullPath($a).TrimEnd('\') -eq [IO.Path]::GetFullPath($b).TrimEnd('\') } catch { return $false }
}
# Why checked before a window starts (#434, C18): the engine draws dark for a theme it cannot find, and says nothing,
# so a plugin's theme passes only where a plugin copy this demo loads ships it. The folders the demo loads go by the
# name the engine gives them, and one replaces an installed copy of that name; else an installed copy
# (installed_plugins.json) counts where it loads: a user install, or a project or local one for the demo's folder,
# while the settings enable it, checked in its marketplace's folder where that is the source, as the engine loads it
# from there and not from the cache.
if ($Theme -cmatch '^custom:([^:]+):(.+)\z') {
  $themePlugin = $Matches[1]; $themeSlug = $Matches[2]; $themeFile = "themes/$themeSlug.json"
  $folders = @(@($probeDir) | Where-Object { $_ })
  for ($i = 0; $i -lt $launch.Count - 1; $i++) { if ($launch[$i] -ceq '--plugin-dir') { $folders += $launch[$i + 1] } }
  $copies = @($folders | Where-Object { (Get-PluginName $_) -ceq $themePlugin })
  $notOn = @()   # installed copies of that name the settings do not enable, or that load in another project
  if (-not $copies.Count) {
    # Later files win a key, as the engine reads them: the user's, the project's, its local one, then --settings.
    $enabled = @{}
    foreach ($file in (Join-Path $configDir 'settings.json'), (Join-Path $dir '.claude\settings.json'),
        (Join-Path $dir '.claude\settings.local.json'), $launchSettings) {
      if (-not $file) { continue }
      $on = (Read-JsonObject $file).enabledPlugins
      if ($on) { foreach ($key in $on.PSObject.Properties) { $enabled[$key.Name] = $key.Value } }
    }
    $installed = (Read-JsonObject (Join-Path $configDir 'plugins\installed_plugins.json')).plugins
    $markets = Read-JsonObject (Join-Path $configDir 'plugins\known_marketplaces.json')
    if ($installed) {
      foreach ($key in @($installed.PSObject.Properties | Where-Object { $_.Name -clike "$themePlugin@*" })) {
        if ($enabled[$key.Name] -ne $true) { $notOn += "$($key.Name) is installed, but no settings file enables it"; continue }
        # A folder marketplace's own copy: its marketplace.json's entry of that name, by its relative source.
        $source = $markets.($key.Name.Substring($themePlugin.Length + 1)).source
        $fromSource = ''
        if ("$($source.source)" -ceq 'directory' -and "$($source.path)") {
          $entry = @((Read-JsonObject (Join-Path $source.path '.claude-plugin\marketplace.json')).plugins |
            Where-Object { "$($_.name)" -ceq $themePlugin })
          if ($entry.Count -and $entry[0].source -is [string]) { $fromSource = Join-Path $source.path $entry[0].source }
        }
        foreach ($record in @($key.Value)) {
          if (@('project', 'local') -ccontains "$($record.scope)" -and -not (Test-SameFolder $record.projectPath $dir)) {
            $notOn += "$($key.Name) is installed for $($record.projectPath) alone"; continue
          }
          $root = if ($fromSource) { $fromSource } else { "$($record.installPath)" }
          if ($root) { $copies += $root }
        }
      }
    }
  }
  $why = ''
  if (-not $copies.Count) {
    $why = "no plugin this demo loads is named '$themePlugin'"
    if ($notOn.Count) { $why += " ($($notOn -join '; '))" }
  } elseif (-not @($copies | Where-Object { Test-PluginTheme $_ $themeSlug }).Count) {
    $why = "its copy in $($copies -join ', ') loads no $themeSlug.json: none in themes/, or none its manifest lists"
  }
  if ($why) {
    Write-Output ("refused: -Theme $Theme draws only where a plugin the demo loads, named $themePlugin, ships " +
      "$themeFile or lists $themeSlug.json in its manifest, and $why.")
    exit 1
  }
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
# Why -Keys needs one first turn, as -Then does (#444): they are pressed once it ends, and a demo with none runs in
# bypass, where a key that confirms runs unguarded.
if ($keyList.Count -and -not $Then -and (-not $turns -or ($Prompt -and ($Agent -or $leadTurn)))) {
  Write-Output ('refused: -Keys are pressed once the first turn ends, and a demo needs one: a -Prompt, -Agent, ' +
    '-Launcher designer or lead agent with an initialPrompt, not -Prompt beside such an agent, which may run two.')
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
  [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int i);
  [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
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
# Why the tool shell's session env is stripped: with it the demo is colourless and warns about transcripts. The one
# exception, -NoColor (#364), sets NO_COLOR back, for a check of what the demo draws under it.
foreach ($v in 'NO_COLOR', 'CLAUDECODE', 'CLAUDE_PID') { Remove-Item "env:$v" -ErrorAction SilentlyContinue }
Get-ChildItem env: | Where-Object { $_.Name -like 'CLAUDE_CODE_*' } | ForEach-Object { Remove-Item "env:$($_.Name)" -ErrorAction SilentlyContinue }
if ($NoColor) { $env:NO_COLOR = '1' }

$title = "LIVECHK$($token.Substring(0, 8))"
$settings = Join-Path ([IO.Path]::GetTempPath()) "livecheck-$token.json"   # the token also marks the demo's command line
$cfg = [ordered]@{}
# Why off (#448, wiki SIM 0066): under the owner's remoteControlAtStartup true each demo registered as a Remote Control
# peer; a --settings false outranks user settings for this demo alone, over a launcher's too (2.1.353, probed
# 2026-12-20: the demo's transcript held no bridge-session line, where each earlier demo's held two or three).
$cfg['remoteControlAtStartup'] = $false
# Sets $name to $value in the demo's settings env, making the env where it has none.
function Set-DemoEnv([string]$name, [string]$value) {
  if (-not $cfg.Contains('env')) { $cfg['env'] = [ordered]@{} }
  $cfg['env'][$name] = $value
}
# Why the settings env too (#364): it reaches the session and its plugins (2.1.346, observed), whatever env wt hands
# the window.
if ($NoColor) { Set-DemoEnv 'NO_COLOR' '1' }
# Why fork mode off for -ForegroundAgents (#463): on by default, it starts every subagent of an interactive session
# but web-fetch in the background, past an agent file's background: false (2.1.353, read and observed: the wiki's
# shared/notes/claude-code/2026-12-20-agent-call-background-fork-mode.md); 0 in the demo's settings env runs them in
# the foreground, a finished row and a hold.py hold alike (2.1.353, observed: the wiki's
# shared/notes/claude-code/2026-12-20-foreground-agent-in-a-demo-2.1.353.md). Not the process env, which the strip
# above empties, nor a launcher's, which goes once the demo's own env is there.
if ($ForegroundAgents) { Set-DemoEnv 'CLAUDE_CODE_FORK_SUBAGENT' '0' }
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
if ($Then -or $keyList.Count) {   # -Keys wait for a turn's end the same way (#444)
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
# Why these commands (#430, C3): one per shape a check pictures, the same in Bash and PowerShell: a short result, one
# folded past three lines, stderr with exit 0, and a failure. Each runs python, which no rule takes for read-only, so its
# run proves the rule (a read-only echo runs anyway, 2.1.353), and none holds a variable, a redirect, a chain or a quote.
$shellCommands = @('python --version', 'python -I -m this', 'python -I -W bogus -c pass', 'python -I -c raise')
# Why a gate beside the exact allow rules (#430, C1, C2, C12): the rules let a chain of allowed parts or a read-only
# command through (2.1.353, observed), and a hook's refusal holds in every mode and in subagents. It passes the same
# strings alone, and example.com's page; onFailure block, as a gate that cannot run would let the call through (it
# blocks from a --settings file too, 2.1.353, observed). Its list is a file beside the settings, which Open-Demo writes
# and stop-demo.ps1 removes, so a refusal the demo shows names a short hook command.
$shellList = [IO.Path]::ChangeExtension($marker, '.shell')
$shellListJson = ''
if ($Shell) {
  $lists = [ordered]@{ Bash = $shellCommands; PowerShell = $shellCommands; WebFetch = @('https://example.com/') }
  $shellListJson = $lists | ConvertTo-Json
  $gate = 'python -I -S "{0}" "{1}"' -f (Join-Path $PSScriptRoot 'shell_gate.py').Replace([string][char]92, '/'),
    $shellList.Replace([string][char]92, '/')
  $hooks['PreToolUse'] += [ordered]@{ matcher = 'Bash|PowerShell|WebFetch'
    hooks = @([ordered]@{ type = 'command'; command = $gate; timeout = 30; onFailure = 'block' }) }
}
# Why a SessionStart hook for -Profile and a temporary profile (PR #352 review): it notes the tab's WT_PROFILE_ID, the profile the
# session sees, so a tab that missed its profile is told apart from what the session draws.
$profileMarker = [IO.Path]::ChangeExtension($marker, '.profile')
if ($Profile -or $tempProfile) {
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
# How many turns have ended, or -1 when the marker is there but cannot be read, three tries 50 ms apart. Why unknown
# (PR #399 review round 2): Read-Turns reads a failed read as none, so a frame taken as the Stop hook wrote its line
# would count as one where the turn still ran.
function Read-TurnCount {
  for ($try = 0; $try -lt 3; $try++) {
    if (-not (Test-Path -LiteralPath $marker)) { return 0 }
    try { return @([IO.File]::ReadAllLines($marker)).Count } catch { Start-Sleep -Milliseconds 50 }
  }
  return -1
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
# Whether the user row the engine writes as -Then is sent, its message's content -Then's text, reached the transcript
# past byte $from. Why that row alone (PR #399 review round 2): the engine writes other user rows a turn did not start
# from (a task notification, a hook's or meta row, a tool result), so any user row would pass a -Then the demo dropped.
function Test-ThenRow([string]$path, [long]$from) {
  foreach ($line in ((Read-TranscriptPast $path $from) -split "`n")) {
    if ($line -notmatch '"type"\s*:\s*"user"') { continue }
    $row = try { $line | ConvertFrom-Json } catch { $null }   # a row still being written reads as none
    if (-not $row -or $row.type -cne 'user' -or $row.isMeta) { continue }
    $content = $row.message.content
    $texts = if ($content -is [string]) { @($content) } else { @($content | Where-Object { $_.type -eq 'text' } | ForEach-Object { $_.text }) }
    if (@($texts | Where-Object { "$_".Trim() -ceq $Then.Trim() }).Count) { return $true }
  }
  return $false
}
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
# Waits at most -TurnWait s for the first turn's end. Returns the transcript path the SessionStart hook noted (Started),
# the turns' ends noted so far (Ended) and whether a hold ended the wait (Held), or $null when the first turn did not end.
# With -UntilHeld, a -Tools demo's hold ends it too, as for -Then's turn, unless -Prompt or the demo agent's
# initialPrompt names a wait file.
function Wait-FirstTurn([switch]$UntilHeld) {
  $deadline = (Get-Date).AddSeconds($TurnWait)
  $started = ''
  # Why a command's output row ends only a /context step (PR #225 review round 5; the second's, #226, in Send-Then):
  # during an ordinary first turn an early row would have -Then typed mid-turn, and that turn's own Stop counted as the
  # second turn's end.
  $noTurn = $Prompt.Trim() -ceq '/context'
  # Why not for -Then (PR #446 review): typed at the first turn's hold, -Then would land mid-turn.
  $holdEnds = $UntilHeld -and $Tools -and -not ((Test-WaitFile $Prompt) -or (Test-WaitFile $agentPrompt))
  while ((Read-Turns).Count -lt 1 -and (Get-Date) -lt $deadline) {
    if (-not $started) { $started = Read-Started }
    if ($noTurn -and (Test-CommandOutput $started 0)) { break }
    if ($holdEnds -and (Read-Held) -gt 0) { break }
    Start-Sleep -Milliseconds 500
  }
  # Why read once more (PR #230 review): the wait may have ended before the start marker was read.
  if (-not $started) { $started = Read-Started }
  $ended = Read-Turns
  $held = $ended.Count -lt 1 -and $holdEnds -and (Read-Held) -gt 0
  if ($ended.Count -lt 1 -and -not $held -and -not ($noTurn -and (Test-CommandOutput $started 0))) { return $null }
  return @{ Started = $started; Ended = $ended; Held = $held }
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
  # Why not typed (PR #399 review round 2): -BurstAfter tells the second turn running by its row past the transcript's
  # length now, so with no path ('' as in #226) no frame could count, and a file not there yet would be read from 0.
  if ($burstEarly -and -not ($transcript -and (Test-Path -LiteralPath $transcript -PathType Leaf))) {
    Write-Output ("-Then was not typed: -BurstAfter tells the second turn running from the transcript, and the first " +
      "turn's hooks named none there ('$transcript')"); return
  }
  Write-Output "first turn ended: typing -Then into claude.exe $($demo[0].ProcessId)"
  $heldBefore = Read-Held
  $text = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($Then))
  & python -I -S (Join-Path $PSScriptRoot 'type_prompt.py') $demo[0].ProcessId $text
  if ($LASTEXITCODE -ne 0) { Write-Output "-Then was not typed: type_prompt.py exited $LASTEXITCODE"; return }
  # With -BurstAfter the burst follows the typing, not the turn's end; the frames note whether the turn still runs.
  if ($burstEarly) {
    Write-Output "-Then typed: the burst starts in $BurstAfter s, while the second turn runs"
    $script:turnsBefore = $ended.Count
    $script:thenTranscript = $transcript; $script:thenFrom = $from
    Start-Sleep -Milliseconds ($BurstAfter * 1000)
    return
  }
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
# Presses -Keys in the demo once its last turn has ended, or under -Tools its agent is held: the first turn, or with
# -Then the second. Why a fixed wait after them, and no turn wait (#444): a key such as ctrl+o redraws the screen and
# runs no turn.
function Send-Keys {
  if ($Then -and -not $thenEnded) { Write-Output '-Keys were not pressed: the -Then turn did not end'; return }
  if (-not $Then) {
    # Why a hold ends it (PR #446 review): the engine ends a turn only once its background agents finish, so a held
    # agent's first turn has no Stop before the capture, as for -Then's.
    $first = Wait-FirstTurn -UntilHeld
    if (-not $first) { Write-Output "the first turn did not end within $TurnWait s: -Keys were not pressed"; return }
    if ($first.Held) { Write-Output "first turn's agent is held: its Read of livecheck-hold.txt waits for the capture" }
    else { Write-Output 'first turn ended' }
  }
  $demo = Get-Demo
  if ($demo.Count -ne 1) { Write-Output "-Keys were not pressed: $($demo.Count) claude.exe processes carry livecheck-$token.json"; return }
  & python -I -S (Join-Path $PSScriptRoot 'type_prompt.py') $demo[0].ProcessId --keys ($keyList -join ',')
  if ($LASTEXITCODE -ne 0) { Write-Output "-Keys were not pressed: type_prompt.py exited $LASTEXITCODE"; return }
  Write-Output "pressed -Keys $($keyList -join ', ') in claude.exe $($demo[0].ProcessId); 2 s for the screen to redraw"
  Start-Sleep -Seconds 2
  $script:keysPressed = $true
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
$keysPressed = $false
$turnsBefore = -1   # with -BurstAfter, the turns ended when -Then was typed; -1 until it is
$thenTranscript = ''; $thenFrom = 0   # with -BurstAfter, the transcript -Then went to and its length before the typing
$turnShown = $false   # with -BurstAfter, whether a frame was taken while the second turn ran
$tabMissed = $false
$offBack = ''   # with -Background, the first frame's most common colour where it is not the scheme's background
$rowsShort = $false   # whether the window holds fewer rows than -Rows asked, or was cut short (#435)
# The profile settings in the settings file read ($wtDoc) that draw over a scheme's background, as "<where> <key>
# <value>", comma-separated: in profiles.defaults, which every tab takes, and in the -Profile's own entry; '' where
# there are none, or no file was read. Why named (PR #439 review): a picture off its scheme is then them, not a miss.
function Get-OverBackground {
  if (-not $wtDoc) { return '' }
  $places = @([pscustomobject]@{ Name = 'profiles.defaults'; Entry = (Get-WtDefaults $wtDoc) })
  if ($Profile -and $known.Count) { $places += [pscustomobject]@{ Name = "$($known[0].name)"; Entry = $known[0] } }
  $found = foreach ($place in $places) {
    if (-not $place.Entry) { continue }
    foreach ($key in 'opacity', 'useAcrylic', 'background', 'backgroundImage') {
      $value = $place.Entry.$key
      if ($null -eq $value -or ($key -eq 'opacity' -and ($value -as [double]) -ge 100) -or ($key -eq 'useAcrylic' -and -not $value)) { continue }
      "$($place.Name) $key $value"
    }
  }
  return (@($found) -join ', ')
}
# The rows a tab holds in the client rectangle, $clientHeight px, of $window, as Rows, or '' and Why where they cannot
# be worked out. The tab's profile is $entry (a -Profile's, the temporary one, or none for a bare tab, which opens in
# profiles.defaults itself: the wiki's shared/notes/windows/2026-12-16-wt-profile-layering.md, item 4) in Terminal's
# settings $doc; each font key, and the padding, is the entry's, else the defaults', else Terminal's own (12 pt, 8 px),
# as Terminal layers them (that note, item 2). Why these numbers (#435, C20; Terminal 1.25.3131.0 at 96 dpi, a demo's
# console against its window: shared/notes/windows/2026-12-20-wt-tall-capture-rows.md): 41 px of the client is no
# grid (the 40 px tab row and 1 px more) beside the top and bottom padding, a row is the font's size in px times a
# unitless cellHeight, rounded, and a part row is no row. Anything else (no cellHeight or one with a unit, the tab row
# off the title bar, another dpi) is unprobed, so said, not guessed.
function Get-TabRows([IntPtr]$window, [int]$clientHeight, $doc, $entry) {
  $defaults = Get-WtDefaults $doc
  $factor = "$(@($entry.font.cellHeight, $defaults.font.cellHeight) | Where-Object { $null -ne $_ } | Select-Object -First 1)"
  if ($factor -notmatch '^\s*[0-9]+(\.[0-9]+)?\s*$') {
    return @{ Rows = ''; Why = "the tab's font has no unitless cellHeight ('$factor'), and a row's height without one is unprobed" }
  }
  if ($doc.showTabsInTitlebar -eq $false) { return @{ Rows = ''; Why = 'showTabsInTitlebar is false, and that tab row is unprobed' } }
  $dpi = [LiveW]::GetDpiForWindow($window)
  if ($dpi -ne 96) { return @{ Rows = ''; Why = "the window is at $dpi dpi, and only 96 is probed" } }
  $size = @($entry.font.size, $defaults.font.size, 12) | Where-Object { $null -ne $_ } | Select-Object -First 1
  if ("$size" -notmatch '^\s*[0-9]+(\.[0-9]+)?\s*$') { return @{ Rows = ''; Why = "the tab's font size '$size' is no number" } }
  $padding = "$(@($entry.padding, $defaults.padding, '8') | Where-Object { $null -ne $_ } | Select-Object -First 1)"
  $sides = @($padding -split ',' | ForEach-Object { $_.Trim() })
  if (@($sides | Where-Object { $_ -notmatch '^[0-9]+$' }).Count -or @(1, 2, 4) -notcontains $sides.Count) {
    return @{ Rows = ''; Why = "the tab's padding '$padding' is no 1, 2 or 4 whole numbers" }
  }
  $top = [int]$sides[[Math]::Min(1, $sides.Count - 1)]; $bottom = [int]$sides[[Math]::Min(3, $sides.Count - 1)]
  $invariant = [Globalization.CultureInfo]::InvariantCulture
  $cell = [Math]::Round([double]::Parse("$size", $invariant) * 96 / 72 * [double]::Parse($factor, $invariant),
    [MidpointRounding]::AwayFromZero)
  return @{ Rows = [Math]::Max(0, [Math]::Floor(($clientHeight - 41 - $top - $bottom) / $cell)); Why = '' }
}
$cfgJson = $cfg | ConvertTo-Json -Depth 10
# Writes the demo's settings file, opens its tab ($wtLine), finds its window ($h) and lets the TUI draw.
function Open-Demo {
  [IO.File]::WriteAllText($settings, $cfgJson, (New-Object Text.UTF8Encoding $false))
  if ($shellListJson) { [IO.File]::WriteAllText($shellList, $shellListJson, (New-Object Text.UTF8Encoding $false)) }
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
# Why a profile of the capture's own (PR #352 review): -Font adds one entry to the list, a fresh guid with the token as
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
# Why a note per capture (#431, the owner's case 2; its profile too, #440): livecheck-<token>.owner in the temp folder
# holds the pid and start time of the capture whose entries are named livecheck-<token>, so another capture tells one
# still running (that process, started then) from a leftover (none, or the pid used again). stop-demo.ps1 leaves it,
# as the entries outlive the demo's stop. Why a second line, "left <kinds> made <kinds>" (PR #465 review): a removal that
# could not run (the lock not free within its wait, the file unwritable) leaves the entries as the capture added them,
# so the note stays, saying which, and the next capture takes them out rather than refusing every capture after it.
function Get-OwnerNote([string]$name) { Join-Path ([IO.Path]::GetTempPath()) "$name.owner" }
$ownerNote = Get-OwnerNote "livecheck-$token"
# A capture's own profile or scheme name: livecheck- and its 32-hex token.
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
# The kinds a gone capture's note says its removal left in (Left) and the lists among them it had made (Made).
function Get-LeftByNote([string]$name) {
  $line = @(Read-OwnerNote $name)[1]
  if ("$line" -notmatch '^left (\S+) made (\S+)$') { return @{ Left = @(); Made = @() } }
  return @{ Left = @($Matches[1] -split ','); Made = @($Matches[2] -split ',' | Where-Object { $_ -ne '-' }) }
}
# The temporary entries in Terminal's settings $doc, each as @{ Kind; Name }, whose names are a capture's: those whose
# capture still runs (InUse), else those whose capture's note says its removal left them (Stranded), else the rest.
function Get-WtCaptureEntries($doc) {
  if (-not $doc) { return @() }
  $found = @(@(if ($doc.profiles -is [array]) { $doc.profiles } else { $doc.profiles.list }) |
    ForEach-Object { @{ Kind = 'profile'; Name = "$($_.name)" } }) +
    @(@($doc.schemes) | ForEach-Object { @{ Kind = 'scheme'; Name = "$($_.name)" } })
  return @($found | Where-Object { $_.Name -cmatch $captureName } | ForEach-Object {
    $_.InUse = Test-InUse $_.Name
    $_.Stranded = -not $_.InUse -and @((Get-LeftByNote $_.Name).Left) -ccontains $_.Kind
    $_ })
}
$tabProfile = $Profile
$entries = @()   # the records of the temporary entries this capture adds (New-WtRecord)
if ($tempProfile -or $addScheme) {
  $editors = @(@(if ($ownProfile) { $ownName }) + @(if ($Background) { '-Background' })) -join ' and '
  Write-Output "$editors edits ${wtFile}: taking this PC's machine-wide lock first"
  $why = Lock-Terminal
  if ($why) {
    Write-Output "refused: $editors edits Terminal's settings only under this PC's machine-wide lock, and $why."
    exit 1
  }
  $wtDoc = try { ConvertFrom-Wt ([IO.File]::ReadAllText($wtFile)) } catch { $null }   # unread, the add below fails
  $found = @(Get-WtCaptureEntries $wtDoc)
  # Why refused (PR #352 review; a scheme's, #431, C16): another capture's entry whose capture is gone, and whose note
  # does not say its removal left it, stopped before taking it out (killed, or cut off), and is named for the lead to
  # take out. Why another running capture's is no refusal (#440, over the owner's case 2 of 2026-12-19): each tab draws
  # from entries of its own, so captures started together run together.
  $left = @($found | Where-Object { -not $_.InUse -and -not $_.Stranded })
  if ($left.Count) {
    Unlock-Terminal
    Write-Output ("refused: $wtFile already holds a capture's temporary $($left[0].Kind) $($left[0].Name), whose capture " +
      'is gone: it stopped before taking it out. Report it to the lead.')
    exit 1
  }
  # Why refused (PR #465 review): a -Profile tab takes the capture's own scheme from wt's --colorScheme alone, which a
  # reload of Terminal's settings drops, and a running capture's removal is such a reload.
  $running = @($found | Where-Object { $_.InUse })
  if ($Profile -and $addScheme -and $running.Count) {
    Unlock-Terminal
    Write-Output ("refused: -Profile with -Background $Background opens its tab on the capture's own scheme through " +
      "wt's --colorScheme alone, which Terminal drops as it reloads its settings, and $wtFile holds temporary " +
      "$($running[0].Kind) $($running[0].Name) of a running capture, whose removal reloads them. Run it again once " +
      'that capture ends.')
    exit 1
  }
  # The entries a gone capture's removal left in, taken out in this capture's own write (Get-LeftByNote).
  $stranded = @($found | Where-Object { $_.Stranded } | ForEach-Object {
    $record = New-WtRecord $_.Kind $(if ($_.Kind -ceq 'profile') { $profileLists } else { $schemeLists }) 'name' `
      $_.Name '' '' $_.Name
    $record.Made = @((Get-LeftByNote $_.Name).Made) -ccontains $_.Kind
    $record })
  # Noted before the add, under the lock, so no other capture sees an entry without its note.
  $me = Get-Process -Id $PID
  [IO.File]::WriteAllText($ownerNote, "$PID $($me.StartTime.ToUniversalTime().Ticks)")
  $profileGuid = '{' + [guid]::NewGuid().ToString() + '}'
  # Why the defaults' face and line height written out with -FontSize (#435, C19): the tab's font then differs from
  # every other tab's in its size alone, and its row height comes from values this capture wrote. Why 1.25 where the
  # defaults have no cellHeight (PR #460 review): a row's height without one is unprobed, and the installer no longer
  # writes one, so the rows of a tall capture could be worked out on no other PC; 1.25 is the dev PC's, whose rows
  # are probed (the wiki's shared/notes/windows/2026-12-20-wt-tall-capture-rows.md).
  $defaultsFont = (Get-WtDefaults $wtDoc).font
  $ownFont = [ordered]@{}
  $face = if ($Font) { $Font } else { "$($defaultsFont.face)" }
  if ($ownProfile -and $face) { $ownFont['face'] = $face }
  if ($sized) {
    $ownFont['size'] = $FontSize
    $ownFont['cellHeight'] = if ($null -ne $defaultsFont.cellHeight) { $defaultsFont.cellHeight } else { '1.25' }
  }
  # The temporary profile: its font, the picked scheme and the title's suppression, as the tab keeps them (#440).
  $ownTab = [ordered]@{ guid = $profileGuid; name = "livecheck-$token" }
  if ($ownFont.Count) { $ownTab['font'] = $ownFont }
  if ($scheme) { $ownTab['colorScheme'] = $scheme }
  $ownTab['tabTitle'] = $title   # the title the capture and stop-demo.ps1 find the window by, should wt's --title go
  $ownTab['suppressApplicationTitle'] = $true
  # The temporary profile as the rows are worked out from it (Get-TabRows).
  $tabEntry = [pscustomobject]@{ font = [pscustomobject]$ownFont }
  # Why One Half Light's colours (#431, C15): the bundled light scheme the pick gave before, on #d0d0d0.
  $ownEntry = [ordered]@{ name = $ownScheme; background = '#D0D0D0'; foreground = '#383A42'; cursorColor = '#4F525D'
    selectionBackground = '#383A42'; black = '#383A42'; red = '#E45649'; green = '#50A14F'; yellow = '#C18301'
    blue = '#0184BC'; purple = '#A626A4'; cyan = '#0997B3'; white = '#FAFAFA'; brightBlack = '#4F525D'
    brightRed = '#DF6C75'; brightGreen = '#98C379'; brightYellow = '#E4C07A'; brightBlue = '#61AFEF'
    brightPurple = '#C577DD'; brightCyan = '#56B5C1'; brightWhite = '#FFFFFF' } | ConvertTo-Json -Compress
  if ($tempProfile) {
    $entries += New-WtRecord 'profile' $profileLists 'guid' $profileGuid ($ownTab | ConvertTo-Json -Compress -Depth 4) `
      '            ' "livecheck-$token ($profileGuid)"
  }
  if ($addScheme) { $entries += New-WtRecord 'scheme' $schemeLists 'name' $ownScheme $ownEntry '        ' $ownScheme }
  # Why refused here (PR #352 review; a scheme's, #431, C17): a file without a place for an entry, or changed since it
  # was read above, gets nothing written rather than an entry outside any list, and wt is never asked for a profile or
  # scheme its settings lack. All entries go in one write.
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
    Write-Output "refused: $wtFile has no $($added.Missing) for $editors to add its temporary entry to; nothing was written."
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
  foreach ($record in $entries) { $record.Added = $true; $record.Made = @($added.Made) -ccontains $record.Kind }
  if ($tempProfile) {
    $tabProfile = $profileGuid
    $expectGuid = $profileGuid
    $fontSaid = Join-Given ' ' $(if ($face) { $face } else { "Terminal's default face" }) $(if ($sized) { "$FontSize pt" })
    $holds = Join-Given ', ' $(if ($ownFont.Count) { "font $fontSaid" }) $(if ($scheme) { "scheme $scheme" })
    Write-Output "temporary profile livecheck-$token, $holds, in $wtFile"
  }
  if ($addScheme) { Write-Output "temporary scheme $ownScheme, background #D0D0D0, in $wtFile" }
  Unlock-Terminal
}
# Why one try from the settings file on: whatever fails after it, the demo is stopped and the file removed.
try {
  # Why --no-chrome (2026-11-30): outside bypass, startup stops on the Claude in Chrome dialog, and its answer is
  # written to the global ~/.claude.json, so a demo could turn Chrome on in the user's own sessions.
  $wtArgs = @('-w', 'new', '--size', "$Columns,$Rows", '--title', $title, '--suppressApplicationTitle', '-d', $dir)
  # Why --profile (#351): a bare tab takes profiles.defaults, its font among it, whatever defaultProfile names.
  if ($tabProfile) { $wtArgs += '--profile', $tabProfile }   # new-tab options, so before the command line
  if ($scheme) { $wtArgs += '--colorScheme', $scheme }
  $wtArgs += 'claude.exe', '--no-chrome', '--permission-mode', $Mode, '--settings', $settings
  $wtArgs += $flagList   # before the tool lists, which take every word up to the next option
  if ($probeDir) { $wtArgs += '--plugin-dir', $probeDir }   # a probe plugin, beside the installed ones
  if ($Agent) { $wtArgs += '--agent', $Agent }
  $wtArgs += $launch
  # Why the appended prompt (2026-11-30): a prompted demo loaded the rules of the folder it ran in and took up that
  # session's work. It answers in one line, so the screenshot shows the turn and nothing else runs.
  # Why --disallowedTools Agent (#119): dontAsk let an unlisted Agent call run (2.1.332), its subagent unguarded; the
  # list takes every word up to the next option, so it stays before --append-system-prompt.
  # Why these rules for -Tools (#236): dontAsk refuses a Read or Edit no allow rule lists (2.1.332), so the file tools
  # reach the project folder alone, and a subagent inherits the session's rules; Agent and SendMessage are what an
  # agent row's check needs. Deny rules hold in any permission mode: without -Shell, no shell, so no push, and no web.
  # Why TaskStop (#411): a turn ends an agent it started, so the picture shows a subagent ended by it; it is no shell,
  # web or file tool, so the demo still reads and writes its project folder alone.
  # Why -Shell's rules (#430): an exact rule for each listed command in each shell and example.com's domain, the gate
  # above beside them; Monitor and WebSearch stay denied (C6), and a deny would beat these allows. Why Skill denied too
  # (PR #439 review): a skill's own shell command is unproven against the gate, so a -Shell demo loads none.
  if ($turns -and $Tools) {
    $folder = "//c/dev/livecheck-scratch/$Lead/$Project/**"
    $wtArgs += '--allowedTools', 'Agent', 'SendMessage', 'TaskStop', "Read($folder)", "Edit($folder)"
    $steer = ''
    if ($Shell) {
      foreach ($tool in 'Bash', 'PowerShell') { $wtArgs += @($shellCommands | ForEach-Object { "$tool($_)" }) }
      $wtArgs += 'WebFetch(domain:example.com)'
      $wtArgs += '--disallowedTools', 'Monitor', 'WebSearch', 'Skill'
      $steer = 'Run each command exactly as the prompt writes it, alone in its own call, with nothing added. '
    } else { $wtArgs += '--disallowedTools', 'Bash', 'PowerShell', 'Monitor', 'WebFetch', 'WebSearch' }
    $wtArgs += '--append-system-prompt', ('This session is a screenshot demo in a scratch folder. Do what the ' +
      'user''s prompt asks with the tools it names, then end your turn with one line of plain text. ' + $steer +
      'Load no skill and ask no question.')
  } elseif ($turns) {
    $wtArgs += '--disallowedTools', 'Agent'
    $wtArgs += '--append-system-prompt', ('This session is a screenshot demo. Answer the user''s prompt in one line ' +
      'of plain text and end your turn. Call no tool, load no skill and ask no question.')
  }
  if ($firstPrompt) { $wtArgs += $firstPrompt }
  $wtLine = ($wtArgs | ForEach-Object { ConvertTo-WtArg $_ }) -join ' '
  Open-Demo
  # Why checked (PR #352 review): a tab that missed its profile draws in profiles.defaults' font, which reads as what
  # the demo draws. One more tab after 10 s, as a running Terminal reloads a changed settings.json after a delay; with
  # no wait at all, a -Font tab took its profile at once in 3 of 3 runs (Terminal 1.25.3131.0, 2026-12-16).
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
      Write-Output ("capture failed: the demo tab reported Terminal profile '$got', not $expectGuid ($asked), twice. " +
        'Terminal did not open it in that profile, so no picture was taken: this is the capture failing, not the demo.')
    } elseif ($h -ne [IntPtr]::Zero) { Write-Output "the demo tab is in Terminal profile $got, as asked" }
  }
  if ($h -eq [IntPtr]::Zero) { Write-Output 'window not found' }
  elseif (-not $tabMissed) {
    if ($Then) { Send-Then; if ($thenEnded) { Start-Sleep -Seconds 2 } }   # 2 s for the TUI to draw the second turn
    if ($keyList.Count) { Send-Keys }
    [void][LiveW]::ShowWindow($h, 4)   # SW_SHOWNOACTIVATE
    # Why the rows are worked out (#435, C20): wt sizes the window for -Rows in the default profile's settings (the
    # wiki's shared/notes/windows/2026-12-19-wt-size-row-cap.md, item 1), but Windows caps its height, and a profile's
    # tab may draw in another font, so the capture says what it holds and fails when short.
    $clientRect = New-Object LiveW+RECT; [void][LiveW]::GetClientRect($h, [ref]$clientRect)
    $windowRect = New-Object LiveW+RECT; [void][LiveW]::GetWindowRect($h, [ref]$windowRect)
    $windowHeight = $windowRect.B - $windowRect.T
    $cut = $windowHeight -ge [LiveW]::GetSystemMetrics(60)   # SM_CYMAXTRACK
    $clientHeight = $clientRect.B - $clientRect.T
    $tabRows = @{ Rows = ''; Why = '' }
    # Why by the font (PR #465 review): a tab whose temporary profile holds only a scheme draws in the defaults' font,
    # the one wt sized the window in, so it is checked as a bare tab is.
    $fontOwn = [bool]($ownProfile -or $Profile)
    if ($fontOwn) {
      $tabRows = Get-TabRows $h $clientHeight $wtDoc $(if ($ownProfile) { $tabEntry } else { $known[0] })
    } elseif ($cut) {
      # Why read only here: a capture without a profile reads no Terminal settings before its window, so none refuses
      # it; a cut one names the rows its bare tab holds, in profiles.defaults, from them.
      $terminal = Find-WtSettings
      if ($terminal.Why) { $tabRows.Why = $terminal.Why } else { $tabRows = Get-TabRows $h $clientHeight $terminal.Doc $null }
    }
    $cutSaid = if ($cut) { "Windows cut the window at $windowHeight px, the tallest this screen allows, and " } else { '' }
    $pngKept = 'The PNG is kept, to look at.'
    # Why said (PR #460 review): a -Keep capture that exits 1 leaves its demo running, as every -Keep exit does.
    if ($Keep) { $pngKept += ' The -Keep demo is still running: stop it with the line below.' }
    if ("$($tabRows.Rows)" -and $tabRows.Rows -lt $Rows) {
      $rowsShort = $true
      Write-Output ("capture short: ${cutSaid}the window holds $($tabRows.Rows) rows, fewer than the $Rows -Rows asked: " +
        "ask fewer rows, or a smaller -FontSize. $pngKept")
    } elseif ("$($tabRows.Rows)") { Write-Output "the window holds $($tabRows.Rows) rows, -Rows asked $Rows" }
    elseif ($cut -and -not $fontOwn) {
      # A tab in the defaults' font: wt sized the window for -Rows, so a cut one holds fewer, however many.
      $rowsShort = $true
      Write-Output ("capture short: ${cutSaid}it holds fewer than the $Rows -Rows asked; how many cannot be told: " +
        "$($tabRows.Why). Ask fewer rows, or a smaller -FontSize. $pngKept")
    } elseif ($cut) {
      # A profile's tab may draw in a font smaller than the one wt sized the window in, so fewer is not told: said.
      Write-Output ("warning: ${cutSaid}it may hold fewer than the $Rows -Rows asked; how many cannot be told: " +
        "$($tabRows.Why).")
    } elseif ($sized) { Write-Output "warning: the rows the window holds cannot be worked out: $($tabRows.Why)." }
    # Why a burst (#388): an animation (the shimmer, a spinner word) shows in one frame only by luck, so -Frames takes
    # that many, frame k at k x -Interval ms from the first, whatever saving one takes, each beside -Out as
    # <name>-01.png, <name>-02.png and on, in order. One frame is -Out itself, as before.
    if ($Frames -gt 1) { Write-Output "burst: $Frames frames, $Interval ms apart" }
    # Why made here (#496): GDI+ saves into no folder that is not there, and two live checks lost a run to it. A burst's
    # frames go beside -Out, so its folder is theirs; only once a picture is to be taken, so a refused capture, or one
    # whose window or tab profile was missed, makes none.
    if ($pictureFolder) { [void][IO.Directory]::CreateDirectory($pictureFolder) }
    $clock = [Diagnostics.Stopwatch]::StartNew()
    # Why both ends are read (#388, PR #399 review): with -BurstAfter a frame shows the second turn running only when
    # its prompt's user row reached the transcript before the frame was taken (no Stop marker alone proves a turn ran:
    # a swallowed -Then leaves an idle demo) and its Stop hook had not run once the frame was taken.
    $seenStart = $false
    $endUnread = $false   # whether the frame $endedBy names is where the turn marker could not be read
    $endedBy = 0   # the frame by whose capture the second turn's Stop hook had run; 0 while it runs
    $firstRunning = 0; $lastRunning = 0
    for ($k = 0; $k -lt $Frames; $k++) {
      $due = $k * $Interval - $clock.ElapsedMilliseconds
      if ($due -gt 0) { Start-Sleep -Milliseconds $due }
      if ($turnsBefore -ge 0 -and -not $seenStart) { $seenStart = Test-ThenRow $thenTranscript $thenFrom }
      $at = $clock.Elapsed.TotalSeconds
      $path = if ($Frames -gt 1) {
        [IO.Path]::Combine($pictureFolder, ('{0}-{1:D2}{2}' -f
          [IO.Path]::GetFileNameWithoutExtension($picture), ($k + 1), [IO.Path]::GetExtension($picture)))
      } else { $picture }
      $r = New-Object LiveW+RECT; [void][LiveW]::GetWindowRect($h, [ref]$r)
      $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
      $g = [System.Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
      [void][LiveW]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose()
      if ($Background -and -not $offBack) {
        $data = $bmp.LockBits((New-Object Drawing.Rectangle 0, 0, $bmp.Width, $bmp.Height), 'ReadOnly', 'Format32bppArgb')
        $pixels = New-Object byte[] ($data.Stride * $data.Height)
        [Runtime.InteropServices.Marshal]::Copy($data.Scan0, $pixels, 0, $pixels.Length); $bmp.UnlockBits($data)
        $common = '{0:X6}' -f [LiveW]::Common($pixels)
        if ($common -cne $schemes[$scheme]) { $offBack = "#$common" + $(if ($Frames -gt 1) { " in frame $($k + 1)" } else { '' }) }
      }
      $bmp.Save($path); $bmp.Dispose()
      if ($turnsBefore -ge 0 -and -not $endedBy) {
        $turnsNow = Read-TurnCount
        if ($turnsNow -lt 0) { $endedBy = $k + 1; $endUnread = $true }   # unknown: no frame from here on counts
        elseif ($turnsNow -gt $turnsBefore) { $endedBy = $k + 1 }
        elseif ($seenStart) { if (-not $firstRunning) { $firstRunning = $k + 1 }; $lastRunning = $k + 1 }
      }
      $line = "saved $path $($r.R - $r.L)x$($r.B - $r.T)"
      if ($Frames -gt 1) { $line += [string]::Format([Globalization.CultureInfo]::InvariantCulture, ' at +{0:F2} s', $at) }
      Write-Output $line
    }
    if ($turnsBefore -ge 0) {
      $turnShown = [bool]$firstRunning
      if ($endUnread) {
        Write-Output "its turn marker could not be read at frame ${endedBy}: no frame from there on counts as running"
      }
      if ($firstRunning -eq 1 -and $lastRunning -eq $Frames) { Write-Output "the second turn ran through all $Frames frames" }
      elseif ($firstRunning) {
        $tail = if ($endedBy -and -not $endUnread) { "; it had ended by frame $endedBy" } else { '' }
        Write-Output "the second turn ran through frames $firstRunning to $lastRunning of $Frames$tail"
      } elseif ($endedBy -and -not $endUnread) { Write-Output 'the second turn ended before the burst: no frame shows it running' }
      else {
        Write-Output ("the second turn was not seen running: no user row holding -Then's text reached the transcript " +
          "($thenTranscript) while its turn could be told running, so no frame shows it")
      }
    }
    # Why checked (#431, the owner's case 4): Terminal reads a changed settings file after a delay, so a tab can miss
    # the scheme the capture just added and draw on another background unseen, a picture read as what the demo draws.
    # Why only a warning on a bundled scheme (PR #439 review): the capture edits nothing there, and a profile's own
    # settings may draw over any scheme's background by design, which failed no capture before.
    if ($offBack) {
      $off = "the picture's most common colour is $offBack, not #$($schemes[$scheme]), the background of Windows " +
        "Terminal scheme $scheme"
      $over = Get-OverBackground
      if ($addScheme) {
        $cause = if ($over) {
          "Terminal's profile settings draw over a scheme's background here ($over), so the picture shows them, not " +
            'the demo: capture with -Profile on a profile without them'
        } else { 'the tab did not draw on its scheme, so this is the capture failing, not the demo' }
        Write-Output "capture failed: ${off}: $cause. The PNG is kept, to look at."
      } else {
        $cause = if ($over) { "the profile settings $over draw over it" } else {
          "a profile's opacity, acrylic, own background or image may draw over it" }
        Write-Output "warning: ${off}: $cause. Measure with contrast.py against the colour the window shows."
      }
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
    $taken = @{ Gone = @(); Emptied = @() }
    if (-not $why) { try { $taken = Update-WtFile { param($t) Remove-WtEntries $t $added } } catch { $why = $_.Exception.Message } }
    foreach ($record in $added) {
      $named = "temporary $($record.Kind) $($record.Name)"
      # Why a miss a failure, said as it is (PR #352 review; PR #439 review): this capture wrote the entry, so where it
      # is not found someone took it out or changed it, which leaves nothing of the capture's but maybe the list it
      # made, so "stays in" is said only of an entry that does.
      $made = if (-not $record.Made) { '' } elseif (@($taken.Emptied) -ccontains $record.Kind) {
        "; took out the $($record.Kind)s list the capture made" } else {
        "; the $($record.Kind)s list the capture made stays, as it holds something else" }
      if ($why) {
        $record.Left = $true
        Write-Output ("$named stays in ${wtFile}: $why. The next capture that edits Terminal's settings takes it out, " +
          'as this capture notes; report it to the lead.')
      } elseif (@($taken.Gone) -contains $record) {
        $record.Left = $true
        Write-Output ("$named is not in $wtFile any more: someone took it out or changed its $($record.Key), so the " +
          "capture took no $($record.Kind) out$made. Report it to the lead.")
      } else { Write-Output "took $named out of $wtFile" }
    }
    if ($why) {
      # Noted for the next capture (Get-LeftByNote): which entries stay in, as added, and the lists among them it made.
      $kinds = @($added | ForEach-Object { $_.Kind }) -join ','
      $made = @($added | Where-Object { $_.Made } | ForEach-Object { $_.Kind }) -join ','
      try { [IO.File]::AppendAllText($ownerNote, "`nleft $kinds made $(if ($made) { $made } else { '-' })") } catch { }
    } else { Remove-Item -LiteralPath $ownerNote -ErrorAction SilentlyContinue }   # an entry left now is a leftover
  }
  Unlock-Terminal   # after the removals, so no entry outlives the lock
  # After the stop, so the demo writes no theme after the files are put back; a kept demo runs on, and draws in them.
  Restore-ThemeFiles
  if ($Keep) { Write-Output 'the kept demo now draws in the theme files as they were before it, and in those it left' }
}
if (-not $saved -or ($Then -and -not ($thenEnded -or $turnShown)) -or ($keyList.Count -and -not $keysPressed) -or ($offBack -and $addScheme) -or $rowsShort -or @($entries | Where-Object { $_.Left }).Count -or $themesLeft) { exit 1 }
exit 0
