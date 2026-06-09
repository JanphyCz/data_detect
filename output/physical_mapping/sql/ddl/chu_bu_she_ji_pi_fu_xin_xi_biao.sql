-- DDL: 初步设计批复信息表 (chu_bu_she_ji_pi_fu_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 初步设计【审批】
-- 实体主表(映射): ZX_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao;
CREATE TABLE dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目统一代码/项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    approval_target varchar(300)  -- 批复对象,
    approval_valid_period varchar(300)  -- 批复有效期,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    construction_content_scale text  -- 建设内容和建设规模/建设内容及规模,
    construction_location varchar(500)  -- 建设地点/项目建设地点,
    construction_period_days varchar(300)  -- 建设工期,
    construction_scale text  -- 建设规模,
    construction_unit_name varchar(300)  -- 建设单位,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    doc_no varchar(300)  -- 发文字号,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    engineering_design varchar(300)  -- 工程设计,
    issue_date date  -- 发文或办结日期,
    issue_date_business date  -- 印发日期,
    issuing_unit varchar(300)  -- 印发单位,
    project_estimate_amount varchar(300)  -- 工程概算/概算,
    project_name varchar(300)  -- 项目名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    total_investment_fund_source_amount_estimate numeric(18,2)  -- 总投资及资金来源/概算总投资及资金来源,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao IS '初步设计批复信息表';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.project_code IS '项目统一代码/项目代码';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.approval_target IS '批复对象';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.approval_valid_period IS '批复有效期';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.construction_content_scale IS '建设内容和建设规模/建设内容及规模';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.construction_location IS '建设地点/项目建设地点';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.construction_period_days IS '建设工期';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.construction_scale IS '建设规模';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.construction_unit_name IS '建设单位';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.doc_no IS '发文字号';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.engineering_design IS '工程设计';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.issue_date_business IS '印发日期';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.issuing_unit IS '印发单位';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.project_estimate_amount IS '工程概算/概算';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.total_investment_fund_source_amount_estimate IS '总投资及资金来源/概算总投资及资金来源';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_chu_bu_she_ji_pi_fu_xin_xi_biao_load_time ON dm_lifecycle.chu_bu_she_ji_pi_fu_xin_xi_biao (_etl_load_time);