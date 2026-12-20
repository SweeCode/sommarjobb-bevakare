from datetime import datetime

from bevakare.schedule import TZ, is_due


def t(s):
    return datetime.fromisoformat(s).replace(tzinfo=TZ)


def test_daily():
    o = {"intervall": "dagligen", "klockslag": "06:00"}
    assert not is_due(o, t("2026-12-21T05:07"), t("2026-12-20T06:07"))
    assert is_due(o, t("2026-12-21T06:07"), t("2026-12-20T06:07"))
    assert not is_due(o, t("2026-12-21T07:07"), t("2026-12-21T06:07"))
    assert is_due(o, t("2026-12-21T03:00"), None)  # första gången: kör direkt


def test_hourly_intervals():
    o = {"intervall": "var_3e_timme"}
    assert not is_due(o, t("2026-12-21T08:07"), t("2026-12-21T06:07"))
    assert is_due(o, t("2026-12-21T09:05"), t("2026-12-21T06:07"))


def test_twice_daily():
    o = {"intervall": "två_gånger_per_dag", "klockslag": "07:00"}
    assert is_due(o, t("2026-12-21T19:07"), t("2026-12-21T07:07"))
    assert not is_due(o, t("2026-12-21T18:07"), t("2026-12-21T07:07"))


def test_weekdays_and_weekly():
    o = {"intervall": "vardagar", "klockslag": "06:00"}
    # lördag 2026-12-26: ingen sökning efter fredagens
    assert not is_due(o, t("2026-12-26T09:07"), t("2026-12-25T06:07"))
    w = {"intervall": "veckovis", "klockslag": "06:00", "veckodag": "måndag"}
    assert not is_due(w, t("2026-12-25T09:07"), t("2026-12-21T06:07"))
    assert is_due(w, t("2026-12-28T06:07"), t("2026-12-21T06:07"))
