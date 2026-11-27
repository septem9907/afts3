import pandas as pd
import pytest

from afts3.instruments import Instrument, InstrumentCatalogue


def _df():
    return pd.DataFrame(
        {
            "instrument_code": pd.array(["AAA", "BBB"], dtype="string"),
            "description": pd.array(["a", None], dtype="string"),
            "asset_class": pd.array(["Bond", "Equity"], dtype="string"),
            "multiplier": [5.0, float("nan")],
        }
    )


def test_get_converts_na_to_none():
    cat = InstrumentCatalogue(_df())
    b = cat.get("BBB")
    assert isinstance(b, Instrument)
    assert b.description is None and b.multiplier is None
    assert cat.get("AAA").multiplier == 5.0
    assert type(cat.get("AAA").multiplier) is float


def test_series_suffix_stripped_and_codes():
    cat = InstrumentCatalogue(_df())
    assert cat.get("AAA_C12").instrument_code == "AAA"
    assert cat.codes() == ["AAA", "BBB"]
    assert cat.by_asset_class("Bond") == ["AAA"]
    with pytest.raises(KeyError):
        cat.get("ZZZ")
