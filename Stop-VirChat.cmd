@echo off
setlocal
cd /d "%~dp0"
echo Stop VirChat? Wait until all replies have finished.
choice /c YN /n /m "Press Y to stop or N to cancel: "
if errorlevel 2 exit /b
powershell.exe -NoProfile -Command "$python = (Resolve-Path '.venv\Scripts\python.exe').Path; $port = if ($env:VIRCHAT_PORT) {[int]$env:VIRCHAT_PORT} else {8080}; $listener = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $port -State Listen -ErrorAction SilentlyContinue; if (!$listener) {Write-Output 'Already stopped'; exit}; $worker = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $listener.OwningProcess); $launcher = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $worker.ParentProcessId); if (($worker.ExecutablePath -eq $python -or $launcher.ExecutablePath -eq $python) -and $worker.CommandLine -match ' server\.py$') {Stop-Process -Id $worker.ProcessId -ErrorAction Stop; Write-Output 'VirChat stopped'} else {Write-Output 'No matching VirChat server found'}"
pause
