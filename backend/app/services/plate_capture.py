"""图版采集版本领域服务：同一藏品的每次数字化采集各留一版，原采集与补拍并存。

母版文件仅馆内调阅（馆内母版路径），对外凭据只能引用对外交付件，
具体的凭据组装与母版剔除由投稿图版服务负责。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PlateCaptureService(BaseModuleService):
    MODULE = "plate_capture"
    ENTITY = "采集版本"
    OPERATION_TERM = "登记采集"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "采集编号", "关联藏品", "版本类型", "采集方式", "分辨率",
        "馆内母版路径", "对外交付件", "操作人", "采集日期", "备注说明",
    ]
    REQUIRED_FIELDS = ["采集编号", "关联藏品", "版本类型"]
    STATUS_ORDER = ["待采集", "采集完成", "已入库", "补拍完成", "仅校样对照"]
    ACTION_RULES = {
        "开始采集": "采集完成",
        "采集入库": "已入库",
        "完成补拍": "补拍完成",
        "标记校样对照": "仅校样对照",
    }
    NEGATIVE_ACTIONS = []
