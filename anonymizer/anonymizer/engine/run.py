"""A run: scan a folder, detect entities, let the user review, then write anonymized copies."""

from __future__ import annotations

import csv
import re
import threading
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .. import scanner
from ..adapters import PLANNED, adapter_for
from ..adapters.base import Adapter, ExtractedDoc, Replacement, SkipFile
from ..config import CASE_SENSITIVE_TYPES, LANGUAGE_NAMES, PATTERN_THRESHOLD, REPORTS_DIRNAME
from .logbus import LogBus

# Run states
CREATED, ANALYZING, REVIEW, APPLYING, DONE, FAILED = "created", "analyzing", "review", "applying", "done", "failed"


@dataclass
class RunConfig:
    source: str
    target: str
    languages: List[str]
    entities: List[str]
    threshold: float
    default_mode: str = "replaced"     # tag | numbered | replaced | custom
    default_custom: str = ""
    conflict: str = "overwrite"        # overwrite | skip | number
    hidden_data: Dict[str, bool] = field(default_factory=dict)
    name_parts: bool = True            # also look for first names / surnames separately
    start_state: str = "approve"       # review starts with every value: approve | reject | pending
    use_saved: bool = True             # apply saved lists, rules and per-type thresholds; learn from decisions


@dataclass
class FileItem:
    id: str
    source: Path
    rel: str
    target: Path
    adapter: Optional[Adapter]
    status: str = "pending"            # pending | analyzed | unsupported | error | written | skipped
    language: str = ""
    error: str = ""
    doc: Optional[ExtractedDoc] = None
    counts: Dict[str, int] = field(default_factory=dict)
    written_to: str = ""


@dataclass
class Occurrence:
    id: str
    file_id: str
    segment: int
    start: int
    end: int
    entity_type: str
    score: float
    source: str                        # detected | propagated | name-part | metadata | rule | list | manual
    included: bool = True


@dataclass
class Group:
    id: str
    key: str
    value: str
    entity_type: str
    occurrence_ids: List[str] = field(default_factory=list)
    max_score: float = 0.0
    status: str = "pending"            # pending | approve | reject
    mode: str = "default"              # default | tag | numbered | replaced | custom
    custom: str = ""
    auto: str = ""                     # why it was pre-decided: "always-replace list", "rule: …", …
    remember: bool = False             # save the decision to the allow/deny list


NAME_PARTICLES = {"de", "van", "der", "den", "het", "ter", "ten", "te", "op", "in", "'t", "von", "zu",
                  "la", "le", "du", "di", "da", "del", "dos", "el", "al", "bin", "ibn", "dr", "dr.", "mr", "mr.",
                  "mrs", "mrs.", "ms", "ms.", "mw", "mw.", "dhr", "dhr."}


def name_parts(value: str) -> List[str]:
    """Separate parts of a full name: surname with particles ("de Vries") and single names."""
    words = value.split()
    if len(words) < 2:
        return []
    parts = []
    idx = next((i for i, w in enumerate(words[1:], 1) if w.lower() in NAME_PARTICLES), None)
    if idx is not None and idx < len(words) - 1:
        parts.append(" ".join(words[idx:]))
    for w in words:
        if len(w) >= 3 and w[0].isupper() and w.lower() not in NAME_PARTICLES and w.replace("-", "").isalpha():
            parts.append(w)
    return [p for p in dict.fromkeys(parts) if p != value]


def normalize(value: str) -> str:
    return " ".join(value.split()).casefold()


def _new_id() -> str:
    return uuid.uuid4().hex[:10]


class Run:
    def __init__(self, config: RunConfig):
        self.id = _new_id()
        self.created = time.strftime("%Y%m%d-%H%M%S")
        self.config = config
        self.state = CREATED
        self.log = LogBus()
        self.files: List[FileItem] = []
        self.occurrences: Dict[str, Occurrence] = {}
        self.groups: Dict[str, Group] = {}
        self.progress = {"done": 0, "total": 0}
        self.report_dir: Optional[Path] = None
        self.summary: Dict = {}
        self._lock = threading.RLock()
        self._index: Dict[tuple, List[str]] = defaultdict(list)  # (file_id, segment) -> occurrence ids

    # ------------------------------------------------------------------ helpers
    @property
    def source_root(self) -> Path:
        return Path(self.config.source).expanduser().resolve()

    @property
    def target_root(self) -> Path:
        return Path(self.config.target).expanduser().resolve()

    def file_by_id(self, fid: str) -> FileItem:
        return next(f for f in self.files if f.id == fid)

    def analyzed_files(self) -> List[FileItem]:
        return [f for f in self.files if f.status == "analyzed"]

    def _add_occurrence(self, file_id, segment, start, end, entity_type, score, source, value) -> None:
        occ = Occurrence(_new_id(), file_id, segment, start, end, entity_type, score, source)
        self.occurrences[occ.id] = occ
        self._index[(file_id, segment)].append(occ.id)
        key = normalize(value)
        group = next((g for g in self.groups.values() if g.key == key), None)
        if group is None:
            group = Group(id=_new_id(), key=key, value=" ".join(value.split()), entity_type=entity_type)
            self.groups[group.id] = group
        group.occurrence_ids.append(occ.id)
        if score > group.max_score:
            group.max_score = score
            if source == "detected":
                group.entity_type = entity_type  # type of the most confident detection
        if source == "manual":
            group.status = "approve"
        return group

    def _remove_occurrence(self, oid: str) -> None:
        occ = self.occurrences.pop(oid)
        self._index[(occ.file_id, occ.segment)].remove(oid)
        for g in list(self.groups.values()):
            if oid in g.occurrence_ids:
                g.occurrence_ids.remove(oid)
                if not g.occurrence_ids:
                    del self.groups[g.id]
                else:
                    g.max_score = max(self.occurrences[o].score for o in g.occurrence_ids)

    # ------------------------------------------------------------------ step 1+2: scan & analyze
    def scan_and_analyze(self) -> None:
        try:
            self.state = ANALYZING
            self._scan()
            self._analyze()
            self.apply_saved()
            self.propagate()
            self.decide_initial()
            n_groups, n_occ = len(self.groups), len(self.occurrences)
            self.log.ok(f"Analysis complete: {n_occ} occurrences of {n_groups} unique values. Waiting for review.")
            self.state = REVIEW
        except Exception as exc:  # pragma: no cover - surfaced in UI
            self.log.error(f"Run failed: {exc}")
            self.state = FAILED

    def _scan(self) -> None:
        cfg = self.config
        self.log.info(f"Scanning source folder (with subfolders): {self.source_root}")
        self.log.info(f"Target folder: {self.target_root}")
        used_targets: set = set()
        for path in scanner.scan(self.source_root, self.target_root):
            adapter = adapter_for(path)
            rel = str(path.relative_to(self.source_root))
            out_name = adapter.output_name(path) if adapter else path.name
            target = scanner.target_path(self.source_root, self.target_root, path, out_name)
            n = 2
            while adapter and target in used_targets:   # e.g. report.doc and report.docx
                target = target.with_name(f"{Path(out_name).stem} ({n}){Path(out_name).suffix}")
                n += 1
            if adapter:
                if target.name != out_name:
                    self.log.warn(f"{rel}: output name already used in this run, will be written as {target.name}")
                used_targets.add(target)
            item = FileItem(id=_new_id(), source=path, rel=rel, adapter=adapter, target=target)
            if adapter is None:
                item.status = "unsupported"
                planned = PLANNED.get(path.suffix.lower())
                why = f"planned for {planned}" if planned else "format not supported"
                self.log.warn(f"Skipped {rel} ({path.suffix or 'no extension'}: {why})")
            self.files.append(item)
        supported = [f for f in self.files if f.adapter]
        self.log.info(f"Found {len(self.files)} files, {len(supported)} in a supported format.")
        langs = ", ".join(LANGUAGE_NAMES.get(l, l) for l in cfg.languages)
        self.log.info(f"Languages: {langs} · threshold {cfg.threshold:.2f} · {len(cfg.entities)} entity types")

    def _analyze(self) -> None:
        from .analyzer import analyze_text, get_analyzer
        from .language import detect_language

        todo = [f for f in self.files if f.adapter]
        self.progress = {"done": 0, "total": len(todo)}
        if not todo:
            return
        self.log.info("Loading language models (first run can take a minute)…")
        _, models = get_analyzer()
        self.log.info("Models: " + ", ".join(f"{l}={m}" for l, m in models.items()))
        languages = [l for l in self.config.languages if l in models]
        missing = [l for l in self.config.languages if l not in models]
        for l in missing:
            self.log.warn(f"No spaCy model installed for {LANGUAGE_NAMES.get(l, l)} — language ignored.")
        if not languages:
            raise RuntimeError("None of the selected languages has an installed model.")
        overrides = self._store().data.thresholds if self.config.use_saved else {}
        overrides = {t: v for t, v in overrides.items() if t in self.config.entities}
        if overrides:
            self.log.info("Per-type thresholds: " + ", ".join(f"{t} {v:.2f}" for t, v in sorted(overrides.items())))
        floor = min([self.config.threshold, PATTERN_THRESHOLD, *overrides.values()])
        pattern_threshold = min(PATTERN_THRESHOLD, self.config.threshold)

        for item in todo:
            try:
                item.doc = item.adapter.extract(item.source, self.config.hidden_data)
                sample = "".join(item.doc.segments)[:5000]
                item.language = detect_language(sample, languages)
                counts: Counter = Counter()
                for idx, seg in enumerate(item.doc.segments):
                    if not seg.strip():
                        continue
                    for c in analyze_text(seg, item.language, self.config.entities, floor):
                        # The run threshold is for the language model; patterns/checksums have their own scale.
                        needed = overrides.get(c.entity_type, self.config.threshold if c.ner else pattern_threshold)
                        if c.score < needed:
                            continue
                        self._add_occurrence(item.id, idx, c.start, c.end, c.entity_type, c.score,
                                             "detected", seg[c.start:c.end])
                        counts[c.entity_type] += 1
                item.status = "analyzed"
                detail = ", ".join(f"{t} {n}" for t, n in counts.most_common()) or "none"
                self.log.info(f"Analyzed {item.rel} [{item.language}] — {sum(counts.values())} entities ({detail})")
                for note in item.doc.notes:
                    if note.startswith("WARNING"):
                        self.log.warn(f"  {item.rel}: {note[len('WARNING '):]}")
                    else:
                        self.log.info(f"  {item.rel}: {note}")
            except SkipFile as exc:
                item.status, item.error = "skipped", str(exc)
                self.log.warn(f"Skipped {item.rel}: {exc}")
            except Exception as exc:
                item.status, item.error = "error", str(exc)
                self.log.error(f"Could not read {item.rel}: {exc}")
            self.progress["done"] += 1

        hints = list(dict.fromkeys(h for f in self.analyzed_files() for h in f.doc.hints))
        if hints:
            found = sum(self._add_hits(h, "PERSON", 0.9, "metadata", case_sensitive=False) for h in hints)
            self.log.info(f"Author names from document metadata: {len(hints)} names, {found} occurrences in the text.")

    # ------------------------------------------------------------------ propagation & manual
    def _find_all(self, value: str, case_sensitive: bool, loose_particles: bool = False) -> List[tuple]:
        """(file_id, segment, start, end) of whole-word occurrences of value in all analyzed files."""
        words = value.split()
        if not words:
            return []
        parts = []
        for w in words:
            esc = re.escape(w)
            loose = not case_sensitive or (loose_particles and w.lower() in NAME_PARTICLES)
            parts.append(f"(?i:{esc})" if loose else esc)
        pattern = re.compile(r"(?<!\w)" + r"\s+".join(parts) + r"(?!\w)")
        hits = []
        for item in self.analyzed_files():
            for idx, seg in enumerate(item.doc.segments):
                for m in pattern.finditer(seg):
                    hits.append((item.id, idx, m.start(), m.end()))
        return hits

    def _add_hits(self, value, entity_type, score, source, case_sensitive, loose_particles=False) -> int:
        hits = self._find_all(value, case_sensitive, loose_particles)
        return len(self._add_spans(hits, entity_type, score, source, value if source == "manual" else None))

    def _add_spans(self, hits, entity_type, score, source, value=None) -> List[Group]:
        """Add occurrences at the given spans. A hit that fully covers shorter, non-manual
        occurrences replaces them (e.g. "Emily Clarke" over a detected "Clarke").
        Returns the group of every added occurrence."""
        groups = []
        for fid, idx, s, e in hits:
            overlapping = [self.occurrences[o] for o in self._index[(fid, idx)]
                           if not (e <= self.occurrences[o].start or s >= self.occurrences[o].end)]
            if overlapping:
                covers = all(o.start >= s and o.end <= e and (o.end - o.start) < (e - s) and o.source != "manual"
                             for o in overlapping)
                if not covers:
                    continue
                for o in overlapping:
                    self._remove_occurrence(o.id)
            seg = self.file_by_id(fid).doc.segments[idx]
            groups.append(self._add_occurrence(fid, idx, s, e, entity_type, score, source, value or seg[s:e]))
        return groups

    def propagate(self) -> None:
        """Find each detected value also where the model missed it, plus (optionally)
        the separate first names / surnames of detected persons."""
        with self._lock:
            added = 0
            for g in sorted(self.groups.values(), key=lambda g: -len(g.value)):
                if len(g.value) < 2 or g.id not in self.groups:
                    continue
                added += self._add_hits(g.value, g.entity_type, g.max_score, "propagated",
                                        g.entity_type in CASE_SENSITIVE_TYPES)
            if added:
                self.log.info(f"Propagation: {added} extra occurrences of already detected values found.")
            if self.config.name_parts:
                persons = [g for g in self.groups.values() if g.entity_type == "PERSON"]
                candidates = {}
                for g in persons:
                    for part in name_parts(g.value):
                        candidates.setdefault(part, round(g.max_score * 0.8, 2))
                n = 0
                for part in sorted(candidates, key=len, reverse=True):
                    n += self._add_hits(part, "PERSON", candidates[part], "name-part",
                                        case_sensitive=True, loose_particles=True)
                if n:
                    self.log.info(f"Name parts: {n} occurrences of separate first names / surnames found.")

    # ------------------------------------------------------------------ saved lists & rules
    @staticmethod
    def _store():
        from ..store import get_store

        return get_store()

    def apply_saved(self) -> None:
        """Before propagation: 'replace' rules and the always-replace list add occurrences."""
        if not self.config.use_saved:
            return
        store = self._store()
        with self._lock:
            for rule in store.active_rules("replace"):
                rx = rule.compiled()
                hits = [(f.id, i, m.start(), m.end()) for f in self.analyzed_files()
                        for i, seg in enumerate(f.doc.segments) for m in rx.finditer(seg) if m.end() > m.start()]
                groups = self._add_spans(hits, rule.type, 1.0, "rule")
                for g in groups:
                    g.status, g.auto = "approve", f"rule: {rule.name}"
                if hits:
                    self.log.info(f"Rule “{rule.name}”: {len(groups)} matches.")
            found = 0
            for entry in store.data.deny:
                etype = entry.type if entry.type != "*" else "CUSTOM"
                hits = self._find_all(entry.value, case_sensitive=False)
                groups = self._add_spans(hits, etype, 1.0, "list")
                for g in groups:
                    g.status, g.auto = "approve", "always-replace list"
                found += len(groups)
            if store.data.deny:
                self.log.info(f"Always-replace list: {len(store.data.deny)} values, {found} occurrences found.")

    def decide_initial(self) -> None:
        """After propagation: pre-decide values from the saved lists and ignore-rules;
        everything else starts in the chosen start state."""
        store = self._store() if self.config.use_saved else None
        ignore_rules = [(r, r.compiled()) for r in store.active_rules("ignore")] if store else []
        counts = Counter()
        for g in self.groups.values():
            if g.auto or g.status == "approve" and any(self.occurrences[o].source == "manual" for o in g.occurrence_ids):
                continue
            if store and store.find("deny", g.value, g.entity_type):
                g.status, g.auto = "approve", "always-replace list"
            elif store and store.find("allow", g.value, g.entity_type):
                g.status, g.auto = "reject", "never-replace list"
            elif (rule := next((r for r, rx in ignore_rules if rx.fullmatch(g.value)), None)) is not None:
                g.status, g.auto = "reject", f"ignore rule: {rule.name}"
            else:
                g.status = self.config.start_state if self.config.start_state in ("approve", "reject") else "pending"
                continue
            counts[g.status] += 1
        if counts:
            self.log.info(f"Saved lists and rules decided {sum(counts.values())} values "
                          f"({counts['approve']} replace, {counts['reject']} keep).")
        start = {"approve": "ticked (replace)", "reject": "unticked (keep)"}.get(self.config.start_state, "undecided")
        self.log.info(f"Review starts with all other values {start}.")

    def add_manual(self, value: str, entity_type: str) -> int:
        value = value.strip()
        if not value:
            return 0
        with self._lock:
            added = self._add_hits(value, entity_type, 1.0, "manual", case_sensitive=False)
            self.log.info(f"Manual entity ({entity_type}) added: {added} occurrences.")
            return added

    # ------------------------------------------------------------------ step 3: apply
    def set_decisions(self, groups: List[Dict], excluded: List[str]) -> None:
        with self._lock:
            for d in groups:
                g = self.groups.get(d.get("id"))
                if g is None:
                    continue
                if d.get("status") in ("pending", "approve", "reject"):
                    g.status = d["status"]
                new_type = str(d.get("type") or "").strip().upper()
                if re.fullmatch(r"[A-Z][A-Z0-9_]{1,39}", new_type):
                    g.entity_type = new_type
                if d.get("mode") in ("default", "tag", "numbered", "replaced", "custom"):
                    g.mode = d["mode"]
                g.custom = str(d.get("custom", g.custom))
                g.remember = bool(d.get("remember", False))
            excluded_set = set(excluded)
            for o in self.occurrences.values():
                o.included = o.id not in excluded_set

    def pending_count(self) -> int:
        return sum(1 for g in self.groups.values() if g.status == "pending")

    def replacement_texts(self) -> Dict[str, str]:
        """Replacement text per approved group. Numbering follows first appearance."""
        order = {f.id: i for i, f in enumerate(self.files)}

        def first_pos(g: Group):
            occs = [self.occurrences[o] for o in g.occurrence_ids]
            return min((order[o.file_id], o.segment, o.start) for o in occs) if occs else (0, 0, 0)

        counters: Counter = Counter()
        texts = {}
        for g in sorted((g for g in self.groups.values() if g.status == "approve"), key=first_pos):
            mode = self.config.default_mode if g.mode == "default" else g.mode
            if mode == "numbered":
                counters[g.entity_type] += 1
                texts[g.id] = f"<{g.entity_type}_{counters[g.entity_type]}>"
            elif mode == "replaced":
                texts[g.id] = "<replaced>"
            elif mode == "custom":
                custom = g.custom if g.mode == "custom" else self.config.default_custom
                texts[g.id] = custom or "<replaced>"
            else:
                texts[g.id] = f"<{g.entity_type}>"
        return texts

    def apply(self) -> None:
        try:
            self.state = APPLYING
            texts = self.replacement_texts()
            group_of = {oid: g for g in self.groups.values() for oid in g.occurrence_ids}
            per_file: Dict[str, Dict[int, List[Replacement]]] = defaultdict(lambda: defaultdict(list))
            per_file_counts: Dict[str, Counter] = defaultdict(Counter)
            for o in self.occurrences.values():
                g = group_of[o.id]
                if o.included and g.id in texts:
                    per_file[o.file_id][o.segment].append(Replacement(o.start, o.end, texts[g.id]))
                    per_file_counts[o.file_id][g.entity_type] += 1

            self._learn()
            todo = self.analyzed_files()
            self.progress = {"done": 0, "total": len(todo)}
            options = self.config.hidden_data
            self.log.info(f"Writing {len(todo)} anonymized files…")
            for item in todo:
                try:
                    dest = scanner.resolve_conflict(item.target, self.config.conflict)
                    if dest is None:
                        item.status = "skipped"
                        self.log.warn(f"Skipped {item.rel}: output already exists")
                    else:
                        notes = item.adapter.write(item.doc, dest, per_file[item.id], options)
                        item.counts = dict(per_file_counts[item.id])
                        item.status = "written"
                        item.written_to = str(dest.relative_to(self.target_root))
                        n = sum(item.counts.values())
                        extra = f" ({'; '.join(notes)})" if notes else ""
                        self.log.ok(f"Wrote {item.written_to} — {n} replacements{extra}")
                except Exception as exc:
                    item.status, item.error = "error", str(exc)
                    self.log.error(f"Failed to write {item.rel}: {exc}")
                self.progress["done"] += 1

            written = sum(1 for f in self.files if f.status == "written")
            total_reps = sum(sum(f.counts.values()) for f in self.files)
            self.summary = {
                "written": written,
                "skipped": sum(1 for f in self.files if f.status in ("skipped", "unsupported")),
                "errors": sum(1 for f in self.files if f.status == "error"),
                "replacements": total_reps,
            }
            self._write_report()
            self.log.ok(f"Done: {written} files written, {total_reps} replacements. Report: {self.report_dir}")
            self.state = DONE
        except Exception as exc:  # pragma: no cover
            self.log.error(f"Run failed: {exc}")
            self.state = FAILED
        finally:
            if self.report_dir:
                self.log.write(self.report_dir / f"run_{self.created}.log")

    def _learn(self) -> None:
        """Save 'remember' decisions to the lists and count decisions per type and score band."""
        if not self.config.use_saved:
            return
        store = self._store()
        remembered = Counter()
        for g in self.groups.values():
            if g.remember and g.status in ("approve", "reject"):
                kind = "deny" if g.status == "approve" else "allow"
                if store.add(kind, g.value, g.entity_type, source="review", save=False):
                    remembered[kind] += 1
        decisions = []
        for g in self.groups.values():
            if g.auto or g.status not in ("approve", "reject"):
                continue
            sources = {self.occurrences[o].source for o in g.occurrence_ids}
            if "detected" in sources:          # only model detections say something about the model
                decisions.append((g.entity_type, g.max_score, g.status == "approve"))
        store.record(decisions)               # also saves the remembered entries
        if remembered:
            self.log.info(f"Remembered: {remembered['deny']} to always-replace, {remembered['allow']} to never-replace list.")

    def _write_report(self) -> None:
        self.report_dir = self.target_root / REPORTS_DIRNAME
        self.report_dir.mkdir(parents=True, exist_ok=True)
        path = self.report_dir / f"run_{self.created}.csv"
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["source_file", "output_file", "status", "language", "replacements", "per_entity_type", "error"])
            for f in self.files:
                w.writerow([
                    f.rel, f.written_to, f.status, f.language, sum(f.counts.values()),
                    "; ".join(f"{t}:{n}" for t, n in sorted(f.counts.items())), f.error,
                ])

    # ------------------------------------------------------------------ views for the UI
    def status_view(self) -> Dict:
        return {"id": self.id, "state": self.state, "progress": self.progress,
                "pending": self.pending_count(), "summary": self.summary,
                "report_dir": str(self.report_dir) if self.report_dir else ""}

    def review_view(self, context: int = 60) -> Dict:
        files = {f.id: f for f in self.files}
        groups = []
        for g in self.groups.values():
            occs = []
            for oid in g.occurrence_ids:
                o = self.occurrences[oid]
                seg = files[o.file_id].doc.segments[o.segment]
                occs.append({
                    "id": o.id, "file": files[o.file_id].rel, "where": files[o.file_id].doc.label(o.segment),
                    "score": round(o.score, 2),
                    "source": o.source, "included": o.included,
                    "before": " ".join(seg[max(0, o.start - context):o.start].split()),
                    "match": seg[o.start:o.end],
                    "after": " ".join(seg[o.end:o.end + context].split()),
                })
            groups.append({
                "id": g.id, "value": g.value, "type": g.entity_type, "score": round(g.max_score, 2),
                "status": g.status, "mode": g.mode, "custom": g.custom, "auto": g.auto, "remember": g.remember,
                "count": len(occs), "files": len({o["file"] for o in occs}), "occurrences": occs,
            })
        groups.sort(key=lambda g: (g["type"], -g["count"], g["value"].casefold()))
        return {
            "groups": groups,
            "default_mode": self.config.default_mode,
            "default_custom": self.config.default_custom,
            "files_analyzed": len(self.analyzed_files()),
            "state": self.state,
        }


RUNS: Dict[str, Run] = {}
