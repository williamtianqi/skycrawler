"""Stage only previously released binaries and the public SDK wrappers."""
from pathlib import Path
import sys, json, subprocess, shutil, tempfile
from elftools.elf.elffile import ELFFile
root = Path(__file__).resolve().parent
out = root / 'dist/registry'
out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    node = shutil.copytree(root/'node', stage/'npm')
    shutil.copy2(root/'LICENSE',node/'LICENSE')
    (node/'bin').mkdir()
    info=json.loads((node/'package.json').read_text())
    info.pop('private',None)
    info.update(repository={'type':'git','url':'git+https://github.com/williamtianqi/skycrawler.git'},os=['linux','darwin'],cpu=['arm64','x64'],files=['bin','index.cjs','index.d.ts','native.cjs'],bin={'skycrawler':'bin/cli.cjs'})
    (node/'package.json').write_text(json.dumps(info,indent=2))
    (node/'native.cjs').write_text("""const platform = process.platform + '-' + process.arch;
if (!['darwin-arm64','linux-arm64','linux-x64'].includes(platform))
  throw new Error('Unsupported SkyCrawler platform: ' + platform);
module.exports = require('node:path').join(__dirname,'bin','skycrawler-' + platform);
""")
    js=node/'index.cjs'
    js.write_text(js.read_text().replace("require('node:path').join(__dirname, 'bin', 'skycrawler')", "require('./native.cjs')"))
    cli=node/'bin/cli.cjs'
    cli.write_text("""#!/usr/bin/env node
const result = require('node:child_process').spawnSync(require('../native.cjs'),process.argv.slice(2),{stdio:'inherit'});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
""")
    cli.chmod(0o755)
    (node/'README.md').write_text("""# SkyCrawler
Local HTML extraction and batch fetching for Apple Silicon macOS and Linux x64/arm64.
Requires Node 18+. No cloud credentials. Fetch only authorized URLs.

    const { Crawler } = require('skycrawler');
    new Crawler().parse('<main>Hello</main>').then(page => console.log(page.text));

[Usage](https://github.com/williamtianqi/skycrawler)
""")
    for platform,arch in [('darwin-arm64',None),('linux-arm64','aarch64'),('linux-x64','x86_64')]:
        src = root/'dist'/(platform if arch else '')
        binary=src/'skycrawler'
        shutil.copy2(binary,node/'bin'/('skycrawler-'+platform))
        wheel=next(src.glob('*.whl'))
        if not arch:
            shutil.copy2(wheel,out)
            continue
        with binary.open('rb') as f:
            elf=ELFFile(f)
            assert not any(s['p_type']=='PT_INTERP' for s in elf.iter_segments())
            assert not any(t.entry.d_tag=='DT_NEEDED' for s in elf.iter_segments() if s['p_type']=='PT_DYNAMIC' for t in s.iter_tags())
        shutil.copy2(wheel,stage)
        subprocess.run([sys.executable,'-m','wheel','tags','--platform-tag',f'manylinux_2_17_{arch}.musllinux_1_2_{arch}','--remove',wheel.name],cwd=stage,check=True)
    for path in stage.glob('*.whl'):
        shutil.copy2(path,out)
    subprocess.run(['npm','pack','--ignore-scripts','--pack-destination',str(out)],cwd=node,check=True)
# Supply registry descriptions without changing the original GitHub release.
for wheel in out.glob("*.whl"):
    with tempfile.TemporaryDirectory() as temp:
        subprocess.run([sys.executable,"-m","wheel","unpack",str(wheel)],cwd=temp,check=True)
        folder=next(Path(temp).iterdir())
        meta=next(folder.glob("*.dist-info/METADATA"))
        header=meta.read_text().split("\n\n")[0].rstrip()
        meta.write_text(header+"""
Project-URL: Homepage, https://github.com/williamtianqi/skycrawler
Description-Content-Type: text/markdown

# SkyCrawler
Local HTML extraction and batch fetching. For Python 3.10+ on Apple Silicon macOS and Linux x86-64 or ARM64.
Only fetch authorized content. No cloud account is required.

    from skycrawler import Crawler
    print(Crawler().parse("<main>Hello</main>").text)

[CLI and batch examples](https://github.com/williamtianqi/skycrawler)
""")
        subprocess.run([sys.executable,"-m","wheel","pack",str(folder),"-d",str(out)],check=True)
