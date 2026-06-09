-- DDL: 施工招标公告信息表 (shi_gong_zhao_biao_gong_gao_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 项目招投标 | 事件: 施工招标招/投/中标
-- 实体主表(映射): PROJECT_DOC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao;
CREATE TABLE dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_no varchar(64)  -- 项目编号,
    project_id varchar(64)  -- 项目主键,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 项目审批、核准或备案机关,
    approval_doc_name_no varchar(64)  -- 批文名称及编号,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    bid_section_division varchar(300)  -- 标段划分,
    bid_section_selection_requirement varchar(300)  -- 标段选择要求,
    building_area numeric(18,4)  -- 建筑面积,
    building_floor_level varchar(300)  -- 层次,
    business_item_name varchar(300)  -- 事项名称,
    business_license varchar(300)  -- 企业营业执照,
    contact_name varchar(100)  -- 联系人,
    contact_phone varchar(32)  -- 联系电话,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    engineering_construction_address varchar(500)  -- 工程项目建设地址,
    enterprise_qualification_level varchar(50)  -- 企业资质类别及等级,
    fund_source numeric(18,2)  -- 资金来源,
    handler varchar(300)  -- 经办人:(章),
    issue_date date  -- 发文或办结日期,
    key_position_staff varchar(300)  -- 关键岗位人员,
    legal_representative varchar(300)  -- 法定代表人:(章),
    legal_representative_authorized_agent varchar(300)  -- 法定代表人或委托代理人,
    notice_publish_time timestamp  -- 公告发布时间,
    obtain_address varchar(500)  -- 获取地址,
    obtain_method varchar(300)  -- 获取方式,
    other_requirement_amount varchar(300)  -- 其他要求,
    project_investment_amount numeric(18,2)  -- 本项目投资,
    project_manager_name varchar(300)  -- 项目负责人,
    project_name varchar(300)  -- 项目名称,
    project_total_investment_amount numeric(18,2)  -- 项目总投资,
    qualification_certificate varchar(300)  -- 资格证件,
    qualification_doc_obtain_time timestamp  -- 获取资审文件时间,
    qualification_review_material varchar(300)  -- 资格审查时投标人应提供的业绩材料,
    qualification_review_method varchar(300)  -- 资格审查方式,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    registered_constructor varchar(50)  -- 注册建造师类别和等级,
    remark text  -- 备注,
    safety_production_permit varchar(300)  -- 安全生产许可证,
    structure_type varchar(300)  -- 结构,
    technical_director varchar(300)  -- 技术负责人,
    tender_agency_name_unit varchar(300)  -- 招标代理机构:(单位章),
    tender_doc_obtain_time timestamp  -- 获取招标文件时间,
    tender_no varchar(64)  -- 招标编号,
    tender_project_name varchar(300)  -- 招标工程项目,
    tender_scope varchar(300)  -- 招标范围,
    tender_supervision_authority_unit varchar(300)  -- 招投标监管机构:(单位章),
    tender_unit_name varchar(300)  -- 招标单位名称,
    tenderee_name_unit varchar(300)  -- 招标人:(单位章),
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao IS '施工招标公告信息表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_no IS '项目编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.approval_authority IS '项目审批、核准或备案机关';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.approval_doc_name_no IS '批文名称及编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.bid_section_division IS '标段划分';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.bid_section_selection_requirement IS '标段选择要求';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.building_area IS '建筑面积';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.building_floor_level IS '层次';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.business_license IS '企业营业执照';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.contact_name IS '联系人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.contact_phone IS '联系电话';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.engineering_construction_address IS '工程项目建设地址';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.enterprise_qualification_level IS '企业资质类别及等级';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.fund_source IS '资金来源';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.handler IS '经办人:(章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.key_position_staff IS '关键岗位人员';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.legal_representative IS '法定代表人:(章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.legal_representative_authorized_agent IS '法定代表人或委托代理人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.notice_publish_time IS '公告发布时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.obtain_address IS '获取地址';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.obtain_method IS '获取方式';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.other_requirement_amount IS '其他要求';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_investment_amount IS '本项目投资';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_manager_name IS '项目负责人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.project_total_investment_amount IS '项目总投资';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.qualification_certificate IS '资格证件';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.qualification_doc_obtain_time IS '获取资审文件时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.qualification_review_material IS '资格审查时投标人应提供的业绩材料';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.qualification_review_method IS '资格审查方式';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.registered_constructor IS '注册建造师类别和等级';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.safety_production_permit IS '安全生产许可证';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.structure_type IS '结构';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.technical_director IS '技术负责人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_agency_name_unit IS '招标代理机构:(单位章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_doc_obtain_time IS '获取招标文件时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_no IS '招标编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_project_name IS '招标工程项目';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_scope IS '招标范围';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_supervision_authority_unit IS '招投标监管机构:(单位章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tender_unit_name IS '招标单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.tenderee_name_unit IS '招标人:(单位章)';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_shi_gong_zhao_biao_gong_gao_xin_xi_biao_load_time ON dm_lifecycle.shi_gong_zhao_biao_gong_gao_xin_xi_biao (_etl_load_time);