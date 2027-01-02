# 自研安装器（不再用 NSIS）

`GitHubAppStore_v*.exe` 从 v1.3.2 起由这份代码编译：Win32 + GDI+ 自绘分层窗口（圆角卡片 + 投影），
内嵌 LZMA 压缩的 `.pk` 载荷，自己在目标机解包、建快捷方式、写卸载项。

## 编译（Linux 交叉编译 Windows exe）

```bash
sudo apt-get install -y gcc-mingw-w64-x86-64 g++-mingw-w64-x86-64
python3 pack.py <安装目录> build/payload.pk        # 生成载荷
x86_64-w64-mingw32-windres -I src src/res_ps6.rc -o build/res_ps6.o
x86_64-w64-mingw32-g++ -O2 -static -municode -mwindows -std=c++17 -Isrc \
    src/installer.cpp build/LzmaDec.o build/res_ps6.o \
    -lgdiplus -lgdi32 -lshell32 -lole32 -lshlwapi -luuid -o Setup.exe
```

必须加 `-static -static-libgcc -static-libstdc++`，否则目标机缺 `libgcc_s_seh-1.dll` 直接起不来。

## 文件

- `installer.cpp` 安装器（自绘首页 / 进度页 / 完成页 / 失败页，语言切换，自定义路径）
- `uninstaller.cpp` 卸载器（同款卡片，可选删除 `%USERPROFILE%\.github-appstore`）
- `pack.py` 把安装目录压成 `.pk`（逐文件 LZMA1，8/32 MB 字典）
- `third_party/` 7-Zip 的 LZMA 解码器（public domain）
- `res/` 图标与 LOGO（LOGO 由 `assets/app-1024.png` 缩放而来）
- `../../packaging/legacy_nsis/` 旧的 NSIS 脚本，仅存档，不再用于出包
