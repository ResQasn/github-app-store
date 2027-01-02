; GitHub App Store 启动器 —— 用 NSIS 编出来的一个 30 多 KB 的 GUI exe。
;
; 为什么要有它（v1.2.34 加的）：
;   以前桌面/开始菜单的快捷方式直接指向 runtime\pythonw.exe。这个文件要是起不来
;   （缺系统运行库、被安全软件拦、文件没写全），Windows 既显示不出图标（桌面上是
;   一张白纸），双击也毫无反应，用户完全拿不到任何信息。
;   改成指向这个启动器之后：
;     · 图标是启动器自己的（ghas.ico），永远正常；
;     · 文件缺了 / 运行时起不来，它会用中文说清楚缺什么、该怎么办；
;     · 一切正常时它只做一件事：把自己的目录告诉 pythonw.exe 然后退出。
;
; 编译（Linux 上即可）：
;   NSISDIR=/home/user/tmp/nsisroot/usr/share/nsis \
;   /home/user/tmp/nsisroot/usr/bin/makensis packaging/launcher.nsi

!define APP "GitHub App Store"

Name "${APP}"
OutFile "GitHubAppStore.exe"
Icon "..\assets\ghas.ico"
UninstallIcon "..\assets\ghas.ico"
RequestExecutionLevel user
Unicode true
SetCompressor /SOLID lzma
SilentInstall silent
SilentUnInstall silent
XPStyle on

!include "LogicLib.nsh"
!include "FileFunc.nsh"

Section
  ; $EXEDIR 就是安装目录本身，程序被复制到别处也能用
  ${IfNot} ${FileExists} "$EXEDIR\app\run.py"
    MessageBox MB_ICONSTOP|MB_OK \
      "程序文件不完整：找不到 app\run.py。$\r$\n$\r$\n安装目录：$EXEDIR$\r$\n$\r$\n请重新运行安装包修复（下载、收藏、设置都存在 %USERPROFILE%\.github-appstore\，不会丢）。"
    Quit
  ${EndIf}

  ${IfNot} ${FileExists} "$EXEDIR\runtime\pythonw.exe"
    MessageBox MB_ICONSTOP|MB_OK \
      "程序文件不完整：找不到 runtime\pythonw.exe。$\r$\n$\r$\n多半是安装时被安全软件拦住了写文件。请把杀软对这个目录放行后，重新运行安装包。"
    Quit
  ${EndIf}

  ; 先花一两秒确认自带的 Python 真能起来。起不来就把真实原因说出来，
  ; 而不是让用户对着一个毫无反应的图标发呆。
  nsExec::ExecToStack '"$EXEDIR\runtime\python.exe" -c "import sys"'
  Pop $0
  Pop $1

  ${If} $0 == "error"
    ${IfNot} ${FileExists} "$WINDIR\System32\ucrtbase.dll"
      MessageBox MB_ICONSTOP|MB_OK \
        "启动失败：这台电脑缺少 Universal C Runtime。$\r$\n$\r$\nWindows 7 上很常见，装一次「Windows 更新 KB2999226」或者任意一版 Visual C++ 2015-2022 运行库就能解决。$\r$\n$\r$\n装完再双击这个图标，设置和数据都还在。"
    ${Else}
      MessageBox MB_ICONSTOP|MB_OK \
        "启动失败：自带的 python.exe 没能运行起来。$\r$\n$\r$\n常见原因：安全软件（360 / 火绒 / Defender）正在拦截 $EXEDIR\runtime\python.exe。$\r$\n$\r$\n可以把这个目录加入白名单，或者临时关掉防护再双击试一次。"
    ${EndIf}
    Quit
  ${EndIf}

  ${If} $0 != 0
    MessageBox MB_ICONSTOP|MB_OK \
      "启动失败（Python 退出码 $0）：$\r$\n$\r$\n$1$\r$\n$\r$\n请把这段文字发给我，或者运行安装目录里的「诊断.bat」看完整日志。"
    Quit
  ${EndIf}

  Exec '"$EXEDIR\runtime\pythonw.exe" "$EXEDIR\app\run.py"'
SectionEnd
