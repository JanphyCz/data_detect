-- 清洗查询: 项目基本信息表 (xiang_mu_ji_ben_xin_xi_biao)
-- 阶段: 前期谋划 | 环节: 项目赋码 | 事件: 统一赋码
-- 主表: dc_project | 目标: dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    construction_location,
    construction_nature_code,
    construction_scale,
    holding_status_code,
    industry_code,
    legal_entity_credit_code,
    planned_finish_month,
    planned_start_month,
    project_legal_entity,
    project_name,
    registration_type_code,
    unit_affiliation_level
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'dc_project'::text AS _etl_source_primary_table,,
    m.project_code AS project_code,  -- 项目代码 <- DC_PROJECT.PROJECT_CODE,
    m.place_code AS construction_location,  -- 建设地点 <- DC_PROJECT.PLACE_CODE,
    m.construct_per AS construction_nature_code,  -- 建设性质 <- DC_PROJECT.CONSTRUCT_PER,
    m.project_content AS construction_scale,  -- 建设规模 <- DC_PROJECT.PROJECT_CONTENT,
    m.status AS holding_status_code,  -- 控股情况 <- DC_PROJECT.STATUS,
    m.industry AS industry_code,  -- 所属行业 <- DC_PROJECT.INDUSTRY,
    m.lerep_certno AS legal_entity_credit_code,  -- 项目法人社会统一信用代码 <- DC_PROJECT.LEREP_CERTNO,
    m.project_code AS planned_finish_month,  -- 竣工年月 <- DC_PROJECT.PROJECT_CODE,
    m.project_code AS planned_start_month,  -- 开工年月 <- DC_PROJECT.PROJECT_CODE,
    m.project_code AS project_legal_entity,  -- 项目法人(或主管部门) <- DC_PROJECT.PROJECT_CODE,
    m.project_name AS project_name,  -- 项目名称 <- DC_PROJECT.PROJECT_NAME,
    m.unitregistregis_type AS registration_type_code,  -- 登记注册类型 <- DC_PROJECT.UNITREGISTREGIS_TYPE,
    NULL::varchar(50) AS unit_affiliation_level,  -- 待补采/低置信: 项目单位隶属层级
FROM public.dc_project m
-- 待补采/跳过的逻辑字段数: 1
;