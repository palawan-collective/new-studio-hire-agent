"""Exercise write-origin protection without database or storage credentials."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROBE = '''
import json
import server
@server.app.post('/__origin_probe')
def probe():
    return 'ok'
client = server.app.test_client()
origins = [
    'https://deployment.example.vercel.app',
    'https://branch.example.vercel.app',
    'https://studio.example.invalid',
    'https://unrelated.vercel.app',
]
codes = [client.post('/__origin_probe', headers={'Origin': origin}).status_code for origin in origins]
cross_site = client.post('/__origin_probe', headers={'Origin': origins[0], 'Sec-Fetch-Site':'cross-site'}).status_code
print(json.dumps({'codes':codes, 'cross_site':cross_site, 'origin':server.ORIGIN}))
'''


class Origins(unittest.TestCase):
    def run_probe(self, **settings):
        env = dict(os.environ)
        for name in ('DATABASE_URL', 'PUBLIC_ORIGIN', 'VERCEL', 'VERCEL_ENV',
                     'VERCEL_URL', 'VERCEL_BRANCH_URL', 'STUDIO_ENV'):
            env.pop(name, None)
        env.update(settings)
        output = subprocess.check_output([sys.executable, '-c', PROBE], cwd=ROOT, env=env, text=True)
        return json.loads(output)

    def test_preview_deployment_and_branch_hosts_accept_writes(self):
        result = self.run_probe(VERCEL='1', VERCEL_ENV='preview',
                                VERCEL_URL='deployment.example.vercel.app',
                                VERCEL_BRANCH_URL='branch.example.vercel.app')
        self.assertEqual(result['codes'], [200, 200, 403, 403])
        self.assertEqual(result['cross_site'], 403)
        self.assertEqual(result['origin'], 'https://deployment.example.vercel.app')

    def test_preview_accepts_new_hosts_with_existing_public_origin(self):
        result = self.run_probe(VERCEL='1', VERCEL_ENV='preview',
                                VERCEL_URL='deployment.example.vercel.app',
                                VERCEL_BRANCH_URL='branch.example.vercel.app',
                                PUBLIC_ORIGIN='https://studio.example.invalid')
        self.assertEqual(result['codes'], [200, 200, 200, 403])

    def test_production_requires_explicit_origin(self):
        result = self.run_probe(VERCEL='1', VERCEL_ENV='production',
                                VERCEL_URL='deployment.example.vercel.app')
        self.assertEqual(result['codes'], [503, 503, 503, 503])

    def test_production_only_accepts_configured_origin(self):
        result = self.run_probe(VERCEL='1', VERCEL_ENV='production',
                                VERCEL_URL='deployment.example.vercel.app',
                                VERCEL_BRANCH_URL='branch.example.vercel.app',
                                PUBLIC_ORIGIN='https://studio.example.invalid')
        self.assertEqual(result['codes'], [403, 403, 200, 403])

    def test_preview_variables_outside_vercel_are_not_trusted(self):
        result = self.run_probe(VERCEL_ENV='preview',
                                VERCEL_URL='deployment.example.vercel.app',
                                PUBLIC_ORIGIN='https://studio.example.invalid')
        self.assertEqual(result['codes'], [403, 403, 200, 403])


if __name__ == '__main__':
    unittest.main()
