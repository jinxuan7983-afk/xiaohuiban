@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 校慧伴 一键停止

echo 正在查找校慧伴服务进程...
echo.
call :stop_port 8000 后端
echo.
call :stop_port 5173 前端
echo.
echo 处理完毕。若服务窗口仍在，可直接关闭对应命令行窗口。
echo.
pause
exit /b 0

REM ========== 子过程：停止监听指定端口的进程（展示后询问） ==========
:stop_port
set "PORT=%~1"
set "NAME=%~2"
set "PIDS="
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /r /c:":%PORT% " ^| findstr "LISTENING"') do set "PIDS=!PIDS! %%a"
if not defined PIDS (
    echo [%NAME%] 端口 %PORT% 无监听进程 ✓
    exit /b 0
)
echo [%NAME%] 端口 %PORT% 有进程监听（PID:!PIDS!）
for %%p in (!PIDS!) do call :show_pid %%p
choice /c YN /m "[%NAME%] 结束以上进程"
if errorlevel 2 (
    echo [%NAME%] 已跳过
    exit /b 0
)
for %%p in (!PIDS!) do taskkill /f /pid %%p >nul 2>&1
echo [%NAME%] 已结束 ✓
exit /b 0

:show_pid
for /f "skip=3 tokens=1" %%n in ('tasklist /fi "PID eq %1" 2^>nul') do (
    if not "%%n"=="INFO:" echo        PID %1 → %%n
)
exit /b 0
