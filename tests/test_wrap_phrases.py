"""日本語の折り返しが語の途中で割れないこと（2026-12-27 大島さん指示）。"""
from PIL import Image, ImageDraw

from scripts.draw import pick_font, wrap

BAD_PAIRS = ["分か/れる", "覚え/て", "て/おら", "お/られ", "選/挙", "対/し", "と/いう"]
TEXTS = [
    "十年前の記憶と再審 国会で見方分かれる",
    "10年前のことについて覚えておられる方",
    "沖縄県知事選挙に立候補している古謝玄太氏の政策です",
    "10年前のことを覚えている人はどれだけいるだろうか",
]


def _check(text, lines):
    joined = "".join(lines)
    pos = 0
    for ln in lines[:-1]:
        pos += len(ln)
        pair = joined[pos - 1] + "/" + joined[pos]
        assert pair not in BAD_PAIRS, (pair, lines)
    assert joined.replace(" ", "") == text.replace(" ", "").replace("\n", ""), (joined, text)


def test_wrap_does_not_split_inside_words():
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    f = pick_font(60)
    for text in TEXTS:
        for w in (480, 560, 700, 860):
            _check(text, wrap(d, text, f, w))


def test_known_bad_breaks_are_gone():
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    f = pick_font(60)
    lines = wrap(d, "国会で見方分かれる", f, 420)
    assert not any(ln.endswith("分か") for ln in lines), lines
    lines = wrap(d, "10年前のことについて覚えておられる方", f, 560)
    assert not any(ln.endswith("覚え") for ln in lines), lines
