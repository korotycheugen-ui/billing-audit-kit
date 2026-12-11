"""Billing audit: reconcile CRM closed-won deals against Stripe billing.

Inputs (CSV, see generate_sample.py for the columns):
  crm_deals.csv, stripe_customers.csv, stripe_subscriptions.csv, stripe_invoices.csv

Checks
  NOT_PROVISIONED     closed-won active deal with no active subscription
  GHOST_SUBSCRIPTION  active subscription with no CRM deal behind it
  SEATS_MISMATCH      subscription quantity != contracted seats
  PRICE_MISMATCH      unit price != contracted list price
  DISCOUNT_MISMATCH   coupon % != contracted discount %
  INTERVAL_MISMATCH   billing interval != contract
  TRIAL_MISMATCH      trial days != contract
  START_DATE_DRIFT    subscription start differs from contract start by > 7 days
  CHURNED_STILL_BILLING  churned / ended contract but subscription still active
  DUPLICATE_CUSTOMER  several Stripe customers with the same billing email
  ORPHANED_INVOICE    open invoice with no subscription or on a canceled subscription

Every exception gets a severity and a monthly $ impact (MRR at risk or leakage),
so the list can be worked top-down.

Usage: python3 audit.py [data_dir] [out_dir]   (defaults: data/ reports/)
"""
import csv
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "reports")
OUT.mkdir(parents=True, exist_ok=True)
TODAY = date(2026, 12, 10)


def read(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


deals, customers, subs, invoices = (read(n) for n in
                                    ("crm_deals.csv", "stripe_customers.csv", "stripe_subscriptions.csv", "stripe_invoices.csv"))


def monthly(price, qty, disc, interval):
    """Monthly recurring value of a line, normalised to a month."""
    return float(price) * int(qty) * (1 - float(disc) / 100)


cust_by_id = {c["customer_id"]: c for c in customers}
cust_by_opp = defaultdict(list)
for c in customers:
    if c["crm_opportunity_id"]:
        cust_by_opp[c["crm_opportunity_id"]].append(c)
subs_by_cust = defaultdict(list)
for s in subs:
    subs_by_cust[s["customer_id"]].append(s)
sub_by_id = {s["subscription_id"]: s for s in subs}

exceptions = []


def add(check, severity, account, detail, impact, deal_id="", stripe_ref=""):
    exceptions.append({"check": check, "severity": severity, "account": account, "deal_id": deal_id,
                       "stripe_ref": stripe_ref, "detail": detail, "monthly_impact_usd": round(impact, 2)})


# deal-side checks
for d in deals:
    contracted = monthly(d["list_price_per_seat"], d["seats"], d["discount_pct"], d["billing_interval"])
    linked = [s for c in cust_by_opp.get(d["opportunity_id"], []) for s in subs_by_cust[c["customer_id"]]]
    active = [s for s in linked if s["status"] == "active"]
    ended = d["status"] == "churned" or date.fromisoformat(d["contract_end"]) < TODAY

    if ended:
        for s in active:
            add("CHURNED_STILL_BILLING", "high", d["account_name"],
                f"Contract ended {d['contract_end']} but {s['subscription_id']} is active",
                monthly(s["unit_amount"], s["quantity"], s["coupon_pct"], s["interval"]), d["opportunity_id"], s["subscription_id"])
        continue
    if not active:
        add("NOT_PROVISIONED", "high", d["account_name"], "Closed-won deal has no active subscription",
            contracted, d["opportunity_id"])
        continue
    s = active[0]
    ref = s["subscription_id"]
    if int(s["quantity"]) != int(d["seats"]):
        diff = (int(d["seats"]) - int(s["quantity"])) * float(s["unit_amount"]) * (1 - float(s["coupon_pct"]) / 100)
        add("SEATS_MISMATCH", "high" if diff > 0 else "medium", d["account_name"],
            f"Contract {d['seats']} seats, Stripe {s['quantity']}", abs(diff), d["opportunity_id"], ref)
    if float(s["unit_amount"]) != float(d["list_price_per_seat"]):
        diff = (float(d["list_price_per_seat"]) - float(s["unit_amount"])) * int(s["quantity"])
        add("PRICE_MISMATCH", "high", d["account_name"],
            f"Contract ${d['list_price_per_seat']}/seat, Stripe ${s['unit_amount']}/seat", abs(diff), d["opportunity_id"], ref)
    if float(s["coupon_pct"]) != float(d["discount_pct"]):
        diff = (float(s["coupon_pct"]) - float(d["discount_pct"])) / 100 * float(s["unit_amount"]) * int(s["quantity"])
        add("DISCOUNT_MISMATCH", "high" if diff > 0 else "medium", d["account_name"],
            f"Contract {d['discount_pct']}% off, Stripe coupon {s['coupon_pct']}%", abs(diff), d["opportunity_id"], ref)
    if s["interval"] != d["billing_interval"]:
        add("INTERVAL_MISMATCH", "medium", d["account_name"],
            f"Contract billed per {d['billing_interval']}, Stripe per {s['interval']}", 0, d["opportunity_id"], ref)
    if int(s["trial_days"]) != int(d["trial_days"]):
        add("TRIAL_MISMATCH", "medium", d["account_name"],
            f"Contract trial {d['trial_days']}d, Stripe trial {s['trial_days']}d", 0, d["opportunity_id"], ref)
    drift = abs((date.fromisoformat(s["start_date"]) - date.fromisoformat(d["contract_start"])).days)
    if drift > 7:
        add("START_DATE_DRIFT", "low", d["account_name"],
            f"Contract start {d['contract_start']}, Stripe start {s['start_date']} ({drift} days)", 0, d["opportunity_id"], ref)

# subscription-side: ghosts
for s in subs:
    c = cust_by_id.get(s["customer_id"], {})
    if s["status"] == "active" and not c.get("crm_opportunity_id"):
        add("GHOST_SUBSCRIPTION", "high", c.get("name", s["customer_id"]), "Active subscription with no CRM deal",
            monthly(s["unit_amount"], s["quantity"], s["coupon_pct"], s["interval"]), "", s["subscription_id"])

# duplicates
by_email = defaultdict(list)
for c in customers:
    by_email[c["email"].lower()].append(c)
for email, group in by_email.items():
    if len(group) > 1:
        extra = sum(monthly(s["unit_amount"], s["quantity"], s["coupon_pct"], s["interval"])
                    for c in group[1:] for s in subs_by_cust[c["customer_id"]] if s["status"] == "active")
        add("DUPLICATE_CUSTOMER", "high" if extra else "low", group[0]["name"],
            f"{len(group)} Stripe customers share {email}: " + ", ".join(c["customer_id"] for c in group),
            extra, group[0]["crm_opportunity_id"], ", ".join(c["customer_id"] for c in group))

# orphaned invoices
for inv in invoices:
    if inv["status"] != "open":
        continue
    s = sub_by_id.get(inv["subscription_id"])
    name = cust_by_id.get(inv["customer_id"], {}).get("name", inv["customer_id"])
    if not inv["subscription_id"] or s is None:
        add("ORPHANED_INVOICE", "medium", name, f"Open invoice {inv['invoice_id']} (${inv['amount_due']}) has no subscription",
            float(inv["amount_due"]), "", inv["invoice_id"])
    elif s["status"] == "canceled":
        add("ORPHANED_INVOICE", "medium", name,
            f"Open invoice {inv['invoice_id']} (${inv['amount_due']}) on canceled {s['subscription_id']}",
            float(inv["amount_due"]), "", inv["invoice_id"])

# ---- output ----
order = {"high": 0, "medium": 1, "low": 2}
exceptions.sort(key=lambda e: (order[e["severity"]], -e["monthly_impact_usd"]))
with open(OUT / "exceptions.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(exceptions[0].keys()) if exceptions else ["check"])
    w.writeheader()
    w.writerows(exceptions)

total = sum(e["monthly_impact_usd"] for e in exceptions)
by_check = defaultdict(lambda: [0, 0.0])
for e in exceptions:
    by_check[e["check"]][0] += 1
    by_check[e["check"]][1] += e["monthly_impact_usd"]
lines = [
    f"# Billing audit report — {TODAY.isoformat()}", "",
    f"Scope: {len(deals)} CRM deals, {len(customers)} Stripe customers, {len(subs)} subscriptions, {len(invoices)} invoices.",
    f"**{len(exceptions)} exceptions, ~${total:,.0f}/month at risk or leaking.**", "",
    "| Check | Count | $/month |", "|---|---|---|",
]
for k, (n, v) in sorted(by_check.items(), key=lambda kv: -kv[1][1]):
    lines.append(f"| {k} | {n} | {v:,.0f} |")
lines += ["", "## Work list (highest risk first)", "", "| Sev | Check | Account | Detail | $/mo |", "|---|---|---|---|---|"]
for e in exceptions:
    lines.append(f"| {e['severity']} | {e['check']} | {e['account']} | {e['detail']} | {e['monthly_impact_usd']:,.0f} |")
(OUT / "report.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines[:4 + 2 + len(by_check) + 2]))
print(f"\nFull report: {OUT}/report.md, exceptions: {OUT}/exceptions.csv")
