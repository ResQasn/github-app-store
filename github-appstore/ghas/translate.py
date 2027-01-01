"""翻译：把英文简介 / README 翻成中文。

五个后端（按设置里的「翻译服务」切换）：

  nmt      —— 内置神经翻译模型（默认）。NLLB-200 distilled 600M 的 CTranslate2 int8 版本，
              在本地 CPU 上做真正的编码器-解码器推理，不联网、不需要任何 Key、不占 GitHub 额度。
              首次使用前下载一次模型（约 600 MB），见 ghas/nmt.py。
  offline  —— 纯本地词表引擎（降级用）。只把常见技术术语换成中文、句子结构保持原样，
              秒出结果但没有真正的语法重组，适合「先看懂这项目是干嘛的」。
  github   —— GitHub Models（https://models.github.ai/inference），免费、OpenAI 兼容，
              直接用你已经在设置里填的 GitHub Token 认证，不需要另外申请 Key。
              注意：Token 需要 models:read 权限（经典 token 默认就有；细粒度 token 要勾上）。
  openai   —— 任意 OpenAI 兼容接口（DeepSeek / 智谱 BigModel / Kimi / 本地 Ollama），质量最好。
  mymemory —— 免费公共接口，无需配置，有每日额度。

翻译结果按 文本 + 后端 哈希缓存到 ~/.github-appstore/cache/translate.json。

命令行也能直接用（不需要启动 GUI）：

    python -m ghas.translate "A modern video player for macOS."
    python -m ghas.translate --file README.md --out 中文.md
    python -m ghas.translate --provider offline --text "Self-hosted, cross-platform file transfer."
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import threading
from pathlib import Path

import requests

try:  # 正常作为包的一部分运行
    from .config import _atomic_write, home_dir
    from .constants import USER_AGENT
    from . import nmt as nmt_engine
except ImportError:  # 单独把这个文件拿走也能用（python translate.py "..."）

    def home_dir() -> Path:
        base = os.environ.get("GHAS_HOME")
        return Path(base) if base else Path.home() / ".github-appstore"

    def _atomic_write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    USER_AGENT = "github-appstore/1.0"

    try:  # 单文件模式下同目录的 nmt.py
        import nmt as nmt_engine  # type: ignore[no-redef]
    except ImportError:
        nmt_engine = None  # type: ignore[assignment]

MAX_CHUNK = 1800
MAX_TOTAL = 8000

PROVIDERS = ("nmt", "offline", "github", "openai", "mymemory", "off")

GITHUB_MODELS_URL = os.environ.get(
    "GHAS_MODELS_URL", "https://models.github.ai/inference/chat/completions"
)
GITHUB_MODELS_MODEL = os.environ.get("GHAS_MODELS_MODEL", "openai/gpt-4o-mini")
GITHUB_API_VERSION = "2026-03-10"

SYSTEM_PROMPT = (
    "你是技术文档翻译器。把用户给出的内容翻译成简体中文。要求："
    "1) 保留 Markdown 结构、列表、表格、代码块原样不动；"
    "2) 命令、代码、URL、文件路径、仓库名（owner/repo）、版本号、许可证名不翻译；"
    "3) 术语用国内开发者通用译法（release=发布版，issue=议题，fork=派生，"
    "pull request=拉取请求，build=构建，self-hosted=自托管）；"
    "4) 只输出译文正文，不要任何解释、不要加标题。"
)


class TranslateError(Exception):
    pass


def _digest(text: str, salt: str) -> str:
    return hashlib.sha1(f"{salt}|{text}".encode("utf-8")).hexdigest()


def chunk_text(text: str, limit: int = MAX_CHUNK) -> list[str]:
    """按空行切块，聚合成不超过 limit 的片段（尽量不把一个段落劈开）。"""
    blocks = re.split(r"(\n\s*\n)", text)
    chunks: list[str] = []
    buf = ""
    for block in blocks:
        if len(buf) + len(block) > limit and buf.strip():
            chunks.append(buf)
            buf = block
        else:
            buf += block
    if buf.strip():
        chunks.append(buf)
    # 单块超长时硬切
    out: list[str] = []
    for chunk in chunks:
        while len(chunk) > limit:
            cut = chunk.rfind("\n", 0, limit)
            cut = cut if cut > limit * 0.5 else limit
            out.append(chunk[:cut])
            chunk = chunk[cut:]
        if chunk.strip():
            out.append(chunk)
    return out


# ---------------------------------------------------------------------------
# 离线词表：术语按长度从长到短替换，长词优先，避免 "pull request" 被拆成两半
# ---------------------------------------------------------------------------

GLOSSARY: list[tuple[str, str]] = [
    # 项目与发布
    ("pull request", "拉取请求"), ("pull requests", "拉取请求"),
    ("release notes", "发布说明"), ("release note", "发布说明"),
    ("release candidate", "候选发布版"), ("pre-release", "预发布"),
    ("nightly build", "每日构建"), ("stable release", "稳定版"),
    ("changelog", "更新日志"), ("change log", "更新日志"),
    ("contributing guide", "贡献指南"), ("contributors", "贡献者"),
    ("contributing", "参与贡献"), ("maintainers", "维护者"),
    ("source code", "源代码"), ("open source", "开源"), ("open-source", "开源"),
    ("self-hosted", "自托管"), ("self hosted", "自托管"),
    ("cross-platform", "跨平台"), ("cross platform", "跨平台"),
    ("command line", "命令行"), ("command-line", "命令行"),
    ("user interface", "用户界面"), ("graphical user interface", "图形界面"),
    ("license", "许可证"), ("licenses", "许可证"),
    ("repository", "仓库"), ("repositories", "仓库"),
    ("issue", "议题"), ("issues", "议题"), ("bug report", "缺陷报告"),
    ("feature request", "功能建议"), ("discussion", "讨论"),
    ("dependency", "依赖"), ("dependencies", "依赖"),
    ("extension", "扩展"), ("extensions", "扩展"),
    ("plugin", "插件"), ("plugins", "插件"),
    ("backend", "后端"), ("frontend", "前端"), ("front-end", "前端"),
    ("database", "数据库"), ("server", "服务器"), ("client", "客户端"),
    ("middleware", "中间件"), ("framework", "框架"), ("library", "库"),
    ("runtime", "运行时"), ("compiler", "编译器"), ("binary", "二进制文件"),
    # 使用场景
    ("file transfer", "文件传输"), ("file sharing", "文件共享"),
    ("file manager", "文件管理器"), ("file explorer", "文件资源管理器"),
    ("video player", "视频播放器"), ("media player", "媒体播放器"),
    ("music player", "音乐播放器"), ("audio player", "音频播放器"),
    ("image viewer", "图片查看器"), ("text editor", "文本编辑器"),
    ("code editor", "代码编辑器"), ("markdown editor", "Markdown 编辑器"),
    ("note taking", "笔记"), ("note-taking", "笔记"),
    ("screenshot", "截图"), ("clipboard", "剪贴板"),
    ("download manager", "下载管理器"), ("package manager", "包管理器"),
    ("password manager", "密码管理器"), ("terminal emulator", "终端模拟器"),
    ("remote desktop", "远程桌面"), ("screen recording", "屏幕录制"),
    ("live streaming", "直播"), ("screen sharing", "屏幕共享"),
    ("wallpaper", "壁纸"), ("launcher", "启动器"),
    ("dark mode", "深色模式"), ("light mode", "浅色模式"),
    ("dark theme", "深色主题"), ("light theme", "浅色主题"),
    ("keyboard shortcut", "快捷键"), ("keyboard shortcuts", "快捷键"),
    # 功能与动作
    ("cross-platform alternative to", "跨平台替代方案，可替代"),
    ("cross-platform alternative", "跨平台替代方案"),
    ("alternative to", "替代方案，可替代"),
    ("local network", "局域网"), ("local", "本地"),
    ("built with", "使用"), ("written in", "使用"),
    ("powered by", "由…驱动"), ("based on", "基于"),
    ("works with", "支持"), ("compatible with", "兼容"),
    ("out of the box", "开箱即用"), ("plug and play", "即插即用"),
    ("getting started", "快速开始"), ("quick start", "快速开始"),
    ("installation", "安装"), ("install", "安装"), ("uninstall", "卸载"),
    ("download", "下载"), ("downloads", "下载"),
    ("build", "构建"), ("builds", "构建"), ("compile", "编译"),
    ("configure", "配置"), ("configuration", "配置"),
    ("settings", "设置"), ("preferences", "偏好设置"),
    ("search", "搜索"), ("filter", "筛选"), ("sort", "排序"),
    ("preview", "预览"), ("export", "导出"), ("import", "导入"),
    ("backup", "备份"), ("restore", "恢复"), ("migrate", "迁移"),
    ("encrypt", "加密"), ("encrypted", "加密"), ("encryption", "加密"),
    ("end-to-end", "端到端"), ("authentication", "认证"),
    ("authorization", "授权"), ("permission", "权限"), ("permissions", "权限"),
    ("token", "令牌"), ("cache", "缓存"), ("caching", "缓存"),
    ("proxy", "代理"), ("tunnel", "隧道"), ("firewall", "防火墙"),
    ("bandwidth", "带宽"), ("latency", "延迟"), ("throughput", "吞吐"),
    ("performance", "性能"), ("lightweight", "轻量"), ("light-weight", "轻量"),
    ("blazing fast", "极快"), ("fast", "快速"), ("simple", "简单"),
    ("minimal", "极简"), ("portable", "便携"), ("modern", "现代"),
    ("beautiful", "美观"), ("elegant", "优雅"), ("powerful", "强大"),
    ("flexible", "灵活"), ("extensible", "可扩展"), ("customizable", "可定制"),
    ("private", "私密"), ("secure", "安全"), ("privacy", "隐私"),
    ("security", "安全"), ("free", "免费"), ("paid", "付费"),
    ("community", "社区"), ("documentation", "文档"), ("docs", "文档"),
    ("tutorial", "教程"), ("guide", "指南"), ("example", "示例"),
    ("examples", "示例"), ("demo", "演示"), ("usage", "用法"),
    ("features", "功能特性"), ("feature", "功能"), ("support", "支持"),
    ("supported", "支持"), ("platform", "平台"), ("platforms", "平台"),
    ("windows", "Windows"), ("win", "Windows"), ("macos", "macOS"), ("linux", "Linux"),
    ("android", "Android"), ("ios", "iOS"), ("browser", "浏览器"),
    ("server-side", "服务端"), ("client-side", "客户端"),
    ("real-time", "实时"), ("realtime", "实时"), ("offline", "离线"),
    ("online", "在线"), ("local network", "局域网"), ("lan", "局域网"),
    ("cloud", "云"), ("sync", "同步"), ("synchronization", "同步"),
    ("backup and restore", "备份与恢复"), ("batch", "批量"),
    ("drag and drop", "拖拽"), ("drag-and-drop", "拖拽"),
    ("hotkey", "热键"), ("tray", "托盘"), ("notification", "通知"),
    ("theme", "主题"), ("themes", "主题"), ("layout", "布局"),
    ("animation", "动画"), ("font", "字体"), ("icon", "图标"),
    ("version", "版本"), ("update", "更新"), ("upgrade", "升级"),
    ("debug", "调试"), ("log", "日志"), ("logs", "日志"),
    ("error", "错误"), ("warning", "警告"), ("crash", "崩溃"),
    ("test", "测试"), ("tests", "测试"), ("benchmark", "基准测试"),
    ("api", "接口"), ("sdk", "SDK"), ("cli", "命令行工具"),
    ("json", "JSON"), ("http", "HTTP"), ("https", "HTTPS"),
    ("tcp", "TCP"), ("udp", "UDP"), ("ssh", "SSH"),
    ("git", "Git"), ("github", "GitHub"), ("docker", "Docker"),
    ("kubernetes", "Kubernetes"), ("npm", "npm"), ("python", "Python"),
    ("rust", "Rust"), ("golang", "Go"), ("javascript", "JavaScript"),
    ("typescript", "TypeScript"), ("node.js", "Node.js"), ("react", "React"),
    ("vue", "Vue"), ("electron", "Electron"), ("tauri", "Tauri"),
    ("qt", "Qt"), ("gtk", "GTK"), ("pyside", "PySide"),
    # 常用短词（放最后，避免抢长词）
    ("file", "文件"), ("files", "文件"), ("folder", "文件夹"),
    ("image", "图片"), ("images", "图片"), ("video", "视频"),
    ("audio", "音频"), ("music", "音乐"), ("photo", "照片"),
    ("text", "文本"), ("note", "笔记"), ("notes", "笔记"),
    ("window", "窗口"), ("windows", "窗口"), ("tab", "标签页"),
    ("button", "按钮"), ("menu", "菜单"), ("list", "列表"),
    ("page", "页面"), ("panel", "面板"), ("dialog", "对话框"),
    ("user", "用户"), ("users", "用户"), ("account", "账号"),
    ("device", "设备"), ("devices", "设备"), ("network", "网络"),
    ("speed", "速度"), ("size", "大小"), ("memory", "内存"),
    ("storage", "存储"), ("disk", "磁盘"), ("process", "进程"),
    ("thread", "线程"), ("queue", "队列"), ("task", "任务"),
    ("and", "和"), ("or", "或"), ("with", "与"), ("without", "无需"),
    ("without needing", "无需"), ("no account required", "无需账号"),
    ("no account needed", "无需账号"), ("no registration required", "无需注册"),
    ("for", "用于"), ("to", "去"),
    ("will", "将"), ("would", "将"), ("should", "应该"), ("could", "可以"),
    ("might", "可能"), ("must", "必须"), ("may", "可能"), ("can", "可以"),
    ("scan", "扫描"), ("scans", "扫描"),
    ("using", "使用"), ("uses", "使用"), ("used", "使用"),
    ("clone", "克隆"), ("cloned", "克隆"), ("to-do", "待办"), ("todo", "待办"), ("notebook", "笔记本"),
    ("notebooks", "笔记本"), ("organized", "整理"), ("organised", "整理"),
    ("aim", "旨在"), ("aims", "旨在"), ("aims to", "旨在"),
    ("from", "从"), ("as", "作为"), ("a large number of", "大量"),
    ("large number of", "大量"), ("large", "大量"), ("number", "数量"),
    ("administrator", "管理员"), ("readme", "README"), ("docs", "文档"),
    ("how it works", "工作原理"), ("about", "关于"), ("translation", "翻译"),
    ("troubleshooting", "疑难排查"), ("hierarchy", "层级"), ("interface", "界面"),
    ("communication", "通信"), ("messaging", "通信"), ("external", "外部"),
    ("solution", "方案"), ("unlike", "不同于"), ("making", "使得"),
    ("status", "状态"), ("packaging", "打包"), ("badge", "徽章"),
    ("doesn't", "不"), ("don't", "不"), ("isn't", "不是"), ("can't", "无法"),
    ("won't", "不会"), ("didn't", "没有"), ("it's", "它是"), ("you'll", "你将"),
    ("supported by", "由"), ("powered", "驱动"), ("third-party", "第三方"),
    ("third party", "第三方"), ("usage", "用法"), ("license", "许可证"), ("scan for", "扫描"), ("look for", "寻找"),
    ("run", "运行"), ("visit", "访问"), ("then", "然后"), ("see", "见"),
    ("read", "阅读"), ("check", "查看"), ("click", "点击"), ("open", "打开"),
    ("close", "关闭"), ("save", "保存"), ("load", "加载"), ("start", "启动"),
    ("stop", "停止"), ("enable", "启用"), ("disable", "禁用"), ("allow", "允许"),
    ("require", "需要"), ("available", "可用"), ("include", "包含"),
    ("provide", "提供"), ("offer", "提供"), ("help", "帮助"), ("use", "使用"),
    ("works", "可用"), ("work", "工作"), ("handle", "处理"), ("manage", "管理"),
    ("share", "共享"), ("transfer", "传输"), ("send", "发送"), ("receive", "接收"),
    ("upload", "上传"), ("delete", "删除"), ("remove", "移除"), ("create", "创建"),
    ("edit", "编辑"), ("view", "查看"), ("select", "选择"), ("change", "修改"),
    ("data", "数据"), ("format", "格式"), ("content", "内容"),
    ("project", "项目"), ("projects", "项目"), ("tool", "工具"),
    ("tools", "工具"), ("app", "应用"), ("apps", "应用"),
    ("application", "应用"), ("software", "软件"), ("desktop", "桌面"),
    # 介词与连接（先长后短，短语在上）
    ("instead of", "而不是"), ("in order to", "以便"), ("as well as", "以及"),
    ("such as", "例如"), ("a lot of", "许多"), ("lots of", "许多"),
    ("more than", "超过"), ("less than", "少于"), ("up to", "最多"),
    ("according to", "根据"), ("due to", "由于"), ("thanks to", "得益于"),
    ("because of", "因为"), ("in addition", "此外"), ("for example", "例如"),
    ("at the same time", "同时"), ("as soon as", "一旦"), ("make sure", "确保"),
    ("you can", "你可以"), ("you need", "你需要"), ("you want", "你想要"),
    ("it is", "它是"), ("there is", "有"), ("there are", "有"),
    ("is not", "不是"), ("are not", "不是"), ("does not", "不会"),
    ("do not", "不要"), ("can not", "无法"), ("cannot", "无法"),
    ("no need", "无需"), ("no account", "无需账号"), ("no registration", "无需注册"),
    ("no internet", "无需联网"), ("no internet connection", "无需联网"),
    # 形容词与副词
    ("high-performance", "高性能"), ("high performance", "高性能"),
    ("user-friendly", "易用"), ("easy to use", "易于使用"),
    ("easy to", "易于"), ("hard to", "难以"), ("ready to", "准备好"),
    ("all-in-one", "一体化"), ("one-click", "一键"), ("one click", "一键"),
    ("multi-platform", "多平台"), ("multi-language", "多语言"),
    ("multi-threaded", "多线程"), ("multi-thread", "多线程"),
    ("free and open", "免费开源"),
    ("completely", "完全"), ("entirely", "完全"), ("totally", "完全"),
    ("quickly", "快速"), ("easily", "轻松"), ("simply", "只需"),
    ("directly", "直接"), ("automatically", "自动"), ("manually", "手动"),
    ("actually", "实际上"), ("usually", "通常"), ("often", "经常"),
    ("always", "始终"), ("never", "从不"), ("still", "仍然"),
    ("only", "只"), ("also", "也"), ("even", "甚至"), ("just", "只需"),
    ("very", "非常"), ("more", "更多"), ("most", "多数"), ("less", "更少"),
    ("all", "全部"), ("any", "任何"), ("every", "每个"), ("each", "每个"),
    ("both", "两者"), ("some", "一些"), ("other", "其他"),
    ("another", "另一个"), ("same", "相同"), ("different", "不同"),
    ("multiple", "多个"), ("single", "单个"), ("whole", "整个"),
    ("new", "新的"), ("old", "旧的"), ("latest", "最新"), ("current", "当前"),
    ("previous", "上一个"), ("next", "下一个"), ("first", "第一个"),
    ("last", "最后一个"), ("default", "默认"), ("custom", "自定义"),
    ("optional", "可选"), ("required", "必需"), ("recommended", "推荐"),
    ("stable", "稳定"), ("experimental", "实验性"), ("beta", "测试版"),
    ("deprecated", "已弃用"), ("legacy", "旧版"), ("broken", "损坏"),
    ("native", "原生"), ("pure", "纯"), ("tiny", "极小"), ("small", "小"),
    ("large", "大"), ("huge", "巨大"), ("full", "完整"), ("partial", "部分"),
    ("advanced", "高级"), ("basic", "基础"), ("simple and", "简单且"),
    ("instant", "即时"), ("smooth", "流畅"), ("clean", "清爽"),
    ("without ads", "无广告"), ("ad-free", "无广告"), ("no ads", "无广告"),
    ("free of charge", "免费"), ("open and free", "开源免费"),
    # 动词（常见形态一并收录，避免词形变化漏掉）
    ("allows you to", "让你可以"), ("allow you to", "让你可以"),
    ("lets you", "让你"), ("let you", "让你"), ("enables you to", "让你可以"),
    ("helps you", "帮你"), ("help you", "帮你"),
    ("makes it easy to", "让…变得简单"), ("make it easy", "让…更容易"),
    ("comes with", "自带"), ("ships with", "自带"), ("bundled with", "自带"),
    ("designed for", "面向"), ("designed to", "旨在"),
    ("intended for", "面向"), ("aimed at", "面向"),
    ("focuses on", "专注于"), ("focus on", "专注于"),
    ("depends on", "依赖"), ("rely on", "依赖"), ("relies on", "依赖"),
    ("based on", "基于"), ("built on", "基于"), ("build on", "基于"),
    ("integrated with", "集成"), ("integrate", "集成"),
    ("compatible", "兼容"), ("works on", "可用于"),
    ("available for", "可用于"), ("available on", "可在"),
    ("requires", "需要"), ("requiring", "需要"), ("need", "需要"),
    ("install", "安装"), ("installed", "安装"), ("installing", "安装"),
    ("launch", "启动"), ("launched", "启动"), ("execute", "执行"),
    ("run on", "运行于"), ("running", "运行"), ("runs on", "运行于"),
    ("read", "读取"), ("write", "写入"), ("writes", "写入"),
    ("choose", "选择"), ("pick", "选择"), ("toggle", "切换"),
    ("switch", "切换"), ("resize", "调整大小"), ("zoom", "缩放"),
    ("rotate", "旋转"), ("crop", "裁剪"), ("merge", "合并"),
    ("split", "拆分"), ("extract", "提取"), ("convert", "转换"),
    ("record", "录制"), ("capture", "捕获"), ("stream", "串流"),
    ("pause", "暂停"), ("resume", "继续"), ("cancel", "取消"),
    ("retry", "重试"), ("refresh", "刷新"), ("reload", "重新加载"),
    ("copy", "复制"), ("paste", "粘贴"), ("undo", "撤销"), ("redo", "重做"),
    ("cut", "剪切"), ("rename", "重命名"), ("move", "移动"), ("hide", "隐藏"),
    ("attach", "附加"), ("mount", "挂载"), ("detect", "检测"),
    ("monitor", "监控"), ("track", "跟踪"), ("notify", "通知"),
    ("estimate", "估算"), ("calculate", "计算"), ("compare", "对比"),
    ("sort by", "按…排序"), ("group by", "按…分组"),
    ("look for", "寻找"), ("find", "查找"), ("filter by", "按…筛选"),
    ("supported formats", "支持格式"), ("file size", "文件大小"),
    # 领域补充
    ("src", "源码目录"), ("assets", "资源"), ("release", "发布版"),
    ("releases", "发布版"), ("artifact", "构建产物"), ("assets", "资源文件"),
    ("installer", "安装程序"), ("setup", "安装引导"), ("portable version", "便携版"),
    ("silent install", "静默安装"), ("auto update", "自动更新"),
    ("auto-update", "自动更新"), ("check for updates", "检查更新"),
    ("file transfer", "文件传输"), ("file sharing", "文件共享"),
    ("device discovery", "设备发现"), ("peer to peer", "点对点"),
    ("peer-to-peer", "点对点"), ("p2p", "点对点"),
    ("end-to-end encryption", "端到端加密"), ("two-factor", "双因素"),
    ("single sign-on", "单点登录"), ("active directory", "活动目录"),
    ("web browser", "浏览器"), ("web server", "Web 服务器"),
    ("rest api", "REST 接口"), ("api key", "API Key"), ("access token", "访问令牌"),
    ("environment variable", "环境变量"), ("config file", "配置文件"),
    ("docker image", "Docker 镜像"), ("docker compose", "Docker Compose"),
    ("linux distribution", "Linux 发行版"), ("package manager", "包管理器"),
    ("app store", "应用商店"), ("play store", "应用商店"),
    ("system tray", "系统托盘"), ("menu bar", "菜单栏"),
    ("context menu", "右键菜单"), ("right click", "右键"),
    ("double click", "双击"), ("single click", "单击"),
    ("sidebar", "侧栏"), ("toolbar", "工具栏"), ("status bar", "状态栏"),
    ("progress bar", "进度条"), ("scroll bar", "滚动条"),
    ("screen reader", "屏幕阅读器"), ("accessibility", "无障碍"),
    ("dark theme mode", "深色模式"), ("accent color", "强调色"),
    ("blur", "模糊"), ("transparent", "透明"), ("rounded", "圆角"),
    ("shadow", "阴影"), ("gradient", "渐变"), ("responsive", "自适应"),
    ("resolution", "分辨率"), ("frame rate", "帧率"), ("fps", "帧率"),
    ("bitrate", "码率"), ("codec", "编解码器"), ("subtitle", "字幕"),
    ("subtitles", "字幕"), ("playlist", "播放列表"), ("album", "专辑"),
    ("lyrics", "歌词"), ("cover art", "封面"), ("thumbnail", "缩略图"),
    ("metadata", "元数据"), ("tag", "标签"), ("tags", "标签"),
    ("bookmark", "书签"), ("bookmarks", "书签"), ("history", "历史记录"),
    ("session", "会话"), ("profile", "配置档"), ("workspace", "工作区"),
    ("dashboard", "面板"), ("widget", "小部件"), ("sidebar", "侧边栏"),
    ("overlay", "浮层"), ("popup", "弹窗"), ("tooltip", "提示气泡"),
    ("placeholder", "占位符"), ("highlight", "高亮"), ("syntax", "语法"),
    ("autocomplete", "自动补全"), ("refactor", "重构"), ("lint", "静态检查"),
    ("unit test", "单元测试"), ("integration test", "集成测试"),
    ("continuous integration", "持续集成"), ("ci/cd", "CI/CD"),
    ("workflow", "工作流"), ("pipeline", "流水线"), ("deploy", "部署"),
    ("deployment", "部署"), ("container", "容器"), ("image", "镜像"),
    ("reverse proxy", "反向代理"), ("load balancing", "负载均衡"),
    ("rate limit", "限流"), ("quota", "配额"), ("throttle", "限速"),
    ("retry", "重试"), ("timeout", "超时"), ("fallback", "回退"),
    ("resume", "断点续传"), ("breakpoint", "断点"), ("partial content", "分段内容"),
    ("http range", "HTTP Range"), ("chunk", "分块"), ("chunks", "分块"),
    ("checksum", "校验和"), ("hash", "哈希"), ("signature", "签名"),
    ("certificate", "证书"), ("tls", "TLS"), ("ssl", "SSL"),
    ("credential", "凭据"), ("credentials", "凭据"), ("secret", "密钥"),
    ("integration", "集成"), ("self-host", "自托管"), ("hosted", "托管"),
    ("instance", "实例"), ("deployment", "部署"), ("cluster", "集群"),
    ("node", "节点"), ("worker", "工作进程"), ("daemon", "守护进程"),
    ("service", "服务"), ("microservice", "微服务"), ("gateway", "网关"),
    ("endpoint", "端点"), ("payload", "请求体"), ("response", "响应"),
    ("request", "请求"), ("header", "请求头"), ("headers", "请求头"),
    ("query", "查询"), ("parameter", "参数"), ("argument", "实参"),
    ("flag", "开关参数"), ("option", "选项"), ("options", "选项"),
    # ---- 高频虚词与代词（英文语法残留的重灾区）
    ("this project", "本项目"), ("this app", "本应用"), ("this tool", "本工具"),
    ("this", "这个"), ("these", "这些"), ("those", "那些"), ("it", "它"),
    ("its", "它的"), ("their", "它们的"), ("they", "它们"), ("them", "它们"),
    ("we", "我们"), ("our", "我们的"), ("your", "你的"), ("you", "你"),
    ("there", "那里"), ("here", "这里"), ("such", "这类"), ("own", "自己的"),
    # ---- 介词与连接
    ("over", "通过"), ("into", "到"), ("onto", "到"), ("via", "经由"),
    ("through", "通过"), ("across", "跨"), ("between", "之间"), ("among", "之中"),
    ("during", "期间"), ("before", "之前"), ("after", "之后"),
    ("while", "同时"), ("unless", "除非"), ("if", "如果"), ("when", "当"),
    ("so", "因此"), ("than", "比"), ("like", "像"), ("near", "附近"),
    ("around", "约"), ("again", "再次"), ("together", "一起"),
    ("instead", "改为"), ("already", "已经"), ("fully", "完全"),
    # ---- 名词补充
    ("internet", "互联网"), ("internet connection", "联网"),
    ("connection", "连接"), ("connections", "连接"), ("network connection", "网络连接"),
    ("message", "消息"), ("messages", "消息"), ("chat", "聊天"),
    ("nearby", "附近"), ("source code", "源代码"), ("source", "源代码"),
    ("open source software", "开源软件"), ("free and open source software", "免费开源软件"),
    ("software", "软件"), ("program", "程序"), ("programs", "程序"),
    ("step", "步骤"), ("steps", "步骤"), ("instruction", "说明"),
    ("instructions", "说明"), ("requirement", "要求"), ("requirements", "要求"),
    ("preference", "偏好"), ("option", "选项"), ("input", "输入"),
    ("output", "输出"), ("result", "结果"), ("results", "结果"),
    ("badge", "徽章"), ("logo", "标志"), ("color", "颜色"), ("colour", "颜色"),
    ("quality", "质量"), ("limit", "限制"), ("port", "端口"), ("host", "主机"),
    ("url", "链接"), ("link", "链接"), ("links", "链接"), ("path", "路径"),
    ("directory", "目录"), ("module", "模块"), ("package", "软件包"),
    ("branch", "分支"), ("commit", "提交"), ("pull request", "拉取请求"),
    ("star", "Star"), ("fork", "派生"), ("watch", "关注"),
    ("copyright", "版权"), ("trademark", "商标"), ("donation", "捐赠"),
    ("sponsor", "赞助"), ("roadmap", "路线图"), ("faq", "常见问题"),
    ("changelog", "更新日志"), ("screenshot", "截图"), ("demo", "演示"),
    ("support", "支持"), ("community", "社区"), ("bug", "缺陷"),
    ("fix", "修复"), ("patch", "补丁"), ("improvement", "改进"),
    ("coverage", "覆盖率"), ("mock", "模拟"), ("sample", "示例"),
    ("template", "模板"), ("preset", "预设"), ("profile", "配置文件"),
    ("account", "账号"), ("registration", "注册"), ("login", "登录"),
    ("password", "密码"), ("username", "用户名"), ("user", "用户"),
    ("admin", "管理员"), ("permission", "权限"), ("role", "角色"),
    ("workspace", "工作区"), ("project", "项目"), ("repository", "仓库"),
    ("issue", "议题"), ("discussion", "讨论"), ("wiki", "维基"),
    # ---- 动词补充
    ("follow", "按照"), ("follows", "遵循"), ("choose", "选择"),
    ("need", "需要"), ("needs", "需要"), ("required", "必需"),
    ("provide", "提供"), ("provides", "提供"), ("offering", "提供"),
    ("contain", "包含"), ("contains", "包含"), ("come with", "自带"),
    ("ship", "附带"), ("bundle", "打包"), ("bundle with", "自带"),
    ("decrypt", "解密"), ("encode", "编码"), ("decode", "解码"),
    ("parse", "解析"), ("render", "渲染"), ("compress", "压缩"),
    ("decompress", "解压"), ("store", "存储"), ("fetch", "获取"),
    ("schedule", "计划"), ("trigger", "触发"), ("generate", "生成"),
    ("sign", "签名"), ("verify", "校验"), ("quit", "退出"), ("exit", "退出"),
    ("restart", "重启"), ("launch", "启动"), ("start", "启动"),
    ("stop", "停止"), ("pause", "暂停"), ("resume", "继续"),
    ("scroll", "滚动"), ("zoom", "缩放"), ("pin", "固定"),
    ("search for", "搜索"), ("look up", "查找"), ("open up", "打开"),
    ("get started", "开始使用"), ("set up", "设置"),
    ("keep", "保持"), ("ensure", "确保"), ("avoid", "避免"),
    ("reduce", "减少"), ("increase", "提高"), ("improve", "改进"),
    ("simplify", "简化"), ("speed up", "加速"), ("slow down", "降速"),
    # ---- 形容词与副词补充
    ("full-featured", "功能完整"), ("feature-rich", "功能丰富"),
    ("well-designed", "设计良好"), ("well-tested", "经过充分测试"),
    ("reliable", "可靠"), ("robust", "健壮"), ("efficient", "高效"),
    ("modular", "模块化"), ("independent", "独立"), ("intuitive", "直观"),
    ("friendly", "友好"), ("easy", "简单"), ("nice", "不错"),
    ("great", "出色"), ("better", "更好"), ("best", "最佳"),
    ("free", "免费"), ("unlimited", "不限量"), ("private", "隐私"),
    ("secure", "安全"), ("securely", "安全地"), ("safe", "安全"),
    ("encrypted", "加密"), ("anonymous", "匿名"),
    ("automatic", "自动"), ("automatically", "自动"), ("instant", "即时"),
    ("designed for", "面向"), ("designed to", "旨在"),
    ("built for", "面向"), ("built on", "基于"), ("made with", "使用"),
    ("written in", "使用"), ("powered by", "由…驱动"),
]


# 长词优先；同一文本里按下标顺序替换，避免短词先吃掉长词的一部分
_GLOSSARY_SORTED = sorted(GLOSSARY, key=lambda kv: -len(kv[0]))


def _term_pattern(en: str) -> re.Pattern:
    body = re.escape(en)
    suffix = "" if en.endswith("s") else "(?:s|es|ed|ing)?"
    return re.compile(rf"(?<![A-Za-z0-9\-]){body}{suffix}(?![A-Za-z0-9\-])", re.IGNORECASE)


_TERM_RE = [(_term_pattern(en), zh) for en, zh in _GLOSSARY_SORTED]

_HTML_RE = re.compile(r"<[^>]{1,200}>")
_URL_RE = re.compile(r"https?://[^\s)>\]]+")
_CODE_SPAN_RE = re.compile(r"`[^`\n]{1,200}`")
_CMD_ARG = (
    r"(?!(?:the|a|an|to|and|or|is|are|of|for|with|in|on|it|this|that|you|we|"
    r"will|can|should|must|sure|it's)\b)[A-Za-z@][\w\-./:=@]*"
)
_CMD_RE = re.compile(
    rf"\b(?:npm|pnpm|yarn|npx|pip3?|python3?|git|docker|docker-compose|cargo|brew|"
    rf"apt-get|apt|dnf|pacman|snap|flatpak|cmake|meson|ninja|dotnet|node|"
    rf"java|gradle|mvn|rustup|scoop|choco|winget|sudo)\s+{_CMD_ARG}(?:\s+{_CMD_ARG}){{0,2}}"
)
_PATH_RE = re.compile(r"(?:[A-Za-z]:\\[^\s]+|/(?:usr|etc|opt|home|var|tmp|bin|lib)/[^\s]+)")
_MD_TARGET_RE = re.compile(r"\]\([^)\n]{0,400}\)")           # ](链接地址 "标题")
_MD_REF_RE = re.compile(r"^\[[^\]\n]{1,60}\]:\s*\S{1,400}.*$", re.M)  # [id]: url 引用定义
_FENCE_RE = re.compile(r"```.*?```", re.S)

# 句式模板：README 开头那几种说法占了大多数，先按结构拆，再逐段过词表。
# 顺序很重要——复合句（is a Y that lets you Z）必须排在简单句（is a Y）前面。
_SENTENCE_RULES: list[tuple[re.Pattern, str]] = [
    (
        re.compile(
            r"^(?P<x>.+?) (?:is|are) (?:a|an|the) (?P<y>.+?)[,]? (?:that|which|who) "
            r"(?:allows?|lets?|enables?) (?:you )?to (?P<z>.+)$",
            re.I,
        ),
        "{x} 是一个{y}，可以{z}",
    ),
    (
        re.compile(
            r"^(?P<x>.+?) (?:is|are) (?:a|an|the) (?P<y>.+?)[,]? (?:that|which|who) (?P<z>.+)$",
            re.I,
        ),
        "{x} 是一个{y}，它{z}",
    ),
    (
        re.compile(
            r"^(?P<x>.+?) (?:is|are) (?:a|an) (?P<y>.+?) "
            r"(?:designed|built|made|created|optimized) (?:for|to) (?P<z>.+)$",
            re.I,
        ),
        "{x} 是为{z}设计的{y}",
    ),
    (
        re.compile(
            r"^(?P<x>.+?) (?:provides?|offers?|includes?) (?:a|an) (?P<y>.+?)[,]? "
            r"(?:that|which) (?:supports?|allows?|lets?|enables?|handles?) (?P<z>.+)$",
            re.I,
        ),
        "{x} 提供一个{y}，支持{z}",
    ),
    (
        re.compile(r"^(?P<x>.+?) (?:is|are) (?:a|an) (?P<y>.+?) (?:for|to) (?P<z>.+)$", re.I),
        "{x} 是一个用于{z}的{y}",
    ),
    (
        re.compile(
            r"^(?P<x>.+?) (?:is|are) (?:built|written|made|implemented) (?:with|in|using) (?P<y>.+)$",
            re.I,
        ),
        "{x} 使用{y}构建",
    ),
    (
        re.compile(r"^(?P<x>.+?) (?:allows?|lets?|enables?) (?:you )?to (?P<z>.+)$", re.I),
        "{x} 可以{z}",
    ),
    (
        re.compile(r"^(?P<x>.+?) (?:helps?|assists?) (?:you )?(?:to )?(?P<z>.+)$", re.I),
        "{x} 帮你{z}",
    ),
    (
        re.compile(r"^(?P<x>.+?) (?:supports?|provides?|offers?|includes?|features?) (?P<y>.+)$", re.I),
        "{x} 支持{y}",
    ),
    (
        re.compile(r"^(?P<x>.+?) (?:requires?|needs?) (?P<y>.+)$", re.I),
        "{x} 需要{y}",
    ),
    (
        re.compile(r"^(?P<x>.+?) (?:is|are) (?:a|an|the) (?P<y>.+)$", re.I),
        "{x} 是一个{y}",
    ),
    (re.compile(r"^(?:you can|you may) (?P<z>.+)$", re.I), "你可以{z}"),
    (re.compile(r"^(?:a|an) (?P<what>.+?) for (?P<who>.+)$", re.I), "适用于{who}的{what}"),
    (re.compile(r"^(?:this is|it is|this project is) (?:a|an) (?P<what>.+)$", re.I), "这是一个{what}"),
]

# 句子切分：只在 ". " 后面跟大写字母处断开，避免切开 1.2.3、e.g.、Node.js
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u4e00-\u9fa5])")

_ARTICLE_RE = re.compile(r"(?<![A-Za-z'\-])(a|an|the)(?![A-Za-z'\-])", re.I)
_COPULA_RE = re.compile(r"(?<![A-Za-z'\-])(is|are|was|were|be|been|being)(?![A-Za-z'\-])", re.I)
_RELATIVE_RE = re.compile(r"(?<![A-Za-z'\-])(that|which|who|whom|whose)(?![A-Za-z'\-])", re.I)
_CONJ_RE = [
    (re.compile(r"(?<![A-Za-z'\-])(and)(?![A-Za-z'\-])", re.I), "和"),
    (re.compile(r"(?<![A-Za-z'\-])(or)(?![A-Za-z'\-])", re.I), "或"),
    (re.compile(r"(?<![A-Za-z'\-])(but|however)(?![A-Za-z'\-])", re.I), "但"),
    (re.compile(r"(?<![A-Za-z'\-])(of)(?![A-Za-z'\-])", re.I), "的"),
]
_CN = "\u4e00-\u9fa5"
_CN_EN_GAP = re.compile(rf"([{_CN}])([A-Za-z])")
_EN_CN_GAP = re.compile(rf"([A-Za-z0-9])([{_CN}])")
_CN_SPACE = re.compile(rf"(?<=[{_CN}，、；：。])\s+(?=[{_CN}])")
_GAP_FIX = re.compile(r"\s{2,}")
_EMPTY_PUNCT = re.compile(r"[，、]\s*([。！？，])")
_CN_COMMA_CLAUSE = re.compile(
    rf"(?<=[{_CN}])\s*,\s*(?=它|它们|他|她|其|这|那|你|我|我们|但|而|并|同时|因此|所以|如果|当|"
    rf"支持|提供|包含|允许|可以|无需|用于|需要|将|会|使用|使得|让|并|而|其中|因此|所以|从而|以便|然后|接着)"
)
_CN_COMMA = re.compile(rf"(?<=[{_CN}])\s*,\s*(?=[{_CN}])")
_CN_COMMA_EN = re.compile(rf"(?<=[{_CN}])\s*,\s*(?=[A-Za-z0-9])")
_CN_DOT = re.compile(rf"(?<=[{_CN}])\s*\.\s*")
_CN_COLON = re.compile(rf"(?<=[{_CN}])\s*:\s*")


def _polish(text: str) -> str:
    """把「术语已中文化但仍带英文语法」的文本收拾得能读。"""
    out = _ARTICLE_RE.sub(" ", text)
    out = _RELATIVE_RE.sub(" ", out)
    out = _COPULA_RE.sub(" ", out)
    for pattern, zh in _CONJ_RE:
        out = pattern.sub(zh, out)
    out = _GAP_FIX.sub(" ", out)
    out = _CN_SPACE.sub("", out)
    out = _CN_COMMA_CLAUSE.sub("，", out)
    out = _CN_COMMA.sub("、", out)
    out = _CN_COMMA_EN.sub("，", out)
    out = _CN_DOT.sub("。", out)
    out = _CN_COLON.sub("：", out)
    out = _EMPTY_PUNCT.sub(r"\1", out)
    # 中英交界处补一个空格，混排时更像正式译文
    out = _CN_EN_GAP.sub(r"\1 \2", out)
    out = _EN_CN_GAP.sub(r"\1 \2", out)
    out = re.sub(r"\s+([，。、；：！？）])", r"\1", out)
    out = re.sub(r"([（])\s+", r"\1", out)
    return out.strip()



def _protect(text: str) -> tuple[str, list[str]]:
    """把代码块、行内代码、URL、HTML 标签换成占位符，翻完再换回来。"""
    stash: list[str] = []

    def keep(match: re.Match) -> str:
        stash.append(match.group(0))
        return f"\x00{len(stash) - 1}\x00"

    def keep_target(match: re.Match) -> str:
        """链接地址替换成 ](占位) —— 保住方括号和圆括号，模型才不会把链接结构吃掉。"""
        stash.append(match.group(0)[2:-1])
        return f"](\x00{len(stash) - 1}\x00)"

    out = _FENCE_RE.sub(keep, text)
    out = _MD_TARGET_RE.sub(keep_target, out)   # 链接地址、图片地址不能被翻译，否则文档直接坏掉
    out = _CMD_RE.sub(keep, out)         # npm install / git clone 这类命令原样留着
    out = _PATH_RE.sub(keep, out)
    out = _MD_REF_RE.sub(keep, out)
    out = _CODE_SPAN_RE.sub(keep, out)
    out = _URL_RE.sub(keep, out)
    out = _HTML_RE.sub(keep, out)
    return out, stash


def _restore(text: str, stash: list[str]) -> str:
    def back(match: re.Match) -> str:
        idx = int(match.group(1))
        return stash[idx] if 0 <= idx < len(stash) else ""

    out = text
    for _ in range(4):  # HTML 标签里可能套着已保护过的 URL，得还原多轮
        new = re.sub(r"\x00\s*(\d+)\s*\x00", back, out)
        if new == out:
            break
        out = new
    return out


def _replace_terms(text: str) -> str:
    """按「长词优先」替换；换好的中文先存成占位符，免得被后面的短词二次命中。"""
    stash: list[str] = []

    def swap(_match: re.Match, zh: str) -> str:
        stash.append(zh)
        return f"\x01{len(stash) - 1}\x01"

    for pattern, zh in _TERM_RE:
        text = pattern.sub(lambda m, _zh=zh: swap(m, _zh), text)

    def back(match: re.Match) -> str:
        idx = int(match.group(1))
        return stash[idx] if idx < len(stash) else ""

    out = re.sub(r"\x01\s*(\d+)\s*\x01", back, text)
    # 中文之间多余的空格去掉，读起来更像中文
    return re.sub(r"(?<=[\u4e00-\u9fa5，。、；：）]) (?=[\u4e00-\u9fa5])", "", out)


_CLAUSE_SPLIT = re.compile(
    r",\s+(and|but|so|because|while|although|though|yet)\s+", re.I
)
_CLAUSE_JOIN = {
    "and": "，",
    "but": "，但",
    "so": "，因此",
    "because": "，因为",
    "while": "，同时",
    "although": "，尽管",
    "though": "，尽管",
    "yet": "，但",
}


def _translate_sentence(sentence: str, depth: int = 0) -> str:
    """单句：先按并列连词拆成小句，再试句式模板，最后走词表。"""
    core = sentence.strip()
    if not core:
        return ""
    if depth < 2:
        parts = _CLAUSE_SPLIT.split(core)
        if len(parts) >= 3:  # [左, 连词, 右, 连词, 右...]
            pieces: list[str] = []
            pieces.append(_translate_sentence(parts[0], depth + 1))
            for idx in range(1, len(parts) - 1, 2):
                conj = parts[idx].lower()
                right = _translate_sentence(parts[idx + 1], depth + 1)
                link = _CLAUSE_JOIN.get(conj, "，")
                pieces.append(f"{link}{right}" if link.startswith("，") else f"{link} {right}")
            joined = "".join(pieces)
            if joined.count("。") == 0 and core.endswith("."):
                joined += "。"
            if len(joined) > 4:
                return joined
    had_period = core[-1] in ".!?"
    trail = ""
    if had_period:
        trail = "。" if core[-1] == "." else ("！" if core[-1] == "!" else "？")
        core = core[:-1].strip()

    for pattern, tpl in _SENTENCE_RULES:
        hit = pattern.match(core)
        if hit:
            data = {k: _replace_terms(v.strip()) for k, v in hit.groupdict().items() if v}
            if "{" not in tpl.format(**data):
                return _polish(tpl.format(**data)) + trail

    return _polish(_replace_terms(core)) + trail


def translate_offline(text: str) -> str:
    """内置翻译：不联网、不需要任何 Key。

    做法是「结构 + 词表」：先按 Markdown 的行结构（标题 / 列表 / 引用）保留标记，
    再按句子切分，用句式模板把 README 里最常见的说法还原成中文语序，
    最后过一遍技术词表并把残留的英文语法（冠词、系动词、关系代词）收拾干净。

    它不是神经网络翻译，长句里靠后的状语仍会按英文语序摆着，
    但项目介绍、特性列表、安装步骤这类内容读起来已经是通顺的中文。
    """
    text = text or ""
    if not text.strip():
        return ""
    body, stash = _protect(text)

    def one_line(line: str) -> str:
        match = re.match(r"^(\s*)(#{1,6}\s*|[-*+]\s+|\d+\.\s+|>\s*)?(.*)$", line)
        if not match:
            return line
        lead, marker, core = match.group(1), match.group(2) or "", match.group(3)
        if not core.strip():
            return line
        # 标题不加句号，正文按句切
        parts = [core] if marker.startswith("#") else _SENTENCE_SPLIT.split(core)
        translated = [_translate_sentence(part) for part in parts if part.strip()]
        if not translated:
            return line
        joined = "".join(translated) if not marker.startswith("#") else translated[0]
        return f"{lead}{marker}{joined}"

    out = "\n".join(one_line(line) for line in body.split("\n"))
    return _restore(out, stash)


class Translator:
    def __init__(self, settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._cache: dict[str, str] = {}
        self._cache_path = home_dir() / "cache" / "translate.json"
        self._load_cache()

    # ------------------------------------------------------------------ 缓存
    def _load_cache(self) -> None:
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._cache = {k: v for k, v in data.items() if isinstance(v, str)}
        except (OSError, ValueError):
            self._cache = {}

    def _save_cache(self) -> None:
        with self._lock:
            if len(self._cache) > 3000:
                keep = list(self._cache.items())[-2400:]
                self._cache = dict(keep)
            try:
                _atomic_write(
                    self._cache_path,
                    json.dumps(self._cache, ensure_ascii=False, separators=(",", ":")),
                )
            except OSError:
                pass

    def clear_cache(self) -> int:
        with self._lock:
            size = len(self._cache)
            self._cache = {}
        self._save_cache()
        return size

    # ------------------------------------------------------------------ 配置
    @property
    def provider(self) -> str:
        p = (self.settings.translate_provider or "nmt").lower()
        return p if p in PROVIDERS else "off"

    @property
    def github_token(self) -> str:
        return (getattr(self.settings, "github_token", "") or "").strip()

    def model_for(self) -> str:
        model = (getattr(self.settings, "translate_model", "") or "").strip()
        if self.provider == "nmt":
            return nmt_engine.MODEL_TITLE if nmt_engine else "内置翻译模型"
        if self.provider == "github":
            return model if "/" in model else GITHUB_MODELS_MODEL
        return model or "deepseek-chat"

    def configured(self) -> bool:
        if self.provider in ("mymemory", "offline"):
            return True
        if self.provider == "nmt":
            return bool(nmt_engine is not None and nmt_engine.available()[0])
        if self.provider == "github":
            return bool(self.github_token)
        if self.provider == "openai":
            return bool(self.settings.translate_base and self.settings.translate_key)
        return False

    def why_not(self) -> str:
        """没配置好时，给一句人话解释。"""
        if self.provider == "off":
            return "还没选翻译服务，去「设置 → 翻译」挑一个。"
        if self.provider == "nmt":
            if nmt_engine is None:
                return "内置翻译模块没找到（ghas/nmt.py）。"
            return nmt_engine.available()[1] or "内置翻译模型不可用。"
        if self.provider == "github" and not self.github_token:
            return "GitHub Models 用的是账号里的 GitHub Token，先在「设置 → 账号与网络」填一个。"
        if self.provider == "openai" and not (self.settings.translate_base and self.settings.translate_key):
            return "OpenAI 兼容接口需要填接口地址和 API Key。"
        return "翻译服务还不可用。"

    def salt(self) -> str:
        if self.provider == "openai":
            return f"openai|{self.settings.translate_base}|{self.model_for()}"
        if self.provider == "github":
            return f"github|{self.model_for()}"
        if self.provider == "nmt":
            return f"nmt|{nmt_engine.MODEL_ID if nmt_engine else 'unknown'}"
        return self.provider

    # ------------------------------------------------------------------ 翻译
    def translate(self, text: str, names: list[str] | None = None) -> str:
        """单段翻译（自动走缓存）。names 是这段文字里出现的专有名词，交给模型原样保留。"""
        text = (text or "").strip()
        if not text:
            return ""
        if not self.configured():
            raise TranslateError(self.why_not())
        if self.provider == "offline":
            return translate_offline(text)
        key = _digest(text, self._names_salt(names))
        with self._lock:
            hit = self._cache.get(key)
        if hit:
            return hit
        if len(text) > MAX_CHUNK:
            return self.translate_long(text, names)
        result = self._call_nmt(text, names) if self.provider == "nmt" else self._call(text)
        with self._lock:
            self._cache[key] = result
        self._save_cache()
        return result

    def translate_document(self, text: str, names: list[str] | None = None) -> str:
        """整篇文档（README / Markdown）：保留标题、列表、代码块、链接结构。"""
        if not (text or "").strip():
            return ""
        if not self.configured():
            raise TranslateError(self.why_not())
        if self.provider == "offline":
            return translate_offline(text[:MAX_TOTAL])
        if self.provider == "nmt":
            key = _digest("md|" + text[:MAX_TOTAL], self._names_salt(names))
            with self._lock:
                hit = self._cache.get(key)
            if hit:
                return hit
            piece = self._call_nmt(text[:MAX_TOTAL], names, markdown=True)
            with self._lock:
                self._cache[key] = piece
            self._save_cache()
            return piece
        return self.translate_long(text, names)

    def translate_long(self, text: str, names: list[str] | None = None) -> str:
        """长文分段翻译并拼接。"""
        trimmed = text[:MAX_TOTAL]
        if self.provider == "offline":
            return translate_offline(trimmed)
        if self.provider == "nmt":
            if not self.configured():
                raise TranslateError(self.why_not())
            key = _digest(trimmed, self._names_salt(names))
            with self._lock:
                hit = self._cache.get(key)
            if hit:
                return hit
            piece = self._call_nmt(trimmed, names, markdown=True)
            with self._lock:
                self._cache[key] = piece
            self._save_cache()
            return piece
        parts = chunk_text(trimmed)
        out: list[str] = []
        for part in parts:
            key = _digest(part, self.salt())
            with self._lock:
                hit = self._cache.get(key)
            if hit:
                out.append(hit)
                continue
            piece = self._call(part)
            with self._lock:
                self._cache[key] = piece
            out.append(piece)
        self._save_cache()
        return "\n\n".join(out)

    def _names_salt(self, names: list[str] | None) -> str:
        clean = ",".join(sorted({n.strip() for n in (names or []) if n and n.strip()}))
        return f"{self.salt()}|{clean}" if clean else self.salt()

    def _call_nmt(self, text: str, names: list[str] | None, markdown: bool = False) -> str:
        if nmt_engine is None:
            raise TranslateError("内置翻译模块没找到（ghas/nmt.py 缺失）。")
        try:
            if markdown:
                return nmt_engine.translate_markdown(text, names=names)
            return nmt_engine.translate_text(text, names=names)
        except nmt_engine.NmtError as exc:
            raise TranslateError(str(exc)) from exc
        except MemoryError as exc:
            raise TranslateError("内存不够：内置翻译模型需要约 900 MB 空闲内存。") from exc

    # ------------------------------------------------------------------ 后端
    def _call(self, text: str) -> str:
        if self.provider == "nmt":
            return self._call_nmt(text, None)
        if self.provider == "github":
            return self._call_github(text)
        if self.provider == "openai":
            return self._call_openai(text)
        if self.provider == "mymemory":
            return self._call_mymemory(text)
        if self.provider == "offline":
            return translate_offline(text)
        raise TranslateError("未启用翻译服务")

    def _proxies(self) -> dict:
        p = (self.settings.proxy or "").strip()
        return {"http": p, "https": p} if p else {}

    def _payload(self, text: str, model: str) -> dict:
        return {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        }

    def github_url(self) -> str:
        """默认走官方端点；设置里填了别的地址（自建反代）就用填的那个。"""
        base = (getattr(self.settings, "translate_base", "") or "").strip().rstrip("/")
        if self.provider == "github" and base.startswith("http") and "api.deepseek.com" not in base:
            return base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        return GITHUB_MODELS_URL

    def _call_github(self, text: str) -> str:
        token = self.github_token
        if not token:
            raise TranslateError(self.why_not())
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        try:
            resp = requests.post(
                self.github_url(),
                json=self._payload(text, self.model_for()),
                headers=headers,
                timeout=(10, 120),
                proxies=self._proxies(),
            )
        except requests.RequestException as exc:
            raise TranslateError(f"GitHub Models 连不上：{exc.__class__.__name__}") from exc
        if resp.status_code == 401:
            raise TranslateError("GitHub Token 无效或过期了，去设置里换一个。")
        if resp.status_code == 403:
            raise TranslateError(
                "这个 Token 没有 models:read 权限。经典 token 默认可用；"
                "细粒度 token 请在 GitHub → Settings → Developer settings 里勾上 Models 只读。"
            )
        if resp.status_code == 404:
            raise TranslateError(f"模型 {self.model_for()} 不存在，换成 openai/gpt-4o-mini 这类 publisher/model 写法。")
        if resp.status_code == 429:
            raise TranslateError("GitHub Models 免费额度触发限速了，等一分钟再试。")
        if resp.status_code >= 400:
            raise TranslateError(f"GitHub Models 返回 {resp.status_code}：{resp.text[:140]}")
        return _pick_content(resp)

    def _call_openai(self, text: str) -> str:
        base = (self.settings.translate_base or "").strip().rstrip("/")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.translate_key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }
        try:
            resp = requests.post(
                url,
                json=self._payload(text, self.model_for()),
                headers=headers,
                timeout=(10, 120),
                proxies=self._proxies(),
            )
        except requests.RequestException as exc:
            raise TranslateError(f"翻译服务连不上：{exc.__class__.__name__}") from exc
        if resp.status_code == 401:
            raise TranslateError("翻译接口拒绝了密钥（401），检查 API Key。")
        if resp.status_code == 404:
            raise TranslateError("翻译接口地址不对（404），确认 base_url 形如 https://host/v1。")
        if resp.status_code == 429:
            raise TranslateError("翻译接口限速了，等一会儿再试。")
        if resp.status_code >= 400:
            raise TranslateError(f"翻译接口返回 {resp.status_code}：{resp.text[:120]}")
        return _pick_content(resp)

    def _call_mymemory(self, text: str) -> str:
        if len(text) > 480:  # 公共接口单次上限 500 字符
            return "\n\n".join(self._call_mymemory(part) for part in chunk_text(text, 460))
        try:
            resp = requests.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text, "langpair": "en|zh-CN"},
                headers={"User-Agent": USER_AGENT},
                timeout=(8, 30),
                proxies=self._proxies(),
            )
        except requests.RequestException as exc:
            raise TranslateError(f"翻译服务连不上：{exc.__class__.__name__}") from exc
        if resp.status_code == 429:
            raise TranslateError("免费翻译额度今天用完了，换 GitHub Token 或自己的 Key 更稳。")
        if resp.status_code >= 400:
            raise TranslateError(f"免费翻译接口返回 {resp.status_code}")
        try:
            data = resp.json()
            result = (data.get("responseData") or {}).get("translatedText") or ""
        except ValueError as exc:
            raise TranslateError("免费翻译接口返回格式异常") from exc
        if not result or "MYMEMORY WARNING" in result.upper():
            raise TranslateError("免费翻译额度用完了，换 GitHub Token 或自己的 Key 更稳。")
        return result


def _pick_content(resp: requests.Response) -> str:
    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise TranslateError("接口返回格式不对，检查地址是不是 OpenAI 兼容服务。") from exc
    if isinstance(content, list):  # 少数服务返回分段数组
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    result = (content or "").strip()
    if not result:
        raise TranslateError("接口返回了空内容")
    return result


_LANG_HINT = re.compile(r"[\u4e00-\u9fa5]")


def looks_chinese(text: str) -> bool:
    """文本是否已经主要是中文。"""
    if not text:
        return True
    cn = len(_LANG_HINT.findall(text))
    return cn >= max(4, len(text) * 0.08)


# ---------------------------------------------------------------------------
# 命令行入口：python -m ghas.translate "一段英文"
# ---------------------------------------------------------------------------
def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="translate", description="把英文翻成中文（内置模型 / GitHub Models / OpenAI / 词表）")
    parser.add_argument("text", nargs="?", help="要翻译的文本")
    parser.add_argument("--file", help="从文件读取（如 README.md）")
    parser.add_argument("--provider", choices=PROVIDERS, help="nmt / offline / github / openai / mymemory")
    parser.add_argument("--token", help="GitHub Token（provider=github 时用）")
    parser.add_argument("--key", help="OpenAI 兼容接口的 API Key")
    parser.add_argument("--base", help="OpenAI 兼容接口地址，如 https://api.deepseek.com/v1")
    parser.add_argument("--model", help="模型 id，如 openai/gpt-4o-mini")
    parser.add_argument("--out", help="把译文写到文件")
    parser.add_argument("--download-model", action="store_true", help="下载内置翻译模型（轻量 79 MB / 标准 601 MB）")
    parser.add_argument("--model-status", action="store_true", help="查看内置翻译模型状态")
    args = parser.parse_args(argv)

    if args.download_model or args.model_status:
        if nmt_engine is None:
            print("这个文件旁边没有 nmt.py，没法管理内置模型（用完整 zip 运行即可）", file=sys.stderr)
            return 2
        return nmt_engine._cli(["--download"] if args.download_model else ["--status"])

    if args.file:
        try:
            source = open(args.file, encoding="utf-8", errors="replace").read()
        except OSError as exc:
            print(f"读不了 {args.file}：{exc}", file=sys.stderr)
            return 2
    else:
        source = args.text or ""
    if not source.strip():
        parser.print_help()
        return 2

    try:
        from .config import Settings

        settings = Settings.load()
    except ImportError:  # 单文件模式：没有设置文件，用默认的本地引擎
        settings = argparse.Namespace(
            translate_provider="nmt",
            translate_base="https://api.deepseek.com/v1",
            translate_key="",
            translate_model="",
            github_token="",
            proxy="",
        )
    if args.provider:
        settings.translate_provider = args.provider
    elif settings.translate_provider in ("off", "", None):
        settings.translate_provider = "github" if (settings.github_token or args.token) else "nmt"
    if args.token:
        settings.github_token = args.token
    if args.key:
        settings.translate_key = args.key
    if args.base:
        settings.translate_base = args.base
    if args.model:
        settings.translate_model = args.model
    if hasattr(settings, "normalize"):
        settings.normalize()

    translator = Translator(settings)
    if translator.provider == "nmt" and not translator.configured():
        print(f"内置翻译模型还没准备好：{translator.why_not()}", file=sys.stderr)
        print("加 --download-model 下载（轻量 79 MB），或临时改用 --provider offline", file=sys.stderr)
        return 3
    try:
        print(f"[后端] {translator.provider}  模型 {translator.model_for()}", file=sys.stderr)
        if args.file and args.file.lower().endswith((".md", ".markdown", ".mdown", ".mkd")):
            result = translator.translate_document(source)
        elif len(source) > MAX_CHUNK:
            result = translator.translate_long(source)
        else:
            result = translator.translate(source)
    except TranslateError as exc:
        print(f"翻译失败：{exc}", file=sys.stderr)
        return 1

    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(result)
        print(f"已写入 {args.out}", file=sys.stderr)
    else:
        print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
