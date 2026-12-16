"""Offline commercial evidence repository. No production connection entry point."""
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

KINDS = {'DISCOVERY','HISTORY','COMPETITION','FINANCE','SOURCING'}
MAX_BYTES = 2*1024*1024
UTC = dt.timezone.utc

def timestamp(value):
    if not isinstance(value,dt.datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('UTC_TIMESTAMP_REQUIRED')
    return value.astimezone(UTC)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False,ensure_ascii=True)

def record(asin,kind,source_ref,collected,expires,payload):
    """Only simulated inputs accepted at this stage; provenance cannot be promoted."""
    if not isinstance(asin,str) or not re.fullmatch('[A-Z0-9]{10}',asin): raise ValueError('INVALID_ASIN')
    if kind not in KINDS: raise ValueError('INVALID_KIND')
    if not isinstance(source_ref,str) or not re.fullmatch('[A-Za-z0-9:_-]{1,160}',source_ref): raise ValueError('INVALID_SOURCE_REFERENCE')
    collected,expires=timestamp(collected),timestamp(expires)
    if expires<=collected: raise ValueError('INVALID_EXPIRY')
    if not isinstance(payload,dict) or payload.get('evidence_kind')!='SIMULATED' or payload.get('commercial_eligible') is not False: raise ValueError('SIMULATION_ONLY')
    if payload.get('asin')!=asin or payload.get('marketplace')!='UK': raise ValueError('IDENTITY_MISMATCH')
    body=canonical(payload)
    if len(body.encode())>MAX_BYTES: raise ValueError('PAYLOAD_LIMIT')
    identity=canonical([asin,kind,source_ref,collected.isoformat()])
    return dict(id=hashlib.sha256(identity.encode()).hexdigest(),asin=asin,kind=kind,source_ref=source_ref,collected=collected,expires=expires,payload=body,digest=hashlib.sha256(body.encode()).hexdigest())

def view(row,now):
    now=timestamp(now)
    if now<row['collected'] or now>=row['expires']:
        return {'asin':row['asin'],'kind':row['kind'],'status':'DATA_WITHHELD','payload':None,'commercial_eligible':False}
    if hashlib.sha256(row['payload'].encode()).hexdigest()!=row['digest']: raise ValueError('PAYLOAD_INTEGRITY_FAILURE')
    return {'asin':row['asin'],'kind':row['kind'],'status':'SIMULATED_EVIDENCE','payload':json.loads(row['payload']),'source_ref':row['source_ref'],'collected':row['collected'].isoformat(),'expires':row['expires'].isoformat(),'commercial_eligible':False}

class OfflineStore:
    def __init__(self,conn):
        # Explicit test database guard; production role wiring is not implemented.
        self.conn=conn
        with conn,conn.cursor() as c:
            c.execute('SELECT current_database(), current_user')
            if c.fetchone()!=('keepatest','keepatest'): raise ValueError('TEST_DATABASE_REQUIRED')
    def put(self,asin,kind,source_ref,collected,expires,payload):
        r=record(asin,kind,source_ref,collected,expires,payload)
        with self.conn,self.conn.cursor() as c:
            c.execute('INSERT INTO public.phase51d_evidence (id,asin,kind,source_ref,collected,expires,payload,digest) VALUES (%(id)s,%(asin)s,%(kind)s,%(source_ref)s,%(collected)s,%(expires)s,%(payload)s,%(digest)s) ON CONFLICT (id) DO NOTHING',r)
            if c.rowcount==1: return 'INSERTED'
            c.execute('SELECT digest,expires FROM public.phase51d_evidence WHERE id=%s',(r['id'],))
            if c.fetchone()!=(r['digest'],r['expires']): raise ValueError('IMMUTABLE_EVIDENCE_CONFLICT')
            return 'ALREADY_STORED'
    def read(self,asin,now):
        if not isinstance(asin,str) or not re.fullmatch('[A-Z0-9]{10}',asin): raise ValueError('INVALID_ASIN')
        with self.conn,self.conn.cursor() as c:
            c.execute('SELECT id,asin,kind,source_ref,collected,expires,payload,digest FROM public.phase51d_evidence WHERE asin=%s ORDER BY collected,id',(asin,))
            keys=['id','asin','kind','source_ref','collected','expires','payload','digest']
            return [view(dict(zip(keys,r)),now) for r in c.fetchall()]
