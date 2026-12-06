"""验收第 4 条：导出内容残留 [PHONE_1] 形态的脱敏占位符时返回 422。"""

from __future__ import annotations


def _get(client, seed, headers, export_url, fmt="md"):
    return client.get(export_url(seed.project_id), params={"format": fmt}, headers=headers)


def test_placeholder_in_summary_returns_422(client, headers, seed, export_url):
    seed.set_output("summary", content={"text": "嘉宾电话是 [PHONE_1]，请回填后发布。"})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "placeholder_residue"
    assert len(detail["placeholders"]) == 1
    hit = detail["placeholders"][0]
    assert hit["token"] == "[PHONE_1]"
    assert hit["kind"] == "summary"
    assert hit["field"] == "text"
    assert hit["output_id"] == str(seed.output_ids[("summary", 0)])
    assert "PHONE_1" in detail["message"]


def test_placeholder_in_title_returns_422(client, headers, seed, export_url):
    seed.set_output("title", content={"text": "【待定】[NAME_2] 的本地化复盘"})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422
    assert response.json()["detail"]["placeholders"][0]["token"] == "[NAME_2]"


def test_placeholder_in_guest_bio_returns_422(client, headers, seed, export_url):
    seed.set_output(
        "guest_intro",
        content={
            "name": "虚构嘉宾",
            "title": "虚构公司 创始人",
            "bio": "联系方式 [WECHAT_3]，微信同号。",
        },
    )
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422
    hit = response.json()["detail"]["placeholders"][0]
    assert hit["token"] == "[WECHAT_3]"
    assert hit["kind"] == "guest_intro"
    assert hit["field"] == "bio"


def test_placeholder_in_highlights_returns_422(client, headers, seed, export_url):
    seed.set_output("highlights", content={"items": ["正常要点", "要点见 [ADDRESS_1]"]})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422
    hit = response.json()["detail"]["placeholders"][0]
    assert hit["field"] == "items[1]"


def test_placeholder_in_quote_returns_422(client, headers, seed, export_url):
    seed.set_output("quotes", content={"items": [{"text": "金句 [EMAIL_9]", "at_ms": 1000}]})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422
    hit = response.json()["detail"]["placeholders"][0]
    assert hit["token"] == "[EMAIL_9]"
    assert hit["field"] == "items[0].text"


def test_placeholder_in_clip_cue_returns_422(client, headers, seed, export_url):
    seed.set_output(
        "clip",
        position=0,
        content={
            "title": "clip one",
            "start_ms": 0,
            "end_ms": 10_000,
            "cues": [{"start_ms": 0, "end_ms": 2_000, "text": "电话 [PHONE_1]"}],
        },
    )
    response = _get(client, seed, headers, export_url, "srt")
    assert response.status_code == 422
    hit = response.json()["detail"]["placeholders"][0]
    assert hit["kind"] == "clip"
    assert hit["field"] == "cues[0].text"


def test_multiple_placeholders_are_all_reported(client, headers, seed, export_url):
    seed.set_output("summary", content={"text": "[PHONE_1] 与 [PHONE_2] 都要回填"})
    seed.set_output("quotes", content={"items": [{"text": "金句 [NAME_1]"}]})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422
    tokens = {hit["token"] for hit in response.json()["detail"]["placeholders"]}
    assert tokens == {"[PHONE_1]", "[PHONE_2]", "[NAME_1]"}


def test_lowercase_token_is_not_a_placeholder(client, headers, seed, export_url):
    """规则只认全大写令牌：小写方括号文本是正常文案（如 [draft]）。"""
    seed.set_output("summary", content={"text": "这一版先标 [draft]，正式稿再定。"})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 200


def test_timecode_and_chinese_brackets_are_not_placeholders(client, headers, seed, export_url):
    seed.set_output(
        "summary",
        content={"text": "参考时间点 [00:12:30]，另见【备注】与 [1] 号镜头。"},
    )
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 200, response.text


def test_placeholder_audit_is_recorded(client, headers, seed, export_url):
    seed.set_output("summary", content={"text": "电话 [PHONE_1]"})
    response = _get(client, seed, headers, export_url)
    assert response.status_code == 422
    rows = seed.audits()
    assert len(rows) == 1
    assert rows[0].outcome == "blocked_placeholder"
    assert rows[0].http_status == 422
    assert "[PHONE_1]" in rows[0].detail["tokens"]
