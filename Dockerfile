FROM python:3.10-slim
RUN apt-get update && apt-get install -y ffmpeg fonts-noto-core fontconfig && rm -rf /var/lib/apt/lists/*
RUN pip install fastapi uvicorn requests python-multipart pillow python-bidi
WORKDIR /app
COPY app.py .
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
