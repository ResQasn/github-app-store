# 打包成安装版

产物两样：

| 文件 | 说明 |
| --- | --- |
| `GitHubAppStore-Setup-x64.exe` | 安装版：写注册表、开始菜单 / 桌面快捷方式、卸载器，约 130 MB |
| `GitHubAppStore-win64.zip` | 绿色版：解压后双击 `GitHubAppStore.exe`，约 130 MB |

**翻译模型（601 MB）不进安装包**。安装包只带代码和 1000 条应用目录，所以体积可控；模型走两条路：

1. 安装向导**完成页**有一个默认勾选的「现在下载内置翻译模型（约 601 MB）」，勾着点「完成」就调 `GitHubAppStore.exe --download-model`，带进度窗口、断点续传；
2. 程序**首次启动**时若发现模型没下，会弹一次「现在下载吗？」；也可以在「设置 → 翻译」里随时下。

## 在你自己的 Windows 上打

前置：64 位 Windows 10/11、Python 3.10–3.12（装时勾 Add to PATH）。

```
双击 packaging\build_windows.bat
```

脚本会建独立虚拟环境 `.venv-build`、装依赖、生成图标、跑 PyInstaller，最后（若装了 NSIS）出安装包。没装 NSIS 也没关系，`dist\GitHubAppStore\` 就是可直接运行的绿色版。

想生成安装包再去 <https://nsis.sourceforge.io> 装 NSIS（3.x），重跑脚本即可。

## 用 GitHub Actions 打（不用本地装 Python）

`.github/workflows/build-windows.yml` 已配好：推一个 `v*` tag（或手动 Run workflow），自动产出安装包 + 绿色版并挂到 Release。

```
git tag v1.0.0 && git push origin v1.0.0
```

## 文件说明

| 文件 | 作用 |
| --- | --- |
| `ghas.spec`（项目根） | PyInstaller 配置：带 `ghas/data/catalog.json`、按需带 ctranslate2/sentencepiece、排除 Qt WebEngine 等大模块 |
| `packaging/build_windows.bat` | Windows 一键打包 |
| `packaging/installer.nsi` | NSIS 安装脚本（中文界面、64 位检查、完成页下载模型、卸载询问是否删用户数据） |
| `.github/workflows/build-windows.yml` | 云端自动打包 |

## 注意

- **Windows 7 不支持**。PySide6 6.x 要求 Windows 10 及以上；想在 Win7 上用只能回退到 PySide2/PyQt5，那是另一套移植工作。
- 打包体积主要来自 Qt6（约 100 MB）和 ctranslate2（约 90 MB，含 numpy）。想再瘦身可以在 `ghas.spec` 的 `excludes` 里砍掉用不到的 Qt 模块，或在没有翻译需求的分发里去 `hiddenimports` 掉 ctranslate2。
- 安装包里的 exe 没有代码签名，Windows SmartScreen 可能提示「未知发布者」，点「更多信息 → 仍要运行」即可；要消除提示需要买代码签名证书。
