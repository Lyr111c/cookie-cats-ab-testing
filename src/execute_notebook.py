"""Execute all notebook cells with the project-local kernel."""

from pathlib import Path
import json
import os
import sys
ROOT = Path(__file__).resolve().parents[1]
os.environ["JUPYTER_ALLOW_INSECURE_WRITES"] = "true"
os.environ["JUPYTER_RUNTIME_DIR"] = str(ROOT / "tmp" / "jupyter" / "runtime")
os.environ["IPYTHONDIR"] = str(ROOT / "tmp" / "ipython")
os.environ["TEMP"] = str(ROOT / "tmp")
os.environ["TMP"] = str(ROOT / "tmp")
import nbformat
from nbclient import NotebookClient

path = ROOT / "notebooks/analysis.ipynb"
notebook = nbformat.read(path, as_version=4)
runtime = ROOT / "tmp" / "jupyter"
kernel_dir = runtime / "kernels" / "cookie-cats"
kernel_dir.mkdir(parents=True, exist_ok=True)
(kernel_dir / "kernel.json").write_text(json.dumps({
    "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
    "display_name": "Cookie Cats (.venv)",
    "language": "python",
}), "utf-8")
os.environ["JUPYTER_PATH"] = str(runtime)
for variable in ["JUPYTER_RUNTIME_DIR", "IPYTHONDIR"]:
    Path(os.environ[variable]).mkdir(parents=True, exist_ok=True)
client = NotebookClient(notebook, timeout=600, kernel_name="cookie-cats", resources={"metadata": {"path": str(ROOT)}})
client.execute()
nbformat.write(notebook, path)
print("Executed all notebook cells successfully")
