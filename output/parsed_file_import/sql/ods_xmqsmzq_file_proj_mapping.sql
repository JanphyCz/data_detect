/*
   =============================================================================
   ODS 贴源表：项目全生命周期 · 非结构化文件与项目映射
   表名: ods.ods_xmqsmzq_file_proj_mapping
   数据来源: lifecycle_source_file_url_export.sql（13 类 UNION ALL 汇总查询）
   源表: REGION_APPROVE_DOC_ATT_INFO / REGION_APPROVE_DOC_INFO / REGION_APPROVE_ITEM_INFO
   颗粒度: 附件 × 模板类型（同一附件匹配多类关键词时可能多行）
   =============================================================================
 */

CREATE SCHEMA IF NOT EXISTS ods;

DROP TABLE IF EXISTS ods.ods_xmqsmzq_file_proj_mapping;

CREATE TABLE IF NOT EXISTS ods.ods_xmqsmzq_file_proj_mapping (
    file_category             VARCHAR(64)   NOT NULL,
    template_code             VARCHAR(64)   NOT NULL,
    project_code              VARCHAR(100),
    item_code                 VARCHAR(100),
    item_name                 VARCHAR(500),
    file_path                 TEXT,
    attachment_name           VARCHAR(1000),
    file_type                 VARCHAR(10),
    approval_attachment_id    VARCHAR(64)   NOT NULL,
    approval_title            VARCHAR(2000),
    approval_number           VARCHAR(500),
    exchange_time             TIMESTAMP,
    etl_time                  TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (approval_attachment_id, template_code)
);

COMMENT ON TABLE ods.ods_xmqsmzq_file_proj_mapping IS
    '项目全生命周期非结构化文件与项目映射贴源表；由审批附件表按 ATTACHMENT_NAME 规则归类 13 类生命周期模板';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.file_category IS
    '文件分类中文名（含序号前缀），如 01_项目备案通知书、02_可行性研究报告';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.template_code IS
    '模板编码（Schema v2 preset code），如 project_filing_notice、feasibility_study_approval';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.project_code IS
    '项目统一代码/项目编码（REGION_APPROVE_ITEM_INFO.PROJECT_CODE）';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.item_code IS
    '审批事项编码（REGION_APPROVE_ITEM_INFO.ITEM_CODE）';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.item_name IS
    '审批事项名称（REGION_APPROVE_ITEM_INFO.ITEM_NAME）';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.file_path IS
    '附件存储路径：网盘 doc_id（UUID/数字）或电子证照 fileId；需按 file_type 拼接下载 URL';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.attachment_name IS
    '附件名称（REGION_APPROVE_DOC_ATT_INFO.ATTACHMENT_NAME）；归类匹配依据字段';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.file_type IS
    '附件类型：0=网盘（WebDiskServerDemo），1=电子证照（aplanmis-rest downDzzzFileByFileId）';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.approval_attachment_id IS
    '审批附件主键 ID（REGION_APPROVE_DOC_ATT_INFO.APPROVAL_ATTACHMENT_ID）';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.approval_title IS
    '批复文件标题（REGION_APPROVE_DOC_INFO.APPROVAL_TITLE）；仅作参考输出，不参与归类匹配';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.approval_number IS
    '批复文号（REGION_APPROVE_DOC_INFO.APPROVAL_NUMBER）';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.exchange_time IS
    '数据交换时间（REGION_APPROVE_DOC_ATT_INFO.EXCHANGE_TIME）；贴源排序依据';

COMMENT ON COLUMN ods.ods_xmqsmzq_file_proj_mapping.etl_time IS
    '贴源加载时间';

CREATE INDEX IF NOT EXISTS idx_ods_xmqsmzq_file_proj_map_project
    ON ods.ods_xmqsmzq_file_proj_mapping (project_code);

CREATE INDEX IF NOT EXISTS idx_ods_xmqsmzq_file_proj_map_template
    ON ods.ods_xmqsmzq_file_proj_mapping (template_code);

CREATE INDEX IF NOT EXISTS idx_ods_xmqsmzq_file_proj_map_exchange
    ON ods.ods_xmqsmzq_file_proj_mapping (exchange_time DESC NULLS LAST);

/*
   =============================================================================
   贴源加载示例（将 lifecycle_source_file_url_export.sql 结果写入本表）
   =============================================================================
 */
/*
INSERT INTO ods.ods_xmqsmzq_file_proj_mapping (
    file_category,
    template_code,
    project_code,
    item_code,
    item_name,
    file_path,
    attachment_name,
    file_type,
    approval_attachment_id,
    approval_title,
    approval_number,
    exchange_time
)
SELECT
    file_category,
    template_code,
    PROJECT_CODE,
    ITEM_CODE,
    ITEM_NAME,
    FILE_PATH,
    ATTACHMENT_NAME,
    FILE_TYPE,
    APPROVAL_ATTACHMENT_ID,
    APPROVAL_TITLE,
    APPROVAL_NUMBER,
    EXCHANGE_TIME
FROM (
    /*  粘贴 lifecycle_source_file_url_export.sql 内层 UNION ALL 子查询 */
) AS src
ON CONFLICT (approval_attachment_id, template_code) DO UPDATE SET
    file_category       = EXCLUDED.file_category,
    project_code        = EXCLUDED.project_code,
    item_code           = EXCLUDED.item_code,
    item_name           = EXCLUDED.item_name,
    file_path           = EXCLUDED.file_path,
    attachment_name     = EXCLUDED.attachment_name,
    file_type           = EXCLUDED.file_type,
    approval_title      = EXCLUDED.approval_title,
    approval_number     = EXCLUDED.approval_number,
    exchange_time       = EXCLUDED.exchange_time,
    etl_time            = CURRENT_TIMESTAMP;
*/
