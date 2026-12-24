"""Offline verification and byte-for-byte regeneration from frozen extracts, Python 3.10+."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

root=Path(__file__).resolve().parent
outputs={'summary.json','visibility.csv','thresholds.csv','small_groups.csv','trial_index.csv',
         'trial_family_evidence.csv','sensitivity.json','REPORT.html'}
def require(condition,message):
    if not condition:
        raise SystemExit(message)

def main():
    hashes={}
    for line in (root/'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        sha,filename=line.split('  ',1)
        require(filename==Path(filename).name and filename not in hashes,'Invalid name in manifest')
        hashes[filename]=sha
        require(hashlib.sha256((root/filename).read_bytes()).hexdigest()==sha,'File has changed: '+filename)
    print('File integrity verified for',len(hashes),'files.')
    require(outputs<=hashes.keys(),'Missing output in manifest')
    with TemporaryDirectory() as folder:
        dest=Path(folder)
        for filename in hashes.keys()-outputs:
            shutil.copyfile(root/filename,dest/filename)
        for command in (['check_registry.py','--self-test'],['analyze.py'],['verify_publication.py'],['report.py']):
            run=subprocess.run([sys.executable,'-B','-X','utf8',*command],cwd=dest,stdout=subprocess.PIPE)
            require(run.returncode==0,'Failed executing '+command[0])
            print(command[0], 'passed')
        for filename in sorted(outputs):
            require((dest/filename).read_bytes()==(root/filename).read_bytes(),'Regenerated output differs: '+filename)
    print('Byte-for-byte reproduction passed for',len(outputs),'outputs. Source-level checks require the original downloads.')
if __name__=='__main__':
    main()
