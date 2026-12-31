@echo off
rem Opens the literature library app in your browser.
rem Keep the black window open while you use the app; close it to stop the app.
rem To use a library kept elsewhere (e.g. in OneDrive), drag its folder onto this file once:
rem it is remembered, and later double-clicks open it.
setlocal
cd /d "%~dp0"
set "SCRIPT=%~dp0library_tools\build_library.py"
set "PY="

rem The first Python that fits is used.
rem 1. Conda's own list of environments (conda adds each new one; the newest wins).
set "ENVLIST=%USERPROFILE%\.conda\environments.txt"
if exist "%ENVLIST%" (
  for /f "usebackq delims=" %%L in ("%ENVLIST%") do (
    if /i "%%~nxL"=="literature" if exist "%%~L\python.exe" set "PY=%%~L\python.exe"
  )
)

rem 2. The usual install folders, in case that list is missing.
if not defined PY for %%D in ("%USERPROFILE%\miniconda3" "%USERPROFILE%\miniforge3" "%USERPROFILE%\anaconda3" "%USERPROFILE%\.conda" "%LOCALAPPDATA%\miniconda3" "%LOCALAPPDATA%\miniforge3" "%LOCALAPPDATA%\anaconda3" "%LOCALAPPDATA%\conda\conda" "%LOCALAPPDATA%\Continuum\anaconda3" "%ProgramData%\miniconda3" "%ProgramData%\miniforge3" "%ProgramData%\anaconda3" "%SystemDrive%\Miniconda3" "%SystemDrive%\miniforge3" "%SystemDrive%\Anaconda3") do (
  if not defined PY if exist "%%~D\envs\literature\python.exe" set "PY=%%~D\envs\literature\python.exe"
)

rem PY is a whole command, with its quotes: step 3 may add an option to it.
if defined PY set PY="%PY%"
if defined PY goto found

rem 3. Any other Python that has the packages: those on the PATH, then the newest that "py" knows.
rem Each one is tried, since Windows has a python.exe of its own that only points to the Store.
set "RECENT=import sys; sys.exit(sys.version_info < (3, 10))"
set "READY=import sys, pypdf; sys.exit(sys.version_info < (3, 10))"
set "BARE="
rem "py" may otherwise download a Python without asking.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
for /f "delims=" %%P in ('where $PATH:python.exe 2^>nul') do if not defined PY (
  "%%P" -c "%READY%" >nul 2>nul && set PY="%%P"
  if not defined PY if not defined BARE "%%P" -c "%RECENT%" >nul 2>nul && set BARE="%%P"
)
for /f "delims=" %%P in ('where $PATH:py.exe 2^>nul') do if not defined PY (
  "%%P" -3 -c "%READY%" >nul 2>nul && set PY="%%P" -3
  if not defined PY if not defined BARE "%%P" -3 -c "%RECENT%" >nul 2>nul && set BARE="%%P" -3
)
if defined PY goto found
if defined BARE goto bare

echo Could not find Python 3.10 or newer.
echo Install it from https://www.python.org/downloads/ and open this file again.
echo Or, with conda: open "Anaconda Prompt", go to the library_tools folder and run
echo     conda env create -f environment.yml
echo If you have done so, "conda env list" shows where it is. See library_tools\README.md.
echo.
pause
exit /b 1

:bare
echo Python is there, but not the packages that the library needs.
echo To install them, copy this line into a Command Prompt, then open this file again:
echo     %BARE% -m pip install pypdf pypdfium2
echo.
pause
exit /b 1

:found
echo Using %PY%
title Literature library
rem A folder dragged onto this file: open it and remember it.
if "%~1"=="" goto plain
if not exist "%~1\" goto plain
set "LIB=%~f1"
rem A drive root such as D:\ would end in \" , which Python reads as a quote: add a dot.
if "%LIB:~-1%"=="\" set "LIB=%LIB%."
%PY% "%SCRIPT%" "%LIB%" --remember --serve
if errorlevel 1 pause
exit /b
:plain
%PY% "%SCRIPT%" --serve
if errorlevel 1 pause
