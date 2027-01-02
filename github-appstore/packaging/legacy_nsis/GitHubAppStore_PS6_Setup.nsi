; GitHub App Store —— Windows 安装程序（NSIS 3 · PySide6 版）
;
; 编译（Linux 上即可，不需要 Windows）：
;   NSISDIR=/home/user/tmp/nsisroot/usr/share/nsis \
;   /home/user/tmp/nsisroot/usr/bin/makensis packaging/GitHubAppStore_PS6_Setup.nsi
;
; 前提：先跑 python tools/build_win_ps6.py，组装出 ${STAGE}：
;   runtime\   Python 3.12.8 embeddable + PySide6 6.12.1 / Qt 6.12.1（裁剪）+ ctranslate2 4.9 / sentencepiece / numpy / requests / markdown
;   app\       run.py、ghas 包（含 1007 应用离线目录）、assets、win_selfcheck.py
;
; 安装包本身约 60 MB（不含翻译模型）。模型在组件页勾选后由
; `runtime\pythonw.exe app\run.py --download-model` 现场下载（Qt 进度窗、断点续传、三源自动切换）。

!define STAGE "/home/user/tmp/ps6build/stage/GitHubAppStore"
!define APP "GitHub App Store"
!define APPID "GitHubAppStore"
!define VER "1.3.1"
!define PUBLISHER "GitHub App Store"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "WinVer.nsh"

Name "${APP}"
OutFile "GitHubAppStore_v${VER}_Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\GitHub App Store"
InstallDirRegKey HKCU "Software\${APPID}" "InstallDir"
RequestExecutionLevel user
Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
BrandingText "${APP} · 把 GitHub 变成应用商店"

VIProductVersion "${VER}.0"
VIAddVersionKey "ProductName" "${APP}"
VIAddVersionKey "FileDescription" "${APP} 安装程序（PySide6 6.12 / Python 3.12，Windows 10 / 11）"
VIAddVersionKey "FileVersion" "${VER}"
VIAddVersionKey "ProductVersion" "${VER}"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "LegalCopyright" "开源示例程序，安装包不含翻译模型"

; ---------------------------------------------------------------- 系统检查
; Qt 6 只支持 Windows 10 1809 及以上：在 Win7 / 8 上装这个包，双击图标会毫无反应，
; 这正是「装了打不开」最常见的一种。这里直接拦下来，告诉用户去下 for Win7 那个包。
Function .onInit
  ${IfNot} ${AtLeastWin10}
    ${If} ${Silent}
      ; 静默更新时绝不能弹窗：窗口没人点，安装就卡在那里，用户看到的就是「安装错误」。
      ; 返回码 3 = 系统版本不符，更新器会提示去下对应的包。
      SetErrorLevel 3
      Quit
    ${EndIf}
    MessageBox MB_ICONSTOP|MB_OK \
      "这个版本要求 Windows 10 或 Windows 11（内置 Qt 6，Windows 7 / 8 跑不起来，装上也只会双击没反应）。$\r$\n$\r$\n请下载文件名带 for_Win7 的那个安装包：界面、功能完全一样，内置的是支持 Windows 7 的运行时。$\r$\n$\r$\n如果你用的确实是 Windows 10 / 11：右键这个安装包 → 属性 → 兼容性，把「以兼容模式运行」取消掉再双击。"
    Abort
  ${EndIf}
FunctionEnd

; ---------------------------------------------------------------- 界面外观
!define MUI_ABORTWARNING
!define MUI_ICON "${STAGE}\app\assets\ghas.ico"
!define MUI_UNICON "${STAGE}\app\assets\ghas.ico"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_BITMAP "install\header.bmp"
!define MUI_HEADERIMAGE_RIGHT
!define MUI_WELCOMEFINISHPAGE_BITMAP "install\welcome.bmp"
!define MUI_BGCOLOR "FFFFFF"
!define MUI_WELCOMEPAGE_TITLE "安装 ${APP}"
!define MUI_WELCOMEPAGE_TEXT "主版本：Windows 10 / 11 上更现代的那一套。$\r$\n$\r$\n· 收录 2500+ 个开源桌面软件，10 个分类随便翻，看说明、挑版本、直接下官方安装包$\r$\n· 内置离线目录，不联网也能先逛；六条免 Token 的国内线路自动加速$\r$\n· README 一键译成中文，用随程序内置的小模型本地推理，不联网$\r$\n$\r$\n自带 Python 3.12 与 PySide6 6.12，不需要你另装 Python；不需要管理员权限，不写系统目录。$\r$\n$\r$\nWindows 7 请改用 for Win7 的那个安装包（内置 Python 3.8）。"
!define MUI_FINISHPAGE_TITLE "装好了"
!define MUI_FINISHPAGE_TEXT "${APP} 已安装到：$\r$\n$INSTDIR$\r$\n$\r$\n想看使用说明，见安装目录里的「使用说明.txt」。$\r$\n内置翻译模型若已下载，现在就能离线翻译 README；没下也没关系，第一次点「译成中文」会提示下载。"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 ${APP}"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"

; ---------------------------------------------------------------- 主程序
Section "主程序（必需，约 210 MB）" SEC_APP
  SectionIn RO
  ; ---------------------------------------------------------------- 铺错位置自愈
  ; 1.2.31 ~ 1.3.0 的安装脚本把 runtime / app 的内容直接写到了安装目录根下
  ; （少了 SetOutPath，File /r 全铺在 $INSTDIR），所以那些版本双击必然没反应。
  ; 这里把根目录里明显属于运行时和应用的残留清掉，再按正确结构重铺。
  ${If} ${FileExists} "$INSTDIR\python38.dll"
  ${OrIf} ${FileExists} "$INSTDIR\python312.dll"
    DetailPrint "检测到上一次装错位置留下的文件，正在清理…"
    RMDir /r "$INSTDIR\Lib"
    RMDir /r "$INSTDIR\ghas"
    RMDir /r "$INSTDIR\assets"
    Delete "$INSTDIR\*.pyd"
    Delete "$INSTDIR\*.dll"
    Delete "$INSTDIR\*.zip"
    Delete "$INSTDIR\*.py"
    Delete "$INSTDIR\*._pth"
    Delete "$INSTDIR\LICENSE.txt"
  ${EndIf}

  ; ---------------------------------------------------------------- 脏安装自愈
  ; 同一个 runtime 里同时出现 Python 3.8 与 3.12（python38.dll + python312.dll），
  ; 说明上一次装了「另一个族」的包：pythonw.exe 与 site-packages 互相打脸，
  ; 双击必然没反应。这种半残状态必须整目录清掉重铺，不然修不好。
  ${If} ${FileExists} "$INSTDIR\runtime\python312.dll"
  ${AndIf} ${FileExists} "$INSTDIR\runtime\python38.dll"
    DetailPrint "检测到两套运行时混在一起（上次装错了包），正在修复…"
    RMDir /r "$INSTDIR\runtime"
    RMDir /r "$INSTDIR\app"
  ${EndIf}

  ; ---------------------------------------------------------------- 占用检查
  ; 程序还在跑的时候文件被占用，覆盖写会失败 —— 用户看到的就是「安装错误」。
  ; 先以追加模式试开 run.py 探一下占用，不改内容；点「重试」会再探一次。
  ${If} ${FileExists} "$INSTDIR\app\run.py"
    ClearErrors
    FileOpen $9 "$INSTDIR\app\run.py" a
    ${If} ${Errors}
      ${If} ${Silent}
        SetErrorLevel 4
        Quit
      ${EndIf}
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION \
        "GitHub App Store 好像还在运行（或者是窗口刚关掉、进程还没退干净）。$\r$\n$\r$\n请先在任务栏 / 托盘里把它完全退出，然后点「重试」。" \
        IDRETRY ghas_try_open
      Abort
      ghas_try_open:
      ClearErrors
      FileOpen $9 "$INSTDIR\app\run.py" a
      ${If} ${Errors}
        Abort
      ${EndIf}
    ${EndIf}
    FileClose $9
  ${EndIf}
  ; 1.1 版留下的快捷方式（那时带 (Qt5) 后缀），升级时一并清掉
  Delete "$SMPROGRAMS\GitHub App Store (Qt5).lnk"
  Delete "$DESKTOP\GitHub App Store (Qt5).lnk"
  ${If} ${FileExists} "$INSTDIR\runtime\python38.dll"
    ${If} ${Silent}
      ; 静默更新走到这里 = 有人挑错了包。什么都不做，保住老版本能开；
      ; 半删半装会把 python38 与 python312 混进同一个 runtime，双击毫无反应。
      SetErrorLevel 2
      Quit
    ${EndIf}
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION \
      "这台电脑上已经装了另一版 GitHub App Store（Windows 7 / 老机器那一版）。$\r$\n$\r$\n同一时间只需要一个：这一版要求 Windows 10 / 11，继续装会替换掉那一版。$\r$\n$\r$\n要继续吗？" \
      /SD IDOK IDOK +2
    Abort
    ; 用户选「确定」要继续：先清掉上一版的运行时与程序，避免 python38 / python312 混在一起
    DetailPrint "清理上一版的运行时与程序文件…"
    RMDir /r "$INSTDIR\runtime"
    RMDir /r "$INSTDIR\app"
  ${EndIf}
  SetOutPath "$INSTDIR"
  SetOverwrite on

  ; 运行时只在缺失时铺。更新时 update.exe 拉起的更新窗口正跑在 runtime 里，
  ; 强行覆盖 pythonw.exe / Qt 的 dll 会失败，把安装搞成半残（1.2.3 覆盖安装
  ; 偶发「装完打不开」就是这里丢的文件）。
  ${If} ${FileExists} "$INSTDIR\runtime\python312.dll"
    ${AndIfNot} ${FileExists} "$INSTDIR\runtime\python38.dll"
    DetailPrint "检测到已有运行时，保留不动（这样更新不会打断正在运行的更新窗口）"
  ${Else}
    RMDir /r "$INSTDIR\runtime"
    DetailPrint "正在铺 Python 运行时…"
    SetOutPath "$INSTDIR\runtime"
    File /r "${STAGE}\runtime\*.*"
  ${EndIf}

  ; 程序本体与更新器每次覆盖。这两个目录里没有正在执行的 exe，
  ; 先删干净再铺，避免旧模块残留。
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\updater"
  SetOutPath "$INSTDIR\app"
  File /r "${STAGE}\app\*.*"
  SetOutPath "$INSTDIR\updater"
  File /r "${STAGE}\updater\*.*"
  SetOutPath "$INSTDIR"
  File "${STAGE}\update.exe"
  ; 启动器：快捷方式指向它，而不是 runtime\pythonw.exe
  ; （pythonw 起不来时，直指它的快捷方式在桌面上会变成一张白纸，双击也没任何提示）
  File "${STAGE}\GitHubAppStore.exe"

  CreateDirectory "$SMPROGRAMS"
  CreateShortCut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\GitHubAppStore.exe" '' \
                 "$INSTDIR\GitHubAppStore.exe" 0 SW_SHOWNORMAL "" "${APP}"

  WriteUninstaller "$INSTDIR\uninstall.exe"

  WriteRegStr HKCU "Software\${APPID}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\${APPID}" "Version" "${VER}"

  ; 装机自检：确认自带运行时能加载界面库、翻译库、离线目录。
  ; 两种「不通过」要分开看：
  ;   退出码是数字 → 脚本确实跑起来了，环境有问题，值得告诉用户；
  ;   "error"      → python.exe 根本没被创建（安全软件拦截 / 缺 VC 运行库 / 权限），
  ;                  不是程序本身的问题，弹「可能启动不了」只会吓人，写进日志就好。
  DetailPrint "自检运行时环境（Python / 界面库 / 翻译库 / 离线目录）…"
  nsExec::ExecToStack '"$INSTDIR\runtime\python.exe" "$INSTDIR\app\win_selfcheck.py"'
  Pop $0
  Pop $1
  DetailPrint "自检退出码 $0"
  ${If} $0 == "error"
    ; 安全软件对刚解出来的近 200 MB 运行时通常还在扫，隔一秒再给一次机会
    Sleep 1200
    nsExec::ExecToStack '"$INSTDIR\runtime\python.exe" "$INSTDIR\app\win_selfcheck.py"'
    Pop $0
    Pop $1
    DetailPrint "自检重试退出码 $0"
  ${EndIf}
  ${If} $0 == "error"
    DetailPrint "自检没能启动 python.exe（多为安全软件拦截或系统缺 Universal C Runtime），安装照常完成。"
    FileOpen $9 "$INSTDIR\app\selfcheck.log" w
    FileWrite $9 "自检没能在安装阶段启动 runtime\python.exe（nsExec 返回 error）。$\r$\n"
    FileWrite $9 "常见原因：安全软件对刚解压的运行时还在扫描；系统缺 Universal C Runtime（Win7 需要 KB2999226 或装一次 vc_redist）；安装目录被占用。$\r$\n"
    FileWrite $9 "程序文件已完整写入，双击程序即可尝试启动。$\r$\n"
    FileClose $9
  ${ElseIf} $0 != 0
    DetailPrint "自检未通过（退出码 $0）：$1"
    ${IfNot} ${Silent}
      MessageBox MB_ICONEXCLAMATION "运行时自检没通过（退出码 $0），详细日志已经写到安装目录的 app\selfcheck.log。$\r$\n$\r$\n$1"
    ${EndIf}
  ${EndIf}
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "DisplayName" "${APP}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "DisplayIcon" "$INSTDIR\app\assets\ghas.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "DisplayVersion" "${VER}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "NoModify" "1"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "NoRepair" "1"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}" "EstimatedSize" $0
SectionEnd

; ---------------------------------------------------------------- 翻译模型
Section "内置翻译模型（轻量 79 MB，安装时下载）" SEC_MODEL
  SetDetailsPrint both
  DetailPrint "启动模型下载窗口：三个源自动挑能用的，支持断点续传。"
  DetailPrint "轻量档 79 MB，一般半分钟到两分钟下完；窗口里能看到进度，也可以中途取消。"
  DetailPrint "想要更高质量的长文翻译，装好后在 设置 → 翻译 → 模型档位 里切到标准档（601 MB）。"

  ${If} ${FileExists} "$PROFILE\.github-appstore\models\opus-mt-en-zh-ct2-int8\model.bin"
    DetailPrint "检测到已有轻量翻译模型（PySide6 版共用同一个目录），跳过下载。"
  ${ElseIfNot} ${FileExists} "$INSTDIR\runtime\pythonw.exe"
    DetailPrint "没找到内置的 Python 运行时，跳过模型下载。"
  ${Else}
    ExecWait '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\app\run.py" --download-model' $0
    DetailPrint "模型下载结束（退出码 $0）。"
    ${If} $0 != 0
      DetailPrint "模型没下完 —— 不要紧，程序第一次点「译成中文」时会再提示（设置 → 翻译也能重试）。"
    ${EndIf}
  ${EndIf}
SectionEnd

; ---------------------------------------------------------------- 桌面快捷方式
Section "创建桌面快捷方式" SEC_DESK
  CreateShortCut "$DESKTOP\${APP}.lnk" "$INSTDIR\GitHubAppStore.exe" '' \
                 "$INSTDIR\GitHubAppStore.exe" 0 SW_SHOWNORMAL "" "${APP}"
SectionEnd

; ---------------------------------------------------------------- 组件说明
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_APP} \
    "主程序 + 自带 Python 3.12.8 运行时（不需要另装 Python，Win10/11）。无边框圆角窗口、深浅双主题、断点续传下载、2500 多个应用离线目录。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_MODEL} \
    "内置翻译模型 Opus-MT 英中（int8，79 MB）。装上之后 README 翻译完全离线，不联网、不要 Key。取消勾选也能装完，之后在 设置 → 翻译 里再下；想更准还能切到 601 MB 的标准档。"
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_DESK} "在桌面放一个快捷方式。开始菜单里的快捷方式总会创建。"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; ---------------------------------------------------------------- 完成页启动
Function LaunchApp
  Exec '"$INSTDIR\GitHubAppStore.exe"'
FunctionEnd

; ---------------------------------------------------------------- 卸载
Section "Uninstall"
  Delete "$DESKTOP\${APP}.lnk"
  Delete "$SMPROGRAMS\${APP}.lnk"

  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPID}"
  DeleteRegKey HKCU "Software\${APPID}"

  MessageBox MB_YESNO|MB_ICONQUESTION \
    "是否一并删除配置、缓存与内置翻译模型？$\r$\n$\r$\n位置：$PROFILE\.github-appstore$\r$\n（含 79 MB 轻量模型，若切过标准档则 601 MB；选「否」则保留，重装或 PySide6 版都能直接用）" \
    /SD IDNO IDNO KeepData
    DetailPrint "删除配置与模型…"
    RMDir /r "$PROFILE\.github-appstore"
  KeepData:

  DetailPrint "删除程序文件…"
  RMDir /r "$INSTDIR"
SectionEnd
