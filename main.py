from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import yt_dlp
import time
import re

# Inisialisasi aplikasi FastAPI
app = FastAPI(
    title="All-in-One Social Media Downloader API",
    description="API Pusat untuk TikTok, IG Reels, Facebook, YouTube/Shorts, X, Threads, Pinterest, Suno AI & SnackVideo",
    version="1.0.0"
)

# Mengizinkan semua subdomain frontend Anda mengakses API ini (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cache sederhana di memori untuk menghemat resource & mempercepat respons (TTL 30 menit)
CACHE_STORE = {}
CACHE_TTL = 1800  # 30 menit dalam detik


def get_from_cache(url: str):
    """Mengambil data dari cache jika masih berlaku."""
    if url in CACHE_STORE:
        entry = CACHE_STORE[url]
        if time.time() - entry["timestamp"] < CACHE_TTL:
            return entry["data"]
        else:
            del CACHE_STORE[url]
    return None


def save_to_cache(url: str, data: dict):
    """Menyimpan hasil ekstraksi ke cache."""
    # Batasi ukuran cache maksimal 500 item agar hemat RAM
    if len(CACHE_STORE) >= 500:
        oldest_key = next(iter(CACHE_STORE))
        del CACHE_STORE[oldest_key]
    CACHE_STORE[url] = {
        "timestamp": time.time(),
        "data": data
    }


@app.get("/")
def health_check():
    """Endpoint cek status server."""
    return {
        "status": "online",
        "message": "Server API Video Downloader siap digunakan!",
        "endpoint": "/api/download?url=LINK_VIDEO"
    }


@app.get("/api/download")
def extract_media(url: str = Query(..., description="Tautan video/audio sosial media")):
    """
    Mengekstrak tautan unduhan langsung (MP4 HD, MP4 SD, Audio MP3, Thumbnail/Foto)
    dari berbagai platform sosial media menggunakan yt-dlp.
    """
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Format URL tidak valid. Harus diawali http:// atau https://")

    # 1. Cek apakah URL sudah ada di cache
    cached_result = get_from_cache(clean_url)
    if cached_result:
        return cached_result

    # 2. Khusus Suno AI: Ekstrak langsung dari pola CDN jika memiliki UUID
    suno_match = re.search(r'suno\.(?:com|ai)/song/([0-9a-f-]{36})', clean_url, re.IGNORECASE)
    if suno_match:
        song_id = suno_match.group(1)
        result = {
            "status": "success",
            "platform": "Suno AI",
            "title": f"Suno AI Track ({song_id[:8]})",
            "author": "suno_creator",
            "thumbnail": f"https://cdn2.suno.ai/image_{song_id}.jpeg",
            "download_url": f"https://cdn1.suno.ai/{song_id}.mp3",
            "mp3_url": f"https://cdn1.suno.ai/{song_id}.mp3",
            "wav_url": f"https://cdn1.suno.ai/{song_id}.mp3",
            "mp4_url": f"https://cdn1.suno.ai/{song_id}.mp4",
        }
        save_to_cache(clean_url, result)
        return result

    # 3. Konfigurasi yt-dlp untuk mengekstrak link video/audio terbaik tanpa mengunduh file ke server
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "extract_flat": False,
        # Prioritaskan format gabungan video+audio (mp4) agar langsung bisa diputar di HP/PC
        "format": "best[ext=mp4]/best",
        "http_headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        }
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=False)

            # Jika berupa carousel/playlist (misal IG/Threads/Pinterest multi-slide), ambil item pertama
            if "entries" in info and info["entries"]:
                info = info["entries"][0]

            formats = info.get("formats", [])
            best_video_url = info.get("url")
            sd_video_url = None
            best_audio_url = None

            # Cari variasi kualitas video (HD vs SD) dan audio murni
            mp4_candidates = []
            for f in formats:
                f_url = f.get("url")
                if not f_url:
                    continue

                ext = f.get("ext", "")
                vcodec = f.get("vcodec", "none")
                acodec = f.get("acodec", "none")
                height = f.get("height") or 0

                # Video MP4 dengan audio menyatu (progressive)
                if ext == "mp4" and vcodec != "none" and acodec != "none":
                    mp4_candidates.append((height, f_url))

                # Stream audio saja (m4a / mp3 / webm)
                if vcodec == "none" and acodec != "none":
                    best_audio_url = f_url

            # Urutkan kandidat MP4 dari resolusi tertinggi ke terendah
            if mp4_candidates:
                mp4_candidates.sort(key=lambda x: x[0], reverse=True)
                best_video_url = mp4_candidates[0][1]
                if len(mp4_candidates) > 1:
                    sd_video_url = mp4_candidates[-1][1]

            thumbnail_url = info.get("thumbnail")
            if not thumbnail_url and info.get("thumbnails"):
                thumbnail_url = info["thumbnails"][-1].get("url")

            result = {
                "status": "success",
                "platform": info.get("extractor_key", "SocialMedia"),
                "title": info.get("title") or info.get("description") or "Media Siap Diunduh",
                "author": info.get("uploader") or info.get("uploader_id") or info.get("channel") or "creator",
                "duration": info.get("duration"),
                "thumbnail": thumbnail_url,
                "image_url": thumbnail_url,
                "gif_url": best_video_url or thumbnail_url,
                "download_url": best_video_url,
                "sd_url": sd_video_url or best_video_url,
                "audio_url": best_audio_url or best_video_url
            }

            save_to_cache(clean_url, result)
            return result

    except yt_dlp.utils.DownloadError as de:
        raise HTTPException(
            status_code=400,
            detail="Video tidak dapat diakses. Pastikan tautan benar dan akun/postingan tidak bersifat privat."
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Terjadi kesalahan saat mengekstrak media: {str(e)}"
        )
