"""把 ghas/translate.py + ghas/nmt.py 合成一个能单独拿走运行的文件。

    python3 tools/build_standalone.py

产物：translate_standalone.py（放在项目根，和 run.py 同级）。
它自带内置翻译模型（NLLB-200 600M int8）的完整逻辑，不再需要 ghas 包：

    python translate_standalone.py "A modern video player for macOS."
    python translate_standalone.py --file README.md --out 中文.md
    python translate_standalone.py --download-model      # 首次用之前下模型（约 601 MB）
    python translate_standalone.py --model-status
    python translate_standalone.py --provider offline "…"  # 应急：词表模式
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "translate_standalone.py"

HEADER = '''#!/usr/bin/env python3
"""把英文简介 / README 翻成中文 —— 单文件版（内置神经翻译模型 + 词表兜底）。

内置模型：NLLB-200 distilled 600M 的 CTranslate2 int8 版本，本地 CPU 推理，
不联网、不需要任何 API Key。首次使用前下载一次（约 601 MB）。

    python translate_standalone.py "A modern video player for macOS."
    python translate_standalone.py --file README.md --out 中文.md
    python translate_standalone.py --download-model       # 下载模型（断点续传）
    python translate_standalone.py --model-status
    python translate_standalone.py --provider offline "Self-hosted file transfer."

依赖（模型模式）：pip install ctranslate2 sentencepiece
词表模式（--provider offline）零依赖。
"""

from __future__ import annotations

import sys
import types
'''

STUBS = '''
# ---- 内联模块的最小依赖桩：让 nmt.py 在没有包结构时也能跑 ----
_g_config = types.ModuleType("ghas_config_stub")


def _stub_home_dir():
    from pathlib import Path
    import os

    base = os.environ.get("GHAS_HOME")
    path = Path(base) if base else Path.home() / ".github-appstore"
    path.mkdir(parents=True, exist_ok=True)
    return path


_g_config.home_dir = _stub_home_dir
_g_config.USER_AGENT = "github-appstore-standalone/1.0"
sys.modules["ghas_config_stub"] = _g_config

_g_protect = types.ModuleType("ghas_protect_stub")
_g_protect._protect = lambda text: (text, [])
sys.modules["ghas_protect_stub"] = _g_protect

'''

BOOT = '''
_nmt_module = types.ModuleType("nmt")
_nmt_module.__dict__["__name__"] = "nmt"
exec(compile(_NMT_SOURCE, "nmt.py", "exec"), _nmt_module.__dict__)
sys.modules.setdefault("nmt", _nmt_module)

'''

FOOTER = '''

if _nmt_module is not None:
    _nmt_module.set_protect(_protect)


if __name__ == "__main__":
    raise SystemExit(_main())
'''


def strip_future(source: str) -> str:
    return source.replace("from __future__ import annotations\n", "", 1)


def strip_main(source: str) -> str:
    marker = 'if __name__ == "__main__":'
    index = source.find(marker)
    return source[:index].rstrip() + "\n" if index > 0 else source


def main() -> int:
    nmt_body = strip_future((ROOT / "ghas" / "nmt.py").read_text(encoding="utf-8"))
    tr_body = strip_future(strip_main((ROOT / "ghas" / "translate.py").read_text(encoding="utf-8")))

    nmt_body = nmt_body.replace("from .config import home_dir", "from ghas_config_stub import home_dir")
    nmt_body = nmt_body.replace("from .constants import USER_AGENT", "from ghas_config_stub import USER_AGENT")
    nmt_body = nmt_body.replace(
        "from .translate import _protect as protect", "from ghas_protect_stub import _protect as protect"
    )

    if "'''" in nmt_body:
        raise SystemExit("nmt.py 里出现了三连单引号，换一种内嵌方式")
    if "_NMT_SOURCE = r'''" in nmt_body:
        raise SystemExit("冲突")

    text = (
        HEADER
        + STUBS
        + "\n# ---- 内置模型代码（ghas/nmt.py 原样内嵌）----\n_NMT_SOURCE = r'''\n"
        + nmt_body
        + "'''\n"
        + BOOT
        + "\n# ===== 翻译后端（ghas/translate.py 原样内嵌）=====\n"
        + tr_body
        + FOOTER
    )
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    OUT.write_text(text, encoding="utf-8")
    print(f"写出 {OUT}（{OUT.stat().st_size / 1024:.0f} KB，{text.count(chr(10))} 行）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
