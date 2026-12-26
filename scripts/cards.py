#!/usr/bin/env python3
"""図解カードの描画（案B：シネマティック・グラスモーフィズム型）。

令和の虎は「志願者が事業計画を持ち込む→虎が詰める→出資判定」という
定型構造を持つ。元動画に無い整理を半透明フロストガラスのカードで重ね、
映像と人物の表情を主役にしたまま視認性と上品さを両立する。

  案件カード  冒頭      希望金額 / 事業内容 / 志願者の経歴（左上フロストガラス）
  論点カード  詰めどころ 虎の指摘をガラスの吹き出しカードで上品に整理
  判定カード  末尾      誰がいくら出したか。決裂ならその理由（左上ゴールド枠ガラス）
  進捗バー    常時      極細チャプター進捗バー（元動画上部テロップを回避）

配色は案Bの令和の虎パレット：黒×ゴールド（#1A120B / #D4A24C / #B3262E）。
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from scripts.draw import (  # noqa: F401
    BG_BOTTOM, BG_TOP, GLASS_BASE, GLASS_BORDER, GLASS_BORDER_GOLD,
    GLASS_GOLD, GLASS_GOLD_BRIGHT, GLASS_INK, GLASS_MUTED, GLASS_RED,
    GLASS_RED_BRIGHT, GOLD, INK, MUTED, RED,
    draw_chapter_bar_long, draw_chapter_bar_short, draw_glass_panel,
    draw_pill, draw_shadow_text, draw_vertical_vignette,
    fit_font, pick_font, wrap,
)

SIZE = (1920, 1080)
CHAPTER_LABELS = ("案件", "論点", "詰め", "判定")

# 長尺カードの標準レイアウト比率（overflowing() と完全一致させる）
_BRIEF_X0 = 0.026
_BRIEF_X1 = 0.475
_BRIEF_PAD_X = 0.024
_BRIEF_BODY_FS = 0.031
_POINT_X0 = 0.024
_POINT_X1 = 0.976
_POINT_PAD_L = 0.044
_POINT_PAD_R = 0.028
_POINT_FS = 0.046
_VERDICT_BODY_FS = 0.033


def render_chapter_bar(active_idx: int,
                       labels: tuple[str, ...] = CHAPTER_LABELS,
                       progress: float | None = None,
                       size: tuple[int, int] = SIZE) -> Image.Image:
    """長尺16:9の極細チャプター進捗バー（透過RGBA）。"""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_chapter_bar_long(img, labels, active_idx, progress=progress)
    return img


def _labelled_glass(d: ImageDraw.ImageDraw, x: int, y: int, avail: int,
                    label: str, value: str, h: int) -> int:
    """小さいゴールドラベルの下に暖白本文を置く。次のyを返す。"""
    value = (value or "").strip()
    if not value:
        return y
    d.text((x, y), label, font=pick_font(max(14, int(h * 0.020))),
           fill=(*GLASS_GOLD, 245))
    f = pick_font(max(16, int(h * _BRIEF_BODY_FS)))
    lines = wrap(d, value, f, avail)[:2]
    yy = y + int(h * 0.030)
    for ln in lines:
        draw_shadow_text(d, (x, yy), ln, f, GLASS_INK, shadow_offset=2)
        yy += int(h * 0.043)
    return yy + int(h * 0.022)


def render_brief(brief: dict, size: tuple[int, int] = SIZE) -> Image.Image:
    """案件カード。映像を主役に残す左上フロストガラスカード。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_vertical_vignette(img, top_h=int(h * 0.22), bot_h=int(h * 0.16),
                           top_alpha=120, bot_alpha=95)

    x0, x1 = int(w * _BRIEF_X0), int(w * _BRIEF_X1)
    y0, y1 = int(h * 0.172), int(h * 0.655)
    draw_glass_panel(
        img, (x0, y0, x1, y1),
        radius=max(14, int(h * 0.022)),
        fill=(*GLASS_BASE, 212),
        border=GLASS_BORDER,
        border_width=2,
        accent=GLASS_GOLD,
        accent_w=max(4, int(w * 0.0035)),
        shadow_alpha=95)

    pad_x = int(w * _BRIEF_PAD_X)
    tx = x0 + pad_x
    avail = (x1 - x0) - pad_x - int(w * 0.022)

    badge_f = pick_font(max(13, int(h * 0.020)))
    _, bh = draw_pill(img, tx, y0 + int(h * 0.026), "案件概要 ／ BRIEF",
                      badge_f, (*GLASS_GOLD, 235), GLASS_BASE,
                      pad_x=max(10, int(w * 0.008)), pad_y=max(3, int(h * 0.004)))

    d = ImageDraw.Draw(img)
    amount = (brief.get("amount") or "").strip()
    cur_y = y0 + int(h * 0.026) + bh + int(h * 0.018)
    if amount:
        f = fit_font(d, amount, avail, max(22, int(h * 0.056)))
        draw_shadow_text(d, (tx, cur_y), amount, f, GLASS_GOLD_BRIGHT,
                         shadow_offset=3)
        cur_y += int(h * 0.076)

    # 極細ゴールド区切り線
    d.line([(tx, cur_y), (tx + avail, cur_y)],
           fill=(*GLASS_GOLD, 165), width=2)
    cur_y += int(h * 0.024)

    cur_y = _labelled_glass(d, tx, cur_y, avail,
                            "事業内容", brief.get("business", ""), h)
    _labelled_glass(d, tx, cur_y, avail,
                    "志願者", brief.get("profile", ""), h)
    return img


def render_point(text: str, size: tuple[int, int] = SIZE) -> Image.Image:
    """論点カード。虎の指摘を上部のフロストガラス吹き出しカードで整理する。

    **帯は画面上部に置く。** 令和の虎Secondは画面下部に大きなテロップを常時
    焼き込んでいるので、下に置くと必ずぶつかる。
    上部にある元動画の小さな注記・募集告知を綺麗に覆える高さを確保しつつ、
    滑らかな暗幕＋フロストガラスの吹き出しカードでシネマティックに仕上げる。
    """
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    text = (text or "").strip()
    if not text:
        return img

    tmp = ImageDraw.Draw(img)
    f = pick_font(max(20, int(h * _POINT_FS)))
    x0, x1 = int(w * _POINT_X0), int(w * _POINT_X1)
    tx = x0 + int(w * _POINT_PAD_L)
    avail = x1 - tx - int(w * _POINT_PAD_R)
    lines = wrap(tmp, text, f, avail)[:2]

    line_h = int(h * 0.064)
    kicker_h = int(h * 0.036)
    card_h = max(kicker_h + line_h * len(lines) + int(h * 0.036),
                 int(h * 0.162))
    y0 = int(h * 0.014)
    y1 = y0 + card_h

    # 元動画上部テロップを自然に隠す滑らかな上部ビネット
    draw_vertical_vignette(img, top_h=y1 + int(h * 0.045), bot_h=0,
                           top_alpha=185)

    draw_glass_panel(
        img, (x0, y0, x1, y1),
        radius=max(14, int(h * 0.020)),
        fill=(*GLASS_BASE, 224),
        border=GLASS_BORDER,
        border_width=2,
        accent=GLASS_RED_BRIGHT,
        accent_w=max(5, int(w * 0.0038)),
        speech_notch=True,
        shadow_alpha=92)

    badge_f = pick_font(max(13, int(h * 0.019)))
    _, bh = draw_pill(img, tx, y0 + int(h * 0.016), "POINT ／ 虎の指摘",
                      badge_f, (*GLASS_RED, 235), GLASS_INK,
                      pad_x=max(10, int(w * 0.008)), pad_y=max(3, int(h * 0.004)))

    d = ImageDraw.Draw(img)
    yy = y0 + int(h * 0.016) + bh + int(h * 0.012)
    for ln in lines:
        draw_shadow_text(d, (tx, yy), ln, f, GLASS_INK, shadow_offset=2)
        yy += line_h
    return img


# 縦型（Shorts）案B：全面アンビエントぼかし＋フロストガラスUI＋極細進捗バー。
#
# セーフゾーン厳守（1080x1920）：
#   - 上部UI回避    : y >= 108px
#   - 右ボタン帯回避: 右端から 164px（x <= 916px）
#   - 下部UI帯回避  : 下端から 452px（y <= 1468px）
#   - 中央映像      : 16:9等倍 1080x608（y = 516..1124）で元テロップを切らない
SHORT_SIZE = (1080, 1920)
SHORT_TOP = 516 / 1920                  # 516px（上ゾーン）
SHORT_BOTTOM = 796 / 1920               # 796px（下ゾーン。映像は 1080x608 = 16:9）
SHORT_SAFE_LEFT = 44
SHORT_SAFE_RIGHT = 164                  # 右アクションボタン帯（140〜160px）を回避
SHORT_SAFE_TOP = 108                    # 上部ステータス・戻るボタン回避
SHORT_SAFE_BOTTOM = 452                 # 下部UI帯（350〜420px）を回避

SHORT_INK = GLASS_INK
SHORT_RED = GLASS_RED_BRIGHT
SHORT_COLORS = {"w": GLASS_INK, "r": GLASS_RED_BRIGHT, "y": GLASS_GOLD_BRIGHT}

_SHORT_CHAP_BOX = (SHORT_SAFE_LEFT, SHORT_SAFE_TOP,
                   SHORT_SIZE[0] - SHORT_SAFE_RIGHT, SHORT_SAFE_TOP + 6)
_SHORT_TOP_CARD = (SHORT_SAFE_LEFT, 132,
                   SHORT_SIZE[0] - SHORT_SAFE_RIGHT, 488)
_SHORT_BOT_CARD = (SHORT_SAFE_LEFT, 1152,
                   SHORT_SIZE[0] - SHORT_SAFE_RIGHT,
                   SHORT_SIZE[1] - SHORT_SAFE_BOTTOM)


def _scale_box(box: tuple[int, int, int, int],
               size: tuple[int, int]) -> tuple[int, int, int, int]:
    sx = size[0] / SHORT_SIZE[0]
    sy = size[1] / SHORT_SIZE[1]
    return (int(box[0] * sx), int(box[1] * sy),
            int(box[2] * sx), int(box[3] * sy))


def _short_row(d: ImageDraw.ImageDraw, segs: list[dict], cx: int, baseline: int,
               size: int) -> None:
    f = pick_font(size)
    total = sum(int(d.textlength(x["t"], font=f)) for x in segs)
    x = cx - total // 2
    stroke_w = max(2, size // 22)
    for seg in segs:
        col = SHORT_COLORS.get(seg.get("c", "w"), SHORT_INK)
        d.text((x, baseline + 3), seg["t"], font=f, fill=(0, 0, 0, 150),
               anchor="ls")
        d.text((x, baseline), seg["t"], font=f, fill=(*col, 255), anchor="ls",
               stroke_width=stroke_w, stroke_fill=(12, 9, 7, 210))
        d.text((x, baseline), seg["t"], font=f, fill=(*col, 255), anchor="ls")
        x += int(d.textlength(seg["t"], font=f))


def _short_fit(d: ImageDraw.ImageDraw, rows: list[list[dict]], max_w: int,
               start: int) -> int:
    size = start
    while size > 26:
        if all(sum(int(d.textlength(x["t"], font=pick_font(size))) for x in r)
               + size // 3 <= max_w for r in rows):
            return size
        size -= 3
    return 26


def _draw_hero_hairlines(img: Image.Image) -> None:
    """中央16:9映像の上下に極細シャンパンゴールドの境界線を添える。"""
    w, h = img.size
    top_h = int(h * SHORT_TOP)
    bot_y = int(h * (1 - SHORT_BOTTOM))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.line([(0, top_h - 1), (w, top_h - 1)], fill=(*GLASS_GOLD, 95), width=2)
    d.line([(0, bot_y), (w, bot_y)], fill=(*GLASS_GOLD, 95), width=2)
    img.alpha_composite(layer)


def render_short_frame(head: list[list[dict]] | None = None,
                       quote: list[list[dict]] | None = None,
                       size: tuple[int, int] = SHORT_SIZE,
                       chapter_step: int = 0,
                       chapter_total: int = 3) -> Image.Image:
    """縦型ショートのベースUI（極細チャプター進捗バー＋上部フロストガラスフック）。

    中央の16:9映像領域は完全透過（alpha=0）のまま残し、上下はffmpeg側で生成した
    アンビエントぼかし映像が透ける半透明フロストガラスで構成する。
    """
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))

    # 上下の緩やかなシネマティック・ビネット（中央の映像領域は触らない）
    top_h = int(h * SHORT_TOP)
    bot_h = int(h * SHORT_BOTTOM)
    draw_vertical_vignette(img, top_h=top_h, bot_h=bot_h,
                           top_alpha=145, bot_alpha=180)
    _draw_hero_hairlines(img)

    # 極細チャプター進捗バー（右ボタン帯回避）
    draw_chapter_bar_short(img, chapter_total, chapter_step, progress=0.55,
                           box=_scale_box(_SHORT_CHAP_BOX, size))

    head = [r for r in (head or []) if r]
    if head:
        box = _scale_box(_SHORT_TOP_CARD, size)
        x0, y0, x1, y1 = box
        draw_glass_panel(
            img, box,
            radius=max(16, int(w * 0.026)),
            fill=(*GLASS_BASE, 192),
            border=GLASS_BORDER,
            border_width=2,
            accent=GLASS_GOLD,
            accent_w=max(4, int(w * 0.0055)),
            shadow_alpha=88)

        pad_x = int(w * 0.036)
        _, bh = draw_pill(
            img, x0 + pad_x, y0 + int(h * 0.012),
            "0秒フック ／ 令和の虎",
            pick_font(max(14, int(h * 0.0125))),
            (*GLASS_GOLD, 232), GLASS_BASE,
            pad_x=max(10, int(w * 0.014)), pad_y=max(3, int(h * 0.003)))

        d = ImageDraw.Draw(img)
        avail = (x1 - x0) - pad_x * 2
        s = _short_fit(d, head, avail, int(h * 0.034))
        lh = int(s * 1.32)
        body_top = y0 + int(h * 0.012) + bh + int(h * 0.008)
        body_h = y1 - body_top - int(h * 0.012)
        y = body_top + max(0, (body_h - lh * len(head)) // 2) + int(s * 0.90)
        cx = (x0 + x1) // 2 + int(w * 0.006)
        for row in head:
            _short_row(d, row, cx, y, s)
            y += lh

    quote = [r for r in (quote or []) if r]
    if quote:
        box = _scale_box(_SHORT_BOT_CARD, size)
        x0, y0, x1, y1 = box
        draw_glass_panel(
            img, box,
            radius=max(16, int(w * 0.024)),
            fill=(*GLASS_BASE, 196),
            border=GLASS_BORDER,
            border_width=2,
            shadow_alpha=82)
        d = ImageDraw.Draw(img)
        avail = (x1 - x0) - int(w * 0.064)
        s = _short_fit(d, quote, avail, int(h * 0.038))
        lh = int(s * 1.26)
        y = y0 + ((y1 - y0) - lh * len(quote)) // 2 + int(s * 0.90)
        for row in quote:
            _short_row(d, row, (x0 + x1) // 2, y, s)
            y += lh

    return img


def render_verdict(verdict: dict, size: tuple[int, int] = SIZE) -> Image.Image:
    """判定カード。映像の反応を隠さず、ゴールド枠フロストガラスで結果を整理する。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_vertical_vignette(img, top_h=int(h * 0.22), bot_h=int(h * 0.16),
                           top_alpha=125, bot_alpha=95)

    x0, x1 = int(w * _BRIEF_X0), int(w * _BRIEF_X1)
    y0, y1 = int(h * 0.172), int(h * 0.650)
    draw_glass_panel(
        img, (x0, y0, x1, y1),
        radius=max(14, int(h * 0.022)),
        fill=(*GLASS_BASE, 218),
        border=GLASS_BORDER_GOLD,
        border_width=2,
        accent=GLASS_GOLD_BRIGHT,
        accent_w=max(4, int(w * 0.0035)),
        shadow_alpha=98)

    pad_x = int(w * _BRIEF_PAD_X)
    tx = x0 + pad_x
    avail = (x1 - x0) - pad_x - int(w * 0.022)

    badge_f = pick_font(max(13, int(h * 0.020)))
    _, bh = draw_pill(img, tx, y0 + int(h * 0.028), "VERDICT ／ 判定・結果",
                      badge_f, (*GLASS_GOLD, 240), GLASS_BASE,
                      pad_x=max(10, int(w * 0.008)), pad_y=max(3, int(h * 0.004)))

    d = ImageDraw.Draw(img)
    result = (verdict.get("result") or "").strip()
    cur_y = y0 + int(h * 0.028) + bh + int(h * 0.022)
    if result:
        is_neg = any(k in result.upper() for k in ("NOTHING", "不成立", "決裂"))
        res_col = GLASS_RED_BRIGHT if is_neg else GLASS_GOLD_BRIGHT
        f = fit_font(d, result, avail, max(22, int(h * 0.060)))
        draw_shadow_text(d, (tx, cur_y), result, f, res_col, shadow_offset=3)
        cur_y += int(h * 0.084)

    d.line([(tx, cur_y), (tx + avail, cur_y)],
           fill=(*GLASS_GOLD, 180), width=2)
    cur_y += int(h * 0.028)

    detail = (verdict.get("detail") or "").strip()
    if detail:
        f = pick_font(max(16, int(h * _VERDICT_BODY_FS)))
        for ln in wrap(d, detail, f, avail)[:VERDICT_MAX_LINES]:
            draw_shadow_text(d, (tx, cur_y), ln, f, GLASS_INK, shadow_offset=2)
            cur_y += int(h * 0.048)
    return img


# 案件カードの本文も論点カードも wrap(...)[:2] で2行に切り落とす。
# **切れた文がそのまま焼き込まれるほうが、書き直す手間よりずっと害が大きい。**
# 実際に事業内容が「送客してもらう座」で切れた状態でビルドが通った。
MAX_LINES = 2
VERDICT_MAX_LINES = 3      # render_verdict の detail は3行で切られる


def overflowing(amount: str, business: str, profile: str,
                points: list[str], verdict_detail: str = "",
                size: tuple[int, int] = SIZE) -> list[str]:
    """収まらない本文を名指しで返す。空なら全部収まっている。"""
    w, h = size
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    out: list[str] = []

    bx0, bx1 = int(w * _BRIEF_X0), int(w * _BRIEF_X1)
    avail = (bx1 - bx0) - int(w * _BRIEF_PAD_X) - int(w * 0.022)
    f = pick_font(max(18, int(h * _BRIEF_BODY_FS)))
    for label, value in (("事業内容", business), ("志願者", profile)):
        value = (value or "").strip()
        if value and len(wrap(d, value, f, avail)) > MAX_LINES:
            out.append(f"案件カードの{label}が2行に収まらない（切り落とされる）: {value[:28]}…")

    fp = pick_font(max(20, int(h * _POINT_FS)))
    px0, px1 = int(w * _POINT_X0), int(w * _POINT_X1)
    pw = px1 - (px0 + int(w * _POINT_PAD_L)) - int(w * _POINT_PAD_R)
    for i, text in enumerate(points, 1):
        text = (text or "").strip()
        if text and len(wrap(d, text, fp, pw)) > MAX_LINES:
            out.append(f"論点カード{i}が2行に収まらない（切り落とされる）: {text[:28]}…")

    detail = (verdict_detail or "").strip()
    if detail:
        fv = pick_font(max(18, int(h * _VERDICT_BODY_FS)))
        if len(wrap(d, detail, fv, avail)) > VERDICT_MAX_LINES:
            out.append(f"判定カードの詳細が3行に収まらない（切り落とされる）: {detail[:28]}…")

    # 金額・判定結果は fit_font で縮むので溢れない
    return out


# 下帯の字幕（Shorts セーフゾーン厳守：y = 1152..1468、右端164px余白）。
CAPTION_MAX_LINES = 3
CAPTION_SIZE = 50
CAPTION_MIN = 32


def _caption_layout(text: str) -> tuple[list[str], int]:
    """収まるところまで小さくして (行, フォントサイズ) を返す。**文字は落とさない。**"""
    text = (text or "").strip()
    if not text:
        return [], CAPTION_SIZE
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    card_w = _SHORT_BOT_CARD[2] - _SHORT_BOT_CARD[0]
    avail = card_w - 72
    size = CAPTION_SIZE
    while size > CAPTION_MIN:
        lines = wrap(d, text, pick_font(size), avail)
        if len(lines) <= CAPTION_MAX_LINES:
            return lines, size
        size -= 3
    return wrap(d, text, pick_font(CAPTION_MIN), avail), CAPTION_MIN


def caption_lines(text: str) -> list[str]:
    return _caption_layout(text)[0]


def render_short_caption(text: str,
                         size: tuple[int, int] = SHORT_SIZE) -> Image.Image:
    """セーフゾーン内の下部フロストガラス字幕カードを描画して返す。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    lines, fs = _caption_layout(text)
    if not lines:
        return img

    box = _scale_box(_SHORT_BOT_CARD, size)
    x0, y0, x1, y1 = box
    draw_glass_panel(
        img, box,
        radius=max(16, int(w * 0.024)),
        fill=(*GLASS_BASE, 198),
        border=GLASS_BORDER,
        border_width=2,
        shadow_alpha=84)

    pad_x = int(w * 0.032)
    _, bh = draw_pill(
        img, x0 + pad_x, y0 + int(h * 0.011),
        "字幕",
        pick_font(max(13, int(h * 0.0115))),
        (*GLASS_GOLD, 232), GLASS_BASE,
        pad_x=max(10, int(w * 0.014)), pad_y=max(2, int(h * 0.0025)))

    d = ImageDraw.Draw(img)
    # 下部に控えめなロング版誘導フッター
    foot_h = int(h * 0.028)
    foot_y = y1 - foot_h - int(h * 0.008)
    d.line([(x0 + pad_x, foot_y), (x1 - pad_x, foot_y)],
           fill=(255, 255, 255, 52), width=1)
    foot_f = pick_font(max(14, int(h * 0.0125)))
    foot_txt = "続きは関連動画のロング版で"
    d.text((x0 + pad_x, foot_y + int(h * 0.007)), foot_txt, font=foot_f,
           fill=(*GLASS_INK, 220))
    d.text((x1 - pad_x, foot_y + int(h * 0.007)), "▶", font=foot_f,
           fill=(*GLASS_GOLD_BRIGHT, 245), anchor="ra")

    # 本文エリア（ピルとフッターの間で垂直中央揃え）
    body_top = y0 + int(h * 0.011) + bh + int(h * 0.006)
    body_h = max(1, foot_y - body_top - int(h * 0.006))
    scale_f = h / SHORT_SIZE[1]
    fs_scaled = max(20, int(fs * scale_f))
    lh = int(fs_scaled * 1.18)
    y = body_top + max(0, (body_h - lh * len(lines)) // 2) + int(fs_scaled * 0.84)
    cx = (x0 + x1) // 2
    for ln in lines:
        _short_row(d, [{"t": ln, "c": "w"}], cx, y, fs_scaled)
        y += lh
    return img


# 縦型の論点カード（図解）：上ゾーンのフロストガラス吹き出しカード
SHORT_POINT_MAX_LINES = 4
SHORT_POINT_SIZE = 48
SHORT_POINT_MIN = 32
SHORT_POINT_MIN_TAIL = 2


def _short_point_layout(text: str) -> tuple[list[str], int]:
    """収まるところまで小さくして (行, フォントサイズ) を返す。**文字は落とさない。**"""
    text = (text or "").strip()
    if not text:
        return [], SHORT_POINT_SIZE
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    card_w = _SHORT_TOP_CARD[2] - _SHORT_TOP_CARD[0]
    avail = card_w - 86
    fallback = None
    size = SHORT_POINT_SIZE
    while size > SHORT_POINT_MIN:
        lines = wrap(d, text, pick_font(size), avail)
        if len(lines) <= SHORT_POINT_MAX_LINES:
            if len(lines) < 2 or len(lines[-1]) >= SHORT_POINT_MIN_TAIL:
                return lines, size
            if fallback is None:
                fallback = (lines, size)
        size -= 3
    if fallback is not None:
        return fallback
    return wrap(d, text, pick_font(SHORT_POINT_MIN), avail), SHORT_POINT_MIN


def short_point_lines(text: str) -> list[str]:
    return _short_point_layout(text)[0]


def render_short_point(text: str,
                       size: tuple[int, int] = SHORT_SIZE,
                       chapter_step: int = 1,
                       chapter_total: int = 3) -> Image.Image:
    """上ゾーンにフロストガラス論点カードを描画して返す。

    中央16:9映像と下ゾーン（字幕）は完全透過のまま残す。
    """
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    lines, fs = _short_point_layout(text)
    if not lines:
        return img

    top_h = int(h * SHORT_TOP)
    draw_vertical_vignette(img, top_h=top_h, bot_h=0, top_alpha=155)
    _draw_hero_hairlines(img)
    draw_chapter_bar_short(img, chapter_total, chapter_step, progress=0.65,
                           box=_scale_box(_SHORT_CHAP_BOX, size))

    box = _scale_box(_SHORT_TOP_CARD, size)
    x0, y0, x1, y1 = box
    draw_glass_panel(
        img, box,
        radius=max(16, int(w * 0.026)),
        fill=(*GLASS_BASE, 212),
        border=GLASS_BORDER_GOLD,
        border_width=2,
        accent=GLASS_RED_BRIGHT,
        accent_w=max(5, int(w * 0.006)),
        speech_notch=True,
        shadow_alpha=92)

    pad_x = int(w * 0.044)
    _, bh = draw_pill(
        img, x0 + pad_x, y0 + int(h * 0.012),
        "POINT ／ 虎の指摘",
        pick_font(max(14, int(h * 0.0125))),
        (*GLASS_RED, 238), GLASS_INK,
        pad_x=max(10, int(w * 0.014)), pad_y=max(3, int(h * 0.003)))

    d = ImageDraw.Draw(img)
    scale_f = h / SHORT_SIZE[1]
    fs_scaled = max(20, int(fs * scale_f))
    lh = int(fs_scaled * 1.32)
    body_top = y0 + int(h * 0.012) + bh + int(h * 0.008)
    body_h = max(1, y1 - body_top - int(h * 0.012))
    y = body_top + max(0, (body_h - lh * len(lines)) // 2)
    f = pick_font(fs_scaled)
    for ln in lines:
        draw_shadow_text(d, (x0 + pad_x, y), ln, f, GLASS_INK, shadow_offset=2)
        y += lh
    return img


# 問いかけテロップ（docs/engagement.md）。
CTA_STACK_TOP = 0.215         # 論点カードの直下に綺麗に収まる位置


def cta_lines(text: str) -> list[str]:
    """「／」で明示的に改行する。各行は描画時に折り返す。"""
    return [t.strip() for t in (text or "").split("／") if t.strip()]


def render_cta(text: str, top: float = 0.0,
               size: tuple[int, int] = SIZE) -> Image.Image:
    """長尺の問いかけフロストガラス帯。top は画面高さに対する上端の比。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    rows = cta_lines(text)
    if not rows:
        return img
    tmp = ImageDraw.Draw(img)
    x0, x1 = int(w * _POINT_X0), int(w * _POINT_X1)
    tx = x0 + int(w * _POINT_PAD_L)
    avail = x1 - tx - int(w * _POINT_PAD_R)
    f = pick_font(max(20, int(h * 0.044)))
    lines = [ln for r in rows for ln in wrap(tmp, r, f, avail)][:2]

    line_h = int(h * 0.062)
    kicker_h = int(h * 0.036)
    card_h = max(kicker_h + line_h * len(lines) + int(h * 0.034),
                 int(h * 0.155))
    y0 = int(h * top) + (int(h * 0.014) if top == 0.0 else 0)
    y1 = y0 + card_h

    if top == 0.0:
        draw_vertical_vignette(img, top_h=y1 + int(h * 0.045), bot_h=0,
                               top_alpha=180)

    draw_glass_panel(
        img, (x0, y0, x1, y1),
        radius=max(14, int(h * 0.020)),
        fill=(*GLASS_BASE, 224),
        border=GLASS_BORDER_GOLD,
        border_width=2,
        accent=GLASS_GOLD_BRIGHT,
        accent_w=max(5, int(w * 0.0038)),
        shadow_alpha=92)

    badge_f = pick_font(max(13, int(h * 0.019)))
    _, bh = draw_pill(img, tx, y0 + int(h * 0.016), "QUESTION ／ コメントで意見募集",
                      badge_f, (*GLASS_GOLD, 240), GLASS_BASE,
                      pad_x=max(10, int(w * 0.008)), pad_y=max(3, int(h * 0.004)))

    d = ImageDraw.Draw(img)
    yy = y0 + int(h * 0.016) + bh + int(h * 0.012)
    for i, ln in enumerate(lines):
        col = GLASS_GOLD_BRIGHT if i == 0 else GLASS_INK
        draw_shadow_text(d, (tx, yy), ln, f, col, shadow_offset=2)
        yy += line_h
    return img


def render_short_cta(text: str,
                     size: tuple[int, int] = SHORT_SIZE,
                     chapter_step: int = 2,
                     chapter_total: int = 3) -> Image.Image:
    """ショートの締めの問い（上部ゴールド枠フロストガラス＋進捗バー最終段）。"""
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    text = (text or "").strip()
    if not text:
        return img

    top_h = int(h * SHORT_TOP)
    draw_vertical_vignette(img, top_h=top_h, bot_h=0, top_alpha=155)
    _draw_hero_hairlines(img)
    draw_chapter_bar_short(img, chapter_total, chapter_step, progress=1.0,
                           box=_scale_box(_SHORT_CHAP_BOX, size))

    box = _scale_box(_SHORT_TOP_CARD, size)
    x0, y0, x1, y1 = box
    draw_glass_panel(
        img, box,
        radius=max(16, int(w * 0.026)),
        fill=(*GLASS_BASE, 214),
        border=GLASS_BORDER_GOLD,
        border_width=2,
        accent=GLASS_GOLD_BRIGHT,
        accent_w=max(5, int(w * 0.006)),
        shadow_alpha=92)

    pad_x = int(w * 0.038)
    _, bh = draw_pill(
        img, x0 + pad_x, y0 + int(h * 0.012),
        "QUESTION ／ あなたの判定は？",
        pick_font(max(14, int(h * 0.0125))),
        (*GLASS_GOLD, 240), GLASS_BASE,
        pad_x=max(10, int(w * 0.014)), pad_y=max(3, int(h * 0.003)))

    d = ImageDraw.Draw(img)
    # 問い（最後の疑問符まで）と「理由もコメントで」に分ける。**疑問符だけの行を作らない**
    cut = max((i + 1 for i, ch in enumerate(text) if ch in "?？"), default=len(text))
    head, tail = text[:cut].strip(), text[cut:].strip()
    avail = (x1 - x0) - pad_x * 2
    start = int(h * 0.032)
    parts, buf = [], ""
    for ch in head:
        buf += ch
        if ch in "?？":
            parts.append(buf)
            buf = ""
    if buf:
        parts.append(buf)
    one = [[{"t": head, "c": "y"}]]
    rows = one if _short_fit(d, one, avail, start) >= 44 else         [[{"t": t, "c": "y"}] for t in parts]
    if tail:
        rows.append([{"t": tail, "c": "w"}])
    s = _short_fit(d, rows, avail, start)
    lh = int(s * 1.32)
    body_top = y0 + int(h * 0.012) + bh + int(h * 0.008)
    body_h = max(1, y1 - body_top - int(h * 0.012))
    y = body_top + max(0, (body_h - lh * len(rows)) // 2) + int(s * 0.88)
    cx = (x0 + x1) // 2 + int(w * 0.005)
    for row in rows:
        _short_row(d, row, cx, y, s)
        y += lh
    return img
