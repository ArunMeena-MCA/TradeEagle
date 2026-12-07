"""Generate schemas/*.schema.json from the te_domain models (single source of truth)."""
from __future__ import annotations

import json
from pathlib import Path

from te_domain.documents import MODEL_BY_TYPE

OUT = Path(__file__).resolve().parents[1] / "schemas"

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    models = {t.value: m for t, m in MODEL_BY_TYPE.items()}
    for name, model in models.items():
        (OUT / f"{name}.schema.json").write_text(json.dumps(model.model_json_schema(), indent=2))
        print(f"wrote schemas/{name}.schema.json")
