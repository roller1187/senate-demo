"""MaaS chargeback report: tokens, calls and 429s per cost center / subscription / user / model.

Reads Limitador's counters (authorized_hits = tokens, authorized_calls, limited_calls) from the cluster's
Thanos querier. Every series carries the subscription's tokenMetadata (cost_center, organization_id),
so the bill groups by cost center with no extra bookkeeping.

Usage (via demo.sh): ./demo.sh chargeback [window, default 1h]   e.g. 45m, 2h
Env: THANOS (host), TOKEN (bearer), RATES (rate-card.tsv), CSV (output path)
"""
import csv
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request

window = sys.argv[1] if len(sys.argv) > 1 else "1h"
if not re.fullmatch(r"\d+[mhd]", window):
    sys.exit(f"window must look like 45m, 2h or 1d (got {window!r})")
host, token = os.environ["THANOS"], os.environ["TOKEN"]
ctx = ssl.create_default_context()
ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # cluster's ingress cert; read-only query
# Calls and 429s are labeled with the model's gateway route (limitador_namespace), not `model`; join on the route.
KEYS = ("cost_center", "subscription", "user", "limitador_namespace")


def model_of(route):  # "senate-demo-models/gpt-oss-20b-kserve-route" -> "gpt-oss-20b"
    return route.split("/")[-1].removesuffix("-kserve-route")


def query(metric):
    # Exact counter delta over the window. Counters first seen inside the window count from zero,
    # which increase() would drop (a persona's first call to a model).
    by = ",".join(KEYS)
    q = (f'sum by ({by}) (clamp_min({metric}{{user!=""}} - ({metric}{{user!=""}} offset {window} '
         f'or {metric}{{user!=""}} * 0), 0))')
    url = f"https://{host}/api/v1/query?" + urllib.parse.urlencode({"query": q})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    out = {}
    for r in json.load(urllib.request.urlopen(req, context=ctx, timeout=30))["data"]["result"]:
        m = r["metric"]
        key = (m.get("cost_center", "?"), m.get("subscription", "?"), m.get("user", "?"), model_of(m.get("limitador_namespace", "?")))
        out[key] = out.get(key, 0) + float(r["value"][1])
    return out


rates = {}
for line in open(os.environ["RATES"]):
    if line.strip() and not line.startswith("#"):
        model, usd = line.split()
        rates[model] = float(usd)

tokens, calls, limited = query("authorized_hits"), query("authorized_calls"), query("limited_calls")
rows = []
for key in sorted(set(tokens) | set(calls) | set(limited)):
    t, c, l = round(tokens.get(key, 0)), round(calls.get(key, 0)), round(limited.get(key, 0))
    if t or c or l:
        rows.append((*key, c, l, t, t / 1e6 * rates.get(key[3], 0)))

B, D, R = "\033[1m", "\033[2m", "\033[0m"
print(f"\n{B}MaaS chargeback · organization us-senate-demo · last {window}{R}")
print(f"{D}Source: Limitador token counters via Thanos. Rates: 02-maas/rate-card.tsv (USD per 1M tokens, illustrative){R}\n")
if not rows:
    print("No metered traffic in this window. Try a longer window, e.g. ./demo.sh chargeback 2h")
    sys.exit(0)
hdr = f"{'COST CENTER':14} {'SUBSCRIPTION':24} {'USER':17} {'MODEL':25} {'CALLS':>6} {'429s':>5} {'TOKENS':>9} {'COST':>10}"
print(B + hdr + R)
total_t = total_c = 0.0
for cc in sorted({r[0] for r in rows}):
    sub_t = sub_c = 0
    for r in (r for r in rows if r[0] == cc):
        print(f"{r[0]:14} {r[1]:24} {r[2]:17} {r[3]:25} {r[4]:>6} {r[5] or '':>5} {r[6]:>9,} {'$' + format(r[7], '.4f'):>10}")
        sub_t, sub_c = sub_t + r[6], sub_c + r[7]
    print(f"{D}{'':82}{'subtotal':>8} {sub_t:>9,} {'$' + format(sub_c, '.4f'):>10}{R}")
    total_t, total_c = total_t + sub_t, total_c + sub_c
print(f"{B}{'TOTAL':>90} {int(total_t):>9,} {'$' + format(total_c, '.4f'):>10}{R}")

path = os.environ["CSV"]
with open(path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["organization_id", "window", "cost_center", "subscription", "user", "model", "calls", "rate_limited_429", "tokens", "usd_per_1m_tokens", "cost_usd"])
    for r in rows:
        w.writerow(["us-senate-demo", window, *r[:7], rates.get(r[3], 0), f"{r[7]:.6f}"])
print(f"\nCSV for finance: {path}   (open it: open {path})")
