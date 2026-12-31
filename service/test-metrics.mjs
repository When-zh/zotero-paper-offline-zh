import assert from "node:assert/strict";
import gateway,{ModelBudget} from "./public.mjs";
import {createHash,randomBytes} from "node:crypto";
const key=randomBytes(32).toString("hex"),instances=new Map();
const env={STATS_SHA256:createHash("sha256").update(key).digest("hex"),BUDGET_END_UTC:"2099-01-01",DAILY_CHARS_PER_MODEL:30000,TOTAL_CHARS_PER_MODEL:150000,FREE_TIER_CONFIRMED:"yes",DASHSCOPE_API_KEY:"fake",BAILIAN_WORKSPACE:"example",REQUESTS:{limit:async()=>({success:true})},
 MODEL_BUDGET:{idFromName:s=>s,get(name){
 if(!instances.has(name)){
 const map=new Map(),storage={transaction:f=>f(storage),get:k=>map.get(k),put:(k,v)=>map.set(k,v)};
 const obj=new ModelBudget({storage},env);
 instances.set(name,{fetch:(url,opt)=>obj.fetch(new Request(url,opt))});
 }return instances.get(name);
 }}};
const get=k=>gateway.fetch(new Request("https://example.org/author/stats",{headers:{Authorization:"Bearer "+k}}),env);
for(const k of ["","c".repeat(64)])assert.equal((await get(k)).status,404);
const body=JSON.stringify({text:"fictional sample",reverse:false});
for(const usage of [{prompt_tokens:8,completion_tokens:3},undefined,false]){
 globalThis.fetch=async()=>usage===false?new Response(null,{status:429}):Response.json({choices:[{finish_reason:"stop",message:{content:"例句"}}],usage});
 const res=await gateway.fetch(new Request("https://example.org/translate",{method:"POST",body,headers:{"content-type":"application/json","content-length":String(body.length),"cf-connecting-ip":"192.0.2.5"}}),env);
 assert.equal(res.status,usage===false?429:200);
}
const data=await (await get(key)).json();
assert.deepEqual(data.list[0].all,{calls:3,ok:2,tokens:11,input:8,output:3,reported:1,split:1});
assert.equal(data.list[0].reserved,48);
assert(!JSON.stringify(data).includes("fictional"));
assert.equal(data.list[1].reserved,0);
console.log("Private metrics OK");
