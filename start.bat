@echo off
echo Starting CacheMind AI...
start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
timeout /t 30
cd /d D:\CacheMind-AI
docker compose up -d
timeout /t 15
start http://localhost:3000
start http://localhost:8000/docs