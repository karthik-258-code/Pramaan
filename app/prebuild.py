"""Read every document once, while the image is built, so a small server can start quickly."""
import json
from dataclasses import asdict
from pathlib import Path

from . import config, ingest
from .seed import CAMPUSES, DOCS

ingest.PREPARED.mkdir(parents=True, exist_ok=True)
for campus, docs in DOCS.items():
    for _, file, title, *_, kind in docs:
        path = Path(config.DATA_DIR) / CAMPUSES[campus][3] / file
        if path.is_file():
            passages, vectors = ingest.prepare(path, kind, title)
            ingest.prepared_file(path, kind, title).write_text(json.dumps({"passages": [asdict(p) for p in passages], "vectors": vectors}), encoding="utf-8")
            print(len(passages), title)
