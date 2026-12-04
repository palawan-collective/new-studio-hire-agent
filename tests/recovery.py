"""Verify single-use recovery tokens against the configured test database."""
import os
import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class Recovery(unittest.TestCase):
    def test_reset_token_lifecycle(self):
        client = server.app.test_client()
        address = 'reset-'+uuid4().hex[:10]+'@example.invalid'
        original = 'temporary-password-' + uuid4().hex
        new_password = 'replacement-password-' + uuid4().hex
        with patch.object(server, 'ORIGIN', 'https://studio.example.invalid'), \
             patch.dict(os.environ, {'SMTP_HOST':'smtp.example.invalid'}), \
             patch.object(server.smtplib, 'SMTP_SSL') as smtp:
            self.assertEqual(client.post('/api/auth',json={'action':'register','email':address,'password':original}).status_code,200)
            self.assertEqual(client.post('/api/auth',json={'action':'forgot','email':address}).status_code,200)
            sent = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
            token = re.search(r'#reset=([a-zA-Z0-9_-]+)', sent.get_content()).group(1)
            reset = {'action':'reset','token':token,'password':new_password}
            self.assertEqual(client.post('/api/auth',json=reset).status_code,200)
            self.assertIsNone(client.get('/api/auth').json['user'])
            self.assertEqual(client.post('/api/auth',json=reset).status_code,400)
            self.assertEqual(client.post('/api/auth',json={'action':'login','email':address,'password':original}).status_code,401)
            self.assertEqual(client.post('/api/auth',json={'action':'login','email':address,'password':new_password}).status_code,200)


if __name__ == '__main__':
    unittest.main(verbosity=2)
