/**
 * 文件智能解析模块 UI
 */
(function () {
    const API = '/api/v1/doc-parse';

    const STATUS_LABELS = {
        PENDING: '待处理', RUNNING: '运行中', SUCCESS: '成功', FAILED: '失败',
        PARTIAL_SUCCESS: '部分成功', CANCELLED: '已取消', UPLOADED: '已上传',
        PARSING: '解析中', EXTRACTING: '抽取中', REVIEWING: '复核中',
        PASS: '通过', WARN: '警告'
    };

    const REVIEW_STATUS_LABELS = {
        PASS: '通过', WARN: '需关注', FAIL: '未通过'
    };

    const ISSUE_TYPE_LABELS = {
        ok: '正常',
        missing_required: '必填缺失',
        missing_extract: '可抽取未填',
        value_wrong: '取值错误',
        value_suspicious: '取值可疑',
        low_confidence: '置信不足',
        template_ok: '模板匹配正常',
        template_wrong: '模板类型错误',
        template_uncertain: '模板匹配存疑',
    };

    const FIELD_GROUP_LABELS = {
        common: '通用',
        specific: '专项',
    };

    function formatFieldGroup(g) {
        if (!g) return '-';
        return FIELD_GROUP_LABELS[g] || esc(g);
    }

    function formatIssueType(t) {
        if (!t) return '-';
        return ISSUE_TYPE_LABELS[t] || esc(t);
    }

    function formatReviewStatus(st) {
        if (!st) return '<span class="text-muted">未复核</span>';
        if (st === '-') return '<span class="text-muted">-</span>';
        return statusBadge(st, REVIEW_STATUS_LABELS);
    }

    let docTaskPollTimer = null;
    let docBatchDetailPollTimer = null;
    let docBatchDetailOpenId = null;
    let docReviewPollTimer = null;
    let docTemplateCache = {};
    let docParseLimits = null;

    function esc(s) {
        if (s == null) return '';
        return String(s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function getAuthHeaders(extra) {
        const headers = Object.assign({}, extra || {});
        const token = window.AuthManager?.getAccessToken?.() || (typeof getAccessToken === 'function' ? getAccessToken() : '');
        if (token) headers.Authorization = `Bearer ${token}`;
        return headers;
    }

    async function docApi(path, options = {}) {
        const url = path.startsWith('http') ? path : `${API}${path}`;
        const headers = getAuthHeaders(options.headers || {});
        if (!(options.body instanceof FormData)) {
            headers['Content-Type'] = headers['Content-Type'] || 'application/json';
        }
        const { signal, ...fetchOpts } = options;
        const resp = await fetch(url, Object.assign({}, fetchOpts, { headers, signal }));
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || (data.code && data.code !== 200)) {
            throw new Error(data.message || `请求失败 (${resp.status})`);
        }
        return data;
    }

    async function docApiWithTimeout(path, options = {}, timeoutMs = 15000) {
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeoutMs);
        try {
            return await docApi(path, Object.assign({}, options, { signal: controller.signal }));
        } catch (e) {
            if (e.name === 'AbortError') throw new Error('请求超时，请检查服务或数据库连接');
            throw e;
        } finally {
            clearTimeout(timer);
        }
    }

    function statusBadge(status, labelMap) {
        const map = {
            PENDING: 'secondary', RUNNING: 'info', SUCCESS: 'success', FAILED: 'danger',
            PARTIAL_SUCCESS: 'warning', CANCELLED: 'secondary', UPLOADED: 'secondary',
            PARSING: 'info', EXTRACTING: 'info', PASS: 'success', WARN: 'warning', FAIL: 'danger'
        };
        const labels = labelMap || STATUS_LABELS;
        const cls = map[status] || 'secondary';
        const label = labels[status] || status || '-';
        return `<span class="badge badge-${cls}" title="${esc(status)}">${esc(label)}</span>`;
    }

    function batchStatsLine(batch) {
        const total = Number(batch.total_files) || 0;
        const ok = Number(batch.success_count) || 0;
        const fail = Number(batch.failed_count) || 0;
        const pending = Number(batch.pending_count);
        const pendingHint = Number.isFinite(pending) && pending > 0 ? `，${pending} 未完成` : '';
        return `${ok}/${total} 成功，${fail} 失败${pendingHint}`;
    }

    function progressBar(pct) {
        const v = Math.max(0, Math.min(100, Number(pct) || 0));
        return `<div class="progress-wrap"><div class="progress-bar" style="width:${v}%"></div><span>${v.toFixed(1)}%</span></div>`;
    }

    function confirmAction(message) {
        return window.confirm(message || '确认执行此操作？');
    }

    function showDocModal(title, html) {
        const hint = '<p class="doc-parse-modal-hint">提示：点击弹窗标题栏可切换全屏显示</p>';
        if (typeof showModal === 'function') {
            showModal(title, hint + html);
        } else {
            alert(title);
        }
    }

    function buildFieldsTable(extracted) {
        const details = extracted?.field_details;
        const grouped = extracted?.fields_grouped || {};
        const rows = [];
        if (Array.isArray(details) && details.length) {
            details.forEach(d => {
                rows.push([d.name || d.code, d.code, d.value ?? '', d.method || '']);
            });
        } else {
            const pushGroup = (title, obj) => {
                if (!obj || typeof obj !== 'object') return;
                Object.entries(obj).forEach(([code, val]) => {
                    rows.push([title ? `${title} / ${code}` : code, code, val ?? '', '']);
                });
            };
            pushGroup('通用', grouped.common);
            pushGroup('专项', grouped.specific);
            if (!rows.length) {
                const flat = extracted?.fields || extracted || {};
                if (flat && typeof flat === 'object' && !Array.isArray(flat)) {
                    Object.entries(flat).forEach(([code, val]) => rows.push([code, code, val ?? '', '']));
                }
            }
        }
        if (!rows.length) return '<p class="text-muted">暂无抽取字段</p>';
        const body = rows.map(r => `<tr><td>${esc(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td><td>${esc(r[3])}</td></tr>`).join('');
        return `<div class="data-table-responsive"><table class="data-table">
            <thead><tr><th>字段名称</th><th>字段编码</th><th>抽取值</th><th>抽取方式</th></tr></thead>
            <tbody>${body}</tbody></table></div>`;
    }

    async function previewOriginalFile(fileId, fileName) {
        showLoading();
        try {
            const resp = await fetch(`${API}/files/${fileId}/download`, { headers: getAuthHeaders() });
            if (!resp.ok) throw new Error('无法加载原文件');
            const blob = await resp.blob();
            const url = URL.createObjectURL(blob);
            const lower = (fileName || '').toLowerCase();
            let inner;
            if (lower.endsWith('.pdf')) {
                inner = `<iframe class="doc-parse-preview-frame" src="${url}"></iframe>`;
            } else if (/\.(png|jpe?g|gif|webp|tiff?)$/.test(lower)) {
                inner = `<div style="text-align:center;"><img src="${url}" style="max-width:100%;max-height:70vh;" alt="preview"></div>`;
            } else {
                inner = `<p>该类型暂不支持内嵌预览，<a href="${url}" download="${esc(fileName)}">点击下载</a>查看。</p>`;
            }
            showDocModal(`原文件预览：${fileName}`, inner);
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    function buildAppendixTableHtml(rows, columns) {
        const cols = columns || [
            ['seq', '序号'], ['section', '条号'], ['identifier', '标识符'],
            ['name', '数据元名称'], ['definition', '定义'], ['english_name', '英文名称'],
            ['data_type', '数据类型'], ['format', '数据格式'],
            ['value_range', '值域'], ['unit', '计量单位'], ['constraint', '约束条件'],
            ['remark', '备注'],
        ];
        if (!rows || !rows.length) {
            return '<p class="text-muted">（无行数据）</p>';
        }
        const head = cols.map((c) => `<th>${esc(c[1])}</th>`).join('');
        const body = rows.map((r) => {
            const cells = r.display_cells || r.cells || r.extracted_cells || {};
            return `<tr>${cols.map((c) => `<td>${esc(cells[c[0]] || '')}</td>`).join('')}</tr>`;
        }).join('');
        return `<div class="data-table-responsive"><table class="data-table doc-appendix-table">
            <thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
    }

    async function viewParseResult(fileId) {
        showLoading();
        try {
            const res = await docApi(`/files/${fileId}`);
            const d = res.data;
            const extracted = d.extracted_fields || {};
            const isTableMode = extracted.extraction_mode === 'table_registry'
                || (d.extracted_tables && (d.extracted_tables.tables || []).length);
            let appendixSection = '';
            if (isTableMode) {
                const tRes = await docApi(`/files/${fileId}/tables`);
                const tables = tRes.data?.tables || [];
                const exportUrl = `/api/v1/doc-parse/files/${fileId}/tables/export`;
                appendixSection = `
                    <h4>附录表格（${tables.length}）</h4>
                    <p><a class="btn btn-xs btn-secondary" href="${exportUrl}" target="_blank" rel="noopener">导出 Excel</a></p>
                    <div class="doc-appendix-table-list">`;
                for (const tbl of tables) {
                    const tid = tbl.table_id;
                    const rowRes = await docApi(`/files/${fileId}/tables/${encodeURIComponent(tid)}/rows?per_page=500`);
                    const rows = rowRes.data?.rows || [];
                    appendixSection += `
                        <div class="doc-appendix-block" style="margin-bottom:16px;">
                            <h5>${esc(tbl.title || tid)} <span class="text-muted">(${rows.length} 行)</span></h5>
                            ${buildAppendixTableHtml(rows)}
                        </div>`;
                }
                appendixSection += '</div>';
            }
            const html = `
                <h4 style="margin-top:0;">${esc(d.original_name)}</h4>
                <p>解析状态：${statusBadge(d.status)} &nbsp; 匹配模板：${esc(d.template_type || d.template_name || d.template_category || '未匹配')}</p>
                ${isTableMode ? appendixSection : ''}
                <h4>${isTableMode ? '文档元字段' : '字段解析结果'}</h4>
                ${buildFieldsTable(extracted)}`;
            showDocModal('解析结果查看', html);
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    async function viewOcrText(fileId, fileName) {
        showLoading();
        try {
            const res = await docApi(`/files/${fileId}`);
            const text = res.data?.ocr_text || '（无 OCR 文本）';
            showDocModal(`OCR 原文：${esc(fileName || '')}`, `
                <pre class="doc-parse-ocr-pre" style="max-height:70vh;">${esc(text)}</pre>`);
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    function buildStructuredFieldsQuery(page, perPage, viewMode) {
        const p = new URLSearchParams();
        p.set('page', String(page || 1));
        const perPageEl = document.getElementById('docResultPerPage');
        const perPageVal = perPage || parseInt(perPageEl?.value || '50', 10);
        p.set('per_page', String(Math.min(500, Math.max(50, perPageVal))));
        const templateId = document.getElementById('docResultTemplateFilter')?.value?.trim() || '';
        const mode = viewMode || (templateId ? 'wide' : 'summary');
        p.set('view_mode', mode);
        const map = [
            ['batch_id', 'docResultBatchFilter'],
            ['template_id', 'docResultTemplateFilter'],
            ['template_category', 'docResultTemplateType'],
            ['filename', 'docResultFileName'],
            ['doc_number', 'docResultDocNumber'],
            ['project_code', 'docResultProjectCode'],
            ['project_name', 'docResultProjectName'],
            ['approval_date', 'docResultApprovalDate'],
            ['field_keyword', 'docResultFieldKeyword'],
            ['status', 'docResultStatusFilter'],
        ];
        map.forEach(([key, elId]) => {
            const v = document.getElementById(elId)?.value?.trim();
            if (v) p.set(key, v);
        });
        return `?${p.toString()}`;
    }

    function renderStructuredFileDetailHtml(detail) {
        const groups = (detail.field_groups || []).map(grp => {
            const rows = (grp.fields || []).map(f => `<tr>
                <td>${esc(f.field_name || f.field_code || '-')}</td>
                <td class="doc-field-value-cell" title="${esc(f.extracted_value || '')}">${reviewFieldCellText(f.extracted_value)}</td>
                <td class="doc-field-value-cell" title="${esc(f.display_value || '')}">${f.is_corrected ? `<span class="text-warning">${reviewFieldCellText(f.display_value)}</span>` : reviewFieldCellText(f.display_value)}</td>
                <td title="${esc(f.title || '')}">${formatReviewStatus(f.review_status || '-')}</td>
            </tr>`).join('');
            return `<h5 style="margin:12px 0 8px;">${esc(grp.group_label || '')}</h5>
                <div class="data-table-responsive"><table class="data-table"><thead><tr>
                    <th>字段名称</th><th>抽取值</th><th>最终值</th><th>复核结论</th>
                </tr></thead><tbody>${rows || '<tr><td colspan="4">无字段</td></tr>'}</tbody></table></div>`;
        }).join('');
        return `<div class="doc-structured-file-detail">
            <div style="margin-bottom:12px;">
                <div><strong>文件：</strong>${esc(detail.file_name || '-')}</div>
                <div><strong>匹配模板：</strong>${esc(detail.template_type || detail.template_name || '-')}</div>
                <div><strong>复核结论：</strong>${formatReviewStatus(detail.overall_review_status || '-')}</div>
            </div>
            ${groups || '<p class="text-muted">暂无结构化字段</p>'}
        </div>`;
    }

    async function openStructuredFileDetail(fileId, fileName) {
        showLoading();
        try {
            const res = await docApi(`/structured-fields/files/${fileId}`);
            showDocModal(`字段详情：${esc(fileName || res.data?.file_name || '')}`, renderStructuredFileDetailHtml(res.data || {}));
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    // ===================== 上传 + 解析任务（合并页） =====================
    function stopBatchDetailPoll() {
        if (docBatchDetailPollTimer) {
            clearInterval(docBatchDetailPollTimer);
            docBatchDetailPollTimer = null;
        }
        docBatchDetailOpenId = null;
    }

    function getSelectedBatchIds(container) {
        const host = container?.querySelector('#docTasksTable');
        if (!host) return [];
        return Array.from(host.querySelectorAll('.doc-batch-check:checked')).map(el => el.value);
    }

    async function batchApiAction(batchId, action, body = '{}') {
        const paths = {
            start: `/batches/${batchId}/start`,
            stop: `/batches/${batchId}/stop`,
            retry: `/batches/${batchId}/retry`,
        };
        const path = paths[action];
        if (!path) throw new Error('未知操作');
        return docApi(path, { method: 'POST', body });
    }

    async function deleteBatchById(batchId, batchName) {
        if (!confirmAction(`确定删除解析批次「${batchName || batchId}」？将同时删除上传文件与解析记录，且不可恢复。`)) return false;
        await docApi(`/batches/${batchId}`, { method: 'DELETE' });
        showNotification('已删除', 'success');
        return true;
    }

    async function startAiReviewForBatch(batchId, batchName) {
        showLoading();
        try {
            await createAndStartAiReview({
                sourceBatchId: batchId,
                reviewName: `复核-${batchName || batchId}`,
            });
            showNotification('AI 复核任务已创建并启动', 'success');
        } finally {
            hideLoading();
        }
    }

    function buildBatchDetailHtml(batch, logs) {
        const files = batch.files || [];
        const inProgress = files.filter(f => f.status === 'PARSING' || f.status === 'EXTRACTING').length;
        const fileRows = files.map(f => {
            const canReview = f.status === 'SUCCESS';
            const tplLabel = esc(f.template_type || f.template_name || f.template_category || '未匹配');
            const confPct = f.template_match_confidence != null
                ? (Number(f.template_match_confidence) * 100).toFixed(0) + '%' : '';
            const tplHint = f.template_match_hint
                ? `<br><small class="${f.need_template ? 'text-danger' : 'text-warning'}">${esc(f.template_match_hint)}${confPct ? ' ' + confPct : ''}</small>`
                : (confPct ? `<br><small class="text-muted">${confPct}</small>` : '');
            return `<tr>
                <td title="${esc(f.original_name)}">${esc(f.original_name)}</td>
                <td>${statusBadge(f.status)}</td>
                <td>${tplLabel}${tplHint}</td>
                <td title="${esc(f.parse_error || '')}">${esc(f.parse_error || '-')}</td>
                <td>${esc(f.update_time || '-')}</td>
                <td class="doc-parse-file-actions">
                    <button type="button" class="btn btn-xs btn-info doc-preview-file" data-id="${esc(f.file_id)}" data-name="${esc(f.original_name)}">预览</button>
                    <button type="button" class="btn btn-xs btn-secondary doc-view-ocr" data-id="${esc(f.file_id)}" data-name="${esc(f.original_name)}">查看OCR</button>
                    <button type="button" class="btn btn-xs btn-secondary doc-view-parse" data-id="${esc(f.file_id)}">查看结果</button>
                    ${canReview ? `<button type="button" class="btn btn-xs btn-warning doc-ai-review-file" data-id="${esc(f.file_id)}" data-name="${esc(f.original_name)}">AI复核</button>` : ''}
                </td>
            </tr>`;
        }).join('');
        const stuckWarn = inProgress && batch.status !== 'RUNNING'
            ? `<p class="text-warning">有 ${inProgress} 个文件仍显示为解析中/抽取中，请点击「重试失败」或刷新后重试。</p>` : '';
        return `
            <div class="doc-parse-batch-detail-meta">
                <div class="meta-item"><strong>批次ID：</strong>${esc(batch.batch_id)}</div>
                <div class="meta-item"><strong>状态：</strong>${statusBadge(batch.status)} ${progressBar(batch.progress_pct)}</div>
                <div class="meta-item"><strong>统计：</strong>${batchStatsLine(batch)}</div>
                <div class="meta-item"><strong>最近解析：</strong>${esc(batch.latest_parse_time || batch.update_time || '-')}</div>
            </div>
            ${stuckWarn}
            <div class="data-table-responsive">
            <table class="data-table"><thead><tr>
                <th>文件</th><th>状态</th><th>模板</th><th>错误信息</th><th>最近解析时间</th><th>操作</th>
            </tr></thead><tbody>${fileRows || '<tr><td colspan="6">无文件</td></tr>'}</tbody></table></div>
            <h4 style="margin-top:12px;">任务日志</h4>
            <pre class="doc-parse-ocr-pre" style="max-height:240px;">${esc(logs || '暂无')}</pre>`;
    }

    function bindBatchDetailEvents(batchId, rootEl) {
        const root = rootEl || document.getElementById('modalBody');
        if (!root) return;
        root.querySelectorAll('.doc-preview-file').forEach(btn => btn.addEventListener('click', () => {
            previewOriginalFile(btn.dataset.id, btn.dataset.name);
        }));
        root.querySelectorAll('.doc-view-ocr').forEach(btn => btn.addEventListener('click', () => {
            viewOcrText(btn.dataset.id, btn.dataset.name);
        }));
        root.querySelectorAll('.doc-view-parse').forEach(btn => btn.addEventListener('click', () => {
            viewParseResult(btn.dataset.id);
        }));
        root.querySelectorAll('.doc-ai-review-file').forEach(btn => btn.addEventListener('click', async () => {
            if (!confirmAction(`对「${btn.dataset.name}」发起 AI 复核？`)) return;
            try {
                showLoading();
                await createAndStartAiReview({
                    sourceBatchId: batchId,
                    fileIds: [btn.dataset.id],
                    reviewName: `复核-${btn.dataset.name}`,
                });
                showNotification('AI 复核任务已创建并启动', 'success');
            } catch (e) {
                showNotification(e.message, 'error');
            } finally {
                hideLoading();
            }
        }));
    }

    async function loadBatchDetailContent(batchId) {
        const res = await docApi(`/batches/${batchId}`);
        const batch = res.data;
        const logRes = await docApi(`/batches/${batchId}/logs`);
        const logs = (logRes.data?.tail || []).slice(-30).join('\n');
        if (batch.files && batch.files.length) {
            const latest = batch.files.reduce((max, f) => {
                const t = f.update_time || '';
                return t > max ? t : max;
            }, '');
            batch.latest_parse_time = latest || batch.update_time || '';
        }
        return { batch, html: buildBatchDetailHtml(batch, logs) };
    }

    async function refreshBatchDetailModal(batchId) {
        const modalBody = document.getElementById('modalBody');
        if (!modalBody || docBatchDetailOpenId !== batchId) return null;
        const { batch, html } = await loadBatchDetailContent(batchId);
        modalBody.innerHTML = `<div class="modal-body-scrollable">${html}</div>`;
        bindBatchDetailEvents(batchId, modalBody);
        return batch;
    }

    async function showBatchDetailModal(batchId) {
        stopBatchDetailPoll();
        docBatchDetailOpenId = batchId;
        showLoading();
        try {
            const { batch, html } = await loadBatchDetailContent(batchId);
            showDocModal(`批次详情：${batch.batch_name || batchId}`, html);
            const modalBody = document.getElementById('modalBody');
            bindBatchDetailEvents(batchId, modalBody);
            if (batch.status === 'RUNNING') {
                docBatchDetailPollTimer = setInterval(async () => {
                    const modal = document.getElementById('modal');
                    if (!modal || (modal.style.display !== 'flex' && !modal.classList.contains('show'))) {
                        stopBatchDetailPoll();
                        return;
                    }
                    if (docBatchDetailOpenId !== batchId) return;
                    try {
                        const refreshed = await refreshBatchDetailModal(batchId);
                        if (refreshed && refreshed.status !== 'RUNNING') stopBatchDetailPoll();
                    } catch (e) { /* ignore poll errors */ }
                }, 3000);
            }
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    async function runBatchActions(container, ids, action, { refreshDetailId } = {}) {
        if (!ids.length) {
            showNotification('请先勾选批次', 'warning');
            return;
        }
        const labels = {
            start: '全部重试',
            stop: '停止',
            retry: '重试失败项',
            delete: '删除',
        };
        if (action !== 'review' && !confirmAction(`确定对选中的 ${ids.length} 个批次执行「${labels[action] || action}」？`)) return;
        showLoading();
        try {
            for (const id of ids) {
                if (action === 'delete') {
                    await docApi(`/batches/${id}`, { method: 'DELETE' });
                } else if (action === 'review') {
                    const row = Array.from(container.querySelectorAll('.doc-batch-check'))
                        .find(c => c.value === id)?.closest('tr');
                    const name = row?.querySelector('.doc-batch-name')?.textContent?.trim() || id;
                    await createAndStartAiReview({ sourceBatchId: id, reviewName: `复核-${name}` });
                } else {
                    await batchApiAction(id, action);
                }
            }
            showNotification('操作已完成', 'success');
            await renderDocBatchList(container);
            if (refreshDetailId && docBatchDetailOpenId === refreshDetailId) {
                await refreshBatchDetailModal(refreshDetailId);
            }
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    async function renderDocBatchList(container, page) {
        const tableHost = container.querySelector('#docTasksTable');
        if (!tableHost) return;
        const currentPage = page || parseInt(tableHost.dataset.page || '1', 10);
        const keyword = container.querySelector('#docBatchKeyword')?.value?.trim() || '';
        const status = container.querySelector('#docBatchStatusFilter')?.value || '';
        let q = `?page=${currentPage}&per_page=30`;
        if (keyword) q += `&keyword=${encodeURIComponent(keyword)}`;
        if (status) q += `&status=${encodeURIComponent(status)}`;
        try {
            const res = await docApi(`/batches${q}`);
            const items = res.data?.items || [];
            const total = res.data?.total || 0;
            const pages = res.data?.pages || 1;
            tableHost.dataset.page = String(currentPage);

            const rows = items.map(b => {
                const canReview = (Number(b.success_count) || 0) > 0 && b.status !== 'RUNNING';
                return `<tr>
                    <td><input type="checkbox" class="doc-batch-check" value="${esc(b.batch_id)}"></td>
                    <td><a href="#" data-batch="${esc(b.batch_id)}" class="doc-batch-link">${esc(b.batch_id)}</a></td>
                    <td class="doc-batch-name">${esc(b.batch_name || '-')}</td>
                    <td>${statusBadge(b.status)}</td>
                    <td>${progressBar(b.progress_pct)}</td>
                    <td>${batchStatsLine(b)}</td>
                    <td>${esc(b.create_time || '')}</td>
                    <td>${esc(b.latest_parse_time || '-')}</td>
                    <td class="doc-parse-file-actions">
                        ${b.status === 'RUNNING' ? '' : `<button type="button" class="btn btn-xs btn-primary doc-start" data-id="${esc(b.batch_id)}" data-name="${esc(b.batch_name || b.batch_id)}">全部重试</button>`}
                        ${b.status === 'RUNNING' ? `<button type="button" class="btn btn-xs btn-warning doc-stop" data-id="${esc(b.batch_id)}" data-name="${esc(b.batch_name || b.batch_id)}">停止</button>` : ''}
                        <button type="button" class="btn btn-xs btn-secondary doc-retry" data-id="${esc(b.batch_id)}" data-name="${esc(b.batch_name || b.batch_id)}">重试失败</button>
                        ${canReview ? `<button type="button" class="btn btn-xs btn-warning doc-batch-review" data-id="${esc(b.batch_id)}" data-name="${esc(b.batch_name || b.batch_id)}">AI复核</button>` : ''}
                        <button type="button" class="btn btn-xs btn-danger doc-delete-batch" data-id="${esc(b.batch_id)}" data-name="${esc(b.batch_name || b.batch_id)}">删除</button>
                    </td>
                </tr>`;
            }).join('');

            tableHost.innerHTML = `
                <div class="doc-parse-batch-toolbar">
                    <span class="toolbar-label">批量操作：</span>
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-all-start">全部重试</button>
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-all-stop">停止</button>
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-all-retry">重试失败</button>
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-all-review">AI复核</button>
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-all-delete">删除</button>
                    <label style="margin-left:8px;font-size:13px;cursor:pointer;">
                        <input type="checkbox" id="docBatchSelectAll" style="margin-right:4px;">全选本页
                    </label>
                </div>
                <div class="toolbar-row"><span class="pagination-info">共 ${total} 个批次</span></div>
                <div class="data-table-responsive">
                <table class="data-table"><thead><tr>
                    <th style="width:36px;"></th>
                    <th>批次ID</th><th>名称</th><th>状态</th><th>进度</th><th>统计</th>
                    <th>创建时间</th><th>最近解析时间</th><th>操作</th>
                </tr></thead><tbody>${rows || '<tr><td colspan="9">暂无解析任务</td></tr>'}</tbody></table></div>
                ${pages > 1 ? `<div class="pagination">
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-page" data-p="${currentPage - 1}" ${currentPage <= 1 ? 'disabled' : ''}>上一页</button>
                    <span class="page-info">第 ${currentPage} / ${pages} 页</span>
                    <button type="button" class="btn btn-secondary btn-sm doc-batch-page" data-p="${currentPage + 1}" ${currentPage >= pages ? 'disabled' : ''}>下一页</button>
                </div>` : ''}`;

            tableHost.querySelector('#docBatchSelectAll')?.addEventListener('change', (e) => {
                tableHost.querySelectorAll('.doc-batch-check').forEach(cb => { cb.checked = e.target.checked; });
            });

            tableHost.querySelector('.doc-batch-all-start')?.addEventListener('click', () => {
                runBatchActions(container, getSelectedBatchIds(container), 'start');
            });
            tableHost.querySelector('.doc-batch-all-stop')?.addEventListener('click', () => {
                runBatchActions(container, getSelectedBatchIds(container), 'stop');
            });
            tableHost.querySelector('.doc-batch-all-retry')?.addEventListener('click', () => {
                runBatchActions(container, getSelectedBatchIds(container), 'retry');
            });
            tableHost.querySelector('.doc-batch-all-review')?.addEventListener('click', () => {
                runBatchActions(container, getSelectedBatchIds(container), 'review');
            });
            tableHost.querySelector('.doc-batch-all-delete')?.addEventListener('click', () => {
                runBatchActions(container, getSelectedBatchIds(container), 'delete');
            });

            tableHost.querySelectorAll('.doc-start').forEach(btn => btn.addEventListener('click', async () => {
                if (!confirmAction(`确定对批次「${btn.dataset.name}」执行全部重试？`)) return;
                try {
                    await batchApiAction(btn.dataset.id, 'start');
                    showNotification('已全部重试启动', 'success');
                    renderDocBatchList(container, currentPage);
                } catch (e) { showNotification(e.message, 'error'); }
            }));
            tableHost.querySelectorAll('.doc-stop').forEach(btn => btn.addEventListener('click', async () => {
                if (!confirmAction(`确定停止批次「${btn.dataset.name}」？`)) return;
                try {
                    await batchApiAction(btn.dataset.id, 'stop');
                    renderDocBatchList(container, currentPage);
                } catch (e) { showNotification(e.message, 'error'); }
            }));
            tableHost.querySelectorAll('.doc-retry').forEach(btn => btn.addEventListener('click', async () => {
                if (!confirmAction(`确定重试批次「${btn.dataset.name}」中的失败文件？`)) return;
                try {
                    await batchApiAction(btn.dataset.id, 'retry');
                    showNotification('重试已启动', 'success');
                    renderDocBatchList(container, currentPage);
                } catch (e) { showNotification(e.message, 'error'); }
            }));
            tableHost.querySelectorAll('.doc-delete-batch').forEach(btn => btn.addEventListener('click', async () => {
                try {
                    const ok = await deleteBatchById(btn.dataset.id, btn.dataset.name);
                    if (ok) renderDocBatchList(container, currentPage);
                } catch (e) { showNotification(e.message, 'error'); }
            }));
            tableHost.querySelectorAll('.doc-batch-review').forEach(btn => btn.addEventListener('click', async () => {
                try {
                    await startAiReviewForBatch(btn.dataset.id, btn.dataset.name);
                } catch (e) {
                    showNotification(e.message, 'error');
                }
            }));
            tableHost.querySelectorAll('.doc-batch-link').forEach(a => a.addEventListener('click', async (e) => {
                e.preventDefault();
                await showBatchDetailModal(a.dataset.batch);
            }));
            tableHost.querySelectorAll('.doc-batch-page').forEach(b => b.addEventListener('click', () => {
                if (!b.disabled) renderDocBatchList(container, parseInt(b.dataset.p, 10));
            }));

            if (docTaskPollTimer) clearInterval(docTaskPollTimer);
            if (items.some(b => b.status === 'RUNNING')) {
                docTaskPollTimer = setInterval(() => renderDocBatchList(container, currentPage), 4000);
            }
        } catch (err) {
            tableHost.innerHTML = `<p class="text-danger">${esc(err.message)}</p>`;
        }
    }

    async function loadDocParseLimits() {
        if (docParseLimits) return docParseLimits;
        try {
            const res = await docApi('/limits');
            docParseLimits = res.data || {};
        } catch (e) {
            docParseLimits = {
                max_file_mb: 50,
                max_files_per_batch: 100,
                max_review_files_per_batch: 100,
                max_request_mb: 1024,
            };
        }
        return docParseLimits;
    }

    function validateBatchFiles(fileList, limits) {
        const lim = limits || docParseLimits || {};
        const maxFiles = lim.max_files_per_batch || 100;
        const maxFileMb = lim.max_file_mb || 50;
        const maxRequestMb = lim.max_request_mb || 1024;
        const list = Array.from(fileList || []);
        if (!list.length) {
            return { ok: false, message: '请选择文件' };
        }
        if (list.length > maxFiles) {
            return {
                ok: false,
                message: `单次最多 ${maxFiles} 个文件（当前 ${list.length} 个），请分批上传`,
            };
        }
        let totalBytes = 0;
        for (const f of list) {
            const mb = (f.size || 0) / (1024 * 1024);
            if (mb > maxFileMb) {
                return {
                    ok: false,
                    message: `「${f.name}」超过单文件上限 ${maxFileMb}MB（约 ${mb.toFixed(1)}MB）`,
                };
            }
            totalBytes += f.size || 0;
        }
        const totalMb = totalBytes / (1024 * 1024);
        if (totalMb > maxRequestMb) {
            return {
                ok: false,
                message: `本次选中约 ${totalMb.toFixed(0)}MB，超过单次请求上限 ${maxRequestMb}MB，请减少文件数或分批上传`,
            };
        }
        return { ok: true, totalMb: totalMb.toFixed(1), count: list.length };
    }

    async function createAndStartAiReview({ sourceBatchId, fileIds, reviewName }) {
        const body = {
            review_name: reviewName || `复核-${sourceBatchId || '单文件'}-${new Date().toISOString().slice(0, 16).replace('T', ' ')}`,
        };
        if (sourceBatchId) body.source_batch_id = sourceBatchId;
        if (fileIds && fileIds.length) body.file_ids = fileIds;
        await docApi('/review-batches', { method: 'POST', body: JSON.stringify(body) });
    }

    window.loadDocParseUploadPage = async function (container) {
        if (docTaskPollTimer) { clearInterval(docTaskPollTimer); docTaskPollTimer = null; }
        stopBatchDetailPoll();
        container.innerHTML = `
            <div class="page-header"><h2>文件上传与解析</h2></div>
            <div class="doc-parse-upload-layout">
                <div class="card doc-parse-upload-card">
                    <h3 class="doc-parse-card-title"><i class="fas fa-cloud-upload-alt"></i> 上传并创建解析批次</h3>
                    <div class="doc-parse-form-grid">
                        <div class="form-group"><label>批次名称</label>
                            <input id="docBatchName" class="form-control" placeholder="可选，默认自动生成"></div>
                        <div class="form-group"><label>默认模板（可选）</label>
                            <select id="docBatchTemplate" class="form-control">
                                <option value="">自动匹配模板</option>
                            </select></div>
                        <div class="form-group doc-parse-form-span2"><label>选择文件（pdf/doc/docx/ppt/pptx/图片/zip，可多选）</label>
                            <input id="docBatchFiles" type="file" multiple class="form-control"
                                accept=".pdf,.doc,.docx,.ppt,.pptx,.png,.jpg,.jpeg,.tiff,.tif,.zip"></div>
                    </div>
                    <p id="docParseLimitsHint" class="doc-parse-modal-hint text-muted"></p>
                    <p id="docBatchFilesSummary" class="doc-parse-modal-hint"></p>
                    <div class="doc-parse-upload-actions">
                        <button type="button" class="btn btn-primary" id="btnDocCreateBatch"><i class="fas fa-upload"></i> 上传并创建批次</button>
                        <button type="button" class="btn btn-secondary" id="btnDocCreateAndStart">
                            <i class="fas fa-play"></i> 上传并立即解析</button>
                    </div>
                </div>
                <div id="docUploadResult"></div>

                <div class="doc-parse-tasks-panel doc-parse-section" style="margin-top:0;padding-top:0;border-top:0;">
                    <div class="doc-parse-section-title">
                        <span><i class="fas fa-tasks"></i> 解析任务列表</span>
                        <button type="button" class="btn btn-secondary btn-sm" id="btnDocRefreshTasks"><i class="fas fa-sync"></i> 刷新</button>
                    </div>
                    <div class="filter-bar" style="margin-bottom:10px;flex-wrap:wrap;gap:8px;">
                        <input id="docBatchKeyword" class="form-control" placeholder="批次ID/名称" style="width:180px;">
                        <select id="docBatchStatusFilter" class="form-control" style="width:140px;">
                            <option value="">全部状态</option>
                            <option value="PENDING">待处理</option>
                            <option value="RUNNING">运行中</option>
                            <option value="SUCCESS">成功</option>
                            <option value="PARTIAL_SUCCESS">部分成功</option>
                            <option value="FAILED">失败</option>
                            <option value="CANCELLED">已取消</option>
                        </select>
                        <button type="button" class="btn btn-secondary btn-sm" id="btnDocBatchSearch"><i class="fas fa-search"></i> 查询</button>
                        <button type="button" class="btn btn-secondary btn-sm" id="btnDocBatchReset">重置</button>
                    </div>
                    <div id="docTasksTable" data-page="1"></div>
                </div>
            </div>
        `;

        async function submit(startAfter) {
            const files = document.getElementById('docBatchFiles')?.files;
            const limits = await loadDocParseLimits();
            const check = validateBatchFiles(files, limits);
            if (!check.ok) {
                showNotification(check.message, 'warning');
                return;
            }
            const fd = new FormData();
            fd.append('batch_name', document.getElementById('docBatchName')?.value || '');
            const tpl = document.getElementById('docBatchTemplate')?.value;
            if (tpl) fd.append('template_id', tpl);
            for (const f of files) fd.append('files', f);
            showLoading();
            try {
                const res = await docApi('/batches', { method: 'POST', body: fd, headers: {} });
                const batch = res.data;
                document.getElementById('docUploadResult').innerHTML = `
                    <div class="card" style="padding:12px;">批次已创建：<strong>${esc(batch.batch_id)}</strong>，共 ${batch.total_files} 个文件</div>`;
                if (startAfter) {
                    await docApi(`/batches/${batch.batch_id}/start`, { method: 'POST', body: '{}' });
                    showNotification('解析任务已启动', 'success');
                } else {
                    showNotification('批次创建成功', 'success');
                }
                await renderDocBatchList(container, 1);
                await showBatchDetailModal(batch.batch_id);
            } catch (err) {
                showNotification(err.message, 'error');
            } finally {
                hideLoading();
            }
        }

        container.querySelector('#btnDocCreateBatch')?.addEventListener('click', () => submit(false));
        container.querySelector('#btnDocCreateAndStart')?.addEventListener('click', () => submit(true));
        container.querySelector('#btnDocRefreshTasks')?.addEventListener('click', () => renderDocBatchList(container));
        container.querySelector('#btnDocBatchSearch')?.addEventListener('click', () => renderDocBatchList(container, 1));
        container.querySelector('#btnDocBatchReset')?.addEventListener('click', () => {
            const kw = document.getElementById('docBatchKeyword');
            const st = document.getElementById('docBatchStatusFilter');
            if (kw) kw.value = '';
            if (st) st.value = '';
            renderDocBatchList(container, 1);
        });
        container.querySelector('#docBatchKeyword')?.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') renderDocBatchList(container, 1);
        });

        const limits = await loadDocParseLimits();
        const hintEl = document.getElementById('docParseLimitsHint');
        if (hintEl) {
            hintEl.textContent = (
                `上传限制：单次最多 ${limits.max_files_per_batch} 个文件，单文件 ≤ ${limits.max_file_mb}MB，`
                + `整次请求 ≤ ${limits.max_request_mb}MB；解析并发 ${limits.parse_max_workers}，`
                + `AI 复核按文件分别调用模型（并发 ${limits.review_max_workers}，超时 ${limits.review_timeout_sec}s）。`
            );
        }
        const fileInput = document.getElementById('docBatchFiles');
        const summaryEl = document.getElementById('docBatchFilesSummary');
        const refreshFileSummary = () => {
            if (!summaryEl || !fileInput?.files) return;
            const check = validateBatchFiles(fileInput.files, limits);
            if (!fileInput.files.length) {
                summaryEl.textContent = '';
                summaryEl.className = 'doc-parse-modal-hint';
                return;
            }
            summaryEl.textContent = check.ok
                ? `已选 ${check.count} 个文件，合计约 ${check.totalMb}MB`
                : check.message;
            summaryEl.className = check.ok ? 'doc-parse-modal-hint' : 'doc-parse-modal-hint text-warning';
        };
        fileInput?.addEventListener('change', refreshFileSummary);

        try {
            const res = await docApiWithTimeout('/templates?per_page=100&status=ACTIVE', {}, 15000);
            const templates = res.data?.items || [];
            templates.forEach(t => { docTemplateCache[t.template_id] = t; });
            const sel = document.getElementById('docBatchTemplate');
            if (sel) {
                sel.innerHTML = '<option value="">自动匹配模板</option>' + templates.map(t =>
                    `<option value="${esc(t.template_id)}">${esc(t.template_name)} (${esc(t.category || t.template_code)})</option>`
                ).join('');
            }
        } catch (e) {
            const sel = document.getElementById('docBatchTemplate');
            if (sel) sel.innerHTML = '<option value="">自动匹配模板（列表加载失败）</option>';
        }

        await renderDocBatchList(container);
    };

    window.loadDocParseTasksPage = window.loadDocParseUploadPage;

    // ===================== 模板管理 =====================
    function renderTemplateFormHtml(mode, data) {
        const t = data || {};
        const schema = t.field_schema || {};
        const rules = t.extraction_rules || { fields: {} };
        const keywords = Array.isArray(t.keywords) ? t.keywords.join(', ') : (t.keywords || '');
        const isEdit = mode === 'edit';
        return `
            <div class="doc-tpl-form-grid">
                <div class="form-group"><label>模板编码 *</label>
                    <input id="tplCode" class="form-control" value="${esc(t.template_code || '')}" ${isEdit ? 'readonly' : ''} placeholder="如 project_proposal_reply"></div>
                <div class="form-group"><label>模板名称 *</label>
                    <input id="tplName" class="form-control" value="${esc(t.template_name || '')}"></div>
                <div class="form-group"><label>文档类别</label>
                    <input id="tplCategory" class="form-control" value="${esc(t.category || '')}"></div>
                <div class="form-group"><label>显示标签</label>
                    <input id="tplLabel" class="form-control" value="${esc(schema.label || '')}"></div>
                <div class="form-group"><label>状态</label>
                    <select id="tplStatus" class="form-control">
                        <option value="ACTIVE" ${t.status === 'ACTIVE' ? 'selected' : ''}>启用</option>
                        <option value="INACTIVE" ${t.status === 'INACTIVE' ? 'selected' : ''}>停用</option>
                    </select></div>
                <div class="form-group"><label>版本号</label>
                    <input id="tplVersion" type="number" class="form-control" value="${t.version || schema.schema_version || 1}"></div>
                <div class="form-group" style="grid-column:1/-1;"><label>匹配关键词（逗号分隔）</label>
                    <input id="tplKeywords" class="form-control" value="${esc(keywords)}"></div>
                <div class="form-group" style="grid-column:1/-1;"><label>说明</label>
                    <textarea id="tplDescription" class="form-control" rows="2">${esc(t.description || '')}</textarea></div>
                <div class="form-group" style="grid-column:1/-1;"><label>AI 复核 Prompt（用于「AI复核纠正」，留空则使用系统默认）</label>
                    <textarea id="tplReviewPrompt" class="form-control" rows="6" placeholder="可定义输出 JSON 格式与审核规则...">${esc(t.review_prompt || '')}</textarea></div>
                <div class="form-group" style="grid-column:1/-1;"><label>字段 Schema JSON</label>
                    <textarea id="tplSchemaJson" class="form-control" rows="12">${esc(JSON.stringify(schema, null, 2))}</textarea></div>
                <div class="form-group" style="grid-column:1/-1;"><label>抽取规则 JSON</label>
                    <textarea id="tplRulesJson" class="form-control" rows="8">${esc(JSON.stringify(rules, null, 2))}</textarea></div>
            </div>
            <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
                ${isEdit ? '' : '<button type="button" class="btn btn-secondary btn-sm" id="btnLoadProposalPreset">加载「项目建议书批复」预置</button>'}
                <button type="button" class="btn btn-primary" id="btnSaveTemplateForm">${isEdit ? '保存修改' : '创建模板'}</button>
                <button type="button" class="btn btn-secondary btn-sm" id="btnCancelTemplateForm">取消</button>
            </div>`;
    }

    function collectTemplateFormPayload() {
        const schema = JSON.parse(document.getElementById('tplSchemaJson').value || '{}');
        const rules = JSON.parse(document.getElementById('tplRulesJson').value || '{}');
        const labelInput = document.getElementById('tplLabel')?.value?.trim();
        if (labelInput && typeof schema === 'object' && !Array.isArray(schema)) schema.label = labelInput;
        return {
            template_code: document.getElementById('tplCode').value.trim(),
            template_name: document.getElementById('tplName').value.trim(),
            category: document.getElementById('tplCategory').value.trim(),
            status: document.getElementById('tplStatus').value,
            version: parseInt(document.getElementById('tplVersion').value, 10) || 1,
            description: document.getElementById('tplDescription').value.trim(),
            keywords: document.getElementById('tplKeywords').value.split(',').map(s => s.trim()).filter(Boolean),
            review_prompt: document.getElementById('tplReviewPrompt').value.trim(),
            field_schema: schema,
            extraction_rules: rules,
        };
    }

    const PROJECT_PROPOSAL_PRESET_SCHEMA = {
        label: '项目建议书批复', schema_version: 2,
        common: {
            doc_number: { type: 'string', required: true, label: '批复文号' },
            doc_title: { type: 'string', required: true, label: '文件标题' },
            issuing_unit: { type: 'string', required: true, label: '发文单位' },
            approval_date: { type: 'date', required: true, label: '批复日期' },
            recipient: { type: 'string', required: true, label: '主送单位' },
            project_code: { type: 'string', required: false, label: '项目代码' },
            project_name: { type: 'string', required: true, label: '项目名称' },
            project_unit: { type: 'string', required: true, label: '项目单位' },
            cc_units: { type: 'list[string]', required: false, label: '抄送单位' }
        },
        specific: {
            suggested_scale: { type: 'string', required: false, label: '建议建设规模' },
            estimated_investment: { type: 'decimal', required: false, label: '估算总投资（万元）' },
            compilation_unit: { type: 'string', required: false, label: '编制单位' },
            construction_period: { type: 'string', required: false, label: '预计建设工期' },
            main_content: { type: 'text', required: false, label: '主要建设内容' },
            is_approval_agreed: { type: 'string', required: false, label: '是否同意批复事项' },
            total_investment: { type: 'decimal', required: false, label: '项目总投资' },
            fund_sources: { type: 'text', required: false, label: '资金来源' },
            construction_location: { type: 'string', required: false, label: '项目建设地点' },
            next_stage_requirements: { type: 'text', required: false, label: '下一阶段工作要求' },
            validity_period: { type: 'string', required: false, label: '批复有效期限' },
            publication_date: { type: 'date', required: false, label: '批复印发日期' }
        }
    };

    function openTemplateEditor(mode, data, templateId) {
        const title = mode === 'edit' ? `编辑模板：${data?.template_name || ''}` : '新建模板';
        showDocModal(title, renderTemplateFormHtml(mode, data));

        document.getElementById('btnCancelTemplateForm')?.addEventListener('click', () => {
            if (typeof closeModal === 'function') closeModal();
        });

        document.getElementById('btnLoadProposalPreset')?.addEventListener('click', async () => {
            document.getElementById('tplCode').value = 'project_proposal_reply';
            document.getElementById('tplName').value = '项目建议书批复';
            document.getElementById('tplCategory').value = '项目建议书批复';
            document.getElementById('tplLabel').value = '项目建议书批复';
            document.getElementById('tplVersion').value = '2';
            document.getElementById('tplKeywords').value = '项目建议书, 建议书, 批复, 项目建议书批复';
            document.getElementById('tplDescription').value = '项目建议书批复模板（Schema v2）';
            document.getElementById('tplSchemaJson').value = JSON.stringify(PROJECT_PROPOSAL_PRESET_SCHEMA, null, 2);
            try {
                const res = await docApi('/templates/import-preset/project_proposal_reply', { method: 'POST', body: '{}' });
                if (res.data?.extraction_rules) {
                    document.getElementById('tplRulesJson').value = JSON.stringify(res.data.extraction_rules, null, 2);
                }
            } catch (e) { /* ignore */ }
            showNotification('已填充预置结构', 'info');
        });

        document.getElementById('btnSaveTemplateForm')?.addEventListener('click', async () => {
            try {
                const payload = collectTemplateFormPayload();
                if (!payload.template_code || !payload.template_name) {
                    showNotification('模板编码和名称不能为空', 'warning');
                    return;
                }
                if (mode === 'edit' && templateId) {
                    await docApi(`/templates/${templateId}`, { method: 'PUT', body: JSON.stringify(payload) });
                } else {
                    await docApi('/templates', { method: 'POST', body: JSON.stringify(payload) });
                }
                showNotification('已保存', 'success');
                if (typeof closeModal === 'function') closeModal();
                window.__docTplListRefresh?.();
            } catch (e) { showNotification(e.message, 'error'); }
        });
    }

    window.loadDocParseTemplatesPage = async function (container) {
        container.innerHTML = `
            <div class="page-header"><h2>解析模板管理</h2>
                <button type="button" class="btn btn-primary btn-sm" id="btnDocNewTemplate">新建模板</button>
                <button type="button" class="btn btn-secondary btn-sm" id="btnImportProposalTpl">导入/更新「项目建议书批复」</button>
            </div>
            <div class="filter-bar" style="margin-bottom:12px;">
                <input id="tplKeywordFilter" class="form-control" placeholder="搜索模板名称/编码" style="max-width:280px;">
                <select id="tplStatusFilter" class="form-control" style="max-width:140px;">
                    <option value="">全部状态</option><option value="ACTIVE">启用</option><option value="INACTIVE">停用</option>
                </select>
                <button type="button" class="btn btn-secondary btn-sm" id="btnTplSearch"><i class="fas fa-search"></i> 查询</button>
            </div>
            <div id="docTemplatesList"></div>
        `;

        async function loadList() {
            const kw = document.getElementById('tplKeywordFilter')?.value?.trim() || '';
            const st = document.getElementById('tplStatusFilter')?.value || '';
            let q = '?per_page=50';
            if (kw) q += `&keyword=${encodeURIComponent(kw)}`;
            if (st) q += `&status=${encodeURIComponent(st)}`;
            const res = await docApi(`/templates${q}`);
            const items = res.data?.items || [];
            items.forEach(t => { docTemplateCache[t.template_id] = t; });
            document.getElementById('docTemplatesList').innerHTML = `
                <div class="data-table-responsive"><table class="data-table"><thead><tr>
                    <th>模板编码</th><th>模板名称</th><th>类别</th><th>状态</th><th>版本</th><th>字段数</th><th>操作</th>
                </tr></thead><tbody>
                ${items.map(t => {
                    const fs = t.field_schema || {};
                    const cnt = (fs.fields && fs.fields.length) ||
                        (Object.keys(fs.common || {}).length + Object.keys(fs.specific || {}).length);
                    return `<tr>
                        <td>${esc(t.template_code)}</td><td>${esc(t.template_name)}</td><td>${esc(t.category || '')}</td>
                        <td>${t.status === 'ACTIVE' ? '启用' : '停用'}</td><td>${t.version}</td><td>${cnt}</td>
                        <td class="doc-parse-file-actions">
                            <button type="button" class="btn btn-xs btn-secondary doc-edit-tpl" data-id="${esc(t.template_id)}">编辑</button>
                            <button type="button" class="btn btn-xs btn-danger doc-del-tpl" data-id="${esc(t.template_id)}" data-name="${esc(t.template_name)}">删除</button>
                        </td></tr>`;
                }).join('') || '<tr><td colspan="7">暂无模板</td></tr>'}
                </tbody></table></div>`;

            container.querySelectorAll('.doc-edit-tpl').forEach(btn => btn.addEventListener('click', async () => {
                const res = await docApi(`/templates/${btn.dataset.id}`);
                openTemplateEditor('edit', res.data, btn.dataset.id);
            }));
            container.querySelectorAll('.doc-del-tpl').forEach(btn => btn.addEventListener('click', async () => {
                if (!confirmAction(`确定删除模板「${btn.dataset.name}」？`)) return;
                try {
                    await docApi(`/templates/${btn.dataset.id}`, { method: 'DELETE' });
                    showNotification('已删除', 'success');
                    loadList();
                } catch (e) { showNotification(e.message, 'error'); }
            }));
        }
        window.__docTplListRefresh = loadList;

        container.querySelector('#btnDocNewTemplate')?.addEventListener('click', () => openTemplateEditor('create', {}));
        container.querySelector('#btnTplSearch')?.addEventListener('click', loadList);
        container.querySelector('#btnImportProposalTpl')?.addEventListener('click', async () => {
            showLoading();
            try {
                await docApi('/templates/import-preset/project_proposal_reply', { method: 'POST', body: '{}' });
                showNotification('已导入/更新', 'success');
                loadList();
            } catch (e) { showNotification(e.message, 'error'); }
            finally { hideLoading(); }
        });
        await loadList();
    };

    // ===================== 结构化结果（紧凑列表 + 模板宽表） =====================
    window.loadDocParseResultsPage = async function (container) {
        container.innerHTML = `
            <div class="page-header"><h2>结构化解析结果</h2>
                <span class="text-muted" style="font-size:13px;margin-left:8px;">默认紧凑浏览；选择匹配模板后可展开字段宽表</span>
                <button type="button" class="btn btn-secondary btn-sm" id="btnDocExportXlsx" style="margin-left:12px;"><i class="fas fa-file-excel"></i> 导出 Excel</button>
            </div>
            <div id="docResultStats" class="stats-grid" style="margin-bottom:16px;"></div>
            <div class="card" style="padding:12px 16px;margin-bottom:12px;">
                <p class="doc-parse-modal-hint" style="margin:0 0 8px;">提示：未选模板时以固定通用字段紧凑浏览；选择「匹配模板」后可查看该模板完整字段宽表（列来自模板 Schema）。</p>
                <div class="filter-bar" style="flex-wrap:wrap;gap:8px;">
                    <input id="docResultBatchFilter" class="form-control" placeholder="解析批次ID" style="width:160px;">
                    <select id="docResultTemplateFilter" class="form-control" style="width:200px;">
                        <option value="">全部匹配模板</option>
                    </select>
                    <input id="docResultTemplateType" class="form-control" placeholder="匹配模板类型" style="width:160px;">
                    <input id="docResultDocNumber" class="form-control" placeholder="批复文号" style="width:160px;">
                    <input id="docResultProjectCode" class="form-control" placeholder="项目代码" style="width:140px;">
                    <input id="docResultProjectName" class="form-control" placeholder="项目名称" style="width:160px;">
                    <input id="docResultApprovalDate" class="form-control" placeholder="批复日期" style="width:130px;">
                    <input id="docResultFileName" class="form-control" placeholder="文件名称" style="width:160px;">
                    <input id="docResultFieldKeyword" class="form-control" placeholder="字段名称/结果值" style="width:160px;">
                    <select id="docResultStatusFilter" class="form-control" style="width:120px;">
                        <option value="SUCCESS">解析成功</option>
                        <option value="">全部状态</option>
                        <option value="FAILED">解析失败</option>
                    </select>
                    <button type="button" class="btn btn-secondary btn-sm" id="btnDocFilterResults"><i class="fas fa-search"></i> 查询</button>
                    <button type="button" class="btn btn-secondary btn-sm" id="btnDocResetResults">重置</button>
                    <select id="docResultPerPage" class="form-control" style="width:110px;" title="每页条数">
                        <option value="50" selected>50条/页</option>
                        <option value="100">100条/页</option>
                        <option value="200">200条/页</option>
                        <option value="500">500条/页</option>
                    </select>
                </div>
            </div>
            <div id="docResultViewHint" class="doc-structured-view-hint"></div>
            <div id="docResultsTable" class="data-list" data-page="1" data-per-page="50"></div>
        `;

        function currentViewMode() {
            const templateId = document.getElementById('docResultTemplateFilter')?.value?.trim() || '';
            return templateId ? 'wide' : 'summary';
        }

        function updateViewHint(data) {
            const hint = document.getElementById('docResultViewHint');
            if (!hint) return;
            const mode = data?.view_mode || currentViewMode();
            if (mode === 'wide') {
                const tplName = data?.template_name
                    || document.getElementById('docResultTemplateFilter')?.selectedOptions?.[0]?.textContent
                    || '当前模板';
                hint.innerHTML = `<div class="doc-structured-wide-banner"><i class="fas fa-table"></i> 已按模板「${esc(tplName)}」展示通用/专项字段宽表；切换模板可查看其他类型字段。</div>`;
            } else {
                hint.innerHTML = `<div class="doc-structured-summary-banner"><i class="fas fa-list"></i> 紧凑列表模式：固定展示通用字段摘要。请选择「匹配模板」以展开完整字段宽表。</div>`;
            }
        }

        async function loadTemplateOptions() {
            try {
                const res = await docApi('/templates?per_page=100&status=ACTIVE');
                const items = res.data?.items || [];
                const sel = document.getElementById('docResultTemplateFilter');
                if (!sel) return;
                sel.innerHTML = '<option value="">全部匹配模板</option>' + items.map(t =>
                    `<option value="${esc(t.template_id)}">${esc(t.template_name)}（${esc(t.category || t.template_code)}）</option>`
                ).join('');
            } catch (e) { /* ignore */ }
        }

        async function loadStats() {
            try {
                const q = buildStructuredFieldsQuery(1, 1);
                const res = await docApi(`/structured-fields/stats${q}`);
                const s = res.data || {};
                document.getElementById('docResultStats').innerHTML = `
                    <div class="stat-card"><div class="stat-value">${s.file_count || 0}</div><div class="stat-label">文件数</div></div>
                    <div class="stat-card"><div class="stat-value">${s.field_rows || 0}</div><div class="stat-label">字段记录数</div></div>
                    <div class="stat-card"><div class="stat-value">${s.reviewed_file_count || 0}</div><div class="stat-label">已复核文件</div></div>
                    <div class="stat-card"><div class="stat-value" style="color:#faad14;">${s.corrected_field_count || 0}</div><div class="stat-label">建议纠正字段</div></div>`;
            } catch (e) {
                document.getElementById('docResultStats').innerHTML = '';
            }
        }

        function buildStructuredColumnGroups(fieldColumnGroups, fieldColumns) {
            if (fieldColumnGroups && fieldColumnGroups.length) return fieldColumnGroups;
            if (!fieldColumns || !fieldColumns.length) return [];
            const common = [];
            const tableCols = [];
            const specific = [];
            fieldColumns.forEach(col => {
                const g = (col.field_group || '').trim();
                if (g === '通用' || col.sort_group === 0) common.push(col);
                else if (g === '附录数据元' || col.sort_group === 1) tableCols.push(col);
                else specific.push(col);
            });
            const groups = [];
            if (common.length) groups.push({ group_key: 'common', group_label: '通用字段', columns: common });
            if (tableCols.length) groups.push({ group_key: 'table', group_label: '附录数据元', columns: tableCols });
            if (specific.length) groups.push({ group_key: 'specific', group_label: '专项字段', columns: specific });
            return groups;
        }

        function buildStructuredTableHead(groups) {
            let row1 = '<th class="doc-structured-sticky doc-structured-sticky-1" rowspan="2">文件名称</th>';
            row1 += '<th class="doc-head-fixed" rowspan="2">复核结论</th>';
            let row2 = '';
            (groups || []).forEach(grp => {
                const cols = grp.columns || [];
                if (!cols.length) return;
                const headCls = grp.group_key === 'common' ? 'doc-head-common'
                    : (grp.group_key === 'table' ? 'doc-head-table' : 'doc-head-specific');
                row1 += `<th colspan="${cols.length}" class="${headCls}">${esc(grp.group_label || '')}</th>`;
                cols.forEach(col => {
                    row2 += `<th class="doc-structured-th-field ${headCls}">${esc(col.field_name || col.field_code || '')}</th>`;
                });
            });
            row1 += '<th class="doc-head-fixed" rowspan="2">最近解析时间</th>';
            row1 += '<th class="doc-head-fixed" rowspan="2">最近AI复核时间</th>';
            row1 += '<th class="doc-head-fixed" rowspan="2">操作</th>';
            return `<thead><tr>${row1}</tr>${row2 ? `<tr>${row2}</tr>` : ''}</thead>`;
        }

        function structuredRowActionsHtml(fileId, fileName) {
            return `<td class="doc-structured-cell-actions">
                <button type="button" class="btn btn-xs btn-info doc-res-preview" data-id="${esc(fileId)}" data-name="${esc(fileName)}">预览</button>
                <button type="button" class="btn btn-xs btn-secondary doc-res-detail" data-id="${esc(fileId)}" data-name="${esc(fileName)}">字段详情</button>
                <button type="button" class="btn btn-xs btn-secondary doc-res-ocr" data-id="${esc(fileId)}" data-name="${esc(fileName)}">OCR</button>
            </td>`;
        }

        function bindStructuredResultRowActions(host) {
            host.querySelectorAll('.doc-res-preview').forEach(b => b.addEventListener('click', () => previewOriginalFile(b.dataset.id, b.dataset.name)));
            host.querySelectorAll('.doc-res-ocr').forEach(b => b.addEventListener('click', () => viewOcrText(b.dataset.id, b.dataset.name)));
            host.querySelectorAll('.doc-res-detail').forEach(b => b.addEventListener('click', () => openStructuredFileDetail(b.dataset.id, b.dataset.name)));
            host.querySelectorAll('.doc-res-page').forEach(b => b.addEventListener('click', () => {
                if (!b.disabled) loadResults(parseInt(b.dataset.p, 10));
            }));
        }

        function renderStructuredPagination(total, currentPage, pages, perPage) {
            if (pages <= 1) return '';
            return `<div class="pagination">
                <button type="button" class="btn btn-secondary btn-sm doc-res-page" data-p="${currentPage - 1}" ${currentPage <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${currentPage} / ${pages} 页（每页 ${perPage} 条）</span>
                <button type="button" class="btn btn-secondary btn-sm doc-res-page" data-p="${currentPage + 1}" ${currentPage >= pages ? 'disabled' : ''}>下一页</button>
            </div>`;
        }

        function buildStructuredDataCells(groups, fv, ft) {
            let html = '';
            (groups || []).forEach(grp => {
                const colCls = grp.group_key === 'common' ? 'doc-col-common'
                    : (grp.group_key === 'table' ? 'doc-col-table' : 'doc-col-specific');
                (grp.columns || []).forEach(col => {
                    const val = (fv || {})[col.key];
                    const title = (ft || {})[col.key] || val;
                    html += structuredCellHtml(val, title, `doc-structured-cell-dynamic ${colCls}`);
                });
            });
            return html;
        }

        function countStructuredColumns(groups) {
            let n = 5;
            (groups || []).forEach(g => { n += (g.columns || []).length; });
            return n;
        }

        function structuredCellHtml(text, title, extraClass) {
            const s = (text == null || String(text).trim() === '') ? '-' : String(text);
            const t = (title != null && String(title).trim() !== '') ? String(title) : s;
            const cls = extraClass ? ` doc-structured-cell ${extraClass}` : ' doc-structured-cell';
            return `<td class="${cls.trim()}" title="${esc(t)}"><div class="doc-structured-cell-inner">${esc(s)}</div></td>`;
        }

        function structuredCellHtmlRaw(innerHtml, title, extraClass) {
            const t = title != null ? String(title) : '';
            const cls = extraClass ? ` doc-structured-cell ${extraClass}` : ' doc-structured-cell';
            return `<td class="${cls.trim()}" title="${esc(t)}"><div class="doc-structured-cell-inner">${innerHtml}</div></td>`;
        }

        function renderStructuredSummaryTable(items, total, currentPage, pages, perPage) {
            const rows = (items || []).map(r => `<tr>
                <td class="doc-structured-cell-sticky doc-structured-sticky-1" title="${esc(r.file_name || '')}">${esc(r.file_name || '-')}</td>
                <td title="${esc(r.template_type || '')}">${esc(r.template_type || '-')}</td>
                <td title="${esc(r.doc_number || '')}">${esc(r.doc_number || '-')}</td>
                <td title="${esc(r.project_code || '')}">${esc(r.project_code || '-')}</td>
                <td title="${esc(r.project_name || '')}">${esc(r.project_name || '-')}</td>
                <td>${esc(r.approval_date || '-')}</td>
                <td>${formatReviewStatus(r.overall_review_status || '')}</td>
                <td>${esc(r.latest_parse_time || '-')}</td>
                <td>${esc(r.latest_review_time || '-')}</td>
                ${structuredRowActionsHtml(r.file_id, r.file_name)}
            </tr>`).join('');
            return `
                <div class="toolbar-row"><span class="pagination-info">共 ${total} 个文件（紧凑列表）</span></div>
                <div class="doc-structured-summary-wrap"><table class="data-table doc-structured-summary-table">
                    <thead><tr>
                        <th class="doc-structured-sticky doc-structured-sticky-1">文件名称</th>
                        <th>匹配模板类型</th><th>批复文号</th><th>项目代码</th><th>项目名称</th><th>批复日期</th>
                        <th>复核结论</th><th>最近解析时间</th><th>最近AI复核时间</th><th>操作</th>
                    </tr></thead>
                    <tbody>${rows || '<tr><td colspan="10">暂无数据</td></tr>'}</tbody>
                </table></div>
                ${renderStructuredPagination(total, currentPage, pages, perPage)}`;
        }

        async function loadResults(page) {
            const host = document.getElementById('docResultsTable');
            const perPageEl = document.getElementById('docResultPerPage');
            const perPage = parseInt(perPageEl?.value || host?.dataset?.perPage || '50', 10);
            if (host) host.dataset.perPage = String(perPage);
            const currentPage = page || 1;
            const viewMode = currentViewMode();
            const q = buildStructuredFieldsQuery(currentPage, perPage, viewMode);

            host.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
            try {
                const res = await docApi(`/structured-fields${q}`);
                const data = res.data || {};
                const items = data.items || [];
                const total = data.total || 0;
                const pages = data.pages || 1;
                host.dataset.page = String(currentPage);
                updateViewHint(data);

                if ((data.view_mode || viewMode) === 'summary') {
                    host.innerHTML = renderStructuredSummaryTable(items, total, currentPage, pages, perPage);
                } else {
                    const fieldColumns = data.field_columns || [];
                    const columnGroups = buildStructuredColumnGroups(data.field_column_groups, fieldColumns);
                    const tableHead = buildStructuredTableHead(columnGroups);
                    const colCount = countStructuredColumns(columnGroups);
                    const rows = items.map(r => {
                        const fv = r.field_values || {};
                        const ft = r.field_titles || {};
                        const dynamicCells = buildStructuredDataCells(columnGroups, fv, ft);
                        const reviewSt = r.overall_review_status || '';
                        return `<tr>
                            ${structuredCellHtml(r.file_name, r.file_name, 'doc-structured-cell-sticky doc-structured-sticky-1 doc-col-fixed')}
                            ${structuredCellHtmlRaw(formatReviewStatus(reviewSt), reviewSt, 'doc-col-fixed')}
                            ${dynamicCells}
                            ${structuredCellHtml(r.latest_parse_time || '-', null, 'doc-col-fixed')}
                            ${structuredCellHtml(r.latest_review_time || '-', null, 'doc-col-fixed')}
                            ${structuredRowActionsHtml(r.file_id, r.file_name)}
                        </tr>`;
                    }).join('');
                    host.innerHTML = `
                        <div class="toolbar-row"><span class="pagination-info">共 ${total} 个文件（模板宽表）</span></div>
                        <div class="doc-structured-report-wrap"><table class="data-table doc-structured-table">${tableHead}<tbody>${rows || `<tr><td colspan="${colCount}">暂无数据</td></tr>`}</tbody></table></div>
                        ${renderStructuredPagination(total, currentPage, pages, perPage)}`;
                }

                bindStructuredResultRowActions(host);
            } catch (e) {
                host.innerHTML = `<div class="empty-state"><p>${esc(e.message || '加载失败')}</p></div>`;
                showNotification(e.message || '加载失败', 'error');
            }
        }

        async function downloadExport() {
            const templateId = document.getElementById('docResultTemplateFilter')?.value?.trim() || '';
            if (!templateId) {
                const ok = confirm('未选择匹配模板，将导出紧凑列表（通用字段）。专项字段请先选择模板后再导出。是否继续？');
                if (!ok) return;
            }
            const q = buildStructuredFieldsQuery(1, 1);
            const resp = await fetch(`${API}/structured-fields/export${q}`, { headers: getAuthHeaders() });
            if (!resp.ok) {
                let msg = '导出失败';
                try {
                    const err = await resp.json();
                    msg = err.message || msg;
                } catch (_) { /* ignore */ }
                throw new Error(msg);
            }
            const blob = await resp.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = templateId ? '结构化字段结果.xlsx' : '结构化结果摘要.xlsx';
            a.click();
            URL.revokeObjectURL(url);
        }

        container.querySelector('#btnDocFilterResults')?.addEventListener('click', async () => {
            await loadStats();
            await loadResults(1);
        });
        container.querySelector('#btnDocResetResults')?.addEventListener('click', async () => {
            ['docResultBatchFilter', 'docResultTemplateFilter', 'docResultTemplateType', 'docResultDocNumber',
                'docResultProjectCode', 'docResultProjectName', 'docResultApprovalDate', 'docResultFileName',
                'docResultFieldKeyword'].forEach(id => {
                const el = document.getElementById(id);
                if (el) el.value = '';
            });
            const st = document.getElementById('docResultStatusFilter');
            if (st) st.value = 'SUCCESS';
            const pp = document.getElementById('docResultPerPage');
            if (pp) pp.value = '50';
            await loadStats();
            await loadResults(1);
        });
        container.querySelector('#docResultTemplateFilter')?.addEventListener('change', () => loadResults(1));
        container.querySelector('#docResultPerPage')?.addEventListener('change', () => loadResults(1));
        container.querySelector('#btnDocExportXlsx')?.addEventListener('click', async () => {
            try { await downloadExport(); showNotification('导出成功', 'success'); }
            catch (e) { showNotification(e.message, 'error'); }
        });

        await loadTemplateOptions();
        updateViewHint({ view_mode: 'summary' });
        await loadStats();
        await loadResults(1);
    };

    // ===================== AI 复核纠正 =====================
    function reviewFieldCellText(val, maxLen = 48) {
        const s = val == null ? '' : String(val).trim();
        if (!s) return '-';
        return esc(s.length > maxLen ? s.slice(0, maxLen) + '…' : s);
    }

    function reviewFileStats(r) {
        const reviews = r.field_reviews || [];
        let corrected = 0;
        let issue = 0;
        reviews.forEach(fr => {
            if (fr.is_corrected) corrected += 1;
            const st = fr.field_status || '';
            const it = fr.issue_type || '';
            if (st === 'FAIL' || st === 'WARN' || (it && it !== 'ok' && it !== 'template_ok')) issue += 1;
        });
        return { fieldCount: reviews.length, corrected, issue };
    }

    /** 复核异常（review_error）或字段未通过摘要，供列表/详情展示 */
    function reviewFailureSummary(r) {
        const err = (r.review_error || '').trim();
        if (err) {
            return { kind: 'exception', text: err, short: err.length > 60 ? err.slice(0, 60) + '…' : err };
        }
        const reviews = r.field_reviews || [];
        const bad = reviews.filter(fr => {
            const st = (fr.field_status || '').toUpperCase();
            const it = fr.issue_type || '';
            return st === 'FAIL' || st === 'WARN' || (it && it !== 'ok' && it !== 'template_ok');
        });
        const overall = (r.overall_status || '').toUpperCase();
        if (bad.length && (overall === 'FAIL' || overall === 'WARN')) {
            const parts = bad.slice(0, 4).map(fr => {
                const label = fr.name || fr.code || '-';
                const issue = formatIssueType(fr.issue_type);
                return `${label}(${issue})`;
            });
            const text = `共 ${bad.length} 个问题字段：${parts.join('；')}${bad.length > 4 ? '…' : ''}`;
            return { kind: 'field', text, short: text.length > 72 ? text.slice(0, 72) + '…' : text };
        }
        return { kind: 'none', text: '', short: '-' };
    }

    function renderReviewFileFieldDetail(r, fileNameMap) {
        const origFields = r.original_fields || {};
        const correctedMap = r.corrected_fields || {};
        const reviews = (r.field_reviews || []).map(fr => {
            const isTpl = fr.is_template_review || fr.code === '_template_match';
            const fieldName = fr.name || fr.field_name || (isTpl ? '匹配模板类型' : fr.code);
            const nameCell = isTpl
                ? esc(fieldName)
                : (fieldName !== fr.code
                    ? `${esc(fieldName)}<br><small class="text-muted">${esc(fr.code)}</small>`
                    : esc(fieldName));
            const extracted = isTpl
                ? (fr.original_value || fr.original_template_type || '-')
                : (fr.original_value != null && String(fr.original_value).trim() !== ''
                    ? fr.original_value
                    : (origFields[fr.code] != null ? origFields[fr.code] : ''));
            let correctedVal = '';
            if (isTpl) {
                correctedVal = fr.corrected_template_type || fr.corrected_value || '';
            } else if (fr.corrected_value != null && String(fr.corrected_value).trim() !== '') {
                correctedVal = fr.corrected_value;
            } else if (correctedMap[fr.code] != null) {
                correctedVal = correctedMap[fr.code];
            }
            const reasonText = [fr.reason, fr.evidence].filter(Boolean).join('；');
            return `<tr>
                <td>${nameCell}</td>
                <td class="doc-field-value-cell" title="${esc(extracted)}">${reviewFieldCellText(extracted)}</td>
                <td class="doc-field-value-cell" title="${esc(correctedVal)}">${fr.is_corrected ? `<span class="text-warning">${reviewFieldCellText(correctedVal)}</span>` : reviewFieldCellText(correctedVal)}</td>
                <td>${formatReviewStatus(fr.field_status || '-')}</td>
                <td>${formatIssueType(fr.issue_type)}</td>
                <td>${fr.confidence != null ? (Number(fr.confidence) * 100).toFixed(0) + '%' : '-'}</td>
                <td>${fr.is_reasonable ? '合理' : '存疑'}</td>
                <td>${fr.is_corrected ? '是' : '否'}</td>
                <td title="${esc(reasonText)}">${esc(reasonText.length > 80 ? reasonText.slice(0, 80) + '…' : reasonText || '-')}</td></tr>`;
        }).join('');
        const fname = fileNameMap[r.file_id] || r.file_id;
        const failSum = reviewFailureSummary(r);
        const failBanner = failSum.kind === 'exception'
            ? `<p class="text-danger"><strong>复核执行异常：</strong>${esc(failSum.text)}</p>`
            : (failSum.kind === 'field'
                ? `<p class="text-warning"><strong>复核未通过（字段问题）：</strong>${esc(failSum.text)}</p>`
                : '');
        const tableCellCount = (r.field_reviews || []).filter(fr => String(fr.code || '').startsWith('table:')).length;
        const tableHint = tableCellCount
            ? `<p class="text-muted" style="margin:0 0 8px;">附录数据元单元格复核明细 ${tableCellCount} 项（含抽取值、纠正值、字段结论与说明）</p>`
            : '';
        return `<div class="doc-review-file-detail-inner">
            <h4 style="margin:0 0 8px;">${esc(fname)} ${statusBadge(r.overall_status, REVIEW_STATUS_LABELS)}
                <small class="text-muted">整体置信度 ${r.overall_confidence != null ? (Number(r.overall_confidence) * 100).toFixed(0) + '%' : '-'}</small></h4>
            ${failBanner}
            ${tableHint}
            <div class="data-table-responsive"><table class="data-table"><thead><tr>
                <th>字段名称</th><th>抽取值</th><th>纠正值</th><th>字段结论</th><th>问题类型</th><th>置信度</th><th>合理性</th><th>是否纠正</th><th>说明</th>
            </tr></thead><tbody>${reviews || '<tr><td colspan="9">无字段明细</td></tr>'}</tbody></table></div>
        </div>`;
    }

    function renderReviewFileSummaryTable(batch) {
        const results = batch.results || [];
        if (!results.length) return '<p>暂无复核结果</p>';
        const fileNameMap = batch._file_names || {};
        const fileTemplateMap = batch._file_templates || {};
        const rows = results.map((r, idx) => {
            const fname = fileNameMap[r.file_id] || r.file_id;
            const tpl = fileTemplateMap[r.file_id] || '-';
            const st = reviewFileStats(r);
            const failSum = reviewFailureSummary(r);
            let errHint = '<span class="text-muted">-</span>';
            if (failSum.kind === 'exception') {
                errHint = `<span class="text-danger" title="${esc(failSum.text)}">执行异常</span>`;
            } else if (failSum.kind === 'field') {
                errHint = `<span class="text-warning" title="${esc(failSum.text)}">字段未通过</span>`;
            }
            return `<tr class="doc-review-file-row" data-file-idx="${idx}">
                <td class="doc-review-fname-cell" title="${esc(fname)}">${esc(fname)}</td>
                <td>${esc(tpl)}</td>
                <td>${formatReviewStatus(r.overall_status || '-')}</td>
                <td>${r.overall_confidence != null ? (Number(r.overall_confidence) * 100).toFixed(0) + '%' : '-'}</td>
                <td>${st.fieldCount}</td>
                <td>${st.corrected ? `<span class="text-warning">${st.corrected}</span>` : '0'}</td>
                <td>${st.issue ? `<span class="text-danger">${st.issue}</span>` : '0'}</td>
                <td>${errHint}</td>
                <td><button type="button" class="btn btn-xs btn-info doc-review-file-drill" data-file-idx="${idx}">查看字段</button></td>
            </tr>`;
        }).join('');
        return `<p class="text-muted" style="margin:0 0 8px;">点击「查看字段」或文件名，下钻查看该文件的字段级复核明细。</p>
            <div class="data-table-responsive"><table class="data-table doc-review-file-summary-table"><thead><tr>
                <th>文件名</th><th>模板类型</th><th>文件结论</th><th>整体置信度</th><th>字段数</th>
                <th>建议纠正</th><th>问题字段</th><th>异常/说明</th><th>操作</th>
            </tr></thead><tbody>${rows}</tbody></table></div>
            <div id="docReviewFileDetailPanel" class="doc-review-file-detail-panel" style="display:none;margin-top:16px;padding-top:12px;border-top:1px solid #eee;">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
                    <strong>字段级复核明细</strong>
                    <button type="button" class="btn btn-xs btn-secondary" id="docReviewFileDetailBack">返回文件列表</button>
                </div>
                <div id="docReviewFileDetailContent"></div>
            </div>`;
    }

    function bindReviewDetailDrill(batch) {
        const host = document.getElementById('modalBody');
        if (!host) return;
        const results = batch.results || [];
        const fileNameMap = batch._file_names || {};
        const panel = host.querySelector('#docReviewFileDetailPanel');
        const content = host.querySelector('#docReviewFileDetailContent');
        const backBtn = host.querySelector('#docReviewFileDetailBack');
        if (!panel || !content) return;

        const hidePanel = () => {
            panel.style.display = 'none';
            content.innerHTML = '';
            host.querySelectorAll('.doc-review-file-row').forEach(tr => tr.classList.remove('doc-review-file-row-active'));
        };

        const showFileDetail = (idx) => {
            const r = results[idx];
            if (!r) return;
            host.querySelectorAll('.doc-review-file-row').forEach(tr => {
                tr.classList.toggle('doc-review-file-row-active', Number(tr.dataset.fileIdx) === idx);
            });
            content.innerHTML = renderReviewFileFieldDetail(r, fileNameMap);
            panel.style.display = 'block';
            panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        };

        host.querySelectorAll('.doc-review-file-drill').forEach(btn => {
            btn.addEventListener('click', (e) => {
                e.stopPropagation();
                showFileDetail(Number(btn.dataset.fileIdx));
            });
        });
        host.querySelectorAll('.doc-review-fname-cell').forEach(cell => {
            cell.addEventListener('click', () => {
                const tr = cell.closest('.doc-review-file-row');
                if (tr) showFileDetail(Number(tr.dataset.fileIdx));
            });
            cell.style.cursor = 'pointer';
            cell.style.color = '#1890ff';
        });
        if (backBtn) backBtn.addEventListener('click', hidePanel);
    }

    async function showReviewDetail(reviewBatchId) {
        showLoading();
        try {
            const res = await docApi(`/review-batches/${reviewBatchId}`);
            const batch = res.data;
            if (batch.source_batch_id) {
                try {
                    const br = await docApi(`/batches/${batch.source_batch_id}`);
                    (br.data?.files || []).forEach(f => {
                        batch._file_names = batch._file_names || {};
                        batch._file_names[f.file_id] = f.original_name;
                        batch._file_templates = batch._file_templates || {};
                        batch._file_templates[f.file_id] = f.template_type || f.template_name || '未匹配';
                    });
                } catch (e) { /* ignore */ }
                (batch.results || []).forEach(r => {
                    if (r.file_id && batch._file_names && !batch._file_names[r.file_id]) {
                        batch._file_names[r.file_id] = r.file_id;
                    }
                });
            }
            const logRes = await docApi(`/review-batches/${reviewBatchId}/logs`);
            const logs = (logRes.data?.tail || []).slice(-20).join('\n');
            const summaryHtml = renderReviewFileSummaryTable(batch);
            showDocModal(`复核任务详情：${batch.review_name || reviewBatchId}`, `
                <p>任务ID：${esc(batch.review_batch_id)} &nbsp; 源批次：${esc(batch.source_batch_id || '-')}
                &nbsp; 状态：${statusBadge(batch.status)} ${progressBar(batch.progress_pct)}</p>
                <p>统计：${batch.success_count}/${batch.total_files} 完成</p>
                <h4>文件复核结果</h4>
                ${summaryHtml}
                <h4 style="margin-top:20px;">任务日志</h4>
                <pre class="doc-parse-ocr-pre" style="max-height:160px;">${esc(logs || '暂无')}</pre>`);
            setTimeout(() => bindReviewDetailDrill(batch), 120);
        } catch (e) {
            showNotification(e.message, 'error');
        } finally {
            hideLoading();
        }
    }

    window.loadDocParseReviewPage = async function (container) {
        if (docReviewPollTimer) { clearInterval(docReviewPollTimer); docReviewPollTimer = null; }
        container.innerHTML = `
            <div class="page-header"><h2>AI 复核与纠正</h2></div>
            <div class="doc-parse-upload-layout doc-parse-review-layout">
                <div class="card doc-parse-upload-card">
                    <h3 class="doc-parse-card-title"><i class="fas fa-robot"></i> 创建复核任务</h3>
                    <div class="doc-parse-form-grid">
                        <div class="form-group"><label>源解析批次 ID</label>
                            <input id="docReviewBatchId" class="form-control" placeholder="对已解析成功的文件发起复核"></div>
                        <div class="form-group"><label>任务名称（可选）</label>
                            <input id="docReviewName" class="form-control" placeholder="默认自动生成"></div>
                    </div>
                    <div class="doc-parse-upload-actions">
                        <button type="button" class="btn btn-primary" id="btnStartReview"><i class="fas fa-play"></i> 创建并启动复核</button>
                    </div>
                </div>
                <div class="doc-parse-tasks-panel">
                    <div class="doc-parse-section-title">
                        <span><i class="fas fa-list"></i> 复核任务列表</span>
                    </div>
                    <div class="filter-bar" style="margin-bottom:10px;flex-wrap:wrap;gap:8px;">
                        <input id="docReviewKeyword" class="form-control" placeholder="任务ID/名称" style="width:180px;">
                        <input id="docReviewSourceBatch" class="form-control" placeholder="源批次ID" style="width:160px;">
                        <select id="docReviewStatusFilter" class="form-control" style="width:140px;">
                            <option value="">全部状态</option>
                            <option value="RUNNING">运行中</option>
                            <option value="SUCCESS">成功</option>
                            <option value="PARTIAL_SUCCESS">部分成功</option>
                            <option value="FAILED">失败</option>
                            <option value="CANCELLED">已取消</option>
                        </select>
                        <button type="button" class="btn btn-secondary btn-sm" id="btnReviewSearch"><i class="fas fa-search"></i> 查询</button>
                        <button type="button" class="btn btn-secondary btn-sm" id="btnReviewRefresh"><i class="fas fa-sync"></i> 刷新</button>
                    </div>
                    <div id="docReviewTasks" class="data-list" data-page="1" data-per-page="20"></div>
                </div>
            </div>
        `;

        async function loadReviews(page) {
            const host = document.getElementById('docReviewTasks');
            const currentPage = page || 1;
            const kw = document.getElementById('docReviewKeyword')?.value?.trim() || '';
            const src = document.getElementById('docReviewSourceBatch')?.value?.trim() || '';
            const st = document.getElementById('docReviewStatusFilter')?.value || '';
            let q = `?page=${currentPage}&per_page=20`;
            if (kw) q += `&keyword=${encodeURIComponent(kw)}`;
            if (src) q += `&source_batch_id=${encodeURIComponent(src)}`;
            if (st) q += `&status=${encodeURIComponent(st)}`;

            const res = await docApi(`/review-batches${q}`);
            const items = res.data?.items || [];
            const total = res.data?.total || 0;
            const pages = res.data?.pages || 1;
            let hasRunning = false;

            const rows = items.map(r => {
                if (r.status === 'RUNNING') hasRunning = true;
                const canRetry = ['SUCCESS', 'PARTIAL_SUCCESS', 'FAILED', 'CANCELLED'].includes(r.status);
                return `<tr>
                    <td>${esc(r.review_batch_id)}</td>
                    <td>${esc(r.review_name || '')}</td>
                    <td>${esc(r.source_batch_id || '-')}</td>
                    <td>${statusBadge(r.status)}</td>
                    <td>${progressBar(r.progress_pct)}</td>
                    <td>${r.success_count}/${r.total_files}</td>
                    <td>${esc(r.create_time || '')}</td>
                    <td class="doc-parse-file-actions">
                        <button type="button" class="btn btn-xs btn-info doc-review-detail" data-id="${esc(r.review_batch_id)}">详情</button>
                        ${r.status === 'RUNNING' ? `<button type="button" class="btn btn-xs btn-warning doc-review-stop" data-id="${esc(r.review_batch_id)}">停止</button>` : ''}
                        ${canRetry ? `<button type="button" class="btn btn-xs btn-primary doc-review-retry" data-id="${esc(r.review_batch_id)}">重新复核</button>` : ''}
                        <button type="button" class="btn btn-xs btn-danger doc-review-delete" data-id="${esc(r.review_batch_id)}" data-name="${esc(r.review_name || r.review_batch_id)}">删除</button>
                    </td></tr>`;
            }).join('');

            host.innerHTML = `
                <div class="toolbar-row"><span class="pagination-info">共 ${total} 条</span></div>
                <div class="data-table-responsive"><table class="data-table"><thead><tr>
                    <th>任务ID</th><th>任务名称</th><th>源解析批次</th><th>状态</th><th>进度</th><th>完成数</th><th>创建时间</th><th>操作</th>
                </tr></thead><tbody>${rows || '<tr><td colspan="8">暂无复核任务</td></tr>'}</tbody></table></div>
                ${pages > 1 ? `<div class="pagination">
                    <button type="button" class="btn btn-secondary btn-sm doc-review-page" data-p="${currentPage - 1}" ${currentPage <= 1 ? 'disabled' : ''}>上一页</button>
                    <span>第 ${currentPage}/${pages} 页</span>
                    <button type="button" class="btn btn-secondary btn-sm doc-review-page" data-p="${currentPage + 1}" ${currentPage >= pages ? 'disabled' : ''}>下一页</button>
                </div>` : ''}`;

            host.querySelectorAll('.doc-review-detail').forEach(b => b.addEventListener('click', () => showReviewDetail(b.dataset.id)));
            host.querySelectorAll('.doc-review-stop').forEach(b => b.addEventListener('click', async () => {
                await docApi(`/review-batches/${b.dataset.id}/stop`, { method: 'POST', body: '{}' });
                showNotification('已请求停止', 'info');
                loadReviews(currentPage);
            }));
            host.querySelectorAll('.doc-review-retry').forEach(b => b.addEventListener('click', async () => {
                if (!confirmAction('确定重新复核？将清除该任务已有复核结果并重新执行。')) return;
                try {
                    await docApi(`/review-batches/${b.dataset.id}/retry`, { method: 'POST', body: '{}' });
                    showNotification('重新复核已启动', 'success');
                    loadReviews(currentPage);
                } catch (e) { showNotification(e.message, 'error'); }
            }));
            host.querySelectorAll('.doc-review-delete').forEach(b => b.addEventListener('click', async () => {
                if (!confirmAction(`确定删除复核任务「${b.dataset.name}」？`)) return;
                try {
                    await docApi(`/review-batches/${b.dataset.id}`, { method: 'DELETE' });
                    showNotification('已删除', 'success');
                    loadReviews(currentPage);
                } catch (e) { showNotification(e.message, 'error'); }
            }));
            host.querySelectorAll('.doc-review-page').forEach(b => b.addEventListener('click', () => {
                if (!b.disabled) loadReviews(parseInt(b.dataset.p, 10));
            }));

            if (docReviewPollTimer) clearInterval(docReviewPollTimer);
            if (hasRunning) {
                docReviewPollTimer = setInterval(() => loadReviews(currentPage), 4000);
            }
        }

        container.querySelector('#btnStartReview')?.addEventListener('click', async () => {
            const bid = document.getElementById('docReviewBatchId')?.value?.trim();
            if (!bid) { showNotification('请输入源解析批次 ID', 'warning'); return; }
            const name = document.getElementById('docReviewName')?.value?.trim() || `复核-${bid}`;
            const limits = await loadDocParseLimits();
            try {
                const br = await docApi(`/batches/${bid}`);
                const successCount = (br.data?.files || []).filter(f => f.status === 'SUCCESS').length;
                const maxReview = limits.max_review_files_per_batch || 100;
                if (successCount > maxReview) {
                    showNotification(
                        `该批次成功解析 ${successCount} 个文件，超过单次复核上限 ${maxReview}，请分批指定 file_ids`,
                        'warning',
                    );
                    return;
                }
                await docApi('/review-batches', {
                    method: 'POST',
                    body: JSON.stringify({ source_batch_id: bid, review_name: name }),
                });
                showNotification('复核任务已创建', 'success');
                loadReviews(1);
            } catch (e) { showNotification(e.message, 'error'); }
        });
        container.querySelector('#btnReviewSearch')?.addEventListener('click', () => loadReviews(1));
        container.querySelector('#btnReviewRefresh')?.addEventListener('click', () => loadReviews(1));

        await loadReviews(1);
    };

    window.ensureDocParseNav = function () {
        const navMenu = document.querySelector('.nav-menu');
        if (!navMenu || document.getElementById('nav-doc-parse')) return;
        const systemNav = document.getElementById('nav-system-mgmt');
        const html = `
            <li class="nav-group" id="nav-doc-parse">
                <div class="nav-group-title">
                    <i class="fas fa-file-alt"></i>
                    <span>文件智能解析</span>
                </div>
                <ul class="nav-submenu">
                    <li class="nav-item" data-page="doc-parse-upload"><i class="fas fa-upload"></i><span>文件上传与解析</span></li>
                    <li class="nav-item" data-page="doc-parse-templates"><i class="fas fa-layer-group"></i><span>模板管理</span></li>
                    <li class="nav-item" data-page="doc-parse-results"><i class="fas fa-table"></i><span>结构化结果</span></li>
                    <li class="nav-item" data-page="doc-parse-review"><i class="fas fa-robot"></i><span>AI复核纠正</span></li>
                </ul>
            </li>`;
        if (systemNav) systemNav.insertAdjacentHTML('beforebegin', html);
        else navMenu.insertAdjacentHTML('beforeend', html);
        document.querySelectorAll('#nav-doc-parse .nav-item').forEach(item => {
            item.addEventListener('click', function () {
                const page = this.getAttribute('data-page');
                if (page) openTab(page);
            });
        });
    };
})();
