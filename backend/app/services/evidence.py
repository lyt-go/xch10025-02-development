"""佐证领域服务：原片授权、佐证册核对、发表凭据与引用登记。

业务不变量：
1. 只有「已归档」且对本研究稿开放过引用授权的原片，才会出现在该稿佐证册。
2. 发表凭据只记录编辑已核对、授权仍有效、影像仍已归档的原片；
   未核对的补片不得被悄悄计入。
3. 凭据一旦随发表生成即为不可变快照（片号、授权出处在签发时固化），
   之后原片重新归档更换片号不影响旧凭据与旧引用。
4. 每篇研究成果至多有一份有效（已发表）发表凭据。
5. 升级前没有原片凭据的引用仍可打开，片号与授权出处显示「未登记」。
"""
from __future__ import annotations

from datetime import datetime

from app.store import store

GRANT_MODULE = "photo_grant"
PUBLICATION_MODULE = "publication_request"
CITATION_MODULE = "citation_request"
PHOTO_MODULE = "photo_archive"
RESEARCH_MODULE = "research_output"

# 发表请求状态
PUBLISH_PENDING = "待核"          # 尚有补片未核对，原申请保留
PUBLISH_PUBLISHED = "已发表"      # 已生成有效发表凭据

# 引用请求状态
CITE_WAITING = "等待复核"
CITE_REGISTERED = "已登记"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _next_id(rows: list[dict]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


class EvidenceError(Exception):
    """佐证业务校验失败，消息可直接展示给编辑。"""


class EvidenceService:
    # ───────────────────────── 基础查询 ─────────────────────────

    def get_research(self, research_id: int) -> dict | None:
        return store.find(RESEARCH_MODULE, research_id)

    def get_photo(self, photo_id: int) -> dict | None:
        return store.find(PHOTO_MODULE, photo_id)

    def _require_research(self, research_id: int) -> dict:
        research = self.get_research(research_id)
        if research is None:
            raise EvidenceError(f"研究成果 {research_id} 不存在")
        return research

    def _grants_for(self, research_id: int) -> list[dict]:
        return [
            row for row in store.rows(GRANT_MODULE)
            if int(row.get("research_id", -1)) == research_id
            and not row.get("superseded")
        ]

    def find_grant(self, research_id: int, photo_id: int) -> dict | None:
        return next(
            (row for row in self._grants_for(research_id)
             if int(row.get("photo_id", -1)) == photo_id),
            None,
        )

    def _effective_credential(self, research_id: int) -> dict | None:
        for req in store.rows(PUBLICATION_MODULE):
            if int(req.get("research_id", -1)) == research_id and req.get("credential"):
                return req["credential"]
        return None

    # ───────────────────── 摄影组：开放引用授权 ─────────────────────

    def open_grant(
        self, research_id: int, photo_id: int, *, granted_by: str,
        authorization: str = "", entry_kind: str = "原报",
    ) -> dict:
        """摄影组归档影像后给指定研究稿开放引用；重复开放按幂等处理。"""
        research = self._require_research(research_id)
        photo = self.get_photo(photo_id)
        if photo is None:
            raise EvidenceError(f"影像 {photo_id} 不存在，无法开放引用")
        if photo.get("status") != "已归档":
            raise EvidenceError("原片尚未归档，不能开放引用")
        source = str(authorization or photo.get("授权出处", "")).strip()
        if not source:
            raise EvidenceError("缺少授权出处，不能开放引用")

        existing = self.find_grant(research_id, photo_id)
        if existing is not None:
            if existing.get("superseded"):
                raise EvidenceError("该原片已被新片号替代，不能继续授权")
            return existing

        with store.edit(GRANT_MODULE):
            rows = store.rows(GRANT_MODULE)
            grant = {
                "id": _next_id(rows),
                "photo_id": photo_id,
                "research_id": research_id,
                "片号": str(photo.get("片号", "")),
                "授权出处": source,
                "granted_by": str(granted_by or "摄影组"),
                "granted_at": _now(),
                "verified": False,
                "verified_by": "",
                "verified_at": "",
                "entry_kind": "补片" if entry_kind == "补片" else "原报",
                "superseded": False,
            }
            rows.append(grant)
        research_note = f"（已授权给研究成果#{research_id}）"
        if research_note not in str(photo.get("备注说明", "")):
            with store.edit(PHOTO_MODULE):
                target = self.get_photo(photo_id)
                if target is not None:
                    target["备注说明"] = str(target.get("备注说明", "")) + research_note
        return grant

    # ───────────────────── 佐证册查询 ─────────────────────

    def booklet(self, research_id: int) -> dict:
        """返回该研究稿的佐证册：获准原片、核对状态与授权出处。"""
        research = self._require_research(research_id)
        entries = []
        for grant in sorted(self._grants_for(research_id), key=lambda g: int(g["id"])):
            photo = self.get_photo(int(grant["photo_id"]))
            archived = bool(photo and photo.get("status") == "已归档")
            current_code = str(photo.get("片号", "")) if photo else ""
            entries.append({
                "grant_id": grant["id"],
                "photo_id": grant["photo_id"],
                "片号": grant.get("片号", ""),
                "当前片号": current_code,
                "授权出处": grant.get("授权出处", ""),
                "拍摄对象": str(photo.get("拍摄对象", "")) if photo else "",
                "影像类型": str(photo.get("影像类型", "")) if photo else "",
                "标签信息": str(photo.get("标签信息", "")) if photo else "",
                "entry_kind": grant.get("entry_kind", "原报"),
                "granted_by": grant.get("granted_by", ""),
                "granted_at": grant.get("granted_at", ""),
                "verified": bool(grant.get("verified")),
                "verified_by": grant.get("verified_by", ""),
                "verified_at": grant.get("verified_at", ""),
                "archived": archived,
                "eligible": archived and not grant.get("superseded"),
                "renumbered": bool(current_code and current_code != grant.get("片号", "")),
            })
        credential = self._effective_credential(research_id)
        return {
            "research_id": research_id,
            "research_title": research.get("成果标题", ""),
            "status": research.get("status", ""),
            "entries": entries,
            "verified_count": sum(1 for e in entries if e["verified"]),
            "pending_count": sum(1 for e in entries if not e["verified"]),
            "credential": credential,
        }

    # ───────────────────── 成果编辑：核对原片资格 ─────────────────────

    def verify_grant(self, research_id: int, photo_id: int, *, editor: str) -> dict:
        self._require_research(research_id)
        with store.edit(GRANT_MODULE):
            grant = next(
                (row for row in store.rows(GRANT_MODULE)
                 if int(row.get("research_id", -1)) == research_id
                 and int(row.get("photo_id", -1)) == photo_id
                 and not row.get("superseded")),
                None,
            )
            if grant is None:
                raise EvidenceError("该原片未对本研究稿开放引用，不在佐证册中")
            photo = self.get_photo(photo_id)
            if photo is None or photo.get("status") != "已归档":
                raise EvidenceError("原片未归档或已移除，不能确认资格")
            grant["verified"] = True
            grant["verified_by"] = str(editor or "成果编辑")
            grant["verified_at"] = _now()
            # 核对的是当前片号；若换号则以核对时片号为准
            grant["片号"] = str(photo.get("片号", ""))
            grant["授权出处"] = str(
                grant.get("授权出处") or photo.get("授权出处", "")
            )
            return dict(grant)

    # ───────────────────── 发表请求与凭据 ─────────────────────

    def _eligible_verified_entries(self, research_id: int) -> list[dict]:
        result = []
        for grant in self._grants_for(research_id):
            if not grant.get("verified"):
                continue
            photo = self.get_photo(int(grant["photo_id"]))
            if photo is None or photo.get("status") != "已归档":
                continue
            result.append({
                "grant_id": grant["id"],
                "photo_id": grant["photo_id"],
                "片号": str(photo.get("片号", "")),
                "授权出处": str(grant.get("授权出处") or photo.get("授权出处", "")),
                "拍摄对象": str(photo.get("拍摄对象", "")),
                "verified_by": grant.get("verified_by", ""),
                "verified_at": grant.get("verified_at", ""),
            })
        return result

    def _active_request(self, research_id: int) -> dict | None:
        return next(
            (row for row in store.rows(PUBLICATION_MODULE)
             if int(row.get("research_id", -1)) == research_id
             and row.get("status") == PUBLISH_PENDING),
            None,
        )

    def submit_publication(
        self, research_id: int, *, editor: str,
        mode: str = "retain_pending",
    ) -> dict:
        """标记发表。

        mode=retain_pending：佐证册存在未核对补片时保留原申请（待核），不发凭据；
        mode=publish_verified：仅按已核对原片立即发表，未核对补片不计入。
        """
        research = self._require_research(research_id)
        if self._effective_credential(research_id) is not None:
            raise EvidenceError("该成果已发表并持有发表凭据，不能重复标记发表")
        grants = self._grants_for(research_id)
        if not grants:
            raise EvidenceError("佐证册为空：没有已归档且获准用于本稿的原片，不能发表")
        unverified = [g for g in grants if not g.get("verified")]
        verified_entries = self._eligible_verified_entries(research_id)

        retain = mode != "publish_verified" and bool(unverified)
        pending_codes = [str(g.get("片号", "")) for g in unverified]

        with store.edit(PUBLICATION_MODULE):
            rows = store.rows(PUBLICATION_MODULE)
            active = self._active_request(research_id)
            if active is None:
                request_row = {
                    "id": _next_id(rows),
                    "research_id": research_id,
                    "requested_by": str(editor or "成果编辑"),
                    "created_at": _now(),
                    "status": PUBLISH_PENDING,
                    "mode": mode,
                    "pending_photo_ids": [int(g["photo_id"]) for g in unverified],
                    "pending_片号": pending_codes,
                    "credential": None,
                    "resolved_at": "",
                    "result_message": "",
                }
                rows.append(request_row)
            else:
                request_row = active
                request_row["mode"] = mode
                request_row["pending_photo_ids"] = [int(g["photo_id"]) for g in unverified]
                request_row["pending_片号"] = pending_codes

            if retain:
                request_row["status"] = PUBLISH_PENDING
                request_row["result_message"] = (
                    "原发表申请已保留：补片"
                    + "、".join(pending_codes)
                    + "尚未核对，未计入发表凭据；核对后可继续原请求"
                )
                return dict(request_row)

            if not verified_entries:
                request_row["status"] = PUBLISH_PENDING
                request_row["result_message"] = (
                    "尚无已核对的获准原片，不能生成发表凭据；请先在佐证册核对原片"
                )
                return dict(request_row)

            credential = self._issue_credential(request_row, research, verified_entries)
            request_row["credential"] = credential
            request_row["status"] = PUBLISH_PUBLISHED
            request_row["resolved_at"] = _now()
            request_row["result_message"] = (
                f"发表完成，凭据只含已核对原片 {len(verified_entries)} 张"
            )
            snapshot = dict(request_row)

        self._mark_research_published(research_id)
        return snapshot

    def _issue_credential(
        self, request_row: dict, research: dict, entries: list[dict],
    ) -> dict:
        credential_id = f"PUB-{research['id']:04d}-{request_row['id']:04d}"
        return {
            "credential_id": credential_id,
            "publication_id": request_row["id"],
            "research_id": research["id"],
            "research_title": research.get("成果标题", ""),
            "issued_at": _now(),
            "issued_by": request_row.get("requested_by", ""),
            "used_photos": [dict(e) for e in entries],
        }

    def _mark_research_published(self, research_id: int) -> None:
        with store.edit(RESEARCH_MODULE):
            research = self.get_research(research_id)
            if research is not None:
                research["status"] = "已发表"
                research["pending"] = False
                research["abnormal"] = False

    def continue_publication(
        self, research_id: int, *, editor: str,
        use_photo_ids: list[int] | None = None,
    ) -> dict:
        """待核申请的原片核对完成后，继续原发表请求并签发凭据。"""
        self._require_research(research_id)
        if self._effective_credential(research_id) is not None:
            raise EvidenceError("该成果已发表：后续核对不能改变本次实际用片")
        with store.edit(PUBLICATION_MODULE):
            request_row = self._active_request(research_id)
            if request_row is None:
                raise EvidenceError("没有待核的原发表申请可继续")
            verified_entries = self._eligible_verified_entries(research_id)
            if use_photo_ids is not None:
                allowed = {int(e["photo_id"]) for e in verified_entries}
                unknown = [pid for pid in use_photo_ids if int(pid) not in allowed]
                if unknown:
                    raise EvidenceError("指定原片未核对或不具备本稿用片资格")
                selected = {int(pid) for pid in use_photo_ids}
                verified_entries = [
                    e for e in verified_entries if int(e["photo_id"]) in selected
                ]
            if not verified_entries:
                raise EvidenceError("仍没有已核对的获准原片，无法继续发表")
            research = self.get_research(research_id)
            credential = self._issue_credential(request_row, research, verified_entries)
            request_row["credential"] = credential
            request_row["status"] = PUBLISH_PUBLISHED
            request_row["resolved_at"] = _now()
            request_row["pending_photo_ids"] = []
            request_row["pending_片号"] = []
            request_row["result_message"] = (
                f"原发表请求已继续完成，凭据只含本次实际采用的 {len(verified_entries)} 张原片"
            )
            snapshot = dict(request_row)
        self._mark_research_published(research_id)
        return snapshot

    def list_publication_requests(self, research_id: int | None = None) -> list[dict]:
        rows = store.rows(PUBLICATION_MODULE)
        if research_id is not None:
            rows = [r for r in rows if int(r.get("research_id", -1)) == research_id]
        return [dict(r) for r in sorted(rows, key=lambda r: int(r["id"]))]

    def get_publication_request(self, request_id: int) -> dict | None:
        row = store.find(PUBLICATION_MODULE, request_id)
        return dict(row) if row else None

    # ───────────────────── 引用端 ─────────────────────

    def submit_citation(
        self, research_id: int, *, requester: str, reason: str = "",
    ) -> dict:
        research = self._require_research(research_id)
        credential = self._effective_credential(research_id)
        active_publish = self._active_request(research_id)

        with store.edit(CITATION_MODULE):
            rows = store.rows(CITATION_MODULE)
            citation = {
                "id": _next_id(rows),
                "research_id": research_id,
                "requester": str(requester or "引用人"),
                "reason": str(reason or ""),
                "created_at": _now(),
                "resolved_at": "",
                "credential_id": None,
                "publication_id": None,
                "legacy": False,
                "credential_snapshot": None,
            }

            # 升级前已发表但无凭据：仍可登记，片号/授权标记为未登记。
            if credential is None and active_publish is None and research.get("status") == "已发表":
                citation["status"] = CITE_REGISTERED
                citation["legacy"] = True
                citation["resolved_at"] = _now()
                citation["message"] = "升级前成果无原片凭据：片号与授权出处标记为未登记"
                rows.append(citation)
                snapshot = dict(citation)
                bump = True
            elif credential is None:
                citation["status"] = CITE_WAITING
                pending = active_publish.get("pending_片号", []) if active_publish else []
                citation["message"] = (
                    "发表凭据尚未生效（待核原片："
                    + ("、".join(pending) if pending else "无")
                    + "），请等待复核，暂不记为已引用"
                )
                rows.append(citation)
                snapshot = dict(citation)
                bump = False
            else:
                self._fill_registration(citation, credential)
                rows.append(citation)
                snapshot = dict(citation)
                bump = True

        if bump:
            self._bump_citation_count(research_id)
        return snapshot

    @staticmethod
    def _fill_registration(citation: dict, credential: dict) -> None:
        citation["status"] = CITE_REGISTERED
        citation["resolved_at"] = _now()
        citation["credential_id"] = credential["credential_id"]
        citation["publication_id"] = credential["publication_id"]
        citation["credential_snapshot"] = {
            "credential_id": credential["credential_id"],
            "used_photos": [dict(p) for p in credential.get("used_photos", [])],
        }
        citation["message"] = "已核对发表凭据，引用登记成功"

    def _bump_citation_count(self, research_id: int) -> None:
        with store.edit(RESEARCH_MODULE):
            research = self.get_research(research_id)
            if research is None:
                return
            current = str(research.get("引用次数", "") or "0").strip()
            research["引用次数"] = str(int(current) + 1) if current.isdigit() else "1"
            if research.get("status") == "已发表":
                research["status"] = "已引用"

    def continue_citation(self, citation_id: int) -> dict:
        """发表完成后，引用人回到原引用请求继续登记。"""
        with store.edit(CITATION_MODULE):
            citation = store.find(CITATION_MODULE, citation_id)
            if citation is None:
                raise EvidenceError(f"引用请求 {citation_id} 不存在")
            if citation.get("status") != CITE_WAITING:
                raise EvidenceError("该引用请求不在等待复核状态")
            credential = self._effective_credential(int(citation["research_id"]))
            if credential is None:
                raise EvidenceError("发表凭据仍未生效，请继续等待复核")
            self._fill_registration(citation, dict(credential))
            research_id = int(citation["research_id"])
            snapshot = dict(citation)
        self._bump_citation_count(research_id)
        return snapshot

    def list_citations(self, research_id: int | None = None) -> list[dict]:
        rows = store.rows(CITATION_MODULE)
        if research_id is not None:
            rows = [r for r in rows if int(r.get("research_id", -1)) == research_id]
        return [dict(r) for r in sorted(rows, key=lambda r: int(r["id"]))]

    def get_citation(self, citation_id: int) -> dict | None:
        row = store.find(CITATION_MODULE, citation_id)
        return dict(row) if row else None

    # ───────────────────── 原片重新归档（换片号）─────────────────────

    def rearchive_photo(
        self, photo_id: int, *, new_code: str, operator: str,
    ) -> dict:
        """把已采用原片重新归档为不同片号；旧凭据/旧引用仍指向原片号。"""
        if not str(new_code).strip():
            raise EvidenceError("新片号不能为空")
        with store.edit(PHOTO_MODULE):
            photo = self.get_photo(photo_id)
            if photo is None:
                raise EvidenceError(f"影像 {photo_id} 不存在")
            old_code = str(photo.get("片号", ""))
            if old_code == str(new_code).strip():
                raise EvidenceError("新片号与原片号相同，无需重新归档")
            rows = store.rows(PHOTO_MODULE)
            if any(str(r.get("片号", "")) == str(new_code).strip() for r in rows):
                raise EvidenceError("该片号已被占用")
            new_photo = dict(photo)
            new_photo["id"] = _next_id(rows)
            new_photo["片号"] = str(new_code).strip()
            new_photo["备注说明"] = (
                f"由片号 {old_code} 重新归档；旧片凭据与引用仍指向原片号"
            )
            rows.append(new_photo)
            photo["status"] = "待标注"
            photo["pending"] = True
            photo["备注说明"] = (
                str(photo.get("备注说明", ""))
                + f"（已重新归档为 {new_code}，旧片号保留用于历史凭据）"
            )
            snapshot = dict(new_photo)

        with store.edit(GRANT_MODULE):
            for grant in store.rows(GRANT_MODULE):
                if int(grant.get("photo_id", -1)) == photo_id:
                    grant["superseded"] = True
        return snapshot


evidence_service = EvidenceService()
