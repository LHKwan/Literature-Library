@echo off
rem Opens the literature library app in your browser.
rem Keep the black window open while you use the app; close it to stop the app.
rem To use a library kept elsewhere (e.g. in OneDrive), drag its folder onto this file once:
rem it is remembered, and later double-clicks open it.
setlocal
cd /d "%~dp0"
set "SCRIPT=%~dp0library_tools\build_library.py"
set "PY="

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

if not defined PY (
  echo Could not find the "literature" Python environment.
  echo To create it, open "Anaconda Prompt", go to the library_tools folder and run
  echo     conda env create -f environment.yml
  echo If you have created it, "conda env list" shows where it is. See library_tools\README.md.
  echo.
  pause
  exit /b 1
)
echo Using "%PY%"
title Literature library
rem A folder dragged onto this file: open it and remember it.
if "%~1"=="" goto plain
if not exist "%~1\" goto plain
set "LIB=%~f1"
rem A drive root such as D:\ would end in \" , which Python reads as a quote: add a dot.
if "%LIB:~-1%"=="\" set "LIB=%LIB%."
"%PY%" "%SCRIPT%" "%LIB%" --remember --serve
if errorlevel 1 pause
exit /b
:plain
"%PY%" "%SCRIPT%" --serve
if errorlevel 1 pause
