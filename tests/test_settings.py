"""Local settings persistence; never touches the user's real profile."""
import json
import pytest
from daylook import settings


def test_defaults_need_no_credentials():
    data = settings.load()
    assert data['local_model_enabled'] is False
    assert data['auto_start_capture'] is False
    assert 'invite_token' not in data
    assert '1Password' in data['excluded_apps']


def test_roundtrip_preserves_other_preferences():
    settings.save({'auto_start_capture': True, 'excluded_apps': ['Passwords', 'Private App']})
    settings.save({'screenshot_retention_days': 3})
    data = settings.load()
    assert data['auto_start_capture'] is True
    assert data['excluded_apps'] == ['Passwords', 'Private App']
    assert data['screenshot_retention_days'] == 3
    assert json.loads(settings.settings_path().read_text()) == data


@pytest.mark.parametrize('content', ['{ invalid', '[]', 'null', '"text"'])
def test_invalid_settings_fall_back(content):
    settings.settings_path().parent.mkdir(parents=True, exist_ok=True)
    settings.settings_path().write_text(content)
    assert settings.load()['auto_start_capture'] is False


def test_removed_keys_are_ignored():
    settings.save({'invite_token': 'old-secret', 'unknown': 'value'})
    assert 'invite_token' not in settings.load()
    assert 'unknown' not in settings.load()
