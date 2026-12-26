import {createRemoteJWKSet,jwtVerify} from "npm:jose@6.1.3";
const owner="pour-cue", project="signal";
const ownerId="team_qtOrYGlxJv0NuGiPVmMilJSF", projectId="prj_0NHRgyXCK2ynJfgRlN0c1BqDWzx8";
const issuers=["https://oidc.vercel.com/"+owner,"https://oidc.vercel.com"];
const jwks=issuers.map(i=>createRemoteJWKSet(new URL(i+"/.well-known/jwks")));
const reads=new Set(["signal_published_picks","selections","episode_processing","extraction_candidates","signal_retrieval_sources","episodes","sources","signal_podcast_health"]);
const writes=new Set(["selections","signal_podcast_health","signal_retrieval_sources"]);
const calls=new Set(["rpc/signal_ingest_batch","rpc/signal_worker_claim","rpc/signal_worker_finish","rpc/signal_worker_save","rpc/signal_save_publication_quotes","rpc/signal_onboarding_claim","rpc/signal_onboarding_register","rpc/signal_onboarding_fail","rpc/signal_onboarding_reconcile"]);
const json=(body:unknown,status=200)=>Response.json(body,{status,headers:{"Cache-Control":"no-store"}});
Deno.serve(async req=>{
 if(req.method!=="POST")return json({error:"Method not allowed"},405);
 const token=req.headers.get("Authorization")?.replace(/^Bearer /,"")||"";
 let authorized=false;
 for(let i=0;i<issuers.length;i++){
  try{
   const {payload}=await jwtVerify(token,jwks[i],{issuer:issuers[i],audience:"https://vercel.com/"+owner,subject:"owner:"+owner+":project:"+project+":environment:production"});
   authorized=payload.owner_id===ownerId&&payload.project_id===projectId&&payload.environment==="production";
   if(authorized)break;
  }catch{/* Only explicitly trusted issuer/project may proceed. */}
 }
 if(!authorized)return json({error:"Unauthorized"},401);
 try{
  const {path,method,params,payload}=await req.json();
  if(!((method==="GET"&&reads.has(path))||(method==="POST"&&calls.has(path))||(method==="PATCH"&&writes.has(path))))return json({error:"Operation unavailable"},403);
  // Selections can only be linked to their already verified episode, never modified otherwise.
  if(method==="PATCH"&&path==="selections"&&(!params?.id?.startsWith("eq.")||params?.episode_id!=="is.null"||!params?.source_id?.startsWith("eq.")||!params?.selection_date?.startsWith("eq.")||Object.keys(payload||{}).join()!=="episode_id"))return json({error:"Invalid linkage"},403);
  if(method==="PATCH"&&path==="signal_retrieval_sources"&&(!params?.display_name?.startsWith("eq.")||params?.platform!=="eq.Podcast"||Object.keys(payload||{}).some(k=>!["updated_at","last_failure","last_successful_retrieval_at"].includes(k))))return json({error:"Invalid source update"},403);
  if(method==="PATCH"&&path==="signal_podcast_health"&&!params?.source?.startsWith("eq."))return json({error:"Invalid coverage update"},403);
  const url=new URL(Deno.env.get("SUPABASE_URL")+"/rest/v1/"+path);
  for(const [k,v] of Object.entries(params||{}))url.searchParams.set(k,String(v));
  const key=Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if(!key)return json({error:"Database unavailable"},503);
  const headers:Record<string,string>={apikey:key,Authorization:"Bearer "+key,"Content-Type":"application/json",Accept:"application/json"};
  if(method==="PATCH")headers.Prefer="return=representation";
  const result=await fetch(url,{method,headers,body:method==="GET"?undefined:JSON.stringify(payload)});
  return new Response(result.body,{status:result.status,headers:{"Content-Type":"application/json","Cache-Control":"no-store"}});
 }catch{return json({error:"Worker request failed"},502);}
});
