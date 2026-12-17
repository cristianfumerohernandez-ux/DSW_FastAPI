from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.database import SessionDep
from app.dependencies import ProjectDep
from app.models import Project, Task
from app.schemas import ProjectPublic, TaskPublic

router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
    responses={404: {"description": "Project not found"}},
)


@router.get(
    "",
    response_model=list[ProjectPublic],
)
async def get_projects(session: SessionDep) -> list[Project]:
    """Return all the projects"""
    stmt = select(Project)
    return list(session.exec(stmt).all())


@router.get(
    "/{project_id}",
    response_model=ProjectPublic,
)
async def get_project_by_id(project: ProjectDep):
    """Return the project by id"""
    return project


@router.post(
    "",
    response_model=ProjectPublic,
    status_code=status.HTTP_201_CREATED,
)
# Cuidado con los project public que algunos es project create
def create_project(project_in: ProjectPublic, session: SessionDep) -> Project:
    """Create a new project verifying code uniqueness in the database."""
    existing = session.exec(
        select(Project).where(Project.code == project_in.code)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Project with code '{project_in.code}' already exists",
        )

    db_project = Project.model_validate(project_in)
    session.add(db_project)
    session.commit()
    session.refresh(db_project)
    return db_project


@router.get("/{project_id}/tasks", response_model=list[TaskPublic])
async def get_tasks_by_project(project: ProjectDep, session: SessionDep) -> list[Task]:
    """List all tasks belonging to a specific project ID."""
    return list((session.exec(select(Task).where(Task.project_id == project.id))).all())
