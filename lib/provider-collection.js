// Bounded, testable provider envelope validation. No credentials in diagnostics.
export async function collectProvider({request,accountUrl,urlFor,maxPages=8,allowPartial=false,dates=[null]}){
 const account=await request(accountUrl),info=account.body?.data;
 if(info?.tier!=='free'||!Array.isArray(info.features)||!info.features.includes('odds')||!Number.isFinite(info.rate_limit?.requests_per_minute)||info.rate_limit.requests_per_minute<10)throw Error('free_plan_not_verified');
 const reserve=r=>r!==null&&(!Number.isFinite(Number(r))||Number(r)<=2);
 if(reserve(account.remaining))throw Error('rate_limit_reserve');
 let cursor=null,rows=[],seen=new Set(),day=0;
 for(let page=1;page<=maxPages;page++){
  let response;try{response=await request(urlFor(cursor,dates[day]))}catch(err){if(allowPartial&&rows.length)return {rows,pages:page-1,partial:true,pageIssue:'provider_request_failed'};throw err;}
  const {body,remaining}=response;
  if(!Array.isArray(body?.data)){if(allowPartial&&rows.length)return {rows,pages:page-1,partial:true,pageIssue:'unexpected_provider_schema'};throw Error('unexpected_provider_schema');}
  // Row-level validation belongs to normalization; do not discard valid siblings.
  rows.push(...body.data);
  if(typeof body.pagination?.has_more!=='boolean'||body.pagination.warning||body.filter_warning){if(allowPartial)return {rows,pages:page,partial:true,pageIssue:'unexpected_provider_pagination'};throw Error('unexpected_provider_schema');}
  if(!body.pagination.has_more){
   if(day+1>=dates.length)return {rows,pages:page};
   if(reserve(remaining)){if(allowPartial)return {rows,pages:page,partial:true};throw Error('rate_limit_reserve');}
   day++;cursor=null;seen=new Set();continue;
  }
  const next=body.pagination.next_cursor;
  if(typeof next!=='string'||!next||seen.has(next)){if(allowPartial)return {rows,pages:page,partial:true,pageIssue:'invalid_pagination_cursor'};throw Error('invalid_pagination_cursor');}
  if(reserve(remaining)){if(allowPartial)return {rows,pages:page,partial:true};throw Error('rate_limit_reserve');}
  seen.add(next);cursor=next;
 }
 if(allowPartial)return {rows,pages:maxPages,partial:true};
 throw Error('pagination_limit_reached');
}
