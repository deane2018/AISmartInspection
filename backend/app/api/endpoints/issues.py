from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_request_meta, operator_user
from app.db.base import utcnow
from app.db.session import get_db
from app.models.entities import InspectionIssue, IssueStatus, RuleSeverity, User
from app.schemas.common import Page
from app.schemas.inspection import IssueOut, IssueUpdate
from app.services.audit import add_audit_log

router = APIRouter(prefix="/issues", tags=["风险问题"])


@router.get("", response_model=Page[IssueOut])
async def list_issues(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: IssueStatus | None = None,
    severity: RuleSeverity | None = None,
    keyword: str | None = None,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Page[IssueOut]:
    conditions = []
    if status:
        conditions.append(InspectionIssue.status == status)
    if severity:
        conditions.append(InspectionIssue.severity == severity)
    if keyword:
        conditions.append(InspectionIssue.title.like(f"%{keyword.strip()}%"))
    total = await session.scalar(
        select(func.count(InspectionIssue.id)).where(*conditions)
    )
    issues = (
        await session.scalars(
            select(InspectionIssue)
            .where(*conditions)
            .order_by(InspectionIssue.last_seen_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[IssueOut.model_validate(item) for item in issues],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


@router.get("/{issue_id}", response_model=IssueOut)
async def get_issue(
    issue_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionIssue:
    issue = await session.get(InspectionIssue, issue_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="风险问题不存在")
    return issue


@router.patch("/{issue_id}", response_model=IssueOut)
async def update_issue(
    issue_id: int,
    payload: IssueUpdate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionIssue:
    issue = await session.get(InspectionIssue, issue_id)
    if issue is None:
        raise HTTPException(status_code=404, detail="风险问题不存在")
    if payload.status == IssueStatus.RESOLVED and not payload.resolution:
        raise HTTPException(status_code=422, detail="关闭问题时必须填写处理说明")
    issue.status = payload.status
    if payload.status == IssueStatus.ACKNOWLEDGED:
        issue.assigned_to_id = current_user.id
    if payload.status == IssueStatus.RESOLVED:
        issue.resolution = payload.resolution
        issue.resolved_at = utcnow()
    elif payload.status in {IssueStatus.OPEN, IssueStatus.ACKNOWLEDGED}:
        issue.resolved_at = None
        issue.resolution = None
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "inspection_issue",
        issue.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"status": payload.status.value, "resolution": payload.resolution},
    )
    await session.commit()
    await session.refresh(issue)
    return issue

