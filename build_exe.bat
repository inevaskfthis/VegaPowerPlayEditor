@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================
echo   AMD Vega 56/64 VBIOS 编辑器 - 便携版打包
echo ============================================
echo.

REM ---- 1. 自动寻找带 tkinter 的 Python（打包 GUI 必须有 tkinter）----
echo [1/4] 查找可用的 Python（需带 tkinter）...
set "PY="
for %%P in (
    "C:\Program Files\Python310\python.exe"
    "C:\Program Files\Python311\python.exe"
    "C:\Program Files\Python312\python.exe"
    "C:\Python310\python.exe"
    "python"
) do (
    if not defined PY (
        %%P -c "import tkinter" >nul 2>&1
        if not errorlevel 1 (
            set "PY=%%P"
        )
    )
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
    echo [2/4] 创建隔离打包环境 .build_env ...
    %PY% -m venv .build_env
    if errorlevel 1 goto :fail
) else (
    echo [2/4] 打包环境已存在，跳过创建。
)

REM ---- 3. 安装 PyInstaller ----
echo [3/4] 安装 / 更新 PyInstaller ...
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

REM ---- 6. 打包 CLI 版（单文件，保留控制台，用于 --dump / --diff）----
echo [6/6] 正在打包 CLI 版...
".build_env\Scripts\python.exe" -m PyInstaller ^
    --noconfirm --onefile --console ^
    --name "VegaVBIOS编辑器_CLI" ^
    --distpath "dist" --workpath "build" --specpath "build" ^
    main.py
if errorlevel 1 goto :fail

echo.
echo ============================================
echo   打包完成！
echo.
echo   dist\VegaVBIOS编辑器.exe
echo       绿色单文件 GUI 版，复制到任意位置双击运行，
echo       无需安装 Python。
echo.
echo   dist\VegaVBIOS编辑器_CLI.exe
echo       命令行版，用于:
echo         VegaVBIOS编辑器_CLI.exe file.rom --dump
echo         VegaVBIOS编辑器_CLI.exe --diff A.rom B.rom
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
