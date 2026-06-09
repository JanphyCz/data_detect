-- 清洗查询: 项目整体竣工验收信息表 (xiang_mu_zheng_ti_jun_gong_yan_shou_xin_xi_biao)
-- 阶段: 竣工投产 | 环节: 项目竣工验收 | 事件: 项目整体竣工验收
-- 主表: project_batch_save | 目标: dm_lifecycle.xiang_mu_zheng_ti_jun_gong_yan_shou_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_zheng_ti_jun_gong_yan_shou_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_zheng_ti_jun_gong_yan_shou_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_zheng_ti_jun_gong_yan_shou_xin_xi_biao (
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
    'project_batch_save'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- PROJECT_BATCH_SAVE.PROJECT_CODE,
    m.id AS project_id,  -- 项目主键 <- PROJECT_BATCH_SAVE.ID,
    m.org_name AS apply_unit_name,  -- 申报单位名称 <- PROJECT_BATCH_SAVE.ORG_NAME,
    m.business_id AS approval_authority,  -- 办理或审批机关 <- PROJECT_BATCH_SAVE.BUSINESS_ID,
    m.business_id AS approval_result,  -- 办理结果 <- PROJECT_BATCH_SAVE.BUSINESS_ID,
    m.business_id AS attachment_desc,  -- 附件材料说明 <- PROJECT_BATCH_SAVE.BUSINESS_ID,
    m.item_name AS business_item_name,  -- 事项名称 <- PROJECT_BATCH_SAVE.ITEM_NAME,
    m.create_time AS created_at,  -- 创建时间 <- PROJECT_BATCH_SAVE.CREATE_TIME,
    m.create_time AS created_by,  -- 创建人 <- PROJECT_BATCH_SAVE.CREATE_TIME,
    m.apply_subject AS document_name,  -- 文书名称 <- PROJECT_BATCH_SAVE.APPLY_SUBJECT,
    m.business_id AS document_no,  -- 文书编号 <- PROJECT_BATCH_SAVE.BUSINESS_ID,
    m.business_id AS issue_date,  -- 发文或办结日期 <- PROJECT_BATCH_SAVE.BUSINESS_ID,
    m.project_name AS project_name,  -- 项目名称 <- PROJECT_BATCH_SAVE.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    j2.status AS record_status,  -- 记录状态 <- PROJECT_RECORD_INFO.STATUS,
    m.remark AS remark,  -- 备注 <- PROJECT_BATCH_SAVE.REMARK,
    m.create_time AS updated_at,  -- 更新时间 <- PROJECT_BATCH_SAVE.CREATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    m.business_id AS valid_start_date,  -- 有效期开始日期 <- PROJECT_BATCH_SAVE.BUSINESS_ID
FROM public.project_batch_save m
LEFT JOIN public.project_record_info j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 3
;