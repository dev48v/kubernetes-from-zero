# ============================================================
# STEP 1: Dockerfile — The Blueprint for Our Container
# ============================================================
# WHY a Dockerfile: It's a recipe that tells Docker EXACTLY how
# to build an image of our app. Anyone with this file can create
# an identical environment — no "works on my machine" problems.
#
# This Dockerfile is IDENTICAL to Day 9 (Docker). Kubernetes
# doesn't change how you BUILD images — it changes how you
# RUN and ORCHESTRATE them.
# ============================================================

# --- Base image ---
# WHY python:3.11-slim: "slim" is a minimal Debian image (~120MB vs ~900MB
# for the full image). Smaller image = faster downloads + less attack surface.
FROM python:3.11-slim

# WHY WORKDIR: Sets the working directory INSIDE the container.
# All subsequent commands execute relative to /app.
WORKDIR /app

# --- Install dependencies FIRST (Docker layer caching) ---
# WHY copy requirements.txt separately: If it hasn't changed, Docker
# reuses the cached pip install layer — saving minutes on every rebuild.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# --- Copy application code ---
# WHY copy code AFTER pip install: Code changes frequently but
# dependencies don't. This order maximizes Docker layer caching.
COPY app/ app/

# --- Expose the port ---
# WHY EXPOSE: Documents which port the container listens on.
EXPOSE 8000

# --- Health check ---
# WHY HEALTHCHECK: Docker can monitor if the app is actually responding.
# Kubernetes has its OWN health checks (liveness/readiness probes),
# but this still works for local Docker testing.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# --- Run the application ---
# WHY --host 0.0.0.0: Listen on ALL network interfaces — required
# for both Docker port mapping and Kubernetes Service routing.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
