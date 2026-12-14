import {NextResponse} from 'next/server';
import {rows} from '@/lib/db';
export const dynamic='force-dynamic';
export async function GET(){try{
 const [[counts],checks]=await Promise.all([
  rows(`SELECT count(DISTINCT item_id) FILTER(WHERE payload ? 'name')::int AS items,count(DISTINCT item_id) FILTER(WHERE icon IS NOT NULL)::int AS icons,max(details_at) AS observed_at FROM nexus.forever_api_items WHERE region='us'`),
  rows(`SELECT DISTINCT ON(resource) resource,api_namespace,status,checked_at,observed_at,next_check,CASE WHEN resource='realm_search' THEN jsonb_array_length(coalesce(payload->'results','[]'::jsonb)) ELSE NULL END AS results FROM nexus.forever_api_checks WHERE region='us' ORDER BY resource,checked_at DESC`)
 ]);
 return NextResponse.json({counts,checks},{headers:{'Cache-Control':'no-store'}});
 }catch{return NextResponse.json({error:'Forever reference status is temporarily unavailable.'},{status:503});}}
