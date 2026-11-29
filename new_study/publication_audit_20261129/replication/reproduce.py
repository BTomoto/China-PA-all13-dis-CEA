"""Rebuild the review version in a new empty directory and compare it with the delivery."""
import argparse
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('workdir', type=Path, help='new output directory')
args = parser.parse_args()
work = args.workdir.resolve()
work.mkdir(parents=True, exist_ok=False)
with zipfile.ZipFile(ROOT / 'inputs.zip') as bundle:
    bundle.extractall(work)
env = dict(os.environ, MPLBACKEND='Agg', OPENBLAS_NUM_THREADS='1',
           OMP_NUM_THREADS='1', MPLCONFIGDIR=str(work / 'mplcache'))
for folder, script in [('current9','build.py'),('santos10','run.py'),
                       ('rr12','build.py'),('collab13','report.py')]:
    shutil.copytree(ROOT / folder, work / folder)
    subprocess.run([sys.executable, str(work / folder / script)], cwd=work,
                   env=env, check=True)
expect = ROOT.parent / 'results'
xlsx = next(expect.glob('*.xlsx'))
a, b = (load_workbook(p, read_only=True, data_only=True) for p in [xlsx, work/'collab13'/xlsx.name])
assert a.sheetnames == b.sheetnames
cells = 0
for sn in a.sheetnames:
    s1, s2 = a[sn], b[sn]
    assert (s1.max_row, s1.max_column) == (s2.max_row, s2.max_column), sn
    for i,(row1,row2) in enumerate(zip(s1.values,s2.values,strict=True),1):
        for j,(v,w) in enumerate(zip(row1,row2,strict=True),1):
            if isinstance(v,(int,float)) and isinstance(w,(int,float)):
                equal = math.isclose(v,w,rel_tol=1e-10,abs_tol=1e-8)
            else:
                equal = v == w
            if not equal:
                raise ValueError((sn,i,j,v,w))
            cells += 1
a.close()
b.close()
print('Workbook sheets and cells matched:', len(a.sheetnames), cells)
for file in sorted(expect.glob('*.docx')):
    with zipfile.ZipFile(file) as original, zipfile.ZipFile(work/'collab13'/file.name) as new:
        for key in ['word/document.xml','word/header1.xml','word/footer1.xml']:
            assert original.read(key) == new.read(key), (file.name,key)
        images=[k for k in original.namelist() if k.startswith('word/media/')]
        assert set(images)=={k for k in new.namelist() if k.startswith('word/media/')}
        # Byte-level image identity is recorded separately from document text.
        same=sum(original.read(k)==new.read(k) for k in images)
        print(f'{file.name}: document/header/footer XML matched; {same}/{len(images)} identical images')
