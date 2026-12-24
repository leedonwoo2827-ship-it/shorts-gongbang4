"""join — 비문학: 단원(지문 하나)의 장 영상들(04_bundle/<id>/out/<id>.mp4)을 이어 붙여 3분 한 편으로.

  <단원>/05_full/<단원>.mp4   (ffmpeg concat 필터로 다시 인코딩 — 장마다 음성 길이가 달라도 어긋나지 않게)
  <단원>/05_full/<단원>.jpg   썸네일(1장 썸네일 복사)
쇼츠 상한 180초를 넘으면 경고만 남긴다(자르지 않는다).
TODO(다음): 장 사이 1초 챕터 카드 · 진행 레일.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import List

from . import config
from .job import Job
from .log import detail, log
from .s5_render import ffmpeg

LIMIT = 180.0


def _dur(p: Path) -> float:
    exe = shutil.which("ffprobe")
    if not exe:
        return 0.0
    out = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)],
                         capture_output=True, encoding="utf-8")
    try:
        return float(json.loads(out.stdout)["format"]["duration"])
    except Exception:
        return 0.0


def full_path(unit) -> Path:
    return unit.dir / "05_full" / f"{unit.prefix}.mp4"


def join_unit(job: Job, unit) -> Path:
    ids = [s for s in job.ids() if s.startswith(unit.prefix + "-")]
    vids = [job.video(s) for s in ids]
    missing = [s for s, v in zip(ids, vids) if not v.exists()]
    if missing:
        raise SystemExit(f"{unit.prefix}: 아직 영상이 없는 장이 있어요 — {', '.join(missing)}")
    out = full_path(unit)
    out.parent.mkdir(parents=True, exist_ok=True)
    c = config.load()["render"]
    cmd = [ffmpeg(), "-y", "-loglevel", "error"]
    for v in vids:
        cmd += ["-i", str(v)]
    n = len(vids)
    fc = "".join(f"[{i}:v][{i}:a]" for i in range(n)) + f"concat=n={n}:v=1:a=1[v][a]"
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", str(c["preset"]),
            "-crf", str(c["crf"]), "-pix_fmt", "yuv420p", "-r", str(c["fps"]), "-c:a", "aac", "-b:a", "192k",
            "-ar", "48000", "-movflags", "+faststart", str(out)]
    detail("  " + " ".join(cmd))
    log(f"  {unit.prefix} 장 {n}개를 한 편으로 잇는 중이에요 …")
    subprocess.run(cmd, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    thumb = vids[0].with_suffix(".jpg")
    if thumb.exists():
        shutil.copy2(thumb, out.with_suffix(".jpg"))
    d = _dur(out)
    if d > LIMIT:
        log(f"  △ {unit.prefix} 합본이 {d:.0f}초로 쇼츠 상한(180초)을 넘어요 — 장당 목표 초(shorts.target_seconds)를 줄여 다시 만들어 주세요")
    log(f"  ✓ {unit.prefix} 합본 완성 — {out.relative_to(job.dir)} ({d:.0f}초)")
    return out


def run(job: Job, only=None, **_) -> List[Path]:
    units = job.units
    if only:
        want = {w.rsplit("-", 1)[0] if w.count("-") >= 2 else w for w in only}
        units = [u for u in units if u.prefix in want]
    return [join_unit(job, u) for u in units]
