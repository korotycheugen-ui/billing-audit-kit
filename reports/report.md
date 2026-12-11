# Billing audit report — 2026-12-10

Scope: 30 CRM deals, 32 Stripe customers, 31 subscriptions, 70 invoices.
**14 exceptions, ~$18,156/month at risk or leaking.**

| Check | Count | $/month |
|---|---|---|
| SEATS_MISMATCH | 1 | 5,940 |
| CHURNED_STILL_BILLING | 1 | 3,366 |
| DUPLICATE_CUSTOMER | 1 | 2,640 |
| ORPHANED_INVOICE | 3 | 2,628 |
| PRICE_MISMATCH | 1 | 1,800 |
| NOT_PROVISIONED | 2 | 1,419 |
| GHOST_SUBSCRIPTION | 1 | 330 |
| DISCOUNT_MISMATCH | 1 | 33 |
| INTERVAL_MISMATCH | 1 | 0 |
| TRIAL_MISMATCH | 1 | 0 |
| START_DATE_DRIFT | 1 | 0 |

## Work list (highest risk first)

| Sev | Check | Account | Detail | $/mo |
|---|---|---|---|---|
| high | SEATS_MISMATCH | Lumen Health | Contract 15 seats, Stripe 10 | 5,940 |
| high | CHURNED_STILL_BILLING | Cobalt Logistics | Contract ended 2026-10-31 but sub_2020 is active | 3,366 |
| high | DUPLICATE_CUSTOMER | Falcon Sports | 2 Stripe customers share billing@falconsports.com: cus_1023, cus_9002 | 2,640 |
| high | PRICE_MISMATCH | Summit Retail | Contract $5000/seat, Stripe $4400/seat | 1,800 |
| high | NOT_PROVISIONED | Vantage Dubbing | Closed-won deal has no active subscription | 1,320 |
| high | GHOST_SUBSCRIPTION | Test Account (QA) | Active subscription with no CRM deal | 330 |
| high | NOT_PROVISIONED | Copper Films | Closed-won deal has no active subscription | 99 |
| high | DISCOUNT_MISMATCH | Nimbus Telecom | Contract 15% off, Stripe coupon 25% | 33 |
| medium | ORPHANED_INVOICE | Copper Films | Open invoice in_3261 ($1188.0) on canceled sub_2026 | 1,188 |
| medium | ORPHANED_INVOICE | Copper Films | Open invoice in_9003 ($990.0) on canceled sub_2026 | 990 |
| medium | ORPHANED_INVOICE | Delta Learning | Open invoice in_9004 ($450.0) has no subscription | 450 |
| medium | INTERVAL_MISMATCH | Aurora Travel | Contract billed per year, Stripe per month | 0 |
| medium | TRIAL_MISMATCH | Pixel Forge | Contract trial 0d, Stripe trial 30d | 0 |
| low | START_DATE_DRIFT | Fjord Software | Contract start 2026-03-23, Stripe start 2026-03-02 (21 days) | 0 |
