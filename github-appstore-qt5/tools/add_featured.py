"""把「编辑精选」的仓库补进内置目录（目录是按 topic 抓的，个别精选项目没打这些 topic）。

    python tools/add_featured.py [--api https://gh-proxy.com/https://api.github.com]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ghas.constants import FEATURED_REPOS  # noqa: E402

CATALOG = ROOT / "ghas" / "data" / "catalog.json"


def classify(topics, desc: str) -> list[str]:
    sys.path.insert(0, str(ROOT / "tools"))
    from build_catalog import classify as _classify  # type: ignore

    return _classify(topics, desc)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="https://gh-proxy.com/https://api.github.com")
    args = ap.parse_args()

    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    apps = data.get("apps") or []
    have = {a["full_name"].lower() for a in apps}
    session = requests.Session()
    session.headers.update({"User-Agent": "ghas-catalog", "Accept": "application/vnd.github+json"})

    added = 0
    for name in FEATURED_REPOS:
        if name.lower() in have:
            continue
        try:
            resp = session.get(f"{args.api}/repos/{name}", timeout=25)
            if resp.status_code != 200:
                print(f"  {name}: HTTP {resp.status_code}", file=sys.stderr)
                continue
            item = resp.json()
        except requests.RequestException as exc:
            print(f"  {name}: {exc}", file=sys.stderr)
            continue
        topics = item.get("topics") or []
        desc = (item.get("description") or "").strip()[:180]
        apps.append(
            {
                "full_name": item.get("full_name"),
                "name": item.get("name"),
                "owner": (item.get("owner") or {}).get("login"),
                "desc": desc,
                "stars": item.get("stargazers_count") or 0,
                "forks": item.get("forks_count") or 0,
                "lang": item.get("language") or "",
                "topics": topics[:8],
                "license": ((item.get("license") or {}).get("spdx_id") or ""),
                "avatar": (item.get("owner") or {}).get("avatar_url") or "",
                "pushed": (item.get("pushed_at") or "")[:10],
                "cats": classify(topics, desc),
            }
        )
        have.add(name.lower())
        added += 1
        print(f"  + {name}")

    apps.sort(key=lambda a: -(a.get("stars") or 0))
    data["apps"] = apps
    data["count"] = len(apps)
    CATALOG.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"added {added}, total {len(apps)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
