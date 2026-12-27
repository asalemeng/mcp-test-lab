# Runs InvoiceHub the way ADR-0010 sandboxes servers under test: non-root, read-only root, no extra packages.
FROM python:3.13-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY server.py .
USER app
EXPOSE 8800
# The lab publishes the port on 127.0.0.1 only and adds --read-only, --cap-drop ALL and resource limits.
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8800"]
