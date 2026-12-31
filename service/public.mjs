import {stats, record} from "./metrics.mjs";
import {translate} from "./worker.mjs";
import {reserve} from "./budget.mjs";
export {ModelBudget} from "./budget.mjs";

export default {
  async fetch(request,env,ctx) {
    if(request.method==="GET" && new URL(request.url).pathname==="/author/stats")
      return stats(request,env);
    const ip=request.headers.get("CF-Connecting-IP");
    const end=Date.parse(env.BUDGET_END_UTC);
    if (request.method==="GET" && new URL(request.url).pathname==="/health")
      return Response.json({active:Date.now()<end && env.FREE_TIER_CONFIRMED==="yes" && !!env.DASHSCOPE_API_KEY,
        until:env.BUDGET_END_UTC},{headers:{"Cache-Control":"no-store"}});
    if(!(Date.now()<end))return new Response(null,{status:503});
    let sent, usage;
    const result=await translate(request,env,ip,async (url,options)=>{
      const store=env.MODEL_BUDGET;
      const limiter=store.get(store.idFromName("rate:"+ip));
      const rate=await limiter.fetch("https://budget.internal/rate",{method:"POST"});
      if(rate.status!==204)return new Response(null,{status:rate.status===429?429:503});
      const {model,messages}=JSON.parse(options.body);
      const status=await reserve(env,model,messages[0].content.length);
      if(status!==204) return new Response(null,{status:status===429?429:503});
      sent=model;
      return fetch(url,options);
    },value=>{usage=value;});
    if(sent && env.STATS_SHA256){
      const job=record(env,sent,result.ok,usage).catch(()=>{});
      if(ctx)ctx.waitUntil(job);
      else await job;
    }
    return result;
  }
};
