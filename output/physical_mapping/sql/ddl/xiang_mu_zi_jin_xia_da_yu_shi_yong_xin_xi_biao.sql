-- DDL: 项目资金下达与使用信息表 (xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao)
-- 阶段: 建设实施 | 环节: 项目调度 | 事件: 资金下达与使用
-- 实体主表(映射): INVESTMENT_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    allocated_amount numeric(18,2)  -- 下达金额,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    fund_plan_code varchar(100)  -- 资金计划编号,
    fund_usage_desc text  -- 资金用途,
    fund_year bigint  -- 资金年度,
    issue_date date  -- 发文或办结日期,
    paid_amount numeric(18,2)  -- 支付金额,
    project_name varchar(300)  -- 项目名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao IS '项目资金下达与使用信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.allocated_amount IS '下达金额';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.fund_plan_code IS '资金计划编号';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.fund_usage_desc IS '资金用途';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.fund_year IS '资金年度';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.paid_amount IS '支付金额';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_zi_jin_xia_da_yu_shi_yong_xin_xi_biao (_etl_load_time);