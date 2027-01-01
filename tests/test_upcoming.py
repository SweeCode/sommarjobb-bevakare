"""Bevakning av kommande jobb: upptäckt, sidkoll och pling när ansökan öppnar."""

from datetime import date

from bevakare.config import Config
from bevakare.models import Job
from bevakare.upcoming import WatchList, classify, find_date, run

TODAY = date(2027, 1, 5)


def test_find_date_formats():
    assert find_date("ansökan öppnar 12 januari", TODAY) == date(2027, 1, 12)
    assert find_date("applications open January 15, 2027", TODAY) == date(2027, 1, 15)
    assert find_date("öppnar 2027-02-19 kl 09", TODAY) == date(2027, 2, 19)
    assert find_date("publiceras i februari", TODAY) == date(2027, 2, 1)
    # Utan årtal och långt bakåt = nästa år
    assert find_date("öppnar 1 oktober", TODAY) == date(2027, 10, 1)


def test_classify():
    assert classify("Ansökan öppnar den 12 januari 2027.", TODAY) == ("inte öppen än", date(2027, 1, 12))
    assert classify("Applications will open in February", TODAY)[0] == "inte öppen än"
    assert classify("Ansök senast 21 februari. Apply now!", TODAY) == ("öppen", None)
    assert classify("Ansökan är stängd för i år.", TODAY) == ("stängd", None)
    assert classify("Om oss och våra värderingar", TODAY) == ("okänd", None)


def _cfg(**kw):
    return Config(**kw)


def test_page_goes_from_not_open_to_open_and_plings_once(tmp_path):
    cfg = _cfg(bevaka_sidor=[{"foretag": "Scania", "roll": "STP", "url": "https://x.se/stp"}])
    page = {"t": "Ansökan öppnar 12 januari."}

    def fetch(url):
        return page["t"]

    plings, md = run(cfg, [], tmp_path, TODAY, fetch)
    assert plings == [] and "Scania: STP" in md and "öppnar 2027-01-12" in md

    page["t"] = "Sök nu! Sista ansökningsdag 21 februari."
    plings, md = run(cfg, [], tmp_path, date(2027, 1, 8), fetch)
    [p] = plings
    assert p.title == "Nu går det att söka: STP" and p.company == "Scania" and p.url == "https://x.se/stp"
    assert "har öppnat" in p.reasons[0]
    assert md == ""  # inget kvar som väntar

    plings, _ = run(cfg, [], tmp_path, date(2027, 1, 9), fetch)
    assert plings == []


def test_date_from_page_reached_plings_even_if_unclear(tmp_path):
    cfg = _cfg(bevaka_sidor=[{"foretag": "Peab", "url": "https://x.se/peab"}])
    run(cfg, [], tmp_path, TODAY, lambda u: "Rekryteringen startar 10 januari.")
    [p] = run(cfg, [], tmp_path, date(2027, 1, 10), lambda u: "Rekryteringen startar 10 januari.")[0]
    assert "skulle öppna 2027-01-10" in p.reasons[0]


def test_discovered_from_ad_and_warning(tmp_path):
    j = Job(
        "t",
        "1",
        "Summer Internship 2027",
        "Acme",
        "https://acme.se/si",
        "Stockholm",
        "The application period opens on 1 February 2027.",
    )
    plings, md = run(
        _cfg(), [j], tmp_path, TODAY, lambda u: "The application period opens on 1 February 2027."
    )
    assert plings == [] and "Acme: Summer Internship 2027" in md
    assert any("bevakas" in w for w in j.warnings)
    wl = WatchList(tmp_path / "kommande.json")
    assert wl.items["https://acme.se/si"].origin == "upptäckt"


def test_unreadable_page_is_kept_and_flagged(tmp_path):
    cfg = _cfg(bevaka_sidor=[{"foretag": "X", "url": "https://x.se/a"}])

    def boom(url):
        raise OSError("nope")

    for d in range(3):
        _, md = run(cfg, [], tmp_path, date(2027, 1, 5 + d), boom)
    assert "gick inte att läsa 3 gånger" in md


def test_removed_from_config_is_forgotten(tmp_path):
    run(
        _cfg(bevaka_sidor=[{"url": "https://x.se/a"}]), [], tmp_path, TODAY, lambda u: "Ansökan öppnar i mars"
    )
    _, md = run(_cfg(), [], tmp_path, TODAY, lambda u: "")
    assert md == ""
