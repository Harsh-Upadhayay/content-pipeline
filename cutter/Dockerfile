# The cutter: ffmpeg + the `cutter` Python package. Alpine's ffmpeg has libx264
# and AAC, which is all the cutter uses.
#
# The same image runs the YouTube watcher (`python3 -m cutter.youtube`), which
# needs yt-dlp plus a JavaScript runtime for YouTube's player code (Node here:
# yt-dlp's preferred runtime, Deno, has no musl build for Alpine). yt-dlp is
# pinned; bump it when YouTube changes break downloads.
FROM alpine:3.24.4

ARG YTDLP_VERSION=2026.12.12
RUN apk add --no-cache ffmpeg python3 py3-pip nodejs \
 && pip install --no-cache-dir --break-system-packages "yt-dlp[default]==${YTDLP_VERSION}"
COPY src/ /app/
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python3", "-m", "cutter"]
