"""The film, as an ordered list of independent sections.

kind = "motion"  -> animated scene from motion.html (?scene=<id>)
kind = "screen"  -> screen recording of the live site, scripted in render_segment.py (function screen_<id>)

To re-render one section later: run the "render-video" workflow with segments=<id>. Every other section is reused
from the `video-segments` release, so nothing else changes. To add a feature, add a section here (and a scene or
screen function) and render just that id.
"""

SEGMENTS = [
    {"id": "intro", "kind": "motion", "text":
        "This is Dukaan Kavach. Income insurance that is switched on by default for every Paytm Soundbox merchant. "
        "When rain, heat or a bandh shuts the shop, it pays the same day, automatically. And it pays the loan EMI first."},
    {"id": "problem", "kind": "motion", "text":
        "Meet Sunita. She runs a kirana in Kurla, Mumbai, and sells about five thousand eight hundred rupees on a normal day. "
        "Then the monsoon hits. One hundred and thirty seven millimetres of rain in a day. The lane floods, customers stay home, "
        "and sales collapse by sixty percent. But her loan EMI is still due. Miss it, and her credit score takes the hit. "
        "Business insurance exists, but it is built for factories: paperwork, a surveyor, and a payout months later."},
    {"id": "solution", "kind": "motion", "text":
        "Dukaan Kavach replaces all of that with three AI jobs. Price: a model learns each shop's normal day from its Paytm sales "
        "and sets a personal cover for a few rupees a day. Detect: real rainfall, heat and news are watched ward by ward. "
        "Pay: the loss is calculated the same day, the EMI is covered first, and the Soundbox announces it. No forms. No surveyor."},
    {"id": "home", "kind": "screen", "text":
        "Here is the live product. The site is built with Next.js on Vercel, a FastAPI backend on Render, Supabase, and Solana. "
        "The home page shows the live amount protected today, the merchant app and the ops console in three dimensions, "
        "and a real rain day in Kurla, with and without Kavach."},
    {"id": "onboard", "kind": "screen", "text":
        "Let's onboard a new shop. Ravi signs in. In step one, the AI studies six months of his sales and finds his normal day. "
        "In step two, it builds his cover: rupees per day, days per year, and a daily price, with a plain-language reason. "
        "In step three, he opts to pay his EMI first, gives data consent, and accepts with one tap. "
        "The policy terms are hashed and written to Solana."},
    {"id": "merchant", "kind": "screen", "text":
        "Now Sunita's dashboard. She is protected, and the AI nowcast shows tomorrow's chance of a payout day for her ward. "
        "Her payouts list every rainy day Kavach paid, with the reason. On the loan screen, days paid by Kavach are marked on "
        "her EMI calendar. And she can ask the assistant anything, in Hindi, by typing or by voice. "
        "The same app also works as a phone view."},
    {"id": "ops", "kind": "screen", "text":
        "This is the operations console for the insurer. Live numbers: policies, premiums, payouts and loss ratio. "
        "The ward map shows risk across Mumbai, with live events pulsing on it. "
        "Now the best part: we replay a real historical rain day in Kurla. Hour by hour, rain climbs past the one hundred "
        "fifteen point six millimetre threshold, area sales fall below forecast, real news headlines arrive and are classified, "
        "and the trigger fires. Every decision is explained, with the evidence and its hash."},
    {"id": "soundbox", "kind": "screen", "text":
        "The payout lands where the merchant already listens: the Soundbox. You can rotate and inspect it in three dimensions. "
        "When money arrives, it speaks in the merchant's own language."},
    {"id": "proof", "kind": "screen", "text":
        "Trust is built in. Every policy, trigger and payout is fingerprinted and written once to Solana devnet. "
        "Anyone can open the proof page, recompute the hash in the browser, and see that it matches the chain. "
        "No tokens, no crypto payouts, and no personal data on chain."},
    {"id": "ml", "kind": "motion", "text":
        "Under the hood are three machine learning models, trained on real data and published on Hugging Face. "
        "A rain nowcaster and a heat nowcaster, trained on more than fifty two thousand real ward days of weather since two thousand three, "
        "with a time-split test score of point eight eight and point nine seven. "
        "And a news classifier for English, Hindi and Marathi headlines, which keeps the system running even when the language model is down."},
    {"id": "roles", "kind": "motion", "text":
        "Here is why everyone wins. The shopkeeper gets same-day cash and a protected credit score, for a few rupees a day. "
        "Paytm gets a new insurance revenue line, stickier merchants, and a safer lending book. "
        "The insurer gets a product it can actually price, with near zero claims cost and fraud filtered by the area signal. "
        "The lender sees fewer missed EMIs and can lend in flood-prone wards. "
        "The ops team sees every trigger, payout and proof in one place. "
        "And the regulator gets a transparent, auditable record of every decision."},
    {"id": "business", "kind": "motion", "text":
        "The opportunity is large. Paytm has one point five seven crore device merchants. At about eleven hundred rupees a year, "
        "that is a premium pool of around seventeen thousand crore. Three percent in two years means four point seven lakh shops "
        "and roughly fifty crore in premiums, before the lending upside. "
        "The pilot is simple: sixty days, two thousand merchants, and one metric. How many are still paying on day sixty."},
    {"id": "outro", "kind": "motion", "text":
        "Dukaan Kavach. Insurance that switches on by default. When the shop shuts, the money doesn't."},
]

ORDER = [s["id"] for s in SEGMENTS]
BY_ID = {s["id"]: s for s in SEGMENTS}
