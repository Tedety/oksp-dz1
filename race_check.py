from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from bench import request
from urllib.error import HTTPError
import json
path='/api/slots?service_id=3&specialist_id=1&from=2026-12-15&to=2026-12-16'
slot=request(path)[3][0]['id']
def book(_):
    try:
        result=request('/api/appointments',{'slot_id':slot,'service_id':3})
        return [201,result[3]['id']]
    except HTTPError as exc:
        return [exc.code,None]
with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(book,range(2)))
assert sorted(x[0] for x in results)==[201,409]
job=next(x[1] for x in results if x[0]==201)
assert slot not in [x['id'] for x in request(path)[3]]
request(f'/api/appointments/{job}/cancel',{})
assert slot in [x['id'] for x in request(path)[3]]
Path('race-check.json').write_text(json.dumps(dict(slot=slot,results=results,restored=True),indent=2),encoding='utf8')
