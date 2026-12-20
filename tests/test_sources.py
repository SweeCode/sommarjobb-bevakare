from email.message import EmailMessage

from bevakare.sources import google_jobs, linkedin


def test_linkedin_alert_plaintext():
    msg = EmailMessage()
    msg["Date"] = "Sun, 20 Dec 2026 07:00:00 +0100"
    msg.set_content("""Dina jobbaviseringar för summer internship

Summer Intern 2027 - Finance
Acme AB
Stockholm, Stockholms län, Sverige
Visa jobb: https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc

---------------------------------------------------------
Software Engineering Intern
Spotify
Stockholm, Sweden
View job: https://www.linkedin.com/comm/jobs/view/4099999999/?refId=x
""")
    jobs = linkedin.parse_alert_email(msg)
    assert [j.id for j in jobs] == ["4012345678", "4099999999"]
    assert jobs[0].title == "Summer Intern 2027 - Finance"
    assert jobs[0].company == "Acme AB"
    assert jobs[1].location == "Stockholm, Sweden"
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4012345678/"


def test_linkedin_alert_html_fallback():
    msg = EmailMessage()
    msg.add_alternative(
        '<a href="https://www.linkedin.com/comm/jobs/view/111/?x=1">Summer Analyst</a>'
        '<a href="https://www.linkedin.com/comm/jobs/view/111/?x=2">Bank AB · Stockholm</a>',
        subtype="html",
    )
    jobs = linkedin.parse_alert_email(msg)
    assert len(jobs) == 1 and jobs[0].title == "Summer Analyst" and jobs[0].company == "Bank AB"


def test_linkedin_guest_html():
    html = """<li><div class="base-card" data-entity-urn="urn:li:jobPosting:555">
      <h3 class="base-search-card__title"> Summer Intern </h3>
      <h4 class="base-search-card__subtitle"><a>Co AB</a></h4>
      <span class="job-search-card__location"> Solna </span>
      <time datetime="2026-12-18">2 days ago</time></div></li>"""
    j = linkedin.parse_guest_html(html)[0]
    assert (j.id, j.title, j.company, j.location) == ("555", "Summer Intern", "Co AB", "Solna")


def test_google_jobs_parse_and_budget(tmp_path):
    data = {
        "jobs_results": [
            {
                "title": "Summer Internship",
                "company_name": "X",
                "location": "Stockholm",
                "job_id": "abc",
                "apply_options": [{"link": "https://x/apply"}],
            }
        ]
    }
    j = google_jobs.parse(data)[0]
    assert j.url == "https://x/apply" and j.id == "abc"
    b = google_jobs.Budget(tmp_path / "u.json", 2)
    assert b.take() and b.take() and not b.take()
    b.save()
    assert google_jobs.Budget(tmp_path / "u.json", 2).used == 2
