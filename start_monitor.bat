@echo off
REM Portfolio Monitor — dagelijkse briefing
REM Dubbelklik om te starten (of voeg toe aan Windows Task Scheduler)

cd /d "%~dp0"

REM Laad .env als die bestaat
if exist .env (
    for /f "tokens=1,* delims==" %%A in (.env) do (
        if not "%%A"=="" if not "%%A:~0,1%"=="#" set "%%A=%%B"
    )
)

py main.py schedule
pause
