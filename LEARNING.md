# Learning with dasymetric-mapping

These are the questions and exercises I use when teaching with this repo. They are meant for students, but anyone who needs population, energy or other totals at a finer scale than they are published is welcome to use them. Each question points to the code where the idea lives. The answer sketches are short and deliberately incomplete: try first, then open them. If you find a better answer or a mistake, please open an issue or a pull request.

**Before you start:** `pip install -e ".[gis]"`, then run `python examples/new_haven_population.py`. It uses real data shipped in the repo: twelve Connecticut towns, 2020 Census and Microsoft building footprints, and takes about 20 seconds. `python examples/energy_consumption.py` covers the energy example. The synthetic `examples/demo.py` is useful for quick experiments.

**Levels:** ● foundations · ●● working with the code · ●●● open-ended

---

## 1. Concepts

### 1.1 ● What is dasymetric mapping, and why is it needed?

*Look at:* `areal_weighting()`, `binary_dasymetric()` and `redistribute()` in [`src/dasymap/dasymetric.py`](src/dasymap/dasymetric.py).

<details><summary>Answer sketch</summary>

- **The problem.** Census counts, energy sales and many other statistics are published for administrative units (tracts, towns, ZIP codes) whose boundaries have nothing to do with where people actually are. Inside a tract, people live in the houses, not in the marsh, park or industrial land.
- **Dasymetric mapping** redistributes each unit's total to finer cells in proportion to an ancillary layer that indicates where the quantity really is: built-up area, building footprints, night lights, land use.
- **Mass preservation (pycnophylactic in total).** The cells of each unit sum exactly to the unit's official count. Every method in this repo does this, and the tests check it.
- **The ladder of methods:**
  1. *Areal weighting:* spread evenly. The baseline.
  2. *Binary:* people only in built-up cells.
  3. *Weighted:* by footprint area or another intensity.
  4. *Statistical:* a model learns density from covariates, for example the random-forest method of Stevens et al. (2015) used by WorldPop.
- **Why it matters.** Exposure (who is in a flood zone), catchments (who is within walking distance of a clinic) and rates (crime, disease) all depend on *where* people are within units.
</details>

### 1.2 ● How do you measure the accuracy of a dasymetric map?

*Look at:* `allocation_accuracy()`, and `compare_by()` in [`datasets.py`](src/dasymap/datasets.py).

<details><summary>Answer sketch</summary>

- **The trick.** Give the method coarse units only (tracts), then aggregate its result to *finer official units it never saw* (block groups, blocks) and compare with their real counts.
- **Allocation accuracy** = 1 − ½ Σ|estimate − truth| / Σ truth, the share of people placed in the correct zone. Also report the median percentage error per zone, because large, thinly populated zones dominate percentage errors.
- **Caveat.** US 2020 block counts carry differential-privacy noise, so block-level accuracy is a *lower bound*. Block groups are the fairer check.
</details>

---

## 2. The New Haven results

### 2.1 ●● Simple beats complex when units are few

With 105 tract totals, the random forest and the simple house-footprint weight do about equally well (about 80% of residents in the correct block). With only 12 town totals, the forest falls behind: 67.5% against 77.9%.

1. Rerun the example and confirm these numbers.
2. Explain why: what does the forest train on, and how many examples does it have?
3. What rule of thumb would you give a colleague?

<details><summary>Answer sketch</summary>

The random forest is trained at *unit* level: one row per tract or town, with the unit's mean covariates and its log density. Twelve towns give twelve training examples, which is far too few to learn a density model, so a fixed, sensible weight is safer. With more units, or with finer reference data to train on, models can win. Always validate instead of assuming that the more complex method is better.
</details>

### 2.2 ●● The flood-zone count

Areal weighting puts about 66,000 residents in the FEMA flood zone. The footprint-based grid puts about 38,000, against about 39,000 from the block reference. Where do the extra 27,000 "people" come from? Who would be misled by the areal-weighting number, and what decision might they get wrong (shelters, buyouts, insurance outreach)?

### 2.3 ●●● What footprints cannot see

In New Haven the footprint grid still overcounts residents near the harbour. The README traces this to large commercial and industrial buildings that look like housing. Propose a fix using an open land-use or address layer, implement it as an extra weight or mask, and measure the change in block-group accuracy.

---

## 3. Beyond population

### 3.1 ● Why use an additive intensity model for energy instead of the random forest?

*Look at:* `intensity_dasymetric()`.

<details><summary>Answer sketch</summary>

- **Energy use is extensive and additive:** homes use roughly kWh per household, and commercial buildings roughly kWh per m² of floor.
- **The intensity model.** A non-negative least-squares fit of town totals on the town sums of each layer gives *interpretable* coefficients: about 3,900 kWh per resident and about 177 kWh per m² of large-building footprint in the example.
- **Its advantages:**
  - It extrapolates linearly. Trees saturate, so they cannot predict a downtown cell denser than any town average.
  - Its coefficients can be checked against published intensities (EIA tables).
- **Chaining.** Map population first, then use the population grid as one of the energy layers.
- **Honesty about the test.** The electricity "truth" in the example is simulated from the same kinds of layers, so the 94% is an upper bound.
</details>

### 3.2 ●● Degree of Urbanisation

*Look at:* `degree_of_urbanisation()` in [`dynamics.py`](src/dasymap/dynamics.py).

The function implements the grid stage of the UN-endorsed method:

- **Urban centres:** at least 1,500 people per km² in clusters of at least 50,000, using 4-connectivity (cells sharing an edge).
- **Urban clusters:** at least 300 people per km² in clusters of at least 5,000, using 8-connectivity (diagonals count too).

Questions:

1. Why do the two levels use different connectivity?
2. In New Haven, the share of people in urban centres barely changes between methods (39-40%). Why are classes from 1 km cells more robust than counts for small areas?

---

## 4. Going further

- ●●● **Your own town.** Use `load_new_haven()` as a template for another county: TIGER/Line blocks, Microsoft footprints, a flood or heat layer. Report accuracy at block-group level before using the map.
- ●●● **Time of day.** Residents are where they sleep. For daytime population, combine LODES workplace counts with the residential grid. The sibling repo [ambient-population-citations](https://github.com/mvittorio-dev/ambient-population-citations) estimates visitors from traffic stops.
- ●●● **Equity.** Flood-exposure studies often break results down by income or race (Maantay & Maroko, 2009). How would you add that breakdown responsibly, and what are the statistical pitfalls of disaggregating demographic shares as well as counts?

## Further reading

The references in the [README](README.md#references): Mennis (2003) on dasymetric surfaces, Stevens et al. (2015) on the random-forest method, Maantay & Maroko (2009), Wing et al. (2018) and Smith et al. (2019) on flood exposure, the 2021 Degree of Urbanisation manual, and the EIA tables for energy intensities.
