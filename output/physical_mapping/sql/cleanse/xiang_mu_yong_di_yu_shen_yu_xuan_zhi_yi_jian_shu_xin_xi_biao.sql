-- 清洗查询: 项目用地预审与选址意见书信息表 (xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 用地与选址 | 事件: 
-- 主表: project_register_apply_user | 目标: dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_id,
    apply_unit_name,
    approval_authority,
    approval_result,
    attachment_desc,
    business_item_name,
    construction_scale,
    created_at,
    created_by,
    document_name,
    document_no,
    drawing_attachment_name,
    issue_date,
    issue_date_business,
    issuing_authority,
    project_construction_basis,
    project_name,
    proposal_no,
    proposed_land_area,
    proposed_site_location,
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
    'project_register_apply_user'::text AS _etl_source_primary_table,,
    m.id AS project_id,  -- 项目主键 <- PROJECT_REGISTER_APPLY_USER.ID,
    m.name AS apply_unit_name,  -- 申报单位名称 <- PROJECT_REGISTER_APPLY_USER.NAME,
    NULL::varchar(300) AS approval_authority,  -- 待补采/低置信: 办理或审批机关,
    NULL::varchar(100) AS approval_result,  -- 待补采/低置信: 办理结果,
    j2.bsnum AS attachment_desc,  -- 附件材料说明 <- NATION_EXCHANGE_RECORD.BSNUM,
    m.name AS business_item_name,  -- 事项名称 <- PROJECT_REGISTER_APPLY_USER.NAME,
    NULL::text AS construction_scale,  -- 待补采/低置信: 拟建设规模,
    m.create_time AS created_at,  -- 创建时间 <- PROJECT_REGISTER_APPLY_USER.CREATE_TIME,
    j3.create_user_id AS created_by,  -- 创建人 <- COM_PALN_TASK.CREATE_USER_ID,
    m.name AS document_name,  -- 文书名称 <- PROJECT_REGISTER_APPLY_USER.NAME,
    NULL::varchar(100) AS document_no,  -- 待补采/低置信: 文书编号,
    m.name AS drawing_attachment_name,  -- 附图及附件名称 <- PROJECT_REGISTER_APPLY_USER.NAME,
    NULL::date AS issue_date,  -- 待补采/低置信: 发文或办结日期,
    NULL::date AS issue_date_business,  -- 待补采/低置信: 发证日期,
    NULL::varchar(300) AS issuing_authority,  -- 待补采/低置信: 发证机关,
    NULL::varchar(300) AS project_construction_basis,  -- 待补采/低置信: 项目建设依据,
    m.name AS project_name,  -- 项目名称 <- PROJECT_REGISTER_APPLY_USER.NAME,
    NULL::varchar(64) AS proposal_no,  -- 待补采/低置信: 建议书编号,
    NULL::numeric(18,4) AS proposed_land_area,  -- 待补采/低置信: 拟用地面积(含各地类明细),
    j4.location AS proposed_site_location,  -- 项目拟选位置 <- BUSINESS_PROJECT.LOCATION,
    NULL::varchar(64) AS record_id,  -- 待补采/低置信: 业务记录主键,
    j5.status AS record_status,  -- 记录状态 <- PROJECT_INSPECTION_INFO_LC.STATUS,
    m.remark AS remark,  -- 备注 <- PROJECT_REGISTER_APPLY_USER.REMARK,
    j6.update_time AS updated_at,  -- 更新时间 <- sys_enterprise.update_time,
    j7.update_user_id AS updated_by,  -- 更新人 <- AREA.UPDATE_USER_ID,
    NULL::date AS valid_end_date,  -- 待补采/低置信: 有效期结束日期,
    NULL::date AS valid_start_date,  -- 待补采/低置信: 有效期开始日期
FROM public.project_register_apply_user m
LEFT JOIN public.nation_exchange_record j2
       ON j2.project_code = m.project_code
LEFT JOIN public.com_paln_task j3
       ON j3.project_code = m.project_code
LEFT JOIN public.business_project j4
       ON j4.project_code = m.project_code
LEFT JOIN public.project_inspection_info_lc j5
       ON j5.project_code = m.project_code
LEFT JOIN public.sys_enterprise j6
       ON j6.project_code = m.project_code
LEFT JOIN public.area j7
       ON j7.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 13
;