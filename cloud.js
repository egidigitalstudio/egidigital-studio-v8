// Cloud storage (Supabase, bucket privat) dan API key terenkripsi
const fs=require('fs'),path=require('path'),crypto=require('crypto'),E=process.env;
const on=()=>E.SUPABASE_URL&&E.SUPABASE_KEY;
const url=p=>`${E.SUPABASE_URL}/storage/v1/object/${E.BUCKET||'egi'}/${p}`;
const head=()=>({apikey:E.SUPABASE_KEY,authorization:'Bearer '+E.SUPABASE_KEY});
async function put(key,buf){if(!on())return;const r=await fetch(url(key),{method:'POST',headers:{...head(),'x-upsert':'true','content-type':'application/octet-stream'},body:buf});if(!r.ok)throw Error(`Storage ${r.status}: ${(await r.text()).slice(0,150)}`)}
async function get(key){if(!on())return null;const r=await fetch(url(key),{headers:head()});if(r.ok)return Buffer.from(await r.arrayBuffer());const t=await r.text();if(r.status===404||/not.?found/i.test(t))return null;throw Error(`Storage ${r.status}: ${t.slice(0,150)}`)}
async function pull(dir,key){const f=path.join(dir,key);if(fs.existsSync(f))return true;const b=await get(key);if(!b)return false;fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,b);return true}
const KEYS=['GEMINI_API_KEY','CF_ACCOUNT_ID','CF_API_TOKEN','BANGUNWEB_API_KEY','BANGUNWEB_BASE_URL','BW_MODEL'];
const secret=()=>crypto.scryptSync(E.APP_PASSWORD,'egidigital',32);
async function setKeys(o){for(const k of KEYS)if(o[k])E[k]=String(o[k]).trim();
 const iv=crypto.randomBytes(12),c=crypto.createCipheriv('aes-256-gcm',secret(),iv),d=Buffer.concat([c.update(JSON.stringify(Object.fromEntries(KEYS.map(k=>[k,E[k]])))),c.final()]);
 await put('config.enc',Buffer.concat([iv,c.getAuthTag(),d]))}
async function boot(dir){const b=await get('config.enc');if(b){try{const c=crypto.createDecipheriv('aes-256-gcm',secret(),b.subarray(0,12));c.setAuthTag(b.subarray(12,28));for(const[k,v]of Object.entries(JSON.parse(Buffer.concat([c.update(b.subarray(28)),c.final()]))))if(v)E[k]=v}catch{console.log('API key tersimpan tidak bisa dibuka (password berubah?). Isi ulang.')}}
 const ix=await get('index.json');if(ix)for(const id of JSON.parse(ix))await pull(dir,id+'/job.json')}
module.exports={put,pull,boot,setKeys,status:()=>({...Object.fromEntries(KEYS.map(k=>[k,['BANGUNWEB_BASE_URL','BW_MODEL'].includes(k)?E[k]||'':!!E[k]])),storage:!!on()})};
module.exports.del=async key=>{if(on())await fetch(url(key),{method:'DELETE',headers:head()})};
