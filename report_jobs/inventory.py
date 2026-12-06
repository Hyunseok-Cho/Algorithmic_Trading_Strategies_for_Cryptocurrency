"""Read and write small, reviewable configuration-provenance inventory parts."""

import json
from pathlib import Path
from typing import Any


def read_inventory(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if "record_files" in payload:
        records = []
        for name in payload["record_files"]:
            part = (path.parent / name).resolve()
            if not part.is_relative_to(path.parent.resolve()):
                raise ValueError("Inventory part must stay inside the migration directory")
            records.extend(json.loads(part.read_text(encoding="utf-8")))
        payload["records"] = records
        del payload["record_files"]
    return payload


def write_inventory(path: Path, payload: dict[str, Any]) -> None:
    records = payload["records"]
    directory = path.parent / "config-map"
    directory.mkdir(parents=True, exist_ok=True)
    names = []
    for offset in range(0, len(records), 150):
        name = f"config-map/part-{offset // 150 + 1:02}.json"
        content = (
            "[\n"
            + ",\n".join(
                "  " + json.dumps(row, separators=(",", ":"))
                for row in records[offset : offset + 150]
            )
            + "\n]\n"
        )
        (path.parent / name).write_text(content, encoding="utf-8")
        names.append(name)
    header = {key: value for key, value in payload.items() if key != "records"}
    header["record_files"] = names
    path.write_text(json.dumps(header, indent=2) + "\n", encoding="utf-8")
