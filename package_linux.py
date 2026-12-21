"""Wrap a previously cross-compiled static Linux executable for Python and npm."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

root = pathlib.Path(__file__).resolve().parent
source = pathlib.Path(sys.argv[1]).resolve()
arch = sys.argv[2]
machine, node_arch = {"x86_64": (62, "x64"), "aarch64": (183, "arm64")}[arch]
header = source.read_bytes()[:20]
if header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != machine:
    raise ValueError("unexpected CPU or executable format")
target = root / "dist" / ("linux-" + node_arch)
target.mkdir(parents=True, exist_ok=True)
shutil.copy2(source, target / "skycrawler")
with tempfile.TemporaryDirectory() as temp:
    base = pathlib.Path(temp)
    py = shutil.copytree(root / "python", base / "python")
    node = shutil.copytree(root / "node", base / "node")
    for package in (py, node):
        shutil.copy2(root / "LICENSE", package / "LICENSE")
    for path in (py / "skycrawler" / "bin", node / "bin"):
        path.mkdir(exist_ok=True)
        shutil.copy2(source, path / "skycrawler")
    subprocess.run([sys.executable, "setup.py", "bdist_wheel", "--plat-name",
                    "linux_" + arch, "--dist-dir", str(target)], cwd=py, check=True)
    metadata = node / "package.json"
    config = json.loads(metadata.read_text())
    config.update(os=["linux"], cpu=[node_arch])
    metadata.write_text(json.dumps(config, indent=2))
    subprocess.run(["npm", "pack", "--pack-destination", str(target)], cwd=node, check=True)
