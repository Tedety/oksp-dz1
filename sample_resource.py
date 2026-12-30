import json,statistics,subprocess,time
from pathlib import Path
from app import DSN,OPTIONS
import psycopg
from seed import seed
from bench import request
root=Path(__file__).resolve().parent
output={}
for rate in [1,8]:
    seed('work')
    # This is a diagnostic repeat; the primary tests already start with a fresh process.
    request('/api/slots?service_id=3')
    command=['docker','run','--rm','-v',str(root/'load')+':/load','grafana/k6:0.55.0','run','--quiet','-e','BASE=http://host.docker.internal:8766','-e','MODE=heavy','-e',f'RATE={rate}','-e','DURATION=30s','/load/step.js']
    p=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    samples=[]
    with psycopg.connect(DSN,options=OPTIONS,autocommit=True) as c:
        while p.poll() is None:
            row=c.execute("""SELECT count(*) FILTER (WHERE state='active'), count(*) FILTER (WHERE state='active' AND wait_event_type='Lock'), count(*) FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()""").fetchone()
            samples.append(list(row));time.sleep(.3)
    output[str(rate)]={'samples':samples,'active_max':max(x[0] for x in samples),'active_p95':sorted(x[0] for x in samples)[int(.95*(len(samples)-1))],'lock_max':max(x[1] for x in samples),'connections_max':max(x[2] for x in samples),'k6':p.communicate()[0].decode(errors='replace')}
    (root/'resource-after.json').write_text(json.dumps(output,indent=2,ensure_ascii=False),encoding='utf8')
