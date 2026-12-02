"""研究成果领域服务：L7链终点+L8链中间节点(影像→研究成果→年度总结)。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.evidence import EvidenceError, evidence_service
from app.store import store


class ResearchOutputService(BaseModuleService):
    MODULE = "research_output"
    ENTITY = "研究产出"
    LIST_FIELDS = ["成果标题", "研究主题", "作者团队", "发表渠道", "发表年份", "引用次数", "登记人", "备注说明"]
    REQUIRED_FIELDS = ["成果标题", "研究主题", "作者团队"]
    STATUS_ORDER = ["待登记", "已登记", "已发表", "已引用"]
    ACTION_RULES = {"确认登记": "已登记", "标记发表": "已发表", "记录引用": "已引用"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 标记发表/记录引用必须经佐证册：发表凭据生效后才能登记引用。
        if action not in ("标记发表", "记录引用"):
            return super().run_action(entry_id, action)
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"

        if action == "标记发表":
            if not entry.get("发表年份"):
                return None, "请先填写发表年份"
            if not str(entry.get("发表渠道", "")).strip():
                return None, "请先填写发表渠道"
            year = str(entry.get("发表年份", ""))
            if year.isdigit() and int(year) > 2026:
                with store.edit(self.MODULE):
                    target = self.get_entry(entry_id)
                    if target is not None:
                        target["备注说明"] = str(target.get("备注说明", "")) + "（预发表）"
            try:
                request_row = evidence_service.submit_publication(entry_id, editor="成果编辑")
            except EvidenceError as exc:
                return None, str(exc)
            refreshed = self.get_entry(entry_id)
            if request_row.get("credential"):
                return refreshed, (
                    f"{self.ENTITY}已标记发表，发表凭据 {request_row['credential']['credential_id']} 已生成"
                )
            # 未核对补片：原申请保留，不产生有效凭据，稿件状态不变
            return refreshed, request_row.get("result_message", "发表申请已保留，待补片核对后续办")

        # 记录引用：引用端必须核对发表凭据
        if not str(entry.get("引用次数", "")).strip():
            return None, "请填写引用次数"
        try:
            citation = evidence_service.submit_citation(
                entry_id, requester="工作台引用登记", reason="由研究成果工作台发起",
            )
        except EvidenceError as exc:
            return None, str(exc)
        if citation.get("status") != "已登记":
            return None, citation.get("message", "发表凭据待核，暂不能记为已引用")
        refreshed = self.get_entry(entry_id)
        return refreshed, "已核对发表凭据，引用登记成功"

    def _run_action(self, entry_id: int, action: str):
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        if action == "确认登记":
            # 检验作者是否是已知研究团队
            pass

        if action == "标记发表":
            # 已由 run_action 委托佐证册流程，此处仅作防御性兜底
            return None, "标记发表须在佐证册核对获准原片后办理"

        if action == "记录引用":
            # 已由 run_action 委托引用端凭据核对，此处仅作防御性兜底
            return None, "记录引用须经引用端核对发表凭据后办理"

        entry["status"] = target
        entry["pending"] = target not in ("已发表", "已引用")
        entry["abnormal"] = False
        return entry, f"{self.ENTITY}已{action}"

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [f for f in self.REQUIRED_FIELDS if not str(values.get(f, "")).strip()]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []