"""Mass and energy balance, and the number the pitch never contains.

Plastic pyrolysis pitches quote oil yield: "80 % of the plastic becomes fuel".
That is true and it is not the question. The question is how much energy the
process consumes to get there, because heating polymer from ambient to 450 degC
and cracking it is not cheap, and the heat has to come from somewhere.

The ratio that answers it is **EROI** — energy returned on energy invested.
Above 1 the process is a net energy producer. Below 1 it is a way of converting
one fuel into a more convenient fuel at a loss, which can still be worth doing
for waste-management reasons but is not what "renewable energy" means.

The honest complication: most of the process heat can come from burning the
pyrolysis gas the reaction produces anyway. Whether that closes the gap is the
whole question, and `EnergyBalance` reports it both ways — with and without gas
recycling — instead of picking the flattering one.
"""

from __future__ import annotations

from dataclasses import dataclass

from .feedstock import PROPERTIES, Feed

AMBIENT_C = 30.0
REACTOR_C = 450.0

WATER_SPECIFIC_HEAT = 4.18      # kJ/kg K
WATER_LATENT_HEAT = 2257.0      # kJ/kg

# Real reactors lose heat. A small batch unit with modest insulation loses a
# lot of it, and ignoring this is the single largest way a paper energy
# balance flatters a plant that has not been built.
DEFAULT_THERMAL_EFFICIENCY = 0.65

# Electricity for feeding, condensing, and pumping, per kg of feed.
AUXILIARY_KWH_PER_KG = 0.08
KWH_TO_MJ = 3.6


@dataclass(frozen=True)
class MassBalance:
    feed_kg: float
    plastic_kg: float
    oil_kg: float
    gas_kg: float
    char_kg: float

    @property
    def accounted_kg(self) -> float:
        return self.oil_kg + self.gas_kg + self.char_kg

    @property
    def oil_yield_on_feed(self) -> float:
        """Oil per kilogram delivered to the gate, not per kilogram of polymer.

        The difference is water, contamination, and anything sorted out — and
        it is what a plant operator actually pays to collect and handle.
        """
        return self.oil_kg / self.feed_kg if self.feed_kg else 0.0

    @property
    def oil_yield_on_plastic(self) -> float:
        return self.oil_kg / self.plastic_kg if self.plastic_kg else 0.0


@dataclass(frozen=True)
class EnergyBalance:
    heat_required_mj: float
    auxiliary_mj: float
    oil_energy_mj: float
    gas_energy_mj: float

    @property
    def energy_in_mj(self) -> float:
        return self.heat_required_mj + self.auxiliary_mj

    @property
    def energy_out_mj(self) -> float:
        """Saleable product only. Char is counted separately — it is a solid
        of variable quality and is often landfilled rather than sold."""
        return self.oil_energy_mj

    @property
    def eroi_external_heat(self) -> float:
        """If the process heat is bought in, and the gas is flared."""
        return self.energy_out_mj / self.energy_in_mj if self.energy_in_mj else 0.0

    @property
    def eroi_with_gas_recycle(self) -> float:
        """If the pyrolysis gas is burned to supply the process heat.

        The gas can offset **heat only**. Auxiliary demand is electricity —
        feeders, pumps, the condenser — and burning gas does not supply it
        without a generator nobody at this scale installs. An earlier version
        subtracted the gas from the whole input, which drove the denominator
        negative and returned infinity for every polyolefin. That was not a
        spectacular result; it was a units error.
        """
        external = self.auxiliary_mj + max(
            0.0, self.heat_required_mj - self.gas_energy_mj
        )
        if external <= 0:
            return float("inf")
        return self.energy_out_mj / external

    @property
    def gas_covers_process_heat(self) -> bool:
        return self.gas_energy_mj >= self.heat_required_mj

    @property
    def surplus_gas_mj(self) -> float:
        """Gas left over after the reactor has taken its heat.

        For polyolefins this is large, and it is genuinely useful — but it is
        a low-value gaseous fuel that has to be burned on site as it is made.
        Counting it as product would flatter the plant considerably.
        """
        return max(0.0, self.gas_energy_mj - self.heat_required_mj)


def mass_balance(feed: Feed) -> MassBalance:
    plastic = feed.plastic_kg
    oil = gas = char = 0.0

    for polymer, share in feed.composition.items():
        properties = PROPERTIES[polymer]
        mass = plastic * share
        oil += mass * properties.oil_yield
        gas += mass * properties.gas_yield
        char += mass * properties.char_yield

    return MassBalance(feed.mass_kg, plastic, oil, gas, char)


def energy_balance(
    feed: Feed,
    *,
    thermal_efficiency: float = DEFAULT_THERMAL_EFFICIENCY,
    reactor_c: float = REACTOR_C,
) -> EnergyBalance:
    if not 0 < thermal_efficiency <= 1:
        raise ValueError("thermal efficiency must be in (0, 1]")

    plastic = feed.plastic_kg
    heat_kj = 0.0

    # Drying the moisture that came in with the waste. Small per kilogram,
    # and it is paid on the whole gate mass rather than on the polymer.
    water_kg = feed.mass_kg * feed.moisture_pc / 100
    heat_kj += water_kg * (
        WATER_SPECIFIC_HEAT * (100 - AMBIENT_C) + WATER_LATENT_HEAT
    )

    for polymer, share in feed.composition.items():
        properties = PROPERTIES[polymer]
        mass = plastic * share
        heat_kj += mass * properties.specific_heat_kj_kgk * (reactor_c - AMBIENT_C)
        heat_kj += mass * properties.decomposition_enthalpy_kj_kg

    heat_mj = heat_kj / 1000.0 / thermal_efficiency
    auxiliary_mj = feed.mass_kg * AUXILIARY_KWH_PER_KG * KWH_TO_MJ

    balance = mass_balance(feed)
    oil_energy = sum(
        balance.oil_kg
        * share
        * PROPERTIES[polymer].oil_hhv_mj_kg
        for polymer, share in feed.composition.items()
    )
    gas_energy = sum(
        balance.gas_kg
        * share
        * PROPERTIES[polymer].gas_hhv_mj_kg
        for polymer, share in feed.composition.items()
    )

    return EnergyBalance(heat_mj, auxiliary_mj, oil_energy, gas_energy)


def summary(feed: Feed, **kwargs) -> dict[str, float | bool]:
    mass = mass_balance(feed)
    energy = energy_balance(feed, **kwargs)

    return {
        "feed_kg": mass.feed_kg,
        "plastic_kg": mass.plastic_kg,
        "oil_kg": mass.oil_kg,
        "gas_kg": mass.gas_kg,
        "char_kg": mass.char_kg,
        "oil_yield_on_feed": mass.oil_yield_on_feed,
        "oil_yield_on_plastic": mass.oil_yield_on_plastic,
        "heat_mj": energy.heat_required_mj,
        "auxiliary_mj": energy.auxiliary_mj,
        "oil_energy_mj": energy.oil_energy_mj,
        "gas_energy_mj": energy.gas_energy_mj,
        "eroi_external": energy.eroi_external_heat,
        "eroi_recycled": energy.eroi_with_gas_recycle,
        "gas_covers_heat": energy.gas_covers_process_heat,
    }
