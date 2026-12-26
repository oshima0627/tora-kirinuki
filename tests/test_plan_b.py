# -*- coding: utf-8 -*-
"""案B（シネマティック・グラスモーフィズム型）のレイアウト・セーフゾーン検証。"""

from pathlib import Path

from scripts.build_clip import chapter_plan
from scripts.build_short import filter_chain, video_filter
from scripts.cards import (
    SHORT_BOTTOM, SHORT_SAFE_BOTTOM, SHORT_SAFE_RIGHT, SHORT_SIZE, SHORT_TOP,
    SIZE, overflowing, render_brief, render_chapter_bar, render_cta,
    render_point, render_short_caption, render_short_cta, render_short_frame,
    render_short_point, render_verdict,
)
from tests.test_recipe import base


def test_長尺チャプター進捗バーは元動画上部左右テロップを避ける():
    img = render_chapter_bar(1)
    assert img.size == SIZE and img.mode == "RGBA"
    w, h = SIZE
    # 左上テロップ領域（x=200, y=60）と右上募集告知領域（x=1700, y=60）は透過
    assert img.getpixel((200, 60))[3] == 0
    assert img.getpixel((1700, 60))[3] == 0
    # 上端中央のガラスピル領域は半透明描画されている
    assert 100 < img.getpixel((int(w * 0.58), int(h * 0.035)))[3] < 255
    # 画面中央（顔領域）は完全透過
    assert img.getpixel((w // 2, h // 2))[3] == 0


def test_長尺chapter_planは全区間を隙間なく覆う(tmp_path):
    spans = chapter_plan(base(), tmp_path, 400.0)
    assert len(spans) == 4
    assert spans[0][1] == 0.0
    assert spans[-1][2] == 400.0
    for a, b in zip(spans, spans[1:]):
        assert a[2] == b[1]


def test_長尺案件カードと判定カードは右半分の顔と下部テロップを覆わない():
    w, h = SIZE
    for img in (
        render_brief({"amount": "希望額 200万円", "business": "和牛EC", "profile": "34歳"}),
        render_verdict({"result": "ALL 成立", "detail": "虎2名から満額成立"}),
    ):
        assert img.mode == "RGBA"
        # 右側（顔領域）の中央は透過（ビネットなし）
        assert img.getpixel((int(w * 0.72), int(h * 0.40)))[3] == 0
        # 左側カード領域は半透明フロストガラス
        assert 170 <= img.getpixel((int(w * 0.20), int(h * 0.35)))[3] < 255
        # 下部元動画テロップ帯（y=78%付近）にカードは掛からない
        assert img.getpixel((int(w * 0.20), int(h * 0.78)))[3] < 20


def test_長尺CTAカードはフロストガラスで上部描画される():
    img = render_cta("あなたが虎なら出資する？／理由もコメントで")
    w, h = SIZE
    assert img.mode == "RGBA"
    assert 180 <= img.getpixel((w // 2, int(h * 0.08)))[3] < 255
    assert img.getpixel((w // 2, h // 2))[3] == 0


def test_ショート字幕はShorts下部UI帯と右ボタン帯に被らない():
    w, h = SHORT_SIZE
    img = render_short_caption("一度の発注量が少ない分、原価が上がって利益が圧迫される構造になっている。")
    px = img.load()
    # 右ボタン帯（右端から160px）にはカード本体（alpha>=80）を描かない
    for x in range(w - 150, w, 4):
        for y in range(int(h * (1 - SHORT_BOTTOM)), h, 4):
            assert px[x, y][3] < 40, f"右ボタン帯に被り: ({x},{y}) alpha={px[x, y][3]}"
    # 下部UI帯（下端から420px）にはカード本体を描かない
    for y in range(h - 420, h, 4):
        for x in range(0, w, 4):
            assert px[x, y][3] < 40, f"下部UI帯に被り: ({x},{y}) alpha={px[x, y][3]}"
    assert SHORT_SAFE_RIGHT >= 160
    assert SHORT_SAFE_BOTTOM >= 420


def test_ショート上部カードも右ボタン帯に被らない():
    w, h = SHORT_SIZE
    head = [[{"t": "百貨店より安い？", "c": "w"}]]
    for img in (
        render_short_frame(head),
        render_short_point("虎の指摘：原価が上がって利益が出ない"),
        render_short_cta("あなたが虎なら出資する？しない？理由もコメントで"),
    ):
        px = img.load()
        # 映像領域（中央16:9）は完全透過
        assert px[w // 2, int(h * SHORT_TOP) + 120][3] == 0
        # 右ボタン帯のカード領域（y=140..480, x=w-140..w-1）にカード本体が乗らない
        for x in range(w - 140, w, 8):
            for y in range(140, 480, 12):
                # ビネット（<=155）のみでガラスカード本体（>=180）は来ない
                assert px[x, y][3] < 170, f"右ボタン帯にカード被り: ({x},{y}) alpha={px[x, y][3]}"


def test_ショートffmpegフィルタはアンビエントぼかしと非重複enableを使う():
    vf, vh = video_filter(0)
    assert "gblur=" in vf
    assert vh == 608
    chain, last, n = filter_chain(
        [{"start": 0.0, "end": 2.0, "text": "あ"}],
        [{"at": 7.0, "sec": 3.5, "text": "論点"}],
    )
    assert "enable='not(between(t,7.000,10.500))'" in chain
    assert last == "[v3]" and n == 3


def test_既存最新レシピがoverflowingを通る():
    import json
    p = Path("/workspace/tora-kirinuki/recipes/2026-12-23-najima-biyoiryo-wakagaeri.json")
    if p.exists():
        r = json.loads(p.read_text(encoding="utf-8"))
        b = r["cards"]["brief"]
        errs = overflowing(
            b.get("amount", ""), b.get("business", ""), b.get("profile", ""),
            [pt.get("text", "") for pt in r["cards"].get("points") or []],
            verdict_detail=(r["cards"].get("verdict") or {}).get("detail", ""),
        )
        assert errs == [], errs
