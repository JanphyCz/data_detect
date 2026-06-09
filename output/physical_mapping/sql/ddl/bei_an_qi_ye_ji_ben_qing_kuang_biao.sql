-- DDL: 备案企业基本情况表 (bei_an_qi_ye_ji_ben_qing_kuang_biao)
-- 阶段: 立项审批 | 环节: 立项事项 | 事件: 项目备案信息表(及证明)【备案】
-- 实体主表(映射): ZX_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao;
CREATE TABLE dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    business_item_name varchar(300)  -- 事项名称,
    contact_phone varchar(32)  -- 联系电话,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    enterprise_registration_type_code varchar(50)  -- 企业登记注册类型,
    issue_date date  -- 发文或办结日期,
    legal_person_code varchar(64)  -- 法人代码,
    legal_representative varchar(300)  -- 法人代表,
    postal_code varchar(64)  -- 邮政编码,
    project_name varchar(300)  -- 项目名称,
    project_unit_name varchar(300)  -- 项目单位名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    registered_capital_amount numeric(18,2)  -- 注册资金(万元),
    remark text  -- 备注,
    unit_address varchar(500)  -- 单位地址,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao IS '备案企业基本情况表';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.contact_phone IS '联系电话';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.enterprise_registration_type_code IS '企业登记注册类型';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.legal_person_code IS '法人代码';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.legal_representative IS '法人代表';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.postal_code IS '邮政编码';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.project_unit_name IS '项目单位名称';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.registered_capital_amount IS '注册资金(万元)';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.unit_address IS '单位地址';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_bei_an_qi_ye_ji_ben_qing_kuang_biao_load_time ON dm_lifecycle.bei_an_qi_ye_ji_ben_qing_kuang_biao (_etl_load_time);