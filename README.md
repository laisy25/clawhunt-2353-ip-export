# IP 发布稿导出（S5-IP-029）：Markdown / Word / SRT 字幕

仓库：https://github.com/laisy25/clawhunt-2353-ip-export
CI（GitHub Actions，commit f9d6e80，success 23s）：https://github.com/laisy25/clawhunt-2353-ip-export/actions/runs/47591508418

会员空间平台「个人 IP 内容助手」的发布稿导出工单。一个接口、三种格式：

```
GET /api/ip/projects/{project_id}/export?format=md|docx|srt
```

- `md`：发布稿 Markdown（标题、简介、嘉宾介绍、本期要点、章节时间轴、入选金句）
- `docx`：同一份内容的 Word 文件，样式固定（9 个自定义样式，模板见 `templates/`）
- `srt`：每条切片一个 `.srt`，打包成 zip，时间码相对切片起点、首条固定 `00:00:00,000`

审批门禁、占位符门禁、审计日志都在同一条链路上，且都有测试与样例。

## 1. 目录

| 路径 | 内容 |
| --- | --- |
| `app/api/routes_ip_export.py` | 导出接口（唯一入口） |
| `app/ip/export/service.py` | 门禁 → 渲染 → 审计的主流程 |
| `app/ip/export/sections.py` | 产出 → 发布稿视图（含切片与字幕条目） |
| `app/ip/export/markdown.py` | Markdown 渲染 |
| `app/ip/export/docx_builder.py`、`docx_styles.py` | Word 渲染与 9 个固定样式 |
| `app/ip/export/srt.py` | SRT 时间码归一化与 zip 打包 |
| `app/ip/export/placeholders.py` | 脱敏占位符扫描 |
| `app/ip/export/audit.py` | 审计落库 |
| `app/core/` | 配置（环境变量）、数据库、模型、网关注入的登录态 |
| `migrations/` | Alembic 迁移（三张表、索引、外键、检查约束） |
| `templates/ip_export_template.docx` | docx 样式模板（`tools/make_docx_template.py` 生成） |
| `tools/` | 模板生成、样例生成、SRT 校验、样例自检、PG 冒烟、证据生成 |
| `samples/` | 3 份虚构样例：`ip-7f3c9a21-20261206.md / .docx / .zip`，另有解开后的 `samples/srt/*.srt` |
| `evidence/` | pytest 全量输出、SRT 校验输出、样例自检输出、Microsoft Word 实际打开记录、PostgreSQL 16.9 冒烟输出、GitHub Actions 运行记录 |
| `tests/` | 91 个 pytest 用例 |

## 2. 运行与测试

```bash
python -m venv .venv && . .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-test.txt

python -m pytest                                  # 91 passed
python tools/make_samples.py                      # 重新生成 3 份样例
python tools/verify_samples.py                    # 样例自检（docx 可打开、样式一致、SRT 合规）
python tools/validate_srt.py samples/ip-7f3c9a21-20261206.zip
python tools/make_evidence.py                     # 重写 evidence/
```

数据库默认 SQLite（`IP_EXPORT_DB_URL` 不设时），生产用 PostgreSQL 16：

```bash
export IP_EXPORT_DB_URL='postgresql+psycopg://user:pass@host:5432/ip_export'
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

真实 PostgreSQL 16.9 冒烟（本仓库已跑过，输出见 `evidence/pg-smoke.txt`）：

```bash
IP_EXPORT_DB_URL='postgresql+psycopg://postgres@127.0.0.1:55433/ip_export_test' python tools/pg_smoke.py
```

## 3. 配置（只从环境变量读，仓库不含任何密钥）

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `IP_EXPORT_DB_URL` | `sqlite:///./ip_export_dev.db` | 数据库连接串，生产指向 PostgreSQL 16 |
| `IP_EXPORT_TZ` | `Asia/Shanghai` | 导出时间与文件名日期所用时区 |
| `IP_EXPORT_DOCX_TEMPLATE` | `templates/ip_export_template.docx` | docx 样式模板；文件缺失时退回内置样式 |
| `IP_EXPORT_MAX_BYTES` | `8388608` | 单次产物上限，超出返回 413 |
| `IP_EXPORT_AUTO_CREATE` | `0` | `1` 时启动建表（仅本地开发；生产走 Alembic） |

## 4. 接口契约

请求头（由统一网关 S2-IAM 注入，本单不实现登录）：

```
X-Org-Id: <uuid>        必填
X-Site-Id: <uuid>       选填，项目站点不一致时按 404 处理
X-Operator-Id: <uuid>   必填，写审计
X-Request-Id: <string>  选填
```

成功响应（`200`）：文件流 + 头

```
Content-Disposition: attachment; filename="ip-7f3c9a21-20261206.docx"
X-Export-Filename:   ip-7f3c9a21-20261206.docx
X-Export-Audit-Id:   <uuid>
X-Export-Outputs:    8
Cache-Control:       no-store
```

文件名固定 `ip-{项目短 ID}-{yyyyMMdd}.{ext}`，ext 只取单个后缀：md→`.md`、docx→`.docx`、srt 打包件→`.zip`（不拼 `.srt.zip`）。

错误响应统一 `{"detail": {"code": "...", "message": "..."}}`：

| 状态 | code | 触发条件 |
| --- | --- | --- |
| 400 | `invalid_operator_context` | 头部 UUID 不合法 |
| 401 | `missing_operator_context` | 缺 `X-Org-Id` / `X-Operator-Id` |
| 404 | `project_not_found` | 项目不存在、已软删除、跨组织或跨站点 |
| 409 | `outputs_not_approved` | 任一产出的 `review_status != approved` 或 `guest_confirmed != true`，`unmet_outputs` 逐条列出 id / kind / 两个字段 / 原因 |
| 422 | `placeholder_residue` | 导出内容残留 `[PHONE_1]` 形态的脱敏占位符，`placeholders` 逐条给出 token / 产出 id / 字段路径 |
| 422 | `invalid_output_content` | 产出 JSON 结构不符合约定（如时间轴缺 `chapters`） |
| 422 | FastAPI 校验 | `format` 不是 `md` / `docx` / `srt` |
| 413 | `export_too_large` | 产物超过 `IP_EXPORT_MAX_BYTES` |

门禁顺序固定为 **404 → 409 → 422（占位符）**：存在未批产出时先说审批问题，不拿占位符把注意力引偏。

## 5. 规则落地

**审批门禁**：项目下全部未删除产出必须同时满足 `review_status=approved` 且 `guest_confirmed=true`；门禁是项目级的，所以 md 出口也会被未确认的切片拦住（切片进 srt，不进 md，但审批状态属于整期节目）。

**占位符**：判定为「方括号 + 全大写 ASCII 令牌」，`[PHONE_1]`、`[NAME]`、`[ID_CARD]`、`[ORDER_ID_3]` 命中；`[00:12:30]`、`[1]`、`[draft]`、`【备注】` 不命中。扫描覆盖标题、简介、嘉宾、要点、时间轴、金句、切片标题与每条字幕；上限 50 条回传。正文确需方括号大写文本时改用全角括号。

**SRT**：`srt.py::normalize_cues` 一处实现归一化——丢掉空字幕；以切片第一条有效字幕为锚点，使其落在 `00:00:00,000`（切片入点前的前导静音被裁掉，字幕与画面相对关系不变）；重叠后推、零时长补足 600ms，保证每条 `end > start` 且严格单调递增；切片没有字幕时用切片标题生成一条覆盖整段的字幕，保证「每条切片都有文件」。zip 里另有 `manifest.json` 记录每条切片的文件名、标题、条数与起止毫秒。

口径说明：切片起点取「第一条有效字幕的时间」。正常剪辑里切片入点就是首条字幕，两者重合；样例第 2 条切片起点 750000ms 与首条字幕 750000ms 完全一致，因此「相对切片起点」与「相对首条字幕」结果相同，导出首条仍为 `00:00:00,000`。若上游切片把静音留在入点前，导出会裁掉该静音（`test_leading_silence_inside_clip_is_trimmed_to_zero` 覆盖），以免首条时间码非零导致播放器对齐失败。

**docx 样式**（`STYLE_SPEC`，模板与测试共用同一张表）：

| 样式 | 字号 | 字体 | 其他 |
| --- | --- | --- | --- |
| IPTitle | 22pt | 微软雅黑 | 加粗、`#1F3864`、大纲级别 0 |
| IPMeta | 9pt | 微软雅黑 | `#7F7F7F` |
| IPHeading | 14pt | 微软雅黑 | 加粗、大纲级别 1、与下段同页 |
| IPBody | 10.5pt | 宋体 | 1.5 倍行距 |
| IPBullet | 10.5pt | 宋体 | 1.5 倍行距 |
| IPQuote | 10.5pt | 宋体 | 斜体、`#404040`、左缩进 0.75cm |
| IPCaption | 9pt | 微软雅黑 | 灰字 |
| IPTableHeader | 10pt | 微软雅黑 | 加粗、白字、深蓝底 |
| IPTableBody | 10pt | 宋体 | — |

中文字体同时写 `w:eastAsia`，否则 Word 会退回默认宋体。时间轴是三列表格（时间/章节/摘要），表头深蓝底白字、四边细边框手写，不依赖模板里是否带 Table Grid。

**审计**：每次导出尝试一条 `ip_export_audits`：`org_id`、`site_id`、`project_id`、`project_short_id`、`operator_id`（来自请求头）、`export_format`、`outcome`（`success` / `blocked_unapproved` / `blocked_placeholder` / `blocked_invalid_content` / `blocked_too_large` / `not_found`）、`http_status`、`file_name`、`byte_size`、`output_count`、`detail`、`created_at`。被拒的请求先提交审计再返回错误，不留「拒绝无痕」。

## 6. 数据模型

`ip_projects`（项目，`short_id` 进文件名）、`ip_outputs`（产出：`kind` + `position` + `review_status` + `guest_confirmed` + `content` JSON/JSONB）、`ip_export_audits`。三张表都带 `id(UUID)`、`org_id`、`site_id`、`created_at`、`created_by`、`updated_at`、`deleted_at`；软删除在查询里统一过滤。`content` 在 PostgreSQL 落 `JSONB`、SQLite 落 `JSON`，迁移见 `migrations/versions/0001_ip_export.py`。

产出 `content` 形态（schema 版本 v1，随迁移 `0001_ip_export` 落地）：

```json
{"kind": "clip", "content": {"title": "...", "start_ms": 750000, "end_ms": 925000,
  "cues": [{"start_ms": 750000, "end_ms": 753200, "text": "..."}]}}
```

字段缺失或类型不符时导出整体返回 422 `invalid_output_content`，不做「跳过坏产出继续导」的降级——发布稿少一节比发出去再撤回便宜。JSONB 结构升级时需要同步 `sections.py` 的解析与迁移版本号，两者都有测试覆盖（`tests/test_migration.py`）。

## 7. 对接点

| 对接方 | 方式 | 替换点 |
| --- | --- | --- |
| S2-IAM | `X-Org-Id` / `X-Site-Id` / `X-Operator-Id` 头 | `app/core/context.py::get_operator_context` |
| 转写/脱敏流水线 | 写 `ip_outputs.content`，占位符原样落库，导出时拦截 | 本单只读，不写产出 |
| 工作台前端 | 调本接口，按 `Content-Disposition` 存文件 | 前端导出按钮属相邻工单 |
| CRM 会员端 | 无依赖 | — |

## 8. 明确不含

- 转写、切片、金句抽取本身（属同一模块的其他工单）：本单只消费 `ip_outputs`
- 视频转码与切片渲染；SRT 只做文本与时间码
- 多语种翻译字幕、字体嵌入、PDF 导出
- 工作台前端导出按钮与权限管理界面
- 历史版本对比与回滚（审批按产出整体送审）

## 9. 样例（全部虚构）

`samples/ip-7f3c9a21-20261206.{md,docx,zip}` 由 `tools/make_samples.py` 通过真实接口生成，`samples/manifest.json` 记录 sha256、导出编号与切片数。`evidence/export-samples.txt` 证明 docx 的 OOXML 部件齐全、python-docx 可打开、9 个样式与规格一致；`evidence/word-open.txt` 记录本机 Microsoft Word 实际打开该 docx（48 段、1 表 6 行、2 页，样式 IPTitle/IPBody 生效，无修复提示）；`evidence/srt-validation.txt` 证明 3 个 SRT 文件全部从 `00:00:00,000` 起严格单调递增。
