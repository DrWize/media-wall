"""Explicit legacy fixtures for inherited regression tests; new installs are empty."""
import tempfile
from pathlib import Path
from service.settings import SettingsStore

CONFIG = Path(__file__).resolve().parents[1] / 'config/display-service.example.yaml'

def legacy_store(root):
    return SettingsStore(root, CONFIG, environ={})

def legacy_default_settings():
    with tempfile.TemporaryDirectory() as root:
        return legacy_store(root).snapshot()
