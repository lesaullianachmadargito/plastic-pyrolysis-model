import pytest

from pyrolysis.balance import energy_balance, mass_balance, summary
from pyrolysis.feedstock import PROPERTIES, Feed, Polymer

MIXED = {
    Polymer.LDPE: 0.28, Polymer.HDPE: 0.20, Polymer.PP: 0.22,
    Polymer.PS: 0.08, Polymer.PET: 0.16, Polymer.PVC: 0.06,
}


def pure(polymer: Polymer, mass: float = 100.0) -> Feed:
    return Feed({polymer: 1.0}, mass, moisture_pc=0.0, contamination_pc=0.0)


# -- feedstock --------------------------------------------------------------


def test_every_polymer_conserves_mass():
    for properties in PROPERTIES.values():
        total = properties.oil_yield + properties.gas_yield + properties.char_yield
        assert total == pytest.approx(1.0, abs=0.02)


def test_a_yield_table_that_does_not_conserve_mass_is_refused():
    from pyrolysis.feedstock import PolymerProperties

    with pytest.raises(ValueError, match="mass has to be conserved"):
        PolymerProperties("Bogus", 0.9, 0.5, 0.2, 40, 40, 2, 130, 700)


def test_polyolefins_are_acceptable_and_pvc_and_pet_are_not():
    for polymer in (Polymer.HDPE, Polymer.LDPE, Polymer.PP, Polymer.PS):
        assert PROPERTIES[polymer].acceptable
    for polymer in (Polymer.PET, Polymer.PVC):
        assert not PROPERTIES[polymer].acceptable


def test_the_exclusion_reason_names_the_actual_mechanism():
    assert "hydrogen chloride" in PROPERTIES[Polymer.PVC].exclusion_reason
    assert "terephthalic" in PROPERTIES[Polymer.PET].exclusion_reason


def test_composition_must_sum_to_one():
    with pytest.raises(ValueError, match="sum to 1"):
        Feed({Polymer.HDPE: 0.5, Polymer.PP: 0.2}, 100.0)


def test_moisture_and_contamination_reduce_the_polymer_mass():
    feed = Feed({Polymer.HDPE: 1.0}, 1000.0, moisture_pc=10.0, contamination_pc=5.0)
    assert feed.plastic_kg == pytest.approx(1000 * 0.9 * 0.95)


def test_the_excluded_fraction_is_measured():
    feed = Feed(MIXED, 1000.0)
    assert feed.excluded_fraction == pytest.approx(0.22)


def test_exclusions_report_each_offending_polymer():
    reported = {p for p, _, _ in Feed(MIXED, 1000.0).exclusions()}
    assert reported == {Polymer.PET, Polymer.PVC}


def test_sorting_removes_the_unacceptable_polymers_and_the_mass_with_them():
    feed = Feed(MIXED, 1000.0)
    sorted_feed = feed.sorted_feed()

    assert sorted_feed.excluded_fraction == 0.0
    assert sorted_feed.mass_kg == pytest.approx(780.0)
    assert sum(sorted_feed.composition.values()) == pytest.approx(1.0)


def test_sorting_a_stream_with_nothing_usable_raises():
    feed = Feed({Polymer.PVC: 0.6, Polymer.PET: 0.4}, 100.0)
    with pytest.raises(ValueError, match="nothing acceptable"):
        feed.sorted_feed()


# -- mass balance -----------------------------------------------------------


def test_products_account_for_the_polymer_mass():
    balance = mass_balance(pure(Polymer.HDPE))
    assert balance.accounted_kg == pytest.approx(balance.plastic_kg, abs=0.01)


def test_oil_yield_on_feed_is_lower_than_on_polymer():
    """Water and contamination are paid for at the gate and yield nothing."""
    feed = Feed({Polymer.HDPE: 1.0}, 1000.0, moisture_pc=10.0, contamination_pc=5.0)
    balance = mass_balance(feed)
    assert balance.oil_yield_on_feed < balance.oil_yield_on_plastic
    assert balance.oil_yield_on_plastic == pytest.approx(0.80)


def test_pvc_yields_mostly_char():
    balance = mass_balance(pure(Polymer.PVC))
    assert balance.char_kg > balance.oil_kg * 3


# -- energy balance ---------------------------------------------------------


def test_wetter_feed_costs_more_heat():
    dry = energy_balance(Feed({Polymer.HDPE: 1.0}, 1000.0, moisture_pc=0.0))
    wet = energy_balance(Feed({Polymer.HDPE: 1.0}, 1000.0, moisture_pc=20.0))
    assert wet.heat_required_mj > dry.heat_required_mj


def test_poorer_insulation_costs_more_heat():
    good = energy_balance(pure(Polymer.HDPE), thermal_efficiency=0.9)
    poor = energy_balance(pure(Polymer.HDPE), thermal_efficiency=0.4)
    assert poor.heat_required_mj > good.heat_required_mj * 2


def test_thermal_efficiency_must_be_a_fraction():
    with pytest.raises(ValueError):
        energy_balance(pure(Polymer.HDPE), thermal_efficiency=1.4)


def test_gas_recycling_only_offsets_heat_not_electricity():
    """The units error an earlier version made.

    Subtracting the gas from the whole input drove the denominator negative
    and returned infinity for every polyolefin. Gas cannot power a pump.
    """
    energy = energy_balance(pure(Polymer.HDPE))
    assert energy.gas_covers_process_heat

    expected = energy.oil_energy_mj / energy.auxiliary_mj
    assert energy.eroi_with_gas_recycle == pytest.approx(expected)
    assert energy.eroi_with_gas_recycle < float("inf")


def test_recycling_the_gas_improves_eroi():
    energy = energy_balance(pure(Polymer.HDPE))
    assert energy.eroi_with_gas_recycle > energy.eroi_external_heat


def test_polyolefin_gas_covers_the_heat_with_a_surplus():
    energy = energy_balance(pure(Polymer.PP))
    assert energy.gas_covers_process_heat
    assert energy.surplus_gas_mj > 0


def test_polyolefins_beat_pvc_and_pet_on_energy_too():
    ranked = {
        polymer: energy_balance(pure(polymer)).eroi_external_heat
        for polymer in Polymer
    }
    assert min(ranked[p] for p in (Polymer.HDPE, Polymer.PP)) > max(
        ranked[Polymer.PET], ranked[Polymer.PVC]
    )


def test_pvc_is_excluded_for_corrosion_not_for_energy():
    """Worth being precise about: its EROI is not catastrophic.

    The reason to keep PVC out is hydrogen chloride, not a poor energy
    return — and stating the wrong reason invites someone to argue the
    numbers back.
    """
    assert energy_balance(pure(Polymer.PVC)).eroi_external_heat > 1.0
    assert not PROPERTIES[Polymer.PVC].acceptable


def test_char_is_not_counted_as_saleable_energy():
    energy = energy_balance(pure(Polymer.HDPE))
    assert energy.energy_out_mj == pytest.approx(energy.oil_energy_mj)


def test_summary_reports_both_eroi_figures():
    s = summary(Feed(MIXED, 1000.0))
    assert s["eroi_external"] > 0
    assert s["eroi_recycled"] > s["eroi_external"]
    assert s["oil_yield_on_feed"] < s["oil_yield_on_plastic"]


def test_sorting_the_mixed_stream_raises_the_oil_yield():
    unsorted_yield = mass_balance(Feed(MIXED, 1000.0)).oil_yield_on_plastic
    sorted_yield = mass_balance(Feed(MIXED, 1000.0).sorted_feed()).oil_yield_on_plastic
    assert sorted_yield > unsorted_yield
    assert sorted_yield > 0.79
