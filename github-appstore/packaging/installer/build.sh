#!/bin/bash
set -e
cd /home/user/tmp/inst
CXX=x86_64-w64-mingw32-g++
FLAGS="-O2 -static -municode -mwindows -std=c++17 -Isrc"
LIBS="-lgdiplus -lgdi32 -lshell32 -lole32 -lshlwapi -luuid"
x86_64-w64-mingw32-windres -I src src/res_ps6.rc -o build/res_ps6.o
x86_64-w64-mingw32-windres -I src src/res_qt5.rc -o build/res_qt5.o
$CXX $FLAGS src/installer.cpp build/LzmaDec.o build/res_ps6.o $LIBS -o build/GitHubAppStore_v1.3.2_Setup.exe
$CXX $FLAGS src/installer.cpp build/LzmaDec.o build/res_qt5.o $LIBS -o build/GitHubAppStore_v1.3.2_Setup_for_Win7.exe
x86_64-w64-mingw32-windres -I src src/res_uninst.rc -o build/res_uninst.o
$CXX $FLAGS src/uninstaller.cpp build/res_uninst.o $LIBS -o build/uninstall.exe
ls -l build/*.exe
