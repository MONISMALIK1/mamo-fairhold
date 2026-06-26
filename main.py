"""
Run FairHold over the merchant portfolio and print:
  1. a portfolio headline — capital returned vs a blanket hold, and the headline
     contrast: indefinite freeze of full balances vs a bounded, time-boxed hold
  2. the per-merchant table (reserve %, decision, stress coverage, action)
  3. the explained "why" — the stress test, plus the AML-safe MERCHANT-FACING
     message separated from the full INTERNAL / REGULATOR audit log

    python3 main.py
"""
from merchants import MERCHANTS
from reserve_model import assess_all, RESERVE_CAP_PCT, REVIEW_SLA_DAYS

LABEL = {
    "STANDARD": "standard    ",
    "ELEVATED": "elevated    ",
    "BOUNDED_HOLD": "BOUNDED HOLD",
    "COMPLIANCE_REVIEW": "compliance  ",
}


def _cov(c: float) -> str:
    return ">50x" if c == float("inf") or c > 50 else f"{c:.1f}x"


def main() -> None:
    results = assess_all(MERCHANTS)
    n = len(results)
    total_volume = sum(r.merchant.monthly_volume_aed for r in results)
    freed = sum(r.capital_freed_vs_blanket_aed for r in results)

    by = {k: 0 for k in LABEL}
    for r in results:
        by[r.decision] += 1

    # The headline contrast: today's blunt regime vs FairHold.
    flagged = [r for r in results if r.decision in ("BOUNDED_HOLD", "COMPLIANCE_REVIEW")]
    frozen_today = sum(r.merchant.current_balance_aed for r in flagged)   # full balances, indefinitely
    fairhold_holds = sum(r.bounded_hold_aed for r in results)             # only the computed gaps

    print("=" * 80)
    print("MAMO · FairHold — stress-tested, explainable reserve & hold engine")
    print("=" * 80)
    print(f"Portfolio: {n} merchants · AED {total_volume:,.0f}/mo processed volume")
    print(f"Decisions: {by['STANDARD']} standard · {by['ELEVATED']} elevated · "
          f"{by['BOUNDED_HOLD']} bounded-hold · {by['COMPLIANCE_REVIEW']} compliance-review")
    print(f"Proportionate reserves return AED {freed:,.0f}/mo vs a blanket 25% hold "
          f"— liability stress-tested, not assumed.")
    print("-" * 80)
    print(f"  {len(flagged)} merchants flagged. Today's regime could freeze their FULL balances")
    print(f"  (AED {frozen_today:,.0f}) indefinitely. FairHold holds only the computed shortfall")
    print(f"  (AED {fairhold_holds:,.0f}) with a human review inside {REVIEW_SLA_DAYS} days.")
    print("=" * 80)

    # ---- per-merchant table --------------------------------------------
    print(f"\n{'ID':<7}{'RESERVE':>8}  {'DECISION':<13}{'STRESS-COV':>11}  {'ACTION':<29}MERCHANT")
    print("-" * 96)
    for r in sorted(results, key=lambda x: (x.stress_coverage, x.reserve_pct)):
        if r.decision == "BOUNDED_HOLD":
            action = f"hold AED {r.bounded_hold_aed:,.0f} · rev<{REVIEW_SLA_DAYS}d"
        elif r.decision == "COMPLIANCE_REVIEW":
            action = f"network review <{REVIEW_SLA_DAYS}d"
        else:
            action = f"release {r.release_date.isoformat()}"
        print(f"{r.merchant.id:<7}{r.reserve_pct:>6.1f}%  {LABEL[r.decision]}{_cov(r.stress_coverage):>11}  "
              f"{action:<29}{r.merchant.name}")
    print("\n  STRESS-COV = accumulated reserve ÷ worst-case exposure (>=1.0 = covered).")

    # ---- explained decisions -------------------------------------------
    print("\n" + "=" * 80)
    print("WHY — stress test, merchant-facing message, and internal audit log")
    print("=" * 80)
    for r in sorted(results, key=lambda x: x.stress_coverage):
        m = r.merchant
        print(f"\n[{m.id}] {m.name}  →  reserve {r.reserve_pct:.1f}%  →  {r.decision}")
        print(f"   STRESS TEST: AED {r.reserve_balance_aed:,.0f} reserve accrued vs "
              f"AED {r.stress_exposure_aed:,.0f} worst-case exposure "
              f"(@ {r.stress_rate:.1%} over {120} days) → coverage {_cov(r.stress_coverage)}")
        print(f"   MERCHANT SEES:  {r.merchant_message}")
        print(f"   INTERNAL/DFSA AUDIT LOG:")
        for s in sorted(r.signals, key=lambda x: -x.pct):
            sign = "+" if s.pct >= 0 else ""
            print(f"      {sign}{s.pct:>4.1f}%  {s.message}")
    print()


if __name__ == "__main__":
    main()
