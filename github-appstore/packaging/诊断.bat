@echo off
chcp 936 >nul
cd /d "%~dp0"
echo ============================================
echo  GitHub App Store 启动诊断
echo ============================================
echo.
echo [1/2] 环境自检（Python / 界面库 / 翻译库 / 离线目录）
echo --------------------------------------------
"%~dp0runtime\python.exe" "%~dp0app\win_selfcheck.py"
echo.
echo [2/2] 直接启动主程序（出错的文字会留在下面，方便截图）
echo --------------------------------------------
"%~dp0runtime\python.exe" "%~dp0app\run.py"
echo.
echo 程序已退出。上面若有一段 Traceback，把它整段发出来就能定位。
pause
