# DevOps Tasks API

A small FastAPI REST service (tasks CRUD) used to practice DevOps end to end: CI/CD, observability, security scans, Docker and Kubernetes.

![CI](https://github.com/MedAliMrad/devops-tasks-api/actions/workflows/ci.yml/badge.svg)

## Architecture

```
Client -> FastAPI (:8000) --/metrics--> Prometheus (:9090) -> Grafana (:3001)
                |
                +--OTLP traces--> Jaeger (:16686)
GitHub Actions: test -> SAST (Semgrep) -> image scan (Trivy) -> publish (Docker Hub) -> deploy to kind -> DAST (ZAP)
```

## CI/CD, Runtime & Observability Architecture

```mermaid
flowchart TB
    %% CI/CD Pipeline
    subgraph CICD["CI/CD & DevSecOps Pipeline (GitHub Actions)"]
        direction LR
        T[Tests] --> SAST["SAST<br/>Semgrep"]
        SAST --> BLD["Docker<br/>Build"]
        BLD --> IMG["Image Scan<br/>Trivy"]
        IMG --> PUB["Publish<br/>Docker Hub"]
        PUB --> DEP["Deploy to<br/>kind"]
        DEP --> DAST["DAST<br/>OWASP ZAP"]
    end

    %% Runtime Stack
    subgraph RUNTIME["Runtime Environment (kind / Kubernetes)"]
        direction LR
        USER([Client / Users]) --> API["FastAPI Service<br/>(:8000)"]
    end

    %% Observability Stack
    subgraph OBS["Observability Stack"]
        direction TB
        PROM["Prometheus<br/>(:9090)"]
        GRAF["Grafana<br/>(:3001)"]
        JAEG["Jaeger<br/>(OTLP :4317 / :4318<br/>UI :16686)"]
    end

    %% Cross-layer Connections
    DEP -. "deploys container" .-> API
    DAST -. "HTTP scan" .-> API
    PROM -- "GET /metrics (pull)" --> API
    GRAF -- "PromQL queries (pull)" --> PROM
    API -- "OTLP traces (push)" --> JAEG
```


## API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/metrics` | Prometheus metrics |
| GET | `/tasks` | List tasks |
| POST | `/tasks` | Create a task (`{"title": "..."}`) |
| GET | `/tasks/{id}` | Get a task |
| PUT | `/tasks/{id}` | Update `title` and/or `done` |
| DELETE | `/tasks/{id}` | Delete a task |

Interactive docs: `http://localhost:8000/docs`

```bash
curl -X POST localhost:8000/tasks -H 'Content-Type: application/json' -d '{"title":"learn k8s"}'
curl localhost:8000/tasks
curl -X PUT localhost:8000/tasks/1 -H 'Content-Type: application/json' -d '{"done":true}'
curl -X DELETE localhost:8000/tasks/1
curl localhost:8000/metrics | grep http_requests_total
```

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements-dev.txt
uvicorn main:app --port 8000
pytest -v
```

## Docker

```bash
docker build -t devops-tasks-api .
docker run --rm -p 8000:8000 devops-tasks-api
# published image
docker run --rm -p 8000:8000 mohamedalimrad/devops-tasks-api:latest
```

Full stack (API, Prometheus, Grafana, Jaeger):

```bash
docker compose up -d --build
```

| Service | URL | Notes |
|---|---|---|
| API | http://localhost:8000 | |
| Prometheus | http://localhost:9090 | target `tasks-api` |
| Grafana | http://localhost:3001 | `admin` / `admin`, dashboard "Tasks API" |
| Jaeger | http://localhost:16686 | service `tasks-api` |

## Observability

- **Metrics**: `http_requests_total` and `http_request_duration_seconds` (labels: method, route, status).
- **Logs**: one JSON line per request and per error, including `trace_id`.
- **Tracing**: OpenTelemetry (FastAPI instrumentation + a manual `store-task` span), exported to Jaeger when `OTEL_EXPORTER_OTLP_ENDPOINT` is set.

## Security

- **SAST**: Semgrep (`p/python`, `p/owasp-top-ten`) in CI.
- **Image scan**: Trivy, the build fails on CRITICAL.
- **DAST**: OWASP ZAP API scan against the service deployed on kind in CI.
- Container runs as non-root; Kubernetes manifests drop all capabilities and use a read-only root filesystem.
- GitHub Actions are pinned to commit SHAs.

## CI/CD

`.github/workflows/ci.yml`: `test` -> `sast` -> `container-scan` -> `publish` (Docker Hub, tags `latest` and commit SHA) -> `deploy-dast` (kind cluster, ZAP scan). `publish` and `deploy-dast` run only on `main`.
Required secrets: `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`.

## Kubernetes (kind)

```bash
kind create cluster --name tasks-api
kubectl apply -f k8s/
kubectl rollout status deployment/tasks-api
kubectl port-forward svc/tasks-api 8085:80
curl localhost:8085/health
kind delete cluster --name tasks-api
```

2 replicas, readiness/liveness probes on `/health`, resource requests and limits.

## Limitations

Tasks are stored in memory, so each replica has its own data and data is lost on restart. A database would fix this.
