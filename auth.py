import os, re, sys, time, hashlib, hmac, secrets, sqlite3, contextvars
from pathlib import Path
from fastapi import Request
from fastapi.responses import JSONResponse

DB = Path(__file__).parent / "data" / "studio.db"; DB.parent.mkdir(exist_ok=True)
user = contextvars.ContextVar("user")
tries = {}

PG = os.getenv("DATABASE_URL", "")
def to_pg(s):
    s = s.replace("json_extract(body,'$.owner')", "(body::json->>'owner')::int").replace("json_extract(p.body,'$.owner')", "(p.body::json->>'owner')::int")
    s = s.replace("REPLACE INTO projects VALUES(?,?)", "INSERT INTO projects VALUES(?,?) ON CONFLICT(id) DO UPDATE SET body=EXCLUDED.body")
    return s.replace("INTEGER PRIMARY KEY", "SERIAL PRIMARY KEY").replace("BLOB", "BYTEA").replace("rowid", "ctid").replace("?", "%s")
def tx(fn):
    if PG:
        import psycopg
        with psycopg.connect(PG, prepare_threshold=None, connect_timeout=20) as c:  # commit otomatis saat sukses
            c.execute("SELECT pg_advisory_xact_lock(1)")
            return fn(lambda s, args=(): c.execute(to_pg(s), args or None))
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)
    try:
        c.execute("BEGIN IMMEDIATE")
        r = fn(c.execute); c.execute("COMMIT"); return r
    finally: c.close()
def init(q):
    q("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, pw TEXT)")
    q("CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, uid INTEGER, exp DOUBLE PRECISION)")
    q("CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, uid INTEGER, amount INTEGER, note TEXT, at DOUBLE PRECISION)")
    q("CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, body TEXT)")
    q("CREATE TABLE IF NOT EXISTS files(pid TEXT, name TEXT, data BLOB, size INTEGER, sig TEXT, PRIMARY KEY(pid,name))")
tx(init)

def hashpw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()
def check(pw, stored): return hmac.compare_digest(hashpw(pw, bytes.fromhex(stored.split(":")[0])), stored)
def digest(t): return hashlib.sha256(t.encode()).hexdigest()
def balance(q, uid): return q("SELECT COALESCE(SUM(amount),0) FROM ledger WHERE uid=?", (uid,)).fetchone()[0]
def add(q, uid, amount, note): q("INSERT INTO ledger(uid,amount,note,at) VALUES(?,?,?,?)", (uid, amount, note, time.time()))

def register(email, pw, invite):
    email = email.strip().lower()
    code = os.getenv("INVITE_CODE", "")
    if code and not hmac.compare_digest(invite.encode(), code.encode()): raise ValueError("Kode undangan salah")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or not 8 <= len(pw) <= 200: raise ValueError("Email tidak valid atau password kurang dari 8 karakter")
    def f(q):
        if q("SELECT 1 FROM users WHERE email=?", (email,)).fetchone(): raise ValueError("Email sudah terdaftar")
        uid = q("INSERT INTO users(email,pw) VALUES(?,?) RETURNING id", (email, hashpw(pw))).fetchone()[0]
        add(q, uid, int(os.getenv("FREE_CREDITS", "20")), "kredit gratis"); return uid
    return tx(f)
def login(email, pw):
    r = tx(lambda q: q("SELECT id,pw FROM users WHERE email=?", (email.strip().lower(),)).fetchone())
    if not r or not check(pw, r[1]): raise ValueError("Email atau password salah")
    return r[0]
def session(uid):
    t = secrets.token_urlsafe(32)
    tx(lambda q: q("INSERT INTO sessions VALUES(?,?,?)", (digest(t), uid, time.time() + 7 * 86400))); return t
def throttle(k, n=10):
    now = time.time(); tries[k] = [t for t in tries.get(k, []) if now - t < 60] + [now]
    return len(tries[k]) > n

def cost(method, path):
    if method != "POST": return 0
    for pattern, c in ((r"/script$", 3), (r"/scenes/\w+/image$", 2), (r"/(idea|regenerate)$", 1)):
        if re.search(pattern, path): return c
    return 0

def err(code, msg): return JSONResponse({"detail": msg}, code)
async def guard(request: Request, call_next):
    path, method = request.url.path, request.method
    origin = request.headers.get("origin")
    if method != "GET" and origin and origin.split("//")[-1] != request.headers.get("host"): return err(403, "Asal request ditolak")
    if not path.startswith("/api/") or path.startswith("/api/auth/"): return await call_next(request)
    t = request.cookies.get("sid", "")
    r = tx(lambda q: q("SELECT uid FROM sessions WHERE token=? AND exp>?", (digest(t), time.time())).fetchone())
    if not r: return err(401, "Silakan login")
    uid = r[0]; user.set(uid)
    m = re.match(r"/api/projects/([^/]+)", path)
    if m and not tx(lambda q: q("SELECT 1 FROM projects WHERE id=? AND json_extract(body,'$.owner')=?", (m[1], uid)).fetchone()):
        return err(404, "Proyek tidak ditemukan")
    if method == "POST" and re.search(r"/(upload/.*|image|duplicate|render|auto)$|^/api/import$", path):
        import store
        if store.used(uid) >= int(os.getenv("MAX_STORAGE_MB", "100")) * 1_000_000: return err(413, "Penyimpanan penuh, hapus proyek lama")
    c = cost(method, path)
    if c:
        def take(q):
            if balance(q, uid) < c: return False
            add(q, uid, -c, path); return True
        if not tx(take): return err(402, f"Kredit tidak cukup (butuh {c})")
    ok = False
    try:
        res = await call_next(request); ok = res.status_code < 400
        if ok and m and method not in ("GET", "DELETE") and not path.endswith(("/render", "/auto")):
            import store
            from starlette.concurrency import run_in_threadpool
            await run_in_threadpool(store.push, m[1], DB.parent / m[1])
        return res
    finally:
        if c and not ok: tx(lambda q: add(q, uid, c, "refund " + path))

if __name__ == "__main__":  # python auth.py EMAIL credit 50 | password BARU | claim
    email, cmd, *rest = sys.argv[1:]
    def f(q):
        uid = q("SELECT id FROM users WHERE email=?", (email.lower(),)).fetchone()[0]
        if cmd == "credit": add(q, uid, int(rest[0]), "admin")
        elif cmd == "password": q("UPDATE users SET pw=? WHERE id=?", (hashpw(rest[0]), uid)); q("DELETE FROM sessions WHERE uid=?", (uid,))
        elif cmd == "claim": q("UPDATE projects SET body=json_set(body,'$.owner',?) WHERE json_extract(body,'$.owner') IS NULL", (uid,))
        print("OK, saldo:", balance(q, uid))
    tx(f)
