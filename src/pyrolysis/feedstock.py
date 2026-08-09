"""Which plastics can go into a pyrolysis reactor, and which must not.

The abstract this repository was written to test proposes converting plastic
waste into fuel through a catalytic reactor. It is a real process and it works.
It works on **some** plastics, and the ones it does not work on are not a
detail — they decide whether a plant runs for five years or corrodes in six
months.

Two exclusions do most of the damage in practice:

**PVC.** Thermal decomposition releases hydrogen chloride, which corrodes the
reactor, contaminates the oil with organochlorines, and makes the product
unusable as a fuel without expensive dechlorination. A few percent of PVC in
the feed is enough to matter, and PVC is common in the mixed waste stream a
community-scale plant would actually receive.

**PET.** Decomposes to terephthalic acid, which sublimes and blocks
condensers, and yields little oil. It belongs in mechanical recycling, where it
has a genuine market.

Polyolefins — PE and PP — are the feedstock the process is for. Everything in
this module exists to say so with numbers rather than as a caveat at the end.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Polymer(str, Enum):
    HDPE = "HDPE"    # 2
    LDPE = "LDPE"    # 4
    PP = "PP"        # 5
    PS = "PS"        # 6
    PET = "PET"      # 1
    PVC = "PVC"      # 3


@dataclass(frozen=True)
class PolymerProperties:
    """Indicative yields and energy figures at a typical 450 degC.

    Yields shift with temperature, residence time, and catalyst. These are
    order-of-magnitude figures for comparing feedstocks, not design data for a
    specific reactor.
    """

    name: str
    oil_yield: float          # mass fraction
    gas_yield: float
    char_yield: float
    oil_hhv_mj_kg: float      # higher heating value of the liquid product
    gas_hhv_mj_kg: float
    specific_heat_kj_kgk: float
    melting_point_c: float
    decomposition_enthalpy_kj_kg: float

    # Why a polymer is or is not acceptable. An empty string means acceptable.
    exclusion_reason: str = ""

    def __post_init__(self) -> None:
        total = self.oil_yield + self.gas_yield + self.char_yield
        if abs(total - 1.0) > 0.02:
            raise ValueError(
                f"{self.name}: yields sum to {total:.3f}, not 1 — mass has to "
                f"be conserved even in an indicative table"
            )

    @property
    def acceptable(self) -> bool:
        return not self.exclusion_reason


PROPERTIES: dict[Polymer, PolymerProperties] = {
    Polymer.HDPE: PolymerProperties(
        "HDPE", 0.80, 0.17, 0.03, 44.0, 46.0, 2.30, 130.0, 700.0
    ),
    Polymer.LDPE: PolymerProperties(
        "LDPE", 0.78, 0.19, 0.03, 43.5, 46.0, 2.30, 110.0, 690.0
    ),
    Polymer.PP: PolymerProperties(
        "PP", 0.82, 0.15, 0.03, 43.0, 45.0, 2.10, 165.0, 650.0
    ),
    Polymer.PS: PolymerProperties(
        "PS", 0.85, 0.10, 0.05, 41.0, 43.0, 1.80, 240.0, 800.0
    ),
    Polymer.PET: PolymerProperties(
        "PET", 0.24, 0.53, 0.23, 30.0, 20.0, 1.40, 260.0, 900.0,
        exclusion_reason=(
            "decomposes to terephthalic acid, which sublimes and blocks the "
            "condenser; oil yield is poor and mechanical recycling has a real "
            "market for it"
        ),
    ),
    Polymer.PVC: PolymerProperties(
        "PVC", 0.13, 0.30, 0.57, 25.0, 18.0, 1.05, 180.0, 1000.0,
        exclusion_reason=(
            "releases hydrogen chloride on decomposition — corrodes the reactor, "
            "puts organochlorines in the oil, and makes the product unusable as "
            "fuel without dechlorination"
        ),
    ),
}


@dataclass(frozen=True)
class Feed:
    """A batch of mixed plastic, by mass fraction."""

    composition: dict[Polymer, float]
    mass_kg: float
    moisture_pc: float = 3.0     # mixed waste is never dry
    contamination_pc: float = 5.0  # labels, food residue, grit

    def __post_init__(self) -> None:
        if self.mass_kg <= 0:
            raise ValueError("feed mass must be positive")
        total = sum(self.composition.values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"composition must sum to 1, got {total:.4f}")
        for value in (self.moisture_pc, self.contamination_pc):
            if not 0 <= value < 100:
                raise ValueError("moisture and contamination are percentages")

    @property
    def plastic_kg(self) -> float:
        """Actual polymer, after water and non-plastic contamination."""
        return self.mass_kg * (1 - self.moisture_pc / 100) * (
            1 - self.contamination_pc / 100
        )

    @property
    def excluded_fraction(self) -> float:
        return sum(
            share for polymer, share in self.composition.items()
            if not PROPERTIES[polymer].acceptable
        )

    def exclusions(self) -> list[tuple[Polymer, float, str]]:
        return [
            (polymer, share, PROPERTIES[polymer].exclusion_reason)
            for polymer, share in sorted(self.composition.items(), key=lambda kv: str(kv[0]))
            if share > 0 and not PROPERTIES[polymer].acceptable
        ]

    def sorted_feed(self) -> "Feed":
        """The same batch after the unacceptable polymers are picked out.

        Sorting is not free — it is hand labour, and the sorted mass is
        smaller. Both of those belong in the economics, so the model makes
        you construct the sorted feed explicitly rather than assuming a
        clean stream.
        """
        kept = {
            polymer: share for polymer, share in self.composition.items()
            if PROPERTIES[polymer].acceptable and share > 0
        }
        if not kept:
            raise ValueError("nothing acceptable left after sorting")

        total = sum(kept.values())
        return Feed(
            composition={p: s / total for p, s in kept.items()},
            mass_kg=self.mass_kg * total,
            moisture_pc=self.moisture_pc,
            contamination_pc=self.contamination_pc,
        )
