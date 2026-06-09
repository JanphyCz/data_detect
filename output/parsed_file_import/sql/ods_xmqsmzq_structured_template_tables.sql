/*
   =============================================================================
   项目全生命周期 13 类 · 结构化解析复核结果 ODS 贴源表
   不含 CREATE SCHEMA（ods schema 需预先存在）
   =============================================================================
 */

/*  01_项目备案通知书 · project_filing_notice  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_xmbatzs (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_title TEXT,
    project_name TEXT,
    project_code TEXT,
    project_unit TEXT,
    filing_org TEXT,
    filing_date TEXT,
    project_address TEXT,
    industry TEXT,
    project_capital TEXT,
    construction_period TEXT,
    building_area TEXT,
    total_land_area TEXT,
    new_land_area TEXT,
    main_content TEXT,
    fixed_investment TEXT,
    working_capital TEXT,
    other_investment TEXT,
    total_investment TEXT,
    legal_person_code TEXT,
    unit_address TEXT,
    postal_code TEXT,
    registration_type TEXT,
    registered_capital TEXT,
    legal_representative TEXT,
    contact_phone TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_xmbatzs IS '01_项目备案通知书结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.project_code IS 'project_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.project_unit IS 'project_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.filing_org IS 'filing_org';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.filing_date IS 'filing_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.project_address IS 'project_address';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.industry IS 'industry';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.project_capital IS 'project_capital';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.construction_period IS 'construction_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.building_area IS 'building_area';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.total_land_area IS 'total_land_area';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.new_land_area IS 'new_land_area';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.main_content IS 'main_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.fixed_investment IS 'fixed_investment';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.working_capital IS 'working_capital';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.other_investment IS 'other_investment';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.total_investment IS 'total_investment';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.legal_person_code IS 'legal_person_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.unit_address IS 'unit_address';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.postal_code IS 'postal_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.registration_type IS 'registration_type';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.registered_capital IS 'registered_capital';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.legal_representative IS 'legal_representative';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.contact_phone IS 'contact_phone';
COMMENT ON COLUMN ods.ods_xmqsmzq_xmbatzs.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_xmbatzs_map_proj ON ods.ods_xmqsmzq_xmbatzs (map_project_code);

/*  02_可行性研究报告 · feasibility_study_approval  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_kxxyjbg (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    recipient TEXT,
    project_name TEXT,
    project_code TEXT,
    project_unit TEXT,
    construction_unit TEXT,
    construction_location TEXT,
    construction_nature TEXT,
    main_content TEXT,
    technical_standard TEXT,
    construction_period TEXT,
    total_investment TEXT,
    bidding_content TEXT,
    change_notice TEXT,
    validity_period TEXT,
    bidding_attachment TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_kxxyjbg IS '02_可行性研究报告结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.recipient IS 'recipient';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.project_code IS 'project_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.project_unit IS 'project_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.construction_location IS 'construction_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.construction_nature IS 'construction_nature';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.main_content IS 'main_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.technical_standard IS 'technical_standard';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.construction_period IS 'construction_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.total_investment IS 'total_investment';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.bidding_content IS 'bidding_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.change_notice IS 'change_notice';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.validity_period IS 'validity_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.bidding_attachment IS 'bidding_attachment';
COMMENT ON COLUMN ods.ods_xmqsmzq_kxxyjbg.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_kxxyjbg_map_proj ON ods.ods_xmqsmzq_kxxyjbg (map_project_code);

/*  03_初步设计批复 · preliminary_design_approval  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_cbsjpf (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    recipient TEXT,
    project_name TEXT,
    project_code TEXT,
    construction_unit TEXT,
    construction_location TEXT,
    main_content TEXT,
    construction_scale TEXT,
    budget_estimate TEXT,
    design_content TEXT,
    total_investment TEXT,
    construction_period TEXT,
    validity_period TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_cbsjpf IS '03_初步设计批复结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.recipient IS 'recipient';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.project_code IS 'project_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.construction_location IS 'construction_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.main_content IS 'main_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.construction_scale IS 'construction_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.budget_estimate IS 'budget_estimate';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.design_content IS 'design_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.total_investment IS 'total_investment';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.construction_period IS 'construction_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.validity_period IS 'validity_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_cbsjpf.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_cbsjpf_map_proj ON ods.ods_xmqsmzq_cbsjpf (map_project_code);

/*  04_用地预审与选址意见书 · land_preapproval_location  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_ydysyxzyjs (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    project_name TEXT,
    project_code TEXT,
    construction_unit TEXT,
    project_basis TEXT,
    proposed_location TEXT,
    land_area_detail TEXT,
    proposed_scale TEXT,
    attachments TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_ydysyxzyjs IS '04_用地预审与选址意见书结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.project_code IS 'project_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.project_basis IS 'project_basis';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.proposed_location IS 'proposed_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.land_area_detail IS 'land_area_detail';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.proposed_scale IS 'proposed_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.attachments IS 'attachments';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydysyxzyjs.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_ydysyxzyjs_map_proj ON ods.ods_xmqsmzq_ydysyxzyjs (map_project_code);

/*  05_用地规划许可证 · land_use_planning_permit  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_ydghxkz (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    license_no TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    land_user TEXT,
    project_name TEXT,
    approval_land_org TEXT,
    approval_land_doc_no TEXT,
    land_location TEXT,
    land_area TEXT,
    land_use TEXT,
    construction_scale TEXT,
    land_acquisition_method TEXT,
    attachments TEXT,
    valid_until TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_ydghxkz IS '05_用地规划许可证结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.license_no IS 'license_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.land_user IS 'land_user';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.approval_land_org IS 'approval_land_org';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.approval_land_doc_no IS 'approval_land_doc_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.land_location IS 'land_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.land_area IS 'land_area';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.land_use IS 'land_use';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.construction_scale IS 'construction_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.land_acquisition_method IS 'land_acquisition_method';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.attachments IS 'attachments';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.valid_until IS 'valid_until';
COMMENT ON COLUMN ods.ods_xmqsmzq_ydghxkz.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_ydghxkz_map_proj ON ods.ods_xmqsmzq_ydghxkz (map_project_code);

/*  06_建设工程规划许可证 · construction_planning_permit  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_jsgcghxkz (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    license_no TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    construction_unit TEXT,
    project_name TEXT,
    build_location TEXT,
    build_scale TEXT,
    attachments TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_jsgcghxkz IS '06_建设工程规划许可证结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.license_no IS 'license_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.build_location IS 'build_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.build_scale IS 'build_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.attachments IS 'attachments';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcghxkz.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_jsgcghxkz_map_proj ON ods.ods_xmqsmzq_jsgcghxkz (map_project_code);

/*  07_施工图设计审批 · construction_drawing_approval  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_sgtsjsp (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    recipient TEXT,
    project_name TEXT,
    construction_location_scale TEXT,
    design_standard TEXT,
    construction_budget TEXT,
    design_org TEXT,
    review_org TEXT,
    design_qualification TEXT,
    attachments TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_sgtsjsp IS '07_施工图设计审批结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.recipient IS 'recipient';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.construction_location_scale IS 'construction_location_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.design_standard IS 'design_standard';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.construction_budget IS 'construction_budget';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.design_org IS 'design_org';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.review_org IS 'review_org';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.design_qualification IS 'design_qualification';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.attachments IS 'attachments';
COMMENT ON COLUMN ods.ods_xmqsmzq_sgtsjsp.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_sgtsjsp_map_proj ON ods.ods_xmqsmzq_sgtsjsp (map_project_code);

/*  08_建设工程消防设计审查 · fire_design_review  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_jsgcxfsjsc (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    construction_unit TEXT,
    project_name TEXT,
    doc_subtype TEXT,
    building_address TEXT,
    application_date TEXT,
    review_conclusion TEXT,
    acceptance_doc_no TEXT,
    building_units TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_jsgcxfsjsc IS '08_建设工程消防设计审查结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.doc_subtype IS 'doc_subtype';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.building_address IS 'building_address';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.application_date IS 'application_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.review_conclusion IS 'review_conclusion';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.acceptance_doc_no IS 'acceptance_doc_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.building_units IS 'building_units';
COMMENT ON COLUMN ods.ods_xmqsmzq_jsgcxfsjsc.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_jsgcxfsjsc_map_proj ON ods.ods_xmqsmzq_jsgcxfsjsc (map_project_code);

/*  09_人防审核 · civil_defense_review  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_rfsh (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    construction_unit TEXT,
    project_name TEXT,
    doc_subtype TEXT,
    construction_address TEXT,
    contact_person TEXT,
    contact_phone TEXT,
    evacuation_reason TEXT,
    total_floor_area TEXT,
    payable_area TEXT,
    receivable_amount TEXT,
    reduction_amount TEXT,
    actual_amount TEXT,
    approval_opinion TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_rfsh IS '09_人防审核结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.doc_subtype IS 'doc_subtype';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.construction_address IS 'construction_address';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.contact_person IS 'contact_person';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.contact_phone IS 'contact_phone';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.evacuation_reason IS 'evacuation_reason';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.total_floor_area IS 'total_floor_area';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.payable_area IS 'payable_area';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.receivable_amount IS 'receivable_amount';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.reduction_amount IS 'reduction_amount';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.actual_amount IS 'actual_amount';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.approval_opinion IS 'approval_opinion';
COMMENT ON COLUMN ods.ods_xmqsmzq_rfsh.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_rfsh_map_proj ON ods.ods_xmqsmzq_rfsh (map_project_code);

/*  10_节能审查 · energy_saving_review  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_jnsc (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    recipient TEXT,
    project_name TEXT,
    construction_location TEXT,
    main_content TEXT,
    annual_energy_consumption TEXT,
    energy_per_unit TEXT,
    review_conclusion TEXT,
    validity_period TEXT,
    annual_electricity TEXT,
    annual_gas TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_jnsc IS '10_节能审查结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.recipient IS 'recipient';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.construction_location IS 'construction_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.main_content IS 'main_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.annual_energy_consumption IS 'annual_energy_consumption';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.energy_per_unit IS 'energy_per_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.review_conclusion IS 'review_conclusion';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.validity_period IS 'validity_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.annual_electricity IS 'annual_electricity';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.annual_gas IS 'annual_gas';
COMMENT ON COLUMN ods.ods_xmqsmzq_jnsc.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_jnsc_map_proj ON ods.ods_xmqsmzq_jnsc (map_project_code);

/*  11_建筑工程施工许可证 · construction_permit  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_jzgcsgxkz (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    license_no TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    construction_unit TEXT,
    project_name TEXT,
    construction_address TEXT,
    construction_scale TEXT,
    contract_period TEXT,
    contract_price TEXT,
    survey_unit TEXT,
    design_unit TEXT,
    construction_company TEXT,
    supervision_unit TEXT,
    general_contractor TEXT,
    remarks TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_jzgcsgxkz IS '11_建筑工程施工许可证结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.license_no IS 'license_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.construction_address IS 'construction_address';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.construction_scale IS 'construction_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.contract_period IS 'contract_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.contract_price IS 'contract_price';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.survey_unit IS 'survey_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.design_unit IS 'design_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.construction_company IS 'construction_company';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.supervision_unit IS 'supervision_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.general_contractor IS 'general_contractor';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.remarks IS 'remarks';
COMMENT ON COLUMN ods.ods_xmqsmzq_jzgcsgxkz.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_jzgcsgxkz_map_proj ON ods.ods_xmqsmzq_jzgcsgxkz (map_project_code);

/*  12_竣工验收备案表 · completion_acceptance_filing  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_jgysbab (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    project_name TEXT,
    doc_subtype TEXT,
    project_address TEXT,
    construction_scale TEXT,
    floor_count TEXT,
    structure_type TEXT,
    project_use TEXT,
    start_date TEXT,
    completion_date TEXT,
    planning_permit_no TEXT,
    construction_permit_no TEXT,
    quality_supervision_org TEXT,
    construction_unit TEXT,
    construction_unit_leader TEXT,
    survey_unit TEXT,
    design_unit TEXT,
    supervision_unit TEXT,
    construction_company TEXT,
    unit_leader TEXT,
    building_units_detail TEXT,
    recipient TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_jgysbab IS '12_竣工验收备案表结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.doc_subtype IS 'doc_subtype';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.project_address IS 'project_address';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.construction_scale IS 'construction_scale';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.floor_count IS 'floor_count';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.structure_type IS 'structure_type';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.project_use IS 'project_use';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.start_date IS 'start_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.completion_date IS 'completion_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.planning_permit_no IS 'planning_permit_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.construction_permit_no IS 'construction_permit_no';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.quality_supervision_org IS 'quality_supervision_org';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.construction_unit IS 'construction_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.construction_unit_leader IS 'construction_unit_leader';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.survey_unit IS 'survey_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.design_unit IS 'design_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.supervision_unit IS 'supervision_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.construction_company IS 'construction_company';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.unit_leader IS 'unit_leader';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.building_units_detail IS 'building_units_detail';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.recipient IS 'recipient';
COMMENT ON COLUMN ods.ods_xmqsmzq_jgysbab.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_jgysbab_map_proj ON ods.ods_xmqsmzq_jgysbab (map_project_code);

/*  13_立项批复 · project_initiation_approval  */
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_lxpf (
    file_id VARCHAR(32) NOT NULL,
    batch_id VARCHAR(32),
    file_name VARCHAR(500),
    template_name VARCHAR(200),
    latest_parse_time TIMESTAMP,
    latest_review_time TIMESTAMP,
    map_project_code VARCHAR(100),
    map_item_code VARCHAR(100),
    map_item_name VARCHAR(500),
    map_file_path TEXT,
    map_attachment_name VARCHAR(1000),
    map_file_type VARCHAR(10),
    map_approval_attachment_id VARCHAR(64),
    map_approval_number VARCHAR(500),
    map_exchange_time TIMESTAMP,
    doc_number TEXT,
    doc_title TEXT,
    issuing_unit TEXT,
    issue_date TEXT,
    recipient TEXT,
    project_code TEXT,
    project_name TEXT,
    construction_location TEXT,
    construction_nature TEXT,
    main_content TEXT,
    fund_sources TEXT,
    bidding_method TEXT,
    construction_requirements TEXT,
    validity_period TEXT,
    approval_conclusion TEXT,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (file_id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_lxpf IS '13_立项批复结构化解析复核结果贴源表';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.file_id IS '解析文件ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.batch_id IS '解析批次ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.file_name IS '解析文件名';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.template_name IS '模板名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.latest_parse_time IS '最近解析时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.latest_review_time IS '最近复核时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_project_code IS '映射-项目编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_item_code IS '映射-审批事项编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_item_name IS '映射-审批事项名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_file_path IS '映射-附件存储路径';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_attachment_name IS '映射-附件名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_file_type IS '映射-附件类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_approval_attachment_id IS '映射-附件主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_approval_number IS '映射-批复文号';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.map_exchange_time IS '映射-数据交换时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.doc_number IS 'doc_number';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.doc_title IS 'doc_title';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.issuing_unit IS 'issuing_unit';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.issue_date IS 'issue_date';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.recipient IS 'recipient';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.project_code IS 'project_code';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.project_name IS 'project_name';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.construction_location IS 'construction_location';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.construction_nature IS 'construction_nature';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.main_content IS 'main_content';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.fund_sources IS 'fund_sources';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.bidding_method IS 'bidding_method';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.construction_requirements IS 'construction_requirements';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.validity_period IS 'validity_period';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.approval_conclusion IS 'approval_conclusion';
COMMENT ON COLUMN ods.ods_xmqsmzq_lxpf.etl_time IS '贴源加载时间';
CREATE INDEX IF NOT EXISTS idx_lxpf_map_proj ON ods.ods_xmqsmzq_lxpf (map_project_code);
