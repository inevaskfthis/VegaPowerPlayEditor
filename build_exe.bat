@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo   Vega PowerPlay Editor - portable build
echo ============================================
echo.

REM ---- 1. 寻找带 tkinter 的 Python（不写死安装路径）----
echo [1/6] 查找可用的 Python（需带 tkinter）...
set "PY="

REM 优先用 py launcher，它自己知道装了哪些版本
py -3 -c "import tkinter" >nul 2>&1
if not errorlevel 1 set "PY=py -3"

if not defined PY (
    python -c "import tkinter" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    python3 -c "import tkinter" >nul 2>&1
    if not errorlevel 1 set "PY=python3"
)
if not defined PY (
    echo.
    echo [错误] 未找到带 tkinter 的 Python。
    echo 请先安装 Python（官方安装包默认包含 tkinter），
    echo 或修改本脚本开头的候选路径列表。
    echo.
    pause
    exit /b 1
)
for /f "delims=" %%V in ('%PY% -c "import sys;print(sys.version.split()[0])"') do set PYVER=%%V
echo       使用: %PY%  (Python %PYVER%)
echo.

REM ---- 2. 创建隔离的打包环境（不污染系统 Python）----
if not exist ".build_env\Scripts\python.exe" (
    echo [2/6] 创建隔离打包环境 .build_env ...
    %PY% -m venv .build_env
    if errorlevel 1 goto :fail
) else (
    echo [2/6] 打包环境已存在，跳过创建。
)

REM ---- 3. 安装 PyInstaller ----
echo [3/6] 安装 / 更新 PyInstaller ...
".build_env\Scripts\python.exe" -m pip install --upgrade pip -q
".build_env\Scripts\python.exe" -m pip install --upgrade pyinstaller -q
if errorlevel 1 goto :fail

REM ---- 4. 清理旧产物 ----
REM 注意:PyInstaller 在中文路径下删除上一轮生成的 exe 会失败
REM      (OSError: SHFileOperationW 失败: 0x2),所以这里先手动删除。
echo [4/6] 清理旧产物 ...
if exist "dist\VegaVBIOS编辑器.exe" del /F /Q "dist\VegaVBIOS编辑器.exe"
if exist "dist\VegaVBIOS编辑器_CLI.exe" del /F /Q "dist\VegaVBIOS编辑器_CLI.exe"
if exist "build" rmdir /S /Q "build" >nul 2>&1

REM ---- 5. 打包 GUI 版（单文件，无控制台，双击即用）----
echo [5/6] 正在打包 GUI 版（约需 1-3 分钟）...
".build_env\Scripts\python.exe" -m PyInstaller ^
    --noconfirm --onefile --windowed ^
    --name "VegaVBIOS编辑器" ^
    --distpath "dist" --workpath "build" --specpath "build" ^
    main.py
if errorlevel 1 goto :fail

REM ---- 6. 打包 CLI 版（单文件，保留控制台）----
echo [6/6] 正在打包 CLI 版...
".build_env\Scripts\python.exe" -m PyInstaller ^
    --noconfirm --onefile --console ^
    --name "VegaVBIOS编辑器_CLI" ^
    --distpath "dist" --workpath "build" --specpath "build" ^
    main.py
if errorlevel 1 goto :fail

echo.
echo ============================================
echo   打包完成
echo.
echo   dist\VegaVBIOS编辑器.exe       GUI 版
echo   dist\VegaVBIOS编辑器_CLI.exe   CLI 版
echo.
echo   CLI 用法:
echo     VegaVBIOS编辑器_CLI.exe file.rom --dump
echo     VegaVBIOS编辑器_CLI.exe --diff A.rom B.rom
echo     VegaVBIOS编辑器_CLI.exe --sppt-list
echo ============================================
echo.
pause
exit /b 0

:fail
echo.
echo [失败] 打包过程出错，请检查上方错误信息。
echo.
pause
exit /b 1
