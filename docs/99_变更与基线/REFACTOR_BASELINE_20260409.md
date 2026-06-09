# Refactor Baseline (2026-04-09)

## Scope

-   Runtime code only: `app/`, `static/js/app.js`, `templates/`, `scripts/`, startup/config files.
-   Excluded from refactor execution: `99_BACKUP/`, `TaskLog/`, `uploads/`, runtime data files.

## Current Architecture Snapshot

-   Backend entry: `app/main.py` (single-file Flask route aggregation).
-   Data models: `app/models.py`.
-   Source + probe engines: `app/data_connector.py`, `app/code_field_engine.py`.
-   Frontend behavior: `static/js/app.js` (single-file page/router + all feature logic).

## Main Maintainability Risks

1.  Giant single files (`app/main.py`, `static/js/app.js`) with mixed concerns.
2.  Historical override pattern: same global function name defined multiple times.
3.  Historical mojibake remnants in comments/labels increase readability cost.
4.  Limited automation to prevent duplicate-definition regressions.

## Refactor Principles (Zero Behavior Change)

1.  No API contract changes (URL/method/response schema unchanged).
2.  No database schema changes in refactor-only phases.
3.  No business-rule logic changes; only structure/readability/maintainability improvements.
4.  Small, reversible batches with validation after each batch.

## Batch Plan

### Batch A (Completed in current round)

-   Resolve confirmed duplicate-symbol hazards without changing runtime behavior:
    -   `app/main.py`: rename legacy duplicate function to explicit legacy symbol.
    -   `static/js/app.js`: rename legacy duplicate global assignments to explicit legacy symbols.
-   Add duplicate-definition guard script:
    -   `tools/detect_duplicate_defs.ps1`

### Batch B (In progress)

-   Extract task runtime responsibilities from `app/main.py` into dedicated module:
    -   `app/task_runtime.py`
    -   Keep public function names in `app/main.py` as compatibility wrappers.
-   Extract common serialization helpers from `app/main.py`:
    -   `app/serialization_utils.py`
    -   Keep `_safe_text/_json_safe/_json_dumps/_normalize_series_value` names in `app/main.py` as wrappers.
-   Extract datasource-domain route logic into handler module:
    -   `app/handlers/datasource_handlers.py`
    -   migrated: datasource CRUD / connection test / metadata sync / datasource tables / table detail / table sample
    -   keep route decorators in `app/main.py` and forward to handler to avoid API contract changes.
-   Extract probe execution endpoints into handler module:
    -   `app/handlers/probe_exec_handlers.py`
    -   migrated: `/api/v1/probe/quality`, `/api/v1/probe/sensitive`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract sensitive/quality query endpoints into handler module:
    -   `app/handlers/probe_query_handlers.py`
    -   migrated:
        -   `/api/v1/sensitive/detections`
        -   `/api/v1/sensitive/detections/<detection_id>`
        -   `/api/v1/sensitive/stats`
        -   `/api/v1/sensitive/types`
        -   `/api/v1/quality/results`
        -   `/api/v1/quality/stats`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract governance endpoints into handler module:
    -   `app/handlers/governance_handlers.py`
    -   migrated:
        -   `/api/v1/governance/default-rules` (GET/POST)
        -   `/api/v1/governance/default-rules/<rule_code>` (PUT/DELETE)
        -   `/api/v1/governance/rules` (GET/POST)
        -   `/api/v1/governance/rules/<rule_id>` (GET/PUT/DELETE)
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract search/dashboard query endpoints into handler module:
    -   `app/handlers/search_dashboard_handlers.py`
    -   migrated:
        -   `/api/v1/fields/search`
        -   `/api/v1/search/history`
        -   `/api/v1/dashboard/overview`
        -   `/api/v1/dashboard/recent_activities`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract probe-task management endpoints into handler module:
    -   `app/handlers/probe_task_handlers.py`
    -   migrated:
        -   `/api/v1/probe/tasks` (GET/POST)
        -   `/api/v1/probe/tasks/<task_id>` (GET/DELETE)
        -   `/api/v1/probe/tasks/<task_id>/retry`
        -   `/api/v1/probe/tasks/<task_id>/stop`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract code-field probe-task endpoints into handler module:
    -   `app/handlers/code_field_task_handlers.py`
    -   migrated:
        -   `/api/v1/code-field/probe-tasks` (GET/POST)
        -   `/api/v1/code-field/probe-tasks/<task_id>` (GET/DELETE)
        -   `/api/v1/code-field/probe-tasks/<task_id>/retry`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract code-field query endpoints into handler module:
    -   `app/handlers/code_field_query_handlers.py`
    -   migrated:
        -   `/api/v1/code-field/results`
        -   `/api/v1/code-field/results/<result_id>`
        -   `/api/v1/code-field/stats`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract tag-taxonomy endpoints into handler module:
    -   `app/handlers/tag_taxonomy_handlers.py`
    -   migrated:
        -   `/api/v1/tag-taxonomy/items` (GET/POST)
        -   `/api/v1/tag-taxonomy/items/<item_id>` (PUT/DELETE)
        -   `/api/v1/tag-taxonomy/tree`
        -   `/api/v1/tag-taxonomy/summary`
        -   `/api/v1/tag-taxonomy/template`
        -   `/api/v1/tag-taxonomy/import`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract standard-code endpoints into handler module:
    -   `app/handlers/standard_code_handlers.py`
    -   migrated:
        -   `/api/v1/standard-codes/meta`
        -   `/api/v1/standard-codes/template`
        -   `/api/v1/standard-codes/import-excel`
        -   `/api/v1/standard-codes` (GET/POST)
        -   `/api/v1/standard-codes/<code_table_id>` (GET/PUT/DELETE)
        -   `/api/v1/standard-codes/<code_table_id>/items`
        -   `/api/v1/standard-codes/items/batch`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Extract table-level endpoints into handler module:
    -   `app/handlers/table_level_handlers.py`
    -   migrated:
        -   `/api/v1/probe/table-level/ai-backfill/tasks`
        -   `/api/v1/probe/table-level/tasks` (GET/POST)
        -   `/api/v1/probe/table-level-report`
        -   `/api/v1/probe/table-level-report/export`
        -   `/api/v1/probe/table-level-report/analysis`
        -   `/api/v1/probe/table-level-report/drilldown`
    -   keep route decorators and endpoint names in `app/main.py`, forward to handler.
-   Verified with local Anaconda Python:
    -   `D:/Anaconda/python.exe -m py_compile ...`
    -   `D:/Anaconda/python.exe -c "import app.main ..."`
    -   task stop/log smoke check passed.
    -   datasource route smoke checks passed (200/404 behavior retained on key paths).
    -   quality/sensitive route smoke checks passed (404 behavior retained for missing source).
    -   sensitive/quality query route smoke checks passed (200/404 behavior retained on key paths).
    -   governance route smoke checks passed (200/404 behavior retained on key paths).
    -   search/dashboard route smoke checks passed (400/200 behavior retained on key paths).
    -   probe-task route smoke checks passed (400/404/200 behavior retained on key paths).
    -   code-field probe-task route smoke checks passed (400/404/200 behavior retained on key paths).
    -   code-field query route smoke checks passed (200/404 behavior retained on key paths).
    -   tag-taxonomy route smoke checks passed (400/404/200 behavior retained on key paths).
    -   standard-code route smoke checks passed (400/404/200 behavior retained on key paths).
    -   table-level route smoke checks passed (400/200 behavior retained on key paths).
    -   duplicate definition scan rerun:
        -   `tools/detect_duplicate_defs.ps1`
        -   no new duplicates in `app/main.py`/`app/models.py`; existing frontend compatibility overrides unchanged.

### Batch B (Completed)

-   Backend route extraction by domain completed for:
    -   datasource / probe-exec / sensitive-quality-query / governance / search-dashboard / probe-task / code-field-task / code-field-query / tag-taxonomy / standard-codes / table-level.
-   Route decorators and endpoint names remained in `app/main.py` as compatibility forwarders.

### Batch C (Next)

-   Split frontend by feature modules while preserving global API surface used by templates.
-   Keep legacy aliases during migration window.

### Batch D (Next)

-   Add smoke regression checklist/scripts for core endpoints and page flows.
-   Add duplicate-definition gate to daily maintenance workflow.

### Batch E (Completed on 2026-04-10)

-   Added compatible auth + user-management subsystem:
    -   new auth utility: `app/auth_utils.py`
    -   new handler: `app/handlers/user_management_handlers.py`
    -   new models in `app/models.py`:
        -   `SysUser`, `SysRole`, `SysPermission`, `SysUserRole`, `SysRolePermission`, `SysUserScope`, `SysAuthSession`, `SysAuditLog`
    -   new auth/system routes in `app/main.py`:
        -   `/api/v1/auth/*`
        -   `/api/v1/system/*`
    -   added auth context injection in `before_request` with compatibility fallback to `X-User-Id`.
    -   added schema ensure + seed for auth tables and default super-admin role/account.
-   Frontend compatibility additions in `static/js/app.js`:
    -   token storage
    -   automatic bearer injection for API calls
    -   refresh-token based retry on 401
    -   `window.AuthManager` helper.
-   Added documentation:
    -   `docs/05_安全与权限/USER_MANAGEMENT_RBAC.md`
-   Validation:
    -   `D:/Anaconda/python.exe -m py_compile config.py app/models.py app/auth_utils.py app/handlers/user_management_handlers.py app/main.py app/init_db.py`
    -   `D:/Anaconda/python.exe -c "import app.main ..."`
    -   route map includes all new `/api/v1/auth/*` and `/api/v1/system/*` endpoints.

## Validation Checklist

1.  Backend imports pass.
2.  Frontend script loads without syntax/runtime initialization errors.
3.  Core pages open and query normally.
4.  Task creation + list + detail flows unchanged.
