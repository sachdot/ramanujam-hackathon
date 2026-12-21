# TRAFFIQ Live Judge Demo Helper (Windows PowerShell)
# Runs fixed-time baseline first, pauses, then runs adaptive controller on the
# exact same 'unequal' scenario (seed 1, 400 s, --gui --log-cycles --delay 100).

$ErrorActionPreference = "Stop"
$PythonExe = ".\.venv\Scripts\python.exe"

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  TRAFFIQ Demo 1/2: FIXED-TIME Baseline (30/30 s)" -ForegroundColor Cyan
Write-Host "  Scenario: unequal (700 NS / 200 EW veh/h), seed 1, 400 s" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
& $PythonExe main.py --controller fixed --scenario unequal --seed 1 --duration 400 --gui --log-cycles --delay 100 --tag demo_fixed_unequal_400

Write-Host ""
Read-Host "Press Enter to launch Demo 2/2 (ADAPTIVE Controller)..."

Write-Host "==========================================================" -ForegroundColor Green
Write-Host "  TRAFFIQ Demo 2/2: ADAPTIVE Controller (optimizer)" -ForegroundColor Green
Write-Host "  Scenario: unequal (700 NS / 200 EW veh/h), seed 1, 400 s" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
& $PythonExe main.py --controller adaptive --scenario unequal --seed 1 --duration 400 --gui --log-cycles --delay 100 --tag demo_adaptive_unequal_400

Write-Host ""
Write-Host "Both demos finished." -ForegroundColor Yellow
