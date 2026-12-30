from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="DevOps Tasks API")

tasks: dict[int, dict] = {}
next_id = 1


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    done: bool | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tasks")
def list_tasks():
    return list(tasks.values())


@app.post("/tasks", status_code=201)
def create_task(body: TaskIn):
    global next_id
    task = {"id": next_id, "title": body.title.strip(), "done": False}
    tasks[next_id] = task
    next_id += 1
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