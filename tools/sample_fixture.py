"""虚构样例数据：一个已审批、嘉宾已确认的项目，含 3 条切片。

全部为虚构创作，不含任何真实企业、人物或联系方式；正文里刻意不含任何
[PHONE_1] 形态的脱敏令牌，样例用于证明"干净稿件能导出"。
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.models import IpOutput, IpProject

DEMO_ORG_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")
DEMO_SITE_ID = uuid.UUID("22222222-2222-4222-8222-222222222222")
DEMO_OPERATOR_ID = uuid.UUID("33333333-3333-4333-8333-333333333333")
DEMO_PROJECT_ID = uuid.UUID("44444444-4444-4444-8444-444444444444")
DEMO_SHORT_ID = "7f3c9a21"

TITLE = "出海品牌的东南亚本地化：渠道、内容与团队"
SUMMARY = (
    "本期请到星屿品牌咨询的联合创始人，聊一个被反复问起的问题：品牌出海东南亚，"
    "到底该先铺渠道、先做内容，还是先搭团队。嘉宾用三个项目的复盘给出顺序，"
    "并解释为什么「先把越南当成一个省来做」比一次性铺六国更省钱。"
)
GUEST = {
    "name": "林晚舟",
    "title": "星屿品牌咨询 联合创始人",
    "bio": (
        "曾在两家消费电子公司负责东南亚市场，八年间从零搭起越南、泰国两条分销链路；"
        "现为虚构品牌咨询公司的合伙人，专做本地化内容与渠道陪跑。"
    ),
}
HIGHLIGHTS = [
    "先做单一国家、单一平台，把一个国家当成一个省来打，预算按国家而不是按区域切。",
    "本地化不是翻译：同一支片子要按当地支付习惯、节日节奏和达人口播长度重剪三个版本。",
    "渠道谈判先谈退换货和账期，再谈扣点；账期谈不下来时宁可不进这个渠道。",
    "团队搭建的坑集中在「本地负责人」这个角色：先找懂合规的人，再找懂增长的人。",
]
CHAPTERS = [
    (0, "开场：为什么先做越南", "从一次踩坑讲起，解释单国打法的预算逻辑。"),
    (260_000, "渠道：先谈账期再谈扣点", "三家渠道的谈判顺序与退换货条款。"),
    (750_000, "内容：一个选题三种剪法", "支付习惯、节日节奏、达人口播长度带来的差异。"),
    (1_275_000, "团队：先合规后增长", "本地负责人的两项硬要求。"),
    (1_900_000, "收尾：三个可执行的下一步", "给正在筹备出海的团队的三条建议。"),
]
QUOTES = [
    ("把一个国家当成一个省来做，预算才不会被摊薄。", 132_000),
    ("本地化不是翻译，是把同一件事用当地的节奏再说一遍。", 806_000),
    ("账期谈不下来的时候，宁可不进这个渠道。", 402_000),
    ("先找懂合规的人，再找懂增长的人。", 1_338_000),
]
CLIPS = [
    {
        "title": "为什么先做越南",
        "start_ms": 0,
        "end_ms": 165_000,
        "cues": [
            (0, 2_480, "第一个问题，为什么是越南，而不是一上来就铺六国。"),
            (2_480, 6_100, "因为预算会被摊薄，一个国家都没做透，六个国家都只是浅尝。"),
            (6_100, 9_800, "我们当时的做法是，把一个国家当成一个省来排预算。"),
        ],
    },
    {
        "title": "一个选题三种剪法",
        "start_ms": 750_000,
        "end_ms": 925_000,
        "cues": [
            (750_000, 753_200, "同一支片子，在越南、泰国、印尼要剪三个版本。"),
            (753_200, 758_900, "差别不在翻译，而在支付习惯和达人口播的长度。"),
            (759_400, 764_100, "节日节奏也不一样，排期要按当地的购物节倒推。"),
        ],
    },
    {
        "title": "团队搭建的两个硬要求",
        "start_ms": 1_685_200,
        "end_ms": 1_890_000,
        "cues": [
            (1_685_200, 1_689_900, "本地负责人我们只提两个硬要求。"),
            (1_689_900, 1_694_500, "第一是懂合规，第二才是懂增长。"),
            (1_699_800, 1_706_000, "顺序反了，后面每一步都要返工。"),
        ],
    },
]


def seed_demo_project(session: Session) -> IpProject:
    project = IpProject(
        id=DEMO_PROJECT_ID,
        org_id=DEMO_ORG_ID,
        site_id=DEMO_SITE_ID,
        short_id=DEMO_SHORT_ID,
        title=TITLE,
        guest_name=GUEST["name"],
        status="active",
        created_by=DEMO_OPERATOR_ID,
    )
    session.add(project)
    session.flush()  # 显式先落项目行：PostgreSQL 上外键立即校验，不依赖 UoW 的排序

    outputs = [
        IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                 kind="title", position=0, review_status="approved", guest_confirmed=True,
                 content={"text": TITLE}, created_by=DEMO_OPERATOR_ID),
        IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                 kind="summary", position=0, review_status="approved", guest_confirmed=True,
                 content={"text": SUMMARY}, created_by=DEMO_OPERATOR_ID),
        IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                 kind="guest_intro", position=0, review_status="approved", guest_confirmed=True,
                 content=GUEST, created_by=DEMO_OPERATOR_ID),
        IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                 kind="highlights", position=0, review_status="approved", guest_confirmed=True,
                 content={"items": HIGHLIGHTS}, created_by=DEMO_OPERATOR_ID),
        IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                 kind="timeline", position=0, review_status="approved", guest_confirmed=True,
                 content={"chapters": [
                     {"start_ms": start, "title": title, "summary": summary}
                     for start, title, summary in CHAPTERS
                 ]}, created_by=DEMO_OPERATOR_ID),
        IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                 kind="quotes", position=0, review_status="approved", guest_confirmed=True,
                 content={"items": [{"text": text, "at_ms": at} for text, at in QUOTES]},
                 created_by=DEMO_OPERATOR_ID),
    ]
    for index, clip in enumerate(CLIPS):
        outputs.append(
            IpOutput(project_id=project.id, org_id=DEMO_ORG_ID, site_id=DEMO_SITE_ID,
                     kind="clip", position=index, review_status="approved", guest_confirmed=True,
                     content={"title": clip["title"], "start_ms": clip["start_ms"],
                              "end_ms": clip["end_ms"],
                              "cues": [{"start_ms": s, "end_ms": e, "text": t}
                                       for s, e, t in clip["cues"]]},
                     created_by=DEMO_OPERATOR_ID)
        )
    session.add_all(outputs)
    session.commit()
    return project
