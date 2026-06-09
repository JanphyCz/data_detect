-- =============================================================================
-- 项目全生命周期-招投中标模型 — DWD 物理模型 DDL
-- 生成方式：scripts/generate_dwd_ddl_from_rules.py
-- 类型来源：datasource_fields（DS-20260413-0C11638D）优先；加工规则解析源表.字段；
--           ODS 已建表时回退 pg_catalog；仍无法解析时用列名启发式。
-- 复核报告：output/AI_ASK/config/dwd_ddl_type_audit.md
-- =============================================================================

-- dwd_xmqsmzq_xmbdjbxxb
DROP TABLE IF EXISTS dwd_xmqsmzq_xmbdjbxxb;
CREATE TABLE IF NOT EXISTS dwd_xmqsmzq_xmbdjbxxb (
    biaoduanguid character varying(36),
    projectguid character varying(36),
    fabaoguid character varying(36),
    biaoduanno character varying(500),
    biaoduanname character varying(200),
    project_code character varying(200),
    projectno character varying(50),
    projectname character varying(150),
    fabaono character varying(200),
    fabaoname character varying(100),
    xiaqucode character varying(12),
    statuscode integer,
    processcode integer,
    projectjiaoyitype character varying(5),
    projectjiaoyitype_desc text,
    fabaotype character varying(10),
    fabaotype_desc text,
    zhaobiaofangshi character varying(5),
    zhaobiaofangshi_desc text,
    zishentype character varying(5),
    zhaobiaotype integer,
    zhaobiaotype_desc text,
    dailiguid character varying(36),
    dailiname character varying(80),
    dailiorgnum character varying(18),
    jianshedanwei character varying(250),
    jianshedanweiguid character varying(100),
    jiansheunitorgnum character varying(200),
    kaibiaodate timestamp without time zone,
    bdfirsttype character varying(20),
    bdsecondtype character varying(4),
    bdthirdtype character varying(100),
    touzigusuan numeric(20,4),
    highprice double precision,
    fabaodate timestamp without time zone,
    gongqi integer,
    kcdwzzjgnum character varying(18),
    sjdwzzjgnum character varying(18),
    shejidw character varying(50),
    jiaoyifenlei character varying(50),
    operatedate timestamp without time zone,
    zsfileopendate timestamp without time zone,
    caigouunit character varying(50),
    zhongbiaoprice double precision,
    zbfilelqfromdate timestamp without time zone,
    zishenstatus integer,
    bzjmoney double precision,
    unifieddealcode character varying(360),
    bzstatus character varying(50),
    investprojectcode character varying(200),
    xiaquname character varying(50),
    jianshedidian character varying(500),
    isimportanceproject character varying(50),
    yongdino character varying(100),
    kaigongdate timestamp without time zone,
    jungongdate timestamp without time zone,
    auditstatus character varying(50),
    jianzhumianji numeric(18,2),
    guominjingjifenlei character varying(200),
    guominjingjifenleiname character varying(200),
    jianshedidian11 character varying(50),
    projecttype character varying(100),
    projectfenlei character varying(50),
    sbr_unitname character varying(500),
    sbr_date timestamp without time zone,
    zijinlaiyuan_swy double precision,
    zijinlaiyuan_grwy double precision,
    zijinlaiyuan_gjwy double precision,
    zijinlaiyuan_dfwy double precision,
    zijinlaiyuan character varying(50),
    zongtouzi numeric(18,6),
    hezhuntype character varying(50),
    isimportant character varying(50),
    biaoduan_rowguid character varying(50),
    project_rowguid character varying(50),
    etl_time timestamp without time zone
);
COMMENT ON TABLE dwd_xmqsmzq_xmbdjbxxb IS '项目标段基本信息宽表';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.biaoduanguid IS '标段标识';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projectguid IS '项目标识';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.fabaoguid IS '发包方标识';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.biaoduanno IS '标段编号';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.biaoduanname IS '标段名称';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.project_code IS '项目代码（跨模型关联键，cg_projectinfo.investprojectcode）';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projectno IS '项目编号';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projectname IS '项目名称';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.fabaono IS '发包方编号';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.fabaoname IS '发包方名称';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.xiaqucode IS '辖区代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.statuscode IS '状态代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.processcode IS '流程代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projectjiaoyitype IS '项目交易类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projectjiaoyitype_desc IS '项目交易类型中文';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.fabaotype IS '发包类型（cg_chubufabao）';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.fabaotype_desc IS '发包类型中文（随 projectjiaoyitype 变化）';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zhaobiaofangshi IS '招标方式';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zhaobiaofangshi_desc IS '招标方式中文';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zishentype IS '资审类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zhaobiaotype IS '招标类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zhaobiaotype_desc IS '招标类型中文';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.dailiguid IS '代理标识';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.dailiname IS '代理名称';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.dailiorgnum IS '代理组织机构代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jianshedanwei IS '建设单位';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jianshedanweiguid IS '建设单位标识';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jiansheunitorgnum IS '建设单位组织机构代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.kaibiaodate IS '开标日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.bdfirsttype IS '标段一级类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.bdsecondtype IS '标段二级类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.bdthirdtype IS '标段三级类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.touzigusuan IS '投资估算-万元';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.highprice IS '最高限价';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.fabaodate IS '发包日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.gongqi IS '工期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.kcdwzzjgnum IS '勘察单位组织机构代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.sjdwzzjgnum IS '设计单位组织机构代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.shejidw IS '设计单位';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jiaoyifenlei IS '交易分类';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.operatedate IS '操作日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zsfileopendate IS '招标文件开放日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.caigouunit IS '采购单位';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zhongbiaoprice IS '中标价格';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zbfilelqfromdate IS '中标文件领取开始日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zishenstatus IS '资审状态';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.bzjmoney IS '保证金金额';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.unifieddealcode IS '统一交易代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.bzstatus IS '保证金缴纳状态';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.investprojectcode IS '投资项目统一代码';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.xiaquname IS '项目所在行政区域';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jianshedidian IS '项目所在分支机构';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.isimportanceproject IS '是否重点项目';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.yongdino IS '核准/备案部门';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.kaigongdate IS '计划开工日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jungongdate IS '计划竣工日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.auditstatus IS '审核状态';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jianzhumianji IS '建筑面积';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.guominjingjifenlei IS '国民经济分类';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.guominjingjifenleiname IS '国民经济名称';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.jianshedidian11 IS '建设地点';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projecttype IS '项目类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.projectfenlei IS '项目分类';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.sbr_unitname IS '申报名称';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.sbr_date IS '申报日期';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zijinlaiyuan_swy IS '资金来源省万元';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zijinlaiyuan_grwy IS '资金来源个人万元';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zijinlaiyuan_gjwy IS '资金来源（国家万元）';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zijinlaiyuan_dfwy IS '资金来源地方万元';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zijinlaiyuan IS '资金来源';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.zongtouzi IS '总投资';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.hezhuntype IS '核准类型';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.isimportant IS '是否重大项目';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.biaoduan_rowguid IS 'biaoduan行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.project_rowguid IS 'project行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_xmbdjbxxb.etl_time IS '更新时间';
-- 建议主键/唯一键：(biaoduanguid)

-- dwd_xmqsmzq_zbggwjxxkb
DROP TABLE IF EXISTS dwd_xmqsmzq_zbggwjxxkb;
CREATE TABLE IF NOT EXISTS dwd_xmqsmzq_zbggwjxxkb (
    biaoduanguid character varying(36),
    biaoduan_name character varying(200),
    biaoduan_no character varying(500),
    project_code character varying(200),
    projectguid character varying(36),
    fabaoguid character varying(36),
    fabaotype character varying(10),
    fabaotype_desc text,
    bid_status_code integer,
    zhongbiao_danwei_guid character varying(500),
    zhongbiao_danwei_name character varying(500),
    zhaobiaofangshi character varying(5),
    zhaobiaotype integer,
    gonggaoguid character varying(50),
    gonggao_no text,
    gonggao_type text,
    gonggao_status_code text,
    gonggao_title character varying(500),
    project_name text,
    project_no text,
    deposit_amount numeric(18,0),
    gonggao_property character varying(500),
    gonggao_plan_start_date timestamp without time zone,
    gonggao_plan_end_date timestamp without time zone,
    gonggao_real_start_date timestamp without time zone,
    gonggao_real_end_date timestamp without time zone,
    kaibiao_date timestamp without time zone,
    zb_file_price text,
    enterprise_qual_requirement character varying(800),
    pm_qual_requirement character varying(800),
    is_allow_union character varying(50),
    owner_contact_name text,
    owner_contact_tel text,
    project_address character varying(500),
    beianguid character varying(50),
    zb_file_no character varying(50),
    zb_file_title character varying(50),
    zb_file_publish_date timestamp without time zone,
    deposit_amount_from_file numeric(18,2),
    deposit_end_date timestamp without time zone,
    zb_file_end_date timestamp without time zone,
    bid_validity_period numeric(18,0),
    bid_submit_method text,
    is_use_web_bid character varying(50),
    zb_file_address character varying(500),
    chengqing_count bigint,
    last_chengqing_date timestamp without time zone,
    biaoduan_rowguid character varying(50),
    etl_time timestamp without time zone
);
COMMENT ON TABLE dwd_xmqsmzq_zbggwjxxkb IS '招标公告文件宽表';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.biaoduanguid IS '标段GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.biaoduan_name IS '标段名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.biaoduan_no IS '标段编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.project_code IS '项目代码（跨模型关联键，cg_projectinfo.investprojectcode）';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.projectguid IS '项目GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.fabaoguid IS '发包方案GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.fabaotype IS '发包类型（cg_chubufabao）';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.fabaotype_desc IS '发包类型中文（随 projectjiaoyitype 变化）';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.bid_status_code IS '标段状态码';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zhongbiao_danwei_guid IS '中标单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zhongbiao_danwei_name IS '中标单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zhaobiaofangshi IS '招标方式';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zhaobiaotype IS '招标类型';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggaoguid IS '公告GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_no IS '公告编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_type IS '公告类型';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_status_code IS '公告状态';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_title IS '公告标题';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.project_name IS '项目名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.project_no IS '项目编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.deposit_amount IS '保证金金额';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_property IS '公告性质代码';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_plan_start_date IS '公告计划开始';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_plan_end_date IS '公告计划结束';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_real_start_date IS '公告实际开始';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.gonggao_real_end_date IS '公告实际结束';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.kaibiao_date IS '开标日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zb_file_price IS '招标文件售价';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.enterprise_qual_requirement IS '企业资质要求';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.pm_qual_requirement IS '项目经理资质要求';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.is_allow_union IS '是否允许联合体';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.owner_contact_name IS '甲方联系人';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.owner_contact_tel IS '甲方联系人电话';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.project_address IS '项目地址';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.beianguid IS '招标文件备案GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zb_file_no IS '招标文件编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zb_file_title IS '招标文件标题';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zb_file_publish_date IS '招标文件发布时间';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.deposit_amount_from_file IS '保证金金额（文件）';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.deposit_end_date IS '保证金截止日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zb_file_end_date IS '招标文件截止时间';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.bid_validity_period IS '投标有效期';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.bid_submit_method IS '投标文件递交方式';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.is_use_web_bid IS '是否网上投标';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.zb_file_address IS '招标文件获取地址';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.chengqing_count IS '澄清次数';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.last_chengqing_date IS '最近澄清日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.biaoduan_rowguid IS 'biaoduan行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbggwjxxkb.etl_time IS 'ETL加载时间';
-- 建议主键/唯一键：(biaoduanguid)


-- dwd_xmqsmzq_kpbjgxxkb
DROP TABLE IF EXISTS dwd_xmqsmzq_kpbjgxxkb;
CREATE TABLE IF NOT EXISTS dwd_xmqsmzq_kpbjgxxkb (
    biaoduanguid character varying(50),
    biaoduan_no character varying(500),
    biaoduan_name character varying(200),
    projectguid character varying(36),
    project_code character varying(200),
    project_name character varying(150),
    project_no character varying(50),
    fabaoguid character varying(36),
    fabaotype character varying(10),
    fabaotype_desc text,
    audit_status_code integer,
    current_step_name integer,
    pingbiao_type character varying(50),
    pingbiao_address character varying(500),
    pingbiao_content text,
    first_rank_danwei_guid character varying(200),
    first_rank_danwei_name character varying(500),
    second_rank_danwei_guid character varying(200),
    second_rank_danwei_name character varying(500),
    third_rank_danwei_guid character varying(200),
    third_rank_danwei_name character varying(500),
    kaibiao_date timestamp without time zone,
    pingbiao_date timestamp without time zone,
    pingwei_beian_count bigint,
    kaipingbiao_rowguid character varying(50),
    etl_time timestamp without time zone
);
COMMENT ON TABLE dwd_xmqsmzq_kpbjgxxkb IS '开评标结果宽表';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.biaoduanguid IS '标段GUID';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.biaoduan_no IS '标段编号';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.biaoduan_name IS '标段名称';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.projectguid IS '项目GUID（标段表完整率100%，开评标结果表为0%）';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.project_code IS '项目代码（跨模型关联键，cg_projectinfo.investprojectcode）';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.project_name IS '项目名称';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.project_no IS '项目编号';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.fabaoguid IS '发包方案GUID';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.fabaotype IS '发包类型（cg_chubufabao）';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.fabaotype_desc IS '发包类型中文（随 projectjiaoyitype 变化）';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.audit_status_code IS '标段状态码（完整率100%，替代开评标结果auditstatus）';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.current_step_name IS '流程代码（完整率95%，替代开评标结果currentstepname）';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.pingbiao_type IS '评标方式';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.pingbiao_address IS '评标地点';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.pingbiao_content IS '评标内容摘要';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.first_rank_danwei_guid IS '第一中标候选人单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.first_rank_danwei_name IS '第一中标候选人单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.second_rank_danwei_guid IS '第二中标候选人单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.second_rank_danwei_name IS '第二中标候选人单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.third_rank_danwei_guid IS '第三中标候选人单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.third_rank_danwei_name IS '第三中标候选人单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.kaibiao_date IS '开标日期';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.pingbiao_date IS '评标日期';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.pingwei_beian_count IS '评委备案数';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.kaipingbiao_rowguid IS 'kaipingbiao行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_kpbjgxxkb.etl_time IS 'ETL加载时间';
-- 建议主键/唯一键：(biaoduanguid)

-- dwd_xmqsmzq_zbgsmxkb
DROP TABLE IF EXISTS dwd_xmqsmzq_zbgsmxkb;
CREATE TABLE IF NOT EXISTS dwd_xmqsmzq_zbgsmxkb (
    biaoduanguid character varying(50),
    biaoduan_no character varying(500),
    biaoduan_name character varying(200),
    projectguid character varying(36),
    project_code character varying(200),
    project_no character varying(50),
    project_name character varying(150),
    fabaoguid character varying(36),
    fabaotype character varying(10),
    fabaotype_desc text,
    iszhongbiao character varying(255),
    danweiguid character varying(100),
    danwei_name text,
    zhongbiao_money numeric(18,2),
    zhongbiao_price numeric(18,2),
    zhongbiao_price_unit character varying(50),
    bid_starting_price double precision,
    bid_starting_price_unit character varying(50),
    gongqi numeric(38,0),
    quality_requirement character varying(50),
    contact_tel character varying(50),
    project_manager_name character varying(50),
    project_manager_cert_no character varying(200),
    danwei_qual_name text,
    danwei_qual_no text,
    danwei_org_code character varying(50),
    gonggaoguid character varying(100),
    zhongbiao_gonggao_title character varying(500),
    zhongbiao_gonggao_title_ex character varying(500),
    gonggao_publish_date timestamp without time zone,
    gonggao_status character varying(50),
    complaint_count integer,
    objection_count integer,
    is_changed character varying(2),
    pub_from_time timestamp without time zone,
    pub_to_time timestamp without time zone,
    zhongbiao_detail_rowguid character varying(50),
    etl_time timestamp without time zone
);
COMMENT ON TABLE dwd_xmqsmzq_zbgsmxkb IS '中标公示明细宽表';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.biaoduanguid IS '标段GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.biaoduan_no IS '标段编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.biaoduan_name IS '标段名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.projectguid IS '项目GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.project_code IS '项目代码（跨模型关联键，cg_projectinfo.investprojectcode）';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.project_no IS '项目编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.project_name IS '项目名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.fabaoguid IS '发包方案GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.fabaotype IS '发包类型（cg_chubufabao）';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.fabaotype_desc IS '发包类型中文（随 projectjiaoyitype 变化）';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.iszhongbiao IS '是否中标';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.danweiguid IS '中标单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.danwei_name IS '中标单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.zhongbiao_money IS '中标金额';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.zhongbiao_price IS '中标报价';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.zhongbiao_price_unit IS '中标报价单位';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.bid_starting_price IS '起始价';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.bid_starting_price_unit IS '起始价单位';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.gongqi IS '工期';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.quality_requirement IS '质量要求';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.contact_tel IS '联系电话';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.project_manager_name IS '项目经理姓名';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.project_manager_cert_no IS '项目经理证书号';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.danwei_qual_name IS '单位资质名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.danwei_qual_no IS '单位资质证书号';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.danwei_org_code IS '中标单位组织机构代码';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.gonggaoguid IS '公示公告GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.zhongbiao_gonggao_title IS '中标公示标题';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.zhongbiao_gonggao_title_ex IS '中标公示扩展标题';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.gonggao_publish_date IS '公告发布日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.gonggao_status IS '公告状态';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.complaint_count IS '投诉数';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.objection_count IS '异议数';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.is_changed IS '是否变更';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.pub_from_time IS '公示开始时间';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.pub_to_time IS '公示结束时间';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.zhongbiao_detail_rowguid IS 'zhongbiao_detail行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbgsmxkb.etl_time IS 'ETL加载时间';
-- 建议主键/唯一键：(biaoduanguid)

-- dwd_xmqsmzq_zbtzsjgkb
DROP TABLE IF EXISTS dwd_xmqsmzq_zbtzsjgkb;
CREATE TABLE IF NOT EXISTS dwd_xmqsmzq_zbtzsjgkb (
    biaoduanguid character varying(50),
    biaoduan_no character varying(500),
    biaoduan_name character varying(200),
    danweiguid character varying(100),
    danwei_name character varying(300),
    notice_no character varying(50),
    notice_project_name character varying(50),
    zhongbiao_price numeric(18,2),
    gongqi character varying(50),
    quality_requirement character varying(50),
    contract_sign_days timestamp without time zone,
    notice_send_date timestamp without time zone,
    contract_address character varying(500),
    send_danwei_guid character varying(100),
    send_danwei_name character varying(200),
    jieguo_guid character varying(50),
    projectguid text,
    project_code character varying(200),
    project_name text,
    project_no text,
    fabaoguid character varying(36),
    fabaotype character varying(10),
    fabaotype_desc text,
    kaibiao_date timestamp without time zone,
    zhongbiao_danwei_guid character varying(50),
    zhongbiao_danwei_name character varying(50),
    zhongbiao_money numeric(18,2),
    deal_price numeric(18,4),
    winbid_date timestamp without time zone,
    zhaobiao_method_code character varying(50),
    detail_zhongbiao_money numeric(18,2),
    detail_quality_requirement character varying(50),
    detail_project_manager_name character varying(100),
    detail_project_manager_cert_no character varying(50),
    detail_danwei_qual_name character varying(50),
    detail_danwei_org_code character varying(50),
    tzs_operate_date timestamp without time zone,
    zhongbiaotzs_rowguid character varying(50),
    tzs_detail_rowguid character varying(50),
    etl_time timestamp without time zone
);
COMMENT ON TABLE dwd_xmqsmzq_zbtzsjgkb IS '中标通知书结果宽表';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.biaoduanguid IS '标段GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.biaoduan_no IS '标段编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.biaoduan_name IS '标段名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.danweiguid IS '中标单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.danwei_name IS '中标单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.notice_no IS '中标通知书编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.notice_project_name IS '通知书项目名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.zhongbiao_price IS '中标价格';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.gongqi IS '工期';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.quality_requirement IS '质量要求';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.contract_sign_days IS '合同签订天数';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.notice_send_date IS '发书日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.contract_address IS '约定地点';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.send_danwei_guid IS '发送单位GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.send_danwei_name IS '发送单位名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.jieguo_guid IS '中标结果GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.projectguid IS '项目GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.project_code IS '项目代码（跨模型关联键，cg_projectinfo.investprojectcode）';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.project_name IS '项目名称';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.project_no IS '项目编号';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.fabaoguid IS '发包方案GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.fabaotype IS '发包类型（cg_chubufabao）';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.fabaotype_desc IS '发包类型中文（随 projectjiaoyitype 变化）';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.kaibiao_date IS '开标日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.zhongbiao_danwei_guid IS '中标单位GUID（结果表）';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.zhongbiao_danwei_name IS '中标单位名称（结果表）';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.zhongbiao_money IS '中标金额';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.deal_price IS '成交价';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.winbid_date IS '中标日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.zhaobiao_method_code IS '招标方式代码';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.detail_zhongbiao_money IS '通知书明细中标金额';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.detail_quality_requirement IS '明细质量要求';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.detail_project_manager_name IS '明细项目经理';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.detail_project_manager_cert_no IS '明细项目经理证书号';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.detail_danwei_qual_name IS '明细单位资质';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.detail_danwei_org_code IS '明细组织机构代码';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.tzs_operate_date IS '通知书操作日期';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.zhongbiaotzs_rowguid IS 'zhongbiaotzs行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.tzs_detail_rowguid IS 'tzs_detail行GUID';
COMMENT ON COLUMN dwd_xmqsmzq_zbtzsjgkb.etl_time IS 'ETL加载时间';
-- 建议主键/唯一键：(biaoduanguid, danweiguid)

