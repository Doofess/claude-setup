# Adds a folder at the end of the user's Path, for on_path.py. Windows PowerShell 5.1 runs it: ASCII alone, and none of
# PowerShell 7's syntax. Why not setx, or [Environment]::SetEnvironmentVariable: both write the value with every
# %VARIABLE% in the other entries replaced by what it is now, and setx cuts it at 1024 letters.
param([Parameter(Mandatory = $true)][string]$Folder, [string]$SubKey = 'Environment')
$ErrorActionPreference = 'Stop'
$key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($SubKey)
try {
  $path = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
  $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString
  if ($null -ne $key.GetValue('Path')) { $kind = $key.GetValueKind('Path') }
  $entries = @($path -split ';' | Where-Object { $_.Trim() })
  $key.SetValue('Path', (($entries + $Folder) -join ';'), $kind)
} finally { $key.Close() }
# Taking away a variable nobody has tells the open windows that the environment changed, so a new terminal has the folder.
if ($SubKey -eq 'Environment') { [Environment]::SetEnvironmentVariable('CLAUDE_SETUP_PATH_CHANGED', $null, 'User') }
