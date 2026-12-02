"""AI spend lens: one command for the demo, one for real exports.

  Demo:          .venv/bin/python run.py demo [--pseudonymise]
  Real exports:  .venv/bin/python run.py analyse --exports PATH --settings PATH/settings.yaml
                                                 [--out PATH] [--pseudonymise]

Everything runs on this machine. Nothing is sent anywhere.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from spendlens.config import load_settings  # noqa: E402
from spendlens.load import load_all  # noqa: E402
from spendlens.results import Results, build  # noqa: E402


def summary(r: Results) -> str:
    fx = r.fx
    m = r.month.strftime("%B %Y")
    c = r.concentration
    cop = r.copilot_idle
    lines = [
        f"{r.settings.company}{' (fictional demo company, synthetic data)' if r.settings.is_demo else ''}: {r.rows['date'].min():%d %b %Y} to {r.rows['date'].max():%d %b %Y}",
        r.settings.rate_label,
        f"Total AI spend: US${r.total_usd:,.0f} (NZ${r.total_usd * fx:,.0f})",
        f"Recoverable seat spend in {m}: US${r.recoverable_monthly_usd:,.0f} a month "
        f"(NZ${r.recoverable_monthly_usd * fx:,.0f}, NZ${r.recoverable_monthly_usd * fx * 12:,.0f} a year)",
        f"Usage spend needing a value check in {m}: NZ${r.value_check['total_usd'] * fx:,.0f} "
        f"(top people NZ${r.value_check['top_people_usd'] * fx:,.0f}, unowned NZ${r.value_check['unowned_usd'] * fx:,.0f})",
        "",
        "Copilot idle seats by month:",
    ]
    for x in cop.itertuples():
        lines.append(f"  {x.month}: {x.idle_seats} of {x.seats} idle ({x.idle_share:.0%}), "
                     f"US${x.idle_cost_usd:,.0f}")
    lines += ["", f"Top {len(c.top)} share of named token spend: {c.top_share:.0%} "
              f"(of US${c.named_total_usd:,.0f}; shared services US${c.service_total_usd:,.0f} kept separate)"]
    for i, x in enumerate(c.top.itertuples(), start=1):
        lines.append(f"  {i}. {x.team}: US${x.usage_cost_usd:,.0f} ({x.share:.0%})")
    ov = r.overlap
    if len(ov):
        people = ov["person_id"].nunique()
        lines += ["", f"Overlap in {m}: {people} people hold 2+ tools from the same group; "
                  f"{int(ov['is_duplicate'].sum())} duplicate seats cost US${ov.loc[ov['is_duplicate'], 'seat_cost_usd'].sum():,.0f}"]
        lines.append("  Tools held per person: " + ", ".join(
            f"{k}: {v}" for k, v in ov.groupby("person_id")["tool"].count().value_counts().sort_index().items()))
    lines += ["", "Spikes:"]
    for x in r.spikes.itertuples():
        lines.append(f"  {r.team_label(x.source)} ({x.tool}) {x.month}: US${x.previous_usd:,.0f} -> "
                     f"US${x.spend_usd:,.0f} (+{x.increase_pct:.0f}%), owner named: {'no  << FLAG' if x.flagged else 'yes'}")
    lines += ["", "Keep, fix or stop:"]
    for v in r.verdicts:
        lines.append(f"  {v.call:5} {v.tool}: {v.reason}")
    return "\n".join(lines)


def run(exports: Path, settings_path: Path, out: Path, pseudonymise: bool) -> Results:
    from spendlens import board_pdf, dashboard, licence_actions
    from spendlens.pseudonyms import pseudonymise as hide_names

    settings = load_settings(settings_path)
    rows, staff = load_all(settings, exports)
    if pseudonymise:
        rows = hide_names(rows, staff)
    results = build(rows, settings)
    print(summary(results))
    d = dashboard.render(results, out / "dashboard.html", pseudonymise)
    b = board_pdf.render(results, out / "board_summary.pdf", pseudonymise)
    la = licence_actions.render(results, out / "licence_actions.csv")
    print(f"\nWrote {d}\nWrote {b}\nWrote {la}  (names people: for the licence admin only)")
    return results


def main(argv=None):
    p = argparse.ArgumentParser(description="AI spend lens")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="generate the Ashby Garden Supplies demo data and analyse it")
    d.add_argument("--pseudonymise", action="store_true", help="use pseudonyms in licence_actions.csv")
    a = sub.add_parser("analyse", help="analyse real exports")
    a.add_argument("--exports", required=True, type=Path, help="folder holding the exports")
    a.add_argument("--settings", required=True, type=Path, help="settings.yaml for this client")
    a.add_argument("--out", type=Path, default=HERE / "output", help="where to write the outputs")
    a.add_argument("--pseudonymise", action="store_true", help="use pseudonyms in licence_actions.csv")
    args = p.parse_args(argv)

    if args.cmd == "demo":
        from demo.generate import generate
        exports = generate(HERE / "output" / "demo" / "exports")
        run(exports, HERE / "demo" / "config" / "settings.yaml", HERE / "output" / "demo", args.pseudonymise)
    else:
        run(args.exports, args.settings, args.out, args.pseudonymise)


if __name__ == "__main__":
    main()
