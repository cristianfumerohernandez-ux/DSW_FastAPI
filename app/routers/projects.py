from datetime import datetime, timezone

from sqlmodel import select
from app.database import SessionDep
from app.dependencies import ProjectDep

from fastapi import APIRouter, HTTPException, Path, Query, status
from app.models import Project
from app.schemas import ProjectPublic, ProjectBase



router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
    responses={404: {"description": "Project not found"}},
)


@router.get(
    response_model=list[ProjectPublic],
    status_code=status.HTTP_201_CREATED,
)
async def get_projects(session: SessionDep) -> list[dict]:
    """  Return all the projects  """
    stmt = select(Project)
    return list (session.exec(stmt).all())

@router.get(
    "/{project_id}",
    response_model=ProjectPublic,
)
async def get_project_by_id(project: ProjectDep):
    """ Return the project by id"""
    return project 

@router.post(
    response_model=ProjectPublic,
    status_code=status.HTTP_201_CREATED,
)
def create_project(project_in: ProjectPublic, session: SessionDep) -> Project:
    """Create a new project verifying code uniqueness in the database."""
    existing = session.exec(
        select(Project).where(Project.code == project_in.code)
    ).first()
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
