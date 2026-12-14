'use client';
import {useEffect,useState} from 'react';
import {Database,Package,Clock,Info} from 'lucide-react';
import {useNexusRevision} from './freshness';
import {ago} from '@/lib/utils';
type D=Record<string,any>;
export function ForeverReference(){
 const revision=useNexusRevision(),[data,setData]=useState<D|null>(null);
 useEffect(()=>{const c=new AbortController();fetch('/api/forever-reference',{cache:'no-store',signal:c.signal}).then(async r=>{if(r.ok)setData(await r.json());}).catch(()=>{});return()=>c.abort();},[revision.forever]);
 if(!data)return null;
 const get=(key:string)=>data.checks.find((x:D)=>x.resource===key),connected=get('connected_realms'),search=get('realm_search'),ah=get('commodities');
 const directoryReady=connected?.status===200||search?.status===200&&search.results>0;
 return <section className="surface forever-reference"><div><div className="eyebrow"><Database size={13}/> FOREVER DATA SOURCES</div><h2>Your captures, with official item references</h2><p>Character observations come from OmniCapture. Item descriptions and icons use Blizzard’s separate Forever catalog.</p></div><div className="forever-reference-metrics"><span><Package size={15}/><b>{data.counts.items}</b> named items</span><span><b>{data.counts.icons}</b> official icons</span><span><Clock size={14}/>{ago(data.counts.observed_at)}</span></div><div className="forever-reference-status"><Info size={15}/><p>{directoryReady?'Blizzard returned realm directory data; an AH market still needs to be verified before auction imports can be enabled.':search?.status===200?'Realm search responds, but it currently lists no realms. No verified AH market is available to import.':'No verified Forever AH market is available to import yet.'}{ah&&<> Regional commodity endpoint: {ah.status===200?'responding; import not enabled':ah.status>=598?'response could not be read':'HTTP '+ah.status}.</>} Your captured inventory and character history continue updating independently.</p></div></section>;
}
