"""Generate an offline, read-only copy that uses the existing brand assets."""
import json
from pathlib import Path

root = Path(__file__).resolve().parent
template = (root / 'index.html').read_text()
frontend = (root / 'studio.js').read_text()
defaults = json.loads((root / 'migrations' / 'defaults.json').read_text())
defaults['nav'].remove('Admin')
for item in defaults['apps']:
    item['url'] = ''
for editor in defaults['studioEditors']:
    editor['url'] = ''
state = json.dumps(defaults).replace('<', '\\u003c')
scripts = f'<script>window.STUDIO_PREVIEW = {state};\n{frontend}\n</script>'
(root / 'preview.html').write_text(template.replace('<script src="studio.js" defer></script>', scripts))
