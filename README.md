# Kubernetes From Zero — Deploy a Real App to K8s

A step-by-step beginner guide to Kubernetes. Takes a real 3-service application (FastAPI + MongoDB + Redis) from Day 9's Docker project and deploys it to a Kubernetes cluster using Minikube.

**This is Day 10 of the [TechFromZero](https://dev48v.infy.uk/techfromzero.php) series** — a new technology every day, built from scratch with detailed comments explaining WHY, not just what.

---

## Architecture

```
┌──────────────── Kubernetes Cluster (Minikube) ────────────────┐
│  Namespace: weather-logger                                     │
│                                                                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐           │
│  │ Deployment  │  │ Deployment  │  │ Deployment  │           │
│  │ weather-api │  │  mongodb    │  │   redis     │           │
│  │ (2 replicas)│  │ (1 replica) │  │ (1 replica) │           │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘           │
│         │                │                │                    │
│  ┌──────┴──────┐  ┌──────┴──────┐  ┌──────┴──────┐           │
│  │ Service     │  │ Service     │  │ Service     │           │
│  │ NodePort    │  │ ClusterIP   │  │ ClusterIP   │           │
│  │ :30080      │  │ :27017      │  │ :6379       │           │
│  └─────────────┘  └──────┬──────┘  └──────┬──────┘           │
│                          │                │                    │
│                   ┌──────┴──────┐  ┌──────┴──────┐           │
│                   │ PVC (1Gi)   │  │ PVC (512Mi) │           │
│                   └─────────────┘  └─────────────┘           │
│                                                                │
│  ┌─────────────┐  ┌─────────────┐                             │
│  │ ConfigMap   │  │ Secret      │                             │
│  │ MONGODB_URL │  │ API_KEY     │                             │
│  │ REDIS_URL   │  │             │                             │
│  └─────────────┘  └─────────────┘                             │
└────────────────────────────────────────────────────────────────┘
         ↑
    NodePort :30080
    (accessible from your browser)
```

---

## Quick Start

### Prerequisites

- [Minikube](https://minikube.sigs.k8s.io/docs/start/) installed
- [kubectl](https://kubernetes.io/docs/tasks/tools/) installed
- [Docker](https://docs.docker.com/get-docker/) installed
- Free [OpenWeatherMap API key](https://openweathermap.org/api)

### 1. Start Minikube

```bash
minikube start
```

### 2. Build the Docker image inside Minikube

```bash
# Point your docker CLI to Minikube's Docker daemon
eval $(minikube docker-env)

# Build the image (Minikube can now see it)
docker build -t weather-logger-api:latest .
```

### 3. Edit the Secret with your API key

```bash
# Open k8s/03-secret.yaml and replace REPLACE_WITH_YOUR_API_KEY
# with your actual OpenWeatherMap API key
```

### 4. Apply all manifests

```bash
# Apply everything in order (files are numbered for this reason)
kubectl apply -f k8s/
```

### 5. Access the API

```bash
# Get the URL
minikube service weather-api-service -n weather-logger --url

# Test it
curl http://<minikube-ip>:30080/health
curl -X POST http://<minikube-ip>:30080/weather -H "Content-Type: application/json" -d '{"city": "London"}'
curl http://<minikube-ip>:30080/weather
curl http://<minikube-ip>:30080/docs    # Swagger UI
```

---

## What You'll Learn

| Step | Concept | File(s) | Why It Matters |
|------|---------|---------|----------------|
| 1 | Project Setup | `app/`, `Dockerfile` | The app we're deploying (unchanged from Day 9) |
| 2 | Namespace | `01-namespace.yaml` | Isolate resources, avoid name collisions |
| 3 | ConfigMap & Secret | `02-configmap.yaml`, `03-secret.yaml` | Externalize config, protect API keys |
| 4 | PVC & Deployment | `04-mongo-pvc.yaml`, `05-mongo-deployment.yaml` | Persistent storage + managed Pods |
| 5 | Service (ClusterIP) | `06-mongo-service.yaml` | Stable internal DNS name for Pods |
| 6 | Pattern Repeat | `07-*`, `08-*`, `09-*` | PVC + Deployment + Service = the recipe |
| 7 | envFrom | `10-api-deployment.yaml` | Inject ConfigMap/Secret as env vars |
| 8 | NodePort & Probes | `11-api-service.yaml` | External access + health monitoring |

---

## Step-by-Step Guide

### Step 1: Project Scaffold

The app is a Weather Logger API built with FastAPI (Python), MongoDB, and Redis. It was built in [Day 9 (Docker)](https://github.com/dev48v/docker-from-zero). The code is **identical** — we don't change a single line of Python. Why? Because the app reads configuration from environment variables (`os.getenv()`), and Kubernetes injects those env vars through ConfigMap and Secret instead of Docker Compose's `environment:` block.

**Key insight:** If your app reads config from environment variables, it's already Kubernetes-ready.

### Step 2: Namespace

A Namespace is like a folder for your K8s resources. Instead of dumping everything into `default`, we create `weather-logger` to group our Pods, Services, and Secrets together.

```bash
kubectl apply -f k8s/01-namespace.yaml
kubectl get namespaces    # verify it exists
```

### Step 3: ConfigMap and Secret

**ConfigMap** stores non-sensitive config (database URLs). **Secret** stores sensitive data (API keys). Both are injected into Pods as environment variables.

Key difference:
- ConfigMap: plain text, visible to anyone with cluster access
- Secret: base64-encoded (NOT encrypted!), can be RBAC-restricted

```bash
kubectl apply -f k8s/02-configmap.yaml
kubectl apply -f k8s/03-secret.yaml
kubectl get configmaps,secrets -n weather-logger
```

### Step 4: MongoDB Deployment + PVC

A **PersistentVolumeClaim (PVC)** requests storage that survives Pod restarts. A **Deployment** manages Pods — if one crashes, it creates a replacement automatically.

Docker Compose equivalent:
```yaml
# Docker Compose                    # Kubernetes
volumes:                            # PersistentVolumeClaim
  mongo-data:                       #   storage: 1Gi
mongodb:                            # Deployment
  image: mongo:7                    #   image: mongo:7
  restart: unless-stopped           #   (Deployment handles restarts)
  volumes:                          #   volumeMounts:
    - mongo-data:/data/db           #     - mountPath: /data/db
```

```bash
kubectl apply -f k8s/04-mongo-pvc.yaml
kubectl apply -f k8s/05-mongo-deployment.yaml
kubectl get pods -n weather-logger    # wait for STATUS: Running
```

### Step 5: MongoDB Service

Pods get random IPs that change on restart. A **Service** gives them a stable DNS name. Our ConfigMap uses `mongodb-service` in the connection string — this Service makes that name resolve to the MongoDB Pod.

```bash
kubectl apply -f k8s/06-mongo-service.yaml
kubectl get services -n weather-logger
```

### Step 6: Redis (PVC + Deployment + Service)

Same pattern as MongoDB. Once you know the recipe, every stateful service follows it:
1. **PVC** — request storage
2. **Deployment** — run the Pod
3. **Service** — make it discoverable

```bash
kubectl apply -f k8s/07-redis-pvc.yaml
kubectl apply -f k8s/08-redis-deployment.yaml
kubectl apply -f k8s/09-redis-service.yaml
```

### Step 7: FastAPI Deployment

The API Deployment introduces two key concepts:
- **`envFrom`** — bulk-inject all ConfigMap/Secret keys as env vars (cleaner than listing each one)
- **`replicas: 2`** — run 2 copies of the API for reliability (stateless services can scale horizontally)

```bash
# Build the image first (inside Minikube's Docker)
eval $(minikube docker-env)
docker build -t weather-logger-api:latest .

kubectl apply -f k8s/10-api-deployment.yaml
kubectl get pods -n weather-logger -l app=weather-api    # should see 2 Pods
```

### Step 8: FastAPI Service + Health Probes

A **NodePort Service** exposes the API outside the cluster (on port 30080). **Liveness and readiness probes** tell K8s how to monitor Pod health:

| Probe | Question | On Failure |
|-------|----------|------------|
| Liveness | "Is the process alive?" | Restart the container |
| Readiness | "Is it ready for traffic?" | Stop sending traffic (don't restart) |

```bash
kubectl apply -f k8s/11-api-service.yaml
minikube service weather-api-service -n weather-logger --url
```

---

## Docker Compose vs Kubernetes

| Concept | Docker Compose | Kubernetes |
|---------|---------------|------------|
| Run containers | `services:` | Deployment |
| Restart on crash | `restart: unless-stopped` | Deployment (automatic) |
| Persistent storage | `volumes:` | PersistentVolumeClaim |
| Internal networking | Service names (automatic) | Service (ClusterIP) + labels |
| External access | `ports: "8000:8000"` | Service (NodePort/LoadBalancer) |
| Environment variables | `environment:` | ConfigMap + Secret + envFrom |
| Health checks | `healthcheck:` | livenessProbe + readinessProbe |
| Multi-container | `docker-compose.yml` | Multiple YAML files in `k8s/` |
| Scale replicas | `docker compose up --scale api=2` | `replicas: 2` in Deployment |
| Cleanup | `docker compose down` | `kubectl delete namespace weather-logger` |

---

## kubectl Cheat Sheet

```bash
# --- Cluster Info ---
kubectl cluster-info                          # cluster endpoint
minikube status                               # Minikube health

# --- Namespace Operations ---
kubectl get namespaces                        # list all namespaces
kubectl get all -n weather-logger             # everything in our namespace

# --- Pod Operations ---
kubectl get pods -n weather-logger            # list Pods
kubectl describe pod <pod-name> -n weather-logger   # detailed Pod info
kubectl logs <pod-name> -n weather-logger     # Pod logs
kubectl logs -n weather-logger -l app=weather-api   # logs by label

# --- Deployment Operations ---
kubectl get deployments -n weather-logger     # list Deployments
kubectl scale deployment weather-api -n weather-logger --replicas=3   # scale up
kubectl rollout status deployment weather-api -n weather-logger       # rollout status

# --- Service Operations ---
kubectl get services -n weather-logger        # list Services
minikube service weather-api-service -n weather-logger --url   # get URL

# --- Config Operations ---
kubectl get configmaps,secrets -n weather-logger    # list config
kubectl describe configmap weather-config -n weather-logger   # view ConfigMap

# --- Debug ---
kubectl exec -it <pod-name> -n weather-logger -- /bin/bash   # shell into Pod
kubectl get events -n weather-logger --sort-by='.lastTimestamp'   # recent events

# --- Cleanup ---
kubectl delete namespace weather-logger       # delete EVERYTHING in namespace
minikube stop                                 # stop Minikube
minikube delete                               # delete Minikube VM
```

---

## Project Structure

```
kubernetes-from-zero/
├── app/                          # Python application (unchanged from Day 9)
│   ├── __init__.py
│   ├── main.py                   # FastAPI entry point + /health endpoint
│   ├── database.py               # MongoDB async connection (motor)
│   ├── redis_client.py           # Redis cache layer (5-min TTL)
│   ├── schemas.py                # Pydantic data models
│   ├── weather_client.py         # OpenWeatherMap API client
│   └── routers/
│       ├── __init__.py
│       └── weather.py            # CRUD endpoints
├── k8s/                          # Kubernetes manifests (numbered for apply order)
│   ├── 01-namespace.yaml         # Namespace — resource isolation
│   ├── 02-configmap.yaml         # ConfigMap — DB/cache URLs
│   ├── 03-secret.yaml            # Secret — API key
│   ├── 04-mongo-pvc.yaml         # MongoDB PVC — persistent storage
│   ├── 05-mongo-deployment.yaml  # MongoDB Deployment — managed Pod
│   ├── 06-mongo-service.yaml     # MongoDB Service — internal DNS
│   ├── 07-redis-pvc.yaml         # Redis PVC — persistent storage
│   ├── 08-redis-deployment.yaml  # Redis Deployment — managed Pod
│   ├── 09-redis-service.yaml     # Redis Service — internal DNS
│   ├── 10-api-deployment.yaml    # API Deployment — 2 replicas + envFrom + probes
│   └── 11-api-service.yaml       # API Service — NodePort for external access
├── Dockerfile                    # Container image blueprint
├── .dockerignore                 # Exclude files from Docker build
├── requirements.txt              # Python dependencies
├── .env.example                  # Environment variable template
└── README.md                     # You are here
```

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/weather` | Log current weather for a city |
| GET | `/weather` | List all logged entries |
| GET | `/weather/stats` | Temperature statistics per city |
| GET | `/weather/{city}` | Logs for a specific city |
| DELETE | `/weather/{log_id}` | Delete a log entry |
| GET | `/health` | Health check (used by K8s probes) |
| GET | `/docs` | Swagger UI (interactive API docs) |

---

## Part of the TechFromZero Series

A new technology every day, built from scratch for beginners.

| Day | Tech | Project |
|-----|------|---------|
| [1](https://github.com/dev48v/springboot-from-zero) | Spring Boot | Product CRUD REST API |
| [2](https://github.com/dev48v/nodejs-from-zero) | Node.js + Express | Product CRUD REST API |
| [3](https://github.com/dev48v/react-from-zero) | React | Country Explorer |
| [4](https://github.com/dev48v/cypress-from-zero) | Cypress | E2E Tests for React App |
| [5](https://github.com/dev48v/nextjs-from-zero) | Next.js | Blog with SSR/SSG/ISR |
| [6](https://github.com/dev48v/mongodb-from-zero) | MongoDB | Pokemon Pokedex |
| [7](https://github.com/dev48v/fastapi-from-zero) | FastAPI + MySQL | Weather Logger |
| [8](https://github.com/dev48v/django-from-zero) | Django | News Aggregator |
| [9](https://github.com/dev48v/docker-from-zero) | Docker | Containerize FastAPI + MongoDB + Redis |
| **10** | **Kubernetes** | **Deploy to K8s (you are here)** |

See all days: [dev48v.infy.uk/techfromzero.php](https://dev48v.infy.uk/techfromzero.php)
