"""Review all new source/config/docs with git diff, without creating a repository."""
import hashlib
import json
from pathlib import Path
import subprocess

root=Path(__file__).resolve().parents[1]
paths=[root/n for n in ['README_RU.md','.gitignore','pyproject.toml','environment.yml']]
for directory in ['src','scripts','tests','docs','config','requirements','grc']:
    paths.extend(p for p in (root/directory).rglob('*') if p.is_file() and
                 '__pycache__' not in p.parts and p.suffix not in ['.pyc','.pyo'])
paths=sorted(set(paths))
records=[]
patch=root/'results/new_files.diff'
with patch.open('w') as output:
    for path in paths:
        relative=str(path.relative_to(root))
        diff=subprocess.run(['git','diff','--no-index','--','/dev/null',relative],
                            cwd=root,text=True,capture_output=True)
        if diff.returncode not in [0,1]:
            raise RuntimeError(diff.stderr)
        output.write(diff.stdout)
        check=subprocess.run(['git','diff','--no-index','--check','--','/dev/null',relative],
                             cwd=root,text=True,capture_output=True)
        records.append({'path':relative,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                        'diff_check_exit':check.returncode,'diff_check':check.stdout+check.stderr,
                        'whitespace_failure':check.returncode not in [0,1] or bool(check.stdout.strip() or check.stderr.strip())})
expected={'GRC_24_10_26.rar':'980c06d2c39e88188f7126234e3628da93e0f76efd15cbc6cc31e9aa3f325064',
          'Codex_Prompt_GNU_Radio_PlutoPlus_RU.md':'5a05639c1d9207e9a628b2886c8b91ebbcd15204e4bd56c75b8b7532977a0c03'}
originals={}
for name,digest in expected.items():
    actual=hashlib.sha256((root.parent/name).read_bytes()).hexdigest()
    assert actual==digest,name
    originals[name]=actual
status=subprocess.run(['git','status','--short'],cwd=root,text=True,capture_output=True)
review={'repository_present':status.returncode==0,'git_status_output':status.stdout+status.stderr,
        'review_mode':'git diff --no-index from empty file; all new files, no commits',
        'files':records,'original_inputs_sha256_unchanged':originals,
        'whitespace_failures':sum(r['whitespace_failure'] for r in records)}
(root/'results/final_review.json').write_text(json.dumps(review,ensure_ascii=False,indent=2))
print('Reviewed new files:',len(records),'whitespace failures:',review['whitespace_failures'])
if review['whitespace_failures']:
    for r in records:
        if r['whitespace_failure']:print(r['path'],r['diff_check'])
