'use client';
import {Hammer} from 'lucide-react';
import {professionSamples} from '@/lib/profession-samples';
import {ago,number} from '@/lib/utils';
export function CapturedProfessions({data}:{data:Record<string,any>}){
 const rows=professionSamples(data);
 return <section className="sheet-section"><div className="eyebrow">YOUR LEARNED PROFESSIONS</div><h2>Professions & skill progress</h2>{rows.length?<><div className="sheet-profession-grid">{rows.sort((a,b)=>Number(b.primary)-Number(a.primary)||String(a.name).localeCompare(String(b.name))).map(p=><section className="surface sheet-profession" key={p.id}><div className="profession-heading"><span className="workspace-icon"><Hammer size={21}/></span><div><div className="eyebrow">{p.primary?'Primary profession':'Secondary profession'}</div><h3>{p.name}</h3></div></div><div className="profession-skill"><strong>{number(p.rank)}<small> / {number(p.max)}</small></strong><span>skill</span></div><div className="progress-track"><i style={{width:Math.max(0,Math.min(100,p.rank/p.max*100))+'%'}}/></div><small>{p.source} · {ago(p.observedAt??null)}</small>{Array.isArray(p.recipes)&&<p className="fine-print">{number(p.recipes.length)} API-recorded recipes</p>}</section>)}</div><p>Recorded skill ranks from your character. Recipe ownership and crafting recommendations are separate observations.</p></>:<div className="surface compact-empty">No learned-profession sample yet. With OmniCapture 0.2.2 or later, log into this character, then log out or reload to save a fresh capture.</div>}</section>;
}
