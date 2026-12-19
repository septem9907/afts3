"""The benchmark tool: a deterministic synthetic repository and engine stage timings."""

import dataclasses

import pandas as pd
import pytest
from tools import bench

from afts3.backtest.engine import run_backtest
from afts3.data.schemas import CARRY, CATALOGUE, DAILY_PRICES, FX, validate

STAGES = ("inputs", "forecasts", "positions", "manage", "returns", "total")


def small(name: str, **changes: object) -> bench.Case:
    """A case from ``CASES`` made small enough for a unit test."""
    return dataclasses.replace(bench.CASES[name], **changes)


def test_cases_are_the_seven_named_cases():
    assert list(bench.CASES) == [
        "engine-10",
        "engine-40",
        "engine-100",
        "class-rules-40",
        "class-rules-100",
        "dynopt-10",
        "dynopt-40",
    ]
    assert [bench.CASES[k].instruments for k in bench.CASES] == [
        10,
        40,
        100,
        40,
        100,
        10,
        40,
    ]
    assert all(case.name == key for key, case in bench.CASES.items())
    assert all(case.years == 25 for case in bench.CASES.values())


def test_case_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        bench.CASES["engine-10"].years = 1  # type: ignore[misc]


def test_synthetic_repository_is_deterministic_for_a_seed():
    one = bench.synthetic_repository(3, years=1)
    two = bench.synthetic_repository(3, years=1)
    for code in one.available("daily"):
        pd.testing.assert_frame_equal(one.daily_prices(code), two.daily_prices(code))
        pd.testing.assert_frame_equal(one.carry(code), two.carry(code))
    pd.testing.assert_frame_equal(
        one.catalogue().to_frame(), two.catalogue().to_frame()
    )


def test_synthetic_repository_seed_changes_the_prices():
    one = bench.synthetic_repository(3, years=1, seed=1)
    other = bench.synthetic_repository(3, years=1, seed=2)
    code = one.available("daily")[0]
    assert not one.daily_prices(code)["adjusted"].equals(
        other.daily_prices(code)["adjusted"]
    )


def test_synthetic_repository_returns_copies():
    repo = bench.synthetic_repository(2, years=1)
    code = repo.available("daily")[0]
    frame = repo.daily_prices(code)
    frame.iloc[:, :] = 0.0
    assert repo.daily_prices(code)["adjusted"].abs().sum() > 0


def test_synthetic_repository_matches_the_data_schemas():
    repo = bench.synthetic_repository(4, years=1)
    codes = repo.available("daily")
    assert len(codes) == 4
    assert repo.available("carry") == codes
    for code in codes:
        validate(repo.daily_prices(code).reset_index(), DAILY_PRICES)
        validate(repo.carry(code).reset_index(), CARRY)
    for currency in repo.available("fx"):
        validate(repo.fx_rate(currency).reset_index(), FX)
    validate(repo.catalogue().to_frame(), CATALOGUE)
    assert set(repo.catalogue().codes()) == set(codes)


def test_synthetic_repository_unknown_series_raise_keyerror():
    repo = bench.synthetic_repository(2, years=1)
    with pytest.raises(KeyError):
        repo.daily_prices("NOPE")
    with pytest.raises(KeyError):
        repo.carry("NOPE")
    with pytest.raises(KeyError):
        repo.fx_rate("XXX")


def test_synthetic_repository_spans_the_years():
    repo = bench.synthetic_repository(1, years=2)
    index = repo.daily_prices(repo.available("daily")[0]).index
    assert 500 <= len(index) <= 525
    assert index.is_monotonic_increasing and index.is_unique


def test_synthetic_repository_needs_positive_sizes():
    with pytest.raises(ValueError, match="n"):
        bench.synthetic_repository(0)
    with pytest.raises(ValueError, match="years"):
        bench.synthetic_repository(1, years=0)


def test_run_case_engine_10_has_the_stage_keys():
    timings = bench.run_case("engine-10")
    assert set(timings) == set(STAGES)
    assert all(v >= 0 for v in timings.values())
    assert timings["total"] == pytest.approx(
        sum(v for k, v in timings.items() if k != "total")
    )


def test_run_case_unknown_name_lists_the_cases():
    with pytest.raises(KeyError) as error:
        bench.run_case("nope")
    for name in bench.CASES:
        assert name in str(error.value)


def test_engine_stages_give_the_result_of_run_backtest():
    case = small("engine-10", instruments=3, years=1)
    config, repo = bench.build_case(case)
    timings, held, returns = bench.run_stages(config, repo)
    expected = run_backtest(config, repo)
    assert set(timings) == set(STAGES)
    pd.testing.assert_frame_equal(
        pd.concat(held, axis=1, sort=True), expected.traded_positions
    )
    pd.testing.assert_frame_equal(
        pd.concat(returns, axis=1, sort=True), expected.instrument_returns
    )


def test_class_rules_stages_give_the_result_of_run_backtest():
    case = small("class-rules-40", instruments=6, years=1)
    config, repo = bench.build_case(case)
    _, held, returns = bench.run_stages(config, repo)
    expected = run_backtest(config, repo)
    pd.testing.assert_frame_equal(
        pd.concat(held, axis=1, sort=True), expected.traded_positions
    )
    pd.testing.assert_frame_equal(
        pd.concat(returns, axis=1, sort=True), expected.instrument_returns
    )


def test_dynopt_stages_give_the_result_of_run_backtest_and_time_covariance():
    case = small("dynopt-10", instruments=3, years=2)
    config, repo = bench.build_case(case)
    timings, held, returns = bench.run_stages(config, repo)
    expected = run_backtest(config, repo)
    assert set(timings) == set(STAGES) | {"covariance"}
    pd.testing.assert_frame_equal(
        pd.concat(held, axis=1, sort=True), expected.traded_positions
    )
    pd.testing.assert_frame_equal(
        pd.concat(returns, axis=1, sort=True), expected.instrument_returns
    )


def test_total_is_the_sum_of_the_five_stages_and_covariance_is_reported_apart():
    case = small("dynopt-10", instruments=3, years=2)
    timings = bench.time_case(case)
    stages = ("inputs", "forecasts", "positions", "manage", "returns")
    assert timings["total"] == pytest.approx(sum(timings[k] for k in stages))
    assert timings["covariance"] > 0


def test_class_rules_case_has_four_nearly_equal_classes_for_any_size():
    assert bench.CASES["class-rules-40"].classes == 4
    for n in (40, 43):
        config, repo = bench.build_case(small("class-rules-40", instruments=n, years=1))
        assert sorted(config.asset_classes) == sorted(config.instruments)
        catalogue = repo.catalogue()
        assert all(
            config.asset_classes[c] == catalogue.get(c).asset_class
            for c in config.instruments
        )
        sizes = pd.Series(config.asset_classes).value_counts()
        assert len(sizes) == 4
        assert sizes.max() - sizes.min() <= 1


def test_main_without_arguments_lists_the_cases(capsys):
    assert bench.main([]) == 0
    out = capsys.readouterr().out
    for name in bench.CASES:
        assert name in out


def test_main_prints_one_line_per_case(capsys, monkeypatch):
    monkeypatch.setattr(bench, "run_case", lambda name: {"inputs": 0.5, "total": 1.25})
    assert bench.main(["engine-10", "dynopt-10"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 2
    assert lines[0].startswith("engine-10") and "total=1.25" in lines[0]
    assert lines[1].startswith("dynopt-10")


def test_main_unknown_case_is_a_clean_error(capsys):
    assert bench.main(["nope"]) != 0
    err = capsys.readouterr().err
    assert "nope" in err and "engine-10" in err
    assert "Traceback" not in err
