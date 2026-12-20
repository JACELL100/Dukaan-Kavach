"""Join out/seg_*.mp4 (in film order) with crossfades, add a ducked ambient music bed, normalise loudness.
  python video2/assemble.py  ->  out/Dukaan-Kavach-film.mp4"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from segments import ORDER  # noqa: E402

OUT = Path(__file__).parent / "out"
X = 0.6  # crossfade seconds


def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).decode())


segs = [OUT / f"seg_{i}.mp4" for i in ORDER if (OUT / f"seg_{i}.mp4").exists()]
missing = [i for i in ORDER if not (OUT / f"seg_{i}.mp4").exists()]
if missing:
    print("missing sections (skipped):", missing)
ds = [dur(s) for s in segs]
total = sum(ds) - X * (len(segs) - 1)
inputs = []
for s in segs:
    inputs += ["-i", str(s)]
# ambient pad: soft A-minor chord with slow tremolo, filtered; index = len(segs)
pad = ("aevalsrc='0.18*sin(2*PI*110*t)+0.12*sin(2*PI*164.8*t)+0.10*sin(2*PI*220*t)+0.07*sin(2*PI*261.6*t)+0.05*sin(2*PI*329.6*t)"
       "*(0.6+0.4*sin(2*PI*0.08*t))':s=48000:d=" + f"{total + 1:.2f}")
inputs += ["-f", "lavfi", "-i", pad]
fc, v, a, off = [], "[0:v]", "[0:a]", 0.0
for i in range(1, len(segs)):
    off += ds[i - 1] - X
    trans = "fadeblack" if i in (3, 9) else "fade"
    fc.append(f"{v}[{i}:v]xfade=transition={trans}:duration={X}:offset={off:.3f}[v{i}]")
    fc.append(f"{a}[{i}:a]acrossfade=d={X}[a{i}]")
    v, a = f"[v{i}]", f"[a{i}]"
fc.append(f"{a}asplit=2[voice][side]")
m = len(segs)
fc.append(f"[{m}:a]lowpass=f=900,aecho=0.8:0.7:60|120:0.3|0.2,volume=0.22,afade=t=in:d=3,afade=t=out:st={total - 4:.2f}:d=4[pad]")
fc.append("[pad][side]sidechaincompress=threshold=0.03:ratio=8:attack=40:release=600[duck]")
fc.append("[voice][duck]amix=inputs=2:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[aout]")
fc.append(f"{v}fade=t=out:st={total - 1:.2f}:d=1[vout]")
out = OUT / "Dukaan-Kavach-film.mp4"
subprocess.check_call(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
                       "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                       "-ar", "48000", "-movflags", "+faststart", str(out)])
print(f"film: {len(segs)} sections, {dur(out):.1f}s -> {out}")
