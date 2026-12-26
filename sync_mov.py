"""Batch-check MOV tracks and optionally retime video to the audio clock."""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys


TOLERANCE = 0.080  # seconds, for metadata checks only
PREFIX = "BM_result_"
HEADER = ["file", "video_start_s", "video_duration_s", "audio_start_s",
          "audio_duration_s", "video_speed", "decision", "result",
          "output_start_delta_s", "output_duration_delta_s", "detail"]


@dataclass(frozen=True)
class Track:
    start: float
    duration: float
    index: int = 0
    frames: str = ""
    codec: str = ""


def run(*args):
    result = subprocess.run(
        [str(arg) for arg in args], stdin=subprocess.DEVNULL,
        capture_output=True, encoding="utf-8", errors="replace", check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip()[-450:] or f"{args[0]} failed")
    return result.stdout


def probe(path):
    raw = run("ffprobe", "-v", "error", "-protocol_whitelist", "file",
              "-f", "mov", "-show_streams", "-of", "json", path)
    streams_in_file = json.loads(raw)["streams"]
    tracks = []
    for kind in ("video", "audio"):
        streams = [s for s in streams_in_file
                   if s["codec_type"] == kind and not s.get("disposition", {}).get("attached_pic")]
        if len(streams) != 1:
            raise ValueError(f"Expected one {kind} track, found {len(streams)}")
        s = streams[0]
        start, duration = float(s["start_time"]), float(s["duration"])
        if not math.isfinite(start) or not math.isfinite(duration) or duration <= 0:
            raise ValueError(f"Invalid timing for {kind}")
        tracks.append(Track(start, duration, s["index"], s.get("nb_frames", ""),
                            s.get("codec_name", "")))
    return tuple(tracks)


def classify(video, audio):
    """Use track metadata only. A candidate is not proof of bad lip sync."""
    v, a = video.duration, audio.duration
    ratio = v / a
    delta = audio.start - video.start
    if not 0.80 <= ratio <= 1.20 or min(v, a) < 1:
        return "review_duration"
    if abs(delta - v) < max(0.15, 0.02 * v) or abs(delta + a) < max(0.15, 0.02 * a):
        return "split"
    # Empirical signature observed in affected clips, not a universal rate.
    if abs(delta) > 0.5 and not 0.9185 <= ratio <= 0.9195:
        return "review_offset"
    if abs(v - a) > max(0.10, 0.003 * a):
        return "drift"
    return "review_offset" if abs(delta) > TOLERANCE else "ok"


def validate(video, audio, new_video, new_audio):
    if max(abs(new_video.start), abs(new_audio.start),
           abs(new_video.start - new_audio.start),
           abs(new_video.duration - new_audio.duration),
           abs(new_audio.duration - audio.duration)) > TOLERANCE:
        raise ValueError("Output timing outside tolerance")
    for before, after in ((video, new_video), (audio, new_audio)):
        if before.codec != after.codec:
            raise ValueError("Codec changed")
        if before.frames and before.frames != after.frames:
            raise ValueError("Frame count changed or unavailable")


def repair(source, dest, video, audio):
    """Apply independent offsets, scale video timestamps only, then stream-copy."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(".part.mov")
    if dest.exists() or temp.exists():
        raise FileExistsError("Output already exists")
    options = ("-protocol_whitelist", "file", "-f", "mov")
    try:
        run("ffmpeg", "-nostdin", "-n", "-v", "error", "-xerror", "-copyts",
            *options, "-itsoffset", f"{-video.start:.9f}",
            "-itsscale", f"{audio.duration / video.duration:.12f}", "-i", source,
            *options, "-itsoffset", f"{-audio.start:.9f}", "-i", source,
            "-map", f"0:{video.index}", "-map", f"1:{audio.index}",
            "-c", "copy", "-write_tmcd", "0", temp)
        v, a = probe(temp)
        validate(video, audio, v, a)
        temp.rename(dest)
        return round(v.start - a.start, 6), round(v.duration - a.duration, 6)
    finally:
        temp.unlink(missing_ok=True)


def csv_cell(value):
    # Avoid spreadsheet formulas in filenames or diagnostics.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def batch(folder, recursive=False, fix=False, output=None):
    paths = folder.rglob("*") if recursive else folder.iterdir()
    files = sorted(p for p in paths if p.suffix.lower() == ".mov"
                   and not p.is_symlink() and p.is_file()
                   and not any(part.startswith(PREFIX) for part in p.relative_to(folder).parts)
                   and p.resolve().is_relative_to(folder.resolve()))
    if not files:
        print("No MOV files found / 未找到 MOV 文件")
        return 0
    out = (output or folder) / datetime.now().strftime(PREFIX + "%Y%m%d_%H%M%S_%f")
    out.mkdir(parents=True)
    errors = 0
    with (out / "report.csv").open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=HEADER)
        writer.writeheader()
        for i, path in enumerate(files, 1):
            rel = path.relative_to(folder)
            row = {"file": str(rel), "result": "unchanged"}
            try:
                v, a = probe(path)
                decision = classify(v, a)
                row.update(video_start_s=v.start, video_duration_s=v.duration,
                           audio_start_s=a.start, audio_duration_s=a.duration,
                           video_speed=round(v.duration / a.duration, 7), decision=decision)
                if fix and decision in ("split", "drift"):
                    dest = out / rel.parent / (path.stem + "_sync.mov")
                    start_diff, duration_diff = repair(path, dest, v, a)
                    row.update(result="written", output_start_delta_s=start_diff,
                               output_duration_delta_s=duration_diff)
            except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
                row.update(result="error", detail=str(exc))
                errors += 1
            writer.writerow({key: csv_cell(value) for key, value in row.items()})
            fp.flush()
            print(f"[{i}/{len(files)}] {rel}  {row.get('decision', '')}  {row['result']}",
                  flush=True)
    print("Report / 检测报告:", out / "report.csv")
    if fix:
        print("Check sync at the start, middle and end. / 请抽查开头、中间和结尾的口型。")
    return 1 if errors else 0


def choose_folder(args):
    from tkinter import Tk, filedialog, messagebox
    root = Tk()
    root.withdraw()
    try:
        folder = filedialog.askdirectory(title="选择素材目录 / Select a MOV folder")
        if not folder:
            return False
        args.folder = Path(folder)
        args.recursive = messagebox.askyesno("Scope / 扫描范围",
                                            "包含子文件夹？\nInclude subfolders?", default="no")
        choice = messagebox.askyesnocancel(
            "MOV Sync",
            "要为疑似异常的素材生成校正副本吗？选“否”只生成报告。\n"
            "仅适用于声画同时开始、速度差恒定的素材。请先备份。\n\n"
            "Write corrected copies of candidates? No = report only.\n"
            "Assumes a shared start and linear drift. Keep originals.",
            default="no")
        args.fix = choice
        return choice is not None
    finally:
        root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", help="MOV folder (omit for dialogs)")
    parser.add_argument("--fix", action="store_true", help="write copies of split/drift candidates")
    parser.add_argument("--recursive", action="store_true", help="include subfolders")
    parser.add_argument("--output", type=Path, help="parent directory for the results")
    args = parser.parse_args()
    if args.folder is None:
        try:
            if not choose_folder(args):
                return 0
        except ImportError:
            parser.error("Tk unavailable. Pass a folder path / 请在命令行指定素材目录")
    if not args.folder.is_dir():
        parser.error("Folder not found / 找不到素材目录")
    for tool in (["ffprobe", "ffmpeg"] if args.fix else ["ffprobe"]):
        if not shutil.which(tool):
            parser.error(f"{tool} missing from PATH / 找不到 {tool}，请检查 PATH")
    try:
        return batch(args.folder.resolve(), args.recursive, args.fix, args.output)
    except OSError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
