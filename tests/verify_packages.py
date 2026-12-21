"""Check archive integrity without running cross-built code."""
import json
from pathlib import Path
import tarfile
import zipfile

dist = Path(__file__).resolve().parents[1] / "dist"
for directory, os_name, cpu, platform in (
    (dist, "darwin", "arm64", "macosx_11_0_arm64"),
    (dist / "linux-arm64", "linux", "arm64", "linux_aarch64"),
    (dist / "linux-x64", "linux", "x64", "linux_x86_64"),
):
    binary = (directory / "skycrawler").read_bytes()
    if os_name == "linux":
        assert binary.startswith(b"\x7fELF\x02\x01")
        assert int.from_bytes(binary[18:20], "little") == (183 if cpu == "arm64" else 62)
    else:
        assert binary[:8] == bytes.fromhex("cffaedfe0c000001")
    with zipfile.ZipFile(directory / f"skycrawler-0.1.1-py3-none-{platform}.whl") as wheel:
        assert wheel.testzip() is None
        exe = next(n for n in wheel.namelist() if n.endswith("skycrawler/bin/skycrawler"))
        assert wheel.read(exe) == binary
        assert (wheel.getinfo(exe).external_attr >> 16) & 0o111
    with tarfile.open(directory / "skycrawler-0.1.1.tgz") as npm:
        spec = json.load(npm.extractfile("package/package.json"))
        assert spec["os"] == [os_name] and spec["cpu"] == [cpu]
        assert npm.getmember("package/bin/skycrawler").mode & 0o111
        assert npm.extractfile("package/bin/skycrawler").read() == binary
    print(platform, "OK")
