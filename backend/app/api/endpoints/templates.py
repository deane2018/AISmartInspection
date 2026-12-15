from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_request_meta, operator_user
from app.db.session import get_db
from app.models.entities import InspectionRule, InspectionTemplate, User
from app.schemas.common import Message, Page
from app.schemas.inspection import (
    RuleCreate,
    RuleOut,
    RuleUpdate,
    TemplateCreate,
    TemplateOut,
    TemplateUpdate,
)
from app.services.audit import add_audit_log

router = APIRouter(prefix="/templates", tags=["巡检模板"])


@router.get("", response_model=Page[TemplateOut])
async def list_templates(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    keyword: str | None = None,
    enabled: bool | None = None,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> Page[TemplateOut]:
    conditions = []
    if keyword:
        pattern = f"%{keyword.strip()}%"
        conditions.append(
            InspectionTemplate.name.like(pattern) | InspectionTemplate.code.like(pattern)
        )
    if enabled is not None:
        conditions.append(InspectionTemplate.enabled == enabled)
    total = await session.scalar(
        select(func.count(InspectionTemplate.id)).where(*conditions)
    )
    templates = (
        await session.scalars(
            select(InspectionTemplate)
            .options(selectinload(InspectionTemplate.rules))
            .where(*conditions)
            .order_by(InspectionTemplate.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return Page(
        items=[TemplateOut.model_validate(item) for item in templates],
        total=total or 0,
        page=page,
        page_size=page_size,
    )


async def _get_template(session: AsyncSession, template_id: int) -> InspectionTemplate:
    template = await session.scalar(
        select(InspectionTemplate)
        .options(selectinload(InspectionTemplate.rules))
        .where(InspectionTemplate.id == template_id)
    )
    if template is None:
        raise HTTPException(status_code=404, detail="巡检模板不存在")
    return template


@router.get("/{template_id}", response_model=TemplateOut)
async def get_template(
    template_id: int,
    _: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionTemplate:
    return await _get_template(session, template_id)


@router.post("", response_model=TemplateOut, status_code=201)
async def create_template(
    payload: TemplateCreate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionTemplate:
    template = InspectionTemplate(
        code=payload.code,
        name=payload.name,
        description=payload.description,
        tags=payload.tags,
        enabled=payload.enabled,
        created_by_id=current_user.id,
        rules=[
            InspectionRule(**rule.model_dump()) for rule in payload.rules
        ],
    )
    session.add(template)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="模板编码已存在") from exc
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "create",
        "inspection_template",
        template.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"code": template.code, "rule_count": len(template.rules)},
    )
    await session.commit()
    return await _get_template(session, template.id)


@router.patch("/{template_id}", response_model=TemplateOut)
async def update_template(
    template_id: int,
    payload: TemplateUpdate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionTemplate:
    template = await _get_template(session, template_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(template, key, value)
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "inspection_template",
        template.id,
        request_id=request_id,
        ip_address=ip_address,
    )
    await session.commit()
    return await _get_template(session, template.id)


@router.post("/{template_id}/rules", response_model=RuleOut, status_code=201)
async def create_rule(
    template_id: int,
    payload: RuleCreate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionRule:
    await _get_template(session, template_id)
    rule_count = await session.scalar(
        select(func.count(InspectionRule.id)).where(
            InspectionRule.template_id == template_id
        )
    )
    if (rule_count or 0) >= 200:
        raise HTTPException(status_code=422, detail="单个模板最多允许 200 条规则")
    rule = InspectionRule(template_id=template_id, **payload.model_dump())
    session.add(rule)
    await session.flush()
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "create",
        "inspection_rule",
        rule.id,
        request_id=request_id,
        ip_address=ip_address,
        detail={"template_id": template_id, "name": rule.name},
    )
    await session.commit()
    await session.refresh(rule)
    return rule


@router.patch("/rules/{rule_id}", response_model=RuleOut)
async def update_rule(
    rule_id: int,
    payload: RuleUpdate,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> InspectionRule:
    rule = await session.get(InspectionRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="巡检规则不存在")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(rule, key, value)
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "update",
        "inspection_rule",
        rule.id,
        request_id=request_id,
        ip_address=ip_address,
    )
    await session.commit()
    await session.refresh(rule)
    return rule


@router.delete("/rules/{rule_id}", response_model=Message)
async def disable_rule(
    rule_id: int,
    request: Request,
    current_user: User = Depends(operator_user),
    session: AsyncSession = Depends(get_db),
) -> Message:
    rule = await session.get(InspectionRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="巡检规则不存在")
    rule.enabled = False
    request_id, ip_address = get_request_meta(request)
    add_audit_log(
        session,
        current_user,
        "disable",
        "inspection_rule",
        rule.id,
        request_id=request_id,
        ip_address=ip_address,
    )
    await session.commit()
    return Message(message="规则已停用")

