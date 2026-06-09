-- 清洗查询: 项目基本信息表 (立项事项_xiang_mu_ji_ben_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 项目备案信息表(及证明)【备案】
-- 主表: project_info | 目标: dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    project_id,
    construction_content_scale,
    construction_start_end_year,
    created_at,
    created_by,
    data_source_id,
    industry_code,
    new_land_acquisition_area,
    project_building_area,
    project_capital_amount,
    project_name,
    project_total_land_area,
    proposed_construction_address,
    record_status,
    source_project_id,
    source_system_code,
    updated_at,
    updated_by
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'project_info'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- PROJECT_INFO.PROJECT_CODE,
    j2.id AS project_id,  -- 项目主键 <- REGION_APPLY_PROJECT_INFO.ID,
    m.scale_content AS construction_content_scale,  -- 建设内容及规模/建设内容 <- PROJECT_INFO.SCALE_CONTENT,
    m.end_year AS construction_start_end_year,  -- 建设起止年限 <- PROJECT_INFO.END_YEAR,
    m.end_year AS created_at,  -- 记录创建时间 <- PROJECT_INFO.END_YEAR,
    m.scale_content AS created_by,  -- 创建人 <- PROJECT_INFO.SCALE_CONTENT,
    NULL::varchar(32) AS data_source_id,  -- 待补采/低置信: 数据源ID,
    m.industry AS industry_code,  -- 所属行业 <- PROJECT_INFO.INDUSTRY,
    NULL::numeric(18,4) AS new_land_acquisition_area,  -- 待补采/低置信: 需要新征土地面积,
    NULL::numeric(18,4) AS project_building_area,  -- 待补采/低置信: 项目建筑面积（平方米）,
    m.project_capital_money AS project_capital_amount,  -- 项目资本金（万元） <- PROJECT_INFO.PROJECT_CAPITAL_MONEY,
    m.project_name AS project_name,  -- 项目名称 <- PROJECT_INFO.PROJECT_NAME,
    m.land_area AS project_total_land_area,  -- 项目总用地面积 <- PROJECT_INFO.LAND_AREA,
    m.address AS proposed_construction_address,  -- 项目拟建地址 <- PROJECT_INFO.ADDRESS,
    m.project_status AS record_status,  -- 记录状态 <- PROJECT_INFO.PROJECT_STATUS,
    NULL::varchar(100) AS source_project_id,  -- 待补采/低置信: 来源项目标识,
    m.project_code AS source_system_code,  -- 来源系统代码 <- PROJECT_INFO.PROJECT_CODE,
    NULL::timestamp AS updated_at,  -- 待补采/低置信: 记录更新时间,
    NULL::varchar(100) AS updated_by,  -- 待补采/低置信: 更新人
FROM public.project_info m
LEFT JOIN public.region_apply_project_info j2
       ON j2.project_code = m.project_code
-- 待补采/跳过的逻辑字段数: 6
;