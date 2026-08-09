# Plastic pyrolysis: mass and energy balance

What actually comes out of a plastic-to-fuel reactor, what it costs to run, and
which plastics must never go into it.

Written to test a claim I made in an abstract. *Development of a Biomimetic
Reactor System for Sustainable Plastic Conversion into Renewable Energy via
Green Catalytic Transmutation Technology* — International Agricultural
Technology Paper Competition, Universitas Brawijaya 2025, Sustainable Bioenergy
& Green Technology category, finalist.

> **On this repository.** The entry was a two-page abstract with no numbers in
> it. This is the balance that should have sat underneath it. The yield figures
> are indicative literature values for comparing feedstocks, not design data
> for a specific reactor.

---

## The exclusions are the engineering

A pitch says "converts plastic waste into fuel". A plant has to answer *which
plastic*, and two answers decide whether it runs for five years or corrodes in
six months.

```
$ pyrolysis polymers

  polymer      oil    gas   char   oil HHV   EROI*  note
  HDPE         80%    17%     3%      44.0  122.22
  LDPE         78%    19%     3%      43.5  117.81
  PP           82%    15%     3%      43.0  122.43
  PS           85%    10%     5%      41.0  121.01
  PET          24%    53%    23%      30.0   25.00  EXCLUDE
  PVC          13%    30%    57%      25.0   11.28  EXCLUDE
```

**PVC** releases hydrogen chloride on decomposition. It corrodes the reactor,
puts organochlorines in the oil, and makes the product unusable as fuel without
dechlorination. A few percent in the feed is enough to matter, and PVC is
ordinary in the mixed stream a community-scale plant actually receives.

**PET** decomposes to terephthalic acid, which sublimes and blocks the
condenser. It yields 24 % oil against a polyolefin's 80 %, and mechanical
recycling has a real market for it.

Note what the table also shows: **PVC's exclusion is not an energy argument.**
Its EROI is above 1. Keeping it out is about chlorine and corrosion, and saying
otherwise invites someone to argue the numbers back at you. There is a test
pinning that distinction.

## Yield per kilogram of polymer is not yield per kilogram at the gate

```
$ pyrolysis mixed

AS RECEIVED, UNSORTED
  Gate mass               1,000.0 kg
  Actual polymer            921.5 kg

  Oil per kg polymer        67.3%
  Oil per kg at gate        62.0%
```

Moisture and contamination are collected, hauled, and heated, and they yield
nothing. The 80 % figure quoted in every pitch is the first number; the second
is the one an operator pays for.

Sorting the PVC and PET out lifts oil yield on polymer from 67 % to over 80 % —
and removes 220 kg of the tonne:

```
$ pyrolysis mixed --sort

  Sorting removed 220.0 kg by hand.
  That labour is not in this model and it is not free.
```

## EROI, and why this one looks too good

```
  Process heat              2,362 MJ
  Auxiliary power             288 MJ
  Oil energy               24,819 MJ
  Gas energy                8,451 MJ

  EROI, bought-in heat       9.37
  EROI, gas recycled        86.18
```

The pyrolysis gas is roughly three and a half times the process heat
requirement, so a plant that burns its own gas buys in almost nothing but
electricity. That is why the recycled figure is enormous.

**And it is the wrong number to quote in a feasibility study.** The boundary
here is reactor gate to reactor gate. Collection, transport, hand sorting, and
any upgrading of the oil sit outside it — and those are what actually close
these plants. Published life-cycle figures with them inside are far lower. Every
run prints that caveat, because a number this flattering will otherwise be
lifted out of context.

### A units error worth recording

The first version subtracted the gas energy from the *entire* input and returned
`inf` for every polyolefin. It looked like a spectacular result. It was a
mistake: gas can offset **heat**, not the electricity running the feeders,
pumps, and condenser. Burning gas does not power a pump without a generator
nobody installs at this scale.

```python
external = auxiliary_mj + max(0.0, heat_required_mj - gas_energy_mj)
```

The comment in `balance.py` says what it did and why, and a test asserts the
result is finite and equals oil energy over auxiliary demand.

## What moves the answer

```
$ pyrolysis sensitivity

  thermal efficiency      EROI bought-in  EROI recycled
  40%                               7.63         111.16
  65%                              11.89         111.16  <- default
  95%                              16.56         111.16
```

Thermal efficiency halves or doubles the bought-in figure and **leaves the
recycled figure untouched** — because once the gas covers the heat with a
surplus, wasting more of it changes nothing that is paid for. That is a real
and slightly counterintuitive result: insulation matters enormously to a plant
buying its heat, and hardly at all to one burning its own gas.

It is also the parameter a paper design never states. A well-insulated
continuous reactor and a drum with a wood fire under it are the same process on
paper.

## Running it

```bash
pip install -e ".[dev]"
pytest
```

```bash
pyrolysis polymers
pyrolysis mixed
pyrolysis mixed --sort
pyrolysis sensitivity
```

24 tests, no dependencies — standard library only.

## Layout

```
src/pyrolysis/
  feedstock.py   polymer properties, exclusions, feed composition and sorting
  balance.py     mass balance, energy balance, EROI both ways
  cli.py         command line
tests/           24 tests
```

## What this does not model

- **Catalysis.** The abstract's whole proposition was a catalyst, and a catalyst
  shifts the product distribution toward lighter fractions and lets the reactor
  run cooler. None of that is here. Modelling it needs experimental yield data
  from the actual catalyst, and inventing that data would be worse than
  admitting the gap.
- **Oil quality.** Pyrolysis oil is not diesel. It is a wide-boiling mixture
  with olefins and, from mixed feed, nitrogen and chlorine. Distillation and
  hydrotreating are real costs and are outside the boundary.
- **Emissions.** No combustion products, no dioxin risk from any chlorine that
  slips through, no particulates. For a process being argued as environmental,
  that is a significant omission and it should be closed before the claim is
  made.
- **Economics.** No capital, no labour, no oil price.

## License

MIT — see [LICENSE](LICENSE).
