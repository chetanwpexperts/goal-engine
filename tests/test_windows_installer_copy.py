"""The Windows installer must copy all code, and never the source folder's saved data."""
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "onprem" / "windows" / "install.ps1"


def test_copy_keeps_app_data_and_skips_saved_data(tmp_path):
    text = SCRIPT.read_text(encoding="utf-8")
    code = text.split("$copy = @'", 1)[1].split("\n'@", 1)[0]
    source, target = tmp_path / "source", tmp_path / "target"
    for name in ("app/data/goals.py", "data/saved.db", "dbaba.json", ".env", "app/main.py"):
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_text("x")
    target.mkdir()
    subprocess.run([sys.executable, "-c", code, str(source), str(target)], check=True)
    copied = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()}
    assert copied == {"app/data/goals.py", "app/main.py"}
