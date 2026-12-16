from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from sqlmodel import col, select
from app.models import Task, Project
from app.database import SessionDep
from app.annotates import ProjectIdPath, TaskIdPath

from app.schemas import TaskCreate, TaskPriority, TaskPublic, TaskStatus, TaskUpdate
from app.dependencies import PaginationDep, ProjectDep, TaskDep

router = APIRouter(
    prefix="/tasks",
    tags=["Tasks"],
    responses={404: {"description": "Task not found"}},
)


@router.get("", response_model=list[TaskPublic])
async def get_tasks(
    session: SessionDep,
    pagination: PaginationDep,
    # Los valores de consulta opcionales se inicializan en None
    project_id: Annotated[
        int | None,
        Query(
            gt=0,
            title="Project ID",
            description="Unique positive integer identifier of the project",
        ),
    ] = None,
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    search: Annotated[
        str | None,
        Query(max_length=50, description="Case-insensitive search by task title"),
    ] = None,
    # Parámetros de paginación robustos
    assignee: Annotated[
        str | None,
        Query(
            min_length=3,
            max_length=30,
            description="Filter tasks assigned to a specific username",
        ),
    ] = None,
) -> list[dict]:
    """Retrieve all tasks"""
    stmt = select(Task)

    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    if status:
        # stmt = [t for t in stmt if t["status"] == status]
        stmt = stmt.where(Task.status == status)
    if priority:
        stmt = stmt.where(Task.priority == priority)
    if assignee:
        stmt = stmt.where(col(Task.asignees).in_(assignee))
    if search:
        # search_lower = search.lower()
        # stmt = [t for t in stmt if search_lower in t["title"]]
        stmt = stmt.where(col(Task.title).ilike(f"%{search}%"))

    # return stmt[pagination.skip : pagination.skip + pagination.limit]
    stmt = stmt.offset(pagination.skip).limit(pagination.limit)
    return list(session.exec(stmt).all())


# 1. Ruta estática (¡siempre antes que /tasks/{task_id}!)
@router.get("/start-nodes", response_model=list[TaskPublic])
async def get_start_node_tasks() -> list[dict]:
    """Retrieve all initial tasks (start nodes) that have no prior dependencies."""
    # return [task for task in TASKS if task["is_start_node"]]


# 2. Ruta dinámica: Obtener una tarea por su ID o devolver 404 Not Found
@router.get("/{task_id}", response_model=TaskPublic)
async def get_task_by_id(task: TaskDep) -> dict:
    """Retrieve a single task by its unique ID. Raises 404 if not found."""
    return task


@router.get("/{task_id}/dependencies", response_model=list[TaskPublic])
async def get_tasks_dependencies(task: TaskDep) -> list[dict]:
    """Retrieve the dependencies of the task with the same id."""
    if task["is_start_node"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start node tasks do not have prior dependencies",
        )

    dependency_ids = task["depends_on"]
    return [t for t in TASKS if t["id"] in dependency_ids]


@router.get("/{task_id}/readiness")
async def get_tasks_readiness(task: TaskDep) -> dict:
    """Return if the task is ready to start (All tasks that depends are completed)"""
    can_start = True
    blocking_task_ids = []

    if not task["is_start_node"]:
        dependencies_id = task["depends_on"]
        for task_dep in TASKS:
            if task_dep["id"] in dependencies_id and task_dep["status"] != "completed":
                can_start = False
                blocking_task_ids.append(task_dep["id"])

    return {
        "task_id": task["id"],
        "title": task["title"],
        "can_start": can_start,
        "blocking_task_ids": blocking_task_ids,
    }


@router.post("", response_model=TaskPublic, status_code=status.HTTP_201_CREATED)
def create_task(task_in: TaskCreate, session: SessionDep) -> Task:
    """Persist a new task after verifying project and dependency existence in DB."""
    # 1. Verificar que el proyecto padre existe en la tabla projects
    if session.get(Project, task_in.project_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project with id {task_in.project_id} not found",
        )

    # 2. Verificar en una única consulta IN que todas las tareas de depends_on existen
    if task_in.depends_on:
        stmt = select(Task.id).where(col(Task.id).in_(task_in.depends_on))
        existing_ids = set(session.exec(stmt).all())
        missing_ids = [
            dep_id for dep_id in task_in.depends_on if dep_id not in existing_ids
        ]
        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dependency task IDs not found: {missing_ids}",
            )

    # 3. Convertir DTO a modelo de tabla y confirmar la transacción
    db_task = Task.model_validate(task_in)
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task



@router.patch(
    "/{task_id}",
    response_model=TaskPublic,
)
async def update_task(task: TaskDep, task_in: TaskUpdate, session: SessionDep) -> dict:
    """Partially update an existing task using exclude_unset=True."""
    update_data = task_in.model_dump(exclude_unset=True)
     # Validar que los nuevos IDs de dependencias existen si el cliente modificó depends_on
    if "depends_on" in update_data and update_data["depends_on"]:
        stmt = select(Task.id).where(col(Task.id).in_(update_data["depends_on"]))
        existing_ids = set(session.exec(stmt).all())
        missing_ids = [d for d in update_data["depends_on"] if d not in existing_ids]
        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dependency task IDs not found: {missing_ids}",
            )
    task.sqlmodel_update(update_data)
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


# --- 3. DELETE: Eliminar una tarea (DELETE /tasks/{task_id} -> 204 No Content) ---
@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task: TaskDep, session: SessionDep) -> None:
    """Delete a task if no sibling task in the same project depends on it."""
    siblings = session.exec(select(Task).where(Task.project_id == task.project_id)).all()
    dependent_ids = [t.id for t in siblings if task.id in t.depends_on]

    if dependent_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete task {task.id} because tasks {dependent_ids} depend on it",
        )

    session.delete(task)
    session.commit()
    return None
