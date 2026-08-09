"""Command line.

    python -m pyrolysis mixed          a realistic mixed municipal stream
    python -m pyrolysis mixed --sort   the same stream after hand sorting
    python -m pyrolysis polymers       every polymer, side by side
    python -m pyrolysis sensitivity    what the answer depends on
"""

from __future__ import annotations

import argparse
import sys

from .balance import DEFAULT_THERMAL_EFFICIENCY, energy_balance, mass_balance, summary
from .feedstock import PROPERTIES, Feed, Polymer

# A plausible mixed post-consumer stream reaching a community-scale plant.
MIXED = {
    Polymer.LDPE: 0.28,
    Polymer.HDPE: 0.20,
    Polymer.PP: 0.22,
    Polymer.PS: 0.08,
    Polymer.PET: 0.16,
    Polymer.PVC: 0.06,
}


def report(feed: Feed, label: str, efficiency: float) -> None:
    s = summary(feed, thermal_efficiency=efficiency)

    print(f"{label}")
    print(f"  Gate mass            {s['feed_kg']:>10,.1f} kg")
    print(f"  Actual polymer       {s['plastic_kg']:>10,.1f} kg")
    print()
    print(f"  Oil                  {s['oil_kg']:>10,.1f} kg")
    print(f"  Gas                  {s['gas_kg']:>10,.1f} kg")
    print(f"  Char                 {s['char_kg']:>10,.1f} kg")
    print()
    print(f"  Oil per kg polymer   {s['oil_yield_on_plastic']:>10.1%}")
    print(f"  Oil per kg at gate   {s['oil_yield_on_feed']:>10.1%}")
    print()
    print(f"  Process heat         {s['heat_mj']:>10,.0f} MJ")
    print(f"  Auxiliary power      {s['auxiliary_mj']:>10,.0f} MJ")
    print(f"  Oil energy           {s['oil_energy_mj']:>10,.0f} MJ")
    print(f"  Gas energy           {s['gas_energy_mj']:>10,.0f} MJ")
    print()
    print(f"  EROI, bought-in heat {s['eroi_external']:>10.2f}")
    print(f"  EROI, gas recycled   {s['eroi_recycled']:>10.2f}")

    if not s["gas_covers_heat"]:
        print("\n  ! The pyrolysis gas does not cover the process heat. The")
        print("  ! shortfall has to be bought, and it comes off the EROI.")
    else:
        print("\n  The gas covers the process heat with a large surplus, which")
        print("  is why the recycled EROI is so high — the only bought-in energy")
        print("  left is auxiliary electricity.")

    print("\n  BOUNDARY: reactor gate to reactor gate. Collection, transport,")
    print("  hand sorting and any upgrading of the oil are all outside it, and")
    print("  they are what actually closes these plants. Published life-cycle")
    print("  figures with those inside are far lower than the number above,")
    print("  and they are the ones to quote in a feasibility study.")


def cmd_mixed(args) -> int:
    feed = Feed(MIXED, args.mass, args.moisture, args.contamination)

    print("Mixed post-consumer stream")
    for polymer, share in sorted(feed.composition.items(), key=lambda kv: str(kv[0])):
        print(f"  {polymer.value:<6}{share:>7.0%}")

    exclusions = feed.exclusions()
    if exclusions:
        print(f"\nUnsuitable feedstock: {feed.excluded_fraction:.0%} of the stream")
        for polymer, share, reason in exclusions:
            print(f"  {polymer.value} ({share:.0%}) — {reason}")

    print()
    if args.sort:
        sorted_feed = feed.sorted_feed()
        report(sorted_feed, "AFTER SORTING", args.efficiency)
        print(f"\n  Sorting removed {feed.mass_kg - sorted_feed.mass_kg:,.1f} kg by")
        print("  hand. That labour is not in this model and it is not free.")
    else:
        report(feed, "AS RECEIVED, UNSORTED", args.efficiency)
        print("\n  This is what happens if the stream goes in as it arrives.")
        print("  Run again with --sort to see the case the pitch assumes.")
    return 0


def cmd_polymers(args) -> int:
    print(f"  {'polymer':<9}{'oil':>7}{'gas':>7}{'char':>7}{'oil HHV':>10}"
          f"{'EROI*':>8}  note")
    print(f"  {'':<9}{'':>7}{'':>7}{'':>7}{'MJ/kg':>10}{'':>8}")

    for polymer in Polymer:
        properties = PROPERTIES[polymer]
        feed = Feed({polymer: 1.0}, 100.0, moisture_pc=0.0, contamination_pc=0.0)
        energy = energy_balance(feed, thermal_efficiency=args.efficiency)

        note = "" if properties.acceptable else "EXCLUDE"
        print(f"  {properties.name:<9}{properties.oil_yield:>7.0%}"
              f"{properties.gas_yield:>7.0%}{properties.char_yield:>7.0%}"
              f"{properties.oil_hhv_mj_kg:>10.1f}"
              f"{energy.eroi_with_gas_recycle:>8.2f}  {note}")

    print("\n  * EROI with the pyrolysis gas burned for process heat, dry feed.")
    print("\n  Polyolefins are what the process is for. PET and PVC are not")
    print("  marginal cases — PVC corrodes the reactor and chlorinates the oil,")
    print("  PET blocks the condenser and yields little.")
    return 0


def cmd_sensitivity(args) -> int:
    feed = Feed(MIXED, args.mass, args.moisture, args.contamination).sorted_feed()

    print("Sorted polyolefin feed. What moves the answer?")
    print(f"\n  {'thermal efficiency':<22}{'EROI bought-in':>16}{'EROI recycled':>15}")
    for efficiency in (0.40, 0.55, 0.65, 0.80, 0.95):
        energy = energy_balance(feed, thermal_efficiency=efficiency)
        marker = "  <- default" if abs(efficiency - DEFAULT_THERMAL_EFFICIENCY) < 1e-9 else ""
        print(f"  {efficiency:<22.0%}{energy.eroi_external_heat:>16.2f}"
              f"{energy.eroi_with_gas_recycle:>15.2f}{marker}")

    print(f"\n  {'moisture at gate %':<22}{'EROI bought-in':>16}{'EROI recycled':>15}")
    for moisture in (0.0, 3.0, 10.0, 20.0):
        wet = Feed(feed.composition, feed.mass_kg, moisture, feed.contamination_pc)
        energy = energy_balance(wet, thermal_efficiency=args.efficiency)
        print(f"  {moisture:<22.0f}{energy.eroi_external_heat:>16.2f}"
              f"{energy.eroi_with_gas_recycle:>15.2f}")

    print("\n  Thermal efficiency dominates, and it is the parameter a paper")
    print("  design never states. A well-insulated continuous reactor and a")
    print("  drum with a wood fire under it are the same process on paper.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="pyrolysis", description=__doc__)
    ap.add_argument("--mass", type=float, default=1000.0, help="kg at the gate")
    ap.add_argument("--moisture", type=float, default=3.0, help="%%")
    ap.add_argument("--contamination", type=float, default=5.0, help="%%")
    ap.add_argument("--efficiency", type=float, default=DEFAULT_THERMAL_EFFICIENCY)

    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("mixed", help="a realistic mixed stream")
    p.add_argument("--sort", action="store_true", help="remove PVC and PET first")
    p.set_defaults(func=cmd_mixed)

    sub.add_parser("polymers", help="every polymer side by side").set_defaults(
        func=cmd_polymers
    )
    sub.add_parser("sensitivity", help="what the answer depends on").set_defaults(
        func=cmd_sensitivity
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
