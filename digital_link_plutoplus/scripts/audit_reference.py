"""Static audit only: never imports or executes reference code."""
import ast
import hashlib
import json
from pathlib import Path
import yaml

root = Path(__file__).resolve().parents[1]
records = []
for path in sorted((root / 'reference').rglob('*')):
    if path.suffix not in ('.grc', '.py'):
        continue
    raw = path.read_bytes()
    record = {'path': str(path.relative_to(root)), 'sha256': hashlib.sha256(raw).hexdigest()}
    text = raw.decode('utf-8-sig')
    if path.suffix == '.grc':
        data = yaml.safe_load(text)
        record['blocks'] = [{'name': b.get('name'), 'id': b.get('id'), 'parameters': b.get('parameters')} for b in data.get('blocks', [])]
        record['connections'] = data.get('connections', [])
    else:
        tree = ast.parse(text)
        record['imports'] = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        record['calls'] = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    records.append(record)
(root / 'results/reference_static_audit.json').write_text(json.dumps(records, ensure_ascii=False, indent=2))
for r in records:
    print(r['path'], len(r.get('blocks', [])), 'blocks,', len(r.get('connections', [])), 'connections')
    if Path(r['path']).name in ['full_test.grc','TX.grc','RX.grc','TX_fixed.grc','RX_fixed.grc','ldpc_coder_decoder.grc','audio_radio_simulation.grc']:
        print('  BLOCKS:', [(b['name'], b['id']) for b in r['blocks']])
        print('  CONNECTIONS:', r['connections'])
