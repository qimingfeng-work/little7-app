#!/usr/bin/env python3
"""生成 little7 App 图标：白底 + 贴纸风格的橙红渐变徽章（白色"7"）。

品牌元素沿用 little7-web/tools/make_logo.py：
  - 橙色 (255,122,24) -> 红色 (217,18,40) 垂直渐变
  - 圆角方块（圆角比例 0.24）+ 白色粗体 "7"
贴纸风格额外处理：
  - 徽章外圈一圈白色描边（sticker border）
  - 柔和投影（高斯模糊 + 向下偏移），营造贴纸浮在白底上的效果
  - 4 倍超采样后缩回，保证圆角/阴影边缘平滑

用法：
  python3 tools/make_app_icon.py                # 生成 1024 预览图
  python3 tools/make_app_icon.py --apply        # 生成全尺寸并输出到各平台目录
"""

import argparse
import os
import sys

import json

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---- 品牌色（与 web 端 make_logo.py 保持一致） ----
C_TOP = (255, 122, 24)   # 橙
C_BOT = (217, 18, 40)    # 红
WHITE = (255, 255, 255)

# macOS 自带 Arial Black：字形粗壮，贴纸感强；缺失时回退 DejaVu/Arial Bold
FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Black.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]

CANVAS = 1024          # 主图尺寸
SS = 4                 # 超采样倍数
BADGE_RATIO = 0.70     # 徽章占画布比例（其余空间留给白边/阴影/白底留白）
BORDER_RATIO = 0.062   # 白色贴纸描边占徽章尺寸比例
RADIUS_RATIO = 0.24    # 圆角半径比例（同 web 脚本）
SHADOW_ALPHA = 58      # 投影不透明度 0-255
SHADOW_BLUR = 0.05     # 投影模糊半径（占画布比例）
SHADOW_DY = 0.022      # 投影向下偏移（占画布比例）


def _load_font():
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return path
    sys.exit("找不到可用粗体字体，请检查 FONT_CANDIDATES")


def _vertical_gradient(size):
    """橙 -> 红垂直渐变图层。"""
    grad = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / (size - 1)
        r = int(C_TOP[0] + (C_BOT[0] - C_TOP[0]) * t)
        g = int(C_TOP[1] + (C_BOT[1] - C_TOP[1]) * t)
        b = int(C_TOP[2] + (C_BOT[2] - C_TOP[2]) * t)
        gd.line([(0, y), (size, y)], fill=(r, g, b, 255))
    return grad


def _rounded_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=radius, fill=255
    )
    return mask


def make_icon(canvas=CANVAS, style="sticker", ring="none", tilt=0):
    """生成一张 canvas×canvas 的 App 图标。

    style="sticker"  ：白底 + 白色贴纸描边 + 柔投影的贴纸风
    style="fullbleed"：橙红渐变铺满整个画布（无白底/白边/阴影），白色"7"居中
    ring （仅 fullbleed 生效）：
        "none"   不画圈，"7"直接落在渐变上
        "rect"   白色圆角矩形描边圈住"7"（贴近网站 badge 的贴纸轮廓）
        "circle" 白色圆形描边圈住"7"
    tilt：数字"7"的顺时针倾角（度）。PIL 的 rotate 正值为逆时针，故取负角。
          文字先在独立透明层按整幅画布居中，旋转后再合成，保证与白圈同心。
    """
    S = canvas * SS

    if style == "fullbleed":
        # 全出血：渐变直接铺满方形画布，圆角交给系统（iOS/启动器）裁切
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        img.paste(_vertical_gradient(S), (0, 0))
        d = ImageDraw.Draw(img)

        if ring in ("rect", "circle"):
            # 白色贴纸圈：边长占画布 66%，线宽占画布 3.2%
            ring_size = int(S * 0.66)
            ring_w = max(2, int(S * 0.032))
            rx0 = (S - ring_size) // 2
            ry0 = (S - ring_size) // 2
            x1, y1 = rx0 + ring_size - 1, ry0 + ring_size - 1
            if ring == "rect":
                # 圆角率与网站 badge 一致（0.24）
                d.rounded_rectangle(
                    [rx0, ry0, x1, y1],
                    radius=int(ring_size * RADIUS_RATIO),
                    outline=WHITE + (255,), width=ring_w,
                )
            else:
                d.ellipse([rx0, ry0, x1, y1],
                          outline=WHITE + (255,), width=ring_w)
            # "7"以圈内空间为基准排版，占圈边长 60%
            font = ImageFont.truetype(_load_font(), int(ring_size * 0.60))
        else:
            font = ImageFont.truetype(_load_font(), int(S * 0.68))

        bbox = d.textbbox((0, 0), "7", font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx = (S - tw) // 2 - bbox[0]
        ty = (S - th) // 2 - bbox[1] + int(S * 0.02)
        if tilt:
            # 独立透明层渲染文字 -> 顺时针旋转（PIL 正角为逆时针，取负）
            # expand=False 保持画布尺寸，旋转中心即画布中心，与白圈同心
            layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            ImageDraw.Draw(layer).text(
                (tx, ty), "7", font=font, fill=WHITE + (255,))
            layer = layer.rotate(-tilt, resample=Image.Resampling.BICUBIC,
                                 center=(S / 2, S / 2))
            img.alpha_composite(layer)
        else:
            d.text((tx, ty), "7", font=font, fill=WHITE + (255,))
        return img.resize((canvas, canvas), Image.Resampling.LANCZOS)

    badge = int(S * BADGE_RATIO)
    border = int(badge * BORDER_RATIO)
    radius = int(badge * RADIUS_RATIO)

    # 徽章（含白边）整体在画布中的位置：水平居中，垂直略上移以抵消投影下坠
    outer = badge + border * 2                      # 含白边的贴纸外尺寸
    x0 = (S - outer) // 2
    y0 = (S - outer) // 2 - int(S * SHADOW_DY * 0.6)

    img = Image.new("RGBA", (S, S), WHITE + (255,))

    # 1) 投影：贴纸外轮廓的黑色层 -> 高斯模糊 -> 下移
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        [x0, y0, x0 + outer - 1, y0 + outer - 1],
        radius=radius + border,
        fill=(0, 0, 0, SHADOW_ALPHA),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(S * SHADOW_BLUR)))
    img.alpha_composite(shadow, (0, int(S * SHADOW_DY)))

    # 2) 白色贴纸描边（比徽章大一圈的白色圆角方块）
    sticker = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    md = ImageDraw.Draw(sticker)
    md.rounded_rectangle(
        [x0, y0, x0 + outer - 1, y0 + outer - 1],
        radius=radius + border,
        fill=WHITE + (255,),
    )
    img.alpha_composite(sticker)

    # 3) 渐变徽章本体，贴在白边内侧
    grad = _vertical_gradient(badge)
    badge_mask = _rounded_mask(badge, radius)
    bx, by = x0 + border, y0 + border
    img.paste(grad, (bx, by), badge_mask)

    # 4) 白色 "7"，光学居中（沿用 web 脚本：字形无下延，轻微下移）
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(_load_font(), int(badge * 0.68))
    bbox = d.textbbox((0, 0), "7", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = bx + (badge - tw) // 2 - bbox[0]
    ty = by + (badge - th) // 2 - bbox[1] + int(badge * 0.02)
    d.text((tx, ty), "7", font=font, fill=WHITE + (255,))

    return img.resize((canvas, canvas), Image.Resampling.LANCZOS)


def make_preview(icon, style="sticker", ring="none"):
    """拼一张预览图：原图 + iOS 圆角裁切 + 模拟桌面，方便判断实际效果。"""
    tile = 360
    gap = 60
    label_h = 46
    W = tile * 3 + gap * 4
    H = tile + gap * 2 + label_h
    sheet = Image.new("RGBA", (W, H), (245, 245, 247, 255))
    d = ImageDraw.Draw(sheet)

    # 左：原始方图（贴纸版为白底，先画细灰边框再贴图；全出血版无边框）
    p1 = icon.resize((tile, tile), Image.Resampling.LANCZOS)
    if style == "sticker":
        d.rectangle([gap, gap, gap + tile - 1, gap + tile - 1],
                    outline=(210, 210, 215), width=2)
    sheet.paste(p1, (gap, gap))

    # 中：iOS 圆角遮罩（圆角约 22.37%）
    p2 = p1.copy()
    mask = _rounded_mask(tile, int(tile * 0.2237))
    rounded = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
    rounded.paste(p2, (0, 0), mask)
    sheet.alpha_composite(rounded, (gap * 2 + tile, gap))

    # 右：模拟手机桌面（深蓝渐变壁纸 + 图标 + 名称）
    wx = gap * 3 + tile * 2
    wallpaper = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wallpaper)
    for y in range(tile):
        t = y / (tile - 1)
        wd.line([(0, y), (tile, y)],
                fill=(int(30 + 40 * t), int(44 + 30 * t), int(76 + 60 * t), 255))
    sheet.alpha_composite(wallpaper, (wx, gap))
    home_icon = icon.resize((int(tile * 0.62),) * 2, Image.Resampling.LANCZOS)
    hm = _rounded_mask(home_icon.size[0], int(home_icon.size[0] * 0.2237))
    hr = Image.new("RGBA", home_icon.size, (0, 0, 0, 0))
    hr.paste(home_icon, (0, 0), hm)
    hx = wx + (tile - hr.size[0]) // 2
    hy = gap + int(tile * 0.12)
    sheet.alpha_composite(hr, (hx, hy))
    # CJK 字体必须真实可用，静默退回 load_default() 会重新制造豆腐块
    label_font = ImageFont.truetype(
        "/System/Library/Fonts/Hiragino Sans GB.ttc", 22, index=0
    )
    name = "Little7"
    nw = d.textlength(name, font=label_font)
    d.text((wx + (tile - nw) // 2, hy + hr.size[1] + 14),
           name, font=label_font, fill=WHITE + (255,))

    first_label = "原始方图(白底)" if style == "sticker" else "原始方图(渐变满底)"
    if ring != "none":
        ring_name = "圆角矩形白圈" if ring == "rect" else "圆形白圈"
        first_label = f"原始方图({ring_name})"
    labels = [first_label, "iOS 圆角裁切", "桌面模拟"]
    for i, text in enumerate(labels):
        lx = gap + i * (tile + gap)
        tw = d.textlength(text, font=label_font)
        d.text((lx + (tile - tw) // 2, gap + tile + 12),
               text, font=label_font, fill=(90, 90, 95, 255))
    return sheet


def make_ring_compare(canvas=CANVAS, tilt=0):
    """两方案并排对比：圆角矩形白圈 vs 圆形白圈（仅满底渐变）。"""
    tile = 460
    gap = 70
    label_h = 56
    W = tile * 2 + gap * 3
    H = tile + gap * 2 + label_h
    sheet = Image.new("RGBA", (W, H), (245, 245, 247, 255))
    d = ImageDraw.Draw(sheet)
    label_font = ImageFont.truetype(
        "/System/Library/Fonts/Hiragino Sans GB.ttc", 26, index=0
    )
    variants = [
        ("rect", "方案 A：圆角矩形白圈（贴近网站 badge）"),
        ("circle", "方案 B：圆形白圈"),
    ]
    outs = []
    for i, (ring_kind, label) in enumerate(variants):
        icon = make_icon(canvas, style="fullbleed", ring=ring_kind, tilt=tilt)
        outs.append((ring_kind, icon))
        p = icon.resize((tile, tile), Image.Resampling.LANCZOS)
        x = gap + i * (tile + gap)
        # 用 iOS 圆角遮罩呈现真实桌面观感
        mask = _rounded_mask(tile, int(tile * 0.2237))
        rounded = Image.new("RGBA", (tile, tile), (0, 0, 0, 0))
        rounded.paste(p, (0, 0), mask)
        sheet.alpha_composite(rounded, (x, gap))
        tw = d.textlength(label, font=label_font)
        d.text((x + (tile - tw) // 2, gap + tile + 16),
               label, font=label_font, fill=(70, 70, 75, 255))
    return sheet, outs


def export_platforms(master_rgb, project_root):
    """从 1024 RGB 母版一次性 LANCZOS 缩到各平台实际需要的尺寸并写入。

    目标清单全部来自项目现有资源（不凭记忆硬编码）：
      - Android：5 个 mipmap 密度的 ic_launcher.png（48/72/96/144/192）
      - iOS：读 AppIcon.appiconset/Contents.json，按 size×scale 逐项生成，
             保存为无 alpha 的 RGB PNG（App Store 拒收透明图标）
      - OHOS：module.json5/app.json5 引用的 media 图标 + ohosTest 同款
    返回写入文件路径列表。
    """
    written = []

    def save_resized(size, path, rgb_only=False):
        out = master_rgb.resize((size, size), Image.Resampling.LANCZOS)
        if not rgb_only:
            out = out.convert("RGBA")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        out.save(path, "PNG")
        written.append(path)

    # ---- Android：密度 -> 边长（与 Flutter 模板 mipmap 一致） ----
    android_sizes = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    res_dir = os.path.join(project_root, "android/app/src/main/res")
    for bucket, size in android_sizes.items():
        save_resized(size, os.path.join(res_dir, bucket, "ic_launcher.png"))

    # ---- iOS：以 Contents.json 为权威清单，解析 "20x20" * "2x" = 40px ----
    iconset = os.path.join(
        project_root, "ios/Runner/Assets.xcassets/AppIcon.appiconset")
    with open(os.path.join(iconset, "Contents.json"), encoding="utf-8") as f:
        contents = json.load(f)
    for entry in contents["images"]:
        base = float(entry["size"].split("x")[0])
        scale = int(entry["scale"].rstrip("x"))
        save_resized(
            int(round(base * scale)),
            os.path.join(iconset, entry["filename"]),
            rgb_only=True,   # iOS 图标必须无 alpha
        )

    # ---- OHOS：实际引用为 $media:icon（入口/启动图）与 $media:app_icon ----
    ohos_targets = [
        "ohos/entry/src/main/resources/base/media/icon.png",
        "ohos/entry/src/ohosTest/resources/base/media/icon.png",
        "ohos/AppScope/resources/base/media/app_icon.png",
    ]
    for rel in ohos_targets:
        save_resized(216, os.path.join(project_root, rel))

    return written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", choices=["sticker", "fullbleed"],
                    default="fullbleed",
                    help="sticker=白底贴纸风；fullbleed=渐变铺满整幅（默认）")
    ap.add_argument("--ring", choices=["none", "rect", "circle", "compare"],
                    default="none",
                    help="fullbleed 下 7 外圈的白圈样式；compare=两方案并排对比")
    ap.add_argument("--tilt", type=float, default=0,
                    help="数字 7 的顺时针倾角（度），如 8；默认 0 不旋转")
    ap.add_argument("--apply", action="store_true",
                    help="确认后写入 android/ios/ohos 各平台图标资源")
    ap.add_argument("--out-dir", default=os.path.join(
        os.path.expanduser("~"), ".hermes/cache/scratch/little7-icon"))
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    if args.apply:
        # 直接按最终参数渲染母版（满底渐变 + 圆形白圈 + 顺时针 8°）
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        master = make_icon(
            CANVAS, style="fullbleed", ring="circle", tilt=args.tilt or 8
        ).convert("RGB")
        written = export_platforms(master, project_root)
        print(f"written {len(written)} files:")
        for p in written:
            print(" ", os.path.relpath(p, project_root))
        return

    if args.ring == "compare":
        sheet, outs = make_ring_compare(tilt=args.tilt)
        compare_path = os.path.join(args.out_dir, "app_icon_ring_compare.png")
        sheet.save(compare_path)
        print(compare_path)
        for ring_kind, icon in outs:
            p = os.path.join(args.out_dir, f"app_icon_1024_fullbleed_{ring_kind}.png")
            icon.save(p)
            print(p)
        return

    icon = make_icon(style=args.style, ring=args.ring, tilt=args.tilt)
    parts = [args.style]
    if args.ring != "none":
        parts.append(args.ring)
    if args.tilt:
        parts.append(f"tilt{int(args.tilt)}")
    suffix = "_" + "_".join(parts[1:]) if len(parts) > 1 else ""
    icon_path = os.path.join(args.out_dir, f"app_icon_1024_{parts[0]}{suffix}.png")
    icon.save(icon_path)

    preview = make_preview(icon, style=args.style, ring=args.ring)
    preview_path = os.path.join(
        args.out_dir, f"app_icon_preview_{parts[0]}{suffix}.png")
    preview.save(preview_path)

    print(icon_path)
    print(preview_path)


if __name__ == "__main__":
    main()
