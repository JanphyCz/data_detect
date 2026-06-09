# 物理模型映射 — Cursor Agent 深度复核包

> 生成时间: 2026-05-27 08:05 UTC  
> **用途**: 在 Cursor 对话中 @ 本文件，请 Agent（对话内 LLM）做语义/业务裁定；**不要**依赖 `TABLE_TYPE_AI_*` 等外部 API。

## 1. 质量摘要（规则引擎）

| 指标 | 值 |
|------|-----|
| 逻辑字段数 | 1159 |
| 非待补采映射占比 | 95.3% |
| 高置信(≥78%)字段占比 | 15.2% |
| 主表字段集中度 | 64.6% |
| 待复核项总数 | 1032 |
| P0 项 | 495 |
| 删除-待确认 / 补充-待确认 | 11 / 1367 |

## 2. 主表竞争（需 Agent 裁定）

- **项目用地预审与选址意见书信息表** | 当前主表: `PROJECT_REGISTER_APPLY_USER` (row_count=3837, 字段覆盖率=0.4465)
  - 候选: `PROJECT_REGISTER_APPLY_USER` score=None row_count=3837 coverage=None
  - 候选: `sys_enterprise` score=None row_count=1920 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
- **建设工程规划许可证信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5179)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **建设用地规划许可证信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.3694)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **项目用地预审与选址意见书信息表** | 当前主表: `PROJECT_RECORD_INFO` (row_count=259321, 字段覆盖率=1.0)
  - 候选: `PROJECT_RECORD_INFO` score=None row_count=259321 coverage=None
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `PROJECT_INFO` score=None row_count=940503 coverage=None
- **项目用地预审与选址意见书信息表** | 当前主表: `PROJECT_REGISTER_APPLY_USER` (row_count=3837, 字段覆盖率=0.835)
  - 候选: `PROJECT_REGISTER_APPLY_USER` score=None row_count=3837 coverage=None
  - 候选: `ZX_INDUSTRY_UNIT_MAPPING` score=None row_count=1313 coverage=None
  - 候选: `INDUSTRY_UNIT_MAPPING` score=None row_count=477 coverage=None
- **初步设计批复信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.3698)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **备案企业基本情况表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.427)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `PROJECT_LEREP_INFO` score=None row_count=1979591 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
- **备案项目单位声明表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5415)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **备案项目投资情况表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.4716)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `COM_MAJOR_PLAN_TASK_PROJECT` score=None row_count=34404 coverage=None
- **项目基本信息表** | 当前主表: `PROJECT_INFO` (row_count=940503, 字段覆盖率=0.5686)
  - 候选: `PROJECT_INFO` score=None row_count=940503 coverage=None
  - 候选: `REGION_APPLY_PROJECT_INFO` score=None row_count=645457 coverage=None
  - 候选: `PROJECT_INFO` score=None row_count=644436 coverage=None
- **项目备案证明信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5029)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **项目申请报告核准信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5179)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **资金申请报告审批信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5179)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **勘察设计招投标信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5179)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **施工招标中标结果公示信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.4742)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `REGION_PROJECT_LEREP_INFO` score=None row_count=1380414 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
- **施工招标公告信息表** | 当前主表: `PROJECT_DOC_INFO` (row_count=25819, 字段覆盖率=0.3335)
  - 候选: `PROJECT_DOC_INFO` score=None row_count=25819 coverage=None
  - 候选: `BUSINESS_PROJECT` score=None row_count=21764 coverage=None
  - 候选: `cg_biaoduaninfo` score=None row_count=31512 coverage=None
- **施工招标投标文件信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.4039)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `PROJECT_RECORD_INFO` score=None row_count=354476 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
- **施工监理中标结果公示信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.4662)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **施工监理投标文件信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.4441)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **施工监理招标公告信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.3598)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `PROJECT_LEREP_INFO` score=None row_count=1979591 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
- **项目主体招投标信息表** | 当前主表: `ZX_PROJECT_BASIC_INFO` (row_count=301363, 字段覆盖率=0.5179)
  - 候选: `ZX_PROJECT_BASIC_INFO` score=None row_count=301363 coverage=None
  - 候选: `ZX_PROJECT` score=None row_count=19669 coverage=None
  - 候选: `ZX_FEEDBACK_LIST` score=None row_count=1374 coverage=None
- **人防审核信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.5009)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **建筑工程施工许可证信息表** | 当前主表: `PROJECT_LEREP_INFO` (row_count=1979591, 字段覆盖率=0.3606)
  - 候选: `PROJECT_LEREP_INFO` score=None row_count=1979591 coverage=None
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **项目参建单位信息表** | 当前主表: `REGION_PROJECT_LEREP_INFO` (row_count=1380414, 字段覆盖率=0.5991)
  - 候选: `REGION_PROJECT_LEREP_INFO` score=None row_count=1380414 coverage=None
  - 候选: `PROJECT_LEREP_INFO` score=None row_count=1979591 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **施工图审查信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.5009)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **消防审核确认信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.5009)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **节能审查信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.5009)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **项目资金下达与使用信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.4664)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **项目进度异常情况信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.5009)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **项目进度监测与调度信息表** | 当前主表: `INVESTMENT_PROJECT_BASIC_INFO` (row_count=14902, 字段覆盖率=0.5009)
  - 候选: `INVESTMENT_PROJECT_BASIC_INFO` score=None row_count=14902 coverage=None
  - 候选: `INFRASTRUCTURE_PROJECTS` score=None row_count=1775 coverage=None
  - 候选: `sys_indicator` score=None row_count=10 coverage=None
- **项目后评价信息表** | 当前主表: `PROJECT_BATCH_SAVE` (row_count=8553, 字段覆盖率=0.5012)
  - 候选: `PROJECT_BATCH_SAVE` score=None row_count=8553 coverage=None
  - 候选: `PROJECT_FUNDS_PAY_INFO` score=None row_count=11415 coverage=None
  - 候选: `PROJECT_CHECK_INFO` score=None row_count=1 coverage=None
- **竣工验收备案信息表** | 当前主表: `PROJECT_RECORD_INFO` (row_count=354476, 字段覆盖率=0.4626)
  - 候选: `PROJECT_RECORD_INFO` score=None row_count=354476 coverage=None
  - 候选: `PROJECT_FUNDS_PAY_INFO` score=None row_count=11415 coverage=None
  - 候选: `PROJECT_CHECK_INFO` score=None row_count=1 coverage=None

## 3. P0 待复核样本

| 逻辑表 | 逻辑字段 | 实体主表 | 推荐物理表.字段 | 置信度 | 说明 |
|--------|----------|----------|-----------------|--------|------|
| 项目归属责任信息表 | 项目代码 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_CODE | 75.95 | 语义高度接近；代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 项目主键 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 86.22 | 语义高度接近；代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目归属责任信息表 | 申报单位名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ORG_NAME | 59.19 | 类型兼容；代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 办理或审批机关 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 58.99 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 办理结果 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 58.99 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 附件材料说明 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 58.99 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 事项名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 62.65 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目归属责任信息表 | 联系电话(手机) | PROJECT_RECORD_INFO | PROJECT_LEREP_INFO.CONTACT_TEL | 60.22 | 语义可解释匹配；类型兼容；代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 创建时间 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.CREATE_TIME | 72.75 | 语义可解释匹配；代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 创建人 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.CREATE_TIME | 64.18 | 代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 文书名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ORG_NAME | 61.18 | 类型兼容；代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 文书编号 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_CODE | 60.39 | 代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 发文或办结日期 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 58.99 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 项目联系人 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 66.54 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目归属责任信息表 | 项目名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 67.65 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目归属责任信息表 | 项目标签 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 67.65 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目归属责任信息表 | 业务记录主键 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 81.27 | 语义高度接近；代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 记录状态 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.STATUS | 77.39 | 语义高度接近；类型兼容；代码探查:STANDARD_CODE |
| 项目归属责任信息表 | 备注 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.REMARK | 78.8 | 语义高度接近；类型兼容；代码探查:FREE_TEXT_FIELD |
| 项目归属责任信息表 | 更新时间 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.CREATE_TIME | 62.75 | 代码探查:HIGH_ENUM_CODE |
| 项目归属责任信息表 | 更新人 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 58.99 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 有效期结束日期 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 81.27 | 语义高度接近；代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目归属责任信息表 | 有效期开始日期 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 57.66 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目批复概要信息表 | 项目代码 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_CODE | 76.14 | 语义高度接近；代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 项目主键 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 86.41 | 语义高度接近；代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目批复概要信息表 | 申报单位名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ORG_NAME | 59.38 | 类型兼容；代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 办理或审批机关 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 59.18 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 办理结果 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 59.18 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 附件材料说明 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 59.18 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 事项名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 62.85 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目批复概要信息表 | 创建时间 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.CREATE_TIME | 72.94 | 语义可解释匹配；代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 创建人 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.CREATE_TIME | 64.38 | 代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 文书名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ORG_NAME | 61.38 | 类型兼容；代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 文书编号 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_CODE | 60.58 | 代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 发文或办结日期 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 59.18 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 项目审批(核准、备案)类型 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 62.55 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目批复概要信息表 | 项目名称 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 67.85 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目批复概要信息表 | 业务记录主键 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 81.46 | 语义高度接近；代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 记录状态 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.STATUS | 77.58 | 语义高度接近；类型兼容；代码探查:STANDARD_CODE |
| 项目批复概要信息表 | 备注 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.REMARK | 78.99 | 语义高度接近；类型兼容；代码探查:FREE_TEXT_FIELD |
| 项目批复概要信息表 | 更新时间 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.CREATE_TIME | 62.95 | 代码探查:HIGH_ENUM_CODE |
| 项目批复概要信息表 | 更新人 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 59.18 | 代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 有效期结束日期 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.ID | 81.46 | 语义高度接近；代码探查:LOGICAL_PRIMARY_KEY_FIELD |
| 项目批复概要信息表 | 有效期开始日期 | PROJECT_RECORD_INFO | PROJECT_RECORD_INFO.PROJECT_ID | 57.85 | 代码探查:LOGICAL_FOREIGN_KEY_FIELD |
| 项目投资信息表 | 办理或审批机关 | COM_RESERVE_PLAN_TASK_PROJECT | COM_PROJECT_INFO.APPROVAL_AUTHORITY | 58.45 | 语义高度接近；类型兼容；代码探查:EMPTY_FIELD |

## 4. P1 待复核样本（节选）

| 逻辑表 | 逻辑字段 | 推荐物理表.字段 | 置信度 |
|--------|----------|-----------------|--------|
| 项目基本信息表 | 项目法人社会统一信用代码 | DC_PROJECT.LEREP_CERTNO | 63.51 |
| 项目基本信息表 | 竣工年月 | DC_PROJECT.PROJECT_CODE | 59.16 |
| 项目基本信息表 | 开工年月 | DC_PROJECT.PROJECT_CODE | 59.16 |
| 项目基本信息表 | 项目法人(或主管部门) | DC_PROJECT.PROJECT_CODE | 64.49 |
| 项目基本信息表 | 登记注册类型 | DC_PROJECT.UNITREGISTREGIS_TYPE | 69.9 |
| 项目基本信息表 | 项目单位隶属层级 | DC_PROJECT.SEQ_ID | 68.49 |
| 项目投资信息表 | 申报单位名称 | COM_RESERVE_PLAN_TASK_PROJECT.ENTERPRISE_NAME | 58.94 |
| 项目投资信息表 | 办理结果 | COM_RESERVE_PLAN_TASK_PROJECT.MANAGE_CODE | 58.17 |
| 项目投资信息表 | 附件材料说明 | COM_RESERVE_PLAN_TASK_PROJECT.ID | 56.39 |
| 项目投资信息表 | 银行贷款 | COM_RESERVE_PLAN_TASK_PROJECT.BANK_FUNDS | 70.19 |
| 项目投资信息表 | 事项名称 | COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_NAME | 65.2 |
| 项目投资信息表 | 中央预算内资金 | COM_RESERVE_PLAN_TASK_PROJECT.CENTRAL_FUNDS | 67.8 |
| 项目投资信息表 | 创建时间 | COM_RESERVE_PLAN_TASK_PROJECT.END_YEAR | 63.53 |
| 项目投资信息表 | 创建人 | COM_RESERVE_PLAN_TASK_PROJECT.CREATE_USER_ID | 64.51 |
| 项目投资信息表 | 币种代码 | COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_CODE | 63.72 |
| 项目投资信息表 | 文书名称 | COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_NAME | 60.2 |
| 项目投资信息表 | 文书编号 | COM_RESERVE_PLAN_TASK_PROJECT.GJ_REPLY_NO_FEASIBILITY | 56.87 |
| 项目投资信息表 | 资金来源说明 | COM_RESERVE_PLAN_TASK_PROJECT.AREA_CODE | 60.39 |
| 项目投资信息表 | 发文或办结日期 | COM_RESERVE_PLAN_TASK_PROJECT.APPLY_DATE | 56.04 |
| 项目投资信息表 | 地方财政资金 | COM_RESERVE_PLAN_TASK_PROJECT.PLACE_FUNDS | 71.85 |
| 项目投资信息表 | 记录状态 | COM_RESERVE_PLAN_TASK_PROJECT.COUNTY_STATUS | 60.13 |
| 项目投资信息表 | 备注 | COM_RESERVE_PLAN_TASK_PROJECT.SOURCE_PROJECT_ID | 61.34 |
| 项目投资信息表 | 自筹资金 | COM_RESERVE_PLAN_TASK_PROJECT.OWN_FUNDS | 65.2 |
| 项目投资信息表 | 总投资(万元) | COM_RESERVE_PLAN_TASK_PROJECT.INVESTMENT | 68.19 |
| 项目投资信息表 | 更新时间 | COM_RESERVE_PLAN_TASK_PROJECT.UPDATE_TIME | 70.19 |

## 5. 关系枢纽表（Top）

- `TBL-20260419-C6D650CC` hub_score=4.5094
- `TBL-20260403-C090A71C` hub_score=3.4212
- `TBL-20260403-6F4B5D7F` hub_score=1.0747
- `TBL-20260403-B94B792F` hub_score=0.7254
- `TBL-20260403-A218143E` hub_score=0.6449
- `TBL-20260419-3413C46A` hub_score=0.5837
- `TBL-20260419-1F208657` hub_score=0.4626
- `TBL-20260419-E9EE0F98` hub_score=0.4456

## 7. 请 Agent 输出的交付物

1. **Markdown 复核报告**（覆盖：总体结论、表级映射合理性、字段完整性、模型变更建议、P0 人工项）→ 建议写入 `output/物理模型映射-复核报告-Agent.md`
2. **主表裁定表**（仅 disputed 实体）：推荐 `primary_table_id`、理由、置信度
3. **字段纠正清单**（仅明显误映射）：逻辑表/字段 → 建议物理表.字段
4. 若需回写 Excel，说明应改的 Sheet 行键（逻辑表+逻辑字段）

## 8. 参考文件路径

- 终版 Excel: `D:\Thinvent\02_DataDetection_V\02_DataDetection\output\项目全生命周期-物理模型映射.xlsx`
- 规则初版: `D:\Thinvent\02_DataDetection_V\02_DataDetection\output\项目全生命周期-物理模型映射-规则初版.xlsx`
- 待复核 CSV: `D:\Thinvent\02_DataDetection_V\02_DataDetection\output\物理模型映射-待复核清单.csv`
- 表级评分: `D:\Thinvent\02_DataDetection_V\02_DataDetection\output\physical_mapping\intermediate\03_table_scores.json`
- 主表元数据: `D:\Thinvent\02_DataDetection_V\02_DataDetection\output\physical_mapping\intermediate\03_primary_tables.json`