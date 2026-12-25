import io, os, re, json, time, uuid, shutil, hashlib, sqlite3, zipfile, textwrap, threading, subprocess
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image
from dotenv import load_dotenv
load_dotenv()
import providers, auth, store
LITE = os.getenv('LITE') == '1'
from concurrent.futures import ThreadPoolExecutor
from pydantic import BaseModel
from fastapi import Request, Response

ROOT = Path(__file__).parent; DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
RATIOS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:3": (4, 3), "4:5": (4, 5)}
app = FastAPI(title="EGIDIGITAL AI VIDEO STUDIO")
running, lock, stop = set(), threading.Lock(), set()
pool = ThreadPoolExecutor(max_workers=1)
app.middleware("http")(auth.guard)

class Cred(BaseModel):
    email: str
    password: str
    invite: str = ""
@app.post("/api/auth/{action}")
def authenticate(action: str, x: Cred, request: Request, response: Response):
    if auth.throttle(request.client.host): raise HTTPException(429, "Terlalu banyak percobaan, tunggu 1 menit")
    try:
        if action not in ("login", "register"): raise HTTPException(404)
        uid = auth.register(x.email, x.password, x.invite) if action == "register" else auth.login(x.email, x.password)
    except ValueError as e: raise HTTPException(400, str(e))
    response.set_cookie("sid", auth.session(uid), httponly=True, samesite="strict", secure=os.getenv("COOKIE_SECURE") == "1", max_age=7*86400)
    return {"ok": True}
def mine():
    return [json.loads(b) for _, b in db("SELECT id, body FROM projects WHERE json_extract(body,'$.owner')=? ORDER BY rowid DESC", (auth.user.get(),))]
def quota():
    if len(mine()) >= int(os.getenv("MAX_PROJECTS", "20")): raise HTTPException(403, "Batas jumlah proyek tercapai")
@app.get("/api/me")
def me():
    u = auth.user.get()
    return auth.tx(lambda q: {"email": q("SELECT email FROM users WHERE id=?", (u,)).fetchone()[0], "credits": auth.balance(q, u),
        "history": q("SELECT amount, note FROM ledger WHERE uid=? ORDER BY id DESC LIMIT 20", (u,)).fetchall()})
@app.post("/api/logout")
def logout(request: Request):
    auth.tx(lambda q: q("DELETE FROM sessions WHERE token=?", (auth.digest(request.cookies["sid"]),))); return {"ok": True}
@app.delete("/api/me")
def delete_me():
    u, own = auth.user.get(), mine()
    if any(p["id"] in running for p in own): raise HTTPException(409, "Tunggu render selesai")
    for p in own: shutil.rmtree(DATA / p["id"], ignore_errors=True); store.drop(p["id"]); db("DELETE FROM projects WHERE id=?", (p["id"],))
    for t, col in (("sessions", "uid"), ("ledger", "uid"), ("users", "id")): auth.tx(lambda q: q(f"DELETE FROM {t} WHERE {col}=?", (u,)))
    return {"ok": True}
def safe(name, b):  # cegah file playlist yang membuat FFmpeg membaca file lain
    if name.endswith(".png"): return b[:8] == b"\x89PNG\r\n\x1a\n"
    return b[:4] in (b"RIFF", b"OggS", b"fLaC") or b[:3] == b"ID3" or b[4:8] == b"ftyp" or (len(b) > 1 and b[0] == 255 and b[1] & 224 == 224)
DEFAULTS = {"title": "Proyek baru", "idea": "", "genre": "Fiksi", "lang": "Indonesia", "style": "2D Cartoon", "character": "",
    "duration": 60, "ratio": "9:16", "res": 720, "voice": "id-ID-GadisNeural", "rate": 0, "pitch": 0,
    "subs": True, "subsize": 14, "subcolor": "#ffffff", "outline": 2, "subpos": "bawah", "font": "Arial",
    "fps": 30, "narvol": 100, "musvol": 15, "scenes": [], "status": "draft", "progress": 0, "error": "", "history": [],
    "keywords": "", "audience": "", "story": "Masalah → Usaha → Solusi", "speech": "Normal", "greet": "Netral",
    "scene_len": 8, "watermark": False, "wm_text": "EGIDIGITAL", "stage": ""}
STYLES = {"2D Ghibli": "hand-painted 2D anime, soft watercolor backgrounds, warm natural light",
    "Stickman Putih": "minimal white stick figure, thick clean lines, flat plain background",
    "Sketsa Manusia Purba": "prehistoric cave drawing, charcoal and ochre on rough stone",
    "3D Kartun": "polished 3D animated film look, rounded characters, soft global illumination",
    "Balok Plastik": "everything built from plastic toy bricks, macro photo, shallow depth of field",
    "Dokumenter": "photorealistic documentary photography, natural light, 35mm lens",
    "Lukisan Minyak": "classical oil painting, visible brushstrokes, chiaroscuro",
    "Comic Sinematik": "2D cinematic comic art, bold ink, dramatic rim light",
    "Manhwa": "korean webtoon manhwa, crisp lineart, cel shading"}

@app.exception_handler(RuntimeError)
def fail(_, e): return JSONResponse({"detail": str(e)}, 502)

def db(sql, args=()):
    def f(q):
        cur = q(sql, args); return cur.fetchall() if cur.description else []
    return auth.tx(f)
def save(p): db("REPLACE INTO projects VALUES(?,?)", (p["id"], json.dumps(p))); return p
def folder(p):
    d = DATA / p["id"]; d.mkdir(exist_ok=True); store.pull(p["id"], d); return d
def scene(s):
    return {"id": str(s.get("id") or uuid.uuid4().hex[:8]) if str(s.get("id", "x")).isalnum() else uuid.uuid4().hex[:8],
            "off": bool(s.get("off")), **{k: str(s.get(k, ""))[:1500] for k in ("narration", "dialog", "image_prompt")}}
def load(i):
    r = db("SELECT body FROM projects WHERE id=?", (i,))
    if not r: raise HTTPException(404, "Proyek tidak ditemukan")
    p = {**DEFAULTS, **json.loads(r[0][0])}
    if any("id" not in s for s in p["scenes"]):  # migrasi proyek MVP
        p["scenes"] = [scene(s) for s in p["scenes"]]
        for n, s in enumerate(p["scenes"]):
            old = folder(p) / f"img{n}.png"
            if old.exists(): old.rename(folder(p) / f"img_{s['id']}.png")
        save(p)
    if p["status"] == "processing" and i not in running: p.update(status="failed", error="Terputus. Klik Render untuk melanjutkan.")
    return p
def clean(p, x):
    for k, d in DEFAULTS.items():
        if k in x and k not in ("status", "progress", "error", "history", "scenes", "stage"):
            try: p[k] = type(d)(x[k])
            except (ValueError, TypeError): raise HTTPException(422, f"{k} tidak valid")
    if p["ratio"] not in RATIOS or p["res"] not in (480, 720, 1080, 1440, 2160) or p["fps"] not in (24, 25, 30, 60): raise HTTPException(422, "Rasio/resolusi tidak didukung")
    p["duration"] = max(10, min(p["duration"], 2400)); p["scene_len"] = max(3, min(p["scene_len"], 15)); p["rate"] = max(-50, min(p["rate"], 50)); p["pitch"] = max(-20, min(p["pitch"], 20))
    p["narvol"] = max(0, min(p["narvol"], 200)); p["musvol"] = max(0, min(p["musvol"], 100))
    p["font"] = "".join(c for c in p["font"] if c.isalnum() or c == " ")[:40]
    if "scenes" in x: p["scenes"] = [scene(s) for s in x["scenes"][:800]]
    return p
def idle(i):
    if i in running: raise HTTPException(409, "Sedang dirender")
    return load(i)
def find(p, sid):
    for s in p["scenes"]:
        if s["id"] == sid: return s
    raise HTTPException(404, "Scene tidak ada (simpan dulu)")

@app.get("/api/projects")
def projects(): return [{"id": p["id"], "title": p["title"]} for p in mine()]
@app.post("/api/projects")
def create(x: dict):
    quota(); return save(clean({**DEFAULTS, "scenes": [], "history": [], "id": uuid.uuid4().hex[:10], "owner": auth.user.get()}, x))
@app.get("/api/projects/{i}")
def get(i: str): return load(i)
@app.put("/api/projects/{i}")
def update(i: str, x: dict): return save(clean(idle(i), x))

def brief(p):
    return (f"Genre {p['genre']}, bahasa {p['lang']} (konsisten), gaya visual {p['style']}. Judul: {p['title']}. Ide: {p['idea']}. "
            f"Kata kunci: {p['keywords']}. Penonton: {p['audience']}. Struktur cerita: {p['story']}. Gaya bicara: {p['speech']}. Sapaan: {p['greet']}.")
def write_script(p):
    parts = -(-p["duration"] // 180); sec = p["duration"] / parts; scenes, who = [], p["character"]
    for k in range(parts):
        r = providers.llm_json(f"Tulis bagian {k+1} dari {parts} naskah video, ±{int(sec)} detik (±{int(sec*2.2)} kata), "
            f"tepat ±{max(1, round(sec / p['scene_len']))} scene. Bagian pertama dibuka hook, bagian terakhir berisi klimaks dan ending. {brief(p)} "
            f"Tokoh/lokasi: {who}. Lanjutan dari: {[x['narration'] for x in scenes[-4:]]}. image_prompt menggambarkan adegan saja. "
            'Format {"character":"","scenes":[{"narration":"","dialog":"","image_prompt":""}]}')
        who = who or str(r.get("character", "")); scenes += r["scenes"]
    return save(clean(p, {"character": who, "scenes": scenes}))
@app.post("/api/projects/{i}/idea")
def idea(i: str, mode: str = "kembangkan"):
    p = idle(i)
    task = ("Berikan 1 ide video baru yang orisinal." if mode == "inspirasi" else
            "Kembangkan menjadi konsep: premis, tokoh, hook, konflik, klimaks, ending, dan rencana serial bila cocok.")
    r = providers.llm_json(f"{task} {brief(p)} Format {{\"title\":\"\",\"idea\":\"teks polos\",\"character\":\"ciri fisik dan pakaian tokoh serta lokasi utama\"}}")
    return save(clean(p, {k: str(r.get(k, p[k]))[:4000] for k in ("title", "idea", "character")}))
@app.post("/api/projects/{i}/script")
def script(i: str): return write_script(idle(i))
@app.post("/api/projects/{i}/scenes/{sid}/regenerate")
def regen(i: str, sid: str):
    p = idle(i); s = find(p, sid)
    r = providers.llm_json(f"Tulis ulang satu scene. {brief(p)} Naskah: {[x['narration'] for x in p['scenes']]}. Scene yang diganti: {s}. "
        "Format {\"narration\":\"\",\"dialog\":\"\",\"image_prompt\":\"\"}")
    s.update(scene({**r, "id": sid})); return save(p)

@app.post("/api/projects/{i}/scenes/{sid}/image")
def gen_image(i: str, sid: str):
    p = idle(i); make_image(p, find(p, sid)); return {"ok": True}
def make_image(p, s):
    d = folder(p); sid = s["id"]
    refs = [f for f in [d / "ref.png"] if f.exists()]
    first = next((d / f"img_{x['id']}.png" for x in p["scenes"] if x["id"] != sid and (d / f"img_{x['id']}.png").exists()), None)
    if first: refs.append(first)
    data = providers.image(f"{STYLES.get(p['style'], p['style'])}. {s['image_prompt']}. Jaga wajah, rambut, pakaian, lokasi konsisten: {p['character']}. Tanpa teks.", refs, p["ratio"])
    Image.open(io.BytesIO(data)).convert("RGB").save(d / f"img_{sid}.png")

def charge(uid, c, note):
    def f(q):
        if c > 0 and auth.balance(q, uid) < c: raise RuntimeError(f"Kredit tidak cukup (butuh {c})")
        auth.add(q, uid, -c, note)
    auth.tx(f)
def paid(uid, c, note, fn):
    charge(uid, c, note)
    try: return fn()
    except Exception: charge(uid, -c, "refund " + note); raise
def auto_job(p, uid):
    try:
        if not p["scenes"]:
            p.update(stage="Menulis naskah"); save(p); paid(uid, 3, "auto naskah", lambda: write_script(p))
        d = folder(p); active = [s for s in p["scenes"] if not s["off"]]; bad, last = 0, ""
        if LITE and len(active) > 8: raise RuntimeError("Mode gratis: maksimal 8 scene. Kurangi durasi.")
        for n, s in enumerate(active):
            if p["id"] in stop: raise RuntimeError("Dibatalkan")
            if (d / f"img_{s['id']}.png").exists(): continue
            p.update(stage=f"Gambar {n+1}/{len(active)}", progress=5 + int(n / len(active) * 55)); save(p)
            for attempt in range(8):
                try: paid(uid, 2, "auto gambar", lambda: make_image(p, s)); break
                except Exception as e:
                    last = str(e)
                    if "per menit" in last and attempt < 7: time.sleep(10); continue
                    bad += 1; break
            if "Kredit" in last or "belum diatur" in last: raise RuntimeError(last)
        if bad: raise RuntimeError(f"{bad} scene gagal. Klik Auto lagi untuk melanjutkan. {last}")
        p.update(stage="Suara dan render"); save(p)
    except Exception as e:
        p.update(status="failed", error=str(e)[:300]); save(p); stop.discard(p["id"]); running.discard(p["id"])
        store.push(p["id"], folder(p)); return
    render(p)
@app.post("/api/projects/{i}/auto")
def auto(i: str):
    with lock:
        p = load(i)
        if running & {x["id"] for x in mine()}: raise HTTPException(409, "Anda masih punya proses di antrean")
        if not p["scenes"] and not (p["idea"] or p["title"] != DEFAULTS["title"]): raise HTTPException(422, "Isi ide atau judul dulu")
        running.add(i)
    p.update(status="processing", progress=2, error="", stage="Antre"); save(p)
    pool.submit(auto_job, p, auth.user.get()); return p

@app.post("/api/projects/{i}/upload/{kind}/{sid}")
def upload(i: str, kind: str, sid: str, file: UploadFile):
    p = idle(i); d = folder(p); raw = file.file.read(20_000_001)
    if len(raw) > 20_000_000: raise HTTPException(422, "Maksimal 20 MB")
    if kind not in ("ref", "music"): find(p, sid)
    try:
        if kind in ("img", "ref"): Image.open(io.BytesIO(raw)).convert("RGB").save(d / ("ref.png" if kind == "ref" else f"img_{sid}.png"))
        elif kind in ("audio", "music") and not safe("a", raw): raise ValueError
        elif kind == "audio":
            tmp = d / "upload.tmp"; tmp.write_bytes(raw)
            ff(["-i", tmp.name, "-vn", f"up_{sid}.wav"], d); tmp.unlink()
        elif kind == "music":
            tmp = d / "upload.tmp"; tmp.write_bytes(raw); ff(["-i", tmp.name, "-vn", "music.wav"], d); tmp.unlink()
        else: raise ValueError
    except Exception: raise HTTPException(422, "File tidak valid")
    return {"ok": True}

def ff(args, cwd): subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], cwd=cwd, check=True, capture_output=True, timeout=900)
def voice(p, s):
    d = folder(p); up = d / f"up_{s['id']}.wav"
    if up.exists(): return up
    text = f"{s['narration']} {s['dialog']}".strip()
    if not text: raise RuntimeError("Ada scene tanpa narasi")
    h = hashlib.sha1(f"{text}{p['voice']}{p['rate']}{p['pitch']}".encode()).hexdigest()[:12]
    out = d / f"tts_{h}.mp3"
    if not out.exists(): providers.speak(text, p["voice"], p["rate"], p["pitch"], out)
    return out
@app.get("/api/projects/{i}/scenes/{sid}/audio")
def audio(i: str, sid: str):
    p = load(i); return FileResponse(voice(p, find(p, sid)))

def stamp(t): return f"{int(t//3600):02}:{int(t%3600//60):02}:{int(t%60):02},{int(t%1*1000):03}"
def render(p):
    d = folder(p); a, b = RATIOS[p["ratio"]]; base = 480 if LITE else p["res"]
    if LITE: p["fps"] = 24
    zoom = 1 if LITE else 2
    W, H = (base * a // b // 2 * 2, base) if a >= b else (base, base * b // a // 2 * 2)
    try:
        clips, srts, offset = [], [], 0
        active = [s for s in p['scenes'] if not s['off']]
        if not active: raise RuntimeError('Tidak ada scene yang dipilih')
        for n, s in enumerate(active):
            if p["id"] in stop: raise RuntimeError("Render dibatalkan")
            img = d / f"img_{s['id']}.png"
            if not img.exists(): raise RuntimeError(f"Scene {n+1} belum punya gambar (buat atau upload)")
            au = voice(p, s)
            sec = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(au)])) + 0.4
            sig = json.dumps([s, W, H, img.stat().st_mtime, au.name, au.stat().st_mtime, [p[k] for k in ("watermark", "wm_text", "subs", "subsize", "subcolor", "outline", "subpos", "font", "fps", "narvol")]])
            words = f"{s['narration']} {s['dialog']}".split(); groups = [" ".join(words[k:k+7]) for k in range(0, len(words), 7)]
            t, srt = 0, ""
            for k, g in enumerate(groups):
                e = t + (sec - 0.4) * len(g) / max(1, sum(map(len, groups)))
                srt += f"{k+1}\n{stamp(t)} --> {stamp(e)}\n{textwrap.fill(g, 28 if H > W else 48)}\n\n"
                srts.append((offset + t, offset + e, g)); t = e
            offset += round(sec * p["fps"]) / p["fps"]
            clip = f"v_{hashlib.sha1(sig.encode()).hexdigest()[:12]}.mp4"
            if not (d / clip).exists():
                vf = (f"scale={W*zoom}:{H*zoom}:force_original_aspect_ratio=increase,crop={W*zoom}:{H*zoom},"
                      f"zoompan=z='min(zoom+0.0006,1.15)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={p['fps']}")
                if p["subs"]:
                    (d / "sub.srt").write_text(srt, encoding="utf-8")
                    c = p["subcolor"].lstrip("#"); c = c if len(c) == 6 and c.isalnum() else "ffffff"
                    align = {"atas": 6, "tengah": 10}.get(p["subpos"], 2)
                    vf += f",subtitles=sub.srt:force_style='FontName={p['font']},FontSize={p['subsize']},PrimaryColour=&H{c[4:]}{c[2:4]}{c[:2]},Outline={p['outline']},Alignment={align},MarginV=30'"
                if p["watermark"]:
                    (d / "wm.txt").write_text(p["wm_text"][:40], encoding="utf-8")
                    vf += f",drawtext=textfile=wm.txt:expansion=none:fontcolor=white@0.7:fontsize={H//32}:x=w-tw-24:y=24"
                vf += f",fade=t=in:d=0.3,fade=t=out:st={sec-0.3}:d=0.3"
                ff(["-loop", "1", "-framerate", str(p["fps"]), "-i", img.name, "-i", au.name, "-vf", vf, "-af", f"volume={p['narvol']/100},apad", "-t", str(sec),
                    "-c:v", "libx264", "-preset", "ultrafast" if LITE else "veryfast", "-threads", "1" if LITE else "0", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "part.mp4"], d)
                (d / "part.mp4").rename(d / clip)
            clips.append(f"file {clip}")
            p["progress"] = int((n + 1) / len(p["scenes"]) * 95); save(p)
        (d / "list.txt").write_text("\n".join(clips))
        ff(["-f", "concat", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", "final.mp4"], d)
        if (d / "music.wav").exists():
            ff(["-i", "final.mp4", "-stream_loop", "-1", "-i", "music.wav", "-filter_complex",
                f"[1:a]volume={p['musvol']/100}[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-movflags", "+faststart", "mix.mp4"], d)
            (d / "mix.mp4").replace(d / "final.mp4")
        (d / "final.srt").write_text("".join(f"{k+1}\n{stamp(a)} --> {stamp(b)}\n{g}\n\n" for k, (a, b, g) in enumerate(srts)), encoding="utf-8")
        ff(["-i", "final.mp4", "-vn", "-q:a", "3", "voice.mp3"], d)
        store.push(p["id"], d)
        p.update(status="completed", progress=100)
    except subprocess.CalledProcessError as e: p.update(status="failed", error=e.stderr.decode(errors="ignore")[-300:])
    except Exception as e: p.update(status="failed", error=str(e)[:300])
    finally:
        p["history"] = (p["history"] + [{"time": time.strftime("%d/%m %H:%M"), "status": p["status"], "error": p["error"]}])[-10:]
        save(p); stop.discard(p['id']); running.discard(p["id"])

@app.post("/api/projects/{i}/render")
def start(i: str):
    with lock:
        p = load(i)
        if running & {x["id"] for x in mine()}: raise HTTPException(409, "Anda masih punya render di antrean")
        if not p["scenes"]: raise HTTPException(422, "Belum ada scene")
        if LITE and len(p["scenes"]) > 8: raise HTTPException(422, "Mode gratis: maksimal 8 scene")
        running.add(i)
    p.update(status="processing", progress=1, error=""); save(p)
    pool.submit(render, p); return p
@app.get("/api/projects/{i}/file/{name}")
def file(i: str, name: str):
    p = load(i); d = folder(p)
    if name == "project.zip":
        with zipfile.ZipFile(d / name, "w") as z:
            z.writestr("project.json", json.dumps(p, ensure_ascii=False, indent=2))
            for f in d.iterdir():
                if f.name.startswith(("img_", "up_", "tts_", "ref", "final", "voice", "music")): z.write(f, f.name)
    elif name not in ("final.mp4", "voice.mp3", "final.srt") and not (name.startswith("img_") and name.endswith(".png") and name[4:-4].isalnum()):
        raise HTTPException(404, "File tidak ada")
    if not (d / name).exists(): raise HTTPException(404, "File belum ada")
    return FileResponse(d / name, filename=name)
@app.post("/api/projects/{i}/cancel")
def cancel(i: str):
    if i in running: stop.add(i)
    return {"ok": True}
@app.post("/api/projects/{i}/duplicate")
def duplicate(i: str):
    quota(); p = idle(i); old = folder(p)
    q = {**p, "id": uuid.uuid4().hex[:10], "title": p["title"] + " (salinan)", "history": [], "status": "draft", "progress": 0}
    shutil.copytree(old, folder(q), dirs_exist_ok=True); save(q); store.push(q["id"], folder(q)); return q
@app.delete("/api/projects/{i}")
def delete(i: str):
    p = idle(i); shutil.rmtree(folder(p)); store.drop(p["id"]); db("DELETE FROM projects WHERE id=?", (p["id"],)); return {"ok": True}
ALLOWED = re.compile(r"(img_[0-9a-zA-Z]+\.png|up_[0-9a-zA-Z]+\.wav|tts_[0-9a-f]+\.mp3|ref\.png|music\.wav)")
@app.post("/api/import")
def import_zip(file: UploadFile):
    quota()
    try:
        z = zipfile.ZipFile(file.file)
        if sum(f.file_size for f in z.infolist()) > 500_000_000: raise ValueError
        x = json.loads(z.read("project.json"))
        p = clean({**DEFAULTS, "history": [], "id": uuid.uuid4().hex[:10], "owner": auth.user.get()}, x)
        for name in z.namelist():
            if ALLOWED.fullmatch(name) and safe(name, z.read(name)): (folder(p) / name).write_bytes(z.read(name))
    except Exception: raise HTTPException(422, "ZIP proyek tidak valid")
    save(p); store.push(p["id"], folder(p)); return p
@app.get("/api/status")
def status(): return {"claude": bool(os.getenv("ANTHROPIC_API_KEY")), "gemini": bool(os.getenv("GEMINI_API_KEY")), "ffmpeg": bool(shutil.which("ffmpeg"))}
def admin():
    me = auth.tx(lambda q: q("SELECT email FROM users WHERE id=?", (auth.user.get(),)).fetchone())[0]
    if not os.getenv("ADMIN_EMAIL") or me != os.getenv("ADMIN_EMAIL").lower(): raise HTTPException(403, "Khusus admin")
@app.get("/api/admin/users")
def admin_users():
    admin(); return auth.tx(lambda q: [{"email": e, "credits": auth.balance(q, i)} for i, e in q("SELECT id,email FROM users ORDER BY id").fetchall()])
class AdminAct(BaseModel):
    email: str
    credits: int = 0
    password: str = ""
@app.post("/api/admin/update")
def admin_update(x: AdminAct):
    admin()
    if x.password and len(x.password) < 8: raise HTTPException(422, "Password minimal 8 karakter")
    def f(q):
        r = q("SELECT id FROM users WHERE email=?", (x.email,)).fetchone()
        if not r: raise HTTPException(404, "Pengguna tidak ada")
        if x.credits: auth.add(q, r[0], max(-auth.balance(q, r[0]), x.credits), "admin")
        if x.password: q("UPDATE users SET pw=? WHERE id=?", (auth.hashpw(x.password), r[0])); q("DELETE FROM sessions WHERE uid=?", (r[0],))
    auth.tx(f); return {"ok": True}
@app.get("/admin")
def admin_page(): return FileResponse(ROOT / "admin.html")
@app.get("/login")
def login_page(): return FileResponse(ROOT / "login.html")
@app.get("/")
def home(): return FileResponse(ROOT / "index.html")
