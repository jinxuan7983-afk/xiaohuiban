@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 校慧伴 一键启动

set "ROOT=%~dp0"
set "BACKEND=%ROOT%xiaohuiban-backend"
set "FRONTEND=%ROOT%xiaohuiban-web"

echo ============================================================
echo   校慧伴 一键启动
echo   后端 API  http://localhost:8000/docs
echo   前端页面  http://localhost:5173
echo ============================================================
echo.

REM ---------- 1. 后端虚拟环境 ----------
if exist "%BACKEND%\venv\Scripts\python.exe" goto venv_ok
echo [1/5] 未检测到后端虚拟环境，正在创建并安装依赖（首次运行需几分钟）...
cd /d "%BACKEND%"
python -m venv venv
if errorlevel 1 (
    echo [X] 创建虚拟环境失败，请确认已安装 Python 3.10+ 并加入 PATH
    pause
    exit /b 1
)
"venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [X] 后端依赖安装失败，请检查网络后重试
    pause
    exit /b 1
)
:venv_ok
echo [1/5] 后端虚拟环境 OK

REM ---------- 2. .env 配置 ----------
if exist "%BACKEND%\.env" goto env_ok
if exist "%BACKEND%\.env.example" copy "%BACKEND%\.env.example" "%BACKEND%\.env" >nul
if exist "%BACKEND%\.env" (
    echo [2/5] 已从 .env.example 生成 .env —— 请编辑填入 DEEPSEEK_API_KEY，否则 LLM 功能不可用
) else (
    echo [2/5] [注意] 未找到 .env 文件，LLM 相关功能将不可用
)
goto env_done
:env_ok
echo [2/5] .env 配置 OK
:env_done

REM ---------- 3. 前端依赖 ----------
if exist "%FRONTEND%\node_modules" goto npm_ok
echo [3/5] 未检测到前端依赖，正在 npm install（首次运行需几分钟）...
cd /d "%FRONTEND%"
call npm install
if errorlevel 1 (
    echo [X] 前端依赖安装失败，请确认已安装 Node.js 18+ 并加入 PATH
    pause
    exit /b 1
)
:npm_ok
echo [3/5] 前端依赖 OK

REM ---------- 4. 端口占用检查 ----------
echo [4/5] 检查端口占用...
call :ensure_port 8000
if errorlevel 1 exit /b 1
call :ensure_port 5173
if errorlevel 1 exit /b 1

REM ---------- 5. 启动 ----------
echo [5/5] 启动服务...
cd /d "%BACKEND%"
start "校慧伴-后端(8000)" cmd /k "venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000"

echo      等待后端就绪（首次启动会初始化数据库/知识库，最长约 90 秒）...
set /a TRIES=0
:wait_health
ping -n 3 127.0.0.1 >nul
curl -s -o nul http://127.0.0.1:8000/api/health 2>nul
if not errorlevel 1 goto health_ok
set /a TRIES+=1
if %TRIES% geq 45 goto health_slow
goto wait_health

:health_slow
echo      [注意] 后端探测 %TRIES% 次仍未就绪，继续启动前端（请查看后端窗口日志排查）
goto start_frontend

:health_ok
echo      后端已就绪 ✓

:start_frontend
cd /d "%FRONTEND%"
start "校慧伴-前端(5173)" cmd /k "npm run dev"

ping -n 5 127.0.0.1 >nul
start "" http://localhost:5173

echo.
echo ============================================================
echo   启动完成！
echo   - 前端:  http://localhost:5173 （浏览器已自动打开）
echo   - 后端:  http://localhost:8000/docs
echo   - 两个命令行窗口是服务日志，关闭窗口即停止对应服务
echo   - 也可双击 停止校慧伴.bat 一键停止
echo ============================================================
echo.
pause
exit /b 0

REM ========== 子过程：确保端口可用（被占则展示进程并询问） ==========
:ensure_port
set "PORT=%~1"
set "PIDS="
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /r /c:":%PORT% " ^| findstr "LISTENING"') do set "PIDS=!PIDS! %%a"
if not defined PIDS (
    echo      端口 %PORT% 空闲 ✓
    exit /b 0
)
echo      [注意] 端口 %PORT% 被占用（PID:!PIDS!）
for %%p in (!PIDS!) do call :show_pid %%p
choice /c YN /m "      是否结束以上进程并继续"
if errorlevel 2 (
    echo [X] 已取消。请手动释放端口 %PORT% 后重试。
    exit /b 1
)
for %%p in (!PIDS!) do taskkill /f /pid %%p >nul 2>&1
ping -n 2 127.0.0.1 >nul
echo      端口 %PORT% 已释放 ✓
exit /b 0

:show_pid
for /f "skip=3 tokens=1" %%n in ('tasklist /fi "PID eq %1" 2^>nul') do (
    if not "%%n"=="INFO:" echo        PID %1 → %%n
)
exit /b 0
