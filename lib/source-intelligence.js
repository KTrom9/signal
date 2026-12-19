(function(root){
 const periods=["7","14","30","60","all"];
 const slug=value=>"person:"+String(value||"").toLowerCase().trim().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
 function rows(data){return (data?.sourceIntelligence||[]).filter(r=>r&&r.identity_id&&r.intelligence)}
 function key(data,id){
  if(typeof id!=="string")return null;
  const exact=rows(data).find(r=>r.identity_id===id);
  if(exact)return exact;
  const person=globalThis.SignalSourcePreferences?.list?.(data).find(p=>p.id===id&&p.kind==="person");
  if(!person)return null;
  return rows(data).find(r=>r.identity_id===slug(person.name)||r.name===person.name)||null;
 }
 function stats(data,id,period="all"){
  const row=key(data,id),tf=row?.intelligence?.timeframes?.[period];
  return tf?{...tf,row}:{row:null,n:0,w:0,l:0,p:0,rate:null,net:0,roi:null};
 }
 function daily(data,id){
  const values=key(data,id)?.intelligence?.daily||[];
  return Array.isArray(values)?values.map(p=>({date:p.date,w:Number(p.w)||0,l:Number(p.l)||0,p:Number(p.p)||0,net:Number(p.net)||0,n:Number(p.n)||0})):[]}
 root.SignalSourceIntelligence={periods,key,stats,daily};
})(globalThis);
