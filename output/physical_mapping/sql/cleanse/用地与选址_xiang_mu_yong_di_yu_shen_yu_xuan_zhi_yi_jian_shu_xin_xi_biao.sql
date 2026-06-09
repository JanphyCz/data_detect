-- 清洗查询: 项目用地预审与选址意见书信息表 (用地与选址_xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 用地与选址 | 事件: 用地预审
-- 主表: project_register_apply_user | 目标: dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao
-- 映射类型统计: 直接/同义/需确认/待补采 见映射 Excel

-- 建议落库: TRUNCATE dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao; INSERT INTO dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao
INSERT INTO dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao (
    _etl_load_time,
    _etl_source_primary_table,
    project_code,
    construction_unit_name
)
SELECT
    CURRENT_TIMESTAMP AS _etl_load_time,,
    'project_register_apply_user'::text AS _etl_source_primary_table,,
    j1.project_code AS project_code,  -- 项目代码 <- PROJECT_RECORD_INFO.PROJECT_CODE,
    m.name AS construction_unit_name,  -- 建设单位名称 <- PROJECT_REGISTER_APPLY_USER.NAME
FROM public.project_register_apply_user m
LEFT JOIN public.project_record_info j1
       ON j1.project_code = m.project_code
;