; update.exe —— 更新器启动器（几十 KB，只做一件事：把 updater\main.pyw 拉起来）
;
; 编译（Linux 上即可）：
;   NSISDIR=/home/user/tmp/nsisroot/usr/share/nsis \
;   /home/user/tmp/nsisroot/usr/bin/makensis packaging/update_launcher.nsi
;
; 为什么用 NSIS 做这个壳：
;   真正的更新界面是 PySide6 写的（updater\main.pyw），但要跑它得先有 Python，
;   而 Python 在 runtime\ 里、runtime\ 会在安装时被替换。所以壳只负责 Exec 一下，
;   自己立刻退出，不占文件、不弹窗、不被杀软当驻留程序。

Name "GitHub App Store 更新"
OutFile "update.exe"
SilentInstall silent
AutoCloseWindow true
RequestExecutionLevel user
Unicode true
SetCompressor /SOLID lzma
Icon "..\assets\ghas.ico"

Section
  ; 主路径：runtime\pythonw.exe（无控制台窗口）跑 updater\main.pyw
  IfFileExists "$EXEDIR\updater\main.pyw" 0 missing
  IfFileExists "$EXEDIR\runtime\pythonw.exe" 0 useconsole
  Exec '"$EXEDIR\runtime\pythonw.exe" "$EXEDIR\updater\main.pyw"'
  Goto done

  useconsole:
  IfFileExists "$EXEDIR\runtime\python.exe" 0 notfound
  Exec '"$EXEDIR\runtime\python.exe" "$EXEDIR\updater\main.pyw"'
  Goto done

  notfound:
  ; 运行时不在（被用户删了/装在别的盘）：退回系统 Python
  Exec 'pythonw.exe "$EXEDIR\updater\main.pyw"'
  Goto done

  missing:
  MessageBox MB_ICONSTOP|MB_OK "找不到 updater\main.pyw，更新无法继续。$\r$\n请重新下载安装包手动安装一次。"
  Goto done

  done:
SectionEnd
