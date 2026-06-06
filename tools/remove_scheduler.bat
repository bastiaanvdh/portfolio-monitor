@echo off
@title Portfolio Monitor - Scheduler Verwijderen
echo.
echo  =========================================
echo   Portfolio Monitor -- Scheduler verwijderen
echo  =========================================
echo.

schtasks /delete /tn "PortfolioMonitor_Dagbriefing" /f
if %errorlevel% equ 0 (echo  [OK] PortfolioMonitor_Dagbriefing verwijderd) else (echo  [INFO] Taak niet gevonden of al verwijderd)

schtasks /delete /tn "PortfolioMonitor_Extended" /f
if %errorlevel% equ 0 (echo  [OK] PortfolioMonitor_Extended verwijderd) else (echo  [INFO] Taak niet gevonden of al verwijderd)

echo.
pause
