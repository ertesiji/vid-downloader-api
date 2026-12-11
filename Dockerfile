# Menggunakan image Python ringan resmi
FROM python:3.11-slim

# Instal ffmpeg & curl agar yt-dlp dapat memproses seluruh format media
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set direktori kerja
WORKDIR /app

# Salin dan instal dependensi Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Salin kode utama server
COPY main.py .

# Ekspos port default (7860 untuk Hugging Face Spaces, Render otomatis menyesuaikan $PORT)
EXPOSE 7860

# Jalankan server FastAPI menggunakan Uvicorn
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]
