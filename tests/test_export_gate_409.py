"""验收第 3 条：存在未 approved（或未做嘉宾确认）的产出时返回 409 并列出未满足项。"""

from __future__ import annotations

import pytest


def _get(client, seed, headers, export_url, fmt="md"):
    return client.get(export_url(seed.project_id), params={"format": fmt}, headers=headers)


@pytest.mark.parametrize("export_format", ["md", "docx", "srt"])
def test_draft_output_blocks_every_format(client, headers, seed, export_url, export_format):
    seed.set_output("summary", review_status="draft")
    response = _get(client, seed, headers, export_url, export_format)
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "outputs_not_approved"
    assert len(detail["unmet_outputs"]) == 1
    unmet = detail["unmet_outputs"][0]
    assert unmet["kind"] == "summary"
    assert unmet["review_status"] == "draft"
    assert unmet["guest_confirmed"] is True
    assert unmet["reasons"] == ["review_status=draft"]
    assert unmet["id"] == str(seed.output_ids[("summary", 0)])
    assert response.content == b"" or b"PK" not in response.content[:2]


def test_pending_output_blocks_export(client, headers, seed, export_url):
    seed.set_output("highlights", review_status="pending")
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    assert response.json()["detail"]["unmet_outputs"][0]["review_status"] == "pending"


def test_rejected_output_blocks_export(client, headers, seed, export_url):
    seed.set_output("quotes", review_status="rejected")
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    assert "review_status=rejected" in response.json()["detail"]["unmet_outputs"][0]["reasons"]


def test_guest_not_confirmed_blocks_export(client, headers, seed, export_url):
    seed.set_output("guest_intro", guest_confirmed=False)
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    unmet = response.json()["detail"]["unmet_outputs"][0]
    assert unmet["kind"] == "guest_intro"
    assert unmet["review_status"] == "approved"
    assert unmet["guest_confirmed"] is False
    assert unmet["reasons"] == ["guest_confirmed=false"]


def test_both_conditions_are_listed_as_two_reasons(client, headers, seed, export_url):
    seed.set_output("timeline", review_status="draft", guest_confirmed=False)
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    unmet = response.json()["detail"]["unmet_outputs"][0]
    assert unmet["reasons"] == ["review_status=draft", "guest_confirmed=false"]


def test_all_unmet_outputs_are_listed(client, headers, seed, export_url):
    seed.set_output("summary", review_status="draft")
    seed.set_output("clip", position=1, guest_confirmed=False)
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    unmet = response.json()["detail"]["unmet_outputs"]
    assert len(unmet) == 2
    assert {item["kind"] for item in unmet} == {"summary", "clip"}
    assert "2 条" in response.json()["detail"]["message"]


def test_unapproved_clip_also_blocks_markdown(client, headers, seed, export_url):
    """剪辑没确认时整单拒绝：md 不导出切片，但审批门禁是项目级的。"""
    seed.set_output("clip", position=0, review_status="draft")
    response = _get(client, seed, headers, export_url, "md")
    assert response.status_code == 409
    assert response.json()["detail"]["unmet_outputs"][0]["kind"] == "clip"


def test_soft_deleted_draft_output_is_ignored(client, headers, seed, export_url):
    seed.add_output("summary", {"text": "旧版本，已软删除"}, position=1, review_status="draft")
    seed.soft_delete_output("summary", position=1)
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 200, response.text


def test_unapproved_beats_placeholder(client, headers, seed, export_url):
    """409 先于 422：审批没过时不该用「占位符」把问题指偏。"""
    seed.set_output("summary", content={"text": "残留 [PHONE_1] 占位符"})
    seed.set_output("quotes", review_status="draft")
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "outputs_not_approved"
