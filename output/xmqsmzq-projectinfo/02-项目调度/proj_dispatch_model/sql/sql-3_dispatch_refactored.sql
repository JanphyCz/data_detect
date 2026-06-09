-- =============================================================================
-- sql-3 重构版（探查验证关联 + 颗粒度 project_id + dispatch_period_no）
-- 数据源：发改-重大项目调度管理系统库 (DS-20260403-B4160994)
-- ODS 表名：源表加前缀 ods_tdld_
--
-- 关联原则（见 output/proj_dispatch_model/docs/dispatch_er_diagram_verified.md）：
--   1. 任务表仅用 COM_DISPATCH_TASK_ISSUED.ID，禁止 TASK_NUMBER 作 JOIN
--   2. 往期：LARGE.SOURCE_ID = HISTORY_MAJOR.ID（表内均逻辑唯一）
--   3. 往期：TASK_ISSUED_ID = TASK_ISSUED.ID
--   4. 当前：IMPL_MAJOR.TASK_ISSUED_ID 探查多为空 → 经 ISSUED_PROJECT 桥表取 DISPATCH_TASK_ISSUED_ID
--   5. 最终颗粒度：每个 project_id + dispatch_period_no 仅 1 行（同期优先保留「当前」段）
-- =============================================================================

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
    FROM ods_tdld_com_project_dispatch_impl_history_large cpd
    INNER JOIN ods_tdld_com_project_dispatch_impl_history_major cpm
            ON cpm.id = cpd.source_id
    INNER JOIN ods_tdld_com_major_plan_task_project cp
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
        cpm.id AS dispatch_record_id,
        cpm.project_id AS dispatch_project_id,
        cpm.task_issued_id AS dispatch_task_issued_id,
        cdti.id AS task_issued_id,
        cdti.dispatch_date AS dispatch_date,
        cdti.start_time AS dispatch_start_time,
        cdti.end_time AS dispatch_end_time,
        cdti.status AS dispatch_task_status,
        ROW_NUMBER() OVER (
            PARTITION BY cp.id, cpm.task_number
            ORDER BY cpm.id DESC, cpd.id DESC
        ) AS rn_seg
    FROM ods_tdld_com_major_plan_task_project cp
    INNER JOIN ods_tdld_com_project_dispatch_impl_history_large cpd
            ON cp.id = cpd.project_id
    INNER JOIN ods_tdld_com_project_dispatch_impl_history_major cpm
            ON cpm.id = cpd.source_id
    LEFT JOIN ods_tdld_com_dispatch_task_issued cdti
           ON cdti.id = cpm.task_issued_id
    WHERE cpm.task_number IS NOT NULL
      /* 单项目过滤示例：
      AND cp.project_name = '九江经开区城中片区排水防涝及基础设施建设项目'
      */
),
history_dispatch AS (
    SELECT
        dispatch_period_no,
        image_progress,
        issues_and_suggestions,
        last_period_completed_funds_wan,
        current_period_completed_investment_wan,
        project_id,
        project_name,
        source_project_id,
        dispatch_record_id,
        dispatch_project_id,
        dispatch_task_issued_id,
        task_issued_id,
        dispatch_date,
        dispatch_start_time,
        dispatch_end_time,
        dispatch_task_status,
        'history' AS data_source
    FROM history_stg
    WHERE rn_seg = 1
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
        cm.id AS dispatch_record_id,
        cm.project_id AS dispatch_project_id,
        COALESCE(cm.task_issued_id, ip.dispatch_task_issued_id) AS dispatch_task_issued_id,
        cdti.id AS task_issued_id,
        cdti.dispatch_date AS dispatch_date,
        cdti.start_time AS dispatch_start_time,
        cdti.end_time AS dispatch_end_time,
        cdti.status AS dispatch_task_status,
        ROW_NUMBER() OVER (
            PARTITION BY cp.id, cdti.task_number
            ORDER BY
                CASE WHEN cm.task_issued_id IS NOT NULL AND cm.task_issued_id = cdti.id THEN 0 ELSE 1 END,
                cm.id DESC,
                ip.id DESC
        ) AS rn_seg
    FROM ods_tdld_com_major_plan_task_project cp
    INNER JOIN ods_tdld_com_project_dispatch_impl_major cm
            ON cm.project_id = cp.source_project_id
    INNER JOIN ods_tdld_com_dispatch_task_issued_project ip
            ON ip.source_id = cm.project_id
           AND (
                cm.task_issued_id IS NULL
                OR cm.task_issued_id = ''
                OR ip.dispatch_task_issued_id = cm.task_issued_id
           )
    INNER JOIN ods_tdld_com_dispatch_task_issued cdti
            ON cdti.id = ip.dispatch_task_issued_id
           AND cdti.type = '10'
           AND cdti.status = '1'
    WHERE cdti.task_number IS NOT NULL
      /* 单项目过滤示例：
      AND cp.project_name = '九江经开区城中片区排水防涝及基础设施建设项目'
      */
),
current_dispatch AS (
    SELECT
        dispatch_period_no,
        image_progress,
        issues_and_suggestions,
        last_period_completed_funds_wan,
        current_period_completed_investment_wan,
        last_period_year_completion_rate,
        current_period_year_completion_rate,
        project_id,
        project_name,
        source_project_id,
        dispatch_record_id,
        dispatch_project_id,
        dispatch_task_issued_id,
        task_issued_id,
        dispatch_date,
        dispatch_start_time,
        dispatch_end_time,
        dispatch_task_status,
        'current' AS data_source
    FROM current_stg
    WHERE rn_seg = 1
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
        h.dispatch_record_id,
        h.dispatch_project_id,
        h.dispatch_task_issued_id,
        h.task_issued_id,
        h.dispatch_date,
        h.dispatch_start_time,
        h.dispatch_end_time,
        h.dispatch_task_status,
        h.data_source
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
        c.dispatch_record_id,
        c.dispatch_project_id,
        c.dispatch_task_issued_id,
        c.task_issued_id,
        c.dispatch_date,
        c.dispatch_start_time,
        c.dispatch_end_time,
        c.dispatch_task_status,
        c.data_source
    FROM current_dispatch c
),
deduped AS (
    SELECT
        c.*,
        ROW_NUMBER() OVER (
            PARTITION BY c.project_id, c.dispatch_period_no
            ORDER BY
                CASE c.data_source WHEN 'current' THEN 0 ELSE 1 END,
                c.dispatch_record_id DESC NULLS LAST
        ) AS rn_final
    FROM combined c
)
SELECT
    d.dispatch_period_no AS dispatch_period_no /* 调度期次号 */,
    d.image_progress AS image_progress /* 形象进度 */,
    d.issues_and_suggestions AS issues_and_suggestions /* 问题及建议 */,
    d.last_period_completed_funds_wan AS last_period_completed_funds_wan /* 上期累计完成资金(万元) */,
    d.current_period_completed_investment_wan AS current_period_completed_investment_wan /* 本期累计完成投资(万元) */,
    COALESCE(
        d.last_period_year_completion_rate,
        i.last_period_year_completion_rate
    ) AS last_period_year_completion_rate /* 上期年度完成投资率 */,
    COALESCE(
        d.current_period_year_completion_rate,
        i.current_period_year_completion_rate
    ) AS current_period_year_completion_rate /* 本期年度完成投资率 */,
    d.project_id AS project_id /* 项目ID */,
    d.project_name AS project_name /* 项目名称 */,
    d.source_project_id AS source_project_id /* 来源项目ID */,
    d.dispatch_record_id AS dispatch_record_id /* 调度记录ID */,
    d.dispatch_project_id AS dispatch_project_id /* 调度项目ID */,
    d.dispatch_task_issued_id AS dispatch_task_issued_id /* 调度任务下发ID */,
    d.task_issued_id AS task_issued_id /* 任务下发ID */,
    d.dispatch_date AS dispatch_date /* 调度日期 */,
    d.dispatch_start_time AS dispatch_start_time /* 调度开始时间 */,
    d.dispatch_end_time AS dispatch_end_time /* 调度结束时间 */,
    d.dispatch_task_status AS dispatch_task_status /* 调度任务状态 */
FROM deduped d
LEFT JOIN invest i
       ON i.project_id = d.project_id
      AND i.dispatch_period_no = d.dispatch_period_no
WHERE d.rn_final = 1
;
