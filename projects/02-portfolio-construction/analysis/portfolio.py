"""Model portfolio analytics. Run from the repo root: python analysis/portfolio.py
Needs only the Python standard library."""
import csv
from math import sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZE = 1_000_000_000  # hypothetical mandate, UGX


def num(v):
    return float(v) if v else None


def flows(coupon, years, tax=0.0):
    """Semi-annual cash flows per 100 face, counted back from maturity."""
    times, t = [], years
    while t > 0.01:
        times.append(t)
        t -= 0.5
    pay = coupon / 2 * (1 - tax)
    return [(t, pay + (100 if t == years else 0)) for t in sorted(times)]


def pv(cf, y):
    """Present value at an annual effective yield y."""
    return sum(a / (1 + y) ** t for t, a in cf)


def solve_yield(cf, price):
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if pv(cf, mid) > price else (lo, mid)
    return mid


rows = list(csv.DictReader(open(ROOT / "data" / "holdings.csv")))
assert abs(sum(float(r["weight"]) for r in rows) - 1) < 1e-9, "weights must sum to 100%"

for r in rows:
    w, kind = float(r["weight"]), r["type"]
    r["w"], r["vol"], r["dur"] = w, float(r["assumed_vol"]), 0.0
    if kind == "bill":
        y = float(r["yield_pct"]) / 100
        r["income"], r["dur"] = y * (1 - float(r["wht"])), 1 / (1 + y)
    elif kind == "bond":
        y, c, m = float(r["yield_pct"]) / 100, float(r["coupon"]), float(r["maturity_years"])
        cf = flows(c, m)
        dirty = pv(cf, y)
        r["income"] = solve_yield(flows(c, m, float(r["wht"])), dirty)  # tax on coupons only
        r["dur"] = sum(t * a / (1 + y) ** t for t, a in cf) / dirty / (1 + y)
    else:
        r["income"] = float(r["annual_dps"]) / float(r["price"])  # gross dividend yield

groups = {"bill": 0, "bond": 0, "equity": 0}
for r in rows:
    groups[r["type"]] += r["w"]


def corr(a, b):  # assumed correlations
    if a is b:
        return 1.0
    if a["type"] == b["type"]:
        return 0.8 if a["type"] != "equity" else 0.4
    return 0.1


vol = sqrt(sum(a["w"] * b["w"] * a["vol"] * b["vol"] * corr(a, b) for a in rows for b in rows))
income = sum(r["w"] * r["income"] for r in rows)
duration = sum(r["w"] * r["dur"] for r in rows) / (groups["bill"] + groups["bond"])


def stress(rate_shock, equity_shock):
    return sum(r["w"] * (equity_shock if r["type"] == "equity" else -r["dur"] * rate_shock)
               for r in rows)


out = ["# Results", "", "| Holding | Weight | Income yield | Mod. duration |", "|---|---|---|---|"]
for r in rows:
    d = f'{r["dur"]:.1f}' if r["type"] != "equity" else "n/a"
    out.append(f'| {r["name"]} | {r["w"]:.0%} | {r["income"]:.1%} | {d} |')
out += ["", f"- Portfolio income yield: **{income:.1%}** (bonds after tax, dividends gross)",
        f"- Fixed income duration: **{duration:.1f}**",
        f"- Estimated annual volatility: **{vol:.1%}** (assumed inputs)",
        "", "| Stress scenario (price only, first order) | Impact | UGX m |", "|---|---|---|"]
for label, rs, es in [("Rates +200bp", 0.02, 0), ("Equities -25%", 0, -0.25),
                      ("Both together", 0.02, -0.25)]:
    s = stress(rs, es)
    out.append(f"| {label} | {s:.1%} | {s * SIZE / 1e6:,.0f} |")
out += ["", "| Liquidity | Days to sell at 20% of volume |", "|---|---|"]
for r in rows:
    if r["type"] == "equity":
        shares = r["w"] * SIZE / float(r["price"])
        out.append(f'| {r["name"]} | {shares / (0.2 * float(r["day_volume"])):.0f} |')
text = "\n".join(out) + "\n"
(ROOT / "outputs" / "results.md").write_text(text)
print(text)
