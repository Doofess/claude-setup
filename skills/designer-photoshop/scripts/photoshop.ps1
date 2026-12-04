<#
  The designer's one way into Photoshop: the newest installed version, through COM, on duplicates only.

  pwsh -NoProfile -File photoshop.ps1 find
  pwsh -NoProfile -File photoshop.ps1 preview <source> <out.jpg> [long edge px, default 800]
  pwsh -NoProfile -File photoshop.ps1 export <source> <out folder> <sizes, as 1024,512,180> [base name]
  pwsh -NoProfile -File photoshop.ps1 run <script.jsx> [argument ...]
  -TimeoutSec <s>, default 300: a call still running then is abandoned (a modal dialog in Photoshop hangs it).

  Prints the script's JSON (find: the ProgID, version and exe). Exit 0 done, 1 the script failed, 2 a usage error or a
  refused path, 3 no Photoshop installed, 4 no answer within the timeout.
#>
param(
    [Parameter(Position = 0)][string]$Command,
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest = @(),
    [int]$TimeoutSec = 300
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false

function Stop-Script([int]$Code, [string]$Message) {
    [Console]::Error.WriteLine($Message)
    exit $Code
}

function Get-FullPath([string]$Path) {
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Path)
}

# Why first, before Photoshop is looked for: a refused path must never reach Photoshop, and a usage error costs no start.
function Get-SourcePath([string]$Path) {
    if (-not $Path) { Stop-Script 2 'usage: give the source document' }
    $full = Get-FullPath $Path
    if (-not (Test-Path -LiteralPath $full -PathType Leaf)) { Stop-Script 2 "not found: $full" }
    $full
}

# Why: the duplicates-only rule. An output written to its source's path would overwrite the user's original. Both are
# compared in their long form, as an 8.3 short form names the same file; an output that does not exist yet is not it.
function Assert-NotSource([string]$Out, [string]$Source) {
    $full = Get-FullPath $Out
    if ((Test-Path -LiteralPath $full) -and
        (Get-Item -LiteralPath $full -Force).FullName -eq (Get-Item -LiteralPath $Source -Force).FullName) {
        Stop-Script 2 "refused: $Out is the source; write to a new name"
    }
}

$here = $PSScriptRoot
switch ($Command) {
    'find' { }
    'preview' {
        if ($Rest.Count -lt 2 -or $Rest.Count -gt 3) { Stop-Script 2 'usage: preview <source> <out.jpg> [long edge px]' }
        $source = Get-SourcePath $Rest[0]
        $out = Get-FullPath $Rest[1]
        if ($out -notmatch '\.jpe?g$') { Stop-Script 2 "usage: the preview is a JPEG, so its name ends .jpg: $out" }
        $edge = if ($Rest.Count -eq 3) { $Rest[2] } else { '800' }
        if ($edge -notmatch '^\d+$') { Stop-Script 2 "usage: the long edge is a number of px: $edge" }
        Assert-NotSource $out $source
        $jsx = Join-Path $here 'preview.jsx'
        $argv = @($source, $out, $edge, '')
    }
    'export' {
        if ($Rest.Count -lt 3 -or $Rest.Count -gt 4) { Stop-Script 2 'usage: export <source> <out folder> <sizes> [base name]' }
        $source = Get-SourcePath $Rest[0]
        $folder = Get-FullPath $Rest[1]
        if ($Rest[2] -notmatch '^\d+(,\d+)*$') { Stop-Script 2 "usage: sizes are long edges in px, as 1024,512,180: $($Rest[2])" }
        $base = if ($Rest.Count -eq 4 -and $Rest[3]) { $Rest[3] } else { [IO.Path]::GetFileNameWithoutExtension($source) }
        foreach ($size in $Rest[2] -split ',') {
            $px = [long]$size  # as export.jsx reads it: 0512 writes -512.png
            Assert-NotSource (Join-Path $folder "$base-$px.png") $source
            # Why: Save for Web writes each size to this name first, so a file already there would be lost.
            $tmp = Join-Path $folder "sfw-tmp-$px.png"
            if (Test-Path -LiteralPath $tmp) { Stop-Script 2 "refused: $tmp is in the way of the export's temporary file; export to another folder" }
        }
        $jsx = Join-Path $here 'export.jsx'
        $argv = @($source, $folder, $Rest[2], $base, '')
    }
    'run' {
        if ($Rest.Count -lt 1) { Stop-Script 2 'usage: run <script.jsx> [argument ...]' }
        $jsx = Get-SourcePath $Rest[0]
        $argv = @($Rest | Select-Object -Skip 1)
    }
    default { Stop-Script 2 'usage: photoshop.ps1 find | preview <source> <out.jpg> [px] | export <source> <folder> <sizes> [base] | run <script.jsx> [argument ...]' }
}

. (Join-Path $here 'PsCom.ps1')
$latest = Get-LatestPhotoshopProgId
if (-not $latest) {
    Stop-Script 3 'missing tool: Photoshop (no Photoshop.Application.<n> COM registration with an existing exe; install.ps1 leaves Photoshop to the user)'
}
if ($Command -eq 'find') {
    $latest | Select-Object ProgId, Version, Exe | ConvertTo-Json -Compress
    exit 0
}

try {
    $json = Invoke-PsJsxGuarded -ProgId $latest.ProgId -JsxPath $jsx -Arguments $argv -HangTimeoutSec $TimeoutSec
} catch [TimeoutException] {
    Stop-Script 4 $_.Exception.Message
} catch {
    Stop-Script 1 "Photoshop call failed: $($_.Exception.Message)"
}
Write-Output $json
# A runJob script returns {ok, result|error}; a script of another shape returns its own string, printed as it is.
$parsed = $null
try { $parsed = "$json" | ConvertFrom-Json } catch { $parsed = $null }
if ($parsed -and $parsed.PSObject.Properties['ok'] -and -not $parsed.ok) {
    Stop-Script 1 "script failed: $($parsed.error) (line $($parsed.line))"
}
exit 0
