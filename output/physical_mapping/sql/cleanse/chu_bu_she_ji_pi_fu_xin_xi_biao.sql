-- 清洗查询: 初步设计批复信息表 (chu_bu_she_ji_pi_fu_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 初步设计【审批】
-- 主表: zx_project_basic_info | 目标: dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao; INSERT INTO dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao
INSERT INTO dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    approval_target,
    approval_valid_period,
    attachment_desc,
    business_item_name,
    construction_content_scale,
    construction_location,
    construction_period_days,
    construction_scale,
    construction_unit_name,
    created_at,
    created_by,
    doc_no,
    document_name,
    document_no,
    engineering_design,
    issue_date,
    issue_date_business,
    issuing_unit,
    project_estimate_amount,
    project_name,
    record_id,
    record_status,
    remark,
    total_investment_fund_source_amount_estimate,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'zx_project_basic_info'::text AS _etl_source_primary_table,,
    j1.project_code AS project_code,  -- 项目统一代码/项目代码 <- ZX_PROJECT.PROJECT_CODE,
    j1.id AS project_id,  -- 项目主键 <- ZX_PROJECT.ID,
    j1.project_name AS apply_unit_name,  -- 申报单位名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::varchar(300) AS approval_target,  -- 待补采/低置信: 批复对象,
    NULL::varchar(300) AS approval_valid_period,  -- 待补采/低置信: 批复有效期,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    j1.project_name AS business_item_name,  -- 事项名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::text AS construction_content_scale,  -- 待补采/低置信: 建设内容和建设规模/建设内容及规模,
    j1.project_code AS construction_location,  -- 建设地点/项目建设地点 <- ZX_PROJECT.PROJECT_CODE,
    NULL::varchar(300) AS construction_period_days,  -- 待补采/低置信: 建设工期,
    NULL::text AS construction_scale,  -- 待补采/低置信: 建设规模,
    j1.tenderer_name AS construction_unit_name,  -- 建设单位 <- ZX_PROJECT.TENDERER_NAME,
    j1.create_time AS created_at,  -- 创建时间 <- ZX_PROJECT.CREATE_TIME,
    j1.create_user_id AS created_by,  -- 创建人 <- ZX_PROJECT.CREATE_USER_ID,
    j1.serial_no AS doc_no,  -- 发文字号 <- ZX_PROJECT.SERIAL_NO,
    j1.project_name AS document_name,  -- 文书名称 <- ZX_PROJECT.PROJECT_NAME,
    j1.serial_no AS document_no,  -- 文书编号 <- ZX_PROJECT.SERIAL_NO,
    NULL::varchar(300) AS engineering_design,  -- 待补采/低置信: 工程设计,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    NULL::date AS issue_date_business,  -- 待补采/低置信: 印发日期,
    NULL::varchar(300) AS issuing_unit,  -- 待补采/低置信: 印发单位,
    NULL::varchar(300) AS project_estimate_amount,  -- 待补采/低置信: 工程概算/概算,
    j1.project_name AS project_name,  -- 项目名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    NULL::varchar(20) AS record_status,  -- 待补采/低置信: 记录状态,
    j1.remark AS remark,  -- 备注 <- ZX_PROJECT.REMARK,
    NULL::numeric(18,2) AS total_investment_fund_source_amount_estimate,  -- 待补采/低置信: 总投资及资金来源/概算总投资及资金来源,
    j1.update_time AS updated_at,  -- 更新时间 <- ZX_PROJECT.UPDATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.zx_project_basic_info m
LEFT JOIN public.zx_project j1
       ON j1.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 19
;