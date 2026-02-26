from __future__ import annotations
import os
from pathlib import Path
from typing import Any, Dict, List
import textwrap

BASE_DIR = Path(__file__).parent.resolve()
DATA_DIR = (BASE_DIR / "data").resolve()
DATA_DIR.mkdir(exist_ok=True)

def _safe_path(p: str) -> Path:
    # Force relative paths into ./data unless user provides a safe relative path
    # Disallow absolute paths for MVP safety.
    p = p.strip().replace("\\", "/")
    if p.startswith("/"):
        raise ValueError("Absolute paths are not allowed in this MVP. Use a relative path under ./data.")
    full = (BASE_DIR / p).resolve()
    # Prevent path traversal outside project directory
    if not str(full).startswith(str(BASE_DIR)):
        raise ValueError("Path traversal detected. Use a path under the project directory.")
    return full

def list_files(path: str = "./data") -> Dict[str, Any]:
    folder = _safe_path(path)
    if not folder.exists() or not folder.is_dir():
        return {"ok": False, "error": f"Not a folder: {path}"}

    out: List[Dict[str, Any]] = []
    for item in sorted(folder.iterdir(), key=lambda x: (x.is_file(), x.name.lower())):
        out.append({
            "name": item.name,
            "type": "dir" if item.is_dir() else "file",
            "bytes": item.stat().st_size if item.is_file() else None
        })
    return {"ok": True, "path": str(folder.relative_to(BASE_DIR)), "items": out}

def read_text_file(path: str) -> Dict[str, Any]:
    p = _safe_path(path)
    if not p.exists() or not p.is_file():
        return {"ok": False, "error": f"Not a file: {path}"}
    # MVP: only read reasonably sized text
    if p.stat().st_size > 2_000_000:
        return {"ok": False, "error": "File too large for MVP (>2MB)."}
    text = p.read_text(encoding="utf-8", errors="replace")
    return {"ok": True, "path": str(p.relative_to(BASE_DIR)), "text": text}

def write_text_file(path: str, content: str) -> Dict[str, Any]:
    p = _safe_path(path)
    # MVP: prevent overwrite unless user explicitly uses same name (still allow but you can tighten later)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(p.relative_to(BASE_DIR)), "bytes": len(content.encode("utf-8"))}

def summarize_text(text: str, max_bullets: int = 5) -> Dict[str, Any]:
    # Simple local summarizer placeholder.
    # Later, you can remove this tool and let the LLM summarize.
    # Keeping it as a tool shows the pattern.
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    sample = "\n".join(lines[: min(len(lines), 50)])
    bullets = []
    for ln in sample.splitlines()[:max_bullets]:
        bullets.append(textwrap.shorten(ln, width=120))
    if not bullets:
        bullets = ["(No content)"]
    return {"ok": True, "bullets": bullets}