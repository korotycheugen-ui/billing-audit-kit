"""Generate a realistic sample dataset: CRM closed-won deals vs Stripe billing exports.

Seeds known billing problems so the audit has something to find:
not provisioned deals, ghost subscriptions, price/seat/discount/interval/trial
mismatches, churned-but-still-billing, duplicate customers, orphaned invoices.

Usage: python3 generate_sample.py [out_dir]   (default: data/)
"""
import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

random.seed(11)
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
OUT.mkdir(parents=True, exist_ok=True)

PLANS = {  # plan -> monthly list price per seat (USD)
    "Business": 1320,
    "Scale": 330,
    "Pro": 99,
    "Enterprise-Custom": 5000,
}
COMPANIES = [
    "Northwind Media", "Blue Harbor Studios", "Kite Learning", "Vantage Dubbing", "Orbit Games",
    "Lumen Health", "Atlas Publishing", "Riverstone Bank", "Nimbus Telecom", "Polar Podcasts",
    "Crescent Edu", "Summit Retail", "Helix Biotech", "Quartz Legal", "Aurora Travel",
    "Granite Insurance", "Echo Audiobooks", "Pixel Forge", "Meridian News", "Tandem Support",
    "Cobalt Logistics", "Sierra Voice", "Juniper Apps", "Falcon Sports", "Willow Care",
    "Beacon Ads", "Copper Films", "Delta Learning", "Ember Radio", "Fjord Software",
]

deals, customers, subs, invoices = [], [], [], []
today = date(2026, 12, 10)


def cus_id(i):
    return f"cus_{1000 + i}"


for i, company in enumerate(COMPANIES):
    plan = random.choice(list(PLANS))
    seats = random.choice([1, 3, 5, 10, 25])
    interval = random.choice(["month", "month", "year"])
    discount = random.choice([0, 0, 10, 15, 20])
    trial_days = random.choice([0, 0, 14])
    start = today - timedelta(days=random.randint(20, 330))
    end = start + timedelta(days=365)
    domain = company.lower().replace(" ", "") + ".com"
    deal = {
        "opportunity_id": f"006{i:05d}", "account_name": company, "billing_email": f"billing@{domain}",
        "stage": "Closed Won", "plan": plan, "seats": seats, "billing_interval": interval,
        "list_price_per_seat": PLANS[plan], "discount_pct": discount, "trial_days": trial_days,
        "contract_start": start.isoformat(), "contract_end": end.isoformat(), "status": "active",
    }
    deals.append(deal)
    customers.append({"customer_id": cus_id(i), "name": company, "email": f"billing@{domain}",
                      "crm_opportunity_id": deal["opportunity_id"]})
    sub = {
        "subscription_id": f"sub_{2000 + i}", "customer_id": cus_id(i), "plan": plan, "quantity": seats,
        "interval": interval, "unit_amount": PLANS[plan], "coupon_pct": discount, "trial_days": trial_days,
        "start_date": start.isoformat(), "status": "active",
    }
    subs.append(sub)
    months = max(1, (today - start).days // 30)
    for m in range(min(months, 3)):
        inv_date = today - timedelta(days=30 * m + 5)
        gross = PLANS[plan] * seats * (12 if interval == "year" else 1)
        invoices.append({
            "invoice_id": f"in_{3000 + i * 10 + m}", "customer_id": cus_id(i), "subscription_id": sub["subscription_id"],
            "date": inv_date.isoformat(), "amount_due": round(gross * (1 - discount / 100), 2),
            "status": random.choice(["paid", "paid", "paid", "open"]),
        })

# ---- seed problems ----
# 1) closed-won deal never provisioned
subs = [s for s in subs if s["customer_id"] != cus_id(3)]
invoices = [x for x in invoices if x["customer_id"] != cus_id(3)]
# 2) ghost subscription: active sub with no CRM deal
customers.append({"customer_id": "cus_9001", "name": "Test Account (QA)", "email": "qa@internal.test", "crm_opportunity_id": ""})
subs.append({"subscription_id": "sub_9001", "customer_id": "cus_9001", "plan": "Scale", "quantity": 1, "interval": "month",
             "unit_amount": 330, "coupon_pct": 0, "trial_days": 0, "start_date": "2026-06-01", "status": "active"})
# 3) seat mismatch (upsell signed, not applied)
deals[5]["seats"] = deals[5]["seats"] + 5
# 4) discount mismatch (deal 15%, Stripe coupon 25%)
deals[8]["discount_pct"] = 15
next(s for s in subs if s["customer_id"] == cus_id(8))["coupon_pct"] = 25
# 5) wrong price on subscription (old list price after migration)
_s11 = next(s for s in subs if s["customer_id"] == cus_id(11)); _s11["unit_amount"] = round(PLANS[_s11["plan"]] * 0.88)  # pre-migration price
# 6) interval mismatch
deals[14]["billing_interval"] = "year"
next(s for s in subs if s["customer_id"] == cus_id(14))["interval"] = "month"
# 7) trial mismatch
deals[17]["trial_days"] = 0
next(s for s in subs if s["customer_id"] == cus_id(17))["trial_days"] = 30
# 8) churned in CRM, still billing
deals[20]["status"] = "churned"
deals[20]["contract_end"] = (today - timedelta(days=40)).isoformat()
# 9) duplicate customer record (same email, second Stripe customer with its own sub)
customers.append({"customer_id": "cus_9002", "name": COMPANIES[23] + " Ltd", "email": deals[23]["billing_email"],
                  "crm_opportunity_id": deals[23]["opportunity_id"]})
subs.append({**next(s for s in subs if s["customer_id"] == cus_id(23)), "subscription_id": "sub_9002", "customer_id": "cus_9002"})
# 10) orphaned invoices: open invoice for a canceled subscription / no subscription
next(s for s in subs if s["customer_id"] == cus_id(26))["status"] = "canceled"
invoices.append({"invoice_id": "in_9003", "customer_id": cus_id(26), "subscription_id": f"sub_{2026}",
                 "date": (today - timedelta(days=3)).isoformat(), "amount_due": 990.0, "status": "open"})
invoices.append({"invoice_id": "in_9004", "customer_id": cus_id(27), "subscription_id": "",
                 "date": (today - timedelta(days=12)).isoformat(), "amount_due": 450.0, "status": "open"})
# 11) start date drift
deals[29]["contract_start"] = (date.fromisoformat(deals[29]["contract_start"]) + timedelta(days=21)).isoformat()


def write(name, rows):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


write("crm_deals.csv", deals)
write("stripe_customers.csv", customers)
write("stripe_subscriptions.csv", subs)
write("stripe_invoices.csv", invoices)
print(f"Sample data written to {OUT}/: {len(deals)} deals, {len(customers)} customers, {len(subs)} subscriptions, {len(invoices)} invoices")
