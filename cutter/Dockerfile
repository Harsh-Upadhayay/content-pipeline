# The cutter: ffmpeg + the `cutter` Python package. Alpine's ffmpeg has libx264
# and AAC, which is all the cutter uses.
FROM alpine:3.24.4

RUN apk add --no-cache ffmpeg python3
COPY src/ /app/
ENV PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["python3", "-m", "cutter"]
