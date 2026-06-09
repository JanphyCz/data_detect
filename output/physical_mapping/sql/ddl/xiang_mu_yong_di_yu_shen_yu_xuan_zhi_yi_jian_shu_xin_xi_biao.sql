-- DDL: 项目用地预审与选址意见书信息表 (xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 用地与选址 | 事件: 
-- 实体主表(映射): PROJECT_REGISTER_APPLY_USER

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao;
CREATE TABLE dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    construction_scale text  -- 拟建设规模,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    drawing_attachment_name varchar(300)  -- 附图及附件名称,
    issue_date date  -- 发文或办结日期,
    issue_date_business date  -- 发证日期,
    issuing_authority varchar(300)  -- 发证机关,
    project_construction_basis varchar(300)  -- 项目建设依据,
    project_name varchar(300)  -- 项目名称,
    proposal_no varchar(64)  -- 建议书编号,
    proposed_land_area numeric(18,4)  -- 拟用地面积(含各地类明细),
    proposed_site_location varchar(300)  -- 项目拟选位置,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao IS '项目用地预审与选址意见书信息表';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.construction_scale IS '拟建设规模';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.drawing_attachment_name IS '附图及附件名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.issue_date_business IS '发证日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.issuing_authority IS '发证机关';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.project_construction_basis IS '项目建设依据';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.proposal_no IS '建议书编号';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.proposed_land_area IS '拟用地面积(含各地类明细)';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.proposed_site_location IS '项目拟选位置';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao_load_time ON dm_lifecycle.xiang_mu_yong_di_yu_shen_yu_xuan_zhi_yi_jian_shu_xin_xi_biao (_etl_load_time);