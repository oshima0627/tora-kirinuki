"""日本語を文節の境目で折り返す共通処理（2026-12-27 追加）。

1文字ずつ幅で折ると「分か／れる」「覚え／ておられる」のように語の途中で
改行される。そこで先に文節の切れ目を求め、文節の境目でしか折らない。
  1. budoux が入っていればそれを使う
  2. 無ければ janome が入っていれば形態素を文節にまとめる
  3. どちらも無ければ、漢字・カタカナ・英数字の連なり＋直後のひらがなを
     ひとかたまりにする文字種ルールで代用する
"""
from __future__ import annotations

import re

try:  # pragma: no cover - 環境依存
    import budoux as _budoux
    _BUDOUX = _budoux.load_default_japanese_parser()
except Exception:  # noqa: BLE001
    _BUDOUX = None

try:  # pragma: no cover - 環境依存
    from janome.tokenizer import Tokenizer as _JT
    _JANOME = _JT()
except Exception:  # noqa: BLE001
    _JANOME = None

NO_LINE_START = "、。，．！？!?」』）］｝〉》”’ー・ぁぃぅぇぉっゃゅょァィゥェォッャュョヽヾ々"
OPEN_BRACKETS = "（［｛「『〈《〔【"
CLOSE_BRACKETS = "）］｝」』〉》〕】"
_HIRA = re.compile(r"[ぁ-ゟ]")
_KATA = re.compile(r"[ァ-ヺヽヾヿー]")
_KANJI = re.compile(r"[一-龥々〆〇]")
_NUM = r"[0-9０-９A-Za-z][0-9０-９A-Za-z.,]*"
_UNIT = (r"パーセント|ポイント|項目|時間|キロ|メートル|トン|ドル|"
         r"[%％万億兆円年月日人名件回倍割歳個台本社校票席分秒店]")
_NO_SPLIT_PAIRS = ("から", "まで", "ので", "のに", "けど", "ても", "では", "には",
                   "とは", "への", "での", "より", "など", "ため", "よう", "する",
                   "して", "した", "され", "れる", "られ", "てい", "でい")
_KANJI_NUM = "〇零一二三四五六七八九十百千"
_NUM_UNIT_HEAD = "万億兆円人件名"


def _kind(ch: str) -> str:
    if (ch.isascii() and (ch.isalnum() or ch in ".,")) or "０" <= ch <= "９":
        return "a"
    if _KATA.match(ch):
        return "k"
    if _KANJI.match(ch):
        return "h"
    if _HIRA.match(ch):
        return "y"
    return "o"


def _script_chunks(text: str) -> list[str]:
    chunks: list[str] = []
    i = 0
    while i < len(text):
        k = _kind(text[i])
        j = i + 1
        if k == "a":
            # 数字＋助数詞（10年前、28店舗）はひとかたまり
            while j < len(text) and _kind(text[j]) == "a":
                j += 1
            m = re.compile(_UNIT).match(text, j)
            if m:
                j = m.end()
            if text[j:j + 1] in ("前", "後", "間", "以", "ぶ", "目") and j > i:
                j += 1
                if text[j - 1] == "以" and text[j:j + 1] in ("上", "下", "内", "降", "前"):
                    j += 1
            while j < len(text) and _kind(text[j]) == "y":
                j += 1
        elif k in ("k", "h"):
            while j < len(text) and _kind(text[j]) == k:
                j += 1
            while j < len(text) and _kind(text[j]) == "y":
                j += 1
        elif k == "y":
            while j < len(text) and _kind(text[j]) == "y":
                j += 1
        chunks.append(text[i:j])
        i = j
    # 接頭語「ご」「お」は次の語にくっつける
    out: list[str] = []
    carry = ""
    for c in chunks:
        if c in ("ご", "お") :
            carry += c
            continue
        out.append(carry + c)
        carry = ""
    if carry:
        out.append(carry)
    return out


def _janome_chunks(text: str) -> list[str]:
    chunks: list[str] = []
    glue_next = False
    prev_noun = False
    prev_counter = False
    for tok in _JANOME.tokenize(text):
        major, sub = tok.part_of_speech.split(",")[:2]
        attach = False
        if chunks:
            if glue_next:
                attach = True
            elif major in ("助詞", "助動詞") or sub in ("接尾", "非自立"):
                attach = True
            elif prev_noun and major == "名詞" and sub in ("一般", "固有名詞", "サ変接続"):
                attach = True
            elif prev_counter and tok.surface in ("前", "後", "間", "以上", "以下", "以内", "以降", "未満"):
                attach = True
        if attach:
            chunks[-1] += tok.surface
        else:
            chunks.append(tok.surface)
        glue_next = major == "接頭詞" or sub == "数"
        prev_counter = sub == "接尾" and tok.surface in ("年", "月", "日", "時", "分", "週")
        prev_noun = (major == "名詞" and sub not in ("非自立", "副詞可能")) or \
            (attach and prev_noun and major == "名詞")
    return chunks


def _number_inside(text: str) -> set[int]:
    inside: set[int] = set()
    for m in re.finditer(rf"(?:{_NUM}(?:{_UNIT})*)+", text):
        inside.update(range(m.start() + 1, m.end()))
    # 数字＋漢字の助数詞
    for m in re.finditer(r"[0-9０-９]+[年月日人名件回店舗個枚本]", text):
        inside.update(range(m.start() + 1, m.end()))
    return inside


def _merge_chunks(text: str, chunks: list[str]) -> list[str]:
    inside = _number_inside(text)
    out: list[str] = []
    pos = 0
    for c in chunks:
        if not c:
            continue
        if out:
            prev = out[-1]
            pair = prev[-1] + c[0]
            bad = (
                pos in inside
                or c[0] in NO_LINE_START
                or prev[-1] in OPEN_BRACKETS
                or pair in _NO_SPLIT_PAIRS
                or (prev[-1] in _KANJI_NUM and c[0] in _KANJI_NUM + _NUM_UNIT_HEAD)
                or (_KATA.match(prev[-1]) is not None and _KATA.match(c[0]) is not None)
                or (prev[-1] in "おご" and c[0] in "らりるれろ")
                or (prev[-1] == "に" and (c[0] == "対" or c.startswith(("よっ", "つい", "おい", "関"))))
                or (prev[-1] == "と" and c.startswith(("いう", "いっ", "どま", "どめ")))
                or (prev[-1] in "ごお" and _KANJI.match(c[0]) is not None and len(prev) <= 2 and prev.strip("「『（") in ("ご", "お"))
            )
            if bad:
                out[-1] = prev + c
                pos += len(c)
                continue
        out.append(c)
        pos += len(c)
    return out


def phrase_chunks(text: str) -> list[str]:
    if not text:
        return []
    chunks = None
    if _BUDOUX is not None:
        try:
            chunks = list(_BUDOUX.parse(text))
        except Exception:  # noqa: BLE001
            chunks = None
    if chunks is None and _JANOME is not None:
        try:
            chunks = _janome_chunks(text)
        except Exception:  # noqa: BLE001
            chunks = None
    if not chunks or "".join(chunks) != text:
        chunks = _script_chunks(text)
    return _merge_chunks(text, chunks)


def _te_prefix(u: str, width, room: float) -> str | None:
    """u の中で、テ形「〜て／〜で」の直後のうち room に収まる最後の位置まで。"""
    best = None
    for j in range(2, len(u)):
        if u[j - 1] in "てで" and _HIRA.match(u[j]) and u[j] not in "いるてはも" \
                and u[j] not in NO_LINE_START and width(u[:j]) <= room \
                and _content_len(u[j:]) > 1:
            best = u[:j]
    return best


def _content_len(s: str) -> int:
    return len(s.strip("　 「」『』（）()、。！？"))


def wrap_phrases(text: str, width, max_w: float, *, split_sentences: bool = False) -> list[str]:
    """width(s) は文字列の描画幅を返す関数。"""
    if text is None:
        return []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if "\n" in text:
        out: list[str] = []
        for part in text.split("\n"):
            out.extend(wrap_phrases(part, width, max_w, split_sentences=split_sentences) if part else [""])
        return out
    if split_sentences:
        parts, cur = [], ""
        for ch in text:
            cur += ch
            if ch in "。！？":
                parts.append(cur)
                cur = ""
        if cur:
            parts.append(cur)
        if len(parts) > 1:
            out = []
            for p in parts:
                out.extend(_wrap_one(p, width, max_w))
            return out
    return _wrap_one(text, width, max_w)


def _units(text: str, width, max_w: float) -> list[str]:
    chunks = phrase_chunks(text)
    units: list[str] = []
    depth = 0
    for c in chunks:
        if depth > 0 and units:
            units[-1] += c
        else:
            units.append(c)
        for ch in c:
            if ch in OPEN_BRACKETS:
                depth += 1
            elif ch in CLOSE_BRACKETS:
                depth = max(0, depth - 1)
    out: list[str] = []
    for u in units:
        if width(u) > max_w and any(ch in OPEN_BRACKETS for ch in u):
            for c in phrase_chunks(u):
                k = next((i for i, ch in enumerate(c) if ch in OPEN_BRACKETS and i > 0), None)
                if k is not None:
                    out.append(c[:k])
                    out.append(c[k:])
                else:
                    out.append(c)
        else:
            out.append(u)
    final: list[str] = []
    for u in out:
        if width(u) > max_w and len(u) > 1:
            final.extend(_split_long(u, width, max_w))
        else:
            final.append(u)
    return final


def _split_long(u: str, width, max_w: float) -> list[str]:
    parts: list[str] = []
    rest = u
    while width(rest) > max_w and len(rest) > 1:
        core = rest.rstrip(NO_LINE_START)
        if width(core) <= max_w:
            break
        n = 1
        while n < len(rest) and width(rest[:n + 1]) <= max_w:
            n += 1
        inside = _number_inside(rest)

        def ok(j: int) -> bool:
            return 0 < j < len(rest) and j not in inside \
                and rest[j] not in NO_LINE_START and rest[j - 1] not in OPEN_BRACKETS

        cut = 0
        for j in range(n, 0, -1):
            if ok(j) and rest[j - 1] in " 　":
                cut = j
                break
        if not cut:
            # 長い文節の中は、テ形「〜て／〜で」の直後を優先する
            # （コムドットのサムネで「たまらな／くなる」と割れた回帰に合わせる）
            for j in range(n, max(1, n // 2), -1):
                if ok(j) and rest[j - 1] in "てで" and _HIRA.match(rest[j]) \
                        and rest[j] not in "いるてはも":
                    cut = j
                    break
        if not cut:
            for j in range(n, max(1, n // 2), -1):
                if ok(j) and _HIRA.match(rest[j - 1]) and not _HIRA.match(rest[j]):
                    cut = j
                    break
        if not cut:
            for j in range(n, max(1, n // 2), -1):
                if ok(j) and rest[j - 1] in "はがをにへとでもの" and (rest[j - 1] + rest[j]) not in _NO_SPLIT_PAIRS:
                    cut = j
                    break
        if not cut:
            # 漢字→ひらがな（送りがな）の間でも折らない
            for j in range(n, 0, -1):
                if ok(j) and not (_KANJI.match(rest[j - 1]) and _KANJI.match(rest[j])) \
                        and not (_KANJI.match(rest[j - 1]) and _HIRA.match(rest[j])) \
                        and not (_HIRA.match(rest[j - 1]) and _HIRA.match(rest[j])):
                    cut = j
                    break
        if not cut:
            for j in range(n, 0, -1):
                if ok(j):
                    cut = j
                    break
        if not cut or _content_len(rest[cut:]) <= 1:
            break
        parts.append(rest[:cut])
        rest = rest[cut:]
    parts.append(rest)
    return parts


def _wrap_one(text: str, width, max_w: float) -> list[str]:
    if not text:
        return [text]
    units = _units(text, width, max_w)
    lines: list[list[str]] = []
    cur: list[str] = []
    for idx, u in enumerate(units):
        if cur and width("".join(cur) + u) > max_w and not all(ch in NO_LINE_START for ch in u):
            # 文節まるごとが残りの幅に入らないとき、その文節が1行より長く
            # 次の行でも折られるなら、テ形の直後で前半だけこの行に載せる
            head = _te_prefix(u, width, max_w - width("".join(cur)))
            if head:
                lines.append(cur + [head])
                cur = [u[len(head):]]
                continue
            lines.append(cur)
            cur = [u]
            continue
        if cur and u[0] in OPEN_BRACKETS:
            span = u
            for v in units[idx + 1:]:
                if any(ch in CLOSE_BRACKETS for ch in span):
                    break
                span += v
            if width("".join(cur) + span) > max_w:
                lines.append(cur)
                cur = [u]
                continue
        cur.append(u)
    if cur:
        lines.append(cur)
    # 最終行が短いときは前の行末の文節を下ろして揃える
    for _ in range(6):
        if len(lines) < 2 or len(lines[-2]) < 2:
            break
        prev = lines[-2]
        last_s = "".join(lines[-1])
        prev_s = "".join(prev)
        moved = prev[-1]
        cand_last = moved + last_s
        cand_prev = "".join(prev[:-1])
        if width(cand_last) > max_w or moved[-1:] in OPEN_BRACKETS or moved[-1:] in "、。，．！？!?":
            break
        before = abs(width(prev_s) - width(last_s))
        after = abs(width(cand_prev) - width(cand_last))
        short_last = _content_len(last_s) <= 4 or width(last_s) < width(prev_s) * 0.6
        if not short_last or after >= before or _content_len(cand_prev) <= 2:
            break
        lines[-2] = prev[:-1]
        lines[-1] = [moved] + lines[-1]
    for i in range(len(lines) - 1):
        while len(lines[i]) > 1 and lines[i][-1] and lines[i][-1][-1] in OPEN_BRACKETS:
            lines[i + 1] = [lines[i][-1]] + lines[i + 1]
            lines[i] = lines[i][:-1]
    return ["".join(ln) for ln in lines if "".join(ln)]


def phrase_boundaries(text: str) -> set[int]:
    bounds, acc = set(), 0
    for c in phrase_chunks(text):
        acc += len(c)
        bounds.add(acc)
    return bounds


def split_two(text: str, width) -> list[str] | None:
    """text を2行に割る。文節の境目のうち、左右の幅がいちばん揃う位置を選ぶ。
    文節の境目が無ければ None。"""
    text = text.strip()
    if len(text) < 2:
        return None
    bounds = phrase_boundaries(text)
    cands = []
    for i in sorted(bounds):
        if i <= 0 or i >= len(text):
            continue
        a, b = text[:i].rstrip(), text[i:].lstrip()
        if not a or not b:
            continue
        if b[0] in NO_LINE_START or a[-1] in OPEN_BRACKETS:
            continue
        if _content_len(a) < 2 or _content_len(b) < 2:
            continue
        cands.append((abs(width(a) - width(b)), [a, b]))
    if not cands:
        return None
    return min(cands, key=lambda c: c[0])[1]
