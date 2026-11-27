from afts3 import constants as c


def test_root_days_matches_business_days():
    assert c.ROOT_BDAYS_INYEAR == c.BUSINESS_DAYS_IN_YEAR**0.5
