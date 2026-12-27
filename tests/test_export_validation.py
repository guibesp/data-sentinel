from copy import deepcopy

import pytest

from data_sentinel.export import validate_snapshot


@pytest.fixture
def snapshot(tmp_path):
    (tmp_path / "case.md").write_text("# Case")
    return {
        "schema_version": "0.1",
        "id": "data-sentinel",
        "title": "Data Sentinel",
        "summary": "Measured synthetic data",
        "status": "completed",
        "updated_at": "2026-12-27T12:00:00Z",
        "tags": ["Python"],
        "source": {"name": "Synthetic", "url": "https://example.org", "license": "CC0-1.0"},
        "case_study": "case.md",
        "metrics": [
            {
                "name": "count",
                "value": 10,
                "unit": "rows",
                "measured_at": "2026-12-27T12:00:00Z",
                "method": "SQL count(*)",
            }
        ],
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "Invalid Slug"),
        ("title", 10),
        ("tags", "Python"),
        ("source", {}),
        ("updated_at", "2026-12-27T12:00:00"),
        ("case_study", "../outside.md"),
        ("status", "invented"),
        ("metrics", {}),
    ],
)
def test_invalid_editorial_fields(snapshot, tmp_path, field, value):
    snapshot[field] = value
    with pytest.raises(ValueError):
        validate_snapshot(snapshot, tmp_path)


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), "10"])
def test_metrics_require_finite_real_measurements(snapshot, tmp_path, value):
    snapshot["metrics"][0]["value"] = value
    with pytest.raises(ValueError):
        validate_snapshot(snapshot, tmp_path)


def test_optional_fields_can_be_absent(snapshot, tmp_path):
    minimal = deepcopy(snapshot)
    minimal.pop("metrics")
    validate_snapshot(minimal, tmp_path)
