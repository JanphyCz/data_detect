-- =============================================================================
-- 项目全生命周期-项目调度模型 — ODS + DWD 物理模型 DDL
-- 颗粒度（DWD）：project_id + dispatch_period_no
-- 设计：output/xmqsmzq-dispatch/项目全生命周期-项目调度模型-物理模型设计.md
-- ODS 列类型/中文注释/主键：datasource_fields + table_level_probe_results（DS-20260403-B4160994）
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS ods;
CREATE SCHEMA IF NOT EXISTS dwd;

-- =============================================================================
-- 第一部分 — ODS 码表（与招投中标域共用）
-- =============================================================================
DROP TABLE IF EXISTS ods.ods_xmqsmzq_code_field_mapping;
-- ODS 代码字段映射码表（招投中标模型）
-- DWD 通过 field_name + code_value 关联，禁止在 DWD SQL 内硬编码 VALUES 码表

CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_code_field_mapping (
    field_name      VARCHAR(64)   NOT NULL,
    field_name_cn   VARCHAR(200),
    context_field   VARCHAR(64)   NOT NULL DEFAULT '',
    context_value   VARCHAR(100)  NOT NULL DEFAULT '',
    code_value      VARCHAR(100)  NOT NULL,
    code_name       TEXT,
    code_table_id   VARCHAR(32),
    source_type     VARCHAR(50)   NOT NULL DEFAULT 'standard_code',
    sort_order      INTEGER       DEFAULT 0,
    is_enabled      BOOLEAN       NOT NULL DEFAULT TRUE,
    etl_time        TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (field_name, context_field, context_value, code_value)
);

COMMENT ON TABLE ods.ods_xmqsmzq_code_field_mapping IS '招投中标 ODS 代码映射码表；数据来自 standard_code_info/items';
COMMENT ON COLUMN ods.ods_xmqsmzq_code_field_mapping.field_name IS '源字段英文名，与 CG 表列名一致';
COMMENT ON COLUMN ods.ods_xmqsmzq_code_field_mapping.context_field IS '条件字段名；空串表示无上下文（如 zhaobiaofangshi）';
COMMENT ON COLUMN ods.ods_xmqsmzq_code_field_mapping.context_value IS '条件字段取值；如 fabaotype 映射时取 projectjiaoyitype 码';
COMMENT ON COLUMN ods.ods_xmqsmzq_code_field_mapping.code_value IS '代码原值';
COMMENT ON COLUMN ods.ods_xmqsmzq_code_field_mapping.code_name IS '代码中文名称（DWD *_desc 来源）';

CREATE INDEX IF NOT EXISTS idx_ods_xmqsmzq_code_map_field
    ON ods.ods_xmqsmzq_code_field_mapping (field_name)
    WHERE is_enabled;

-- 自旧版 (field_name, code_value) 升级时执行（新库可忽略）：
-- ALTER TABLE ods.ods_xmqsmzq_code_field_mapping
--     ADD COLUMN IF NOT EXISTS context_field VARCHAR(64) NOT NULL DEFAULT '',
--     ADD COLUMN IF NOT EXISTS context_value VARCHAR(100) NOT NULL DEFAULT '';
-- UPDATE ods_xmqsmzq_code_field_mapping SET context_field = '', context_value = '' WHERE context_field IS NULL;
-- ALTER TABLE ods.ods_xmqsmzq_code_field_mapping DROP CONSTRAINT IF EXISTS ods_xmqsmzq_code_field_mapping_pkey;
-- ALTER TABLE ods.ods_xmqsmzq_code_field_mapping
--     ADD PRIMARY KEY (field_name, context_field, context_value, code_value);

-- =============================================================================
-- 第二部分 — ODS 贴源（9 张，结构≈源表 + etl_time）
-- =============================================================================

-- 省重点项目表（重大项目-计划）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_point_plan_task_project;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_point_plan_task_project (
    id VARCHAR(36) NOT NULL,
    task_id VARCHAR(38),
    source_project_id VARCHAR(38),
    belong_year NUMERIC(10,0),
    project_name VARCHAR(2000),
    project_code VARCHAR(100),
    project_content VARCHAR(4000),
    start_year TIMESTAMP,
    end_year TIMESTAMP,
    place_code VARCHAR(6),
    place_code_detail VARCHAR(1024),
    construction_stage VARCHAR(64),
    the_industry VARCHAR(16),
    project_source VARCHAR(200),
    project_progress VARCHAR(2000),
    year_plan_project_content VARCHAR(2000),
    investment VARCHAR(200),
    last_year_plan_investment NUMERIC(18,4),
    expect_current_end_fin_total_invest NUMERIC(14,4),
    national_budget_funds NUMERIC(18,4),
    central_budget_funds NUMERIC(18,4),
    central_special_construction_funds NUMERIC(18,4),
    other_central_financial_funds NUMERIC(18,4),
    provincial_public_budget NUMERIC(18,4),
    provincial_government_bonds NUMERIC(18,4),
    provincial_government_funds NUMERIC(18,4),
    county_finance NUMERIC(18,4),
    other_funds NUMERIC(18,4),
    plan_approval_information VARCHAR(128),
    eia_approval_information VARCHAR(128),
    capability_approval_information VARCHAR(128),
    approval_information VARCHAR(128),
    planned_floor_area NUMERIC(18,4),
    new_construction_land NUMERIC(18,4),
    year_new_construction_land NUMERIC(18,4),
    permanent_basic_land NUMERIC(18,4),
    year_forest_area_land NUMERIC(18,4),
    is_demolition NUMERIC(10,0),
    is_carry_forward NUMERIC(10,0),
    tj_code VARCHAR(100),
    capital_construction_procedure VARCHAR(255),
    nature_of_investment_subject VARCHAR(64),
    project_visual_dept_name VARCHAR(600),
    report_user_name VARCHAR(75),
    competent_department VARCHAR(128),
    construction_unit VARCHAR(128),
    construction_unit_director VARCHAR(128),
    design_unit VARCHAR(128),
    supervisor_unit VARCHAR(128),
    supervisor_unit_director VARCHAR(128),
    build_unit VARCHAR(128),
    funds_source VARCHAR(128),
    project_director VARCHAR(128),
    project_director_phone VARCHAR(16),
    contact_name VARCHAR(128),
    contact_phone VARCHAR(16),
    division_code VARCHAR(6),
    project_second_belong VARCHAR(16),
    remark VARCHAR(128),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    area_code VARCHAR(6),
    tj_code_type VARCHAR(64),
    no_tj_code_reason VARCHAR(255),
    is_province_big_project VARCHAR(6),
    county_status VARCHAR(2),
    city_status VARCHAR(2),
    province_status VARCHAR(2),
    county_lock VARCHAR(2),
    city_lock VARCHAR(2),
    province_lock VARCHAR(2),
    draw_up_finish VARCHAR(1),
    is_join_project VARCHAR(4),
    county_code VARCHAR(100),
    create_user_name VARCHAR(200),
    has_tj_code VARCHAR(4),
    create_department_guid VARCHAR(38),
    industrial_park VARCHAR(16),
    is_history_project VARCHAR(4),
    project_sort VARCHAR(4),
    engineer_name VARCHAR(128),
    engineer_phone VARCHAR(16),
    is_floatingcapital VARCHAR(4),
    floatingcapital VARCHAR(100),
    totalcapital VARCHAR(100),
    othercapital VARCHAR(100),
    enterprise_name VARCHAR(256),
    lerep_certno VARCHAR(50),
    construct_per VARCHAR(10),
    handle_suggestion VARCHAR(2),
    not_big_pro_cause VARCHAR(200),
    other_confirm_funds NUMERIC(18,4),
    other_unconfirm_funds NUMERIC(18,4),
    unitregistregis_type VARCHAR(50),
    unitholding_situation VARCHAR(50),
    region_auth VARCHAR(100),
    project_attribute VARCHAR(2),
    clean_energy_industry VARCHAR(20),
    common_data VARCHAR(2),
    project_other_content VARCHAR(2000),
    social_offset VARCHAR(1000),
    qiye_lock VARCHAR(2),
    qiye_status VARCHAR(2),
    report_user_type VARCHAR(2),
    report_submit_dept_id VARCHAR(200),
    is_diaochu VARCHAR(10),
    manage_code VARCHAR(10),
    report_time TIMESTAMP,
    project_introduction VARCHAR(4000),
    fiscal_funds_information VARCHAR(128),
    construct_place_detail VARCHAR(512),
    relevant_unit VARCHAR(1000),
    project_type VARCHAR(16),
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_point_plan_task_project IS '省重点项目表（重大项目-计划）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.id IS '主键ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.task_id IS '任务id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.source_project_id IS '储备库id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.belong_year IS '项目所属年份';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_name IS '项目名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_code IS '项目代码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_content IS '建设规模及内容';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.start_year IS '拟开工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.end_year IS '拟建成时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.place_code IS '建设地点';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.place_code_detail IS '建设地点详情（中文）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.construction_stage IS '建设阶段';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.the_industry IS '所属行业领域';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_source IS '项目来源';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_progress IS '工程进展情况';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.year_plan_project_content IS '年度主要建设内容（计划安排）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.investment IS '总投资（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.last_year_plan_investment IS '年度投资计划（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.expect_current_end_fin_total_invest IS '2022年底预计累计完成投资（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.national_budget_funds IS '国家预算资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.central_budget_funds IS '中央预算内投资资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.central_special_construction_funds IS '中央专项建设基金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.other_central_financial_funds IS '中央其他财政性投资资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.provincial_public_budget IS '省级公共预算';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.provincial_government_bonds IS '省级政府债券';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.provincial_government_funds IS '省级政府性基金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.county_finance IS '市（县）级财政';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.other_funds IS '其他资金（银行贷款、自筹等）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.plan_approval_information IS '规划选址和用地预审批准机关、文号及日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.eia_approval_information IS '环评批准机关、文号及日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.capability_approval_information IS '能评批准机关、文号及日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.approval_information IS '审批（核准、备案）机关、文号及日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.planned_floor_area IS '项目计划占地规模（亩）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.new_construction_land IS '新增建设用地（亩）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.year_new_construction_land IS '年度（2023）新增建设用地（亩）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.permanent_basic_land IS '占用永久基本农田（亩）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.year_forest_area_land IS '年度（2023）用林面积（亩）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_demolition IS '是否涉及拆迁情况';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_carry_forward IS '是否为结转项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.tj_code IS '统计部门入库代码（已开工三个月以上项目需提供）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.capital_construction_procedure IS '基建程序';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.nature_of_investment_subject IS '投资主体性质';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_visual_dept_name IS '包保责任领导职务';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.report_user_name IS '包保责任领导\t';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.competent_department IS '主管部门';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.construction_unit IS '建设单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.construction_unit_director IS '建设单位负责人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.design_unit IS '设计单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.supervisor_unit IS '监理单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.supervisor_unit_director IS '监理单位负责人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.build_unit IS '施工单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.funds_source IS '资金来源';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_director IS '项目负责人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_director_phone IS '项目负责人手机号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.contact_name IS '项目信息员';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.contact_phone IS '项目信息员手机号码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.division_code IS '项目所属行政区划';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_second_belong IS '项目二级归属（省直-1；央企-2）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.remark IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.create_user_id IS '创建用户ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.update_user_id IS '更新用户ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.area_code IS '项目来源id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.tj_code_type IS '统计入库代码类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.no_tj_code_reason IS '无统计入库代码原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_province_big_project IS '是否申报省大中型项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.county_status IS '县级报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.city_status IS '市级报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.province_status IS '省级报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.county_lock IS '县级锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.city_lock IS '市级锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.province_lock IS '省级锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.draw_up_finish IS '完整度';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_join_project IS '是否加入项目库（1:是;0:否）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.county_code IS '县区';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.create_user_name IS '项目录入人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.has_tj_code IS '是否有统计入库代码（1:是;0:否）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.create_department_guid IS '创建部门ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.industrial_park IS '产业园区';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_history_project IS '是否省重点历史数据1:是;0:否）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_sort IS '项目排序';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.engineer_name IS '工程部部长';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.engineer_phone IS '工程部部长联系手机号码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_floatingcapital IS '是否有铺底流动资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.floatingcapital IS '铺底流动资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.totalcapital IS '固定资产投资';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.othercapital IS '其他';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.enterprise_name IS '项目法人单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.lerep_certno IS '项目法人证照号码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.construct_per IS '建设性质';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.handle_suggestion IS '上年项目处理意见（0：停止调度；1：修改完善继续纳入）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.not_big_pro_cause IS '上年项目不再纳入今年项目的原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.other_confirm_funds IS '已落实其他资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.other_unconfirm_funds IS '已落实其他资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.unitregistregis_type IS '登记注册类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.unitholding_situation IS '控股情况';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.region_auth IS '项目单位隶属层级';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_attribute IS '项目类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.clean_energy_industry IS '省重点行业细分子类';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.common_data IS '公共指标数据是否一致（1：一致；0：不一致；）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_other_content IS '建设内容';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.social_offset IS '建成后社会效益';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.qiye_lock IS '企业锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.qiye_status IS '企业报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.report_user_type IS '上报用户类型 5普通企业上报 6 央企普通用户上报';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.report_submit_dept_id IS '上报部门';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.is_diaochu IS '是否调出';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.manage_code IS '管理区域码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.report_time IS '上报时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_introduction IS '项目简介-项目概括';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.fiscal_funds_information IS '财政资金机关、文号及日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.construct_place_detail IS '建设地点（县级+乡镇级）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.relevant_unit IS '项目简介相关单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.project_type IS '审核备类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_point_plan_task_project.etl_time IS '贴源加载时间';

-- 省重点调度进展表（重大项目-当前）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_point;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_point (
    id VARCHAR(38) NOT NULL,
    source_id VARCHAR(38),
    project_id VARCHAR(38),
    task_issued_id VARCHAR(38),
    major_year_build_content VARCHAR(2000),
    major_problem_suggestion VARCHAR(2000),
    fill_info VARCHAR(10),
    is_confirm NUMERIC(10,0),
    approve_status VARCHAR(16),
    note VARCHAR(255),
    version NUMERIC(10,0),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_project_dispatch_impl_point IS '省重点调度进展表（重大项目-当前）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.id IS '序号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.source_id IS '来源项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.project_id IS '储备项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.task_issued_id IS '调度任务下发id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.major_year_build_content IS '主要形象进度';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.major_problem_suggestion IS '存在主要问题';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.fill_info IS '填报情况 1、2：未填报；3：已填报';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.is_confirm IS '是否已确认';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.approve_status IS '审核状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.note IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.create_user_id IS '创建人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.update_user_id IS '更新用户id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_point.etl_time IS '贴源加载时间';

-- 省重点调度历史进展表（重大项目-历史）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_history_point;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_history_point (
    id VARCHAR(38) NOT NULL,
    source_id VARCHAR(38),
    project_id VARCHAR(38),
    task_issued_id VARCHAR(38),
    task_number VARCHAR(38),
    major_year_build_content VARCHAR(2000),
    major_problem_suggestion VARCHAR(2000),
    fill_info VARCHAR(10),
    is_confirm NUMERIC(10,0),
    approve_status VARCHAR(16),
    note VARCHAR(255),
    version NUMERIC(10,0),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_project_dispatch_impl_history_point IS '省重点调度历史进展表（重大项目-历史）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.id IS '序号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.source_id IS '来源项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.project_id IS '储备项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.task_issued_id IS '调度任务下发id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.task_number IS '任务期号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.major_year_build_content IS '主要形象进度';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.major_problem_suggestion IS '存在主要问题';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.fill_info IS '填报情况 1、2：未填报；3：已填报';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.is_confirm IS '是否已确认';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.approve_status IS '审核状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.note IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.create_user_id IS '创建人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.update_user_id IS '更新用户id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point.etl_time IS '贴源加载时间';

-- 省大中型项目表（大中型-计划）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_major_plan_task_project;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_major_plan_task_project (
    id VARCHAR(36) NOT NULL,
    task_id VARCHAR(38),
    source_project_id VARCHAR(38),
    belong_year NUMERIC(10,0),
    project_name VARCHAR(2000),
    project_code VARCHAR(100),
    address VARCHAR(2000),
    project_content VARCHAR(4000),
    investment VARCHAR(200),
    construct_per VARCHAR(10),
    division_code VARCHAR(6),
    project_type VARCHAR(16),
    start_year TIMESTAMP,
    end_year TIMESTAMP,
    place_code VARCHAR(6),
    place_code_detail VARCHAR(1024),
    the_industry VARCHAR(16),
    industry VARCHAR(6),
    apply_date VARCHAR(50),
    industry_structure VARCHAR(10),
    isppp VARCHAR(1),
    istechnacil VARCHAR(2),
    is_use VARCHAR(1),
    project_attributes_more VARCHAR(50),
    contact_name VARCHAR(200),
    contact_tel VARCHAR(32),
    contact_phone VARCHAR(16),
    enterprise_name VARCHAR(256),
    enterprise_nature VARCHAR(6),
    lerep_certno VARCHAR(50),
    lerep_certtype VARCHAR(6),
    lerep_type VARCHAR(10),
    extract_time TIMESTAMP,
    expect_current_end_fin_total_invest NUMERIC(14,4),
    last_year_plan_investment NUMERIC(18,4),
    current_plan_pub_total_invest NUMERIC(18,4),
    pro_sp_type_dep_name VARCHAR(100),
    gj_reply_no_feasibility VARCHAR(150),
    project_visual_dept_name VARCHAR(600),
    report_user_name VARCHAR(75),
    create_user_name VARCHAR(200),
    gj_build_address VARCHAR(200),
    county_code VARCHAR(100),
    is_big_pro VARCHAR(2),
    is_old_pro VARCHAR(6),
    not_big_pro_cause VARCHAR(200),
    tj_code VARCHAR(100),
    is_province_key_project VARCHAR(6),
    is_single_place_pro VARCHAR(2),
    is_always_use_farm VARCHAR(2),
    is_use_zoology_redline VARCHAR(2),
    county_status VARCHAR(2),
    city_status VARCHAR(2),
    province_status VARCHAR(2),
    county_lock VARCHAR(2),
    city_lock VARCHAR(2),
    province_lock VARCHAR(2),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    create_department_guid VARCHAR(38),
    pro_type VARCHAR(150),
    area_code_two_level_desc VARCHAR(50),
    province_department_code VARCHAR(38),
    draw_up_finish VARCHAR(1),
    area_code VARCHAR(6),
    handle_suggestion VARCHAR(2),
    is_join_plan VARCHAR(4),
    is_join_major VARCHAR(4),
    has_tj_code VARCHAR(4),
    tj_code_type VARCHAR(64),
    no_tj_code_reason VARCHAR(255),
    link_man VARCHAR(100),
    link_phone VARCHAR(100),
    is_floatingcapital VARCHAR(4),
    floatingcapital VARCHAR(100),
    totalcapital VARCHAR(100),
    othercapital VARCHAR(100),
    is_carry_forward VARCHAR(4),
    unitregistregis_type VARCHAR(50),
    unitholding_situation VARCHAR(50),
    region_auth VARCHAR(100),
    common_data VARCHAR(2),
    version NUMERIC(10,0),
    qiye_lock VARCHAR(2),
    qiye_status VARCHAR(2),
    report_submit_dept_id VARCHAR(150),
    is_diaochu VARCHAR(10),
    manage_code VARCHAR(10),
    pre_review_status VARCHAR(20),
    pre_review_suggestion VARCHAR(500),
    pre_review_info TEXT,
    is_adjust VARCHAR(1),
    remark VARCHAR(1000),
    construct_place_detail VARCHAR(512),
    province_dept_name VARCHAR(50),
    province_dept_phone VARCHAR(16),
    private_project VARCHAR(2),
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_major_plan_task_project IS '省大中型项目表（大中型-计划）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.id IS '项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.task_id IS '任务id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.source_project_id IS '储备库id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.belong_year IS '项目所属年份';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.project_name IS '项目名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.project_code IS '项目代码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.address IS '项目地址';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.project_content IS '建设规模及内容';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.investment IS '总投资（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.construct_per IS '建设性质';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.division_code IS '项目所属行政区划';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.project_type IS '审核备类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.start_year IS '拟开工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.end_year IS '拟建成时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.place_code IS '建设地点';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.place_code_detail IS '建设地点详情';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.the_industry IS '所属行业';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.industry IS '国标行业';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.apply_date IS '申报日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.industry_structure IS '产业结构指导目录';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.isppp IS '是否ppp项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.istechnacil IS '是否技改类项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_use IS '是否有效';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.project_attributes_more IS '项目属性';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.contact_name IS '联系人名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.contact_tel IS '联系电话';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.contact_phone IS '联系手机';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.enterprise_name IS '项目法人单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.enterprise_nature IS '项目单位性质';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.lerep_certno IS '项目法人证照号码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.lerep_certtype IS '项目法人证照类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.lerep_type IS '项目单位类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.extract_time IS '时间戳';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.expect_current_end_fin_total_invest IS '至2021年底预计累计完成投资（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.last_year_plan_investment IS '2022年投资计划（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.current_plan_pub_total_invest IS '截至2021年9月底累计已完成投资（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.pro_sp_type_dep_name IS '项目审批单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.gj_reply_no_feasibility IS '项目批复文号\t';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.project_visual_dept_name IS '包保责任领导职务';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.report_user_name IS '包保责任领导\t';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.create_user_name IS '项目录入人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.gj_build_address IS '项目来源';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.county_code IS '县区';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_big_pro IS '是否2021年大中型项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_old_pro IS '是否继续纳入2022年大中型项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.not_big_pro_cause IS '2021年大中型项目不再纳入2022年大中型项目的原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.tj_code IS '统计部门入库代码（已开工三个月以上项目需提供）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_province_key_project IS '是否拟申报2022年省重点建设项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_single_place_pro IS '是否拟同时申报纳入重点保障用地的省级人民政府重大项目清单的项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_always_use_farm IS '是否占用永久基本农田';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_use_zoology_redline IS '是否占用生态保护红线';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.county_status IS '县级报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.city_status IS '市级报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.province_status IS '省级报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.county_lock IS '县级锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.city_lock IS '市级锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.province_lock IS '省级锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.create_user_id IS '创建用户ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.create_time IS '更新用户ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.update_user_id IS '更新用户ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.create_department_guid IS '创建部门ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.pro_type IS '项目类别';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.area_code_two_level_desc IS '项目隶属描述（二级）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.province_department_code IS '省级部门代码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.draw_up_finish IS '完整度';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.area_code IS '项目来源id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.handle_suggestion IS '上年大中型项目处理意见（0：停止调度；1：修改完善继续纳入）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_join_plan IS '是否加入计划库（1:是;0:否）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_join_major IS '是否加入重点项目库（1:是;0:否）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.has_tj_code IS '是否有统计入库代码（1:是;0:否）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.tj_code_type IS '统计入库代码类型（2:一项一统;1:一统多项;0:一项多统）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.no_tj_code_reason IS '无统计入库代码原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.link_man IS '调度联系人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.link_phone IS '调度联系人手机号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_floatingcapital IS '是否有铺底流动资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.floatingcapital IS '铺底流动资金';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.totalcapital IS '固定资产投资';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.othercapital IS '其他';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_carry_forward IS '是否为结转项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.unitregistregis_type IS '登记注册类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.unitholding_situation IS '控股情况';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.region_auth IS '项目单位隶属层级';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.common_data IS '公共数据指标是否一致（1：一致；0：不一致）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.qiye_lock IS '企业锁';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.qiye_status IS '企业报送状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.report_submit_dept_id IS '上报部门ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_diaochu IS '是否调出';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.manage_code IS '管理区域码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.pre_review_status IS '预审状态 1：拟通过 2：拟不通过  空或是其它：待预审';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.pre_review_suggestion IS 'AI接口返回的建议';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.pre_review_info IS 'AI预审详情';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.is_adjust IS '是否为中期调整项目';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.remark IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.construct_place_detail IS '建设地点（县级+乡镇级）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.province_dept_name IS '省本级处室联系人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.province_dept_phone IS '省本级处室联系电话';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.private_project IS '民间投资项目 (1-是，0-否)';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_major_plan_task_project.etl_time IS '贴源加载时间';

-- 调度主表（大中型-当前）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_major;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_major (
    id VARCHAR(38) NOT NULL,
    project_id VARCHAR(38),
    task_issued_id VARCHAR(38),
    actual_start_time TIMESTAMP,
    actual_end_time TIMESTAMP,
    is_start NUMERIC(10,0),
    is_old_start NUMERIC(10,0),
    un_start_reason VARCHAR(2000),
    is_work NUMERIC(10,0),
    project_stage VARCHAR(38),
    year_build_content VARCHAR(2000),
    problem_suggestion VARCHAR(2000),
    old_total_complete_money NUMERIC(10,0),
    total_complete_money NUMERIC(10,0),
    area_code VARCHAR(38),
    fill_info VARCHAR(10),
    is_confirm NUMERIC(10,0),
    note VARCHAR(255),
    version NUMERIC(10,0),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    problem_remove VARCHAR(2),
    problem_level VARCHAR(2),
    is_normal_progress VARCHAR(2),
    expect_start_time TIMESTAMP,
    problem_unit VARCHAR(100),
    is_resume VARCHAR(4),
    next_step_work VARCHAR(1000),
    expect_end_time TIMESTAMP,
    un_work_reason VARCHAR(2000),
    overtime_reason VARCHAR(150),
    active_status VARCHAR(10),
    no_fill_count NUMERIC(19,0),
    current_task_number VARCHAR(10),
    is_pass VARCHAR(10),
    un_start_reason_detail VARCHAR(50),
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_project_dispatch_impl_major IS '调度主表（大中型-当前）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.id IS '序号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.project_id IS '储备项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.task_issued_id IS '调度任务下发id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.actual_start_time IS '实际开工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.actual_end_time IS '实际竣工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_start IS '是否已开工';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_old_start IS '历史是否已开工';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.un_start_reason IS '未按期开工原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_work IS '是否已竣工';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.project_stage IS '项目阶段';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.year_build_content IS '形象进度';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.problem_suggestion IS '问题及建议进展情况及下一步工作安排';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.old_total_complete_money IS '上期累计完成资金（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.total_complete_money IS '本期累计完成资金（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.area_code IS '地区编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.fill_info IS '填报情况 1、2：未填报；3：已填报';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_confirm IS '是否已确认';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.note IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.create_user_id IS '创建人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.update_user_id IS '更新用户id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.problem_remove IS '问题是否消除';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.problem_level IS '1:县（区）级层面 , 2:市级层面, 3:省级层面';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_normal_progress IS '进度是否正常';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.expect_start_time IS '预计开工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.problem_unit IS '问题涉及单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_resume IS '是否销项(0:否 1:是)';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.next_step_work IS '下步工作打算';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.expect_end_time IS '预计竣工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.un_work_reason IS '未按年初计划建成原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.overtime_reason IS '超时序、低时序原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.active_status IS '项目活跃状态(0:正常 1:休眠 2:冻结)';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.no_fill_count IS '未填报次数';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.current_task_number IS '目前调度期号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.is_pass IS '是否审核通过';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.un_start_reason_detail IS '未按期开工原因详细解释';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_major.etl_time IS '贴源加载时间';

-- 省大中型调度历史进展表（大中型-历史桥）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_history_large;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_history_large (
    id VARCHAR(38) NOT NULL,
    source_id VARCHAR(38),
    project_id VARCHAR(38),
    task_issued_id VARCHAR(38),
    task_number VARCHAR(38),
    image_date TIMESTAMP,
    image_desc VARCHAR(100),
    fill_info VARCHAR(10),
    is_confirm NUMERIC(10,0),
    note VARCHAR(255),
    version NUMERIC(10,0),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_project_dispatch_impl_history_large IS '省大中型调度历史进展表（大中型-历史桥）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.id IS '序号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.source_id IS '来源项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.project_id IS '储备项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.task_issued_id IS '调度任务下发id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.task_number IS '调度任务期号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.image_date IS '工程形象进度图片日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.image_desc IS '工程形象进度图片描述';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.fill_info IS '填报情况 1、2：未填报；3：已填报';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.is_confirm IS '是否已确认';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.note IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.create_user_id IS '创建人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.update_user_id IS '更新用户id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large.etl_time IS '贴源加载时间';

-- 历史调度主表（大中型-历史明细）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_history_major;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_project_dispatch_impl_history_major (
    id VARCHAR(38) NOT NULL,
    project_id VARCHAR(38),
    task_issued_id VARCHAR(38),
    task_number VARCHAR(38),
    actual_start_time TIMESTAMP,
    actual_end_time TIMESTAMP,
    is_start NUMERIC(10,0),
    is_old_start NUMERIC(10,0),
    un_start_reason VARCHAR(2000),
    is_work NUMERIC(10,0),
    project_stage VARCHAR(38),
    year_build_content VARCHAR(2000),
    problem_suggestion VARCHAR(2000),
    old_total_complete_money NUMERIC(10,0),
    total_complete_money NUMERIC(10,0),
    area_code VARCHAR(38),
    fill_info VARCHAR(10),
    is_confirm NUMERIC(10,0),
    note VARCHAR(255),
    version NUMERIC(10,0),
    create_user_id VARCHAR(38),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_time TIMESTAMP,
    problem_remove VARCHAR(2),
    problem_level VARCHAR(2),
    is_normal_progress VARCHAR(2),
    expect_start_time TIMESTAMP,
    problem_unit VARCHAR(100),
    next_step_work VARCHAR(1000),
    is_resume VARCHAR(4),
    expect_end_time TIMESTAMP,
    un_work_reason VARCHAR(2000),
    overtime_reason VARCHAR(150),
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_project_dispatch_impl_history_major IS '历史调度主表（大中型-历史明细）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.id IS '序号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.project_id IS '储备项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.task_issued_id IS '调度任务下发id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.task_number IS '调度任务期号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.actual_start_time IS '实际开工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.actual_end_time IS '实际竣工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.is_start IS '是否已开工';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.is_old_start IS '历史是否已开工';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.un_start_reason IS '未开工原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.is_work IS '是否已竣工';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.project_stage IS '项目阶段';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.year_build_content IS '形象进度';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.problem_suggestion IS '问题及建议进展情况及下一步工作安排';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.old_total_complete_money IS '上期累计完成资金（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.total_complete_money IS '本期累计完成资金（万元）';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.area_code IS '地区编码';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.fill_info IS '填报情况 1、2：未填报；3：已填报';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.is_confirm IS '是否已确认';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.note IS '备注';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.create_user_id IS '创建人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.update_user_id IS '更新用户id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.problem_remove IS '问题是否消除';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.problem_level IS '1:县（区）级层面 , 2:市级层面, 3:省级层面';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.is_normal_progress IS '进度是否正常';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.expect_start_time IS '预计开工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.problem_unit IS '项目问题设计单位';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.next_step_work IS '下步工作打算';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.is_resume IS '是否销项(0:否 1:是)';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.expect_end_time IS '预计竣工时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.un_work_reason IS '未按年初计划建成原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.overtime_reason IS '超时序、低时序原因';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major.etl_time IS '贴源加载时间';

-- 调度任务下发表（共用）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_dispatch_task_issued;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_dispatch_task_issued (
    id VARCHAR(38) NOT NULL,
    dispatch_task_id VARCHAR(38),
    task_number VARCHAR(14),
    name VARCHAR(300),
    type NUMERIC(2,0),
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    status VARCHAR(10),
    task_create_way VARCHAR(1),
    create_department_guid VARCHAR(38),
    create_department_fullname VARCHAR(200),
    create_user_id VARCHAR(38),
    create_user_name VARCHAR(100),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_user_name VARCHAR(100),
    update_time TIMESTAMP,
    version NUMERIC(10,0),
    have_carry_down VARCHAR(1),
    sc_task_id VARCHAR(38),
    task_scope VARCHAR(2),
    task_index VARCHAR(20),
    is_pause VARCHAR(2),
    dispatch_date TIMESTAMP,
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_dispatch_task_issued IS '调度任务下发表（共用）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.id IS '主键id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.dispatch_task_id IS '调度任务id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.task_number IS '任务期号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.name IS '名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.type IS '类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.start_time IS '开始时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.end_time IS '结束时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.status IS '状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.task_create_way IS '创建方式';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.create_department_guid IS '创建部门id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.create_department_fullname IS '创建部门名称';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.create_user_id IS '创建人ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.create_user_name IS '创建人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.update_user_id IS '更新人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.update_user_name IS '更新人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.have_carry_down IS '预计';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.sc_task_id IS '备用调度id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.task_scope IS '标识';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.task_index IS '排序';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.is_pause IS '是否暂停';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.dispatch_date IS '调度日期';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued.etl_time IS '贴源加载时间';

-- 调度项目下发表（共用桥表）
-- ODS 主键来源：table_level_probe_results.logical_primary_keys（ID） → (id)
DROP TABLE IF EXISTS ods.ods_xmqsmzq_com_dispatch_task_issued_project;
CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_com_dispatch_task_issued_project (
    id VARCHAR(38) NOT NULL,
    source_id VARCHAR(38),
    source_type NUMERIC(1,0),
    dispatch_task_id VARCHAR(38),
    dispatch_task_issued_id VARCHAR(38),
    status VARCHAR(10),
    create_user_id VARCHAR(38),
    create_user_name VARCHAR(100),
    create_time TIMESTAMP,
    update_user_id VARCHAR(38),
    update_user_name VARCHAR(100),
    update_time TIMESTAMP,
    version NUMERIC(10,0),
    task_number VARCHAR(14),
    last_fill_department_guid VARCHAR(38),
    sc_paln_task_id VARCHAR(38),
    project_id VARCHAR(38),
    achievements_invest_open NUMERIC(1,0),
    store_id VARCHAR(38),
    etl_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
);
COMMENT ON TABLE ods.ods_xmqsmzq_com_dispatch_task_issued_project IS '调度项目下发表（共用桥表）；贴源+etl_time';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.id IS '主键id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.source_id IS '项目来源id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.source_type IS '来源类型';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.dispatch_task_id IS '调度任务id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.dispatch_task_issued_id IS '调度计划id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.status IS '状态';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.create_user_id IS '创建人ID';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.create_user_name IS '创建人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.create_time IS '创建时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.update_user_id IS '更新人id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.update_user_name IS '更新人';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.update_time IS '更新时间';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.version IS '版本号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.task_number IS '任务期号';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.last_fill_department_guid IS '部门id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.sc_paln_task_id IS '项目任务id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.project_id IS '项目id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.achievements_invest_open IS '使用投资';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.store_id IS '储备id';
COMMENT ON COLUMN ods.ods_xmqsmzq_com_dispatch_task_issued_project.etl_time IS '贴源加载时间';

-- =============================================================================
-- 第三部分 — DWD 宽表（2 张）
-- =============================================================================

-- dwd_xmqsmzq_zdxmddxxkb — 重大项目调度信息宽表
DROP TABLE IF EXISTS dwd.dwd_xmqsmzq_zdxmddxxkb;
CREATE TABLE IF NOT EXISTS dwd.dwd_xmqsmzq_zdxmddxxkb (
    project_id                               VARCHAR(64) NOT NULL,
    dispatch_period_no                       VARCHAR(38) NOT NULL,
    project_name                             VARCHAR(500),
    source_project_id                        VARCHAR(64),
    project_code                             VARCHAR(100),
    image_progress                           TEXT,
    issues_and_suggestions                   TEXT,
    last_period_completed_funds_wan          NUMERIC(20, 4),
    current_period_completed_investment_wan  NUMERIC(20, 4),
    last_period_year_completion_rate         VARCHAR(32),
    current_period_year_completion_rate      VARCHAR(32),
    dispatch_record_id                       VARCHAR(64),
    dispatch_project_id                      VARCHAR(64),
    dispatch_task_issued_id                  VARCHAR(64),
    task_issued_id                           VARCHAR(64),
    dispatch_date                            TIMESTAMP,
    dispatch_start_time                      TIMESTAMP,
    dispatch_end_time                        TIMESTAMP,
    dispatch_task_status                     VARCHAR(20),
    dispatch_task_status_desc                TEXT,
    fill_info                                VARCHAR(20),
    fill_info_desc                           TEXT,
    approve_status                           VARCHAR(20),
    approve_status_desc                      TEXT,
    data_segment                             VARCHAR(16),
    project_category                         VARCHAR(32) NOT NULL DEFAULT '重大项目',
    etl_time                                 TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id, dispatch_period_no)
);
COMMENT ON TABLE dwd.dwd_xmqsmzq_zdxmddxxkb IS '重大项目（省重点）项目调度信息宽表；当前+历史合并，每期一条';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.project_id IS '省重点计划表 ID（COM_POINT_PLAN_TASK_PROJECT.ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_period_no IS '调度期次号（源字段 TASK_NUMBER，格式 YYYYMM）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.project_name IS '项目名称';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.source_project_id IS '储备库项目 ID，对接全生命周期/赋码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.project_code IS '项目代码，对接审批/赋码域';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.image_progress IS '形象进度（重大：年度建设内容；大中型：形象进度描述）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.issues_and_suggestions IS '存在问题及建议';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.last_period_completed_funds_wan IS '上一期已完成投资（万元）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.current_period_completed_investment_wan IS '本期已完成投资（万元）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.last_period_year_completion_rate IS '上一期年度投资完成率';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.current_period_year_completion_rate IS '本期年度投资完成率';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_record_id IS '调度记录主键（当前/历史调度表 ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_project_id IS '调度表项目关联键（源 PROJECT_ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_task_issued_id IS '调度任务下发记录 ID';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.task_issued_id IS '调度任务下发表 ID（COM_DISPATCH_TASK_ISSUED.ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_date IS '调度日期';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_start_time IS '调度任务开始时间';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_end_time IS '调度任务结束时间';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_task_status IS '调度任务状态代码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.dispatch_task_status_desc IS '调度任务状态中文（码表翻译）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.fill_info IS '填报状态代码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.fill_info_desc IS '填报状态中文（码表翻译）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.approve_status IS '审核状态代码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.approve_status_desc IS '审核状态中文（码表翻译）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.data_segment IS '数据段标识：current=当前调度，history=历史调度';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.project_category IS '项目类别（固定值：重大项目）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_zdxmddxxkb.etl_time IS 'DWD 加工写入时间';
CREATE INDEX IF NOT EXISTS idx_dwd_xmqsmzq_zdxmdd_source
    ON dwd.dwd_xmqsmzq_zdxmddxxkb (source_project_id);

-- dwd_xmqsmzq_dzxxmddxxkb — 大中型项目调度信息宽表
DROP TABLE IF EXISTS dwd.dwd_xmqsmzq_dzxxmddxxkb;
CREATE TABLE IF NOT EXISTS dwd.dwd_xmqsmzq_dzxxmddxxkb (
    project_id                               VARCHAR(64) NOT NULL,
    dispatch_period_no                       VARCHAR(38) NOT NULL,
    project_name                             VARCHAR(500),
    source_project_id                        VARCHAR(64),
    project_code                             VARCHAR(100),
    image_progress                           TEXT,
    issues_and_suggestions                   TEXT,
    last_period_completed_funds_wan          NUMERIC(20, 4),
    current_period_completed_investment_wan  NUMERIC(20, 4),
    last_period_year_completion_rate         VARCHAR(32),
    current_period_year_completion_rate      VARCHAR(32),
    dispatch_record_id                       VARCHAR(64),
    dispatch_project_id                      VARCHAR(64),
    dispatch_task_issued_id                  VARCHAR(64),
    task_issued_id                           VARCHAR(64),
    dispatch_date                            TIMESTAMP,
    dispatch_start_time                      TIMESTAMP,
    dispatch_end_time                        TIMESTAMP,
    dispatch_task_status                     VARCHAR(20),
    dispatch_task_status_desc                TEXT,
    fill_info                                VARCHAR(20),
    fill_info_desc                           TEXT,
    approve_status                           VARCHAR(20),
    approve_status_desc                      TEXT,
    data_segment                             VARCHAR(16),
    project_category                         VARCHAR(32) NOT NULL DEFAULT '大中型项目',
    etl_time                                 TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id, dispatch_period_no)
);
COMMENT ON TABLE dwd.dwd_xmqsmzq_dzxxmddxxkb IS '大中型项目调度信息宽表；当前+历史合并，每期一条';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.project_id IS '省大中型计划表 ID（COM_MAJOR_PLAN_TASK_PROJECT.ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_period_no IS '调度期次号（源字段 TASK_NUMBER，格式 YYYYMM）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.project_name IS '项目名称';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.source_project_id IS '储备库项目 ID，对接全生命周期/赋码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.project_code IS '项目代码，对接审批/赋码域';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.image_progress IS '形象进度（重大：年度建设内容；大中型：形象进度描述）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.issues_and_suggestions IS '存在问题及建议';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.last_period_completed_funds_wan IS '上一期已完成投资（万元）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.current_period_completed_investment_wan IS '本期已完成投资（万元）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.last_period_year_completion_rate IS '上一期年度投资完成率';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.current_period_year_completion_rate IS '本期年度投资完成率';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_record_id IS '调度记录主键（当前/历史调度表 ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_project_id IS '调度表项目关联键（源 PROJECT_ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_task_issued_id IS '调度任务下发记录 ID';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.task_issued_id IS '调度任务下发表 ID（COM_DISPATCH_TASK_ISSUED.ID）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_date IS '调度日期';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_start_time IS '调度任务开始时间';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_end_time IS '调度任务结束时间';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_task_status IS '调度任务状态代码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.dispatch_task_status_desc IS '调度任务状态中文（码表翻译）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.fill_info IS '填报状态代码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.fill_info_desc IS '填报状态中文（码表翻译）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.approve_status IS '审核状态代码';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.approve_status_desc IS '审核状态中文（码表翻译）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.data_segment IS '数据段标识：current=当前调度，history=历史调度';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.project_category IS '项目类别（固定值：大中型项目）';
COMMENT ON COLUMN dwd.dwd_xmqsmzq_dzxxmddxxkb.etl_time IS 'DWD 加工写入时间';
CREATE INDEX IF NOT EXISTS idx_dwd_xmqsmzq_dzxxmdd_source
    ON dwd.dwd_xmqsmzq_dzxxmddxxkb (source_project_id);

-- 字段中文注释覆盖：ODS+DWD 共 438 列（生成时统计）
