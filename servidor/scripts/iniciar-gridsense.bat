@echo off
title GridSense - Iniciar
REM ============================================================
REM  GridSense - Inicia Mosquitto, InfluxDB y Node-RED
REM  y abre el dashboard. Cada servicio queda en su ventana.
REM ============================================================

REM --- Pedir permisos de administrador (para detener el servicio de Mosquitto)
net session >nul 2>&1
if errorlevel 1 (
    echo Pidiendo permisos de administrador...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

set "MOSQ_DIR=C:\Program Files\mosquitto"
set "INFLUX_DIR=C:\Program Files\InfluxData"

echo.
echo [1/4] Deteniendo el servicio de Mosquitto de Windows (si estaba activo)...
net stop mosquitto >nul 2>&1

echo [2/4] Iniciando Mosquitto (puertos 1883 y 9001)...
start "GridSense - Mosquitto" /D "%MOSQ_DIR%" mosquitto.exe -v -c mosquitto.conf
set /a n=0
:espera_mosquitto
timeout /t 1 >nul
netstat -an | find ":1883 " | find "LISTENING" >nul
if not errorlevel 1 goto mosquitto_ok
set /a n+=1
if %n% lss 20 goto espera_mosquitto
echo     ERROR: Mosquitto no abrio el puerto 1883. Revisar su ventana.
goto fin
:mosquitto_ok
echo     Mosquitto OK

echo [3/4] Iniciando InfluxDB (puerto 8086)...
start "GridSense - InfluxDB" /D "%INFLUX_DIR%" influxd.exe
set /a n=0
:espera_influx
timeout /t 1 >nul
curl -s http://localhost:8086/health >nul 2>&1
if not errorlevel 1 goto influx_ok
set /a n+=1
if %n% lss 60 goto espera_influx
echo     ERROR: InfluxDB no responde en el puerto 8086. Revisar su ventana.
goto fin
:influx_ok
echo     InfluxDB OK

echo [4/4] Iniciando Node-RED (puerto 1880)...
start "GridSense - Node-RED" node-red
set /a n=0
:espera_nodered
timeout /t 1 >nul
curl -s http://localhost:1880/ >nul 2>&1
if not errorlevel 1 goto nodered_ok
set /a n+=1
if %n% lss 90 goto espera_nodered
echo     ERROR: Node-RED no responde en el puerto 1880. Revisar su ventana.
goto fin
:nodered_ok
echo     Node-RED OK

echo.
echo Todo en marcha. Abriendo el flujo de Node-RED y el dashboard...
start "" "http://localhost:1880/"
timeout /t 1 >nul
start "" "http://localhost:1880/gridsense"
echo.
echo Ahora conecta el ESP32: en unos segundos el dashboard pasa a "Conectado".
echo Para apagar todo, ejecutar detener-gridsense.bat

:fin
echo.
pause
