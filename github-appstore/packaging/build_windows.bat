@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0.."

echo ============================================
echo  GitHub App Store - Windows 打包
echo ============================================
echo.

rem ---- 1. 找 Python ----
where py >nul 2>nul
if %errorlevel%==0 (
    set "PY=py -3.12"
    py -3.12 -c "import sys" >nul 2>nul || set "PY=py -3"
    py -3 -c "import sys" >nul 2>nul || set "PY=python"
) else (
    where python >nul 2>nul || (
        echo [错误] 没找到 Python。请先装 Python 3.10 - 3.12（勾选 Add to PATH），再运行本脚本。
        pause
        exit /b 1
    )
    set "PY=python"
)
%PY% --version

rem ---- 2. 建独立打包环境（不污染你的全局 Python）----
if not exist ".venv-build\Scripts\python.exe" (
    echo.
    echo [1/5] 创建打包环境 .venv-build ...
    %PY% -m venv .venv-build || (echo [错误] 创建虚拟环境失败 & pause & exit /b 1)
)
call ".venv-build\Scripts\activate.bat"

echo.
echo [2/5] 安装依赖（首次要几分钟）...
python -m pip install --upgrade pip -q
pip install -q -r requirements.txt pyinstaller pillow || (echo [错误] 依赖安装失败 & pause & exit /b 1)

rem ---- 3. 应用图标 ----
echo.
echo [3/5] 生成应用图标 ...
python tools\make_icons.py || (echo [错误] 图标生成失败 & pause & exit /b 1)

rem ---- 4. 打包 ----
echo.
echo [4/5] PyInstaller 打包（约 2-5 分钟）...
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
pyinstaller ghas.spec --noconfirm --log-level WARN
if not exist "dist\GitHubAppStore\GitHubAppStore.exe" (
    echo [错误] 打包失败，看上面的报错。
    pause
    exit /b 1
)
echo     产物：dist\GitHubAppStore\GitHubAppStore.exe

rem ---- 5. 安装包（没装 NSIS 就自动找一份）----
echo.
echo [5/5] 生成安装包 ...
set "MAKENSIS="
where makensis >nul 2>nul && set "MAKENSIS=makensis"
if not defined MAKENSIS if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
if not defined MAKENSIS if exist "%ProgramFiles%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles%\NSIS\makensis.exe"

if not defined MAKENSIS (
    where winget >nul 2>nul && (
        echo     没装 NSIS，用 winget 自动装一个（约 30 秒）...
        winget install --id NSIS.NSIS -e --silent --accept-package-agreements --accept-source-agreements
        if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set "MAKENSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
    )
)

if defined MAKENSIS (
    echo     用 %MAKENSIS%
    "%MAKENSIS%" /INPUTCHARSET UTF8 packaging\installer.nsi
    if exist "GitHubAppStore-Setup-x64.exe" (
        echo     安装包：GitHubAppStore-Setup-x64.exe
    ) else (
        echo     [警告] 安装包没生成，dist 目录仍可直接运行。
    )
) else (
    echo     [跳过] 没找到也没装上 NSIS。dist\GitHubAppStore\ 已经是可直接运行的绿色版。
    echo            想生成安装包：装 NSIS 3.x ^(https://nsis.sourceforge.io^) 后重跑本脚本。
)

echo.
echo ============================================
echo  完成。可以双击 dist\GitHubAppStore\GitHubAppStore.exe 试一下。
echo  注意：翻译模型不在包里，首次点「译成中文」会提示下载，或运行
echo        GitHubAppStore.exe --download-model
echo ============================================
pause
