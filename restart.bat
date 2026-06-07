@echo off
cd /d "%~dp0"

echo ====================================
echo  Stopping existing processes...
echo ====================================

REM Kill FastAPI backend on port 8000
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000 ^| findstr LISTENING') do (
    echo Stopping process %%a on port 8000...
    taskkill /F /PID %%a
)

REM Kill Vite frontend on port 5173
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5173 ^| findstr LISTENING') do (
    echo Stopping process %%a on port 5173...
    taskkill /F /PID %%a
)

ping 127.0.0.1 -n 3 >nul

echo.
echo ====================================
echo  Starting FastAPI Backend...
echo ====================================
start "TDD Backend" /D "%~dp0" cmd /k ""C:\Users\Mohammad Irfan\Downloads\deepseek-ai-applications-main\deepseek-ai-applications-main\venv_new\Scripts\python.exe" -m uvicorn api:app --host 0.0.0.0 --port 8000"

ping 127.0.0.1 -n 4 >nul

echo.
echo ====================================
echo  Starting React Frontend...
echo ====================================
start "TDD Frontend" /D "%~dp0frontend" cmd /k "npm run dev"

ping 127.0.0.1 -n 3 >nul

echo.
explorer "%~dp0output"

echo DONE! Backend at http://localhost:8000  Frontend at http://localhost:5173
pause