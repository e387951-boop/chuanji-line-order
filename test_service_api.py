import json
import threading
import unittest
from http.client import HTTPConnection
from web_server import Handler, ThreadingHTTPServer
from web_store import connect


class ServiceAPI(unittest.TestCase):
 def setUp(self):
  self.db=connect(':memory:')
  self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
  self.server.db=self.db; self.server.demo=True
  self.server.liff_id='test'; self.server.owner=''; self.server.token=''
  self.server.admin_password='unused'; self.server.origin='http://127.0.0.1:'+str(self.server.server_port)
  self.thread=threading.Thread(target=self.server.serve_forever,daemon=True); self.thread.start()
  self.cookie=''; self.csrf=''
  status,data=self.call('/api/session'); self.csrf=data['csrf']
 def tearDown(self):
  self.server.shutdown(); self.server.server_close(); self.thread.join(); self.db.close()
 def call(self,path,data=None,csrf=None):
  conn=HTTPConnection('127.0.0.1',self.server.server_port)
  headers={'Cookie':self.cookie,'Origin':self.server.origin,'X-CSRF-Token':self.csrf if csrf is None else csrf,'Content-Type':'application/json'}
  conn.request('POST' if data is not None else 'GET',path,body=json.dumps(data) if data is not None else None,headers=headers)
  res=conn.getresponse()
  if res.getheader('Set-Cookie'): self.cookie=res.getheader('Set-Cookie').split(';')[0]
  status=res.status; data=json.loads(res.read()); conn.close(); return status,data
 def test_resume_requires_admin_csrf_and_recovery_ack(self):
  from service_recovery import initialize
  initialize(self.db,True);self.db.commit()
  self.assertEqual(self.call('/api/admin/resume',{'acknowledged':True})[0],401)
  self.call('/api/admin/login',{})
  self.assertEqual(self.call('/api/admin/resume',{'acknowledged':True},csrf='bad')[0],403)
  self.assertEqual(self.call('/api/admin/resume',{'acknowledged':False})[0],400)
  self.assertEqual(self.call('/api/admin/resume',{'acknowledged':True})[0],200)
  self.assertTrue(self.call('/api/catalog')[1]['settings']['accepting'])

 def test_day_off_requires_admin_and_csrf(self):
  self.assertEqual(self.call('/api/admin/day-off',{'enabled':True})[0],401)
  self.assertEqual(self.call('/api/admin/login',{})[0],200)
  self.assertEqual(self.call('/api/admin/day-off',{'enabled':True},csrf='bad')[0],403)
  self.assertEqual(self.call('/api/admin/day-off',{'enabled':'yes'})[0],400)
  status,data=self.call('/api/admin/day-off',{'enabled':True})
  self.assertEqual(status,200); self.assertTrue(data['closed_today'])
  self.assertTrue(self.call('/api/catalog')[1]['settings']['closed_today'])
  self.assertFalse(self.call('/api/admin/day-off',{'enabled':False})[1]['closed_today'])
 def test_closed_notification_queued_once_and_contains_exact_text(self):
  self.call('/api/admin/login',{}); self.call('/api/admin/day-off',{'enabled':True})
  self.server.demo=False  # Queue only; no delivery worker exists in this test.
  for _ in range(2): self.assertEqual(self.call('/api/store-entry',{})[0],200)
  rows=self.db.execute('SELECT payload FROM web_outbox').fetchall()
  self.assertEqual(len(rows),1)
  self.assertEqual(json.loads(rows[0][0])['messages'][0]['text'],'今天休息不好意思🙏🙏')
 def test_morning_notice_and_authorization(self):
  from unittest.mock import patch
  from datetime import datetime
  from web_store import TZ
  self.assertEqual(self.call('/api/admin/day-off',{'enabled':True,'mode':'morning'})[0],401)
  self.call('/api/admin/login',{})
  with patch('web_store.datetime') as clock:
   clock.now.return_value=datetime(2026,12,7,10,0,tzinfo=TZ)
   self.assertEqual(self.call('/api/admin/day-off',{'enabled':True,'mode':'invalid'})[0],400)
   self.assertEqual(self.call('/api/admin/day-off',{'enabled':True,'mode':'morning'},csrf='bad')[0],403)
   self.assertEqual(self.call('/api/admin/day-off',{'enabled':True,'mode':'morning'})[1]['closure_mode'],'morning')
   self.server.demo=False
   for _ in range(2): self.assertEqual(self.call('/api/store-entry',{})[0],200)
   rows=self.db.execute('SELECT payload FROM web_outbox').fetchall()
   self.assertEqual(len(rows),1)
   self.assertEqual(json.loads(rows[0][0])['messages'][0]['text'],'不好意思上午有事休息.下午4點正常營業')
   clock.now.return_value=datetime(2026,12,7,16,0,tzinfo=TZ)
   self.assertFalse(self.call('/api/store-entry',{})[1]['closed_today'])
   self.assertEqual(self.db.execute('SELECT count(*) FROM web_outbox').fetchone()[0],1)

 def test_chat_state_requires_order_ownership(self):
  self.assertEqual(self.call('/api/chat-result',{'id':'other','state':'sent'})[0],404)
  user=self.db.execute('SELECT user_id FROM web_sessions').fetchone()[0]
  with self.db: self.db.execute('INSERT INTO web_orders VALUES (?,?,?,?,?)',('mine',user,'idem','{}','test'))
  self.assertEqual(self.call('/api/chat-result',{'id':'mine','state':'arbitrary'})[0],400)
  self.assertEqual(self.call('/api/chat-result',{'id':'mine','state':'sent'})[0],200)
  self.assertEqual(self.db.execute('SELECT state FROM chat_deliveries WHERE order_id=?',('mine',)).fetchone()[0],'sent')
 def test_webhook_signature_boundary(self):
  import base64,hashlib,hmac
  self.server.secret='test-only-secret'
  body=json.dumps({'events':[]}).encode()
  good=base64.b64encode(hmac.new(self.server.secret.encode(),body,hashlib.sha256).digest()).decode()
  for signature,expected in [('bad',403),(good,200)]:
   conn=HTTPConnection('127.0.0.1',self.server.server_port)
   conn.request('POST','/webhook',body=body,headers={'X-Line-Signature':signature,'Content-Type':'application/json'})
   response=conn.getresponse();self.assertEqual(response.status,expected);response.read();conn.close()
 def test_diagnostics_requires_admin(self):
  self.assertEqual(self.call('/api/admin/line-status')[0],401)
  self.call('/api/admin/login',{})
  self.assertEqual(self.call('/api/admin/line-status')[1],{'owners':0,'failed':0,'webhook_ready':False})

if __name__=='__main__': unittest.main()

