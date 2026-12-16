import asyncio, json, os, re, time, httpx
from playwright.async_api import async_playwright

BASE, API = "http://localhost:3000", "http://localhost:8000"
PROGRAM = "2YGG7VoEx5FzF6BVe97fAz5WajynxPXcAEbonhqjnvnQ"
DUR = json.load(open("out/durations.json"))
marks, t0 = [], 0.0
os.makedirs("out", exist_ok=True)

CURSOR = """(()=>{const add=()=>{if(!document.body||document.getElementById('__c'))return;const c=document.createElement('div');c.id='__c';
c.style.cssText='position:fixed;z-index:2147483647;width:20px;height:20px;border-radius:50%;background:rgba(255,80,60,.8);border:2px solid #fff;pointer-events:none;transform:translate(-50%,-50%);left:-60px;top:-60px;box-shadow:0 0 0 7px rgba(255,80,60,.22)';
document.body.appendChild(c);document.addEventListener('mousemove',e=>{c.style.left=e.clientX+'px';c.style.top=e.clientY+'px'},true)};
document.addEventListener('DOMContentLoaded',add);setInterval(add,500)})()"""

SLIDE = """<html><body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:radial-gradient(1200px 600px at 20%% 0%%,#1d3b8f 0%%,#0a0f24 60%%);
font-family:'Noto Sans','Segoe UI',sans-serif;color:#fff"><div style="width:1080px">
<div style="font-size:20px;letter-spacing:.18em;text-transform:uppercase;color:#7fb2ff;font-weight:600">%(kicker)s</div>
<div style="font-size:%(tsz)spx;font-weight:700;line-height:1.08;margin:14px 0 26px">%(title)s</div>
<div style="display:grid;grid-template-columns:%(cols)s;gap:16px">%(cards)s</div>
<div style="margin-top:28px;font-size:20px;color:#a9b6d6">%(foot)s</div></div></body></html>"""

def card(h, items):
    li = "".join(f"<div style='margin-top:8px'>• {i}</div>" for i in items)
    return (f"<div style='background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.13);border-radius:18px;padding:20px 22px;font-size:21px;line-height:1.3'>"
            f"<div style='font-weight:700;color:#8cf0c0;font-size:23px'>{h}</div>{li}</div>")

async def slide(page, kicker, title, cards, foot="", tsz=56, cols="1fr 1fr 1fr"):
    await page.set_content(SLIDE % dict(kicker=kicker, title=title, cards="".join(card(*c) for c in cards), foot=foot, tsz=tsz, cols=cols))

async def click(page, loc, pause=0.25):
    await loc.scroll_into_view_if_needed()
    b = await loc.bounding_box()
    await page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=22)
    await page.wait_for_timeout(int(pause * 1000))
    await loc.click()

async def jscroll(page, total, secs):
    """Time-bounded window scroll (used on the heavy 3D landing page where wheel events crawl)."""
    await page.evaluate("""async ([t, s]) => { const y0 = window.scrollY, t0 = performance.now();
      await new Promise(r => { const f = n => { const k = Math.min(1, (n - t0) / (s * 1000)); window.scrollTo(0, y0 + t * k);
      k < 1 ? requestAnimationFrame(f) : r(); }; requestAnimationFrame(f); setTimeout(r, s * 1000 + 3000); }); }""", [total, secs])

async def scroll(page, total, secs):
    n = max(1, int(secs * 10))
    for _ in range(n):
        await page.mouse.wheel(0, total / n)
        await page.wait_for_timeout(100)

async def goto(page, path, wait=1500):
    await page.goto(path if path.startswith("http") else BASE + path, wait_until="domcontentloaded", timeout=45000)
    await page.wait_for_timeout(wait)

async def run_scene(page, key, steps, extra=0.8):
    marks.append({"key": key, "t": round(time.monotonic() - t0, 2)})
    st, dur = time.monotonic(), DUR[key]
    for frac, fn in steps:
        wait = frac * dur - (time.monotonic() - st)
        if wait > 0:
            await page.wait_for_timeout(int(wait * 1000))
        try:
            await fn()
        except Exception as e:
            print(f"[{key}] step failed: {str(e)[:160]}")
            await page.screenshot(path=f"out/fail_{key}_{int(time.time())}.png")
    rest = dur + extra - (time.monotonic() - st)
    if rest > 0:
        await page.wait_for_timeout(int(rest * 1000))

async def api_replay(date, ward="L", speed=7200):
    h = {"X-Dev-User": "ops"}
    async with httpx.AsyncClient(timeout=None) as c:
        r = (await c.post(f"{API}/v1/ops/replay", json={"date": date, "ward_code": ward, "speed": speed}, headers=h)).json()
        async with c.stream("GET", API + r["stream_url"], headers=h) as s:
            async for _ in s.aiter_lines():
                pass

async def main():
    global t0
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--disable-dev-shm-usage"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 720}, record_video_dir="out/video",
                                  record_video_size={"width": 1280, "height": 720}, locale="en-IN")
        await ctx.add_init_script(CURSOR)
        async def role(r):
            await ctx.add_cookies([{"name": "dk_dev_user", "value": r, "url": BASE}, {"name": "NEXT_LOCALE", "value": "en", "url": BASE}])
        t0 = time.monotonic()
        page = await ctx.new_page()
        page.set_default_timeout(20000)

        # 1 intro
        await run_scene(page, "intro", [(0, lambda: slide(page, "Paytm Build for India · Insurance theme", "Dukaan Kavach<br><span style='font-size:34px;font-weight:500;color:#c7d6ff'>If it rains, the shop still gets paid.</span>",
            [("Price", ["AI forecasts each shop's daily income", "Personal cover, a few ₹ a day"]), ("Detect", ["Real rain & heat thresholds", "News read by an LLM", "Area-wide sales drop"]), ("Pay", ["Same day, no claim form", "Loan EMI covered first", "Soundbox announces it"])],
            "On by default for every Paytm Soundbox merchant", 64))])

        # 2 architecture
        await run_scene(page, "arch", [(0, lambda: slide(page, "What we built", "One product, four layers",
            [("Web app", ["Next.js · merchant app + ops console", "Hindi / English, voice assistant", "Soundbox simulator"]), ("Backend", ["FastAPI on Render", "Trigger + payout + EMI engines", "Scheduled jobs on GitHub Actions"]), ("Data", ["Supabase Postgres · RLS · Realtime", "Open-Meteo, GDELT, OpenStreetMap"]),
             ("AI", ["LightGBM income forecaster", "LLM news agent + explainer (Groq)", "Whisper speech-to-text", "Area signal + anti-gaming"]), ("Trust", ["Solana program (Rust / Anchor)", "Hashes of policy, trigger, payout", "No tokens, no personal data"]), ("Ships", ["Vercel + Render + Supabase", "Auto-deploy on every push to main", "69 automated tests"])],
            "", 46))])

        # 3 landing
        async def calm(v): await page.emulate_media(reduced_motion=v)
        await calm("reduce")
        await run_scene(page, "landing", [(0, lambda: goto(page, "/")), (0.3, lambda: jscroll(page, 1500, 6)), (0.8, lambda: jscroll(page, -1500, 2))])
        await calm("no-preference")

        # 4 onboarding
        await role("merchant")
        async def accept():
            for i in range(await page.locator("input[type=checkbox]").count()):
                cb = page.locator("input[type=checkbox]").nth(i)
                if not await cb.is_checked():
                    await cb.check(force=True)
                if not await cb.is_checked():
                    await cb.evaluate("e => e.click()")
            btn = page.get_by_role("button", name=re.compile("Accept and protect", re.I))
            await page.wait_for_function("() => [...document.querySelectorAll('button')].some(b => /Accept and protect/i.test(b.textContent) && !b.disabled)", timeout=15000)
            await click(page, btn)
        await run_scene(page, "onboard", [
            (0, lambda: goto(page, "/m/onboard", 2500)),
            (0.22, lambda: click(page, page.get_by_role("button", name=re.compile("See my cover", re.I)))),
            (0.45, lambda: scroll(page, 500, 3)),
            (0.62, lambda: click(page, page.get_by_role("button", name=re.compile("^Continue", re.I)))),
            (0.80, accept),
            (0.97, lambda: page.get_by_text(re.compile("You're protected", re.I)).wait_for(timeout=20000))], extra=2.5)

        # 5 merchant screens
        await run_scene(page, "merchant", [
            (0, lambda: goto(page, "/m", 2500)), (0.1, lambda: scroll(page, 600, 4)),
            (0.34, lambda: goto(page, "/m/policy", 2000)), (0.42, lambda: scroll(page, 900, 8)),
            (0.72, lambda: goto(page, "/m/loan", 2500)), (0.8, lambda: scroll(page, 500, 4))])

        # 6 assistant
        async def ask():
            box = page.locator("input[type=text], textarea, input:not([type])").first
            await click(page, box)
            await page.keyboard.type("If it rains heavily, how much money will I get? Please answer in Hindi.", delay=35)
            await page.keyboard.press("Enter")
        await run_scene(page, "assistant", [(0, lambda: goto(page, "/m/assistant", 2000)), (0.25, ask)], extra=6)

        # 7 ops overview
        await role("ops")
        await run_scene(page, "opsover", [(0, lambda: goto(page, "/ops", 3500)), (0.4, lambda: scroll(page, 700, 6))])

        # 8 replay
        days = httpx.get(f"{API}/v1/ops/replay/days?ward_code=L", headers={"X-Dev-User": "ops"}).json()["items"]
        print("replay days", days[:3])
        async def setup_replay():
            await click(page, page.get_by_role("tab", name=re.compile("Kurla", re.I)))
            await page.select_option("select", index=0)
            await click(page, page.get_by_role("tab", name="1h/s", exact=True))
        async def start_replay():
            await click(page, page.get_by_role("button", name=re.compile("^Replay$")))
        async def finish_replay():
            await page.get_by_text("Replay complete").wait_for(timeout=90000)
        await run_scene(page, "replay", [(0, lambda: goto(page, "/ops/replay", 2500)), (0.08, setup_replay), (0.18, start_replay), (0.97, finish_replay)], extra=1.5)

        # 9 trigger decision
        async def open_decision():
            await click(page, page.get_by_role("link", name=re.compile("Open decision", re.I)))
        await run_scene(page, "trigger", [(0, open_decision), (0.2, lambda: scroll(page, 1100, 14))])

        # 10 soundbox with a second live replay
        await role("merchant")
        async def go_soundbox(): await goto(page, "/soundbox", 3500)
        async def bg(): asyncio.create_task(api_replay(days[1]["date"]))
        await run_scene(page, "soundbox", [(0, go_soundbox), (0.3, bg)], extra=0)
        try:
            await page.get_by_text(re.compile("Last announcement", re.I)).wait_for(timeout=30000)
        except Exception as e:
            print("soundbox announce not seen", str(e)[:100])
        marks.append({"key": "hindi", "t": round(time.monotonic() - t0, 2)})
        await page.wait_for_timeout(int(DUR["hindi"] * 1000) + 1500)

        # 11 proof
        async def open_proof():
            await goto(page, "/m/payouts", 2500)
            await click(page, page.locator("a[href^='/proof/payout/']").first)
        await run_scene(page, "proof", [(0, open_proof), (0.35, lambda: scroll(page, 900, 8))])

        # 12-15 ops pages
        await role("ops")
        await run_scene(page, "events", [(0, lambda: goto(page, "/ops/events", 2500)), (0.4, lambda: scroll(page, 600, 5))])
        await run_scene(page, "backtest", [(0, lambda: goto(page, "/ops/backtest", 3500)), (0.25, lambda: scroll(page, 1400, 14))])
        await run_scene(page, "lender", [(0, lambda: goto(page, "/ops/lender", 3500)), (0.35, lambda: scroll(page, 900, 8))])
        await run_scene(page, "settings", [(0, lambda: goto(page, "/ops/settings", 2500))])

        # 16 on-chain proof (explorer.solana.com sits behind a bot check in a headless browser, so we read the chain over RPC)
        async def onchain():
            def rpc(m, prm):
                return httpx.post("https://api.devnet.solana.com", json={"jsonrpc": "2.0", "id": 1, "method": m, "params": prm}, timeout=40).json().get("result")
            try:
                info = rpc("getAccountInfo", [PROGRAM, {"encoding": "base64"}])["value"]
                accts = rpc("getProgramAccounts", [PROGRAM, {"encoding": "base64"}]) or []
                sigs = rpc("getSignaturesForAddress", [PROGRAM, {"limit": 3}]) or []
                prog = [f"Program ID {PROGRAM[:10]}…{PROGRAM[-6:]}", f"Executable on devnet: {'yes' if info and info.get('executable') else 'no'}", "Upgradeable BPF program (Rust / Anchor)"]
                recs = [f"{len(accts)} accounts owned by the program", "Policy, trigger and payout fingerprints", "Immutable: one write per record, no updates"]
                txs = [f"{x['signature'][:26]}…  {'✓' if not x.get('err') else '✗'}" for x in sigs] or ["(no transactions found)"]
            except Exception as e:  # noqa: BLE001
                print("rpc failed", str(e)[:100])
                prog, recs, txs = [f"Program ID {PROGRAM}"], ["Policy, trigger and payout hashes"], ["Solana devnet"]
            await slide(page, "Verified on Solana devnet", "The chain holds the proof",
                        [("Deployed program", prog), ("On-chain records", recs), ("Latest transactions", txs)],
                        "Only hashes and amounts. No tokens, no crypto payouts, no personal data.", 52)
        await run_scene(page, "explorer", [(0, onchain)])

        # 17 outro
        await run_scene(page, "outro", [(0, lambda: slide(page, "Recap", "AI prices it. AI detects it. AI pays it.",
            [("Why it works", ["Remove the AI and there is no loss figure, no payout, no product"]), ("Why Paytm", ["Sales data · settlement · Soundbox · lending book"]), ("60-day pilot", ["2,000 merchants · one metric:", "% still paying on day 60 (≥ 5% proves it)"])],
            "dukaan-kavach.vercel.app  ·  github.com/JACELL100/Dukaan-Kavach", 52))], extra=2.5)

        end = time.monotonic() - t0
        vp = await page.video.path()
        await ctx.close(); await b.close()
        os.replace(vp, "out/screen.webm")
        json.dump({"marks": marks, "total": round(end, 1)}, open("out/marks.json", "w"), indent=1)
        print("recorded", round(end, 1), "s")

asyncio.run(main())
