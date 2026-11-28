"""Generic raw/parsed layout (domain-agnostic)."""

from __future__ import annotations

from pathlib import Path


def base_paths(root: Path) -> dict[str, Path]:
    root = Path(root)
    return {"root": root, "raw": root / "raw", "parsed": root / "parsed"}


def raw_subdir(root: Path, *parts: str) -> Path:
    return Path(root) / "raw" / Path(*parts)


def parsed_subdir(root: Path, name: str) -> Path:
    return Path(root) / "parsed" / name


def data_relative(path: Path | str) -> str:
    """'/any/where/data/raw/x/y.pdf' -> 'raw/x/y.pdf', so stored paths survive moving the data folder."""
    parts = Path(path).parts
    for i in range(len(parts) - 1, -1, -1):
        if parts[i] in ("raw", "parsed"):
            return Path(*parts[i:]).as_posix()
    return Path(path).name


def fix_stored_paths(parsed_dir: Path) -> int:
    """Rewrite absolute values of keys ending in '_path' in parsed JSON to data-relative ones."""
    import json

    def walk(obj) -> int:
        n = 0
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k.endswith("_path") and isinstance(v, str) and v.startswith("/"):
                    obj[k] = data_relative(v)
                    n += 1
                else:
                    n += walk(v)
        elif isinstance(obj, list):
            for v in obj:
                n += walk(v)
        return n

    changed = 0
    for path in Path(parsed_dir).rglob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        n = walk(data)
        if n:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            changed += n
    return changed
