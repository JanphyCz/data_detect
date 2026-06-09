-- DDL: 施工监理投标文件信息表 (shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 项目招投标 | 事件: 施工监理招/投/中标
-- 实体主表(映射): ZX_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao;
CREATE TABLE dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    c_60 varchar(300)  -- 近60个月本企业承担的已竣工监理项目获奖情况表,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    authorization_letter varchar(300)  -- 授权委托书,
    bid_business_commitment varchar(300)  -- 投标商务承诺书,
    bid_document varchar(300)  -- 投标书,
    bid_qualification_submission varchar(300)  -- 投标资格送审文件封面,
    business_bid_cover varchar(300)  -- 商务标封面,
    business_item_name varchar(300)  -- 事项名称,
    chief_supervision_engineer varchar(300)  -- 参与本工程投标的总监理工程师简历和承诺表,
    construction_equipment varchar(300)  -- 拟投入招标招标工程的主要施工机械设备目录表,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    enterprise_supervision_ongoing_project_info varchar(300)  -- 企业在监监理工程情况表,
    issue_date date  -- 发文或办结日期,
    legal_representative varchar(300)  -- 法定代表人资格证明书,
    project_name varchar(300)  -- 项目名称,
    qualification_review_bid_application_form varchar(300)  -- 监理投标资格审查申请书,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    registered_supervision_engineer varchar(300)  -- 注册监理工程师类似工程监理经历情况表,
    remark text  -- 备注,
    supervision_bidder_profile_company_name varchar(300)  -- 投标监理单位概况,
    supervision_plan varchar(300)  -- 监理大纲,
    supervision_staff varchar(300)  -- 投入本项目的主要监理人员表,
    supervision_target_commitment varchar(300)  -- 监理目标控制承诺书,
    technical_bid_cover varchar(300)  -- 技术标封面,
    tenderee_name_other_amount_material varchar(300)  -- 招标人在招标文件中要求提供的其他材料,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao IS '施工监理投标文件信息表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.c_60 IS '近60个月本企业承担的已竣工监理项目获奖情况表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.authorization_letter IS '授权委托书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.bid_business_commitment IS '投标商务承诺书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.bid_document IS '投标书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.bid_qualification_submission IS '投标资格送审文件封面';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.business_bid_cover IS '商务标封面';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.chief_supervision_engineer IS '参与本工程投标的总监理工程师简历和承诺表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.construction_equipment IS '拟投入招标招标工程的主要施工机械设备目录表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.enterprise_supervision_ongoing_project_info IS '企业在监监理工程情况表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.legal_representative IS '法定代表人资格证明书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.qualification_review_bid_application_form IS '监理投标资格审查申请书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.registered_supervision_engineer IS '注册监理工程师类似工程监理经历情况表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.supervision_bidder_profile_company_name IS '投标监理单位概况';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.supervision_plan IS '监理大纲';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.supervision_staff IS '投入本项目的主要监理人员表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.supervision_target_commitment IS '监理目标控制承诺书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.technical_bid_cover IS '技术标封面';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.tenderee_name_other_amount_material IS '招标人在招标文件中要求提供的其他材料';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao_load_time ON dm_lifecycle.shi_gong_jian_li_tou_biao_wen_jian_xin_xi_biao (_etl_load_time);