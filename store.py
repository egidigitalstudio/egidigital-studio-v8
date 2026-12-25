import hashlib, re, json
import auth
KEEP = re.compile(r"img_\w+\.png|up_\w+\.wav|ref\.png|music\.wav|final\.(mp4|srt)|voice\.mp3")
pulled = set()

def pull(pid, d):  # pulihkan file setelah server restart
    if pid in pulled: return
    for name, data in auth.tx(lambda q: q("SELECT name,data FROM files WHERE pid=?", (pid,)).fetchall()):
        if not (d / name).exists(): (d / name).write_bytes(bytes(data))
    pulled.add(pid)
def push(pid, d):
    r = auth.tx(lambda q: q("SELECT body FROM projects WHERE id=?", (pid,)).fetchone())
    if not r or not d.exists(): return
    ids = {s.get("id") for s in json.loads(r[0]).get("scenes", [])}
    def f(q):
        old = dict(q("SELECT name,sig FROM files WHERE pid=?", (pid,)).fetchall())
        names = set(old) | {x.name for x in d.iterdir() if KEEP.fullmatch(x.name)}
        for n in names:
            m = re.match(r"(img|up)_(\w+)\.", n)
            if m and m[2] not in ids:
                q("DELETE FROM files WHERE pid=? AND name=?", (pid, n)); (d / n).unlink(missing_ok=True); continue
            if not (d / n).exists(): continue
            data = (d / n).read_bytes(); sig = hashlib.sha1(data).hexdigest()
            if old.get(n) == sig: continue
            q("DELETE FROM files WHERE pid=? AND name=?", (pid, n))
            q("INSERT INTO files(pid,name,data,size,sig) VALUES(?,?,?,?,?)", (pid, n, data, len(data), sig))
    auth.tx(f)
def drop(pid): auth.tx(lambda q: q("DELETE FROM files WHERE pid=?", (pid,))); pulled.discard(pid)
def used(uid):
    return auth.tx(lambda q: q("SELECT COALESCE(SUM(f.size),0) FROM files f JOIN projects p ON p.id=f.pid WHERE json_extract(p.body,'$.owner')=?", (uid,)).fetchone()[0])
