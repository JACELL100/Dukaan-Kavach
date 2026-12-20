"""Render one section of the film into out/seg_<id>.mp4 (1920x1080, 30 fps, narration mixed in).

  python video2/render_segment.py <id>

Motion sections play a GSAP scene from motion.html. Screen sections drive the LIVE site (dukaan-kavach.vercel.app)
with the demo accounts, adding a camera (zoom in/out), lower-third captions and a visible cursor.
Env: DEMO_PASSWORD (demo accounts), DATABASE_URL (only to reset the onboarding demo shop).
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import edge_tts
from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).parent))
from segments import BY_ID, ORDER  # noqa: E402

HERE = Path(__file__).parent
OUT = HERE / "out"; OUT.mkdir(exist_ok=True)
BASE = os.environ.get("SITE", "https://dukaan-kavach.vercel.app")
PW = os.environ.get("DEMO_PASSWORD", "")
VOICE = "en-IN-NeerjaNeural"
SEG = sys.argv[1]
S = BY_ID[SEG]
NUM = ORDER.index(SEG) + 1
TITLES = {"home": "The live product", "onboard": "Merchant onboarding", "merchant": "Merchant dashboard", "ops": "Ops console",
          "soundbox": "3D Soundbox", "proof": "On-chain proof"}
LAUNCH = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required"]


def dur(p: Path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).decode())


async def tts(text: str, path: Path, voice: str = VOICE, rate: str = "+4%") -> float:
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))
    return dur(path)


# ------------------------------------------------------------------ in-page HUD: captions, camera, cursor
HUD = r"""
(() => {
  const css = `#__hud{position:fixed;inset:0;pointer-events:none;z-index:2147483646;font-family:Inter,-apple-system,system-ui,sans-serif}
  #__chip{position:absolute;left:48px;top:40px;display:flex;gap:12px;align-items:center;padding:10px 18px;border-radius:999px;background:rgba(0,0,0,.62);
    border:1px solid rgba(255,255,255,.16);backdrop-filter:blur(18px);color:#fff;font-size:18px;font-weight:600;letter-spacing:.02em;box-shadow:0 20px 40px -12px rgba(0,0,0,.6)}
  #__chip b{font-weight:700;color:#8ab4ff;font-variant-numeric:tabular-nums}
  #__cap{position:absolute;left:48px;bottom:56px;max-width:900px;padding:22px 28px;border-radius:24px;background:linear-gradient(160deg,rgba(18,18,22,.82),rgba(8,8,10,.82));
    border:1px solid rgba(255,255,255,.14);backdrop-filter:blur(22px);color:#fff;box-shadow:0 30px 60px -20px rgba(0,0,0,.85);
    transform:translateY(30px);opacity:0;transition:all .8s cubic-bezier(.16,1,.3,1)}
  #__cap.on{transform:none;opacity:1}
  #__cap .t{font-size:30px;font-weight:700;letter-spacing:-.02em}
  #__cap .s{font-size:19px;color:rgba(255,255,255,.65);margin-top:6px}
  #__cur{position:absolute;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:rgba(255,255,255,.92);border:2px solid rgba(0,0,0,.4);
    box-shadow:0 0 0 8px rgba(138,180,255,.25),0 4px 14px rgba(0,0,0,.5);left:-50px;top:-50px;transition:transform .15s}
  #__cur.dn{transform:scale(.7)}
  body.__cam{transition:transform 1.3s cubic-bezier(.65,0,.35,1)!important;will-change:transform}`;
  const add = () => {
    if (!document.body || document.getElementById('__hud')) return;
    const st = document.createElement('style'); st.textContent = css; document.documentElement.appendChild(st);
    const h = document.createElement('div'); h.id = '__hud';
    h.innerHTML = '<div id="__chip"></div><div id="__cap"><div class="t"></div><div class="s"></div></div><div id="__cur"></div>';
    document.documentElement.appendChild(h);
    document.body.classList.add('__cam');
    addEventListener('mousemove', e => { const c = document.getElementById('__cur'); c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px'; }, true);
    addEventListener('mousedown', () => document.getElementById('__cur').classList.add('dn'), true);
    addEventListener('mouseup', () => document.getElementById('__cur').classList.remove('dn'), true);
    if (window.__chipTxt) window.__chip(window.__chipTxt);
  };
  window.__chip = (t) => { window.__chipTxt = t; const c = document.getElementById('__chip'); if (c) c.innerHTML = t; };
  window.__cap = (t, s) => { const c = document.getElementById('__cap'); if (!c) return; c.classList.remove('on');
    setTimeout(() => { c.querySelector('.t').textContent = t; c.querySelector('.s').textContent = s || ''; if (t) c.classList.add('on'); }, t ? 250 : 0); };
  window.__zoom = (x, y, s) => { const b = document.body; b.style.transformOrigin = (x + scrollX) + 'px ' + (y + scrollY) + 'px'; b.style.transform = s === 1 ? 'none' : 'scale(' + s + ')'; };
  document.addEventListener('DOMContentLoaded', add); setInterval(add, 400);
})();
"""


class Shot:
    def __init__(self, page, total: float):
        self.page, self.total, self.t0 = page, total, time.monotonic()

    def start(self):
        self.t0 = time.monotonic()

    def now(self):
        return time.monotonic() - self.t0

    async def at(self, frac: float):
        w = frac * self.total - self.now()
        if w > 0:
            await self.page.wait_for_timeout(int(w * 1000))

    async def chip(self):
        await self.page.evaluate("t => window.__chip && window.__chip(t)", f"<b>{NUM:02d}</b> {TITLES.get(SEG, '')}")

    async def cap(self, t, s=""):
        await self.page.evaluate("([t,s]) => window.__cap && window.__cap(t,s)", [t, s])

    async def zoom(self, sel_or_xy, s=1.6):
        p = self.page
        if s == 1:
            await p.evaluate("() => window.__zoom(0,0,1)")
            return
        if isinstance(sel_or_xy, tuple):
            x, y = sel_or_xy
        else:
            b = await p.locator(sel_or_xy).first.bounding_box(timeout=5000)
            if not b:
                return
            x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        await p.evaluate("([x,y,s]) => window.__zoom(x,y,s)", [x, y, s])

    async def scroll_to(self, sel, offset=120, ms=1600):
        await self.page.evaluate("""([sel,off,ms]) => new Promise(r => { let el = null; try { el = document.evaluate(sel, document, null, 9, null).singleNodeValue; } catch (e) {}
          el = el || (() => { try { return document.querySelector(sel); } catch (e) { return null; } })(); if (!el) return r(); const y0 = scrollY, y1 = el.getBoundingClientRect().top + scrollY - off, t0 = performance.now();
          const f = n => { const k = Math.min(1, (n - t0) / ms), e = k < .5 ? 4*k*k*k : 1 - Math.pow(-2*k+2, 3)/2; scrollTo(0, y0 + (y1 - y0) * e); k < 1 ? requestAnimationFrame(f) : r(); };
          requestAnimationFrame(f); setTimeout(r, ms + 2000); })""", [sel.replace("xpath=", ""), offset, ms])

    async def click(self, loc, pause=0.35):
        await loc.scroll_into_view_if_needed()
        b = await loc.bounding_box()
        await self.page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=14)
        await self.page.wait_for_timeout(int(pause * 1000))
        await loc.click()

    async def go(self, path, wait=2500):
        await self.page.goto(BASE + path, wait_until="domcontentloaded", timeout=60000)
        await self.page.wait_for_timeout(wait)
        await self.chip()


def txt(t):
    return f"xpath=//*[contains(normalize-space(text()), {json.dumps(t)})]"


PAGE = {}


async def safe(coro, label=""):
    try:
        await coro
    except Exception as e:  # noqa: BLE001 - a missed flourish should never kill the take
        print(f"[{SEG}] step '{label}' skipped: {str(e)[:140]}")
        if PAGE.get("p"):
            try:
                await PAGE["p"].screenshot(path=str(OUT / f"dbg_{SEG}_{label.replace(' ', '_')}.jpg"), type="jpeg", quality=60)
            except Exception:  # noqa: BLE001
                pass


# ------------------------------------------------------------------ screen sections
async def screen_home(sh: Shot):
    await sh.go("/", 3500); sh.start()
    await sh.cap("Live on Vercel", "Next.js · FastAPI · Supabase · Solana")
    await sh.at(0.08); await safe(sh.zoom((1400, 520), 1.35), "zoom hero")
    await sh.at(0.24); await sh.zoom(None, 1)
    await sh.at(0.28); await safe(sh.scroll_to(txt("The shopkeeper sees calm"), 80, 2200), "scroll devices")
    await sh.cap("Two products, one platform", "Merchant app on the phone · ops console on the laptop")
    await sh.at(0.42); await safe(sh.scroll_to(txt("The shopkeeper sees calm"), -380, 2500), "devices in")
    await sh.at(0.5); await safe(sh.zoom((960, 640), 1.3), "zoom laptop")
    await sh.at(0.62); await sh.zoom(None, 1)
    await safe(sh.scroll_to(txt("136.9 mm in Kurla"), 140, 2200), "scroll rain day")
    await sh.cap("A real rain day", "Kurla, 5 Jul 2026 · 136.9 mm")
    await sh.at(0.76); await safe(sh.click(sh.page.get_by_role("tab", name="Without Kavach")), "without")
    await sh.at(0.86); await safe(sh.click(sh.page.get_by_role("tab", name="With Kavach")), "with")
    await sh.at(0.88); await safe(sh.zoom((1300, 560), 1.25), "zoom chart")
    await sh.at(1.0); await sh.zoom(None, 1)


async def screen_onboard(sh: Shot):
    p = sh.page
    await sh.go("/login", 3000); sh.start()
    await sh.cap("New shop signs in", "newshop@example.com")
    await safe(sh.click(p.locator("input[type=email]")), "email")
    await p.keyboard.type("newshop@example.com", delay=35)
    await safe(sh.click(p.locator("input[type=password]")), "pw")
    await p.keyboard.type(PW, delay=45)
    await safe(sh.click(p.get_by_role("button", name=re.compile("Sign in with email"))), "signin")
    await p.wait_for_timeout(4000)
    await sh.go("/m/onboard", 3000)
    await sh.cap("Step 1 · AI studies 6 months of sales", "Normal day, disrupted days, simulated Paytm history")
    await sh.at(0.2); await safe(sh.zoom((960, 520), 1.35), "zoom history")
    await sh.at(0.3); await sh.zoom(None, 1)
    await safe(sh.click(p.get_by_role("button", name=re.compile("See my cover", re.I))), "see cover")
    await sh.cap("Step 2 · A personal cover", "Cover per day · days per year · price per day")
    await p.wait_for_timeout(2500)
    await sh.at(0.4); await safe(sh.zoom(txt("Cover per day"), 1.45), "zoom quote")
    await sh.at(0.55); await sh.zoom(None, 1)
    await safe(sh.click(p.get_by_role("button", name=re.compile("^Continue", re.I))), "continue")
    await sh.cap("Step 3 · One tap", "EMI first · DPDP consent")
    await sh.at(0.66)
    consent = p.get_by_text(re.compile("I agree to share", re.I))
    for _ in range(3):  # click the label once, verify (React-controlled checkbox)
        if await p.locator("input[type=checkbox]").nth(1).is_checked():
            break
        await safe(sh.click(consent), "consent")
        await p.wait_for_timeout(700)
    await sh.at(0.76)
    await safe(p.wait_for_function("() => [...document.querySelectorAll('button')].some(b => /Accept and protect/i.test(b.textContent) && !b.disabled)", timeout=10000), "enabled")
    await safe(sh.click(p.get_by_role("button", name=re.compile("Accept and protect", re.I))), "accept")
    await safe(p.get_by_text(re.compile("You're protected", re.I)).wait_for(timeout=20000), "done")
    await sh.cap("Protected", "Policy hashed and recorded on Solana")
    await sh.at(0.86); await safe(sh.zoom(txt("protected"), 1.4), "zoom done")
    await sh.at(1.0); await sh.zoom(None, 1)


async def screen_merchant(sh: Shot):
    p = sh.page
    await sh.go("/m", 4000); sh.start()
    await sh.cap("Sunita's dashboard", "merchant@example.com · desktop view")
    await sh.at(0.06); await safe(sh.zoom(txt("AI nowcast"), 1.5), "nowcast")
    await sh.cap("Tomorrow's payout-day chance", "Rain + heat nowcasters from Hugging Face")
    await sh.at(0.2); await sh.zoom(None, 1)
    await sh.go("/m/payouts", 3000)
    await sh.cap("Every payout, explained", "Rain mm · area loss · EMI covered")
    await sh.at(0.3); await safe(sh.zoom((900, 420), 1.35), "payouts")
    await sh.at(0.4); await sh.zoom(None, 1)
    await sh.go("/m/loan", 3000)
    await sh.cap("Loan EMIs paid by Kavach", "Marked on the EMI calendar")
    await sh.at(0.48); await safe(sh.zoom(txt("EMI calendar"), 1.3), "loan")
    await sh.at(0.58); await sh.zoom(None, 1)
    await sh.go("/m/assistant", 2500)
    await sh.cap("Ask in Hindi", "Llama on Groq · Whisper for voice")
    box = p.locator("input[type=text], textarea, input:not([type])").first
    await safe(sh.click(box), "box")
    await p.keyboard.type("Baarish mein mujhe kitna paisa milega?", delay=40)
    await p.keyboard.press("Enter")
    await sh.at(0.84)
    await safe(sh.click(p.get_by_role("button", name=re.compile("Phone view"))), "phone")
    await sh.cap("Same app, phone view", "")
    await sh.at(1.0)


async def screen_ops(sh: Shot):
    p = sh.page
    await sh.go("/ops", 5000); sh.start()
    await sh.cap("Ops console", "ops@example.com · the insurer's view")
    await sh.at(0.06); await safe(sh.zoom((960, 250), 1.3), "kpis")
    await sh.at(0.14); await sh.zoom(None, 1)
    await safe(sh.scroll_to(txt("Live events"), 140, 1500), "map")
    await sh.cap("Ward risk map", "Live events pulse on the wards")
    await p.mouse.move(640, 520, steps=30); await p.wait_for_timeout(600); await p.mouse.move(700, 600, steps=25)
    await sh.at(0.22); await safe(sh.zoom((620, 480), 1.35), "zoom map")
    await sh.at(0.3); await sh.zoom(None, 1)
    await sh.go("/ops/replay", 3000)
    await sh.cap("Replay a real rain day", "Kurla · 5 Jul 2026 · 136.9 mm")
    await safe(sh.click(p.get_by_role("tab", name=re.compile("Kurla"))), "ward")
    await safe(p.select_option("select", index=0), "day")
    await safe(sh.click(p.get_by_role("tab", name="2h/s", exact=True)), "speed")
    await safe(sh.click(p.get_by_role("button", name=re.compile("^Replay$"))), "run")
    await sh.at(0.42); await safe(sh.zoom((960, 470), 1.35), "zoom counters")
    await sh.at(0.55); await sh.zoom(None, 1)
    await safe(p.get_by_text("Replay complete").wait_for(timeout=60000), "complete")
    await sh.cap("Trigger fired", "Rain ≥ 115.6 mm · payouts calculated · EMI first")
    await sh.at(0.7); await safe(sh.click(p.get_by_role("link", name=re.compile("Open decision", re.I))), "decision")
    await p.wait_for_timeout(2500)
    await sh.cap("Every decision is explained", "Evidence, formula and hash")
    await sh.at(0.8); await safe(sh.zoom(txt("Explanation"), 1.4), "zoom explanation")
    await sh.at(1.0); await sh.zoom(None, 1)


async def screen_soundbox(sh: Shot):
    p = sh.page
    await sh.go("/soundbox", 9000); sh.start()
    await sh.cap("The Soundbox, in 3D", "Drag to rotate · scroll to zoom")
    c = None
    try:
        await p.locator("canvas").first.wait_for(timeout=30000)
        c = await p.locator("canvas").first.bounding_box()
    except Exception as e:  # noqa: BLE001
        print("[soundbox] no canvas:", str(e)[:100])
    if c:
        cx, cy = c["x"] + c["width"] / 2, c["y"] + c["height"] / 2
        await p.mouse.move(cx, cy, steps=20); await p.mouse.down()
        await p.mouse.move(cx + 260, cy + 30, steps=45); await p.mouse.move(cx - 140, cy - 20, steps=45); await p.mouse.up()
    await sh.at(0.35)
    await safe(sh.click(p.get_by_role("button", name=re.compile("Enable sound"))), "enable")
    await sh.at(0.45)
    await safe(sh.click(p.get_by_role("button", name=re.compile("Play again"))), "play")
    sh.hindi_at = sh.now()
    await sh.cap("Payout announced in Hindi", "₹ credited · EMI paid")
    if c:
        await safe(sh.zoom((c["x"] + c["width"] / 2, c["y"] + c["height"] / 2), 1.25), "zoom box")
    await p.wait_for_timeout(9000)
    await sh.at(1.0); await sh.zoom(None, 1)


async def screen_proof(sh: Shot):
    p = sh.page
    await sh.go("/m/payouts", 3500)
    await safe(p.locator("a[href^='/proof/payout/']").first.click(), "open proof")
    await p.wait_for_timeout(4000); sh.start(); await sh.chip()
    await sh.cap("Public proof page", "Anyone can verify a payout")
    await sh.at(0.15); await safe(sh.zoom(txt("Hash recomputed"), 1.5), "zoom hash")
    await sh.cap("Hash recomputed in the browser", "Matches the record on Solana devnet")
    await sh.at(0.5); await sh.zoom(None, 1)
    await safe(sh.scroll_to(txt("In plain words"), 120, 1600), "plain")
    await sh.cap("Plain-language explanation", "No tokens · no personal data on chain")
    await sh.at(0.7); await safe(sh.zoom(txt("In plain words"), 1.35), "zoom plain")
    await sh.at(1.0); await sh.zoom(None, 1)


ACCOUNT = {"merchant": "merchant@example.com", "proof": "merchant@example.com", "ops": "ops@example.com", "soundbox": "ops@example.com"}


async def login_state(b, email: str) -> dict:
    """Sign in once in an unrecorded browser and hand the session to the recording context."""
    for attempt in range(3):
        c = await b.new_context(viewport={"width": 1920, "height": 1080})
        p = await c.new_page()
        await p.goto(BASE + "/login", wait_until="networkidle", timeout=60000)
        await p.wait_for_timeout(2500)  # let React hydrate, or the controlled inputs drop what we type
        await p.locator("input[type=email]").click(); await p.keyboard.type(email, delay=20)
        await p.locator("input[type=password]").click(); await p.keyboard.type(PW, delay=20)
        await p.get_by_role("button", name=re.compile("Sign in with email")).click()
        try:
            await p.wait_for_url(lambda u: "/login" not in u, timeout=30000)
            await p.wait_for_timeout(2500)
            st = await c.storage_state()
            await c.close()
            print(f"[{SEG}] signed in as {email}")
            return st
        except Exception as e:  # noqa: BLE001
            print(f"[{SEG}] login attempt {attempt + 1} failed: {str(e)[:100]}")
            await c.close()
    raise SystemExit(f"could not sign in as {email}")


def reset_onboarding_shop():
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as cn:
        n = cn.execute("""update policies set status = 'replaced' where status = 'active' and merchant_id =
            (select merchant_id from profiles where email = 'newshop@example.com')""").rowcount
    print("reset newshop policies:", n)


async def main():
    narr = OUT / f"{SEG}_narr.mp3"
    D = await tts(S["text"], narr)
    extras = []
    async with async_playwright() as pw:
        b = await pw.chromium.launch(args=LAUNCH)
        if S["kind"] == "motion":
            # frame-by-frame: seek the GSAP timeline to each frame and screenshot it -> perfectly smooth 30 fps
            ctx = await b.new_context(viewport={"width": 1920, "height": 1080})
            page = await ctx.new_page()
            await page.goto((HERE / "motion.html").resolve().as_uri() + f"?scene={SEG}&dur={D + 0.9:.2f}")
            await page.wait_for_function("window.__ready === true", timeout=60000)
            await page.wait_for_timeout(800)
            frames = int((D + 1.3) * 30)
            silent = OUT / f"{SEG}_frames.mp4"
            ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", "30", "-c:v", "mjpeg", "-i", "-",
                                   "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", str(silent)], stdin=subprocess.PIPE)
            for f in range(frames):
                await page.evaluate("t => window.__seek(t)", f / 30)
                ff.stdin.write(await page.screenshot(type="jpeg", quality=92))
            ff.stdin.close(); ff.wait()
            await ctx.close(); await b.close()
            vp, mark, end = str(silent), 0.0, frames / 30
        else:
            if SEG == "onboard" and os.environ.get("DATABASE_URL"):
                reset_onboarding_shop()
            state = await login_state(b, ACCOUNT[SEG]) if SEG in ACCOUNT else None
            ctx = await b.new_context(viewport={"width": 1920, "height": 1080}, storage_state=state, record_video_dir=str(OUT / f"v_{SEG}"),
                                      record_video_size={"width": 1920, "height": 1080}, locale="en-IN")
            await ctx.add_cookies([{"name": "NEXT_LOCALE", "value": "en", "url": BASE}])
            await ctx.add_init_script("try{localStorage.setItem('dk-theme','dark');localStorage.setItem('dk-mview','desktop')}catch(e){}")
            await ctx.add_init_script(HUD)
            c0 = time.monotonic(); page = await ctx.new_page()
            page.set_default_timeout(7000)
            PAGE["p"] = page
            sh = Shot(page, D + 0.6)
            sh.hindi_at = None
            await globals()[f"screen_{SEG}"](sh)
            mark = sh.t0 - c0
            end = time.monotonic() - c0
            if sh.hindi_at is not None:
                hp = OUT / f"{SEG}_hi.mp3"
                await tts("डुकान कवच: बारिश से हुए नुकसान के लिए पैसे आपके खाते में भेजे गए हैं। आज की ई एम आई भी भर दी गई है।", hp, "hi-IN-SwaraNeural", "+0%")
                extras.append((hp, sh.hindi_at + 0.6, 1.0))
        if S["kind"] != "motion":
            vp = await page.video.path()
            await ctx.close(); await b.close()
    length = max(end - mark, D + 0.8)
    # Cloud browsers render heavy pages slowly: compress over-long screen takes to fit the narration (voice stays 1x).
    speed = 1.0 if S["kind"] == "motion" else max(1.0, min(3.5, length / (D + 3.0)))
    out_len = length / speed
    inputs = ["-ss", f"{mark:.2f}", "-i", vp, "-i", str(narr)]
    fc = [f"[1:a]adelay=350|350,apad[n]"]
    mix = "[n]"
    for i, (pth, t, vol) in enumerate(extras):
        inputs += ["-i", str(pth)]
        ms = int(t / speed * 1000)
        fc.append(f"[{i + 2}:a]adelay={ms}|{ms},volume={vol},apad[x{i}]")
        mix += f"[x{i}]"
    fc.append(f"{mix}amix=inputs={1 + len(extras)}:normalize=0:dropout_transition=0[a]")
    fc.append(f"[0:v]setpts=PTS/{speed:.4f},fps=30,scale=1920:1080:flags=lanczos,format=yuv420p,fade=t=in:st=0:d=0.35[v]")
    out = OUT / f"seg_{SEG}.mp4"
    subprocess.check_call(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]",
                           "-t", f"{out_len:.2f}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                           "-ar", "48000", "-movflags", "+faststart", str(out)])
    print(f"{SEG}: narration {D:.1f}s -> clip {dur(out):.1f}s (take {length:.0f}s, x{speed:.2f})  {out}")
    # contact sheet for review (one frame every ~1/16 of the clip)
    n = dur(out)
    subprocess.call(["ffmpeg", "-loglevel", "error", "-y", "-i", str(out), "-vf", f"fps={16 / n:.4f},scale=480:-1,tile=4x4", "-frames:v", "1", str(OUT / f"sheet_{SEG}.jpg")])


asyncio.run(main())
