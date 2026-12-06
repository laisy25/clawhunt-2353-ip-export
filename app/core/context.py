"""操作人上下文：org / site / operator 由统一网关（S2-IAM）注入请求头。

本单不实现登录，只消费网关注入的三个头：
    X-Org-Id        必填，组织 UUID
    X-Site-Id       选填，站点 UUID（用于校验项目归属）
    X-Operator-Id   必填，操作人 UUID（写审计用）
    X-Request-Id    选填，链路追踪号（写审计用）

生产替换点：把 get_operator_context 换成从 token 解析，签名保持不变即可。
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Header, HTTPException


@dataclass(frozen=True)
class OperatorContext:
    org_id: uuid.UUID
    site_id: uuid.UUID | None
    operator_id: uuid.UUID
    request_id: str | None = None


def _parse_uuid(raw: str | None, field: str) -> uuid.UUID | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        return uuid.UUID(raw.strip())
    except ValueError as exc:  # noqa: PERF203
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_operator_context", "message": f"{field} 不是合法 UUID"},
        ) from exc


def get_operator_context(
    x_org_id: str | None = Header(default=None, alias="X-Org-Id"),
    x_site_id: str | None = Header(default=None, alias="X-Site-Id"),
    x_operator_id: str | None = Header(default=None, alias="X-Operator-Id"),
    x_request_id: str | None = Header(default=None, alias="X-Request-Id"),
) -> OperatorContext:
    org_id = _parse_uuid(x_org_id, "X-Org-Id")
    operator_id = _parse_uuid(x_operator_id, "X-Operator-Id")
    site_id = _parse_uuid(x_site_id, "X-Site-Id")
    if org_id is None or operator_id is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "missing_operator_context",
                "message": "缺少 X-Org-Id 或 X-Operator-Id：请由统一网关注入登录态",
            },
        )
    return OperatorContext(org_id=org_id, site_id=site_id, operator_id=operator_id,
                           request_id=x_request_id)
