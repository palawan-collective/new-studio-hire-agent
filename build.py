"""Validate the production entry point and produce the standalone preview."""
import json
import tomllib
from pathlib import Path
from app import app

root = Path(__file__).resolve().parent
for name in ('app.py','server.py','make_preview.py'):
    source = root / name
    compile(source.read_text(), str(source), 'exec')

project = tomllib.loads((root / 'pyproject.toml').read_text())['project']
requirements = (root / 'requirements.txt').read_text().splitlines()
assert set(project['dependencies']) == set(requirements), 'Vercel and local dependencies differ.'

template = (root / 'index.html').read_text()
assert '<script src="studio.js" defer></script>' in template
configuration = json.loads((root / 'migrations' / 'defaults.json').read_text())
for asset in [configuration['logo'], configuration['hero'],
              *(tool['image'] for tool in configuration['studioEditors'])]:
    assert (root / asset).is_file(), f'Missing build asset: {asset}'

paths = {route.rule for route in app.url_map.iter_rules()}
for route in ('/', '/api/auth', '/api/health', '/api/checkout', '/api/admin/state'):
    assert route in paths, f'Missing application route: {route}'

import make_preview  # Generates preview.html without production configuration.
print(f'Studio build verified ({len(paths)} route patterns; standalone preview generated).')
