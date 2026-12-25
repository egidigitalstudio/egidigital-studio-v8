// Edit scene, upload gambar, hapus dan duplikasi project
const fs=require('fs'),path=require('path'),C=require('./cloud');
module.exports=(JOBS,load,save)=>{
 const ids=()=>fs.readdirSync(JOBS).filter(x=>/^\d+$/.test(x));
 const index=()=>C.put('index.json',JSON.stringify(ids()));
 const drop=async(id,f)=>{fs.rmSync(path.join(JOBS,id,f),{force:true});if(!f.startsWith('clip_'))await C.del(id+'/'+f)};
 const files=j=>['video.mp4',...(j.scenes||[]).flatMap(s=>[`img_${s.id}.jpg`,`aud_${s.id}.wav`])];
 const stale=async j=>{await drop(j.id,'video.mp4');Object.assign(j,{status:'Menunggu persetujuan',progress:10,error:'',warning:''});save(j)};
 const scene=(j,sid)=>{const s=(j.scenes||[]).find(s=>s.id===+sid);if(!s)throw Error('Scene tidak ada');return s};
 return{index,
  async edit(id,b){const j=load(id),s=scene(j,b.sid),changed=[];
   if(b.hapus){if(j.scenes.length<2)throw Error('Minimal satu scene');j.scenes=j.scenes.filter(x=>x!==s);changed.push('img','aud')}
   else{if(typeof b.narasi==='string'&&b.narasi.trim()&&b.narasi!==s.narasi){s.narasi=b.narasi;changed.push('aud')}
    if(typeof b.prompt==='string'&&b.prompt!==s.prompt){s.prompt=b.prompt;changed.push('img')}
    if(['img','aud'].includes(b.regen))changed.push(b.regen)}
   for(const t of changed)await drop(id,`${t}_${s.id}.${t==='img'?'jpg':'wav'}`);
   await drop(id,`clip_${s.id}.mp4`);await stale(j)},
  async image(id,sid,buf){const j=load(id),s=scene(j,sid);if(buf[0]!==0xff||buf[1]!==0xd8)throw Error('Harus JPEG');
   const f=`img_${s.id}.jpg`;fs.writeFileSync(path.join(JOBS,id,f),buf);await C.put(id+'/'+f,buf);await drop(id,`clip_${s.id}.mp4`);await stale(j)},
  async remove(id){const j=load(id);for(const f of[...files(j),'job.json'])await C.del(id+'/'+f);fs.rmSync(path.join(JOBS,id),{recursive:true,force:true});await index()},
  async duplicate(id){const j=load(id),n=String(Date.now());fs.mkdirSync(path.join(JOBS,n));
   for(const f of files(j))if(await C.pull(JOBS,id+'/'+f)){const to=path.join(JOBS,n,f);fs.copyFileSync(path.join(JOBS,id,f),to);await C.put(n+'/'+f,fs.readFileSync(to))}
   save({...j,id:n,judul:(j.judul||'Project')+' (salinan)'});await index()}};
};
