# main.py
import os
import hashlib
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

# =========================
# CONFIGURAÇÕES
# =========================

ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY")

if not ELEVENLABS_API_KEY:
    print("[AVISO] ELEVENLABS_API_KEY não está configurada! "
          "Defina essa variável de ambiente no Render.")

# pasta de cache local (no disco do Render)
BASE_DIR = Path(__file__).parent
CACHE_DIR = BASE_DIR / "cache_audios"
CACHE_DIR.mkdir(exist_ok=True)

# URL base da ElevenLabs
ELEVEN_TTS_BASE = "https://api.elevenlabs.io/v1/text-to-speech"

# =========================
# APP FASTAPI
# =========================

app = FastAPI(title="Oracao TTS com Cache")

# CORS – libera o front do GitHub Pages
origins = [
    "https://gmk2021.github.io",
    "https://gmk2021.github.io/",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tts")
async def tts(request: Request):
    """
    Espera JSON no formato:
    {
      "text": "texto da oração já personalizado",
      "voiceId": "ID_DA_VOZ_ELEVENLABS"
    }

    Retorna: arquivo MP3 (audio/mpeg)
    """

    if not ELEVENLABS_API_KEY:
        raise HTTPException(
            status_code=500,
            detail="ELEVENLABS_API_KEY não configurada no servidor."
        )

    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="JSON inválido.")

    text = (body.get("text") or "").strip()
    voice_id = (body.get("voiceId") or "").strip()

    if not text:
        raise HTTPException(status_code=400, detail="Campo 'text' vazio.")
    if not voice_id:
        raise HTTPException(status_code=400, detail="Campo 'voiceId' vazio.")

    # =========================
    # CACHE: voiceId + text
    # =========================
    cache_key_raw = f"{voice_id}::{text}"
    cache_hash = hashlib.sha256(cache_key_raw.encode("utf-8")).hexdigest()
    audio_path = CACHE_DIR / f"{cache_hash}.mp3"

    # Se já existe, devolve imediatamente
    if audio_path.exists():
        print(f"[CACHE] Usando áudio em cache: {audio_path.name}")
        return FileResponse(
            path=audio_path,
            media_type="audio/mpeg",
            filename="oracao.mp3",
        )

    # =========================
    # CHAMADA ELEVENLABS
    # =========================
    tts_url = f"{ELEVEN_TTS_BASE}/{voice_id}"

    headers = {
        "xi-api-key": ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }

    payload = {
        "text": text,
        "model_id": "eleven_monolingual_v1",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.8,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=60) as client:
            resp = await client.post(tts_url, headers=headers, json=payload)

        if resp.status_code != 200:
            print("[ELEVENLABS ERRO]", resp.status_code, resp.text)
            return JSONResponse(
                status_code=resp.status_code,
                content={
                    "error": "Erro ao chamar ElevenLabs",
                    "status": resp.status_code,
                    "detail": resp.text,
                },
            )

        # salva o áudio em cache
        audio_bytes = resp.content
        with open(audio_path, "wb") as f:
            f.write(audio_bytes)

        print(f"[CACHE] Novo áudio salvo: {audio_path.name}")

        # devolve o MP3
        return FileResponse(
            path=audio_path,
            media_type="audio/mpeg",
            filename="oracao.mp3",
        )

    except Exception as e:
        print("[TTS EXCEPTION]", repr(e))
        raise HTTPException(
            status_code=500,
            detail="Erro interno ao gerar a oração."
        )
