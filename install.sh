#!/usr/bin/env bash
# Runs install.ps1 from Git Bash: pwsh if present, else Windows PowerShell, as install.cmd does. The engine is called
# directly, not through cmd.exe /c install.cmd: cmd's /c rule strips the outer quotes when both the script path and an
# argument hold a space, and the launcher never started (#115).
set -e
dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
script="$(cygpath -w "$dir/install.ps1")"
code=0
if command -v pwsh >/dev/null 2>&1; then
  pwsh -NoProfile -ExecutionPolicy Bypass -File "$script" "$@" || code=$?
else
  # A parent pwsh's PSModulePath breaks Windows PowerShell 5.1's module autoload, so it goes, as in install.cmd.
  env -u PSModulePath powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$script" "$@" || code=$?
fi
exit "$code"
