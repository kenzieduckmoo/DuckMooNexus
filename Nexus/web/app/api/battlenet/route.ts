import {NextRequest,NextResponse} from 'next/server';
import {config,connection,disconnect,profile,sessionCookie,bindingCookie} from '@/lib/bnet-auth';
export const runtime='nodejs',dynamic='force-dynamic';
const headers={'Cache-Control':'no-store','Vary':'Cookie','X-Frame-Options':'DENY'};
export async function GET(r:NextRequest){
 try{
  const cfg=config(),c=cfg.ready?await connection(r.cookies.get(sessionCookie)?.value):null;
  return NextResponse.json({configured:cfg.ready,callback:cfg.redirect,scope:'wow.profile',connected:Boolean(c&&new Date(c.expires_at).getTime()>Date.now()),expired:Boolean(c&&new Date(c.expires_at).getTime()<=Date.now()),expiresAt:c?.expires_at??null},{headers});
 }catch{return NextResponse.json({error:'Battle.net connection settings are temporarily unavailable.'},{status:503,headers});}
}
export async function POST(r:NextRequest){
 try{
  if(r.headers.get('origin')!==config().origin)return NextResponse.json({error:'Open this action from Nexus.'},{status:403,headers});
  if(!r.headers.get('content-type')?.startsWith('application/json'))return NextResponse.json({error:'Use a JSON request.'},{status:415,headers});
  const raw=await r.text();if(raw.length>2048)return NextResponse.json({error:'Request too large.'},{status:413,headers});
  let body;try{body=JSON.parse(raw);}catch{return NextResponse.json({error:'Invalid request.'},{status:400,headers});}
  const session=r.cookies.get(sessionCookie)?.value;
  if(body.action==='disconnect'){
   await disconnect(session);const out=NextResponse.json({disconnected:true},{headers});
   for(const name of [sessionCookie,bindingCookie])out.cookies.set(name,'',{httpOnly:true,sameSite:'lax',secure:config().origin.startsWith('https:'),path:'/',maxAge:0});
   return out;
  }
  if(!['account','collections','protected','import'].includes(body.action)||body.key!=null&&typeof body.key!=='string')return NextResponse.json({error:'Choose an available profile action.'},{status:400,headers});
  return NextResponse.json(await profile(session,body.action,body.key),{headers});
 }catch(e){return NextResponse.json({error:e instanceof Error&&/^(Connect Battle.net|Your Battle.net connection expired|Choose a character|Your account profile did not supply)/.test(e.message)?e.message:'The Battle.net request could not be completed. Try again shortly.'},{status:409,headers});}
}
