import 'server-only';
import {Pool} from 'pg';
import {digest,randomSecret,seal,unseal,validSecret,apiLink} from './bnet-security';
const shared=globalThis as unknown as {nexusOAuthPool?:Pool};
function database(){return shared.nexusOAuthPool??=new Pool({connectionString:process.env.OAUTH_DATABASE_URL,max:3,connectionTimeoutMillis:4000,options:'-c statement_timeout=8000'});}
export const sessionCookie='nexus_bnet_session',bindingCookie='nexus_bnet_binding';
export function config(){
 const redirect=process.env.BNET_REDIRECT_URI??'http://localhost/api/battlenet/callback';
 const url=new URL(redirect);
 if(url.pathname!=='/api/battlenet/callback'||url.search||url.hash||url.username||url.password||!['http:','https:'].includes(url.protocol))throw Error('Invalid callback configuration');
 return {redirect,origin:url.origin,client:process.env.BLIZZARD_CLIENT_ID??'',secret:process.env.BLIZZARD_CLIENT_SECRET??'',key:process.env.BNET_TOKEN_KEY??'',ready:Boolean(process.env.BLIZZARD_CLIENT_ID&&process.env.BLIZZARD_CLIENT_SECRET&&process.env.BNET_TOKEN_KEY&&process.env.OAUTH_DATABASE_URL)};
}
export async function begin(){
 const cfg=config();if(!cfg.ready)throw Error('Battle.net connection is not configured yet.');
 const state=randomSecret(),binding=randomSecret();const db=database();
 await db.query("DELETE FROM nexus.bnet_oauth_pending WHERE expires_at<now()");
 const count=await db.query('SELECT count(*)::int AS n FROM nexus.bnet_oauth_pending');
 if(count.rows[0].n>=100)throw Error('Too many unfinished sign-ins. Try again in ten minutes.');
 await db.query("INSERT INTO nexus.bnet_oauth_pending(state_hash,binding_hash,expires_at) VALUES($1,$2,now()+interval '10 minutes')",[digest(state),digest(binding)]);
 const url=new URL('https://oauth.battle.net/authorize');
 for(const [k,v]of Object.entries({response_type:'code',client_id:cfg.client,redirect_uri:cfg.redirect,scope:'wow.profile',state}))url.searchParams.set(k,v);
 return {url:url.toString(),binding};
}
export async function consumeState(state:string,binding:string){
 if(!validSecret(state)||!validSecret(binding))return false;
 const result=await database().query('DELETE FROM nexus.bnet_oauth_pending WHERE state_hash=$1 AND binding_hash=$2 AND expires_at>now() RETURNING state_hash',[digest(state),digest(binding)]);
 return result.rowCount===1;
}
export async function exchange(code:string){
 const cfg=config();
 const r=await fetch('https://oauth.battle.net/token',{method:'POST',headers:{Authorization:'Basic '+Buffer.from(cfg.client+':'+cfg.secret).toString('base64'),'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'authorization_code',code,redirect_uri:cfg.redirect}),cache:'no-store',signal:AbortSignal.timeout(15000),redirect:'error'});
 if(!r.ok)throw Error('Battle.net could not complete authorization. Start a new connection attempt.');
 const data=await r.json();const scopes=Array.isArray(data.scope)?data.scope:String(data.scope??'').split(' ');
 if(typeof data.access_token!=='string'||!data.access_token||data.access_token.length>8192||!scopes.includes('wow.profile')||data.token_type?.toLowerCase()!=='bearer'||!Number.isFinite(Number(data.expires_in))||Number(data.expires_in)<=0||Number(data.expires_in)>31536000)throw Error('Battle.net did not grant the requested WoW profile permission.');
 const session=randomSecret(),hash=digest(session),expires=new Date(Date.now()+Number(data.expires_in)*1000);
 await database().query('INSERT INTO nexus.bnet_oauth_connections(session_hash,token_cipher,scope,expires_at) VALUES($1,$2,$3,$4)',[hash,seal(data.access_token,cfg.key,hash),'wow.profile',expires]);
 return {session,expires};
}
export async function connection(session:string|undefined){
 if(!validSecret(session))return null;
 const result=await database().query('SELECT expires_at,scope FROM nexus.bnet_oauth_connections WHERE session_hash=$1',[digest(session)]);
 return result.rows[0]??null;
}
export async function disconnect(session:string|undefined){if(validSecret(session))await database().query('DELETE FROM nexus.bnet_oauth_connections WHERE session_hash=$1',[digest(session)]);}
const capturedStats=['total_number_deaths','total_gold_gained','total_gold_lost','total_item_value_gained','level_number_deaths','level_gold_gained','level_gold_lost','level_item_value_gained'];
function counter(value:unknown){
 return typeof value==='number'&&Number.isSafeInteger(value)&&value>=0?value:null;
}
function shortText(value:unknown){
 return typeof value==='string'&&value.trim()?value.trim().slice(0,128):null;
}
async function saveProtectedProfile(key:string,data:any){
 const [realm,id]=key.split('-').map(Number);
 if(!Number.isSafeInteger(realm)||realm<=0||!Number.isSafeInteger(id)||id<=0||id>0xffffffff||
     data.id!==id||data.character?.id!==id||
     new URL(apiLink(data._links?.self?.href)).pathname.split('/').pop()!==key){
  throw Error('Blizzard returned a different character identity.');
 }
 const guid=`Player-${realm}-${id.toString(16).toUpperCase().padStart(8,'0')}`;
 const stats=Object.fromEntries(capturedStats.flatMap(field=>{
  const value=counter(data.protected_stats?.[field]);
  return value==null?[]:[[field,value]];
 }));
 await database().query(`INSERT INTO nexus.forever_protected_profiles AS p
  (character_guid,surname,copper,zone,bind_zone,stats) VALUES($1,$2,$3,$4,$5,$6)
  ON CONFLICT(character_guid) DO UPDATE SET observed_at=EXCLUDED.observed_at,
  surname=EXCLUDED.surname,copper=EXCLUDED.copper,zone=EXCLUDED.zone,bind_zone=EXCLUDED.bind_zone,stats=EXCLUDED.stats`,
  [guid,shortText(data.character.surname??data.surname),counter(data.money),
   shortText(data.position?.zone?.name),shortText(data.bind_position?.zone?.name),JSON.stringify(stats)]);
 return guid;
}
export async function profile(session:string|undefined,kind:string,key?:string){
 if(!validSecret(session))throw Error('Connect Battle.net first.');
 const hash=digest(session),result=await database().query('SELECT token_cipher,expires_at FROM nexus.bnet_oauth_connections WHERE session_hash=$1',[hash]);
 const row=result.rows[0];if(!row||new Date(row.expires_at).getTime()<=Date.now())throw Error('Your Battle.net connection expired. Connect again.');
 const bearer=unseal(row.token_cipher,config().key,hash);
 async function get(url:string){
  const r=await fetch(url,{headers:{Authorization:'Bearer '+bearer},cache:'no-store',redirect:'error',signal:AbortSignal.timeout(15000)});
  if(!r.ok)return {status:r.status,data:null};
  const raw=await r.text();if(raw.length>4*1024*1024)throw Error('Battle.net returned more profile data than this page can display.');
  return {status:r.status,data:JSON.parse(raw)};
 }
 const base='https://us.api.blizzard.com/profile/user/wow';
 const account=await get(base+'?namespace=profile-forever-us&locale=en_US');
 const characters:any[]=[];
 for(const a of account.data?.wow_accounts??[]){for(const c of a.characters??[]){
  let href:string|undefined;try{href=apiLink(c.protected_character?.href);}catch{}
  const id=href?new URL(href).pathname.split('/').pop():null;
  characters.push({name:[c.name,c.surname].filter(Boolean).join(' '),level:c.level,race:c.playable_race?.name,className:c.playable_class?.name,faction:c.faction?.name,key:id});
 }}
 if(kind==='account')return {kind,status:account.status,characters,data:account.data};
 if(kind==='collections')return {kind,...await get(base+'/collections?namespace=profile-forever-us&locale=en_US')};
 if(kind==='protected'||kind==='import'){
  if(!key||!/^[0-9]+-[0-9]+$/.test(key))throw Error('Choose a character returned by your account profile.');
  let href:string|undefined;
  for(const a of account.data?.wow_accounts??[])for(const c of a.characters??[]){try{const candidate=apiLink(c.protected_character?.href);if(new URL(candidate).pathname.split('/').pop()===key)href=candidate;}catch{}}
  if(!href)throw Error('Your account profile did not supply this protected character link.');
  const response=await get(href);
  if(kind==='import')return {kind,status:response.status,guid:response.data?await saveProtectedProfile(key,response.data):null};
  return {kind,...response};
 }
 throw Error('Choose an available profile action.');
}
