@echo off
rem ==========================================================================
rem  RAGRAF Enterprise - activation launcher (Windows).
rem
rem  ASCII only on purpose: the Russian messages live in activate_ragraf.py,
rem  which sets UTF-8 by itself. This file only finds Python and starts it.
rem
rem  Deviations from a usual .bat are deliberate:
rem    * no GOTO and no labels. The project keeps every shipped file at LF
rem      (.gitattributes: "* text=auto eol=lf"), and it is labels and GOTO that
rem      misbehave in an LF-only batch file. Straight-line IF blocks work in
rem      both line endings, so this launcher stays safe after a git checkout;
rem    * PAUSE at the end: the file is meant to be double-clicked, and without
rem      it the window closes before the reason of a refusal can be read.
rem
rem  Usage:
rem    Activate-RAGRAF.bat              activate with edition.license from here
rem    Activate-RAGRAF.bat --request    create a request for THIS installation
rem    Activate-RAGRAF.bat --bind       strict check: signature, key, fingerprint
rem    Activate-RAGRAF.bat --status     show what is active now
rem    Activate-RAGRAF.bat --help       full help
rem    drop edition.license onto this file  = activation with that license
rem ==========================================================================
setlocal EnableExtensions
chcp 65001 >nul 2>&1

set "HERE=%~dp0"
set "PY="

python -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=python"

if not defined PY (
  py -3 -c "import sys" >nul 2>&1
  if not errorlevel 1 set "PY=py -3"
)

if not defined PY (
  echo.
  echo [ERROR] Python 3 was not found in PATH.
  echo RAGRAF needs Python to run: https://www.python.org/downloads/
  echo During setup enable "Add python.exe to PATH", then run this file again.
  echo.
  pause
  exit /b 2
)

rem A dropped file (edition.license) is passed as --license. The file name is
rem collected into DROP first, on purpose: a nested `if ... if ... ( ) else ( )`
rem binds the ELSE to the INNER if, so with no arguments NEITHER branch ran -
rem measured 30.10.2026 on the published 0.5.1: double click printed
rem "[OK] activation finished" while doing nothing at all.
set "DROP="
if not "%~1"=="" if exist "%~1" set "DROP=%~1"

if defined DROP (
  %PY% "%HERE%activate_ragraf.py" --license "%DROP%"
) else (
  %PY% "%HERE%activate_ragraf.py" %*
)

set "CODE=%ERRORLEVEL%"
echo.
if "%CODE%"=="0" echo [OK] activation finished, edition is active.
if not "%CODE%"=="0" echo [FAIL] activation did not finish, code %CODE%. The reason is printed above.
pause
exit /b %CODE%
