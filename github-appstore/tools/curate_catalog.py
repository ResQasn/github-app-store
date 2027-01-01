"""按人工精选名单补目录（只补真正是「桌面应用」的仓库）。

    python tools/curate_catalog.py --token <PAT> [--limit 500]

为什么要有这一步：纯靠 topic 抓取会混进一大堆服务端/库（ClickHouse、supabase、
react-native-firebase…），商店里点进去没有安装包、也没有界面。
这里用一份人工挑过名单：确实有 GUI、有 Release 安装包的开源软件，
逐个用 /repos/{full_name} 校验存在性与元数据，再并进 catalog.json。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_catalog import classify  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ghas" / "data" / "catalog.json"

# 人工精选：桌面 GUI 应用（编辑器、播放器、系统工具、远程、备份、创作、游戏前端等）
CURATED = [
    # 编辑器 / IDE / 终端
    "notepad-plus-plus/notepad-plus-plus", "vscodium/vscodium", "lapce/lapce",
    "zed-industries/zed", "lite-xl/lite-xl", "Alexey-T/CudaText", "pulsar-edit/pulsar",
    "KDE/kate", "geany/geany", "neovim/neovim", "helix-editor/helix", "micro-editor/micro",
    "microsoft/terminal", "cmderdev/cmder", "Maximus5/ConEmu", "alacritty/alacritty",
    "wez/wezterm", "kovidgoyal/kitty", "Eugeny/tabby", "felixse/FluentTerminal",
    "vercel/hyper", "electerm/electerm", "jesseduffield/lazygit",
    # 输入 / 启动器 / 桌面增强
    "espanso/espanso", "AutoHotkey/AutoHotkey", "Flow-Launcher/Flow.Launcher",
    "Wox-launcher/Wox", "TranslucentTB/TranslucentTB", "Open-Shell/Open-Shell-Menu",
    "File-New-Project/EarTrumpet", "ModernFlyouts-Community/ModernFlyouts",
    "zhongyang219/TrafficMonitor", "QL-Win/QuickLook", "rizonesoft/Notepad3",
    # 文件管理 / 压缩 / 搜索
    "doublecmd/doublecmd", "FarGroup/FarManager", "files-community/Files",
    "peazip/PeaZip", "M2Team/NanaZip", "nomacs/nomacs", "d2phap/ImageGlass",
    "easymodo/qimgv", "hluk/CopyQ", "nuttyartist/notes",
    # 下载 / 同步 / 传输
    "rclone/rclone", "syncthing/syncthing", "persepolisdm/persepolis", "subhra74/xdm",
    "agalwood/Motrix", "deluge-torrent/deluge", "transmission/transmission",
    "nextcloud/desktop", "iterate-ch/cyberduck", "iteratec/cyberduck",
    "winscp/winscp", "aria2/aria2",
    # 截图 / 录屏
    "ShareX/ShareX", "greenshot/greenshot", "flameshot-org/flameshot",
    "NickeManarin/ScreenToGif", "obsproject/obs-studio", "mifi/lossless-cut",
    # 影音
    "videolan/vlc", "mpv-player/mpv", "clsid2/mpc-hc", "strawberrymusicplayer/strawberry",
    "clementine-player/Clementine", "musescore/MuseScore", "LMMS/LMMS", "ardour/ardour",
    "hydrogen-music/hydrogen", "audacity/audacity", "handbrake/HandBrake",
    "OpenShot/openshot-qt", "mltframework/shotcut", "mean00/avidemux2", "stax76/StaxRip",
    "mbunkus/mkvtoolnix", "olive-editor/olive", "th-ch/youtube-music", "nukeop/nuclear",
    "digimezzo/dopamine", "iina/iina", "yt-dlp/yt-dlp", "xbmc/xbmc",
    # 图像 / 3D / 设计
    "inkscape/inkscape", "krita/krita", "blender/blender", "FreeCAD/FreeCAD",
    "openscad/openscad", "LibreCAD/LibreCAD", "pencil2d/pencil", "synfig/synfig",
    "opentoonz/opentoonz", "NatronGitHub/Natron", "darktable-org/darktable",
    "RawTherapee/RawTherapee", "jgraph/drawio-desktop", "xournalpp/xournalpp",
    # 文档 / 笔记 / 知识库
    "calibre/calibre", "sumatrapdfreader/sumatrapdf", "johnfactotum/foliate",
    "Sigil-Ebook/Sigil", "Zettlr/Zettlr", "logseq/logseq", "siyuan-note/siyuan",
    "toeverything/AFFiNE", "standardnotes/app", "wereturtle/ghostwriter",
    "gottcode/focuswriter", "ONLYOFFICE/DesktopEditors", "freeplane/freeplane",
    "jeromerobert/pdfarranger", "KDE/okular",
    # 开发工具
    "desktop/desktop", "gitextensions/gitextensions", "TortoiseGit/TortoiseGit",
    "meldmerge/meld", "dbeaver/dbeaver", "sqlitebrowser/sqlitebrowser",
    "heidisql/HeidiSQL", "beekeeper-studio/beekeeper-studio", "Kong/insomnia",
    "usebruno/bruno", "wireshark/wireshark", "nmap/nmap", "mitmproxy/mitmproxy",
    # 远程 / 串流 / 局域网
    "rustdesk/rustdesk", "LizardByte/Sunshine", "moonlight-stream/moonlight-qt",
    "pavlobu/deskreen", "KDE/kdeconnect-kde", "FreeRDP/FreeRDP", "Remmina/remmina",
    "TigerVNC/tigervnc", "mRemoteNG/mRemoteNG", "localsend/localsend",
    # 系统 / 安全 / 备份
    "VeraCrypt/VeraCrypt", "cryptomator/cryptomator", "bleachbit/bleachbit",
    "duplicati/duplicati", "borgbase/vorta", "linuxmint/timeshift",
    "CalcProgrammer1/OpenRGB", "Rem0o/FanControl.Releases", "winsiderss/systeminformer",
    "hiyohiyo/CrystalDiskInfo", "ChrisTitusTech/winutil", "pbatard/rufus",
    "balena-io/etcher", "ventoy/Ventoy", "keepassxreboot/keepassxc", "bitwarden/clients",
    # 网络 / 代理
    "shadowsocks/shadowsocks-windows", "2dust/v2rayN", "clash-verge-rev/clash-verge-rev",
    "mihomo-party-org/mihomo-party", "hiddify/hiddify-app",
    # 游戏前端 / 模拟器
    "lutris/lutris", "Heroic-Games-Launcher/HeroicGamesLauncher",
    "JosefNemec/Playnite", "PrismLauncher/PrismLauncher", "RPCS3/rpcs3",
    "dolphin-emu/dolphin", "PCSX2/pcsx2", "libretro/RetroArch", "wine-mirror/wine",
    # 学习 / 天文 / 其他
    "Stellarium/stellarium", "CelestiaProject/Celestia",
    "signalapp/Signal-Desktop", "telegramdesktop/tdesktop",
    "mailspring/mailspring", "element-hq/element-desktop",
    "keepassxreboot/keepassxc", "obsidianmd/obsidian-releases",
    "notepad-plus-plus/Notepad3", "qownnotes/qownnotes",
    # 第二批：通讯、浏览器、媒体、科学、虚拟化
    "zulip/zulip-desktop", "rocketchat/rocket.chat.desktop", "wireapp/wire-desktop",
    "brave/brave-browser", "qutebrowser/qutebrowser", "mullvad/mullvadvpn-app",
    "FreeTube/FreeTube", "smplayer-dev/smplayer", "KDE/kdenlive", "Ultimaker/Cura",
    "prusa3d/PrusaSlicer", "arduino/arduino-ide", "thonny/thonny", "spyder-ide/spyder",
    "TeXworks/texworks", "texstudio-org/texstudio", "JabRef/jabref", "zotero/zotero",
    "digikam/digikam", "pvanaj/photoqt", "KDE/kstars", "qgis/QGIS", "JOSM/josm",
    "containers/podman-desktop", "virt-manager/virt-manager", "xiaoyifang/goldendict-ng",
    "giuspen/cherrytree", "vnotex/vnote", "anytypeio/anytype-desktop",
    "mattermost/focalboard", "gnu-octave/octave", "rstudio/rstudio",
    "fritzing/fritzing-app", "ArtifexSoftware/mupdf", "KDE/haruna",
    "openvpn/openvpn-gui", "wireguard/wireguard-windows", "tailscale/tailscale",
    "zerotier/ZeroTierOne", "schollz/croc", "gpg4win/gpg4win", "KDE/kdiff3",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default="")
    ap.add_argument("--limit", type=int, default=500)
    args = ap.parse_args()

    payload = json.loads(OUT.read_text(encoding="utf-8"))
    apps: list[dict] = payload.get("apps") or []
    known = {a.get("full_name", "").lower() for a in apps}
    started = len(apps)

    session = requests.Session()
    headers = {"User-Agent": "ghas-catalog", "Accept": "application/vnd.github+json"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token}"
    session.headers.update(headers)

    added = 0
    for full_name in CURATED:
        if added >= args.limit:
            break
        key = full_name.lower()
        if key in known:
            continue
        try:
            resp = session.get(f"https://api.github.com/repos/{full_name}", timeout=20)
            if resp.status_code != 200:
                print(f"  ✗ {full_name} ({resp.status_code})", file=sys.stderr)
                time.sleep(0.2)
                continue
            item = resp.json()
        except Exception as exc:  # noqa: BLE001
            print(f"  ✗ {full_name} ({exc})", file=sys.stderr)
            continue
        if item.get("archived") or item.get("disabled"):
            continue
        desc = (item.get("description") or "").strip()
        topics = item.get("topics") or []
        apps.append(
            {
                "full_name": item["full_name"],
                "name": item.get("name") or full_name.split("/")[-1],
                "owner": (item.get("owner") or {}).get("login") or full_name.split("/")[0],
                "desc": desc[:180] or full_name,
                "stars": item.get("stargazers_count") or 0,
                "forks": item.get("forks_count") or 0,
                "lang": item.get("language") or "",
                "topics": topics[:8],
                "license": ((item.get("license") or {}).get("spdx_id") or ""),
                "avatar": (item.get("owner") or {}).get("avatar_url") or "",
                "pushed": (item.get("pushed_at") or "")[:10],
                "cats": classify(topics, desc) or ["dev"],
            }
        )
        known.add(key)
        added += 1
        print(f"  ✓ {item['full_name']}  ★{item.get('stargazers_count')}", flush=True)
        time.sleep(0.2)

    if not added:
        print("名单里没有新增（可能都已经在目录里）")
        return 0
    apps.sort(key=lambda a: -int(a.get("stars") or 0))
    payload["apps"] = apps
    payload["count"] = len(apps)
    payload["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    payload["version"] = int(payload.get("version") or 1) + 1
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"\n精选补充 {added} 条：{started} → {len(apps)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
