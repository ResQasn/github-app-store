; GitHub App Store 安装脚本（NSIS 3 · Unicode · 64 位）
;
; 生成安装包：
;   1. 先在项目根打包：pyinstaller ghas.spec --noconfirm   → dist\GitHubAppStore\
;   2. 再执行：makensis packaging\installer.nsi            → GitHubAppStore-Setup-x64.exe
;
; 说明：安装包里**不含** 601 MB 的翻译模型。完成页给一个默认勾选的选项，
;      勾着点「完成」就调 GitHubAppStore.exe --download-model 去下模型（带进度窗口）。

Unicode true

!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"

!define APP_NAME "GitHub App Store"
!define APP_EXE "GitHubAppStore.exe"
!define APP_PUBLISHER "GHAS"
!define APP_VERSION "1.0.0"
!define APP_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\GitHubAppStore"

Name "${APP_NAME}"
OutFile "..\GitHubAppStore-Setup-x64.exe"
InstallDir "$PROGRAMFILES64\${APP_NAME}"
InstallDirRegKey HKLM "${APP_KEY}" "InstallLocation"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
BrandingText "${APP_NAME} ${APP_VERSION}"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "FileDescription" "${APP_NAME} 安装程序"
VIAddVersionKey "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey "FileVersion" "${APP_VERSION}"
VIAddVersionKey "ProductVersion" "${APP_VERSION}"
VIAddVersionKey "LegalCopyright" "开源软件，安装包来自各自仓库的 Release"

; ------------------------------------------------------------------ 界面
!define MUI_ICON "..\assets\app.ico"
!define MUI_UNICON "..\assets\app.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "安装 ${APP_NAME}"
!define MUI_WELCOMEPAGE_TEXT "把 GitHub 变成应用商店：浏览开源桌面软件、看说明、挑版本、下载官方安装包。$\r$\n$\r$\n内置 ${APP_VERSION} 版目录与本地翻译模型支持。$\r$\n$\r$\n需要 64 位 Windows 10 或更高版本。"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "安装完成"
!define MUI_FINISHPAGE_TEXT "${APP_NAME} 已装好。$\r$\n$\r$\n翻译功能靠一个本地小模型（约 601 MB），它不在安装包里。勾选下面这项，点「完成」就会开始下载，下完永久离线可用；不勾也行，随时在「设置 → 翻译」里下。$\r$\n$\r$\n桌面上有快捷方式，双击即可启动。"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "现在下载内置翻译模型（约 601 MB）"
!define MUI_FINISHPAGE_RUN_FUNCTION "DownloadModel"
!define MUI_FINISHPAGE_NOREBOOTSUPPORT
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; ------------------------------------------------------------------ 安装
Section "主程序" SEC_MAIN
  SectionIn RO
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "${APP_NAME} 需要 64 位 Windows 10 或更高版本。"
    Abort
  ${EndIf}

  SetRegView 64
  SetOutPath "$INSTDIR"
  ; 先清掉旧版本残留的 PyInstaller 内部目录，避免新旧 dll 混在一起
  RMDir /r "$INSTDIR\_internal"
  File /r "..\dist\GitHubAppStore\*.*"

  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  WriteRegStr HKLM "${APP_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM "${APP_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "${APP_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "${APP_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKLM "${APP_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${APP_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${APP_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${APP_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${APP_KEY}" "NoRepair" 1

  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKLM "${APP_KEY}" "EstimatedSize" "$0"
SectionEnd

Function DownloadModel
  ; --download-model 自带进度窗口；模型已存在时会直接退出
  Exec '"$INSTDIR\${APP_EXE}" --download-model'
FunctionEnd

; ------------------------------------------------------------------ 卸载
Section "Uninstall"
  SetRegView 64
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"

  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"

  DeleteRegKey HKLM "${APP_KEY}"

  ; 用户数据（配置、下载记录、601 MB 的翻译模型）单独问一句
  IfFileExists "$PROFILE\.github-appstore\*.*" 0 +3
  MessageBox MB_YESNO|MB_ICONQUESTION "是否同时删除配置、下载记录和已下载的翻译模型？$\r$\n位置：$PROFILE\.github-appstore（约 601 MB 以上）" IDNO +2
  RMDir /r "$PROFILE\.github-appstore"
SectionEnd
