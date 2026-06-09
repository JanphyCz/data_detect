-- DDL: 施工监理招标公告信息表 (shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 项目招投标 | 事件: 施工监理招/投/中标
-- 实体主表(映射): ZX_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao;
CREATE TABLE dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    bid_section_selection_requirement varchar(300)  -- 标段选择要求,
    business_item_name varchar(300)  -- 事项名称,
    chief_supervision_engineer varchar(50)  -- 总监理工程师专业类别,
    construction_scale text  -- 建设规模,
    contact_name varchar(100)  -- 联系人,
    contact_phone_name varchar(32)  -- 联系人电话,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    enterprise_qualification_level varchar(50)  -- 企业资质类别及等级,
    issue_date date  -- 发文或办结日期,
    legal_representative varchar(300)  -- 法定代表人:(盖章),
    legal_representative_authorized_agent varchar(300)  -- 法定代表人或委托代理人,
    legal_representative_tenderee_name varchar(300)  -- 招标人法定代表人:(签字),
    notice_publish_time timestamp  -- 公告发布时间,
    other_requirement_amount varchar(300)  -- 其他要求,
    project_address varchar(500)  -- 项目地址,
    project_name varchar(300)  -- 项目名称,
    qualification_certificate varchar(300)  -- 资格证件,
    qualification_review_material varchar(300)  -- 资格审查时投标人应提供的业绩材料,
    qualification_review_method varchar(300)  -- 资格审查方式,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    remark text  -- 备注,
    supervision_authority varchar(300)  -- 招标监管机构:(盖章),
    supervision_staff_other_amount varchar(300)  -- 其他监理人员,
    tender_agency_name varchar(300)  -- 招标机构,
    tender_agency_name_unit varchar(300)  -- 招标代理机构:(单位章),
    tender_content text  -- 招标内容,
    tender_no varchar(64)  -- 招标编号,
    tender_supervision_authority_filing_person_unit varchar(300)  -- 招投标监管机构备案人:(单位章),
    tenderee_name varchar(300)  -- 招标人名称,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao IS '施工监理招标公告信息表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.bid_section_selection_requirement IS '标段选择要求';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.chief_supervision_engineer IS '总监理工程师专业类别';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.construction_scale IS '建设规模';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.contact_name IS '联系人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.contact_phone_name IS '联系人电话';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.enterprise_qualification_level IS '企业资质类别及等级';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.legal_representative IS '法定代表人:(盖章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.legal_representative_authorized_agent IS '法定代表人或委托代理人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.legal_representative_tenderee_name IS '招标人法定代表人:(签字)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.notice_publish_time IS '公告发布时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.other_requirement_amount IS '其他要求';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.project_address IS '项目地址';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.qualification_certificate IS '资格证件';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.qualification_review_material IS '资格审查时投标人应提供的业绩材料';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.qualification_review_method IS '资格审查方式';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.supervision_authority IS '招标监管机构:(盖章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.supervision_staff_other_amount IS '其他监理人员';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.tender_agency_name IS '招标机构';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.tender_agency_name_unit IS '招标代理机构:(单位章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.tender_content IS '招标内容';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.tender_no IS '招标编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.tender_supervision_authority_filing_person_unit IS '招投标监管机构备案人:(单位章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.tenderee_name IS '招标人名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao_load_time ON dm_lifecycle.shi_gong_jian_li_zhao_biao_gong_gao_xin_xi_biao (_etl_load_time);