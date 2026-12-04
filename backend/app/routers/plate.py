"""图版管理专用路由：图版比对视图、对外凭据下载、制版回签工作台。

与通用资源路由 /api/{module} 并存：
- 通用列表/登记/动作接口仍由 resource.router 提供；
- 本路由承载需要跨模块（投稿图版 × 采集版本）聚合的领域查询与制版手续。

注意：路径参数必须使用合法 Python 标识符（英文），中文业务字段只出现在请求体与响应体。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import service_for
from app.services.submission_plate import SubmissionPlateService

router = APIRouter(prefix="/api/plate", tags=["图版管理"])


class PlateActionPayload(BaseModel):
    action: str
    remark: str | None = None
    values: dict[str, Any] = Field(default_factory=dict)


def plate_service() -> SubmissionPlateService:
    service = service_for("submission_plate")
    if service is None:  # pragma: no cover - 注册表固定包含该模块
        raise HTTPException(status_code=404, detail="投稿图版模块未登记")
    assert isinstance(service, SubmissionPlateService)
    return service


@router.get("/manifests")
def list_manifests() -> dict[str, Any]:
    """全部投稿图版清单及其制版工作台状态。"""
    service = plate_service()
    groups = service.manifest_groups()
    return {"ok": True, "total": len(groups), "manifests": groups}


@router.get("/compare/{manifest_id}")
def compare_manifest(manifest_id: str) -> dict[str, Any]:
    """图版比对视图：每份清单内各图号的采用采集、补拍版本与原裁切对照。"""
    service = plate_service()
    result = service.plate_comparison(manifest_id)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail=f"投稿图版清单 {manifest_id} 不存在")
    return result


@router.get("/credentials/{manifest_id}")
def download_credentials(manifest_id: str) -> dict[str, Any]:
    """下载给刊物的凭据：白名单字段，母版路径在服务层已剔除并二次扫描。"""
    service = plate_service()
    payload = service.download_credentials(manifest_id)
    if not payload.get("ok"):
        raise HTTPException(status_code=400, detail=payload.get("message", "凭据组装失败"))
    return payload


@router.post("/manifests/{manifest_id}/reopen")
def reopen_workbench(manifest_id: str, payload: PlateActionPayload) -> dict[str, Any]:
    """印厂原图回签与数字化项目补拍同时提交：重开制版工作台。

    仅重投缺正式制版回执的图版（回签重投），已取得回执的其他页不重做。
    """
    service = plate_service()
    reopened, skipped = [], []
    for plate in service.list_entries(filters={"清单编号": manifest_id}, page=1, size=10_000)[0]:
        if plate.get("status") == "待补齐":
            entry, message = service.run_action(int(plate["id"]), "回签重投")
            if entry is None:
                raise HTTPException(status_code=400, detail=message)
            reopened.append({"图号": plate.get("图号"), "message": message})
        else:
            skipped.append({"图号": plate.get("图号"), "status": plate.get("status"),
                            "制版回执编号": plate.get("制版回执编号") or ""})
    if not reopened:
        raise HTTPException(status_code=400, detail=f"清单{manifest_id}没有待补齐图版，无需重开工作台")
    return {
        "ok": True,
        "清单编号": manifest_id,
        "message": f"制版工作台已重开，{len(reopened)}张缺件图版按原回签重投，{len(skipped)}张已办页保持有效",
        "reopened": reopened,
        "skipped": skipped,
        "workbench": next(g for g in service.manifest_groups() if g["清单编号"] == manifest_id),
    }


@router.post("/plates/{entry_id}/receipt")
def register_receipt(entry_id: int, payload: PlateActionPayload) -> dict[str, Any]:
    """登记印厂正式制版回执（收到其余页回执后逐页登记，版面即锁定）。"""
    service = plate_service()
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"投稿图版 {entry_id} 不存在或已归档")
    receipt_no = str(payload.values.get("制版回执编号") or "").strip()
    if not receipt_no:
        raise HTTPException(status_code=400, detail="缺少制版回执编号，无法登记正式制版回执")
    updated, message = service.register_receipt(entry_id, receipt_no)
    if updated is None:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "entry": updated}


@router.post("/plates/{entry_id}/complete")
def complete_plate(entry_id: int) -> dict[str, Any]:
    """凭印厂原回签为缺回执图版补齐制版手续，其他已签页不受影响。"""
    service = plate_service()
    entry, message = service.run_action(entry_id, "补齐制版")
    if entry is None:
        raise HTTPException(status_code=400, detail=message)
    return {"ok": True, "message": message, "entry": entry}
