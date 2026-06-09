-- 清洗查询: 项目后评价信息表 (xiang_mu_hou_ping_jia_xin_xi_biao)
-- 阶段: 竣工投产 | 环节: 后评价 | 事件: 项目后评价
-- 主表: project_batch_save | 目标: dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    benefit_assessment,
    business_item_name,
    created_at,
    created_by,
    document_name,
    document_no,
    evaluation_date,
    evaluation_org_name,
    evaluation_result,
    issue_date,
    problem_summary,
    project_name,
    record_id,
    record_status,
    rectification_suggestion,
    remark,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'project_batch_save'::text AS _etl_source_primary_table,,
    j1.project_code AS project_code,  -- 项目代码 <- PROJECT_FUNDS_PAY_INFO.PROJECT_CODE,
    j1.id AS project_id,  -- 项目主键 <- PROJECT_FUNDS_PAY_INFO.ID,
    j1.budget_unit_name AS apply_unit_name,  -- 申报单位名称 <- PROJECT_FUNDS_PAY_INFO.BUDGET_UNIT_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    NULL::text AS benefit_assessment,  -- 待补采/低置信: 效益评价,
    m.item_name AS business_item_name,  -- 事项名称 <- PROJECT_BATCH_SAVE.ITEM_NAME,
    j1.create_time AS created_at,  -- 创建时间 <- PROJECT_FUNDS_PAY_INFO.CREATE_TIME,
    NULL::varchar(100) AS created_by,  -- 待补采/低置信: 创建人,
    j1.engineering_name AS document_name,  -- 文书名称 <- PROJECT_FUNDS_PAY_INFO.ENGINEERING_NAME,
    j1.local_doc_no AS document_no,  -- 文书编号 <- PROJECT_FUNDS_PAY_INFO.LOCAL_DOC_NO,
    NULL::date AS evaluation_date,  -- 待补采/低置信: 评价日期,
    m.org_name AS evaluation_org_name,  -- 评价机构 <- PROJECT_BATCH_SAVE.ORG_NAME,
    NULL::text AS evaluation_result,  -- 待补采/低置信: 评价结论,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    NULL::text AS problem_summary,  -- 待补采/低置信: 问题总结,
    m.project_name AS project_name,  -- 项目名称 <- PROJECT_BATCH_SAVE.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    j1.validity_flag AS record_status,  -- 记录状态 <- PROJECT_FUNDS_PAY_INFO.VALIDITY_FLAG,
    NULL::text AS rectification_suggestion,  -- 待补采/低置信: 整改建议,
    m.remark AS remark,  -- 备注 <- PROJECT_BATCH_SAVE.REMARK,
    j1.update_time AS updated_at,  -- 更新时间 <- PROJECT_FUNDS_PAY_INFO.UPDATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.project_batch_save m
LEFT JOIN public.project_funds_pay_info j1
       ON j1.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 14
;