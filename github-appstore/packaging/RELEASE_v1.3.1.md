## v1.3.1：修安装脚本把文件铺错目录（这次是真的装不进 app\ 和 runtime\）

### 我的错，说明白

从 1.2.31 起，安装脚本里少了一句 `SetOutPath`。NSIS 的 `File /r` 会把文件铺到「当前输出目录」，而那个目录一直是 `$INSTDIR` 本身，于是：

- `runtime\` 里的 Python（`python38.dll`、`Lib\`、`*.pyd`、`concrt140.dll`…）被直接倒进了安装目录根下；
- `app\` 里的 `run.py`、`ghas\`、`assets\` 也一样躺在根下；
- 文件夹 `app\` 和 `runtime\` 压根没被创建。

所以启动器提示「找不到 app\run.py」、双击没反应、自检 `error`、桌面图标是白纸——全部同一个原因。你截图里那一屏 `Lib / asyncio.pyd / _socket.pyd / concrt140.dll` 直接躺在安装目录根下，就是这个 bug 的现场。

### 改了什么

- `runtime\`、`app\`、`updater\` 三处都补上 `SetOutPath`，铺完再切回 `$INSTDIR` 放 `update.exe` 与启动器；
- 新增**铺错位置自愈**：安装开始时如果发现根目录有 `python38.dll` / `python312.dll`（只有铺错才会出现），先清掉根下的 `Lib\`、`ghas\`、`assets\`、`*.pyd`、`*.dll`、`*.py`，再按正确结构铺一遍。所以你不用手动删目录，直接装 1.3.1 就能从坏状态恢复。

### 装完应该长这样

`%LOCALAPPDATA%\Programs\GitHub App Store\` 下：

```
app\           （run.py、ghas\、assets\）
runtime\       （python.exe、pythonw.exe、python38.dll、Lib\…）
updater\       （main.pyw）
GitHubAppStore.exe   启动器（快捷方式指向它）
update.exe           更新器
uninstall.exe
```

看到这三个文件夹就说明对了；以前装坏的版本根目录下散着一堆 `.pyd/.dll`，那是错的。

### 版本号

`1.3.1 > 1.3.0`。
