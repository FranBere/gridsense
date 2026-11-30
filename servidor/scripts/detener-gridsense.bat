@echo off
title GridSense - Detener
REM ============================================================
REM  GridSense - Detiene Node-RED, InfluxDB y Mosquitto
REM ============================================================

REM --- Pedir permisos de administrador (para detener el servicio de Mosquitto)
net session >nul 2>&1
if errorlevel 1 (
    echo Pidiendo permisos de administrador...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo.
echo [1/3] Deteniendo Node-RED...
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | Where-Object { $_.CommandLine -match 'node-red' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"

echo [2/3] Deteniendo InfluxDB...
taskkill /IM influxd.exe /F >nul 2>&1

echo [3/3] Deteniendo Mosquitto (ventana y servicio de Windows)...
taskkill /IM mosquitto.exe /F >nul 2>&1
net stop mosquitto >nul 2>&1

echo.
echo Comprobando puertos...
set "abierto="
for %%p in (1883 9001 8086 1880) do (
    netstat -an | find ":%%p " | find "LISTENING" >nul && (echo     Puerto %%p sigue abierto & set "abierto=1")
)
if not defined abierto echo     Todo detenido: puertos 1883, 9001, 8086 y 1880 libres.

echo.
pause
