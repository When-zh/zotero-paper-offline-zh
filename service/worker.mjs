// The operator must verify free-tier-only on every enabled model before
// activating this gateway. Never accept host, credentials or prompts from a client.
export async function translate(request, env, ip, send = fetch, onUsage = null) {
  const fail = status => new Response(null,{status,headers:{"Cache-Control":"no-store"}});
  if (new URL(request.url).pathname !== "/translate") return fail(404);
  if (request.method !== "POST") return fail(405);
  if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json") return fail(415);
  const size = Number(request.headers.get("content-length"));
  if (!Number.isInteger(size) || size < 1 || size > 16384) return fail(413);
  const key=env.DASHSCOPE_API_KEY?.trim();
  if (!key || !/^[a-z0-9-]{1,63}$/.test(env.BAILIAN_WORKSPACE || "") ||
      env.FREE_TIER_CONFIRMED !== "yes") return fail(503);
  const data = await request.json().catch(()=>null);
  if (!data || typeof data.text !== "string" || typeof data.reverse !== "boolean" ||
      !data.text.trim() || data.text.length > 2000 ||
      Object.keys(data).some(k=>!["text","reverse","review"].includes(k)) ||
      ("review" in data && typeof data.review !== "boolean")) return fail(400);
  const {text,reverse,review} = data;
  if (review && env.PLUS_CONFIRMED !== "yes") return fail(403);
  const lite = !review && env.LITE_CONFIRMED === "yes" && text.length<=120 && !/[0-9<>≤≥±]/.test(text);
  const model = review ? "qwen-mt-plus" : lite ? "qwen-mt-lite" : "qwen-mt-flash";
  try {
    if (!ip || !(await env.REQUESTS.limit({key:ip})).success) return fail(429);
    const body = JSON.stringify({model,messages:[{role:"user",content:text}],
      translation_options:{source_lang:reverse?"Chinese":"English",target_lang:reverse?"English":"Chinese"}});
    const endpoint = "https://"+env.BAILIAN_WORKSPACE+".cn-beijing.maas.aliyuncs.com/compatible-mode/v1/chat/completions";
    // Workers supports manual redirects. Reject 3xx below without forwarding credentials.
    const res = await send(endpoint,{method:"POST",redirect:"manual",signal:AbortSignal.timeout(10000),
      headers:{"Content-Type":"application/json",Authorization:"Bearer "+key},body});
    if (!res.ok) return fail([403,429].includes(res.status)?res.status:502);
    const result = await res.json();
    onUsage?.(result.usage);
    const choice = result.choices?.[0];
    const content=choice?.message?.content;
    if (choice?.finish_reason!=="stop" || typeof content!=="string" || !content.trim() ||
        content.length>6000 || /<think>/i.test(content)) return fail(502);
    return Response.json({choices:[{message:{content},finish_reason:"stop"}]},
      {headers:{"Cache-Control":"no-store"}});
  } catch { return fail(503); }
}

export default {
  fetch(request,env) {
    return translate(request,env,request.headers.get("CF-Connecting-IP"));
  }
};
