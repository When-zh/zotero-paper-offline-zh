import assert from "node:assert/strict";
import {translate} from "./worker.mjs";
const env={BAILIAN_WORKSPACE:"test-workspace",DASHSCOPE_API_KEY:"TEST-ONLY",
  FREE_TIER_CONFIRMED:"yes",PLUS_CONFIRMED:"yes",REQUESTS:{limit:async()=>({success:true})}};
const sample={text:"Original sentence.",reverse:false};
let captured;
async function send(url,opts) {
  captured={url,...opts,body:JSON.parse(opts.body)};
  return Response.json({choices:[{message:{content:"译文。"},finish_reason:"stop"}]});
}
async function call(data,changes={},upstream=send) {
  const body=JSON.stringify(data);
  return translate(new Request("https://example.invalid/translate",{method:"POST",body,
    headers:{"Content-Type":"application/json","Content-Length":String(Buffer.byteLength(body))}}),
    {...env,...changes},"192.0.2.1",upstream);
}
const first=await call(sample);
assert.equal(first.status,200);
assert.equal(first.headers.get("Cache-Control"),"no-store");
assert.equal(captured.url,"https://test-workspace.cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions");
assert.equal(captured.redirect,"manual");
assert.equal((await call(sample,{DASHSCOPE_API_KEY:"\uFEFFTEST-ONLY\r\n"})).status,200);
assert.equal(captured.headers.Authorization,"Bearer TEST-ONLY");
assert.equal((await call(sample,{},async()=>Response.redirect("https://example.invalid/",307))).status,502);
assert.equal(captured.body.model,"qwen-mt-flash");
assert.deepEqual(captured.body.messages,[{role:"user",content:sample.text}]);
assert.equal(captured.body.translation_options.target_lang,"Chinese");
assert.equal((await call({...sample,review:true,reverse:true})).status,200);
assert.equal(captured.body.model,"qwen-mt-plus");
assert.equal(captured.body.translation_options.target_lang,"English");
await call(sample,{LITE_CONFIRMED:"yes"});
assert.equal(captured.body.model,"qwen-mt-lite");
assert.equal((await call(sample,{FREE_TIER_CONFIRMED:"no"})).status,503);
assert.equal((await call({...sample,review:true},{PLUS_CONFIRMED:"no"})).status,403);
assert.equal((await call(sample,{BAILIAN_WORKSPACE:"bad.host"})).status,503);
assert.equal((await call(sample,{REQUESTS:{limit:async()=>({success:false})}})).status,429);
assert.equal((await call({...sample,text:"a".repeat(2001)})).status,400);
assert.equal((await call({...sample,model:"other"})).status,400);
assert.equal((await call(sample,{},async()=>{throw Error()})).status,503);
for(const status of [403,429])assert.equal((await call(sample,{},async()=>new Response(null,{status}))).status,status);
assert.equal((await call(sample,{},async()=>Response.json({choices:[{finish_reason:"length",message:{content:"partial"}}]}))).status,502);
console.log("Bailian gateway mock checks OK");
