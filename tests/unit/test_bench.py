"""The benchmark tool: a deterministic synthetic repository and engine stage timings."""

import dataclasses

import pandas as pd
import pytest
from tools import bench

from afts3.backtest import engine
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


def test_dynopt_stages_match_run_backtest_and_each_time_goes_under_its_key(
    monkeypatch,
):
    """A fake clock: each engine stage advances it by its own amount."""
    clock = {"now": 0.0}
    monkeypatch.setattr(bench.time, "perf_counter", lambda: clock["now"])

    def advancing(name: str, amount: float) -> None:
        function = getattr(bench, name)

        def wrapper(*args, **kwargs):
            result = function(*args, **kwargs)
            clock["now"] += amount
            return result

        monkeypatch.setattr(bench, name, wrapper)

    for name, amount in (
        ("prepare_inputs", 1.0),
        ("build_universe", 2.0),
        ("compute_forecasts", 4.0),
        ("compute_positions", 8.0),
        ("manage_positions", 16.0),
        ("compute_returns", 32.0),
        ("covariance_matrices", 64.0),
    ):
        advancing(name, amount)
    engine_calls, bench_calls = [], []
    for module, calls in ((engine, engine_calls), (bench, bench_calls)):
        real = module.covariance_matrices

        def recorder(*args, _real=real, _calls=calls):
            _calls.append(args)
            return _real(*args)

        monkeypatch.setattr(module, "covariance_matrices", recorder)
    case = small("dynopt-10", instruments=3, years=2)
    config, repo = bench.build_case(case)
    timings, held, returns = bench.run_stages(config, repo)
    assert timings == {
        "inputs": 1.0,
        "forecasts": 6.0,
        "positions": 8.0,
        "manage": 16.0,
        "returns": 32.0,
        "total": 63.0,
        "covariance": 64.0,
    }
    assert len(engine_calls) == len(bench_calls) == 1
    for ours, theirs in zip(bench_calls[0], engine_calls[0], strict=True):
        assert list(ours) == list(theirs)
        for code in ours:
            if isinstance(ours[code], pd.Series):
                pd.testing.assert_series_equal(ours[code], theirs[code])
            else:  # the vol estimates are the same objects
                assert ours[code] is theirs[code]
    expected = run_backtest(config, repo)
    pd.testing.assert_frame_equal(
        pd.concat(held, axis=1, sort=True), expected.traded_positions
    )
    pd.testing.assert_frame_equal(
        pd.concat(returns, axis=1, sort=True), expected.instrument_returns
    )


def test_cases_pin_the_workload():
    ordinary = [{"rule": "ewmac", "fast_span": s} for s in (2, 4, 8, 16, 32, 64)] + [
        {"rule": "carry", "span": 60}
    ]
    class_rules = (
        [{"rule": "asset_class_trend", "fast_span": s} for s in (16, 32, 64)]
        + [{"rule": "cross_sectional_momentum", "fast_span": s} for s in (32, 64)]
        + [{"rule": "cross_sectional_carry", "span": 90}]
    )
    dynopt = [{"rule": "ewmac", "fast_span": s} for s in (16, 32, 64)]
    buffering = {"method": "buffering", "buffer_fraction": 0.1}
    optimiser = {
        "method": "dynamic_optimisation",
        "cost_multiplier": 50,
        "tracking_error_buffer": 0.01,
    }
    expected = {
        "engine": (ordinary, buffering, 10_000_000),
        "class-rules": (class_rules, buffering, 10_000_000),
        "dynopt": (dynopt, optimiser, 1_000_000),
    }
    for name, case in bench.CASES.items():
        rules, management, capital = expected[name.rsplit("-", 1)[0]]
        assert [dict(r) for r in case.rules] == rules, name
        assert dict(case.management) == management, name
        assert case.capital == capital, name
        assert case.classes == 4, name


def test_synthetic_data_for_seed_one_is_pinned():
    repo = bench.synthetic_repository(3)
    prices = repo.daily_prices("SYN000")
    assert len(prices) == 6523
    assert prices["current"].iloc[0] == pytest.approx(479.61, abs=0.01)
    assert prices["current"].iloc[-1] == pytest.approx(312.28, abs=0.01)
    assert repo.catalogue().get("SYN000").multiplier == 11.0
    assert repo.catalogue().get("SYN000").cost_per_contract == pytest.approx(
        3.043, abs=0.001
    )
    assert repo.catalogue().get("SYN001").multiplier == 32.0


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


def test_main_checks_every_name_before_running_any_case(capsys, monkeypatch):
    ran = []
    monkeypatch.setattr(bench, "run_case", lambda name: ran.append(name) or {})
    assert bench.main(["dynopt-40", "engin-100"]) == 2
    assert ran == []
    assert "engin-100" in capsys.readouterr().err


def test_main_does_not_hide_a_keyerror_from_inside_a_case(monkeypatch):
    def broken(name):
        raise KeyError("inside the engine")

    monkeypatch.setattr(bench, "run_case", broken)
    with pytest.raises(KeyError, match="inside the engine"):
        bench.main(["engine-10"])


def test_main_unknown_case_is_a_clean_error(capsys):
    assert bench.main(["nope"]) != 0
    err = capsys.readouterr().err
    assert "nope" in err and "engine-10" in err
    assert "Traceback" not in err
