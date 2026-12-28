"""Step 4: Versioned Prompt Library loader supporting >= 3 templates (debug, review, generate)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List


class PromptLibrary:
    """Loads versioned prompt templates from the repository `prompts/` directory."""

    def __init__(self, prompts_dir: Path | None = None) -> None:
        self.prompts_dir = Path(prompts_dir) if prompts_dir else Path(__file__).resolve().parents[2] / "prompts"
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._load_all()

    def _load_all(self) -> None:
        for path in sorted(self.prompts_dir.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            self._cache[data["task"]] = data

    def list_templates(self) -> List[Dict[str, Any]]:
        result = []
        for task, data in sorted(self._cache.items()):
            result.append(
                {
                    "template_id": data["template_id"],
                    "task": task,
                    "versions": sorted(data["versions"].keys()),
                }
            )
        return result

    def get_version(self, task: str, version: str = "v2.0.0") -> Dict[str, Any]:
        if task not in self._cache:
            raise KeyError(f"Unknown prompt task '{task}'. Available: {sorted(self._cache.keys())}")
        entry = self._cache[task]
        versions = entry["versions"]
        if version not in versions:
            raise KeyError(f"Unknown version '{version}' for task '{task}'. Available: {sorted(versions.keys())}")
        spec = dict(versions[version])
        spec["template_id"] = entry["template_id"]
        spec["task"] = task
        spec["version"] = version
        return spec
