import os,json
from pathlib import Path
from app_baseline import Database,dispatch,DSN,OPTIONS
import psycopg
from psycopg.rows import dict_row
out=[]
class TraceDB(Database):
    def query(self,sql,*args):
        out.append({'sql':sql.strip(),'parameters':args})
        return super().query(sql,*args)
with psycopg.connect(DSN,options=OPTIONS,row_factory=dict_row) as c:
    db=TraceDB(c)
    status,rows=dispatch(db,'GET','/api/slots',{'service_id':'3'},None)
    assert status==200
Path('sql-trace.json').write_text(json.dumps(dict(query_count=db.queries,rows=len(rows),queries=out),indent=2,default=str),encoding='utf8')
