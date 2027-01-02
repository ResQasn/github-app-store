# GitHub App Store

**把 GitHub 变成你的应用商店。** 一个 Windows 桌面客户端：像逛应用商店那样浏览 GitHub 上的开源软件，看截图和说明，挑版本，直接下到官方安装包——不用在几十个 README 里翻找 Release。

![发现页](github-appstore/assets/store-light.png)

## 它解决什么问题

GitHub 是全世界最大的开源软件仓库，但它不是应用商店：找软件要在搜索框里拼关键词、判断哪个仓库是"那个软件"、再翻 Releases 找 `.exe`。这个客户端把这几步压成一次点击。

- **1532 个应用的内置目录**：不联网也能先逛，图标、简介、平台、星数都在本地 JSON 里
- **直达官方 Release**：自动解析每个仓库的最新版、文件大小、SHA-256，按你的系统挑对那个包
- **适配你的系统**：详情页最上方单独一张卡片，给出"最可能装得上"的那个版本，其余版本列在下面
- **免 Token 的国内线路**：直连 / gh-proxy 中转 / 自定义前缀，六条线路自动挑活的，下载断点续传
- **README 一键译成中文**：内置离线翻译模型本地推理，不联网、不调用第三方 API
- **每 15 小时上新 2 个应用**：目录会自动轮换补新面孔
- **一键检查更新 + 独立更新窗口**：点「更新」退出主程序，由 `update.exe` 弹窗显示 LOGO 与进度条，
  六条加速线路并发测速挑最快的那个，下完静默安装并自动把程序拉回来
- **手动上新，全网同步**：填一个 `owner/repo` 回车即上架；确认后写进公共目录仓库，别的客户端启动就同步
- **16 国语言**：简中/英/日/韩/德/法/西/俄/葡/意/荷/土/波/越/泰/印尼

## 界面

| 发现 | 详情 |
|---|---|
| ![深色](github-appstore/assets/store-dark.png) | ![详情](github-appstore/assets/detail-dark.png) |

发现页顶部是一条会自动往前滑的图片广告位（**10 条，4.6 秒一条，每天换一批**，鼠标移上去暂停）；下面是"刚刚上新"和"编辑精选"。

## 下载

| 版本 | 适用系统 | 安装包 |
|---|---|---|
| 主版 | Windows 10 / 11 | `GitHubAppStore_v1.3.3_Setup.exe`（57.9 MB） |
| Win7 版 | Windows 7 / 8 / 8.1 / 10 / 11 | `GitHubAppStore_v1.3.3_Setup_for_Win7.exe`（45.3 MB） |

两个安装包都在 [Releases](../../releases) 里。界面和功能完全一致，区别只在运行时：主版用 Python 3.12 + PySide6（Qt 6），Win7 版用 Python 3.8 + PyQt5（Qt 5.15）。

- 不需要单独装 Python，运行时全部内置在 `runtime\`
- 不需要管理员权限，装到 `%LOCALAPPDATA%\Programs\GitHub App Store`
- 翻译模型不随包分发，第一次点"译成中文"会提示下载（lite 79 MB / standard 601 MB，二选一）

> 主版内置 Qt 6，在 Windows 7 / 8 上双击不会有任何反应。安装包现在会在这种系统上直接拦下来并提示换 Win7 版。

## 代码结构

```
github-appstore/            PySide6 主版（Python 3.12）
  run.py                    入口
  ghas/
    api.py                  GitHub API 客户端 + 六条线路 + 速率限制兜底 + 图片/字节多源抓取
    update.py               检查更新（版本比较 + 加速源排序 + 按系统挑资产）
    catalog.py              1007 个应用的离线目录
    nmt.py                  离线翻译引擎（CTranslate2 + SentencePiece）
    store.py                下载 / 安装 / 断点续传
    arrivals.py             "每 15 小时上新 2 个"的轮换
    ui/                     发现、搜索、详情、我的应用、发布、设置
  tools/                    smoke.py / test_v2.py / test_v11.py / build_catalog.py / build_win_ps6.py / release.py
  packaging/                自研安装器（installer/）+ 旧 NSIS 脚本（legacy_nsis/）

github-appstore-qt5/        PyQt5 兼容版（Python 3.8，覆盖 Win7）
  tools/sync_from_pyside6.py    两版同步：复制 + 机械转换（PySide6 → PyQt5）
  tools/build_win_qt5.py        组装便携运行时 + 内联 msvcp140
```

两版共用一套 UI 代码，`tools/sync_from_pyside6.py` 一条命令把 PySide6 写法机械转换成 PyQt5 写法，所以功能不会分叉。

## 跑起来

```bash
pip install pyside6 requests markdown
python run.py
```

翻译功能需要 `ctranslate2` 和一个 Opus-MT en→zh 的 CT2 int8 模型；不装也能用，只是"译成中文"按钮会提示下载模型。

自检与回归：

```bash
GHAS_HOME=/tmp/ghas QT_QPA_PLATFORM=offscreen python tools/smoke.py
python tools/test_v2.py      # API 线路、发布页、清单导入导出
python tools/test_v11.py     # SHA-256、更新说明、版本选择
```

## 已知限制

- 只有 Windows 的下载与安装流程经过验证，macOS / Linux 上的安装包分发没做
- 目录里的应用信息是离线快照，星数等会落后于线上
- 离线翻译只做英译中，且是通用领域模型，技术术语偶尔会译得生硬

## License

MIT，见 [LICENSE](LICENSE)。
