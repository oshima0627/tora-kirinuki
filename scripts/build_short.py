#!/usr/bin/env python3
"""同じレシピから縦型ショートをビルドする。

  python scripts/build_short.py recipes/<id>.json --dry-run
  python scripts/build_short.py recipes/<id>.json

長尺（build_clip.py）とレシピを共有する。素材・候補・カードの文言をそのまま
使えるので、ショートを足しても調べ直しが要らない。

**2026-08-24 に作り直した。** 視聴者コメント「切り抜き方が下手でどういう意味なのか
全くわからない」（唯一付いたコメント）を受けて実物を測った結果、3つ直した。

  1. 開始点を話題の頭まで巻き戻す（19本中18本が発話の途中から始まっていた）
  2. 字幕を時間同期で焼く（それまでは1枚のPNGを全区間に重ねていた）
  3. 横のトリミングをやめる（元動画の要約テロップが左右に切れて読めなかった）
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_clip import probe_duration  # noqa: E402
from scripts.cards import (SHORT_BOTTOM, SHORT_SIZE, SHORT_TOP,  # noqa: E402
                           render_short_caption, render_short_cta,
                           render_short_frame, render_short_point)
from scripts.fetch_source import source_dir  # noqa: E402
from scripts.moments import rewind_to_topic_head  # noqa: E402
from scripts.recipe import (build_caption, build_description,  # noqa: E402
                            cta_enabled, points_of, short_cta_sec,
                            short_cta_text, short_dirname, shorts_of, validate,
                            validate_short)
from scripts.subtitles import (burn_plan, risky_lines,  # noqa: E402
                               unused_fixes)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "work"

DUR_TOLERANCE = 1.0
FPS = 30
# 締めの問い（docs/engagement.md）。最後の数秒、上帯の見出しを差し替える。
# 標準は4秒。数字ズレ型（8〜20秒）は3秒（recipe.short_cta_sec / shorts[i].cta_sec で上書き可）
SHORT_CTA_SEC = 4.0


def closing_cta(recipe: dict, length: float, index: int = 0) -> dict | None:
    """締めの問いを論点カードと同じ形（at/sec/text）で返す。無効なら None。"""
    sec = short_cta_sec(recipe, index)
    if not cta_enabled(recipe) or length <= sec * 2:
        return None
    return {"at": round(length - sec, 3), "sec": sec,
            "text": short_cta_text(recipe, index), "cta": True}


def load_cues(src_dir: Path) -> list[dict]:
    path = src_dir / "subs.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def plan_span(recipe: dict, cues: list[dict],
              index: int = 0) -> tuple[float, float, dict]:
    """実際にビルドする区間と、巻き戻しの着地点を返す。"""
    short = shorts_of(recipe)[index]
    landed = rewind_to_topic_head(short["start"], cues)
    return landed["start"], short["end"], landed


def head_of(recipe: dict, index: int = 0):
    """そのショートの上帯の見出し。

    **2026-09-10 まで `recipe["short"].get("head")` を直接読んでいた。**
    `shorts`（配列）だけのレシピは KeyError で落ち、`short` と `shorts` の
    両方があるレシピは **2本目に1本目の見出しが焼かれる**。ショート2本目は
    2026-09-07 に実装して以降まだ1本も作っていないので、実害は出ていない。
    """
    shorts = shorts_of(recipe)
    return shorts[index].get("head") if index < len(shorts) else None


def preflight(recipe: dict, src_dir: Path, cues: list[dict],
              index: int = 0) -> list[str]:
    validate(recipe)
    for w in validate_short(recipe, cues or None, index=index):
        print(f"! {w}")

    missing = []
    if not (src_dir / "source.mp4").exists():
        missing.append(f"{src_dir / 'source.mp4'} が無い")
    # **字幕が無ければ焼けない。** 字幕の無いショートを出したのが今回の原因
    if not cues:
        missing.append(f"{src_dir / 'subs.json'} が無い。fetch_source.py を先に実行すること")

    meta_path = src_dir / "meta.json"
    if meta_path.exists():
        dur = json.loads(meta_path.read_text(encoding="utf-8")).get("duration_sec")
        end = shorts_of(recipe)[index]["end"]
        if dur and end > dur:
            missing.append(
                f"short.end={end} が元動画の尺 {dur} を超えている")
    return missing


def _report(recipe: dict, start: float, end: float, landed: dict,
            plan: list[dict], cues: list[dict], index: int = 0) -> None:
    """--dry-run と本ビルドの両方で出す。**自動の行き過ぎを目で止めるため。**"""
    print(f"  切り出し {start:.1f}s - {end:.1f}s（{end - start:.1f}s）")
    asked = shorts_of(recipe)[index]["start"]
    if landed["start"] < asked:
        print(f"  巻き戻し {asked:.1f} → {start:.1f}"
              f"（-{asked - start:.1f}s）"
              f"[{landed['kind']}] {landed['line'][:44]}")
    print(f"  字幕 {len(plan)}枚")
    for p in plan:
        print(f"    {p['start']:6.2f}-{p['end']:6.2f}  {p['text']}")

    points = points_of(recipe, index)
    if points:
        print(f"  論点カード {len(points)}枚")
        for pt in points:
            print(f"    {float(pt['at']):6.2f}-"
                  f"{float(pt['at']) + float(pt['sec']):6.2f}  {pt['text']}")
    else:
        print("  論点カード なし（short.points で入れられる）")

    stale = unused_fixes(cues, start, end, recipe.get("fixes"))
    if stale:
        print(f"  ! recipe.fixes のうち当たらなかったもの: {'/ '.join(stale)}")

    risky = risky_lines(plan)
    if risky:
        # ASRは実測で「土橋さん→その悪さん」「焼き鳥3級→焼き鳥産」と崩れる。
        # 令和の虎は金額が命なので、焼く前に必ず人の目に掛ける
        print(f"  ! 数字を含む字幕が {len(risky)}行ある。ASRは金額と固有名詞を崩すので、"
              "映像で裏取りすること")
        for p in risky:
            print(f"    {p['start']:6.2f}  {p['text']}")


def video_filter(n_captions: int,
                 hide_spans: list[tuple[float, float]] | None = None) -> tuple[str, int]:
    """全面アンビエントぼかし背景＋中央16:9等倍映像＋フロストガラス下地を組む。

    **中央映像は横にトリミングしない。** 元動画の焼き込み要約テロップを左右で
    切らないため16:9等倍（1080x608）を維持し、上下の黒帯は1/4解像度の高速
    ガウシアンぼかし背景へ刷新する（案B：シネマティック・グラスモーフィズム型）。
    """
    w, h = SHORT_SIZE
    vy = int(h * SHORT_TOP)
    vh = h - vy - int(h * SHORT_BOTTOM)
    bw, bh = w // 4, h // 4
    parts = [
        f"[0:v]fps={FPS},split=2[bg_src][fg_src]",
        (f"[bg_src]scale={bw}:{bh}:force_original_aspect_ratio=increase,"
         f"crop={bw}:{bh},gblur=sigma=12,eq=brightness=-0.16:saturation=1.12,"
         f"scale={w}:{h}:flags=bilinear[bg]"),
        (f"[fg_src]scale={w}:{vh}:force_original_aspect_ratio=decrease,"
         f"pad={w}:{vh}:(ow-iw)/2:(oh-ih)/2:color=black[fg]"),
        f"[bg][fg]overlay=0:{vy}[v0]",
    ]
    if hide_spans:
        cond = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in hide_spans)
        parts.append(f"[v0][1:v]overlay=0:0:enable='not({cond})'[v1]")
    else:
        parts.append("[v0][1:v]overlay=0:0[v1]")
    return ";".join(parts), vh


def filter_chain(plan: list[dict],
                 points: list[dict]) -> tuple[str, str, int]:
    """(フィルタ連鎖, 最後のラベル, 画像入力の本数) を返す。

    入力は [0]=映像、[1]=下地、[2..]=字幕、そのあと論点カード。

    **論点カードは字幕より後ろに積む。** 逆にすると、上帯のカードは
    字幕に隠されないが、順番を間違えたことに気づけない。番号がずれると
    ffmpeg は黙って別の画像を重ねるので、ここは文字列で検証している。
    """
    hide_spans = [(float(pt["at"]), float(pt["at"]) + float(pt["sec"]))
                  for pt in points]
    chain, _ = video_filter(len(plan), hide_spans=hide_spans or None)
    for i, p in enumerate(plan):
        chain += (f";[v{i + 1}][{i + 2}:v]overlay=0:0:"
                  f"enable='between(t,{p['start']:.3f},{p['end']:.3f})'[v{i + 2}]")
    n = len(plan)
    for j, pt in enumerate(points):
        at = float(pt["at"])
        chain += (f";[v{n + 1 + j}][{n + 2 + j}:v]overlay=0:0:"
                  f"enable='between(t,{at:.3f},{at + float(pt['sec']):.3f})'"
                  f"[v{n + 2 + j}]")
    total = n + len(points)
    return chain, f"[v{total + 1}]", total + 1


def build(recipe_path: Path, dry_run: bool = False, index: int = 0) -> Path:
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    src = source_dir(recipe["source_video_id"])
    cues = load_cues(src)

    missing = preflight(recipe, src, cues, index=index)
    if missing:
        for m in missing:
            print(f"! {m}")
        raise SystemExit("素材が足りないので中断する")

    start, end, landed = plan_span(recipe, cues, index=index)
    plan = burn_plan(cues, start, end, fixes=recipe.get("fixes"))
    length = end - start
    name = short_dirname(recipe["id"], index)
    out = WORK / name

    print(f"[{'dry-run' if dry_run else 'build'}] {name}")
    _report(recipe, start, end, landed, plan, cues, index=index)
    print(f"  フック: {shorts_of(recipe)[index]['hook'][:44]}")
    cta = closing_cta(recipe, length, index)
    if cta:
        print(f"  締めの問い {cta['at']:.1f}-{length:.1f}s  {cta['text']}")
    if dry_run:
        return out

    out.mkdir(parents=True, exist_ok=True)
    caps = out / "captions"
    caps.mkdir(exist_ok=True)
    for f in caps.glob("*.png"):
        f.unlink()

    frame = out / "frame.png"
    # **下帯は字幕に譲る。** レシピの quote（固定引用）は焼かない。
    # 上帯の head が同じことを言っているうえ、固定の台詞は話者を取り違えさせる
    render_short_frame(head_of(recipe, index)).save(frame)

    inputs = ["-i", str(src / "source.mp4"), "-i", str(frame)]
    points = points_of(recipe, index)
    # 締めの問いは論点カードの後ろに積む（上帯で最後に勝つ。下帯の字幕は覆わない）
    cta = closing_cta(recipe, length, index)
    overlays = points + ([cta] if cta else [])
    chain, last, _ = filter_chain(plan, overlays)
    for i, p in enumerate(plan):
        png = caps / f"{i:03d}.png"
        render_short_caption(p["text"]).save(png)
        inputs += ["-i", str(png)]
    for j, pt in enumerate(overlays):
        png = caps / f"point_{j:02d}.png"
        (render_short_cta if pt.get("cta") else render_short_point)(
            pt["text"]).save(png)
        inputs += ["-i", str(png)]

    video = out / "video.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start}", *inputs,
         "-t", f"{length}", "-filter_complex", chain,
         "-map", last, "-map", "0:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20",
         "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
         str(video)], check=True, capture_output=True)

    actual = probe_duration(video)
    if abs(actual - length) > DUR_TOLERANCE:
        raise SystemExit(f"! 尺が合わない: 期待 {length:.1f}s / 実測 {actual:.1f}s")

    # サムネイルは完成映像の1コマを使う。下地と映像が合成された実際の見た目になる
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", str(video),
         "-frames:v", "1", str(out / "thumb.png")], check=True, capture_output=True)

    (out / "description.txt").write_text(build_description(recipe), encoding="utf-8")
    # TikTok へは手で投稿する。貼り付けるテキストをここで出しておく
    (out / "caption.txt").write_text(build_caption(recipe, index=index),
                                     encoding="utf-8")
    short = shorts_of(recipe)[index]
    (out / "meta.json").write_text(json.dumps({
        "id": name,
        "title": (short.get("title") or short["hook"])[:100],
        # #Shorts が無いと縦型でもショート棚に乗らないことがある
        "tags": (recipe.get("tags") or []) + ["Shorts"],
        "category_id": recipe.get("category_id", "22"),
        "privacy_status": recipe.get("privacy_status", "private"),
        "expected_channel_id": recipe["expected_channel_id"],
        "source_url": recipe["source_url"],
        **({"experiment": recipe["experiment"]} if recipe.get("experiment") else {}),
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    w, h = SHORT_SIZE
    print(f"✓ {video}  {actual:.1f}s  {w}x{h}  字幕{len(plan)}枚")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("recipe", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--index", type=int, default=0,
                    help="shorts の何本目か（0 起点。既定 0）")
    a = ap.parse_args()
    build(a.recipe, a.dry_run, index=a.index)


if __name__ == "__main__":
    main()
