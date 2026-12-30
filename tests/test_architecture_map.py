from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TASK = SRC / "regression_modelling"


def test_every_package_and_models_file_is_in_the_map():
    text = (ROOT / "docs/architecture.md").read_text()
    folders = [p.parent for base in (SRC, TASK) for p in base.glob("*/__init__.py")]
    files = [p for p in (TASK / "models").glob("*.py") if p.name != "__init__.py"]
    assert folders and files
    missing = [f"{p.name}/" for p in folders if f"{p.name}/" not in text]
    missing += [p.name for p in files if f"`{p.name}`" not in text]
    assert not missing, f"add to docs/architecture.md: {missing}"
