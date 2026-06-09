-- 清洗查询: 备案企业基本情况表 (bei_an_qi_ye_ji_ben_qing_kuang_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 项目备案信息表(及证明)【备案】
-- 主表: zx_project_basic_info | 目标: dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao; INSERT INTO dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao
INSERT INTO dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_item_name,
    contact_phone,
    created_at,
    created_by,
    document_name,
    document_no,
    enterprise_registration_type_code,
    issue_date,
    legal_person_code,
    legal_representative,
    postal_code,
    project_name,
    project_unit_name,
    record_id,
    record_status,
    registered_capital_amount,
    remark,
    unit_address,
    updated_at,
    updated_by,
    valid_end_date,
    valid_start_date
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'zx_project_basic_info'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- ZX_PROJECT_BASIC_INFO.PROJECT_CODE,
    m.id AS project_id,  -- 项目主键 <- ZX_PROJECT_BASIC_INFO.ID,
    m.reporting_unit AS apply_unit_name,  -- 申报单位名称 <- ZX_PROJECT_BASIC_INFO.REPORTING_UNIT,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.project_name AS business_item_name,  -- 事项名称 <- ZX_PROJECT_BASIC_INFO.PROJECT_NAME,
    j2.contact_tel AS contact_phone,  -- 联系电话 <- PROJECT_LEREP_INFO.CONTACT_TEL,
    m.create_time AS created_at,  -- 创建时间 <- ZX_PROJECT_BASIC_INFO.CREATE_TIME,
    m.create_user_id AS created_by,  -- 创建人 <- ZX_PROJECT_BASIC_INFO.CREATE_USER_ID,
    m.section_name AS document_name,  -- 文书名称 <- ZX_PROJECT_BASIC_INFO.SECTION_NAME,
    NULL::varchar(100) AS document_no,  -- 待补采/低置信: 文书编号,
    NULL::varchar(50) AS enterprise_registration_type_code,  -- 待补采/低置信: 企业登记注册类型,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    m.region_code AS legal_person_code,  -- 法人代码 <- ZX_PROJECT_BASIC_INFO.REGION_CODE,
    m.project_code AS legal_representative,  -- 法人代表 <- ZX_PROJECT_BASIC_INFO.PROJECT_CODE,
    m.region_code AS postal_code,  -- 邮政编码 <- ZX_PROJECT_BASIC_INFO.REGION_CODE,
    m.project_name AS project_name,  -- 项目名称 <- ZX_PROJECT_BASIC_INFO.PROJECT_NAME,
    m.project_name AS project_unit_name,  -- 项目单位名称 <- ZX_PROJECT_BASIC_INFO.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    NULL::varchar(20) AS record_status,  -- 待补采/低置信: 记录状态,
    m.tender_amount AS registered_capital_amount,  -- 注册资金(万元) <- ZX_PROJECT_BASIC_INFO.TENDER_AMOUNT,
    m.remark AS remark,  -- 备注 <- ZX_PROJECT_BASIC_INFO.REMARK,
    m.reporting_unit AS unit_address,  -- 单位地址 <- ZX_PROJECT_BASIC_INFO.REPORTING_UNIT,
    m.create_time AS updated_at,  -- 更新时间 <- ZX_PROJECT_BASIC_INFO.CREATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.zx_project_basic_info m
LEFT JOIN public.project_lerep_info j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 11
;