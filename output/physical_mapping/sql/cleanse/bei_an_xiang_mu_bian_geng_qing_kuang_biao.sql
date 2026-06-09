-- 清洗查询: 备案项目变更情况表 (bei_an_xiang_mu_bian_geng_qing_kuang_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 项目备案信息表(及证明)【备案】
-- 主表: project_record_info | 目标: dm_lifecycle.bei_an_xiang_mu_bian_geng_qing_kuang_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.bei_an_xiang_mu_bian_geng_qing_kuang_biao; INSERT INTO dm_lifecycle.bei_an_xiang_mu_bian_geng_qing_kuang_biao
INSERT INTO dm_lifecycle.bei_an_xiang_mu_bian_geng_qing_kuang_biao (
    _etl_load_time,
    _etl_source_primary_table,
    code_assignment_date_business,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_item_name,
    change_content,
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
    'project_record_info'::text AS _etl_source_primary_table,,
    NULL::timestamp AS code_assignment_date_business,  -- 待补采/低置信: 赋码日期,
    m.project_code AS project_code,  -- 项目代码 <- PROJECT_RECORD_INFO.PROJECT_CODE,
    m.project_id AS project_id,  -- 项目主键 <- PROJECT_RECORD_INFO.PROJECT_ID,
    m.project_id AS apply_unit_name,  -- 申报单位名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.project_id AS business_item_name,  -- 事项名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    NULL::text AS change_content,  -- 待补采/低置信: 项目变更情况内容,
    m.create_time AS created_at,  -- 创建时间 <- PROJECT_RECORD_INFO.CREATE_TIME,
    NULL::varchar(100) AS created_by,  -- 待补采/低置信: 创建人,
    NULL::varchar(300) AS document_name,  -- 待补采/低置信: 文书名称,
    NULL::varchar(100) AS document_no,  -- 待补采/低置信: 文书编号,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    m.project_id AS project_name,  -- 项目名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    m.status AS record_status,  -- 记录状态 <- PROJECT_RECORD_INFO.STATUS,
    m.remark AS remark,  -- 备注 <- PROJECT_RECORD_INFO.REMARK,
    m.approve_date AS updated_at,  -- 更新时间 <- PROJECT_RECORD_INFO.APPROVE_DATE,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    m.project_id AS valid_start_date,  -- 有效期开始日期 <- PROJECT_RECORD_INFO.PROJECT_ID
FROM public.project_record_info m
-- 待补采/跳过的逻辑字段数: 12
;