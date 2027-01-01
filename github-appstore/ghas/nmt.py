"""内置神经翻译引擎：NLLB-200 distilled 600M（CTranslate2 int8）+ SentencePiece。

这是「真翻译」，不是词表替换：模型直接做编码器-解码器推理，完全本地、不联网、
不需要任何 API Key，也不占用 GitHub 额度。

要点
----
* 模型 601MB，首次使用前下载一次；支持断点续传、多源回退（HuggingFace / hf-mirror / gh-proxy）、
  也可从本地已下载的目录导入。
* 只做 英文 → 简体中文。
* Markdown 标记保护：代码块、行内代码、URL、链接目标、文件路径、命令行、HTML 标签
  会被换成 ``[[n]]`` 占位符（实测 NLLB 会原样保留），翻完再换回来，文档结构不会被破坏。
* 专有名词（repo 名、LocalSend / RustDesk / macOS 这类驼峰名）同样保护，避免被音译
  （"Joplin" → "乔普林"）或整个丢掉。

依赖：``pip install ctranslate2 sentencepiece``（两个都是纯二进制 wheel，不需要 torch）。
没有安装时 ``available()`` 会给出可读的原因，UI 会提示，不会抛栈。
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Callable

try:  # 正常作为包的一部分运行
    from .config import home_dir
    from .constants import USER_AGENT
except ImportError:  # 单文件 / 独立运行
    def home_dir() -> Path:  # type: ignore[misc]
        base = os.environ.get("GHAS_HOME")
        path = Path(base) if base else Path.home() / ".github-appstore"
        path.mkdir(parents=True, exist_ok=True)
        return path

    USER_AGENT = "github-appstore/1.0"


# ---------------------------------------------------------------------------
# 模型规格
# ---------------------------------------------------------------------------

# 两档模型：lite 约 79 MB（够用、下得快），standard 约 601 MB（质量最好）。
# 文件名 → 字节数都是实测值，用于完整性校验与进度估算。
TIERS: dict[str, dict] = {
    "lite": {
        "id": "opus-mt-en-zh-ct2-int8",
        "repo": "Zoowr/opus-mt-en-zh-ct2-int8",
        "title": "Opus-MT 英中（轻量）",
        "quant": "int8",
        "style": "marian",
        "note": "79 MB · Marian 77M · 独立英中模型，日常 README 够用",
        "files": {
            "config.json": 233,
            "model.bin": 79_567_635,
            "source.spm": 806_435,
            "target.spm": 804_600,
            "shared_vocabulary.json": 1_368_888,
        },
    },
    "standard": {
        "id": "nllb-200-distilled-600M-ct2-int8",
        "repo": "JustFrederik/nllb-200-distilled-600M-ct2-int8",
        "title": "NLLB-200 distilled 600M",
        "quant": "int8",
        "style": "nllb",
        "note": "601 MB · NLLB 600M · 长文最稳，慢一些",
        "files": {
            "config.json": 159,
            "sentencepiece.bpe.model": 4_852_054,
            "shared_vocabulary.txt": 2_568_098,
            "model.bin": 622_595_991,
        },
    },
}

DEFAULT_TIER = "lite"

# 当前生效的档位——下面这组名字全模块（以及 UI）共用，切档时由 _apply_tier 刷新
MODEL_TIER = DEFAULT_TIER
MODEL_ID = ""
MODEL_REPO = ""
MODEL_TITLE = ""
MODEL_QUANT = "int8"
MODEL_STYLE = "nllb"
MODEL_FILES: dict[str, int] = {}
MODEL_BYTES = 0
MODEL_MB = 0.0
MODEL_SOURCES: list[tuple[str, str]] = []


def _apply_tier(name: str) -> None:
    global MODEL_TIER, MODEL_ID, MODEL_REPO, MODEL_TITLE, MODEL_QUANT, MODEL_STYLE
    global MODEL_FILES, MODEL_BYTES, MODEL_MB, MODEL_SOURCES
    MODEL_TIER = name if name in TIERS else DEFAULT_TIER
    spec = TIERS[MODEL_TIER]
    MODEL_ID = spec["id"]
    MODEL_REPO = spec["repo"]
    MODEL_TITLE = spec["title"]
    MODEL_QUANT = spec["quant"]
    MODEL_STYLE = spec["style"]
    MODEL_FILES = dict(spec["files"])
    MODEL_BYTES = sum(MODEL_FILES.values())
    MODEL_MB = MODEL_BYTES / 1024 / 1024
    MODEL_SOURCES = [
        ("HuggingFace", f"https://huggingface.co/{MODEL_REPO}/resolve/main"),
        ("HF 镜像", f"https://hf-mirror.com/{MODEL_REPO}/resolve/main"),
        ("gh-proxy 中转", f"https://gh-proxy.com/https://huggingface.co/{MODEL_REPO}/resolve/main"),
    ]


def tier_folder(name: str) -> Path:
    return models_root() / TIERS[name]["id"]


def tier_installed(name: str) -> bool:
    spec = TIERS.get(name)
    if not spec:
        return False
    folder = models_root() / spec["id"]
    return all(_file_ok(folder / f, size) for f, size in spec["files"].items())


def pref_tier() -> str:
    """设置里的偏好：auto（默认）/ lite / standard。"""
    try:
        from .config import Settings

        want = (Settings.load().model_tier or "auto").strip().lower()
    except Exception:  # noqa: BLE001 - 读设置失败就按默认走
        want = "auto"
    return want if want in TIERS else "auto"


def resolve_tier() -> str:
    want = pref_tier()
    if want in TIERS:
        return want
    # auto：老用户已经下过 601MB 的就别让他白下，否则默认轻量
    if tier_installed("standard") and not tier_installed(DEFAULT_TIER):
        return "standard"
    return DEFAULT_TIER


def activate_tier(name: str | None = None) -> str:
    """切档并返回真正生效的档名；切完通常要 reset_engine()。"""
    chosen = name if name in TIERS else resolve_tier()
    _apply_tier(chosen)
    return chosen

SRC_LANG = "eng_Latn"
TGT_LANG = "zho_Hans"

DEFAULT_BEAM = 2
MAX_BATCH = 8
MAX_DECODING = 512

INSTALL_HINT = "内置翻译需要两个 Python 包：pip install ctranslate2 sentencepiece"


class NmtError(Exception):
    """翻译模型相关的可读错误（缺依赖、缺模型、推理失败）。"""


DownloadProgress = Callable[[int, int, str], None]   # 已下载字节, 总字节, 当前文件名
CancelCheck = Callable[[], bool]


# ---------------------------------------------------------------------------
# 目录与状态
# ---------------------------------------------------------------------------


def models_root() -> Path:
    path = Path(os.environ.get("GHAS_MODELS") or (home_dir() / "models"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def model_dir() -> Path:
    return models_root() / MODEL_ID


def _file_ok(path: Path, expect: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == expect
    except OSError:
        return False


def missing_files(folder: Path | None = None) -> list[str]:
    folder = folder or model_dir()
    return [name for name, size in MODEL_FILES.items() if not _file_ok(folder / name, size)]


def is_installed(folder: Path | None = None) -> bool:
    return not missing_files(folder)


def installed_bytes(folder: Path | None = None) -> int:
    folder = folder or model_dir()
    total = 0
    for name in MODEL_FILES:
        try:
            total += (folder / name).stat().st_size
        except OSError:
            pass
    return total


def deps_state() -> tuple[bool, str]:
    """ctranslate2 / sentencepiece 是否就绪。"""
    try:
        import ctranslate2  # noqa: F401
        import sentencepiece  # noqa: F401
    except Exception as exc:  # noqa: BLE001 - 任意导入失败都当成「没装」
        return False, f"缺少推理库（{exc.__class__.__name__}）。{INSTALL_HINT}"
    return True, ""


def available() -> tuple[bool, str]:
    """模型能不能直接用；不能时返回一句人话。"""
    ok, msg = deps_state()
    if not ok:
        return False, msg
    missing = missing_files()
    if missing:
        return False, f"翻译模型还没下载（缺 {len(missing)} 个文件，共约 {MODEL_MB:.0f} MB）。"
    return True, ""


def status() -> dict:
    """给设置页用的状态快照。"""
    ready, reason = available()
    return {
        "id": MODEL_ID,
        "title": MODEL_TITLE,
        "quant": MODEL_QUANT,
        "dir": str(model_dir()),
        "ready": ready,
        "reason": reason,
        "installed_bytes": installed_bytes(),
        "total_bytes": MODEL_BYTES,
        "mb": round(MODEL_MB),
        "missing": missing_files(),
        "deps_ok": deps_state()[0],
    }


def remove_model() -> int:
    """删除已下载的模型，返回释放的 MB。"""
    folder = model_dir()
    freed = 0
    if folder.is_dir():
        freed = installed_bytes(folder)
        shutil.rmtree(folder, ignore_errors=True)
    return int(freed / 1024 / 1024)


def import_folder(source: str) -> None:
    """从本地目录导入模型（校验 4 个文件的大小后拷进来）。"""
    src = Path(source).expanduser()
    if not src.is_dir():
        raise NmtError(f"不是文件夹：{src}")
    missing = missing_files(src)
    if missing:
        raise NmtError(
            "这个目录里的模型不完整或版本不对（缺 "
            + "、".join(missing)
            + f"）。需要 {MODEL_TITLE} 的 CTranslate2 int8 版本。"
        )
    dest = model_dir()
    dest.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        target = dest / name
        if _file_ok(target, MODEL_FILES[name]) and target.resolve() != (src / name).resolve():
            continue
        tmp = target.with_suffix(target.suffix + ".tmp")
        shutil.copyfile(src / name, tmp)
        os.replace(tmp, target)


# ---------------------------------------------------------------------------
# 下载（断点续传 + 多源回退）
# ---------------------------------------------------------------------------


def _proxies(proxy: str = "") -> dict:
    proxy = (proxy or "").strip()
    return {"http": proxy, "https": proxy} if proxy else {}


def pick_source(proxy: str = "", timeout: float = 6.0) -> tuple[str, str]:
    """探测哪个源能通、且快，返回 (名称, 前缀)。"""
    import requests

    best: tuple[float, str, str] | None = None
    errors: list[str] = []
    for label, base in MODEL_SOURCES:
        started = time.time()
        try:
            resp = requests.get(
                f"{base}/config.json",
                timeout=(4, timeout),
                proxies=_proxies(proxy),
                headers={"User-Agent": USER_AGENT},
            )
            # 这个仓库的 config.json 只有一两百字节（add_source_eos 之类），
            # 不能靠 "model" 关键字判断，只要是真 JSON 就算通。
            body = resp.content.lstrip()[:400].lower()
            if resp.status_code == 200 and body.startswith(b"{"):
                cost = time.time() - started
                if best is None or cost < best[0]:
                    best = (cost, label, base)
            else:
                errors.append(f"{label}: HTTP {resp.status_code}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}: {exc.__class__.__name__}")
    if best is None:
        raise NmtError("所有下载源都连不上（" + "；".join(errors) + "）。可以在「设置 → 翻译」里填代理，或手动下载后导入。")
    return best[1], best[2]


def download(
    progress: DownloadProgress | None = None,
    cancelled: CancelCheck | None = None,
    proxy: str = "",
) -> tuple[str, str]:
    """下载整套模型。返回 (源名称, 模型目录)。可反复调用（断点续传）。"""
    import requests

    label, base = pick_source(proxy)
    folder = model_dir()
    folder.mkdir(parents=True, exist_ok=True)
    done_before = sum(
        min(_safe_size(folder / name), MODEL_BYTES) for name in MODEL_FILES
    )
    done = installed_bytes(folder)
    order = list(MODEL_FILES)

    for name in order:
        expect = MODEL_FILES[name]
        target = folder / name
        if _file_ok(target, expect):
            continue
        part = target.with_suffix(target.suffix + ".part")
        have = _safe_size(part)
        if have > expect:  # 坏掉的半截文件，从头来
            part.unlink(missing_ok=True)
            have = 0
        if have == expect:
            os.replace(part, target)
            done += expect
            continue

        headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
        if have:
            headers["Range"] = f"bytes={have}-"
        url = f"{base}/{name}"
        started = time.time()
        try:
            resp = requests.get(
                url, stream=True, timeout=(10, 90), proxies=_proxies(proxy), headers=headers
            )
        except Exception as exc:  # noqa: BLE001
            raise NmtError(f"下载 {name} 失败：{exc.__class__.__name__}。换个网络或填代理再试。") from exc
        if resp.status_code == 416 and have:
            part.unlink(missing_ok=True)
            return download(progress, cancelled, proxy)
        if resp.status_code not in (200, 206):
            raise NmtError(f"下载 {name} 失败：HTTP {resp.status_code}。源「{label}」可能限制了大文件。")
        mode = "ab" if (resp.status_code == 206 and have) else "wb"
        if mode == "wb":
            done -= have
            have = 0
        got = have
        try:
            with open(part, mode) as handle:
                for chunk in resp.iter_content(chunk_size=262_144):
                    if cancelled is not None and cancelled():
                        raise NmtError("下载已取消")
                    if not chunk:
                        continue
                    handle.write(chunk)
                    got += len(chunk)
                    done += len(chunk)
                    if progress is not None:
                        speed = done - done_before
                        cost = max(0.1, time.time() - started)
                        progress(min(done, MODEL_BYTES), MODEL_BYTES, f"{name} · {speed / cost / 1024 / 1024:.1f} MB/s")
        except NmtError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise NmtError(f"写入 {name} 失败：{exc.__class__.__name__}") from exc
        if _safe_size(part) != expect:
            raise NmtError(f"{name} 下载不完整（{_safe_size(part)} / {expect} 字节），网络可能断了，重试即可续传。")
        os.replace(part, target)

    missing = missing_files()
    if missing:
        raise NmtError("模型文件校验没通过：" + "、".join(missing))
    return label, str(folder)


def _safe_size(path: Path) -> int:
    try:
        return path.stat().st_size if path.is_file() else 0
    except OSError:
        return 0


# ---------------------------------------------------------------------------
# 文本清洗：模型输出的是中文，只补标点与空格，不改措辞
# ---------------------------------------------------------------------------

_CN = "\u4e00-\u9fa5"
_CN_COMMA_L = re.compile(rf"(?<=[{_CN}])\s*,\s*")
_CN_COMMA_R = re.compile(rf"\s*,\s*(?=[{_CN}])")
_EN_COMMA = re.compile(r"(?<=[A-Za-z0-9])\s*,\s*(?=[A-Za-z0-9])")
_CN_DOT_END = re.compile(rf"(?<=[{_CN}])\s*\.\s*$")
_CN_DOT = re.compile(rf"(?<=[{_CN}])\s*\.\s*(?=[{_CN}])")
_CN_COLON = re.compile(rf"(?<=[{_CN}])\s*:\s*")
_CN_SEMI = re.compile(rf"(?<=[{_CN}])\s*;\s*")
_CN_QUEST = re.compile(rf"(?<=[{_CN}])\s*\?")
_CN_EXCL = re.compile(rf"(?<=[{_CN}])\s*!")
_CN_SPACE = re.compile(rf"(?<=[{_CN}，。；：！？、）])\s+(?=[{_CN}])")
_GAP = re.compile(r"[ \t]{2,}")
_HEAD_HASH = re.compile(r"^(#{1,6})(?!#)(?=\S)")
_CN_EN_GAP = re.compile(rf"([{_CN}])([A-Za-z])")
_EN_CN_GAP = re.compile(rf"([A-Za-z0-9])([{_CN}])")


def polish(text: str) -> str:
    """把模型输出的半角标点改成中文标点，并处理中英混排空格。"""
    out = text.strip()
    if not out:
        return out
    out = _CN_QUEST.sub("？", out)
    out = _CN_EXCL.sub("！", out)
    out = _CN_COLON.sub("：", out)
    out = _CN_SEMI.sub("；", out)
    # 只有一边是中文时才全角化；"Windows, macOS, Linux" 这种英文列举保留半角逗号
    out = _CN_COMMA_L.sub("，", out)
    out = _CN_COMMA_R.sub("，", out)
    out = _EN_COMMA.sub(", ", out)
    out = _CN_DOT_END.sub("。", out)
    out = _CN_DOT.sub("。", out)
    out = _CN_SPACE.sub("", out)
    out = _GAP.sub(" ", out)
    out = _HEAD_HASH.sub(r"\1 ", out)
    out = _CN_EN_GAP.sub(r"\1 \2", out)
    out = _EN_CN_GAP.sub(r"\1 \2", out)
    out = re.sub(r"\s+([，。、；：！？）])", r"\1", out)
    # Marian 习惯在粗体/斜体标记里塞空格（"** 快速**"），会让 Markdown 认不出强调
    out = re.sub(r"(\*\*|__)\s+", r"\1", out)
    out = re.sub(r"\s+(\*\*|__)", r"\1", out)
    out = re.sub(r"(?<![\*\w])\*\s+(?=\S)", "*", out)
    return out.strip()


# 占位符实测结论（10 句、句首位置）：
#   [[n]] 4/10（句首会被当成引用标号改成 [1]）、{n} 4/10、§n§ 好、纯字母串 9/10。
# NLLB 碰到未登录的字母串倾向于原样复制，所以占位符用 ZQX + 编号。
TOKEN_PREFIX = "ZQX"
# Marian 会把 ZQ 前缀吃掉（"ZQX0" → "X0"），实测 {n} 能完整保留；NLLB 反过来认 ZQXn。
_PLACEHOLDER = re.compile(r"ZQX\s*(\d+)|\x00\s*(\d+)\s*\x00|\{\s*(\d+)\s*\}", re.IGNORECASE)


def _token(index: int) -> str:
    return f"{{{index}}}" if MODEL_STYLE == "marian" else f"{TOKEN_PREFIX}{index}"


def _to_bracket(text: str) -> str:
    """把 _protect 产出的 \\x00n\\x00 换成当前模型能原样保留的占位符。"""
    return re.sub(r"\x00\s*(\d+)\s*\x00", lambda m: _token(int(m.group(1))), text)


_MARK = "\x05"


def _from_bracket(text: str, stash: list[str]) -> str:
    """还原占位符；还原出来的片段两侧打上 \\x05 标记，交给 _finish 处理中英交界。"""

    def back(match: re.Match) -> str:
        raw = match.group(1) or match.group(2) or match.group(3)
        idx = int(raw)
        if not (0 <= idx < len(stash)):
            return match.group(0)  # 正文里本来就有 {0} 这类写法，不是我们的占位符
        return f"{_MARK}{stash[idx]}{_MARK}"

    out = text
    for _ in range(4):  # {n} 里可能套着 HTML 里再套 URL，多轮还原
        new = _PLACEHOLDER.sub(back, out)
        if new == out:
            break
        out = new
    return out


def _fix_link_tails(text: str) -> str:
    """模型偶尔会把链接尾部的 ")" 吞掉（"](url 下载安装器"），这里补回去。

    正则会在贪婪匹配上回溯出错（把 "#about" 吃成 "#abou"），所以手工扫描。
    """
    out: list[str] = []
    index = 0
    stops = " \t)\n，。；：、）】」"
    while True:
        start = text.find("](", index)
        if start < 0:
            out.append(text[index:])
            break
        out.append(text[index:start])
        end = start + 2
        while end < len(text) and text[end] not in stops:
            end += 1
        target = text[start + 2:end]
        if end < len(text) and text[end] == " ":
            # ](url "标题") 这种带 title 的写法：括号本来就在，别硬补
            close = text.find(")", end)
            line_end = text.find("\n", end)
            if close > 0 and (line_end < 0 or close < line_end) and '"' in text[end:close]:
                out.append(text[start:close + 1])
                index = close + 1
                continue
        out.append(f"]({target})")
        if end < len(text) and text[end] == ")":
            end += 1
        index = end
    return "".join(out)


_TAIL_BAD = "，、；：,;:"  # 这些结尾说明模型把句子截断了，收尾要补成句号


def _close_sentence(source: str, text: str) -> str:
    """原文是完整句（. ! ?）而译文停在逗号时，收成句号，别留半句话。"""
    if not text:
        return text
    src = (source or "").rstrip().rstrip("\"'）)]』」")
    if not src or src[-1] not in ".!?":
        return text
    body = text.rstrip()
    if body and body[-1] in _TAIL_BAD:
        return body[:-1].rstrip() + "。"
    return text


def _finish(text: str) -> str:
    """结束收尾：占位内容与中文之间补空格、补回被吞的链接括号，再把内部标记去掉。"""
    out = re.sub(rf"{_MARK}([{_CN}])", rf"{_MARK} \1", text)
    out = re.sub(rf"([{_CN}]){_MARK}", rf"\1 {_MARK}", out)
    out = out.replace(f"{_MARK}{_MARK}", "").replace(_MARK, "")
    out = _fix_link_tails(out)
    return out


# ---------------------------------------------------------------------------
# 句子切分
# ---------------------------------------------------------------------------

_PROTECT_DOTS = re.compile(
    r"\b(?:e\.g|i\.e|etc|vs|Mr|Mrs|Dr|No|Fig|approx|Inc|Ltd|Co|a\.m|p\.m)\.", re.I
)
_ALLCAPS_DOT = re.compile(r"\b[A-Z]{2,}\.")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9\u4e00-\u9fa5])")
_ABBREV = "\x03"  # 临时把 e.g. / U.S. 里的点藏起来，切完再放回


def split_sentences(text: str) -> list[str]:
    """按句切分；缩写、版本号、域名里的点不算断句。"""
    core = text.strip()
    if not core:
        return []
    core = _PROTECT_DOTS.sub(lambda m: m.group(0).replace(".", _ABBREV), core)
    core = _ALLCAPS_DOT.sub(lambda m: m.group(0).replace(".", _ABBREV), core)
    parts = [p.strip() for p in _SENT_SPLIT.split(core) if p.strip()]
    out: list[str] = []
    for part in parts:
        restored = part.replace(_ABBREV, ".")
        # 太短的碎片并回上一句，避免 "v2.0." 之类单独成句
        if out and len(restored) < 12 and not restored.endswith((":", "：")):
            out[-1] = f"{out[-1]} {restored}"
        else:
            out.append(restored)
    return out


_SOFT_BREAK = re.compile(r"(?<=[,;，；])\s+")


def _split_long(text: str, limit: int = 420) -> list[str]:
    """超长句按逗号/分号再切，防止模型把尾巴漏掉。"""
    if len(text) <= limit:
        return [text]
    pieces = _SOFT_BREAK.split(text)
    out: list[str] = []
    buf = ""
    for piece in pieces:
        if len(buf) + len(piece) > limit and buf:
            out.append(buf)
            buf = piece
        else:
            buf = f"{buf} {piece}" if buf else piece
    if buf:
        out.append(buf)
    return out


# 专有名词：驼峰（LocalSend / RustDesk）、多段大写（API / README）、带扩展名的文件名。
# 注意别把 Windows / macOS / Linux / Android 放进来——模型本来就能原样保留，
# 保护了反而会让「在 X、Y 和 Z 上运行」这种句子变成一串占位符，中文更别扭。
_NAME_RE = re.compile(
    r"\b(?:[A-Z][a-z0-9]+){2,}\b"
    r"|\b[A-Z]{2,}[A-Za-z0-9]*\b"
    r"|\b[A-Za-z][A-Za-z0-9_\-]*\.(?:js|py|ts|net|io|ai|sh|exe|dmg|apk|json|yml|yaml|md)\b"
)

# 标题级纠偏：模型在小样本上偶尔把 Installation 译成「装备」这类词。
# 只作用于 Markdown 标题行（原文精确匹配），不参与正文翻译。
_HEADING_FIX = {
    "installation": "安装",
    "install": "安装",
    "features": "功能特性",
    "feature": "功能",
    "getting started": "快速开始",
    "quick start": "快速开始",
    "usage": "用法",
    "requirements": "环境要求",
    "contributing": "参与贡献",
    "license": "许可证",
    "screenshots": "截图",
    "faq": "常见问题",
    "support": "支持",
    "roadmap": "路线图",
    "changelog": "更新日志",
    "credits": "致谢",
    "acknowledgements": "致谢",
    "acknowledgments": "致谢",
    "table of contents": "目录",
    "configuration": "配置",
    "troubleshooting": "疑难解答",
    "build": "构建",
    "download": "下载",
}


def _protect_names(text: str, stash: list[str], extra: list[str]) -> str:
    """把专有名词塞进同一个 stash，避免被音译或丢掉。"""
    body = text
    for word in extra:
        word = (word or "").strip()
        if len(word) < 2:
            continue
        body = re.sub(rf"(?<![A-Za-z0-9_\-]){re.escape(word)}(?![A-Za-z0-9_\-])",
                      lambda m: _stash_push(stash, m.group(0)), body)

    def keep(match: re.Match) -> str:
        return _stash_push(stash, match.group(0))

    return _NAME_RE.sub(keep, body)


def _stash_push(stash: list[str], value: str) -> str:
    stash.append(value)
    return f"\x00{len(stash) - 1}\x00"


# ---------------------------------------------------------------------------
# 引擎
# ---------------------------------------------------------------------------

_ENGINE: "Engine | None" = None
_ENGINE_LOCK = threading.RLock()
_INFER_LOCK = threading.RLock()


class Engine:
    """一个进程一份：加载当前档位的 int8 模型（lite 79MB / standard 601MB），首次 1–6 秒。"""

    def __init__(self, folder: Path | None = None):
        self.folder = folder or model_dir()
        self.source = None
        self.target = None
        self.threads = max(1, min(4, os.cpu_count() or 2))
        self.load_seconds = 0.0
        self._load()

    def _load(self) -> None:
        import ctranslate2
        import sentencepiece as spm

        started = time.time()
        if MODEL_STYLE == "marian":
            self.source = spm.SentencePieceProcessor(model_file=str(self.folder / "source.spm"))
            self.target = spm.SentencePieceProcessor(model_file=str(self.folder / "target.spm"))
        else:
            self.source = spm.SentencePieceProcessor(model_file=str(self.folder / "sentencepiece.bpe.model"))
            self.target = self.source  # NLLB 多语共享一张词表
        self.translator = ctranslate2.Translator(
            str(self.folder),
            device="cpu",
            compute_type="int8",
            inter_threads=1,
            intra_threads=self.threads,
        )
        self.load_seconds = time.time() - started

    # ------------------------------------------------------------------
    def _encode(self, text: str) -> list[str]:
        tokens = list(self.source.encode(text, out_type=str))
        if MODEL_STYLE == "marian":
            # Marian 训练时源句以 </s> 收尾，漏掉它会退化成重复循环（实测过）
            return tokens + ["</s>"]
        return [SRC_LANG] + tokens + ["</s>"]

    def _decode(self, tokens: list[str]) -> str:
        if MODEL_STYLE == "marian":
            keep = [t for t in tokens if t not in ("</s>", "<s>", "<pad>")]
            return self.target.decode_pieces(keep)
        if tokens and tokens[0] == TGT_LANG:
            tokens = tokens[1:]
        return self.target.decode([t for t in tokens if t not in ("</s>", "<s>")])

    def translate(self, texts: list[str], beam: int = DEFAULT_BEAM,
                  progress: Callable[[int, int], None] | None = None) -> list[str]:
        """批量翻译，按 MAX_BATCH 分批；单批失败会降级重试。"""
        if MODEL_STYLE == "marian" and beam == DEFAULT_BEAM:
            beam = 4  # 小模型靠 beam 补一点质量，实测 2 会明显更生硬
        out: list[str] = [""] * len(texts)
        todo = [(i, t) for i, t in enumerate(texts) if t.strip()]
        if not todo:
            return out
        total = len(todo)
        done = 0
        for start in range(0, total, MAX_BATCH):
            chunk = todo[start:start + MAX_BATCH]
            pieces = self._run([t for _, t in chunk], beam)
            for (idx, _), piece in zip(chunk, pieces):
                out[idx] = piece
            done += len(chunk)
            if progress is not None:
                progress(done, total)
        return out

    def _run(self, texts: list[str], beam: int) -> list[str]:
        with _INFER_LOCK:
            try:
                return self._batch(texts, beam, MAX_BATCH)
            except Exception:  # noqa: BLE001 - 批太大偶尔会 OOM，降级逐句
                if len(texts) > 1:
                    half = max(1, len(texts) // 2)
                    return self._run(texts[:half], beam) + self._run(texts[half:], beam)
                return self._batch(texts, beam, 1)

    def _batch(self, texts: list[str], beam: int, batch: int) -> list[str]:
        encoded = [self._encode(t) for t in texts]
        longest = max(len(tokens) for tokens in encoded)
        limit = min(MAX_DECODING, max(64, int(longest * 2.4) + 32))
        kwargs: dict = {
            "beam_size": beam,
            "max_batch_size": batch,
            "batch_type": "examples",
            "max_decoding_length": limit,
        }
        if MODEL_STYLE != "marian":
            kwargs["target_prefix"] = [[TGT_LANG]] * len(encoded)  # NLLB 用前缀指定目标语言
        results = self.translator.translate_batch(encoded, **kwargs)
        out = []
        for result in results:
            text = self._decode(result.hypotheses[0])
            out.append(polish(text))
        return out


def get_engine() -> Engine:
    """懒加载单例；模型缺失或缺依赖时抛 NmtError。"""
    global _ENGINE
    ok, reason = available()
    if not ok:
        raise NmtError(reason)
    with _ENGINE_LOCK:
        if _ENGINE is None:
            _ENGINE = Engine()
        return _ENGINE


def reset_engine() -> None:
    global _ENGINE
    with _ENGINE_LOCK:
        _ENGINE = None


# ---------------------------------------------------------------------------
# 高层接口
# ---------------------------------------------------------------------------


def looks_chinese(text: str) -> bool:
    if not text:
        return True
    cn = len(re.findall(rf"[{_CN}]", text))
    return cn >= max(4, len(text) * 0.08)


def _translatable(sentence: str) -> bool:
    """句子里除了占位符之外还有两个以上连续英文字母，才值得送去翻译。

    单独一个 ``[[3]]`` 送进模型时方括号会被吃掉（变成 " 3 "），所以这种句子原样保留。
    """
    plain = _PLACEHOLDER.sub(" ", sentence)
    plain = re.sub(r"[^A-Za-z]", "", plain)
    return len(plain) >= 2


def translate_lines(texts: list[str], names: list[str] | None = None,
                    progress: Callable[[int, int], None] | None = None,
                    beam: int = DEFAULT_BEAM) -> list[str]:
    """逐行翻译（每行内部按句切、再合回），保留已是中文 / 纯标记的原文。"""
    engine = get_engine()
    names = [n for n in (names or []) if n]

    rows: list[tuple[list[str], list[str]] | None] = []   # (句子列表, stash)
    jobs: list[str] = []
    slots: list[tuple[int, int]] = []
    for text in texts:
        if not text.strip() or looks_chinese(text):
            rows.append(None)
            continue
        stash: list[str] = []
        body = _protect_names(text, stash, names)
        sentences = [_to_bracket(part)
                     for sent in split_sentences(body) for part in _split_long(sent)]
        rows.append((sentences, stash))
        for position, sentence in enumerate(sentences):
            if _translatable(sentence):
                jobs.append(sentence)
                slots.append((len(rows) - 1, position))

    translated = engine.translate(jobs, beam=beam, progress=progress) if jobs else []
    filled: dict[tuple[int, int], str] = dict(zip(slots, translated))

    out: list[str] = []
    for idx, row in enumerate(rows):
        if row is None:
            out.append(texts[idx])
            continue
        sentences, stash = row
        joined = "".join(
            filled.get((idx, position), sentence) for position, sentence in enumerate(sentences)
        )
        out.append(_close_sentence(texts[idx], _finish(_from_bracket(joined, stash))))
    return out


def translate_text(text: str, names: list[str] | None = None) -> str:
    """单段文本（简介、一句话）。"""
    text = (text or "").strip()
    if not text:
        return ""
    if looks_chinese(text):
        return text
    return translate_lines([text], names)[0]


# 标记保护函数可以外部注入：单文件版里 translate 和 nmt 在同一份源码里，
# 直接复用它的 _protect，避免两份实现不一致。
_PROTECT_HOOK = None


def set_protect(fn) -> None:
    global _PROTECT_HOOK
    _PROTECT_HOOK = fn


_MD_LINE = re.compile(r"^(\s*)(#{1,6}\s+|[-*+]\s+|\d+\.\s+|>\s*)?(.*)$")
_MD_TABLE_SEP = re.compile(r"^\s*\|?[\s:|-]{3,}\|?\s*$")


def translate_markdown(markdown: str, names: list[str] | None = None,
                       progress: Callable[[int, int], None] | None = None,
                       limit: int = 12000) -> str:
    """README / Markdown → 中文，保留结构、代码块、链接。"""
    protect = _PROTECT_HOOK
    if protect is None:
        from .translate import _protect as protect  # 复用已有的标记保护

    source = (markdown or "")[:limit]
    if not source.strip():
        return ""
    body, stash = protect(source)
    body = _protect_names(body, stash, [n for n in (names or []) if n])

    lines = body.split("\n")
    plan: list[int] = []          # 需要翻译的行号
    line_jobs: list[list[str]] = []  # 每行要翻的句子
    for number, line in enumerate(lines):
        if not line.strip():
            continue
        stripped = line.strip()
        if stripped.startswith(("|", "```", "~~~")) or _MD_TABLE_SEP.match(stripped):
            continue
        if "![" in stripped:  # 徽章 / 图片行：结构太脆，翻它容易把链接拼坏，原样保留
            continue
        if "][" in stripped:  # 引用式链接 [文字][id]，翻文字会把 id 一起翻掉，整行跳过
            continue
        if re.match(r"^\s{4,}\S", line):  # 缩进代码块
            continue
        head = _MD_LINE.match(line)
        if not head:
            continue
        lead, marker, core = head.group(1), head.group(2) or "", head.group(3) or ""
        plain = re.sub(rf"{TOKEN_PREFIX}\s*\d+|\x00\s*\d+\s*\x00", "", core, flags=re.IGNORECASE).strip()
        if len(plain) < 2 or looks_chinese(plain):
            continue
        if not re.search(r"[A-Za-z]{2}", plain):
            continue
        if marker.startswith("#"):
            fixed = _HEADING_FIX.get(re.sub(r"[^A-Za-z ]", "", plain).strip().lower())
            if fixed:
                lines[number] = f"{lead}{marker}{fixed}"
                continue
        sentences = [_to_bracket(piece)
                     for sent in split_sentences(core) for piece in _split_long(sent)]
        sentences = [piece for piece in sentences if _translatable(piece)]
        if not sentences:
            continue
        plan.append(number)
        line_jobs.append(sentences)

    flat: list[str] = []
    spans: list[tuple[int, int]] = []
    for sentences in line_jobs:
        start = len(flat)
        flat.extend(sentences)
        spans.append((start, len(flat)))

    if not flat:
        return _finish(_from_bracket("\n".join(lines), stash))

    engine = get_engine()
    translated = engine.translate(flat, progress=progress)

    result = list(lines)
    checkpoints = list(zip(plan, line_jobs, spans))
    if progress is not None:
        progress(0, len(checkpoints))  # 进入逐行校验阶段
    for index, (number, sentences, (start, end)) in enumerate(checkpoints):
        head = _MD_LINE.match(lines[number])
        lead, marker = head.group(1), head.group(2) or ""
        joined = "".join(translated[start:end])
        if marker.startswith("#"):
            joined = joined.split("。")[0]
        candidate = f"{lead}{marker}{joined}"
        if not _same_shape(lines[number], candidate):
            # 结构被翻坏了（丢括号、吃占位），单独再译一次；还不行就保留原句，宁可英文也不破坏文档
            retry = engine.translate(sentences, beam=4)
            joined = "".join(retry)
            if marker.startswith("#"):
                joined = joined.split("。")[0]
            candidate = f"{lead}{marker}{joined}"
            if not _same_shape(lines[number], candidate):
                candidate = _link_texts_only(engine, lines[number]) or lines[number]
        result[number] = _close_sentence(lines[number], candidate)
        if progress is not None:
            progress(index + 1, len(checkpoints))

    return _finish(_from_bracket("\n".join(result), stash))


_LINK_BITS = re.compile(r"(!?\[)([^\]\n]{1,120})(\]\([^)\n]{0,300}\))")


def _link_texts_only(engine: "Engine", line: str) -> str | None:
    """结构翻坏了时的第二选择：只翻链接里显示的文字，链接骨架一个字都不动。

    目录、导航、链接清单用这个就够；正文长句就放弃（返回 None 保留英文原句）。
    """
    bits = list(_LINK_BITS.finditer(line))
    if not bits:
        return None
    rest = _LINK_BITS.sub("", line)
    rest = re.sub(r"\{\s*\d+\s*\}|ZQX\s*\d+|\x00\s*\d+\s*\x00", " ", rest)
    words = len(re.findall(r"[A-Za-z]{2,}", rest))
    if len(bits) < 2 and words > 4:
        return None
    texts = [_to_bracket(bit.group(2)) for bit in bits]
    translated = engine.translate(texts, beam=2)
    pieces: list[str] = []
    index = 0
    for bit, zh in zip(bits, translated):
        pieces.append(line[index:bit.start()])
        pieces.append(f"{bit.group(1)}{zh or bit.group(2)}{bit.group(3)}")
        index = bit.end()
    pieces.append(line[index:])
    return "".join(pieces)


def _placeholder_ids(text: str) -> list[str]:
    return [a or b or c for a, b, c in _PLACEHOLDER.findall(text)]


def _same_shape(before: str, after: str) -> bool:
    """结构自检：占位符（链接、代码、URL）一个不少，markdown 链接不多不少。"""
    if _placeholder_ids(before) != _placeholder_ids(after):
        return False
    return before.count("](") == after.count("](")


# 模块导入时就按设置把档位定好，后面的 MODEL_* 常量才是对的
activate_tier()

__all__ = [
    "MODEL_ID", "MODEL_TITLE", "MODEL_MB", "MODEL_BYTES", "NmtError",
    "TIERS", "MODEL_TIER", "MODEL_STYLE", "activate_tier", "resolve_tier",
    "pref_tier", "tier_installed", "tier_folder",
    "available", "status", "is_installed", "model_dir", "remove_model", "import_folder",
    "download", "pick_source", "get_engine", "reset_engine", "Engine", "set_protect",
    "translate_text", "translate_lines", "translate_markdown", "looks_chinese", "polish",
]


# ---------------------------------------------------------------------------
# 命令行：下载 / 状态 / 导入模型
# ---------------------------------------------------------------------------


def _cli(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="nmt", description="内置翻译模型（NLLB-200 600M int8）管理")
    parser.add_argument("--download", action="store_true", help="下载模型（默认轻量 79 MB，支持断点续传）")
    parser.add_argument("--status", action="store_true", help="查看模型状态")
    parser.add_argument("--import", dest="import_dir", help="从本地目录导入模型")
    parser.add_argument("--remove", action="store_true", help="删除已下载的模型")
    parser.add_argument("--proxy", default="", help="下载时使用的代理，如 http://127.0.0.1:7890")
    parser.add_argument("--translate", help="直接用内置模型翻译一句话")
    args = parser.parse_args(argv)

    if args.status or not any((args.download, args.import_dir, args.remove, args.translate)):
        info = status()
        print(f"模型：{info['title']}（{info['quant']}）")
        print(f"目录：{info['dir']}")
        print(f"状态：{'已就绪' if info['ready'] else info['reason']}")
        print(f"体积：{info['installed_bytes'] / 1024 / 1024:.0f} MB / {info['mb']} MB")
        print(f"推理库：{'已安装' if info['deps_ok'] else '未安装（pip install ctranslate2 sentencepiece）'}")
        return 0 if info["ready"] else 1

    try:
        if args.translate:
            print(translate_text(args.translate))
            return 0
        if args.import_dir:
            import_folder(args.import_dir)
            print(f"已导入到 {model_dir()}")
            return 0
        if args.remove:
            print(f"已删除，释放 {remove_model()} MB")
            return 0
        if args.download:
            last = {"percent": -1}

            def show(done: int, total: int, label: str) -> None:
                percent = int(done * 100 / max(1, total))
                if percent != last["percent"]:
                    last["percent"] = percent
                    print(f"\r{percent:3d}%  {done / 1024 / 1024:7.1f} / {total / 1024 / 1024:.0f} MB  {label}",
                          end="", flush=True)

            label, folder = download(progress=show, proxy=args.proxy)
            print(f"\n完成（来源 {label}）：{folder}")
            return 0
    except NmtError as exc:
        print(f"失败：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
