-- 清洗查询: 建设用地规划许可证信息表 (jian_she_yong_di_gui_hua_xu_ke_zheng_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 用地与选址 | 事件: 建设用地规划许可证
-- 主表: zx_project_basic_info | 目标: dm_lifecycle.jian_she_yong_di_gui_hua_xu_ke_zheng_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.jian_she_yong_di_gui_hua_xu_ke_zheng_xin_xi_biao; INSERT INTO dm_lifecycle.jian_she_yong_di_gui_hua_xu_ke_zheng_xin_xi_biao
INSERT INTO dm_lifecycle.jian_she_yong_di_gui_hua_xu_ke_zheng_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_date,
    business_item_name,
    construction_scale,
    created_at,
    created_by,
    doc_no,
    document_name,
    document_no,
    drawing_attachment_name,
    issue_date,
    issuing_authority,
    land_acquisition_method,
    land_approval_authority,
    land_approval_doc_no,
    land_area,
    land_location,
    land_purpose,
    land_use_unit,
    project_name,
    record_id,
    record_status,
    remark,
    updated_at,
    updated_by,
    valid_date_business,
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
    NULL::timestamp AS business_date,  -- 待补采/低置信: 日期,
    j1.project_name AS business_item_name,  -- 事项名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::text AS construction_scale,  -- 待补采/低置信: 建设规模,
    j1.create_time AS created_at,  -- 创建时间 <- ZX_PROJECT.CREATE_TIME,
    j1.create_user_id AS created_by,  -- 创建人 <- ZX_PROJECT.CREATE_USER_ID,
    j1.serial_no AS doc_no,  -- 发文字号 <- ZX_PROJECT.SERIAL_NO,
    j1.project_name AS document_name,  -- 文书名称 <- ZX_PROJECT.PROJECT_NAME,
    j1.serial_no AS document_no,  -- 文书编号 <- ZX_PROJECT.SERIAL_NO,
    j1.project_name AS drawing_attachment_name,  -- 附图及附件名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    NULL::varchar(300) AS issuing_authority,  -- 待补采/低置信: 发证机关,
    NULL::varchar(300) AS land_acquisition_method,  -- 待补采/低置信: 土地取得方式,
    NULL::varchar(300) AS land_approval_authority,  -- 待补采/低置信: 批准用地机关,
    j1.approval_number_sp AS land_approval_doc_no,  -- 批准用地文号 <- ZX_PROJECT.APPROVAL_NUMBER_SP,
    NULL::numeric(18,4) AS land_area,  -- 待补采/低置信: 用地面积,
    NULL::varchar(300) AS land_location,  -- 待补采/低置信: 用地位置,
    NULL::varchar(300) AS land_purpose,  -- 待补采/低置信: 土地用途,
    NULL::varchar(300) AS land_use_unit,  -- 待补采/低置信: 用地单位,
    j1.project_name AS project_name,  -- 项目名称 <- ZX_PROJECT.PROJECT_NAME,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    NULL::varchar(20) AS record_status,  -- 待补采/低置信: 记录状态,
    j1.remark AS remark,  -- 备注 <- ZX_PROJECT.REMARK,
    j1.update_time AS updated_at,  -- 更新时间 <- ZX_PROJECT.UPDATE_TIME,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人,
    NULL::date AS valid_date_business,  -- 待补采/低置信: 有效日期,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.zx_project_basic_info m
LEFT JOIN public.zx_project j1
       ON j1.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 19
;