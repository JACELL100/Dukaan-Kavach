import json, subprocess
M = json.load(open("out/marks.json"))["marks"]
inputs, filt, labels = [], [], []
OFFSET = 0.35
for i, m in enumerate(M):
    inputs += ["-i", f"out/audio/{m['key']}.mp3"]
    ms = int((m["t"] + OFFSET) * 1000)
    filt.append(f"[{i+1}:a]adelay={ms}|{ms}[a{i}]")
    labels.append(f"[a{i}]")
filt.append("".join(labels) + f"amix=inputs={len(M)}:normalize=0:dropout_transition=0,volume=1.6[aout]")
cmd = ["ffmpeg", "-y", "-i", "out/screen.webm", *inputs, "-filter_complex", ";".join(filt), "-map", "0:v", "-map", "[aout]",
       "-r", "25", "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest",
       "-movflags", "+faststart", "out/Dukaan-Kavach-demo.mp4"]
subprocess.check_call(cmd)
print(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "default=nw=1", "out/Dukaan-Kavach-demo.mp4"]).decode())
