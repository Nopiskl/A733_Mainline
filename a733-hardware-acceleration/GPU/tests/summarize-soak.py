#!/usr/bin/env python3
"""Summarize activity, not display presentation times, from wayland-soak.sh."""
import argparse
import datetime as dt
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("directory", type=Path)
parser.add_argument("--seconds", type=int, default=600)
args = parser.parse_args()
timeline, cube, gears = [(args.directory / name).read_text()
                         for name in ("timeline.log", "vkcube.log", "es2gears.log")]
times = [dt.datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
         for t in re.findall(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$", timeline, re.M)]
if len(times) != 2:
    parser.error("incomplete timeline")
duration = int((times[1] - times[0]).total_seconds())
samples = [(int(t), int(n)) for t, n in re.findall(r"utc_epoch=(\d+) commits=(\d+)", cube)]
commits = re.search(r"^surface_commits=(\d+)$", cube, re.M)
intervals = [(int(n), float(s), float(f)) for n, s, f in
             re.findall(r"(\d+) frames in ([\d.]+) seconds = ([\d.]+) FPS", gears)]
temps = [int(v) for v in re.findall(r"max_temp_mC=(\d+)", timeline)]
freqs = [int(v) for v in re.findall(r"freq=(\d+)", timeline)]
if len(samples) < 2 or not commits or not intervals or not temps or not freqs:
    parser.error("missing activity samples")
gears_time = sum(s for n, s, f in intervals)
frames = sum(n for n, s, f in intervals)
max_gap = max(t2 - t1 for (t1, _), (t2, _) in zip(samples, samples[1:]))
print(f"start={times[0].isoformat()} end={times[1].isoformat()} wall_s={duration}")
print(f"cube_surface_commits={commits[1]} periodic_samples={len(samples)} max_log_gap_s={max_gap}")
print(f"gears_reports={len(intervals)} reported_frames={frames} reported_s={gears_time:.1f}")
print(f"gears_mean_fps_approx={frames/gears_time:.2f} min_interval_fps={min(i[2] for i in intervals):.3f}")
print(f"telemetry_samples={len(temps)} highest_zone_C={max(temps)/1000:.3f} peak_gpu_MHz={max(freqs)/1e6:g}")
checks = {
    "timed_stop": "timeout_status vkcube=124 gears=124" in timeline,
    "duration": duration >= args.seconds,
    "device": "Selected GPU 0: PowerVR B-Series BXM-4-64 MC1" in cube,
    "cube_progress": all(b > a for (_, a), (_, b) in zip(samples, samples[1:]))
                     and int(commits[1]) >= samples[-1][1],
    "cube_coverage": samples[0][0] - times[0].timestamp() < 35
                     and times[1].timestamp() - samples[-1][0] < 45 and max_gap < 45,
    "gears_coverage": gears_time >= args.seconds - 15 and all(i[0] > 0 for i in intervals),
}
print(" ".join(f"{name}={ok}" for name, ok in checks.items()))
raise SystemExit(0 if all(checks.values()) else 1)
