-- 清洗查询: 项目归属责任信息表 (xiang_mu_gui_shu_ze_ren_xin_xi_biao)
-- 阶段: 前期谋划 | 环节: 项目赋码 | 事件: 统一赋码
-- 主表: project_record_info | 目标: dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_item_name,
    contact_phone_mobile,
    created_at,
    created_by,
    document_name,
    document_no,
    issue_date,
    project_contact_name,
    project_name,
    project_tag,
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
    m.org_name AS apply_unit_name,  -- 申报单位名称 <- PROJECT_RECORD_INFO.ORG_NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    NULL::text AS attachment_desc,  -- 待补采/低置信: 附件材料说明,
    m.project_id AS business_item_name,  -- 事项名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    j2.contact_tel AS contact_phone_mobile,  -- 联系电话(手机) <- PROJECT_LEREP_INFO.CONTACT_TEL,
    m.create_time AS created_at,  -- 创建时间 <- PROJECT_RECORD_INFO.CREATE_TIME,
    m.create_time AS created_by,  -- 创建人 <- PROJECT_RECORD_INFO.CREATE_TIME,
    m.org_name AS document_name,  -- 文书名称 <- PROJECT_RECORD_INFO.ORG_NAME,
    m.project_code AS document_no,  -- 文书编号 <- PROJECT_RECORD_INFO.PROJECT_CODE,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    m.project_id AS project_contact_name,  -- 项目联系人 <- PROJECT_RECORD_INFO.PROJECT_ID,
    m.project_id AS project_name,  -- 项目名称 <- PROJECT_RECORD_INFO.PROJECT_ID,
    m.project_id AS project_tag,  -- 项目标签 <- PROJECT_RECORD_INFO.PROJECT_ID,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    m.status AS record_status,  -- 记录状态 <- PROJECT_RECORD_INFO.STATUS,
    m.remark AS remark,  -- 备注 <- PROJECT_RECORD_INFO.REMARK,
    m.create_time AS updated_at,  -- 更新时间 <- PROJECT_RECORD_INFO.CREATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    m.project_id AS valid_start_date,  -- 有效期开始日期 <- PROJECT_RECORD_INFO.PROJECT_ID
FROM public.project_record_info m
LEFT JOIN public.project_lerep_info j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 7
;