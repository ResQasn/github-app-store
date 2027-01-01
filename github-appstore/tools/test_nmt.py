"""内置翻译模型（NLLB-200 distilled 600M int8）的回归测试。

    GHAS_MODELS=/tmp/models python3 tools/test_nmt.py

没装模型也能跑：会跳过翻译用例，只验证状态/依赖/降级路径。
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("GHAS_HOME", tempfile.mkdtemp(prefix="ghas_nmt_"))

from ghas import nmt  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("  ok   " if ok else "  FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


print("=" * 60)
print("1. 依赖与状态")
print("=" * 60)
deps_ok, deps_msg = nmt.deps_state()
print("  推理库就绪:", deps_ok, deps_msg or "")
st = nmt.status()
print("  模型:", st["title"], st["quant"])
print("  目录:", st["dir"])
print("  体积:", round(st["installed_bytes"] / 1024 / 1024), "/", st["mb"], "MB")
print("  可用:", st["ready"], st["reason"] or "")
check("status 字段齐全", all(k in st for k in ("dir", "title", "ready", "missing")))
check("体积常量约 601MB", 550 <= st["mb"] <= 650, str(st["mb"]))

if not st["ready"]:
    print("\n模型未就绪，跳过翻译用例。")
    print(f"装模型：python -m ghas.nmt --download    （{nmt.INSTALL_HINT}）")
    raise SystemExit(0 if not FAILS else 1)

print()
print("=" * 60)
print("2. 单句质量")
print("=" * 60)
cases = [
    ("A modern video player for macOS.", ["播放器"]),
    ("LocalSend is a free, open-source app that lets you share files with nearby devices.", ["开源"]),
    ("## Features", ["功能"]),
    ("You can download the installer from the releases page.", ["下载"]),
]
for src, words in cases:
    out = nmt.translate_text(src)
    print(f"  {src!r}\n    → {out}")
    has_han = any("\u4e00" <= ch <= "\u9fff" for ch in out)
    check(f"译出中文 {src[:24]}", has_han, out)
    check(f"含关键词 {words}", all(w in out for w in words), out)
    check("不留悬空逗号", not out.rstrip().endswith(("，", ",")), out)

print()
print("=" * 60)
print("3. Markdown 结构保护")
print("=" * 60)
doc = """# LocalSend

[![CI](https://img.shields.io/badge/ci-pass-green.svg)](https://x/actions)

LocalSend is a free, open-source app that lets you share files with nearby devices.

## Features

- [About](#about)
- Share files over the local network

You can download the installer from the [releases page](https://github.com/localsend/localsend/releases) and run it.

```bash
pip install localsend
```
"""
out = nmt.translate_markdown(doc)
print(out)
check("标题保留 #", out.startswith("# LocalSend"), out.splitlines()[:1])
check("徽章行原样", "![CI](https://img.shields.io/badge/ci-pass-green.svg)" in out)
check("链接地址不动", "https://github.com/localsend/localsend/releases" in out)
check("链接文字中文化", "[发布页面]" in out or "[发布页]" in out, out)
check("目录中文化", "[关于]" in out)
check("代码块原样", "pip install localsend" in out)
check("没有漏出占位符", nmt.TOKEN_PREFIX not in out, out)
check("没有 NUL 残留", "\x00" not in out)
check(
    "行数一致",
    len(out.split("\n")) == len(doc.split("\n")),
    f"{len(out.split(chr(10)))} vs {len(doc.split(chr(10)))}",
)

print()
print("=" * 60)
print("4. 边界")
print("=" * 60)
check("中文原样返回", nmt.translate_text("这是一个中文句子。") == "这是一个中文句子。")
check("空串返回空", nmt.translate_text("   ") == "")
sents = nmt.split_sentences("Hello world. This is v1.2.3 of the app! Is it ok?")
print("  split:", sents)
check("句切分不切版本号", any("1.2.3" in s for s in sents), str(sents))
check("polish 补空格", "中文 abc" in nmt.polish("中文abc") or "中文 abc" in nmt.polish("中文abc"))
check("Engine 单例复用", nmt.get_engine() is nmt.get_engine())
nmt.reset_engine()
check("reset 后能重建", nmt.get_engine() is not None)

print()
if FAILS:
    print(f"失败 {len(FAILS)} 项：" + "，".join(FAILS))
    raise SystemExit(1)
print("全部通过 ✓")
