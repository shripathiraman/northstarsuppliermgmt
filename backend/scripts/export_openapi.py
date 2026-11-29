"""Export the FastAPI OpenAPI contract to docs/openapi.yaml.

docs/openapi.yaml is generated - never edit it by hand. Run from the backend folder:

    ..\\.venv\\Scripts\\python.exe scripts\\export_openapi.py

Pass an output path to write somewhere else (e.g. to compare in CI):

    ..\\.venv\\Scripts\\python.exe scripts\\export_openapi.py %TEMP%\\openapi.yaml
"""

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "openapi.yaml"

HEADER = (
    "# GENERATED FILE - do not edit by hand.\n"
    "# Source: backend/app (FastAPI). Regenerate: cd backend; ..\\.venv\\Scripts\\python.exe scripts\\export_openapi.py\n"
)


def render(spec: dict) -> str:
    """Render the spec as YAML, keeping FastAPI's key order; fall back to JSON (valid YAML)."""
    try:
        import yaml
    except ImportError:
        return json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=120)


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(BACKEND_DIR))
    from app.main import app  # imported after sys.path is set

    output = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUTPUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(HEADER + render(app.openapi()), encoding="utf-8", newline="\n")
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
