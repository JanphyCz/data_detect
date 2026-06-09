-- DDL: 竣工验收备案信息表 (jun_gong_yan_shou_bei_an_xin_xi_biao)
-- 阶段: 竣工投产 | 环节: 项目竣工验收 | 事件: 竣工验收备案
-- 实体主表(映射): PROJECT_RECORD_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao;
CREATE TABLE dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    acceptance_org_name varchar(300)  -- 验收组织单位,
    acceptance_result varchar(100)  -- 验收结论,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    asset_handover_status varchar(50)  -- 资产移交状态,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    final_account_amount numeric(18,2)  -- 竣工决算金额,
    issue_date date  -- 发文或办结日期,
    project_name varchar(300)  -- 项目名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao IS '竣工验收备案信息表';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.acceptance_org_name IS '验收组织单位';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.acceptance_result IS '验收结论';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.asset_handover_status IS '资产移交状态';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.final_account_amount IS '竣工决算金额';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_jun_gong_yan_shou_bei_an_xin_xi_biao_load_time ON dm_lifecycle.jun_gong_yan_shou_bei_an_xin_xi_biao (_etl_load_time);