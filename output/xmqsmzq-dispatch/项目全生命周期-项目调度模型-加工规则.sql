-- =============================================================================
-- 项目全生命周期-项目调度模型 — 加工规则
-- 数据源：发改-重大项目调度管理系统库 (DS-20260403-B4160994 / ZDK_SC)
-- 层级：ods_tdld → ods.ods_xmqsmzq_* → dwd.dwd_xmqsmzq_*
-- 设计说明：output/xmqsmzq-dispatch/项目全生命周期-项目调度模型-物理模型设计.md
-- 探查验证：output/proj_dispatch_model/docs/dispatch_er_diagram_verified.md
-- =============================================================================
-- Schema：ods_tdld（同步） / ods（贴源+码表） / dwd（宽表） / public（standard_code）
-- DDL：项目全生命周期-项目调度模型-物理模型DDL.sql（ODS 码表+9 张贴源+2 张 DWD）
-- 抽取更新：项目全生命周期-项目调度模型-模型表数据抽取更新策略.md（§1 现 append-only，上线前依 SRC 裁定改造）

-- =============================================================================
-- 第一部分 §1 — ODS 贴源（9 张）
-- =============================================================================

-- 1. 省重点项目表（重大项目-计划）
INSERT INTO ods.ods_xmqsmzq_com_point_plan_task_project
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_point_plan_task_project s;

-- 2. 省重点调度进展表（重大项目-当前）
INSERT INTO ods.ods_xmqsmzq_com_project_dispatch_impl_point
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_project_dispatch_impl_point s;

-- 3. 省重点调度历史进展表（重大项目-历史）
INSERT INTO ods.ods_xmqsmzq_com_project_dispatch_impl_history_point
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_project_dispatch_impl_history_point s;

-- 4. 省大中型项目表（大中型-计划）
INSERT INTO ods.ods_xmqsmzq_com_major_plan_task_project
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_major_plan_task_project s;

-- 5. 调度主表（大中型-当前）
INSERT INTO ods.ods_xmqsmzq_com_project_dispatch_impl_major
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_project_dispatch_impl_major s;

-- 6. 省大中型调度历史进展表（大中型-历史桥）
INSERT INTO ods.ods_xmqsmzq_com_project_dispatch_impl_history_large
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_project_dispatch_impl_history_large s;

-- 7. 历史调度主表（大中型-历史明细）
INSERT INTO ods.ods_xmqsmzq_com_project_dispatch_impl_history_major
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_project_dispatch_impl_history_major s;

-- 8. 调度任务下发表（共用）
INSERT INTO ods.ods_xmqsmzq_com_dispatch_task_issued
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_dispatch_task_issued s;

-- 9. 调度项目下发表（共用桥表）
INSERT INTO ods.ods_xmqsmzq_com_dispatch_task_issued_project
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_com_dispatch_task_issued_project s;

-- =============================================================================
-- 第一部分 §1.5 — ODS 码表（与招投中标域共用 ods_xmqsmzq_code_field_mapping）
-- 源：数据探查工具后端数据库：public.standard_code_info + public.standard_code_items（english_name = 字段名）
-- =============================================================================
TRUNCATE TABLE ods.ods_xmqsmzq_code_field_mapping;

INSERT INTO ods.ods_xmqsmzq_code_field_mapping (
    field_name, field_name_cn, context_field, context_value,
    code_value, code_name, code_table_id, source_type, sort_order, is_enabled, etl_time
)
SELECT
    i.english_name AS field_name,
    i.code_name AS field_name_cn,
    CASE WHEN TRIM(COALESCE(it.parent_code, '')) <> '' THEN 'projectjiaoyitype' ELSE '' END,
    CASE WHEN TRIM(COALESCE(it.parent_code, '')) <> '' THEN TRIM(it.parent_code) ELSE '' END,
    TRIM(it.code_value),
    it.code_name,
    i.code_table_id,
    'standard_code',
    COALESCE(it.sort_order, 0),
    (i.is_enabled AND it.is_enabled),
    CURRENT_TIMESTAMP
FROM public.standard_code_info i
JOIN public.standard_code_items it ON it.code_table_id = i.code_table_id
WHERE i.is_enabled
  AND it.is_enabled
  AND i.english_name IS NOT NULL
  AND TRIM(i.english_name) <> ''
  AND TRIM(it.code_value) <> '';

-- =============================================================================
-- 第二部分 §2.1 — DWD 重大项目调度信息宽表 dwd_xmqsmzq_zdxmddxxkb
-- 颗粒度：project_id + dispatch_period_no；当前优先于历史
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_zdxmddxxkb (
    project_id,
    dispatch_period_no,
    project_name,
    source_project_id,
    project_code,
    image_progress,
    issues_and_suggestions,
    last_period_completed_funds_wan,
    current_period_completed_investment_wan,
    last_period_year_completion_rate,
    current_period_year_completion_rate,
    dispatch_record_id,
    dispatch_project_id,
    dispatch_task_issued_id,
    task_issued_id,
    dispatch_date,
    dispatch_start_time,
    dispatch_end_time,
    dispatch_task_status,
    dispatch_task_status_desc,
    fill_info,
    fill_info_desc,
    approve_status,
    approve_status_desc,
    data_segment,
    project_category,
    etl_time
)
WITH history_stg AS (
    SELECT
        cpp.id AS project_id,
        cpp.project_name,
        cpp.source_project_id,
        cpp.project_code,
        hpt.task_number AS dispatch_period_no,
        hpt.major_year_build_content AS image_progress,
        hpt.major_problem_suggestion AS issues_and_suggestions,
        CAST(NULL AS NUMERIC(20, 4)) AS last_period_completed_funds_wan,
        CAST(NULL AS NUMERIC(20, 4)) AS current_period_completed_investment_wan,
        CAST(NULL AS VARCHAR(32)) AS last_period_year_completion_rate,
        CAST(NULL AS VARCHAR(32)) AS current_period_year_completion_rate,
        hpt.id AS dispatch_record_id,
        hpt.project_id AS dispatch_project_id,
        hpt.task_issued_id AS dispatch_task_issued_id,
        cdti.id AS task_issued_id,
        cdti.dispatch_date AS dispatch_date,
        cdti.start_time AS dispatch_start_time,
        cdti.end_time AS dispatch_end_time,
        cdti.status AS dispatch_task_status,
        hpt.fill_info AS fill_info,
        hpt.approve_status AS approve_status,
        'history' AS data_segment,
        ROW_NUMBER() OVER (
            PARTITION BY cpp.id, hpt.task_number
            ORDER BY hpt.id DESC
        ) AS rn_seg
    FROM ods.ods_xmqsmzq_com_point_plan_task_project cpp
    /* 探查：HISTORY_POINT.PROJECT_ID 取值对齐计划 ID（同 MAJOR_PLAN.ID=HISTORY_LARGE.PROJECT_ID），
       非储备库 ID；见 config/point_join_diagnosis.md */
    INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_history_point hpt
            ON hpt.project_id = cpp.id
    LEFT JOIN ods.ods_xmqsmzq_com_dispatch_task_issued cdti
           ON cdti.id = hpt.task_issued_id
           AND cdti.STATUS = '1'
           AND cdti.TYPE = '4'
    WHERE hpt.task_number IS NOT NULL
),
history_dispatch AS (
    SELECT * FROM history_stg WHERE rn_seg = 1
),
current_stg AS (
    SELECT
        cpp.id AS project_id,
        cpp.project_name,
        cpp.source_project_id,
        cpp.project_code,
        cdti.task_number AS dispatch_period_no,
        ip.major_year_build_content AS image_progress,
        ip.major_problem_suggestion AS issues_and_suggestions,
        CAST(NULL AS NUMERIC(20, 4)) AS last_period_completed_funds_wan,
        CAST(NULL AS NUMERIC(20, 4)) AS current_period_completed_investment_wan,
        CAST(NULL AS VARCHAR(32)) AS last_period_year_completion_rate,
        CAST(NULL AS VARCHAR(32)) AS current_period_year_completion_rate,
        ip.id AS dispatch_record_id,
        ip.project_id AS dispatch_project_id,
        ip.task_issued_id AS dispatch_task_issued_id,
        cdti.id AS task_issued_id,
        cdti.dispatch_date AS dispatch_date,
        cdti.start_time AS dispatch_start_time,
        cdti.end_time AS dispatch_end_time,
        cdti.status AS dispatch_task_status,
        ip.fill_info AS fill_info,
        ip.approve_status AS approve_status,
        'current' AS data_segment,
        ROW_NUMBER() OVER (
            PARTITION BY cpp.id, cdti.task_number
            ORDER BY ip.id DESC
        ) AS rn_seg
    FROM ods.ods_xmqsmzq_com_point_plan_task_project cpp
    /* 探查：IMPL_POINT.PROJECT_ID 与计划 ID 有交集，与 SOURCE_PROJECT_ID 无交集；
       不宜照搬大中型 ISSUED_PROJECT 桥表（SOURCE_ID 与省重点键无交集） */
    INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_point ip
            ON ip.project_id = cpp.id
    LEFT JOIN ods.ods_xmqsmzq_com_dispatch_task_issued cdti
           ON cdti.id = NULLIF(TRIM(ip.task_issued_id), '')
    WHERE cdti.task_number IS NOT NULL
),
current_dispatch AS (
    SELECT * FROM current_stg WHERE rn_seg = 1
),
combined AS (
    SELECT * FROM history_dispatch
    UNION ALL
    SELECT * FROM current_dispatch
),
deduped AS (
    SELECT
        c.*,
        ROW_NUMBER() OVER (
            PARTITION BY c.project_id, c.dispatch_period_no
            ORDER BY
                CASE c.data_segment WHEN 'current' THEN 0 ELSE 1 END,
                c.dispatch_record_id DESC NULLS LAST
        ) AS rn_final
    FROM combined c
)
SELECT
    d.project_id,
    d.dispatch_period_no,
    d.project_name,
    d.source_project_id,
    d.project_code,
    d.image_progress,
    d.issues_and_suggestions,
    d.last_period_completed_funds_wan,
    d.current_period_completed_investment_wan,
    d.last_period_year_completion_rate,
    d.current_period_year_completion_rate,
    d.dispatch_record_id,
    d.dispatch_project_id,
    d.dispatch_task_issued_id,
    d.task_issued_id,
    d.dispatch_date,
    d.dispatch_start_time,
    d.dispatch_end_time,
    d.dispatch_task_status,
    m_sts.code_name AS dispatch_task_status_desc,
    d.fill_info,
    m_fill.code_name AS fill_info_desc,
    d.approve_status,
    m_apv.code_name AS approve_status_desc,
    d.data_segment,
    '重大项目' AS project_category,
    CURRENT_TIMESTAMP AS etl_time
FROM deduped d
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_sts
       ON m_sts.field_name = 'status'
      AND m_sts.is_enabled
      AND COALESCE(m_sts.context_field, '') = ''
      AND m_sts.code_value = TRIM(d.dispatch_task_status::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_fill
       ON m_fill.field_name = 'fill_info'
      AND m_fill.is_enabled
      AND COALESCE(m_fill.context_field, '') = ''
      AND m_fill.code_value = TRIM(d.fill_info::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_apv
       ON m_apv.field_name = 'approve_status'
      AND m_apv.is_enabled
      AND COALESCE(m_apv.context_field, '') = ''
      AND m_apv.code_value = TRIM(d.approve_status::TEXT)
WHERE d.rn_final = 1;

-- =============================================================================
-- 第二部分 §2.2 — DWD 大中型项目调度信息宽表 dwd_xmqsmzq_dzxxmddxxkb
-- 逻辑同 output/proj_dispatch_model/sql/sql-3_dispatch_refactored.sql（ODS 前缀替换）
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_dzxxmddxxkb (
    project_id,
    dispatch_period_no,
    project_name,
    source_project_id,
    project_code,
    image_progress,
    issues_and_suggestions,
    last_period_completed_funds_wan,
    current_period_completed_investment_wan,
    last_period_year_completion_rate,
    current_period_year_completion_rate,
    dispatch_record_id,
    dispatch_project_id,
    dispatch_task_issued_id,
    task_issued_id,
    dispatch_date,
    dispatch_start_time,
    dispatch_end_time,
    dispatch_task_status,
    dispatch_task_status_desc,
    fill_info,
    fill_info_desc,
    approve_status,
    approve_status_desc,
    data_segment,
    project_category,
    etl_time
)
WITH invest_base AS (
    SELECT
        cp.id AS project_id,
        cpm.task_number AS dispatch_period_no,
        ROUND(
            (cpm.total_complete_money - cp.expect_current_end_fin_total_invest)
            / NULLIF(cp.last_year_plan_investment, 0),
            4
        ) AS year_rate,
        CASE
            WHEN cpm.old_total_complete_money IS NULL OR cpm.old_total_complete_money = 0 THEN 0
            ELSE ROUND(
                (cpm.old_total_complete_money - cp.expect_current_end_fin_total_invest)
                / NULLIF(cp.last_year_plan_investment, 0),
                4
            )
        END AS last_year_rate,
        ROW_NUMBER() OVER (
            PARTITION BY cp.id, cpm.task_number
            ORDER BY cpm.id DESC
        ) AS rn
    FROM ods.ods_xmqsmzq_com_project_dispatch_impl_history_large cpd
    INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major cpm
            ON cpm.id = cpd.source_id
    INNER JOIN ods.ods_xmqsmzq_com_major_plan_task_project cp
            ON cp.id = cpd.project_id
    WHERE cpm.task_number IS NOT NULL
),
invest AS (
    SELECT
        project_id,
        dispatch_period_no,
        CASE
            WHEN last_year_rate <> 0
            THEN RTRIM(TO_CHAR(last_year_rate * 100, 'FM999999999999990.99'), '.') || '%'
            ELSE '0'
        END AS last_period_year_completion_rate,
        CASE
            WHEN year_rate <> 0
            THEN RTRIM(TO_CHAR(year_rate * 100, 'FM999999999999990.99'), '.') || '%'
            ELSE '0'
        END AS current_period_year_completion_rate
    FROM invest_base
    WHERE rn = 1
),
history_stg AS (
    SELECT
        cpm.task_number AS dispatch_period_no,
        cpm.year_build_content AS image_progress,
        cpm.problem_suggestion AS issues_and_suggestions,
        cpm.old_total_complete_money AS last_period_completed_funds_wan,
        cpm.total_complete_money AS current_period_completed_investment_wan,
        cp.id AS project_id,
        cp.project_name AS project_name,
        cp.source_project_id AS source_project_id,
        cp.project_code AS project_code,
        cpm.id AS dispatch_record_id,
        cpm.project_id AS dispatch_project_id,
        cpm.task_issued_id AS dispatch_task_issued_id,
        cdti.id AS task_issued_id,
        cdti.dispatch_date AS dispatch_date,
        cdti.start_time AS dispatch_start_time,
        cdti.end_time AS dispatch_end_time,
        cdti.status AS dispatch_task_status,
        CAST(NULL AS VARCHAR(20)) AS fill_info,
        CAST(NULL AS VARCHAR(20)) AS approve_status,
        'history' AS data_segment,
        ROW_NUMBER() OVER (
            PARTITION BY cp.id, cpm.task_number
            ORDER BY cpm.id DESC, cpd.id DESC
        ) AS rn_seg
    FROM ods.ods_xmqsmzq_com_major_plan_task_project cp
    INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_history_large cpd
            ON cp.id = cpd.project_id
    INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_history_major cpm
            ON cpm.id = cpd.source_id
    LEFT JOIN ods.ods_xmqsmzq_com_dispatch_task_issued cdti
           ON cdti.id = cpm.task_issued_id
    WHERE cpm.task_number IS NOT NULL
),
history_dispatch AS (
    SELECT * FROM history_stg WHERE rn_seg = 1
),
current_stg AS (
    SELECT
        cdti.task_number AS dispatch_period_no,
        cm.year_build_content AS image_progress,
        cm.problem_suggestion AS issues_and_suggestions,
        cm.old_total_complete_money AS last_period_completed_funds_wan,
        cm.total_complete_money AS current_period_completed_investment_wan,
        ROUND(
            (cm.old_total_complete_money - cp.expect_current_end_fin_total_invest) * 100
            / NULLIF(cp.last_year_plan_investment, 0),
            2
        ) || '%' AS last_period_year_completion_rate,
        ROUND(
            (cm.total_complete_money - cp.expect_current_end_fin_total_invest) * 100
            / NULLIF(cp.last_year_plan_investment, 0),
            2
        ) || '%' AS current_period_year_completion_rate,
        cp.id AS project_id,
        cp.project_name AS project_name,
        cp.source_project_id AS source_project_id,
        cp.project_code AS project_code,
        cm.id AS dispatch_record_id,
        cm.project_id AS dispatch_project_id,
        COALESCE(NULLIF(TRIM(cm.task_issued_id), ''), ip.dispatch_task_issued_id) AS dispatch_task_issued_id,
        cdti.id AS task_issued_id,
        cdti.dispatch_date AS dispatch_date,
        cdti.start_time AS dispatch_start_time,
        cdti.end_time AS dispatch_end_time,
        cdti.status AS dispatch_task_status,
        CAST(NULL AS VARCHAR(20)) AS fill_info,
        CAST(NULL AS VARCHAR(20)) AS approve_status,
        'current' AS data_segment,
        ROW_NUMBER() OVER (
            PARTITION BY cp.id, cdti.task_number
            ORDER BY
                CASE WHEN cm.task_issued_id IS NOT NULL AND cm.task_issued_id = cdti.id THEN 0 ELSE 1 END,
                cm.id DESC,
                ip.id DESC
        ) AS rn_seg
    FROM ods.ods_xmqsmzq_com_major_plan_task_project cp
    INNER JOIN ods.ods_xmqsmzq_com_project_dispatch_impl_major cm
            ON cm.project_id = cp.source_project_id
    INNER JOIN ods.ods_xmqsmzq_com_dispatch_task_issued_project ip
            ON ip.source_id = cm.project_id
           AND (
                cm.task_issued_id IS NULL
                OR TRIM(cm.task_issued_id) = ''
                OR ip.dispatch_task_issued_id = cm.task_issued_id
           )
    INNER JOIN ods.ods_xmqsmzq_com_dispatch_task_issued cdti
            ON cdti.id = ip.dispatch_task_issued_id
           AND cdti.type = '10'
           AND cdti.status = '1'
    WHERE cdti.task_number IS NOT NULL
),
current_dispatch AS (
    SELECT * FROM current_stg WHERE rn_seg = 1
),
combined AS (
    SELECT
        h.dispatch_period_no,
        h.image_progress,
        h.issues_and_suggestions,
        h.last_period_completed_funds_wan,
        h.current_period_completed_investment_wan,
        CAST(NULL AS VARCHAR(32)) AS last_period_year_completion_rate,
        CAST(NULL AS VARCHAR(32)) AS current_period_year_completion_rate,
        h.project_id,
        h.project_name,
        h.source_project_id,
        h.project_code,
        h.dispatch_record_id,
        h.dispatch_project_id,
        h.dispatch_task_issued_id,
        h.task_issued_id,
        h.dispatch_date,
        h.dispatch_start_time,
        h.dispatch_end_time,
        h.dispatch_task_status,
        h.fill_info,
        h.approve_status,
        h.data_segment
    FROM history_dispatch h
    UNION ALL
    SELECT
        c.dispatch_period_no,
        c.image_progress,
        c.issues_and_suggestions,
        c.last_period_completed_funds_wan,
        c.current_period_completed_investment_wan,
        c.last_period_year_completion_rate,
        c.current_period_year_completion_rate,
        c.project_id,
        c.project_name,
        c.source_project_id,
        c.project_code,
        c.dispatch_record_id,
        c.dispatch_project_id,
        c.dispatch_task_issued_id,
        c.task_issued_id,
        c.dispatch_date,
        c.dispatch_start_time,
        c.dispatch_end_time,
        c.dispatch_task_status,
        c.fill_info,
        c.approve_status,
        c.data_segment
    FROM current_dispatch c
),
deduped AS (
    SELECT
        c.*,
        ROW_NUMBER() OVER (
            PARTITION BY c.project_id, c.dispatch_period_no
            ORDER BY
                CASE c.data_segment WHEN 'current' THEN 0 ELSE 1 END,
                c.dispatch_record_id DESC NULLS LAST
        ) AS rn_final
    FROM combined c
)
SELECT
    d.project_id,
    d.dispatch_period_no,
    d.project_name,
    d.source_project_id,
    d.project_code,
    d.image_progress,
    d.issues_and_suggestions,
    d.last_period_completed_funds_wan,
    d.current_period_completed_investment_wan,
    COALESCE(d.last_period_year_completion_rate, i.last_period_year_completion_rate),
    COALESCE(d.current_period_year_completion_rate, i.current_period_year_completion_rate),
    d.dispatch_record_id,
    d.dispatch_project_id,
    d.dispatch_task_issued_id,
    d.task_issued_id,
    d.dispatch_date,
    d.dispatch_start_time,
    d.dispatch_end_time,
    d.dispatch_task_status,
    m_sts.code_name AS dispatch_task_status_desc,
    d.fill_info,
    m_fill.code_name AS fill_info_desc,
    d.approve_status,
    m_apv.code_name AS approve_status_desc,
    d.data_segment,
    '大中型项目' AS project_category,
    CURRENT_TIMESTAMP AS etl_time
FROM deduped d
LEFT JOIN invest i
       ON i.project_id = d.project_id
      AND i.dispatch_period_no = d.dispatch_period_no
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_sts
       ON m_sts.field_name = 'status'
      AND m_sts.is_enabled
      AND COALESCE(m_sts.context_field, '') = ''
      AND m_sts.code_value = TRIM(d.dispatch_task_status::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_fill
       ON m_fill.field_name = 'fill_info'
      AND m_fill.is_enabled
      AND COALESCE(m_fill.context_field, '') = ''
      AND m_fill.code_value = TRIM(d.fill_info::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_apv
       ON m_apv.field_name = 'approve_status'
      AND m_apv.is_enabled
      AND COALESCE(m_apv.context_field, '') = ''
      AND m_apv.code_value = TRIM(d.approve_status::TEXT)
WHERE d.rn_final = 1;

-- =============================================================================
-- 第三部分 §3 — 校验 SQL（手工执行）
-- =============================================================================
-- 颗粒度：行数应等于 DISTINCT(project_id, dispatch_period_no)
-- SELECT COUNT(*) AS cnt, COUNT(DISTINCT project_id || '|' || dispatch_period_no) AS grain
-- FROM dwd.dwd_xmqsmzq_zdxmddxxkb;
-- SELECT COUNT(*) AS cnt, COUNT(DISTINCT project_id || '|' || dispatch_period_no) AS grain
-- FROM dwd.dwd_xmqsmzq_dzxxmddxxkb;

-- 禁止 TASK_NUMBER 关联任务表（应远大于 DWD 行数）
-- SELECT COUNT(*) FROM ods.ods_xmqsmzq_com_project_dispatch_impl_history_major cpm
-- JOIN ods.ods_xmqsmzq_com_dispatch_task_issued cdti ON cdti.task_number = cpm.task_number;
