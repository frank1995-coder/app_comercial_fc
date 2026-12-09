# Registra la tarea programada de Windows: ETL incremental todos los días a las 02:00.
# Ejecutar una vez, en PowerShell:  .\duckdb\programar_tarea.ps1
$raiz   = Split-Path -Parent $PSScriptRoot
$python = Join-Path $raiz ".venv\Scripts\python.exe"
$script = Join-Path $raiz "duckdb\run_etl.py"
# Dos pasos en orden: SQL Server y luego SharePoint
$accion  = @(
    New-ScheduledTaskAction -Execute $python -Argument "`"$script`" cargar" -WorkingDirectory $raiz
    New-ScheduledTaskAction -Execute $python -Argument "`"$script`" sharepoint" -WorkingDirectory $raiz
)
$trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
$config  = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 4) -WakeToRun
Register-ScheduledTask -TaskName "ETL_DuckDB_Farmcorp" -Action $accion -Trigger $trigger -Settings $config -Force
