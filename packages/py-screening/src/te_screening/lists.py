"""Sanctions list loading.

Production: a nightly job downloads OpenSanctions (FollowTheMoney JSON lines) or the official OFAC SDN / UN /
EU / UK / India MHA lists, stores a versioned snapshot (``sanction_list_versions``) and loads it here.
Format accepted by ``load_list``: JSON lines with ``{"id", "schema", "names": [...], "countries": [...],
"imo"?, "programs": [...], "source"}`` or the OpenSanctions FtM shape (``caption`` + ``properties.name``).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from te_domain.normalize import normalize_name


@dataclass(frozen=True)
class SanctionEntity:
    id: str
    schema: str  # Person | Company | Organization | Vessel
    names: tuple[str, ...]
    countries: tuple[str, ...] = ()
    imo: str | None = None
    programs: tuple[str, ...] = ()
    source: str = "demo"


@dataclass
class SanctionList:
    version: str
    entities: list[SanctionEntity]
    by_imo: dict[str, SanctionEntity] = field(default_factory=dict)
    normalized: list[tuple[str, SanctionEntity]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.by_imo = {e.imo: e for e in self.entities if e.imo}
        self.normalized = [(normalize_name(n), e) for e in self.entities for n in e.names if normalize_name(n)]


def _from_json(obj: dict) -> SanctionEntity:  # type: ignore[type-arg]
    if "properties" in obj:  # OpenSanctions FtM
        props = obj["properties"]
        return SanctionEntity(id=obj["id"], schema=obj.get("schema", "LegalEntity"),
                              names=tuple(props.get("name", []) + props.get("alias", [])),
                              countries=tuple(props.get("country", [])),
                              imo=(props.get("imoNumber") or [None])[0], programs=tuple(props.get("program", [])),
                              source=",".join(obj.get("datasets", [])) or "opensanctions")
    return SanctionEntity(id=obj["id"], schema=obj.get("schema", "Company"), names=tuple(obj["names"]),
                          countries=tuple(obj.get("countries", [])), imo=obj.get("imo"),
                          programs=tuple(obj.get("programs", [])), source=obj.get("source", "custom"))


def load_list(path: str | Path) -> SanctionList:
    raw = Path(path).read_bytes()
    entities = [_from_json(json.loads(line)) for line in raw.decode().splitlines() if line.strip()]
    return SanctionList(version=hashlib.sha256(raw).hexdigest()[:12], entities=entities)


# Small fictitious list so dev/test environments exercise the full alert workflow without real list data.
DEMO_ENTITIES = [
    SanctionEntity("demo-1", "Company", ("BLACKWATER MARITIME TRADING FZE", "BLACK WATER MARITIME"), ("AE",),
                   programs=("DEMO-SDN",)),
    SanctionEntity("demo-2", "Vessel", ("MV DARK HORIZON",), imo="9999991", programs=("DEMO-SDN",)),
    SanctionEntity("demo-3", "Person", ("IVAN DEMOVICH PETROV",), ("XX",), programs=("DEMO-UN",)),
    SanctionEntity("demo-4", "Company", ("NORTHSTAR DUAL TECH LIMITED",), ("XX",), programs=("DEMO-EU",)),
]


def demo_list() -> SanctionList:
    return SanctionList(version="demo-1", entities=DEMO_ENTITIES)
