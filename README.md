# Billing Audit Kit

A small revenue-integrity tool. It reconciles **CRM closed-won deals** (Salesforce-style export) against **Stripe billing** (customers, subscriptions, invoices). The output is a ranked work list of billing exceptions, each with its monthly $ impact.

Built with Claude Code as a proof of work for enterprise billing operations: provisioning accuracy, subscription audits and clean offboarding.

## What it catches
| Check | Why it matters |
|---|---|
| `NOT_PROVISIONED` | Deal signed, customer never billed → lost revenue, angry customer on day one |
| `GHOST_SUBSCRIPTION` | Active subscription with no deal behind it (test accounts, forgotten pilots) |
| `SEATS_MISMATCH` / `PRICE_MISMATCH` / `DISCOUNT_MISMATCH` | Stripe config drifted from the order form (upsell not applied, pre-migration price, wrong coupon) |
| `INTERVAL_MISMATCH` / `TRIAL_MISMATCH` / `START_DATE_DRIFT` | Wrong billing cadence, trial or start date vs the contract |
| `CHURNED_STILL_BILLING` | Contract ended but the subscription keeps charging → refunds, chargebacks |
| `DUPLICATE_CUSTOMER` | Same billing email on several Stripe customers → double billing |
| `ORPHANED_INVOICE` | Open invoices with no subscription or on a canceled one |

Exceptions are sorted by severity, then by $ at risk, so the team works the biggest money first.

## Run it
```bash
python3 generate_sample.py      # synthetic dataset with seeded problems → data/
python3 audit.py                # → reports/report.md + reports/exceptions.csv
```
Sample run ([reports/report.md](reports/report.md)): 30 deals, 32 customers, 31 subscriptions, 70 invoices → 14 exceptions, ~$18K/month at risk.

### On a real Stripe test-mode account
```bash
STRIPE_API_KEY=sk_test_... python3 export_stripe.py data_stripe   # read-only, live keys refused
cp my_crm_export.csv data_stripe/crm_deals.csv                    # same columns as data/crm_deals.csv
python3 audit.py data_stripe reports_stripe
```
Link Stripe customers to CRM deals with customer metadata `crm_opportunity_id`.

## Next steps (production version)
- Run daily (cron or a Stripe webhook on `customer.subscription.updated`) and post new high-severity exceptions to Slack.
- Read deals straight from the Salesforce API instead of CSV.
- Add usage-based checks: metered usage vs contracted commit, credits burned vs purchased.
- Month-end: tie Stripe invoices and payouts to the finance ledger.

Python 3 standard library only, no dependencies.
