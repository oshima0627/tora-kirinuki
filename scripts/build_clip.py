#!/usr/bin/env python3
"""切り抜き動画をビルドする。

  python scripts/build_clip.py recipes/<id>.json --dry-run
  python scripts/build_clip.py recipes/<id>.json

出力は work/<id>/ に video.mp4 / thumb.png / description.txt / meta.json。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.cards import (CHAPTER_LABELS, CTA_STACK_TOP, overflowing,  # noqa: E402
                           render_brief, render_chapter_bar, render_cta,
                           render_point, render_verdict)
from scripts.fetch_source import source_dir  # noqa: E402
from scripts.recipe import (build_description, cta_enabled,  # noqa: E402
                            cta_end_text, cta_start_text, long_length_warnings,
                            validate)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"

# 案件カードと判定カードは、かつて静止画の動画セグメントを作って本編の前後に
# 連結していた。**やめた。** 冒頭4秒が無音（実測-91dB）の止め絵になり、
# 新規チャンネルの初回配信で最も効く「最初の数秒」を捨てていた。
# いまは本編に重ねるので、音は0秒から鳴る。
CARD_SEC = 4.0          # 案件カード・判定カードの表示秒数
POINT_SEC = 3.5         # 論点カードの表示秒数
DUR_TOLERANCE = 1.0     # ビルド後の尺の許容差（秒）
FPS = 30

# 問いかけテロップ（docs/engagement.md）。冒頭は案件カードの直後、終盤は判定カードの直前
CTA_SEC = 6.0
CTA_GAP = 0.5           # 案件カード・判定カードとの間
CTA_SLIDE = 20.0        # 論点カードを避けて前後にずらす最大秒


def preflight(recipe: dict, src_dir: Path) -> list[str]:
    """素材の実在をまとめて確認する。

    ffmpeg が途中で落ちるより、何が足りないかを先に全部出したほうが直しやすい。
    レシピ自体の不備は ValueError で即座に落とす（規約違反の予防なので妥協しない）。
    """
    validate(recipe)
    for w in long_length_warnings(recipe):
        print(f"! {w}")

    missing = []
    for name in ("source.mp4", "subs.json"):
        if not (src_dir / name).exists():
            missing.append(f"{src_dir / name} が無い")

    brief = recipe["cards"].get("brief") or {}
    missing += overflowing(
        brief.get("amount", ""), brief.get("business", ""), brief.get("profile", ""),
        [p.get("text", "") for p in (recipe["cards"].get("points") or [])],
        verdict_detail=((recipe["cards"].get("verdict") or {}).get("detail") or ""))

    start, end = recipe["clip"]["start"], recipe["clip"]["end"]

    meta_path = src_dir / "meta.json"
    if meta_path.exists():
        dur = json.loads(meta_path.read_text(encoding="utf-8")).get("duration_sec")
        if dur and end > dur:
            missing.append(f"clip.end={end} が元動画の尺 {dur} を超えている")

    for i, p in enumerate(recipe["cards"].get("points") or []):
        if not (start <= p.get("at", -1) <= end):
            missing.append(
                f"論点カード[{i}] の at={p.get('at')} が clip({start}-{end}) の外にある")
    return missing


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def _run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)



def chapter_plan(recipe: dict, cards: Path,
                 length: float) -> list[tuple[Path, float, float]]:
    """極細チャプター進捗バー（4段階）の (PNG, 開始, 終了) を返す。"""
    if length <= 0:
        return []
    n = len(CHAPTER_LABELS)
    t1 = min(length * 0.25, max(CARD_SEC, brief_at(recipe) + CARD_SEC))
    t3 = max(t1, length - max(CARD_SEC, length * 0.12))
    t2 = (t1 + t3) / 2.0
    bounds = [0.0, t1, t2, t3, length]
    return [
        (cards / f"chap_{i}.png", bounds[i], bounds[i + 1])
        for i in range(n)
        if bounds[i + 1] > bounds[i]
    ]


def overlay_plan(recipe: dict, cards: Path, length: float) -> list[tuple[Path, float, float]]:
    """(PNG, 表示開始, 表示終了) を本編の時間軸で返す。

    案件カードは冒頭、論点カードは指定秒、判定カードは末尾。すべて重ねるので
    尺は本編と一致する（連結していた頃は前後に4秒ずつ足されていた）。
    """
    start = recipe["clip"]["start"]
    b = brief_at(recipe)
    plan = [(cards / "brief.png", b, b + CARD_SEC)]
    for i, p in enumerate(recipe["cards"].get("points") or []):
        at = p["at"] - start
        plan.append((cards / f"point_{i}.png", at, at + POINT_SEC))
    plan.append((cards / "verdict.png", max(0.0, length - CARD_SEC), length))
    return plan


def brief_at(recipe: dict) -> float:
    """案件カードを出す秒（本編の時間軸）。既定は0秒。

    冒頭フック強化（2026-11-02〜）では0秒目に本題の場面を見せたいので、
    cards.brief_at で案件カードを後ろへずらせる（フックの論点カードを0秒に置く）。
    """
    return float((recipe.get("cards") or {}).get("brief_at") or 0.0)


def _overlaps(s: float, e: float, spans: list[tuple[float, float]]) -> bool:
    return any(s < b and a < e for a, b in spans)


def cta_plan(recipe: dict, length: float) -> list[tuple[str, float, float, float]]:
    """(文言, 開始, 終了, 帯の上端) を本編の時間軸で返す。

    論点カードと同じ上帯を使うので、**時間が重なるならまず前後にずらし**、
    CTA_SLIDE 秒以内に空きが無ければ論点カードの直下に積む。
    短すぎる本編（冒頭と終盤が重なる）では終盤だけ出す。
    """
    if not cta_enabled(recipe):
        return []
    start = recipe["clip"]["start"]
    spans = [(p["at"] - start, p["at"] - start + POINT_SEC)
             for p in recipe["cards"].get("points") or []]
    if brief_at(recipe) > 0:
        spans.append((brief_at(recipe), brief_at(recipe) + CARD_SEC))

    def place(t0: float, step: float, lo: float, hi: float):
        t = t0
        while abs(t - t0) <= CTA_SLIDE and lo <= t and t + CTA_SEC <= hi:
            if not _overlaps(t, t + CTA_SEC, spans):
                return t, 0.0
            t += step
        return t0, CTA_STACK_TOP

    lo, hi = CARD_SEC + CTA_GAP, length - CARD_SEC - CTA_GAP
    if hi - lo < CTA_SEC:
        return []
    plan = []
    end_t, end_top = place(hi - CTA_SEC, -0.5, lo, hi)
    if hi - lo >= CTA_SEC * 3:
        st_t, st_top = place(lo, 0.5, lo, end_t)
        plan.append((cta_start_text(recipe), st_t, st_t + CTA_SEC, st_top))
    plan.append((cta_end_text(recipe), end_t, end_t + CTA_SEC, end_top))
    return plan


def overlay_filter(plan: list[tuple[Path, float, float]]) -> str:
    """入力0の映像に、入力1.. のPNGを時間指定で順に重ねるフィルタを組む。

    **1回のエンコードで全部重ねる。** 以前はカード1枚ごとに ffmpeg を回していて、
    9枚なら9世代ぶんの再エンコード劣化とビルド時間がかかっていた。
    """
    parts = [f"[0:v]scale=1920:1080,fps={FPS}[v0]"]
    for i, (_, s, e) in enumerate(plan):
        parts.append(f"[v{i}][{i + 1}:v]overlay=0:0:"
                     f"enable='between(t,{s:.3f},{e:.3f})'[v{i + 1}]")
    return ";".join(parts)


def _thumbnail(recipe: dict, src: Path, out: Path) -> None:
    """サムネイルを作る。

    recipe に thumb があれば競合の型で組む（黒帯＋左右の写真＋吹き出し＋極太行）。
    無ければ案件カードをそのまま使う。
    """
    thumb = recipe.get("thumb")
    if not thumb:
        render_brief(recipe["cards"]["brief"], size=(1280, 720)).save(out / "thumb.png")
        return

    from PIL import Image

    from scripts.thumbnail import (compose_photos, render_thumbnail,
                                   skin_under_bubbles)

    def grab(at: float, name: str) -> Image.Image:
        p = out / name
        _run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{at}",
              "-i", str(src / "source.mp4"), "-frames:v", "1", str(p)])
        return Image.open(p)

    faces = thumb.get("faces") or []
    frames = [grab(f["at"], f"_face{i}.png") for i, f in enumerate(faces)]
    photo = compose_photos(
        frames,
        [f.get("x", 0.5) for f in faces],
        biases=[f.get("bias") for f in faces],
        # 立位の人物は頭がフレーム上部に近く、既定の PHOTO_TOP だと頭が切れることがある。
        # その face だけ crop_top を小さくして頭上に余白を作る
        tops=[f.get("crop_top") for f in faces],
        # 会話テロップが画面下いっぱいに出るカットは crop_bottom でテロップ帯を落とす
        bottoms=[f.get("crop_bottom") for f in faces],
    )

    render_thumbnail(photo, thumb.get("top"), thumb.get("bubbles"),
                     thumb.get("bottom")).save(out / "thumb.png")

    # **目視で判定しない。** 2026-09-02 に「見た感じ大丈夫」で通した5本のうち
    # 4本が実際には吹き出しで顔を隠していた。落とさず警告にとどめるのは、
    # 肌色判定が木の椅子や肌色の服にも反応するため（人が見て決める）
    n, box = skin_under_bubbles(photo, thumb.get("top"), thumb.get("bubbles"),
                                thumb.get("bottom"))
    if n:
        print(f"! 吹き出しが顔に被っている: 肌色 {n:,}px"
              f"（範囲 x={box[0]}..{box[2]} y={box[1]}..{box[3]}）")
        print("  thumb.faces[].bias を 0.34 から下げること。x は動かさない")


def build(recipe_path: Path, dry_run: bool = False,
          thumb_only: bool = False) -> Path:
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    src = source_dir(recipe["source_video_id"])

    missing = preflight(recipe, src)
    if missing:
        for m in missing:
            print(f"! {m}")
        raise SystemExit("素材が足りないので中断する")

    start, end = recipe["clip"]["start"], recipe["clip"]["end"]
    length = end - start
    points = recipe["cards"].get("points") or []
    out = WORK / recipe["id"]

    # **サムネは1回では決まらない。** 顔の切り取りも吹き出しの高さも、
    # 実物を見て直すことになる。そのたびに15分の再エンコードを挟むと
    # 確認そのものが雑になるので、絵だけ作り直せるようにしてある
    if thumb_only:
        out.mkdir(parents=True, exist_ok=True)
        _thumbnail(recipe, src, out)
        print(f"✓ {out / 'thumb.png'}")
        return out

    if dry_run:
        print(f"[dry-run] {recipe['id']}")
        print(f"  切り出し {start:.1f}s - {end:.1f}s（{length:.1f}s）")
        print(f"  論点カード {len(points)} 枚")
        for text, cs, ce, top in cta_plan(recipe, length):
            print(f"  問いかけ {cs:6.1f}-{ce:6.1f}s"
                  f"{'（論点カードの下）' if top else ''}  {text}")
        print(f"  合計尺の見込み {length:.1f}s（カードは重ねるので尺は増えない）")
        return out

    out.mkdir(parents=True, exist_ok=True)
    cards = out / "cards"
    cards.mkdir(exist_ok=True)

    render_brief(recipe["cards"]["brief"]).save(cards / "brief.png")
    render_verdict(recipe["cards"].get("verdict") or {}).save(cards / "verdict.png")
    for i, p in enumerate(points):
        render_point(p["text"]).save(cards / f"point_{i}.png")
    for i in range(len(CHAPTER_LABELS)):
        render_chapter_bar(i).save(cards / f"chap_{i}.png")

    plan = overlay_plan(recipe, cards, length)
    # 問いかけは判定カード（末尾）より前に積む。判定カードが最後に乗る
    ctas = cta_plan(recipe, length)
    for i, (text, s, e, top) in enumerate(ctas):
        render_cta(text, top).save(cards / f"cta_{i}.png")
        plan.insert(len(plan) - 1, (cards / f"cta_{i}.png", s, e))
        print(f"  問いかけ {s:6.1f}-{e:6.1f}s"
              f"{'（論点カードの下）' if top else ''}  {text}")
    # 極細チャプター進捗バーは最背面に積む（論点・問いかけカードが上に重なる）
    plan = chapter_plan(recipe, cards, length) + plan
    video = out / "video.mp4"
    # 尺は -t で明示する（-ss だけだと入力側の丸めで伸びる）
    # **-t は出力側に置く。** 入力の -i と次の -i のあいだに書くと、
    # 後続のPNG入力に対する指定として解釈され、切り出しの終端が効かない
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-ss", f"{start}", "-i", str(src / "source.mp4")]
    for png, _, _ in plan:
        cmd += ["-i", str(png)]
    cmd += ["-t", f"{length}",
            "-filter_complex", overlay_filter(plan),
            "-map", f"[v{len(plan)}]", "-map", "0:a",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(video)]
    _run(cmd)

    expected = length
    actual = probe_duration(video)
    if abs(actual - expected) > DUR_TOLERANCE:
        raise SystemExit(f"! 尺が合わない: 期待 {expected:.1f}s / 実測 {actual:.1f}s")

    (out / "description.txt").write_text(build_description(recipe), encoding="utf-8")
    _thumbnail(recipe, src, out)
    (out / "meta.json").write_text(json.dumps({
        "id": recipe["id"],
        "title": recipe["title"],
        "tags": recipe.get("tags") or [],
        "category_id": recipe.get("category_id", "22"),
        "privacy_status": recipe.get("privacy_status", "private"),
        "expected_channel_id": recipe["expected_channel_id"],
        "source_url": recipe["source_url"],
        **({"experiment": recipe["experiment"]} if recipe.get("experiment") else {}),
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"✓ {video}  {actual:.1f}s")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("recipe", type=Path)
    ap.add_argument("--dry-run", action="store_true",
                    help="素材の確認と尺の試算だけ行う")
    ap.add_argument("--thumb-only", action="store_true",
                    help="thumb.png だけ作り直す（本編は再エンコードしない）")
    a = ap.parse_args()
    build(a.recipe, a.dry_run, a.thumb_only)


if __name__ == "__main__":
    main()
