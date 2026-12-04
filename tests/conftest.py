"""Shared test configuration.

The general suite forces the *plain* filesystem read path (``DAYLOOK_USE_MCP=0``) so tests
are fast and hermetic — they don't spawn an npx MCP server. The MCP read path has its own
dedicated test (``test_capture_mcp.py``) that exercises it directly.
"""

import os

import pytest


@pytest.fixture(autouse=True)
def _plain_read_path(monkeypatch, tmp_path):
    monkeypatch.setenv("DAYLOOK_USE_MCP", "0")
    monkeypatch.setenv("DAYLOOK_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("DAYLOOK_AUTO_JOURNAL_SECONDS", "0")
