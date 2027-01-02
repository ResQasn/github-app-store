# GitHub App Store

把 GitHub 变成一个**应用商店**的桌面客户端：像逛商店一样浏览开源桌面软件，看说明、挑版本、直接下载官方 Release 安装包。

基于 **PySide6** 实现，无边框圆角窗口、深浅双主题、异步加载、断点续传下载；内置 2500+ 应用的离线目录，不联网也能先逛；国内网络自动走中转线路；翻译用随程序内置的小模型，本地推理、不联网。

![发现页](assets/store-dark.png)

## v1.3.3（当前版本）

**修 1.3.2 安装器「一个字都没有」的问题。**

- 原因：1.3.2 的界面文字交给 GDI+ 的 `FontFamily` 去画。某些机器上按名取到的族对象状态是 `Ok`，
  但拿它构造 `Font` 返回 `InvalidParameter(2)`，`DrawString` 随即返回错误、一个像素都不画 ——
  于是卡片、LOGO、绿色按钮都正常，字全没了。
- 修复：文字改由系统 GDI（`DrawTextW`）直接绘制，字体名交给 Windows 替换，不再依赖任何 `FontFamily` 对象；
  GDI+ 路径保留为编译开关 `USE_GDI_TEXT=0`，并加了「量出尺寸才算画成功」的判定。
- 字号整体放大一档（名称 28、副标题 14.5、按钮 15、勾选 13.5），中文更清楚。
- 安装器新增 `--silent`：无界面静默安装，供自动化自检。

## v1.3.2

- **安装器换成自研的**：不再用 NSIS。Win32 + GDI+ 自绘分层窗口，圆角卡片 + 投影，语言下拉（中文/English）、
  自定义路径勾选、进度条 + 百分比、完成页直接打开程序；载荷是自研 `.pk`（逐文件 LZMA），
  安装到 `%LOCALAPPDATA%\Programs\GitHub App Store`，不需要管理员。源码在 `packaging/installer/`。
- **下载提速**：单连接改多连接分段（最多 6 条），≥3 MB 的文件自动切片并行拉，分片独立续传，
  分段失败自动退回单连接；本地限速实测 3.1 MB/s → 15.5 MB/s。
- 体积：主版 57.9 MB、Win7 版 45.3 MB（比 NSIS 版大 5~6 MB，换来完全自绘的安装界面）。

## v1.3.0（上一版本）

**安装器换品牌皮肤 + 目录 1532 → 2538 + 切页过渡动画 + UI 打磨。**

- 安装器：欢迎/完成页左侧品牌竖图（164×314 深色渐变 + 圆角图标 + 双色名称）、页眉品牌横条，
  由 `packaging/install/make_bitmaps.py` 用 PIL 画出，不依赖美工。
- 目录：`tools/grow_catalog.py` 按 90 多个应用类 topic 补抓，净增 **1006 个真仓库**（共 2538 个），
  教程/清单/框架/库/服务端/插件类照旧过滤，另清 29 个 build-test、tracker 类噪音。
- 切页：新页面 170 ms 淡入（OutCubic），结束立刻摘掉 `QGraphicsOpacityEffect`（挂着它整页每帧都要
  离屏重绘），跟「窗口动画」开关共用。
- 修了一个一直存在的显眼 bug：启动时没走切页逻辑，侧栏「当前页」高亮从来没设置过，五个导航项长得一样。
- 卡片 hover 改品牌色描边 + 标题提亮；获取/主按钮改斜向渐变；滚动条 10 → 8 px。

## v1.2.34

**快捷方式改指启动器：图标不再是白纸，打不开时会用中文说原因。**

- 新增 `GitHubAppStore.exe` 启动器（30 多 KB，NSIS 编译，不依赖任何运行时），
  桌面与开始菜单都指向它。以前直指 `runtime\pythonw.exe`，那个 exe 加载不起来时
  Windows 读不出图标（桌面上是白纸）、双击也没任何提示。
- 启动器先自检 `runtime\python.exe` 能不能跑：缺文件 → 提示重装；缺 Universal C Runtime
  （Win7 常见）→ 提示装 KB2999226 / vc_redist；被杀软拦 → 提示放白名单；Python 报错 → 原样贴退出码与输出。
- 一切正常才把 `app\run.py` 交给 `pythonw.exe`，自己退出。
- 完成页「立即启动」也走启动器。

## v1.2.33

**装完不再被「自检没通过」吓一跳。**

- 自检结果分三类处理：`0` 正常；数字退出码 = 环境真有问题（弹窗）；`error` = `python.exe` 根本没被创建
  （杀软还在扫刚解出来的运行时 / 缺 Universal C Runtime / 目录被占用），这类**不再弹窗**，只写
  `app\selfcheck.log`，安装照常完成。
- `error` 先隔 1.2 秒重试一次，绕开「杀软正在扫描」的时间窗。
- 弹窗文案改准：不再下「程序可能启动不了」的结论，只给退出码和日志路径。
- 自检段去重（上一版同一段代码留了两处）。

## v1.2.32

**修「挑错包 + 混装」造成的一连串故障。**

- 更新器不再看系统版本号挑包（兼容模式、Win8.1 都会报 6.x 被误判成 Win7），改成读
  `runtime\python312.dll` / `python38.dll` 判断你现在装的是哪一族，只下同族的那一个。
- 静默安装绝不弹窗：包族不对就退出码 2 直接走人，一个字节都不动，老版本继续能开。
- 下载体积精确比对，不完整就判失败重试，不再拿半截文件去装。
- 装失败（退出码非 0）不再把旧程序拉起来，而是明确告诉你原因：错族 / 需要 Win7 版 / 程序没退出。
- 安装程序自愈脏安装：检测到两套运行时混在同一目录就先整目录清掉再重铺。
- 安装前探占用，程序还在跑时提示「先完全退出」并可点重试，而不是写到一半报错。
- 体积：主版 52.9 MB（上一版 60.3 MB），Win7 版 39.1 MB（上一版 38.9 MB）。

## v1.2.31

**省内存 + 真·自更新。**

- 新增独立更新器：点「更新」→ 主程序退出 → `update.exe` 弹窗（上方 LOGO、下方进度条）→
  六条加速线路并发测速挑最快 → 下载 → 静默安装 → 自动把程序启动回来；
  `update.exe` 自动识别系统，Win7/8 拿 `for_Win7` 包。
- 安装程序改为**只覆盖 `app\` 与 `updater\`、保留 `runtime\`**，这样更新窗口
  不会被「删掉自己所在的目录」打断（1.2.3 覆盖安装偶发装完打不开的根因）。
- 内存：同样操作量下 351 MB → 258 MB（静置后 278 MB）。头像字节缓存按 16 MB 封顶、
  README 配图改每页 LRU（12 张，并按显示宽度缩放）、离开详情页放掉文档图片、
  卡片控件池对不可见页面每 20 秒回收、版本卡 30 → 12 张、四个页面改首次进入才构造。
- 版本号 `1.2.31`（数字段比较：31 > 3，老版本能正确收到这次更新）。

## v1.2 新增：翻译模型两档（体积 601 MB → 79 MB）

| 档位 | 体积 | 模型 | 适合 |
| --- | --- | --- | --- |
| **轻量（默认）** | **79 MB** | Opus-MT 英中 77M，CTranslate2 int8 | 日常看 README、卡片简介；首次下载 30 秒左右，翻译一句约 0.1 秒 |
| 标准 | 601 MB | NLLB-200 distilled 600M，int8 | 长文段落更顺、术语更准，但慢 10 倍 |

设置 → 翻译 → 「模型档位」下拉即可切换，两档各自独立下载，互不覆盖。默认按轻量走，所以装完只要 79 MB 而不是 601 MB。

踩坑记录（这部分是实操结论，不是估算）：

- **Marian 源句必须以 `</s>` 收尾**。漏掉它，同一个模型会输出「本地产 Send… 您可以不必互联网连接即可使用互联网连接」这种重复循环，beam、禁重复 n-gram 都压不住；补上 `</s>` 立刻正常。
- **占位符形状要跟着模型换**。README 里的链接、URL、专有名词靠占位符保护，NLLB 认得 `ZQX0`，Marian 会把 `ZQ` 吃掉只剩 `X0`，整句结构自检失败只能退回英文。改成 `{0}` 后 Marian 完整保留。
- 社区几个「opus-mt-en-zh ct2 int8」包（80 MB / 152 MB）单独跑全部崩，原因就是上面第一条；补 `</s>` 后译文与官方权重一致，所以轻量档可以直接用现成转换包，不必自己转。

## v1.1 新增四件事（对标 Jithub）

| 需求 | 落地方式 |
| --- | --- |
| 全局搜索 | `Ctrl+K`（macOS `⌘K`）呼出命令面板：2500 多个应用在本地毫秒级过滤，名称、作者、简介、中文分类都能命中；输入 `owner/repo` 或仓库链接，列表首行变成「打开 GitHub 仓库」的直达项，敲 Enter 直接进详情页。`Ctrl+F` 聚焦搜索页 |
| 收藏 | 详情页工具栏多一个「收藏」，点完变「★ 已收藏」；「我的应用」页顶部多一块收藏区，带查看 / 取消收藏。收藏存进 `config.json` 的 `favorites`，跟着配置走 |
| 安装包校验 | Release 资产带 `digest: sha256:…` 的，下载完成后本地分块算哈希比对；「我的应用」里显示「校验通过 / ⚠ 校验不符 / 该版本未公布校验值」 |
| 完整更新说明 | 版本卡只放 180 字摘要，长文下方出现「完整更新说明」，弹窗里渲染整篇 Markdown（标题、列表、代码块都在） |

## 这一版新增的六件事

| 需求 | 落地方式 |
| --- | --- |
| 加翻译功能 | **程序内置神经翻译模型**：NLLB-200 distilled 600M 的 CTranslate2 int8 版本（601 MB）直接在本机 CPU 上跑，不联网、不要 Key、不占 GitHub 额度。首次使用前下载一次（断点续传 / 本地导入都支持），之后完全离线。README 的标题、列表、链接、代码块结构原样保留，链接文字会被翻、地址不动 |
| 1000 个应用 | 内置 `catalog.json`（2538 个仓库，按 topic + star 双轮筛选，剔掉框架、库、脚本类），首屏零请求，分类与排序全在本地算 |
| GitHub 国内 API | 六条线路一起探测（gh-proxy 中转 / ghproxy.net / ghfast / llkk / kkgithub 镜像 / 直连），按剩余额度与延迟挑一条，某条挂了自动换并记住能用的那条；头像与 raw 文件同样走中转。**不填 Token 也能用** |
| 应用发布页 | 「发布」页填 `owner/repo`（或粘 GitHub 链接）→ 校验真实存在并检查有无 Release → 上架到「我上架的」；支持导出 / 导入 JSON 清单，可分享给别人 |
| 适合本机的版本置顶 | 详情页多一张绿色的「适配你的 Linux / Windows / macOS」卡片，直接给文件名、版本、体积和下载按钮；版本列表里本机资产也带「本机」标记并排在最前 |
| 每 15 小时上新 2 个 | 后台按 15 小时节拍从目录里挑没人见过的新面孔（5k–80k star、过滤脚本/库/纯安卓），首屏「刚刚上新」实时显示倒计时，错过的批次启动时补算 |

## 功能

**发现**
- 「刚刚上新」：每 15 小时上 2 个新面孔，副标题写明最近一批的时间和距下一批的倒计时
- 「编辑精选」：16 个有 GUI、有官方 Release 的知名开源应用（LocalSend、OBS、RustDesk、Clash Verge、IINA、qBittorrent、Joplin、draw.io、PowerToys、Anki…），随包分发，秒开
- 「全部应用」：内置目录 2538 个，10 个分类（开发工具 / AI 与模型 / 影音媒体 / 效率办公 / 系统工具 / 网络代理 / 安全隐私 / 设计创意 / 游戏娱乐 / 学习资源），本地筛选排序，滚动到底自动续页

**搜索**
- 支持 GitHub 原生搜索语法：`stars:>1000`、`topic:rust`、`language:python`、`pushed:>2026-01-01`
- 结果网格化展示，卡片直接显示 Star、Fork、主语言、支持平台

**应用详情**
- 「适配你的系统」独立卡片：自动挑最新正式版里属于本机的资产，给出文件名、版本、体积、还有多少个其他平台文件，一键下载
- README 渲染（Markdown → 富文本），一键译成中文（内置模型本地推理，免配置；模型没下会就地弹下载引导）
- 工具栏「收藏」+ 版本卡「完整更新说明」弹窗（整篇 Markdown 渲染）
- 完整版本列表：正式版 / 预发布标记、发布时间、更新说明；本机平台资产加绿色「本机」标记并置顶
- 按平台识别安装包（Windows / macOS / Linux / Android / iOS / 跨平台 / 源码），签名、校验和、blockmap 之类的文件自动过滤不展示

**发布**
- 填 `owner/repo`、`https://github.com/owner/repo` 或 `.git` 结尾的地址都能识别
- 校验时真去拉仓库信息和最近 3 个 Release，没 Release 会提醒「别人点进去只能看源码」
- 上架后出现在「我上架的」列表，带头像、分类、Star、推荐语，可「查看」进详情页或「下架」
- 「导出清单 / 导入清单」走 JSON（`ghas-published-v1` 格式），可以把清单发给朋友

**我的应用**
- 下载队列：实时进度、速度、暂停 / 继续 / 取消
- 断点续传（`.part` 文件 + HTTP Range）
- 已安装列表：版本、体积、打开所在文件夹、移除记录
- 收藏区：详情页收藏的应用在这里单独成块，可查看 / 取消收藏
- 校验结果：下载完成自动核对 SHA-256（资产带 digest 时），不符会红字提示

**设置**
- 深色 / 浅色主题，4 种强调色（绿 / 蓝 / 紫 / 琥珀）
- GitHub Token（把接口额度从 60 次/小时提到 5000 次/小时）
- 接口线路：自动（默认）/ 直连 / 国内中转 / 自定义，中转前缀可改，额度检测实时显示当前走的是哪条线
- 翻译：服务下拉（内置翻译模型 / 词表降级 / GitHub Models / OpenAI 兼容 / MyMemory / 关闭）、模型状态与下载进度条、本地导入、删除模型、「试翻一句」
- 下载目录、同时下载数、下载前二次确认、README 图片开关

## 截图

| 深色 | 浅色 |
| --- | --- |
| ![深色发现页](assets/store-dark.png) | ![浅色发现页](assets/store-light.png) |

| 详情页：本机推荐卡 + 中文译文 | 发布页 |
| --- | --- |
| ![详情页](assets/detail-dark.png) | ![发布页](assets/publish-dark.png) |

| 版本与下载 | 设置 · 内置翻译模型 |
| --- | --- |
| ![版本列表](assets/releases-dark.png) | ![翻译设置](assets/translate-dark.png) |

不填 Token 也能用：六条线路一起探测，按剩余额度与延迟挑一条（这张图里 gh-proxy 中转有 1617 次余量、直连 200 但额度另算）。

![线路探测](assets/routes-dark.png)

![搜索](assets/search-dark.png)

## 装成桌面应用

源码跑：`pip install -r requirements.txt && python run.py`。想做成安装包：

- **Windows**：`packaging\build_windows.bat` 双击（自动建虚拟环境 → 装依赖 → 打 exe →（装了 NSIS 时）出 `GitHubAppStore-Setup-x64.exe`）
- **不想本地装 Python**：推一个 `v*` tag，`.github/workflows/build-windows.yml` 会自动出安装包和绿色版并挂上 Release
- 细节见 `packaging/README.md`

安装包**不带** 601 MB 的翻译模型：安装向导完成页默认勾选「现在下载内置翻译模型」，勾着点「完成」就跑 `GitHubAppStore.exe --download-model`（进度窗口 + 断点续传）；程序首次启动发现没模型也会问一次；随时可在「设置 → 翻译」里下。

要求 64 位 Windows 10 及以上（PySide6 6.x 不支持 Windows 7）。

### 手动打一次

```bash
pyinstaller ghas.spec --noconfirm     # 出 dist/GitHubAppStore/
makensis packaging/installer.nsi      # 出 GitHubAppStore-Setup-x64.exe（需装 NSIS 3.x）
```

命令行也能单独管模型：

```bash
GitHubAppStore.exe --download-model   # 只下模型（已下则直接退出）
GitHubAppStore.exe --model-status     # 看模型状态
```

## 双版本同步（PySide6 ↔ PyQt5）

`../github-appstore-qt5` 是同一套代码的 PyQt5 移植版（为了覆盖 Win7：PySide6 6.x 不支持 Win7，PyQt5 5.15 + Python 3.8 可以）。两边逐文件对应，靠脚本同步，不手写补丁：

```bash
# 本目录 → PyQt5 版（日常方向：主版本在这边，新功能写这里）
cd github-appstore-qt5
python3 tools/sync_from_pyside6.py       # 复制 + 机械转换，一条命令

# PyQt5 版 → 本目录（在 PyQt5 版上手改过东西时用）
python3 tools/port_to_pyside6.py         # 只同步改动过的文件
python3 tools/port_to_pyside6.py --all   # 全量拉齐 run.py + ghas/**
```

要处理的差异是对称的：

| PySide6（Qt6） | PyQt5（Qt5） |
| --- | --- |
| `Signal / Slot / Property` | `pyqtSignal / pyqtSlot / pyqtProperty` |
| `Qt.AlignmentFlag.AlignLeft` | `Qt.AlignLeft` |
| `.exec()` | `.exec_()` |
| `setHighDpiScaleFactorRoundingPolicy(...)` | `setAttribute(Qt.AA_EnableHighDpiScaling / AA_UseHighDpiPixmaps)`（必须在建 `QApplication` 之前） |
| `event.position().toPoint()` | `event.pos()` |
| `QShortcut` 在 `QtGui` | `QShortcut` 在 `QtWidgets` |

枚举容器不是硬编码：脚本 `import PySide6` 反射 22 个容器 791 个成员建表；`AlignCenter` 这种 `dir()` 里没有、实际是组合常量的，用 `hasattr` 逐容器兜底。

## 启动速度（v1.2.0 收尾优化）

用户反馈「启动慢、还卡」，逐段量过之后改掉这几处（Linux 上首帧从约 2.9 s 降到 0.9 s，Windows 收益更大，因为每个 `.py` 首次都要现场编译）：

| 位置 | 原来 | 现在 | 省下 |
|---|---|---|---|
| `ui/page_detail.py` | 顶层 `from ..translate import looks_chinese`，为一个正则把整个翻译模块（含 requests）拽进来 | 本地 `_looks_chinese()` 正则，翻译模块只在真的点「译成中文」时导入 | 约 350 ms |
| `context.py` | 启动就 `Translator(settings)` | `translator` 改成 property，第一次真用到才建 | 同上（不重复计） |
| `ui/main_window.py` | 六个页面全部在构造时建好 | 设置页懒加载（点「设置」才建），并在启动 3 s 后空闲预热 | 约 260 ms |
| `ui/main_window.py` | 首帧把 5 个页面（1000+ 控件）全刷一遍主题 | 首帧只刷当前页，其余页记在 `_theme_pending`，切过去再补 | 约 150 ms |
| `ui/main_window.py` | `_maybe_prompt_model` 在主线程里 `import ctranslate2` 判断模型 | 放后台线程 probe，回来再弹 | 约 300 ms（首次启动那一卡） |
| `ui/cards.py` | 骨架屏 6 张卡各挂一个 `QGraphicsOpacityEffect` 无限呼吸动画 | 静态灰块，去掉 effect 与 `QPropertyAnimation` | 持续 CPU（"卡"的主因） |
| `ui/main_window.py` | 状态栏 600 ms 刷一次 | 1200 ms | 小幅持续 |
| `tools/build_win_ps6.py` | — | 打包时用 `compileall --invalidation-mode unchecked-hash` 预编 28 个 `.pyc` | 首次启动 300-500 ms |

> 骨架屏那一条值得单独说：`QGraphicsOpacityEffect` 会让控件整个离屏渲染一遍，6 张卡同时循环 = 每帧 6 次离屏合成，Windows 上肉眼可见掉帧，而视觉效果只是"灰块在呼吸"。

## 安装包（v1.2.0 收尾）

- 两个版本的安装包**都不再单独装 VC++ 运行库**：`msvcp140` 系列已从 PySide6 wheel 里取出来内联进 `runtime\`（`build_win_qt5.py::install_msvc_runtime`）。
  - PySide6 版从 73 MB 降到 50 MB，Win7 版从 59 MB 降到 36 MB。
  - Win7 老机器若报缺 `msvcp140.dll` / `api-ms-win-crt-*.dll`，是系统从没打过 UCRT 补丁，手动装一次 `vc_redist.x64.exe` 即可（Win10/11 自带，遇不到）。
- 安装包与快捷方式里不再出现「Qt5」字样：Win7 版的应用名、安装目录、开始菜单、桌面快捷方式、卸载项统一为 **GitHub App Store**（与主版同名，两版共用一个安装位置，装另一版会提示并替换）；升级时会主动删掉 1.1 版留下的 `GitHub App Store (Qt5).lnk`。
- 文件名：`GitHubAppStore_v1.2.0_Setup.exe`（PySide6 主版）、`GitHubAppStore_v1.2.0_Setup_for_Win7.exe`（Win7 版）。

## 运行

**Windows：直接跑安装包**（推荐）

双击 `GitHubAppStore_v1.0.0_Setup.exe`。装到 `%LOCALAPPDATA%\Programs\GitHub App Store`，**不需要管理员权限**，也不用装 Python —— 安装包自带 Python 3.12 运行时和 PySide6。

组件页有三项：
- 主程序（必需，约 360 MB，含运行时）
- **内置翻译模型（601 MB，安装时下载）** — 勾着的话，安装过程中会弹出下载窗口，三个源自动挑能用的、断点续传、能看进度也能取消
- 桌面快捷方式

模型跳过不勾也没关系：程序里第一次点「译成中文」会再提示下载，设置页也能随时补。

**从源码跑**

```bash
pip install -r requirements.txt
python run.py
```

依赖：Python 3.9+、PySide6 ≥ 6.6、requests ≥ 2.28、Markdown ≥ 3.4、ctranslate2 ≥ 4.0、sentencepiece ≥ 0.1.99（后两个只给内置翻译模型用，不装就退化成词表模式）。

**只想要翻译**

```bash
python translate_standalone.py --download-model
python translate_standalone.py "A modern video player for macOS."
python translate_standalone.py --file README.md --out 中文.md
```

## 使用提示

**接口额度**：未填 Token 时 GitHub 匿名额度是 60 次/小时。内置目录让浏览基本不花额度，但详情页、版本、README 都要发请求，建议在「设置 → 账号与网络」填一个 [Personal Access Token](https://github.com/settings/tokens)（不需要勾任何权限，公开数据只读即可），额度变成 5000 次/小时。

**国内网络**：默认「自动」线路，先试直连，连不上或额度为 0 就切中转（默认 `https://gh-proxy.com/https://api.github.com`，社区第三方服务，可改成自己的反代）。中转地址只填你信任的；文件下载走 Release 直链，不受该设置影响。

**翻译是怎么做的**：不用词表拼句子，是**程序里内置一个小型神经网络翻译模型**——NLLB-200 distilled 600M，转成 CTranslate2 的 int8 量化版（601 MB），在本机 CPU 上推理。首次点「译成中文」会提示下载一次（HuggingFace 官方 / hf-mirror / gh-proxy 三个源自动挑能用的，断点续传；也可以「本地导入」把别人下好的文件夹指过来），之后完全离线，不联网、不要 Key。2 核机器上单句约 0.5 秒，6000 字符的 README 端到端 10～20 秒。

**模型会不会太大**：601 MB 只在第一次用到时下载，存在 `~/.github-appstore/models/`，删掉随时可重下。不想要模型就切「词表翻译（降级）」——零依赖、不下载，术语级翻译，只能应急。

**还想要更顺的中文**：切「GitHub Models」或「OpenAI 兼容接口」（DeepSeek / 智谱 / Ollama），用它们的在线大模型翻；这两条需要 Token 或 Key，内置模型不需要。译文按内容哈希缓存，同一段不会重复花钱。

**要填 GitHub Token 吗**：不用。程序走的是公开只读接口，不填 Token 时匿名额度 60 次/小时，额度用完或连不上会自动切到中转线路（`gh-proxy.com` 那条，社区第三方服务，实测 5000 次/小时的池子）；内置目录让浏览几乎不花额度。填了只是把额度提到 5000 次/小时、翻页更快，属于可选加速项。翻译走内置模型，跟 Token 无关。

**上架会不会传到 GitHub**：不会。上架只写本地 `~/.github-appstore/published.json`，不向 GitHub 或任何服务器提交。想真正发安装包，请在自己的仓库建 Release 并上传构建产物。导入别人的清单等于信任别人的仓库地址，下载前请自行判断。

**上新是怎么算的**：状态存在 `arrivals.json`，按 15 小时节拍补 `2 × 批次数` 个（最多补 10 批）。第一次启动会把时间回拨一个周期，所以装上就能看到 2 个新面孔。全部应用都上过一轮后自动轮回。

**安全**：所有安装包都来自第三方仓库的 Release，本程序**只下载、不自动运行、不做安全校验**。下载前会弹窗确认来源，「设置 → 下载」里也能关掉这个确认，但建议保留。

**系统要求**：PySide6 6.x 需要 Windows 10/11、macOS 12+ 或主流 Linux 发行版；Windows 7 无法运行。

## 目录结构

```
github-appstore/
├─ run.py                  启动入口（HighDPI、应用图标、主窗口）
├─ requirements.txt
├─ ghas.spec              PyInstaller 打包配置
├─ translate_standalone.py 单文件命令行版（内置模型，可独立拿走）
├─ packaging/              Windows 打包与安装脚本（bat / NSIS / GitHub Actions）
├─ ghas/
│  ├─ constants.py         分类、精选仓库、平台识别、接口线路、上新节拍
│  ├─ config.py            设置与安装记录（~/.github-appstore）
│  ├─ api.py               GitHub API 客户端、线路探测与自动切换、缓存、README 解码
│  ├─ catalog.py           内置目录查询 + 15 小时上新排程
│  ├─ nmt.py               内置翻译模型：下载 / 加载 / 推理 / Markdown 结构保护
│  ├─ translate.py         翻译后端路由（nmt / 词表 / GitHub / OpenAI / MyMemory）、缓存
│  ├─ downloader.py        下载队列、断点续传、进度信号
│  ├─ tasks.py             线程池 → 主线程回调桥
│  ├─ theme.py             双主题调色板与 QSS
│  ├─ icons.py             内置 SVG 图标（lucide 风格）
│  ├─ context.py           全局单例上下文
│  ├─ data/catalog.json    内置应用目录（2538 个，随包分发）
│  └─ ui/
│     ├─ frameless.py      无边框圆角窗口 + 八向缩放热区
│     ├─ base.py           头像、开关、网格、Toast 等基础件
│     ├─ cards.py          应用卡片、骨架屏
│     ├─ parts.py          滚动页、空状态、下拉按钮
│     ├─ page_store.py     发现页 / 搜索页
│     ├─ page_detail.py    详情页（本机推荐卡 / README / 版本 / 资产 / 收藏）
│     ├─ command_palette.py Ctrl+K 命令面板（本地过滤 + owner/repo 直达）
│     ├─ notes_dialog.py   完整更新说明弹窗
│     ├─ page_publish.py   发布页（上架 / 清单导入导出）
│     ├─ page_library.py   我的应用
│     ├─ page_settings.py  设置
│     ├─ dialog.py         确认弹窗
│     └─ main_window.py    侧栏 + 标题栏 + 路由 + 换肤
├─ install/
│  └─ GitHubAppStore_Setup.nsi   Windows 安装包脚本（NSIS 3，Linux 上可直接编译出 setup.exe）
├─ packaging/
│  └─ win_selfcheck.py     安装后自检脚本（装进安装目录，验证运行时能否加载）
└─ tools/
   ├─ build_catalog.py     重建内置目录（走中转抓 topic，约 4 分钟）
   ├─ add_featured.py      把精选仓库补进目录
   ├─ smoke.py             离屏冒烟测试（截图到 /tmp/ghas_shots）
   ├─ test_v2.py           翻译 / 目录 / 上新 / 发布清单测试
   ├─ test_nmt.py          内置模型回归（状态 / 质量 / Markdown 结构 / 边界）
   ├─ test_features.py     下载链路 / 页面功能测试
   ├─ build_standalone.py  把 nmt + translate 合成单文件 translate_standalone.py
   ├─ shot_nmt.py          离屏截取翻译效果与线路探测
   ├─ make_icon.py         用界面同款图标生成 assets/ghas.ico（多尺寸）
   ├─ build_win_portable.py 组装 Windows 便携目录（embed Python + win_amd64 wheels）
   └─ check_win_bundle.py  打包前自检：运行时、Qt、ctranslate2、源码是否齐全
```

## 数据与缓存

- 配置：`~/.github-appstore/config.json`
- 安装记录：`~/.github-appstore/installed.json`
- 我上架的：`~/.github-appstore/published.json`
- 上新状态：`~/.github-appstore/arrivals.json`
- 内置翻译模型：`~/.github-appstore/models/opus-mt-en-zh-ct2-int8/`（轻量档，79 MB）或 `.../nllb-200-distilled-600M-ct2-int8/`（标准档，601 MB），可用 `GHAS_MODELS` 改位置
- 翻译缓存：`~/.github-appstore/cache/translate.json`
- 图片缓存：`~/.github-appstore/cache/images/`
- 下载：默认 `~/Downloads` 下的 `<应用名>-<版本>/` 子目录，可在设置里改

设置环境变量 `GHAS_HOME` 可以把上面这些换到别的目录（方便做成便携版）。

## 常见问题

**打开就提示额度用尽 / 429**：设置里点「检测」看当前线路和剩余次数；切「国内中转」或填 Token 立刻恢复。

**详情页 README 没有图**：默认关闭，设置里打开「加载 README 图片」。

**README 显示成乱码 / 一堆 JSON**：部分中转会忽略 `Accept: raw`，程序会自动解 `contents` 接口的 base64，正常不会被影响；如果遇到奇怪内容可以退回列表重新进入。

**翻译点了没反应**：内置翻译要先有模型。默认轻量档 79 MB（约 30 秒），设置里可换标准的 601 MB 档；没下载会弹窗引导（断点续传）；命令行也有 `python -m ghas.nmt --download`。提示「这段内容已经是中文了」说明原文本来就是中文。若切到 GitHub Models，需先在「账号与网络」填 GitHub Token。

**提示缺少推理库**：内置模型需要两个包，`pip install ctranslate2 sentencepiece`（requirements 里已列，装依赖时就有了）。

**机器只有 2 GB 内存**：模型推理约占 900 MB，跑得动但别同时开太多东西；内存紧张就用「词表翻译（降级）」。

**想不开 GUI 只翻一段文本**：`python translate_standalone.py "…"` 或 `python translate_standalone.py --file README.md --out 中文.md`，单文件、不依赖 ghas 包。

**安装时被杀软 / SmartScreen 拦下**：安装包没有代码签名证书，Windows 会提示「未知发布者」——点「更多信息 → 仍要运行」。杀软偶尔会误报 NSIS 自解压程序，这是通用现象，不是本程序特有的。

**安装包有多大**：安装包约 84 MB（内含 Python 运行时 + PySide6，压缩后），装完约占 360 MB；默认轻量模型 79 MB，合计约 440 MB（选标准档 601 MB 才会到 1 GB）。卸载时可选择是否连模型一起删。

**装完第一下启动没反应**：首次导入 PySide6 需要几秒（Windows 上冷启动常见 3～5 秒），耐心等一下；之后启动一般在 1 秒内。

**下载卡住**：点暂停再继续会走断点续传；如果服务器不支持 Range，会自动从头重下并提示。

**界面字太小 / 想换色**：设置 → 外观，可切换深浅色与 4 种强调色，换肤分段应用，不会卡顿。

## v1.2.3：空弹窗修复 + 手动上传上架 + 16 国语言 + 目录 1500+ + 版本列表全量

- **修「总是弹出空白窗」**：几个确认框原来是无边框 + 透明底，卡片底色只靠全局 QSS，一旦时序没赶上就露出一张「有标题栏、正文全空」的窗。现在全部换成系统原生标题栏 + 就地写死底色与文字色，再怎么换肤也不会白；同时**启动时不再弹「下载翻译模型」**，只在真正点「译成中文」时才问。
- **上架页改成「手动上传」**：填 `owner/repo` 回车即校验；商店里已收录的直接提示「已经有了，不用再传」；确认可上架后写进公共目录仓库 `ResQasn/ghas-catalog` 的 `apps.json`，其他客户端启动后静默同步，**发一次全网可见**。
- **目录拆两半**：内置 1500+ 应用仍在包里（离线可用、秒出结果），用户上架的增量条目在仓库里，客户端合并读取；远端拉不到时退回本地缓存，不影响使用。
- **版本列表不再只显示几个**：首屏 30 个发行版，超过就出「加载更多版本」按钮，一次拉到 100 个（GitHub 单页上限）。
- **README 概览不再像源码**：新增 reST 解析（OBS Studio 这类 `README.rst`），`.. image::` 转成真图、标题/列表/代码块正常排版；Markdown 仍走原路。
- **界面 16 国语言**：简中 / 繁中·英 / 日 / 韩 / 德 / 法 / 西 / 俄 / 葡 / 意 / 荷 / 土 / 波 / 越 / 泰 / 印尼，设置 → 外观里切换，立即生效。
- **加速线路 6 → 10 条**：新增 ghproxy.cc、gitproxy.click、ghps.cc、99988866、gitmirror 五个国内节点，下载与图片都按能通的优先。
- **目录 1007 → 1532 个开源软件**：补了 500+ 个真仓库（含 star 数、语言、平台标签）。
- **卡片简介自动翻译**：英文简介在卡片上直接给中文（离线模型，命中缓存不重复算）。
- **换肤不再「卡一下」**：换肤前先盖一张当前画面快照 + 「正在切换主题…」，重刷完淡出；内部也把隐藏页跳过判断从 O(n×m) 改成集合，批大小 28 → 80。
- 安装包：主版 60.6 MB、Win7 版 63.0 MB。

## v1.2.2：检查更新 + 广告 10 条每天换 + 下载走加速 + 手动上架

- **新增「检查更新」**：启动约 7 秒后后台静默比对 GitHub Release（设置里可关），设置页也能手动查。有新版本时弹窗给出新版本号、体积和更新说明，点「用加速链接下载」就按直连 / gh-proxy / ghproxy.net / ghfast / moeyy 的顺序挑能通的线路下载，断点续传。
- **修「下载确认窗口是透明的」**：对话框的卡片此前没有任何 QSS 背景规则，整窗透明。现在补上 `QFrame#dialogCard`（纯色底 + 描边 + 14px 圆角），深浅色主题都正常。
- **修「下载开源 app 下载不了」**：下载器从单一直连改成多线路回退，每条线路独立重试、支持 Range 续传，全挂才报错并汇总最近三条失败原因；镜像前缀拼接的坏地址（`.../https://api.github.com/https://...`）一并修掉。
- **修「图片无法加载」**：README 图片默认开启；正文控件会自己抓 http 图片——先放 1×1 占位，抓到后 `addResource` 就地替换；头像额外走 `github.com/u/<id>.png` 兜底。
- **广告位 4 条 → 10 条，每天不一样**：按日期取随机种，从 20 条文案池里抽 6 条 + 4 条真图；跨天自动换批，不用重启。缩放结果做了缓存，翻页不再每帧重算。
- **搜索更快**：防抖 220 ms → 150 ms；目录检索改成单次 haystack 子串匹配 + 结果缓存（最多 24 条），同一个词重复输入不再重算、不重建卡片。
- **发布页支持手动上新**：只填 `owner/repo`，回车即校验并上架；校验失败可点「离线直接上架」，上架后目录立刻刷新、马上能搜到。
- 安装包体积：主版 60.2 MB、Win7 版 62.8 MB。

## v1.2.1：发现页图片轮播 + 搜索不再卡 + 打不开的兜底

- 发现页顶部加了会自动往前滑的图片广告位（4 张 banner，5.2 秒一张，鼠标移上去暂停，点图直接跳详情）。
- 搜索改成「本地目录先出结果，联网回来再替换」：敲字 220 ms 防抖后就地过滤 1007 个应用，不等网络。
- 卡片不再销毁重建：加了卡片池，同一次会话里反复搜索只换数据，输入过滤从 60~240 ms 降到 15~35 ms。
- 主版安装包在 Win7/8 上会直接拦下来并提示去下 for_Win7 包（Qt 6 在 Win7 上双击就是没反应）。
- Win7 版安装包：检测到系统缺 Universal CRT 时静默补一次 VC++ 运行库，Win10/11 上这段整段跳过。
