const models=["qwen-mt-flash","qwen-mt-plus","qwen-mt-lite"];
const day=()=>Math.floor(Date.now()/86400000);
function object(env,model){
  const store=env.MODEL_BUDGET;
  return store.get(store.idFromName((env.BUDGET_SCOPE||"")+model));
}
export async function stats(request,env){
  const deny=()=>new Response(null,{status:404});
  const token=request.headers.get("Authorization")||"";
  if(!/^Bearer [a-f0-9]{64}$/.test(token)||!env.STATS_SHA256)return deny();
  const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(token.slice(7)));
  if(Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("")!==env.STATS_SHA256)return deny();
  const list=await Promise.all(models.map(async model=>{
    const res=await object(env,model).fetch("https://budget.internal/report");
    if(!res.ok)throw Error("report unavailable");
    return {model,...await res.json()};
  }));
  return Response.json({list,until:env.BUDGET_END_UTC,since:env.STATS_FROM,
    daily:+env.DAILY_CHARS_PER_MODEL,cap:+env.TOTAL_CHARS_PER_MODEL},
    {headers:{"Cache-Control":"private, no-store"}});
}
export async function record(env,model,ok,usage){
  const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
  const input=count(usage?.prompt_tokens),output=count(usage?.completion_tokens);
  const total=count(usage?.total_tokens)??(input!==null&&output!==null?input+output:null);
  const values={calls:1,ok:Number(ok),tokens:total??0,reported:Number(total!==null),
    input:input??0,output:output??0,split:Number(input!==null&&output!==null)};
  await object(env,model).fetch("https://budget.internal/record",{method:"POST",body:JSON.stringify(values)});
}
export async function update(storage,request){
  const values=await request.json();
  await storage.transaction(async tx=>{
    const data=await tx.get("metrics")??{all:{},days:{}};
    const d=day();
    for(const bucket of [data.all,data.days[d]??={}])
      for(const [key,value] of Object.entries(values))bucket[key]=(bucket[key]??0)+value;
    for(const key in data.days)if(+key<d-30)delete data.days[key];
    await tx.put("metrics",data);
  });
  return new Response(null,{status:204});
}
export async function report(storage){
  const usage=await storage.get("usage"),data=await storage.get("metrics");
  return Response.json({reserved:usage?.total??0,today:usage?.day===day()?usage.today:0,
    all:data?.all??{},days:data?.days??{}});
}
