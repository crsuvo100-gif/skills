from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


SK_DB = Path(__file__).resolve().parent / "sk_db"


@dataclass(slots=True)
class SkillEntry:
    category: str
    skill: str
    name: str
    description: str
    path: str  # relative path within sk_db

    @property
    def full_name(self) -> str:
        return f"{self.category}/{self.skill}"


def _parse_frontmatter(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    if not text.startswith("---"):
        return meta
    end = text.find("\n---", 3)
    if end == -1:
        return meta
    block = text[3:end]
    for line in block.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')
    return meta


class SkillCatalog:
    """Indexes every SKILL.md shipped under moon_agent/skills/sk_db."""

    def __init__(self, root: Path | None = None):
        self.root = (root or SK_DB).resolve()
        self._entries: list[SkillEntry] = []
        self._index()

    def _index(self) -> None:
        self._entries = []
        for md in sorted(self.root.rglob("SKILL.md")):
            rel = md.relative_to(self.root)
            parts = rel.parts
            if len(parts) < 2:
                continue
            category, skill = parts[0], parts[1]
            text = md.read_text(encoding="utf-8", errors="replace")
            meta = _parse_frontmatter(text)
            self._entries.append(SkillEntry(
                category=category,
                skill=skill,
                name=meta.get("name", skill),
                description=meta.get("description", ""),
                path=str(rel),
            ))

    def entries(self) -> list[SkillEntry]:
        return list(self._entries)

    def search(self, query: str, limit: int = 8) -> list[SkillEntry]:
        q = query.lower()
        scored: list[tuple[int, SkillEntry]] = []
        for e in self._entries:
            hay = f"{e.full_name} {e.name} {e.description}".lower()
            score = sum(1 for term in q.split() if term in hay)
            if score:
                scored.append((score, e))
        scored.sort(key=lambda x: (x[0], x[1].full_name), reverse=True)
        return [e for _, e in scored[:limit]]

    def get(self, name: str) -> SkillEntry | None:
        key = name.lower().strip()
        for e in self._entries:
            if e.full_name.lower() == key or e.name.lower() == key or e.skill.lower() == key:
                return e
        return None

    def full_text(self, entry: SkillEntry) -> str:
        return (self.root / entry.path).read_text(encoding="utf-8", errors="replace")

    def snippet(self, entry: SkillEntry, length: int = 400) -> str:
        t = self.full_text(entry)
        # skip frontmatter
        if t.startswith("---"):
            end = t.find("\n---", 3)
            t = t[end + 4:] if end != -1 else t
        t = t.strip()
        return t[:length] + ("..." if len(t) > length else "")

    def as_lines(self, limit: int | None = None) -> Iterable[str]:
        items = self._entries if limit is None else self._entries[:limit]
        for e in items:
            yield f"{e.full_name:45s} {e.description[:80]}"
