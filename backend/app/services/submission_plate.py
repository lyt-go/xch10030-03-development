"""投稿图版清单领域服务：稿件图版的采集签出、裁切固定、制版回签与重投补齐。

领域规则（对应馆方图版管理约定）：
- 一份已确认的稿件图版必须同时登记实际使用的采集内容（采集编号）和裁切范围，
  二者缺一不可，否则不能签出。
- 编辑审批固定使用「原裁切」；补拍版本只供校样对照，用图选择不随补拍改变。
- 馆内母版（采集版本的馆内母版路径）只能馆内比对，下载给刊物的凭据一律剔除母版。
- 图号在同一份投稿清单内唯一；杂志端只核对唯一生效的图号与原裁切。
- 制版按页逐张回执：已取得正式制版回执的其他页在回签重投后继续有效，不重做；
  缺回执的图版靠印厂原回签补齐手续，已办页面不重复办理。
- 已发表成果的图版在原采集被补拍后，仍按原稿（原采集编号＋原裁切范围）调阅。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store

# 对外凭据中禁止出现的母版字段（馆内调阅，不得下载给刊物）
MASTER_ONLY_FIELDS = ("馆内母版路径",)
# 对外凭据允许携带的采集版本字段（白名单，避免母版经新字段泄露）
CAPTURE_EXPORT_FIELDS = (
    "采集编号", "关联藏品", "版本类型", "采集方式", "分辨率",
    "对外交付件", "操作人", "采集日期", "status",
)

# 已取得正式制版回执、版面锁定后仍可继续办理的动作（只动缺回执的图版）
REOPEN_ACTIONS = {"回签重投", "补齐制版", "发表归档"}


class SubmissionPlateService(BaseModuleService):
    MODULE = "submission_plate"
    ENTITY = "投稿图版"
    OPERATION_TERM = "登记图版"
    LIST_FIELDS = [
        "清单编号", "稿件标题", "图号", "图版名称", "关联藏品",
        "采集编号", "补拍编号", "裁切范围", "试印出处", "制版回执编号",
        "登记人", "登记日期", "备注说明",
    ]
    REQUIRED_FIELDS = ["清单编号", "稿件标题", "图号"]
    STATUS_ORDER = [
        "待签出",
        "已签出",
        "已审批",
        "试印清单已寄出",
        "制版中",
        "待补齐",
        "已确认",
        "已发表",
    ]
    # 动作不做线性状态机：状态迁移在 _run_action 中按领域规则逐条判断
    ACTION_RULES = {
        "签出图版": "已签出",
        "编辑审批": "已审批",
        "寄送试印清单": "试印清单已寄出",
        "登记制版回执": "制版中",
        "标记缺回执": "待补齐",
        "回签重投": "制版中",
        "补齐制版": "已确认",
        "发表归档": "已发表",
    }
    NEGATIVE_ACTIONS = ["标记缺回执"]

    # ── 登记 ──────────────────────────────────────────────────────

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        清单编号 = str(values.get("清单编号") or "").strip()
        图号 = str(values.get("图号") or "").strip()
        # 图号在同一份投稿清单内唯一
        if any(str(r.get("清单编号")) == 清单编号 and str(r.get("图号")) == 图号 for r in rows):
            return None, [f"图号{图号}在清单{清单编号}中已登记，图号必须唯一"]
        entry: dict[str, Any] = {
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
        }
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["裁切锁定"] = False
        entry["用图选择"] = "原裁切"
        entry["操作日志"] = []
        rows.append(entry)
        return entry, []

    # ── 动作流转（全部领域判断集中在此，路由层不做业务判断）──────────

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action not in self.ACTION_RULES:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"

        status = entry.get("status")
        log = entry.setdefault("操作日志", [])

        def record(detail: str) -> None:
            log.append({"动作": action, "明细": detail})

        if action == "签出图版":
            problem = self._checkout_problem(entry)
            if problem:
                return None, problem
            capture = self._find_capture(entry.get("采集编号"))
            entry["status"] = "已签出"
            entry["裁切锁定"] = True
            entry["用图选择"] = "原裁切"
            # 数字化项目按投稿图版清单保留试印出处
            entry["试印出处"] = entry.get("试印出处") or self._default_provenance(entry, capture)
            record(f"签出采集{entry['采集编号']}，固定裁切范围「{entry['裁切范围']}」，试印出处已登记")
            return entry, f"图号{entry['图号']}已按采集{entry['采集编号']}与原裁切签出"

        if action == "编辑审批":
            if status != "已签出":
                return None, f"图号{entry['图号']}当前为「{status}」，须先签出才能编辑审批"
            entry["status"] = "已审批"
            entry["用图选择"] = "原裁切"  # 审批结论：使用原裁切，补拍不改变选择
            record("编辑审批通过，确认使用原裁切；补拍版本仅作校样对照")
            return entry, f"图号{entry['图号']}已审批，用图选择固定为原裁切"

        if action == "寄送试印清单":
            if status != "已审批":
                return None, f"图号{entry['图号']}当前为「{status}」，须先完成编辑审批"
            entry["status"] = "试印清单已寄出"
            record("附图号的试印清单已寄到印厂")
            return entry, f"图号{entry['图号']}的试印清单已寄印厂"

        if action == "登记制版回执":
            if status not in ("试印清单已寄出", "制版中", "待补齐"):
                return None, f"图号{entry['图号']}当前为「{status}」，试印清单寄出后才能登记制版回执"
            if not str(entry.get("制版回执编号") or "").strip():
                return None, f"图号{entry['图号']}缺少制版回执编号，无法登记正式制版回执"
            entry["status"] = "制版中"
            entry["pending"] = False
            record(f"印厂正式制版回执{entry['制版回执编号']}已登记，该页版面锁定")
            return entry, f"图号{entry['图号']}已取得正式制版回执，版面锁定"

        if action == "标记缺回执":
            if status not in ("试印清单已寄出", "制版中"):
                return None, f"图号{entry['图号']}当前为「{status}」，不能标记缺回执"
            if str(entry.get("制版回执编号") or "").strip():
                return None, f"图号{entry['图号']}已有正式制版回执，不属于缺件"
            entry["status"] = "待补齐"
            entry["pending"] = True
            entry["abnormal"] = True
            record("印厂按旧清单回签时该图版缺正式制版回执，挂起待补齐")
            return entry, f"图号{entry['图号']}已标记待补齐，其他页回执继续有效"

        if action == "回签重投":
            # 印厂对原图回签与数字化项目补拍同时提交：登记在原回签凭据上，
            # 不重做已办页面；用图选择仍是原裁切。
            if status not in ("待补齐", "制版中"):
                return None, f"图号{entry['图号']}当前为「{status}」，无待补回签不能重投"
            entry["status"] = "制版中"
            entry["用图选择"] = "原裁切"
            record("印厂原回签重投（与补拍同时提交），沿用原回签凭据，已办页面不重做")
            return entry, f"图号{entry['图号']}已按原回签重投，等待补齐制版手续"

        if action == "补齐制版":
            if status not in ("制版中", "待补齐"):
                return None, f"图号{entry['图号']}当前为「{status}」，不能办理制版确认"
            problem = self._checkout_problem(entry)
            if problem:
                return None, f"无法确认：{problem}"
            entry["status"] = "已确认"
            entry["pending"] = False
            entry["abnormal"] = False
            record("凭印厂原回签补齐制版手续，已确认图版对应实际采集与裁切范围")
            return entry, f"图号{entry['图号']}制版手续已补齐并确认，其他已签页保持有效"

        if action == "发表归档":
            if status != "已确认":
                return None, f"图号{entry['图号']}当前为「{status}」，须先完成制版确认"
            entry["status"] = "已发表"
            entry["pending"] = False
            record("成果发表归档，图版按原稿（原采集＋原裁切）永久调阅")
            return entry, f"图号{entry['图号']}已随成果发表归档"

        return None, f"动作「{action}」暂未配置领域规则"

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            return self._run_action(entry_id, action)

    def register_receipt(self, entry_id: int, receipt_no: str) -> tuple[dict[str, Any] | None, str]:
        """登记正式制版回执：回执编号写入与状态迁移须在同一事务内完成。"""
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            entry["制版回执编号"] = receipt_no
            return self._run_action(entry_id, "登记制版回执")

    def manifest_groups(self) -> list[dict[str, Any]]:
        """按清单编号聚合，给出每份投稿图版清单的制版工作台状态。"""
        groups: dict[str, list[dict[str, Any]]] = {}
        for row in store.rows(self.MODULE):
            groups.setdefault(str(row.get("清单编号")), []).append(row)
        result = []
        for 清单编号, plates in groups.items():
            confirmed = [p for p in plates if p.get("status") in ("已确认", "已发表")]
            receipts = [p for p in plates if str(p.get("制版回执编号") or "").strip()]
            missing = [p for p in plates if p.get("status") == "待补齐"]
            sample = plates[0]
            result.append({
                "清单编号": 清单编号,
                "稿件标题": sample.get("稿件标题"),
                "图版总数": len(plates),
                "已回执页数": len(receipts),
                "已确认页数": len(confirmed),
                "待补齐图号": [p.get("图号") for p in missing],
                "工作台状态": self._workbench_status(plates),
                "用图选择": "原裁切",
            })
        return sorted(result, key=lambda item: item["清单编号"])

    def plate_comparison(self, 清单编号: str) -> dict[str, Any]:
        """图版比对视图：每张图版的采用采集 vs 补拍版本，并校验母版隔离。"""
        plates = [
            r for r in store.rows(self.MODULE)
            if str(r.get("清单编号")) == 清单编号
        ]
        if not plates:
            return {"清单编号": 清单编号, "found": False, "plates": [], "manifests": self.manifest_groups()}

        items = []
        for plate in sorted(plates, key=lambda r: str(r.get("图号"))):
            adopted = self._find_capture(plate.get("采集编号"))
            reshoot = self._find_capture(plate.get("补拍编号")) if plate.get("补拍编号") else None
            items.append({
                "图号": plate.get("图号"),
                "图版名称": plate.get("图版名称"),
                "裁切范围": plate.get("裁切范围"),
                "裁切锁定": bool(plate.get("裁切锁定")),
                "用图选择": plate.get("用图选择", "原裁切"),
                "status": plate.get("status"),
                "制版回执编号": plate.get("制版回执编号") or "",
                "采用采集": self._capture_brief(adopted, include_master=True),
                "补拍版本": self._capture_brief(reshoot, include_master=True),
                "补拍用途": "仅校样对照，编辑用图选择不变" if reshoot else "无补拍",
                "试印出处": plate.get("试印出处") or "",
            })
        return {
            "found": True,
            "清单编号": 清单编号,
            "稿件标题": plates[0].get("稿件标题"),
            "工作台状态": self._workbench_status(plates),
            "plates": items,
            "manifests": self.manifest_groups(),
        }

    def download_credentials(self, 清单编号: str) -> dict[str, Any]:
        """组装下载给刊物的凭据：只含对外交付件，母版字段一律剔除。"""
        plates = [
            r for r in store.rows(self.MODULE)
            if str(r.get("清单编号")) == 清单编号
        ]
        credentials = []
        for plate in sorted(plates, key=lambda r: str(r.get("图号"))):
            adopted = self._find_capture(plate.get("采集编号"))
            credentials.append({
                "清单编号": plate.get("清单编号"),
                "图号": plate.get("图号"),
                "图版名称": plate.get("图版名称"),
                "采集编号": plate.get("采集编号"),
                "裁切范围": plate.get("裁切范围"),
                "用图选择": plate.get("用图选择", "原裁切"),
                "试印出处": plate.get("试印出处") or "",
                "采集凭据": self._capture_brief(adopted, include_master=False),
            })
        payload = {
            "清单编号": 清单编号,
            "稿件标题": plates[0].get("稿件标题") if plates else "",
            "凭据份数": len(credentials),
            "credentials": credentials,
        }
        # 双保险：序列化后扫描，任何母版路径都不得出现在对外凭据里
        encoded = repr(payload)
        leaked = [
            path for path in self._all_master_paths()
            if path and path in encoded
        ]
        if leaked:
            return {
                "清单编号": 清单编号,
                "ok": False,
                "message": f"对外凭据检出母版路径，已拦截：{ '、'.join(leaked) }",
                "credentials": [],
            }
        payload["ok"] = True
        payload["message"] = "凭据仅含对外交付件，馆内母版已剔除"
        return payload

    # ── 内部辅助 ──────────────────────────────────────────────────

    def _checkout_problem(self, entry: dict[str, Any]) -> str | None:
        """签出/确认前置校验：图版必须对应实际使用的采集内容和裁切范围。"""
        if not str(entry.get("采集编号") or "").strip():
            return f"图号{entry.get('图号')}缺少实际使用的采集编号，无法签出"
        capture = self._find_capture(entry.get("采集编号"))
        if capture is None:
            return f"采集{entry.get('采集编号')}未在数字化项目登记，无法签出"
        if not str(entry.get("裁切范围") or "").strip():
            return f"图号{entry.get('图号')}缺少裁切范围，无法固定原裁切"
        return None

    def _find_capture(self, 采集编号: Any) -> dict[str, Any] | None:
        if not 采集编号:
            return None
        return next(
            (r for r in store.rows("plate_capture") if str(r.get("采集编号")) == str(采集编号)),
            None,
        )

    @staticmethod
    def _default_provenance(entry: dict[str, Any], capture: dict[str, Any] | None) -> str:
        来源 = capture.get("采集编号") if capture else entry.get("采集编号")
        return f"试印出自清单{entry.get('清单编号')}图号{entry.get('图号')}／采集{来源}／原裁切"

    @staticmethod
    def _capture_brief(capture: dict[str, Any] | None, *, include_master: bool) -> dict[str, Any] | None:
        if capture is None:
            return None
        brief = {field: capture.get(field) for field in CAPTURE_EXPORT_FIELDS}
        if include_master:
            # 馆内比对视图才给母版路径，并显式标注仅馆内调阅
            brief["馆内母版路径"] = capture.get("馆内母版路径") or ""
            brief["母版调阅范围"] = "仅馆内调阅"
        return brief

    def _all_master_paths(self) -> list[str]:
        return [
            str(r.get("馆内母版路径"))
            for r in store.rows("plate_capture")
            if str(r.get("馆内母版路径") or "").strip()
        ]

    @staticmethod
    def _workbench_status(plates: list[dict[str, Any]]) -> str:
        """制版工作台状态：收到其余页正式回执后重新打开，只办缺件图版。"""
        statuses = {p.get("status") for p in plates}
        if statuses <= {"已发表"}:
            return "已归档"
        if statuses <= {"已确认", "已发表"}:
            return "版面已锁定"
        if "待补齐" in statuses:
            other_locked = all(
                p.get("status") in ("待补齐", "制版中", "已确认", "已发表")
                and (p.get("status") == "待补齐" or str(p.get("制版回执编号") or "").strip())
                for p in plates
            )
            return "已重开：补齐缺件，其余页保持锁定" if other_locked else "待补齐挂起"
        if "制版中" in statuses:
            return "制版中：其余页回执陆续登记"
        return "受理中"
