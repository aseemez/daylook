"""Small local preferences, atomically saved. No accounts or API credentials."""
import json
import os
from daylook import config

_DEFAULTS = {
    "auto_start_capture": False,
    "launch_at_login": False,
    "local_model_enabled": False,
    "excluded_apps": ["1Password", "Passwords", "Bitwarden", "KeePassXC"],
    "screenshot_retention_days": 7,
    "idle_pause_minutes": 0,
}

def settings_path():
    return config.home() / "settings.json"


def load() -> dict:
    """Current settings, defaults filled in for anything missing or unreadable."""
    data = dict(_DEFAULTS)
    path = settings_path()
    if path.exists():
        try:
            saved = json.loads(path.read_text())
            if isinstance(saved, dict):
                data.update({k: v for k, v in saved.items() if k in _DEFAULTS})
        except (json.JSONDecodeError, OSError):
            pass  # corrupt/unreadable file -> fall back to defaults rather than crash the app
    return data


def save(patch: dict) -> dict:
    """Merge ``patch`` into the saved settings and write them back. Returns the merged result."""
    data = load()
    data.update({k: v for k, v in patch.items() if k in _DEFAULTS})
    config.home().mkdir(parents=True, exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w", dir=config.home(), delete=False) as f:
        json.dump(data, f, indent=2)
        temp = f.name
    os.replace(temp, settings_path())
    return data
