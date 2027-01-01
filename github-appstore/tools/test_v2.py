"""功能测试：翻译链路（本地 mock 服务）、上新节拍、目录查询、发布页写入。"""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HOME = Path("/tmp/ghas_t2")
HOME.mkdir(parents=True, exist_ok=True)
os.environ["GHAS_HOME"] = str(HOME)

PORT = 18731


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        text = (body.get("messages") or [{}])[-1].get("content", "")
        payload = {
            "choices": [
                {"message": {"role": "assistant", "content": f"中文译文[{len(text)}字]：" + text[:18]}}
            ]
        }
        raw = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_args):
        pass


server = HTTPServer(("127.0.0.1", PORT), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from ghas.catalog import Arrivals, Catalog  # noqa: E402
from ghas.config import Settings  # noqa: E402
from ghas.translate import Translator, chunk_text, looks_chinese  # noqa: E402

cfg = Settings.load()
cfg.translate_provider = "openai"
cfg.translate_base = f"http://127.0.0.1:{PORT}/v1"
cfg.translate_key = "test-key"
cfg.translate_model = "mock-model"
cfg.api_mode = "auto"
cfg.save()

# ---------------------------------------------------------------- 1 翻译
tr = Translator(cfg)
out = tr.translate("A modern video player for macOS.")
print("translate:", out)
assert "中文译文" in out, out
again = tr.translate("A modern video player for macOS.")
print("cache hit:", again == out)
long_text = "\n\n".join(["This is a long paragraph about file transfer." * 12] * 6)
chunks = chunk_text(long_text)
print("chunks:", len(chunks), "max", max(len(c) for c in chunks))
zh = tr.translate_long(long_text)
print("long translated:", len(zh), "chars")
print("looks_chinese:", looks_chinese("这是一个中文句子，用来测试语言判定。"), looks_chinese("hello world"))

# ---------------------------------------------------------------- 1b 词表兜底（应急用，不联网、零依赖）
from ghas.translate import translate_offline  # noqa: E402

cases = [
    ("A modern video player for macOS.", "播放器"),
    ("LocalSend is a free, open-source app that allows you to share files with nearby devices.", "共享"),
    ("## Features\n- Cross-platform\n- No account required", "无需账号"),
]
for src, must in cases:
    out = translate_offline(src)
    assert must in out, (src, out)
    print("offline:", out.replace("\n", " / "))
# 链接地址与代码块必须原样保留
keep = translate_offline("Read [the docs](https://example.com/docs/readme.md) first.\n\n```bash\nnpm install app\n```")
assert "https://example.com/docs/readme.md" in keep and "npm install app" in keep, keep
print("offline keeps links & code:", True)
assert Settings().translate_provider == "nmt"  # 新装默认用内置翻译模型（本地推理）
print("default provider:", Settings().translate_provider)

# ---------------------------------------------------------------- 2 目录
cat = Catalog()
print("catalog:", cat.count, "generated:", cat.generated_at)
for cat_key in ("dev", "ai", "media", "office", "system", "network", "security", "design", "game", "edu"):
    print(f"  {cat_key}: {len(cat.query(cat_key))}")
print("featured:", len(cat.featured()), "missing:", cat.featured_missing())
top = cat.query("all", "stars", limit=3)
print("top3:", [f"{r.full_name}({r.stars})" for r in top])
print("search 'player':", len(cat.query("all", "stars", "player")))
print("cat of", top[0].full_name, "->", cat.categories_of(top[0]))

# ---------------------------------------------------------------- 3 上新
state_file = HOME / "arrivals.json"
state_file.unlink(missing_ok=True)
arr = Arrivals(cat)
print("pending(before):", arr.pending())
added = arr.tick()
print("tick1 added:", added, "items:", len(arr.items))
print("recent:", [(r.full_name, at[:10]) for r, at in arr.recent(4)])
print("pending(after):", round(arr.pending() / 3600, 2), "h")
added2 = arr.tick()
print("tick2 (还没到 15 小时):", added2)

# 把时间拨回 16 小时，模拟到点
data = json.loads(state_file.read_text())
data["last_at"] -= 16 * 3600
state_file.write_text(json.dumps(data))
arr2 = Arrivals(cat)
n = arr2.tick()
print("catchup added:", n, "total items:", len(arr2.items))
assert n >= 2, n

# ---------------------------------------------------------------- 4 发布清单
from ghas.ui.page_publish import PublishedApp, _parse_full_name, load_published, save_published  # noqa: E402

print("parse:", _parse_full_name("https://github.com/localsend/localsend"), "|", _parse_full_name("foo/bar.git"))
sample = [
    PublishedApp(full_name="localsend/localsend", name="localsend", category="network", note="局域网传文件"),
    PublishedApp(full_name="obsproject/obs-studio", name="obs-studio", category="media"),
]
save_published(sample)
back = load_published()
print("published roundtrip:", [a.full_name for a in back])

server.shutdown()
print("done")
