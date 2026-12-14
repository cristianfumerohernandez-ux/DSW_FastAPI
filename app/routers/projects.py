from datetime import datetime, timezone
from app.dependencies import ProjectDep
from app.mock_db import PROJECTS
from fastapi import APIRouter, HTTPException, Path, Query, status
from app.schemas import ProjectPublic, ProjectBase



router = APIRouter(
    prefix="/projects",
    tags=["Projects"],
    responses={404: {"description": "Project not found"}},
)


@router.get(
    "/projects",
    response_model=list[ProjectPublic],
    status_code=status.HTTP_201_CREATED,
)
async def get_projects() -> list[dict]:
    filtered_projects = PROJECTS
    return filtered_projects

@router.get(
    "/projects/{project_id}",
    response_model=ProjectPublic,
)
async def get_project_by_id(project: ProjectDep):
    return project 

@router.post(
    "/projects",
    response_model=ProjectPublic,
    status_code=status.HTTP_201_CREATED,
)
async def create_project(project: ProjectBase) -> ProjectPublic:
    if any(p.get("code") == project.code for p in PROJECTS):
        raise HTTPException(
            status_code=status.HTPP_409_CONFLICT, detail="Project code already exists"
        )
    project_data = project.model_dump(exclude_none=True)
    new_project = ProjectPublic(
        id=max((p["id"] for p in PROJECTS), default=0) + 1,
        # Pero hacerlo así mejor (id = max((p["id"] for p in PROJECTS), default=0) + 1)
        created_at=datetime.now(timezone.utc),
        **project_data,
    )
    PROJECTS.append(new_project.model_dump())
    return new_project
