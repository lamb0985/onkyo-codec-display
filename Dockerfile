FROM python:3.13-alpine
WORKDIR /app
COPY app.py entrypoint.py .
COPY web/ web/
ENV PYTHONUNBUFFERED=1 WEB_PORT=8080 CONFIG_DIR=/config PUID=1000 PGID=100 UMASK=002
EXPOSE 8080
LABEL org.opencontainers.image.title="OCD" org.opencontainers.image.description="Onkyo Codec Display Manager" org.opencontainers.image.source="https://github.com/lamb0985/onkyo-codec-display"
ENTRYPOINT ["python","-u","/app/entrypoint.py"]
