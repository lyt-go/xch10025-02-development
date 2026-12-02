"""佐证册、发表凭据与引用请求接口。

路由统一挂在 /api/evidence 下，与通用资源路由并列；
所有业务判断都在 services/evidence.py 中完成，路由层只做参数与错误转换。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.evidence import (
    CITE_REGISTERED,
    CITE_WAITING,
    EvidenceError,
    evidence_service,
)

router = APIRouter(prefix="/api/evidence", tags=["佐证册与发表凭据"])


class GrantPayload(BaseModel):
    research_id: int
    photo_id: int
    granted_by: str = "摄影组"
    authorization: str = ""
    entry_kind: str = "原报"


class VerifyPayload(BaseModel):
    editor: str = "成果编辑"


class PublishPayload(BaseModel):
    editor: str = "成果编辑"
    # retain_pending：有未核对补片则保留原申请；publish_verified：只用已核对原片立即发表
    mode: str = "retain_pending"


class ContinuePublishPayload(BaseModel):
    editor: str = "成果编辑"
    use_photo_ids: list[int] | None = None


class CitationPayload(BaseModel):
    requester: str = "引用人"
    reason: str = ""


class RearchivePayload(BaseModel):
    new_code: str
    operator: str = "摄影组"


def _run(action):
    try:
        return action()
    except EvidenceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/grants")
def open_grant(payload: GrantPayload) -> dict[str, Any]:
    return _run(lambda: evidence_service.open_grant(
        payload.research_id,
        payload.photo_id,
        granted_by=payload.granted_by,
        authorization=payload.authorization,
        entry_kind=payload.entry_kind,
    ))


@router.get("/research/{research_id}/booklet")
def get_booklet(research_id: int) -> dict[str, Any]:
    return _run(lambda: evidence_service.booklet(research_id))


@router.post("/research/{research_id}/booklet/{photo_id}/verify")
def verify_booklet_entry(research_id: int, photo_id: int, payload: VerifyPayload) -> dict[str, Any]:
    return _run(lambda: evidence_service.verify_grant(
        research_id, photo_id, editor=payload.editor,
    ))


@router.post("/research/{research_id}/publication")
def submit_publication(research_id: int, payload: PublishPayload) -> dict[str, Any]:
    return _run(lambda: evidence_service.submit_publication(
        research_id, editor=payload.editor, mode=payload.mode,
    ))


@router.post("/research/{research_id}/publication/continue")
def continue_publication(research_id: int, payload: ContinuePublishPayload) -> dict[str, Any]:
    return _run(lambda: evidence_service.continue_publication(
        research_id,
        editor=payload.editor,
        use_photo_ids=payload.use_photo_ids,
    ))


@router.get("/research/{research_id}/publication")
def list_publication_requests(research_id: int) -> dict[str, Any]:
    requests = evidence_service.list_publication_requests(research_id)
    credential = evidence_service.booklet(research_id)["credential"]
    return {
        "research_id": research_id,
        "requests": requests,
        # 待核期间绝不返回有效凭据
        "valid_credential": credential,
    }


@router.get("/publication/{request_id}")
def get_publication_request(request_id: int) -> dict[str, Any]:
    request_row = evidence_service.get_publication_request(request_id)
    if request_row is None:
        raise HTTPException(status_code=404, detail=f"发表请求 {request_id} 不存在")
    return request_row


@router.post("/research/{research_id}/citation")
def submit_citation(research_id: int, payload: CitationPayload) -> dict[str, Any]:
    result = _run(lambda: evidence_service.submit_citation(
        research_id, requester=payload.requester, reason=payload.reason,
    ))
    result["registerable"] = result.get("status") == CITE_REGISTERED
    result["waiting"] = result.get("status") == CITE_WAITING
    return result


@router.post("/citation/{citation_id}/continue")
def continue_citation(citation_id: int) -> dict[str, Any]:
    result = _run(lambda: evidence_service.continue_citation(citation_id))
    result["registerable"] = result.get("status") == CITE_REGISTERED
    return result


@router.get("/citation")
def list_citations(research_id: int | None = None) -> dict[str, Any]:
    items = evidence_service.list_citations(research_id)
    return {"items": items, "total": len(items)}


@router.get("/citation/{citation_id}")
def get_citation(citation_id: int) -> dict[str, Any]:
    citation = evidence_service.get_citation(citation_id)
    if citation is None:
        raise HTTPException(status_code=404, detail=f"引用请求 {citation_id} 不存在")
    return citation


@router.post("/photos/{photo_id}/rearchive")
def rearchive_photo(photo_id: int, payload: RearchivePayload) -> dict[str, Any]:
    return _run(lambda: evidence_service.rearchive_photo(
        photo_id, new_code=payload.new_code, operator=payload.operator,
    ))
