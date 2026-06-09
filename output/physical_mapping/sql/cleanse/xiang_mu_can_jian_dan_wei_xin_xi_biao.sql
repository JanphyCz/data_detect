-- 清洗查询: 项目参建单位信息表 (xiang_mu_can_jian_dan_wei_xin_xi_biao)
-- 阶段: 建设实施 | 环节: 施工许可事项 | 事件: 建筑工程施工许可证
-- 主表: region_project_lerep_info | 目标: dm_lifecycle.xiang_mu_can_jian_dan_wei_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_can_jian_dan_wei_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_can_jian_dan_wei_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_can_jian_dan_wei_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_item_name,
    construction_company_name,
    created_at,
    created_by,
    design_company_name,
    document_name,
    document_no,
    epc_contractor_name,
    issue_date,
    project_name,
    record_id,
    record_status,
    remark,
    supervision_company_name,
    survey_company_name,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'region_project_lerep_info'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- REGION_PROJECT_LEREP_INFO.PROJECT_CODE,
    m.id AS project_id,  -- 项目主键 <- REGION_PROJECT_LEREP_INFO.ID,
    m.enterprise_name AS apply_unit_name,  -- 申报单位名称 <- REGION_PROJECT_LEREP_INFO.ENTERPRISE_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.name AS business_item_name,  -- 事项名称 <- REGION_PROJECT_LEREP_INFO.NAME,
    m.enterprise_id AS construction_company_name,  -- 施工单位 <- REGION_PROJECT_LEREP_INFO.ENTERPRISE_ID,
    NULL::timestamp AS created_at,  -- 待补采/低置信: 创建时间,
    NULL::varchar(100) AS created_by,  -- 待补采/低置信: 创建人,
    m.enterprise_id AS design_company_name,  -- 设计单位 <- REGION_PROJECT_LEREP_INFO.ENTERPRISE_ID,
    m.name AS document_name,  -- 文书名称 <- REGION_PROJECT_LEREP_INFO.NAME,
    m.lerep_certno AS document_no,  -- 文书编号 <- REGION_PROJECT_LEREP_INFO.LEREP_CERTNO,
    m.name AS epc_contractor_name,  -- 工程总承包单位 <- REGION_PROJECT_LEREP_INFO.NAME,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    m.enterprise_name AS project_name,  -- 项目名称 <- REGION_PROJECT_LEREP_INFO.ENTERPRISE_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    NULL::varchar(20) AS record_status,  -- 待补采/低置信: 记录状态,
    NULL::text AS remark,  -- 待补采/低置信: 备注,
    m.enterprise_id AS supervision_company_name,  -- 监理单位 <- REGION_PROJECT_LEREP_INFO.ENTERPRISE_ID,
    m.enterprise_id AS survey_company_name,  -- 勘察单位 <- REGION_PROJECT_LEREP_INFO.ENTERPRISE_ID,
    NULL::timestamp AS updated_at,  -- 待补采/低置信: 更新时间,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.region_project_lerep_info m
-- 待补采/跳过的逻辑字段数: 13
;