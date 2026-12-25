import os, time, logging, json, base64, asyncio, httpx

def key(name, hint):
    v = os.getenv(name)
    if not v: raise RuntimeError(f"{name} belum diatur. {hint}")
    return v

calls = []
def limit(kind):
    now = time.time(); calls[:] = [t for t in calls if now - t < 60]
    if len(calls) >= int(os.getenv("AI_REQUESTS_PER_MINUTE", "20")): raise RuntimeError("Batas request AI per menit tercapai. Tunggu sebentar.")
    calls.append(now); logging.getLogger("uvicorn.error").info("AI request: %s", kind)

def llm_json(prompt):
    limit("claude")
    k = key("ANTHROPIC_API_KEY", "Isi untuk ide dan naskah AI.")
    import anthropic
    m = anthropic.Anthropic(api_key=k, max_retries=3).messages.create(model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-6"),
        max_tokens=12000, messages=[{"role": "user", "content": prompt + "\nBalas HANYA JSON valid."}])
    t = "".join(b.text for b in m.content if b.type == "text")
    return json.loads(t[t.index("{"):t.rindex("}") + 1])

def image(prompt, refs, ratio):
    limit("gemini")
    k = key("GEMINI_API_KEY", "Isi untuk membuat gambar AI, atau upload gambar sendiri.")
    model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
    parts = [{"text": prompt}] + [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(r.read_bytes()).decode()}} for r in refs]
    body = {"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": ratio}}}
    for attempt in range(3):
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       headers={"x-goog-api-key": k}, json=body, timeout=180)
        if r.status_code not in (429, 500, 503) or attempt == 2: break
        time.sleep(5 * (attempt + 1))
    if r.status_code != 200: raise RuntimeError(f"Gemini {r.status_code}: {r.text[:200]}")
    for c in r.json().get("candidates", []):
        for part in c.get("content", {}).get("parts", []):
            if "inlineData" in part: return base64.b64decode(part["inlineData"]["data"])
    raise RuntimeError("Gemini tidak mengembalikan gambar (mungkin prompt ditolak).")

def speak(text, voice, rate, pitch, out):
    import edge_tts
    for attempt in range(3):
        try:
            c = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz")
            asyncio.run(asyncio.wait_for(c.save(str(out)), 60)); return
        except Exception as e:
            out.unlink(missing_ok=True); err = e
    raise RuntimeError(f"TTS gagal ({type(err).__name__}). Cek internet atau upload audio sendiri.")
