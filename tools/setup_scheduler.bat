@echo off
@title Portfolio Monitor - Dagelijkse Scheduler Instellen
echo.
echo  =========================================
echo   Portfolio Monitor -- Task Scheduler
echo   Instellen dagelijkse run op 08:30
echo  =========================================
echo.

REM Bepaal het absolute pad naar de projectmap (relatief t.o.v. dit bat-bestand)
set SCRIPT_DIR=%~dp0..
pushd "%SCRIPT_DIR%"
set PROJECT_DIR=%CD%
popd

REM ── Dagbriefing: elke werkdag om 08:30 ──────────────────────────────────
schtasks /create ^
  /tn "PortfolioMonitor_Dagbriefing" ^
  /tr "cmd /c cd /d \"%PROJECT_DIR%\" && py main.py run --no-browser" ^
  /sc WEEKLY ^
  /d MON,TUE,WED,THU,FRI ^
  /st 08:30 ^
  /f ^
  /rl HIGHEST

if %errorlevel% neq 0 (
    echo  [FOUT] Dagbriefing-taak kon niet worden aangemaakt.
    echo  Probeer dit script als Administrator uit te voeren.
    goto :error
)
echo  [OK] Dagbriefing ingepland: elke werkdag 08:30

REM ── Uitgebreide analyse: elke maandag om 08:30 ──────────────────────────
schtasks /create ^
  /tn "PortfolioMonitor_Extended" ^
  /tr "cmd /c cd /d \"%PROJECT_DIR%\" && py main.py extended --no-browser" ^
  /sc WEEKLY ^
  /d MON ^
  /st 08:35 ^
  /f ^
  /rl HIGHEST

if %errorlevel% neq 0 (
    echo  [FOUT] Extended-taak kon niet worden aangemaakt.
    goto :error
)
echo  [OK] Extended analyse ingepland: elke maandag 08:35

echo.
echo  Taken aangemaakt:
echo    - PortfolioMonitor_Dagbriefing (ma-vr 08:30, snelle run)
echo    - PortfolioMonitor_Extended    (maandag 08:35, volledige analyse)
echo.
echo  Beheer via: Taakplanner (Task Scheduler) of tools\list_scheduler.bat
echo  Verwijderen: tools\remove_scheduler.bat
echo.
pause
goto :eof

:error
echo.
echo  Klik rechts op dit .bat bestand en kies "Als administrator uitvoeren".
pause
