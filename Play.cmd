@echo off
rem Play the Windows build. Usage: Play.cmd [1080^|1440^|2160] [window]
setlocal
cd /d "%~dp0port"
set PORT_RES=1440
if not "%~1"=="" set PORT_RES=%~1
set PORT_FULLSCREEN=1
if /i "%~2"=="window" set PORT_FULLSCREEN=0
if not exist logs mkdir logs
if not exist save mkdir save
build\nfl2k28_recomp.exe "%~dp0disc-modded" "%~dp0port\save" 2>logs\play.log >logs\play.out.log
