-- 清洗查询: 竣工验收备案信息表 (jun_gong_yan_shou_bei_an_xin_xi_biao)
-- 阶段: 竣工投产 | 环节: 项目竣工验收 | 事件: 竣工验收备案
-- 主表: project_record_info | 目标: dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao; INSERT INTO dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao
INSERT INTO dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    acceptance_org_name,
    acceptance_result,
    apply_unit_name,
    approval_authority,
    approval_result,
    asset_handover_status,
    attachment_desc,
    business_item_name,
    created_at,
    created_by,
    document_name,
    document_no,
    final_account_amount,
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
    m.project_code AS project_code,  -- 项目代码 <- PROJECT_RECORD_INFO.PROJECT_CODE,
    m.project_id AS project_id,  -- 项目主键 <- PROJECT_RECORD_INFO.PROJECT_ID,
    m.org_name AS acceptance_org_name,  -- 验收组织单位 <- PROJECT_RECORD_INFO.ORG_NAME,
    NULL::varchar(100) AS acceptance_result,  -- 待补采/低置信: 验收结论,
    m.org_name AS apply_unit_name,  -- 申报单位名称 <- PROJECT_RECORD_INFO.ORG_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    m.status AS asset_handover_status,  -- 资产移交状态 <- PROJECT_RECORD_INFO.STATUS,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.project_id AS business_item_name,  -- 事项名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    m.create_time AS created_at,  -- 创建时间 <- PROJECT_RECORD_INFO.CREATE_TIME,
    m.create_time AS created_by,  -- 创建人 <- PROJECT_RECORD_INFO.CREATE_TIME,
    m.org_name AS document_name,  -- 文书名称 <- PROJECT_RECORD_INFO.ORG_NAME,
    m.project_code AS document_no,  -- 文书编号 <- PROJECT_RECORD_INFO.PROJECT_CODE,
    NULL::numeric(18,2) AS final_account_amount,  -- 待补采/低置信: 竣工决算金额,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    m.project_id AS project_name,  -- 项目名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    m.status AS record_status,  -- 记录状态 <- PROJECT_RECORD_INFO.STATUS,
    m.remark AS remark,  -- 备注 <- PROJECT_RECORD_INFO.REMARK,
    m.create_time AS updated_at,  -- 更新时间 <- PROJECT_RECORD_INFO.CREATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.project_record_info m
-- 待补采/跳过的逻辑字段数: 10
;