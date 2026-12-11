from rx import patients


def test_allergy_conflicts_ignore_case(monkeypatch):
    monkeypatch.setattr(patients, "allergies", lambda _n: ["Penicillin"])
    assert patients.allergy_conflicts("P1", ["penicillin", "lactose"]) == ["penicillin"]
