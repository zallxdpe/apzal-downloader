FROM python:3.12-slim

# ffmpeg untuk gabung video+audio dan MP3; deno dibutuhkan yt-dlp untuk YouTube
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY static ./static

RUN useradd -m appuser
USER appuser

ENV PORT=7860
EXPOSE 7860
# wajib 1 worker: status unduhan disimpan di memori
CMD ["sh", "-c", "gunicorn --workers 1 --threads 8 --timeout 120 --bind 0.0.0.0:${PORT} app:app"]
