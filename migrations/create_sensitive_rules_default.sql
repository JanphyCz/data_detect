-- 创建默认敏感规则表
-- 执行时间: 2026-03-24

-- 创建 sensitive_rules_default 表
CREATE TABLE IF NOT EXISTS sensitive_rules_default (
    rule_code VARCHAR(50) PRIMARY KEY,
    rule_name VARCHAR(100) NOT NULL,
    rule_level VARCHAR(20) NOT NULL,
    level_name VARCHAR(50),
    detection_pattern TEXT,
    data_types TEXT,
    length_range VARCHAR(50),
    cn_keywords TEXT,
    en_keywords TEXT,
    description TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 插入默认敏感规则数据（原有6个 + 新增9个 = 共15个）
INSERT INTO sensitive_rules_default (rule_code,rule_name,rule_level,level_name,detection_pattern,data_types,length_range,cn_keywords,en_keywords,description,is_active,create_time,validation_config) VALUES
	 ('PHONE','手机号','HIGH','核心敏感','^1[3-9]\d{9}$','["varchar", "char", "string", "text"]','[11, 11]','{"exact": ["手机号", "手机号码", "联系电话", "联系方式"], "fuzzy": ["phone", "mobile", "tel"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["phone", "mobile", "mobile_phone"], "fuzzy": ["tel", "contact"], "exclude": ["remark", "desc", "content", "note"]}','手机号码识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('ID_CARD','身份证号','HIGH','核心敏感','^[1-9]\d{5}(18|19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]$','["varchar", "char", "string"]','[18, 18]','{"exact": ["身份证号", "身份证", "证件号码", "证件号"], "fuzzy": ["idcard", "id_card", "身份证"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["id_card", "idcard", "id_number"], "fuzzy": ["id", "card", "identity"], "exclude": ["remark", "desc", "content", "note"]}','身份证号码识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('EMAIL','邮箱','MEDIUM','重要敏感','^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$','["varchar", "char", "string", "text"]','[5, 100]','{"exact": ["邮箱", "电子邮件", "email", "邮件地址"], "fuzzy": ["mail", "email"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["email", "mail", "email_address"], "fuzzy": ["mail"], "exclude": ["remark", "desc", "content", "note"]}','邮箱地址识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('IPV4','IP地址','LOW','一般敏感','^((25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(25[0-5]|2[0-4]\d|[01]?\d\d?)$','["varchar", "char", "string"]','[7, 15]','{"exact": ["IP地址", "IP", "IPV4"], "fuzzy": ["ip", "address"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["ip_address", "ipv4_address", "ipaddr"], "fuzzy": ["ip", "address"], "exclude": ["remark", "desc", "content", "note"]}','IPv4地址识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('USCC','企业统一社会信用代码','HIGH','核心敏感','^[1-9A-HJ-NPQRTUWXY]\d{6}[1-9A-HJ-NPQRTUWXY0-9]{10}$','["varchar", "char", "string"]','[18, 18]','{"exact": ["统一社会信用代码", "社会信用代码", "营业执照号"], "fuzzy": ["信用代码", "统一代码", "uscc"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["uscc", "unified_social_credit_code"], "fuzzy": ["credit_code", "business_license"], "exclude": ["remark", "desc", "content", "note"]}','企业统一社会信用代码识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('ADMIN_DIVISION','行政区划代码','LOW','一般敏感','^\d{6}$','["varchar", "char", "string", "integer"]','[6, 6]','{"exact": ["行政区划代码", "行政区划", "区域代码"], "fuzzy": ["省市代码", "地区代码"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["admin_division", "region_code", "area_code"], "fuzzy": ["division", "district"], "exclude": ["remark", "desc", "content", "note"]}','行政区划代码识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('DATE_STRING','文本日期','LOW','一般敏感','^(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])$','["varchar", "char", "string", "integer"]','[8, 8]','{"exact": ["日期", "出生日期", "开业日期"], "fuzzy": ["riqi", "birthday", "date"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["date", "birth_date", "create_date"], "fuzzy": ["dt", "rq"], "exclude": ["remark", "desc", "content", "note"]}','YYYYMMDD格式文本日期识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('LANDLINE','固定电话','MEDIUM','重要敏感','^0\d{2,3}[-]?\d{7,8}$','["varchar", "char", "string"]','[10, 13]','{"exact": ["固定电话", "座机电话", "公司电话", "办公电话"], "fuzzy": ["电话", "传真", "telephone"], "exclude": ["备注", "说明", "描述", "手机", "移动电话"]}','{"exact": ["landline", "telephone", "office_phone"], "fuzzy": ["phone", "tel", "fax"], "exclude": ["remark", "desc", "content", "note", "mobile"]}','固定电话（座机）识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('URL','URL网址链接','LOW','一般敏感','^https?://[\w\-]+(\.[\w\-]+)+[/\\w\-._~:?#\[\]@!$&''()*+,;=%]*$','["varchar", "char", "string", "text"]','[10, 500]','{"exact": ["网址", "URL", "链接", "网站地址"], "fuzzy": ["网址", "web", "http"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["url", "website", "link", "http"], "fuzzy": ["web", "site", "http"], "exclude": ["remark", "desc", "content", "note"]}','URL网址链接识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('WEIGHT','重量数据','LOW','一般敏感','^\d+\.?\d*\s*(g|kg|t|ton|克|千克|吨|G|KG|T|TON|KG)$','["varchar", "char", "string", "numeric", "decimal", "float", "double"]','[1, 15]','{"exact": ["重量", "体重", "净重", "毛重"], "fuzzy": ["weight", "kg", "g", "吨"], "exclude": ["备注", "说明", "描述"]}','{"exact": ["weight", "mass"], "fuzzy": ["kg", "g", "ton", "gram"], "exclude": ["remark", "desc", "content", "note"]}','重量数据识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('MONEY','货币金额','MEDIUM','重要敏感','^[￥￡€¥]\d+?˙\d∗','["varchar", "char", "string", "numeric", "decimal", "float", "double"]','[1, 20]','{"exact": ["\u91d1\u989d", "\u8d27\u6b3e", "\u7968\u4ef7", "\u5de5\u8d44", "\u85aa\u91d1"], "exclude": ["\u5907\u6ce8", "\u8bf4\u660e", "\u63cf\u8ff0"], "fuzzy": ["price", "cost", "salary", "money", "yuan"]}','{"exact": ["amount", "price", "cost", "salary", "money"], "exclude": ["remark", "desc", "content", "note"], "fuzzy": ["fee", "charge", "payment"]}','货币金额识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('ADDRESS','地址信息','MEDIUM','重要敏感','^(?!.*公司$).*(省|市|区|县|街道|路|镇|乡).*$','["varchar", "char", "string", "text"]','[3, 2000]','{"exact": ["\u5730\u5740", "\u4f4f\u6240", "\u529e\u516c\u5730\u5740", "\u5bb6\u5ead\u5730\u5740"], "exclude": ["\u5907\u6ce8", "\u8bf4\u660e", "\u63cf\u8ff0", "\u5907\u6ce8\u5730\u5740"], "fuzzy": ["\u7701", "\u5e02", "\u533a", "\u53bf", "\u8def", "\u8857", "\u5f04", "\u53f7"]}','{"exact": ["address", "location", "province", "city"], "exclude": ["remark", "desc", "content", "note"], "fuzzy": ["addr", "street", "road"]}','地址信息识别规则',true,'2026-03-24 10:03:30.499433',NULL),
	 ('PERCENTAGE','百分比','LOW','一般敏感','^(0(\.\d+)?|1(\.0+)?|([1-9]\d{0,2}|1000)(\.\d+)?)%$','["varchar", "char", "string", "numeric", "decimal", "float", "double"]','[1, 10]','{"exact": ["\u767e\u5206\u6bd4", "\u6bd4\u4f8b", "\u5360\u6bd4", "\u6bd4\u7387"], "exclude": ["\u5907\u6ce8", "\u8bf4\u660e", "\u63cf\u8ff0"], "fuzzy": ["percent", "rate", "ratio"]}','{"exact": ["percentage", "percent", "rate", "ratio"], "exclude": ["remark", "desc", "content", "note"], "fuzzy": ["pct", "proportion"]}','百分比识别规则',true,'2026-03-24 10:03:30.499433',NULL) 
ON CONFLICT (rule_code) DO NOTHING;

-- 添加注释
COMMENT ON TABLE sensitive_rules_default IS '默认敏感识别规则表';
COMMENT ON COLUMN sensitive_rules_default.rule_code IS '规则代码';
COMMENT ON COLUMN sensitive_rules_default.rule_name IS '规则名称';
COMMENT ON COLUMN sensitive_rules_default.rule_level IS '敏感等级(HIGH/MEDIUM/LOW)';
COMMENT ON COLUMN sensitive_rules_default.level_name IS '等级名称';
COMMENT ON COLUMN sensitive_rules_default.detection_pattern IS '检测正则表达式';
COMMENT ON COLUMN sensitive_rules_default.data_types IS '适用数据类型(JSON数组)';
COMMENT ON COLUMN sensitive_rules_default.length_range IS '长度范围(JSON数组)';
COMMENT ON COLUMN sensitive_rules_default.cn_keywords IS '中文关键词(JSON对象)';
COMMENT ON COLUMN sensitive_rules_default.en_keywords IS '英文关键词(JSON对象)';
COMMENT ON COLUMN sensitive_rules_default.description IS '规则描述';
COMMENT ON COLUMN sensitive_rules_default.is_active IS '是否启用';
COMMENT ON COLUMN sensitive_rules_default.create_time IS '创建时间';
