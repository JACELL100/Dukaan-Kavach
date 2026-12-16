"""Re-record ONE scene and splice it into the existing video (no full re-record).
Usage (inside the Codespace, from video/): python rescene.py opsover
The scene's new narration must be no longer than the old scene length, so nothing after it shifts."""
import asyncio, json, os, subprocess, sys, time, edge_tts
from playwright.async_api import async_playwright
KEY = sys.argv[1]
BASE = "http://localhost:3000"
M = json.load(open("out/marks.json")); marks = M["marks"]
i = next(n for n, m in enumerate(marks) if m["key"] == KEY)
T0 = marks[i]["t"]; T1 = marks[i + 1]["t"] if i + 1 < len(marks) else M["total"]; S = T1 - T0
NEW = json.load(open("renarration.json"))[KEY]

async def tts():
    os.rename(f"out/audio/{KEY}.mp3", f"out/audio/{KEY}_old.mp3") if not os.path.exists(f"out/audio/{KEY}_old.mp3") else None
    await edge_tts.Communicate(NEW, "en-IN-NeerjaNeural", rate="+12%").save(f"out/audio/{KEY}.mp3")
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"out/audio/{KEY}.mp3"]).decode())
    print(f"new narration {d:.1f}s, scene length {S:.1f}s")
    assert d <= S - 0.5, "narration too long for this scene slot"

HIDE_MAP = """() => { const g = document.querySelector('.mt-8.grid'); if (!g) return;
  g.children[0].style.display = 'none'; g.children[1].style.gridColumn = '1 / -1'; g.children[1].style.maxHeight = '250px'; }"""

async def record():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1280, "height": 720}, record_video_dir="out/clip", record_video_size={"width": 1280, "height": 720}, locale="en-IN")
        await ctx.add_cookies([{"name": "dk_dev_user", "value": "ops", "url": BASE}, {"name": "NEXT_LOCALE", "value": "en", "url": BASE}])
        c0 = time.monotonic(); page = await ctx.new_page()
        await page.goto(BASE + "/ops"); await page.get_by_text("Active policies").wait_for(timeout=30000)
        await page.wait_for_timeout(2500); await page.evaluate(HIDE_MAP); await page.wait_for_timeout(600)
        ready = time.monotonic() - c0
        st = time.monotonic()
        async def at(sec, fn):
            w = sec - (time.monotonic() - st)
            if w > 0: await page.wait_for_timeout(int(w * 1000))
            await fn()
        async def wheel(total, secs):
            for _ in range(int(secs * 10)):
                await page.mouse.wheel(0, total / (secs * 10)); await page.wait_for_timeout(100)
        await at(4.5, lambda: wheel(380, 4))
        await at(S + 0.5, lambda: page.wait_for_timeout(100))
        path = await page.video.path(); await ctx.close(); await b.close()
        os.replace(path, "out/clip.webm"); return ready

ready = None
asyncio.run(tts()); ready = asyncio.run(record()); print("clip ready at", round(ready, 1))
st = round(ready, 2)
inputs, filt, labels = [], [], []
for n, m in enumerate(marks):
    inputs += ["-i", f"out/audio/{m['key']}.mp3"]
    ms = int((m["t"] + 0.35) * 1000)
    filt.append(f"[{n+2}:a]adelay={ms}|{ms}[a{n}]"); labels.append(f"[a{n}]")
v = (f"[0:v]split=2[s0][s2];[s0]trim=0:{T0},setpts=PTS-STARTPTS,fps=25,format=yuv420p[v0];"
     f"[1:v]trim={st}:{st+S},setpts=PTS-STARTPTS,fps=25,scale=1280:720,format=yuv420p[v1];"
     f"[s2]trim={T1},setpts=PTS-STARTPTS,fps=25,format=yuv420p[v2];[v0][v1][v2]concat=n=3:v=1:a=0[vout]")
fc = v + ";" + ";".join(filt) + ";" + "".join(labels) + f"amix=inputs={len(marks)}:normalize=0:dropout_transition=0,volume=1.6[aout]"
subprocess.check_call(["ffmpeg", "-loglevel", "error", "-y", "-i", "out/screen.webm", "-i", "out/clip.webm", *inputs, "-filter_complex", fc,
    "-map", "[vout]", "-map", "[aout]", "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
    "-shortest", "-movflags", "+faststart", f"out/Dukaan-Kavach-demo-v2.mp4"])
print(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "default=nw=1", "out/Dukaan-Kavach-demo-v2.mp4"]).decode())
