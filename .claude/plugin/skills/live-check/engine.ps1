param([string]$Pattern = '', [switch]$Types)
# On Windows, macOS and Linux: resolves the installed claude's version, binary and claude-code.d.ts; -Pattern searches the binary (80 chars of context, 20 matches).
$ErrorActionPreference = 'Stop'
$windows = $env:OS -eq 'Windows_NT'
$claude = (Get-Command claude -ErrorAction Stop).Source
$version = (& $claude --version) -join ' '
$ver = if ($version -match '\d+\.\d+\.\d+') { $Matches[0] } else { 'unknown' }
# The native installer's copy of that version, on every system; the command itself may be the user's own script (setup docs).
$userHome = if ($windows) { $env:USERPROFILE } else { $env:HOME }
$copy = [IO.Path]::Combine($userHome, '.local', 'share', 'claude', 'versions', $ver)
if (Test-Path -LiteralPath $copy -PathType Leaf) { $claude = $copy }
"version: $version"
"binary:  $claude"
# Claude Code's temp folder, by the env-vars docs' CLAUDE_CODE_TMPDIR: on macOS /tmp, whatever TMPDIR says.
$temp = if ($env:CLAUDE_CODE_TMPDIR) { $env:CLAUDE_CODE_TMPDIR }
  elseif ($windows) { [IO.Path]::GetTempPath() }
  elseif ($env:TMPDIR -and -not $IsMacOS) { $env:TMPDIR }
  else { '/tmp' }
$own = if ($windows) { 'claude' } else { "claude-$(id -u)" }
$bundle = [IO.Path]::Combine($temp, $own, 'bundled-skills')
$d = $null
$there = @()
if (Test-Path -LiteralPath $bundle) {
  $there = @(Get-ChildItem -LiteralPath $bundle -Directory | ForEach-Object { $_.Name })
  if ($there -contains $ver) {
    $d = Get-ChildItem -LiteralPath (Join-Path $bundle $ver) -Recurse -Filter 'claude-code.d.ts' -ErrorAction SilentlyContinue |
      Sort-Object LastWriteTime -Descending | Select-Object -First 1
  }
}
# Why no other version's file in its place: it would answer for an engine that is not the one installed.
if ($d) { "types:   $($d.FullName)" } else {
  $others = if ($there) { "; versions there: $($there -join ', ')" } else { '' }
  "types:   none for $ver in $bundle$others. Claude Code writes them when a session first loads its plugin-authoring skill."
}
if ($Types -and $d) { Get-Content -LiteralPath $d.FullName }
if ($Pattern) {
  $rg = Get-Command rg -ErrorAction SilentlyContinue
  if ($rg) {
    & $rg.Source -a -o ".{0,80}$Pattern.{0,80}" $claude | Select-Object -First 20
  } else {
    # No ripgrep: scan the binary as Latin-1 text with .NET regex.
    $text = [Text.Encoding]::GetEncoding(28591).GetString([IO.File]::ReadAllBytes($claude))
    $n = 0
    foreach ($m in [regex]::Matches($text, $Pattern)) {
      $from = [Math]::Max(0, $m.Index - 80); $len = [Math]::Min($text.Length - $from, $m.Length + 160)
      ($text.Substring($from, $len) -replace '[^ -~]', '.')
      if (++$n -ge 20) { break }
    }
  }
}
exit [int]($Types -and -not $d)
