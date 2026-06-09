@echo off
setlocal
chcp 65001 >nul

REM Keep this file ASCII-only to avoid mojibake in cmd parsing.
REM The destination folder name is built via Unicode code points in PowerShell:
REM "02_DataDetection_V-" + 测(6D4B) + 试(8BD5) + 版(7248)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop';" ^
  "$base = (Get-Location).Path;" ^
  "$src = Join-Path $base '02_DataDetection';" ^
  "$dstName = '02_DataDetection_V-' + [char]0x6D4B + [char]0x8BD5 + [char]0x7248;" ^
  "$dst = Join-Path $base $dstName;" ^
  "if (-not (Test-Path -LiteralPath $src)) { Write-Host ('[ERROR] Source folder not found: ' + $src); exit 1 };" ^
  "if (Test-Path -LiteralPath $dst) { Write-Host ('[INFO] Destination exists, removing: ' + $dst); Remove-Item -LiteralPath $dst -Recurse -Force };" ^
  "Copy-Item -LiteralPath $src -Destination $dst -Recurse -Force;" ^
  "$startBat = Join-Path $dst 'start.bat';" ^
  "if (-not (Test-Path -LiteralPath $startBat)) { Write-Host ('[ERROR] start.bat not found: ' + $startBat); exit 1 };" ^
  "Start-Process explorer.exe -ArgumentList $dst;" ^
  "Start-Process cmd.exe -ArgumentList '/k', ('cd /d \"' + $dst + '\" && call start.bat');" ^
  "Write-Host ('[DONE] Created and started: ' + $dst);"

set "RC=%ERRORLEVEL%"
exit /b %RC%

