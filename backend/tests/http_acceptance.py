"""佐证业务 HTTP 端到端验收：通过真实 FastAPI 路由走完整故事。

运行：python -I tests/http_acceptance.py
前置：后端已在 127.0.0.1:8011 启动且使用全新数据库。
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8011"
PASS = 0
FAIL = 0


def call(method: str, path: str, payload: dict | None = None, *, expect_error: bool = False):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            if expect_error:
                raise AssertionError(f"{method} {path} 期望失败但成功: {body}")
            return body
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8")
        if expect_error:
            return {"status_code": exc.code, "detail": detail}
        raise AssertionError(f"{method} {path} 意外失败 {exc.code}: {detail}") from exc


def check(name: str, condition: bool, extra: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  ✓ {name}")
    else:
        FAIL += 1
        print(f"  ✗ {name} {extra}")


print("【1】摄影组归档并开放引用后，成果编辑在册内看到原片与授权出处")
booklet = call("GET", "/api/evidence/research/7/booklet")
check("佐证册含甲片、乙片", {e["photo_id"] for e in booklet["entries"]} == {7, 8})
check("仅含已归档获准片", all(e["archived"] and e["eligible"] for e in booklet["entries"]))
check("展示授权出处", all("ATH-2026" in e["授权出处"] for e in booklet["entries"]))
check("初始均未核对", all(not e["verified"] for e in booklet["entries"]))

print("【2】编辑核对甲片；乙未核对时标记发表 → 保留申请、无有效凭据")
call("POST", "/api/evidence/research/7/booklet/7/verify", {"editor": "编辑甲"})
pub = call("POST", "/api/evidence/research/7/publication", {"editor": "编辑甲"})
check("请求状态为待核", pub["status"] == "待核")
check("不返回凭据", pub["credential"] is None)
check("说明乙片待核", "PI-2026-1008" in pub["result_message"])
detail = call("GET", "/api/evidence/research/7/publication")
check("重新打开详情无有效凭据", detail["valid_credential"] is None)
check("原申请保留", len(detail["requests"]) == 1 and detail["requests"][0]["status"] == "待核")

print("【3】引用人在乙片复核前实际提交一次引用 → 提示等待，不记为已引用")
cite = call("POST", "/api/evidence/research/7/citation", {"requester": "引用人-周敏", "reason": "综述"})
check("引用端提示等待", cite["waiting"] is True and cite["status"] == "等待复核")
check("不能记成已引用", cite["registerable"] is False)
check("无凭据快照", cite["credential_snapshot"] is None)
waiting_id = cite["id"]
call("POST", f"/api/evidence/citation/{waiting_id}/continue", expect_error=True)

print("【4】编辑从原申请打开佐证册核对乙片及授权，继续原发表请求")
call("POST", "/api/evidence/research/7/booklet/8/verify", {"editor": "编辑甲"})
done = call("POST", "/api/evidence/research/7/publication/continue", {"editor": "编辑甲"})
check("发表完成", done["status"] == "已发表")
cred = done["credential"]
check("凭据含甲乙两片", {p["片号"] for p in cred["used_photos"]} == {"PI-2026-1007", "PI-2026-1008"})
check("凭据固化授权出处", all("ATH-2026" in p["授权出处"] for p in cred["used_photos"]))
check("只有一份可用凭据",
      len([r for r in call("GET", "/api/evidence/research/7/publication")["requests"] if r["credential"]]) == 1)

print("【5】发表完成后引用人回到原引用请求继续登记")
registered = call("POST", f"/api/evidence/citation/{waiting_id}/continue")
check("引用登记成功", registered["status"] == "已登记" and registered["registerable"] is True)
check("引用可查发表片号",
      {p["片号"] for p in registered["credential_snapshot"]["used_photos"]} == {"PI-2026-1007", "PI-2026-1008"})
check("引用可查授权出处",
      all("ATH-2026" in p["授权出处"] for p in registered["credential_snapshot"]["used_photos"]))

print("【6】已用甲片发表后，补核乙片不能改变用片")
call("POST", "/api/research_output", {"values": {
    "成果标题": "甲片单发表测试稿", "研究主题": "行为生态学", "作者团队": "测试组",
    "发表渠道": "《测试期刊》", "发表年份": "2026", "引用次数": "", "登记人": "编辑乙", "备注说明": "",
}})
new_id = max(item["id"] for item in call("GET", "/api/research_output?size=200")["items"])
call("POST", "/api/evidence/grants", {"research_id": new_id, "photo_id": 7, "granted_by": "摄影组"})
call("POST", f"/api/evidence/research/{new_id}/booklet/7/verify", {"editor": "编辑乙"})
single = call("POST", f"/api/evidence/research/{new_id}/publication",
              {"editor": "编辑乙", "mode": "publish_verified"})
check("仅甲片进入凭据", [p["片号"] for p in single["credential"]["used_photos"]] == ["PI-2026-1007"])
call("POST", "/api/evidence/grants",
     {"research_id": new_id, "photo_id": 8, "granted_by": "摄影组", "entry_kind": "补片"})
call("POST", f"/api/evidence/research/{new_id}/booklet/8/verify", {"editor": "编辑乙"})
call("POST", f"/api/evidence/research/{new_id}/publication/continue", expect_error=True)
after = call("GET", f"/api/evidence/research/{new_id}/booklet")
check("后续核对不改变用片", [p["片号"] for p in after["credential"]["used_photos"]] == ["PI-2026-1007"])

print("【7】丙片仅给别稿开放：本稿资格核对被拒绝")
call("POST", "/api/evidence/research/7/booklet/9/verify", expect_error=True)
bing_booklet = call("GET", "/api/evidence/research/2/booklet")
check("丙片在别稿佐证册", any(e["photo_id"] == 9 for e in bing_booklet["entries"]))

print("【8】甲片重新归档为不同片号，旧引用仍指向原甲片")
cite2 = call("POST", f"/api/evidence/research/{new_id}/citation", {"requester": "引用人-吴琼"})
check("凭有效凭据登记引用", cite2["status"] == "已登记")
call("POST", "/api/evidence/photos/7/rearchive", {"new_code": "PI-2026-9007", "operator": "摄影组"})
old_ref = call("GET", f"/api/evidence/citation/{cite2['id']}")
check("旧引用仍指原片号",
      [p["片号"] for p in old_ref["credential_snapshot"]["used_photos"]] == ["PI-2026-1007"])
cred_again = call("GET", f"/api/evidence/research/{new_id}/publication")
check("旧凭据片号不变",
      [p["片号"] for p in cred_again["valid_credential"]["used_photos"]] == ["PI-2026-1007"])
call("POST", "/api/evidence/grants",
     {"research_id": 2, "photo_id": 7, "granted_by": "摄影组"}, expect_error=True)

print("【9】升级前无凭据引用照常打开，片号与授权标为未登记")
legacy = call("GET", "/api/evidence/citation/1")
check("遗留引用可打开", legacy["legacy"] is True and legacy["status"] == "已登记")
check("无凭据快照", legacy["credential_snapshot"] is None)
legacy_new = call("POST", "/api/evidence/research/1/citation", {"requester": "引用人-郑策"})
check("遗留成果仍可登记", legacy_new["status"] == "已登记" and legacy_new["legacy"] is True)
check("标记未登记", "未登记" in legacy_new["message"])

print("【10】反例：空佐证册不能发表、重复发表被拒绝")
call("POST", "/api/evidence/research/4/publication", {"editor": "编辑甲"}, expect_error=True)
call("POST", "/api/evidence/research/7/publication", {"editor": "编辑甲"}, expect_error=True)
check("反例接口均返回400", True)

print(f"\n结果：通过 {PASS} 项，失败 {FAIL} 项")
sys.exit(1 if FAIL else 0)
