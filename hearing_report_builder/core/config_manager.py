"""
ConfigManager — centralised read/write access to all JSON config files.

Files managed:
    app_data/settings.json
    app_data/clinicians.json
    app_data/snip_zones.json

All file I/O uses UTF-8 encoding, indent=2 for writes, and is wrapped in
try/except so a corrupt or missing file never crashes the application.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Default structures ────────────────────────────────────────────────────────
# Used when a JSON file is missing or unreadable.

DEFAULT_SETTINGS: dict = {
    "clinic_name": "Tsawwassen Hearing Centre",
    "clinic_logo_path": "",
    "audiogram_watch_folder": "",
    "tympanometry_folder": "",
    "otoscopy_images_folder": "",
    "report_output_folder": "",
    "physicians_csv_path": "",
    "report_types": [
        "Audiological Evaluation",
        "Hearing Aid Consultation",
        "Follow-Up Assessment",
        "Cerumen Management",
        "Client Summary",
    ],
    "default_image_labels": ["Right Ear", "Left Ear", "Right After", "Left After"],
    "report_type_templates": {
        "Audiological Evaluation": "template_standard.docx",
        "Hearing Aid Consultation": "template_standard.docx",
        "Follow-Up Assessment": "template_extended.docx",
        "Cerumen Management": "template_cerumen.docx",
        "Client Summary": "template_client_summary.docx",
    },
    "last_used": {
        "transducer": "Insert Earphones",
        "stimulus_warble": True,
        "stimulus_pulse": False,
        "test_reliability": "Good",
        "report_type": "Audiological Evaluation",
        "audiometer_name": "",
        "clinician_id": "",
    },
}

DEFAULT_CLINICIANS: list = [
    {
        "id": "1",
        "name": "Kris Anderson",
        "title": "Registered Audiologist",
        "signature_image_path": "",
        "defaults": {
            "transducer": "Insert Earphones",
            "stimulus_warble": True,
            "stimulus_pulse": False,
            "test_reliability": "Good",
            "audiometer_name": "",
        },
    },
    {
        "id": "2",
        "name": "Mark",
        "title": "Hearing Instrument Practitioner",
        "signature_image_path": "",
        "defaults": {
            "transducer": "Supra-aural Headphones",
            "stimulus_warble": False,
            "stimulus_pulse": True,
            "test_reliability": "Good",
            "audiometer_name": "",
        },
    },
]

DEFAULT_SNIP_ZONES: dict = {
    "audiogram": {
        "label": "Audiogram Chart",
        "source": "audiogram",
        "page": 0,
        "x0": 50,
        "y0": 60,
        "x1": 620,
        "y1": 500,
        "dpi": 200,
    },
    "tympanogram_right": {
        "label": "Tympanogram Right",
        "source": "tympanometry",
        "page": 0,
        "x0": 30,
        "y0": 30,
        "x1": 380,
        "y1": 320,
        "dpi": 200,
    },
    "tympanogram_left": {
        "label": "Tympanogram Left",
        "source": "tympanometry",
        "page": 0,
        "x0": 400,
        "y0": 30,
        "x1": 750,
        "y1": 320,
        "dpi": 200,
    },
}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _read_json(path: Path, default: Any) -> Any:
    """Read and parse a JSON file.  Return *default* on any error."""
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text)
    except FileNotFoundError:
        logger.info("File not found, will create with defaults: %s", path)
        return None  # signal to caller to create the file
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("Malformed JSON in %s — returning defaults: %s", path, exc)
        return default
    except OSError as exc:
        logger.warning("Could not read %s — returning defaults: %s", path, exc)
        return default


def _write_json(path: Path, data: Any) -> bool:
    """Write *data* to *path* as pretty-printed JSON.  Return success flag."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return True
    except OSError as exc:
        logger.error("Could not write %s: %s", path, exc)
        return False


# ── ConfigManager ─────────────────────────────────────────────────────────────

class ConfigManager:
    """Single point of access for every JSON config file in *app_data_dir*."""

    def __init__(self, app_data_dir: str) -> None:
        self._root = Path(app_data_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

        self._settings_path = self._root / "settings.json"
        self._clinicians_path = self._root / "clinicians.json"
        self._snip_zones_path = self._root / "snip_zones.json"

        # Ensure every required file exists (create with defaults if missing).
        self._ensure_file(self._settings_path, DEFAULT_SETTINGS)
        self._ensure_file(self._clinicians_path, DEFAULT_CLINICIANS)
        self._ensure_file(self._snip_zones_path, DEFAULT_SNIP_ZONES)

    # ── Bootstrap ─────────────────────────────────────────────────────────

    def _ensure_file(self, path: Path, default: Any) -> None:
        """If *path* does not exist or is unreadable, write *default* to it."""
        result = _read_json(path, default)
        if result is None:  # file was missing
            _write_json(path, default)
            logger.info("Created default config: %s", path)

    # ── Settings ──────────────────────────────────────────────────────────

    def get_settings(self) -> dict:
        """Return the full settings dict (or defaults on error)."""
        data = _read_json(self._settings_path, DEFAULT_SETTINGS)
        if data is None:
            return dict(DEFAULT_SETTINGS)
        if not isinstance(data, dict):
            logger.warning("settings.json is not a dict — returning defaults")
            return dict(DEFAULT_SETTINGS)
        return data

    def save_settings(self, settings: dict) -> bool:
        """Overwrite settings.json with *settings*.  Returns success flag."""
        return _write_json(self._settings_path, settings)

    def get(self, key: str, default: Any = None) -> Any:
        """Return a single top-level value from settings by *key*."""
        return self.get_settings().get(key, default)

    def set(self, key: str, value: Any) -> bool:
        """Set a single top-level value in settings and save immediately."""
        settings = self.get_settings()
        settings[key] = value
        return self.save_settings(settings)

    # ── Clinicians ────────────────────────────────────────────────────────

    def get_clinicians(self) -> list:
        """Return the full clinicians list (or defaults on error)."""
        data = _read_json(self._clinicians_path, DEFAULT_CLINICIANS)
        if data is None:
            return list(DEFAULT_CLINICIANS)
        if not isinstance(data, list):
            logger.warning("clinicians.json is not a list — returning defaults")
            return list(DEFAULT_CLINICIANS)
        return data

    def save_clinicians(self, clinicians: list) -> bool:
        """Overwrite clinicians.json with *clinicians*."""
        return _write_json(self._clinicians_path, clinicians)

    def get_clinician_by_id(self, clinician_id: str) -> dict | None:
        """Return the clinician dict whose ``id`` matches, or ``None``."""
        for c in self.get_clinicians():
            if c.get("id") == clinician_id:
                return c
        return None

    def add_clinician(self, clinician: dict) -> bool:
        """Append *clinician* to the list and save."""
        clinicians = self.get_clinicians()
        clinicians.append(clinician)
        return self.save_clinicians(clinicians)

    def update_clinician(self, clinician_id: str, clinician: dict) -> bool:
        """Replace the clinician with matching *clinician_id* and save.

        Returns ``False`` if the id was not found or the write failed.
        """
        clinicians = self.get_clinicians()
        for idx, c in enumerate(clinicians):
            if c.get("id") == clinician_id:
                clinicians[idx] = clinician
                return self.save_clinicians(clinicians)
        logger.warning("update_clinician: id '%s' not found", clinician_id)
        return False

    def delete_clinician(self, clinician_id: str) -> bool:
        """Remove the clinician with matching *clinician_id* and save.

        Returns ``False`` if the id was not found or the write failed.
        """
        clinicians = self.get_clinicians()
        original_len = len(clinicians)
        clinicians = [c for c in clinicians if c.get("id") != clinician_id]
        if len(clinicians) == original_len:
            logger.warning("delete_clinician: id '%s' not found", clinician_id)
            return False
        return self.save_clinicians(clinicians)

    # ── Snip Zones ────────────────────────────────────────────────────────

    def get_snip_zones(self) -> dict:
        """Return the full snip-zones dict (or defaults on error)."""
        data = _read_json(self._snip_zones_path, DEFAULT_SNIP_ZONES)
        if data is None:
            return dict(DEFAULT_SNIP_ZONES)
        if not isinstance(data, dict):
            logger.warning("snip_zones.json is not a dict — returning defaults")
            return dict(DEFAULT_SNIP_ZONES)
        return data

    def save_snip_zones(self, zones: dict) -> bool:
        """Overwrite snip_zones.json with *zones*."""
        return _write_json(self._snip_zones_path, zones)

    def get_zone(self, zone_name: str) -> dict | None:
        """Return a single zone by name, or ``None`` if it doesn't exist."""
        return self.get_snip_zones().get(zone_name)

    # ── Last-Used ─────────────────────────────────────────────────────────

    def get_last_used(self) -> dict:
        """Return the ``last_used`` block from settings."""
        return self.get_settings().get("last_used", DEFAULT_SETTINGS["last_used"])

    def save_last_used(self, last_used: dict) -> bool:
        """Merge *last_used* into settings and save."""
        settings = self.get_settings()
        settings["last_used"] = last_used
        return self.save_settings(settings)
