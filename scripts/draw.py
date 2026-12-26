#!/usr/bin/env python3
"""描画の共通部品。チャンネルアート（build_brand）と図解カード（cards）で共有する。

2026-12-26 案B（シネマティック・グラスモーフィズム型）へ刷新。
令和の虎の配色は 黒×ゴールド（#1A120B / #D4A24C / #B3262E）。
令和の虎の意匠（赤いリング・筆文字ロゴ・人物シルエット・イナズマ）は使わない。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# TORA_FONT で明示できる。無ければ Windows → Linux(box) の順に探す。
FONT_SANS = [
    *([os.environ["TORA_FONT"]] if os.environ.get("TORA_FONT") else []),
    r"C:\Windows\Fonts\YuGothB.ttc",
    r"C:\Windows\Fonts\meiryob.ttc",
    r"C:\Windows\Fonts\msgothic.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",  # index0 = JP
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
]

# レガシー定数（build_brand 等の既存呼び出し互換用）
RED = (214, 34, 42)
GOLD = (226, 158, 34)
BG_TOP = (255, 255, 255)
BG_BOTTOM = (243, 243, 246)
INK = (24, 24, 28)
MUTED = (122, 122, 132)

# 案B（シネマティック・グラスモーフィズム型）令和の虎パレット
GLASS_BASE = (26, 18, 11)             # #1A120B 深い暖色黒ガラス
GLASS_VIGNETTE = (12, 9, 7)           # #0C0907 シネマティック・ビネット
GLASS_GOLD = (212, 162, 76)           # #D4A24C アンティークゴールド
GLASS_GOLD_BRIGHT = (242, 200, 121)   # #F2C879 シャンパンゴールド
GLASS_RED = (179, 38, 46)             # #B3262E 深い紅
GLASS_RED_BRIGHT = (238, 86, 92)      # #EE565C 暗色ガラス上で映える紅
GLASS_INK = (247, 245, 240)           # #F7F5F0 上品な暖白
GLASS_MUTED = (207, 198, 184)         # #CFC6B8 補助テキスト
GLASS_BORDER = (255, 255, 255, 62)    # 繊細なガラス縁
GLASS_BORDER_GOLD = (212, 162, 76, 158)
GLASS_HIGHLIGHT = (255, 255, 255, 38)


def pick_font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_SANS:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def fit_font(draw: ImageDraw.ImageDraw, text: str, max_w: int,
             start: int) -> ImageFont.FreeTypeFont:
    """幅に収まる最大サイズのフォントを返す。"""
    size = start
    while size > 14:
        f = pick_font(size)
        b = draw.textbbox((0, 0), text, font=f)
        if b[2] - b[0] <= max_w:
            return f
        size -= 2
    return pick_font(14)


# 英数字の連なりと、数値＋単位は途中で折り返さない。1文字ずつ送っていた頃は
# 「231万5000円」が「231万5」／「000円」に、「1兆747億円」が「…2兆」／「円」に
# 割れており、行をまたいだ数字が別の額に読めていた。
_NUM = r"[0-9A-Za-z][0-9A-Za-z.,]*"
_UNIT = (r"パーセント|ポイント|項目|時間|キロ|メートル|トン|ドル|"
         r"[%％万億兆円年月日人名件回倍割歳個台本社校票席分秒]")
_ATOM_RE = re.compile(rf"(?:{_NUM}(?:{_UNIT})*)+|.", re.S)

# 改行してよい場所の優先度。日本語は単語境界が無いので、幅だけで切ると
# 「立候補して」／「いる」のように語の途中で割れる。幅の許す範囲で
# いちばん後ろの「自然な切れ目」まで戻してから改行する。
_BREAK_AFTER = "、。，．！？」』）］｝〉》"      # この文字の直後で切る
_BREAK_BEFORE = "「『（［｛〈《"                # この文字の直前で切る
_PARTICLES = "はがをにへとでもやのかねよ"       # 助詞の直後も自然
_HIRAGANA = re.compile(r"[ぁ-ゟ]")

# **括弧の中では折らない。** 引用は1つのまとまりで、途中で切ると読み手が
# 繋ぎ直すことになる（「場所を変えるか、／順序を変えるか」のように割れる）。
_OPEN_BRACKETS = "（［｛「『〈《〔"
_CLOSE_BRACKETS = "）］｝」』〉》〕"

# 切れ目を探して戻れる範囲。これ以上戻ると行が短くなりすぎて、
# かえって読みにくい（1行だけ極端に短い段差ができる）。
_BACKTRACK_RATIO = 0.6


def _atom_depths(atoms: list[str]) -> list[int]:
    """各 atom の開始時点の括弧の深さ。depths[j] は j の直前で折るときの深さ。"""
    depths, depth = [], 0
    for a in atoms:
        depths.append(depth)
        for ch in a:
            if ch in _OPEN_BRACKETS:
                depth += 1
            elif ch in _CLOSE_BRACKETS:
                depth = max(0, depth - 1)
    return depths


def _break_score(atoms: list[str], j: int, depths: list[int]) -> int:
    """atoms[:j] で改行したときの自然さ。大きいほど良い、0 なら語の途中。"""
    if depths[j] > 0:                 # 括弧の中。ここは切れ目として選ばない
        return 0
    prev, nxt = atoms[j - 1], atoms[j]
    if prev[-1] in _BREAK_AFTER:
        return 4
    if nxt[0] in _BREAK_BEFORE:
        return 3
    if len(prev) == 1 and prev in _PARTICLES:
        return 2
    # ひらがな → 漢字・カタカナ の変わり目は語の切れ目であることが多い。
    # 逆にひらがなが続く所や、漢字のあとのひらがな（送りがな）は語の途中。
    if _HIRAGANA.match(prev[-1]) and not _HIRAGANA.match(nxt[0]):
        return 1
    return 0


def _choose_break(atoms: list[str], start: int, n: int,
                  depths: list[int]) -> int:
    """幅で決まった位置 n から、自然な切れ目まで戻した位置を返す。"""
    floor = start + max(1, int((n - start) * _BACKTRACK_RATIO))
    best, best_score = n, 0
    for j in range(n, floor - 1, -1):
        if j >= len(atoms) or j <= start:
            continue
        score = _break_score(atoms, j, depths)
        if score > best_score:            # 同点なら後ろ（行が長いほう）を採る
            best, best_score = j, score
    return best


def _wrap_legacy(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
         max_w: int) -> list[str]:
    """日本語は単語境界が無いので、幅と切れ目の自然さを見て折り返す。

    英数字と数値＋単位は1かたまりとして扱い、途中では切らない。
    幅で決まった位置が語の途中なら、句読点・かっこ・助詞・ひらがなから漢字への
    変わり目まで戻してから改行する（戻しすぎて行が短くなるのは
    `_BACKTRACK_RATIO` で防ぐ）。
    """
    atoms = _ATOM_RE.findall(text)
    depths = _atom_depths(atoms)
    lines, start = [], 0
    while start < len(atoms):
        n = start
        while n < len(atoms):
            cand = "".join(atoms[start:n + 1])
            b = draw.textbbox((0, 0), cand, font=font)
            if b[2] - b[0] > max_w and n > start:
                break
            n += 1
        if n >= len(atoms):
            lines.append("".join(atoms[start:]))
            break
        cut = _choose_break(atoms, start, n, depths) if n - start > 1 else n
        cut = max(cut, start + 1)          # 1行に最低1 atom は入れる
        lines.append("".join(atoms[start:cut]))
        start = cut
    return lines


# --- 案B フロストガラス描画部品 --------------------------------------------

def draw_vertical_vignette(img: Image.Image,
                           top_h: int = 0, bot_h: int = 0,
                           top_alpha: int = 165, bot_alpha: int = 195) -> None:
    """上下に滑らかなシネマティック暗幕（ビネット）を合成する。"""
    w, h = img.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r, g, b = GLASS_VIGNETTE
    if top_h > 0:
        for y in range(min(top_h, h)):
            t = 1.0 - (y / top_h)
            a = int(top_alpha * (t ** 1.5))
            if a > 0:
                d.line([(0, y), (w, y)], fill=(r, g, b, a))
    if bot_h > 0:
        start_y = max(0, h - bot_h)
        for y in range(start_y, h):
            t = (y - start_y) / bot_h
            a = int(bot_alpha * (t ** 1.5))
            if a > 0:
                d.line([(0, y), (w, y)], fill=(r, g, b, a))
    img.alpha_composite(layer)


def draw_glass_panel(img: Image.Image,
                     box: tuple[int, int, int, int],
                     radius: int = 22,
                     fill: tuple[int, int, int, int] = (*GLASS_BASE, 204),
                     border: tuple[int, int, int, int] = GLASS_BORDER,
                     border_width: int = 2,
                     accent: tuple[int, int, int] | None = None,
                     accent_w: int = 6,
                     speech_notch: bool = False,
                     shadow_alpha: int = 80) -> None:
    """半透明フロストガラスの角丸パネルを影・上端ハイライト付きで描く。"""
    x0, y0, x1, y1 = box
    w, h = img.size

    # 1) ソフトドロップシャドウ（ローカル領域のみぼかして高速化）
    if shadow_alpha > 0:
        pad = 24
        sx0, sy0 = max(0, x0 - pad), max(0, y0 - pad)
        sx1, sy1 = min(w, x1 + pad), min(h, y1 + pad + 10)
        sw, sh = sx1 - sx0, sy1 - sy0
        if sw > 0 and sh > 0:
            sh_layer = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
            sd = ImageDraw.Draw(sh_layer)
            sd.rounded_rectangle(
                [x0 - sx0, y0 - sy0 + 6, x1 - sx0, y1 - sy0 + 6],
                radius=radius, fill=(0, 0, 0, shadow_alpha))
            sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(10))
            img.alpha_composite(sh_layer, (sx0, sy0))

    # 2) 本体ガラス面＋上端スペキュラ光沢＋微細ガラス枠線
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill)

    # 上端の内側ハイライト（カットガラスの光沢感）
    hi_y = y0 + max(2, border_width)
    hi_x0 = x0 + radius
    hi_x1 = x1 - radius
    if hi_x1 > hi_x0:
        d.line([(hi_x0, hi_y), (hi_x1, hi_y)], fill=GLASS_HIGHLIGHT, width=2)

    # オプション: 吹き出しノッチ（虎の指摘カード用）
    if speech_notch:
        nx = x0 + min(88, (x1 - x0) // 6)
        ny = y1
        d.polygon([(nx, ny - 2), (nx + 24, ny - 2), (nx + 8, ny + 14)],
                  fill=fill)
        d.line([(nx, ny), (nx + 8, ny + 14), (nx + 24, ny)],
               fill=border, width=border_width)

    # 外周ガラス枠線
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius,
                        outline=border, width=border_width)

    # オプション: 内側左端の上品なアクセントピル
    if accent is not None:
        ax0 = x0 + 14
        ay0 = y0 + 16
        ay1 = y1 - 16
        if ay1 > ay0 + 8:
            d.rounded_rectangle(
                [ax0, ay0, ax0 + accent_w, ay1],
                radius=max(2, accent_w // 2),
                fill=(*accent, 235))

    img.alpha_composite(layer)


def draw_pill(img: Image.Image, x: int, y: int, text: str,
              font: ImageFont.FreeTypeFont,
              bg: tuple[int, int, int, int],
              fg: tuple[int, int, int],
              pad_x: int = 16, pad_y: int = 5) -> tuple[int, int]:
    """角丸ピルバッジを描画し、(幅, 高さ) を返す。"""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    bb = d.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pw = tw + pad_x * 2
    ph = th + pad_y * 2
    d.rounded_rectangle([x, y, x + pw, y + ph], radius=ph // 2, fill=bg)
    d.text((x + pad_x - bb[0], y + pad_y - bb[1]), text, font=font,
           fill=(*fg, 255))
    img.alpha_composite(layer)
    return pw, ph


def draw_shadow_text(draw: ImageDraw.ImageDraw, pos: tuple[int, int],
                     text: str, font: ImageFont.FreeTypeFont,
                     fill: tuple[int, int, int] | tuple[int, int, int, int],
                     shadow_offset: int = 2,
                     shadow_alpha: int = 150,
                     anchor: str | None = None) -> None:
    """上品なドロップシャドウ付きでテキストを描画する。"""
    x, y = pos
    rgba = fill if len(fill) == 4 else (*fill, 255)
    kw = {"anchor": anchor} if anchor else {}
    draw.text((x, y + shadow_offset), text, font=font,
              fill=(0, 0, 0, shadow_alpha), **kw)
    draw.text((x, y), text, font=font, fill=rgba, **kw)


def draw_chapter_bar_long(img: Image.Image,
                          labels: tuple[str, ...],
                          active_idx: int,
                          progress: float | None = None,
                          box: tuple[int, int, int, int] | None = None) -> None:
    """長尺16:9用の極細チャプター進捗バー（1.5〜2pxの線＋点＋ラベル）。

    元動画の上部左右テロップ（左:回タイトル / 右:志願者募集中）と干渉しない
    上端中央の安全帯にフロストガラスピルとして配置し、さらに最上端に極細3pxの
    全体進捗ラインを添える。
    """
    w, h = img.size
    n = max(1, len(labels))
    idx = max(0, min(active_idx, n - 1))
    frac = ((idx + 0.5) / n) if progress is None else max(0.0, min(1.0, progress))

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # 画面最上端の極細3px進捗ライン
    bar_h = max(3, int(h * 0.003))
    d.rectangle([0, 0, w, bar_h], fill=(255, 255, 255, 42))
    d.rectangle([0, 0, int(w * frac), bar_h], fill=(*GLASS_GOLD_BRIGHT, 235))
    img.alpha_composite(layer)

    # 上端中央のコンパクトなフロストガラス・チャプターピル（元動画の左右テロップを避ける）
    if box is None:
        bx0 = int(w * 0.455)
        bx1 = int(w * 0.725)
        by0 = int(h * 0.013)
        by1 = int(h * 0.062)
    else:
        bx0, by0, bx1, by1 = box

    draw_glass_panel(
        img, (bx0, by0, bx1, by1),
        radius=(by1 - by0) // 2,
        fill=(*GLASS_BASE, 186),
        border=GLASS_BORDER,
        border_width=1,
        shadow_alpha=52)

    layer2 = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d2 = ImageDraw.Draw(layer2)
    pad_x = int((bx1 - bx0) * 0.10)
    lx0, lx1 = bx0 + pad_x, bx1 - pad_x
    ly = by0 + int((by1 - by0) * 0.36)

    # 1.5〜2pxのベース線＋ゴールド進捗線
    d2.line([(lx0, ly), (lx1, ly)], fill=(255, 255, 255, 92), width=2)
    if n > 1:
        fill_x = lx0 + int((lx1 - lx0) * (idx / (n - 1)))
        if fill_x > lx0:
            d2.line([(lx0, ly), (fill_x, ly)],
                    fill=(*GLASS_GOLD_BRIGHT, 240), width=2)

    f = pick_font(max(13, int(h * 0.0155)))
    for i, label in enumerate(labels):
        cx = lx0 if n == 1 else lx0 + int((lx1 - lx0) * (i / (n - 1)))
        if i == idx:
            # アクティブ点：ゴールドの淡い光輪＋白縁
            r_halo = max(7, int(h * 0.0085))
            r_dot = max(4, int(h * 0.0052))
            d2.ellipse([cx - r_halo, ly - r_halo, cx + r_halo, ly + r_halo],
                       fill=(*GLASS_GOLD_BRIGHT, 82))
            d2.ellipse([cx - r_dot, ly - r_dot, cx + r_dot, ly + r_dot],
                       fill=(*GLASS_GOLD_BRIGHT, 255),
                       outline=(255, 255, 255, 240), width=1)
            col = (*GLASS_GOLD_BRIGHT, 255)
        elif i < idx:
            r_dot = max(3, int(h * 0.0040))
            d2.ellipse([cx - r_dot, ly - r_dot, cx + r_dot, ly + r_dot],
                       fill=(*GLASS_GOLD, 235))
            col = (*GLASS_INK, 220)
        else:
            r_dot = max(3, int(h * 0.0040))
            d2.ellipse([cx - r_dot, ly - r_dot, cx + r_dot, ly + r_dot],
                       fill=(255, 255, 255, 145))
            col = (*GLASS_MUTED, 195)

        bb = d2.textbbox((0, 0), label, font=f)
        tw = bb[2] - bb[0]
        d2.text((cx - tw // 2, ly + max(6, int(h * 0.008))), label,
                font=f, fill=col)

    img.alpha_composite(layer2)


def draw_chapter_bar_short(img: Image.Image,
                           total_segs: int,
                           active_idx: int,
                           progress: float = 0.55,
                           box: tuple[int, int, int, int] | None = None) -> None:
    """ショート9:16用の極細セグメント型チャプター進捗バー（右ボタン帯回避）。"""
    w, h = img.size
    n = max(1, total_segs)
    idx = max(0, min(active_idx, n - 1))
    if box is None:
        x0 = 44
        x1 = w - 164
        y0 = 108
        y1 = 114
    else:
        x0, y0, x1, y1 = box

    gap = 10
    seg_w = max(8, (x1 - x0 - gap * (n - 1)) // n)
    r = max(2, (y1 - y0) // 2)

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(n):
        sx0 = x0 + i * (seg_w + gap)
        sx1 = x1 if i == n - 1 else sx0 + seg_w
        d.rounded_rectangle([sx0, y0, sx1, y1], radius=r,
                            fill=(255, 255, 255, 92))
        if i < idx:
            d.rounded_rectangle([sx0, y0, sx1, y1], radius=r,
                                fill=(*GLASS_GOLD_BRIGHT, 240))
        elif i == idx:
            fw = max(r * 2, int((sx1 - sx0) * max(0.15, min(1.0, progress))))
            d.rounded_rectangle([sx0, y0, sx0 + fw, y1], radius=r,
                                fill=(*GLASS_GOLD_BRIGHT, 245))
    img.alpha_composite(layer)


def wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
         max_w: int) -> list[str]:
    """日本語を文節の境目で折り返す（2026-12-27）。

    以前は幅で決めた位置から助詞などへ戻す方式で、戻れる範囲に良い切れ目が
    無いと「分か／れる」のように語の途中で割れていた。scripts/jp_wrap.py が
    文節（budoux / janome / 文字種ルール）の境目でだけ折る。
    """
    from scripts.jp_wrap import wrap_phrases
    if not text:
        return [""] if text == "" else []

    def width(s: str) -> float:
        b = draw.textbbox((0, 0), s, font=font)
        return b[2] - b[0]
    return wrap_phrases(text, width, max_w)
