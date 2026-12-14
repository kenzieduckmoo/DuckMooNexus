"""Public Forever profiles, linked only to independently captured character GUIDs."""
import argparse,os,re,unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit,urlunsplit,parse_qs,parse_qsl,urlencode,quote
import psycopg
from api_collect import token
from character_api_worker import persist,SECTIONS
from forever_api_worker import get,endpoint

ACCOUNT='forever-main-account'
def normalized(v):return unicodedata.normalize('NFC',str(v or '')).casefold()
def slug_for(p):
    first,surname=p.get('firstName') or p.get('name'),p.get('surname')
    if not isinstance(first,str) or not isinstance(surname,str) or not first.strip() or not surname.strip():return None
    return normalized(first.strip()+'-'+surname.strip())

def valid_link(url,region,slug):
    p=urlsplit(url)
    if p.scheme!='https' or p.netloc!=region+'.api.blizzard.com' or p.fragment:return False
    query=parse_qs(p.query)
    return p.path.startswith('/profile/wow/character/'+quote(slug,safe='')+'/') and query.get('namespace')==['profile-forever-'+region] and set(query)<= {'namespace','locale'}

def same_character(data,guid,p):
    return data.get('id')==int(guid.rsplit('-',1)[1],16) and normalized(data.get('name'))==normalized(p.get('firstName') or p.get('name')) and normalized(data.get('surname'))==normalized(p.get('surname'))

def fetch(url,bearer,guid=None):
    parts=urlsplit(url);query=dict(parse_qsl(parts.query));query['locale']='en_US'
    url=urlunsplit((parts.scheme,parts.netloc,parts.path,urlencode(query),''))
    status,data,_=get(url,bearer)
    if data is not None and not isinstance(data,dict):return 598,{},None
    if status==200 and guid and isinstance(data.get('character'),dict) and data['character'].get('id') is not None and data['character']['id']!=int(guid.rsplit('-',1)[1],16):return 409,{},None
    return status,data or {},None

def run(region='us',limit=4,force=False):
    if region not in ('us','eu','kr','tw'):raise ValueError('Invalid region')
    with psycopg.connect(os.environ['DATABASE_URL'],autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(hashtextextended('nexus-forever-character-api',0))").fetchone()[0]:return
        jobs=conn.execute('''WITH identities AS (
          SELECT character_guid,payload->'data' AS profile,observed_at FROM nexus.current_omni_records
          WHERE namespace=%s AND record_kind='omni_section' AND record_key='profile'
          UNION ALL SELECT character_guid,payload AS profile,observed_at FROM nexus.current_character_records
          WHERE namespace=%s AND source='DuckMooFolio.lua' AND record_kind='profile'
          ), candidates AS (SELECT DISTINCT ON(character_guid) * FROM identities ORDER BY character_guid,observed_at DESC NULLS LAST)
          SELECT c.character_guid,c.profile,c.observed_at
          FROM candidates c LEFT JOIN nexus.character_api_refresh r
          ON r.namespace=%s AND r.character_guid=c.character_guid
          WHERE c.profile->>'surname' IS NOT NULL
          AND (%s OR r.next_attempt IS NULL OR r.next_attempt<=now() OR c.observed_at>r.last_addon_seen)
          ORDER BY (r.next_attempt IS NULL) DESC,c.observed_at DESC LIMIT %s''',(ACCOUNT,ACCOUNT,ACCOUNT,force,limit)).fetchall()
        if not jobs:print('Forever character profiles current');return
        bearer=token()
        for guid,p,seen in jobs:
            slug=slug_for(p)
            if not slug:continue
            response=fetch(endpoint(region,'/profile/wow/character/'+quote(slug,safe=''),'profile-forever-'+region),bearer)
            if response[0]==200 and not same_character(response[1],guid,p):response=(409,{},None)
            profile=response[1];stamp=profile.get('last_login_timestamp')
            profile_at=datetime.fromtimestamp(stamp/1000,timezone.utc) if isinstance(stamp,(int,float)) and 0<stamp<32503680000000 else None
            persist(conn,ACCOUNT,guid,region,'summary',response,profile_at)
            results={}
            if response[0]==200:
                requests=[(k,profile[k]['href']) for k in SECTIONS if isinstance(profile.get(k),dict) and isinstance(profile[k].get('href'),str) and valid_link(profile[k]['href'],region,slug)]
                with ThreadPoolExecutor(max_workers=4) as pool:
                    for section,result in pool.map(lambda pair:(pair[0],fetch(pair[1],bearer,guid)),requests):
                        persist(conn,ACCOUNT,guid,region,section,result,profile_at);results[section]=result
                children=[]
                for section in ('quests','collections','encounters'):
                    for key,value in results.get(section,(0,{},None))[1].items():
                        if key!='_links' and isinstance(value,dict) and isinstance(value.get('href'),str) and valid_link(value['href'],region,slug):children.append((section+'/'+key,value['href']))
                with ThreadPoolExecutor(max_workers=4) as pool:
                    for section,result in pool.map(lambda pair:(pair[0],fetch(pair[1],bearer,guid)),children[:12]):
                        persist(conn,ACCOUNT,guid,region,section,result,profile_at);results[section]=result
                for item in results.get('equipment',(0,{},None))[1].get('equipped_items',[]):
                    item_id=item.get('item',{}).get('id');label=item.get('name')
                    if isinstance(item_id,int) and isinstance(label,str):conn.execute("INSERT INTO nexus.item_name_evidence(namespace,item_id,name,source) VALUES(%s,%s,%s,'Blizzard Forever character equipment') ON CONFLICT DO NOTHING",(ACCOUNT,item_id,label))
            status=response[0];at=datetime.now(timezone.utc)
            delay=timedelta(hours=4 if status==200 else 24 if status in (403,404,409) else 1)
            conn.execute('''INSERT INTO nexus.character_api_refresh(namespace,character_guid,last_attempt,next_attempt,last_addon_seen,status)
              VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT(namespace,character_guid) DO UPDATE SET last_attempt=excluded.last_attempt,
              next_attempt=excluded.next_attempt,last_addon_seen=excluded.last_addon_seen,status=excluded.status''',(ACCOUNT,guid,at,at+delay,seen,status))
            print({'character':slug,'status':status,'sections':{k:v[0] for k,v in results.items()}},flush=True)
            if status in (401,429):break

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--region',default='us');p.add_argument('--limit',type=int,default=4);p.add_argument('--force',action='store_true');a=p.parse_args();run(a.region,max(1,min(20,a.limit)),a.force)
