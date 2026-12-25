@echo off
rem Demo: double-click this file. Options: start.bat --lan  /  start.bat --real
chcp 65001 >nul
cd /d "%~dp0"
set "N=node"
if exist runtime\node.exe set "N=runtime\node.exe"
"%N%" -e "const [a,b]=process.versions.node.split('.').map(Number);process.exit(a>22||(a===22&&b>=13)?0:1)" 2>nul
if errorlevel 1 (
  echo Node.js 22.13 or later is required. Install it from nodejs.org, or put node.exe in the runtime folder.
  pause
  exit /b 1
)
if "%~1"=="--real" (
  "%N%" server\index.js --lan
) else (
  "%N%" server\index.js --demo %*
)
pause
