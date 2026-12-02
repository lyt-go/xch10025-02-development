"""佐证册/发表凭据/引用请求的端到端领域测试。

覆盖业务故事：
- 甲片核对后发起发表，乙未核对 → 原申请保留待核、不发有效凭据；
- 待核期间引用端只能等待，不能记为已引用；
- 核对乙片后续办原请求，凭据含本次实际用片；
- 只核对甲片即发表的场景，之后补核乙片不能改变既有用片；
- 仅开放给别稿的丙片无法通过本稿资格核对；
- 原片重新归档换号后，旧凭据/旧引用仍指向原片号与授权出处；
- 升级前无凭据引用仍可打开，片号与授权标为未登记。
"""
from __future__ import annotations

import os
import tempfile
import unittest

_tmp_dir = tempfile.mkdtemp(prefix="wb-evidence-")
os.environ["WORKBENCH_DB"] = os.path.join(_tmp_dir, "workbench.sqlite3")
if os.path.exists(os.environ["WORKBENCH_DB"]):
    os.remove(os.environ["WORKBENCH_DB"])

from app.services.evidence import (  # noqa: E402
    CITE_REGISTERED,
    CITE_WAITING,
    PUBLISH_PENDING,
    PUBLISH_PUBLISHED,
    EvidenceError,
    _next_id,
    evidence_service,
)
from app.store import store  # noqa: E402

RESEARCH_MAIN = 7   # 故事主稿：甲片(7)/乙片(8)
RESEARCH_OTHER = 2  # 丙片(9)仅开放给此稿
PHOTO_JIA = 7
PHOTO_YI = 8
PHOTO_BING = 9


class EvidenceFlowTest(unittest.TestCase):
    def test_01_booklet_only_lists_granted_archived_photos(self):
        booklet = evidence_service.booklet(RESEARCH_MAIN)
        photo_ids = {e["photo_id"] for e in booklet["entries"]}
        self.assertEqual(photo_ids, {PHOTO_JIA, PHOTO_YI})
        # 丙片只开放给别稿，不得出现在本稿佐证册
        self.assertNotIn(PHOTO_BING, photo_ids)
        self.assertTrue(all(e["archived"] and e["eligible"] for e in booklet["entries"]))
        self.assertIsNone(booklet["credential"])

    def test_02_grant_requires_archived_photo_and_authorization(self):
        # 影像#2 状态为「已整理」，未归档不能开放引用
        with self.assertRaises(EvidenceError):
            evidence_service.open_grant(RESEARCH_MAIN, 2, granted_by="摄影组")
        # 未对本稿开放的原片无法核对
        with self.assertRaises(EvidenceError):
            evidence_service.verify_grant(RESEARCH_MAIN, PHOTO_BING, editor="编辑甲")

    def test_03_verify_jia_only(self):
        grant = evidence_service.verify_grant(RESEARCH_MAIN, PHOTO_JIA, editor="编辑甲")
        self.assertTrue(grant["verified"])
        self.assertEqual(grant["verified_by"], "编辑甲")
        booklet = evidence_service.booklet(RESEARCH_MAIN)
        yi = next(e for e in booklet["entries"] if e["photo_id"] == PHOTO_YI)
        self.assertFalse(yi["verified"])

    def test_04_submit_with_unverified_yi_retains_request_no_credential(self):
        req = evidence_service.submit_publication(RESEARCH_MAIN, editor="编辑甲")
        self.assertEqual(req["status"], PUBLISH_PENDING)
        self.assertIsNone(req["credential"])
        self.assertIn("PI-2026-1008", req["result_message"])
        # 稿件仍是已登记，未被悄悄发表
        self.assertEqual(evidence_service.get_research(RESEARCH_MAIN)["status"], "已登记")
        # 重新打开详情：原申请保留，且不返回有效发表凭据
        listing = evidence_service.list_publication_requests(RESEARCH_MAIN)
        self.assertEqual(len(listing), 1)
        self.assertIsNone(evidence_service._effective_credential(RESEARCH_MAIN))

    def test_05_citation_while_pending_must_wait(self):
        citation = evidence_service.submit_citation(
            RESEARCH_MAIN, requester="引用人-周敏", reason="综述引用",
        )
        self.assertEqual(citation["status"], CITE_WAITING)
        self.assertNotEqual(citation["status"], CITE_REGISTERED)
        self.assertIn("等待", citation["message"])
        self.assertIsNone(citation["credential_snapshot"])
        # 等待中的引用不能继续登记（凭据尚未生效）
        with self.assertRaises(EvidenceError):
            evidence_service.continue_citation(citation["id"])

    def test_06_verify_yi_then_continue_original_request(self):
        evidence_service.verify_grant(RESEARCH_MAIN, PHOTO_YI, editor="编辑甲")
        req = evidence_service.continue_publication(RESEARCH_MAIN, editor="编辑甲")
        self.assertEqual(req["status"], PUBLISH_PUBLISHED)
        credential = req["credential"]
        self.assertIsNotNone(credential)
        codes = {p["片号"] for p in credential["used_photos"]}
        self.assertEqual(codes, {"PI-2026-1007", "PI-2026-1008"})
        # 凭据记录发表时的片号与授权出处
        for photo in credential["used_photos"]:
            self.assertTrue(photo["片号"])
            self.assertIn("ATH-2026", photo["授权出处"])
        self.assertEqual(evidence_service.get_research(RESEARCH_MAIN)["status"], "已发表")
        # 该次发表只有一份可用凭据
        self.assertEqual(
            len([r for r in evidence_service.list_publication_requests(RESEARCH_MAIN) if r["credential"]]),
            1,
        )

    def test_07_citation_continues_after_publication(self):
        waiting = next(
            c for c in evidence_service.list_citations(RESEARCH_MAIN)
            if c["status"] == CITE_WAITING
        )
        done = evidence_service.continue_citation(waiting["id"])
        self.assertEqual(done["status"], CITE_REGISTERED)
        self.assertEqual(done["credential_snapshot"]["used_photos"][0]["授权出处"][:3], "摄影组")
        # 被引用后仍能查到发表时的片号和授权出处
        snapshot_codes = {p["片号"] for p in done["credential_snapshot"]["used_photos"]}
        self.assertEqual(snapshot_codes, {"PI-2026-1007", "PI-2026-1008"})

    def test_08_publish_verified_only_then_yi_cannot_change_it(self):
        # 新建另一篇研究稿，只用甲片走「立即按已核对原片发表」
        rows = store.rows("research_output")
        new_id = max(int(r["id"]) for r in rows) + 1
        with store.edit("research_output"):
            store.rows("research_output").append({
                "id": new_id, "status": "已登记", "pending": True, "abnormal": False,
                "成果标题": "佐证册隔离测试稿", "研究主题": "行为生态学",
                "作者团队": "测试组", "发表渠道": "《测试期刊》", "发表年份": "2026",
                "引用次数": "", "登记人": "编辑乙", "备注说明": "",
            })
        evidence_service.open_grant(new_id, PHOTO_JIA, granted_by="摄影组-赵强")
        evidence_service.verify_grant(new_id, PHOTO_JIA, editor="编辑乙")
        req = evidence_service.submit_publication(
            new_id, editor="编辑乙", mode="publish_verified",
        )
        self.assertEqual(req["status"], PUBLISH_PUBLISHED)
        self.assertEqual(
            [p["片号"] for p in req["credential"]["used_photos"]],
            ["PI-2026-1007"],
        )
        # 之后补报并核对乙片，不能改变这次发表的用片
        evidence_service.open_grant(
            new_id, PHOTO_YI, granted_by="摄影组-赵强", entry_kind="补片",
        )
        evidence_service.verify_grant(new_id, PHOTO_YI, editor="编辑乙")
        with self.assertRaises(EvidenceError):
            evidence_service.continue_publication(new_id, editor="编辑乙")
        credential = evidence_service._effective_credential(new_id)
        self.assertEqual(
            [p["片号"] for p in credential["used_photos"]], ["PI-2026-1007"],
        )

    def test_09_bing_photo_never_qualifies_for_main_research(self):
        # 丙片与甲片同标签但仅开放给#2：对#7既不在册也无法核对/授权
        booklet_codes = {e["片号"] for e in evidence_service.booklet(RESEARCH_MAIN)["entries"]}
        self.assertNotIn("PI-2026-1009", booklet_codes)
        with self.assertRaises(EvidenceError):
            evidence_service.verify_grant(RESEARCH_MAIN, PHOTO_BING, editor="编辑甲")
        # 丙片在#2的册子里
        self.assertIn(
            PHOTO_BING,
            {e["photo_id"] for e in evidence_service.booklet(RESEARCH_OTHER)["entries"]},
        )

    def test_10_rearchive_keeps_old_credential_and_citation_intact(self):
        # 在隔离稿（凭据只含甲片）上先登记一次引用
        citation = evidence_service.submit_citation(
            8, requester="引用人-吴琼", reason="换号稳定性验证",
        )
        self.assertEqual(citation["status"], CITE_REGISTERED)
        before = evidence_service._effective_credential(8)
        # 甲片重新归档为不同片号
        new_photo = evidence_service.rearchive_photo(
            PHOTO_JIA, new_code="PI-2026-9007", operator="摄影组-赵强",
        )
        self.assertEqual(new_photo["片号"], "PI-2026-9007")
        self.assertNotEqual(new_photo["id"], PHOTO_JIA)
        # 旧凭据与旧引用仍指向原来的甲片
        after = evidence_service._effective_credential(8)
        self.assertEqual(after, before)
        self.assertIn("PI-2026-1007", [p["片号"] for p in after["used_photos"]])
        stored_citation = evidence_service.get_citation(citation["id"])
        snap_codes = [p["片号"] for p in stored_citation["credential_snapshot"]["used_photos"]]
        self.assertEqual(snap_codes, ["PI-2026-1007"])
        # 旧片授权已随重新归档失效，不能再凭旧授权开新引用
        with self.assertRaises(EvidenceError):
            evidence_service.open_grant(RESEARCH_OTHER, PHOTO_JIA, granted_by="摄影组")

    def test_11_legacy_citation_opens_with_unregistered_marks(self):
        legacy = evidence_service.get_citation(1)
        self.assertTrue(legacy["legacy"])
        self.assertEqual(legacy["status"], CITE_REGISTERED)
        self.assertIsNone(legacy["credential_snapshot"])
        # 对升级前已发表但无凭据的成果#1再提交引用：仍可登记，标记未登记
        citation = evidence_service.submit_citation(1, requester="引用人-郑策")
        self.assertEqual(citation["status"], CITE_REGISTERED)
        self.assertTrue(citation["legacy"])
        self.assertIsNone(citation["credential_id"])
        self.assertIn("未登记", citation["message"])

    def test_12_empty_booklet_and_duplicate_rejected(self):
        # 研究稿#4 没有任何授权，佐证册为空，不能发表
        with self.assertRaises(EvidenceError):
            evidence_service.submit_publication(4, editor="编辑甲")
        # 已发表成果不能重复标记发表
        with self.assertRaises(EvidenceError):
            evidence_service.submit_publication(RESEARCH_MAIN, editor="编辑甲")

    def test_13_generic_workbench_action_also_requires_evidence(self):
        from app.services import service_for
        research_service = service_for("research_output")
        # 新建无佐证的稿件，通用「标记发表」动作必须被证据规则拦截
        with store.edit("research_output"):
            new_id = _next_id(store.rows("research_output"))
            store.rows("research_output").append({
                "id": new_id, "status": "已登记", "pending": True, "abnormal": False,
                "成果标题": "通用动作拦截稿", "研究主题": "测试", "作者团队": "测试组",
                "发表渠道": "《测试》", "发表年份": "2026", "引用次数": "",
                "登记人": "编辑", "备注说明": "",
            })
        entry, message = research_service.run_action(new_id, "标记发表")
        self.assertIsNone(entry)
        self.assertIn("佐证册", message)

        # 核对乙片后经通用动作提交：丙片补报未核对 → 保留申请，不改变稿件状态
        evidence_service.open_grant(new_id, PHOTO_YI, granted_by="摄影组")
        evidence_service.verify_grant(new_id, PHOTO_YI, editor="编辑")
        evidence_service.open_grant(new_id, PHOTO_BING, granted_by="摄影组", entry_kind="补片")
        entry, message = research_service.run_action(new_id, "标记发表")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], "已登记")
        self.assertIn("未计入发表凭据", message)
        self.assertIsNone(evidence_service._effective_credential(new_id))

    def test_14_generic_citation_waits_then_registers(self):
        from app.services import service_for
        research_service = service_for("research_output")
        # 待核申请存在时，通用记录引用被拦截，不记为已引用
        target_id = next(
            r["id"] for r in store.rows("research_output")
            if r.get("成果标题") == "通用动作拦截稿"
        )
        with store.edit("research_output"):
            store.find("research_output", target_id)["引用次数"] = "0"
        entry, message = research_service.run_action(target_id, "记录引用")
        self.assertIsNone(entry)
        self.assertIn("待核", message)
        # 完成原发表请求后再登记引用
        evidence_service.verify_grant(target_id, PHOTO_BING, editor="编辑")
        evidence_service.continue_publication(target_id, editor="编辑")
        entry, message = research_service.run_action(target_id, "记录引用")
        self.assertIsNotNone(entry)
        self.assertIn("成功", message)
        self.assertEqual(entry["status"], "已引用")
        self.assertEqual(entry["引用次数"], "1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
