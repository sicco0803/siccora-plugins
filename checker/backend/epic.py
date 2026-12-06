"""Ersatz fuer backend/epic.py im Katalog-Repo: nur Datenordner und JSON-Helfer."""
import json
import os
import tempfile

DATA_DIR = os.path.join(tempfile.gettempdir(), "siccora-check")


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, **kw)
    os.replace(tmp, path)
