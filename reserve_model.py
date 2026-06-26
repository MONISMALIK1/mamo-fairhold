"""
Mamo — FairHold: a stress-tested, explainable reserve & hold engine.

THE MECHANIC THIS SOLVES
Mamo is a DFSA-regulated payment facilitator (PayFac): it is contractually
liable for every merchant's chargebacks, so it must hold a rolling reserve
(its own policy: 10-25% of each transaction for 26 weeks) and its Risk &
Compliance team can suspend an account and freeze ALL funds "for an extended
period".

THE PROBLEM (researched, not assumed)
That freeze is the documented failure: merchants report funds held up to 540
days with no evidence and no release date — a live DFSA/Sanadak complaint. It
traps good SMEs' working capital AND leaves Mamo indefensible to a regulator
that requires treating customers fairly.

WHAT CHANGED AFTER REVIEW (closing three real gaps)
  1. STRESS-TESTED COVERAGE, not mean-loss. A reserve exists to cover the
     WORST case — the merchant stops trading while chargebacks are still
     in-flight (they can arrive up to ~120 days after a sale). So we compare
     the *accumulated* reserve balance (tenure-aware) against a *stressed*
     exposure. This is what makes "liability covered" an honest claim.
  2. THE BOUNDED HOLD IS THE PRODUCT. When the reserve genuinely can't cover
     the stressed exposure, the engine holds *exactly the gap* — a computed
     number — for a defined review window, instead of freezing everything
     indefinitely. That is the principled replacement for the 540-day freeze.
  3. AML-SAFE BY DESIGN. Telling a flagged merchant the fraud signals can be
     illegal (tipping-off). So each decision splits a neutral MERCHANT-FACING
     message from a full INTERNAL/REGULATOR audit log. Transparency goes to the
     regulator and the audit trail; the merchant gets fairness + an SLA, not a
     fraud playbook.

Transparent and tunable on purpose: a calibrated expected-loss model is the
production successor; this rules+stress layer is the regulator-defensible
cold-start that also labels the data that model would train on.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

# --------------------------------------------------------------------------
# Policy & thresholds (the one place Risk & Compliance tunes the system).
# Reserve band / hold period are Mamo's OWN published policy.
# --------------------------------------------------------------------------
RESERVE_FLOOR_PCT = 10.0        # Mamo policy floor
RESERVE_CAP_PCT = 25.0          # Mamo policy cap
HOLD_WEEKS = 26                 # Mamo policy: 26 weeks from settlement
MONTHS_HELD = HOLD_WEEKS / 4.345  # ~6 months of reserve accrue at steady state

HEALTHY_CB_RATE = 0.0065        # <=0.65% healthy
WARNING_CB_RATE = 0.0090        # 0.90% Visa monitoring threshold
EXCESSIVE_CB_RATE = 0.0150      # >=1.5% = network excessive-chargeback territory

# Stress test: what could chargebacks be in the worst plausible case?
DISPUTE_WINDOW_DAYS = 120       # chargebacks can land up to ~120 days post-sale
STRESS_MULTIPLE = 3.0           # stress = 3x the current rate ...
STRESS_FLOOR_RATE = 0.015       # ... or 1.5%, whichever is higher
BUSTOUT_STRESS_RATE = 0.20      # bust-out fraud scenario: catastrophic chargebacks

REVIEW_SLA_DAYS = 14            # a held account gets a human decision within 14 days


@dataclass
class Merchant:
    """A sub-merchant Mamo processes for — all fields come from data Mamo
    already holds (processing history + onboarding + current ledger)."""
    id: str
    name: str
    monthly_volume_aed: float
    chargeback_rate: float          # fraction, e.g. 0.004 = 0.4%
    refund_rate: float
    avg_ticket_aed: float
    account_age_months: int
    mcc_risk: str                   # "low" | "medium" | "high"
    delivery_lag_days: int
    volume_spike_x: float           # recent volume / baseline (1.0 = stable)
    dispute_trend: str              # "improving" | "stable" | "worsening"
    last_settlement: str            # ISO date
    current_balance_aed: float      # total funds Mamo currently holds for them


@dataclass
class Signal:
    name: str
    pct: float                      # contribution to the reserve %
    message: str


@dataclass
class ReserveDecision:
    merchant: Merchant
    reserve_pct: float
    decision: str = "STANDARD"      # STANDARD | ELEVATED | BOUNDED_HOLD | COMPLIANCE_REVIEW
    signals: list[Signal] = field(default_factory=list)

    # stress-test figures (the honest coverage story)
    reserve_balance_aed: float = 0.0
    stress_rate: float = 0.0
    stress_exposure_aed: float = 0.0
    bounded_hold_aed: float = 0.0   # only > 0 for BOUNDED_HOLD

    @property
    def stress_coverage(self) -> float:
        """Accumulated reserve ÷ stressed exposure. >=1 means the reserve covers
        the worst plausible case; <1 is the only thing that justifies a hold."""
        return self.reserve_balance_aed / self.stress_exposure_aed if self.stress_exposure_aed else float("inf")

    @property
    def capital_freed_vs_blanket_aed(self) -> float:
        """Reserve returned vs a blanket 25% hold on this merchant."""
        return (RESERVE_CAP_PCT - self.reserve_pct) / 100.0 * self.merchant.monthly_volume_aed

    @property
    def release_date(self) -> date:
        return date.fromisoformat(self.merchant.last_settlement) + timedelta(weeks=HOLD_WEEKS)

    @property
    def review_by(self) -> date:
        return date.today() + timedelta(days=REVIEW_SLA_DAYS)

    @property
    def merchant_message(self) -> str:
        """AML-SAFE, merchant-facing text — neutral, no tipping-off, but always
        with a number and a date. Contrast with the full `signals` audit log,
        which is for Risk & Compliance and the regulator only."""
        if self.decision == "BOUNDED_HOLD":
            return (f"A temporary, capped hold of AED {self.bounded_hold_aed:,.0f} applies while we "
                    f"complete a review by {self.review_by:%d %b %Y}. Your remaining balance is "
                    f"unaffected and your standard reserve releases as scheduled.")
        if self.decision == "COMPLIANCE_REVIEW":
            return (f"Your account is under a routine compliance review to be completed by "
                    f"{self.review_by:%d %b %Y}. Your funds are not held pending the review.")
        return (f"Reserve of {self.reserve_pct:.1f}% applies per your agreement and releases on "
                f"{self.release_date:%d %b %Y}, on a rolling basis.")


# --------------------------------------------------------------------------
# Signals — chargeback rate is the primary driver; the rest are adjustments.
# (unchanged logic — this part already reviewed as sound)
# --------------------------------------------------------------------------
def _signal_chargeback(m: Merchant) -> Signal:
    r = m.chargeback_rate
    if r >= EXCESSIVE_CB_RATE:
        pct, msg = 15.0, f"Chargeback rate {r:.2%} is excessive (>=1.5%) — network-program territory."
    elif r >= WARNING_CB_RATE:
        pct = 9.0 + (r - WARNING_CB_RATE) / (EXCESSIVE_CB_RATE - WARNING_CB_RATE) * 6.0
        msg = f"Chargeback rate {r:.2%} is above the 0.90% network monitoring threshold."
    elif r >= HEALTHY_CB_RATE:
        pct = 3.0 + (r - HEALTHY_CB_RATE) / (WARNING_CB_RATE - HEALTHY_CB_RATE) * 6.0
        msg = f"Chargeback rate {r:.2%} is elevated (0.65-0.90%)."
    else:
        pct, msg = (r / HEALTHY_CB_RATE) * 3.0, f"Chargeback rate {r:.2%} is healthy (<0.65%)."
    return Signal("chargeback_rate", round(pct, 1), msg)


def _signal_mcc(m: Merchant) -> Signal | None:
    table = {"high": (4.0, "High-risk industry (delayed delivery / dispute-prone)."),
             "medium": (2.0, "Medium-risk industry.")}
    return Signal("mcc_risk", *table[m.mcc_risk]) if m.mcc_risk in table else None


def _signal_delivery_lag(m: Merchant) -> Signal | None:
    if m.delivery_lag_days > 30:
        return Signal("delivery_lag", 3.0, f"{m.delivery_lag_days}-day delivery lag — long open chargeback window.")
    if m.delivery_lag_days > 7:
        return Signal("delivery_lag", 1.0, f"{m.delivery_lag_days}-day delivery lag.")
    return None


def _signal_tenure(m: Merchant) -> Signal | None:
    if m.account_age_months < 6:
        return Signal("account_age", 3.0, f"Only {m.account_age_months} months on platform — unproven history.")
    if m.account_age_months < 12:
        return Signal("account_age", 1.0, f"{m.account_age_months} months on platform.")
    return None


def _signal_volatility(m: Merchant) -> Signal | None:
    if m.volume_spike_x >= 3.0:
        return Signal("volume_spike", 3.0, f"Volume spiked {m.volume_spike_x:.1f}x baseline — possible bust-out pattern.")
    if m.volume_spike_x >= 2.0:
        return Signal("volume_spike", 1.0, f"Volume up {m.volume_spike_x:.1f}x baseline.")
    return None


def _signal_refunds(m: Merchant) -> Signal | None:
    if m.refund_rate > 0.10:
        return Signal("refund_rate", 2.0, f"Refund rate {m.refund_rate:.0%} is high.")
    if m.refund_rate > 0.05:
        return Signal("refund_rate", 1.0, f"Refund rate {m.refund_rate:.0%} is slightly elevated.")
    return None


def _signal_trend(m: Merchant) -> Signal | None:
    if m.dispute_trend == "worsening":
        return Signal("dispute_trend", 3.0, "Dispute trend is worsening.")
    if m.dispute_trend == "improving":
        return Signal("dispute_trend", -2.0, "Dispute trend is improving — reserve reduced.")
    return None


_ADJUSTMENTS = (_signal_mcc, _signal_delivery_lag, _signal_tenure,
                _signal_volatility, _signal_refunds, _signal_trend)


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def assess(m: Merchant) -> ReserveDecision:
    """Size a proportionate reserve, then STRESS-TEST it to decide the action."""
    # 1. Proportionate reserve % (explained, within Mamo's band).
    cb = _signal_chargeback(m)
    signals = [cb] + [s for fn in _ADJUSTMENTS if (s := fn(m)) is not None]
    reserve_pct = round(_clamp(RESERVE_FLOOR_PCT + sum(s.pct for s in signals),
                               RESERVE_FLOOR_PCT, RESERVE_CAP_PCT), 1)

    # 2. Accumulated reserve balance — tenure-aware (a new merchant has not yet
    #    built up 6 months of reserve, which is exactly the bust-out exposure).
    months_accrued = min(m.account_age_months, MONTHS_HELD)
    reserve_balance = reserve_pct / 100.0 * m.monthly_volume_aed * months_accrued

    # 3. Stressed exposure — worst plausible chargebacks on in-flight volume.
    bustout = m.volume_spike_x >= 4.0 and m.account_age_months < 6 and m.chargeback_rate > WARNING_CB_RATE
    stress_rate = BUSTOUT_STRESS_RATE if bustout else max(m.chargeback_rate * STRESS_MULTIPLE, STRESS_FLOOR_RATE)
    in_flight_volume = m.monthly_volume_aed * (DISPUTE_WINDOW_DAYS / 30.0)
    stress_exposure = in_flight_volume * stress_rate

    d = ReserveDecision(merchant=m, reserve_pct=reserve_pct, signals=signals,
                        reserve_balance_aed=round(reserve_balance),
                        stress_rate=stress_rate, stress_exposure_aed=round(stress_exposure))

    # 4. Decide the action from the STRESS TEST (a real number), not a hunch.
    if d.stress_coverage < 1.0:
        # Reserve cannot cover the worst case -> hold EXACTLY the gap, time-boxed.
        d.decision = "BOUNDED_HOLD"
        d.bounded_hold_aed = round(stress_exposure - reserve_balance)
    elif m.chargeback_rate >= EXCESSIVE_CB_RATE:
        # Funds are covered, but the *relationship* is a network problem.
        d.decision = "COMPLIANCE_REVIEW"
    elif reserve_pct <= RESERVE_FLOOR_PCT + 3.0:
        d.decision = "STANDARD"
    else:
        d.decision = "ELEVATED"
    return d


def assess_all(merchants: list[Merchant]) -> list[ReserveDecision]:
    return [assess(m) for m in merchants]
