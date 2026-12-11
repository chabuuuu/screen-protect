"""Intruder incident persistence and evidence photo store."""

from __future__ import annotations

import json
import os
import tempfile
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass
class IntruderIncident:
    """Represents a single recorded trap trigger event."""

    id: str
    timestamp_iso: str
    trigger_reason: str
    photo_path: str | None = None
    tamper_events: list[str] = field(default_factory=list)
    os_locked: bool = False
    read: bool = False


class EvidenceStore:
    """Persists intruder logs in `evidence/incidents.json` and photos in `evidence/photos/`."""

    def __init__(self, data_dir: Path) -> None:
        self.evidence_dir = Path(data_dir) / "evidence"
        self.photos_dir = self.evidence_dir / "photos"
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        self.index_path = self.evidence_dir / "incidents.json"
        self._incidents: list[IntruderIncident] = self._load()

    def _load(self) -> list[IntruderIncident]:
        if not self.index_path.exists():
            return []
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return []
            items: list[IntruderIncident] = []
            for row in raw:
                if isinstance(row, dict) and "id" in row:
                    items.append(
                        IntruderIncident(
                            id=str(row["id"]),
                            timestamp_iso=str(row.get("timestamp_iso", "")),
                            trigger_reason=str(row.get("trigger_reason", "")),
                            photo_path=row.get("photo_path"),
                            tamper_events=list(row.get("tamper_events", [])),
                            os_locked=bool(row.get("os_locked", False)),
                            read=bool(row.get("read", False)),
                        )
                    )
            return items
        except Exception:
            return []

    def _save(self) -> None:
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            [asdict(item) for item in self._incidents],
            indent=2,
            ensure_ascii=False,
        )
        fd, tmp_name = tempfile.mkstemp(
            prefix=".incidents_", suffix=".tmp", dir=str(self.evidence_dir)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.index_path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    def allocate_photo_path(self, incident_id: str) -> Path:
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return self.photos_dir / f"intruder_{stamp}_{incident_id[:8]}.jpg"

    def start_incident(self, trigger_reason: str) -> IntruderIncident:
        inc = IntruderIncident(
            id=uuid.uuid4().hex[:12],
            timestamp_iso=datetime.now().isoformat(timespec="seconds"),
            trigger_reason=trigger_reason,
            photo_path=None,
            tamper_events=[],
            os_locked=False,
            read=False,
        )
        self._incidents.insert(0, inc)
        self._save()
        return inc

    def _find(self, incident_id: str) -> IntruderIncident | None:
        for inc in self._incidents:
            if inc.id == incident_id:
                return inc
        return None

    def append_tamper(self, incident_id: str, desc: str) -> None:
        inc = self._find(incident_id)
        if inc is None:
            return
        stamp = datetime.now().strftime("%H:%M:%S")
        inc.tamper_events.append(f"[{stamp}] {desc}")
        self._save()

    def attach_photo(self, incident_id: str, photo_path: str | Path) -> None:
        inc = self._find(incident_id)
        if inc is None:
            return
        inc.photo_path = str(photo_path)
        self._save()

    def mark_os_locked(self, incident_id: str) -> None:
        inc = self._find(incident_id)
        if inc is None:
            return
        inc.os_locked = True
        self._save()

    def list_incidents(self) -> list[IntruderIncident]:
        return list(self._incidents)

    def get_unread_incidents(self) -> list[IntruderIncident]:
        return [inc for inc in self._incidents if not inc.read]

    def unread_count(self) -> int:
        return sum(1 for inc in self._incidents if not inc.read)

    def mark_all_read(self) -> None:
        changed = False
        for inc in self._incidents:
            if not inc.read:
                inc.read = True
                changed = True
        if changed:
            self._save()

    def delete_incident(self, incident_id: str) -> None:
        target = self._find(incident_id)
        if target is None:
            return
        if target.photo_path:
            try:
                Path(target.photo_path).unlink(missing_ok=True)
            except OSError:
                pass
        self._incidents = [inc for inc in self._incidents if inc.id != incident_id]
        self._save()

    def clear_all(self) -> None:
        for inc in self._incidents:
            if inc.photo_path:
                try:
                    Path(inc.photo_path).unlink(missing_ok=True)
                except OSError:
                    pass
        self._incidents = []
        self._save()
