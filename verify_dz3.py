import json, re
from pathlib import Path
from bench import request
from app import DSN, OPTIONS
import psycopg

root=Path(__file__).resolve().parent
def save(name,data):
    (root/name).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf8')
global_path='/api/slots?service_id=3'
filtered='/api/slots?service_id=3&specialist_id=1&from=2026-12-15&to=2026-12-16'
import sys
if sys.argv[1]=='sql':
    result=request(global_path)
    assert result[3]==json.loads((root/'baseline.json').read_text(encoding='utf8'))[3]
    save('sql-only.json', result)
    save('filtered-sql.json',request(filtered))
    src=(root/'app.py').read_text(encoding='utf8')
    sql=re.search(r'rows = db.query\("""\s*(SELECT t.id, p.name AS specialist.*?LIMIT 50)\s*"""',src,re.S).group(1)
    with psycopg.connect(DSN,options=OPTIONS) as c:
        plan=c.execute('EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) '+sql,(3,None,None,None,None,None,None)).fetchone()[0]
    save('plan-after.json',plan)
else:
    cold=request(filtered); warm=request(filtered)
    assert cold[3]==warm[3] and warm[2]==0 and cold[3]
    other=request(filtered.replace('specialist_id=1','specialist_id=2'))
    assert other[2]>0
    slot=cold[3][0]['id']
    booked=request('/api/appointments',{'slot_id':slot,'service_id':3})
    updated=request(filtered)
    assert updated[2]>0 and slot not in [x['id'] for x in updated[3]]
    cancelled=request('/api/appointments/'+str(booked[3]['id'])+'/cancel',{})
    restored=request(filtered)
    assert restored[2]>0 and slot in [x['id'] for x in restored[3]]
    save('cache-check.json',dict(cold=cold,warm=warm,other=other,booked=booked,updated=updated,cancelled=cancelled,restored=restored))
