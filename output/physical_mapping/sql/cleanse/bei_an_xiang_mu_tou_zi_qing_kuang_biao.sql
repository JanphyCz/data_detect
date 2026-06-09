-- 清洗查询: 备案项目投资情况表 (bei_an_xiang_mu_tou_zi_qing_kuang_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 项目备案信息表(及证明)【备案】
-- 主表: zx_project_basic_info | 目标: dm_lifecycle.bei_an_xiang_mu_tou_zi_qing_kuang_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.bei_an_xiang_mu_tou_zi_qing_kuang_biao; INSERT INTO dm_lifecycle.bei_an_xiang_mu_tou_zi_qing_kuang_biao
INSERT INTO dm_lifecycle.bei_an_xiang_mu_tou_zi_qing_kuang_biao (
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
    fixed_asset_investment_amount,
    initial_working_capital_amount,
    issue_date,
    other_amount,
    project_name,
    record_id,
    record_status,
    remark,
    total_amount,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'zx_project_basic_info'::text AS _etl_source_primary_table,,
    j1.project_code AS project_code,  -- 项目代码 <- ZX_PROJECT.PROJECT_CODE,
    j1.id AS project_id,  -- 项目主键 <- ZX_PROJECT.ID,
    j1.project_name AS apply_unit_name,  -- 申报单位名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    j1.project_name AS business_item_name,  -- 事项名称 <- ZX_PROJECT.PROJECT_NAME,
    j1.create_time AS created_at,  -- 创建时间 <- ZX_PROJECT.CREATE_TIME,
    j1.create_user_id AS created_by,  -- 创建人 <- ZX_PROJECT.CREATE_USER_ID,
    j1.project_name AS document_name,  -- 文书名称 <- ZX_PROJECT.PROJECT_NAME,
    j1.serial_no AS document_no,  -- 文书编号 <- ZX_PROJECT.SERIAL_NO,
    j2.investment AS fixed_asset_investment_amount,  -- 固定资产投资(万元) <- COM_MAJOR_PLAN_TASK_PROJECT.INVESTMENT,
    j1.budget_amount AS initial_working_capital_amount,  -- 铺底流动资金(万元) <- ZX_PROJECT.BUDGET_AMOUNT,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    j1.budget_amount AS other_amount,  -- 其他(万元) <- ZX_PROJECT.BUDGET_AMOUNT,
    j1.project_name AS project_name,  -- 项目名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    NULL::varchar(20) AS record_status,  -- 待补采/低置信: 记录状态,
    j1.remark AS remark,  -- 备注 <- ZX_PROJECT.REMARK,
    j1.budget_amount AS total_amount,  -- 合计(万元) <- ZX_PROJECT.BUDGET_AMOUNT,
    j1.update_time AS updated_at,  -- 更新时间 <- ZX_PROJECT.UPDATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.zx_project_basic_info m
LEFT JOIN public.zx_project j1
       ON j1.project_code = m.project_code
LEFT JOIN public.com_major_plan_task_project j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 9
;