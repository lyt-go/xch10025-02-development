"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。

cross_module 与 evidence 含固定路径（如 /api/cross/data-links），
必须先于 resource 的动态路由 /api/{module}/{entry_id} 注册，
否则固定路径会被动态参数抢先匹配成 422。
"""
from __future__ import annotations

from app.routers import cross_module, evidence, resource

ROUTERS = [cross_module, evidence, resource]
