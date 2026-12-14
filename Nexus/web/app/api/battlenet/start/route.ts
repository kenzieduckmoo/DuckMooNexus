import {NextRequest,NextResponse} from 'next/server';
import {begin,bindingCookie,config} from '@/lib/bnet-auth';
export const runtime='nodejs';
export async function POST(r:NextRequest){
 const cfg=config();
 if(r.headers.get('origin')!==cfg.origin)return new NextResponse('Open Connect Battle.net from Nexus.',{status:403});
 try{
  const next=await begin(),response=NextResponse.redirect(next.url,303);
  response.cookies.set(bindingCookie,next.binding,{httpOnly:true,sameSite:'lax',secure:cfg.origin.startsWith('https:'),path:'/',maxAge:600});
  response.headers.set('Cache-Control','no-store');response.headers.set('Referrer-Policy','no-referrer');return response;
 }catch{return NextResponse.redirect(cfg.origin+'/connections/battlenet?result=unavailable',303);}
}
