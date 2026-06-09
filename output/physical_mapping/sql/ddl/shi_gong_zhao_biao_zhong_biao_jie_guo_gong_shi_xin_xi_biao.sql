-- DDL: 施工招标中标结果公示信息表 (shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 项目招投标 | 事件: 施工招标招/投/中标
-- 实体主表(映射): ZX_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao;
CREATE TABLE dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    bid_open_time timestamp  -- 开标时间,
    bid_winner_name varchar(300)  -- 中标单位名称,
    bid_winning_price varchar(300)  -- 中标价,
    bid_winning_rank varchar(300)  -- 中标排序,
    bidder_qualification varchar(300)  -- 投标资质,
    business_item_name varchar(300)  -- 事项名称,
    constructor_name varchar(300)  -- 建造师姓名,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    issue_date date  -- 发文或办结日期,
    period_days bigint  -- 工期,
    project_engineering_name varchar(300)  -- 工程名称,
    project_name varchar(300)  -- 项目名称,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    registration_no varchar(64)  -- 注册编号,
    remark text  -- 备注,
    supervision_authority varchar(300)  -- 监管机构,
    tender_agency_name varchar(300)  -- 招标代理机构,
    tender_control_price varchar(300)  -- 招标控制价,
    tender_scope varchar(300)  -- 招标范围,
    tenderee_name varchar(300)  -- 招标人,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期,
    winner_selection_method_reason varchar(300)  -- 中标人确定的方法、理由等
);

COMMENT ON TABLE dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao IS '施工招标中标结果公示信息表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.bid_open_time IS '开标时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.bid_winner_name IS '中标单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.bid_winning_price IS '中标价';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.bid_winning_rank IS '中标排序';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.bidder_qualification IS '投标资质';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.constructor_name IS '建造师姓名';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.period_days IS '工期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.project_engineering_name IS '工程名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.registration_no IS '注册编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.supervision_authority IS '监管机构';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.tender_agency_name IS '招标代理机构';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.tender_control_price IS '招标控制价';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.tender_scope IS '招标范围';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.tenderee_name IS '招标人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.valid_start_date IS '有效期开始日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao.winner_selection_method_reason IS '中标人确定的方法、理由等';

CREATE INDEX IF NOT EXISTS ix_shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao_load_time ON dm_lifecycle.shi_gong_zhao_biao_zhong_biao_jie_guo_gong_shi_xin_xi_biao (_etl_load_time);