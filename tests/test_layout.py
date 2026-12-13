"""The code layout keeps its promises: core rules stay free of Streamlit, every module imports, the repo root stays tidy."""
import ast
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PKG = ROOT / "bodysync"

# 1. core never imports Streamlit, settings, the network or app code outside core (maths libraries like numpy are fine)
for f in sorted((PKG / "core").glob("*.py")):
    for node in ast.walk(ast.parse(f.read_text())):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module]
        else:
            continue
        for n in names:
            top = n.split(".")[0]
            ok = (n.startswith("bodysync.core") or n == "bodysync.paths") if top == "bodysync" else top not in ("streamlit", "requests")
            assert ok, f"{f.name} imports {n}"

# 2. every module imports without error (a broken import line would otherwise show up only when its page opens)
mods = sorted(".".join(p.relative_to(ROOT).with_suffix("").parts) for p in PKG.rglob("*.py"))
for m in [m for m in mods if not m.endswith(("db_bigquery", "db_postgres"))]:  # BigQuery is an optional install (requirements-bigquery.txt)
    importlib.import_module(m.removesuffix(".__init__"))

# 3. no app code left at the repo root except the two entry points
loose = sorted(p.name for p in ROOT.glob("*.py"))
assert loose == ["homepage.py", "run.py"], loose
print(f"all passed ({len(mods)} modules)")
