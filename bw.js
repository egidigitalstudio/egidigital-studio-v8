// BangunWeb AI Router (https://bangunweb.com/ai/docs)
const E=process.env;
const HOSTS=['https://router.bangunweb.com/v1','https://router-cf.bangunweb.com/v1'];
const base=()=>HOSTS.includes(E.BANGUNWEB_BASE_URL)?E.BANGUNWEB_BASE_URL:HOSTS[0];
async function call(path,body){
 if(!E.BANGUNWEB_API_KEY)throw Error('API key BangunWeb belum diisi');
 const r=await fetch(base()+path,{method:body?'POST':'GET',headers:{authorization:'Bearer '+E.BANGUNWEB_API_KEY,'content-type':'application/json'},body:body&&JSON.stringify(body),signal:AbortSignal.timeout(180000)});
 if(!r.ok)throw Error(`BangunWeb ${r.status}: ${(await r.text()).slice(0,200)}`);
 return r.json()}
// tidak diulang otomatis, agar token tidak terpakai dua kali
async function text(prompt,maxTokens){
 const r=await call('/chat/completions',{model:E.BW_MODEL||'bw-swift',max_tokens:maxTokens,messages:[{role:'user',content:prompt}]});
 return{raw:r.choices?.[0]?.message?.content||'',tokens:r.usage?.billed_tokens??null,model:r.model}}
const models=async()=>(await call('/models')).data.filter(m=>m.bangunweb?.kind==='text').map(m=>({id:m.id,tier:m.bangunweb.tier,x:m.bangunweb.token_multiplier}));
module.exports={HOSTS,text,models,account:()=>call('/account'),usage:()=>call('/usage?days=7&group=day')};
