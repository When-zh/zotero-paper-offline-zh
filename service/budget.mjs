import {update,report} from "./metrics.mjs";
// Independent model counters and short rolling request windows. No document text.
export class ModelBudget {
  constructor(state, env) {
    this.storage = state.storage;
    this.env = env;
  }
  async fetch(request) {
    const path=new URL(request.url).pathname;
    if(path==="/report")return report(this.storage);
    if(path==="/record")return update(this.storage,request);
    if (new URL(request.url).pathname === "/rate") {
      const allowed=await this.storage.transaction(async txn=>{
        const now=Date.now();
        const recent=((await txn.get("times"))??[]).filter(t=>t>now-60000);
        if(recent.length>=30)return false;
        await txn.put("times",[...recent,now]);
        return true;
      });
      return new Response(null,{status:allowed?204:429});
    }
    const size = Number(request.headers.get("X-Characters"));
    if (!Number.isSafeInteger(size) || size < 1 || size > 2000) return new Response(null,{status:400});
    const daily = Number(this.env.DAILY_CHARS_PER_MODEL);
    const total = Number(this.env.TOTAL_CHARS_PER_MODEL);
    const expires = Date.parse(this.env.BUDGET_END_UTC);
    if (![daily,total].every(n=>Number.isSafeInteger(n)&&n>0) || !Number.isFinite(expires))
      return new Response(null,{status:503});
    const allowed = await this.storage.transaction(async txn=>{
      const counts = await txn.get("usage") ?? {day:-1,today:0,total:0};
      const now = Date.now();
      const day = Math.floor(now/86400000);
      if (now>=expires || day<counts.day) return false;
      const today = day===counts.day ? counts.today : 0;
      if (today+size>daily || counts.total+size>total) return false;
      await txn.put("usage",{day,today:today+size,total:counts.total+size});
      return true;
    });
    return new Response(null,{status:allowed?204:429});
  }
}

// Reserve before sending. An interrupted request still consumes the reservation.
export async function reserve(env,model,size) {
  const binding=env.MODEL_BUDGET;
  const stub=binding.get(binding.idFromName((env.BUDGET_SCOPE||"")+model));
  const res=await stub.fetch("https://budget.internal/reserve",{
    method:"POST",headers:{"X-Characters":String(size)}
  });
  return res.status;
}
