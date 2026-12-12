# Dukaan Kavach — policy in plain language (prototype)

**What it is.** Income-loss cover for your shop. It pays automatically when a defined event stops customers
reaching shops in your ward. You never file a claim.

**When it pays (pilot, "weather" mode).** On any day when your ward records **115.6 mm of rain or more**
(IMD "very heavy rain"), or a **heatwave** (max temperature 45 °C or more, or 40 °C or more and at least 4.5 °C above
normal), or a **confirmed bandh, curfew, flood or power cut** in your ward. Rainfall is measured by Open-Meteo.
In the full ("dual") mode, the area's sales must also fall at least 30% below forecast across 20+ shops.

**How much it pays.** Your daily cover is about 35% of your normal daily sales, rounded to ₹100, between ₹1,000 and
₹5,000. On a trigger day you get `normal sales × the area's loss %`, up to your daily cover, rounded down to ₹10.
The loss % is the drop across all shops in your ward, not just yours.

**Limits.** Up to the number of days shown on your policy (usually 5) per policy year. Cover starts after a
**7-day waiting period** from purchase. There is a cap per event per ward.

**Your loan EMI.** If you chose "EMI first", the payout first pays that day's loan EMI and the rest comes to you.

**Price.** A small amount per day (₹2–₹9), deducted from your settlement. It depends on how often your ward has had
such days since 2003.

**Not covered.** Your own shop closing for personal reasons, theft, stock damage, or a drop in only your shop's sales.
Moving payments to another QR code does not increase a payout and can stop renewal.

**Proof.** Every policy, trigger and payout is hashed and recorded on Solana devnet. Tap "Proof" to check it.

**Data.** We use your Paytm sales only to price and calculate cover, with your consent (DPDP).
Merchant sales in this prototype are simulated.
