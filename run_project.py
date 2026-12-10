"""Recompute analyses, build reports, execute the notebook, and verify outputs."""

from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def main():
    environment = os.environ.copy()
    environment["PYTHONUTF8"] = "1"
    environment["MPLCONFIGDIR"] = str(ROOT / "tmp/matplotlib")
    environment["JUPYTER_CONFIG_DIR"] = str(ROOT / "tmp/jupyter/config")
    environment["JUPYTER_DATA_DIR"] = str(ROOT / "tmp/jupyter/data")
    environment["JUPYTER_RUNTIME_DIR"] = str(ROOT / "tmp/jupyter/runtime")
    environment["IPYTHONDIR"] = str(ROOT / "tmp/ipython")
    for variable in ["MPLCONFIGDIR", "JUPYTER_CONFIG_DIR", "JUPYTER_DATA_DIR", "JUPYTER_RUNTIME_DIR", "IPYTHONDIR"]:
        Path(environment[variable]).mkdir(parents=True, exist_ok=True)
    for script in ["src/analyze.py", "src/build_deliverables.py"]:
        subprocess.run([sys.executable, script], cwd=ROOT, env=environment, check=True)
    subprocess.run([sys.executable, "src/execute_notebook.py"], cwd=ROOT, env=environment, check=True)
    subprocess.run([sys.executable, "src/verify.py"], cwd=ROOT, env=environment, check=True)


if __name__ == "__main__":
    main()
