"""Run log: kept in memory for live streaming and written to a file at the end.

Rule: log messages describe steps and counts — never the original (sensitive) values.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Dict, List


class LogBus:
    def __init__(self) -> None:
        self._entries: List[Dict] = []
        self._lock = threading.Lock()

    def log(self, msg: str, level: str = "info") -> None:
        with self._lock:
            self._entries.append(
                {"i": len(self._entries), "t": time.strftime("%H:%M:%S"), "level": level, "msg": msg}
            )

    def info(self, msg: str) -> None:
        self.log(msg, "info")

    def ok(self, msg: str) -> None:
        self.log(msg, "ok")

    def warn(self, msg: str) -> None:
        self.log(msg, "warn")

    def error(self, msg: str) -> None:
        self.log(msg, "error")

    def since(self, index: int) -> List[Dict]:
        with self._lock:
            return list(self._entries[index:])

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            lines = [f"{e['t']} [{e['level'].upper():5}] {e['msg']}" for e in self._entries]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
