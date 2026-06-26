"""
Synthetic merchant portfolio for the FairHold demo.

Realistic UAE SME profiles (monthly volumes ~AED 80k-2M) spread across the risk
spectrum: clean low-risk shops, genuinely higher-risk industries, and two cases
that legitimately warrant action — one a reserve-shortfall (bounded hold), one a
network-compliance problem. `current_balance_aed` is what Mamo holds for them
today; it powers the "frozen everything vs hold the gap" contrast.

The model takes a list[Merchant]; point it at real settlement data and nothing
else changes.
"""
from reserve_model import Merchant

MERCHANTS = [
    # 1. The "victim" profile — clean, seasoned, zero chargebacks. The merchant
    #    the Trustpilot/DFSA complaints are about: frozen anyway under a blunt rule.
    Merchant(
        id="M-101", name="Established SaaS (clean, 2yrs)",
        monthly_volume_aed=850_000, chargeback_rate=0.0008, refund_rate=0.01,
        avg_ticket_aed=600, account_age_months=26, mcc_risk="low",
        delivery_lag_days=0, volume_spike_x=1.1, dispute_trend="stable",
        last_settlement="2026-06-08", current_balance_aed=720_000,
    ),
    # 2. Established online retail, slightly elevated refunds — still low risk.
    Merchant(
        id="M-102", name="Online retail (established)",
        monthly_volume_aed=1_200_000, chargeback_rate=0.0030, refund_rate=0.06,
        avg_ticket_aed=320, account_age_months=18, mcc_risk="low",
        delivery_lag_days=3, volume_spike_x=1.3, dispute_trend="stable",
        last_settlement="2026-06-08", current_balance_aed=950_000,
    ),
    # 3. New travel agency — high-risk industry, long delivery lag, unproven.
    #    Warrants an elevated (but bounded, explained) reserve — not a freeze.
    Merchant(
        id="M-103", name="Travel agency (new, 4 months)",
        monthly_volume_aed=600_000, chargeback_rate=0.0075, refund_rate=0.09,
        avg_ticket_aed=2_800, account_age_months=4, mcc_risk="high",
        delivery_lag_days=45, volume_spike_x=1.6, dispute_trend="stable",
        last_settlement="2026-06-08", current_balance_aed=1_100_000,
    ),
    # 4. Events / ticketing — long delivery lag is the main driver.
    Merchant(
        id="M-104", name="Events & ticketing",
        monthly_volume_aed=450_000, chargeback_rate=0.0055, refund_rate=0.07,
        avg_ticket_aed=350, account_age_months=14, mcc_risk="high",
        delivery_lag_days=60, volume_spike_x=1.4, dispute_trend="stable",
        last_settlement="2026-06-08", current_balance_aed=600_000,
    ),
    # 5. Worsening dispute trend — reserve should rise, with a clear reason.
    Merchant(
        id="M-105", name="Electronics store (disputes rising)",
        monthly_volume_aed=900_000, chargeback_rate=0.0085, refund_rate=0.11,
        avg_ticket_aed=1_500, account_age_months=20, mcc_risk="medium",
        delivery_lag_days=5, volume_spike_x=1.2, dispute_trend="worsening",
        last_settlement="2026-06-08", current_balance_aed=820_000,
    ),
    # 6. Improving merchant — reward good behaviour by REDUCING the reserve.
    Merchant(
        id="M-106", name="Subscription box (recovering)",
        monthly_volume_aed=300_000, chargeback_rate=0.0060, refund_rate=0.04,
        avg_ticket_aed=180, account_age_months=15, mcc_risk="medium",
        delivery_lag_days=4, volume_spike_x=1.0, dispute_trend="improving",
        last_settlement="2026-06-08", current_balance_aed=250_000,
    ),
    # 7. Bust-out pattern — new account, volume exploded, chargebacks climbing.
    #    Reserve genuinely can't cover the stressed exposure -> BOUNDED hold of
    #    the gap (not a freeze of the whole AED 1.4M balance).
    Merchant(
        id="M-107", name="Flash electronics (volume spike)",
        monthly_volume_aed=2_000_000, chargeback_rate=0.0110, refund_rate=0.03,
        avg_ticket_aed=900, account_age_months=2, mcc_risk="medium",
        delivery_lag_days=10, volume_spike_x=5.0, dispute_trend="worsening",
        last_settlement="2026-06-08", current_balance_aed=1_400_000,
    ),
    # 8. Excessive chargebacks — funds ARE covered, but it's a network-program
    #    problem (Visa/MC excessive-chargeback fines) -> compliance review, not a
    #    fund freeze. Distinguishing these two is the honest nuance.
    Merchant(
        id="M-108", name="Digital goods (excessive chargebacks)",
        monthly_volume_aed=180_000, chargeback_rate=0.0190, refund_rate=0.02,
        avg_ticket_aed=45, account_age_months=8, mcc_risk="high",
        delivery_lag_days=0, volume_spike_x=1.8, dispute_trend="worsening",
        last_settlement="2026-06-08", current_balance_aed=220_000,
    ),
]
