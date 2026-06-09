-- DDL: 建筑工程施工许可证信息表 (jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao)
-- 阶段: 建设实施 | 环节: 施工许可事项 | 事件: 建筑工程施工许可证
-- 实体主表(映射): PROJECT_LEREP_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao;
CREATE TABLE dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    construction_address varchar(500)  -- 建设地址,
    construction_area numeric(18,4)  -- 建筑面积,
    construction_scale text  -- 建设规模,
    construction_unit_name varchar(300)  -- 建设单位,
    contract_amount numeric(18,2)  -- 合同金额,
    contract_period_days varchar(300)  -- 合同工期,
    contract_price numeric(18,2)  -- 合同价格,
    contractor_name varchar(300)  -- 施工单位名称,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    issue_date date  -- 发文或办结日期,
    issue_date_business date  -- 发证日期,
    issuing_authority varchar(300)  -- 发证机关,
    permit_issue_authority varchar(300)  -- 发证机关,
    permit_issue_date date  -- 发证日期,
    permit_no varchar(64)  -- 许可证编号,
    project_engineering_name varchar(300)  -- 工程名称,
    project_name varchar(300)  -- 项目名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao IS '建筑工程施工许可证信息表';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.construction_address IS '建设地址';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.construction_area IS '建筑面积';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.construction_scale IS '建设规模';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.construction_unit_name IS '建设单位';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.contract_amount IS '合同金额';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.contract_period_days IS '合同工期';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.contract_price IS '合同价格';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.contractor_name IS '施工单位名称';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.issue_date_business IS '发证日期';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.issuing_authority IS '发证机关';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.permit_issue_authority IS '发证机关';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.permit_issue_date IS '发证日期';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.permit_no IS '许可证编号';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.project_engineering_name IS '工程名称';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao_load_time ON dm_lifecycle.jian_zhu_gong_cheng_shi_gong_xu_ke_zheng_xin_xi_biao (_etl_load_time);