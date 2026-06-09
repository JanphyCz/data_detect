-- Seed default sensitive rules data.
-- Table sensitive_rules_default must already exist.

INSERT INTO sensitive_rules_default (
    rule_code,
    rule_name,
    rule_level,
    level_name,
    detection_pattern,
    data_types,
    length_range,
    cn_keywords,
    en_keywords,
    description,
    is_active
) VALUES
-- Original 6 default rules
('PHONE', '手机号', 'HIGH', '核心敏感', '^1[3-9]\\d{9}$', '["varchar", "char", "string", "text"]', '[11, 11]', '{"exact": ["手机号", "手机号码", "联系电话", "联系方式"], "fuzzy": ["phone", "mobile", "tel"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["phone", "mobile", "mobile_phone"], "fuzzy": ["tel", "contact"], "exclude": ["remark", "desc", "content", "note"]}', '手机号码识别规则', TRUE),
('ID_CARD', '身份证号', 'HIGH', '核心敏感', '^[1-9]\\d{5}(18|19|20)\\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\\d|3[01])\\d{3}[\\dXx]$', '["varchar", "char", "string"]', '[18, 18]', '{"exact": ["身份证号", "身份证", "证件号码", "证件号"], "fuzzy": ["idcard", "id_card", "身份证"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["id_card", "idcard", "id_number"], "fuzzy": ["id", "card", "identity"], "exclude": ["remark", "desc", "content", "note"]}', '身份证号码识别规则', TRUE),
('BANK_CARD', '银行卡号', 'HIGH', '核心敏感', '^\\d{16,19}$', '["varchar", "char", "string"]', '[16, 19]', '{"exact": ["银行卡号", "银行卡", "卡号", "账号"], "fuzzy": ["bank", "card", "account"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["bank_card", "bankcard", "card_number"], "fuzzy": ["bank", "card", "account"], "exclude": ["remark", "desc", "content", "note"]}', '银行卡号识别规则', TRUE),
('EMAIL', '邮箱', 'MEDIUM', '重要敏感', '^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$', '["varchar", "char", "string", "text"]', '[5, 100]', '{"exact": ["邮箱", "电子邮件", "email", "邮件地址"], "fuzzy": ["mail", "email"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["email", "mail", "email_address"], "fuzzy": ["mail"], "exclude": ["remark", "desc", "content", "note"]}', '邮箱地址识别规则', TRUE),
('IPV4', 'IP地址', 'LOW', '一般敏感', '^((25[0-5]|2[0-4]\\d|[01]?\\d\\d?)\\.){3}(25[0-5]|2[0-4]\\d|[01]?\\d\\d?)$', '["varchar", "char", "string"]', '[7, 15]', '{"exact": ["IP地址", "IP", "IPV4"], "fuzzy": ["ip", "address"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["ip_address", "ipv4_address", "ipaddr"], "fuzzy": ["ip", "address"], "exclude": ["remark", "desc", "content", "note"]}', 'IPv4地址识别规则', TRUE),

-- Additional 9 default rules
('USCC', '企业统一社会信用代码', 'HIGH', '核心敏感', '^[1-9A-HJ-NPQRTUWXY]\\d{6}[1-9A-HJ-NPQRTUWXY0-9]{10}$', '["varchar", "char", "string"]', '[18, 18]', '{"exact": ["统一社会信用代码", "社会信用代码", "营业执照号"], "fuzzy": ["信用代码", "统一代码", "uscc"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["uscc", "unified_social_credit_code"], "fuzzy": ["credit_code", "business_license"], "exclude": ["remark", "desc", "content", "note"]}', '企业统一社会信用代码识别规则', TRUE),
('ADMIN_DIVISION', '行政区划代码', 'LOW', '一般敏感', '^\\d{6}$', '["varchar", "char", "string", "integer"]', '[6, 6]', '{"exact": ["行政区划代码", "行政区划", "区域代码"], "fuzzy": ["省市代码", "地区代码"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["admin_division", "region_code", "area_code"], "fuzzy": ["division", "district"], "exclude": ["remark", "desc", "content", "note"]}', '行政区划代码识别规则', TRUE),
('DATE_STRING', '文本日期', 'LOW', '一般敏感', '^(19|20)\\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\\d|3[01])$', '["varchar", "char", "string", "integer"]', '[8, 8]', '{"exact": ["日期", "出生日期", "开业日期"], "fuzzy": ["riqi", "birthday", "date"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["date", "birth_date", "create_date"], "fuzzy": ["dt", "rq"], "exclude": ["remark", "desc", "content", "note"]}', 'YYYYMMDD格式文本日期识别规则', TRUE),
('LANDLINE', '固定电话', 'MEDIUM', '重要敏感', '^0\\d{2,3}[-]?\\d{7,8}$', '["varchar", "char", "string"]', '[10, 13]', '{"exact": ["固定电话", "座机电话", "公司电话", "办公电话"], "fuzzy": ["电话", "传真", "telephone"], "exclude": ["备注", "说明", "描述", "手机", "移动电话"]}', '{"exact": ["landline", "telephone", "office_phone"], "fuzzy": ["phone", "tel", "fax"], "exclude": ["remark", "desc", "content", "note", "mobile"]}', '固定电话（座机）识别规则', TRUE),
('URL', 'URL网址链接', 'LOW', '一般敏感', '^https?://[\\w\\-]+(\\.[\\w\\-]+)+[/\\\\w\\-._~:?#\\[\\]@!$&''()*+,;=%]*$', '["varchar", "char", "string", "text"]', '[10, 500]', '{"exact": ["网址", "URL", "链接", "网站地址"], "fuzzy": ["网址", "web", "http"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["url", "website", "link", "http"], "fuzzy": ["web", "site", "http"], "exclude": ["remark", "desc", "content", "note"]}', 'URL网址链接识别规则', TRUE),
('ADDRESS', '地址信息', 'MEDIUM', '重要敏感', '.+', '["varchar", "char", "string", "text"]', '[5, 200]', '{"exact": ["地址", "住所", "办公地址", "家庭地址"], "fuzzy": ["省", "市", "区", "县", "路", "街", "弄", "号"], "exclude": ["备注", "说明", "描述", "备注地址"]}', '{"exact": ["address", "location", "province", "city"], "fuzzy": ["addr", "street", "road"], "exclude": ["remark", "desc", "content", "note"]}', '地址信息识别规则', TRUE),
('PERCENTAGE', '百分比', 'LOW', '一般敏感', '^(\\d+\\.?\\d*%?)$', '["varchar", "char", "string", "numeric", "decimal", "float", "double"]', '[1, 10]', '{"exact": ["百分比", "比例", "占比", "比率"], "fuzzy": ["percent", "rate", "ratio"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["percentage", "percent", "rate", "ratio"], "fuzzy": ["pct", "proportion"], "exclude": ["remark", "desc", "content", "note"]}', '百分比识别规则', TRUE),
('MONEY', '货币金额', 'MEDIUM', '重要敏感', '^[￥$￡€¥]?\\d+\\.?\\d*$', '["varchar", "char", "string", "numeric", "decimal", "float", "double"]', '[1, 20]', '{"exact": ["金额", "货款", "票价", "工资", "薪金"], "fuzzy": ["price", "cost", "salary", "money", "yuan"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["amount", "price", "cost", "salary", "money"], "fuzzy": ["fee", "charge", "payment"], "exclude": ["remark", "desc", "content", "note"]}', '货币金额识别规则', TRUE),
('WEIGHT', '重量数据', 'LOW', '一般敏感', '^\\d+\\.?\\d*\\s*(g|kg|t|ton|克|千克|吨|G|KG|T|TON|KG)$', '["varchar", "char", "string", "numeric", "decimal", "float", "double"]', '[1, 15]', '{"exact": ["重量", "体重", "净重", "毛重"], "fuzzy": ["weight", "kg", "g", "吨"], "exclude": ["备注", "说明", "描述"]}', '{"exact": ["weight", "mass"], "fuzzy": ["kg", "g", "ton", "gram"], "exclude": ["remark", "desc", "content", "note"]}', '重量数据识别规则', TRUE)
ON CONFLICT (rule_code) DO NOTHING;
