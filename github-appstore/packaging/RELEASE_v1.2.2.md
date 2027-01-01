# GitHub App Store v1.2.2

把 GitHub 当应用商店逛：1007 个应用离线目录、直达官方 Release、内置离线翻译、双主题、断点续传。

## 这版做了什么

### 新增「检查更新」
启动约 7 秒后后台静默比对 GitHub Release（设置 → 下载 → 「启动时检查更新」可关），设置 → 关于 → 「检查更新」也能手动查。有新版本时弹窗给出新版本号、体积与更新说明；点「用加速链接下载」按 直连 / gh-proxy / ghproxy.net / ghfast / moeyy 的顺序自动挑能通的线路，支持断点续传。

### 修「下载确认窗口是透明的」
对话框指的是一个无边框 + 透明底的 `QFrame#dialogCard`，但全局 QSS 里没有任何卡片背景规则，于是整窗透明。现在补上 `QFrame#dialogCard`（surface 底 + 描边 + 14px 圆角）、`QLabel#dialogTitle`、`QLabel#dialogText`，深浅色都正常。

### 修「开源 app 下不了」
下载器从「单一直连」改成多线路回退：每条候选线路独立重试、支持 Range 续传、校验 416/4xx/空内容/长度不匹配，全部失败才报错并汇总最近三条原因。同时修掉了镜像前缀拼接产生 `.../https://api.github.com/https://...` 这类坏地址的问题。

### 修「图片无法加载」
- README 图片开关默认改为开启（此前默认关闭，正文被替换成「[图片]」）
- 正文控件换成 `NetTextBrowser`：拦到 http(s) 图片先给 1×1 占位，后台线程抓回后 `addResource` 就地替换
- 头像加 `github.com/u/<id>.png` 兜底，镜像线路不通时仍能出图

### 广告位 4 条 → 10 条，每天不一样
按日期取随机种子，从 20 条文案池抽 6 条 + 4 条真图组成当天 10 条；跨天自动换批不用重启。缩放在图片就绪时算一次并缓存，翻页不再每帧重算。

### 搜索更快
防抖 220 ms → 150 ms；目录检索改成单次 haystack 子串匹配 + 结果缓存（最多 24 条），同词重复输入不重算、不重建卡片。

### 发布页支持手动上新
只填 `owner/repo`，回车即校验并上架；网络不通时可点「离线直接上架」；上架后目录立刻刷新，马上能被搜到。

## 下载

| 版本 | 适用系统 | 文件 | 体积 |
|---|---|---|---|
| 主版 | Windows 10 / 11 | `GitHubAppStore_v1.2.2_Setup.exe` | 60.2 MB |
| Win7 版 | Windows 7 / 8 / 8.1 / 10 / 11 | `GitHubAppStore_v1.2.2_Setup_for_Win7.exe` | 62.8 MB |
| 源码 | — | `GitHubAppStore_v1.2.2_source.zip` | 5.6 MB |

安装包内置 Python 运行时与 Qt，不需要另装 Python，不需要管理员权限（装到 `%LOCALAPPDATA%\Programs\GitHub App Store`），也不需要装 VC++ 运行库（`msvcp140` 系列已内置）。翻译模型不随包分发，首次点「译成中文」时按需下载（lite 79 MB / standard 601 MB）。

> 主版内置 Qt 6，双击即在 Windows 7 / 8 上无反应；这类系统请下 for_Win7 包。
