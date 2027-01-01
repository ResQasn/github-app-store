"""reStructuredText → HTML 的轻量转换（只为 README 服务）。

GitHub 上不少老牌项目（OBS Studio、部分 Python 工具）的 README 是 .rst，不是 Markdown。
以前一律按 Markdown 渲染，页面上就出现 `.. image:: https://...`、`:alt:`、`=====` 这些源码，
用户看到的就是「跟写代码似的」，图也出不来。

这里只实现 README 里真正会用到的那一小撮语法：标题、段落、列表、行内代码、链接、
`.. image::` 指令、`.. _name: url` 链接定义、`::` 代码块、简单的行内强调。
不做表格/脚注/替换定义这些冷门玩意，遇到就当普通文本。
"""

from __future__ import annotations

import html
import re

_RST_HINT = re.compile(r"(^\.\. (image|figure|note|warning|_)\s*::?|^\s*\.\. _[^:]+:|\n[=\-~^]{4,}\n)", re.M)
_ADORN = re.compile(r"^([=\-~^\"'#*+])\1{2,}\s*$")


def looks_like_rst(text: str) -> bool:
    """粗判一段 README 是不是 RST。"""
    if not text:
        return False
    if "```" in text:  # 有围栏代码块，基本是 Markdown
        return False
    head = text[:6000]
    if re.search(r"^#{1,4}\s+\S", head, re.M):  # Markdown 标题
        return False
    hits = len(_RST_HINT.findall(head))
    return hits >= 2 or (".. image::" in head or ".. figure::" in head)


def _inline(text: str) -> str:
    """行内语法：`a <url>`_ 、``code`` 、**粗**、*斜* 。"""
    # `文字 <url>`_ 的显式写法（escape 之后尖括号已变成 &lt; &gt;）
    text = re.sub(
        r"`([^`]+?)\s*&lt;([^&]+?)&gt;`__?",
        lambda m: f'<a href="{html.escape(html.unescape(m.group(2)).strip())}">'
                  f'{m.group(1).strip()}</a>',
        text,
    )
    # 隐式写法：`一些文字 <url>` 里的地址不该露在正文里，只留锚文本
    text = re.sub(
        r"(?<![\w>`])([A-Za-z0-9\u4e00-\u9fff][^<>`]*?)\s+&lt;(https?://[^&\s]+)&gt;",
        lambda m: f'<a href="{m.group(2)}">{m.group(1).strip()}</a>',
        text,
    )
    # 裸 <url>
    text = re.sub(
        r"&lt;(https?://[^&\s]+)&gt;",
        lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>',
        text,
    )
    text = re.sub(r"``([^`]+?)``", lambda m: f"<code>{m.group(1)}</code>", text)
    text = re.sub(r"\*\*([^*]+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r":\w+:`([^`]+)`", r"<code>\1</code>", text)
    return text


class _Ctx:
    def __init__(self) -> None:
        self.targets: dict[str, str] = {}


def _collect_targets(lines: list[str], ctx: _Ctx) -> list[str]:
    """先把 `.. _name: url` 收进字典并从正文里摘掉。"""
    out: list[str] = []
    for line in lines:
        match = re.match(r"^\.\. _([^:]+):\s*(\S+)\s*$", line)
        if match:
            ctx.targets[match.group(1).strip().lower()] = match.group(2)
            continue
        out.append(line)
    return out


def _image_block(lines: list[str], index: int) -> tuple[str, int]:
    """吃掉一个 `.. image::` / `.. figure::` 块（含 :alt: :target: 等选项）。"""
    head = lines[index]
    kind = "figure" if "figure::" in head else "image"
    src = head.split("::", 1)[1].strip() if "::" in head else ""
    alt = ""
    target = ""
    index += 1
    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            break
        if not line.startswith((" ", "\t")):
            break
        option = line.strip()
        if option.startswith(":alt:"):
            alt = option[5:].strip()
        elif option.startswith(":target:"):
            target = option[8:].strip()
        index += 1
    if not src:
        return "", index
    img = f'<img src="{html.escape(src)}" alt="{html.escape(alt)}">'
    if target:
        img = f'<a href="{html.escape(target)}">{img}</a>'
    return f"<p>{img}</p>", index


def to_html(text: str) -> str:
    """RST 正文 → HTML 片段（不含 <html> 外壳）。"""
    ctx = _Ctx()
    lines = _collect_targets(text.replace("\r\n", "\n").split("\n"), ctx)
    out: list[str] = []
    para: list[str] = []
    list_open = False
    i = 0

    def flush_para() -> None:
        nonlocal para
        if para:
            joined = "<br>".join(_inline(html.escape(line.strip())) for line in para if line.strip())
            if joined:
                out.append(f"<p>{joined}</p>")
            para = []

    def close_list() -> None:
        nonlocal list_open
        if list_open:
            out.append("</ul>")
            list_open = False

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # 空行
        if not stripped:
            flush_para()
            i += 1
            continue

        # 图片 / figure
        if stripped.startswith((".. image::", ".. figure::")):
            flush_para()
            close_list()
            block, i = _image_block(lines, i)
            if block:
                out.append(block)
            continue

        # 注释 / 其它指令
        if stripped.startswith(".. ") and "::" in stripped:
            flush_para()
            close_list()
            i += 1
            while i < len(lines) and lines[i].startswith((" ", "\t")):
                i += 1
            continue

        # 标题：本行是文字，下一行是 ==== / ---- 之类的装饰线
        if i + 1 < len(lines) and _ADORN.match(lines[i + 1]) and len(stripped) >= 1:
            flush_para()
            close_list()
            mark = lines[i + 1].strip()[0]
            level = {"=": 1, "-": 2, "~": 3, "^": 4}.get(mark, 4)
            out.append(f"<h{level}>{_inline(html.escape(stripped))}</h{level}>")
            i += 2
            continue

        # 装饰线本身（孤立）
        if _ADORN.match(stripped):
            flush_para()
            i += 1
            continue

        # 列表项
        item = re.match(r"^([-*+•]|\d+[.)]|#\.)\s+(.*)$", stripped)
        if item:
            flush_para()
            if not list_open:
                out.append("<ul>")
                list_open = True
            out.append(f"<li>{_inline(html.escape(item.group(2)))}</li>")
            i += 1
            continue

        # 代码块：上一段以 :: 结尾，后面跟着缩进
        if stripped.endswith("::"):
            flush_para()
            close_list()
            lead = stripped[:-2].strip()
            if lead:
                out.append(f"<p>{_inline(html.escape(lead))}:</p>")
            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1
            block: list[str] = []
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i][4:] if lines[i].startswith("    ") else lines[i].lstrip("\t "))
                i += 1
            if block:
                out.append("<pre><code>" + html.escape("\n".join(block).rstrip()) + "</code></pre>")
            continue

        close_list()
        para.append(stripped)
        i += 1

    flush_para()
    close_list()
    return "\n".join(out)


def _resolve_refs(html_text: str, ctx_targets: dict[str, str]) -> str:
    """把 `name`_ 这种引用换成真链接。"""
    def repl(match: re.Match) -> str:
        name = match.group(1).strip().lower()
        url = ctx_targets.get(name)
        return f'<a href="{html.escape(url)}">{match.group(1)}</a>' if url else match.group(0)

    return re.sub(r"`([^`<>]+?)`_(?!_)", repl, html_text)


__all__ = ["looks_like_rst", "to_html"]
