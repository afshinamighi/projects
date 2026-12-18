"""Saved lists, rules and learning statistics — kept on this computer only.

  allow  ("never replace")  values that are not personal data (e.g. "Intake", your organisation)
  deny   ("always replace") values that must always be replaced (e.g. names of clients)
  rules  regular expressions that replace matches (e.g. EMP-\\d{6}) or ignore them
  stats  per entity type: how often detections were approved / rejected, per score band
         (counts only — no values), used to suggest per-type thresholds
  thresholds  per entity type overrides of the run's confidence threshold

Stored as JSON in the user's application-data folder (never in the project folder).
The deny list contains real personal data: the file is only readable by the user.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

TYPE_RX = re.compile(r"^[A-Z][A-Z0-9_]{1,39}$")
ANY_TYPE = "*"
KINDS = ("allow", "deny")
MAX_PATTERN = 500
MAX_IMPORT_ROWS = 20_000
BANDS = 10                     # score bands of 0.1 for the statistics
HEADER_WORDS = {"value", "values", "waarde", "item", "items", "name", "naam", "term", "text", "tekst"}


def data_dir() -> Path:
    if os.environ.get("ANONYMIZER_DATA_DIR"):
        return Path(os.environ["ANONYMIZER_DATA_DIR"]).expanduser()
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "anonymizer"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "anonymizer"
    return Path(os.environ.get("XDG_DATA_HOME", home / ".local" / "share")) / "anonymizer"


def normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


def clean_type(value: Optional[str], default: str) -> str:
    t = (value or "").strip().upper().replace(" ", "_")
    if t in ("", "ANY", ANY_TYPE):
        return default
    return t if TYPE_RX.match(t) else default


@dataclass
class Entry:
    value: str
    type: str = ANY_TYPE
    added: str = ""
    source: str = "manual"          # manual | review | csv

    @property
    def key(self) -> Tuple[str, str]:
        return normalize(self.value), self.type

    def matches(self, value: str, entity_type: str) -> bool:
        return normalize(value) == self.key[0] and self.type in (ANY_TYPE, entity_type)


@dataclass
class Rule:
    id: str
    name: str
    pattern: str
    type: str = "CUSTOM"
    action: str = "replace"         # replace | ignore
    case_insensitive: bool = False
    enabled: bool = True

    def compiled(self) -> "re.Pattern":
        return re.compile(self.pattern, re.IGNORECASE if self.case_insensitive else 0)


def validate_pattern(pattern: str, case_insensitive: bool = False) -> "re.Pattern":
    if not pattern or len(pattern) > MAX_PATTERN:
        raise ValueError(f"Pattern must be 1–{MAX_PATTERN} characters.")
    try:
        rx = re.compile(pattern, re.IGNORECASE if case_insensitive else 0)
    except re.error as exc:
        raise ValueError(f"Invalid regular expression: {exc}")
    if rx.fullmatch(""):
        raise ValueError("This pattern also matches empty text; make it more specific.")
    return rx


@dataclass
class Data:
    allow: List[Entry] = field(default_factory=list)
    deny: List[Entry] = field(default_factory=list)
    rules: List[Rule] = field(default_factory=list)
    stats: Dict[str, Dict[str, List[int]]] = field(default_factory=dict)
    thresholds: Dict[str, float] = field(default_factory=dict)


class Store:
    def __init__(self, path: Optional[Path] = None):
        self.path = path or data_dir() / "lists.json"
        self._lock = threading.RLock()
        self.data = self._load()

    # ------------------------------------------------------------------ persistence
    def _load(self) -> Data:
        if not self.path.exists():
            return Data()
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return Data(
            allow=[Entry(**e) for e in raw.get("allow", [])],
            deny=[Entry(**e) for e in raw.get("deny", [])],
            rules=[Rule(**r) for r in raw.get("rules", [])],
            stats=raw.get("stats", {}),
            thresholds={k: float(v) for k, v in raw.get("thresholds", {}).items()},
        )

    def save(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(asdict(self.data), indent=1, ensure_ascii=False), encoding="utf-8")
            try:
                os.chmod(tmp, 0o600)       # only the user can read it (deny list holds names)
            except OSError:
                pass
            os.replace(tmp, self.path)

    def reload(self) -> None:
        with self._lock:
            self.data = self._load()

    # ------------------------------------------------------------------ lists
    def entries(self, kind: str) -> List[Entry]:
        if kind not in KINDS:
            raise ValueError("kind must be 'allow' or 'deny'")
        return getattr(self.data, kind)

    def add(self, kind: str, value: str, entity_type: str = ANY_TYPE, source: str = "manual",
            save: bool = True) -> bool:
        value = " ".join((value or "").split())
        if not value:
            return False
        default = ANY_TYPE if kind == "allow" else "CUSTOM"
        entry = Entry(value=value, type=clean_type(entity_type, default),
                      added=time.strftime("%Y-%m-%d"), source=source)
        with self._lock:
            items = self.entries(kind)
            if any(e.key == entry.key for e in items):
                return False
            items.append(entry)
            # A value cannot be on both lists: the newest decision wins.
            other = self.entries("deny" if kind == "allow" else "allow")
            other[:] = [e for e in other if e.key[0] != entry.key[0]]
            if save:
                self.save()
            return True

    def remove(self, kind: str, value: str, entity_type: str) -> bool:
        key = (normalize(value), entity_type)
        with self._lock:
            items = self.entries(kind)
            before = len(items)
            items[:] = [e for e in items if e.key != key]
            self.save()
            return len(items) < before

    def clear(self, kind: str) -> None:
        with self._lock:
            self.entries(kind).clear()
            self.save()

    def find(self, kind: str, value: str, entity_type: str) -> Optional[Entry]:
        """Allow list: type must match (or the entry is for any type).
        Deny list: any type — a value that must be replaced is replaced whatever the model called it."""
        if kind == "deny":
            key = normalize(value)
            return next((e for e in self.data.deny if e.key[0] == key), None)
        return next((e for e in self.entries(kind) if e.matches(value, entity_type)), None)

    def import_csv(self, kind: str, text: str, default_type: str) -> Tuple[int, int]:
        """First column = value, optional second column = entity type. Comma, semicolon
        or tab separated; a header row is skipped. Returns (added, skipped)."""
        text = text.lstrip("\ufeff")
        lines = [l for l in text.splitlines()[:50] if l.strip()]
        # The separator that appears on the most lines (Excel in Dutch uses ';').
        delimiter = max(",;\t", key=lambda d: (sum(d in l for l in lines), d == ","))
        added = skipped = 0
        default = clean_type(default_type, ANY_TYPE if kind == "allow" else "CUSTOM")
        with self._lock:
            for i, row in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter)):
                if i >= MAX_IMPORT_ROWS:
                    break
                if not row or not row[0].strip():
                    continue
                if i == 0 and row[0].strip().lower() in HEADER_WORDS:
                    continue
                etype = clean_type(row[1] if len(row) > 1 else "", default)
                if self.add(kind, row[0], etype, source="csv", save=False):
                    added += 1
                else:
                    skipped += 1
            self.save()
        return added, skipped

    def export_csv(self, kind: str) -> str:
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["value", "type"])
        for e in self.entries(kind):
            w.writerow([e.value, "any" if e.type == ANY_TYPE else e.type])
        return out.getvalue()

    # ------------------------------------------------------------------ rules
    def add_rule(self, name: str, pattern: str, entity_type: str, action: str, case_insensitive: bool) -> Rule:
        validate_pattern(pattern, case_insensitive)
        if action not in ("replace", "ignore"):
            raise ValueError("action must be 'replace' or 'ignore'")
        rule = Rule(id=uuid.uuid4().hex[:8], name=(name or pattern)[:80], pattern=pattern,
                    type=clean_type(entity_type, "CUSTOM"), action=action, case_insensitive=case_insensitive)
        with self._lock:
            self.data.rules.append(rule)
            self.save()
        return rule

    def set_rule(self, rule_id: str, enabled: Optional[bool] = None, delete: bool = False) -> None:
        with self._lock:
            if delete:
                self.data.rules = [r for r in self.data.rules if r.id != rule_id]
            else:
                for r in self.data.rules:
                    if r.id == rule_id and enabled is not None:
                        r.enabled = enabled
            self.save()

    def active_rules(self, action: str) -> List[Rule]:
        return [r for r in self.data.rules if r.enabled and r.action == action]

    # ------------------------------------------------------------------ learning
    def record(self, decisions: List[Tuple[str, float, bool]]) -> None:
        """decisions: (entity_type, score, approved). Only counts per score band are kept."""
        if not decisions:
            return
        with self._lock:
            for etype, score, approved in decisions:
                bands = self.data.stats.setdefault(etype, {"approved": [0] * BANDS, "rejected": [0] * BANDS})
                band = min(BANDS - 1, max(0, int(score * BANDS)))
                bands["approved" if approved else "rejected"][band] += 1
            self.save()

    def reset_stats(self) -> None:
        with self._lock:
            self.data.stats = {}
            self.save()

    def set_threshold(self, entity_type: str, value: Optional[float]) -> None:
        with self._lock:
            if value is None:
                self.data.thresholds.pop(entity_type, None)
            else:
                self.data.thresholds[entity_type] = round(max(0.0, min(1.0, float(value))), 2)
            self.save()

    def suggestions(self, base_threshold: Optional[float] = None) -> List[Dict]:
        """Per type: decision counts and, when the data supports it, a suggested threshold
        that drops most rejected detections while keeping almost all approved ones.
        Only thresholds above the one already in use are suggested."""
        from .config import CASE_SENSITIVE_TYPES, DEFAULT_THRESHOLD, PATTERN_THRESHOLD

        out = []
        for etype, bands in sorted(self.data.stats.items()):
            model_type = etype in CASE_SENSITIVE_TYPES or etype == "DATE_TIME"
            base = base_threshold if base_threshold is not None else (
                DEFAULT_THRESHOLD if model_type else PATTERN_THRESHOLD)
            app, rej = bands["approved"], bands["rejected"]
            n_app, n_rej = sum(app), sum(rej)
            row = {"type": etype, "approved": n_app, "rejected": n_rej,
                   "threshold": self.data.thresholds.get(etype), "suggested": None, "reason": ""}
            if n_app + n_rej >= 20 and n_rej >= 10:
                for band in range(1, BANDS):
                    rej_below, app_below = sum(rej[:band]), sum(app[:band])
                    if rej_below >= 0.6 * n_rej and app_below <= 0.05 * max(n_app, 1):
                        t = band / BANDS
                        if t > (row["threshold"] or base):
                            row["suggested"] = t
                            row["reason"] = (f"would skip {rej_below} of {n_rej} rejected and "
                                             f"{app_below} of {n_app} approved detections")
                        break
                if row["suggested"] is None and n_rej >= 0.8 * (n_app + n_rej):
                    row["reason"] = "mostly rejected at all scores — consider unticking this type for new runs"
            out.append(row)
        return out

    def summary(self) -> Dict[str, int]:
        return {"allow": len(self.data.allow), "deny": len(self.data.deny),
                "rules": len([r for r in self.data.rules if r.enabled])}

    def as_json(self) -> Dict:
        d = asdict(self.data)
        d.pop("stats")
        d["suggestions"] = self.suggestions()
        d["path"] = str(self.path)
        return d


_store: Optional[Store] = None


def get_store() -> Store:
    global _store
    if _store is None or (_store.path != data_dir() / "lists.json"):
        _store = Store()
    return _store
