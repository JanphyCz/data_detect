-- DDL: 项目用地预审与选址意见书信息表 (用地与选址_xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 用地与选址 | 事件: 用地预审
-- 实体主表(映射): PROJECT_REGISTER_APPLY_USER

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    construction_unit_name varchar(300)  -- 建设单位名称
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao IS '项目用地预审与选址意见书信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.construction_unit_name IS '建设单位名称';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao (_etl_load_time);