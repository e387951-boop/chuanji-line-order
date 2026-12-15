import unittest,json
from web_store import connect,settings,Problem
from service_recovery import initialize,schedule,resume
class RecoveryTests(unittest.TestCase):
 def setUp(self): self.db=connect(':memory:');self.owner='U'+'a'*32
 def tearDown(self): self.db.close()
 def test_new_database_alert_uses_environment_and_deduplicates(self):
  initialize(self.db,True);self.assertFalse(settings(self.db)['accepting'])
  schedule(self.db,self.owner,'https://example.com')
  job=self.db.execute('select * from web_outbox').fetchone()
  self.assertEqual(job['recipient'],self.owner)
  self.assertIn('https://example.com/admin',job['payload'])
  initialize(self.db,False);schedule(self.db,self.owner,'https://example.com')
  self.assertEqual(self.db.execute('select count(*) from web_outbox').fetchone()[0],1)
  self.assertEqual(self.db.execute('select retry_key from web_outbox').fetchone()[0],job['retry_key'])
 def test_resume_requires_ack_and_cancels_pending_alert(self):
  initialize(self.db,True);schedule(self.db,self.owner,'https://example.com')
  with self.assertRaises(Problem): resume(self.db)
  resume(self.db,True);schedule(self.db,self.owner,'https://example.com')
  self.assertTrue(settings(self.db)['accepting']);self.assertFalse(settings(self.db)['recovery_required'])
  self.assertEqual(self.db.execute('select state from web_outbox').fetchone()[0],'cancelled')
 def test_existing_database_no_false_alert_or_state_change(self):
  original=settings(self.db);initialize(self.db,False);schedule(self.db,self.owner,'https://example.com')
  self.assertEqual(settings(self.db),original)
  self.assertEqual(self.db.execute('select count(*) from web_outbox').fetchone()[0],0)
 def test_missing_recipient_can_be_added_later(self):
  initialize(self.db,True);schedule(self.db,'','https://example.com')
  self.assertEqual(self.db.execute('select count(*) from web_outbox').fetchone()[0],0)
  schedule(self.db,self.owner,'https://example.com')
  self.assertEqual(self.db.execute('select count(*) from web_outbox').fetchone()[0],1)
if __name__=='__main__': unittest.main()
