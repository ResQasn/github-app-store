# GitHub App Store · PyQt5 版

把 GitHub 做成一个应用商店：像逛商店一样挑开源项目、看 README、直接下载官方 Release 安装包。

![发现页](assets/store-dark.png)

这是 **PyQt5（Qt 5.15）移植版**。功能与主版本 `github-appstore/`（PySide6）一一对应，只是换了一套 Qt 绑定——为的是照顾 **Windows 7、老机器、以及本来就装着 PyQt5 的环境**。

| | 主版本 | 本版 |
|---|---|---|
| Qt 绑定 | PySide6 6.x（Qt 6） | **PyQt5 5.15（Qt 5.15）** |
| 最低 Python | 3.10+ | **3.8**（本机实测 3.12） |
| Windows 7 | 不支持（Qt 6 放弃 Win7） | **可以**（Python 3.8 + PyQt5 5.15） |
| 运行库体积 | 约 200 MB | 约 70 MB |
| 高 DPI | 原生逐级缩放 | 开关制（`AA_EnableHighDpiScaling`） |
| 窗口圆角 | 自绘 + 系统缩放热区 | 同左（代码一致） |

## v1.3.0（当前版本）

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

## 功能

六页完整：**发现 / 搜索 / 详情 / 我的应用 / 发布 / 设置**。

### v1.1 新增的四件事（对标 Jithub 补的）

| 需求 | 落地方式 |
| --- | --- |
| 全局命令面板 | **Ctrl+K / ⌘K**：浮层输入即搜，1007 条本地目录毫秒级过滤（名称、作者、简介、中文分类都参与匹配）；↑↓ 选、Enter 开、Esc 关；输入 `owner/repo` 或整条 GitHub 链接，回车直接拉那个仓库的详情页，不占接口额度。另加 Ctrl+F 聚焦搜索页 |
| 收藏 | 详情页工具栏「收藏」一键收进「我的应用 → 收藏」，本地 JSON 持久化，可「查看 / 取消收藏」；收藏与已安装、下载队列分区显示 |
| 下载校验 | GitHub 现在给每个 Release 附件算 **SHA-256**（`asset.digest`），下载完成后自动分块核对：通过显示「SHA-256 校验通过」，不符显示红色警告并提示换线路重下，版本没公布校验值时明确标注「该版本未公布校验值」 |
| 完整更新日志 | 版本卡只有 180 字摘要，点「完整更新说明」弹出独立窗口，Markdown 全渲染（列表、链接、代码块），长文可滚 |

- **发现**：「刚刚上新」每 15 小时上 2 个新面孔（带倒计时，启动时补算错过的批次）；「编辑精选」16 个开箱可用的知名开源应用；「全部应用」内置 1007 个仓库的离线目录，10 个分类本地筛选排序，滚动自动续页
- **搜索**：支持 GitHub 原生语法 `stars:>1000`、`topic:rust`、`language:python`；结果卡片直接显示 Star / Fork / 主语言 / 平台徽标
- **详情**：真实 README 渲染（Markdown → HTML，代码块、表格、图片、锚点都对），Release 列表按平台识别安装包，本机资产带「本机」标记并置顶
- **适配你的系统**：详情页多一张独立绿色卡片，直接给出本机对应安装包的文件名、版本、体积和下载按钮，其余平台文件收在下面
- **我的应用**：已下载 / 已安装 / 收藏，显示体积、更新时间，可打开文件、卸载、重新下载
- **发布**：填 `owner/repo` 或粘链接 → 校验真实存在并检查有无 Release → 上架到「我上架的」，支持清单 JSON 导入导出
- **设置**：双主题、六条 API 线路探测、下载并发与确认、翻译后端与模型管理

**翻译**用随程序内置的小模型：NLLB-200 distilled 600M 的 CTranslate2 int8 版（601 MB），本机 CPU 推理，不联网、不要 Key、不占 GitHub 额度。首次点「译成中文」下载一次（三源自动切换 + 断点续传，也能本地导入别人下好的文件夹），之后完全离线。Markdown 结构原样保留——标题层级、列表、代码块不动，只翻文字，链接地址不译。

**不需要 GitHub Token**：内置六条免 Token 的国内线路（gh-proxy / ghproxy.net / ghfast / llkk / kkgithub / 直连），设置页一键探测延迟，自动挑最快可用的一条，某条挂了自动换并记住能用的。填 Token 只是把额度从 60 提到 5000 次/小时，属可选加速。

## 翻译模型两档（v1.2）

| 档位 | 体积 | 模型 | 适合 |
| --- | --- | --- | --- |
| **轻量（默认）** | **79 MB** | Opus-MT 英中 77M，CTranslate2 int8 | 日常看 README；下载约 30 秒，一句约 0.1 秒 |
| 标准 | 601 MB | NLLB-200 distilled 600M，int8 | 长文更顺，慢约 10 倍 |

设置 → 翻译 →「模型档位」下拉切换，两档独立存放互不覆盖。

两个实操坑（PyQt5 版同样适用）：

- **Marian 源句末尾要补 `</s>`**，否则同一模型会输出重复循环（"您可以不必互联网连接即可使用互联网连接"），beam 与禁重复 n-gram 都压不住。
- **占位符形状要跟模型换**：NLLB 认 `ZQX0`，Marian 会把 `ZQ` 吃掉，改用 `{0}` 才完整保留，否则整句结构自检失败退回英文。

## 启动与安装包（v1.2.0 收尾）

- 启动路径的优化与 PySide6 版一致（详情页不再顶层拉翻译模块、设置页懒加载、首帧只刷当前页、骨架屏去掉无限透明度动画、状态栏刷慢一倍）。
- 安装包不再内置 vc_redist：MSVC 运行库由 `tools/build_win_qt5.py::install_msvc_runtime` 从 PySide6 wheel 里取出 `msvcp140` 系列，内联进 `runtime\`。安装包从 59 MB 降到 36 MB。
- Win7 若启动报缺 `msvcp140.dll` / `api-ms-win-crt-*.dll`，装一次 `vc_redist.x64.exe` 即可（UCRT 补丁），Win10/11 自带。
- 名字统一为 **GitHub App Store**（与主版同名），安装包文件名 `GitHubAppStore_v1.2.0_Setup_for_Win7.exe`；两版同装会互相替换，安装时先提示再清掉另一版的 runtime/app。

## 运行

**Windows：直接装**（推荐，本版支持 Win7）

双击 `GitHubAppStore_Qt5_v1.0.0_Setup.exe`（59 MB）。装到 `%LOCALAPPDATA%\Programs\GitHub App Store Qt5`，**不需要管理员权限，也不用装 Python** —— 包里自带 Python 3.8.10 运行时、PyQt5 5.15.11（Qt 5.15.2）和翻译推理库。

组件页三件事：

| 组件 | 内容 | 默认 |
|---|---|---|
| 主程序 | 运行时 + 程序本体（约 190 MB） | 必装 |
| MSVC 运行库 | vc_redist 2015-2022 x64，静默安装，Win10/11 已装会秒退，**Win7 通常需要** | 勾选 |
| 内置翻译模型 | 601 MB，装的时候现下（Qt 进度窗 + 断点续传 + 三源切换），可取消 | 勾选 |

安装完会自动跑一遍自检（`runtime\python.exe app\win_selfcheck.py`），把 Python / PyQt5 / Qt 版本、翻译库、1007 条目录、数据目录可写都打出来；失败会弹窗提示而不是默默装坏。

**源码跑（任意平台）**

```bash
pip install -r requirements.txt
python run.py
```

只要浏览、搜索、下载的话，装 `PyQt5` 一个就够；`ctranslate2` / `sentencepiece` 只给内置翻译模型用，不装就退化成词表模式，程序照常运行。

先把 601 MB 模型下好再开界面：

```bash
python run.py --download-model     # 带进度窗口，断点续传
python run.py --model-status       # 只看模型在不在
```

数据目录默认 `~/.github-appstore/`，可用环境变量改：

```bash
export GHAS_HOME=/data/ghas           # 设置、缓存、下载、已安装记录
export GHAS_MODELS=/data/ghas/models  # 翻译模型
```

打包：`pyinstaller ghas.spec --noconfirm`，产物在 `dist/GitHubAppStore/`（目录版，比 onefile 启动快 2～3 倍）。

## 从 PySide6 移植过来做了什么

`tools/port_to_pyqt5.py` 是这次移植的机械转换脚本，幂等、可重跑（末尾会打印残留清单）。它处理 7 类差异：

| # | PySide6 写法 | PyQt5 写法 | 规模 |
|---|---|---|---|
| 1 | `from PySide6.QtCore import …` | `from PyQt5.QtCore import …` | 全部模块 |
| 2 | `Signal` / `Slot` / `Property` | `pyqtSignal` / `pyqtSlot` / `pyqtProperty` | 6 个文件 |
| 3 | `Qt.AlignmentFlag.AlignLeft` | `Qt.AlignLeft` | 13 类枚举、150 余处 |
| 4 | `app.exec()` | `app.exec_()` | 8 处 |
| 5 | `setHighDpiScaleFactorRoundingPolicy(...)` | `setAttribute(Qt.AA_EnableHighDpiScaling / AA_UseHighDpiPixmaps)` | 启动入口 |
| 6 | `event.position().toPoint()` | `event.pos()` | `cards.py` |
| 7 | `ConfirmDialog.DialogCode.Accepted` | `QDialog.Accepted` | `page_detail.py` |

踩过的坑，写下来免得你再踩：

- **第 2 条最容易漏**。多行导入块里 `Property,` 单独占一行时，按「含 `from PyQt5` 的行」替换会漏掉，运行时报 `ImportError: cannot import name 'Property' from 'PyQt5.QtCore'`。脚本最后改成全文词边界替换（`\bProperty\b`），`setProperty(` 因词边界不会误伤。
- **第 3 条要按最长前缀替换**。先换 `Qt.AlignmentFlag.` 再换 `Qt.`，否则 `Qt.AlignmentFlag` 会剩成孤儿标识符。
- **Qt5 的高 DPI 开关必须在 `QApplication(...)` 构造之前调用**，构造之后再设无效，界面会糊。

### 正向同步（PySide6 → PyQt5，日常用这条）

主版本是 `../github-appstore`（PySide6），新功能写在那边，跑一条命令同步过来：

```bash
cd github-appstore-qt5 && python3 tools/sync_from_pyside6.py
```

它做两件事：复制 `run.py` 与 `ghas/**/*.py`，再调 `tools/port_to_pyqt5.py` 机械转换（本次新加了「`QShortcut` 从 `QtGui` 搬回 `QtWidgets`」一条，否则 `ImportError`）。

### 反向同步（PyQt5 → PySide6）

`tools/port_to_pyside6.py` 是它的逆操作：读本目录代码，转换后写进 `../github-appstore/`。**新功能只写一边，跑一遍脚本另一边就有了**，不用手抄。

```bash
python3 tools/port_to_pyside6.py         # 只同步两边改动过的 10 个文件
python3 tools/port_to_pyside6.py --all   # 全量拉齐 run.py + ghas/**
python3 tools/port_to_pyside6.py --dry   # 只看会改多少行，不落盘
```

比正向多一条规则：**Qt6 把 `QShortcut` 挪进了 `QtGui`，PyQt5 里它还在 `QtWidgets`**，导入行要搬家，否则报 `ImportError: cannot import name 'QShortcut' from 'PySide6.QtWidgets'`。

枚举容器不靠硬编码：脚本 `import PySide6` 反射 22 个容器、791 个成员建表；`Qt.AlignmentFlag.AlignCenter` 这种**组合常量在 `dir()` 里查不到**（PySide6 6.12 如此，`hasattr` 为真），第一版只信 `dir()`，漏掉 6 个文件里的 `AlignCenter`，居中全失效——现在用 `hasattr` 逐容器兜底。

同步完两边各跑一次 `tools/test_v11.py`（脚本按目录名是否含 `qt5` 自动选绑定，两套绑定装在同一台机器也不会串）。

## 已验证（本目录代码，实跑）

环境：**PyQt5 5.15.13 / Qt 5.15.19**。

- 语法：24 个模块 + `run.py` 全部 `py_compile` 通过；用 `ast.parse(feature_version=(3,8))` 检查全部可被 **Python 3.8** 解析（无 `match` 语句、无 `removeprefix`），符合 Win7 + Py3.8 的使用场景
- 启动：主窗口、五页逐个导航、深浅主题切换，逐页截图无崩溃；截图见 `assets/`
- `tools/smoke.py` → `catalog: 1007 / featured: 16 / new arrivals: 2 / shown: 24`
- `tools/test_v2.py` → 发布页往返 `localsend/localsend`、`obsproject/obs-studio` 成功
- `tools/test_features.py` → 断点续传下载 14 KB 测试文件、安装登记成功
- 详情页真实 README **14263 字符** + 内置模型翻译 **20.1 秒**，简介译作「开源跨平台替代 AirDrop」，README 目录全中文化，底部提示「已用内置翻译模型译成中文（本地推理，不走网络）」
- 设置页六条线路探测：`gh-proxy` 中转实测可用（额度 1617～3040 / 5000）
- **Windows 便携目录组装**（`tools/build_win_qt5.py`）：Python 3.8.10 embeddable + 14 个 `cp38-win_amd64` wheel 解压进 `Lib\site-packages`，Qt5 按白名单裁掉 95 MB（只留 QtCore/Gui/Widgets/Svg/Network 与 qwindows、qico、qjpeg、qsvg、qsvgicon 插件），成品 179 MB
- **安装后自检脚本实测**：用它自己的输出确认 `catalog entries 1007 / featured 16 / routes 6 条 / 模型可用`
- **Ctrl+K 命令面板**：输入 `player` 出 9 条按相关度排序的结果、`影音` 命中中文分类、`localsend/localsend` 首行变「打开 GitHub 仓库」、无结果时提示去搜索页；结果少时面板自动收高
- **收藏**：详情页点收藏 → `settings.favorites` 落盘 → 库页出现 1 行收藏、toast 提示、取消收藏复原
- **SHA-256 校验**：真机端到端——拉 localsend v1.19.1 的 211 KB 资产，下载完成自动核对，`state=done verify=ok`；GitHub API 实测确实返回 `sha256:…`
- **更新日志弹窗**：localsend v1.19.0 的 7193 字符 body 完整渲染（列表/链接/滚动）
- 安装包 59 MB（安装数据 213 MB，压缩率 28.8%），NSIS 3.08 在 Linux 上直接编译，无需 Windows
- **双版本同步**：`tools/port_to_pyside6.py` 把 v1.1 四项功能反向同步进 PySide6 版（9 个文件，+612 行），PySide6 版 `py_compile` + `ast(3.8)` + `smoke.py`（1007/16/2/24）+ `test_v11.py` 四项全过


两处与 PySide6 版的可见差异，都是 Qt5 默认行为、不是 bug：启动时焦点落在搜索框，会看到蓝色焦点描边（QSS 里 `QLineEdit#searchBox:focus` 本来就有这条）；README 里被过滤成列表项的导航链接（「关于 / 赞助商…」）字距略松，PySide6 版同样表现。

## 目录结构

```
github-appstore-qt5/
├─ run.py                     入口（HighDPI、图标、主窗口、--download-model）
├─ requirements.txt           PyQt5 + requests + Markdown（+ ctranslate2/sentencepiece 可选）
├─ ghas.spec                  PyInstaller 配置（已换 PyQt5）
├─ GitHubAppStore_Qt5_v1.0.0_Setup.exe   Windows 安装包（59 MB）
├─ packaging/
│  ├─ GitHubAppStore_Qt5_Setup.nsi  NSIS 安装脚本（含 VC 运行库 / 模型组件页）
│  ├─ win_selfcheck.py        安装后自检（Python / Qt / 翻译库 / 目录 / 数据目录）
│  └─ 使用说明.txt             随安装落到安装目录的用户说明
├─ ghas/
│  ├─ constants.py            分类、精选、平台识别、六条 API 线路、上新节拍
│  ├─ config.py               设置与安装记录
│  ├─ api.py                  GitHub API、线路探测与切换、缓存、README 解码
│  ├─ catalog.py              内置目录查询 + 15 小时上新排程
│  ├─ nmt.py                  内置翻译模型：下载 / 加载 / 推理 / Markdown 结构保护
│  ├─ translate.py            翻译后端路由（nmt / 词表 / 在线接口）+ 磁盘缓存
│  ├─ downloader.py           下载队列、断点续传、进度信号
│  ├─ theme.py / styles.py    双主题与 QSS
│  ├─ data/catalog.json       1007 个应用的离线目录
│  └─ ui/                     主窗 + 六页 + 卡片 / 对话框 / 图标 / 无边框窗
│     ├─ command_palette.py   Ctrl+K 命令面板（本地即时搜索 + owner/repo 直达）
│     └─ notes_dialog.py      完整更新日志窗口
├─ tools/
│  ├─ build_win_qt5.py        组 Windows 便携目录（Py3.8 embed + cp38 wheel + Qt5 裁剪）
│  ├─ port_to_pyqt5.py        PySide6 → PyQt5 转换脚本（幂等）
│  ├─ smoke.py                冒烟测试
│  ├─ test_v2.py              发布 / 收藏 / 主题回归
│  ├─ test_features.py        下载 / 安装回归
│  └─ test_nmt.py             内置模型翻译测试
└─ assets/                    截图与图标
```

出安装包（Linux 上即可，不需要 Windows）：

```bash
python tools/build_win_qt5.py          # 组装 /tmp/qt5build/GitHubAppStore
NSISDIR=/tmp/nsisroot/usr/share/nsis \
  /tmp/nsisroot/usr/bin/makensis packaging/GitHubAppStore_Qt5_Setup.nsi
```

依赖的料：`python-3.8.10-embed-amd64.zip`、14 个 `cp38-win_amd64` wheel（PyQt5 5.15.11 / PyQt5-Qt5 5.15.2 / PyQt5-sip / ctranslate2 3.24.0 / sentencepiece / numpy / requests / markdown / urllib3 / idna / certifi / charset_normalizer / PyYAML / setuptools）、`vc_redist.x64.exe`。脚本里有 `GHAS_WIN_CACHE` / `GHAS_WIN_STAGE` 两个环境变量可以改缓存和输出目录。


## 使用提示

**额度**：不填 Token 时匿名 60 次/小时。内置目录让浏览几乎不花额度，但详情页、版本、README 都要发请求——所以默认走中转线路（5000 次/小时池子）。

**模型多大**：601 MB，存在 `~/.github-appstore/models/`，删掉随时可重下。不想要就切「词表翻译（降级）」——零依赖、不下载，只能应急。

**译文会不会重复算**：按内容哈希缓存在 `~/.github-appstore/cache/`，同一段文字第二次是瞬间出。

**上架不会上传**：只写本地 `~/.github-appstore/published.json`，不向 GitHub 或任何服务器提交。想真发安装包，请在自己仓库建 Release 上传产物。

**安全**：安装包全部来自第三方仓库的 Release，本程序**只下载、不自动运行、不做安全校验**，下载前弹窗确认来源。

**Win7 上跑**：直接装安装包就行，里面自带 Python 3.8.10（最后一个支持 Win7 的 CPython）和 PyQt5 5.15.11，需要 Win7 **SP1**，组件页记得保留「MSVC 运行库」那一项（Win7 一般不自带，缺了 Qt5 界面起不来）。想从源码跑的话是 `Python 3.8 + pip install "PyQt5==5.15.11"`（更新的 5.15.x 已不带 cp38 轮子）。Win7 上圆角与动画会退化成直角，属 Qt5 平台插件行为；601 MB 模型在 2 核老机器上首次翻译可能要 30 秒，之后 1～3 秒。

**安装包在什么环境验证过**：便携目录组装、自检脚本、NSIS 编译都在 Linux 上完成并逐项检查（文件齐全性、`_pth`、Qt5 插件路径、自检实际输出），但**没有在真实 Windows 机器上双击装过**——这台云主机是 Linux，也没有 wine。所以装上后如果哪里不对，请先跑 `runtime\python.exe app\win_selfcheck.py`，把 `app\selfcheck.log` 发我。


## 常见问题

**`No module named 'PyQt5'`**：`pip install PyQt5`，或 `pip install -r requirements.txt`。

**点了翻译一直转圈**：首次调用要把 601 MB 模型读进内存，冷启动 10～20 秒正常；之后同进程内每句 1～3 秒。没下模型时会退回词表并在界面注明。

**要填 GitHub Token 吗**：不用。默认走免 Token 的镜像线路，只有把线路切成 `direct` 又撞上匿名限流时才需要。

**和 PySide6 版能共存吗**：能，两个目录独立，数据都在 `~/.github-appstore/` 下共享（设置、下载、模型、缓存通用），先开哪个都行。但两个进程同时写同一份设置会互相覆盖，正常单开没问题。

## v1.2.3（与主版同步）

- 空弹窗修复、启动不再弹模型框、手动上传上架 + 公共目录仓库同步、版本列表 30 个 + 加载更多、reST 概览、16 国语言、10 条线路、目录 1500+、卡片简介翻译、换肤过渡遮罩 —— 全部与主版一致。
- 迁移脚本一条命令同步（`python tools/sync_from_pyside6.py`），UI 不会和主版分叉。

## v1.2.2（与主版同步）

- 检查更新（启动静默 + 设置页手动、加速线路下载）、下载确认窗透明修复、下载多线路回退、README/头像图片直出、广告 10 条每天换、搜索防抖 150 ms + 结果缓存、发布页只填仓库地址即可上架 —— 全部与主版一致。
- Win7 版安装包 62.8 MB；`msvcp140` / `vcruntime140` 仍同时内置在 `runtime\` 与 `PyQt5\Qt5\bin\`，不需要装 VC++ 运行库。

## v1.2.1（与主版同步）

- 发现页图片轮播、搜索本地优先 + 卡片池、Win10 上也不卡的输入过滤，全部与主版一致（一条 sync 命令同步）。
- 安装包检测到系统缺 `ucrtbase.dll`（老 Win7）时静默装一次 VC++ 运行库；`msvcp140` 系列同时放在 `runtime\` 与 `PyQt5\Qt5\bin\`，Qt5 启动不再依赖系统装过运行库。
