-- DDL: 施工招标投标文件信息表 (shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao)
-- 阶段: 立项审批 | 环节: 项目招投标 | 事件: 施工招标招/投/中标
-- 实体主表(映射): ZX_PROJECT_BASIC_INFO

CREATE SCHEMA IF NOT EXISTS dm_lifecycle;

DROP TABLE IF EXISTS dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao;
CREATE TABLE dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao (
    _etl_load_time timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    _etl_source_primary_table text,
    project_code varchar(64)  -- 项目代码,
    project_id varchar(64)  -- 项目主键,
    c_36 varchar(300)  -- 企业近36个月来荣获主要质量、安全经营管理荣誉情况,
    c_60 varchar(300)  -- 企业近60个月承担的主要工程项目获奖情况表,
    application_form varchar(300)  -- 申请书,
    apply_unit_name varchar(300)  -- 申报单位名称,
    approval_authority varchar(300)  -- 办理或审批机关,
    approval_result varchar(100)  -- 办理结果,
    attachment_desc text  -- 附件材料说明,
    authorization_letter varchar(300)  -- 授权委托书,
    bid_commitment_letter varchar(300)  -- 投标承诺书,
    bid_deposit varchar(300)  -- 投标保证金凭证复印件,
    bid_document varchar(300)  -- 投标书,
    bid_project_manager_profile varchar(300)  -- 参加本工程投标项目经理基本情况,
    bid_quotation_summary_labor_material_unit_price varchar(300)  -- 工料单价(定额)计价投标报价汇总表,
    bidder_enterprise_profile varchar(300)  -- 投标单位企业概况,
    bidder_responsive_commitment varchar(300)  -- 投标人响应性承诺,
    bill_of_quantities varchar(300)  -- 工程量清单,
    boq_bid_quotation_summary_bill_of_quantities varchar(300)  -- 工程量清单计价投标报价汇总表,
    business_bid_cover varchar(300)  -- 商务标封面,
    business_item_name varchar(300)  -- 事项名称,
    consortium_agreement varchar(300)  -- 联合体协议书,
    consortium_bid_agreement varchar(300)  -- 联合体投标协议书,
    construction_equipment varchar(300)  -- 拟投入招标工程的主要施工机械设备目录表,
    construction_management_staff varchar(300)  -- 投入本项目的主要施工管理人员,
    construction_organization_design varchar(300)  -- 施工组织设计,
    created_at timestamp  -- 创建时间,
    created_by varchar(100)  -- 创建人,
    document_name varchar(300)  -- 文书名称,
    document_no varchar(100)  -- 文书编号,
    enterprise_major_ongoing_project_info varchar(300)  -- 企业在建的主要工程情况表,
    enterprise_ongoing_project_info varchar(300)  -- 企业在建工程情况表,
    enterprise_profile_advantage varchar(300)  -- 企业简历及承担该项工程的优势,
    enterprise_similar_project_performance varchar(300)  -- 企业类似工程业绩、荣誉申报表,
    issue_date date  -- 发文或办结日期,
    legal_representative varchar(32)  -- 法定代表人身份证明书,
    main_equipment_material_quantity_price_difference_summary numeric(18,2)  -- 需评审的主要设备和材料用量、价格及差评汇总表,
    project_name varchar(300)  -- 项目名称,
    qualification_review_other_amount_material varchar(300)  -- 各类证书及资格审查其他材料,
    qualification_submission varchar(300)  -- 资格送审表封面,
    quotation_commitment_material_equipment varchar(300)  -- 材料(设备)报价承诺书,
    record_id varchar(64)  -- 业务记录主键,
    record_status varchar(20)  -- 记录状态,
    registered_constructor varchar(300)  -- 参与投标注册建造师简历表,
    remark text  -- 备注,
    supplier_material_equipment_guarantee_letter varchar(300)  -- 材料(设备)供货商供货保函复印件,
    technical_bid_cover varchar(300)  -- 技术标封面,
    tenderee_other_project_cost_provisional_sum_name_estimate_pr numeric(18,2)  -- 招标人其他项目(暂列金额及暂估价)计价明细表,
    unit_base_info varchar(300)  -- 单位基本信息,
    updated_at timestamp  -- 更新时间,
    updated_by varchar(100)  -- 更新人,
    valid_end_date date  -- 有效期结束日期,
    valid_start_date date  -- 有效期开始日期
);

COMMENT ON TABLE dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao IS '施工招标投标文件信息表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.project_code IS '项目代码';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.project_id IS '项目主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.c_36 IS '企业近36个月来荣获主要质量、安全经营管理荣誉情况';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.c_60 IS '企业近60个月承担的主要工程项目获奖情况表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.application_form IS '申请书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.apply_unit_name IS '申报单位名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.approval_authority IS '办理或审批机关';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.approval_result IS '办理结果';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.attachment_desc IS '附件材料说明';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.authorization_letter IS '授权委托书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bid_commitment_letter IS '投标承诺书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bid_deposit IS '投标保证金凭证复印件';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bid_document IS '投标书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bid_project_manager_profile IS '参加本工程投标项目经理基本情况';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bid_quotation_summary_labor_material_unit_price IS '工料单价(定额)计价投标报价汇总表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bidder_enterprise_profile IS '投标单位企业概况';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bidder_responsive_commitment IS '投标人响应性承诺';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.bill_of_quantities IS '工程量清单';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.boq_bid_quotation_summary_bill_of_quantities IS '工程量清单计价投标报价汇总表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.business_bid_cover IS '商务标封面';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.business_item_name IS '事项名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.consortium_agreement IS '联合体协议书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.consortium_bid_agreement IS '联合体投标协议书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.construction_equipment IS '拟投入招标工程的主要施工机械设备目录表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.construction_management_staff IS '投入本项目的主要施工管理人员';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.construction_organization_design IS '施工组织设计';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.created_at IS '创建时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.created_by IS '创建人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.document_name IS '文书名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.document_no IS '文书编号';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.enterprise_major_ongoing_project_info IS '企业在建的主要工程情况表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.enterprise_ongoing_project_info IS '企业在建工程情况表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.enterprise_profile_advantage IS '企业简历及承担该项工程的优势';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.enterprise_similar_project_performance IS '企业类似工程业绩、荣誉申报表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.issue_date IS '发文或办结日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.legal_representative IS '法定代表人身份证明书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.main_equipment_material_quantity_price_difference_summary IS '需评审的主要设备和材料用量、价格及差评汇总表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.project_name IS '项目名称';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.qualification_review_other_amount_material IS '各类证书及资格审查其他材料';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.qualification_submission IS '资格送审表封面';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.quotation_commitment_material_equipment IS '材料(设备)报价承诺书';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.record_id IS '业务记录主键';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.record_status IS '记录状态';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.registered_constructor IS '参与投标注册建造师简历表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.remark IS '备注';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.supplier_material_equipment_guarantee_letter IS '材料(设备)供货商供货保函复印件';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.technical_bid_cover IS '技术标封面';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.tenderee_other_project_cost_provisional_sum_name_estimate_pr IS '招标人其他项目(暂列金额及暂估价)计价明细表';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.unit_base_info IS '单位基本信息';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.updated_at IS '更新时间';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.updated_by IS '更新人';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.valid_end_date IS '有效期结束日期';
COMMENT ON COLUMN dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao.valid_start_date IS '有效期开始日期';

CREATE INDEX IF NOT EXISTS ix_shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao_load_time ON dm_lifecycle.shi_gong_zhao_biao_tou_biao_wen_jian_xin_xi_biao (_etl_load_time);