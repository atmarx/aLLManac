# The sources service, and its egress proxy (same image, another command).
# Small on purpose: records from named scholarly sources, nothing that acts.
# Pinned like everything else — bump deliberately: edit, test, commit.
FROM python:3.12-slim@sha256:dddfd7e07f9d15aeeca61529320492139d21cac7f0070c00609243e51e4e0016
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y pip
COPY records.py connectors.py server.py egress.py ./
RUN useradd -r -u 10001 svc
USER svc
EXPOSE 8080
CMD ["python", "server.py"]
