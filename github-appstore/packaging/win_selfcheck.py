"""安装后自检：确认自带的 Python 运行时与各原生依赖能加载。

安装器在装完主程序后会跑一次，结果打印到安装详情里；有问题会立刻提示，
省得装完打不开再猜。也可以自己跑：
    python.exe _selfcheck.py   （在安装目录下运行）
"""

import sys
import traceback


def main() -> int:
    lines = [f"Python {sys.version.split()[0]}"]
    try:
        import PySide6
        from PySide6 import QtCore

        lines.append(f"PySide6 {PySide6.__version__} / Qt {QtCore.__version__}")
    except Exception:  # noqa: BLE001
        print("界面库加载失败：")
        print(traceback.format_exc())
        return 1

    for name in ("requests", "markdown"):
        try:
            module = __import__(name)
            lines.append(f"{name} {getattr(module, '__version__', '?')}")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"{name} 缺失（{exc.__class__.__name__}）")

    try:
        import ctranslate2
        import numpy
        import sentencepiece

        lines.append(f"ctranslate2 {ctranslate2.__version__} / numpy {numpy.__version__}")
        lines.append("内置翻译模型可以运行")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"翻译库缺失（{exc.__class__.__name__}）：只能用词表或在线翻译")

    print(" · ".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
