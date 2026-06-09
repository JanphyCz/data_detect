# DWD 核心字段数据质量对比（data_quality_results）

数据源：`DS-20260413-0C11638D` · 对比脚本：`scripts/_check_dwd_field_quality.py`

## 开评标宽表项目字段（已修正）

| 字段 | cg_kaipingbiaoresult 完整率 | cg_biaoduaninfo 完整率 | DWD 取值来源 |
|------|---------------------------|------------------------|--------------|
| projectguid | 0% | **100%** | `bd.projectguid` |
| projectno | 0% | **100%** | `bd.projectno` |
| projectname | 0% | **100%** | `bd.projectname` |

## 开评标宽表其它字段调整

| DWD 列 | 原来源 | 完整率 | 现来源 | 完整率 |
|--------|--------|--------|--------|--------|
| audit_status_code | k.auditstatus | 0% | bd.statuscode | 100% |
| current_step_name | k.currentstepname | 0% | bd.processcode | 95.47% |
| award_candidate_text | k.awardcandidate | 0% | （已删除） | — |
| kaibiao_date / pingbiao_date | k 表无列 | — | bd 表 | 92% / 89% |

保留开评标结果表独有且完整率较高的列：`pingbiaotype`(95%)、`pbaddress`(99%)、`pbcontent`(19%)、候选人 1–3 名等。

## 其它宽表

- **zbggwjxxkb**：`project_*` 的 COALESCE 顺序改为 **标段表优先、公告表兜底**（projectno：bd 100% > gg 98%）。
- **zbtzsjgkb**：`project_*` 的 COALESCE 顺序改为 **标段表优先、结果表兜底**（两表项目字段完整率均为 100%，优先保证关联覆盖率）。
