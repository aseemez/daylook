"""Shared test configuration: isolate every test into a temp DAYLOOK_HOME."""

import pytest


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DAYLOOK_AUTO_JOURNAL_SECONDS", "0")
