import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, PAD = 640, 400, 26
CW, CH = W + PAD * 2, H + PAD * 2          # 692 x 452
REG = "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"
if not os.path.exists(REG):
    REG = "/home/user/tmp/wineprefix/drive_c/windows/Fonts/wqy.ttf"
BOLD = REG

def F(sz, bold=False):
    f = ImageFont.truetype(REG, sz)
    return f

GREEN = (45, 164, 78, 255)
INK = (27, 31, 35, 255)
GREY = (87, 96, 106, 255)
MUTED = (139, 148, 158, 255)
LINE = (216, 222, 228, 255)
TRACK = (236, 239, 242, 255)

def rrect(d, box, r, fill, outline=None, w=1):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=w)

def text(d, xy, s, sz, fill, anchor="mm", bold=False):
    f = F(sz)
    if bold:  # 模拟粗体
        for dx in (-0.6, 0, 0.6):
            d.text((xy[0] + dx, xy[1]), s, font=f, fill=fill, anchor=anchor)
    else:
        d.text(xy, s, font=f, fill=fill, anchor=anchor)

def logo(img, cx, cy, size):
    lg = Image.open("/home/user/tmp/inst/res/logo.png").convert("RGBA")
    lg = lg.resize((size, size), Image.LANCZOS)
    img.alpha_composite(lg, (int(cx - size / 2), int(cy - size / 2)))

def frame(bg=(120, 133, 148, 255)):
    img = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    # 卡片阴影
    sh = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sh)
    ds.rounded_rectangle((PAD - 4, PAD + 6, PAD + W + 4, PAD + H + 12), radius=22,
                         fill=(0, 0, 0, 90))
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    img.alpha_composite(sh)
    d = ImageDraw.Draw(img)
    rrect(d, (PAD, PAD, PAD + W, PAD + H), 18, (255, 255, 255, 255))
    return img, d

def chrome(img, d):
    # 右上：语言下拉 + 最小化 + 关闭
    d.rounded_rectangle((466, 36, 580, 66), radius=8, fill=(255, 255, 255, 255),
                        outline=LINE, width=1)
    text(d, (524, 51), "中文（简体）", 12, GREY)
    d.line([(562, 49), (567, 54), (572, 49)], fill=(120, 128, 136, 255), width=2)
    # 最小化
    d.line([(596, 52), (610, 52)], fill=(120, 128, 136, 255), width=2)
    # 关闭
    d.line([(629, 48), (641, 60)], fill=(120, 128, 136, 255), width=2)
    d.line([(641, 48), (629, 60)], fill=(120, 128, 136, 255), width=2)

def page_welcome():
    img, d = frame()
    chrome(img, d)
    logo(img, PAD + W / 2, PAD + 116, 84)
    text(d, (PAD + W / 2, PAD + 168 + 20), "GitHub App Store", 28, INK, bold=True)
    text(d, (PAD + W / 2, PAD + 206 + 13), "把 GitHub 变成应用商店", 15, GREY)
    # 安装按钮
    d.rounded_rectangle((PAD + W / 2 - 70, PAD + 236, PAD + W / 2 + 70, PAD + 280),
                        radius=20, fill=GREEN)
    text(d, (PAD + W / 2, PAD + 258), "安装", 15, (255, 255, 255, 255), bold=True)
    # 自定义路径勾选（未勾选态）
    d.rounded_rectangle((PAD + 28, PAD + H - 56 + 3, PAD + 45, PAD + H - 56 + 20),
                        radius=4, fill=(255, 255, 255, 255), outline=(199, 206, 214, 255))
    text(d, (PAD + 28 + 26, PAD + H - 56 + 12), "自定义安装位置", 13, (58, 64, 70, 255),
         anchor="lm")
    text(d, (PAD + 24, PAD + H - 30 + 10), r"C:\Users\你\AppData\Local\Programs\GitHub App Store",
         12, MUTED, anchor="lm")
    return img

def page_progress(pct=79):
    img, d = frame()
    logo(img, PAD + W / 2, PAD + 96, 62)
    bx0, by0, bx1 = PAD + 56, PAD + 186, PAD + W - 56
    d.rounded_rectangle((bx0, by0, bx1, by0 + 10), radius=5, fill=TRACK)
    d.rounded_rectangle((bx0, by0, bx0 + (bx1 - bx0) * pct / 100, by0 + 10), radius=5, fill=GREEN)
    text(d, (bx1 - 10, PAD + 212), f"{pct}%", 12, GREEN, anchor="rm", bold=True)
    text(d, (PAD + W / 2, PAD + 224 + 13), "正在安装…", 13, (58, 64, 70, 255))
    text(d, (PAD + W / 2, PAD + 306 + 11), "本程序基于 Python", 11, (154, 162, 172, 255))
    return img

def label(img, s):
    out = Image.new("RGBA", (img.width, img.height + 34), (0, 0, 0, 0))
    out.alpha_composite(img, (0, 34))
    d = ImageDraw.Draw(out)
    text(d, (img.width / 2, 16), s, 14, (255, 255, 255, 230))
    return out

bg = Image.new("RGBA", (1, 1), (110, 124, 140, 255))
a = label(page_welcome(), "欢迎页")
b = label(page_progress(), "安装进度页")

gap = 26
canvas = Image.new("RGBA", (a.width + b.width + gap * 2, a.height + gap * 2), (108, 122, 138, 255))
canvas.alpha_composite(a, (gap, gap))
canvas.alpha_composite(b, (gap * 2 + a.width, gap))
os.makedirs("/home/user/Doubao/chats/38463145949280514/.shots", exist_ok=True)
out = "/home/user/Doubao/chats/38463145949280514/.shots/v1.3.3_installer.png"
canvas.convert("RGB").save(out, quality=95)
print(out, canvas.size)
