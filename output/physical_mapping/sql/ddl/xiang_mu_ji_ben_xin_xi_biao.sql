-- DDL: 项目基本信息表 (xiang_mu_ji_ben_xin_xi_biao)
-- 阶段: 前期谋划 | 环节: 项目赋码 | 事件: 统一赋码
-- 实体主表(映射): DC_PROJECT

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    construction_location varchar(500)  -- 建设地点,
    construction_nature_code varchar(50)  -- 建设性质,
    construction_scale text  -- 建设规模,
    holding_status_code varchar(50)  -- 控股情况,
    industry_code varchar(64)  -- 所属行业,
    legal_entity_credit_code varchar(32)  -- 项目法人社会统一信用代码,
    planned_finish_month varchar(20)  -- 竣工年月,
    planned_start_month varchar(20)  -- 开工年月,
    project_legal_entity varchar(300)  -- 项目法人(或主管部门),
    project_name varchar(300)  -- 项目名称,
    registration_type_code varchar(50)  -- 登记注册类型,
    unit_affiliation_level varchar(50)  -- 项目单位隶属层级
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao IS '项目基本信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.construction_location IS '建设地点';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.construction_nature_code IS '建设性质';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.construction_scale IS '建设规模';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.holding_status_code IS '控股情况';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.industry_code IS '所属行业';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.legal_entity_credit_code IS '项目法人社会统一信用代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.planned_finish_month IS '竣工年月';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.planned_start_month IS '开工年月';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_legal_entity IS '项目法人(或主管部门)';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.registration_type_code IS '登记注册类型';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.unit_affiliation_level IS '项目单位隶属层级';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_ji_ben_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao (_etl_load_time);