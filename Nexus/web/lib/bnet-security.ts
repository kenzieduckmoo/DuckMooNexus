import {createHash,randomBytes,createCipheriv,createDecipheriv} from 'node:crypto';
export const randomSecret=()=>randomBytes(32).toString('base64url');
export const digest=(s:string)=>createHash('sha256').update(s).digest('hex');
export const validSecret=(s:unknown):s is string=>typeof s==='string'&&/^[A-Za-z0-9_-]{43}$/.test(s);
export function seal(token:string,key:string,context:string){
 const k=Buffer.from(key,'base64');if(k.length!==32)throw Error('Invalid encryption configuration');
 const iv=randomBytes(12),c=createCipheriv('aes-256-gcm',k,iv);c.setAAD(Buffer.from(context));
 const body=Buffer.concat([c.update(token,'utf8'),c.final()]);
 return Buffer.concat([iv,c.getAuthTag(),body]).toString('base64');
}
export function unseal(value:string,key:string,context:string){
 const raw=Buffer.from(value,'base64');if(raw.length<29)throw Error('Invalid token storage');
 const d=createDecipheriv('aes-256-gcm',Buffer.from(key,'base64'),raw.subarray(0,12));d.setAAD(Buffer.from(context));d.setAuthTag(raw.subarray(12,28));
 return Buffer.concat([d.update(raw.subarray(28)),d.final()]).toString('utf8');
}
export function apiLink(value:unknown){
 if(typeof value!=='string')throw Error('Missing Blizzard API link');
 const u=new URL(value);
 if(u.protocol!=='https:'||u.hostname!=='us.api.blizzard.com'||u.port||u.username||u.password||u.hash||!/^\/profile\/(user\/wow\/protected-character\/[0-9]+-[0-9]+|wow\/character\/[^/]+(?:\/[^/]+)?)$/.test(u.pathname))throw Error('Unsupported Blizzard profile link');
 if(u.searchParams.get('namespace')!=='profile-forever-us')throw Error('Wrong game namespace');
 u.searchParams.set('locale','en_US');return u.toString();
}
