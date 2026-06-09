-- DDL: 项目后评价信息表 (xiang_mu_hou_ping_jia_xin_xi_biao)
-- 阶段: 竣工投产 | 环节: 后评价 | 事件: 项目后评价
-- 实体主表(映射): PROJECT_BATCH_SAVE

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    benefit_assessment text  -- 效益评价,
    business_item_name varchar(300)  -- 事项名称,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    evaluation_date date  -- 评价日期,
    evaluation_org_name varchar(300)  -- 评价机构,
    evaluation_result text  -- 评价结论,
    issue_date date  -- 发文或办结日期,
    problem_summary text  -- 问题总结,
    project_name varchar(300)  -- 项目名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    rectification_suggestion text  -- 整改建议,
    remark text  -- 备注,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao IS '项目后评价信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.benefit_assessment IS '效益评价';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.evaluation_date IS '评价日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.evaluation_org_name IS '评价机构';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.evaluation_result IS '评价结论';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.problem_summary IS '问题总结';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.rectification_suggestion IS '整改建议';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_hou_ping_jia_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_hou_ping_jia_xin_xi_biao (_etl_load_time);