from decimal import Decimal

from te_screening import Subject, screen
from te_screening.lists import demo_list


def test_fuzzy_party_hit():
    hits = screen([Subject("party", "Black-Water Maritime Trading F.Z.E.", "LC 59")], demo_list())
    assert hits and hits[0].hit_type == "sanctions" and hits[0].details["entity_id"] == "demo-1"


def test_clean_party_no_hit():
    assert screen([Subject("party", "GULF FIBRE TRADING LLC", "LC 59")], demo_list()) == []


def test_vessel_country_dual_use_and_price():
    subs = [Subject("vessel", "MV DARK HORIZON VOY 12", "bl"), Subject("port", "BANDAR ABBAS, IRAN", "bl"),
            Subject("goods", "20 UNITS THERMAL IMAGING CAMERAS", "LC 45A")]
    hits = screen(subs, demo_list(), invoice_lines=[("POLYESTER STAPLE FIBRE", Decimal("9.00"), "USD", "KG")])
    assert {h.hit_type for h in hits} == {"vessel", "country", "dual_use", "tbml_price"}

