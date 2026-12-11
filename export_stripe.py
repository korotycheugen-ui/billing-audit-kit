"""Export customers, subscriptions and invoices from a Stripe TEST-mode account into the CSVs audit.py reads.

Read-only (GET requests only) and refuses live keys on purpose.
Link a customer to a CRM deal by setting customer metadata `crm_opportunity_id` in Stripe.

Usage:
  STRIPE_API_KEY=sk_test_... python3 export_stripe.py [out_dir]     (default: data_stripe/)
Then put your CRM export next to it as crm_deals.csv and run: python3 audit.py data_stripe
"""
import base64
import csv
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

KEY = os.environ.get("STRIPE_API_KEY", "")
if not KEY.startswith(("sk_test_", "rk_test_")):
    sys.exit("Set STRIPE_API_KEY to a TEST-mode key (sk_test_/rk_test_). Live keys are refused.")
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "data_stripe")
OUT.mkdir(parents=True, exist_ok=True)
AUTH = "Basic " + base64.b64encode(f"{KEY}:".encode()).decode()


def list_all(path, **params):
    items, starting_after = [], None
    while True:
        q = {"limit": 100, **params}
        if starting_after:
            q["starting_after"] = starting_after
        req = urllib.request.Request(f"https://api.stripe.com/v1/{path}?{urllib.parse.urlencode(q, doseq=True)}",
                                     headers={"Authorization": AUTH})
        page = json.load(urllib.request.urlopen(req))
        items += page["data"]
        if not page.get("has_more"):
            return items
        starting_after = page["data"][-1]["id"]


def day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat() if ts else ""


customers = [{"customer_id": c["id"], "name": c.get("name") or "", "email": c.get("email") or "",
              "crm_opportunity_id": (c.get("metadata") or {}).get("crm_opportunity_id", "")}
             for c in list_all("customers")]

subs = []
for s in list_all("subscriptions", status="all", **{"expand[]": "data.discounts"}):
    item = s["items"]["data"][0]
    price = item["price"]
    coupon_pct = 0
    for d in s.get("discounts") or []:
        if isinstance(d, dict):
            coupon_pct = (d.get("coupon") or (d.get("source") or {}).get("coupon") or {}).get("percent_off") or coupon_pct
    trial_days = round((s["trial_end"] - s["trial_start"]) / 86400) if s.get("trial_start") and s.get("trial_end") else 0
    subs.append({"subscription_id": s["id"], "customer_id": s["customer"],
                 "plan": price.get("nickname") or price.get("lookup_key") or price["product"],
                 "quantity": item.get("quantity") or 1, "interval": (price.get("recurring") or {}).get("interval", ""),
                 "unit_amount": (price.get("unit_amount") or 0) / 100, "coupon_pct": coupon_pct, "trial_days": trial_days,
                 "start_date": day(s.get("start_date")), "status": "active" if s["status"] in ("active", "trialing", "past_due") else s["status"]})

invoices = []
for i in list_all("invoices"):
    sub = i.get("subscription") or ((i.get("parent") or {}).get("subscription_details") or {}).get("subscription") or ""
    invoices.append({"invoice_id": i["id"], "customer_id": i["customer"], "subscription_id": sub or "",
                     "date": day(i.get("created")), "amount_due": (i.get("amount_due") or 0) / 100, "status": i["status"]})

for name, rows in (("stripe_customers.csv", customers), ("stripe_subscriptions.csv", subs), ("stripe_invoices.csv", invoices)):
    if rows:
        with open(OUT / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
print(f"Exported {len(customers)} customers, {len(subs)} subscriptions, {len(invoices)} invoices to {OUT}/")
