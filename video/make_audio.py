import asyncio, json, subprocess, os, edge_tts
os.makedirs("out/audio", exist_ok=True)
N = json.load(open("narration.json"))
N["hindi"] = "डुकान कवच: बारिश से हुए नुकसान के लिए दो हज़ार रुपये आपके खाते में भेजे गए हैं। आज की ई एम आई भी भर दी गई है।"
async def one(k, t):
    voice = "hi-IN-SwaraNeural" if k == "hindi" else "en-IN-NeerjaNeural"
    await edge_tts.Communicate(t, voice, rate="+12%").save(f"out/audio/{k}.mp3")
async def main():
    await asyncio.gather(*[one(k, t) for k, t in N.items()])
asyncio.run(main())
d = {}
for k in N:
    o = subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f"out/audio/{k}.mp3"]).decode().strip()
    d[k] = float(o)
json.dump(d, open("out/durations.json","w"), indent=1)
print(d, "total", round(sum(v for k,v in d.items() if k!="hindi"),1))
