import json
import logging
import os
import time

from fastapi import FastAPI, HTTPException, Request, Response
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field


# ---- Structured JSON logs ----
class JsonFormatter(logging.Formatter):
    def format(self, record):
        data = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger = logging.getLogger("tasks-api")
logger.setLevel(logging.INFO)
logger.addHandler(handler)
logger.propagate = False

# ---- Metrics ----
REQUESTS = Counter("http_requests_total", "Total HTTP requests", ["method", "route", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Request latency (s)", ["method", "route"])

app = FastAPI(title="DevOps Tasks API")

tasks: dict[int, dict] = {}
next_id = 1


@app.middleware("http")
async def observe(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("unhandled error", extra={"fields": {"path": request.url.path}})
        response = Response("Internal Server Error", status_code=500)
    duration = time.perf_counter() - start
    route = request.scope.get("route")
    path = route.path if route else "unmatched"
    REQUESTS.labels(request.method, path, response.status_code).inc()
    LATENCY.labels(request.method, path).observe(duration)
    ctx = trace.get_current_span().get_span_context()
    logger.info("request", extra={"fields": {
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": round(duration * 1000, 2),
        "trace_id": format(ctx.trace_id, "032x") if ctx.is_valid else None,
    }})
    return response

# ---- Tracing (enabled when OTEL_EXPORTER_OTLP_ENDPOINT is set) ----
OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
if OTLP_ENDPOINT:
    provider = TracerProvider(resource=Resource.create({"service.name": "tasks-api"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{OTLP_ENDPOINT}/v1/traces")))
    trace.set_tracer_provider(provider)
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,metrics")
class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    done: bool | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/tasks")
def list_tasks():
    return list(tasks.values())


@app.post("/tasks", status_code=201)
def create_task(body: TaskIn):
    global next_id
    with trace.get_tracer("tasks-api").start_as_current_span("store-task"):
        task = {"id": next_id, "title": body.title.strip(), "done": False}
        tasks[next_id] = task
        next_id += 1
    logger.info("task created", extra={"fields": {"task_id": task["id"]}})
    return task


@app.get("/tasks/{task_id}")
def get_task(task_id: int):
    if task_id not in tasks:
        raise HTTPException(404, "not found")
    return tasks[task_id]


@app.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate):
    if task_id not in tasks:
        raise HTTPException(404, "not found")
    tasks[task_id].update(body.model_dump(exclude_none=True))
    return tasks[task_id]


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: int):
    if tasks.pop(task_id, None) is None:
        raise HTTPException(404, "not found")