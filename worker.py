#!/usr/bin/env python3
"""Deterministic ingest, timeline assembly and dual-resolution FFmpeg export."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile
import urllib.request
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent

def run(*args):
    subprocess.run([str(a) for a in args], check=True)

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

def probe(path):
    p = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                                          "-show_format", "-of", "json", str(path)]))
    v = next((s for s in p["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in p["streams"] if s["codec_type"] == "audio"), None)
    duration = float(p["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0 or duration > 14400:
        raise ValueError(f"Unexpected duration: {duration}")
    return dict(seconds=duration, width=v["width"] if v else None,
                height=v["height"] if v else None, audio=bool(a),
                video=bool(v), size_bytes=Path(path).stat().st_size)

def decode(path):
    run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path, "-f", "null", "-")

def ingest(args):
    rows = load(args.manifest)
    media = ROOT / "media"
    media.mkdir(exist_ok=True)
    report = []
    for row in rows:
        if args.ids and row["id"] not in args.ids:
            continue
        name = row["id"]
        if not name.replace("-", "").replace("_", "").isalnum():
            raise ValueError("Invalid source ID")
        url = row["url"]
        if urlparse(url).scheme != "https":
            raise ValueError("Only HTTPS source URLs are supported")
        ext = Path(urlparse(url).path).suffix.lower()
        if ext not in (".mp4", ".mov", ".webm", ".mkv"):
            ext = ".mp4"
        path = media / (name + ext)
        tmp = path.with_suffix(path.suffix + ".part")
        try:
            if not path.exists():
                req = urllib.request.Request(url, headers={"User-Agent": "AncientWisdomEditor/1.0"})
                with urllib.request.urlopen(req, timeout=90) as response, tmp.open("wb") as dest:
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        dest.write(block)
                        if dest.tell() > 1024**3:
                            raise ValueError("Source exceeds 1 GiB cap")
                tmp.replace(path)
            info = probe(path)
            if not info["video"]:
                raise ValueError("No video stream")
            run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", path,
                "-t", "2", "-f", "null", "-")
            with path.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            report.append(dict(id=name, path=str(path), **info, sha256=digest,
                               status="initial_decode_passed"))
        except Exception as e:
            tmp.unlink(missing_ok=True)
            report.append(dict(id=name, status="failed", reason=str(e)[:300]))
        print(report[-1], flush=True)
        save(media / "ingest_report.json", report)
    return 0 if report and all(r["status"] == "initial_decode_passed" for r in report) else 1

AUTHENTIC_KINDS = {"moving", "interview"}
BODY_KINDS = AUTHENTIC_KINDS | {"reading", "graphic", "animated_photo", "illustration", "ai"}
NON_BODY_KINDS = {"intro", "ending"}
TIMING_EPS = 0.001
INTRO_FRAME_TOLERANCE = 1 / 24 + TIMING_EPS


def validate_timeline(t):
    scope = t.get("scope", "documentary")
    if scope not in ("documentary", "preview"):
        raise ValueError("Timeline scope must be documentary or preview")
    shots = t["shots"]
    if not shots:
        raise ValueError("Empty timeline")
    fresh, experts = set(), set()
    total, body, moving = 0.0, 0.0, 0.0
    intro_at = None
    ending_seen = False
    last_reading_end = None
    for i, shot in enumerate(shots):
        length = float(shot["duration"])
        start = float(shot.get("start", 0))
        if not math.isfinite(length) or not math.isfinite(start) or length <= 0 or start < 0:
            raise ValueError("Invalid shot time")
        if not shot.get("credit"):
            raise ValueError("Missing credit: " + shot["source"])
        kind = shot["kind"]
        if kind not in BODY_KINDS | NON_BODY_KINDS:
            raise ValueError("Unknown shot kind")
        if kind == "intro":
            if intro_at is not None:
                raise ValueError("Channel intro may appear at most once")
            if abs(length - 45) > INTRO_FRAME_TOLERANCE:
                raise ValueError("Use the approved 45-second channel intro")
            if not shot.get("native_audio"):
                raise ValueError("Channel intro must preserve its approved native audio")
            intro_at = total
        elif kind == "ending":
            if ending_seen or i != len(shots) - 1:
                raise ValueError("A channel ending must be a single last segment")
            ending_seen = True
        else:
            body += length
        if kind == "reading":
            if last_reading_end is not None and total - last_reading_end < 180 - TIMING_EPS:
                raise ValueError("Reading gap must be at least 180 seconds")
            last_reading_end = total + length
        if kind in AUTHENTIC_KINDS:
            moving += length
            if shot.get("fresh"):
                fresh.add(shot["source"])
        if kind == "interview":
            if not shot.get("native_audio"):
                raise ValueError("Interview must preserve native audio")
            experts.add(shot.get("expert_id") or shot["source"])
        total += length
    if body <= 0:
        raise ValueError("Timeline has no editorial body")
    ratio = moving / body
    mix_met = .70 - 1e-9 <= ratio <= .80 + 1e-9
    if scope == "preview":
        if not 60 - TIMING_EPS <= total <= 90 + TIMING_EPS:
            raise ValueError("Representative preview must run 60–90 seconds")
    else:
        if intro_at is None or not 15 - TIMING_EPS <= intro_at <= 30 + TIMING_EPS:
            raise ValueError("Documentary requires exactly one 45-second intro after a 15–30-second hook")
        minimum_fresh = max(10, int(t.get("fresh_source_minimum", 10)))
        if len(fresh) < minimum_fresh:
            raise ValueError(f"Only {len(fresh)} distinct fresh moving sources; need {minimum_fresh}")
        minimum_experts = int(t.get("interview_minimum", 2))
        if not 0 <= minimum_experts <= 4:
            raise ValueError("Interview minimum must be between zero and four")
        if len(experts) < minimum_experts:
            raise ValueError(f"Only {len(experts)} distinct interview sources; need {minimum_experts}")
        reason = t.get("interview_fallback_reason")
        if len(experts) < 2 and (not isinstance(reason, str) or not reason.strip()):
            raise ValueError("Document the licensed interview constraint and sourced narration fallback")
        if len(experts) > 4:
            raise ValueError("Documentary should feature at most four professional sources")
        if not mix_met:
            raise ValueError(f"Authentic body footage is {ratio:.2%}; required 70–80% (preferred 75%)")
    return dict(scope=scope, seconds=total, body_seconds=body, authentic_seconds=moving,
                fresh_sources=len(fresh), interview_sources=len(experts), moving_fraction=ratio,
                authentic_body_fraction=ratio, authentic_target_fraction=.75, authentic_mix_met=mix_met,
                mix_enforced=scope == "documentary",
                editorial_review_required=True)


def validate(args):
    print(json.dumps(validate_timeline(load(args.timeline)), indent=2))
    return 0


def render_shot(shot, out, w, h, fps=24):
    source = Path(shot["file"])
    info = probe(source)
    length = float(shot["duration"])
    start = float(shot.get("start", 0))
    if not info["video"] or start + length > info["seconds"] + 0.04:
        raise ValueError(f"Source too short or not video: {source.name}")
    native = bool(shot.get("native_audio"))
    if native and not info["audio"]:
        raise ValueError(f"Missing original audio: {source.name}")
    vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}"
    options = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", str(start), "-i", str(source)]
    if not native:
        options += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    options += ["-t", str(length), "-map", "0:v:0", "-map", "0:a:0" if native else "1:a:0",
                "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-pix_fmt", "yuv420p", "-ar", "48000", "-ac", "2",
                "-c:a", "aac", "-b:a", "192k", "-threads", "2", str(out)]
    run(*options)
    result = probe(out)
    if abs(result["seconds"] - length) > .15 or not result["audio"]:
        raise ValueError("Shot duration or audio verification failed")
    return result

def assemble(args):
    t = load(args.timeline)
    gate = validate_timeline(t)
    w, h = (3840, 2160) if args.resolution == "4k" else (1920, 1080)
    prefix = "preview_workprint" if gate["scope"] == "preview" else "workprint"
    dest = ROOT / "exports"
    dest.mkdir(exist_ok=True)
    narration = Path(t["narration"])
    na = probe(narration)
    if not na["audio"] or abs(na["seconds"] - gate["seconds"]) > .25:
        raise ValueError("Narration must be aligned to the final timeline, including interview gaps")
    with tempfile.TemporaryDirectory(prefix="aw-render-") as folder:
        folder = Path(folder)
        paths, native_ranges, report = [], [], []
        offset = 0.0
        for i, shot in enumerate(t["shots"]):
            out = folder / f"{i:05d}.mp4"
            result = render_shot(shot, out, w, h)
            paths.append(out)
            length = float(shot["duration"])
            report.append(dict(source=shot["source"], credit=shot["credit"], start=offset,
                               end=offset+length, kind=shot["kind"], **result))
            if shot.get("native_audio"):
                native_ranges.append((offset, offset+length))
            offset += length
        listing = folder / "concat.txt"
        listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in paths))
        joined = folder / "joined.mp4"
        run("ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "concat", "-safe", "0",
            "-i", listing, "-c", "copy", joined)
        af = "[1:a]aresample=48000,aformat=channel_layouts=stereo"
        if native_ranges:
            expr = "+".join(f"between(t,{a:.6f},{b:.6f})" for a,b in native_ranges)
            af += f",volume=0:enable='{expr}'"
        af += "[vo];[0:a][vo]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
        output = dest / f"{prefix}_{args.resolution}.mp4"
        run("ffmpeg", "-nostdin", "-y", "-v", "error", "-i", joined, "-i", narration,
            "-filter_complex", af, "-map", "0:v:0", "-map", "[a]", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", output)
    final = probe(output)
    if abs(final["seconds"] - gate["seconds"]) > 1:
        raise ValueError("Final timeline duration mismatch")
    decode(output)
    save(dest / f"{prefix}_report.json", dict(gate=gate, output=final, shots=report,
         status="workprint_requires_full_editorial_review"))
    print(output)
    return 0

def export(args):
    source = Path(args.master)
    info = probe(source)
    if not info["audio"] or not info["video"] or abs(info["seconds"]-args.expected_seconds) > .5:
        raise ValueError("Master must have video, audio and the approved runtime")
    dest = ROOT / "exports"
    dest.mkdir(exist_ok=True)
    reports = []
    for label,w,h in (("4k",3840,2160),("1080p",1920,1080)):
        output = dest / f"delivery_{label}.mp4"
        vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
        run("ffmpeg", "-nostdin", "-y", "-v", "error", "-i", source, "-map", "0:v:0", "-map", "0:a:0",
            "-vf", vf, "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", output)
        p = probe(output)
        if (p["width"],p["height"]) != (w,h) or abs(p["seconds"]-info["seconds"]) > .5 or not p["audio"]:
            raise ValueError("Export verification failed")
        decode(output)
        reports.append(dict(path=str(output), **p, upscaled_canvas=info["width"]<w or info["height"]<h,
                            status="technical_checks_passed"))
    save(dest/"delivery_report.json",reports)
    print(json.dumps(reports,indent=2))
    return 0

def self_test(_args):
    # Synthetic software test only. Never downloads or renders a user documentary.
    with tempfile.TemporaryDirectory() as d:
        p = Path(d)/"input.mp4"
        q = Path(d)/"output.mp4"
        run("ffmpeg","-nostdin","-y","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=24",
            "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","2",
            "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",p)
        meta = render_shot(dict(file=str(p),start=0,duration=1,native_audio=True),q,640,360)
        assert (meta["width"],meta["height"]) == (640,360) and meta["audio"]
        decode(q)
        try:
            validate_timeline({"shots":[{"source":"x","duration":2,"kind":"reading","credit":"test"},
                                       {"source":"y","duration":2,"kind":"reading","credit":"test"}]})
        except ValueError as e:
            assert "Reading gap" in str(e)
        else:
            raise AssertionError("Reading gap validation failed")
    print("Synthetic FFmpeg smoke test passed")
    return 0

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    i = sub.add_parser("ingest")
    i.add_argument("manifest")
    i.add_argument("--ids", nargs="*")
    i.set_defaults(fn=ingest)
    v = sub.add_parser("validate", help="Check the timeline without fetching or rendering media")
    v.add_argument("timeline")
    v.set_defaults(fn=validate)
    a = sub.add_parser("assemble")
    a.add_argument("timeline")
    a.add_argument("--resolution", choices=["1080p","4k"], default="4k")
    a.set_defaults(fn=assemble)
    e = sub.add_parser("export")
    e.add_argument("master")
    e.add_argument("--expected-seconds", type=float, required=True)
    e.set_defaults(fn=export)
    s = sub.add_parser("self-test")
    s.set_defaults(fn=self_test)
    args = p.parse_args()
    raise SystemExit(args.fn(args))
