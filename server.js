const http=require('http'),fs=require('fs'),path=require('path'),{spawn}=require('child_process');
const BW=require('./bw'),C=require('./cloud'),crypto=require('crypto');
const E=process.env,PORT=E.PORT||3000,JOBS=path.join(__dirname,'jobs');fs.mkdirSync(JOBS,{recursive:true});
const MODE={hemat:{res:480,len:10,steps:4},normal:{res:720,len:8,steps:4},tinggi:{res:1080,len:6,steps:8}};
const STYLE={'2D Ghibli':'soft hand-painted 2D anime, lush watercolor backgrounds, warm light','Stickman putih':'white stick figures, thick clean lines, flat dark background, minimal','Sketsa manusia purba':'prehistoric cave painting, ochre and charcoal pigments on rough rock','3D kartun Pixar':'polished 3D family animation, rounded characters, soft global illumination','Mainan balok plastik':'plastic toy brick diorama, studs, macro photography','Dokumenter':'realistic documentary photograph, natural light','Lukisan minyak klasik':'classical oil painting, visible brushwork, chiaroscuro','2D comic sinematik':'cinematic 2D comic, bold ink, dramatic lighting','Komik / Manhwa':'korean manhwa, crisp linework, cel shading'};
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function api(url,headers,body){
 for(let k=0;;k++){const r=await fetch(url,{method:'POST',headers:{'content-type':'application/json',...headers},body:JSON.stringify(body),signal:AbortSignal.timeout(180000)});
  if(r.ok)return r.json();
  if((r.status===429||r.status>=500)&&k<3){await sleep(20000*(k+1));continue}
  throw Error(`${new URL(url).host} ${r.status}: ${(await r.text()).slice(0,200)}`)}}
const need=k=>{if(!E[k])throw Error(k+' belum diisi di .env');return E[k]};
const gemini=(model,body)=>api(`https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`,{'x-goog-api-key':need('GEMINI_API_KEY')},body);
// Adapter: ganti fungsi di sini untuk pindah penyedia
const P={
 async text(prompt){const r=await gemini(E.TEXT_MODEL||'gemini-3.5-flash-lite',{contents:[{parts:[{text:prompt}]}],generationConfig:{responseMimeType:'application/json'}});return JSON.parse(r.candidates[0].content.parts.map(p=>p.text||'').join(''))},
 async image(prompt,seed,steps){const r=await api(`https://api.cloudflare.com/client/v4/accounts/${need('CF_ACCOUNT_ID')}/ai/run/@cf/black-forest-labs/flux-1-schnell`,{authorization:'Bearer '+need('CF_API_TOKEN')},{prompt:prompt.slice(0,2000),seed,steps});return Buffer.from(r.result.image,'base64')},
 async tts(text,voice){const r=await gemini(E.TTS_MODEL||'gemini-3.8-flash-lite-tts',{contents:[{parts:[{text}]}],generationConfig:{responseModalities:['AUDIO'],speechConfig:{voiceConfig:{prebuiltVoiceConfig:{voiceName:voice}}}}});return Buffer.from(r.candidates[0].content.parts[0].inlineData.data,'base64')}};
const run=(cmd,args,cwd)=>new Promise((ok,no)=>{let out='',err='';const p=spawn(cmd,args,{cwd});p.stdout.on('data',d=>out+=d);p.stderr.on('data',d=>err=(err+d).slice(-600));p.on('error',()=>no(Error(cmd+' tidak ditemukan. Pasang FFmpeg.')));p.on('close',c=>c?no(Error(err)):ok(out))});
const ff=(dir,...a)=>run('ffmpeg',['-y','-loglevel','error',...a],dir);
const dur=async(dir,f)=>+await run('ffprobe',['-v','error','-show_entries','format=duration','-of','csv=p=0',f],dir);
const SS=+E.ZOOM_QUALITY||1;
const load=id=>JSON.parse(fs.readFileSync(path.join(JOBS,id,'job.json')));
let sync=Promise.resolve();
const save=j=>{const t=JSON.stringify(j);fs.writeFileSync(path.join(JOBS,j.id,'job.json'),t);sync=sync.then(()=>C.put(j.id+'/job.json',t)).catch(e=>console.log(e.message))};
const stamp=t=>new Date(t*1000).toISOString().slice(11,23).replace('.',',');
function srt(text,d){const w=text.split(/\s+/),n=Math.ceil(w.length/7);return Array.from({length:n},(_,i)=>`${i+1}\n${stamp(d*i/n)} --> ${stamp(d*(i+1)/n)}\n${w.slice(i*7,i*7+7).join(' ')}\n`).join('\n')}
async function pipeline(id){
 const j=load(id),c=j.cfg,m=MODE[c.mode],dir=path.join(JOBS,id),has=f=>fs.existsSync(path.join(dir,f));
 const step=(s,p)=>{Object.assign(j,{status:s,progress:p,error:''});save(j)};
 // tulis ke file sementara dulu, agar file setengah jadi tidak dianggap selesai
 const make=async(f,fn)=>{if(has(f)||await C.pull(JOBS,id+'/'+f))return;const tmp='tmp_'+f;await fn(tmp);fs.renameSync(path.join(dir,tmp),path.join(dir,f));if(!f.startsWith('clip_'))await C.put(id+'/'+f,fs.readFileSync(path.join(dir,f))).catch(e=>{j.warning=f+' tidak tersimpan di cloud: '+e.message})};
 try{
  if(!j.scenes){step('Membuat naskah dan scene',5);
   const n=Math.max(1,Math.round(c.durasi/m.len));
   const prompt=`Buat naskah video berbahasa ${c.bahasa}. Ide: ${c.ide}. Gaya bicara: ${c.bicara}. Struktur: ${c.struktur}. Sapaan penonton: ${c.sapaan||'netral'}. Pembukaan harus menarik. Tepat ${n} scene, total narasi sekitar ${Math.round(c.durasi*2.2)} kata. Balas JSON {"judul":"","karakter":"ciri visual tetap tokoh utama dalam bahasa Inggris","scenes":[{"narasi":"","prompt":"prompt gambar bahasa Inggris, tanpa teks di gambar"}]}. Balas hanya JSON.`;
   let r;
   if(E.BANGUNWEB_API_KEY){
    // balasan disimpan dulu, sehingga token yang sudah terbayar tidak hilang
    if(!j.raw){const x=await BW.text(prompt,Math.min(16000,800+n*180));Object.assign(j,{raw:x.raw,tokens:x.tokens,model:x.model});save(j)}
    try{r=JSON.parse(j.raw.slice(j.raw.indexOf('{'),j.raw.lastIndexOf('}')+1))}catch{delete j.raw;throw Error('Balasan model bukan JSON lengkap (token tetap terpakai). Kurangi durasi atau ganti model.')}
   }else r=await P.text(prompt);
   if(!r.scenes?.length)throw Error('AI tidak mengembalikan scene');Object.assign(j,{judul:r.judul,karakter:c.karakter||r.karakter,scenes:r.scenes,seed:Math.floor(Math.random()*1e9)});delete j.raw;step('Menunggu persetujuan',10);return}
  const [a,b]=c.rasio.split(':'),k=m.res/Math.min(a,b),W=Math.round(a*k/2)*2,H=Math.round(b*k/2)*2,N=j.scenes.length;
  j.scenes.forEach((s,i)=>s.id??=i);save(j);
  for(const[i,s]of j.scenes.entries()){
   step(`Gambar ${i+1}/${N}`,10+30*i/N);
   await make(`img_${s.id}.jpg`,async t=>fs.writeFileSync(path.join(dir,t),await P.image(`${STYLE[c.visual]||c.visual}. ${s.prompt}. Main character: ${j.karakter}`,j.seed,m.steps)));
   step(`Suara ${i+1}/${N}`,40+30*i/N);
   await make(`aud_${s.id}.wav`,async t=>{const buf=await P.tts(s.narasi,c.suara),wav=buf.subarray(0,4).toString()==='RIFF';fs.writeFileSync(path.join(dir,'raw'),buf);await ff(dir,...(wav?[]:['-f','s16le','-ar','24000','-ac','1']),'-i','raw','-af','atempo='+c.laju,t)});
  }
  for(const[i,s]of j.scenes.entries()){
   step(`Render scene ${i+1}/${N}`,70+25*i/N);
   await make(`clip_${s.id}.mp4`,async t=>{const d=await dur(dir,`aud_${s.id}.wav`)+0.3,f=Math.ceil(d*30),z=i%2?`1.12-0.12*on/${f}`:`1+0.12*on/${f}`;
    fs.writeFileSync(path.join(dir,'s.srt'),srt(s.narasi,d));
    await ff(dir,'-i',`img_${s.id}.jpg`,'-i',`aud_${s.id}.wav`,'-filter_complex',`[0]scale=${W*SS}:${H*SS}:force_original_aspect_ratio=increase,crop=${W*SS}:${H*SS},zoompan=z='${z}':d=${f}:x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s=${W}x${H}:fps=30,fade=in:d=0.3,fade=out:st=${d-0.3}:d=0.3${c.sub?',subtitles=s.srt':''}${c.wm?',drawtext=text=EGIDIGITAL:fontcolor=white@0.7:fontsize=h/40:x=w-tw-20:y=20':''}[v];[1]apad[a]`,'-map','[v]','-map','[a]','-t',String(d),'-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-ar','44100','-ac','2',t)});
  }
  step('Menggabungkan video',96);
  fs.writeFileSync(path.join(dir,'list.txt'),j.scenes.map(s=>`file 'clip_${s.id}.mp4'`).join('\n'));
  const music=path.join(__dirname,'music.mp3');
  await ff(dir,'-f','concat','-safe','0','-i','list.txt',...(fs.existsSync(music)?['-stream_loop','-1','-i',music,'-filter_complex','[1:a]volume=0.12[m];[0:a][m]amix=duration=first:normalize=0[a]','-map','0:v','-map','[a]','-c:v','copy','-c:a','aac']:['-c','copy']),'video.mp4');
  await C.put(id+'/video.mp4',fs.readFileSync(path.join(dir,'video.mp4'))).catch(e=>{j.warning='Video tidak tersimpan di cloud, segera download. '+e.message});
  step('Selesai',100);
 }catch(e){Object.assign(j,{status:'Gagal',error:e.message});save(j)}
}
const PR=require('./project')(JOBS,load,save);
let queue=Promise.resolve();const busy=new Set();
const enqueue=id=>{if(busy.has(id))return;busy.add(id);const j=load(id);j.status='Antre';save(j);queue=queue.then(()=>pipeline(id)).finally(()=>busy.delete(id))};
const hash=t=>crypto.createHash('sha256').update(t).digest();
const server=http.createServer(async(q,res)=>{
 const send=(o,s=200)=>{res.writeHead(s,{'content-type':'application/json'});res.end(JSON.stringify(o))};
 const pw=Buffer.from((q.headers.authorization||'').slice(6),'base64').toString().split(':').slice(1).join(':');
 if(!crypto.timingSafeEqual(hash(pw),hash(E.APP_PASSWORD))){await sleep(500);res.writeHead(401,{'www-authenticate':'Basic realm="EGIDIGITAL"'});return res.end('Masuk dulu')}
 const u=q.url.split('?')[0];let m;
 if(u==='/'){res.writeHead(200,{'content-type':'text/html; charset=utf-8'});return fs.createReadStream(path.join(__dirname,'index.html')).pipe(res)}
 if(u==='/api/jobs'&&q.method==='GET')return send(fs.readdirSync(JOBS).filter(d=>fs.existsSync(path.join(JOBS,d,'job.json'))).sort().reverse().map(load));
 if(u==='/api/settings'&&q.method==='GET')return send(C.status());
 if(q.method==='GET'&&/^\/api\/bw\/(models|account|usage)$/.test(u)){try{return send(await BW[u.split('/')[3]]())}catch(e){return send({error:e.message},502)}}
 if(q.method==='POST'){
  if(!up&&q.headers['content-type']!=='application/json')return send({},415);
  const up=u.match(/^\/api\/jobs\/(\d+)\/image\/(\d+)$/);
  if(up){if(q.headers['content-type']!=='image/jpeg')return send({},415);const parts=[];let size=0;q.on('data',d=>{size+=d.length;if(size>5e6)return q.destroy();parts.push(d)});
   return q.on('end',async()=>{try{if(busy.has(up[1]))throw Error('Project sedang diproses');await PR.image(up[1],up[2],Buffer.concat(parts));send({})}catch(e){send({error:e.message},400)}})}
  let body='';q.on('data',d=>{body+=d;if(body.length>2e4)q.destroy()});
  return q.on('end',async()=>{try{
   if(u==='/api/settings'){const k=JSON.parse(body);if(k.BANGUNWEB_BASE_URL&&!BW.HOSTS.includes(k.BANGUNWEB_BASE_URL.trim()))return send({error:'Base URL harus salah satu: '+BW.HOSTS.join(' atau ')},400);await C.setKeys(k);return send(C.status())}
   if((m=u.match(/^\/api\/jobs\/(\d+)\/(run|scene|delete|duplicate)$/))){const[,id,act]=m;
    if(act==='run'){enqueue(id);return send({id})}
    if(busy.has(id))return send({error:'Project sedang diproses'},409);
    await(act==='scene'?PR.edit(id,JSON.parse(body)):act==='delete'?PR.remove(id):PR.duplicate(id));return send({id})}
   const c=JSON.parse(body);c.durasi=+c.durasi;c.laju=Math.min(1.6,Math.max(.6,+c.laju||1));
   if(!c.ide||!(c.durasi>=1&&c.durasi<=2400)||!MODE[c.mode]||!/^(16:9|1:1|4:3|9:16|4:5)$/.test(c.rasio))return send({error:'Isian tidak valid'},400);
   const id=String(Date.now());fs.mkdirSync(path.join(JOBS,id));save({id,cfg:c});await C.put('index.json',JSON.stringify([...new Set([...fs.readdirSync(JOBS),id])].filter(x=>/^\d+$/.test(x))));enqueue(id);send({id})
  }catch(e){send({error:e.message},400)}})}
 if((m=u.match(/^\/files\/(\d+)\/(video\.mp4|(img|aud)_\d+\.(jpg|wav))$/))){const f=path.join(JOBS,m[1],m[2]);try{if(!await C.pull(JOBS,m[1]+'/'+m[2]))return send({},404)}catch{return send({},502)}
  const size=fs.statSync(f).size,r=/bytes=(\d+)-(\d*)/.exec(q.headers.range||''),a=r?+r[1]:0,z=r&&r[2]?Math.min(+r[2],size-1):size-1;if(a>z)return send({},416);
  res.writeHead(r?206:200,{'content-type':{mp4:'video/mp4',jpg:'image/jpeg',wav:'audio/wav'}[f.split('.').pop()],'content-length':z-a+1,'accept-ranges':'bytes',...(r&&{'content-range':`bytes ${a}-${z}/${size}`})});return fs.createReadStream(f,{start:a,end:z}).pipe(res)}
 send({},404)
});
if(require.main===module){if(!E.APP_PASSWORD||E.APP_PASSWORD.length<10){console.log('Set APP_PASSWORD minimal 10 karakter.');process.exit(1)}
 C.boot(JOBS).then(()=>{for(const id of fs.readdirSync(JOBS)){try{const j=load(id);if(!['Selesai','Gagal','Menunggu persetujuan'].includes(j.status)){Object.assign(j,{status:'Gagal',error:'Terhenti, tekan Lanjutkan'});save(j)}}catch{}}
  server.listen(PORT,'0.0.0.0',()=>console.log('Jalan di port '+PORT))}).catch(e=>{console.log(e.message);process.exit(1)})}
module.exports={pipeline,JOBS};
