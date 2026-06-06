@echo off
REM Voer de volledige pipeline éénmalig uit (inclusief Claude briefing)
cd /d "%~dp0"

if exist .env (
    for /f "tokens=1,* delims==" %%A in (.env) do (
        if not "%%A"=="" if not "%%A:~0,1%"=="#" set "%%A=%%B"
    )
)

py main.py run
pause
