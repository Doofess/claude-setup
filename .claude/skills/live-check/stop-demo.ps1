param([Parameter(Mandatory)][string]$Token)
# Stops one live-check demo: the claude.exe whose command line carries this run's settings file, livecheck-<token>.json,
# then sends WM_CLOSE to its window. capture.ps1 calls it too, so a demo is stopped one way only.
# Why one process and nothing else: Windows Terminal hosts every window, its OpenConsole and conhost serve them, and the
# user's own session is a claude.exe. So this never stops a parent or any process but the one claude.exe.
# Why a literal token: shell state does not carry between tool calls, so a $token there is empty, and livecheck- alone
# would match every demo on the PC.
$ErrorActionPreference = 'Stop'
if ($Token -cnotmatch '^livecheck-[0-9a-f]{32}$') {
  Write-Output "refused: -Token must be the literal token capture.ps1 printed: livecheck- and 32 lowercase hex characters, not '$Token'."
  exit 1
}
if (-not ('LiveStop' -as [type])) {
  Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public static class LiveStop {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc f, IntPtr l);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  public static IntPtr Find(string t) { IntPtr found = IntPtr.Zero;
    EnumWindows((h, l) => { var s = new StringBuilder(256); GetWindowText(h, s, 256); if (s.ToString() == t) { found = h; return false; } return true; }, IntPtr.Zero);
    return found; }
}
"@
}

$settings = "$Token.json"
$settingsFile = Join-Path ([IO.Path]::GetTempPath()) $settings   # capture.ps1 writes the demo's settings here
$demos = @(Get-CimInstance Win32_Process -Filter "Name='claude.exe'" |
  Where-Object { $_.CommandLine -and $_.CommandLine.Contains($settings) })
if ($demos.Count -eq 0) {
  Remove-Item -LiteralPath $settingsFile -ErrorAction SilentlyContinue
  Write-Output "no demo running with $settings"
  exit 0
}
if ($demos.Count -gt 1) {
  Write-Output ("refused: {0} claude.exe processes carry {1} (ids {2}); stopping none. Report it." -f $demos.Count, $settings, (($demos | ForEach-Object { $_.ProcessId }) -join ', '))
  exit 1
}
$demo = $demos[0]
# The window capture.ps1 titled LIVECHK<first 8 hex>: found before the stop, closed after it.
$title = 'LIVECHK' + $Token.Substring('livecheck-'.Length, 8)
$window = [LiveStop]::Find($title)
Stop-Process -Id $demo.ProcessId -Force
Write-Output "stopped claude.exe $($demo.ProcessId), the demo with $settings"
Start-Sleep -Milliseconds 500
if ($window -ne [IntPtr]::Zero) {
  [void][LiveStop]::SendMessage($window, 0x10, [IntPtr]::Zero, [IntPtr]::Zero)   # WM_CLOSE to the demo's window only
  Write-Output "closed its window, $title"
}
Remove-Item -LiteralPath $settingsFile -ErrorAction SilentlyContinue
