-- DDL: 项目基本信息表 (立项事项_xiang_mu_ji_ben_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 项目备案信息表(及证明)【备案】
-- 实体主表(映射): PROJECT_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    construction_content_scale text  -- 建设内容及规模/建设内容,
    construction_start_end_year varchar(300)  -- 建设起止年限,
    created_at timestamp  -- 记录创建时间,
    created_by varchar(100)  -- 创建人,
    data_source_id varchar(32)  -- 数据源ID,
    industry_code varchar(64)  -- 所属行业,
    new_land_acquisition_area numeric(18,4)  -- 需要新征土地面积,
    project_building_area numeric(18,4)  -- 项目建筑面积（平方米）,
    project_capital_amount numeric(18,4)  -- 项目资本金（万元）,
    project_name varchar(300)  -- 项目名称,
    project_total_land_area numeric(18,4)  -- 项目总用地面积,
    proposed_construction_address varchar(500)  -- 项目拟建地址,
    record_status varchar(20)  -- 记录状态,
    source_project_id varchar(100)  -- 来源项目标识,
    source_system_code varchar(64)  -- 来源系统代码,
    updated_at timestamp  -- 记录更新时间,
    updated_by varchar(100)  -- 更新人
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao IS '项目基本信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.construction_content_scale IS '建设内容及规模/建设内容';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.construction_start_end_year IS '建设起止年限';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.created_at IS '记录创建时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.data_source_id IS '数据源ID';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.industry_code IS '所属行业';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.new_land_acquisition_area IS '需要新征土地面积';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_building_area IS '项目建筑面积（平方米）';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_capital_amount IS '项目资本金（万元）';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.project_total_land_area IS '项目总用地面积';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.proposed_construction_address IS '项目拟建地址';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.source_project_id IS '来源项目标识';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.source_system_code IS '来源系统代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.updated_at IS '记录更新时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao.updated_by IS '更新人';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_ji_ben_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_ji_ben_xin_xi_biao (_etl_load_time);