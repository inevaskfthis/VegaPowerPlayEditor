@echo off
rem AMD Vega 56/64 VBIOS 编辑器启动脚本(使用系统 Python 3.10,自带 tkinter)
cd /d "%~dp0"
start "" "C:\Program Files\Python310\pythonw.exe" main.py %*
