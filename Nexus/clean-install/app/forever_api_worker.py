"""Bounded public Forever reference imports; no Retail or user-token fallback."""
import argparse
from datetime import datetime,timezone,timedelta
import json
import os
import re
from urllib.parse import urlsplit,parse_qs,urlencode
from urllib.request import Request,urlopen,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError,URLError
import psycopg
from psycopg.types.json import Jsonb
from api_collect import token

DEFAULT_STATIC='static-1.60.1_70399-forever-us'
def validate_namespace(namespace,region):
    if region not in ('us','eu','kr','tw') or not re.fullmatch(r'static-[0-9]+\.[0-9]+\.[0-9]+_[0-9]+-forever-'+region,namespace):
        raise ValueError('Expected a versioned Forever namespace for this region')
    return namespace

def endpoint(region,path,namespace):
    return f'https://{region}.api.blizzard.com{path}?'+urlencode({'namespace':namespace,'locale':'en_US'})

def media_url(payload,item_id,region,namespace):
    value=payload.get('media',{}).get('key',{}).get('href')
    if not value:return endpoint(region,f'/data/wow/media/item/{item_id}',namespace)
    u=urlsplit(value)
    if u.scheme!='https' or u.netloc!=region+'.api.blizzard.com' or u.path!=f'/data/wow/media/item/{item_id}' or parse_qs(u.query).get('namespace')!=[namespace]:
        raise ValueError('Unexpected media identity or namespace')
    return value

def icon_url(payload,region):
    for asset in payload.get('assets',[]):
        if asset.get('key')=='icon':
            value=asset.get('value','');u=urlsplit(value)
            if u.scheme=='https' and u.netloc=='render.worldofwarcraft.com' and u.path.startswith('/forever-'+region+'/icons/'):
                return value
            raise ValueError('Unexpected Forever icon origin')
    return None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def get(url,bearer,opener=None):
    opener=opener or build_opener(NoRedirect).open
    try:
        with opener(Request(url,headers={'Authorization':'Bearer '+bearer}),timeout=15) as r:
            raw=r.read(8*1024*1024+1)
            if len(raw)>8*1024*1024:raise ValueError('Oversized reference response')
            data=json.loads(raw)
            if not isinstance(data,dict):raise ValueError('Invalid reference response')
            return r.status,data,None
    except HTTPError as e:
        status,retry=e.code,e.headers.get('Retry-After');e.close();return status,None,retry
    except (URLError,TimeoutError):return 599,None,None
    except (ValueError,TypeError):return 598,None,None

def retry_delay(status,retry=None):
    if status==200:return timedelta(days=7)
    if status in (403,404,422,598):return timedelta(days=1)
    if status==429:
        try:return timedelta(seconds=max(60,min(86400,int(retry))))
        except (ValueError,TypeError):return timedelta(hours=1)
    return timedelta(minutes=15)

def run(region,namespace,limit):
    validate_namespace(namespace,region)
    with psycopg.connect(os.environ['DATABASE_URL'],autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(hashtextextended('nexus-forever-reference',0))").fetchone()[0]:return
        # Read only observed Forever IDs, including newly captured equipment,
        # bags and storage. A generic Retail market ID never seeds this queue.
        ids=conn.execute('''WITH observed AS (
          SELECT DISTINCT v #>> '{}' AS id FROM nexus.current_omni_records r
          CROSS JOIN LATERAL jsonb_path_query(r.payload,'$.data.**.itemID') v
          WHERE r.namespace='forever-main-account' AND r.record_kind='omni_section'
          AND r.record_key IN ('inventory','equipment','storage')
          UNION SELECT item_id::text FROM nexus.current_inventory WHERE namespace='forever-main-account'
        ), valid AS MATERIALIZED (SELECT CASE WHEN id ~ '^[0-9]{1,9}$' THEN id::bigint END AS item_id FROM observed)
          SELECT o.item_id FROM valid o LEFT JOIN nexus.forever_api_items m
          ON m.region=%s AND m.item_id=o.item_id AND m.api_namespace=%s
          WHERE o.item_id>0 AND (m.next_check IS NULL OR m.next_check<=now())
          ORDER BY o.item_id LIMIT %s''',(region,namespace,limit)).fetchall()
        checks=[('classes','/data/wow/playable-class/index',namespace),('races','/data/wow/playable-race/index',namespace),
                ('realm_index','/data/wow/realm/index','dynamic-forever-'+region),
                ('realm_search','/data/wow/search/realm','dynamic-forever-'+region),
                ('connected_realms','/data/wow/connected-realm/index','dynamic-forever-'+region),
                ('commodities','/data/wow/auctions/commodities','dynamic-forever-'+region)]
        due=[]
        for resource,path,ns in checks:
            row=conn.execute('SELECT next_check<=now() FROM nexus.forever_api_checks WHERE region=%s AND resource=%s AND api_namespace=%s',(region,resource,ns)).fetchone()
            if not row or row[0]:due.append((resource,path,ns))
        if not ids and not due:print(json.dumps({'status':'current','client':'forever'}));return
        bearer=token();cached=0
        for resource,path,ns in due:
            url=endpoint(region,path,ns);status,data,retry=get(url,bearer);now=datetime.now(timezone.utc)
            delay=timedelta(days=1) if status==200 else retry_delay(status,retry)
            conn.execute('''INSERT INTO nexus.forever_api_checks(region,resource,api_namespace,endpoint,status,payload,observed_at,checked_at,next_check)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(region,resource,api_namespace) DO UPDATE SET
              endpoint=excluded.endpoint,status=excluded.status,payload=coalesce(excluded.payload,nexus.forever_api_checks.payload),
              observed_at=coalesce(excluded.observed_at,nexus.forever_api_checks.observed_at),checked_at=excluded.checked_at,next_check=excluded.next_check''',
              (region,resource,ns,url,status,Jsonb(data) if data is not None else None,now if data is not None else None,now,now+delay))
            print(json.dumps({'resource':resource,'status':status,'results':len(data.get('results',[])) if data and resource=='realm_search' else None}),flush=True)
            if status in (401,429) or (resource in ('classes','races') and status==403):return
        for (item_id,) in ids:
            status,data,retry=get(endpoint(region,f'/data/wow/item/{item_id}',namespace),bearer)
            media,media_status,icon=None,None,None
            if status==200:
                if data.get('id')!=item_id or not isinstance(data.get('name'),str):
                    status,data=422,None
                if status==200:
                    try:
                        media_status,media,media_retry=get(media_url(data,item_id,region,namespace),bearer)
                        if media_status==200:
                            if media.get('id')!=item_id:raise ValueError('Item media identity mismatch')
                            icon=icon_url(media,region)
                        if media_status in (401,429):retry=media_retry
                    except ValueError:media_status,media=422,None
            at=datetime.now(timezone.utc);effective=status if status!=200 or media_status==200 else media_status
            conn.execute('''INSERT INTO nexus.forever_api_items(region,item_id,api_namespace,payload,media,icon,details_status,media_status,details_at,media_at,checked_at,next_check)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(region,item_id,api_namespace) DO UPDATE SET
              payload=CASE WHEN excluded.details_status=200 THEN excluded.payload ELSE nexus.forever_api_items.payload END,
              media=CASE WHEN excluded.media_status=200 THEN excluded.media ELSE nexus.forever_api_items.media END,
              icon=CASE WHEN excluded.media_status=200 THEN excluded.icon ELSE nexus.forever_api_items.icon END,
              details_status=excluded.details_status,media_status=excluded.media_status,
              details_at=coalesce(excluded.details_at,nexus.forever_api_items.details_at),media_at=coalesce(excluded.media_at,nexus.forever_api_items.media_at),
              checked_at=excluded.checked_at,next_check=excluded.next_check''',
              (region,item_id,namespace,Jsonb(data or {}),Jsonb(media or {}),icon,status,media_status,at if status==200 else None,at if media_status==200 else None,at,at+retry_delay(effective,retry)))
            if status==200:
                conn.execute("INSERT INTO nexus.item_name_evidence(namespace,item_id,name,source) VALUES('forever-main-account',%s,%s,'Blizzard Forever item API') ON CONFLICT DO NOTHING",(item_id,data['name']));cached+=1
            if effective in (401,429):break
        print(json.dumps({'client':'forever','items_checked':len(ids),'items_cached':cached,'namespace':namespace}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--region',default='us');p.add_argument('--namespace',default=os.environ.get('FOREVER_STATIC_NAMESPACE',DEFAULT_STATIC));p.add_argument('--limit',type=int,default=30);a=p.parse_args()
    run(a.region,a.namespace,max(1,min(100,a.limit)))
