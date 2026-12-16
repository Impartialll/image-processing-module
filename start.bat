@echo off
setlocal
cd /d "%~dp0"

docker version >nul 2>&1
if errorlevel 1 goto nodocker

if exist .env goto run
powershell -NoProfile -Command "$k = -join (1..2 | ForEach-Object { [guid]::NewGuid().ToString('N') }); (Get-Content .env.example) -replace '^API_KEY=.*', ('API_KEY=' + $k) | Set-Content .env -Encoding ascii"
if errorlevel 1 goto failed

:run
docker compose up -d --build --wait
if errorlevel 1 goto failed

echo.
echo Module:     http://127.0.0.1:8000
echo Prometheus: http://127.0.0.1:9090
echo.
echo API key for the form:
for /f "tokens=2 delims==" %%k in ('findstr /b "API_KEY=" .env') do echo %%k
echo.
start "" http://127.0.0.1:8000
pause
exit /b 0

:nodocker
echo Docker is not running. Start Docker Desktop, wait for "Engine running" and try again.
pause
exit /b 1

:failed
echo Start failed. See the message above.
pause
exit /b 1
