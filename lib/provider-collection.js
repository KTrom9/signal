// Bounded, testable provider envelope validation. No credentials in diagnostics.
export async function collectProvider({request,accountUrl,urlFor,maxPages=8,allowPartial=false}){
 const account=await request(accountUrl),info=account.body?.data;
 if(info?.tier!=='free'||!Array.isArray(info.features)||!info.features.includes('odds')||!Number.isFinite(info.rate_limit?.requests_per_minute)||info.rate_limit.requests_per_minute<10)throw Error('free_plan_not_verified');
 const reserve=r=>r!==null&&(!Number.isFinite(Number(r))||Number(r)<=2);
 if(reserve(account.remaining))throw Error('rate_limit_reserve');
 let cursor=null,rows=[],seen=new Set();
 for(let page=1;page<=maxPages;page++){
  const {body,remaining}=await request(urlFor(cursor));
  if(!Array.isArray(body?.data)||typeof body.pagination?.has_more!=='boolean'||body.pagination.warning||body.filter_warning)throw Error('unexpected_provider_schema');
  if(body.data.some(r=>!r||typeof r!=='object'||!r.event_id||typeof r.league!=='string'||typeof r.sportsbook!=='string'||typeof r.market_type!=='string'))throw Error('unexpected_provider_row');
  rows.push(...body.data);
  if(!body.pagination.has_more)return {rows,pages:page};
  const next=body.pagination.next_cursor;
  if(typeof next!=='string'||!next||seen.has(next))throw Error('invalid_pagination_cursor');
  if(reserve(remaining)){if(allowPartial)return {rows,pages:page,partial:true};throw Error('rate_limit_reserve');}
  seen.add(next);cursor=next;
 }
 if(allowPartial)return {rows,pages:maxPages,partial:true};
 throw Error('pagination_limit_reached');
}
