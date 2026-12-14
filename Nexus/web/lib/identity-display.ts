type Profile=Record<string,any>;
export function displayIdentity(profile:Profile={},client='retail'){
 const firstName=String(profile.firstName??profile.name??'');
 const surname=client==='forever'&&typeof profile.surname==='string'?profile.surname.trim():'';
 const fullName=client==='forever'?(profile.fullName||[firstName,surname].filter(Boolean).join(' ')):firstName;
 const rawRealm=String(profile.realm??'');
 const regionLabel=({1:'NA',2:'KR',3:'EU',4:'TW',5:'CN'} as Record<number,string>)[Number(profile.region)];
 // The user confirmed this exact launch shard as NA Normal. Retain the raw
 // realm; do not invent labels for other internal shards or infer Hardcore.
 const confirmedLaunch=client==='forever'&&rawRealm==='CAMWOW US2 Realm 3 PvE';
 const ruleset=profile.ruleset??(confirmedLaunch?'normal':null);
 const rulesetLabel=({normal:'Normal (PvE)',pve:'Normal (PvE)',pvp:'PvP',rp:'Roleplay',hardcore:'Hardcore'} as Record<string,string>)[ruleset];
 const region=regionLabel??(confirmedLaunch?'NA':null);
 const realmLabel=client==='forever'&&region&&rulesetLabel?region+' · '+rulesetLabel:rawRealm;
 return {firstName,surname:surname||null,fullName,rawRealm,realmLabel,regionLabel:region,ruleset:ruleset??null};
}
