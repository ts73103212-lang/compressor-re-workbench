@echo off
setlocal
cd /d "%~dp0"
title 圧縮機ワークベンチ
set PYTHONUTF8=1
set PY=
py -3.13 -c "1" >nul 2>nul && set PY=py -3.13
if not defined PY py -3.12 -c "1" >nul 2>nul && set PY=py -3.12
if not defined PY python -c "import sys; sys.exit(not (3,12)<=sys.version_info[:2]<=(3,13))" >nul 2>nul && set PY=python
if not defined PY (
  echo Python 3.12 または 3.13 が見つかりません。
  echo https://www.python.org/downloads/ から 64 ビット版を導入し、もう一度このファイルを開いてください。
  echo 導入画面では「Add python.exe to PATH」にチェックを入れてください。
  pause
  exit /b 1
)
%PY% tools\launch.py %*
if errorlevel 1 pause
