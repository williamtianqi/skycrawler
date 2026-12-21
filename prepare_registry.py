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
    shutil.copy2(root/'node/registry/native.cjs', node/'native.cjs')
    shutil.copy2(root/'node/registry/cli.cjs', node/'bin/cli.cjs')
    (node/'bin/cli.cjs').chmod(0o755)
    js=node/'index.cjs'
    js.write_text(js.read_text().replace("require('node:path').join(__dirname, 'bin', 'skycrawler')", "require('./native.cjs')"))
    for platform,arch in [('darwin-arm64',None),('linux-arm64','aarch64'),('linux-x64','x86_64')]:
        src = root/'dist'/(platform if arch else '')
        binary=src/'skycrawler'
        shutil.copy2(binary,node/'bin'/('skycrawler-'+platform))
        wheel, = src.glob(f"skycrawler-{info['version']}-*.whl")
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
