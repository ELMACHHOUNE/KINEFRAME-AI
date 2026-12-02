from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from app.dependencies import PaginationParams, get_current_user, get_owned_project
from app.repositories.content import AuditRepository
from app.schemas.auth import MessageOut
from app.schemas.project import (
    DashboardSummary,
    ProjectCreate,
    ProjectList,
    ProjectOut,
    ProjectUpdate,
)
from app.services.projects import ProjectService

router = APIRouter(tags=["projects"])
service = ProjectService()
audit = AuditRepository()


@router.get("/dashboard/summary", response_model=DashboardSummary)
async def dashboard_summary(user=Depends(get_current_user)):
    return await service.dashboard(user["id"])


@router.get("/projects", response_model=ProjectList)
async def list_projects(
    pagination: PaginationParams = Depends(),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None, max_length=100),
    user=Depends(get_current_user),
):
    items, total = await service.list(
        user["id"],
        skip=pagination.skip,
        limit=pagination.page_size,
        status=status_filter,
        search=search,
    )
    return ProjectList(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size
    )


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreate, user=Depends(get_current_user)):
    project = await service.create(
        user["id"],
        payload.title,
        payload.description,
        payload.settings.model_dump(),
    )
    await audit.log(
        user_id=user["id"], action="project.create", project_id=project["id"]
    )
    if payload.with_demo_content:
        from app.services.demo import DemoService

        return await DemoService().populate(project["id"], user["id"])
    return project


@router.get("/projects/{project_id}", response_model=ProjectOut)
async def get_project(project=Depends(get_owned_project)):
    return await service.decorate(project)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user=Depends(get_current_user),
):
    data = payload.model_dump(exclude_unset=True)
    if data.get("settings") is not None:
        data["settings"] = payload.settings.model_dump()
    project = await service.update(project_id, user["id"], data)
    return project


@router.delete("/projects/{project_id}", response_model=MessageOut)
async def delete_project(project=Depends(get_owned_project), user=Depends(get_current_user)):
    await service.delete(project["id"], user["id"])
    await audit.log(user_id=user["id"], action="project.delete", project_id=project["id"])
    return MessageOut(message="Project and project-scoped media deleted")


@router.post(
    "/projects/{project_id}/duplicate",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
)
async def duplicate_project(project=Depends(get_owned_project), user=Depends(get_current_user)):
    duplicated = await service.duplicate(project["id"], user["id"])
    await audit.log(user_id=user["id"], action="project.duplicate", project_id=project["id"])
    return duplicated
