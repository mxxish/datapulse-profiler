from pathlib import Path

from datapulse.profiler import compute_psi, detect_drift, profile_rows, render_markdown_report, validate_contract


def test_profile_and_contract_validation():
    rows = [
        {"user_id": "11111111-1111-1111-1111-111111111111", "email": "a@example.com", "spend": "10.5", "tier": "free"},
        {"user_id": "22222222-2222-2222-2222-222222222222", "email": "b@example.com", "spend": "20.0", "tier": "pro"},
        {"user_id": "33333333-3333-3333-3333-333333333333", "email": "c@example.com", "spend": "999.0", "tier": "enterprise"},
    ]
    prof = profile_rows(rows, name="users.csv")
    assert prof["columns"]["user_id"]["inferred_type"] == "uuid"
    assert prof["columns"]["email"]["inferred_type"] == "email"
    assert prof["columns"]["spend"]["inferred_type"] == "float"

    good_contract = {
        "columns": {
            "user_id": {"not_null": True, "unique": True, "type": "uuid"},
            "tier": {"enum": ["free", "pro", "enterprise"]},
        }
    }
    assert validate_contract(prof, rows, good_contract) == []

    bad_contract = {"columns": {"spend": {"max": 500}}}
    assert len(validate_contract(prof, rows, bad_contract)) == 1
    assert "| `email` |" in render_markdown_report(prof)


def test_drift_detection_psi():
    base = [{"score": str(x)} for x in range(1, 101)]
    same = [{"score": str(x)} for x in range(1, 101)]
    shifted = [{"score": str(x + 80)} for x in range(1, 101)]

    assert compute_psi([float(r["score"]) for r in base], [float(r["score"]) for r in same]) < 0.05
    drift = detect_drift(base, shifted, ["score"])
    assert drift["score"]["status"] == "severe"
