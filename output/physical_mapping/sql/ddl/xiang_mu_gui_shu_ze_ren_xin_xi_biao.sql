-- DDL: 项目归属责任信息表 (xiang_mu_gui_shu_ze_ren_xin_xi_biao)
-- 阶段: 前期谋划 | 环节: 项目赋码 | 事件: 统一赋码
-- 实体主表(映射): PROJECT_RECORD_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    contact_phone_mobile varchar(32)  -- 联系电话(手机),
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    issue_date date  -- 发文或办结日期,
    project_contact_name varchar(100)  -- 项目联系人,
    project_name varchar(300)  -- 项目名称,
    project_tag varchar(300)  -- 项目标签,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao IS '项目归属责任信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.contact_phone_mobile IS '联系电话(手机)';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.project_contact_name IS '项目联系人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.project_tag IS '项目标签';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_gui_shu_ze_ren_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_gui_shu_ze_ren_xin_xi_biao (_etl_load_time);