"""Versioned prompt registry. Prompts are YAML files in ``prompts/`` (reviewed like code, hashed, logged).

File format::

    id: extract.document
    version: v1
    route: extraction           # which model route (config) runs it
    effort: low                 # optional
    max_tokens: 8000
    system: |
      ...
    user: |
      ... {{variable}} ...
    output_schema: {...}        # JSON schema; may be overridden at call time (e.g. built from a domain model)
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_VAR = re.compile(r"\{\{\s*([a-zA-Z_][\w]*)\s*\}\}")


@dataclass(frozen=True)
class Prompt:
    id: str
    version: str
    route: str
    system: str
    user: str
    output_schema: dict[str, Any] | None = None
    max_tokens: int = 4096
    effort: str | None = None
    description: str = ""
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.id}/{self.version}"

    @property
    def hash(self) -> str:
        blob = json.dumps([self.system, self.user, self.output_schema], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def render_user(self, variables: dict[str, Any]) -> str:
        def sub(m: re.Match[str]) -> str:
            name = m.group(1)
            if name not in variables:
                raise KeyError(f"prompt {self.key} needs variable '{name}'")
            v = variables[name]
            return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str)

        return _VAR.sub(sub, self.user)


class PromptRegistry:
    def __init__(self, prompts: dict[str, Prompt]) -> None:
        self._prompts = prompts

    @classmethod
    def from_dir(cls, directory: str | Path) -> PromptRegistry:
        prompts: dict[str, Prompt] = {}
        for path in sorted(Path(directory).glob("**/*.yaml")):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            p = Prompt(id=data["id"], version=str(data["version"]), route=data["route"],
                       system=data["system"].strip(), user=data["user"].strip(),
                       output_schema=data.get("output_schema"), max_tokens=int(data.get("max_tokens", 4096)),
                       effort=data.get("effort"), description=data.get("description", ""))
            if p.key in prompts:
                raise ValueError(f"duplicate prompt {p.key} in {path}")
            prompts[p.key] = p
        return cls(prompts)

    def get(self, key: str) -> Prompt:
        """``key`` is ``id/version`` or bare ``id`` (latest version)."""
        if key in self._prompts:
            return self._prompts[key]
        candidates = sorted((p for p in self._prompts.values() if p.id == key), key=lambda p: p.version)
        if not candidates:
            raise KeyError(f"unknown prompt {key}")
        return candidates[-1]

    def keys(self) -> list[str]:
        return sorted(self._prompts)
