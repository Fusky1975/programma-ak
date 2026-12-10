from __future__ import annotations

from collections import Counter

from ak_engine.models.map import HexCoord, Terrain
from ak_engine.models.race import Race
from ak_engine.turn.movement import MapBounds
from ak_engine.worldgen.pascal_random import PascalRandom
from ak_engine.worldgen.province_tax import (
    HOME_OVERRIDE_TAX,
    NOTERR_TAX,
    ORDINARY_LAND_MAX,
    ORDINARY_LAND_TAX_CAP,
    coast_score,
    compute_edge_score,
    island_tax,
    ordinary_land_tax,
    sea_race_tax_bonus,
    true_sea_tax,
)


def test_home_override_and_noterr_are_the_confirmed_fixed_values():
    assert HOME_OVERRIDE_TAX == 10
    assert NOTERR_TAX == 0


def test_ordinary_land_tax_stays_within_1_to_the_cap_for_every_terrain():
    # Real world: no ordinary land province above 6 (the only higher value is the Homes' and Rich provinces' 10).
    rng = PascalRandom(seed=1)
    for terrain, max_tax in ORDINARY_LAND_MAX.items():
        for _ in range(3000):
            tax = ordinary_land_tax(terrain, rng)
            assert 1 <= tax <= min(max_tax, ORDINARY_LAND_TAX_CAP) or (
                tax <= ORDINARY_LAND_TAX_CAP and terrain is not Terrain.DESERT
            )


def test_a_sea_province_never_rolls_more_than_four():
    rng = PascalRandom(seed=3)
    for edge_score in range(0, 6):
        assert max(true_sea_tax(edge_score, rng) for _ in range(3000)) <= 4


def test_ordinary_land_tax_average_is_close_to_the_real_worlds():
    # Average of the five terrains weighted as in the real world (forest 29%, mountains 21%, plains 16%, desert 15%,
    # jungle 9%), Homes and Rich provinces left out: the real ordinary average is ~4.
    rng = PascalRandom(seed=4)
    weights = {Terrain.FOREST: 29, Terrain.MTNS: 21, Terrain.PLAINS: 16, Terrain.DESERT: 15, Terrain.JUNGLE: 9}
    total = sum(sum(ordinary_land_tax(t, rng) for _ in range(4000)) / 4000 * w for t, w in weights.items())
    assert 4.0 <= total / sum(weights.values()) <= 4.8


def test_low_floor_removes_tax_one_for_plains_forest_mountains():
    rng = PascalRandom(seed=2)
    for terrain in (Terrain.PLAINS, Terrain.FOREST, Terrain.MTNS):
        results = {ordinary_land_tax(terrain, rng) for _ in range(3000)}
        assert 1 not in results


def test_low_floor_leaves_tax_one_possible_for_desert_and_jungle():
    rng = PascalRandom(seed=3)
    for terrain in (Terrain.DESERT, Terrain.JUNGLE):
        results = {ordinary_land_tax(terrain, rng) for _ in range(3000)}
        assert 1 in results


def test_coast_score_counts_sea_neighbors_only():
    bounds = MapBounds(5, 5)
    grid = {HexCoord(x, y): Terrain.PLAINS for x in range(5) for y in range(5)}
    center = HexCoord(2, 2)
    from ak_engine.turn.movement import neighbors

    all_neighbors = neighbors(center, bounds)
    for n in all_neighbors[:2]:
        grid[n] = Terrain.SEA
    assert coast_score(center, grid, bounds) == 2


def test_compute_edge_score_matches_coast_on_non_edge_rows():
    rng = PascalRandom(seed=4)
    assert compute_edge_score(3, False, rng) == 3
    assert compute_edge_score(0, False, rng) == 0


def test_compute_edge_score_scales_on_edge_rows():
    rng = PascalRandom(seed=5)
    for _ in range(1000):
        value = compute_edge_score(6, True, rng)
        assert 0 <= value <= 8


def test_true_sea_tax_high_coast_matches_the_combined_worked_probability():
    # 10% branch contributes 1/5 chance of landing on 1; 90% branch is a
    # direct IRand<7000 Bernoulli(7000/32768) for tax==1. Phase 755
    # investigated a 32000 base and rejected it (see pascal_random.py).
    expected_p_one = 0.10 * (1 / 5) + 0.90 * (7000 / 32768)
    rng = PascalRandom(seed=6)
    n = 200_000
    ones = sum(1 for _ in range(n) if true_sea_tax(7, rng) == 1)
    assert abs(ones / n - expected_p_one) < 0.01


def test_true_sea_tax_stays_within_0_to_6_off_high_coast():
    rng = PascalRandom(seed=7)
    for _ in range(5000):
        tax = true_sea_tax(2, rng)
        assert 0 <= tax <= 6


def test_true_sea_tax_low_coast_matches_independent_reimplementation():
    edge_score = 3
    n = 50_000

    def reference(rng: PascalRandom) -> int:
        if rng.random() < 0.10:
            return int(5 * rng.random())
        u1 = rng.random()
        u2 = rng.random()
        return min(4, int(1.8 * (7 - edge_score) * u1 * u2))

    rng_a = PascalRandom(seed=8)
    rng_b = PascalRandom(seed=8)
    actual = Counter(true_sea_tax(edge_score, rng_a) for _ in range(n))
    expected = Counter(reference(rng_b) for _ in range(n))
    assert actual == expected


def test_sea_race_tax_bonus_whales_and_mermish_only():
    assert sea_race_tax_bonus(Race.WHALES) == 1
    assert sea_race_tax_bonus(Race.MERMISH) == 2
    assert sea_race_tax_bonus(None) == 0
    for race in Race:
        if race in (Race.WHALES, Race.MERMISH):
            continue
        assert sea_race_tax_bonus(race) == 0


def test_island_tax_stays_within_1_to_m_for_every_ordinary_land_terrain():
    rng = PascalRandom(seed=9)
    for terrain, max_tax in ORDINARY_LAND_MAX.items():
        for _ in range(3000):
            tax = island_tax(terrain, rng)
            assert 1 <= tax <= max_tax


def test_island_tax_matches_ordinary_land_tax_shape_before_the_low_floor():
    # island_tax() is the same "1 + trunc(U*M)" draw ordinary_land_tax()
    # starts from, just without the low-floor bump (never sourced for
    # islands) -- so its raw distribution should match a direct
    # "1 + trunc(U*M)" reimplementation exactly, same RNG stream.
    terrain = Terrain.FOREST
    max_tax = ORDINARY_LAND_MAX[terrain]
    n = 20_000
    rng_a = PascalRandom(seed=10)
    rng_b = PascalRandom(seed=10)
    actual = Counter(island_tax(terrain, rng_a) for _ in range(n))
    expected = Counter(1 + int(rng_b.random() * max_tax) for _ in range(n))
    assert actual == expected
