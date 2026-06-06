@echo off
@title Portfolio Monitor - Scheduler Status
echo.
echo  Actieve Portfolio Monitor taken:
echo.
schtasks /query /tn "PortfolioMonitor_Dagbriefing" /fo LIST 2>nul || echo  PortfolioMonitor_Dagbriefing: niet gevonden
echo.
schtasks /query /tn "PortfolioMonitor_Extended" /fo LIST 2>nul || echo  PortfolioMonitor_Extended: niet gevonden
echo.
pause
