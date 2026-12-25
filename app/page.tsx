'use client';
import { useState } from 'react';

export default function Home() {
  const [prompt, setPrompt] = useState('');
  const [style, setStyle] = useState('Cinematic');
  const [duration, setDuration] = useState('5 detik');
  const [notice, setNotice] = useState('');

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setNotice('Permintaan tersimpan di tampilan. Untuk membuat video sungguhan, sambungkan API penyedia AI video.');
    // Next step: send prompt to a server API route and a video-generation provider.
  }

  return <main className="shell">
    <header><div className="brand"><span className="mark">E</span> EGIDIGITAL <b>STUDIO</b></div><span className="tag">AI VIDEO LAB</span></header>
    <section className="hero">
      <p className="eyebrow">CREATE • IMAGINE • GENERATE</p>
      <h1>Ubah ide jadi<br/><span>video luar biasa.</span></h1>
      <p className="sub">Studio sederhana untuk menyiapkan prompt video AI, gaya visual, dan durasi.</p>
    </section>
    <section className="panel">
      <form onSubmit={submit}>
        <label htmlFor="prompt">Ceritakan video yang ingin dibuat</label>
        <textarea id="prompt" required minLength={5} value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Contoh: jersey sepak bola tampil dramatis di stadion malam, kamera bergerak perlahan, cahaya sinematik..." />
        <div className="fields">
          <div><label htmlFor="style">Gaya video</label><select id="style" value={style} onChange={e=>setStyle(e.target.value)}><option>Cinematic</option><option>Realistic</option><option>Anime</option><option>Commercial</option><option>Fantasy</option></select></div>
          <div><label htmlFor="duration">Durasi target</label><select id="duration" value={duration} onChange={e=>setDuration(e.target.value)}><option>5 detik</option><option>10 detik</option><option>15 detik</option></select></div>
        </div>
        <button type="submit">✦ Siapkan video AI</button>
        {notice && <p className="notice">{notice}</p>}
        <p className="small">Starter app: antarmuka siap. Generator video sungguhan memerlukan model/API video, yang mungkin memiliki batas gratis atau biaya.</p>
      </form>
    </section>
    <footer>© 2026 Egidigital Studio · AI Video Generator</footer>
  </main>;
}
