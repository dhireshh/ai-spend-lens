"""Generate synthetic exports for Ashby Garden Supplies, a fictional online garden supplies business.

Seeded, so every run writes the same files. Everything here is made up: people, keys, prices.
Files are written in the same shapes the real readers expect, so the demo also exercises them.

Run:  .venv/bin/python demo/generate.py [output folder]
"""

from __future__ import annotations

import csv
import json
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

SEED = 20260601
START, END = date(2026, 6, 1), date(2026, 11, 30)
DOMAIN = "ashbygarden.example"   # .example is reserved, so no real addresses

TEAMS = [("Customer service", 70), ("Warehouse and dispatch", 60), ("Marketing", 30),
         ("Finance and HR", 28), ("Website and app", 12)]

FIRST = ["Aroha", "Ben", "Callum", "Dana", "Eli", "Fern", "Georgia", "Hemi", "Isla", "Jack", "Kiri",
         "Liam", "Mere", "Noah", "Olive", "Paora", "Quinn", "Ruby", "Sam", "Tama", "Una", "Vince",
         "Wiremu", "Xavier", "Yasmin", "Zoe", "Anika", "Blair", "Cody", "Daisy", "Ethan", "Freya",
         "Grace", "Harper", "Ivy", "Jonah", "Kahu", "Lily", "Manaia", "Nina", "Oscar", "Pippa",
         "Rawiri", "Sienna", "Toby", "Violet", "Willow", "Ari", "Brooke", "Cleo"]
LAST = ["Ashdown", "Birchfield", "Carrow", "Dunmore", "Eastgate", "Fairleigh", "Glenholm", "Harrowby",
        "Inchbrook", "Kettering", "Larchmont", "Marlow", "Northcote", "Oakhurst", "Pennick", "Quarry",
        "Rimuview", "Stonebridge", "Tawaroa", "Underhill", "Vale", "Whitlock", "Yarrow", "Kowhaiwood",
        "Thornbury", "Mossgiel", "Fernleigh", "Brackenridge", "Totara", "Wildwood"]

SEAT_PRICES = {  # illustrative list prices in USD per seat per month, not quotes
    "Microsoft 365 Copilot": 30, "GitHub Copilot": 19, "Cursor": 40, "Kiro": 20, "Codex": 30, "Rovo": 20,
}

COPILOT_SEATS = {"Customer service": 40, "Warehouse and dispatch": 10, "Marketing": 30,
                 "Finance and HR": 28, "Website and app": 12}  # 120 seats


def days(start=START, end=END):
    d = start
    while d <= end:
        yield d
        d += timedelta(days=1)


def month_starts():
    m = START.replace(day=1)
    while m <= END:
        yield m
        m = (m.replace(day=28) + timedelta(days=4)).replace(day=1)


def month_days(m: date) -> list[date]:
    return [d for d in days() if d.year == m.year and d.month == m.month]


def workdays(m: date) -> list[date]:
    return [d for d in month_days(m) if d.weekday() < 5]


def make_staff(rng: random.Random) -> list[dict]:
    names = [(f, l) for f in FIRST for l in LAST]
    rng.shuffle(names)
    staff, i = [], 0
    for team, n in TEAMS:
        for _ in range(n):
            f, l = names[i]
            i += 1
            staff.append({"name": f"{f} {l}", "email": f"{f}.{l}@{DOMAIN}".lower(), "team": team})
    return staff


def write_csv(path: Path, header: list[str], rows: list[list]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def write_json(path: Path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=1))


# ---------------- Microsoft 365 Copilot ----------------

def copilot(rng, staff, out: Path):
    by_team = {}
    for s in staff:
        by_team.setdefault(s["team"], []).append(s)
    holders = []
    for team, n in COPILOT_SEATS.items():
        holders += by_team[team][:n]
    # 48 of 120 (40%) barely use it: mostly customer service and warehouse seats.
    barely = set(s["email"] for s in by_team["Customer service"][:26] + by_team["Warehouse and dispatch"][:9]
                 + by_team["Marketing"][:5] + by_team["Finance and HR"][:8])
    assert len(holders) == 120 and len(barely) == 48

    licence_rows = []
    for s in staff:
        lic = ["Microsoft 365 Business Standard"]
        if s in holders:
            lic.append("Microsoft 365 Copilot")
        licence_rows.append([s["name"], s["email"], "; ".join(lic)])
    write_csv(out / "m365" / "licences.csv", ["Display name", "User principal name", "Licenses"], licence_rows)

    active = {}  # email -> set of active dates
    for s in holders:
        got = set()
        for m in month_starts():
            wd = workdays(m)
            if s["email"] in barely:
                # 0 to 3 days, placed mid-month so weekly export rounding cannot push them over the line.
                mid = [d for d in wd if 8 <= d.day <= 24]
                n = rng.choice([0, 0, 1, 1, 2, 3])
                if rng.random() < 0.04:   # the odd month where a light user picks it up
                    n = rng.randint(5, 7)
                got |= set(rng.sample(mid, n))
            else:
                n = rng.randint(7, 19)
                if rng.random() < 0.04:   # leave, a busy month on the floor
                    n = rng.randint(0, 3)
                got |= set(rng.sample(wd, n))
        active[s["email"]] = got

    # Copilot Dashboard "Export by week": one row per person per week (weeks start Monday).
    rows = []
    week = START - timedelta(days=START.weekday())
    while week <= END:
        for s in holders:
            n = sum(1 for i in range(7) if week + timedelta(days=i) in active[s["email"]])
            rows.append([s["email"], week.isoformat(), s["team"], n, n * rng.randint(2, 9)])
        week += timedelta(days=7)
    write_csv(out / "m365" / "copilot_dashboard_by_week.csv",
              ["PersonId", "MetricDate", "Organization", "Total Copilot active days",
               "Total Copilot actions taken"], rows)


# ---------------- API: Anthropic and OpenAI ----------------

ANTHROPIC_PRICE = {"claude-sonnet-4-5": (3.0, 15.0)}   # USD per million tokens, demo only
OPENAI_PRICE = {"gpt-5-mini": (0.25, 2.0)}


def split_monthly(rng, monthly_usd: float, m: date, weekdays_only=True) -> dict[date, float]:
    ds = workdays(m) if weekdays_only else month_days(m)
    weights = [rng.uniform(0.6, 1.4) for _ in ds]
    tot = sum(weights)
    return {d: monthly_usd * w / tot for d, w in zip(ds, weights)}


def tokens_for(cost: float, price_in: float, price_out: float, out_ratio: float):
    # cost = tin*pin/1e6 + tout*pout/1e6, with tout = out_ratio * tin
    tin = cost * 1e6 / (price_in + price_out * out_ratio)
    return int(tin), int(tin * out_ratio)


def api_data(rng, staff):
    """Return monthly budgets per API key, and the key list for settings."""
    by_team = {}
    for s in staff:
        by_team.setdefault(s["team"], []).append(s)
    fin, mkt, cs, web = by_team["Finance and HR"], by_team["Marketing"], by_team["Customer service"], by_team["Website and app"]
    keys = [
        # vendor, key id, name, person or None, team, owner, monthly USD by month index
        ("anthropic", "apikey_01AGS7Q9FIN", "Finance forecasting script", fin[0], None, None,
         [1180, 1240, 1310, 1270, 1350, 1400]),
        ("anthropic", "apikey_01AGS3M2MKT", "Product description writer", mkt[0], None, None,
         [980, 1050, 1120, 1080, 1160, 1190]),
        ("anthropic", "apikey_01AGS5K8INV", "Invoice matching script", fin[1], None, None, [225, 212, 238, 250, 230, 245]),
        ("anthropic", "apikey_01AGS6H4SEO", "SEO page checker", mkt[1], None, None, [175, 188, 170, 200, 192, 185]),
        ("anthropic", "apikey_01AGS2P7APP", "App review summariser", web[5], None, None, [138, 150, 130, 145, 152, 142]),
        ("openai", "key_AGSchatbotProd01", "Customer service chatbot", None, "Customer service", None,
         [1500, 1560, 1620, 1580, 5200, 1840]),
        ("openai", "key_AGSrostering02", "Roster planner", cs[0], None, None, [180, 192, 174, 198, 186, 195]),
        ("openai", "key_AGSemailtriage3", "Email triage helper", cs[1], None, None, [144, 156, 150, 141, 165, 153]),
    ]
    return keys


def anthropic_files(rng, keys, out: Path):
    model = "claude-sonnet-4-5"
    pin, pout = ANTHROPIC_PRICE[model]
    ws = {"apikey_01AGS2P7APP": "wrkspc_01AGSwebsite"}
    for mi, m in enumerate(month_starts()):
        usage_buckets, cost_buckets = {}, {}
        for d in month_days(m):
            usage_buckets[d], cost_buckets[d] = [], {}
        for vendor, kid, name, person, team, owner, budget in keys:
            if vendor != "anthropic":
                continue
            wid = ws.get(kid, "wrkspc_01AGSstaff")
            for d, usd in split_monthly(rng, budget[mi], m).items():
                # Split input into uncached, cache read and cache write; output is a share of input.
                cost_in, cost_out = usd * 0.55, usd * 0.45
                total_in = int(cost_in * 1e6 / pin)
                out_toks = int(cost_out * 1e6 / pout)
                cache_read = int(total_in * 0.3)
                cache_5m = int(total_in * 0.05)
                uncached = total_in - cache_read - cache_5m
                usage_buckets[d].append({
                    "api_key_id": kid, "workspace_id": wid, "model": model, "account_id": None,
                    "service_tier": None, "context_window": None, "inference_geo": None, "speed": None,
                    "service_account_id": None,
                    "uncached_input_tokens": uncached, "cache_read_input_tokens": cache_read,
                    "cache_creation": {"ephemeral_5m_input_tokens": cache_5m, "ephemeral_1h_input_tokens": 0},
                    "output_tokens": out_toks, "server_tool_use": {"web_search_requests": 0},
                })
                # Demo price: cache read at 10% and cache write at 125% of the input price.
                lines = {"uncached_input_tokens": uncached * pin, "cache_read_input_tokens": cache_read * pin * 0.1,
                         "cache_creation.ephemeral_5m_input_tokens": cache_5m * pin * 1.25,
                         "output_tokens": out_toks * pout}
                for tt, micro in lines.items():
                    k = (wid, tt)
                    cost_buckets[d][k] = cost_buckets[d].get(k, 0.0) + micro / 1e6
        tag = m.strftime("%Y-%m")

        def bucket(d):
            s = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
            return s.strftime("%Y-%m-%dT%H:%M:%SZ"), (s + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

        write_json(out / "anthropic" / f"usage_report_{tag}.json", {
            "data": [{"starting_at": bucket(d)[0], "ending_at": bucket(d)[1], "results": r}
                     for d, r in usage_buckets.items()], "has_more": False, "next_page": None})
        write_json(out / "anthropic" / f"cost_report_{tag}.json", {
            "data": [{"starting_at": bucket(d)[0], "ending_at": bucket(d)[1], "results": [
                {"amount": f"{usd * 100:.5f}", "currency": "USD", "cost_type": "tokens",
                 "description": f"Claude Sonnet 4.5 Usage - {tt}", "model": model, "service_tier": "standard",
                 "token_type": tt, "workspace_id": wid, "context_window": "0-200k", "inference_geo": None,
                 "speed": None}
                for (wid, tt), usd in c.items()]} for d, c in cost_buckets.items()],
            "has_more": False, "next_page": None})


def openai_files(rng, keys, out: Path):
    model = "gpt-5-mini"
    pin, pout = OPENAI_PRICE[model]
    for mi, m in enumerate(month_starts()):
        usage, costs = [], []
        daily = {}
        for vendor, kid, name, person, team, owner, budget in keys:
            if vendor != "openai":
                continue
            chatbot = person is None
            for d, usd in split_monthly(rng, budget[mi], m, weekdays_only=not chatbot).items():
                daily.setdefault(d, []).append((kid, usd))
        for d in month_days(m):
            st = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
            ur, cr = [], []
            for kid, usd in daily.get(d, []):
                tin, tout = tokens_for(usd, pin, pout, 0.25)
                ur.append({"object": "organization.usage.completions.result", "input_tokens": tin,
                           "output_tokens": tout, "input_cached_tokens": int(tin * 0.2),
                           "num_model_requests": max(1, tin // 1800), "project_id": "proj_AGSmain",
                           "user_id": None, "api_key_id": kid, "model": model, "batch": False})
                cr.append({"object": "organization.costs.result",
                           "amount": {"value": round(usd, 6), "currency": "usd"},
                           "line_item": None, "project_id": "proj_AGSmain", "api_key_id": kid})
            usage.append({"object": "bucket", "start_time": st, "end_time": st + 86400, "results": ur})
            costs.append({"object": "bucket", "start_time": st, "end_time": st + 86400, "results": cr})
        tag = m.strftime("%Y-%m")
        write_json(out / "openai" / f"usage_completions_{tag}.json",
                   {"object": "page", "data": usage, "has_more": False, "next_page": None})
        write_json(out / "openai" / f"costs_{tag}.json",
                   {"object": "page", "data": costs, "has_more": False, "next_page": None})


# ---------------- Website team tools (generic CSV) ----------------

def website_tools(rng, staff, out: Path):
    web = [s for s in staff if s["team"] == "Website and app"]
    # Main coding tool per person: Cursor for ten, Codex for the two heavy users. Nobody relies on
    # GitHub Copilot or Kiro most, but everyone still holds a seat.
    heavy_codex = {web[0]["email"], web[1]["email"]}
    heavy_cursor = {web[2]["email"]}
    main = {}
    for i, s in enumerate(web):
        main[s["email"]] = "Codex" if s["email"] in heavy_codex else "Cursor"

    def active_days_for(email, tool, m):
        wd = workdays(m)
        if main[email] == tool:
            n = rng.randint(15, 20)
        elif tool == "Kiro":
            n = rng.choice([0, 0, 1, 2, 3, 5])
        elif tool == "Rovo":
            n = rng.randint(5, 12)
        else:
            n = rng.randint(1, 6)
        return set(rng.sample(wd, n))

    gh, cur, kiro, codex, rovo = [], [], [], [], []
    for m in month_starts():
        for s in web:
            e = s["email"]
            a = {t: active_days_for(e, t, m) for t in ("GitHub Copilot", "Cursor", "Kiro", "Codex", "Rovo")}
            for d in month_days(m):
                on = d in a["GitHub Copilot"]
                gh.append([d.isoformat(), e, "true" if on else "false", rng.randint(20, 140) if on else 0])
                on = d in a["Cursor"]
                if on:
                    if e in heavy_cursor:
                        usd = rng.uniform(55, 75)
                    elif main[e] == "Cursor":
                        usd = rng.uniform(6, 12)
                    else:
                        usd = rng.uniform(0.5, 3.0)
                    tin = int(usd * 1e6 / 4.5)
                    cur.append([d.strftime("%d/%m/%Y"), e, "Yes", tin, tin // 5, f"{usd:.2f}"])
                else:
                    cur.append([d.strftime("%d/%m/%Y"), e, "No", 0, 0, "0.00"])
                on = d in a["Kiro"]
                kiro.append([d.isoformat(), e, rng.randint(5, 60) if on else 0])
                if d in a["Codex"]:
                    usd = rng.uniform(70, 95) if e in heavy_codex else rng.uniform(0.8, 4.0)
                    tin = int(usd * 1e6 / 3.0)
                    codex.append([d.isoformat(), e, tin, tin // 4, f"{usd * 100:.0f}"])
                rovo.append([d.isoformat(), e, rng.randint(1, 15) if d in a["Rovo"] else 0])
    g = out / "generic"
    write_csv(g / "github_copilot_activity.csv", ["day", "user_email", "is_active", "suggestions_accepted"], gh)
    write_csv(g / "cursor_usage.csv", ["Date", "Email", "Is Active", "Input Tokens", "Output Tokens",
                                       "Usage Cost (USD)"], cur)
    write_csv(g / "kiro_usage.csv", ["date", "user", "credits_used"], kiro)
    write_csv(g / "codex_usage.csv", ["date", "email", "input_tokens", "output_tokens", "cost_cents"], codex)
    write_csv(g / "rovo_activity.csv", ["Date", "User email", "Actions"], rovo)
    # Codex only lists days with use; make sure every seat holder appears at least once.
    seen = {r[1] for r in codex}
    assert seen == {s["email"] for s in web}, "every website team member should appear in the Codex export"


def generate(out: Path) -> Path:
    rng = random.Random(SEED)
    out.mkdir(parents=True, exist_ok=True)
    staff = make_staff(rng)
    write_csv(out / "staff.csv", ["name", "email", "team"], [[s["name"], s["email"], s["team"]] for s in staff])
    write_csv(out / "seat_prices.csv", ["tool", "monthly_price_usd"], [[t, p] for t, p in SEAT_PRICES.items()])
    copilot(rng, staff, out)
    keys = api_data(rng, staff)
    anthropic_files(rng, keys, out)
    openai_files(rng, keys, out)
    website_tools(rng, staff, out)
    # The API key list the demo settings need (person emails depend on the generated staff).
    key_list = [{"vendor": v, "key_id": k, "name": n,
                 **({"person": p["email"]} if p else {"service": True, "team": t, "owner": o})}
                for v, k, n, p, t, o, _ in keys]
    write_json(out / "api_keys.json", key_list)
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "output" / "demo" / "exports"
    print(f"Demo exports written to {generate(target)}")
