-- 清洗查询: 项目进度异常情况信息表 (xiang_mu_jin_du_yi_chang_qing_kuang_xin_xi_biao)
-- 阶段: 建设实施 | 环节: 项目调度 | 事件: 进度异常情况
-- 主表: investment_project_basic_info | 目标: dm_lifecycle.xiang_mu_jin_du_yi_chang_qing_kuang_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_jin_du_yi_chang_qing_kuang_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_jin_du_yi_chang_qing_kuang_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_jin_du_yi_chang_qing_kuang_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_item_name,
    created_at,
    created_by,
    document_name,
    document_no,
    issue_date,
    project_name,
    record_id,
    record_status,
    remark,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'investment_project_basic_info'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- INVESTMENT_PROJECT_BASIC_INFO.PROJECT_CODE,
    m.id AS project_id,  -- 项目主键 <- INVESTMENT_PROJECT_BASIC_INFO.ID,
    m.project_name AS apply_unit_name,  -- 申报单位名称 <- INVESTMENT_PROJECT_BASIC_INFO.PROJECT_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.project_name AS business_item_name,  -- 事项名称 <- INVESTMENT_PROJECT_BASIC_INFO.PROJECT_NAME,
    m.create_time AS created_at,  -- 创建时间 <- INVESTMENT_PROJECT_BASIC_INFO.CREATE_TIME,
    NULL::varchar(100) AS created_by,  -- 待补采/低置信: 创建人,
    j2.document_name AS document_name,  -- 文书名称 <- INFRASTRUCTURE_PROJECTS.DOCUMENT_NAME,
    m.division_code AS document_no,  -- 文书编号 <- INVESTMENT_PROJECT_BASIC_INFO.DIVISION_CODE,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    m.project_name AS project_name,  -- 项目名称 <- INVESTMENT_PROJECT_BASIC_INFO.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    NULL::varchar(20) AS record_status,  -- 待补采/低置信: 记录状态,
    NULL::text AS remark,  -- 待补采/低置信: 备注,
    m.create_time AS updated_at,  -- 更新时间 <- INVESTMENT_PROJECT_BASIC_INFO.CREATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.investment_project_basic_info m
LEFT JOIN public.infrastructure_projects j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 11
;