# PsCom.ps1 - the COM layer for driving Photoshop from PowerShell 7, as proven on Photoshop 28.0 on 2026-12-04
# (agent-wiki claude-setup/2026-12-04-designer-agent.md). photoshop.ps1 dot-sources it; so does its guarded child job.

function Get-LatestPhotoshopProgId {
    <#
      Returns the newest installed Photoshop COM ProgID whose LocalServer32 exe exists, e.g.
      [pscustomobject]@{ ProgId='Photoshop.Application.210'; Version=210; Exe='C:\...\Photoshop.exe'; Clsid='{...}' }
      Why the versioned ProgID: the version-independent Photoshop.Application key can be missing (it was, after a
      side-by-side uninstall). Reads HKLM\SOFTWARE\Classes plus HKCU\Software\Classes, as PowerShell 7 maps no HKCR:.
      It reads the registry only: nothing starts.
    #>
    [CmdletBinding()] param()
    $roots = 'Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Classes', 'Registry::HKEY_CURRENT_USER\Software\Classes'
    $found = foreach ($root in $roots) {
        Get-ChildItem $root -ErrorAction SilentlyContinue |
            Where-Object { $_.PSChildName -match '^Photoshop\.Application\.(\d+)$' } |
            ForEach-Object {
                $progId = $_.PSChildName
                $ver = [int]($progId -replace '^Photoshop\.Application\.', '')
                $clsid = (Get-ItemProperty -Path "$($_.PSPath)\CLSID" -ErrorAction SilentlyContinue).'(default)'
                if (-not $clsid) { return }
                $exe = $null
                foreach ($r in $roots) {
                    foreach ($sub in "CLSID\$clsid", "WOW6432Node\CLSID\$clsid") {
                        $ls = (Get-ItemProperty -Path "$r\$sub\LocalServer32" -ErrorAction SilentlyContinue).'(default)'
                        if ($ls) { $exe = $ls; break }
                    }
                    if ($exe) { break }
                }
                if (-not $exe) { return }
                # LocalServer32 may be quoted and carry switches, e.g. "C:\...\Photoshop.exe" /automation
                $exePath = if ($exe -match '^\s*"([^"]+)"') { $Matches[1] } else { ($exe -split '\s+/')[0].Trim() }
                if (-not (Test-Path -LiteralPath $exePath)) { return }
                [pscustomobject]@{ ProgId = $progId; Version = $ver; Exe = $exePath; Clsid = $clsid }
            }
    }
    $found | Sort-Object Version -Descending | Select-Object -First 1
}

function Invoke-PsMember {
    <#
      Late-bound IDispatch call (GetIDsOfNames + Invoke) on a Photoshop COM object: a method, or with -Property a
      property read. Why not $ps.Member: PowerShell's COM adapter loads the registered type library first and fails with
      TYPE_E_LIBNOTREGISTERED (0x8002801D) when it is missing, and uninstalling one Photoshop version removes the type
      library key all versions share. This path needs no type library.
    #>
    param(
        [Parameter(Mandatory, Position = 0)]$Object,
        [Parameter(Mandatory, Position = 1)][string]$Name,
        [Parameter(Position = 2)][object[]]$Arguments = @(),
        [switch]$Property
    )
    # Plain assignment, not `$o = if (...) {...}`: an if-expression sends the value through the pipeline,
    # which enumerates a COM collection (an empty Documents becomes $null).
    $o = $Object.psobject.BaseObject
    $flags = if ($Property) { [Reflection.BindingFlags]::GetProperty } else { [Reflection.BindingFlags]::InvokeMethod }
    $r = [System.__ComObject].InvokeMember($Name, $flags, $null, $o, $Arguments)
    # Unary comma: a COM collection (e.g. an empty Documents) would otherwise be unrolled to nothing.
    # Not Write-Output -NoEnumerate: in PowerShell 7 that hands the caller a List[object] even for a scalar.
    , $r
}

function Test-PsBusyError {
    param($ErrorRecord)
    $ex = $ErrorRecord.Exception
    while ($ex) {
        # RPC_E_CALL_REJECTED 0x80010001 "message filter indicated that the application is busy"
        # RPC_E_SERVERCALL_RETRYLATER 0x8001010A
        if ($ex.HResult -in @(0x80010001, 0x8001010A) -or $ex.Message -match 'application is busy|retry later|Call was rejected') { return $true }
        $ex = $ex.InnerException
    }
    $false
}

function Invoke-PsCom {
    <#
      Runs a scriptblock against Photoshop COM, retrying on the busy/rejected COMException with exponential backoff
      until TimeoutSec. Other errors are thrown at once. It cannot break out of a call already blocked inside
      Photoshop (a modal dialog): Invoke-PsJsxGuarded does that.
    #>
    [CmdletBinding()] param(
        [Parameter(Mandatory)][scriptblock]$Action,
        [int]$TimeoutSec = 120,
        [int]$InitialDelayMs = 250,
        [int]$MaxDelayMs = 5000
    )
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $delay = $InitialDelayMs
    $attempt = 0
    while ($true) {
        $attempt++
        try { return & $Action }
        catch {
            if (-not (Test-PsBusyError $_)) { throw }
            if ($sw.Elapsed.TotalSeconds -ge $TimeoutSec) {
                throw "Photoshop stayed busy for $TimeoutSec s ($attempt attempts): $($_.Exception.Message)"
            }
            Write-Verbose "Photoshop busy (attempt $attempt), retrying in $delay ms"
            Start-Sleep -Milliseconds $delay
            $delay = [Math]::Min($delay * 2, $MaxDelayMs)
        }
    }
}

function Get-Photoshop {
    <# Attaches to (or launches) the Photoshop of this ProgID. Returns the COM object. #>
    [CmdletBinding()] param([Parameter(Mandatory)][string]$ProgId)
    Invoke-PsCom { New-Object -ComObject $ProgId }
}

function Invoke-PsJsx {
    <#
      Runs a .jsx file with string arguments (read in the script as arguments[0..n]) and returns the string the script
      returns. Blocks for as long as Photoshop takes: Invoke-PsJsxGuarded adds the hang timeout.
    #>
    [CmdletBinding()] param(
        [Parameter(Mandatory)]$Ps,
        [Parameter(Mandatory)][string]$JsxPath,
        [string[]]$Arguments = @(),
        [int]$TimeoutSec = 120
    )
    $full = (Resolve-Path -LiteralPath $JsxPath).Path
    # Must be a real System.Object[] (VARIANT SAFEARRAY). [object[]]$stringArray is a no-op cast that
    # keeps String[] -> BSTR SAFEARRAY, which Photoshop rejects with "Unexpected HRESULT". @() copies.
    $argv = @($Arguments | ForEach-Object { [string]$_ })
    # 1 = PsJavaScriptExecutionMode.psNeverShowDebugger
    Invoke-PsCom -TimeoutSec $TimeoutSec { Invoke-PsMember $Ps 'DoJavaScriptFile' @($full, $argv, 1) }
}

function Get-PsWindows {
    <#
      Lists the visible top-level windows of a process as "class | title", to show which dialog is in the way.
      Why InternalGetWindowText, not GetWindowText: GetWindowText sends WM_GETTEXT and waits for the window's thread,
      which a script running in Photoshop keeps busy, so the listing would wait out the very call it reports on (41 s
      for a 5 s timeout on Photoshop 28.0, 2026-12-04). InternalGetWindowText reads the title without a message.
    #>
    param([int]$ProcessId)
    if (-not ('PsWin' -as [type])) {
        Add-Type @'
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class PsWin {
  delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int InternalGetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder s, int n);
  public static List<string> List(uint target) {
    var r = new List<string>();
    EnumWindows((h, l) => { uint p; GetWindowThreadProcessId(h, out p);
      if (p == target && IsWindowVisible(h)) { var t = new StringBuilder(256); var c = new StringBuilder(256);
        InternalGetWindowText(h, t, 256); GetClassName(h, c, 256); r.Add(c + " | " + t); } return true; }, IntPtr.Zero);
    return r;
  }
}
'@
    }
    [PsWin]::List([uint32]$ProcessId)
}

function Invoke-PsJsxGuarded {
    <#
      Invoke-PsJsx in a child pwsh process, ended after HangTimeoutSec with a TimeoutException. Why: a COM call into
      Photoshop blocks with no timeout of its own while a dialog is open or a script runs, and Ctrl+C cannot break it, so
      a child the caller can end is the only way to free it. Why a process, not Start-Job: Stop-Job waits for the
      blocked call to return (30 s for a 5 s timeout, 2026-12-04), so only ending the process frees the caller at once.
      The call may stay stuck in Photoshop until the dialog is closed by hand; the error lists Photoshop's visible
      windows to show what is in the way.
    #>
    [CmdletBinding()] param(
        [Parameter(Mandatory)][string]$ProgId,
        [Parameter(Mandatory)][string]$JsxPath,
        [string[]]$Arguments = @(),
        [int]$HangTimeoutSec = 300,
        [int]$BusyTimeoutSec = 120
    )
    $call = @{
        Lib = $MyInvocation.MyCommand.ScriptBlock.File   # this file, wherever it was dot-sourced from
        ProgId = $ProgId; Jsx = (Resolve-Path -LiteralPath $JsxPath).Path; Arguments = @($Arguments); Busy = $BusyTimeoutSec
    }
    # The call goes in an environment variable as JSON, so no argument needs quoting for a command line.
    $child = @'
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding $false
$c = $env:DESIGNER_PSCOM_CALL | ConvertFrom-Json
try {
    . $c.Lib
    $ps = Get-Photoshop -ProgId $c.ProgId
    [Console]::Out.Write([string](Invoke-PsJsx -Ps $ps -JsxPath $c.Jsx -Arguments @($c.Arguments) -TimeoutSec $c.Busy))
} catch { [Console]::Error.Write($_.Exception.Message); exit 1 }
'@
    try {
        return Invoke-PsChild -Script $child -Environment @{ DESIGNER_PSCOM_CALL = $call | ConvertTo-Json -Compress } -TimeoutSec $HangTimeoutSec
    } catch [TimeoutException] {
        $wins = ''
        try {
            $wins = (Get-Process Photoshop -ErrorAction SilentlyContinue | ForEach-Object { Get-PsWindows $_.Id }) -join ' ;; '
        } catch { $wins = "(not listed: $($_.Exception.Message))" }
        throw [TimeoutException]::new("Photoshop did not answer within $HangTimeoutSec s (modal dialog open?). Visible windows: $wins")
    }
}

function Invoke-PsChild {
    <#
      Runs Script in a child pwsh with Environment added, and returns its stdout. A child that exits non-zero throws
      "child pwsh exited <code>: <stderr>" (the stderr part only when there is some, as a crashed child writes none); a
      child still running after TimeoutSec is ended and throws a TimeoutException.
    #>
    [CmdletBinding()] param(
        [Parameter(Mandatory)][string]$Script,
        [hashtable]$Environment = @{},
        [Parameter(Mandatory)][int]$TimeoutSec
    )
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = (Get-Process -Id $PID).Path   # the engine running this script
    foreach ($a in '-NoProfile', '-NonInteractive', '-Command', $Script) { $psi.ArgumentList.Add($a) }
    foreach ($k in $Environment.Keys) { $psi.Environment[$k] = $Environment[$k] }
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = New-Object Text.UTF8Encoding $false
    $proc = [Diagnostics.Process]::Start($psi)
    try {
        $out = $proc.StandardOutput.ReadToEndAsync()
        $err = $proc.StandardError.ReadToEndAsync()
        if ($proc.WaitForExit($TimeoutSec * 1000)) {
            $proc.WaitForExit()   # the redirected streams are complete only after this second wait
            if ($proc.ExitCode -ne 0) {
                $text = $err.Result.Trim()
                throw "child pwsh exited $($proc.ExitCode)$(if ($text) { ": $text" })"
            }
            return $out.Result
        }
        $proc.Kill()   # ends only this child pwsh, at once; Photoshop keeps running
        throw [TimeoutException]::new("the child pwsh did not answer within $TimeoutSec s")
    } finally {
        $proc.Dispose()
    }
}
