import runpy
from pathlib import Path

import pytest

findings = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts" / "pre_push_check.py")
)["content_findings"]


@pytest.mark.parametrize(
    "prefix,rule",
    [
        (b"ghp_", "github_token"),
        (b"github_pat_", "github_token"),
        (b"AKIA", "aws_access_key"),
    ],
)
def test_credential_patterns_report_category_without_value(prefix, rule):
    value = prefix + b"A" * (16 if rule == "aws_access_key" else 30)
    assert findings("config.txt", value) == [rule]


@pytest.mark.parametrize("path", [".env", ".aws/config", "workspace/database.duckdb"])
def test_private_paths_are_blocked(path):
    assert findings(path, b"example") == ["private_file_path"]


def test_public_documentation_is_allowed():
    assert findings("docs/operations.md", b"Use synthetic records. Never commit credentials.") == []
