FROM python:3.13-slim
WORKDIR /app
COPY validation.py fleet.py service.py server.py ./
RUN mkdir /data && chown 65534:65534 /data
USER 65534:65534
ENV PORT=8080 DATABASE=/data/exposure.sqlite
EXPOSE 8080
CMD ["python", "-B", "server.py"]
