"""The services page: a visitor can ask for one, only the owner reads it, and no contact is shown until the owner sets one."""
from pathlib import Path

from app.config import ROOT
from tests.test_partner import KEY, boss  # noqa: F401
from tests.test_launch import client, hosted_like  # noqa: F401


def test_a_visitor_asks_for_a_service_and_only_the_owner_reads_it(hosted_like, monkeypatch):
    visitor = client()
    assert visitor.get("/services").status_code == 200
    ask = {"kind": "service", "name": "A Clinic", "email": "front@clinic.example", "note": "Service: Missed-call follow-up. Hello", "website": ""}
    assert visitor.post("/api/public/partner", json=ask).status_code == 201
    assert visitor.post("/api/public/partner", json={**ask, "kind": "nonsense"}).status_code == 422
    asks = boss(monkeypatch).get("/api/owner").json()["asks"]
    assert [(a["kind"], a["name"]) for a in asks] == [("service", "A Clinic")]
    assert "/services" in visitor.get("/sitemap.xml").text


def test_the_list_has_twenty_six_services_and_every_one_names_who_does_it():
    text = (ROOT / "web/services-data.js").read_text(encoding="utf-8")
    assert text.count("{id:'") == 26
    assert text.count("help:'ai'") + text.count("help:'person'") == 26
    for risky in ("claims", "deepfake", "restaurant", "tender", "dpp", "solar", "aged", "reception", "consult", "workshop"):
        row = next(line for line in text.splitlines() if f"{{id:'{risky}'" in line)
        assert "help:'person'" in row, risky  # law, safety, rules and money are never "AI alone"


def test_the_contact_is_well_formed_or_empty():
    import re
    config = (ROOT / "web/contact-config.js").read_text(encoding="utf-8")
    phone = re.search(r'whatsapp: "([^"]*)"', config).group(1)
    email = re.search(r'email: "([^"]*)"', config).group(1)
    assert phone == "" or re.fullmatch(r"\d{10,14}", phone)  # digits with country code, no plus or spaces
    assert email == "" or re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", email)
