"""Export the FastAPI OpenAPI schema for the frontend/shared package.

Usage (from repo root, with API deps installed):
    python scripts/export-openapi.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
API_ROOT = REPO_ROOT / "apps" / "api"
OUTPUT = REPO_ROOT / "packages" / "shared" / "openapi.json"

sys.path.insert(0, str(API_ROOT))

from app.main import app  # noqa: E402


def main() -> None:
    schema = app.openapi()
    OUTPUT.write_text(
        json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"Wrote {OUTPUT.relative_to(REPO_ROOT)} ({len(schema.get('paths', {}))} paths)"
    )


if __name__ == "__main__":
    main()
