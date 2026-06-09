-- 清洗查询: 项目投资信息表 (xiang_mu_tou_zi_xin_xi_biao)
-- 阶段: 前期谋划 | 环节: 项目赋码 | 事件: 统一赋码
-- 主表: com_reserve_plan_task_project | 目标: dm_lifecycle.xiang_mu_tou_zi_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_tou_zi_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_tou_zi_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_tou_zi_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    bank_loan_amount,
    business_item_name,
    central_budget_amount,
    created_at,
    created_by,
    currency_code,
    document_name,
    document_no,
    fund_source_desc,
    issue_date,
    local_budget_amount,
    project_name,
    record_id,
    record_status,
    remark,
    self_raised_amount,
    total_investment_amount,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'com_reserve_plan_task_project'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_CODE,
    m.id AS project_id,  -- 项目主键 <- COM_RESERVE_PLAN_TASK_PROJECT.ID,
    m.enterprise_name AS apply_unit_name,  -- 申报单位名称 <- COM_RESERVE_PLAN_TASK_PROJECT.ENTERPRISE_NAME,
    j2.approval_authority AS approval_authority,  -- 办理或审批机关 <- COM_PROJECT_INFO.APPROVAL_AUTHORITY,
    m.manage_code AS approval_result,  -- 办理结果 <- COM_RESERVE_PLAN_TASK_PROJECT.MANAGE_CODE,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.bank_funds AS bank_loan_amount,  -- 银行贷款 <- COM_RESERVE_PLAN_TASK_PROJECT.BANK_FUNDS,
    m.project_name AS business_item_name,  -- 事项名称 <- COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_NAME,
    m.central_funds AS central_budget_amount,  -- 中央预算内资金 <- COM_RESERVE_PLAN_TASK_PROJECT.CENTRAL_FUNDS,
    m.end_year AS created_at,  -- 创建时间 <- COM_RESERVE_PLAN_TASK_PROJECT.END_YEAR,
    m.create_user_id AS created_by,  -- 创建人 <- COM_RESERVE_PLAN_TASK_PROJECT.CREATE_USER_ID,
    m.project_code AS currency_code,  -- 币种代码 <- COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_CODE,
    m.project_name AS document_name,  -- 文书名称 <- COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_NAME,
    m.gj_reply_no_feasibility AS document_no,  -- 文书编号 <- COM_RESERVE_PLAN_TASK_PROJECT.GJ_REPLY_NO_FEASIBILITY,
    m.area_code AS fund_source_desc,  -- 资金来源说明 <- COM_RESERVE_PLAN_TASK_PROJECT.AREA_CODE,
    m.apply_date AS issue_date,  -- 发文或办结日期 <- COM_RESERVE_PLAN_TASK_PROJECT.APPLY_DATE,
    m.place_funds AS local_budget_amount,  -- 地方财政资金 <- COM_RESERVE_PLAN_TASK_PROJECT.PLACE_FUNDS,
    m.project_name AS project_name,  -- 项目名称 <- COM_RESERVE_PLAN_TASK_PROJECT.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    m.county_status AS record_status,  -- 记录状态 <- COM_RESERVE_PLAN_TASK_PROJECT.COUNTY_STATUS,
    m.source_project_id AS remark,  -- 备注 <- COM_RESERVE_PLAN_TASK_PROJECT.SOURCE_PROJECT_ID,
    m.own_funds AS self_raised_amount,  -- 自筹资金 <- COM_RESERVE_PLAN_TASK_PROJECT.OWN_FUNDS,
    m.investment AS total_investment_amount,  -- 总投资(万元) <- COM_RESERVE_PLAN_TASK_PROJECT.INVESTMENT,
    m.update_time AS updated_at,  -- 更新时间 <- COM_RESERVE_PLAN_TASK_PROJECT.UPDATE_TIME,
    m.update_user_id AS updated_by,  -- 更新人 <- COM_RESERVE_PLAN_TASK_PROJECT.UPDATE_USER_ID,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    m.tj_code AS valid_start_date,  -- 有效期开始日期 <- COM_RESERVE_PLAN_TASK_PROJECT.TJ_CODE
FROM public.com_reserve_plan_task_project m
LEFT JOIN public.com_project_info j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 3
;