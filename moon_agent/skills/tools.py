from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from moon_agent.config import Settings
from moon_agent.tools.base import ToolRegistry, ToolSpec
from .catalog import SkillCatalog


VENDOR = Path(__file__).resolve().parent / "vendor"


class SkillRecallTool:
    spec = ToolSpec("skill_recall", "Recall a Hermes skill by name/topic from the local skill library", {"query": "skill name or topic"})

    def __init__(self, catalog: SkillCatalog):
        self.catalog = catalog

    def run(self, query: object = "", limit: object = 5) -> str:
        q = str(query).strip()
        try:
            lim = int(limit)  # type: ignore
        except Exception:
            lim = 5
        if not q:
            names = [e.full_name for e in self.catalog.entries()[:lim]]
            return "Skill library indexed. Sample skills:\n" + "\n".join(names) + (
                f"\n\n{len(self.catalog.entries())} skills total. Query e.g. 'arxiv' or 'plan'."
            )
        matches = self.catalog.search(q, limit=lim)
        if not matches:
            return f"No skill matches '{q}'."
        lines = []
        for m in matches:
            lines.append(f"## {m.full_name}\n{m.description}\n{m.snippet()}\n")
        return "\n".join(lines)


class SkillListTool:
    spec = ToolSpec("skill_list", "List all indexed Hermes skills with descriptions", {"category": "optional category filter"})
    def __init__(self, catalog: SkillCatalog): self.catalog = catalog
    def run(self, category: object = "") -> str:
        cat = str(category).strip().lower()
        entries = [e for e in self.catalog.entries() if not cat or e.category == cat]
        if not entries:
            return f"No skills under '{category}'." if cat else "No skills indexed."
        return f"{len(entries)} skills:" + "\n" + "\n".join(self.catalog.as_lines())[:0] + "\n" + "\n".join(
            f"{e.full_name:45s} {e.description[:70]}" for e in entries
        )


class ArxivTool:
    spec = ToolSpec("arxiv_search", "Search arXiv papers (real, via export.arxiv.org)", {"query": "search terms", "max": "max results"})
    script = VENDOR / "arxiv_search.py"
    def run(self, query: object = "", max: object = 5) -> str:
        if not self.script.exists():
            return "arxiv script missing"
        try:
            n = int(max)  # type: ignore
        except Exception:
            n = 5
        proc = subprocess.run([sys.executable, str(self.script), "--max", str(n), str(query)],
                              capture_output=True, text=True, timeout=30)
        return (proc.stdout or proc.stderr).strip()[:4000] or "No output from arXiv."


class PolymarketTool:
    spec = ToolSpec("polymarket", "Query Polymarket prediction markets (real API)", {"command": "search|trending|market <slug>|price <id>"})
    script = VENDOR / "polymarket.py"
    def run(self, command: object = "trending") -> str:
        if not self.script.exists():
            return "polymarket script missing"
        args = str(command).split()
        proc = subprocess.run([sys.executable, str(self.script), *args], capture_output=True, text=True, timeout=30)
        return (proc.stdout or proc.stderr).strip()[:4000] or "No output from Polymarket."


class YouTubeTranscriptTool:
    spec = ToolSpec("youtube_transcript", "Fetch a YouTube transcript as text/JSON (needs youtube-transcript-api)", {"url": "video url or id", "language": "lang code e.g. en"})
    script = VENDOR / "youtube_transcript.py"
    def run(self, url: object = "", language: object = "en") -> str:
        if not self.script.exists():
            return "youtube script missing"
        if not shutil.which("pip") and not shutil.which("pip3"):
            pass
        try:
            import importlib.util
            if importlib.util.find_spec("youtube_transcript_api") is None:
                return "Optional dep missing: pip install youtube-transcript-api"
        except Exception:
            pass
        cmd = [sys.executable, str(self.script), str(url), "--text-only"]
        if language:
            cmd += ["--language", str(language)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=40)
        return (proc.stdout or proc.stderr).strip()[:6000] or "No transcript returned."


class HumanizeTool:
    spec = ToolSpec("humanize", "Strip AI-isms from text with a deterministic rule pass", {"text": "text to humanize"})
    # Deterministic, dependency-free heuristic humanizer derived from the humanizer SKILL.md guidance.
    _FILLER = [
        "it is important to note", "it's important to note", "in today's world", "in this day and age",
        "moreover", "furthermore", "additionally", ", it is worth noting", "plays a crucial role",
        "plays a vital role", "plays a key role", "a testament to", "underscores the importance",
        "in conclusion", "overall", "delve", "navigate the landscape", "leverage", "robust",
        "seamless", "cutting-edge", "game-changer", "at the end of the day", "when it comes to",
    ]
    _EM_DASH = "\u2014"
    def run(self, text: object = "") -> str:
        t = str(text)
        for f in self._FILLER:
            t = t.replace(f, "")
            t = t.replace(f.capitalize(), "")
        # Collapse multiple spaces and tidy double commas produced by filler removal.
        t = t.replace(" ,", ",").replace("  ", " ")
        # Vary openings: convert leading "The [X] is" hedges not strictly needed; keep deterministic.
        return t.strip()


class AsciiBannerTool:
    spec = ToolSpec("ascii_banner", "Render a text banner via pyfiglet if installed (fallback box)", {"text": "text", "font": "figlet font"})
    def run(self, text: object = "", font: object = "slant") -> str:
        t = str(text)
        try:
            from pyfiglet import Figlet
            return Figlet(font=str(font)).renderText(t)
        except Exception:
            w = max(len(line) for line in t.splitlines()) + 4
            bar = "+" + "-" * w + "+"
            body = "\n".join("| " + line.lstrip() + " " * (w - len(line.lstrip()) - 2) + " |" for line in t.splitlines())
            return f"{bar}\n{body}\n{bar}"


class PlanTool:
    spec = ToolSpec("plan", "Write an implementation plan markdown to .hermes/plans/", {"task": "task description"})
    def __init__(self, settings: Settings): self.settings = settings
    def run(self, task: object = "") -> str:
        from datetime import datetime
        plans_dir = self.settings.root / ".hermes" / "plans"
        plans_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = re_slug(str(task))[:40] or "plan"
        path = plans_dir / f"{ts}_{slug}.md"
        content = f"# Plan: {task}\n\n## Goal\n{str(task)}\n\n## Approach\n- Investigate existing code first.\n- Build additively; do not break working features.\n- Add tests and verify with real runs.\n\n## Steps\n1. Inventory current behavior.\n2. Implement the minimal change.\n3. Run tests and a smoke check.\n4. Report real outputs.\n"
        path.write_text(content, encoding="utf-8")
        return f"Plan written to {path.relative_to(self.settings.root)}"


class CodeReviewTool:
    spec = ToolSpec("code_review", "Run pyflakes/ruff on a path if available and summarize", {"path": "file or dir"})
    def run(self, path: object = ".") -> str:
        target = str(path)
        for linter in ("ruff", "pyflakes"):
            exe = shutil.which(linter)
            if exe:
                proc = subprocess.run([exe, target], capture_output=True, text=True, timeout=60)
                out = (proc.stdout or proc.stderr).strip()
                return f"[{linter}] " + (out[:3000] if out else "clean")
        return "No linter installed (ruff/pyflakes). Skipping static review."


class WebSearchTool:
    spec = ToolSpec("web_search", "Real web search via DuckDuckGo HTML fallback", {"query": "search terms"})
    def run(self, query: object = "") -> str:
        import urllib.parse, urllib.request
        q = urllib.parse.urlencode({"q": str(query)})
        try:
            with urllib.request.urlopen("https://duckduckgo.com/html/?" + q, timeout=15) as r:
                return r.read(5000).decode("utf-8", errors="replace")
        except Exception as e:
            return f"Search failed: {e}"


def re_slug(s: str) -> str:
    import re
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return s


def build_skill_tools(settings: Settings, catalog: SkillCatalog) -> ToolRegistry:
    reg = ToolRegistry()
    for tool in (
        SkillRecallTool(catalog), SkillListTool(catalog), ArxivTool(), PolymarketTool(),
        YouTubeTranscriptTool(), HumanizeTool(), AsciiBannerTool(), PlanTool(settings),
        CodeReviewTool(), WebSearchTool(),
    ):
        reg.register(tool)
    return reg
