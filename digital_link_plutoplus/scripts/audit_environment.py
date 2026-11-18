"""Read-only environment audit. Run in the intended Python environment."""
import importlib
import json
import platform
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
report = {'python': sys.version, 'executable': sys.executable,
          'architecture': platform.machine(), 'platform': platform.platform(), 'modules': {}}
for name in ['numpy', 'scipy', 'pytest', 'matplotlib', 'yaml', 'gnuradio.gr', 'gnuradio.iio', 'iio']:
    try:
        mod = importlib.import_module(name)
        version = getattr(mod, '__version__', None)
        if name == 'gnuradio.gr':
            version = mod.version()
        if name == 'iio':
            version = str(getattr(mod, 'version', None))
        report['modules'][name] = {'status': 'OK', 'version': version, 'path': mod.__file__}
    except Exception as exc:
        report['modules'][name] = {'status': 'ERROR', 'error': repr(exc)}
for command in ['sw_vers', 'gnuradio-companion', 'grcc', 'iio_info']:
    report[command] = shutil.which(command)
report['sw_vers_output'] = subprocess.check_output(['sw_vers'], text=True)
(root/'results/environment.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps(report, ensure_ascii=False, indent=2))
