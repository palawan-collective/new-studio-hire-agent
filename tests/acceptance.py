"""Run against a disposable or isolated Studio instance with a seeded admin."""
import copy
import json
import os
import unittest
import urllib.error
import urllib.request
import uuid
from http.cookiejar import CookieJar
from pathlib import Path

BASE_URL = os.getenv('STUDIO_TEST_URL', 'http://127.0.0.1:3000').rstrip('/')
ADMIN_EMAIL = os.getenv('STUDIO_TEST_ADMIN_EMAIL')
ADMIN_PASSWORD = os.getenv('STUDIO_TEST_ADMIN_PASSWORD')
TEST_PASSWORD = 'Studio-test-' + uuid.uuid4().hex
ROOT = Path(__file__).resolve().parents[1]


class Client:
    def __init__(self):
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def send(self, route, method='GET', data=None, headers=None):
        headers = dict(headers or {})
        if isinstance(data, dict):
            data = json.dumps(data).encode()
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(BASE_URL + '/api/' + route, method=method, data=data, headers=headers)
        try:
            response = self.client.open(request, timeout=20)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            raw = response.read()
            if raw and 'application/json' in response.headers.get('Content-Type',''):
                raw = json.loads(raw)
            return response.status, raw

    def login(self, email, password):
        return self.send('auth','POST',{'action':'login','email':email,'password':password})

    def register(self):
        email='customer-'+uuid.uuid4().hex[:10]+'@example.invalid'
        code, _ = self.send('auth','POST',{'action':'register','email':email,'password':TEST_PASSWORD})
        assert code == 200, code
        return email


class StudioAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.customer = Client()
        cls.email = cls.customer.register()
        cls.other = Client()
        cls.other_email = cls.other.register()
        cls.admin = Client()
        if not ADMIN_EMAIL or not ADMIN_PASSWORD:
            raise RuntimeError('Set STUDIO_TEST_ADMIN_EMAIL and STUDIO_TEST_ADMIN_PASSWORD for the isolated instance.')
        assert cls.admin.login(ADMIN_EMAIL, ADMIN_PASSWORD)[0] == 200

    def test_access_and_neon(self):
        public = Client()
        self.assertEqual(public.send('health')[1]['database'], 'postgresql')
        self.assertEqual(public.send('admin/state')[0], 401)
        self.assertEqual(self.customer.send('admin/state')[0], 403)
        self.assertEqual(self.customer.send('audit')[0], 403)
        self.assertEqual(self.customer.send('users')[0], 403)
        self.assertEqual(self.customer.send('skills')[0], 403)
        self.assertEqual(public.send('state','PUT',{})[0], 405)
        self.assertEqual(public.send('api-missing')[0], 404)
        self.assertEqual(public.send('checkout','POST',{})[0], 401)
        self.assertEqual(self.customer.send('checkout','POST',{}, {'Origin':'https://cross-origin.example'})[0], 403)
        self.assertEqual(self.customer.send('auth')[1]['user']['email'], self.email)

    def test_free_entitlement_and_disabled_paid_checkout(self):
        first = self.customer.send('checkout','POST',{'currency':'PHP'})
        retry = self.customer.send('checkout','POST',{'currency':'EUR'})
        self.assertEqual(first[0], 201)
        self.assertEqual(first[1]['id'], retry[1]['id'])
        self.assertEqual(first[1]['amount'], 0)
        self.assertTrue(self.customer.send('state')[1]['entitled'])
        self.assertEqual(self.other.send('orders')[1], [])
        self.assertEqual(self.customer.send('payments','POST',{'reference':'test'})[0], 403)

    def test_projects_and_ownership(self):
        code, created = self.customer.send('projects','POST',{'name':'Sample project','folder':'Brand assets'})
        self.assertEqual(code, 201)
        path = 'projects/'+created['id']
        self.assertEqual(self.other.send('projects')[1], [])
        self.assertEqual(self.other.send(path,'DELETE')[0], 404)
        self.assertEqual(self.customer.send(path,'PUT',{'name':'Renamed project','folder':'Launch'})[0], 200)
        self.assertEqual(self.customer.send('projects')[1][0]['folder'],'Launch')
        self.assertEqual(self.customer.send(path,'DELETE')[0],200)

    def test_admin_catalogue_revision_and_gcash(self):
        original = self.admin.send('admin/state')[1]
        configuration = copy.deepcopy(original['payload'])
        identifier = 824729093
        configuration['apps'].insert(0,{'id':identifier,'name':'Acceptance Tool','status':'free','url':'https://example.com/editor',
                                        'children':[{'name':'Child editor','status':'free','url':'https://example.com/child'}]})
        configuration['plan'].update(PHP=149, gcashQR='assets/logo.webp', instructions='Verify payment manually.')
        try:
            status, update = self.admin.send('admin/state','PUT',{'revision':original['revision'],'payload':configuration})
            self.assertEqual(status,200,update)
            self.assertEqual(self.admin.send('admin/state','PUT',original)[0],409)
            public = Client()
            first = public.send('tools')[1][0]
            self.assertEqual(first['name'],'Acceptance Tool')
            self.assertEqual(first['url'],'')
            self.assertEqual(first['children'][0]['url'],'')
            self.customer.send('checkout','POST',{})
            self.assertEqual(self.customer.send('tools')[1][0]['url'],'https://example.com/editor')
            self.assertEqual(public.send('plans')[1]['PHP'],0)
            self.assertNotIn('gcashQR',public.send('plans')[1])
        finally:
            current = self.admin.send('admin/state')[1]
            if current['revision'] != original['revision']:
                code, result = self.admin.send('admin/state','PUT',{'revision':current['revision'],'payload':original['payload']})
                self.assertEqual(code,200,result)

    def test_media_validation_isolation_and_preview(self):
        example = (ROOT/'assets'/'logo.webp').read_bytes()
        headers={'Content-Type':'image/webp','X-Filename':'studio-logo.webp'}
        self.assertEqual(self.customer.send('media','POST',example,headers)[0],403)
        self.assertEqual(self.customer.send('storage','POST',b'bad',headers)[0],400)
        status, file = self.customer.send('storage','POST',example,headers)
        self.assertEqual(status,201,file)
        route='storage/'+file['id']
        self.assertEqual(self.customer.send(route)[1],example)
        self.assertEqual(self.other.send(route)[0],404)
        self.assertEqual(self.customer.send(route,'PUT',{'name':'renamed.webp'})[1]['name'],'renamed.webp')
        self.assertEqual(self.customer.send(route,'DELETE')[0],200)
        video=(ROOT/'tests'/'sample.mp4').read_bytes()
        code, entry = self.admin.send('media','POST',video,{'Content-Type':'video/mp4','X-Filename':'studio-demo.mp4'})
        self.assertEqual(code,201,entry)
        video_path='media/'+entry['id']
        self.assertEqual(self.admin.send(video_path,headers={'Range':'bytes=0-31'}),(206,video[:32]))
        self.assertEqual(Client().send(video_path)[0],404)
        self.assertEqual(self.admin.send(video_path,'DELETE')[0],200)

    def test_team_invite_and_permissions(self):
        _, team = self.customer.send('teams','POST',{'name':'Design team'})
        route = 'teams/'+team['id']
        self.assertEqual(self.customer.send(route,'HEAD')[0],200)
        self.assertEqual(self.other.send(route)[0],403)
        code, result = self.customer.send(route+'/invitations','POST',{'email':self.other_email,'role':'member'})
        self.assertEqual(code,201,result)
        token=result['link'].split('#invite=',1)[1]
        self.assertEqual(self.customer.send('teams/invitations/accept','POST',{'token':token})[0],404)
        self.assertEqual(self.other.send('teams/invitations/accept','POST',{'token':token})[0],200)
        self.assertEqual(self.other.send(route)[0],200)
        self.assertEqual(self.other.send(route,'PUT',{'name':'Restricted'})[0],403)
        self.assertEqual(self.customer.send(route,'DELETE')[0],200)

    def test_guide_editing_and_audit(self):
        code, entry = self.admin.send('guide','POST',{'name':'Test tutorial','description':'Open the workspace.','keys':'tutorial'})
        self.assertEqual(code,201,entry)
        try:
            found = Client().send('guide')[1]
            self.assertIn(entry['id'],[row['id'] for row in found])
            self.assertTrue(self.admin.send('audit')[1])
        finally:
            self.assertEqual(self.admin.send('guide/'+entry['id'],'DELETE')[0],200)


if __name__ == '__main__':
    unittest.main(verbosity=2)
