# GitHub App Store

**把 GitHub 变成你的应用商店。** 像逛应用商店那样浏览 GitHub 上的开源软件：看图标和简介、挑版本、直接下官方安装包，不用在几十个 README 里翻 Release。

![发现页](github-appstore/assets/store-light.png)

## 特性

- **1007 个应用的内置目录**：不联网也能先逛，图标、简介、平台、星数都在本地 JSON 里
- **直达官方 Release**：自动解析最新版、文件大小、SHA-256，按你的系统挑对那个包
- **适配你的系统**：详情页最上方单独一张卡片给出最可能装得上的版本，其余版本列在下面
- **免 Token 的国内线路**：直连 / gh-proxy 中转 / 自定义前缀，六条线路自动挑活的，下载断点续传
- **README 一键译成中文**：内置离线翻译模型本地推理，不联网、不调用第三方 API
- **每 15 小时上新 2 个应用**，目录自动轮换补新面孔

| 深色主题 | 详情页 |
|---|---|
| ![深色](github-appstore/assets/store-dark.png) | ![详情](github-appstore/assets/detail-dark.png) |

## 下载

| 系统 | 文件 | 大小 |
|---|---|---|
| Windows 10 / 11 | GitHubAppStore_v1.2.1_Setup.exe | 52.7 MB |
| Windows 7 / 8 / 8.1 | GitHubAppStore_v1.2.1_Setup_for_Win7.exe | 62.1 MB |

安装包在 Releases 里。两版界面和功能完全一致，区别只在运行时：主版是 Python 3.12 + Qt 6，Win7 版是 Python 3.8 + Qt 5.15。不需要另装 Python，不需要管理员权限，装到 %LOCALAPPDATA%\\Programs\\GitHub App Store。

翻译模型不随包分发，第一次点「译成中文」时提示下载：lite 79 MB 或 standard 601 MB，本地推理，不联网。

## 代码结构

- github-appstore/ —— PySide6 主版（Python 3.12），入口 run.py，核心在 ghas/：api 线路、catalog 离线目录、nmt 翻译、downloader 下载、ui 界面
- github-appstore-qt5/ —— PyQt5 兼容版（Python 3.8，覆盖 Win7），与主版共用一套 UI 代码，一条 sync 命令机械转换
- github-appstore/tools/ —— 自检与回归脚本、目录重建、Windows 打包
- github-appstore/packaging/ —— NSIS 安装脚本

## 跑起来

装好 pyside6、requests、markdown 之后运行 run.py 即可。翻译功能另需 ctranslate2 和一个 Opus-MT en→zh 的 CT2 int8 模型；不装也能用，只是「译成中文」会提示下载模型。

## License

MIT
