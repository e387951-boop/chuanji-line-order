"""Owner alerts and explicit reopening after an empty storage startup."""
import hashlib,secrets
from web_store import settings,js,nowstr,enqueue,Problem
from receipt_delivery import recipients

def initialize(db,fresh=False):
 if fresh:
  config=settings(db)
  config.update(accepting=False,recovery_required=True,recovery_event_id=secrets.token_hex(16),recovery_detected_at=nowstr())
  db.execute('UPDATE web_settings SET data=? WHERE id=1',(js(config),))

def schedule(db,configured,origin):
 config=settings(db); event=config.get('recovery_event_id')
 if not event: return
 key='system-recovery:'+event
 if config.get('accepting') or not config.get('recovery_required'):
  db.execute("UPDATE web_outbox SET state='cancelled' WHERE order_id=? AND state='queued'",(key,)); return
 text='【川記系統警報｜目前暫停接單】\n系統啟動時發現新的空資料庫，已暫停接受訂單。這不是休息一天設定。\n請先確認菜單、價格與通知設定；登入後台後按「恢復接單」即可手動開啟。\n'+origin.rstrip('/')+'/admin\n若需要協助，請將這則通知轉告協助維護程式的人員。'
 for owner in recipients(db,configured):
  kind='owner:'+hashlib.sha256(owner.encode()).hexdigest()[:20]
  if not db.execute('SELECT 1 FROM web_outbox WHERE id=?',(key+':'+kind,)).fetchone():
   enqueue(db,key,owner,kind,[{'type':'text','text':text}])

def resume(db,acknowledged=False):
 config=settings(db)
 if config.get('recovery_required') and acknowledged is not True: raise Problem('請先確認資料重建提示與菜單，再恢復接單')
 config.update(accepting=True,recovery_required=False,closed_date='',morning_closed_date='',last_reopened_at=nowstr())
 db.execute('UPDATE web_settings SET data=? WHERE id=1',(js(config),))
 event=config.get('recovery_event_id')
 if event: db.execute("UPDATE web_outbox SET state='cancelled' WHERE order_id=? AND state='queued'",('system-recovery:'+event,))
 return {'ok':True}
