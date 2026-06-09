/*
   =============================================================================
   项目全生命周期 13 类模板 · 复核纠正后结构化结果导出
   数据源: doc_structured_field_result (+ doc_template)
   display_value: 优先 corrected_value（is_corrected 且非空），否则 extracted_value
   可选 MVP 过滤: 取消注释 base CTE 中的 AND r.review_batch_id IS NOT NULL
   或 AND r.batch_id IN (SELECT batch_id FROM doc_parse_batch WHERE batch_name LIKE '%测试01%')
   字段定义来源: app/doc_lifecycle_template_presets.py (Schema v2)
   =============================================================================
 */


/*
   -----------------------------------------------------------------------------
   01_项目备案通知书 · project_filing_notice
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'project_filing_notice'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'project_code' THEN b.display_value END) AS project_code,
    MAX(CASE WHEN b.field_code = 'project_unit' THEN b.display_value END) AS project_unit,
    MAX(CASE WHEN b.field_code = 'filing_org' THEN b.display_value END) AS filing_org,
    MAX(CASE WHEN b.field_code = 'filing_date' THEN b.display_value END) AS filing_date,
    MAX(CASE WHEN b.field_code = 'project_address' THEN b.display_value END) AS project_address,
    MAX(CASE WHEN b.field_code = 'industry' THEN b.display_value END) AS industry,
    MAX(CASE WHEN b.field_code = 'project_capital' THEN b.display_value END) AS project_capital,
    MAX(CASE WHEN b.field_code = 'construction_period' THEN b.display_value END) AS construction_period,
    MAX(CASE WHEN b.field_code = 'building_area' THEN b.display_value END) AS building_area,
    MAX(CASE WHEN b.field_code = 'total_land_area' THEN b.display_value END) AS total_land_area,
    MAX(CASE WHEN b.field_code = 'new_land_area' THEN b.display_value END) AS new_land_area,
    MAX(CASE WHEN b.field_code = 'main_content' THEN b.display_value END) AS main_content,
    MAX(CASE WHEN b.field_code = 'fixed_investment' THEN b.display_value END) AS fixed_investment,
    MAX(CASE WHEN b.field_code = 'working_capital' THEN b.display_value END) AS working_capital,
    MAX(CASE WHEN b.field_code = 'other_investment' THEN b.display_value END) AS other_investment,
    MAX(CASE WHEN b.field_code = 'total_investment' THEN b.display_value END) AS total_investment,
    MAX(CASE WHEN b.field_code = 'legal_person_code' THEN b.display_value END) AS legal_person_code,
    MAX(CASE WHEN b.field_code = 'unit_address' THEN b.display_value END) AS unit_address,
    MAX(CASE WHEN b.field_code = 'postal_code' THEN b.display_value END) AS postal_code,
    MAX(CASE WHEN b.field_code = 'registration_type' THEN b.display_value END) AS registration_type,
    MAX(CASE WHEN b.field_code = 'registered_capital' THEN b.display_value END) AS registered_capital,
    MAX(CASE WHEN b.field_code = 'legal_representative' THEN b.display_value END) AS legal_representative,
    MAX(CASE WHEN b.field_code = 'contact_phone' THEN b.display_value END) AS contact_phone,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   02_可行性研究报告 · feasibility_study_approval
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'feasibility_study_approval'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'recipient' THEN b.display_value END) AS recipient,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'project_code' THEN b.display_value END) AS project_code,
    MAX(CASE WHEN b.field_code = 'project_unit' THEN b.display_value END) AS project_unit,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'construction_location' THEN b.display_value END) AS construction_location,
    MAX(CASE WHEN b.field_code = 'construction_nature' THEN b.display_value END) AS construction_nature,
    MAX(CASE WHEN b.field_code = 'main_content' THEN b.display_value END) AS main_content,
    MAX(CASE WHEN b.field_code = 'technical_standard' THEN b.display_value END) AS technical_standard,
    MAX(CASE WHEN b.field_code = 'construction_period' THEN b.display_value END) AS construction_period,
    MAX(CASE WHEN b.field_code = 'total_investment' THEN b.display_value END) AS total_investment,
    MAX(CASE WHEN b.field_code = 'bidding_content' THEN b.display_value END) AS bidding_content,
    MAX(CASE WHEN b.field_code = 'change_notice' THEN b.display_value END) AS change_notice,
    MAX(CASE WHEN b.field_code = 'validity_period' THEN b.display_value END) AS validity_period,
    MAX(CASE WHEN b.field_code = 'bidding_attachment' THEN b.display_value END) AS bidding_attachment,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   03_初步设计批复 · preliminary_design_approval
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'preliminary_design_approval'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'recipient' THEN b.display_value END) AS recipient,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'project_code' THEN b.display_value END) AS project_code,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'construction_location' THEN b.display_value END) AS construction_location,
    MAX(CASE WHEN b.field_code = 'main_content' THEN b.display_value END) AS main_content,
    MAX(CASE WHEN b.field_code = 'construction_scale' THEN b.display_value END) AS construction_scale,
    MAX(CASE WHEN b.field_code = 'budget_estimate' THEN b.display_value END) AS budget_estimate,
    MAX(CASE WHEN b.field_code = 'design_content' THEN b.display_value END) AS design_content,
    MAX(CASE WHEN b.field_code = 'total_investment' THEN b.display_value END) AS total_investment,
    MAX(CASE WHEN b.field_code = 'construction_period' THEN b.display_value END) AS construction_period,
    MAX(CASE WHEN b.field_code = 'validity_period' THEN b.display_value END) AS validity_period,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   04_用地预审与选址意见书 · land_preapproval_location
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'land_preapproval_location'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'project_code' THEN b.display_value END) AS project_code,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'project_basis' THEN b.display_value END) AS project_basis,
    MAX(CASE WHEN b.field_code = 'proposed_location' THEN b.display_value END) AS proposed_location,
    MAX(CASE WHEN b.field_code = 'land_area_detail' THEN b.display_value END) AS land_area_detail,
    MAX(CASE WHEN b.field_code = 'proposed_scale' THEN b.display_value END) AS proposed_scale,
    MAX(CASE WHEN b.field_code = 'attachments' THEN b.display_value END) AS attachments,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   05_用地规划许可证 · land_use_planning_permit
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'land_use_planning_permit'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'license_no' THEN b.display_value END) AS license_no,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'land_user' THEN b.display_value END) AS land_user,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'approval_land_org' THEN b.display_value END) AS approval_land_org,
    MAX(CASE WHEN b.field_code = 'approval_land_doc_no' THEN b.display_value END) AS approval_land_doc_no,
    MAX(CASE WHEN b.field_code = 'land_location' THEN b.display_value END) AS land_location,
    MAX(CASE WHEN b.field_code = 'land_area' THEN b.display_value END) AS land_area,
    MAX(CASE WHEN b.field_code = 'land_use' THEN b.display_value END) AS land_use,
    MAX(CASE WHEN b.field_code = 'construction_scale' THEN b.display_value END) AS construction_scale,
    MAX(CASE WHEN b.field_code = 'land_acquisition_method' THEN b.display_value END) AS land_acquisition_method,
    MAX(CASE WHEN b.field_code = 'attachments' THEN b.display_value END) AS attachments,
    MAX(CASE WHEN b.field_code = 'valid_until' THEN b.display_value END) AS valid_until,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   06_建设工程规划许可证 · construction_planning_permit
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'construction_planning_permit'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'license_no' THEN b.display_value END) AS license_no,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'build_location' THEN b.display_value END) AS build_location,
    MAX(CASE WHEN b.field_code = 'build_scale' THEN b.display_value END) AS build_scale,
    MAX(CASE WHEN b.field_code = 'attachments' THEN b.display_value END) AS attachments,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   07_施工图设计审批 · construction_drawing_approval
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'construction_drawing_approval'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'recipient' THEN b.display_value END) AS recipient,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'construction_location_scale' THEN b.display_value END) AS construction_location_scale,
    MAX(CASE WHEN b.field_code = 'design_standard' THEN b.display_value END) AS design_standard,
    MAX(CASE WHEN b.field_code = 'construction_budget' THEN b.display_value END) AS construction_budget,
    MAX(CASE WHEN b.field_code = 'design_org' THEN b.display_value END) AS design_org,
    MAX(CASE WHEN b.field_code = 'review_org' THEN b.display_value END) AS review_org,
    MAX(CASE WHEN b.field_code = 'design_qualification' THEN b.display_value END) AS design_qualification,
    MAX(CASE WHEN b.field_code = 'attachments' THEN b.display_value END) AS attachments,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   08_建设工程消防设计审查 · fire_design_review
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'fire_design_review'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'doc_subtype' THEN b.display_value END) AS doc_subtype,
    MAX(CASE WHEN b.field_code = 'building_address' THEN b.display_value END) AS building_address,
    MAX(CASE WHEN b.field_code = 'application_date' THEN b.display_value END) AS application_date,
    MAX(CASE WHEN b.field_code = 'review_conclusion' THEN b.display_value END) AS review_conclusion,
    MAX(CASE WHEN b.field_code = 'acceptance_doc_no' THEN b.display_value END) AS acceptance_doc_no,
    MAX(CASE WHEN b.field_code = 'building_units' THEN b.display_value END) AS building_units,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   09_人防审核 · civil_defense_review
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'civil_defense_review'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'doc_subtype' THEN b.display_value END) AS doc_subtype,
    MAX(CASE WHEN b.field_code = 'construction_address' THEN b.display_value END) AS construction_address,
    MAX(CASE WHEN b.field_code = 'contact_person' THEN b.display_value END) AS contact_person,
    MAX(CASE WHEN b.field_code = 'contact_phone' THEN b.display_value END) AS contact_phone,
    MAX(CASE WHEN b.field_code = 'evacuation_reason' THEN b.display_value END) AS evacuation_reason,
    MAX(CASE WHEN b.field_code = 'total_floor_area' THEN b.display_value END) AS total_floor_area,
    MAX(CASE WHEN b.field_code = 'payable_area' THEN b.display_value END) AS payable_area,
    MAX(CASE WHEN b.field_code = 'receivable_amount' THEN b.display_value END) AS receivable_amount,
    MAX(CASE WHEN b.field_code = 'reduction_amount' THEN b.display_value END) AS reduction_amount,
    MAX(CASE WHEN b.field_code = 'actual_amount' THEN b.display_value END) AS actual_amount,
    MAX(CASE WHEN b.field_code = 'approval_opinion' THEN b.display_value END) AS approval_opinion,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   10_节能审查 · energy_saving_review
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'energy_saving_review'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'recipient' THEN b.display_value END) AS recipient,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'construction_location' THEN b.display_value END) AS construction_location,
    MAX(CASE WHEN b.field_code = 'main_content' THEN b.display_value END) AS main_content,
    MAX(CASE WHEN b.field_code = 'annual_energy_consumption' THEN b.display_value END) AS annual_energy_consumption,
    MAX(CASE WHEN b.field_code = 'energy_per_unit' THEN b.display_value END) AS energy_per_unit,
    MAX(CASE WHEN b.field_code = 'review_conclusion' THEN b.display_value END) AS review_conclusion,
    MAX(CASE WHEN b.field_code = 'validity_period' THEN b.display_value END) AS validity_period,
    MAX(CASE WHEN b.field_code = 'annual_electricity' THEN b.display_value END) AS annual_electricity,
    MAX(CASE WHEN b.field_code = 'annual_gas' THEN b.display_value END) AS annual_gas,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   11_建筑工程施工许可证 · construction_permit
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'construction_permit'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'license_no' THEN b.display_value END) AS license_no,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'construction_address' THEN b.display_value END) AS construction_address,
    MAX(CASE WHEN b.field_code = 'construction_scale' THEN b.display_value END) AS construction_scale,
    MAX(CASE WHEN b.field_code = 'contract_period' THEN b.display_value END) AS contract_period,
    MAX(CASE WHEN b.field_code = 'contract_price' THEN b.display_value END) AS contract_price,
    MAX(CASE WHEN b.field_code = 'survey_unit' THEN b.display_value END) AS survey_unit,
    MAX(CASE WHEN b.field_code = 'design_unit' THEN b.display_value END) AS design_unit,
    MAX(CASE WHEN b.field_code = 'construction_company' THEN b.display_value END) AS construction_company,
    MAX(CASE WHEN b.field_code = 'supervision_unit' THEN b.display_value END) AS supervision_unit,
    MAX(CASE WHEN b.field_code = 'general_contractor' THEN b.display_value END) AS general_contractor,
    MAX(CASE WHEN b.field_code = 'remarks' THEN b.display_value END) AS remarks,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   12_竣工验收备案表 · completion_acceptance_filing
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'completion_acceptance_filing'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'doc_subtype' THEN b.display_value END) AS doc_subtype,
    MAX(CASE WHEN b.field_code = 'project_address' THEN b.display_value END) AS project_address,
    MAX(CASE WHEN b.field_code = 'construction_scale' THEN b.display_value END) AS construction_scale,
    MAX(CASE WHEN b.field_code = 'floor_count' THEN b.display_value END) AS floor_count,
    MAX(CASE WHEN b.field_code = 'structure_type' THEN b.display_value END) AS structure_type,
    MAX(CASE WHEN b.field_code = 'project_use' THEN b.display_value END) AS project_use,
    MAX(CASE WHEN b.field_code = 'start_date' THEN b.display_value END) AS start_date,
    MAX(CASE WHEN b.field_code = 'completion_date' THEN b.display_value END) AS completion_date,
    MAX(CASE WHEN b.field_code = 'planning_permit_no' THEN b.display_value END) AS planning_permit_no,
    MAX(CASE WHEN b.field_code = 'construction_permit_no' THEN b.display_value END) AS construction_permit_no,
    MAX(CASE WHEN b.field_code = 'quality_supervision_org' THEN b.display_value END) AS quality_supervision_org,
    MAX(CASE WHEN b.field_code = 'construction_unit' THEN b.display_value END) AS construction_unit,
    MAX(CASE WHEN b.field_code = 'construction_unit_leader' THEN b.display_value END) AS construction_unit_leader,
    MAX(CASE WHEN b.field_code = 'survey_unit' THEN b.display_value END) AS survey_unit,
    MAX(CASE WHEN b.field_code = 'design_unit' THEN b.display_value END) AS design_unit,
    MAX(CASE WHEN b.field_code = 'supervision_unit' THEN b.display_value END) AS supervision_unit,
    MAX(CASE WHEN b.field_code = 'construction_company' THEN b.display_value END) AS construction_company,
    MAX(CASE WHEN b.field_code = 'unit_leader' THEN b.display_value END) AS unit_leader,
    MAX(CASE WHEN b.field_code = 'building_units_detail' THEN b.display_value END) AS building_units_detail,
    MAX(CASE WHEN b.field_code = 'recipient' THEN b.display_value END) AS recipient,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;


/*
   -----------------------------------------------------------------------------
   13_立项批复 · project_initiation_approval
   -----------------------------------------------------------------------------
 */
WITH base AS (
    SELECT
        r.file_id, r.batch_id, r.file_name, r.template_id,
        COALESCE(NULLIF(TRIM(t.template_name), ''), r.template_type) AS template_name,
        r.field_code,
        CASE
            WHEN r.is_corrected AND NULLIF(BTRIM(r.corrected_value), '') IS NOT NULL
                THEN r.corrected_value
            ELSE r.extracted_value
        END AS display_value,
        r.latest_parse_time, r.latest_review_time
    FROM doc_structured_field_result r
    LEFT JOIN doc_template t ON t.template_id = r.template_id
    WHERE t.template_code = 'project_initiation_approval'
    /*  AND r.review_batch_id IS NOT NULL */
),
file_meta AS (
    SELECT DISTINCT ON (file_id)
        file_id, batch_id, file_name, template_id, template_name,
        latest_parse_time, latest_review_time
    FROM base
    ORDER BY file_id, latest_review_time DESC NULLS LAST, latest_parse_time DESC NULLS LAST
)
SELECT
    m.file_id, m.batch_id, m.file_name, m.template_name,
    MAX(CASE WHEN b.field_code = 'doc_number' THEN b.display_value END) AS doc_number,
    MAX(CASE WHEN b.field_code = 'doc_title' THEN b.display_value END) AS doc_title,
    MAX(CASE WHEN b.field_code = 'issuing_unit' THEN b.display_value END) AS issuing_unit,
    MAX(CASE WHEN b.field_code = 'issue_date' THEN b.display_value END) AS issue_date,
    MAX(CASE WHEN b.field_code = 'recipient' THEN b.display_value END) AS recipient,
    MAX(CASE WHEN b.field_code = 'project_code' THEN b.display_value END) AS project_code,
    MAX(CASE WHEN b.field_code = 'project_name' THEN b.display_value END) AS project_name,
    MAX(CASE WHEN b.field_code = 'construction_location' THEN b.display_value END) AS construction_location,
    MAX(CASE WHEN b.field_code = 'construction_nature' THEN b.display_value END) AS construction_nature,
    MAX(CASE WHEN b.field_code = 'main_content' THEN b.display_value END) AS main_content,
    MAX(CASE WHEN b.field_code = 'fund_sources' THEN b.display_value END) AS fund_sources,
    MAX(CASE WHEN b.field_code = 'bidding_method' THEN b.display_value END) AS bidding_method,
    MAX(CASE WHEN b.field_code = 'construction_requirements' THEN b.display_value END) AS construction_requirements,
    MAX(CASE WHEN b.field_code = 'validity_period' THEN b.display_value END) AS validity_period,
    MAX(CASE WHEN b.field_code = 'approval_conclusion' THEN b.display_value END) AS approval_conclusion,
    m.latest_parse_time, m.latest_review_time
FROM file_meta m
LEFT JOIN base b ON b.file_id = m.file_id
GROUP BY m.file_id, m.batch_id, m.file_name, m.template_name, m.latest_parse_time, m.latest_review_time
ORDER BY m.latest_review_time DESC NULLS LAST, m.latest_parse_time DESC NULLS LAST, m.file_name;
