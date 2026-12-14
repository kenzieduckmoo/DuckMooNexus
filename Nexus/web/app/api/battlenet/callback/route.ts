import {NextRequest,NextResponse} from 'next/server';
import {bindingCookie,sessionCookie,config,consumeState,exchange,disconnect} from '@/lib/bnet-auth';
export const runtime='nodejs',dynamic='force-dynamic';
export async function GET(r:NextRequest){
 const cfg=config();
 const end=(result:string)=>{const out=NextResponse.redirect(cfg.origin+'/connections/battlenet?result='+result,303);out.headers.set('Cache-Control','no-store');out.headers.set('Referrer-Policy','no-referrer');out.cookies.set(bindingCookie,'',{path:'/',httpOnly:true,sameSite:'lax',secure:cfg.origin.startsWith('https:'),maxAge:0});return out;};
 try{
  const state=r.nextUrl.searchParams.get('state')??'',binding=r.cookies.get(bindingCookie)?.value??'';
  if(!await consumeState(state,binding))return end('invalid_state');
  if(r.nextUrl.searchParams.has('error'))return end('cancelled');
  const code=r.nextUrl.searchParams.get('code');if(!code||code.length>4096)return end('missing_code');
  const next=await exchange(code);
  await disconnect(r.cookies.get(sessionCookie)?.value);
  const out=end('connected');out.cookies.set(sessionCookie,next.session,{path:'/',httpOnly:true,sameSite:'lax',secure:cfg.origin.startsWith('https:'),expires:next.expires});return out;
 }catch{return end('failed');}
}
