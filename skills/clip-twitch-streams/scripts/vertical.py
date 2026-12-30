#!/usr/bin/env python3
"""Turns a piece of a stream into a vertical 1080x1920 video. Needs ffmpeg, nothing else.

  vertical.py check
  vertical.py frame VIDEO SECOND OUT.jpg
  vertical.py look VIDEO START END OUT.jpg              (12 pictures, evenly spread, row by row)
  vertical.py words VIDEO START END OUT.json            (needs: pip install faster-whisper)
  vertical.py cut VIDEO START END OUT.mp4 --cam X,Y,W,H [--game X] [--split 0.4] [--words WORDS.json] [--hook "TEXT"]
  vertical.py cut VIDEO START END OUT.mp4 --layout fill|whole [...]

START and END: seconds, or 2:14:09. --cam: the face cam in pixels of the source video.
--text: height of the captions, 0 = top, 1 = bottom.
--game: horizontal centre of the gameplay part in pixels, the middle if left out.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

W, H = 1080, 1920


def fail(text):
    sys.exit("ERROR: " + text)


def seconds(text):
    if not re.fullmatch(r"\d+(\.\d+)?|(\d+:)?\d+:\d+(\.\d+)?", text):
        fail(f"'{text}' is not a time. Use seconds or 2:14:09.")
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def run(args, cwd=None):
    done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        fail(done.stderr.strip()[-900:] or "ffmpeg failed")
    return done.stdout


def probe(video):
    if not os.path.isfile(video):
        fail(f"No such file: {video}")
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video]))
    pic = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    if not pic:
        fail("This file has no picture.")
    return pic["width"], pic["height"], float(info["format"].get("duration", 0)), any(s["codec_type"] == "audio" for s in info["streams"])


def even(n):
    return max(2, int(n) // 2 * 2)


def crop(w, h, box, tw, th):
    """The largest part of box with the shape tw:th, kept inside the picture."""
    x, y, bw, bh = box
    if bw / bh > tw / th:
        cw, ch = bh * tw / th, bh
    else:
        cw, ch = bw, bw * th / tw
    cw, ch = even(min(cw, w)), even(min(ch, h))
    cx = min(max(0, x + bw / 2 - cw / 2), w - cw)
    cy = min(max(0, y + bh / 2 - ch / 2), h - ch)
    return f"crop={cw}:{ch}:{int(cx)}:{int(cy)},scale={tw}:{th}:flags=lanczos,setsar=1"


def clock(t):
    t = max(0, round(t * 100))
    return f"{t // 360000}:{t // 6000 % 60:02}:{t // 100 % 60:02}.{t % 100:02}"


def subtitles(words, start, end, hook, y, hook_y, path):
    """Three words at a time, the spoken one in colour."""
    clean = lambda s: re.sub(r"[{}\\\r\n]", " ", s).strip()
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
             "Style: Say,Arial,84,&H00FFFFFF,&H00000000,&H00000000,-1,1,7,0,5,60,60,0", "Style: Hook,Arial,66,&H00111111,&H00FFFFFF,&H00FFFFFF,-1,3,18,0,8,90,90,170",
             "", "[Events]", "Format: Layer, Start, End, Style, Text"]
    if hook:
        lines.append(f"Dialogue: 1,{clock(0)},{clock(min(3, end - start))},Hook,{{\\pos({W // 2},{hook_y})}}{clean(hook)}")
    inside = [w for w in words if w["e"] > start and w["s"] < end and clean(w["w"])]
    groups = []
    for w in inside:
        if groups and len(groups[-1]) < 3 and w["s"] - groups[-1][-1]["e"] < .6:
            groups[-1].append(w)
        else:
            groups.append([w])
    for n, group in enumerate(groups):
        stop = groups[n + 1][0]["s"] if n + 1 < len(groups) else end
        for i, w in enumerate(group):
            a = w["s"] if i else group[0]["s"]
            b = group[i + 1]["s"] if i + 1 < len(group) else min(stop, w["e"] + .5)
            text = " ".join(("{\\c&H5A3DFF&}" + clean(x["w"]) + "{\\c&HFFFFFF&}") if x is w else clean(x["w"]) for x in group)
            if b > a:
                lines.append(f"Dialogue: 0,{clock(a - start)},{clock(min(b, end) - start)},Say,{{\\pos({W // 2},{y})}}{text}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def cut(a):
    w, h, length, sound = probe(a.video)
    start, end = seconds(a.start), seconds(a.end)
    if end <= start or start >= length:
        fail(f"The part {a.start} to {a.end} is not in this video ({length:.0f} s long).")
    end = min(end, length)
    layout = "cam" if a.cam else a.layout or "fill"
    game = a.game if a.game is not None else w / 2
    if layout == "cam":
        box = [float(n) for n in a.cam.split(",")]
        if len(box) != 4 or box[2] < 16 or box[3] < 16 or box[0] < 0 or box[1] < 0 or box[0] + box[2] > w + 2 or box[1] + box[3] > h + 2:
            fail(f"--cam must be X,Y,W,H inside {w}x{h}.")
        top = even(H * min(.6, max(.25, a.split)))
        graph = f"[0:v]split[a][b];[a]{crop(w, h, box, W, top)}[t];[b]{crop(w, h, (game - w / 2, 0, w, h), W, H - top)}[g];[t][g]vstack"
        y = top + 80
    elif layout == "whole":
        graph = f"[0:v]split[a][b];[a]{crop(w, h, (0, 0, w, h), W, H)},boxblur=30:3,eq=brightness=-.18[t];[b]scale={W}:-2:flags=lanczos,setsar=1[g];[t][g]overlay=0:(H-h)/2"
        y = int(H * .74)
    else:
        graph, y = "[0:v]" + crop(w, h, (game - w / 2, 0, w, h), W, H), int(H * .68)
    if a.text is not None:
        y = int(H * min(.95, max(.05, a.text)))
    words = []
    if a.words:
        with open(a.words, encoding="utf-8") as f:
            words = json.load(f)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        if words or a.hook:
            if " ass " not in run(["ffmpeg", "-hide_banner", "-filters"]):
                fail("This ffmpeg cannot write text on video (no libass). Install the full build, or leave out --words and --hook.")
            subtitles(words, start, end, a.hook, y, y + 90 if layout == "cam" else 170, os.path.join(tmp, "s.ass"))
            graph += ",ass=s.ass"
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", os.path.abspath(a.video), "-filter_complex", graph + ",format=yuv420p[v]",
             "-map", "[v]", *(["-map", "0:a:0", "-c:a", "aac", "-b:a", "160k", "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000"] if sound else []),
             "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-movflags", "+faststart", out], cwd=tmp)
    print(f"Saved {out} ({end - start:.1f} s, {W}x{H}, {layout})")


def words(a):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        fail("Captions need speech recognition: pip install faster-whisper")
    probe(a.video)
    start, end = seconds(a.start), seconds(a.end)
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "a.wav")
        run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(end - start), "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", wav])
        parts, info = WhisperModel(a.model, device="auto", compute_type="auto").transcribe(wav, word_timestamps=True, vad_filter=True)
        found = [{"s": round(w.start + start, 2), "e": round(w.end + start, 2), "w": w.word.strip()} for p in parts for w in p.words]
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False)
    print(f"{info.language}: " + " ".join(w["w"] for w in found))


def check(_):
    for name in ("ffmpeg", "ffprobe"):
        print(f"{name}: {'ok' if shutil.which(name) else 'MISSING (Windows: winget install Gyan.FFmpeg, Mac: brew install ffmpeg)'}")
    if shutil.which("ffmpeg"):
        print("text on video: " + ("ok" if " ass " in run(["ffmpeg", "-hide_banner", "-filters"]) else "not in this ffmpeg"))
    try:
        import faster_whisper  # noqa: F401
        print("captions: ok")
    except ImportError:
        print("captions: optional, pip install faster-whisper")


def frame(a):
    w, h, _, _ = probe(a.video)
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(seconds(a.second)), "-i", a.video, "-frames:v", "1", "-q:v", "3", a.out])
    print(f"Saved {a.out}, {w}x{h}")


def look(a):
    _, _, length, _ = probe(a.video)
    start, end = seconds(a.start), min(seconds(a.end), length)
    if end <= start:
        fail(f"The part {a.start} to {a.end} is not in this video ({length:.0f} s long).")
    gap = (end - start) / 12
    with tempfile.TemporaryDirectory() as tmp:
        for n in range(12):
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start + gap * n:.2f}", "-i", a.video, "-frames:v", "1", "-vf", "scale=480:-2", os.path.join(tmp, f"{n:02}.png")])
        run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(tmp, "%02d.png"), "-vf", "tile=4x3:padding=6", "-frames:v", "1", "-q:v", "3", a.out])
    print(f"Saved {a.out}: 12 pictures from {start:.1f} s, one every {gap:.1f} s, row by row")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(required=True)
    s.add_parser("check").set_defaults(f=check)
    q = s.add_parser("frame"); q.set_defaults(f=frame)
    for n in ("video", "second", "out"): q.add_argument(n)
    q = s.add_parser("look"); q.set_defaults(f=look)
    for n in ("video", "start", "end", "out"): q.add_argument(n)
    q = s.add_parser("words"); q.set_defaults(f=words)
    for n in ("video", "start", "end", "out"): q.add_argument(n)
    q.add_argument("--model", default="small")
    q = s.add_parser("cut"); q.set_defaults(f=cut)
    for n in ("video", "start", "end", "out"): q.add_argument(n)
    q.add_argument("--cam"); q.add_argument("--layout", choices=("fill", "whole")); q.add_argument("--game", type=float)
    q.add_argument("--split", type=float, default=.4); q.add_argument("--words"); q.add_argument("--text", type=float); q.add_argument("--hook", default="")
    a = p.parse_args()
    if a.f is not check and not shutil.which("ffmpeg"):
        fail("ffmpeg is missing. Windows: winget install Gyan.FFmpeg, Mac: brew install ffmpeg")
    a.f(a)


if __name__ == "__main__":
    main()
