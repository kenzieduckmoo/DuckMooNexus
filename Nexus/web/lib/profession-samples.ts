type D=Record<string,any>;
const primary=new Set([171,164,333,202,182,773,755,165,186,393,197]);
const values=(v:any):D[]=>Array.isArray(v)?v:v&&typeof v==='object'?Object.values(v):[];
export function professionSamples(data:D){
 const selected=new Map<number,D>();
 function add(p:D,source:string,at:string|null){
  const id=Number(p.id);if(!id||!p.name||!Number.isFinite(p.rank)||!Number.isFinite(p.max)||p.max<=0)return;
  const prior=selected.get(id);if(!prior||Date.parse(at??'')>=Date.parse(prior.observedAt??'')||!prior.observedAt)selected.set(id,{...p,primary:primary.has(id),source,observedAt:at});
 }
 for(const p of values(data.folio?.professions))add(p,'DuckMoo Folio',p.seenAt?new Date(p.seenAt*1000).toISOString():data.folioObservedAt);
 const section=data.omni?.professions;
 for(const p of values(section?.data?.professions))add(p,'OmniCapture',section.observedAt?new Date(section.observedAt*1000).toISOString():null);
 const api=data.api?.professions;
 for(const p of [...values(api?.payload?.primaries),...values(api?.payload?.secondaries)])for(const t of values(p.tiers))add({id:p.profession?.id,name:p.profession?.name,rank:t.skill_points,max:t.max_skill_points,recipes:t.known_recipes},'Blizzard Forever API',api.profile_observed_at??null);
 return [...selected.values()].sort((a,b)=>Number(b.primary)-Number(a.primary)||String(a.name).localeCompare(String(b.name)));
}
