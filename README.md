# Mamo — FairHold

An **explainable rolling-reserve & hold engine** for a payment facilitator. It
sizes each merchant's reserve to their *actual* chargeback exposure, releases it
on a clear schedule, and — for genuinely risky merchants — replaces the opaque
"freeze everything for 540 days" with a **bounded, evidence-cited, time-boxed**
hold. Built as a targeted outreach demo for **Mamo** (Dubai, DFSA-regulated
payments + corporate-cards fintech).

> **The pitch in one line:** *"Your reviews and a live DFSA/Sanadak complaint
> point at one thing: funds frozen for months with no evidence and no release
> date. I built a reserve engine that holds the* right *amount per merchant,
> returns ~21% of trapped capital to good SMEs, and gives every decision a
> plain-English, regulator-grade justification — without ever lowering your
> chargeback protection."*

---

## Why this project exists (the problem — researched, not assumed)

I went down to the mechanics before building anything:

**1. Mamo is a payment facilitator (PayFac) — so it *must* hold reserves.**
A PayFac is contractually liable for every merchant's chargebacks; if a merchant
can't fund a dispute, Mamo eats the loss ([PXP](https://www.pxp.io/payments-glossary/payment-facilitator)).
Reserves aren't optional — they're survival, and the regulator expects them.

**2. Mamo's own policy** ([Mamo Help Center](https://help.mamopay.com/en/articles/10637432-understanding-rolling-reserves-at-mamo)):
holds **10–25% of every transaction for 26 weeks** from settlement, released on a
rolling basis; the Risk & Compliance team sets the % case-by-case and, on
suspension, **"may hold the rolling reserve, along with all other funds in your
balance, for an extended period."**

**3. Where it turns into harm** ([Trustpilot](https://uk.trustpilot.com/review/mamopay.com),
regulator filing): a business frozen Oct 2025 with no notice, hold extended to
**540 days**, justified only as *"material risk of chargebacks"* — **no evidence,
no disclosed chargebacks, no release date** (*"not able to disclose the specific
risk assessments"*). Escalated to the **DFSA** and **Sanadak/CBUAE** (case
CAS-274162-D8M8J0).

**4. Why it bites so hard:** **60%+ of GCC SMEs name cash-flow gaps as their #1
challenge** ([SME Finance Forum](https://www.smefinanceforum.org/regions/united-arab-emirates)).
Freezing 18 months of earned revenue can *end* an SME.

**The real problem:** Mamo's reserve instrument is **blunt, discretionary, and
opaque** — a one-size band plus "suspend and freeze everything." It traps good
SMEs' capital *and* leaves Mamo's decisions indefensible to a regulator that
mandates treating customers fairly. The missing capability is translating a
merchant's *real* expected chargeback exposure into a reserve that is
**proportionate, explainable, and time-bound.**

---

## How it works (chargeback exposure → a proportionate, explained reserve)

Each signal lives in `reserve_model.py`. Chargeback rate is the primary driver
(mapped to card-network bands: 0.65% healthy, 0.90% Visa monitoring, 1.5%+
excessive); the rest are adjustments grounded in real risk rationale.

| Signal | Why it moves the reserve |
|---|---|
| **Chargeback rate** | the direct liability — primary driver |
| **Industry (MCC) risk** | travel/events/digital goods dispute far more |
| **Delivery lag** | longer fulfilment = longer open chargeback window |
| **Account tenure** | new merchants are unproven |
| **Volume spike** | sudden spikes are a bust-out fraud signal |
| **Refund rate** | correlates with dispute risk |
| **Dispute trend** | worsening raises it; **improving *lowers* it** |

The reserve starts at the **10% floor** and each signal adds (or subtracts) within
Mamo's own **10–25% band**. Then comes the part that makes the whole thing honest:

**The stress test (this decides the action).** A reserve exists to cover the
*worst* case — the merchant stops trading while chargebacks are still in-flight
(they can land up to **120 days** after a sale). So FairHold compares the
**accumulated reserve balance** (tenure-aware — a new merchant hasn't built up 6
months of reserve yet) against a **stressed exposure** (in-flight volume × a
stressed chargeback rate; 3× the current rate, or a 20% bust-out scenario). The
ratio is the only thing that justifies a hold:

| Decision | Trigger | What the merchant gets |
|---|---|---|
| **standard** (≤13%) | clean, stress-covered | reserve releases on a fixed date |
| **elevated** (13–25%) | higher risk, still stress-covered | justified reserve, released on schedule |
| **BOUNDED HOLD** | reserve **can't** cover stressed exposure (coverage <1) | a hold of **exactly the shortfall** + human review in 14 days — *not* a freeze of everything |
| **compliance review** | excessive chargebacks but funds covered | a network-program review; **funds not held** |

That last distinction is the honest nuance: excessive chargebacks are a *network*
problem (Visa/MC fines, possible offboarding) — **not** a reason to freeze covered
funds. FairHold separates the two.

**AML-safe by design.** Telling a flagged merchant the fraud signals can be illegal
(tipping-off). So every decision splits a neutral, **merchant-facing message**
(amount + SLA + release date) from the full **internal / DFSA audit log** (the
signals). Transparency goes to the regulator; the merchant gets fairness, not a
fraud playbook.

```
merchant ─► signals ─► reserve % ─► STRESS TEST ─► decision ─┬─► merchant message (AML-safe)
   chargeback-first      (10-25)    accrued reserve           ├─► internal/DFSA audit log
                                    vs worst-case exposure     ├─► bounded hold = the gap
   thresholds ← top of reserve_model.py                        └─► release date / capital freed
```

---

## Run it (zero dependencies — pure Python 3.10+)

```bash
cd mamo-fairhold
python3 main.py
```

Headline on the synthetic portfolio:

```
Portfolio: 8 merchants · AED 6,480,000/mo processed volume
Decisions: 3 standard · 3 elevated · 1 bounded-hold · 1 compliance-review
Proportionate reserves return AED 333,950/mo vs a blanket 25% hold — liability
stress-tested, not assumed.
  2 merchants flagged. Today's regime could freeze their FULL balances
  (AED 1,620,000) indefinitely. FairHold holds only the computed shortfall
  (AED 600,000) with a human review inside 14 days.
```

And every decision shows the stress test + the AML-safe split, e.g. the bust-out:

```
[M-107] Flash electronics (volume spike) → reserve 25.0% → BOUNDED_HOLD
   STRESS TEST: AED 1,000,000 reserve accrued vs AED 1,600,000 worst-case
                exposure (@ 20.0% over 120 days) → coverage 0.6x
   MERCHANT SEES:  A temporary, capped hold of AED 600,000 applies while we
                   complete a review by 09 Jul 2026. Your remaining balance is
                   unaffected and your standard reserve releases as scheduled.
   INTERNAL/DFSA AUDIT LOG:
      +11.0%  Chargeback rate 1.10% is above the 0.90% network threshold.
      + 3.0%  Only 2 months on platform — unproven history.
      + 3.0%  Volume spiked 5.0x baseline — possible bust-out pattern.
```

---

## Using real data instead of the sample

The sample is synthetic. The model takes a `list[Merchant]` built from fields
Mamo *already has* in its processing history — point it at real settlement data
and nothing else changes:

```python
from reserve_model import Merchant, assess
d = assess(Merchant(id="...", name="...", monthly_volume_aed=850_000,
                    chargeback_rate=0.0008, refund_rate=0.01, avg_ticket_aed=600,
                    account_age_months=26, mcc_risk="low", delivery_lag_days=0,
                    volume_spike_x=1.1, dispute_trend="stable",
                    last_settlement="2026-06-08"))
print(d.reserve_pct, d.decision, d.release_date, [s.message for s in d.signals])
```

---

## The 90-second demo script (for the Loom)

1. **Frame the problem (20s):** "You're a PayFac, so you *must* hold reserves.
   But your reviews and a live DFSA complaint show the cost: funds frozen for
   540 days with no evidence and no release date."
2. **Show the headline (20s):** "Today, flagging a merchant can freeze their whole
   balance — AED 1.6M here — indefinitely. FairHold holds only the **stress-tested
   shortfall**, AED 600k, with a review in 14 days. And it returns AED 334k/mo of
   over-held reserve to clean merchants."
3. **Show the victim case (15s):** M-101 → "Clean 2-year SaaS merchant: 10% floor,
   stress coverage 10×, releases on a fixed date. *This* is who your complaints are
   about — FairHold never freezes them."
4. **Show the genuine risk case (20s):** M-107 → "Bust-out: new account, 5× volume
   spike. The stress test says the reserve covers only 0.6× the worst case — so it
   holds *exactly the AED 600k gap*, time-boxed, with the evidence in the audit log.
   The merchant just sees a capped hold and a date — no tipping-off."
5. **Close (10s):** "Every decision is stress-tested and attributable, so it's
   defensible to the DFSA. On your real data this becomes a calibrated expected-loss
   model — I'd love to build it with you."

---

## Who to approach & how

**Company: Mamo** (this is PayFac-reserve-specific — send it here).

- **Who:** **Imad Gharazeddine (Co-Founder & CTO)** is the primary target for an
  ML/risk-engineering role; **Asim Janjua (Co-Founder, CDO/CXO)** owns data/CX and
  would feel the complaint pain directly; **Mohammad El Saadi (Co-Founder & CEO)**
  for the strategic/regulatory framing. Find them on LinkedIn — not a recruiter.
- **How:** short DM + a 90-sec Loom of `main.py`. Also email the full note + PDF to
  `hello@mamopay.com` (monitored). Likely email formats: `firstname@mamopay.com`
  or `first.last@mamopay.com` — **verify before sending.**

**Message template:**

> Hi [Name] — I went deep on how Mamo's rolling reserve works (10–25% for 26
> weeks, Risk & Compliance reviews) and the failure mode in your reviews: funds
> held for months with no evidence and no release date, now in front of the DFSA.
> As a PayFac you *have* to hold reserves — so I built a small engine that holds
> the *right* amount per merchant instead of a blanket max: it returns ~21% of
> trapped capital to clean SMEs, caps and time-boxes the genuinely risky ones, and
> attaches a plain-English, regulator-grade reason to every decision. Your
> chargeback protection never drops. 90-sec demo: [Loom]. Code: [repo].
>
> I'm an AI/ML engineer in Dubai and would love to build the real, calibrated
> version with you — happy to walk through it in person.
>
> [Your name] · GitHub: MONISMALIK1

---

## Honest limitations (say these before they ask — it builds credibility)

- **Data is synthetic.** Thresholds need calibration on Mamo's real chargeback and
  settlement history.
- **It's a transparent rules layer, on purpose.** The production successor is a
  calibrated expected-loss / probability-of-default model. But reserve decisions
  must be *explainable to a regulator* — so this rules layer is the right
  cold-start, and it labels the data that learned model would train on.
- **The stress parameters are heuristics.** The 120-day dispute window, the 3×
  stress multiple, and the 20% bust-out scenario are sensible starting points, not
  calibrated values — they should be fit to Mamo's real dispute-arrival curves and
  loss history (and would vary by MCC).
- **The held-merchant path stops at "hold the gap + route to a human with evidence
  + SLA."** The final recovery/funding/offboarding decision stays with Risk &
  Compliance — by design; the goal is to make that decision faster, fairer, bounded,
  and documented, not to automate it away.
- **Merchant-facing wording would need legal/compliance sign-off** — the AML-safe
  split is the right shape, but the exact phrasing a merchant receives is a
  regulated-comms question for Mamo's compliance team, not something a prototype
  settles.
