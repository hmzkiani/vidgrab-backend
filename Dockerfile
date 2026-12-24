FROM python:3.12-slim

# ffmpeg video merge/transcode ke liye, nodejs YouTube extraction ke liye
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py index.html ./

# Non-root user (Hugging Face Spaces ke liye bhi theek hai)
RUN useradd -m appuser && mkdir -p downloads && chown -R appuser:appuser /app
USER appuser

# PORT host deta hai (Render khud set karta hai, HF ke liye 7860)
ENV PORT=7860 HOST=0.0.0.0
EXPOSE 7860

HEALTHCHECK --interval=60s --timeout=10s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','7860')+'/api/health', timeout=8)" || exit 1

CMD ["python", "app.py"]
