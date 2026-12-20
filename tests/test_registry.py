from bevakare.config import Config
from bevakare.sources import ats
from bevakare.sources.registry import source_tasks


def test_only_enabled_sources_are_listed():
    cfg = Config(
        orter=["Stockholm"],
        kallor={
            "jobtech": False,
            "greenhouse": ["acme"],
            "teamtailor": ["foo", "jobs.bar.se"],
            "linkedin": {"mejl": {"pa": True}, "direkt": {"pa": False}},
            "google_jobs": {"pa": False},
        },
    )
    names = [name for name, _ in source_tasks(cfg)]
    assert names == ["greenhouse/acme", "teamtailor/foo", "teamtailor/jobs.bar.se", "linkedin/mejl"]


def test_teamtailor_rss(monkeypatch):
    rss = b"""<?xml version="1.0"?><rss xmlns:tt="https://teamtailor.com/locations"><channel>
      <title>Acme</title>
      <item><title>Summer Intern 2027</title><link>https://acme.teamtailor.com/jobs/1-x</link>
        <guid>1</guid><description>&lt;p&gt;Hej&lt;/p&gt;</description>
        <pubDate>Fri, 18 Dec 2026 10:00:00 +0100</pubDate>
        <tt:locations><tt:location><tt:city>Stockholm</tt:city><tt:country>Sweden</tt:country></tt:location>
        </tt:locations></item></channel></rss>"""

    class Resp:
        content = rss

        def raise_for_status(self):
            pass

    class Sess:
        def get(self, *a, **k):
            return Resp()

    monkeypatch.setattr(ats, "session", lambda: Sess())
    [job] = ats.teamtailor("acme")
    assert (job.title, job.company, job.location, job.description) == (
        "Summer Intern 2027",
        "Acme",
        "Stockholm, Sweden",
        "Hej",
    )
    assert str(job.published) == "2026-12-18"
