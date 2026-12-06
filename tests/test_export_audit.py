"""审计：每次导出尝试一条记录（操作人 / 时间 / 格式 / 结果），被拒也留痕。"""

from __future__ import annotations

import uuid

ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
OPERATOR_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")


def _get(client, seed, headers, export_url, fmt="md"):
    return client.get(export_url(seed.project_id), params={"format": fmt}, headers=headers)


def test_success_writes_one_audit_row(client, headers, seed, export_url):
    response = _get(client, seed, headers, export_url)
    rows = seed.audits()
    assert len(rows) == 1
    row = rows[0]
    assert row.org_id == ORG_ID
    assert row.site_id == SITE_ID
    assert row.project_id == seed.project_id
    assert row.project_short_id == "7f3c9a21"
    assert row.operator_id == OPERATOR_ID
    assert row.export_format == "md"
    assert row.outcome == "success"
    assert row.http_status == 200
    assert row.file_name == response.headers["X-Export-Filename"]
    assert row.byte_size == len(response.content) > 0
    assert row.output_count == 8
    assert row.created_at is not None
    assert str(row.id) == response.headers["X-Export-Audit-Id"]


def test_each_format_writes_its_own_row(client, headers, seed, export_url):
    for export_format in ("md", "docx", "srt"):
        assert _get(client, seed, headers, export_url, export_format).status_code == 200
    rows = seed.audits()
    assert [row.export_format for row in rows] == ["md", "docx", "srt"]
    assert {row.outcome for row in rows} == {"success"}


def test_blocked_export_is_audited_with_409(client, headers, seed, export_url):
    seed.set_output("summary", review_status="draft")
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    row = seed.audits()[0]
    assert row.outcome == "blocked_unapproved"
    assert row.http_status == 409
    assert row.file_name is None
    assert row.byte_size == 0
    assert row.detail["unmet_count"] == 1
    assert row.detail["kinds"] == ["summary"]


def test_blocked_export_is_audited_with_422(client, headers, seed, export_url):
    seed.set_output("summary", content={"text": "电话 [PHONE_1]"})
    assert _get(client, seed, headers, export_url).status_code == 422
    row = seed.audits()[0]
    assert row.outcome == "blocked_placeholder"
    assert row.http_status == 422
    assert row.detail["hit_count"] == 1
    assert row.detail["tokens"] == ["[PHONE_1]"]


def test_missing_project_is_audited_with_404(client, headers, export_url, seed):
    missing = uuid.UUID("55555555-5555-4555-8555-555555555555")
    response = client.get(export_url(missing), params={"format": "docx"}, headers=headers)
    assert response.status_code == 404
    row = seed.audits()[0]
    assert row.outcome == "not_found"
    assert row.http_status == 404
    assert row.project_short_id is None
    assert row.project_id == missing


def test_unauthorized_request_writes_no_audit(client, seed, export_url):
    response = client.get(export_url(seed.project_id), params={"format": "md"})
    assert response.status_code == 401
    assert seed.audits() == []


def test_operator_comes_from_header_not_query(client, headers, seed, export_url):
    other_operator = uuid.uuid4()
    custom = dict(headers, **{"X-Operator-Id": str(other_operator)})
    response = client.get(
        export_url(seed.project_id),
        params={"format": "md", "operator_id": str(uuid.uuid4())},
        headers=custom,
    )
    assert response.status_code == 200
    assert seed.audits()[0].operator_id == other_operator


def test_audit_rows_are_ordered_by_time(client, headers, seed, export_url):
    _get(client, seed, headers, export_url, "md")
    _get(client, seed, headers, export_url, "srt")
    rows = seed.audits()
    assert len(rows) == 2
    assert rows[0].created_at <= rows[1].created_at
