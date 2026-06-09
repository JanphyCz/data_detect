const API_BASE = '/api/v1';
let openTabs = [];
let activeTab = null;
let pageContents = {};
let pageStates = {};
let pageFirstLoaded = {};
let uiEnhancementQueued = false;

function scheduleUiEnhancements() {
    if (uiEnhancementQueued) return;
    uiEnhancementQueued = true;

    const run = () => {
        uiEnhancementQueued = false;
        ensurePageRefreshButtons(activeTab);
        ensureModalHeaderControls();
    };

    if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
        window.requestAnimationFrame(run);
    } else {
        setTimeout(run, 0);
    }
}

function initUiEnhancementObservers() {
    // Avoid global DOM observers to prevent recursive UI updates.
    // We trigger enhancements explicitly after page/modal rendering.
    scheduleUiEnhancements();
}

function ensurePageRefreshButtons(targetPageId) {
    const pageId = targetPageId || activeTab;
    if (!pageId) return;

    const tabPane = document.getElementById(`tab-${pageId}`);
    if (!tabPane) return;

    tabPane.querySelectorAll('.page-header').forEach(header => {
        let actions = header.querySelector('.page-actions');
        if (!actions) {
            actions = document.createElement('div');
            actions.className = 'page-actions';

            Array.from(header.children).forEach(child => {
                if (child === actions) return;
                if (child.matches && child.matches('h1, h2, h3, .page-title')) return;
                actions.appendChild(child);
            });

            header.appendChild(actions);
        }

        if (!actions.querySelector('.page-refresh-btn')) {
            const refreshBtn = document.createElement('button');
            refreshBtn.type = 'button';
            refreshBtn.className = 'btn btn-secondary page-refresh-btn';
            refreshBtn.title = '刷新当前页面';
            refreshBtn.innerHTML = '<i class="fas fa-rotate-right"></i> 刷新';
            refreshBtn.addEventListener('click', () => refreshCurrentPage(pageId));
            refreshBtn.title = '刷新页面';
            refreshBtn.innerHTML = '<i class="fas fa-rotate-right"></i> 刷新页面';
            actions.appendChild(refreshBtn);
        }
    });
}

function refreshCurrentPage(pageId) {
    const targetPageId = pageId || activeTab;
    if (!targetPageId) return;
    loadPage(targetPageId);
    scheduleUiEnhancements();
    setTimeout(() => ensurePageRefreshButtons(targetPageId), 120);
    setTimeout(() => ensurePageRefreshButtons(targetPageId), 500);
}

function syncModalToggleButtons() {
    const modalContent = document.querySelector('#modal .modal-content');
    const isFullscreen = Boolean(modalContent && modalContent.classList.contains('fullscreen'));

    document.querySelectorAll('#modal .modal-toggle-btn').forEach(toggleBtn => {
        toggleBtn.type = 'button';
        toggleBtn.innerHTML = `<i class="fas fa-${isFullscreen ? 'compress' : 'expand'}"></i>`;
        toggleBtn.title = isFullscreen ? 'Windowed' : 'Fullscreen';
        toggleBtn.title = isFullscreen ? '窗口化' : '全屏';
    });
}

function forceModalToggleButtonTitles() {
    const modalContent = document.querySelector('#modal .modal-content');
    const isFullscreen = Boolean(modalContent && modalContent.classList.contains('fullscreen'));
    document.querySelectorAll('#modal .modal-toggle-btn').forEach(toggleBtn => {
        toggleBtn.title = isFullscreen ? 'Windowed' : 'Fullscreen';
    });
}

function ensureModalHeaderControls() {
    const modal = document.getElementById('modal');
    if (!modal) return;

    modal.querySelectorAll('.modal-header').forEach(header => {
        let actions = header.querySelector('.modal-header-actions');
        if (!actions) {
            actions = document.createElement('div');
            actions.className = 'modal-header-actions';
            header.appendChild(actions);
        }

        let closeBtn = actions.querySelector('.modal-close, .close-btn') || header.querySelector('.modal-close, .close-btn');
        if (closeBtn && closeBtn.parentElement !== actions) {
            actions.appendChild(closeBtn);
        }
        if (!closeBtn) {
            closeBtn = document.createElement('button');
            closeBtn.innerHTML = '&times;';
            actions.appendChild(closeBtn);
        }

        closeBtn.classList.add('modal-close');
        if (closeBtn.tagName === 'BUTTON') {
            closeBtn.type = 'button';
        }
        if (!closeBtn.getAttribute('onclick')) {
            closeBtn.setAttribute('onclick', 'closeModal()');
        }

        let toggleBtn = actions.querySelector('.modal-toggle-btn');
        if (!toggleBtn) {
            toggleBtn = document.createElement('button');
            toggleBtn.className = 'modal-toggle-btn';
            toggleBtn.setAttribute('onclick', 'toggleModalFullscreen()');
            actions.insertBefore(toggleBtn, actions.firstChild);
        }
    });

    syncModalToggleButtons();
    forceModalToggleButtonTitles();
}

/* const PAGE_TITLES = {
    'dashboard': '首页概览',
    'datasource': '数据源管理',
    'metadata': '元数据管理',
    'governance-rules': '治理规则配置',
    'sensitive-data': '敏感数据探查',
    'quality-data': '数据质量探查',
    'code-field-probe': '代码字段探查',
    'table-level-probe': '表级数据探查',
    'code-field-std-manage': '标准代码管理',
    'probe-tasks': '探查任务管理',
    'field-lineage': '字段全链路探查',
    'field-search': '字段检索探查'
};

PAGE_TITLES['comprehensive-probe'] = '综合探查';
PAGE_TITLES['probe-tasks'] = '探查任务历史';

*/

// === Backfill Block: Standard Code Manage (keep legacy comments untouched) ===
(function () {
    function scEscape(value) {
        return String(value ?? '').replace(/[&<>"']/g, function (m) {
            return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m];
        });
    }

    function scNum(value, fallback) {
        const num = Number(value);
        return Number.isFinite(num) ? num : (fallback ?? 0);
    }

    function scText(value, fallback) {
        if (value === null || value === undefined) return fallback ?? '-';
        const text = String(value).trim();
        return text ? text : (fallback ?? '-');
    }

    function scItems(data) {
        if (Array.isArray(data)) return data;
        if (Array.isArray(data?.items)) return data.items;
        return [];
    }

    function scRate(value) {
        return scNum(value, 0).toFixed(2) + '%';
    }

    function scNotify(message, type) {
        if (typeof showNotification === 'function') {
            showNotification(message, type || 'info');
            return;
        }
        console.log(type || 'info', message);
    }

    function scGenPager(page, pages, fnName) {
        if (typeof generatePageButtons === 'function') return generatePageButtons(page, pages, fnName);
        return '';
    }

    function scBuildQuery(page) {
        const params = new URLSearchParams();
        const perPage = parseInt(document.getElementById('scPerPage')?.value || '20', 10) || 20;
        params.set('page', String(page || 1));
        params.set('per_page', String(perPage));
        const keyword = (document.getElementById('scKeyword')?.value || '').trim();
        const category = (document.getElementById('scCategory')?.value || '').trim();
        if (keyword) params.set('keyword', keyword);
        if (category) params.set('category', category);
        return params;
    }

    function scCollectItems() {
        const rows = Array.from(document.querySelectorAll('#scItemTbody tr'));
        return rows.map(function (row, idx) {
            const val = function (key) {
                return row.querySelector('[data-k="' + key + '"]')?.value || '';
            };
            return {
                code_type: val('code_type').trim(),
                code_number: val('code_number').trim(),
                code_name: val('code_name').trim(),
                parent_code: val('parent_code').trim(),
                code_description: val('code_description').trim(),
                sort_order: parseInt(val('sort_order'), 10) || idx,
                is_enabled: val('is_enabled') !== 'false'
            };
        }).filter(function (item) {
            return item.code_number && item.code_name;
        });
    }

    // Keep global aliases for compatibility with legacy calls and overrides backfill.
    window.scBuildQuery = function (page) {
        return scBuildQuery(page);
    };
    window.collectStandardCodeItems = function () {
        return scCollectItems();
    };

    window.changeStandardCodePerPage = function (value) {
        const select = document.getElementById('scPerPage');
        if (select) select.value = String(value);
        window.loadStandardCodes(1);
    };

    window.goToStandardCodePage = function (page) {
        window.loadStandardCodes(page);
    };

    window.resetStandardCodeFilters = function () {
        ['scKeyword', 'scCategory'].forEach(function (id) {
            const input = document.getElementById(id);
            if (input) input.value = '';
        });
        window.loadStandardCodes(1);
    };

    window.renderStandardCodes = function (data) {
        const container = document.getElementById('scList');
        const pagination = document.getElementById('scPagination');
        if (!container) return;

        const items = scItems(data?.items ? data : { items: data?.items });
        const total = scNum(data?.total, 0);
        const page = scNum(data?.page, 1);
        const pages = scNum(data?.pages, 0);
        const perPage = scNum(data?.per_page, 20);

        if (!items.length) {
            container.innerHTML = '<div class="empty-state"><p>暂无标准代码</p></div>';
            if (pagination) pagination.innerHTML = '';
            return;
        }

        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">标准代码列表</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="scPerPage" class="per-page-select" onchange="changeStandardCodePerPage(this.value)">
                        <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>代码类型</th>
                            <th>英文名</th>
                            <th>所属目录</th>
                            <th>标准状态</th>
                            <th>代码项数</th>
                            <th>启用</th>
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${items.map(function (row) {
                            return `
                                <tr>
                                    <td>${scEscape(scText(row.code_name, ''))}</td>
                                    <td>${scEscape(scText(row.english_name, ''))}</td>
                                    <td>${scEscape(scText(row.category, ''))}</td>
                                    <td>${scEscape(scText(row.standard_status, ''))}</td>
                                    <td>${scNum(row.item_count, 0)}</td>
                                    <td>${row.is_enabled ? '是' : '否'}</td>
                                    <td>
                                        <button class="btn btn-sm btn-secondary" onclick="openStandardCodeEditModal('${scEscape(scText(row.code_table_id, ''))}')"><i class="fas fa-edit"></i> 编辑</button>
                                        <button class="btn btn-sm btn-danger" onclick="deleteStandardCode('${scEscape(scText(row.code_table_id, ''))}')"><i class="fas fa-trash"></i> 删除</button>
                                    </td>
                                </tr>
                            `;
                        }).join('')}
                    </tbody>
                </table>
            </div>
        `;

        if (!pagination) return;
        pagination.innerHTML = pages > 0 ? `
            <button class="btn btn-secondary" onclick="goToStandardCodePage(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
            <button class="btn btn-secondary" onclick="goToStandardCodePage(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
            <span class="page-info">第 ${page} / ${pages} 页</span>
            ${scGenPager(page, pages, 'goToStandardCodePage')}
            <button class="btn btn-secondary" onclick="goToStandardCodePage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
            <button class="btn btn-secondary" onclick="goToStandardCodePage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
        ` : '';
    };

    window.loadStandardCodes = async function (page) {
        const container = document.getElementById('scList');
        if (container) {
            container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        }
        try {
            const params = scBuildQuery(page || 1);
            const response = await fetch(`${API_BASE}/standard-codes?${params.toString()}`);
            const payload = await response.json();
            if (payload.code !== 200) {
                if (container) container.innerHTML = `<div class="error-state"><p>${scEscape(payload.message || '加载失败')}</p></div>`;
                return;
            }
            window.renderStandardCodes(payload.data || {});
        } catch (error) {
            if (container) container.innerHTML = `<div class="error-state"><p>加载失败: ${scEscape(error.message)}</p></div>`;
        }
    };

    window.renderStandardCodeItemRows = function (items) {
        const tbody = document.getElementById('scItemTbody');
        if (!tbody) return;
        const rows = Array.isArray(items) && items.length ? items : [{
            code_type: '', code_number: '', code_name: '', parent_code: '', code_description: '', sort_order: 0, is_enabled: true
        }];
        tbody.innerHTML = rows.map(function (item, idx) {
            return `
                <tr>
                    <td><input class="form-control" data-k="code_type" value="${scEscape(scText(item.code_type, ''))}" placeholder="代码类型"></td>
                    <td><input class="form-control" data-k="code_number" value="${scEscape(scText(item.code_number || item.code_value, ''))}" placeholder="代码编号"></td>
                    <td><input class="form-control" data-k="code_name" value="${scEscape(scText(item.code_name, ''))}" placeholder="代码名称"></td>
                    <td><input class="form-control" data-k="parent_code" value="${scEscape(scText(item.parent_code, ''))}" placeholder="父级代码"></td>
                    <td><input class="form-control" data-k="code_description" value="${scEscape(scText(item.code_description, ''))}" placeholder="描述"></td>
                    <td><input class="form-control" data-k="sort_order" type="number" value="${scEscape(scText(item.sort_order, String(idx)))}" style="width:90px;"></td>
                    <td>
                        <select class="form-control" data-k="is_enabled" style="width:90px;">
                            <option value="true" ${item.is_enabled !== false ? 'selected' : ''}>启用</option>
                            <option value="false" ${item.is_enabled === false ? 'selected' : ''}>禁用</option>
                        </select>
                    </td>
                    <td><button class="btn btn-sm btn-danger" onclick="removeStandardCodeItemRow(this)"><i class="fas fa-trash"></i></button></td>
                </tr>
            `;
        }).join('');
    };

    window.addStandardCodeItemRow = function () {
        const tbody = document.getElementById('scItemTbody');
        if (!tbody) return;
        const tr = document.createElement('tr');
        tr.innerHTML = `
            <td><input class="form-control" data-k="code_type" placeholder="代码类型"></td>
            <td><input class="form-control" data-k="code_number" placeholder="代码编号"></td>
            <td><input class="form-control" data-k="code_name" placeholder="代码名称"></td>
            <td><input class="form-control" data-k="parent_code" placeholder="父级代码"></td>
            <td><input class="form-control" data-k="code_description" placeholder="描述"></td>
            <td><input class="form-control" data-k="sort_order" type="number" value="${tbody.children.length}" style="width:90px;"></td>
            <td>
                <select class="form-control" data-k="is_enabled" style="width:90px;">
                    <option value="true" selected>启用</option>
                    <option value="false">禁用</option>
                </select>
            </td>
            <td><button class="btn btn-sm btn-danger" onclick="removeStandardCodeItemRow(this)"><i class="fas fa-trash"></i></button></td>
        `;
        tbody.appendChild(tr);
    };

    window.removeStandardCodeItemRow = function (button) {
        const row = button?.closest('tr');
        if (row) row.remove();
    };

    window.saveStandardCodeForm = async function (mode, codeTableId) {
        const codeName = (document.getElementById('scCodeName')?.value || '').trim();
        if (!codeName) {
            scNotify('代码类型不能为空', 'warning');
            return;
        }

        const body = {
            code_name: codeName,
            english_name: (document.getElementById('scEnglishName')?.value || '').trim(),
            category: (document.getElementById('scCategoryForm')?.value || '').trim(),
            standard_status: (document.getElementById('scStatusForm')?.value || '').trim(),
            description: (document.getElementById('scDescription')?.value || '').trim(),
            encoding_rule: (document.getElementById('scEncodingRule')?.value || '').trim(),
            is_enabled: document.getElementById('scEnabled')?.checked !== false,
            items: scCollectItems().map(function (item) {
                return { ...item, code_type: item.code_type || codeName };
            })
        };

        try {
            const url = mode === 'edit' ? `${API_BASE}/standard-codes/${codeTableId}` : `${API_BASE}/standard-codes`;
            const method = mode === 'edit' ? 'PUT' : 'POST';
            const response = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });
            const payload = await response.json();
            if (payload.code !== 200) {
                scNotify(payload.message || '保存失败', 'error');
                return;
            }
            closeModal();
            scNotify('保存成功', 'success');
            window.loadStandardCodes(1);
        } catch (error) {
            scNotify(`保存失败: ${error.message}`, 'error');
        }
    };

    window.openStandardCodeModal = function (mode, data, codeTableId) {
        const codeInfo = data?.code_info || {};
        const html = `
            <div class="form-grid">
                <div class="form-group"><label>代码类型 *</label><input id="scCodeName" class="form-control" value="${scEscape(mode === 'edit' ? scText(codeInfo.code_name, '') : '')}" placeholder="如：性别"></div>
                <div class="form-group"><label>英文名称</label><input id="scEnglishName" class="form-control" value="${scEscape(scText(codeInfo.english_name, ''))}" placeholder="如：gender"></div>
                <div class="form-group"><label>所属目录</label><input id="scCategoryForm" class="form-control" value="${scEscape(scText(codeInfo.category, ''))}" placeholder="如：基础信息"></div>
                <div class="form-group"><label>标准状态</label><input id="scStatusForm" class="form-control" value="${scEscape(scText(codeInfo.standard_status, ''))}" placeholder="如：国标"></div>
                <div class="form-group"><label>编码规则</label><input id="scEncodingRule" class="form-control" value="${scEscape(scText(codeInfo.encoding_rule, ''))}"></div>
                <div class="form-group"><label>启用</label><div><input id="scEnabled" type="checkbox" ${codeInfo.is_enabled === false ? '' : 'checked'}> 启用</div></div>
                <div class="form-group" style="grid-column:1 / span 2;"><label>描述</label><textarea id="scDescription" class="form-control" rows="2">${scEscape(scText(codeInfo.description, ''))}</textarea></div>
            </div>
            <div style="margin:10px 0;"><button class="btn btn-secondary" onclick="addStandardCodeItemRow()"><i class="fas fa-plus"></i> 新增代码项</button></div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead><tr><th>代码类型</th><th>代码编号*</th><th>代码名称*</th><th>父级代码</th><th>描述</th><th>排序</th><th>启用</th><th>操作</th></tr></thead>
                    <tbody id="scItemTbody"></tbody>
                </table>
            </div>
            <div style="margin-top:12px; text-align:right;">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="saveStandardCodeForm('${mode}','${scEscape(scText(codeTableId, ''))}')">保存</button>
            </div>
        `;

        showModal(mode === 'edit' ? '编辑标准代码' : '新增码表', html);
        setTimeout(function () {
            window.renderStandardCodeItemRows(data?.items || []);
        }, 0);
    };

    window.openStandardCodeCreateModal = function () {
        window.openStandardCodeModal('create', { items: [] }, '');
    };

    window.openStandardCodeEditModal = async function (codeTableId) {
        try {
            const response = await fetch(`${API_BASE}/standard-codes/${codeTableId}`);
            const payload = await response.json();
            if (payload.code !== 200) {
                scNotify(payload.message || '加载详情失败', 'error');
                return;
            }
            window.openStandardCodeModal('edit', payload.data || {}, codeTableId);
        } catch (error) {
            scNotify(`加载详情失败: ${error.message}`, 'error');
        }
    };

    window.deleteStandardCode = async function (codeTableId) {
        if (!window.confirm('确认删除该标准代码吗？')) return;
        try {
            const response = await fetch(`${API_BASE}/standard-codes/${codeTableId}`, { method: 'DELETE' });
            const payload = await response.json();
            if (payload.code !== 200) {
                scNotify(payload.message || '删除失败', 'error');
                return;
            }
            scNotify('删除成功', 'success');
            window.loadStandardCodes(1);
        } catch (error) {
            scNotify(`删除失败: ${error.message}`, 'error');
        }
    };

    window.openStandardCodeImportModal = function () {
        const html = `
            <div class="form-grid">
                <div class="form-group"><label>Excel文件 *</label><input type="file" id="scImportFile" class="form-control" accept=".xlsx,.xls"></div>
                <div class="form-group"><label>编码规则（可选）</label><input id="scImportEncodingRule" class="form-control"></div>
                <div class="form-group" style="grid-column:1 / span 2;"><label>描述（可选）</label><textarea id="scImportDescription" class="form-control" rows="2"></textarea></div>
            </div>
            <div style="margin-top:12px; text-align:right;">
                <button class="btn btn-secondary" onclick="window.open('${API_BASE}/standard-codes/template','_blank')"><i class="fas fa-download"></i> 下载模板</button>
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="submitStandardCodeImport()"><i class="fas fa-upload"></i> 导入</button>
            </div>
        `;
        showModal('Excel模板导入', html);
    };

    window.submitStandardCodeImport = async function () {
        const file = document.getElementById('scImportFile')?.files?.[0];
        if (!file) {
            scNotify('请选择Excel文件', 'warning');
            return;
        }

        const formData = new FormData();
        formData.append('file', file);
        formData.append('encoding_rule', (document.getElementById('scImportEncodingRule')?.value || '').trim());
        formData.append('description', (document.getElementById('scImportDescription')?.value || '').trim());

        if (typeof showLoading === 'function') showLoading();
        try {
            const response = await fetch(`${API_BASE}/standard-codes/import-excel`, {
                method: 'POST',
                body: formData
            });
            const payload = await response.json();
            if (payload.code !== 200) {
                scNotify(payload.message || '导入失败', 'error');
                return;
            }
            closeModal();
            scNotify('导入成功', 'success');
            window.loadStandardCodes(1);
        } catch (error) {
            scNotify(`导入失败: ${error.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.downloadStandardCodeTemplate = function () {
        window.open(`${API_BASE}/standard-codes/template`, '_blank');
    };

    window.loadStandardCodeManagePage = function (container, pageId) {
        if (!pageId) pageId = 'code-field-std-manage';
        container.innerHTML = `
            <div class="page-header"><h2>标准代码管理</h2></div>
            <div class="card">
                <div class="card-body">
                    <div class="filter-bar">
                        <input id="scKeyword" class="form-control" placeholder="搜索代码类型/英文名" onkeyup="if(event.key==='Enter')loadStandardCodes(1)">
                        <input id="scCategory" class="form-control" placeholder="所属目录（可选）" onkeyup="if(event.key==='Enter')loadStandardCodes(1)">
                        <button class="btn btn-secondary" onclick="loadStandardCodes(1)"><i class="fas fa-search"></i> 查询</button>
                        <button class="btn btn-secondary" onclick="resetStandardCodeFilters()"><i class="fas fa-undo"></i> 重置</button>
                        <button class="btn btn-primary" onclick="openStandardCodeCreateModal()"><i class="fas fa-plus"></i> 新增码表</button>
                        <button class="btn btn-secondary" onclick="openStandardCodeImportModal()"><i class="fas fa-file-import"></i> Excel模板导入</button>
                        <button class="btn btn-secondary" onclick="downloadStandardCodeTemplate()"><i class="fas fa-download"></i> 模板下载</button>
                    </div>
                    <div id="scList" class="data-list"></div>
                    <div id="scPagination" class="pagination" style="margin-top:12px;"></div>
                </div>
            </div>
        `;
        pageContents[pageId] = container.innerHTML;
        window.loadStandardCodes(1);
    };

    const localizedOpenTableLevelDrilldown = window.openTableLevelDrilldown;
    const applyLocalizedDrilldown = () => {
        window.openTableLevelDrilldown = localizedOpenTableLevelDrilldown;
    };
    applyLocalizedDrilldown();
    if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
        window.addEventListener('load', applyLocalizedDrilldown, { once: true });
        setTimeout(applyLocalizedDrilldown, 0);
    }
})();

// === Tail Reapply Patch (2026-04-01): ensure merged hotfixes win after all legacy overrides ===
(function () {
    if (window.__jsFinalTailPatch20260401Round2) return;
    window.__jsFinalTailPatch20260401Round2 = true;

    const API = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const note = (m, t = 'info') => (typeof showNotification === 'function' ? showNotification(m, t) : console.log(t, m));
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : String(num(v, 0)));

    if (typeof window.cpEscapeHtml !== 'function') window.cpEscapeHtml = esc;

    function renderTrendSparkline(points) {
        const arr = Array.isArray(points) ? points : [];
        if (!arr.length) return '';
        const values = arr.map((p) => num((typeof p === 'object') ? p.count : p));
        if (!values.length) return '';
        const w = 110;
        const h = 24;
        const minV = Math.min(...values);
        const maxV = Math.max(...values);
        const span = Math.max(1, maxV - minV);
        const step = values.length > 1 ? w / (values.length - 1) : w;
        const d = values.map((v, i) => {
            const x = i * step;
            const y = h - ((v - minV) / span) * h;
            return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
        const last = values[values.length - 1];
        const tip = arr.map((p, i) => `${txt(p?.date, `D${i + 1}`)}: ${fmtNum(values[i])}`).join(' | ');
        return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="近7日增量趋势" title="${esc(tip)}" style="display:block;"><path d="${d}" fill="none" stroke="#43a047" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><circle cx="${w}" cy="${(h - ((last - minV) / span) * h).toFixed(1)}" r="2.2" fill="#2e7d32"></circle></svg>`;
    }

    function percentBar(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        const safe = Math.max(0, Math.min(100, n));
        return `<div class="data-bar-container"><div class="data-bar-fill" style="width:${safe}%;"></div><span class="data-bar-value">${safe.toFixed(2)}%</span></div>`;
    }

    function translateSensitiveType(v) {
        const code = String(v || '').toUpperCase();
        return ({
            PHONE: '手机号',
            MOBILE: '手机号',
            EMAIL: '邮箱',
            ID_CARD: '身份证号',
            BANK_CARD: '银行卡号',
            PERCENTAGE: '百分比',
            NAME: '姓名',
            ADDRESS: '地址',
            BIRTHDAY: '生日'
        }[code] || txt(v));
    }

    function translateSensitiveLevel(v) {
        const code = String(v || '').toUpperCase();
        return ({ EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' }[code] || txt(v));
    }

    function translateProbeResult(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getProbeResultName === 'function') return getProbeResultName(code);
        return ({ CODE_FIELD: '代码字段', SUSPECT_CODE_FIELD: '疑似代码字段', NOT_CODE_FIELD: '非代码字段' }[code] || txt(v));
    }

    function translateResultSubType(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
        return txt(v);
    }

    function cellHtml(key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') return percentBar(value);
        if (key === 'score') {
            const n = Number(value);
            return Number.isFinite(n) ? n.toFixed(2) : esc(txt(value));
        }
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return esc(fmtNum(value));
        if (key === 'sensitive_type') return esc(translateSensitiveType(value));
        if (key === 'sensitive_level') return esc(translateSensitiveLevel(value));
        if (key === 'probe_result') {
            const code = String(value || '').toUpperCase();
            return `<span class="result-badge result-${esc(code)}">${esc(translateProbeResult(value))}</span>`;
        }
        if (key === 'standard_code_match') {
            if (!value || typeof value !== 'object') return '<span style="color:#8c8c8c;">-</span>';
            const matched = !!value.matched && !!value.matched_table;
            if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
            const rate = Number(value.match_rate || 0);
            const rateText = Number.isFinite(rate) ? `${rate.toFixed(2)}%` : '-';
            return `${esc(txt(value.matched_table))}(${rateText})`;
        }
        if (key === 'result_sub_type') return esc(translateResultSubType(value));
        return esc(txt(value));
    }

    function metricTitle(metric) {
        return ({
            sensitive_field_count: '敏感字段明细',
            high_completeness_fields: '高完整度字段明细',
            mid_completeness_fields: '中完整度字段明细',
            low_completeness_fields: '低完整度字段明细',
            code_field_count: '代码字段明细',
            suspect_field_count: '疑似代码字段明细',
            non_code_field_count: '非代码字段明细',
            logical_foreign_key_count: '逻辑外键字段明细'
        }[metric] || '字段明细');
    }

    function metricCols(metric) {
        if (metric === 'sensitive_field_count') {
            return ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time'];
        }
        if (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') {
            return ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time'];
        }
        return ['field_name', 'field_name_cn', 'probe_result', 'result_sub_type', 'enum_count', 'standard_code_match', 'probed_at'];
    }

    function metricColLabel(metric, key) {
        const common = { field_name: '字段名', field_name_cn: '字段中文名' };
        const sensitive = { sensitive_type: '敏感类型', sensitive_level: '敏感等级', score: '得分', match_rate: '匹配率', detection_time: '检测时间' };
        const quality = { completeness_rate: '完整率', uniqueness_rate: '唯一率', total_count: '总行数', null_count: '空值行数', check_time: '检测时间' };
        const code = { probe_result: '判定结果', result_sub_type: '子类型', enum_count: '枚举值数', standard_code_match: '标准匹配', probed_at: '检测时间' };
        const dict = (metric === 'sensitive_field_count') ? sensitive : ((metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') ? quality : code);
        return dict[key] || common[key] || key;
    }

    window.__tlDoOpen = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) {
            note('明细查询参数不完整', 'warning');
            return;
        }

        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);

        if (typeof showLoading === 'function') showLoading();
        try {
            const res = await fetch(`${API}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (res.code !== 200) {
                note(res.message || '加载明细失败', 'error');
                return;
            }
            const rows = Array.isArray(res.data) ? res.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const keys = Object.keys(rows[0] || {});
            const preferred = metricCols(metric);
            const cols = preferred.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferred.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${cols.map((k) => `<th>${esc(metricColLabel(metric, k))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${cols.map((k) => `<td>${cellHtml(k, r[k])}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.openTableLevelDrilldown = window.__tlDoOpen;
    window.__tlOpenFromPayload = function (payload, metric) {
        try {
            const obj = JSON.parse(decodeURIComponent(payload || '') || '{}');
            return window.__tlDoOpen(obj.s || '', obj.t || '', obj.n || '', metric);
        } catch (err) {
            note(`打开明细失败: ${err.message}`, 'error');
        }
    };

    function patchRender() {
        const rawRender = window.renderTableLevelReport;
        if (typeof rawRender !== 'function' || rawRender.__tlPatchedByTailFusion) return;

        const wrapped = function (data) {
            rawRender(data);
            try {
                const rows = Array.isArray(data?.items) ? data.items : [];
                const tableEl = document.querySelector('#tlReportContainer .tl-report-table');
                if (!tableEl) return;
                const headRow = tableEl.querySelector('thead tr');

                if (headRow && !headRow.querySelector('th.tl-logical-fk-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-logical-fk-col';
                    th.textContent = '逻辑外键字段数';
                    headRow.insertBefore(th, headRow.children[6] || null);
                }
                if (headRow && !headRow.querySelector('th.tl-trend-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-trend-col';
                    th.textContent = '近7日增量趋势';
                    headRow.insertBefore(th, headRow.children[11] || null);
                }

                const trs = tableEl.querySelectorAll('tbody tr');
                const hasFkCol = !!(headRow && headRow.querySelector('th.tl-logical-fk-col'));
                const hasTrendCol = !!(headRow && headRow.querySelector('th.tl-trend-col'));
                const baseOffset = (hasFkCol ? 1 : 0) + (hasTrendCol ? 1 : 0);
                const metricIdx = [
                    ['sensitive_field_count', 10 + baseOffset],
                    ['high_completeness_fields', 11 + baseOffset],
                    ['mid_completeness_fields', 12 + baseOffset],
                    ['low_completeness_fields', 13 + baseOffset],
                    ['code_field_count', 14 + baseOffset],
                    ['suspect_field_count', 15 + baseOffset],
                    ['non_code_field_count', 16 + baseOffset]
                ];

                trs.forEach((tr, i) => {
                    const row = rows[i] || {};
                    const payload = encodeURIComponent(JSON.stringify({
                        s: txt(row.source_id, ''),
                        t: txt(row.table_id, ''),
                        n: txt(row.table_name, '')
                    }));

                    if (hasFkCol) {
                        let fkTd = tr.querySelector('td.tl-logical-fk-col');
                        if (!fkTd) {
                            fkTd = document.createElement('td');
                            fkTd.className = 'tl-logical-fk-col';
                            tr.insertBefore(fkTd, tr.children[6] || null);
                        }
                        fkTd.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','logical_foreign_key_count')">${fmtNum(row.logical_foreign_key_count || 0)}</a>`;
                    }

                    if (hasTrendCol) {
                        let trendTd = tr.querySelector('td.tl-trend-col');
                        if (!trendTd) {
                            trendTd = document.createElement('td');
                            trendTd.className = 'tl-trend-col';
                            tr.insertBefore(trendTd, tr.children[11] || null);
                        }
                        trendTd.innerHTML = renderTrendSparkline(row.daily_increment_trend_7d) || '<span style="color:#8c8c8c;">-</span>';
                    }

                    metricIdx.forEach(([metric, idx]) => {
                        const td = tr.cells[idx];
                        if (!td) return;
                        td.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','${metric}')">${fmtNum(row[metric] || 0)}</a>`;
                    });
                });
            } catch (err) {
                console.warn('tail patch render failed:', err);
            }
        };

        wrapped.__tlPatchedByTailFusion = true;
        window.renderTableLevelReport = wrapped;
    }

    async function fetchTaskTables(sourceId) {
        if (!sourceId) return [];
        try {
            const result = await fetch(`${API}/datasources/${encodeURIComponent(sourceId)}/tables`).then((r) => r.json());
            if (result.code !== 200) return [];
            if (Array.isArray(result.data)) return result.data;
            if (Array.isArray(result.data?.items)) return result.data.items;
            return [];
        } catch (_) {
            return [];
        }
    }

    const getTaskSchema = (row) => txt(row.database_name || row.schema_name || 'public', 'public');
    const getTaskTableId = (row) => txt(row.table_id || row.id || '', '');

    function ensureTaskSchemaSelect() {
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!tableSel) return null;
        let schemaSel = document.getElementById('tlTaskSchemaSelect');
        if (!schemaSel) {
            schemaSel = document.createElement('select');
            schemaSel.id = 'tlTaskSchemaSelect';
            schemaSel.innerHTML = '<option value="">全部Schema</option>';
            schemaSel.addEventListener('change', () => window.filterTableLevelTaskTablesBySchema?.());
            tableSel.parentNode?.insertBefore(schemaSel, tableSel);
        }
        return schemaSel;
    }

    function fillTaskSchemaOptions(tables) {
        const schemaSel = ensureTaskSchemaSelect();
        if (!schemaSel) return;
        const current = schemaSel.value || '';
        const schemaSet = new Set();
        tables.forEach((x) => schemaSet.add(getTaskSchema(x)));
        const schemas = Array.from(schemaSet).sort((a, b) => a.localeCompare(b));
        schemaSel.innerHTML = '<option value="">全部Schema</option>' + schemas.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
        if (current && schemas.includes(current)) schemaSel.value = current;
    }

    function fillTaskTableOptions(tables, schema) {
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!tableSel) return;
        const current = tableSel.value || '';
        const rows = schema ? tables.filter((x) => getTaskSchema(x) === schema) : tables;
        tableSel.innerHTML = '<option value="">全部数据表</option>' + rows.map((x) => {
            const tableId = getTaskTableId(x);
            if (!tableId) return '';
            const tableName = txt(x.table_name, '');
            const tableCn = txt(x.table_name_cn, '');
            const schemaName = getTaskSchema(x);
            const label = tableCn !== '-' && tableCn ? `${schemaName}.${tableName} (${tableCn})` : `${schemaName}.${tableName}`;
            return `<option value="${esc(tableId)}">${esc(label)}</option>`;
        }).filter(Boolean).join('');
        if (current && Array.from(tableSel.options).some((o) => o.value === current)) tableSel.value = current;
    }

    window.filterTableLevelTaskTablesBySchema = function () {
        const all = Array.isArray(window.__tlTaskTablesCache) ? window.__tlTaskTablesCache : [];
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(all, schema);
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (tableSel) tableSel.innerHTML = '<option value="">全部数据表</option>';
        const schemaSel = ensureTaskSchemaSelect();
        if (schemaSel) schemaSel.innerHTML = '<option value="">全部Schema</option>';
        if (!sourceId) {
            window.__tlTaskTablesCache = [];
            return;
        }
        const tables = await fetchTaskTables(sourceId);
        window.__tlTaskTablesCache = tables;
        fillTaskSchemaOptions(tables);
        fillTaskTableOptions(tables, document.getElementById('tlTaskSchemaSelect')?.value || '');
    };

    function patchTaskArea() {
        ensureTaskSchemaSelect();
        const sourceSel = document.getElementById('tlTaskSourceSelect');
        if (sourceSel && !sourceSel.__tlTaskBindPatchedByTailFusion) {
            sourceSel.__tlTaskBindPatchedByTailFusion = true;
            sourceSel.addEventListener('change', () => window.loadTableLevelTables?.());
        }
    }

    function patchLoadPage() {
        const raw = window.loadTableLevelProbePage;
        if (typeof raw !== 'function' || raw.__tlTaskPatchedByTailFusion) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            patchTaskArea();
            setTimeout(() => patchTaskArea(), 0);
            setTimeout(() => window.loadTableLevelTables?.(), 0);
        };
        wrapped.__tlTaskPatchedByTailFusion = true;
        window.loadTableLevelProbePage = wrapped;
    }

    function patchProbeTaskTypeName() {
        if (window.__probeTaskTypeNamePatchedByTailFusion) return;
        const raw = (typeof window.getTaskTypeName === 'function') ? window.getTaskTypeName : null;
        window.getTaskTypeName = function (type) {
            const code = String(type || '').toLowerCase();
            if (code === 'table_level' || code === 'task_level') return '表级数据探查';
            return raw ? raw(type) : (type || '-');
        };
        window.__probeTaskTypeNamePatchedByTailFusion = true;
    }

    function ensureProbeTaskTypeFilterOption() {
        const sel = document.getElementById('taskTypeFilter');
        if (!sel) return;
        if (sel.querySelector('option[value="table_level"]')) return;
        const opt = document.createElement('option');
        opt.value = 'table_level';
        opt.textContent = '表级数据探查';
        sel.appendChild(opt);
    }

    function patchProbeTasksPageRender() {
        const raw = window.loadProbeTasksPage;
        if (typeof raw !== 'function' || raw.__probeTaskTypeFilterPatchedByTailFusion) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureProbeTaskTypeFilterOption, 0);
            setTimeout(ensureProbeTaskTypeFilterOption, 300);
        };
        wrapped.__probeTaskTypeFilterPatchedByTailFusion = true;
        window.loadProbeTasksPage = wrapped;
    }

    function patchLogicalForeignSubtypeName() {
        if (window.__patchLogicalForeignSubtypeNameByTailFusion) return;
        const raw = (typeof window.getResultSubTypeName === 'function') ? window.getResultSubTypeName : null;
        window.getResultSubTypeName = function (subType) {
            const code = String(subType || '').toUpperCase();
            if (code === 'LOGICAL_FOREIGN_KEY_FIELD') return '逻辑外键字段';
            return raw ? raw(subType) : (subType || '-');
        };
        window.__patchLogicalForeignSubtypeNameByTailFusion = true;
    }

    function ensureLogicalForeignSubtypeOption() {
        const subtypeSel = document.getElementById('cfFilterResultSubType');
        if (!subtypeSel) return;
        if (subtypeSel.querySelector('option[value="LOGICAL_FOREIGN_KEY_FIELD"]')) return;
        const opt = document.createElement('option');
        opt.value = 'LOGICAL_FOREIGN_KEY_FIELD';
        opt.textContent = '逻辑外键字段';
        subtypeSel.appendChild(opt);
    }

    function patchCodeFieldPageRender() {
        const raw = window.loadCodeFieldProbePage;
        if (typeof raw !== 'function' || raw.__logicalFkSubtypePatchedByTailFusion) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureLogicalForeignSubtypeOption, 0);
            setTimeout(ensureLogicalForeignSubtypeOption, 300);
        };
        wrapped.__logicalFkSubtypePatchedByTailFusion = true;
        window.loadCodeFieldProbePage = wrapped;
    }

    function applyAll() {
        patchRender();
        patchTaskArea();
        patchLoadPage();
        patchProbeTaskTypeName();
        patchProbeTasksPageRender();
        ensureProbeTaskTypeFilterOption();
        patchLogicalForeignSubtypeName();
        ensureLogicalForeignSubtypeOption();
        patchCodeFieldPageRender();

        window.getCFJudgmentTooltipText = function () {
            return [
                '判定结果规则（定量）：',
                '输入：a=交集数，b=标准代码数，c=字段去重数，table_row_count=数据表总行数。',
                '基础规则：按数据类型/枚举/格式判定。',
                '时间增量字段子类型：仅当字段为日期时间类型，且 c=total_count 且 c=table_row_count 且 c>1。',
                '覆盖1：a=c 且 c>=50 -> 代码字段。',
                '覆盖2：enum_count>=100 且 (c-a)/b>=20% -> 非代码字段。'
            ].join('\n');
        };
    }

    applyAll();
    setTimeout(applyAll, 0);
    setTimeout(applyAll, 300);
    setTimeout(applyAll, 1000);
})();

// === Final Fusion Patch (2026-04-01 Round2): enforce merged table-level/code-field/probe-task behavior ===
(function () {
    if (window.__jsFinalFusionPatch20260401Round2) return;
    window.__jsFinalFusionPatch20260401Round2 = true;

    const API = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const note = (m, t = 'info') => (typeof showNotification === 'function' ? showNotification(m, t) : console.log(t, m));
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : String(num(v, 0)));

    if (typeof window.cpEscapeHtml !== 'function') window.cpEscapeHtml = esc;
    window.__ddAppOverridesLoaded = true;

    function renderTrendSparkline(points) {
        const arr = Array.isArray(points) ? points : [];
        if (!arr.length) return '';
        const values = arr.map((p) => num((typeof p === 'object') ? p.count : p));
        if (!values.length) return '';
        const w = 110;
        const h = 24;
        const minV = Math.min(...values);
        const maxV = Math.max(...values);
        const span = Math.max(1, maxV - minV);
        const step = values.length > 1 ? w / (values.length - 1) : w;
        const d = values.map((v, i) => {
            const x = i * step;
            const y = h - ((v - minV) / span) * h;
            return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
        const last = values[values.length - 1];
        const tip = arr.map((p, i) => `${txt(p?.date, `D${i + 1}`)}: ${fmtNum(values[i])}`).join(' | ');
        return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="近7日增量趋势" title="${esc(tip)}" style="display:block;"><path d="${d}" fill="none" stroke="#43a047" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><circle cx="${w}" cy="${(h - ((last - minV) / span) * h).toFixed(1)}" r="2.2" fill="#2e7d32"></circle></svg>`;
    }

    const metricTitle = (metric) => ({
        sensitive_field_count: '敏感字段明细',
        high_completeness_fields: '高完整度字段明细',
        mid_completeness_fields: '中完整度字段明细',
        low_completeness_fields: '低完整度字段明细',
        code_field_count: '代码字段明细',
        suspect_field_count: '疑似代码字段明细',
        non_code_field_count: '非代码字段明细',
        logical_foreign_key_count: '逻辑外键字段明细'
    }[metric] || '字段明细');

    const metricColumns = (metric) => (
        metric === 'sensitive_field_count'
            ? ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time']
            : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                ? ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time']
                : ['field_name', 'field_name_cn', 'probe_result', 'result_sub_type', 'enum_count', 'standard_code_match', 'probed_at']
    );

    function colLabel(metric, key) {
        const common = { field_name: '字段名', field_name_cn: '字段中文名' };
        const sensitive = {
            sensitive_type: '敏感类型',
            sensitive_level: '敏感等级',
            score: '得分',
            match_rate: '匹配率',
            detection_time: '检测时间'
        };
        const quality = {
            completeness_rate: '完整率',
            uniqueness_rate: '唯一率',
            total_count: '总行数',
            null_count: '空值行数',
            check_time: '检测时间'
        };
        const code = {
            probe_result: '判定结果',
            result_sub_type: '子类型',
            enum_count: '枚举值数',
            standard_code_match: '标准匹配',
            probed_at: '检测时间'
        };
        const dict = metric === 'sensitive_field_count'
            ? sensitive
            : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                ? quality
                : code;
        return dict[key] || common[key] || key;
    }

    function translateSensitiveType(v) {
        const code = String(v || '').toUpperCase();
        return ({
            PHONE: '手机号',
            MOBILE: '手机号',
            EMAIL: '邮箱',
            ID_CARD: '身份证号',
            BANK_CARD: '银行卡号',
            PERCENTAGE: '百分比',
            NAME: '姓名',
            ADDRESS: '地址',
            BIRTHDAY: '生日'
        }[code] || txt(v));
    }

    function translateSensitiveLevel(v) {
        const code = String(v || '').toUpperCase();
        return ({ EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' }[code] || txt(v));
    }

    function translateProbeResult(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getProbeResultName === 'function') return getProbeResultName(code);
        return ({ CODE_FIELD: '代码字段', SUSPECT_CODE_FIELD: '疑似代码字段', NOT_CODE_FIELD: '非代码字段' }[code] || txt(v));
    }

    function translateResultSubType(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
        return txt(v);
    }

    function percentBar(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        const safe = Math.max(0, Math.min(100, n));
        return `<div class="data-bar-container"><div class="data-bar-fill" style="width:${safe}%;"></div><span class="data-bar-value">${safe.toFixed(2)}%</span></div>`;
    }

    function cellHtml(metric, key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') return percentBar(value);
        if (key === 'score') {
            const n = Number(value);
            return Number.isFinite(n) ? n.toFixed(2) : esc(txt(value));
        }
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return esc(fmtNum(value));
        if (key === 'sensitive_type') return esc(translateSensitiveType(value));
        if (key === 'sensitive_level') return esc(translateSensitiveLevel(value));
        if (key === 'probe_result') {
            const code = String(value || '').toUpperCase();
            const label = translateProbeResult(value);
            return `<span class="result-badge result-${esc(code)}">${esc(label)}</span>`;
        }
        if (key === 'standard_code_match') {
            if (!value || typeof value !== 'object') return '<span style="color:#8c8c8c;">-</span>';
            const matched = !!value.matched && !!value.matched_table;
            if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
            const rate = Number(value.match_rate || 0);
            const rateText = Number.isFinite(rate) ? `${rate.toFixed(2)}%` : '-';
            return `${esc(txt(value.matched_table))}(${rateText})`;
        }
        if (key === 'result_sub_type') return esc(translateResultSubType(value));
        return esc(txt(value));
    }

    async function openDetail(sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) {
            note('明细查询参数不完整', 'warning');
            return;
        }

        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);

        if (typeof showLoading === 'function') showLoading();
        try {
            const res = await fetch(`${API}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (res.code !== 200) {
                note(res.message || '加载明细失败', 'error');
                return;
            }
            const rows = Array.isArray(res.data) ? res.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }

            const keys = Object.keys(rows[0] || {});
            const preferred = metricColumns(metric);
            const cols = preferred.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferred.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${cols.map((k) => `<th>${esc(colLabel(metric, k))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${cols.map((k) => `<td>${cellHtml(metric, k, r[k])}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    }

    window.__tlDoOpen = openDetail;
    window.openTableLevelDrilldown = openDetail;
    window.__tlOpenFromPayload = function (payload, metric) {
        try {
            const obj = JSON.parse(decodeURIComponent(payload || '') || '{}');
            return window.__tlDoOpen(obj.s || '', obj.t || '', obj.n || '', metric);
        } catch (err) {
            note(`打开明细失败: ${err.message}`, 'error');
        }
    };

    function patchRender() {
        const rawRender = window.renderTableLevelReport;
        if (typeof rawRender !== 'function' || rawRender.__tlPatchedByFinalFusion) return;

        const wrapped = function (data) {
            rawRender(data);
            try {
                const rows = Array.isArray(data?.items) ? data.items : [];
                const tableEl = document.querySelector('#tlReportContainer .tl-report-table');
                if (!tableEl) return;

                const headRow = tableEl.querySelector('thead tr');
                if (headRow && !headRow.querySelector('th.tl-logical-fk-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-logical-fk-col';
                    th.textContent = '逻辑外键字段数';
                    const refTh = headRow.children[6] || null;
                    headRow.insertBefore(th, refTh);
                }
                if (headRow && !headRow.querySelector('th.tl-trend-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-trend-col';
                    th.textContent = '近7日增量趋势';
                    const refTh = headRow.children[11] || null;
                    headRow.insertBefore(th, refTh);
                }

                const trs = tableEl.querySelectorAll('tbody tr');
                if (!trs.length) return;

                const logicalFkColInserted = !!(headRow && headRow.querySelector('th.tl-logical-fk-col'));
                const trendColInserted = !!(headRow && headRow.querySelector('th.tl-trend-col'));
                const baseOffset = (logicalFkColInserted ? 1 : 0) + (trendColInserted ? 1 : 0);

                const metricCols = [
                    ['sensitive_field_count', 10 + baseOffset],
                    ['high_completeness_fields', 11 + baseOffset],
                    ['mid_completeness_fields', 12 + baseOffset],
                    ['low_completeness_fields', 13 + baseOffset],
                    ['code_field_count', 14 + baseOffset],
                    ['suspect_field_count', 15 + baseOffset],
                    ['non_code_field_count', 16 + baseOffset]
                ];

                trs.forEach((tr, i) => {
                    const row = rows[i] || {};

                    if (logicalFkColInserted) {
                        let fkTd = tr.querySelector('td.tl-logical-fk-col');
                        if (!fkTd) {
                            fkTd = document.createElement('td');
                            fkTd.className = 'tl-logical-fk-col';
                            const refTd = tr.children[6] || null;
                            tr.insertBefore(fkTd, refTd);
                        }
                        const payload = encodeURIComponent(JSON.stringify({
                            s: txt(row.source_id, ''),
                            t: txt(row.table_id, ''),
                            n: txt(row.table_name, '')
                        }));
                        fkTd.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','logical_foreign_key_count')">${fmtNum(row.logical_foreign_key_count || 0)}</a>`;
                    }

                    if (trendColInserted) {
                        let trendTd = tr.querySelector('td.tl-trend-col');
                        if (!trendTd) {
                            trendTd = document.createElement('td');
                            trendTd.className = 'tl-trend-col';
                            const refIndex = 11;
                            const refTd = tr.children[refIndex] || null;
                            tr.insertBefore(trendTd, refTd);
                        }
                        const trend = row.daily_increment_trend_7d;
                        trendTd.innerHTML = renderTrendSparkline(trend) || '<span style="color:#8c8c8c;">-</span>';
                    }

                    metricCols.forEach(([metric, idx]) => {
                        const td = tr.cells[idx];
                        if (!td) return;
                        const payload = encodeURIComponent(JSON.stringify({
                            s: txt(row.source_id, ''),
                            t: txt(row.table_id, ''),
                            n: txt(row.table_name, '')
                        }));
                        td.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','${metric}')">${fmtNum(row[metric] || 0)}</a>`;
                    });
                });
            } catch (err) {
                console.warn('final-fusion table-level render patch failed:', err);
            }
        };

        wrapped.__tlPatchedByFinalFusion = true;
        window.renderTableLevelReport = wrapped;
    }

    async function fetchTaskTables(sourceId) {
        if (!sourceId) return [];
        try {
            const result = await fetch(`${API}/datasources/${encodeURIComponent(sourceId)}/tables`).then((r) => r.json());
            if (result.code !== 200) return [];
            if (Array.isArray(result.data)) return result.data;
            if (Array.isArray(result.data?.items)) return result.data.items;
            return [];
        } catch (_) {
            return [];
        }
    }

    const getTaskSchema = (row) => txt(row.database_name || row.schema_name || 'public', 'public');
    const getTaskTableId = (row) => txt(row.table_id || row.id || '', '');

    function ensureTaskSchemaSelect() {
        const sourceSel = document.getElementById('tlTaskSourceSelect');
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!sourceSel || !tableSel) return null;

        let schemaSel = document.getElementById('tlTaskSchemaSelect');
        if (!schemaSel) {
            schemaSel = document.createElement('select');
            schemaSel.id = 'tlTaskSchemaSelect';
            schemaSel.innerHTML = '<option value="">全部Schema</option>';
            schemaSel.addEventListener('change', () => window.filterTableLevelTaskTablesBySchema?.());
            tableSel.parentNode?.insertBefore(schemaSel, tableSel);
        }
        return schemaSel;
    }

    function fillTaskSchemaOptions(tables) {
        const schemaSel = ensureTaskSchemaSelect();
        if (!schemaSel) return;
        const current = schemaSel.value || '';
        const schemaSet = new Set();
        tables.forEach((x) => schemaSet.add(getTaskSchema(x)));
        const schemas = Array.from(schemaSet).sort((a, b) => a.localeCompare(b));
        schemaSel.innerHTML = '<option value="">全部Schema</option>' + schemas.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
        if (current && schemas.includes(current)) schemaSel.value = current;
    }

    function fillTaskTableOptions(tables, schema) {
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!tableSel) return;
        const current = tableSel.value || '';
        const rows = schema ? tables.filter((x) => getTaskSchema(x) === schema) : tables;
        tableSel.innerHTML = '<option value="">全部数据表</option>' + rows.map((x) => {
            const tableId = getTaskTableId(x);
            if (!tableId) return '';
            const tableName = txt(x.table_name, '');
            const tableCn = txt(x.table_name_cn, '');
            const schemaName = getTaskSchema(x);
            const label = tableCn !== '-' && tableCn ? `${schemaName}.${tableName} (${tableCn})` : `${schemaName}.${tableName}`;
            return `<option value="${esc(tableId)}">${esc(label)}</option>`;
        }).filter(Boolean).join('');
        if (current && Array.from(tableSel.options).some((o) => o.value === current)) tableSel.value = current;
    }

    window.filterTableLevelTaskTablesBySchema = function () {
        const all = Array.isArray(window.__tlTaskTablesCache) ? window.__tlTaskTablesCache : [];
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(all, schema);
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (tableSel) tableSel.innerHTML = '<option value="">全部数据表</option>';
        const schemaSel = ensureTaskSchemaSelect();
        if (schemaSel) schemaSel.innerHTML = '<option value="">全部Schema</option>';

        if (!sourceId) {
            window.__tlTaskTablesCache = [];
            return;
        }

        const tables = await fetchTaskTables(sourceId);
        window.__tlTaskTablesCache = tables;
        fillTaskSchemaOptions(tables);
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(tables, schema);
    };

    function patchTaskArea() {
        ensureTaskSchemaSelect();
        const sourceSel = document.getElementById('tlTaskSourceSelect');
        if (sourceSel && !sourceSel.__tlTaskBindPatchedByFinalFusion) {
            sourceSel.__tlTaskBindPatchedByFinalFusion = true;
            sourceSel.addEventListener('change', () => window.loadTableLevelTables?.());
        }
    }

    function patchLoadPage() {
        const raw = window.loadTableLevelProbePage;
        if (typeof raw !== 'function' || raw.__tlTaskPatchedByFinalFusion) return;
        const wrapped = function (container, pageId) {
            raw(container, pageId);
            patchTaskArea();
            setTimeout(() => patchTaskArea(), 0);
            setTimeout(() => window.loadTableLevelTables?.(), 0);
        };
        wrapped.__tlTaskPatchedByFinalFusion = true;
        window.loadTableLevelProbePage = wrapped;
    }

    function patchProbeTaskTypeName() {
        if (window.__probeTaskTypeNamePatchedByFinalFusion) return;
        const raw = (typeof window.getTaskTypeName === 'function') ? window.getTaskTypeName : null;
        window.getTaskTypeName = function (type) {
            const code = String(type || '').toLowerCase();
            if (code === 'table_level' || code === 'task_level') return '表级数据探查';
            return raw ? raw(type) : (type || '-');
        };
        window.__probeTaskTypeNamePatchedByFinalFusion = true;
    }

    function ensureProbeTaskTypeFilterOption() {
        const sel = document.getElementById('taskTypeFilter');
        if (!sel) return;
        if (sel.querySelector('option[value="table_level"]')) return;
        const opt = document.createElement('option');
        opt.value = 'table_level';
        opt.textContent = '表级数据探查';
        sel.appendChild(opt);
    }

    function patchProbeTasksPageRender() {
        const raw = window.loadProbeTasksPage;
        if (typeof raw !== 'function' || raw.__probeTaskTypeFilterPatchedByFinalFusion) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureProbeTaskTypeFilterOption, 0);
            setTimeout(ensureProbeTaskTypeFilterOption, 300);
        };
        wrapped.__probeTaskTypeFilterPatchedByFinalFusion = true;
        window.loadProbeTasksPage = wrapped;
    }

    function patchLogicalForeignSubtypeName() {
        if (window.__patchLogicalForeignSubtypeNameByFinalFusion) return;
        const raw = (typeof window.getResultSubTypeName === 'function') ? window.getResultSubTypeName : null;
        window.getResultSubTypeName = function (subType) {
            const code = String(subType || '').toUpperCase();
            if (code === 'LOGICAL_FOREIGN_KEY_FIELD') return '逻辑外键字段';
            return raw ? raw(subType) : (subType || '-');
        };
        window.__patchLogicalForeignSubtypeNameByFinalFusion = true;
    }

    function ensureLogicalForeignSubtypeOption() {
        const subtypeSel = document.getElementById('cfFilterResultSubType');
        if (!subtypeSel) return;
        if (subtypeSel.querySelector('option[value="LOGICAL_FOREIGN_KEY_FIELD"]')) return;
        const opt = document.createElement('option');
        opt.value = 'LOGICAL_FOREIGN_KEY_FIELD';
        opt.textContent = '逻辑外键字段';
        subtypeSel.appendChild(opt);
    }

    function patchCodeFieldPageRender() {
        const raw = window.loadCodeFieldProbePage;
        if (typeof raw !== 'function' || raw.__logicalFkSubtypePatchedByFinalFusion) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureLogicalForeignSubtypeOption, 0);
            setTimeout(ensureLogicalForeignSubtypeOption, 300);
        };
        wrapped.__logicalFkSubtypePatchedByFinalFusion = true;
        window.loadCodeFieldProbePage = wrapped;
    }

    function applyAll() {
        patchRender();
        patchTaskArea();
        patchLoadPage();
        patchProbeTaskTypeName();
        patchProbeTasksPageRender();
        ensureProbeTaskTypeFilterOption();
        patchLogicalForeignSubtypeName();
        ensureLogicalForeignSubtypeOption();
        patchCodeFieldPageRender();

        window.getCFJudgmentTooltipText = function () {
            return [
                '判定结果规则（定量）：',
                '输入：a=交集数，b=标准代码数，c=字段去重数，table_row_count=数据表总行数。',
                '基础规则：按数据类型/枚举/格式判定。',
                '时间增量字段子类型：仅当字段为日期时间类型，且 c=total_count 且 c=table_row_count 且 c>1。',
                '覆盖1：a=c 且 c>=50 -> 代码字段。',
                '覆盖2：enum_count>=100 且 (c-a)/b>=20% -> 非代码字段。'
            ].join('\n');
        };
    }

    applyAll();
    setTimeout(applyAll, 0);
    setTimeout(applyAll, 300);
    setTimeout(applyAll, 1000);
})();

// === Integrated Patch (2026-04-01): absorb table_level_* hotfix files ===
(function () {
    if (window.__jsIntegratedPatch20260401) return;
    window.__jsIntegratedPatch20260401 = true;

    const API = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const note = (m, t = 'info') => (typeof showNotification === 'function' ? showNotification(m, t) : console.log(t, m));
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : String(num(v, 0)));

    function renderTrendSparkline(points) {
        const arr = Array.isArray(points) ? points : [];
        if (!arr.length) return '';
        const values = arr.map((p) => num((typeof p === 'object') ? p.count : p));
        if (!values.length) return '';
        const w = 110;
        const h = 24;
        const minV = Math.min(...values);
        const maxV = Math.max(...values);
        const span = Math.max(1, maxV - minV);
        const step = values.length > 1 ? w / (values.length - 1) : w;
        const d = values.map((v, i) => {
            const x = i * step;
            const y = h - ((v - minV) / span) * h;
            return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
        const last = values[values.length - 1];
        const tip = arr.map((p, i) => `${txt(p?.date, `D${i + 1}`)}: ${fmtNum(values[i])}`).join(' | ');
        return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="近7日增量趋势" title="${esc(tip)}" style="display:block;"><path d="${d}" fill="none" stroke="#43a047" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><circle cx="${w}" cy="${(h - ((last - minV) / span) * h).toFixed(1)}" r="2.2" fill="#2e7d32"></circle></svg>`;
    }

    const metricTitle = (metric) => ({
        sensitive_field_count: '敏感字段明细',
        high_completeness_fields: '高完整度字段明细',
        mid_completeness_fields: '中完整度字段明细',
        low_completeness_fields: '低完整度字段明细',
        code_field_count: '代码字段明细',
        suspect_field_count: '疑似代码字段明细',
        non_code_field_count: '非代码字段明细',
        logical_foreign_key_count: '逻辑外键字段明细'
    }[metric] || '字段明细');

    const metricColumns = (metric) => (
        metric === 'sensitive_field_count'
            ? ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time']
            : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                ? ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time']
                : ['field_name', 'field_name_cn', 'probe_result', 'result_sub_type', 'enum_count', 'standard_code_match', 'probed_at']
    );

    function colLabel(metric, key) {
        const common = { field_name: '字段名', field_name_cn: '字段中文名' };
        const sensitive = {
            sensitive_type: '敏感类型',
            sensitive_level: '敏感等级',
            score: '得分',
            match_rate: '匹配率',
            detection_time: '检测时间'
        };
        const quality = {
            completeness_rate: '完整率',
            uniqueness_rate: '唯一率',
            total_count: '总行数',
            null_count: '空值行数',
            check_time: '检测时间'
        };
        const code = {
            probe_result: '判定结果',
            result_sub_type: '子类型',
            enum_count: '枚举值数',
            standard_code_match: '标准匹配',
            probed_at: '检测时间'
        };
        const dict = metric === 'sensitive_field_count'
            ? sensitive
            : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                ? quality
                : code;
        return dict[key] || common[key] || key;
    }

    function translateSensitiveType(v) {
        const code = String(v || '').toUpperCase();
        return ({
            PHONE: '手机号',
            MOBILE: '手机号',
            EMAIL: '邮箱',
            ID_CARD: '身份证号',
            BANK_CARD: '银行卡号',
            PERCENTAGE: '百分比',
            NAME: '姓名',
            ADDRESS: '地址',
            BIRTHDAY: '生日'
        }[code] || txt(v));
    }

    function translateSensitiveLevel(v) {
        const code = String(v || '').toUpperCase();
        return ({ EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' }[code] || txt(v));
    }

    function translateProbeResult(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getProbeResultName === 'function') return getProbeResultName(code);
        return ({ CODE_FIELD: '代码字段', SUSPECT_CODE_FIELD: '疑似代码字段', NOT_CODE_FIELD: '非代码字段' }[code] || txt(v));
    }

    function translateResultSubType(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
        return txt(v);
    }

    function percentBar(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        const safe = Math.max(0, Math.min(100, n));
        return `<div class="data-bar-container"><div class="data-bar-fill" style="width:${safe}%;"></div><span class="data-bar-value">${safe.toFixed(2)}%</span></div>`;
    }

    function cellHtml(metric, key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') return percentBar(value);
        if (key === 'score') {
            const n = Number(value);
            return Number.isFinite(n) ? n.toFixed(2) : esc(txt(value));
        }
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return esc(fmtNum(value));
        if (key === 'sensitive_type') return esc(translateSensitiveType(value));
        if (key === 'sensitive_level') return esc(translateSensitiveLevel(value));
        if (key === 'probe_result') {
            const code = String(value || '').toUpperCase();
            const label = translateProbeResult(value);
            return `<span class="result-badge result-${esc(code)}">${esc(label)}</span>`;
        }
        if (key === 'standard_code_match') {
            if (!value || typeof value !== 'object') return '<span style="color:#8c8c8c;">-</span>';
            const matched = !!value.matched && !!value.matched_table;
            if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
            const rate = Number(value.match_rate || 0);
            const rateText = Number.isFinite(rate) ? `${rate.toFixed(2)}%` : '-';
            return `${esc(txt(value.matched_table))}(${rateText})`;
        }
        if (key === 'result_sub_type') return esc(translateResultSubType(value));
        return esc(txt(value));
    }

    window.__tlOpenFromPayload = function (payload, metric) {
        try {
            const obj = JSON.parse(decodeURIComponent(payload || '') || '{}');
            return window.openTableLevelDrilldown?.(obj.s || '', obj.t || '', obj.n || '', metric);
        } catch (err) {
            note(`打开明细失败: ${err.message}`, 'error');
        }
    };

    window.openTableLevelDrilldown = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) {
            note('明细查询参数不完整', 'warning');
            return;
        }
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);

        if (typeof showLoading === 'function') showLoading();
        try {
            const result = await fetch(`${API}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (result.code !== 200) {
                note(result.message || '加载明细失败', 'error');
                return;
            }
            const rows = Array.isArray(result.data) ? result.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const keys = Object.keys(rows[0] || {});
            const preferred = metricColumns(metric);
            const cols = preferred.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferred.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${cols.map((k) => `<th>${esc(colLabel(metric, k))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${cols.map((k) => `<td>${cellHtml(metric, k, r[k])}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    function patchRender() {
        const rawRender = window.renderTableLevelReport;
        if (typeof rawRender !== 'function' || rawRender.__tlPatchedByIntegratedMerge) return;

        const wrapped = function (data) {
            rawRender(data);
            try {
                const rows = Array.isArray(data?.items) ? data.items : [];
                const tableEl = document.querySelector('#tlReportContainer .tl-report-table');
                if (!tableEl) return;
                const headRow = tableEl.querySelector('thead tr');
                if (!headRow) return;

                if (!headRow.querySelector('th.tl-logical-fk-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-logical-fk-col';
                    th.textContent = '逻辑外键字段数';
                    const refTh = headRow.children[6] || null;
                    headRow.insertBefore(th, refTh);
                }

                if (!headRow.querySelector('th.tl-trend-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-trend-col';
                    th.textContent = '近7日增量趋势';
                    const refTh = headRow.children[11] || null;
                    headRow.insertBefore(th, refTh);
                }

                const trList = tableEl.querySelectorAll('tbody tr');
                if (!trList.length) return;

                const logicalFkInserted = !!headRow.querySelector('th.tl-logical-fk-col');
                const trendInserted = !!headRow.querySelector('th.tl-trend-col');
                const metricOffset = (logicalFkInserted ? 1 : 0) + (trendInserted ? 1 : 0);
                const metricCols = [
                    ['sensitive_field_count', 10 + metricOffset],
                    ['high_completeness_fields', 11 + metricOffset],
                    ['mid_completeness_fields', 12 + metricOffset],
                    ['low_completeness_fields', 13 + metricOffset],
                    ['code_field_count', 14 + metricOffset],
                    ['suspect_field_count', 15 + metricOffset],
                    ['non_code_field_count', 16 + metricOffset]
                ];

                trList.forEach((tr, i) => {
                    const row = rows[i] || {};

                    if (logicalFkInserted) {
                        let fkTd = tr.querySelector('td.tl-logical-fk-col');
                        if (!fkTd) {
                            fkTd = document.createElement('td');
                            fkTd.className = 'tl-logical-fk-col';
                            const refTd = tr.children[6] || null;
                            tr.insertBefore(fkTd, refTd);
                        }
                        const payload = encodeURIComponent(JSON.stringify({
                            s: txt(row.source_id, ''),
                            t: txt(row.table_id, ''),
                            n: txt(row.table_name, '')
                        }));
                        fkTd.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','logical_foreign_key_count')">${fmtNum(row.logical_foreign_key_count || 0)}</a>`;
                    }

                    const avgTd = tr.cells[10];
                    if (avgTd) {
                        const avgText = row.avg_daily_increment_7d === null || row.avg_daily_increment_7d === undefined ? '-' : fmtNum(row.avg_daily_increment_7d);
                        avgTd.textContent = avgText;
                    }

                    if (trendInserted) {
                        let trendTd = tr.querySelector('td.tl-trend-col');
                        if (!trendTd) {
                            trendTd = document.createElement('td');
                            trendTd.className = 'tl-trend-col';
                            const refTd = tr.children[11] || null;
                            tr.insertBefore(trendTd, refTd);
                        }
                        const trendSvg = renderTrendSparkline(row.daily_increment_trend_7d || []);
                        trendTd.innerHTML = trendSvg || '<span style="color:#8c8c8c;">-</span>';
                    }

                    metricCols.forEach(([metric, idx]) => {
                        const td = tr.cells[idx];
                        if (!td) return;
                        const payload = encodeURIComponent(JSON.stringify({
                            s: txt(row.source_id, ''),
                            t: txt(row.table_id, ''),
                            n: txt(row.table_name, '')
                        }));
                        td.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','${metric}')">${fmtNum(row[metric] || 0)}</a>`;
                    });
                });
            } catch (err) {
                console.warn('table-level integrated render patch failed:', err);
            }
        };

        wrapped.__tlPatchedByIntegratedMerge = true;
        window.renderTableLevelReport = wrapped;
    }

    async function fetchTaskTables(sourceId) {
        if (!sourceId) return [];
        try {
            const result = await fetch(`${API}/datasources/${encodeURIComponent(sourceId)}/tables`).then((r) => r.json());
            if (result.code !== 200) return [];
            if (Array.isArray(result.data)) return result.data;
            if (Array.isArray(result.data?.items)) return result.data.items;
            return [];
        } catch (_) {
            return [];
        }
    }

    const getTaskSchema = (row) => txt(row.database_name || row.schema_name || 'public', 'public');
    const getTaskTableId = (row) => txt(row.table_id || row.id || '', '');

    function ensureTaskSchemaSelect() {
        const sourceSel = document.getElementById('tlTaskSourceSelect');
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!sourceSel || !tableSel) return null;

        let schemaSel = document.getElementById('tlTaskSchemaSelect');
        if (!schemaSel) {
            schemaSel = document.createElement('select');
            schemaSel.id = 'tlTaskSchemaSelect';
            schemaSel.innerHTML = '<option value="">全部Schema</option>';
            schemaSel.addEventListener('change', () => window.filterTableLevelTaskTablesBySchema?.());
            tableSel.parentNode?.insertBefore(schemaSel, tableSel);
        }
        return schemaSel;
    }

    function fillTaskSchemaOptions(tables) {
        const schemaSel = ensureTaskSchemaSelect();
        if (!schemaSel) return;
        const current = schemaSel.value || '';
        const schemaSet = new Set();
        tables.forEach((x) => schemaSet.add(getTaskSchema(x)));
        const schemas = Array.from(schemaSet).sort((a, b) => a.localeCompare(b));
        schemaSel.innerHTML = '<option value="">全部Schema</option>' + schemas.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
        if (current && schemas.includes(current)) schemaSel.value = current;
    }

    function fillTaskTableOptions(tables, schema) {
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!tableSel) return;
        const current = tableSel.value || '';
        const rows = schema ? tables.filter((x) => getTaskSchema(x) === schema) : tables;
        tableSel.innerHTML = '<option value="">全部数据表</option>' + rows.map((x) => {
            const tableId = getTaskTableId(x);
            if (!tableId) return '';
            const tableName = txt(x.table_name, '');
            const tableCn = txt(x.table_name_cn, '');
            const schemaName = getTaskSchema(x);
            const label = tableCn !== '-' && tableCn ? `${schemaName}.${tableName} (${tableCn})` : `${schemaName}.${tableName}`;
            return `<option value="${esc(tableId)}">${esc(label)}</option>`;
        }).filter(Boolean).join('');
        if (current && Array.from(tableSel.options).some((o) => o.value === current)) tableSel.value = current;
    }

    window.filterTableLevelTaskTablesBySchema = function () {
        const all = Array.isArray(window.__tlTaskTablesCache) ? window.__tlTaskTablesCache : [];
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(all, schema);
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (tableSel) tableSel.innerHTML = '<option value="">全部数据表</option>';
        const schemaSel = ensureTaskSchemaSelect();
        if (schemaSel) schemaSel.innerHTML = '<option value="">全部Schema</option>';
        if (!sourceId) {
            window.__tlTaskTablesCache = [];
            return;
        }
        const tables = await fetchTaskTables(sourceId);
        window.__tlTaskTablesCache = tables;
        fillTaskSchemaOptions(tables);
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(tables, schema);
    };

    function patchTaskArea() {
        ensureTaskSchemaSelect();
        const sourceSel = document.getElementById('tlTaskSourceSelect');
        if (sourceSel && !sourceSel.__tlTaskBindPatchedByMerge) {
            sourceSel.__tlTaskBindPatchedByMerge = true;
            sourceSel.addEventListener('change', () => window.loadTableLevelTables?.());
        }
    }

    function patchLoadPage() {
        const raw = window.loadTableLevelProbePage;
        if (typeof raw !== 'function' || raw.__tlTaskPatchedByIntegratedMerge) return;
        const wrapped = function (container, pageId) {
            raw(container, pageId);
            patchTaskArea();
            setTimeout(() => patchTaskArea(), 0);
            setTimeout(() => window.loadTableLevelTables?.(), 0);
        };
        wrapped.__tlTaskPatchedByIntegratedMerge = true;
        window.loadTableLevelProbePage = wrapped;
    }

    function patchProbeTaskTypeName() {
        if (window.__probeTaskTypeNamePatchedByMerge) return;
        const raw = (typeof window.getTaskTypeName === 'function') ? window.getTaskTypeName : null;
        window.getTaskTypeName = function (type) {
            const code = String(type || '').toLowerCase();
            if (code === 'table_level' || code === 'task_level') return '表级数据探查';
            return raw ? raw(type) : (type || '-');
        };
        window.__probeTaskTypeNamePatchedByMerge = true;
    }

    function ensureProbeTaskTypeFilterOption() {
        const sel = document.getElementById('taskTypeFilter');
        if (!sel) return;
        if (sel.querySelector('option[value="table_level"]')) return;
        const opt = document.createElement('option');
        opt.value = 'table_level';
        opt.textContent = '表级数据探查';
        sel.appendChild(opt);
    }

    function patchProbeTasksPageRender() {
        const raw = window.loadProbeTasksPage;
        if (typeof raw !== 'function' || raw.__probeTaskTypeFilterPatchedByMerge) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureProbeTaskTypeFilterOption, 0);
            setTimeout(ensureProbeTaskTypeFilterOption, 300);
        };
        wrapped.__probeTaskTypeFilterPatchedByMerge = true;
        window.loadProbeTasksPage = wrapped;
    }

    function patchLogicalForeignSubtypeName() {
        if (window.__patchLogicalForeignSubtypeNameByMerge) return;
        const raw = (typeof window.getResultSubTypeName === 'function') ? window.getResultSubTypeName : null;
        window.getResultSubTypeName = function (subType) {
            const code = String(subType || '').toUpperCase();
            if (code === 'LOGICAL_FOREIGN_KEY_FIELD') return '逻辑外键字段';
            return raw ? raw(subType) : (subType || '-');
        };
        window.__patchLogicalForeignSubtypeNameByMerge = true;
    }

    function ensureLogicalForeignSubtypeOption() {
        const subtypeSel = document.getElementById('cfFilterResultSubType');
        if (!subtypeSel) return;
        if (subtypeSel.querySelector('option[value="LOGICAL_FOREIGN_KEY_FIELD"]')) return;
        const opt = document.createElement('option');
        opt.value = 'LOGICAL_FOREIGN_KEY_FIELD';
        opt.textContent = '逻辑外键字段';
        subtypeSel.appendChild(opt);
    }

    function patchCodeFieldPageRender() {
        const raw = window.loadCodeFieldProbePage;
        if (typeof raw !== 'function' || raw.__logicalFkSubtypePatchedByMerge) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureLogicalForeignSubtypeOption, 0);
            setTimeout(ensureLogicalForeignSubtypeOption, 300);
        };
        wrapped.__logicalFkSubtypePatchedByMerge = true;
        window.loadCodeFieldProbePage = wrapped;
    }

    function applyAll() {
        patchRender();
        patchTaskArea();
        patchLoadPage();
        patchProbeTaskTypeName();
        patchProbeTasksPageRender();
        ensureProbeTaskTypeFilterOption();
        patchLogicalForeignSubtypeName();
        ensureLogicalForeignSubtypeOption();
        patchCodeFieldPageRender();

        window.getCFJudgmentTooltipText = function () {
            return [
                '判定结果规则（定量）：',
                '输入：a=交集数，b=标准代码数，c=字段去重数，table_row_count=数据表总行数。',
                '基础规则：按数据类型/枚举/格式判定。',
                '时间增量字段子类型：仅当字段为日期时间类型，且 c=total_count 且 c=table_row_count 且 c>1。',
                '覆盖1：a=c 且 c>=50 -> 代码字段。',
                '覆盖2：enum_count>=100 且 (c-a)/b>=20% -> 非代码字段。'
            ].join('\n');
        };
    }

    applyAll();
    setTimeout(applyAll, 0);
    setTimeout(applyAll, 300);
    setTimeout(applyAll, 1000);
})();

// === End Override: ensure table-level metric click works and modal is localized ===
(function () {
    if (window.__tlEndOverrideApplied) return;
    window.__tlEndOverrideApplied = true;

    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const fmtNum = (v) => {
        const n = Number(v);
        if (!Number.isFinite(n)) return '0';
        return typeof formatScientificNumber === 'function' ? formatScientificNumber(n) : String(n);
    };
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const api = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';

    const metricTitle = (m) => ({
        sensitive_field_count: '敏感字段明细',
        high_completeness_fields: '高完整度字段明细',
        mid_completeness_fields: '中完整度字段明细',
        low_completeness_fields: '低完整度字段明细',
        code_field_count: '代码字段明细',
        suspect_field_count: '疑似代码字段明细',
        non_code_field_count: '非代码字段明细'
    }[m] || '字段明细');

    const colLabel = (m, k) => {
        const common = { field_name: '字段名' };
        const s = { sensitive_type: '敏感类型', sensitive_level: '敏感等级', score: '得分', match_rate: '匹配率', detection_time: '检测时间' };
        const q = { completeness_rate: '完整率', uniqueness_rate: '唯一率', total_count: '总行数', null_count: '空值行数', check_time: '检测时间' };
        const c = { probe_result: '判定结果', result_sub_type: '子类型', enum_count: '枚举值数', probed_at: '检测时间' };
        const dict = m === 'sensitive_field_count' ? s : ((m === 'high_completeness_fields' || m === 'mid_completeness_fields' || m === 'low_completeness_fields') ? q : c);
        return dict[k] || common[k] || k;
    };

    const cellValue = (k, v) => {
        if (v === null || v === undefined || v === '') return '-';
        if (k === 'match_rate' || k === 'completeness_rate' || k === 'uniqueness_rate') {
            const n = Number(v);
            return Number.isFinite(n) ? `${n.toFixed(2)}%` : '-';
        }
        if (k === 'score') {
            const n = Number(v);
            return Number.isFinite(n) ? n.toFixed(2) : txt(v);
        }
        if (k === 'total_count' || k === 'null_count' || k === 'enum_count') return fmtNum(v);
        if (k === 'probe_result') {
            const code = String(v || '').toUpperCase();
            if (typeof getProbeResultName === 'function') return getProbeResultName(code);
            return { CODE_FIELD: '代码字段', SUSPECT_CODE_FIELD: '疑似代码字段', NOT_CODE_FIELD: '非代码字段' }[code] || txt(v);
        }
        if (k === 'result_sub_type') {
            const code = String(v || '').toUpperCase();
            if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
            return txt(v);
        }
        return txt(v);
    };

    window.__tlOpenFromPayload = function (payload, metric) {
        try {
            const obj = JSON.parse(decodeURIComponent(payload || '') || '{}');
            return window.openTableLevelDrilldown(obj.s || '', obj.t || '', obj.n || '', metric);
        } catch (err) {
            note(`打开明细失败: ${err.message}`, 'error');
        }
    };

    window.openTableLevelDrilldown = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) return note('明细查询参数不完整', 'warning');
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);
        if (typeof showLoading === 'function') showLoading();
        try {
            const res = await fetch(`${api}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (res.code !== 200) return note(res.message || '加载明细失败', 'error');
            const rows = Array.isArray(res.data) ? res.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const preferred = metric === 'sensitive_field_count'
                ? ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time']
                : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                    ? ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time']
                    : ['field_name', 'probe_result', 'result_sub_type', 'enum_count', 'probed_at'];
            const keys = Object.keys(rows[0] || {});
            const cols = preferred.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferred.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${cols.map((k) => `<th>${esc(colLabel(metric, k))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${cols.map((k) => `<td>${esc(cellValue(k, r[k]))}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    const oldRender = window.renderTableLevelReport;
    window.renderTableLevelReport = function (data) {
        if (typeof oldRender === 'function') oldRender(data);
        try {
            const rows = Array.isArray(data?.items) ? data.items : [];
            const trList = document.querySelectorAll('#tlReportContainer .tl-report-table tbody tr');
            if (!trList || !trList.length) return;
            const metricCols = [
                ['sensitive_field_count', 10],
                ['high_completeness_fields', 11],
                ['mid_completeness_fields', 12],
                ['low_completeness_fields', 13],
                ['code_field_count', 14],
                ['suspect_field_count', 15],
                ['non_code_field_count', 16]
            ];
            trList.forEach((tr, idx) => {
                const row = rows[idx] || {};
                metricCols.forEach(([metric, colIdx]) => {
                    const td = tr.cells[colIdx];
                    if (!td) return;
                    const payload = encodeURIComponent(JSON.stringify({
                        s: txt(row.source_id, ''),
                        t: txt(row.table_id, ''),
                        n: txt(row.table_name, '')
                    }));
                    td.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','${metric}')">${fmtNum(row[metric] || 0)}</a>`;
                });
            });
        } catch (err) {
            console.warn('table-level metric link enhance failed:', err);
        }
    };
})();

// === Final Stable Override: Table-level click + drilldown modal UX ===
(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const api = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const pager = (p, ps, fn) => (typeof generatePageButtons === 'function' ? generatePageButtons(p, ps, fn) : '');
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : String(num(v, 0)));
    const fmtList = (arr) => Array.isArray(arr) && arr.length ? esc(arr.join(', ')) : '-';

    function metricTitle(metric) {
        return {
            sensitive_field_count: '敏感字段明细',
            high_completeness_fields: '高完整度字段明细',
            mid_completeness_fields: '中完整度字段明细',
            low_completeness_fields: '低完整度字段明细',
            code_field_count: '代码字段明细',
            suspect_field_count: '疑似代码字段明细',
            non_code_field_count: '非代码字段明细'
        }[metric] || '字段明细';
    }

    function colLabel(metric, key) {
        const common = { field_name: '字段名' };
        const s = { sensitive_type: '敏感类型', sensitive_level: '敏感等级', score: '得分', match_rate: '匹配率', detection_time: '检测时间' };
        const q = { completeness_rate: '完整率', uniqueness_rate: '唯一率', total_count: '总行数', null_count: '空值行数', check_time: '检测时间' };
        const c = { probe_result: '判定结果', result_sub_type: '子类型', enum_count: '枚举值数', probed_at: '检测时间' };
        const dict = metric === 'sensitive_field_count' ? s : ((metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') ? q : c);
        return dict[key] || common[key] || key;
    }

    function cellValue(key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') {
            const n = Number(value);
            return Number.isFinite(n) ? `${n.toFixed(2)}%` : '-';
        }
        if (key === 'score') {
            const n = Number(value);
            return Number.isFinite(n) ? n.toFixed(2) : txt(value);
        }
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return fmtNum(value);
        if (key === 'probe_result') {
            const code = String(value || '').toUpperCase();
            if (typeof getProbeResultName === 'function') return getProbeResultName(code);
            return { CODE_FIELD: '代码字段', SUSPECT_CODE_FIELD: '疑似代码字段', NOT_CODE_FIELD: '非代码字段' }[code] || txt(value);
        }
        if (key === 'result_sub_type') {
            const code = String(value || '').toUpperCase();
            if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
            return txt(value);
        }
        if (key === 'sensitive_level') {
            const code = String(value || '').toUpperCase();
            return { EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' }[code] || txt(value);
        }
        if (key === 'sensitive_type') {
            const code = String(value || '').toUpperCase();
            return {
                PHONE: '手机号', MOBILE: '手机号', EMAIL: '邮箱', ID_CARD: '身份证号', BANK_CARD: '银行卡号', PERCENTAGE: '百分比',
                NAME: '姓名', ADDRESS: '地址', BIRTHDAY: '生日'
            }[code] || txt(value);
        }
        return txt(value);
    }

    function typeTag(row) {
        const typeCode = txt(row.table_type, '').toUpperCase();
        const label = txt(row.table_type_label, '-');
        const cls = (typeCode === 'DIM' || /维/.test(label)) ? 'tl-tag-dim' : 'tl-tag-fact';
        const conf = Number(row.table_type_confidence);
        const confText = Number.isFinite(conf) ? `${conf.toFixed(1)}%` : '-';
        return `<span class="tl-tag ${cls}">${esc(label)}</span><span class="tl-conf">${confText}</span>`;
    }

    function rateBar(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        const safe = Math.max(0, Math.min(100, n));
        return `<div class="data-bar-container cp-data-bar-green"><div class="data-bar-fill" style="width:${safe}%;"></div><span class="data-bar-value">${safe.toFixed(2)}%</span></div>`;
    }

    window.__tlOpenFromPayload = function (payload, metric) {
        try {
            const raw = decodeURIComponent(payload || '');
            const obj = JSON.parse(raw || '{}');
            return window.openTableLevelDrilldown?.(obj.s || '', obj.t || '', obj.n || '', metric);
        } catch (err) {
            note(`打开明细失败: ${err.message}`, 'error');
        }
    };

    function metricLink(row, metric, value) {
        const payload = encodeURIComponent(JSON.stringify({
            s: txt(row.source_id, ''),
            t: txt(row.table_id, ''),
            n: txt(row.table_name, '')
        }));
        return `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','${metric}')">${fmtNum(value || 0)}</a>`;
    }

    window.openTableLevelDrilldown = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) return note('明细查询参数不完整', 'warning');
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);
        if (typeof showLoading === 'function') showLoading();
        try {
            const result = await fetch(`${api}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (result.code !== 200) return note(result.message || '加载明细失败', 'error');
            const rows = Array.isArray(result.data) ? result.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const preferred = metric === 'sensitive_field_count'
                ? ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time']
                : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                    ? ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time']
                    : ['field_name', 'probe_result', 'result_sub_type', 'enum_count', 'probed_at'];
            const keys = Object.keys(rows[0] || {});
            const cols = preferred.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferred.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${cols.map((k) => `<th>${esc(colLabel(metric, k))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${cols.map((k) => `<td>${esc(cellValue(k, r[k]))}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.renderTableLevelReport = function (data) {
        const container = document.getElementById('tlReportContainer');
        const pagination = document.getElementById('tlReportPagination');
        if (!container) return;
        const items = Array.isArray(data?.items) ? data.items : [];
        const total = num(data?.total, 0);
        const page = num(data?.page, 1);
        const pages = num(data?.pages, 0);
        const perPage = num(data?.per_page, 50);
        if (!items.length) {
            container.innerHTML = '<div class="empty-state"><p>暂无表级探查结果</p></div>';
            if (pagination) pagination.innerHTML = '';
            return;
        }
        const rowsHtml = items.map((row) => `
            <tr>
                <td>${esc(txt(row.table_name))}</td>
                <td>${esc(txt(row.table_name_cn))}</td>
                <td>${typeTag(row)}</td>
                <td>${fmtNum(row.row_count || 0)}</td>
                <td>${fmtList(row.physical_primary_keys)}</td>
                <td>${fmtList(row.logical_primary_keys)}</td>
                <td>${esc(txt(row.time_increment_field))}</td>
                <td>${esc(txt(row.time_increment_min))}</td>
                <td>${esc(txt(row.time_increment_max))}</td>
                <td>${row.avg_daily_increment_7d === null || row.avg_daily_increment_7d === undefined ? '-' : fmtNum(row.avg_daily_increment_7d)}</td>
                <td>${metricLink(row, 'sensitive_field_count', row.sensitive_field_count)}</td>
                <td>${metricLink(row, 'high_completeness_fields', row.high_completeness_fields)}</td>
                <td>${metricLink(row, 'mid_completeness_fields', row.mid_completeness_fields)}</td>
                <td>${metricLink(row, 'low_completeness_fields', row.low_completeness_fields)}</td>
                <td>${metricLink(row, 'code_field_count', row.code_field_count)}</td>
                <td>${metricLink(row, 'suspect_field_count', row.suspect_field_count)}</td>
                <td>${metricLink(row, 'non_code_field_count', row.non_code_field_count)}</td>
                <td>${rateBar(row.avg_standard_match_rate)}</td>
                <td>${esc(txt(row.aggregated_at))}</td>
            </tr>
        `).join('');
        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">表级探查报告</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="tlPerPage" class="per-page-select" onchange="loadTableLevelReport(1)">
                        <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                        <option value="200" ${perPage === 200 ? 'selected' : ''}>200条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive tl-report-wrapper">
                <table class="data-table tl-report-table">
                    <thead>
                        <tr>
                            <th>表名</th><th>表中文名</th><th>表类型</th><th>总行数</th><th>物理主键</th><th>逻辑主键</th><th>时间增量字段</th><th>时间增量最小日期</th><th>时间增量最大日期</th><th>近7日日均增量</th><th>敏感字段数</th><th>高完整度字段数</th><th>中完整度字段数</th><th>低完整度字段数</th><th>代码字段数</th><th>疑似代码字段数</th><th>非代码字段数</th><th>平均标准匹配率</th><th>聚合时间</th>
                        </tr>
                    </thead>
                    <tbody>${rowsHtml}</tbody>
                </table>
            </div>
        `;
        if (pagination) {
            pagination.innerHTML = pages > 0 ? `
                <button class="btn btn-secondary" onclick="loadTableLevelReport(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${page} / ${pages} 页</span>
                ${pager(page, pages, 'loadTableLevelReport')}
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
            ` : '';
        }
    };
})();

// === Final Modal UX Override: Table-level drilldown ===
(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const api = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const text = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const numFmt = (v) => {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        return typeof formatScientificNumber === 'function' ? formatScientificNumber(n) : String(n);
    };
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));

    const metricTitle = (metric) => ({
        sensitive_field_count: '敏感字段明细',
        high_completeness_fields: '高完整度字段明细',
        mid_completeness_fields: '中完整度字段明细',
        low_completeness_fields: '低完整度字段明细',
        code_field_count: '代码字段明细',
        suspect_field_count: '疑似代码字段明细',
        non_code_field_count: '非代码字段明细'
    }[metric] || '字段明细');

    function colLabel(metric, key) {
        const mapCommon = { field_name: '字段名' };
        const mapSensitive = {
            sensitive_type: '敏感类型',
            sensitive_level: '敏感等级',
            score: '得分',
            match_rate: '匹配率',
            detection_time: '检测时间'
        };
        const mapQuality = {
            completeness_rate: '完整率',
            uniqueness_rate: '唯一率',
            total_count: '总行数',
            null_count: '空值行数',
            check_time: '检测时间'
        };
        const mapCode = {
            probe_result: '判定结果',
            result_sub_type: '子类型',
            enum_count: '枚举值数',
            probed_at: '检测时间'
        };
        const dict = metric === 'sensitive_field_count'
            ? mapSensitive
            : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                ? mapQuality
                : mapCode;
        return dict[key] || mapCommon[key] || key;
    }

    function sensitiveTypeName(v) {
        const code = String(v || '').toUpperCase();
        const map = {
            PHONE: '手机号',
            MOBILE: '手机号',
            EMAIL: '邮箱',
            ID_CARD: '身份证号',
            BANK_CARD: '银行卡号',
            PERCENTAGE: '百分比',
            NAME: '姓名',
            ADDRESS: '地址',
            BIRTHDAY: '生日'
        };
        return map[code] || text(v);
    }

    function sensitiveLevelName(v) {
        const code = String(v || '').toUpperCase();
        const map = { EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' };
        return map[code] || text(v);
    }

    function probeResultName(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getProbeResultName === 'function') return getProbeResultName(code);
        const map = {
            CODE_FIELD: '代码字段',
            SUSPECT_CODE_FIELD: '疑似代码字段',
            NOT_CODE_FIELD: '非代码字段'
        };
        return map[code] || text(v);
    }

    function resultSubTypeName(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
        return text(v);
    }

    function cellValue(metric, key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') {
            const n = Number(value);
            return Number.isFinite(n) ? `${n.toFixed(2)}%` : '-';
        }
        if (key === 'score') {
            const n = Number(value);
            return Number.isFinite(n) ? n.toFixed(2) : text(value);
        }
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return numFmt(value);
        if (key === 'sensitive_type') return sensitiveTypeName(value);
        if (key === 'sensitive_level') return sensitiveLevelName(value);
        if (key === 'probe_result') return probeResultName(value);
        if (key === 'result_sub_type') return resultSubTypeName(value);
        return text(value);
    }

    window.openTableLevelDrilldown = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) return note('明细查询参数不完整', 'warning');
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);
        if (typeof showLoading === 'function') showLoading();
        try {
            const result = await fetch(`${api}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (result.code !== 200) return note(result.message || '加载明细失败', 'error');
            const rows = Array.isArray(result.data) ? result.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const preferredOrder = metric === 'sensitive_field_count'
                ? ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time']
                : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                    ? ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time']
                    : ['field_name', 'probe_result', 'result_sub_type', 'enum_count', 'probed_at'];
            const keys = Object.keys(rows[0] || {});
            const columns = preferredOrder.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferredOrder.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead>
                            <tr>${columns.map((k) => `<th>${esc(colLabel(metric, k))}</th>`).join('')}</tr>
                        </thead>
                        <tbody>
                            ${rows.map((r) => `<tr>${columns.map((k) => `<td>${esc(cellValue(metric, k, r[k]))}</td>`).join('')}</tr>`).join('')}
                        </tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };
})();
// === Backfill Block: Comprehensive Probe ===
(function () {
    const e = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const n = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const t = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const r = (v) => (Number.isFinite(Number(v)) ? `${Number(v).toFixed(2)}%` : '-');
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const pager = (p, ps, fn) => (typeof generatePageButtons === 'function' ? generatePageButtons(p, ps, fn) : '');

    async function getTables(sourceId) {
        if (!sourceId) return [];
        try {
            const x = await fetch(`${API_BASE}/datasources/${sourceId}/tables`).then((res) => res.json());
            if (x.code !== 200) return [];
            if (Array.isArray(x.data?.items)) return x.data.items;
            if (Array.isArray(x.data)) return x.data;
            return [];
        } catch (_) {
            return [];
        }
    }

    window.loadComprehensiveTables = async function () {
        const sourceId = document.getElementById('cpSourceSelect')?.value || '';
        const dbSel = document.getElementById('cpDatabaseSelect');
        const tbSel = document.getElementById('cpTableSelect');
        if (!dbSel || !tbSel) return;
        dbSel.innerHTML = '<option value="">选择数据库</option>';
        tbSel.innerHTML = '<option value="">选择数据表</option>';
        if (!sourceId) return;
        const tables = await getTables(sourceId);
        window.__cpTables = tables;
        const schemas = [...new Set(tables.map((x) => x.database_name || x.schema_name).filter(Boolean))].sort();
        dbSel.innerHTML += schemas.map((x) => `<option value="${e(x)}">${e(x)}</option>`).join('');
        window.filterComprehensiveTablesByDb();
    };

    window.filterComprehensiveTablesByDb = function () {
        const db = document.getElementById('cpDatabaseSelect')?.value || '';
        const tbSel = document.getElementById('cpTableSelect');
        if (!tbSel) return;
        const all = Array.isArray(window.__cpTables) ? window.__cpTables : [];
        const rows = db ? all.filter((x) => (x.database_name || x.schema_name || '') === db) : all;
        tbSel.innerHTML = '<option value="">选择数据表</option>' + rows.map((x) => {
            const name = t(x.table_name, '');
            const cn = t(x.table_name_cn, '');
            const schema = t(x.database_name || x.schema_name, 'public');
            const label = cn && cn !== '-' ? `${name} (${cn})` : name;
            const tableId = x.id ?? x.table_id ?? '';
            return `<option value="${e(tableId)}" data-schema="${e(schema)}" data-table-name="${e(name)}">${e(label)}</option>`;
        }).join('');
    };

    window.createComprehensiveProbeTasks = async function () {
        const sourceId = document.getElementById('cpSourceSelect')?.value || '';
        const sel = document.getElementById('cpTableSelect');
        const tableId = sel?.value || '';
        const opt = sel?.options?.[sel.selectedIndex];
        const schema = opt?.dataset?.schema || 'public';
        const table = opt?.dataset?.tableName || '';
        if (!sourceId) return note('请先选择任务数据源', 'warning');
        if (!tableId || !table) return note('请先选择数据表', 'warning');
        if (typeof showLoading === 'function') showLoading();
        try {
            const p1 = fetch(`${API_BASE}/probe/tasks`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_type: 'quality', source_id: sourceId, table_id: tableId }) }).then((res) => res.json());
            const p2 = fetch(`${API_BASE}/probe/tasks`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_type: 'sensitive', source_id: sourceId, table_id: tableId }) }).then((res) => res.json());
            const p3 = fetch(`${API_BASE}/code-field/probe-tasks`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_name: `代码字段探查_${schema}.${table}`, datasource_id: sourceId, table_id: tableId, database_name: schema, table_name: table, params_config: {} }) }).then((res) => res.json());
            await Promise.allSettled([p1, p2, p3]);
            note('综合探查任务已提交', 'success');
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.cpBuildReportQuery = function (page) {
        const q = new URLSearchParams();
        const g = (id) => (document.getElementById(id)?.value || '').trim();
        q.set('page', String(page || 1));
        q.set('per_page', String(parseInt(g('cpReportPerPage') || document.getElementById('cpReportContainer')?.dataset?.perPage || '50', 10) || 50));
        [
            ['cpReportSourceSelect', 'source_id'],
            ['cpReportTableKeyword', 'table_keyword'],
            ['cpReportFieldKeyword', 'field_keyword'],
            ['cpReportSensitiveHit', 'sensitive_hit'],
            ['cpReportCodeResult', 'code_probe_result'],
            ['cpReportStdMatchMin', 'standard_match_min'],
            ['cpReportStdMatchMax', 'standard_match_max'],
            ['cpReportCompletenessMin', 'quality_completeness_min'],
            ['cpReportCompletenessMax', 'quality_completeness_max'],
            ['cpReportUniquenessMin', 'quality_uniqueness_min'],
            ['cpReportUniquenessMax', 'quality_uniqueness_max']
        ].forEach(([id, key]) => {
            const v = g(id);
            if (v) q.set(key, v);
        });
        return q;
    };
    window.changeComprehensivePerPage = function (v) { const c = document.getElementById('cpReportContainer'); if (c) c.dataset.perPage = String(v); window.loadComprehensiveReport(1); };
    window.goToComprehensivePage = function (p) { window.loadComprehensiveReport(p); };
    window.resetComprehensiveReportFilters = function () {
        [
            'cpReportSourceSelect',
            'cpReportTableKeyword',
            'cpReportFieldKeyword',
            'cpReportSensitiveHit',
            'cpReportCodeResult',
            'cpReportStdMatchMin',
            'cpReportStdMatchMax',
            'cpReportCompletenessMin',
            'cpReportCompletenessMax',
            'cpReportUniquenessMin',
            'cpReportUniquenessMax'
        ].forEach((id) => {
            const el = document.getElementById(id);
            if (el) el.value = '';
        });
        window.loadComprehensiveReport(1);
    };
    window.downloadComprehensiveReportExcel = function () { const q = window.cpBuildReportQuery(1); q.delete('page'); q.delete('per_page'); window.open(`${API_BASE}/probe/comprehensive-report/export?${q.toString()}`, '_blank'); };

    window.renderComprehensiveReport = function (d) {
        const c = document.getElementById('cpReportContainer');
        const pg = document.getElementById('cpReportPagination');
        if (!c) return;
        const rows = Array.isArray(d?.items) ? d.items : [];
        const total = n(d?.total);
        const page = n(d?.page, 1);
        const pages = n(d?.pages);
        const per = n(d?.per_page, 50);
        if (!rows.length) {
            c.innerHTML = '<div class="empty-state"><p>暂无综合探查结果</p></div>';
            if (pg) pg.innerHTML = '';
            return;
        }
        c.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">综合探查报告</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="cpReportPerPage" class="per-page-select" onchange="changeComprehensivePerPage(this.value)">
                        <option value="20" ${per === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${per === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${per === 100 ? 'selected' : ''}>100条/页</option>
                        <option value="200" ${per === 200 ? 'selected' : ''}>200条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive cp-report-wrapper">
                <table class="data-table cp-report-table">
                    <thead>
                        <tr>
                            <th>表名</th>
                            <th>表中文名</th>
                            <th>字段名</th>
                            <th>字段中文名</th>
                            <th>敏感命中</th>
                            <th>完整率</th>
                            <th>唯一率</th>
                            <th>判定结果</th>
                            <th>子类型</th>
                            <th>标准匹配率</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${rows.map((x) => {
                            const s = x.sensitive || {};
                            const q = x.quality || {};
                            const f = x.code_field || {};
                            return `
                                <tr>
                                    <td>${e(t(x.table_name))}</td>
                                    <td>${e(t(x.table_name_cn))}</td>
                                    <td>${e(t(x.field_name))}</td>
                                    <td>${e(t(x.field_name_cn))}</td>
                                    <td>${s.hit ? '是' : '否'}</td>
                                    <td>${r(q.completeness_rate)}</td>
                                    <td>${r(q.uniqueness_rate)}</td>
                                    <td>${e(t(f.probe_result))}</td>
                                    <td>${e(t(f.result_sub_type))}</td>
                                    <td>${r(f.standard_match_rate)}</td>
                                </tr>
                            `;
                        }).join('')}
                    </tbody>
                </table>
            </div>
        `;
        if (pg) {
            pg.innerHTML = pages > 0 ? `
                <button class="btn btn-secondary" onclick="goToComprehensivePage(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
                <button class="btn btn-secondary" onclick="goToComprehensivePage(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${page} / ${pages} 页</span>
                ${pager(page, pages, 'goToComprehensivePage')}
                <button class="btn btn-secondary" onclick="goToComprehensivePage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                <button class="btn btn-secondary" onclick="goToComprehensivePage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
            ` : '';
        }
    };

    window.loadComprehensiveReport = async function (page) {
        const c = document.getElementById('cpReportContainer');
        if (c) c.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        try {
            const q = window.cpBuildReportQuery(page || 1);
            const x = await fetch(`${API_BASE}/probe/comprehensive-report?${q.toString()}`).then((res) => res.json());
            if (x.code !== 200) { if (c) c.innerHTML = `<div class="error-state"><p>${e(x.message || '加载失败')}</p></div>`; return; }
            window.renderComprehensiveReport(x.data || {});
        } catch (err) {
            if (c) c.innerHTML = `<div class="error-state"><p>加载失败: ${e(err.message)}</p></div>`;
        }
    };

    window.loadComprehensiveProbePage = function (container, pageId) {
        if (!pageId) pageId = 'comprehensive-probe';
        container.innerHTML = `
            <div class="page-header"><h2>综合探查</h2></div>
            <div class="card">
                <div class="card-body">
                    <div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">创建探查任务</h3></div>
                    <div class="filter-bar">
                        <select id="cpSourceSelect" onchange="loadComprehensiveTables()"><option value="">选择任务数据源</option></select>
                        <select id="cpDatabaseSelect" onchange="filterComprehensiveTablesByDb()"><option value="">选择数据库</option></select>
                        <select id="cpTableSelect"><option value="">选择数据表</option></select>
                        <button class="btn btn-primary" onclick="createComprehensiveProbeTasks()"><i class="fas fa-play"></i> 一键创建三类探查任务</button>
                    </div>
                </div>
            </div>
            <div class="card">
                <div class="card-body">
                    <h3 style="margin-top:0; margin-bottom:12px;">综合探查报告</h3>
                    <div class="filter-bar">
                        <select id="cpReportSourceSelect" onchange="loadComprehensiveReport(1)"><option value="">筛选数据源（全部）</option></select>
                        <input type="text" id="cpReportTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadComprehensiveReport(1)">
                        <input type="text" id="cpReportFieldKeyword" placeholder="字段名（支持模糊）" onkeyup="if(event.key==='Enter')loadComprehensiveReport(1)">
                        <select id="cpReportSensitiveHit">
                            <option value="">敏感命中状态（全部）</option>
                            <option value="hit">命中</option>
                            <option value="miss">未命中</option>
                        </select>
                        <select id="cpReportCodeResult">
                            <option value="">代码判定（全部）</option>
                            <option value="CODE_FIELD">代码字段</option>
                            <option value="SUSPECT_CODE_FIELD">疑似代码字段</option>
                            <option value="NOT_CODE_FIELD">非代码字段</option>
                        </select>
                        <input type="number" id="cpReportStdMatchMin" placeholder="标准匹配率最小值" min="0" max="100">
                        <input type="number" id="cpReportStdMatchMax" placeholder="标准匹配率最大值" min="0" max="100">
                        <input type="number" id="cpReportCompletenessMin" placeholder="完整率最小值" min="0" max="100">
                        <input type="number" id="cpReportCompletenessMax" placeholder="完整率最大值" min="0" max="100">
                        <input type="number" id="cpReportUniquenessMin" placeholder="唯一率最小值" min="0" max="100">
                        <input type="number" id="cpReportUniquenessMax" placeholder="唯一率最大值" min="0" max="100">
                        <button class="btn btn-secondary" onclick="loadComprehensiveReport(1)"><i class="fas fa-search"></i> 查询</button>
                        <button class="btn btn-secondary" onclick="resetComprehensiveReportFilters()"><i class="fas fa-undo"></i> 重置</button>
                        <button class="btn btn-primary" onclick="downloadComprehensiveReportExcel()"><i class="fas fa-file-excel"></i> 下载Excel</button>
                    </div>
                    <div id="cpReportContainer" class="data-list" data-per-page="50" style="margin-top:12px;"></div>
                    <div id="cpReportPagination" class="pagination" style="margin-top:12px;"></div>
                </div>
            </div>
        `;
        pageContents[pageId] = container.innerHTML;
        if (typeof loadSourceOptions === 'function') {
            loadSourceOptions('cpSourceSelect');
            loadSourceOptions('cpReportSourceSelect');
        }
        window.loadComprehensiveReport(1);
    };
})();
// === Backfill Block: Table-level Probe ===
(function () {
    const e = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const n = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const t = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const r = (v) => (Number.isFinite(Number(v)) ? `${Number(v).toFixed(2)}%` : '-');
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const pager = (p, ps, fn) => (typeof generatePageButtons === 'function' ? generatePageButtons(p, ps, fn) : '');

    async function getTables(sourceId) {
        if (!sourceId) return [];
        try {
            const x = await fetch(`${API_BASE}/datasources/${sourceId}/tables`).then((res) => res.json());
            return x.code === 200 && Array.isArray(x.data?.items) ? x.data.items : [];
        } catch (_) {
            return [];
        }
    }

    // Override drilldown modal rendering to use localized titles/columns/value formatting.
    window.openTableLevelDrilldown = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) return note('明细查询参数不完整', 'warning');
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);
        if (typeof showLoading === 'function') showLoading();
        try {
            const result = await fetch(`${api}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (result.code !== 200) return note(result.message || '加载明细失败', 'error');
            const rows = Array.isArray(result.data) ? result.data : [];
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(`${tlMetricTitle(metric)} - ${tableName || tableId || '-'}`, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const preferredOrder = (metric === 'sensitive_field_count')
                ? ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time']
                : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields')
                    ? ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time']
                    : ['field_name', 'probe_result', 'result_sub_type', 'enum_count', 'probed_at'];
            const allHeaders = Object.keys(rows[0] || {});
            const headers = preferredOrder.filter((h) => allHeaders.includes(h)).concat(allHeaders.filter((h) => !preferredOrder.includes(h)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${headers.map((h) => `<th>${esc(tlColumnLabel(metric, h))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${headers.map((h) => `<td>${esc(tlCellValue(metric, h, r[h]))}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(`${tlMetricTitle(metric)} - ${tableName || tableId || '-'}`, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSelect = document.getElementById('tlTaskTableSelect');
        if (!tableSelect) return;
        tableSelect.innerHTML = '<option value="">全部数据表</option>';
        if (!sourceId) return;
        const tables = await getTables(sourceId);
        tableSelect.innerHTML += tables.map((x) => {
            const label = t(x.table_name_cn) !== '-' ? `${t(x.table_name)} (${t(x.table_name_cn)})` : t(x.table_name);
            const tableId = x.id ?? x.table_id ?? '';
            return `<option value="${e(tableId)}">${e(label)}</option>`;
        }).join('');
    };

    window.createTableLevelProbeTask = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableId = document.getElementById('tlTaskTableSelect')?.value || '';
        if (!sourceId) return note('请先选择任务数据源', 'warning');
        const body = { source_id: sourceId };
        if (tableId) body.table_id = tableId;
        if (typeof showLoading === 'function') showLoading();
        try {
            const x = await fetch(`${API_BASE}/probe/table-level/tasks`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then((res) => res.json());
            if (x.code !== 200) return note(x.message || '创建任务失败', 'error');
            note('表级探查任务已创建', 'success');
            window.loadTableLevelTaskStatus();
            setTimeout(() => window.loadTableLevelReport(1), 1200);
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadTableLevelTaskStatus = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const c = document.getElementById('tlTaskStatus');
        if (!c) return;
        if (!sourceId) { c.innerHTML = '<span class="status-tag info">请选择任务数据源后查看状态</span>'; return; }
        try {
            const x = await fetch(`${API_BASE}/probe/table-level/tasks?source_id=${encodeURIComponent(sourceId)}&page=1&per_page=3`).then((res) => res.json());
            const arr = x.code === 200 && Array.isArray(x.data?.items) ? x.data.items : [];
            c.innerHTML = arr.length ? `<span class="status-tag info">最近任务：${e(t(arr[0].task_id))} / ${e(t(arr[0].status))}</span>` : '<span class="status-tag info">当前数据源暂无任务</span>';
        } catch (err) {
            c.innerHTML = `<span class="status-tag danger">状态加载失败: ${e(err.message)}</span>`;
        }
    };

    window.tlBuildReportQuery = function (page) {
        const q = new URLSearchParams();
        q.set('page', String(page || 1));
        q.set('per_page', String(parseInt(document.getElementById('tlPerPage')?.value || '50', 10) || 50));
        const sourceId = document.getElementById('tlReportSourceSelect')?.value || '';
        const tableKeyword = (document.getElementById('tlTableKeyword')?.value || '').trim();
        const tableType = document.getElementById('tlTableType')?.value || '';
        if (sourceId) q.set('source_id', sourceId);
        if (tableKeyword) q.set('table_keyword', tableKeyword);
        if (tableType) q.set('table_type', tableType);
        return q;
    };
    window.resetTableLevelFilters = function () {
        ['tlReportSourceSelect', 'tlTableKeyword', 'tlTableType'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) el.value = '';
        });
        window.loadTableLevelReport(1);
    };
    window.downloadTableLevelReportExcel = function () { const q = window.tlBuildReportQuery(1); q.delete('page'); q.delete('per_page'); window.open(`${API_BASE}/probe/table-level-report/export?${q.toString()}`, '_blank'); };

    window.renderTableLevelReport = function (d) {
        const c = document.getElementById('tlReportContainer');
        const pg = document.getElementById('tlReportPagination');
        if (!c) return;
        const rows = Array.isArray(d?.items) ? d.items : [];
        const total = n(d?.total);
        const page = n(d?.page, 1);
        const pages = n(d?.pages);
        const per = n(d?.per_page, 50);
        if (!rows.length) {
            c.innerHTML = '<div class="empty-state"><p>暂无表级探查结果</p></div>';
            if (pg) pg.innerHTML = '';
            return;
        }
        c.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">表级探查报告</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="tlPerPage" class="per-page-select" onchange="loadTableLevelReport(1)">
                        <option value="20" ${per === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${per === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${per === 100 ? 'selected' : ''}>100条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive tl-report-wrapper">
                <table class="data-table tl-report-table">
                    <thead>
                        <tr>
                            <th>表名</th>
                            <th>表中文名</th>
                            <th>表类型</th>
                            <th>总行数</th>
                            <th>物理主键</th>
                            <th>逻辑主键</th>
                            <th>时间增量字段</th>
                            <th>最小时间</th>
                            <th>最大时间</th>
                            <th>近7日日均增量</th>
                            <th>敏感字段数</th>
                            <th>高完整度字段数</th>
                            <th>中完整度字段数</th>
                            <th>低完整度字段数</th>
                            <th>代码字段数</th>
                            <th>疑似代码字段数</th>
                            <th>非代码字段数</th>
                            <th>平均标准匹配率</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${rows.map((x) => `
                            <tr>
                                <td>${e(t(x.table_name))}</td>
                                <td>${e(t(x.table_name_cn))}</td>
                                <td>${e(t(x.table_type_label))}</td>
                                <td>${n(x.row_count)}</td>
                                <td>${e((x.physical_primary_keys || []).join(', ') || '-')}</td>
                                <td>${e((x.logical_primary_keys || []).join(', ') || '-')}</td>
                                <td>${e(t(x.time_increment_field))}</td>
                                <td>${e(t(x.time_increment_min))}</td>
                                <td>${e(t(x.time_increment_max))}</td>
                                <td>${x.avg_daily_increment_7d === null || x.avg_daily_increment_7d === undefined ? '-' : n(x.avg_daily_increment_7d).toFixed(2)}</td>
                                <td>${n(x.sensitive_field_count)}</td>
                                <td>${n(x.high_completeness_fields)}</td>
                                <td>${n(x.mid_completeness_fields)}</td>
                                <td>${n(x.low_completeness_fields)}</td>
                                <td>${n(x.code_field_count)}</td>
                                <td>${n(x.suspect_field_count)}</td>
                                <td>${n(x.non_code_field_count)}</td>
                                <td>${r(x.avg_standard_match_rate)}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
        `;
        if (pg) {
            pg.innerHTML = pages > 0 ? `
                <button class="btn btn-secondary" onclick="loadTableLevelReport(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${page} / ${pages} 页</span>
                ${pager(page, pages, 'loadTableLevelReport')}
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
            ` : '';
        }
    };

    window.loadTableLevelReport = async function (page) {
        const c = document.getElementById('tlReportContainer');
        if (c) c.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        try {
            const q = window.tlBuildReportQuery(page || 1);
            const x = await fetch(`${API_BASE}/probe/table-level-report?${q.toString()}`).then((res) => res.json());
            if (x.code !== 200) { if (c) c.innerHTML = `<div class="error-state"><p>${e(x.message || '加载失败')}</p></div>`; return; }
            window.renderTableLevelReport(x.data || {});
        } catch (err) {
            if (c) c.innerHTML = `<div class="error-state"><p>加载失败: ${e(err.message)}</p></div>`;
        }
    };

    window.loadTableLevelProbePage = function (container, pageId) {
        if (!pageId) pageId = 'table-level-probe';
        container.innerHTML = `<div class="page-header"><h2>表级数据探查</h2></div><div class="card"><div class="card-body"><div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">创建探查任务</h3></div><div class="filter-bar"><select id="tlTaskSourceSelect" onchange="loadTableLevelTables(); loadTableLevelTaskStatus();"><option value="">选择任务数据源</option></select><select id="tlTaskTableSelect"><option value="">全部数据表</option></select><button class="btn btn-primary" onclick="createTableLevelProbeTask()"><i class="fas fa-play"></i> 创建表级探查任务</button></div><div id="tlTaskStatus"></div></div></div><div class="card"><div class="card-body"><div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">表级探查报告</h3></div><div class="filter-bar"><select id="tlReportSourceSelect" onchange="loadTableLevelReport(1)"><option value=\"\">筛选数据源（全部）</option></select><input type="text" id="tlTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadTableLevelReport(1)"><select id="tlTableType" onchange="loadTableLevelReport(1)"><option value=\"\">表类型（全部）</option><option value=\"FACT\">事实表</option><option value=\"DIM\">维表</option></select><button class="btn btn-secondary" onclick="loadTableLevelReport(1)"><i class="fas fa-search"></i> 查询</button><button class="btn btn-secondary" onclick="resetTableLevelFilters()"><i class="fas fa-undo"></i> 重置</button><button class="btn btn-primary" onclick="downloadTableLevelReportExcel()"><i class="fas fa-file-excel"></i> 下载Excel</button></div><div id="tlReportContainer" class="data-list"></div><div id="tlReportPagination" class="pagination" style="margin-top:12px;"></div></div></div>`;
        pageContents[pageId] = container.innerHTML;
        if (typeof loadSourceOptions === 'function') { loadSourceOptions('tlTaskSourceSelect'); loadSourceOptions('tlReportSourceSelect'); }
        window.loadTableLevelTaskStatus();
        window.loadTableLevelReport(1);
    };
})();
// === Backfill Block: Code-field Probe ===
(function () {
    const e = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const n = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const t = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const r = (v) => (Number.isFinite(Number(v)) ? `${Number(v).toFixed(2)}%` : '-');
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const pager = (p, ps, fn) => (typeof generatePageButtons === 'function' ? generatePageButtons(p, ps, fn) : '');

    async function getTables(sourceId) {
        if (!sourceId) return [];
        try {
            const x = await fetch(`${API_BASE}/datasources/${sourceId}/tables`).then((res) => res.json());
            return x.code === 200 && Array.isArray(x.data?.items) ? x.data.items : [];
        } catch (_) {
            return [];
        }
    }

    window.loadCodeFieldTablesBySource = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const tableSelect = document.getElementById('cfTableSelect');
        if (!tableSelect) return;
        tableSelect.innerHTML = '<option value="">选择数据表</option>';
        if (!sourceId) return;
        const tables = await getTables(sourceId);
        tableSelect.innerHTML += tables.map((x) => {
            const schema = t(x.database_name || x.schema_name, 'public');
            const name = t(x.table_name, '');
            const cn = t(x.table_name_cn, '');
            const label = cn && cn !== '-' ? `${name} (${cn})` : name;
            const tableId = x.id ?? x.table_id ?? '';
            return `<option value="${e(tableId)}" data-schema="${e(schema)}" data-table-name="${e(name)}">${e(label)}</option>`;
        }).join('');
    };

    window.createCodeFieldProbeTaskFromPage = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const sel = document.getElementById('cfTableSelect');
        const tableId = sel?.value || '';
        const opt = sel?.options?.[sel.selectedIndex];
        const schema = opt?.dataset?.schema || 'public';
        const table = opt?.dataset?.tableName || '';
        if (!sourceId) return note('请先选择数据源', 'warning');
        if (!tableId || !table) return note('请先选择数据表', 'warning');
        if (typeof showLoading === 'function') showLoading();
        try {
            const x = await fetch(`${API_BASE}/code-field/probe-tasks`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_name: `代码字段探查_${schema}.${table}`, datasource_id: sourceId, table_id: tableId, database_name: schema, table_name: table, params_config: {} }) }).then((res) => res.json());
            if (x.code !== 200) return note(x.message || '创建任务失败', 'error');
            note('探查任务已创建', 'success');
            window.loadCodeFieldTasks();
            setTimeout(() => { window.loadCodeFieldStats(); window.loadCodeFieldResults(1); }, 1200);
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadCodeFieldTasks = async function () {
        const sel = document.getElementById('cfTaskSelect');
        if (!sel) return;
        sel.innerHTML = '<option value="">全部任务</option>';
        try {
            const x = await fetch(`${API_BASE}/code-field/probe-tasks?page=1&per_page=200`).then((res) => res.json());
            const rows = x.code === 200 && Array.isArray(x.data?.items) ? x.data.items : [];
            sel.innerHTML += rows.map((row) => {
                const taskId = t(row.task_id, '');
                const taskName = t(row.task_name, taskId);
                const status = t(row.status, '');
                return `<option value="${e(taskId)}">${e(taskName)}${status ? ` [${e(status)}]` : ''}</option>`;
            }).join('');
        } catch (_) {
            // keep default option
        }
    };

    window.loadCodeFieldStats = async function () {
        const c = document.getElementById('cfStats');
        if (!c) return;
        const taskId = document.getElementById('cfTaskSelect')?.value || '';
        const q = taskId ? `?task_id=${encodeURIComponent(taskId)}` : '';
        try {
            const x = await fetch(`${API_BASE}/code-field/stats${q}`).then((res) => res.json());
            if (x.code !== 200) return;
            const d = x.data || {};
            c.innerHTML = `<div class="stat-card"><div class="stat-value">${n(d.total)}</div><div class="stat-label">总字段数</div></div><div class="stat-card"><div class="stat-value">${n(d.code_fields)}</div><div class="stat-label">代码字段</div></div><div class="stat-card"><div class="stat-value">${n(d.suspect_fields)}</div><div class="stat-label">疑似代码字段</div></div><div class="stat-card"><div class="stat-value">${n(d.not_code_fields)}</div><div class="stat-label">非代码字段</div></div>`;
        } catch (err) {
            c.innerHTML = `<div class="error-state"><p>统计加载失败: ${e(err.message)}</p></div>`;
        }
    };

    window.resetCodeFieldFilters = function () {
        ['cfTaskSelect', 'cfTableKeyword', 'cfFieldKeyword', 'cfProbeResult'].forEach((id) => { const el = document.getElementById(id); if (el) el.value = ''; });
        window.loadCodeFieldStats();
        window.loadCodeFieldResults(1);
    };

    window.loadCodeFieldResults = async function (page) {
        const c = document.getElementById('cfResultContainer');
        const pg = document.getElementById('cfResultPagination');
        if (!c) return;
        const taskId = document.getElementById('cfTaskSelect')?.value || '';
        const tableKeyword = (document.getElementById('cfTableKeyword')?.value || '').trim();
        const fieldKeyword = (document.getElementById('cfFieldKeyword')?.value || '').trim();
        const probeResult = document.getElementById('cfProbeResult')?.value || '';
        const perPage = parseInt(document.getElementById('cfPerPage')?.value || '50', 10) || 50;
        const q = new URLSearchParams();
        q.set('page', String(page || 1));
        q.set('per_page', String(perPage));
        if (taskId) q.set('task_id', taskId);
        if (tableKeyword) q.set('table_name', tableKeyword);
        if (fieldKeyword) q.set('field_name', fieldKeyword);
        if (probeResult) q.set('probe_result', probeResult);
        c.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        try {
            const x = await fetch(`${API_BASE}/code-field/results?${q.toString()}`).then((res) => res.json());
            if (x.code !== 200) { c.innerHTML = `<div class="error-state"><p>${e(x.message || '加载失败')}</p></div>`; return; }
            const d = x.data || {};
            const rows = Array.isArray(d?.items) ? d.items : (Array.isArray(d) ? d : []);
            const total = n(d.total), cp = n(d.page, 1), pages = n(d.pages);
            if (!rows.length) { c.innerHTML = '<div class="empty-state"><p>暂无代码字段探查结果</p></div>'; if (pg) pg.innerHTML = ''; return; }
            const tooltip = typeof window.getCFJudgmentTooltipText === 'function' ? window.getCFJudgmentTooltipText() : '';
            c.innerHTML = `
                <div class="toolbar-row">
                    <div class="toolbar-left"><span class="pagination-info">代码字段探查结果</span></div>
                    <div class="toolbar-right">
                        <span class="pagination-info">共 ${total} 条</span>
                        <select id="cfPerPage" class="per-page-select" onchange="loadCodeFieldResults(1)">
                            <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                            <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                            <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                        </select>
                    </div>
                </div>
                <div class="data-table-responsive">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>表名</th>
                                <th>表中文名</th>
                                <th>字段名</th>
                                <th>判定结果 <span class="tooltip-info" data-tooltip="${e(tooltip)}">?</span></th>
                                <th>子类型</th>
                                <th>枚举值数</th>
                                <th>标准匹配率</th>
                                <th>匹配代码类型</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${rows.map((x) => {
                                const m = x.standard_code_match || {};
                                return `
                                    <tr>
                                        <td>${e(t(x.table_name))}</td>
                                        <td>${e(t(x.table_name_cn))}</td>
                                        <td>${e(t(x.field_name))}</td>
                                        <td>${e(t(x.probe_result))}</td>
                                        <td>${e(t(x.result_sub_type))}</td>
                                        <td>${e(t(x.enum_count, '0'))}</td>
                                        <td>${r(m.match_rate)}</td>
                                        <td>${e(t(m.matched_table))}</td>
                                    </tr>
                                `;
                            }).join('')}
                        </tbody>
                    </table>
                </div>
            `;
            if (pg) pg.innerHTML = pages > 0 ? `<button class="btn btn-secondary" onclick="loadCodeFieldResults(1)" ${cp<=1?'disabled':''}>首页</button><button class="btn btn-secondary" onclick="loadCodeFieldResults(${cp-1})" ${cp<=1?'disabled':''}>上一页</button><span class="page-info">第 ${cp} / ${pages} 页</span>${pager(cp,pages,'loadCodeFieldResults')}<button class="btn btn-secondary" onclick="loadCodeFieldResults(${cp+1})" ${cp>=pages?'disabled':''}>下一页</button><button class="btn btn-secondary" onclick="loadCodeFieldResults(${pages})" ${cp>=pages?'disabled':''}>末页</button>` : '';
        } catch (err) {
            c.innerHTML = `<div class="error-state"><p>加载失败: ${e(err.message)}</p></div>`;
        }
    };

    window.loadCodeFieldProbePage = function (container, pageId) {
        if (!pageId) pageId = 'code-field-probe';
        container.innerHTML = `<div class="page-header"><h2>代码字段探查</h2></div><div class="card"><div class="card-body"><div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">创建探查任务</h3></div><div class="filter-bar"><select id="cfSourceSelect" onchange="loadCodeFieldTablesBySource()"><option value="">选择数据源</option></select><select id="cfTableSelect"><option value="">选择数据表</option></select><button class="btn btn-primary" onclick="createCodeFieldProbeTaskFromPage()"><i class="fas fa-play"></i> 创建探查任务</button></div></div></div><div id="cfStats" class="stats-grid"></div><div class="card"><div class="card-body"><div class="filter-bar"><select id="cfTaskSelect" onchange="loadCodeFieldStats(); loadCodeFieldResults(1)"><option value=\"\">全部任务</option></select><input type="text" id="cfTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadCodeFieldResults(1)"><input type="text" id="cfFieldKeyword" placeholder="字段名（支持模糊）" onkeyup="if(event.key==='Enter')loadCodeFieldResults(1)"><select id="cfProbeResult"><option value=\"\">判定结果（全部）</option><option value=\"CODE_FIELD\">代码字段</option><option value=\"SUSPECT_CODE_FIELD\">疑似代码字段</option><option value=\"NOT_CODE_FIELD\">非代码字段</option></select><button class="btn btn-secondary" onclick="loadCodeFieldResults(1)"><i class="fas fa-search"></i> 查询</button><button class="btn btn-secondary" onclick="resetCodeFieldFilters()"><i class="fas fa-undo"></i> 重置</button></div><div id="cfResultContainer" class="data-list"></div><div id="cfResultPagination" class="pagination" style="margin-top:12px;"></div></div></div>`;
        pageContents[pageId] = container.innerHTML;
        if (typeof loadSourceOptions === 'function') loadSourceOptions('cfSourceSelect');
        window.loadCodeFieldTasks();
        window.loadCodeFieldStats();
        window.loadCodeFieldResults(1);
    };
})();

// === Recovery Override: Code-field Probe (latest-style list/filter/sort/detail) ===
(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const text = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const pager = (p, ps, fn) => (typeof generatePageButtons === 'function' ? generatePageButtons(p, ps, fn) : '');

    function normalizeTablesPayload(payload) {
        if (!payload || payload.code !== 200) return [];
        if (Array.isArray(payload.data)) return payload.data;
        if (Array.isArray(payload.data?.items)) return payload.data.items;
        return [];
    }

    function formatEnumCountDisplay(enumCount) {
        const value = Number(enumCount || 0);
        return value > 1000 ? '1000以上' : String(value);
    }

    function getStandardMatchText(matchInfo) {
        if (!matchInfo || typeof matchInfo !== 'object') {
            return '<span style="color:#8c8c8c;">-</span>';
        }
        const matched = !!matchInfo.matched && !!matchInfo.matched_table;
        const rate = Number(matchInfo.match_rate || 0);
        if (!matched) {
            return '<span style="color:#8c8c8c;">未匹配</span>';
        }
        return `${esc(matchInfo.matched_table)}(${rate.toFixed(2)}%)`;
    }

    function getStandardMatchBar(matchInfo) {
        if (!matchInfo || typeof matchInfo !== 'object') {
            return '<span style="color:#8c8c8c;">-</span>';
        }
        const matched = !!matchInfo.matched && !!matchInfo.matched_table;
        const rate = Number(matchInfo.match_rate || 0);
        if (!matched) {
            return '<span style="color:#8c8c8c;">未匹配</span>';
        }
        const safeRate = Math.max(0, Math.min(100, rate));
        return `<div class="data-bar-container cp-data-bar-green"><div class="data-bar-fill" style="width:${safeRate}%;"></div><span class="data-bar-value">${safeRate.toFixed(2)}%</span></div>`;
    }

    function cfRenderList(data) {
        const container = document.getElementById('cfResultContainer');
        const pagination = document.getElementById('cfResultPagination');
        if (!container) return;

        const rows = Array.isArray(data?.items) ? data.items : [];
        const page = num(data?.page, 1);
        const pages = num(data?.pages, 0);
        const total = num(data?.total, 0);
        const perPage = num(data?.per_page || container.dataset.perPage, 20);
        const sortBy = container.dataset.sortBy || 'probed_at';
        const sortOrder = container.dataset.sortOrder || 'desc';

        container.dataset.currentPage = String(page);
        container.dataset.perPage = String(perPage);

        const sortHeader = (title, field) => {
            const isActive = sortBy === field;
            const iconClass = isActive ? `sort-icon active ${sortOrder}` : 'sort-icon';
            return `<th class="sortable" onclick="cfToggleSort('${field}')">${title}<span class="${iconClass}"></span></th>`;
        };

        const tooltipText = typeof window.getCFJudgmentTooltipText === 'function'
            ? window.getCFJudgmentTooltipText().replace(/"/g, '&quot;')
            : '';

        const rowsHtml = rows.length === 0 ? `
            <tr>
                <td colspan="10">
                    <div class="empty-state" style="padding: 12px 0;">
                        <p>暂无代码字段探查结果</p>
                    </div>
                </td>
            </tr>
        ` : rows.map((x) => `
            <tr>
                <td>${esc(text(x.table_name, '-'))}</td>
                <td>${esc(text(x.table_name_cn, '-'))}</td>
                <td>${esc(text(x.field_name, '-'))}</td>
                <td>${esc(text(x.data_type, '-'))}</td>
                <td><span class="result-badge result-${esc(text(x.probe_result, 'NOT_CODE_FIELD'))}">${esc(typeof getProbeResultName === 'function' ? getProbeResultName(x.probe_result) : text(x.probe_result, '-'))}</span></td>
                <td>${esc(typeof getResultSubTypeName === 'function' ? getResultSubTypeName(x.result_sub_type) : text(x.result_sub_type, '-'))}</td>
                <td>${formatEnumCountDisplay(x.enum_count)}</td>
                <td title="${esc(getStandardMatchText(x.standard_code_match))}">${getStandardMatchBar(x.standard_code_match)}</td>
                <td>${esc(text(x.probed_at, '-'))}</td>
                <td><button class="btn-link" onclick="viewCFResultDetail(${num(x.id)})">详情</button></td>
            </tr>
        `).join('');

        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">代码字段探查结果</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="cfPerPage" class="per-page-select" onchange="changeCFPerPage(this.value)">
                        <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead>
                        <tr>
                            ${sortHeader('表英文名', 'table_name')}
                            ${sortHeader('表中文名', 'table_name_cn')}
                            ${sortHeader('字段名称', 'field_name')}
                            ${sortHeader('数据类型', 'data_type')}
                            ${sortHeader(`判定结果 <span class="tooltip-info" data-tooltip="${tooltipText}">i</span>`, 'probe_result')}
                            ${sortHeader('子类型', 'result_sub_type')}
                            ${sortHeader('枚举值数', 'enum_count')}
                            ${sortHeader('标准匹配', 'standard_match')}
                            ${sortHeader('探查时间', 'probed_at')}
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody>${rowsHtml}</tbody>
                </table>
            </div>
        `;

        if (!pagination) return;
        pagination.innerHTML = pages > 0 ? `
            <button class="btn btn-secondary" onclick="cfPageChange(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
            <button class="btn btn-secondary" onclick="cfPageChange(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
            <span class="page-info">第 ${page} / ${pages} 页</span>
            ${pager(page, pages, 'cfPageChange')}
            <button class="btn btn-secondary" onclick="cfPageChange(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
            <button class="btn btn-secondary" onclick="cfPageChange(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
        ` : '';
    }

    window.loadCodeFieldTablesBySource = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const dbSelect = document.getElementById('cfDatabaseSelect');
        const tableSelect = document.getElementById('cfTableSelect');
        if (!dbSelect || !tableSelect) return;

        const keepDb = dbSelect.value;
        const keepTable = tableSelect.value;
        dbSelect.innerHTML = '<option value="">选择数据库</option>';
        tableSelect.innerHTML = '<option value="">选择数据表</option>';
        window.__cfTables = [];

        if (!sourceId) return;
        try {
            const payload = await fetch(`${API_BASE}/datasources/${sourceId}/tables`).then((res) => res.json());
            const tables = normalizeTablesPayload(payload);
            window.__cfTables = tables;

            const dbs = Array.from(new Set(
                tables.map((x) => text(x.database_name || x.schema_name, 'public'))
            )).sort((a, b) => a.localeCompare(b));

            dbs.forEach((db) => {
                dbSelect.innerHTML += `<option value="${esc(db)}" ${db === keepDb ? 'selected' : ''}>${esc(db)}</option>`;
            });
            window.filterCodeFieldTablesByDb(keepTable);
        } catch (_) {
            window.__cfTables = [];
        }
    };

    window.filterCodeFieldTablesByDb = function (preferredTableId) {
        const db = document.getElementById('cfDatabaseSelect')?.value || '';
        const tableSelect = document.getElementById('cfTableSelect');
        if (!tableSelect) return;
        const keepTable = preferredTableId || tableSelect.value;
        const all = Array.isArray(window.__cfTables) ? window.__cfTables : [];
        const rows = db ? all.filter((x) => text(x.database_name || x.schema_name, 'public') === db) : all;

        tableSelect.innerHTML = '<option value="">选择数据表</option>' + rows.map((x) => {
            const schema = text(x.database_name || x.schema_name, 'public');
            const tableName = text(x.table_name, '');
            const tableNameCn = text(x.table_name_cn, '');
            const tableId = x.table_id ?? x.id ?? '';
            const label = tableNameCn && tableNameCn !== '-' ? `${schema}.${tableName} (${tableNameCn})` : `${schema}.${tableName}`;
            const selected = keepTable && String(keepTable) === String(tableId) ? 'selected' : '';
            return `<option value="${esc(tableId)}" data-schema="${esc(schema)}" data-table-name="${esc(tableName)}" ${selected}>${esc(label)}</option>`;
        }).join('');
    };

    window.createCodeFieldProbeTaskFromPage = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const sel = document.getElementById('cfTableSelect');
        const tableId = sel?.value || '';
        const opt = sel?.options?.[sel.selectedIndex];
        const schema = opt?.dataset?.schema || 'public';
        const table = opt?.dataset?.tableName || '';

        if (!sourceId) return note('请先选择数据源', 'warning');
        if (!tableId || !table) return note('请先选择数据表', 'warning');
        if (typeof showLoading === 'function') showLoading();

        try {
            const payload = {
                task_name: `代码字段探查_${schema}.${table}_${new Date().toISOString().replace('T', ' ').slice(0, 19)}`,
                datasource_id: sourceId,
                table_id: tableId,
                database_name: schema,
                table_name: table,
                params_config: {}
            };
            const x = await fetch(`${API_BASE}/code-field/probe-tasks`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            }).then((res) => res.json());
            if (x.code !== 200) return note(x.message || '创建探查任务失败', 'error');
            note('代码字段探查任务已创建', 'success');
            await window.loadCodeFieldTasks();
            await window.loadCodeFieldStats();
            setTimeout(() => window.loadCodeFieldResults(1), 1200);
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadCodeFieldTasks = async function () {
        const sel = document.getElementById('cfTaskSelect');
        if (!sel) return;
        const keep = sel.value;
        sel.innerHTML = '<option value="">全部任务</option>';
        try {
            const x = await fetch(`${API_BASE}/code-field/probe-tasks?page=1&per_page=200`).then((res) => res.json());
            const rows = x.code === 200 && Array.isArray(x.data?.items) ? x.data.items : [];
            sel.innerHTML += rows.map((row) => {
                const taskId = text(row.task_id, '');
                const taskName = text(row.task_name, taskId);
                const status = text(row.status, '');
                const selected = keep && keep === taskId ? 'selected' : '';
                return `<option value="${esc(taskId)}" ${selected}>${esc(taskName)}${status ? ` [${esc(status)}]` : ''}</option>`;
            }).join('');
        } catch (_) {
            // keep default option
        }
    };

    window.loadCodeFieldStats = async function () {
        const c = document.getElementById('cfStats');
        if (!c) return;
        const taskId = document.getElementById('cfTaskSelect')?.value || '';
        const query = taskId ? `?task_id=${encodeURIComponent(taskId)}` : '';
        try {
            const x = await fetch(`${API_BASE}/code-field/stats${query}`).then((res) => res.json());
            if (x.code !== 200) return;
            const d = x.data || {};
            c.innerHTML = `
                <div class="stat-card"><div class="stat-value">${num(d.total)}</div><div class="stat-label">探查字段总数</div></div>
                <div class="stat-card"><div class="stat-value" style="color:#52c41a;">${num(d.code_fields)}</div><div class="stat-label">代码字段</div></div>
                <div class="stat-card"><div class="stat-value" style="color:#faad14;">${num(d.suspect_fields)}</div><div class="stat-label">疑似代码字段</div></div>
                <div class="stat-card"><div class="stat-value" style="color:#ff4d4f;">${num(d.not_code_fields)}</div><div class="stat-label">非代码字段</div></div>
            `;
        } catch (err) {
            c.innerHTML = `<div class="error-state"><p>统计加载失败: ${esc(err.message)}</p></div>`;
        }
    };

    window.loadCodeFieldResults = async function (page) {
        const container = document.getElementById('cfResultContainer');
        const pagination = document.getElementById('cfResultPagination');
        if (!container) return;

        const currentPage = num(page || container.dataset.currentPage, 1);
        const perPage = num(container.dataset.perPage || document.getElementById('cfPerPage')?.value, 20);
        const sortBy = container.dataset.sortBy || 'probed_at';
        const sortOrder = container.dataset.sortOrder || 'desc';

        const params = new URLSearchParams();
        params.set('page', String(currentPage));
        params.set('per_page', String(perPage));
        params.set('sort_by', sortBy);
        params.set('sort_order', sortOrder);

        const taskId = document.getElementById('cfTaskSelect')?.value || '';
        const tableName = (document.getElementById('cfFilterTableName')?.value || '').trim();
        const tableNameCn = (document.getElementById('cfFilterTableNameCn')?.value || '').trim();
        const fieldName = (document.getElementById('cfFilterFieldName')?.value || '').trim();
        const probeResult = document.getElementById('cfFilterProbeResult')?.value || '';
        const resultSubType = document.getElementById('cfFilterResultSubType')?.value || '';
        const standardMatch = document.getElementById('cfFilterStandardMatch')?.value || '';

        if (taskId) params.set('task_id', taskId);
        if (tableName) params.set('table_name', tableName);
        if (tableNameCn) params.set('table_name_cn', tableNameCn);
        if (fieldName) params.set('field_name', fieldName);
        if (probeResult) params.set('probe_result', probeResult);
        if (resultSubType) params.set('result_sub_type', resultSubType);
        if (standardMatch) params.set('standard_match', standardMatch);

        container.dataset.currentPage = String(currentPage);
        container.dataset.perPage = String(perPage);
        container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        if (pagination) pagination.innerHTML = '';

        try {
            const x = await fetch(`${API_BASE}/code-field/results?${params.toString()}`).then((res) => res.json());
            if (x.code !== 200) {
                container.innerHTML = `<div class="error-state"><p>${esc(x.message || '加载失败')}</p></div>`;
                return;
            }
            cfRenderList(x.data || {});
        } catch (err) {
            container.innerHTML = `<div class="error-state"><p>加载失败: ${esc(err.message)}</p></div>`;
        }
    };

    window.changeCFPerPage = function (value) {
        const container = document.getElementById('cfResultContainer');
        if (!container) return;
        container.dataset.perPage = String(num(value, 20));
        container.dataset.currentPage = '1';
        window.loadCodeFieldResults(1);
    };

    window.cfToggleSort = function (sortField) {
        const container = document.getElementById('cfResultContainer');
        if (!container) return;
        const currentSortBy = container.dataset.sortBy || 'probed_at';
        const currentSortOrder = container.dataset.sortOrder || 'desc';
        if (currentSortBy === sortField) {
            container.dataset.sortOrder = currentSortOrder === 'asc' ? 'desc' : 'asc';
        } else {
            container.dataset.sortBy = sortField;
            container.dataset.sortOrder = (sortField === 'enum_count' || sortField === 'standard_match' || sortField === 'probed_at') ? 'desc' : 'asc';
        }
        container.dataset.currentPage = '1';
        window.loadCodeFieldResults(1);
    };

    window.cfPageChange = function (page) {
        const container = document.getElementById('cfResultContainer');
        if (!container) return;
        container.dataset.currentPage = String(page);
        window.loadCodeFieldResults(page);
    };

    window.applyCFResultFilters = function () {
        const container = document.getElementById('cfResultContainer');
        if (container) container.dataset.currentPage = '1';
        window.loadCodeFieldStats();
        window.loadCodeFieldResults(1);
    };

    window.resetCFResultFilters = function () {
        [
            'cfTaskSelect',
            'cfFilterTableName',
            'cfFilterTableNameCn',
            'cfFilterFieldName',
            'cfFilterProbeResult',
            'cfFilterResultSubType',
            'cfFilterStandardMatch'
        ].forEach((id) => {
            const el = document.getElementById(id);
            if (el) el.value = '';
        });

        const container = document.getElementById('cfResultContainer');
        if (container) {
            container.dataset.currentPage = '1';
            container.dataset.sortBy = 'probed_at';
            container.dataset.sortOrder = 'desc';
            container.dataset.perPage = '20';
        }
        window.loadCodeFieldStats();
        window.loadCodeFieldResults(1);
    };

    window.resetCodeFieldFilters = window.resetCFResultFilters;
    window.loadCFTables = window.loadCodeFieldTablesBySource;
    window.filterCFTablesByDb = window.filterCodeFieldTablesByDb;

    window.viewCFResultDetail = async function (resultId) {
        try {
            const result = await fetch(`${API_BASE}/code-field/results/${resultId}`).then((res) => res.json());
            if (result.code !== 200) {
                note(result.message || '加载详情失败', 'error');
                return;
            }

            const row = result.data?.result || {};
            const enumValues = Array.isArray(result.data?.enum_values) ? result.data.enum_values : [];
            const matchInfo = row.standard_code_match || {};
            const matchDetails = Array.isArray(matchInfo.details) ? matchInfo.details : [];

            const enumRows = enumValues.length > 0 ? enumValues.slice(0, 20).map((ev) => `
                <tr>
                    <td>${esc(text(ev.enum_value, '-'))}</td>
                    <td>${num(ev.value_count)}</td>
                    <td>${Number(ev.value_frequency || 0).toFixed(4)}</td>
                    <td>${esc(text(ev.value_type, '-'))}</td>
                </tr>
            `).join('') : '<tr><td colspan="4">暂无枚举值分布</td></tr>';

            const matchHtml = !matchInfo || !matchInfo.matched ? `
                <div style="color:#8c8c8c;">未匹配到标准代码</div>
            ` : `
                <div class="detail-item"><label>匹配码表：</label><span>${esc(text(matchInfo.matched_table, '-'))}</span></div>
                <div class="detail-item"><label>匹配率：</label><span>${Number(matchInfo.match_rate || 0).toFixed(2)}%</span></div>
                <div class="detail-item"><label>交集数(a)：</label><span>${num(matchInfo.matched_count)}</span></div>
                <div class="detail-item"><label>标准代码数(b)：</label><span>${num(matchInfo.standard_code_count)}</span></div>
                <div class="detail-item"><label>字段去重数(c)：</label><span>${num(matchInfo.field_distinct_count)}</span></div>
                ${matchDetails.length > 0 ? `<div class="detail-item"><label>匹配明细：</label><span>${esc(matchDetails.slice(0, 10).map((item) => `${text(item.enum_value, '-') } -> ${text(item.matched_code || item.code_value, '-')}`).join('；'))}</span></div>` : ''}
            `;

            showModal('代码字段探查详情', `
                <div class="detail-grid">
                    <div class="detail-section">
                        <h4>字段信息</h4>
                        <div class="detail-item"><label>表英文名：</label><span>${esc(text(row.table_name, '-'))}</span></div>
                        <div class="detail-item"><label>表中文名：</label><span>${esc(text(row.table_name_cn, '-'))}</span></div>
                        <div class="detail-item"><label>字段名称：</label><span>${esc(text(row.field_name, '-'))}</span></div>
                        <div class="detail-item"><label>数据类型：</label><span>${esc(text(row.data_type, '-'))}</span></div>
                        <div class="detail-item"><label>判定结果：</label><span>${esc(typeof getProbeResultName === 'function' ? getProbeResultName(row.probe_result) : text(row.probe_result, '-'))}</span></div>
                        <div class="detail-item"><label>子类型：</label><span>${esc(typeof getResultSubTypeName === 'function' ? getResultSubTypeName(row.result_sub_type) : text(row.result_sub_type, '-'))}</span></div>
                        <div class="detail-item"><label>枚举值数：</label><span>${formatEnumCountDisplay(row.enum_count)}</span></div>
                        <div class="detail-item"><label>探查时间：</label><span>${esc(text(row.probed_at, '-'))}</span></div>
                    </div>
                    <div class="detail-section">
                        <h4>标准代码匹配</h4>
                        ${matchHtml}
                    </div>
                    <div class="detail-section" style="grid-column: 1 / -1;">
                        <h4>枚举值分布（Top 20）</h4>
                        <div class="data-table-responsive">
                            <table class="data-table">
                                <thead>
                                    <tr><th>枚举值</th><th>出现次数</th><th>频率</th><th>类型</th></tr>
                                </thead>
                                <tbody>${enumRows}</tbody>
                            </table>
                        </div>
                    </div>
                </div>
            `);
        } catch (err) {
            note(`加载详情失败: ${err.message}`, 'error');
        }
    };

    window.loadCodeFieldProbePage = function (container, pageId) {
        if (!pageId) pageId = 'code-field-probe';
        container.innerHTML = `
            <div class="page-header">
                <h2>代码字段探查</h2>
                <div class="page-actions">
                    <button class="btn btn-secondary" onclick="openTab('code-field-std-manage')">
                        <i class="fas fa-list-alt"></i> 标准代码管理
                    </button>
                </div>
            </div>
            <div class="card">
                <div class="card-body">
                    <div class="section-header" style="margin-bottom: 10px;"><h3 style="margin: 0;">创建探查任务</h3></div>
                    <div class="filter-bar">
                        <select id="cfSourceSelect" onchange="loadCodeFieldTablesBySource()">
                            <option value="">选择数据源</option>
                        </select>
                        <select id="cfDatabaseSelect" onchange="filterCodeFieldTablesByDb()">
                            <option value="">选择数据库</option>
                        </select>
                        <select id="cfTableSelect">
                            <option value="">选择数据表</option>
                        </select>
                        <button class="btn btn-primary" onclick="createCodeFieldProbeTaskFromPage()">
                            <i class="fas fa-play"></i> 创建探查任务
                        </button>
                    </div>
                </div>
            </div>
            <div id="cfStats" class="stats-grid"></div>
            <div class="card">
                <div class="card-body">
                    <div class="filter-bar" style="margin-bottom:12px;">
                        <select id="cfTaskSelect" onchange="applyCFResultFilters()">
                            <option value="">全部任务</option>
                        </select>
                        <input type="text" id="cfFilterTableName" placeholder="筛选表英文名（模糊）" onkeyup="if(event.key==='Enter')applyCFResultFilters()">
                        <input type="text" id="cfFilterTableNameCn" placeholder="筛选表中文名（模糊）" onkeyup="if(event.key==='Enter')applyCFResultFilters()">
                        <input type="text" id="cfFilterFieldName" placeholder="筛选字段名（模糊）" onkeyup="if(event.key==='Enter')applyCFResultFilters()">
                        <select id="cfFilterProbeResult">
                            <option value="">全部判定结果</option>
                            <option value="CODE_FIELD">代码字段</option>
                            <option value="SUSPECT_CODE_FIELD">疑似代码字段</option>
                            <option value="NOT_CODE_FIELD">非代码字段</option>
                        </select>
                        <select id="cfFilterResultSubType">
                            <option value="">全部子类型</option>
                            <option value="STANDARD_CODE">标准代码</option>
                            <option value="HIGH_ENUM_CODE">高枚举代码</option>
                            <option value="TRANSLATED_CODE">翻译后代码</option>
                            <option value="FLAG_FIELD">标识字段</option>
                            <option value="DATE_TIME_FIELD">日期时间字段</option>
                            <option value="TIME_INCREMENT_FIELD">时间增量字段</option>
                            <option value="SEQUENCE_FIELD">序号字段</option>
                            <option value="UNIQUE_VALUE_FIELD">唯一值字段</option>
                            <option value="LOGICAL_PRIMARY_KEY_FIELD">逻辑主键字段</option>
                            <option value="FREE_TEXT_FIELD">自由文本</option>
                            <option value="MIXED_FIELD">混合类型</option>
                            <option value="EMPTY_FIELD">空字段</option>
                        </select>
                        <select id="cfFilterStandardMatch">
                            <option value="">全部标准匹配</option>
                            <option value="matched">已匹配</option>
                            <option value="unmatched">未匹配</option>
                            <option value="high">高</option>
                            <option value="medium">中</option>
                            <option value="low">低</option>
                        </select>
                        <button class="btn btn-secondary" onclick="applyCFResultFilters()"><i class="fas fa-search"></i> 查询</button>
                        <button class="btn btn-secondary" onclick="resetCFResultFilters()"><i class="fas fa-undo"></i> 重置</button>
                    </div>
                    <div id="cfResultContainer" class="data-list" data-current-page="1" data-per-page="20" data-sort-by="probed_at" data-sort-order="desc"></div>
                    <div id="cfResultPagination" class="pagination" style="margin-top:12px;"></div>
                </div>
            </div>
        `;
        pageContents[pageId] = container.innerHTML;
        if (typeof loadSourceOptions === 'function') {
            loadSourceOptions('cfSourceSelect');
        }
        window.loadCodeFieldTasks();
        window.loadCodeFieldStats();
        window.loadCodeFieldResults(1);
    };
})();

(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const text = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));

    function formatEnumCountDisplayLocal(enumCount) {
        const value = Number(enumCount || 0);
        return value > 1000 ? '1000以上' : String(value);
    }

    function formatStandardMatchDisplay(matchInfo) {
        if (!matchInfo || typeof matchInfo !== 'object') return '<span style="color:#8c8c8c;">-</span>';
        const matched = !!matchInfo.matched && !!matchInfo.matched_table;
        const rate = Number(matchInfo.match_rate || 0);
        const level = text(matchInfo.match_level, '');
        if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
        return `<span class="match-level-${esc(level)}">${esc(matchInfo.matched_table)}(${rate.toFixed(2)}%)</span>`;
    }

    function renderCodeFieldListWithLatestStdStyle(data) {
        const container = document.getElementById('cfResultContainer');
        const pagination = document.getElementById('cfResultPagination');
        if (!container) return;

        const rows = Array.isArray(data?.items) ? data.items : [];
        const page = num(data?.page, 1);
        const pages = num(data?.pages, 0);
        const total = num(data?.total, 0);
        const perPage = num(data?.per_page || container.dataset.perPage, 20);
        const sortBy = container.dataset.sortBy || 'probed_at';
        const sortOrder = container.dataset.sortOrder || 'desc';

        container.dataset.currentPage = String(page);
        container.dataset.perPage = String(perPage);

        const sortHeader = (title, field) => {
            const isActive = sortBy === field;
            const iconClass = isActive ? `sort-icon active ${sortOrder}` : 'sort-icon';
            return `<th class="sortable" onclick="cfToggleSort('${field}')">${title}<span class="${iconClass}"></span></th>`;
        };

        const tooltipText = typeof window.getCFJudgmentTooltipText === 'function'
            ? window.getCFJudgmentTooltipText().replace(/"/g, '&quot;')
            : '';

        const rowsHtml = rows.length === 0 ? `
            <tr>
                <td colspan="10">
                    <div class="empty-state" style="padding: 12px 0;">
                        <p>暂无代码字段探查结果</p>
                    </div>
                </td>
            </tr>
        ` : rows.map((x) => `
            <tr>
                <td>${esc(text(x.table_name, '-'))}</td>
                <td>${esc(text(x.table_name_cn, '-'))}</td>
                <td>${esc(text(x.field_name, '-'))}</td>
                <td>${esc(text(x.data_type, '-'))}</td>
                <td><span class="result-badge result-${esc(text(x.probe_result, 'NOT_CODE_FIELD'))}">${esc(typeof getProbeResultName === 'function' ? getProbeResultName(x.probe_result) : text(x.probe_result, '-'))}</span></td>
                <td>${esc(typeof getResultSubTypeName === 'function' ? getResultSubTypeName(x.result_sub_type) : text(x.result_sub_type, '-'))}</td>
                <td>${formatEnumCountDisplayLocal(x.enum_count)}</td>
                <td>${formatStandardMatchDisplay(x.standard_code_match)}</td>
                <td>${esc(text(x.probed_at, '-'))}</td>
                <td><button class="btn-link" onclick="viewCFResultDetail(${num(x.id)})">详情</button></td>
            </tr>
        `).join('');

        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">代码字段探查结果</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="cfPerPage" class="per-page-select" onchange="changeCFPerPage(this.value)">
                        <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead>
                        <tr>
                            ${sortHeader('表英文名', 'table_name')}
                            ${sortHeader('表中文名', 'table_name_cn')}
                            ${sortHeader('字段名称', 'field_name')}
                            ${sortHeader('数据类型', 'data_type')}
                            ${sortHeader(`判定结果 <span class="tooltip-info" data-tooltip="${tooltipText}">i</span>`, 'probe_result')}
                            ${sortHeader('子类型', 'result_sub_type')}
                            ${sortHeader('枚举值数', 'enum_count')}
                            ${sortHeader('标准匹配', 'standard_match')}
                            ${sortHeader('探查时间', 'probed_at')}
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody>${rowsHtml}</tbody>
                </table>
            </div>
        `;

        if (!pagination) return;
        pagination.innerHTML = pages > 0 ? `
            <button class="btn btn-secondary" onclick="cfPageChange(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
            <button class="btn btn-secondary" onclick="cfPageChange(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
            <span class="page-info">第 ${page} / ${pages} 页</span>
            ${typeof generatePageButtons === 'function' ? generatePageButtons(page, pages, 'cfPageChange') : ''}
            <button class="btn btn-secondary" onclick="cfPageChange(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
            <button class="btn btn-secondary" onclick="cfPageChange(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
        ` : '';
    }

    // Recovery override: keep all filters/sort/pagination behavior, only force latest standard-match display style.
    window.loadCodeFieldResults = async function (page) {
        const container = document.getElementById('cfResultContainer');
        const pagination = document.getElementById('cfResultPagination');
        if (!container) return;

        const currentPage = num(page || container.dataset.currentPage, 1);
        const perPage = num(container.dataset.perPage || document.getElementById('cfPerPage')?.value, 20);
        const sortBy = container.dataset.sortBy || 'probed_at';
        const sortOrder = container.dataset.sortOrder || 'desc';

        const params = new URLSearchParams();
        params.set('page', String(currentPage));
        params.set('per_page', String(perPage));
        params.set('sort_by', sortBy);
        params.set('sort_order', sortOrder);

        const taskId = document.getElementById('cfTaskSelect')?.value || '';
        const tableName = (document.getElementById('cfFilterTableName')?.value || '').trim();
        const tableNameCn = (document.getElementById('cfFilterTableNameCn')?.value || '').trim();
        const fieldName = (document.getElementById('cfFilterFieldName')?.value || '').trim();
        const probeResult = document.getElementById('cfFilterProbeResult')?.value || '';
        const resultSubType = document.getElementById('cfFilterResultSubType')?.value || '';
        const standardMatch = document.getElementById('cfFilterStandardMatch')?.value || '';

        if (taskId) params.set('task_id', taskId);
        if (tableName) params.set('table_name', tableName);
        if (tableNameCn) params.set('table_name_cn', tableNameCn);
        if (fieldName) params.set('field_name', fieldName);
        if (probeResult) params.set('probe_result', probeResult);
        if (resultSubType) params.set('result_sub_type', resultSubType);
        if (standardMatch) params.set('standard_match', standardMatch);

        container.dataset.currentPage = String(currentPage);
        container.dataset.perPage = String(perPage);
        container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        if (pagination) pagination.innerHTML = '';

        try {
            const response = await fetch(`${API_BASE}/code-field/results?${params.toString()}`).then((res) => res.json());
            if (response.code !== 200) {
                container.innerHTML = `<div class="error-state"><p>${esc(response.message || '加载失败')}</p></div>`;
                return;
            }
            renderCodeFieldListWithLatestStdStyle(response.data || {});
        } catch (err) {
            container.innerHTML = `<div class="error-state"><p>加载失败: ${esc(err.message)}</p></div>`;
        }
    };
})();

(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const text = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));

    // Recovery override: richer detail modal for Code-field result row.
    window.viewCFResultDetail = async function (resultId) {
        try {
            const result = await fetch(`${API_BASE}/code-field/results/${resultId}`).then((res) => res.json());
            if (result.code !== 200) {
                note(result.message || '加载详情失败', 'error');
                return;
            }

            const row = result.data?.result || {};
            const enumValues = Array.isArray(result.data?.enum_values) ? result.data.enum_values : [];
            const matchInfo = row.standard_code_match || null;
            const matched = !!(matchInfo && matchInfo.matched && matchInfo.matched_table);
            const matchRate = Number(matchInfo?.match_rate || 0);
            const matchLevel = text(matchInfo?.match_level, '无');
            const matchDetails = Array.isArray(matchInfo?.details) ? matchInfo.details : [];
            const denominatorCount = num(
                matchInfo?.denominator_count,
                Math.max(num(matchInfo?.standard_code_count), num(matchInfo?.field_distinct_count, num(row.distinct_count)))
            );

            const enumListHtml = enumValues.length > 0
                ? enumValues.slice(0, 20).map((ev) => `
                    <div class="enum-item">
                        <span class="enum-value">${esc(text(ev.enum_value, '-'))}</span>
                        <span class="enum-count">${num(ev.value_count)}次</span>
                        <span class="enum-freq">${(Number(ev.value_frequency || 0) * 100).toFixed(2)}%</span>
                        <span class="enum-type type-${esc(text(ev.value_type, 'OTHER'))}">${esc(text(ev.value_type, '-'))}</span>
                    </div>
                `).join('')
                : '<div style="color:#8c8c8c;">暂无枚举值分布</div>';

            const matchBlock = matched ? `
                <div class="detail-grid">
                    <div class="detail-item"><label>匹配码表：</label><span>${esc(text(matchInfo.matched_table, '-'))}</span></div>
                    <div class="detail-item"><label>匹配率：</label><span>${matchRate.toFixed(2)}%</span></div>
                    <div class="detail-item"><label>匹配等级：</label><span class="match-level-${esc(matchLevel)}">${esc(matchLevel)}</span></div>
                    <div class="detail-item"><label>交集数/分母：</label><span>${num(matchInfo.matched_count)}/${denominatorCount}</span></div>
                </div>
                ${matchDetails.length > 0 ? `
                    <div class="detail-item" style="margin-top:8px;">
                        <label>匹配明细：</label>
                        <span>${esc(matchDetails.slice(0, 10).map((d) => `${text(d.enum_value, '-')}->${text(d.matched_code || d.code_value, '-')}`).join('；'))}</span>
                    </div>
                ` : ''}
            ` : '<div style="color:#8c8c8c;">未匹配到标准代码</div>';

            const probeResultName = typeof getProbeResultName === 'function' ? getProbeResultName(row.probe_result) : text(row.probe_result, '-');
            const resultSubTypeName = typeof getResultSubTypeName === 'function' ? getResultSubTypeName(row.result_sub_type) : text(row.result_sub_type, '-');
            const nullableText = (row.is_nullable === true || row.is_nullable === 'true' || row.is_nullable === 1) ? '是' : '否';

            showModal(`字段详情 - ${esc(text(row.field_name, '-'))}`, `
                <div class="detail-section">
                    <h4>基本信息</h4>
                    <div class="detail-grid">
                        <div class="detail-item"><label>表英文名：</label><span>${esc(text(row.table_name, '-'))}</span></div>
                        <div class="detail-item"><label>表中文名：</label><span>${esc(text(row.table_name_cn, '-'))}</span></div>
                        <div class="detail-item"><label>字段名称：</label><span>${esc(text(row.field_name, '-'))}</span></div>
                        <div class="detail-item"><label>数据类型：</label><span>${esc(text(row.data_type, '-'))}</span></div>
                        <div class="detail-item"><label>可空：</label><span>${nullableText}</span></div>
                        <div class="detail-item"><label>判定结果：</label><span class="result-badge result-${esc(text(row.probe_result, 'NOT_CODE_FIELD'))}">${esc(probeResultName)}</span></div>
                        <div class="detail-item"><label>子类型：</label><span>${esc(resultSubTypeName)}</span></div>
                        <div class="detail-item"><label>总记录数：</label><span>${num(row.total_count)}</span></div>
                        <div class="detail-item"><label>去重计数：</label><span>${num(row.distinct_count)}</span></div>
                        <div class="detail-item"><label>枚举值数：</label><span>${num(row.enum_count)}</span></div>
                        <div class="detail-item"><label>探查时间：</label><span>${esc(text(row.probed_at, '-'))}</span></div>
                    </div>
                </div>
                <div class="detail-section">
                    <h4>标准代码匹配</h4>
                    ${matchBlock}
                </div>
                <div class="detail-section">
                    <h4>枚举值分布（Top 20）</h4>
                    <div class="enum-values-list">
                        ${enumListHtml}
                    </div>
                </div>
            `);
        } catch (err) {
            note(`加载详情失败: ${err.message}`, 'error');
        }
    };
})();

(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));

    if (typeof window.getProbeResultName !== 'function') {
        window.getProbeResultName = function (result) {
            const map = {
                CODE_FIELD: '代码字段',
                NOT_CODE_FIELD: '非代码字段',
                SUSPECT_CODE_FIELD: '疑似代码字段'
            };
            return map[result] || (result || '-');
        };
    }

    if (typeof window.getResultSubTypeName !== 'function') {
        window.getResultSubTypeName = function (subType) {
            const map = {
                STANDARD_CODE: '标准代码',
                HIGH_ENUM_CODE: '超多枚举',
                TRANSLATED_CODE: '翻译后代码',
                FLAG_FIELD: '标识字段',
                DATE_TIME_FIELD: '日期时间字段',
                TIME_INCREMENT_FIELD: '时间增量字段',
                SEQUENCE_FIELD: '序号字段',
                UNIQUE_VALUE_FIELD: '唯一值字段',
                LOGICAL_PRIMARY_KEY_FIELD: '逻辑主键字段',
                FREE_TEXT_FIELD: '自由文本',
                MIXED_FIELD: '混合类型',
                EMPTY_FIELD: '空字段'
            };
            return map[subType] || (subType || '-');
        };
    }

    function cpLevelClass(levelCode, levelName) {
        const code = (levelCode || '').toString().toUpperCase();
        if (code === 'HIGH' || code === 'EXTREME_HIGH') return 'high';
        if (code === 'MEDIUM') return 'medium';
        if (code === 'LOW' || code === 'EXTREME_LOW') return 'low';
        const name = (levelName || '').toString();
        if (name.includes('高')) return 'high';
        if (name.includes('中')) return 'medium';
        if (name.includes('低')) return 'low';
        return 'low';
    }

    window.openComprehensiveSensitiveDetails = function (index) {
        const rows = Array.isArray(window.comprehensiveReportRows) ? window.comprehensiveReportRows : [];
        const row = rows[index];
        if (!row) return;
        const details = (row.sensitive && row.sensitive.details) || [];
        const body = details.length > 0 ? details.map((item) => `
            <tr>
                <td>${esc(item.sensitive_type || '-')}</td>
                <td>${esc(item.level_name || item.sensitive_level || '-')}</td>
                <td>${Number(item.total_score || 0).toFixed(2)}</td>
                <td>${Number(item.d1 || 0).toFixed(2)}</td>
                <td>${Number(item.d2 || 0).toFixed(2)}</td>
                <td>${Number(item.d3 || 0).toFixed(2)}</td>
                <td>${Number(item.d4 || 0).toFixed(2)}</td>
                <td>${Number(item.match_rate || 0).toFixed(2)}%</td>
                <td>${esc(item.detection_time || '-')}</td>
            </tr>
        `).join('') : '<tr><td colspan="9">暂无敏感命中明细</td></tr>';

        showModal('敏感命中明细', `
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>敏感类型</th>
                            <th>敏感等级</th>
                            <th>总得分</th>
                            <th>D1</th>
                            <th>D2</th>
                            <th>D3</th>
                            <th>D4</th>
                            <th>匹配率</th>
                            <th>检测时间</th>
                        </tr>
                    </thead>
                    <tbody>${body}</tbody>
                </table>
            </div>
        `);
    };

    window.openComprehensiveSensitiveSamples = function (index) {
        const rows = Array.isArray(window.comprehensiveReportRows) ? window.comprehensiveReportRows : [];
        const row = rows[index];
        if (!row) return;
        const samples = (row.sensitive && row.sensitive.sample_values) || [];
        const body = samples.length > 0 ? samples.map((val, idx) => `
            <tr>
                <td>${idx + 1}</td>
                <td>${esc(val)}</td>
            </tr>
        `).join('') : '<tr><td colspan="2">暂无示例数据</td></tr>';

        showModal('敏感示例数据', `
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead>
                        <tr><th>序号</th><th>示例值</th></tr>
                    </thead>
                    <tbody>${body}</tbody>
                </table>
            </div>
        `);
    };

    window.renderComprehensiveReport = function (data) {
        const container = document.getElementById('cpReportContainer');
        const pagination = document.getElementById('cpReportPagination');
        if (!container) return;

        const items = Array.isArray(data?.items) ? data.items : [];
        const page = Number(data?.page || 1);
        const pages = Number(data?.pages || 0);
        const total = Number(data?.total || 0);
        const perPage = Number(data?.per_page || container.dataset.perPage || 50);

        container.dataset.currentPage = String(page);
        container.dataset.perPage = String(perPage);
        window.comprehensiveReportRows = items;

        if (!items.length) {
            container.innerHTML = '<div class="empty-state"><p>暂无综合探查报告数据</p></div>';
            if (pagination) pagination.innerHTML = '';
            return;
        }

        const rowsHtml = items.map((row, idx) => {
            const sensitive = row.sensitive || {};
            const quality = row.quality || {};
            const codeField = row.code_field || {};
            const bestDetail = Array.isArray(sensitive.details) && sensitive.details.length > 0 ? sensitive.details[0] : {};
            const levelClass = cpLevelClass(bestDetail.sensitive_level, sensitive.best_level);
            const bestSensitiveType = bestDetail.sensitive_type || '-';

            const stdRate = codeField.standard_match_rate;
            const stdRateNum = stdRate === null || stdRate === undefined ? null : Number(stdRate);
            const stdRateText = stdRateNum === null || Number.isNaN(stdRateNum) ? '-' : `${stdRateNum.toFixed(2)}%`;
            const stdRateBar = stdRateNum === null || Number.isNaN(stdRateNum)
                ? '-'
                : `<div class="data-bar-container cp-data-bar-green"><div class="data-bar-fill" style="width:${Math.max(0, Math.min(100, stdRateNum))}%;"></div><span class="data-bar-value">${stdRateText}</span></div>`;

            const enumCount = codeField.enum_count;
            const enumText = enumCount === null || enumCount === undefined ? '-' : (Number(enumCount) > 1000 ? '1000以上' : String(enumCount));
            const totalCountText = quality.total_count === null || quality.total_count === undefined ? '-' : formatScientificNumber(Number(quality.total_count || 0));
            const nullCountText = quality.null_count === null || quality.null_count === undefined ? '-' : formatScientificNumber(Number(quality.null_count || 0));
            const uniqueCountText = quality.unique_count === null || quality.unique_count === undefined ? '-' : formatScientificNumber(Number(quality.unique_count || 0));
            const minLengthText = quality.min_length === null || quality.min_length === undefined ? '-' : formatScientificNumber(Number(quality.min_length || 0));
            const maxLengthText = quality.max_length === null || quality.max_length === undefined ? '-' : formatScientificNumber(Number(quality.max_length || 0));

            const completenessNum = quality.completeness_rate === null || quality.completeness_rate === undefined ? null : Number(quality.completeness_rate);
            const uniquenessNum = quality.uniqueness_rate === null || quality.uniqueness_rate === undefined ? null : Number(quality.uniqueness_rate);
            const completenessText = completenessNum === null || Number.isNaN(completenessNum) ? '-' : `${completenessNum.toFixed(2)}%`;
            const uniquenessText = uniquenessNum === null || Number.isNaN(uniquenessNum) ? '-' : `${uniquenessNum.toFixed(2)}%`;
            const completenessBar = completenessNum === null || Number.isNaN(completenessNum)
                ? '-'
                : `<div class="data-bar-container"><div class="data-bar-fill" style="width:${Math.max(0, Math.min(100, completenessNum))}%;"></div><span class="data-bar-value">${completenessText}</span></div>`;
            const uniquenessBadge = uniquenessNum === null || Number.isNaN(uniquenessNum)
                ? '-'
                : `<span class="${uniquenessNum >= 90 ? 'text-success' : uniquenessNum >= 70 ? 'text-warning' : 'text-danger'}">${uniquenessText}</span>`;

            const detailLink = Number(sensitive.hit_count || 0) > 0
                ? `<span class="cp-link" onclick="openComprehensiveSensitiveDetails(${idx})">查看详情</span>`
                : '-';
            const sampleLink = (Array.isArray(sensitive.sample_values) && sensitive.sample_values.length > 0)
                ? `<span class="cp-link" onclick="openComprehensiveSensitiveSamples(${idx})">查看示例</span>`
                : '-';

            return `
                <tr>
                    <td class="cp-sticky cp-sticky-1">${esc(row.table_name || '-')}</td>
                    <td class="cp-sticky cp-sticky-2">${esc(row.table_name_cn || '-')}</td>
                    <td class="cp-sticky cp-sticky-3">${esc(row.field_name || '-')}</td>
                    <td class="cp-sticky cp-sticky-4">${esc(row.field_name_cn || '-')}</td>
                    <td>${esc(row.data_type || '-')}</td>
                    <td class="cp-col-sensitive">${sensitive.hit ? '<span class="status-badge success">命中</span>' : '<span class="status-badge">未命中</span>'}</td>
                    <td class="cp-col-sensitive">${Number(sensitive.hit_count || 0)}</td>
                    <td class="cp-col-sensitive">${esc(bestSensitiveType)}</td>
                    <td class="cp-col-sensitive">${Number(sensitive.best_score || 0).toFixed(2)}</td>
                    <td class="cp-col-sensitive">${sensitive.best_level ? `<span class="level-badge ${levelClass}">${esc(formatLevelName(sensitive.best_level) || sensitive.best_level)}</span>` : '-'}</td>
                    <td class="cp-col-sensitive">${esc(sensitive.last_time || '-')}</td>
                    <td class="cp-col-sensitive">${detailLink}</td>
                    <td class="cp-col-sensitive">${sampleLink}</td>
                    <td class="cp-col-quality">${totalCountText}</td>
                    <td class="cp-col-quality">${nullCountText}</td>
                    <td class="cp-col-quality">${uniqueCountText}</td>
                    <td class="cp-col-quality">${completenessBar}</td>
                    <td class="cp-col-quality">${uniquenessBadge}</td>
                    <td class="cp-col-quality">${quality.is_physical_primary_key ? '是' : '否'}</td>
                    <td class="cp-col-quality">${minLengthText}</td>
                    <td class="cp-col-quality">${maxLengthText}</td>
                    <td class="cp-col-quality">${esc(quality.check_time || '-')}</td>
                    <td class="cp-col-code">${codeField.probe_result ? `<span class="result-badge result-${esc(codeField.probe_result)}">${esc(getProbeResultName(codeField.probe_result))}</span>` : '-'}</td>
                    <td class="cp-col-code">${esc(getResultSubTypeName(codeField.result_sub_type || '-'))}</td>
                    <td class="cp-col-code">${enumText}</td>
                    <td class="cp-col-code">${stdRateBar}</td>
                    <td class="cp-col-code">${esc(codeField.matched_table || '-')}</td>
                    <td class="cp-col-code">${esc(codeField.probed_at || '-')}</td>
                </tr>
            `;
        }).join('');

        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">综合探查报告</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="cpReportPerPage" class="per-page-select" onchange="changeComprehensivePerPage(this.value)">
                        <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                        <option value="200" ${perPage === 200 ? 'selected' : ''}>200条/页</option>
                    </select>
                </div>
            </div>
            <div class="cp-report-wrapper">
                <table class="data-table cp-report-table">
                    <thead>
                        <tr>
                            <th class="cp-sticky cp-sticky-1" rowspan="2">表名</th>
                            <th class="cp-sticky cp-sticky-2" rowspan="2">表中文名</th>
                            <th class="cp-sticky cp-sticky-3" rowspan="2">字段名</th>
                            <th class="cp-sticky cp-sticky-4" rowspan="2">字段中文名</th>
                            <th rowspan="2">数据类型</th>
                            <th colspan="8" class="cp-head-sensitive">敏感数据探查</th>
                            <th colspan="9" class="cp-head-quality">数据质量探查</th>
                            <th colspan="6" class="cp-head-code">代码字段探查</th>
                        </tr>
                        <tr>
                            <th class="cp-head-sensitive">是否命中</th>
                            <th class="cp-head-sensitive">命中条数</th>
                            <th class="cp-head-sensitive">最高得分敏感类型</th>
                            <th class="cp-head-sensitive">最高得分</th>
                            <th class="cp-head-sensitive">最高等级</th>
                            <th class="cp-head-sensitive">最近检测时间</th>
                            <th class="cp-head-sensitive">命中明细</th>
                            <th class="cp-head-sensitive">示例数据</th>
                            <th class="cp-head-quality">行数</th>
                            <th class="cp-head-quality">空值数</th>
                            <th class="cp-head-quality">去重数</th>
                            <th class="cp-head-quality">完整率</th>
                            <th class="cp-head-quality">唯一率</th>
                            <th class="cp-head-quality">物理主键</th>
                            <th class="cp-head-quality">最小长度</th>
                            <th class="cp-head-quality">最大长度</th>
                            <th class="cp-head-quality">最近检测时间</th>
                            <th class="cp-head-code">判定结果</th>
                            <th class="cp-head-code">子类型</th>
                            <th class="cp-head-code">枚举值数</th>
                            <th class="cp-head-code">标准匹配率</th>
                            <th class="cp-head-code">匹配代码类型</th>
                            <th class="cp-head-code">最近检测时间</th>
                        </tr>
                    </thead>
                    <tbody>${rowsHtml}</tbody>
                </table>
            </div>
        `;

        if (!pagination) return;
        pagination.innerHTML = pages > 0 ? `
            <button class="btn btn-secondary" onclick="goToComprehensivePage(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
            <button class="btn btn-secondary" onclick="goToComprehensivePage(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
            <span class="page-info">第 ${page} / ${pages} 页</span>
            ${typeof generatePageButtons === 'function' ? generatePageButtons(page, pages, 'goToComprehensivePage') : ''}
            <button class="btn btn-secondary" onclick="goToComprehensivePage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
            <button class="btn btn-secondary" onclick="goToComprehensivePage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
        ` : '';
    };
})();

if (typeof window.getCFJudgmentTooltipText !== 'function') {
    window.getCFJudgmentTooltipText = function () {
        return [
            '判定结果规则（定量）',
            '代码字段：基础规则命中，或 a = c 且 c >= 50。',
            '疑似代码字段：未触发“代码字段/非代码字段”覆盖规则，但满足疑似判定条件。',
            '非代码字段：基础规则判定为非代码，或 enum_count >= 100 且 (c-a)/b >= 20%。',
            '说明：a=探查字段与标准代码编号交集数，b=标准代码编号数，c=字段去重数。'
        ].join('\n');
    };
}

// Backup compatibility aliases:
// keep legacy function names from app.js.corrupted.bak callable after recovery merges.
(function () {
    const bindAlias = (legacyName, latestName) => {
        if (typeof globalThis[legacyName] !== 'function' && typeof globalThis[latestName] === 'function') {
            globalThis[legacyName] = function (...args) {
                return globalThis[latestName](...args);
            };
        }
    };

    bindAlias('loadCFTasks', 'loadCodeFieldTasks');
    bindAlias('loadCFStats', 'loadCodeFieldStats');
    bindAlias('loadCFResults', 'loadCodeFieldResults');
    bindAlias('loadCFTables', 'loadCodeFieldTablesBySource');
    bindAlias('changeCFPerPage', 'changeCFPerPage');
    bindAlias('cfPageChange', 'cfPageChange');
    bindAlias('cfToggleSort', 'cfToggleSort');
    bindAlias('loadTableLevelTaskTables', 'loadTableLevelTables');

    if (typeof globalThis.loadStandardCodeList !== 'function' && typeof globalThis.loadStandardCodes === 'function') {
        globalThis.loadStandardCodeList = function (page) {
            const p = Number(page || 1);
            return globalThis.loadStandardCodes(Number.isFinite(p) ? p : 1);
        };
    }

    if (typeof globalThis.openStandardCodeManagePage !== 'function') {
        globalThis.openStandardCodeManagePage = function () {
            if (typeof globalThis.openTab === 'function') {
                globalThis.openTab('code-field-std-manage');
            }
        };
    }

    if (typeof globalThis.renderCFResults !== 'function') {
        globalThis.renderCFResults = function () {
            if (typeof globalThis.loadCodeFieldResults === 'function') {
                const page = parseInt(document.getElementById('cfResultContainer')?.dataset?.currentPage || '1', 10) || 1;
                return globalThis.loadCodeFieldResults(page);
            }
        };
    }

    if (typeof globalThis.tlSafeList !== 'function') {
        globalThis.tlSafeList = function (v) {
            if (Array.isArray(v)) return v.filter((x) => x !== null && x !== undefined && String(x).trim() !== '');
            if (v === null || v === undefined) return [];
            const text = String(v).trim();
            return text ? [text] : [];
        };
    }
})();

const PAGE_TITLES = {
    'dashboard': 'Dashboard',
    'datasource': 'Datasource',
    'metadata': 'Metadata',
    'governance-rules': 'Governance Rules',
    'sensitive-data': 'Sensitive Probe',
    'quality-data': 'Quality Probe',
    'code-field-probe': 'Code Field Probe',
    'table-level-probe': 'Table Level Probe',
    'code-field-std-manage': 'Standard Code Manage',
    'probe-tasks': 'Probe Tasks',
    'field-lineage': 'Field Lineage',
    'field-search': 'Field Search',
    'comprehensive-probe': 'Comprehensive Probe'
};

document.addEventListener('DOMContentLoaded', function() {
    initNavigation();
    openTab('dashboard');
    initGlobalSearch();
    initUiEnhancementObservers();
});

function initNavigation() {
    console.log('Initializing navigation...');

    const tableLevelNav = document.querySelector('.nav-item[data-page="table-level-probe"] span');
    if (tableLevelNav) {
        tableLevelNav.textContent = '表级数据探查';
    }
    
    document.querySelectorAll('.nav-item').forEach(item => {
        item.addEventListener('click', function(e) {
            e.stopPropagation();
            const page = this.dataset.page;
            console.log('Nav item clicked:', page);
            if (page) {
                openTab(page);
            }
        });
    });
    
    document.querySelectorAll('.nav-group-title').forEach(title => {
        title.addEventListener('click', function(e) {
            e.stopPropagation();
            this.parentElement.classList.toggle('expanded');
        });
    });

    document.querySelectorAll('.nav-subgroup-title').forEach(title => {
        title.addEventListener('click', function(e) {
            e.stopPropagation();
            this.parentElement.classList.toggle('expanded');
        });
    });
    
    document.querySelectorAll('.nav-group').forEach(group => {
        group.classList.add('expanded');
    });

    document.querySelectorAll('.nav-subgroup').forEach(group => {
        group.classList.add('expanded');
    });
    
    console.log('Navigation initialized, nav-items found:', document.querySelectorAll('.nav-item').length);
}

function openTab(pageId) {
    console.log('openTab called with:', pageId);

    if (!openTabs.includes(pageId)) {
        openTabs.push(pageId);
        pageContents[pageId] = '';
        pageFirstLoaded[pageId] = false;
    }

    activeTab = pageId;
    renderTabs();
    loadPageContent(pageId);

    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.remove('active');
        if (item.dataset.page === pageId) {
            item.classList.add('active');
        }
    });

    console.log('openTab completed, activeTab:', activeTab);
}

function closeTab(pageId, event) {
    if (event) {
        event.stopPropagation();
    }

    const index = openTabs.indexOf(pageId);
    if (index > -1) {
        openTabs.splice(index, 1);
        delete pageContents[pageId];
        delete pageFirstLoaded[pageId];
        delete pageStates[pageId];

        const tabPane = document.getElementById(`tab-${pageId}`);
        if (tabPane) {
            tabPane.remove();
        }
    }

    if (activeTab === pageId) {
        if (openTabs.length > 0) {
            const newIndex = Math.min(index, openTabs.length - 1);
            activeTab = openTabs[newIndex];
        } else {
            activeTab = 'dashboard';
            if (!openTabs.includes(activeTab)) {
                openTabs.push(activeTab);
            }
        }
    }

    renderTabs();
    loadPageContent(activeTab);

    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.remove('active');
        if (item.dataset.page === activeTab) {
            item.classList.add('active');
        }
    });
}

function renderTabs() {
    const tabsHeader = document.getElementById('tabsHeader');
    
    tabsHeader.innerHTML = openTabs.map(pageId => `
        <div class="tab-item ${pageId === activeTab ? 'active' : ''}" onclick="switchTab('${pageId}')">
            <span>${PAGE_TITLES[pageId] || pageId}</span>
            ${pageId !== 'dashboard' ? `<button class="tab-close" onclick="closeTab('${pageId}', event)"><i class="fas fa-times"></i></button>` : ''}
        </div>
    `).join('');
}

function switchTab(pageId) {
    activeTab = pageId;
    renderTabs();
    loadPageContent(pageId);
    
    document.querySelectorAll('.nav-item').forEach(item => {
        item.classList.remove('active');
        if (item.dataset.page === pageId) {
            item.classList.add('active');
        }
    });
}

function loadPageContent(pageId) {
    const container = document.getElementById('tabsContent');

    openTabs.forEach(pid => {
        let tabPane = document.getElementById(`tab-${pid}`);
        if (!tabPane) {
            tabPane = document.createElement('div');
            tabPane.className = 'tab-pane';
            tabPane.id = `tab-${pid}`;
            container.appendChild(tabPane);
        }
        tabPane.className = `tab-pane ${pid === activeTab ? 'active' : ''}`;

        if (!pageFirstLoaded[pid] && pageContents[pid]) {
            tabPane.innerHTML = pageContents[pid];
            pageFirstLoaded[pid] = true;
        }
    });

    if (!pageFirstLoaded[pageId]) {
        pageFirstLoaded[pageId] = true;
        loadPage(pageId);
    }

    scheduleUiEnhancements();
}

function ensurePageLoaderFallbacks() {
    const fallback = function (container, pageId) {
        if (!container) return;
        container.innerHTML = '<div class="empty-state"><i class="fas fa-tools"></i><p>功能开发中...</p></div>';
        if (pageId) {
            pageContents[pageId] = container.innerHTML;
        }
    };

    const names = [
        'loadDashboard',
        'loadDataSourcePage',
        'loadMetadataPage',
        'loadGovernanceRulesPage',
        'loadSensitiveDataPage',
        'loadQualityDataPage',
        'loadComprehensiveProbePage',
        'loadCodeFieldProbePage',
        'loadTableLevelProbePage',
        'loadStandardCodeManagePage',
        'loadProbeTasksPage',
        'loadFieldLineagePage',
        'loadFieldSearchPage'
    ];

    names.forEach(name => {
        if (typeof globalThis[name] !== 'function') {
            globalThis[name] = fallback;
        }
    });
}

function loadPage(page) {
    ensurePageLoaderFallbacks();
    const tabPane = document.getElementById(`tab-${page}`);
    if (!tabPane) return;

    tabPane.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';

    const pageLoaderNames = {
        'dashboard': 'loadDashboard',
        'datasource': 'loadDataSourcePage',
        'metadata': 'loadMetadataPage',
        'governance-rules': 'loadGovernanceRulesPage',
        'sensitive-data': 'loadSensitiveDataPage',
        'quality-data': 'loadQualityDataPage',
        'comprehensive-probe': 'loadComprehensiveProbePage',
        'code-field-probe': 'loadCodeFieldProbePage',
        'table-level-probe': 'loadTableLevelProbePage',
        'code-field-std-manage': 'loadStandardCodeManagePage',
        'probe-tasks': 'loadProbeTasksPage',
        'field-lineage': 'loadFieldLineagePage',
        'field-search': 'loadFieldSearchPage'
    };

    const loaderName = pageLoaderNames[page];
    const loader = loaderName ? globalThis[loaderName] : null;
    if (typeof loader === 'function') {
        loader(tabPane, page);
    } else {
        tabPane.innerHTML = '<div class="empty-state"><i class="fas fa-tools"></i><p>功能开发中...</p></div>';
        pageContents[page] = tabPane.innerHTML;
    }
}

function initGlobalSearch() {
    const searchInput = document.getElementById('globalSearch');
    const searchResults = document.getElementById('searchResults');
    let debounceTimer;
    
    searchInput.addEventListener('input', function() {
        clearTimeout(debounceTimer);
        const keyword = this.value.trim();
        
        if (keyword.length < 2) {
            searchResults.style.display = 'none';
            return;
        }
        
        debounceTimer = setTimeout(() => {
            fetch(`${API_BASE}/fields/search?keyword=${encodeURIComponent(keyword)}&per_page=5`)
                .then(res => res.json())
                .then(data => {
                    if (data.code === 200 && data.data.items.length > 0) {
                        searchResults.innerHTML = data.data.items.map(item => `
                            <div class="search-result-item" onclick="showFieldDetail('${item.field_id}')">
                                <i class="fas fa-columns"></i>
                                <div>
                                    <div class="result-name">${item.field_name}</div>
                                    <div class="result-info">${item.table_name || ''} - ${item.source_name || ''}</div>
                                </div>
                            </div>
                        `).join('');
                        searchResults.style.display = 'block';
                    } else {
                        searchResults.innerHTML = '<div class="no-results">未找到匹配结果</div>';
                        searchResults.style.display = 'block';
                    }
                });
        }, 300);
    });
    
    document.addEventListener('click', function(e) {
        if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
            searchResults.style.display = 'none';
        }
    });
}

function loadDashboard(container, pageId) {
    if (!pageId) pageId = 'dashboard';
    container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';

    fetch(`${API_BASE}/dashboard/overview`)
        .then(res => {
            if (!res.ok) throw new Error('Network error');
            return res.json();
        })
        .then(data => {
            if (data.code === 200) {
                const stats = data.data;
                container.innerHTML = `
                    <div class="page-header">
                        <h2>首页概览</h2>
                    </div>
                    <div class="stats-grid">
                        <div class="stat-card">
                            <div class="stat-icon" style="background: #1890ff;">
                                <i class="fas fa-database"></i>
                            </div>
                            <div class="stat-info">
                                <div class="stat-value">${stats.total_sources || 0}</div>
                                <div class="stat-label">数据源</div>
                            </div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-icon" style="background: #52c41a;">
                                <i class="fas fa-table"></i>
                            </div>
                            <div class="stat-info">
                                <div class="stat-value">${stats.total_tables || 0}</div>
                                <div class="stat-label">数据表</div>
                            </div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-icon" style="background: #faad14;">
                                <i class="fas fa-columns"></i>
                            </div>
                            <div class="stat-info">
                                <div class="stat-value">${stats.total_fields || 0}</div>
                                <div class="stat-label">字段数</div>
                            </div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-icon" style="background: #ff4d4f;">
                                <i class="fas fa-lock"></i>
                            </div>
                            <div class="stat-info">
                                <div class="stat-value">${stats.total_sensitive || 0}</div>
                                <div class="stat-label">敏感字段</div>
                            </div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-icon" style="background: #722ed1;">
                                <i class="fas fa-tasks"></i>
                            </div>
                            <div class="stat-info">
                                <div class="stat-value">${stats.total_rules || 0}</div>
                                <div class="stat-label">治理规则</div>
                            </div>
                        </div>
                        <div class="stat-card">
                            <div class="stat-icon" style="background: #13c2c2;">
                                <i class="fas fa-exclamation-triangle"></i>
                            </div>
                            <div class="stat-info">
                                <div class="stat-value">${stats.pending_exceptions || 0}</div>
                                <div class="stat-label">待处理异常</div>
                            </div>
                        </div>
                    </div>

                    <div class="dashboard-row">
                        <div class="dashboard-section">
                            <div class="section-header">
                                <h3>快捷入口</h3>
                            </div>
                            <div class="quick-actions">
                                <div class="quick-action-card" onclick="openTab('datasource')">
                                    <i class="fas fa-plus-circle"></i>
                                    <span>添加数据源</span>
                                </div>
                                <div class="quick-action-card" onclick="openTab('probe-tasks')">
                                <i class="fas fa-tasks"></i>
                                <span>探查任务</span>
                            </div>
                                <div class="quick-action-card" onclick="openTab('sensitive-data')">
                                    <i class="fas fa-search"></i>
                                    <span>敏感数据探查</span>
                                </div>
                                <div class="quick-action-card" onclick="openTab('probe-tasks')">
                                    <i class="fas fa-tasks"></i>
                                    <span>探查任务</span>
                                </div>
                            </div>
                        </div>

                        <div class="dashboard-section">
                            <div class="section-header">
                                <h3>敏感数据分布</h3>
                            </div>
                            <div id="sensitiveChart" class="chart-container" style="height: 250px;"></div>
                        </div>
                    </div>

                    <div class="dashboard-row">
                        <div class="dashboard-section">
                            <div class="section-header">
                                <h3>最近活动</h3>
                            </div>
                            <div id="recentActivities" class="activity-list"></div>
                        </div>

                        <div class="dashboard-section">
                            <div class="section-header">
                                <h3>数据源概览</h3>
                            </div>
                            <div id="datasourceOverview" class="datasource-list"></div>
                        </div>
                    </div>
                `;

                loadRecentActivities();
                loadSensitiveChart();
                loadDatasourceOverview();
                pageContents[pageId] = container.innerHTML;
            } else {
                container.innerHTML = `<div class="error-state"><i class="fas fa-exclamation-circle"></i><p>加载失败: ${data.message}</p></div>`;
                pageContents[pageId] = container.innerHTML;
            }
        })
        .catch(err => {
            console.error('Dashboard load error:', err);
            container.innerHTML = `<div class="error-state"><i class="fas fa-exclamation-circle"></i><p>加载失败，请刷新页面重试</p><p style="font-size: 12px; color: #999;">${err.message}</p></div>`;
            pageContents[pageId] = container.innerHTML;
        });
}

function loadSensitiveChart() {
    fetch(`${API_BASE}/sensitive/stats`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const stats = result.data;
                const container = document.getElementById('sensitiveChart');
                if (!container) return;
                
                const total = stats.total || 0;
                if (total === 0) {
                    container.innerHTML = '<div class="empty-state" style="padding: 40px;"><p>暂无敏感数据检测结果</p></div>';
                    return;
                }
                
                const high = stats.high_level || 0;
                const medium = stats.medium_level || 0;
                const low = stats.low_level || 0;
                
                container.innerHTML = `
                    <div class="chart-bars">
                        <div class="chart-bar-item">
                            <div class="bar-label">高敏感</div>
                            <div class="bar-container">
                                <div class="bar-fill high" style="width: ${total > 0 ? (high/total*100) : 0}%"></div>
                            </div>
                            <div class="bar-value">${high}</div>
                        </div>
                        <div class="chart-bar-item">
                            <div class="bar-label">中敏感</div>
                            <div class="bar-container">
                                <div class="bar-fill medium" style="width: ${total > 0 ? (medium/total*100) : 0}%"></div>
                            </div>
                            <div class="bar-value">${medium}</div>
                        </div>
                        <div class="chart-bar-item">
                            <div class="bar-label">低敏感</div>
                            <div class="bar-container">
                                <div class="bar-fill low" style="width: ${total > 0 ? (low/total*100) : 0}%"></div>
                            </div>
                            <div class="bar-value">${low}</div>
                        </div>
                    </div>
                    <div class="chart-summary">
                        <span>共检测到 <strong>${total}</strong> 个敏感字段</span>
                        <span>已脱敏 <strong>${stats.desensitized || 0}</strong> 个</span>
                    </div>
                `;
            }
        })
        .catch(err => {
            console.error('Sensitive chart error:', err);
        });
}

function loadDatasourceOverview() {
    fetch(`${API_BASE}/datasources?page=1&per_page=5`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const container = document.getElementById('datasourceOverview');
                if (!container) return;
                
                if (false && result.data.items.length === 0) {
                    container.innerHTML = '<div class="empty-state" style="padding: 20px;"><p>暂无数据源，<a href="javascript:openTab(\'datasource\')">立即添加</a></p></div>';
                    return;
                }
                
                container.innerHTML = `
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>名称</th>
                                <th>类型</th>
                                <th>状态</th>
                                <th>同步时间</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${result.data.items.map(ds => `
                                <tr>
                                    <td><i class="fas fa-${getSourceIcon(ds.source_type)}" style="margin-right: 8px; color: #1890ff;"></i>${ds.source_name}</td>
                                    <td>${getSourceTypeName(ds.source_type)}</td>
                                    <td><span class="status-badge ${ds.status === 'ACTIVE' ? 'active' : ''}">${ds.status === 'ACTIVE' ? '正常' : '异常'}</span></td>
                                    <td>${ds.last_sync_time || '未同步'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                `;
            }
        })
        .catch(err => {
            console.error('Datasource overview error:', err);
        });
}

function loadRecentActivities() {
    fetch(`${API_BASE}/dashboard/recent_activities?limit=5`)
        .then(res => res.json())
        .then(data => {
            if (data.code === 200) {
                const container = document.getElementById('recentActivities');
                if (!container) return;
                
                if (!data.data || data.data.length === 0) {
                    container.innerHTML = '<div class="empty-state" style="padding: 20px;"><p>暂无活动记录</p></div>';
                    return;
                }
                
                container.innerHTML = data.data.map(activity => `
                    <div class="activity-item">
                        <div class="activity-icon ${activity.status === 'SUCCESS' ? 'success' : activity.status === 'FAILED' ? 'error' : ''}">
                            <i class="fas fa-${activity.type === 'rule_execution' ? 'check' : 'exclamation'}"></i>
                        </div>
                        <div class="activity-content">
                            <div class="activity-text">${activity.content}</div>
                            <div class="activity-time">${activity.time}</div>
                        </div>
                    </div>
                `).join('');
            }
        })
        .catch(err => {
            console.error('Recent activities error:', err);
            const container = document.getElementById('recentActivities');
            if (container) {
                container.innerHTML = '<div class="empty-state" style="padding: 20px;"><p>加载活动记录失败</p></div>';
            }
        });
}

function loadDataSourcePage(container, pageId) {
    if (!pageId) pageId = 'datasource';
    container.innerHTML = `
        <div class="page-header">
            <h2>数据源管理</h2>
            <button class="btn btn-primary" onclick="showAddDataSourceModal()">
                <i class="fas fa-plus"></i> 添加数据源
            </button>
        </div>
        <div class="filter-bar">
            <select id="sourceTypeFilter" onchange="loadDataSources(1)">
                <option value="">全部类型</option>
                <option value="POSTGRESQL">PostgreSQL</option>
                <option value="EXCEL">Excel文件</option>
                <option value="CSV">CSV文件</option>
            </select>
            <input type="text" id="sourceKeyword" placeholder="搜索数据源名称..." onkeyup="if(event.key==='Enter')loadDataSources()">
            <button class="btn btn-secondary" onclick="loadDataSources()">
                <i class="fas fa-search"></i> 查询
            </button>
        </div>
        <div id="dataSourceList" class="data-list" data-current-page="1" data-per-page="20"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadDataSources(1);
}

function loadDataSources(pageOverride) {
    const sourceType = document.getElementById('sourceTypeFilter')?.value || '';
    const keyword = document.getElementById('sourceKeyword')?.value || '';
    const container = document.getElementById('dataSourceList');
    if (!container) return;
    const perPage = parseInt(container.dataset.perPage || '20', 10) || 20;
    const currentPage = (typeof pageOverride === 'number' && pageOverride > 0)
        ? pageOverride
        : 1;
    container.dataset.currentPage = String(currentPage);
    
    let url = `${API_BASE}/datasources?page=${currentPage}&per_page=${perPage}`;
    if (sourceType) url += `&source_type=${sourceType}`;
    if (keyword) url += `&keyword=${encodeURIComponent(keyword)}`;
    
    fetch(url)
        .then(res => res.json())
        .then(data => {
            if (data.code === 200) {
                const payload = data.data || {};
                const items = Array.isArray(payload.items) ? payload.items : [];
                const page = Number(payload.page || currentPage);
                const pages = Number(payload.pages || 0);
                const total = Number(payload.total || 0);
                
                if (items.length === 0) {
                    container.innerHTML = '<div class="empty-state"><i class="fas fa-database"></i><p>暂无数据源，请添加数据源</p></div>';
                    return;
                }
                
                container.innerHTML = `
                    <div class="toolbar-row">
                        <div class="toolbar-left"></div>
                        <div class="toolbar-right">
                            <span class="pagination-info">共 ${total} 条</span>
                            <select class="per-page-select" onchange="changeDataSourcePerPage(this.value)">
                                <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                                <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                                <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                            </select>
                        </div>
                    </div>
                    ${items.map(source => `
                    <div class="data-card">
                        <div class="card-header">
                            <div class="card-title">
                                <i class="fas fa-${getSourceIcon(source.source_type)}"></i>
                                ${source.source_name}
                            </div>
                            <span class="status-badge ${source.status === 'ACTIVE' ? 'active' : ''}">${source.status === 'ACTIVE' ? '正常' : '异常'}</span>
                        </div>
                        <div class="card-body">
                            <div class="info-row">
                                <span class="label">类型：</span>
                                <span class="value">${getSourceTypeName(source.source_type)}</span>
                            </div>
                            ${source.source_type === 'POSTGRESQL' ? `
                                <div class="info-row">
                                    <span class="label">主机：</span>
                                    <span class="value">${source.host}:${source.port}</span>
                                </div>
                                <div class="info-row">
                                    <span class="label">数据库：</span>
                                    <span class="value">${source.database}</span>
                                </div>
                            ` : `
                                <div class="info-row">
                                    <span class="label">文件路径：</span>
                                    <span class="value" title="${source.file_path || '-'}">${source.file_path || '-'}</span>
                                </div>
                            `}
                            <div class="info-row">
                                <span class="label">同步时间：</span>
                                <span class="value">${source.last_sync_time || '未同步'}</span>
                            </div>
                        </div>
                        <div class="card-actions">
                            <button class="btn btn-sm btn-secondary" onclick="testDataSourceConnection('${source.source_id}')">
                                <i class="fas fa-plug"></i> 测试
                            </button>
                            <button class="btn btn-sm btn-primary" onclick="syncDataSource('${source.source_id}')">
                                <i class="fas fa-sync"></i> 同步
                            </button>
                            <button class="btn btn-sm btn-info" onclick="viewDataSourceDetail('${source.source_id}')">
                                <i class="fas fa-eye"></i> 查看
                            </button>
                            <button class="btn btn-sm btn-danger" onclick="deleteDataSource('${source.source_id}')">
                                <i class="fas fa-trash"></i> 删除
                            </button>
                        </div>
                    </div>
                    `).join('')}
                    ${pages > 1 ? `
                        <div class="pagination">
                            <button class="btn btn-secondary" onclick="goToDataSourcePage(1)" ${page === 1 ? 'disabled' : ''}>首页</button>
                            <button class="btn btn-secondary" onclick="goToDataSourcePage(${page - 1})" ${page === 1 ? 'disabled' : ''}>上一页</button>
                            <span class="page-info">第 ${page} / ${pages} 页</span>
                            <button class="btn btn-secondary" onclick="goToDataSourcePage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                            <button class="btn btn-secondary" onclick="goToDataSourcePage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
                        </div>
                    ` : ''}
                `;
            }
        });
}

function changeDataSourcePerPage(value) {
    const container = document.getElementById('dataSourceList');
    if (!container) return;
    container.dataset.perPage = String(value);
    container.dataset.currentPage = '1';
    loadDataSources(1);
}

function goToDataSourcePage(page) {
    const container = document.getElementById('dataSourceList');
    if (!container) return;
    container.dataset.currentPage = String(page);
    loadDataSources(page);
}

function showAddDataSourceModal() {
    showModal('添加数据源', `
        <form id="dataSourceForm">
            <div class="form-group">
                <label>数据源名称 *</label>
                <input type="text" id="sourceName" required placeholder="请输入数据源名称">
            </div>
            <div class="form-group">
                <label>数据源类型 *</label>
                <select id="sourceType" required onchange="toggleSourceFields()">
                    <option value="">请选择</option>
                    <option value="POSTGRESQL">PostgreSQL</option>
                    <option value="EXCEL">Excel文件</option>
                    <option value="CSV">CSV文件</option>
                </select>
            </div>
            
            <div id="dbFields" style="display:none;">
                <div class="form-group">
                    <label>主机地址 *</label>
                    <input type="text" id="dbHost" placeholder="例如：localhost">
                </div>
                <div class="form-group">
                    <label>端口 *</label>
                    <input type="number" id="dbPort" value="5432" placeholder="默认5432">
                </div>
                <div class="form-group">
                    <label>用户名 *</label>
                    <input type="text" id="dbUsername" placeholder="数据库用户名">
                </div>
                <div class="form-group">
                    <label>密码 *</label>
                    <input type="password" id="dbPassword" placeholder="数据库密码">
                </div>
                <div class="form-group">
                    <label>数据库名 *</label>
                    <input type="text" id="dbDatabase" placeholder="数据库名称">
                </div>
                <div class="form-group" style="margin-top: 16px;">
                    <button type="button" class="btn btn-secondary" onclick="testNewDataSourceConnection()">
                        <i class="fas fa-plug"></i> 测试连接
                    </button>
                    <span id="testConnectionResult" style="margin-left: 10px;"></span>
                </div>
            </div>
            
            <div id="fileFields" style="display:none;">
                <div class="form-group">
                    <label>文件路径 *</label>
                    <div style="display: flex; gap: 8px;">
                        <input type="text" id="filePath" placeholder="选择文件后自动填充，或手动输入完整路径" style="flex: 1;">
                        <button type="button" class="btn btn-secondary" onclick="selectFile()">
                            <i class="fas fa-folder-open"></i> 浏览
                        </button>
                    </div>
                    <input type="file" id="fileInput" style="display: none;" accept=".xlsx,.xls,.csv" onchange="handleFileSelect(event)">
                    <div style="color: #8C8C8C; font-size: 12px; margin-top: 4px;">
                        <i class="fas fa-info-circle"></i> 点击"浏览"上传文件到服务器，或手动输入本地完整路径
                    </div>
                </div>
                <div class="form-group">
                    <label>文件信息</label>
                    <div id="fileInfo" style="color: #666; font-size: 12px;"></div>
                </div>
            </div>
            
            <div class="form-group">
                <label>描述</label>
                <textarea id="sourceDescription" rows="3" placeholder="数据源描述"></textarea>
            </div>
            
            <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button type="submit" class="btn btn-primary">保存</button>
            </div>
        </form>
    `);
}

function toggleSourceFields() {
    const type = document.getElementById('sourceType').value;
    document.getElementById('dbFields').style.display = type === 'POSTGRESQL' ? 'block' : 'none';
    document.getElementById('fileFields').style.display = (type === 'EXCEL' || type === 'CSV') ? 'block' : 'none';
}

function selectFile() {
    const fileInput = document.getElementById('fileInput');
    if (fileInput) {
        fileInput.click();
    }
}

function handleFileSelect(e) {
    const file = e.target.files[0];
    if (file) {
        const fileInfo = document.getElementById('fileInfo');
        fileInfo.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 正在上传文件...';
        
        const formData = new FormData();
        formData.append('file', file);
        
        fetch(`${API_BASE}/upload/file`, {
            method: 'POST',
            body: formData
        })
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                document.getElementById('filePath').value = result.data.file_path;
                const fileSize = (file.size / 1024).toFixed(2) + ' KB';
                fileInfo.innerHTML = '<i class="fas fa-check-circle" style="color: #52c41a;"></i> ' + file.name + ' (' + fileSize + ') - 上传成功';
            } else {
                fileInfo.innerHTML = '<i class="fas fa-times-circle" style="color: #ff4d4f;"></i> 上传失败: ' + result.message;
            }
        })
        .catch(err => {
            fileInfo.innerHTML = '<i class="fas fa-times-circle" style="color: #ff4d4f;"></i> 上传错误: ' + err.message;
        });
    }
}

function testNewDataSourceConnection() {
    const type = document.getElementById('sourceType').value;
    if (type !== 'POSTGRESQL') {
        showNotification('测试连接仅支持PostgreSQL数据源', 'warning');
        return;
    }
    
    const host = document.getElementById('dbHost').value;
    const port = document.getElementById('dbPort').value;
    const username = document.getElementById('dbUsername').value;
    const password = document.getElementById('dbPassword').value;
    const database = document.getElementById('dbDatabase').value;
    
    if (!host || !port || !username || !password || !database) {
        showNotification('请填写完整的数据库连接信息', 'warning');
        return;
    }
    
    const resultSpan = document.getElementById('testConnectionResult');
    resultSpan.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 测试中...';
    
    const testData = {
        source_type: 'POSTGRESQL',
        host: host,
        port: parseInt(port),
        username: username,
        password: password,
        database: database
    };
    
    fetch(`${API_BASE}/datasources/test-connection`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(testData)
    })
    .then(res => res.json())
    .then(result => {
        if (result.code === 200 && result.data && result.data.success) {
            resultSpan.innerHTML = '<span style="color: #52c41a;"><i class="fas fa-check-circle"></i> 连接成功</span>';
            showNotification('数据库连接成功', 'success');
        } else {
            resultSpan.innerHTML = '<span style="color: #ff4d4f;"><i class="fas fa-times-circle"></i> 连接失败</span>';
            showNotification('连接失败: ' + (result.data?.message || result.message), 'error');
        }
    })
    .catch(err => {
        resultSpan.innerHTML = '<span style="color: #ff4d4f;"><i class="fas fa-times-circle"></i> 连接错误</span>';
        showNotification('连接错误: ' + err.message, 'error');
    });
}

function saveDataSource() {
    const type = document.getElementById('sourceType').value;
    
    if (!type) {
        showNotification('请选择数据源类型', 'error');
        return;
    }
    
    const sourceName = document.getElementById('sourceName').value;
    if (!sourceName) {
        showNotification('请输入数据源名称', 'error');
        return;
    }
    
    const data = {
        source_name: sourceName,
        source_type: type,
        description: document.getElementById('sourceDescription').value
    };
    
    if (type === 'POSTGRESQL') {
        data.host = document.getElementById('dbHost').value;
        data.port = parseInt(document.getElementById('dbPort').value) || 5432;
        data.username = document.getElementById('dbUsername').value;
        data.password = document.getElementById('dbPassword').value;
        data.database = document.getElementById('dbDatabase').value;
        
        if (!data.host || !data.username || !data.password || !data.database) {
            showNotification('请填写完整的数据库连接信息', 'error');
            return;
        }
    } else {
        data.file_path = document.getElementById('filePath').value;
        if (!data.file_path) {
            showNotification('请选择或输入文件路径', 'error');
            return;
        }
    }
    
    console.log('Saving data source:', data);
    showLoading();
    
    fetch(`${API_BASE}/datasources`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(res => {
        console.log('Response status:', res.status);
        return res.json();
    })
    .then(result => {
        console.log('Response result:', result);
        hideLoading();
        if (result.code === 200) {
            closeModal();
            loadDataSources();
            showNotification('数据源添加成功', 'success');
        } else {
            showNotification('保存失败: ' + (result.message || '未知错误'), 'error');
        }
    })
    .catch(err => {
        console.error('Fetch error:', err);
        hideLoading();
        showNotification('请求失败: ' + err.message, 'error');
    });
}

function testDataSourceConnection(sourceId) {
    showLoading();
    fetch(`${API_BASE}/datasources/${sourceId}/test`, {method: 'POST'})
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200 && result.data && result.data.success) {
                showNotification('连接成功', 'success');
            } else {
                showNotification('连接失败: ' + (result.data?.message || result.message), 'error');
            }
        });
}

function syncDataSource(sourceId) {
    const syncButton = document.querySelector(`button[onclick="syncDataSource('${sourceId}')"]`);
    
    if (syncButton) {
        syncButton.disabled = true;
        syncButton.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 同步中';
    }
    
    fetch(`${API_BASE}/datasources/${sourceId}/sync`, {method: 'POST'})
        .then(res => res.json())
        .then(result => {
            if (syncButton) {
                syncButton.disabled = false;
                syncButton.innerHTML = '<i class="fas fa-sync"></i> 同步';
            }
            
            if (result.code === 200) {
                showNotification(`同步成功，共${result.data.table_count}张表，${result.data.field_count}个字段`, 'success');
                loadDataSources();
            } else {
                showNotification('同步失败: ' + result.message, 'error');
            }
        })
        .catch(error => {
            if (syncButton) {
                syncButton.disabled = false;
                syncButton.innerHTML = '<i class="fas fa-sync"></i> 同步';
            }
            showNotification('同步失败: ' + error.message, 'error');
        });
}

function viewDataSourceDetail(sourceId) {
    showLoading();
    fetch(`${API_BASE}/datasources/${sourceId}`)
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                const source = result.data;
                showModal(source.source_name + ' - 数据表列表', `
                    <div class="table-list">
                        ${source.tables && source.tables.length > 0 ? source.tables.map(table => `
                            <div class="table-item" onclick="showTableDetail('${table.table_id}')">
                                <div class="table-icon"><i class="fas fa-table"></i></div>
                                <div class="table-info">
                                    <div class="table-name">${table.table_name}</div>
                                    <div class="table-meta">${table.schema_name || ''} | ${table.row_count || 0} 行</div>
                                </div>
                                <div class="table-actions">
                                    <button class="btn btn-sm btn-primary" onclick="event.stopPropagation();createProbeTask('quality', '${sourceId}', '${table.table_id}')">
                                        <i class="fas fa-chart-bar"></i> 质量探查
                                    </button>
                                    <button class="btn btn-sm btn-warning" onclick="event.stopPropagation();createProbeTask('sensitive', '${sourceId}', '${table.table_id}')">
                                        <i class="fas fa-lock"></i> 敏感探查
                                    </button>
                                </div>
                            </div>
                        `).join('') : '<div class="empty-state"><p>暂无数据表，请先同步元数据</p></div>'}
                    </div>
                `);
            }
        });
}

function showTableDetail(tableId) {
    showLoading();
    fetch(`${API_BASE}/tables/${tableId}`)
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                const table = result.data;
                showModal(table.table_name + ' - 字段列表', `
                    <div class="field-table-container">
                        <table class="data-table">
                            <thead>
                                <tr>
                                    <th>序号</th>
                                    <th>字段名</th>
                                    <th>中文名</th>
                                    <th>数据类型</th>
                                    <th>主键</th>
                                    <th>可空</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${table.fields.map((f, i) => `
                                    <tr>
                                        <td>${i + 1}</td>
                                        <td>${f.field_name}</td>
                                        <td>${f.field_name_cn || '-'}</td>
                                        <td>${f.data_type || '-'}</td>
                                        <td>${f.is_primary_key ? '<i class="fas fa-key text-warning"></i>' : '-'}</td>
                                        <td>${f.is_nullable ? '是' : '否'}</td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                    <div class="form-actions" style="margin-top: 16px;">
                        <button class="btn btn-secondary" onclick="loadTableSampleData('${tableId}')">
                            <i class="fas fa-eye"></i> 查看样本数据
                        </button>
                    </div>
                    <div id="sampleDataContainer"></div>
                `);
            }
        });
}

function loadTableSampleData(tableId) {
    showLoading();
    fetch(`${API_BASE}/tables/${tableId}/sample?limit=20`)
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                const data = result.data;
                const container = document.getElementById('sampleDataContainer');
                container.innerHTML = `
                    <h4 style="margin: 16px 0 8px;">样本数据（前20条）</h4>
                    <div class="sample-table-container">
                        <table class="data-table">
                            <thead>
                                <tr>
                                    ${data.columns.map(c => `<th>${c}</th>`).join('')}
                                </tr>
                            </thead>
                            <tbody>
                                ${data.data.map(row => `
                                    <tr>
                                        ${data.columns.map(c => `<td>${row[c] !== null && row[c] !== undefined ? row[c] : '<span class="null-value">NULL</span>'}</td>`).join('')}
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                `;
            }
        });
}

function deleteDataSource(sourceId) {
    if (confirm('确定要删除此数据源吗？相关数据将被一并删除。')) {
        fetch(`${API_BASE}/datasources/${sourceId}`, {method: 'DELETE'})
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    showNotification('删除成功', 'success');
                    loadDataSources();
                } else {
                    showNotification('删除失败: ' + result.message, 'error');
                }
            });
    }
}

function loadMetadataPage(container, pageId) {
    if (!pageId) pageId = 'metadata';
    container.innerHTML = `
        <div class="page-header">
            <h2>元数据管理</h2>
        </div>
        <div class="filter-bar">
            <select id="metadataSourceSelect" onchange="loadMetadataTables(1)">
                <option value="">全部数据源</option>
            </select>
            <input type="text" id="metadataKeyword" placeholder="搜索表名..." onkeyup="if(event.key==='Enter')loadMetadataTables()">
            <button class="btn btn-secondary" onclick="loadMetadataTables()">
                <i class="fas fa-search"></i> 查询
            </button>
        </div>
        <div id="metadataList" class="data-list" data-current-page="1" data-per-page="20"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('metadataSourceSelect');
    loadMetadataTables();
}

// Override metadata list rendering to add unified pagination and responsive table behavior.
function loadMetadataTables(pageOverride) {
    const sourceId = document.getElementById('metadataSourceSelect')?.value || '';
    const keyword = (document.getElementById('metadataKeyword')?.value || '').trim().toLowerCase();
    const container = document.getElementById('metadataList');
    if (!container) return;

    const perPage = parseInt(container.dataset.perPage || '20', 10) || 20;
    const currentPage = (typeof pageOverride === 'number' && pageOverride > 0)
        ? pageOverride
        : 1;
    container.dataset.currentPage = String(currentPage);
    container.dataset.perPage = String(perPage);

    showLoading();

    const applyFilter = (tables) => {
        const list = Array.isArray(tables) ? tables : [];
        if (!keyword) return list;
        return list.filter(t => {
            const tableName = (t.table_name || '').toLowerCase();
            const tableNameCn = (t.table_name_cn || '').toLowerCase();
            return tableName.includes(keyword) || tableNameCn.includes(keyword);
        });
    };

    const render = (tables, withSourceColumn) => {
        hideLoading();
        const filtered = applyFilter(tables);
        window.metadataTableCache = filtered;
        window.metadataWithSourceColumn = withSourceColumn;
        renderMetadataTables(filtered, withSourceColumn);
    };

    if (!sourceId) {
        fetch(`${API_BASE}/datasources?page=1&per_page=200`)
            .then(res => res.json())
            .then(result => {
                if (result.code !== 200) {
                    hideLoading();
                    container.innerHTML = '<div class="empty-state"><p>暂无元数据</p></div>';
                    return;
                }
                const sources = Array.isArray(result.data?.items) ? result.data.items : [];
                const loadPromises = sources.map(source => fetch(`${API_BASE}/datasources/${source.source_id}/tables`)
                    .then(res => res.json())
                    .then(tableResult => {
                        if (tableResult.code !== 200) return [];
                        return (tableResult.data || []).map(table => ({
                            ...table,
                            source_name: source.source_name,
                            source_type: source.source_type
                        }));
                    })
                    .catch(() => []));

                Promise.all(loadPromises)
                    .then(allTablesData => render(allTablesData.flat(), true))
                    .catch(err => {
                        hideLoading();
                        container.innerHTML = `<div class="error-state"><p>加载失败: ${err.message}</p></div>`;
                    });
            })
            .catch(err => {
                hideLoading();
                container.innerHTML = `<div class="error-state"><p>加载失败: ${err.message}</p></div>`;
            });
        return;
    }

    fetch(`${API_BASE}/datasources/${sourceId}/tables`)
        .then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                hideLoading();
                container.innerHTML = '<div class="empty-state"><p>暂无元数据</p></div>';
                return;
            }
            render(result.data || [], false);
        })
        .catch(err => {
            hideLoading();
            container.innerHTML = `<div class="error-state"><p>加载失败: ${err.message}</p></div>`;
        });
}

function renderMetadataTables(allTables, withSourceColumn) {
    const container = document.getElementById('metadataList');
    if (!container) return;

    const perPage = parseInt(container.dataset.perPage || '20', 10) || 20;
    const requestedPage = parseInt(container.dataset.currentPage || '1', 10) || 1;
    const total = allTables.length;
    const pages = Math.ceil(total / perPage);
    const page = pages === 0 ? 1 : Math.min(requestedPage, pages);
    container.dataset.currentPage = String(page);

    if (total === 0) {
        container.innerHTML = '<div class="empty-state"><p>暂无元数据</p></div>';
        return;
    }

    const start = (page - 1) * perPage;
    const pageItems = allTables.slice(start, start + perPage);

    const headerHtml = withSourceColumn
        ? `<th>数据源</th><th>表名</th><th>表中文名</th><th>Schema</th><th>类型</th><th>行数</th><th>字段数</th><th>操作</th>`
        : `<th>表名</th><th>表中文名</th><th>Schema</th><th>类型</th><th>行数</th><th>字段数</th><th>操作</th>`;

    const rowsHtml = pageItems.map(t => withSourceColumn ? `
        <tr>
            <td>${t.source_name || '-'}</td>
            <td>${t.table_name || '-'}</td>
            <td>${t.table_name_cn || '-'}</td>
            <td>${t.schema_name || '-'}</td>
            <td>${t.table_type || 'TABLE'}</td>
            <td>${t.row_count || 0}</td>
            <td>${t.field_count || '-'}</td>
            <td>
                <button class="btn btn-sm btn-info" onclick="showTableDetail('${t.table_id}')">
                    <i class="fas fa-eye"></i> 查看字段
                </button>
            </td>
        </tr>
    ` : `
        <tr>
            <td>${t.table_name || '-'}</td>
            <td>${t.table_name_cn || '-'}</td>
            <td>${t.schema_name || '-'}</td>
            <td>${t.table_type || 'TABLE'}</td>
            <td>${t.row_count || 0}</td>
            <td>${t.field_count || '-'}</td>
            <td>
                <button class="btn btn-sm btn-info" onclick="showTableDetail('${t.table_id}')">
                    <i class="fas fa-eye"></i> 查看字段
                </button>
            </td>
        </tr>
    `).join('');

    container.innerHTML = `
        <div class="toolbar-row">
            <div class="toolbar-left"></div>
            <div class="toolbar-right">
                <span class="pagination-info">共 ${total} 条</span>
                <select class="per-page-select" onchange="changeMetadataPerPage(this.value)">
                    <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                    <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                    <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                </select>
            </div>
        </div>
        <div class="data-table-responsive">
            <table class="data-table">
                <thead>
                    <tr>${headerHtml}</tr>
                </thead>
                <tbody>${rowsHtml}</tbody>
            </table>
        </div>
        ${pages > 1 ? `
            <div class="pagination">
                <button class="btn btn-secondary" onclick="goToMetadataPage(1)" ${page === 1 ? 'disabled' : ''}>首页</button>
                <button class="btn btn-secondary" onclick="goToMetadataPage(${page - 1})" ${page === 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${page} / ${pages} 页</span>
                <button class="btn btn-secondary" onclick="goToMetadataPage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                <button class="btn btn-secondary" onclick="goToMetadataPage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
            </div>
        ` : ''}
    `;
}

function changeMetadataPerPage(value) {
    const container = document.getElementById('metadataList');
    if (!container) return;
    container.dataset.perPage = String(value);
    container.dataset.currentPage = '1';
    if (Array.isArray(window.metadataTableCache)) {
        renderMetadataTables(window.metadataTableCache, !!window.metadataWithSourceColumn);
    } else {
        loadMetadataTables(1);
    }
}

function goToMetadataPage(page) {
    const container = document.getElementById('metadataList');
    if (!container) return;
    container.dataset.currentPage = String(page);
    if (Array.isArray(window.metadataTableCache)) {
        renderMetadataTables(window.metadataTableCache, !!window.metadataWithSourceColumn);
    } else {
        loadMetadataTables(page);
    }
}

function loadProbeTasksPage(container, pageId) {
    if (!pageId) pageId = 'probe-tasks';
    container.innerHTML = `
        <div class="page-header">
            <h2>探查任务历史</h2>
        </div>
        <div class="filter-bar">
            <input id="taskIdFilter" type="text" placeholder="输入任务ID关键字" oninput="loadProbeTasks(1)">
            <select id="taskSourceFilter" onchange="loadProbeTasks(1)">
                <option value="">全部数据源</option>
            </select>
            <input id="taskTableFilter" type="text" placeholder="输入数据表名关键字" oninput="loadProbeTasks(1)">
            <select id="taskTypeFilter" onchange="loadProbeTasks(1)">
                <option value="">全部类型</option>
                <option value="quality">数据质量探查</option>
                <option value="sensitive">敏感数据探查</option>
                <option value="code_field">代码字段探查</option>
            </select>
                <option value="table_level">表级数据探查</option>
            <select id="taskStatusFilter" onchange="loadProbeTasks(1)">
                <option value="">全部状态</option>
                <option value="PENDING">等待中</option>
                <option value="RUNNING">执行中</option>
                <option value="SUCCESS">成功</option>
                <option value="FAILED">失败</option>
            </select>
            <button class="btn btn-secondary" onclick="loadProbeTasks(1)">
                <i class="fas fa-search"></i> 查询
            </button>
        </div>
        <div id="probeTasksList" class="data-list" data-current-page="1" data-per-page="50"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('taskSourceFilter');
    loadProbeTasks(1);
}

function loadProbeTasks(pageOverride) {
    const listContainer = document.getElementById('probeTasksList');
    const perPage = parseInt(listContainer?.dataset?.perPage || '50', 10) || 50;
    const currentPage = pageOverride || parseInt(listContainer?.dataset?.currentPage || '1', 10) || 1;
    const taskId = document.getElementById('taskIdFilter')?.value.trim() || '';
    const sourceId = document.getElementById('taskSourceFilter')?.value || '';
    const tableName = document.getElementById('taskTableFilter')?.value.trim() || '';
    const taskType = document.getElementById('taskTypeFilter')?.value || '';
    const taskStatus = document.getElementById('taskStatusFilter')?.value || '';

    if (listContainer) {
        listContainer.dataset.currentPage = String(currentPage);
    }

    let url = `${API_BASE}/probe/tasks?page=${currentPage}&per_page=${perPage}`;
    if (taskId) url += `&task_id=${encodeURIComponent(taskId)}`;
    if (sourceId) url += `&source_id=${encodeURIComponent(sourceId)}`;
    if (tableName) url += `&table_name=${encodeURIComponent(tableName)}`;
    if (taskType) url += `&task_type=${taskType}`;
    if (taskStatus) url += `&task_status=${taskStatus}`;

    fetch(url)
        .then(res => res.json())
        .then(result => {
            const container = document.getElementById('probeTasksList');
            if (!container) return;

            if (result.code === 200 && result.data.items.length > 0) {
                const page = Number(result.data.page || currentPage);
                const pages = Number(result.data.pages || 0);
                const total = Number(result.data.total || 0);
                container.innerHTML = `
                    <div class="toolbar-row">
                        <div class="toolbar-left"></div>
                        <div class="toolbar-right">
                            <span class="pagination-info">共 ${total} 条</span>
                            <select class="per-page-select" onchange="changeProbeTasksPerPage(this.value)">
                                <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                                <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                                <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                            </select>
                        </div>
                    </div>
                    <div class="data-table-responsive">
                        <table class="data-table">
                            <thead>
                                <tr>
                                    <th>任务ID</th>
                                    <th>任务类型</th>
                                    <th>数据源</th>
                                    <th>数据表</th>
                                    <th>开始时间</th>
                                    <th>结束时间</th>
                                    <th>状态</th>
                                    <th>操作</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${result.data.items.map(task => `
                                    <tr>
                                        <td>${task.task_id}</td>
                                        <td>${getTaskTypeName(task.task_type)}</td>
                                        <td>${task.source_name || '-'}</td>
                                        <td>${task.table_name || '-'}</td>
                                        <td>${task.start_time || '-'}</td>
                                        <td>${task.end_time || '-'}</td>
                                        <td><span class="status-badge ${task.status.toLowerCase()}">${getTaskStatusName(task.status)}</span></td>
                                        <td>
                                            <button class="btn btn-sm btn-info" onclick="viewTaskDetail('${task.task_id}')">
                                                <i class="fas fa-eye"></i> 详情
                                            </button>
                                            ${task.status === 'SUCCESS' || task.status === 'FAILED' ? `
                                                <button class="btn btn-sm btn-primary" onclick="retryTask('${task.task_id}')">
                                                    <i class="fas fa-redo"></i> 重新探查
                                                </button>
                                            ` : ''}
                                            <button class="btn btn-sm btn-danger" onclick="deleteTask('${task.task_id}')">
                                                <i class="fas fa-trash"></i> 删除
                                            </button>
                                        </td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                    ${pages > 1 ? `
                        <div class="pagination">
                            <button class="btn btn-secondary" onclick="goToProbeTasksPage(1)" ${page === 1 ? 'disabled' : ''}>首页</button>
                            <button class="btn btn-secondary" onclick="goToProbeTasksPage(${page - 1})" ${page === 1 ? 'disabled' : ''}>上一页</button>
                            <span class="page-info">第 ${page} / ${pages} 页</span>
                            <button class="btn btn-secondary" onclick="goToProbeTasksPage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                            <button class="btn btn-secondary" onclick="goToProbeTasksPage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
                        </div>
                    ` : ''}
                `;
            } else {
                container.innerHTML = '<div class="empty-state"><p>暂无探查任务</p></div>';
            }
        });
}

function changeProbeTasksPerPage(value) {
    const container = document.getElementById('probeTasksList');
    if (!container) return;
    container.dataset.perPage = String(value);
    container.dataset.currentPage = '1';
    loadProbeTasks(1);
}

function goToProbeTasksPage(page) {
    const container = document.getElementById('probeTasksList');
    if (!container) return;
    container.dataset.currentPage = String(page);
    loadProbeTasks(page);
}

function createProbeTask(taskType, sourceId, tableId) {
    showLoading();
    fetch(`${API_BASE}/probe/tasks`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            task_type: taskType,
            source_id: sourceId,
            table_id: tableId
        })
    })
    .then(res => res.json())
    .then(result => {
        hideLoading();
        if (result.code === 200) {
            showNotification('探查任务已创建，请到"探查任务历史"查看进度', 'success');
            closeModal();
        } else {
            showNotification('创建任务失败: ' + result.message, 'error');
        }
    });
}

function viewTaskDetail(taskId) {
    showLoading();
    fetch(`${API_BASE}/probe/tasks/${taskId}`)
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                const task = result.data;
                showModal('探查任务详情', `
                    <div class="detail-section">
                        <div class="detail-row">
                            <span class="label">任务ID：</span>
                            <span class="value">${task.task_id}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">任务类型：</span>
                            <span class="value">${getTaskTypeName(task.task_type)}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">状态：</span>
                            <span class="value"><span class="status-badge ${task.status.toLowerCase()}">${getTaskStatusName(task.status)}</span></span>
                        </div>
                        <div class="detail-row">
                            <span class="label">开始时间：</span>
                            <span class="value">${task.start_time || '-'}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">结束时间：</span>
                            <span class="value">${task.end_time || '-'}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">耗时：</span>
                            <span class="value">${task.duration ? task.duration + '秒' : '-'}</span>
                        </div>
                        ${task.error_message ? `
                            <div class="detail-row">
                                <span class="label">错误信息：</span>
                                <span class="value text-danger">${task.error_message}</span>
                            </div>
                        ` : ''}
                    </div>
                    ${task.results && task.results.length > 0 ? `
                        <h4 style="margin-top: 16px;">探查结果</h4>
                        <div class="data-table-responsive" style="max-height: 500px; overflow-y: auto;">
                            <table class="data-table">
                                <thead>
                                    <tr>
                                        <th>字段名</th>
                                        <th>中文名</th>
                                        <th>数据类型</th>
                                        ${task.task_type === 'sensitive' ? '<th>总得分</th><th>D1</th><th>D2</th><th>D3</th><th>D4</th>' : '<th>行数</th><th>空值行数</th><th>去重数</th><th>完整率</th><th>唯一率</th><th>最小字符长度</th><th>最大字符长度</th>'}
                                        ${task.task_type === 'sensitive' ? '<th>敏感类型</th><th>敏感等级</th><th>结果类型</th>' : ''}
                                    </tr>
                                </thead>
                                <tbody>
                                    ${task.results.map(r => {
                                        if (task.task_type === 'sensitive') {
                                            let dimensionScores = {};
                                            if (r.dimension_scores && typeof r.dimension_scores === 'object' && Object.keys(r.dimension_scores).length > 0) {
                                                dimensionScores = r.dimension_scores;
                                            } else if (r.detection_rule) {
                                                try {
                                                    dimensionScores = JSON.parse(r.detection_rule);
                                                } catch (e) {}
                                            }
                                            let d1Score = 0, d2Score = 0, d3Score = 0, d4Score = 0;
                                            if (dimensionScores.D1 !== undefined) {
                                                if (typeof dimensionScores.D1 === 'object') {
                                                    d1Score = dimensionScores.D1.matched ? (dimensionScores.D1.type === 'exact' ? 100 : dimensionScores.D1.type === 'contains_exact' ? 90 : 60) : 0;
                                                } else {
                                                    d1Score = dimensionScores.D1 || 0;
                                                }
                                            }
                                            if (dimensionScores.D2 !== undefined) {
                                                if (typeof dimensionScores.D2 === 'object') {
                                                    d2Score = dimensionScores.D2.matched ? (dimensionScores.D2.type === 'exact' ? 100 : dimensionScores.D2.type === 'contains_exact' ? 90 : 60) : 0;
                                                } else {
                                                    d2Score = dimensionScores.D2 || 0;
                                                }
                                            }
                                            if (dimensionScores.D3 !== undefined) {
                                                if (typeof dimensionScores.D3 === 'object') {
                                                    const rate = dimensionScores.D3.match_rate || 0;
                                                    d3Score = rate >= 95 ? 100 : rate >= 80 ? 80 : rate >= 50 ? 50 : rate >= 30 ? 30 : 0;
                                                } else {
                                                    d3Score = dimensionScores.D3 || 0;
                                                }
                                            }
                                            if (dimensionScores.D4 !== undefined) {
                                                if (typeof dimensionScores.D4 === 'object') {
                                                    d4Score = dimensionScores.D4.type_match ? (dimensionScores.D4.length_match ? 100 : dimensionScores.D4.length ? 60 : 0) : 0;
                                                } else {
                                                    d4Score = dimensionScores.D4 || 0;
                                                }
                                            }
                                            return `
                                            <tr>
                                                <td>${r.field_name}</td>
                                                <td>${r.field_name_cn || '-'}</td>
                                                <td>${r.data_type || '-'}</td>
                                                <td><strong style="color: ${r.total_score >= 80 ? '#52c41a' : r.total_score >= 60 ? '#faad14' : '#ff4d4f'};">${r.total_score || 0}</strong></td>
                                                <td>${d1Score}</td>
                                                <td>${d2Score}</td>
                                                <td>${d3Score}</td>
                                                <td>${d4Score}</td>
                                                <td>${r.sensitive_type || '-'}</td>
                                                <td><span class="level-badge ${r.sensitive_level ? r.sensitive_level.toLowerCase() : ''}">${formatLevelName(r.level_name) || formatLevelName(getSensitiveLevelName(r.sensitive_level))}</span></td>
                                                <td><span class="match-degree-badge ${getMatchDegreeBadgeClass(r.result_type)}">${getResultTypeName(r.result_type)}</span></td>
                                            </tr>
                                        `;
                                        } else {
                                            return `
                                            <tr>
                                                <td>${r.field_name}</td>
                                                <td>${r.field_name_cn || '-'}</td>
                                                <td>${r.data_type || '-'}</td>
                                                <td>${formatScientificNumber(r.total_count)}</td>
                                                <td>${formatScientificNumber(r.null_count)}</td>
                                                <td>${formatScientificNumber(r.unique_count)}</td>
                                                <td>
                                                    <div class="data-bar-container">
                                                        <div class="data-bar-fill" style="width: ${r.completeness_rate}%;"></div>
                                                        <span class="data-bar-value">${r.completeness_rate}%</span>
                                                    </div>
                                                </td>
                                                <td><span class="${r.uniqueness_rate >= 90 ? 'text-success' : r.uniqueness_rate >= 70 ? 'text-warning' : 'text-danger'}">${r.uniqueness_rate}%</span></td>
                                                <td>${r.min_length || 0}</td>
                                                <td>${r.max_length || 0}</td>
                                            </tr>
                                        `;
                                        }
                                    }).join('')}
                                </tbody>
                            </table>
                        </div>
                    ` : ''}
                `);
            }
        });
}

function retryTask(taskId) {
    showLoading();
    fetch(`${API_BASE}/probe/tasks/${taskId}/retry`, {method: 'POST'})
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                showNotification('任务已重新执行', 'success');
                loadProbeTasks();
            } else {
                showNotification('重新执行失败: ' + result.message, 'error');
            }
        });
}

function deleteTask(taskId) {
    if (confirm('确定要删除此任务吗？\n\n删除任务将同时删除该任务产生的所有探查结果数据，此操作不可恢复！')) {
        fetch(`${API_BASE}/probe/tasks/${taskId}`, {method: 'DELETE'})
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    showNotification(result.message || '删除成功', 'success');
                    loadProbeTasks();
                } else {
                    showNotification('删除失败: ' + result.message, 'error');
                }
            });
    }
}

function loadQualityProbePage(container, pageId) {
    if (!pageId) pageId = 'quality-data';
    container.innerHTML = `
        <div class="page-header">
            <h2>数据质量探查</h2>
        </div>
        <div class="filter-bar">
            <select id="qualitySourceSelect" onchange="loadQualityTables()">
                <option value="">选择数据源</option>
            </select>
            <select id="qualityTableSelect">
                <option value="">全部数据表</option>
            </select>
            <button class="btn btn-primary" onclick="createQualityProbeTask()">
                <i class="fas fa-play"></i> 创建探查任务
            </button>
        </div>
        <div id="qualityStats" class="stats-grid" style="margin-bottom: 24px;"></div>
        <div id="qualityResults" class="data-list"></div>
    `;

    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('qualitySourceSelect');
}

function loadSensitiveDataPage(container, pageId) {
    if (!pageId) pageId = 'sensitive-data';
    const scoreFormula = `总分 = D1×0.1 + D2×0.2 + D3×0.6 + D4×0.1

• D1(中文名称匹配): exact=100分, contains_exact=90分, fuzzy=60分
• D2(英文名称匹配): exact=100分, contains_exact=90分, fuzzy=60分
• D3(数据值匹配): match_rate≥95%=100分, ≥80%=80分, ≥50%=50分, ≥30%=30分
• D4(类型长度): 类型+长度匹配=100分, 类型匹配=60分

匹配符合度: [90,100]=极高, [80,90)=高, [60,80)=中, [20,60)=低, [0,20)=极低`;

    container.innerHTML = `
        <div class="page-header">
            <h2>敏感数据探查</h2>
        </div>
        <div class="filter-bar">
            <select id="sensitiveSourceSelect" onchange="loadSensitiveTables()">
                <option value="">选择数据源</option>
            </select>
            <select id="sensitiveTableSelect">
                <option value="">全部数据表</option>
            </select>
            <button class="btn btn-primary" onclick="createSensitiveProbeTask()">
                <i class="fas fa-play"></i> 创建探查任务
            </button>
        </div>
        <div id="sensitiveStats" class="stats-grid" style="margin-bottom: 24px;"></div>
        <div id="sensitiveResults" class="data-list" data-current-page="1" data-per-page="50" data-sort-field="total_score" data-sort-order="desc"></div>
    `;

    window.sensitiveScoreFormula = scoreFormula;
    window.sensitiveTypeMap = {};
    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('sensitiveSourceSelect');
    loadSensitiveStats();
    loadSensitiveDetections();
    loadSensitiveTypes();
}

function loadSensitiveTables() {
    const sourceId = document.getElementById('sensitiveSourceSelect').value;
    const tableSelect = document.getElementById('sensitiveTableSelect');
    tableSelect.innerHTML = '<option value="">全部数据表</option>';
    
    if (sourceId) {
        fetch(`${API_BASE}/datasources/${sourceId}/tables`)
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    result.data.forEach(table => {
                        const option = document.createElement('option');
                        option.value = table.table_id;
                        option.textContent = table.table_name;
                        tableSelect.appendChild(option);
                    });
                }
            });
    }
}

function createSensitiveProbeTask() {
    const sourceId = document.getElementById('sensitiveSourceSelect').value;
    const tableId = document.getElementById('sensitiveTableSelect').value;
    
    if (!sourceId) {
        showNotification('请选择数据源', 'warning');
        return;
    }
    
    createProbeTask('sensitive', sourceId, tableId || null);
}

function loadSensitiveStats() {
    fetch(`${API_BASE}/sensitive/stats`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const stats = result.data;
                const container = document.getElementById('sensitiveStats');
                if (!container) return;

                container.innerHTML = `
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value">${stats.total}</div>
                            <div class="stat-label">敏感字段总数</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #52c41a;">${stats.extreme_high || 0}</div>
                            <div class="stat-label">极高敏感</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #7ED321;">${stats.high || 0}</div>
                            <div class="stat-label">高敏感</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #faad14;">${stats.medium || 0}</div>
                            <div class="stat-label">中敏感</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #ff4d4f;">${stats.low || 0}</div>
                            <div class="stat-label">低敏感</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #999999;">${stats.extreme_low || 0}</div>
                            <div class="stat-label">极低敏感</div>
                        </div>
                    </div>
                `;
            }
        });
}

function loadSensitiveTypes() {
    fetch(`${API_BASE}/sensitive/types`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const typeMap = {};
                result.data.forEach(t => {
                    typeMap[t.type_code] = t.type_name;
                });
                window.sensitiveTypeMap = typeMap;
                
                const typeSelect = document.getElementById('sensitiveTypeSearch');
                if (typeSelect) {
                    const currentValue = localStorage.getItem('sensitiveTypeSearch') || '';
                    typeSelect.innerHTML = '<option value="">敏感类型</option>';
                    result.data.forEach(t => {
                        const selected = currentValue === t.type_code ? 'selected' : '';
                        typeSelect.innerHTML += `<option value="${t.type_code}" ${selected}>${t.type_name}</option>`;
                    });
                }
            }
        })
        .catch(err => {
            console.error('Load sensitive types error:', err);
        });
}

function loadSensitiveDetections() {
    const container = document.getElementById('sensitiveResults');
    if (!container) return;
    
    const currentPage = parseInt(container.dataset.currentPage) || 1;
    const perPage = parseInt(container.dataset.perPage) || 50;
    const sortField = container.dataset.sortField || 'total_score';
    const sortOrder = container.dataset.sortOrder || 'desc';
    
    showLoading();
    
    fetch(`${API_BASE}/sensitive/detections?page=1&per_page=10000`)
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                if (result.data.items.length === 0) {
                    container.innerHTML = '<div class="empty-state"><p>暂无敏感数据探查结果</p></div>';
                    return;
                }
                
                const deduplicatedItems = deduplicateSensitiveData(result.data.items);
                window.sensitiveDataCache = deduplicatedItems;
                
                sortAndRenderSensitiveData(deduplicatedItems);
                loadSensitiveTypes();
            }
        })
        .catch(err => {
            hideLoading();
            console.error('Load sensitive detections error:', err);
        });
}

function deduplicateSensitiveData(items) {
    const keyMap = new Map();
    
    items.forEach(item => {
        const key = `${item.field_name || ''}|${item.table_name || ''}|${item.sensitive_type || ''}`;
        const existingItem = keyMap.get(key);
        
        if (!existingItem) {
            keyMap.set(key, item);
        } else {
            const existingTime = existingItem.detection_time ? new Date(existingItem.detection_time) : new Date(0);
            const currentTime = item.detection_time ? new Date(item.detection_time) : new Date(0);
            
            if (currentTime > existingTime) {
                keyMap.set(key, item);
            }
        }
    });
    
    return Array.from(keyMap.values());
}

function getSortIcon(field, sortField, sortOrder) {
    if (sortField !== field) {
        return '<span class="sort-icon"></span>';
    }
    return `<span class="sort-icon active ${sortOrder}"></span>`;
}

function sortSensitive(field, isDimension = false) {
    const container = document.getElementById('sensitiveResults');
    if (!container) return;
    
    const currentSort = container.dataset.sortField;
    const currentOrder = container.dataset.sortOrder;
    
    let newField = field;
    let newOrder = 'asc';
    
    if (currentSort === field) {
        newOrder = currentOrder === 'asc' ? 'desc' : 'asc';
    } else {
        newOrder = 'desc';
    }
    
    container.dataset.sortField = newField;
    container.dataset.sortOrder = newOrder;
    container.dataset.currentPage = '1';
    
    const currentData = window.sensitiveDataCache;
    if (currentData) {
        sortAndRenderSensitiveData(currentData);
    } else {
        loadSensitiveDetections();
    }
}


function getSensitiveDimensionScores(item) {
    let dimensionScores = {};
    if (item.dimension_scores && typeof item.dimension_scores === 'object' && Object.keys(item.dimension_scores).length > 0) {
        dimensionScores = item.dimension_scores;
    } else if (item.detection_rule) {
        try {
            dimensionScores = JSON.parse(item.detection_rule);
        } catch (e) {
            dimensionScores = {};
        }
    }

    const calcScore = (dimKey) => {
        const val = dimensionScores[dimKey];
        if (val === undefined || val === null) return 0;
        if (typeof val !== 'object') return Number(val || 0);
        if (dimKey === 'D3') {
            const rate = Number(val.match_rate || 0);
            return rate >= 95 ? 100 : rate >= 80 ? 80 : rate >= 50 ? 50 : rate >= 30 ? 30 : 0;
        }
        if (dimKey === 'D1' || dimKey === 'D2') {
            return val.matched ? (val.type === 'exact' ? 100 : val.type === 'contains_exact' ? 90 : 60) : 0;
        }
        if (dimKey === 'D4') {
            return val.type_match ? (val.length_match ? 100 : val.length ? 60 : 0) : 0;
        }
        return 0;
    };

    return {
        d1: calcScore('D1'),
        d2: calcScore('D2'),
        d3: calcScore('D3'),
        d4: calcScore('D4')
    };
}

// Override: unify sensitive list rendering into a single pagination/sort/filter path.
function sortAndRenderSensitiveData(items, pageOverride) {
    const container = document.getElementById('sensitiveResults');
    if (!container) return;

    const sortField = container.dataset.sortField || 'total_score';
    const sortOrder = container.dataset.sortOrder || 'desc';
    const perPage = parseInt(container.dataset.perPage || '50', 10) || 50;
    const pageFromState = parseInt(container.dataset.currentPage || '1', 10) || 1;

    const fieldNameSearch = (document.getElementById('sensitiveFieldNameSearch')?.value ?? localStorage.getItem('sensitiveFieldNameSearch') ?? '').trim();
    const tableNameSearch = (document.getElementById('sensitiveTableNameSearch')?.value ?? localStorage.getItem('sensitiveTableNameSearch') ?? '').trim();
    const typeSearch = (document.getElementById('sensitiveTypeSearch')?.value ?? localStorage.getItem('sensitiveTypeSearch') ?? '').trim();
    const levelSearch = (document.getElementById('sensitiveLevelSearch')?.value ?? localStorage.getItem('sensitiveLevelSearch') ?? '').trim();
    const matchDegreeSearch = (document.getElementById('sensitiveMatchDegreeSearch')?.value ?? localStorage.getItem('sensitiveMatchDegreeSearch') ?? '').trim();

    localStorage.setItem('sensitiveFieldNameSearch', fieldNameSearch);
    localStorage.setItem('sensitiveTableNameSearch', tableNameSearch);
    localStorage.setItem('sensitiveTypeSearch', typeSearch);
    localStorage.setItem('sensitiveLevelSearch', levelSearch);
    localStorage.setItem('sensitiveMatchDegreeSearch', matchDegreeSearch);

    let filteredItems = Array.isArray(items) ? [...items] : [];
    if (fieldNameSearch) {
        const kw = fieldNameSearch.toLowerCase();
        filteredItems = filteredItems.filter(item =>
            (item.field_name && item.field_name.toLowerCase().includes(kw)) ||
            (item.field_name_cn && item.field_name_cn.toLowerCase().includes(kw))
        );
    }
    if (tableNameSearch) {
        const kw = tableNameSearch.toLowerCase();
        filteredItems = filteredItems.filter(item => (item.table_name && item.table_name.toLowerCase().includes(kw)));
    }
    if (typeSearch) {
        const typeMap = window.sensitiveTypeMap || {};
        const reverseMap = {};
        Object.keys(typeMap).forEach(code => {
            reverseMap[typeMap[code]] = code;
        });
        filteredItems = filteredItems.filter(item => {
            const itemType = item.sensitive_type || '';
            return itemType === typeSearch || reverseMap[itemType] === typeSearch || (typeMap[typeSearch] && typeMap[typeSearch] === itemType);
        });
    }
    if (levelSearch) {
        filteredItems = filteredItems.filter(item => item.sensitive_level === levelSearch);
    }
    if (matchDegreeSearch) {
        filteredItems = filteredItems.filter(item => item.result_type === matchDegreeSearch);
    }

    filteredItems.sort((a, b) => {
        let valA;
        let valB;
        if (['d1', 'd2', 'd3', 'd4'].includes(sortField)) {
            const scoresA = getSensitiveDimensionScores(a);
            const scoresB = getSensitiveDimensionScores(b);
            valA = scoresA[sortField] || 0;
            valB = scoresB[sortField] || 0;
        } else {
            valA = a[sortField];
            valB = b[sortField];
        }

        if (typeof valA === 'string' || typeof valB === 'string') {
            const strA = String(valA || '').toLowerCase();
            const strB = String(valB || '').toLowerCase();
            return sortOrder === 'asc' ? strA.localeCompare(strB) : strB.localeCompare(strA);
        }

        const numA = Number(valA || 0);
        const numB = Number(valB || 0);
        return sortOrder === 'asc' ? numA - numB : numB - numA;
    });

    const totalItems = filteredItems.length;
    const totalPages = Math.max(1, Math.ceil(totalItems / perPage));
    const currentPage = Math.min(Math.max(pageOverride || pageFromState, 1), totalPages);
    container.dataset.currentPage = String(currentPage);
    container.dataset.perPage = String(perPage);
    window.sensitiveFilteredData = filteredItems;

    const start = (currentPage - 1) * perPage;
    const pageItems = filteredItems.slice(start, start + perPage);
    const tableRows = pageItems.length === 0 ? `
        <tr>
            <td colspan="13">
                <div class="empty-state" style="padding: 12px 0;">
                    <p>暂无敏感数据探查结果</p>
                </div>
            </td>
        </tr>
    ` : pageItems.map(d => {
        const scores = getSensitiveDimensionScores(d);
        return `
            <tr>
                <td>${d.field_name || '-'}</td>
                <td>${d.field_name_cn || '-'}</td>
                <td>${d.table_name || '-'}</td>
                <td>${getSensitiveTypeName(d.sensitive_type)}</td>
                <td><span class="level-badge ${d.sensitive_level ? d.sensitive_level.toLowerCase() : ''}">${formatLevelName(d.level_name) || formatLevelName(getSensitiveLevelName(d.sensitive_level))}</span></td>
                <td><span class="match-degree-badge ${getMatchDegreeBadgeClass(d.result_type)}">${getResultTypeName(d.result_type)}</span></td>
                <td><strong style="color: ${d.total_score >= 90 ? '#52c41a' : d.total_score >= 80 ? '#7ED321' : d.total_score >= 60 ? '#faad14' : d.total_score >= 20 ? '#ff4d4f' : '#999999'};">${d.total_score || 0}</strong></td>
                <td>${scores.d1}</td>
                <td>${scores.d2}</td>
                <td>${scores.d3}</td>
                <td>${scores.d4}</td>
                <td>${d.detection_time || '-'}</td>
                <td><a href="javascript:void(0)" onclick="showSampleData('${d.detection_id}', '${d.field_name}')" style="color: #1890ff;">查看示例数据</a></td>
            </tr>
        `;
    }).join('');

    container.innerHTML = `
        <div class="toolbar-row">
            <div class="toolbar-left" style="flex-wrap: wrap; gap: 8px;">
                <input type="text" id="sensitiveFieldNameSearch" class="search-input" placeholder="字段名" value="${fieldNameSearch}" style="width: 120px;">
                <input type="text" id="sensitiveTableNameSearch" class="search-input" placeholder="表名" value="${tableNameSearch}" style="width: 120px;">
                <select id="sensitiveTypeSearch" class="search-select" style="width: 120px;">
                    <option value="">敏感类型</option>
                </select>
                <select id="sensitiveLevelSearch" class="search-select" style="width: 120px;">
                    <option value="">敏感等级</option>
                    <option value="HIGH" ${levelSearch === 'HIGH' ? 'selected' : ''}>核心敏感</option>
                    <option value="MEDIUM" ${levelSearch === 'MEDIUM' ? 'selected' : ''}>重要敏感</option>
                    <option value="LOW" ${levelSearch === 'LOW' ? 'selected' : ''}>一般敏感</option>
                </select>
                <select id="sensitiveMatchDegreeSearch" class="search-select" style="width: 120px;">
                    <option value="">匹配符合度</option>
                    <option value="EXTREME_HIGH" ${matchDegreeSearch === 'EXTREME_HIGH' ? 'selected' : ''}>极高</option>
                    <option value="HIGH" ${matchDegreeSearch === 'HIGH' ? 'selected' : ''}>高</option>
                    <option value="MEDIUM" ${matchDegreeSearch === 'MEDIUM' ? 'selected' : ''}>中</option>
                    <option value="LOW" ${matchDegreeSearch === 'LOW' ? 'selected' : ''}>低</option>
                    <option value="EXTREME_LOW" ${matchDegreeSearch === 'EXTREME_LOW' ? 'selected' : ''}>极低</option>
                </select>
                <button class="btn btn-secondary" onclick="searchSensitiveData()">
                    <i class="fas fa-search"></i> 搜索
                </button>
                <button class="btn btn-secondary" onclick="resetSensitiveSearch()">
                    <i class="fas fa-redo"></i> 重置
                </button>
            </div>
            <div class="toolbar-right">
                <span class="pagination-info">共 ${totalItems} 条</span>
                <select id="perPageSelect" class="per-page-select" onchange="changeSensitivePerPage(this.value)">
                    <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                    <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                    <option value="500" ${perPage === 500 ? 'selected' : ''}>500条/页</option>
                    <option value="1000" ${perPage === 1000 ? 'selected' : ''}>1000条/页</option>
                </select>
            </div>
        </div>
        <div class="data-table-responsive">
            <table class="data-table sensitive-table-layout" id="sensitiveTable">
                <thead>
                    <tr>
                        <th class="sortable" onclick="sortSensitive('field_name')">字段名${getSortIcon('field_name', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('field_name_cn')">中文名${getSortIcon('field_name_cn', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('table_name')">表名${getSortIcon('table_name', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('sensitive_type')">敏感类型${getSortIcon('sensitive_type', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('sensitive_level')">敏感等级${getSortIcon('sensitive_level', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('result_type')">匹配符合度${getSortIcon('result_type', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('total_score')">总得分${getSortIcon('total_score', sortField, sortOrder)}<span class="tooltip-info" data-tooltip="${window.sensitiveScoreFormula || ''}">?</span></th>
                        <th class="sortable" onclick="sortSensitive('d1', true)">D1(中文,0.1) ${getSortIcon('d1', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('d2', true)">D2(英文,0.2) ${getSortIcon('d2', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('d3', true)">D3(数据值,0.6) ${getSortIcon('d3', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('d4', true)">D4(类型长度,0.1) ${getSortIcon('d4', sortField, sortOrder)}</th>
                        <th class="sortable" onclick="sortSensitive('detection_time')">检测时间${getSortIcon('detection_time', sortField, sortOrder)}</th>
                        <th style="width: 60px;">示例数据</th>
                    </tr>
                </thead>
                <tbody>
                    ${tableRows}
                </tbody>
            </table>
        </div>
        <div class="table-footer">
            <span class="pagination-info">第 ${currentPage} / ${totalPages} 页</span>
            <div class="pagination">
                <button onclick="goToSensitivePage(1)" ${currentPage === 1 ? 'disabled' : ''}>首页</button>
                <button onclick="goToSensitivePage(${currentPage - 1})" ${currentPage === 1 ? 'disabled' : ''}>上一页</button>
                ${generatePageButtons(currentPage, totalPages)}
                <button onclick="goToSensitivePage(${currentPage + 1})" ${currentPage === totalPages ? 'disabled' : ''}>下一页</button>
                <button onclick="goToSensitivePage(${totalPages})" ${currentPage === totalPages ? 'disabled' : ''}>末页</button>
            </div>
        </div>
    `;

    loadSensitiveTypes();
}

function changeSensitivePerPage(value) {
    const container = document.getElementById('sensitiveResults');
    if (!container) return;
    container.dataset.perPage = String(value);
    container.dataset.currentPage = '1';
    const currentData = window.sensitiveDataCache || [];
    sortAndRenderSensitiveData(currentData, 1);
}

function goToSensitivePage(page) {
    const container = document.getElementById('sensitiveResults');
    if (!container) return;
    container.dataset.currentPage = String(page);
    const data = window.sensitiveDataCache || [];
    sortAndRenderSensitiveData(data, page);
}

function renderSensitivePaginatedData(items, page) {
    sortAndRenderSensitiveData(items, page);
}

function generatePageButtons(currentPage, totalPages, pageChangeFunc) {
    const funcName = pageChangeFunc || 'goToSensitivePage';
    if (totalPages <= 7) {
        return Array.from({length: totalPages}, (_, i) =>
            `<button onclick="${funcName}(${i + 1})" class="${currentPage === i + 1 ? 'active' : ''}">${i + 1}</button>`
        ).join('');
    }

    let pages = [];
    if (currentPage <= 3) {
        pages = [1, 2, 3, 4, 5, '...', totalPages];
    } else if (currentPage >= totalPages - 2) {
        pages = [1, '...', totalPages - 4, totalPages - 3, totalPages - 2, totalPages - 1, totalPages];
    } else {
        pages = [1, '...', currentPage - 1, currentPage, currentPage + 1, '...', totalPages];
    }

    return pages.map(p => p === '...' ?
        `<button disabled>...</button>` :
        `<button onclick="${funcName}(${p})" class="${currentPage === p ? 'active' : ''}">${p}</button>`
    ).join('');
}

function getResultTypeName(resultType) {
    if (!resultType) return '-';
    
    const typeMap = {
        'confirmed': '极高',
        'suspected': '高',
        'non_sensitive': '极低',
        'EXTREME_HIGH': '极高',
        'HIGH': '高',
        'MEDIUM': '中',
        'LOW': '低',
        'EXTREME_LOW': '极低'
    };
    return typeMap[resultType] || resultType;
}

function getMatchDegreeBadgeClass(resultType) {
    if (!resultType) return '';
    if (resultType === 'EXTREME_HIGH' || resultType === 'confirmed') return 'extreme-high';
    if (resultType === 'HIGH' || resultType === 'suspected') return 'high';
    if (resultType === 'MEDIUM') return 'medium';
    if (resultType === 'LOW') return 'low';
    if (resultType === 'EXTREME_LOW' || resultType === 'non_sensitive') return 'extreme-low';
    return '';
}

function formatLevelName(levelName) {
    if (!levelName) return '-';
    return levelName.replace(/敏感/g, '');
}

function formatScientificNumber(num) {
    if (num === null || num === undefined || num === 0) {
        return '0';
    }
    
    const numStr = num.toString();
    const isNegative = num < 0;
    const isInteger = Number.isInteger(num);
    
    if (isInteger) {
        return numStr.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    }
    
    const parts = numStr.split('.');
    if (parts.length > 1) {
        const integerPart = parts[0];
        const decimalPart = parts[1];
        const formattedInteger = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
        
        if (decimalPart) {
            return formattedInteger + '.' + decimalPart;
        } else {
            return formattedInteger;
        }
    }
    
    return numStr;
}

function loadGovernanceRulesPage(container, pageId) {
    if (!pageId) pageId = 'governance-rules';
    container.innerHTML = `
        <div class="page-header">
            <h2>治理规则配置</h2>
            <button class="btn btn-primary" onclick="showAddRuleModal()">
                <i class="fas fa-plus"></i> 添加规则
            </button>
        </div>
        <div class="section-header">
            <h3>已保存的规则</h3>
        </div>
        <div id="rulesList" class="data-list"></div>
        <div class="section-header" style="margin-top: 32px;">
            <h3>默认规则</h3>
        </div>
        <div id="defaultRulesList" class="data-list"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadGovernanceRules();
    loadDefaultRules();
}

const DEFAULT_RULES = [
    {
        rule_id: 'DEFAULT-001',
        rule_name: '身份证号识别',
        rule_type: 'SENSITIVE',
        detection_pattern: '^[1-9]\\d{5}(18|19|20)\\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\\d|3[01])\\d{3}[\\dXx]$',
        description: '识别18位和15位身份证号码',
        is_default: true
    },
    {
        rule_id: 'DEFAULT-002',
        rule_name: '手机号识别',
        rule_type: 'SENSITIVE',
        detection_pattern: '^1[3-9]\\d{9}$',
        description: '识别中国大陆手机号码',
        is_default: true
    },
    {
        rule_id: 'DEFAULT-003',
        rule_name: '邮箱识别',
        rule_type: 'SENSITIVE',
        detection_pattern: '^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$',
        description: '识别电子邮箱地址',
        is_default: true
    },
    {
        rule_id: 'DEFAULT-004',
        rule_name: '银行卡号识别',
        rule_type: 'SENSITIVE',
        detection_pattern: '^[1-9]\\d{15,18}$',
        description: '识别16-19位银行卡号',
        is_default: true
    },
    {
        rule_id: 'DEFAULT-005',
        rule_name: '非空校验',
        rule_type: 'VALIDATE',
        detection_pattern: 'NOT_NULL',
        description: '检查字段是否为空值',
        is_default: true
    },
    {
        rule_id: 'DEFAULT-006',
        rule_name: '唯一性校验',
        rule_type: 'VALIDATE',
        detection_pattern: 'UNIQUE',
        description: '检查字段值是否唯一',
        is_default: true
    }
];

function loadDefaultRules() {
    const container = document.getElementById('defaultRulesList');
    if (!container) return;
    
    container.innerHTML = '<div class="loading">加载中...</div>';
    
    fetch(`${API_BASE}/governance/default-rules`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const rules = result.data || [];
                if (rules.length === 0) {
                    container.innerHTML = '<div class="empty-state">暂无默认规则</div>';
                    return;
                }
                
                container.innerHTML = rules.map(rule => `
                    <div class="data-card" style="border-left: 3px solid ${rule.rule_level === 'HIGH' ? '#ff4d4f' : rule.rule_level === 'MEDIUM' ? '#faad14' : '#52c41a'};">
                        <div class="card-header">
                            <div class="card-title">
                                <i class="fas fa-shield-alt" style="color: #1890ff; margin-right: 8px;"></i>
                                ${rule.rule_name}
                                <span class="level-badge ${rule.rule_level ? rule.rule_level.toLowerCase() : ''}" style="margin-left: 8px;">${rule.level_name || '一般敏感'}</span>
                            </div>
                            <div class="card-actions">
                                <button class="btn btn-sm btn-primary" onclick="editDefaultRule('${rule.rule_code}')">
                                    <i class="fas fa-edit"></i> 编辑
                                </button>
                                <button class="btn btn-sm btn-danger" onclick="deleteDefaultRule('${rule.rule_code}')">
                                    <i class="fas fa-trash"></i> 删除
                                </button>
                            </div>
                        </div>
                        <div class="card-body">
                            <div class="info-row">
                                <span class="label">规则代码：</span>
                                <span class="value"><code>${rule.rule_code}</code></span>
                            </div>
                            <div class="info-row">
                                <span class="label">检测模式：</span>
                                <span class="value"><code style="word-break: break-all;">${rule.detection_pattern || '-'}</code></span>
                            </div>
                            <div class="info-row">
                                <span class="label">适用数据类型：</span>
                                <span class="value">${rule.data_types ? rule.data_types.join(', ') : '-'}</span>
                            </div>
                            <div class="info-row">
                                <span class="label">长度范围：</span>
                                <span class="value">${rule.length_range ? rule.length_range.join(' - ') : '-'}</span>
                            </div>
                            <div class="info-row">
                                <span class="label">描述：</span>
                                <span class="value">${rule.description || '-'}</span>
                            </div>
                        </div>
                    </div>
                `).join('');
            } else {
                container.innerHTML = '<div class="error-state">加载失败</div>';
            }
        })
        .catch(err => {
            console.error('Load default rules error:', err);
            container.innerHTML = '<div class="error-state">加载失败</div>';
        });
}

function useDefaultRule(ruleId) {
    const rule = DEFAULT_RULES.find(r => r.rule_id === ruleId);
    if (rule) {
        showAddRuleModal();
        setTimeout(() => {
            document.getElementById('ruleName').value = rule.rule_name + ' (副本)';
            document.getElementById('ruleType').value = rule.rule_type;
            document.getElementById('rulePattern').value = rule.detection_pattern;
            document.getElementById('ruleDescription').value = rule.description;
        }, 100);
    }
}

function loadGovernanceRules() {
    fetch(`${API_BASE}/governance/rules?page=1&per_page=50`)
        .then(res => res.json())
        .then(result => {
            const container = document.getElementById('rulesList');
            if (!container) return;
            
            if (result.code === 200 && result.data.items.length > 0) {
                container.innerHTML = result.data.items.map(rule => `
                    <div class="data-card">
                        <div class="card-header">
                            <div class="card-title">${rule.rule_name}</div>
                            <span class="status-badge ${rule.status === 'ACTIVE' ? 'active' : ''}">${rule.status === 'ACTIVE' ? '启用' : '禁用'}</span>
                        </div>
                        <div class="card-body">
                            <div class="info-row">
                                <span class="label">规则类型：</span>
                                <span class="value">${getRuleTypeName(rule.rule_type)}</span>
                            </div>
                            <div class="info-row">
                                <span class="label">创建时间：</span>
                                <span class="value">${rule.create_time}</span>
                            </div>
                            ${rule.description ? `
                                <div class="info-row">
                                    <span class="label">描述：</span>
                                    <span class="value">${rule.description}</span>
                                </div>
                            ` : ''}
                        </div>
                        <div class="card-actions">
                            <button class="btn btn-sm btn-primary" onclick="editGovernanceRule('${rule.rule_id}')">
                                <i class="fas fa-edit"></i> 编辑
                            </button>
                            <button class="btn btn-sm btn-info" onclick="viewRuleDetail('${rule.rule_id}')">
                                <i class="fas fa-eye"></i> 详情
                            </button>
                            <button class="btn btn-sm btn-danger" onclick="deleteRule('${rule.rule_id}')">
                                <i class="fas fa-trash"></i> 删除
                            </button>
                        </div>
                    </div>
                `).join('');
            } else {
                container.innerHTML = '<div class="empty-state"><p>暂无治理规则</p></div>';
            }
        });
}

function showAddRuleModal() {
    showModal('添加治理规则', `
        <form id="ruleForm">
            <div class="form-group">
                <label>规则名称 *</label>
                <input type="text" id="ruleName" required placeholder="请输入规则名称">
            </div>
            <div class="form-group">
                <label>规则类型 *</label>
                <select id="ruleType" required>
                    <option value="">请选择</option>
                    <option value="SENSITIVE">敏感数据识别</option>
                    <option value="CLEAN">数据清洗</option>
                    <option value="VALIDATE">数据校验</option>
                    <option value="DESENSITIZE">数据脱敏</option>
                </select>
            </div>
            <div class="form-group">
                <label>检测模式（正则表达式）</label>
                <input type="text" id="rulePattern" placeholder="正则表达式">
            </div>
            <div class="form-group">
                <label>描述</label>
                <textarea id="ruleDescription" rows="3" placeholder="规则描述"></textarea>
            </div>
            <div class="form-actions">
                <button type="button" class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button type="submit" class="btn btn-primary">保存</button>
            </div>
        </form>
    `);
}

function saveRule() {
    const ruleName = document.getElementById('ruleName').value;
    const ruleType = document.getElementById('ruleType').value;
    
    if (!ruleName) {
        showNotification('请输入规则名称', 'error');
        return;
    }
    
    if (!ruleType) {
        showNotification('请选择规则类型', 'error');
        return;
    }
    
    const data = {
        rule_name: ruleName,
        rule_type: ruleType,
        detection_pattern: document.getElementById('rulePattern').value,
        description: document.getElementById('ruleDescription').value
    };
    
    console.log('Saving rule:', data);
    showLoading();
    
    fetch(`${API_BASE}/governance/rules`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(res => {
        console.log('Response status:', res.status);
        return res.json();
    })
    .then(result => {
        console.log('Response result:', result);
        hideLoading();
        if (result.code === 200) {
            closeModal();
            loadGovernanceRules();
            showNotification('规则添加成功', 'success');
        } else {
            showNotification('保存失败: ' + (result.message || '未知错误'), 'error');
        }
    })
    .catch(err => {
        console.error('Fetch error:', err);
        hideLoading();
        showNotification('请求失败: ' + err.message, 'error');
    });
}

function viewRuleDetail(ruleId) {
    fetch(`${API_BASE}/governance/rules/${ruleId}`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const rule = result.data;
                showModal(rule.rule_name + ' - 规则详情', `
                    <div class="detail-section">
                        <div class="detail-row">
                            <span class="label">规则ID：</span>
                            <span class="value">${rule.rule_id}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">规则类型：</span>
                            <span class="value">${getRuleTypeName(rule.rule_type)}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">检测模式：</span>
                            <span class="value"><code>${rule.detection_pattern || '-'}</code></span>
                        </div>
                        <div class="detail-row">
                            <span class="label">状态：</span>
                            <span class="value">${rule.status === 'ACTIVE' ? '启用' : '禁用'}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">创建时间：</span>
                            <span class="value">${rule.create_time}</span>
                        </div>
                        ${rule.description ? `
                            <div class="detail-row">
                                <span class="label">描述：</span>
                                <span class="value">${rule.description}</span>
                            </div>
                        ` : ''}
                    </div>
                `);
            }
        });
}

function deleteRule(ruleId) {
    if (confirm('确定要删除此规则吗？')) {
        fetch(`${API_BASE}/governance/rules/${ruleId}`, {method: 'DELETE'})
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    showNotification('删除成功', 'success');
                    loadGovernanceRules();
                } else {
                    showNotification('删除失败: ' + result.message, 'error');
                }
            });
    }
}

function loadFieldLineagePage(container, pageId) {
    if (!pageId) pageId = 'field-lineage';
    container.innerHTML = `
        <div class="page-header">
            <h2>字段全链路探查</h2>
        </div>
        <div class="filter-bar">
            <select id="lineageSourceSelect" onchange="loadLineageTables()">
                <option value="">选择数据源</option>
            </select>
            <input type="text" id="lineageFieldKeyword" placeholder="字段名称...">
            <button class="btn btn-primary" onclick="searchFieldLineage()">
                <i class="fas fa-search"></i> 查询
            </button>
        </div>
        <div id="lineageResults" class="data-list"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('lineageSourceSelect');
}

function loadLineageTables() {
    const sourceId = document.getElementById('lineageSourceSelect').value;
    if (sourceId) {
        viewDataSourceDetail(sourceId);
    }
}

function searchFieldLineage() {
    const keyword = document.getElementById('lineageFieldKeyword').value;
    if (!keyword) {
        showNotification('请输入字段名称', 'warning');
        return;
    }
    
    fetch(`${API_BASE}/fields/search?keyword=${encodeURIComponent(keyword)}`)
        .then(res => res.json())
        .then(result => {
            const container = document.getElementById('lineageResults');
            if (!container) return;
            
            if (result.code === 200 && result.data.items.length > 0) {
                container.innerHTML = `
                    <div class="result-count">找到 ${result.data.total} 个匹配字段</div>
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>字段名</th>
                                <th>中文名</th>
                                <th>数据类型</th>
                                <th>所属表</th>
                                <th>数据源</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${result.data.items.map(f => `
                                <tr onclick="showFieldDetail('${f.field_id}')" style="cursor:pointer;">
                                    <td><strong>${f.field_name}</strong></td>
                                    <td>${f.field_name_cn || '-'}</td>
                                    <td>${f.data_type || '-'}</td>
                                    <td>${f.table_name || '-'}</td>
                                    <td>${f.source_name || '-'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                `;
            } else {
                container.innerHTML = '<div class="empty-state"><p>未找到匹配字段</p></div>';
            }
        });
}

function loadFieldSearchPage(container, pageId) {
    if (!pageId) pageId = 'field-search';
    container.innerHTML = `
        <div class="page-header">
            <h2>字段检索探查</h2>
        </div>
        <div class="search-box">
            <input type="text" id="fieldSearchKeyword" placeholder="输入字段名称或关键词..." onkeyup="if(event.key==='Enter')searchFields()">
            <button class="btn btn-primary" onclick="searchFields()">
                <i class="fas fa-search"></i> 搜索
            </button>
        </div>
        <div id="searchHistory" class="search-history"></div>
        <div id="fieldSearchResults" class="data-list"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadSearchHistory();
}

function searchFields() {
    const keyword = document.getElementById('fieldSearchKeyword').value.trim();
    if (!keyword) {
        showNotification('请输入搜索关键词', 'warning');
        return;
    }
    
    fetch(`${API_BASE}/fields/search?keyword=${encodeURIComponent(keyword)}`)
        .then(res => res.json())
        .then(result => {
            const container = document.getElementById('fieldSearchResults');
            if (!container) return;
            
            if (result.code === 200 && result.data.items.length > 0) {
                container.innerHTML = `
                    <div class="result-count">找到 ${result.data.total} 个匹配字段</div>
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>字段名</th>
                                <th>中文名</th>
                                <th>数据类型</th>
                                <th>所属表</th>
                                <th>数据源</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${result.data.items.map(f => `
                                <tr onclick="showFieldDetail('${f.field_id}')" style="cursor:pointer;">
                                    <td><strong>${f.field_name}</strong></td>
                                    <td>${f.field_name_cn || '-'}</td>
                                    <td>${f.data_type || '-'}</td>
                                    <td>${f.table_name || '-'}</td>
                                    <td>${f.source_name || '-'}</td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                `;
                loadSearchHistory();
            } else {
                container.innerHTML = '<div class="empty-state"><p>未找到匹配字段</p></div>';
            }
        });
}

function loadSearchHistory() {
    fetch(`${API_BASE}/search/history`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200 && result.data.length > 0) {
                const container = document.getElementById('searchHistory');
                if (!container) return;
                
                container.innerHTML = `
                    <div class="history-title">搜索历史</div>
                    <div class="history-tags">
                        ${result.data.slice(0, 5).map(h => `
                            <span class="history-tag" onclick="document.getElementById('fieldSearchKeyword').value='${h.keyword}';searchFields()">${h.keyword}</span>
                        `).join('')}
                    </div>
                `;
            }
        });
}

function showFieldDetail(fieldId) {
    showNotification('字段详情功能开发中...', 'info');
}

function loadSourceOptions(selectId) {
    fetch(`${API_BASE}/datasources?page=1&per_page=100`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const select = document.getElementById(selectId);
                if (!select) return;
                
                result.data.items.forEach(source => {
                    const option = document.createElement('option');
                    option.value = source.source_id;
                    option.textContent = source.source_name;
                    select.appendChild(option);
                });
            }
        });
}

function showModal(title, content) {
    const modalTitle = document.getElementById('modalTitle');
    const modalBody = document.getElementById('modalBody');
    if (!modalTitle || !modalBody) return;

    modalTitle.textContent = title;
    modalBody.innerHTML = `<div class="modal-body-scrollable">${content}</div>`;
    openModalPanel();

    setTimeout(function() {
        const dataSourceForm = document.getElementById('dataSourceForm');
        console.log('dataSourceForm found:', dataSourceForm);
        if (dataSourceForm) {
            dataSourceForm.onsubmit = function(e) {
                console.log('Form submit triggered');
                e.preventDefault();
                saveDataSource();
                return false;
            };
        }

        const ruleForm = document.getElementById('ruleForm');
        console.log('ruleForm found:', ruleForm);
        if (ruleForm) {
            ruleForm.onsubmit = function(e) {
                console.log('Rule form submit triggered');
                e.preventDefault();
                saveRule();
                return false;
            };
        }
    }, 100);
}

function toggleModalFullscreen() {
    const modalContentEl = document.querySelector('#modal .modal-content');
    if (!modalContentEl) return;
    modalContentEl.classList.toggle('fullscreen');
    syncModalToggleButtons();
    forceModalToggleButtonTitles();
}

function closeModal() {
    const modal = document.getElementById('modal');
    if (!modal) return;
    modal.style.display = 'none';
    modal.classList.remove('active');
    modal.classList.remove('show');
    const modalContent = modal.querySelector('.modal-content');
    if (modalContent) {
        modalContent.classList.remove('fullscreen');
    }
    syncModalToggleButtons();
    forceModalToggleButtonTitles();
}

function openModalPanel() {
    const modal = document.getElementById('modal');
    if (!modal) return;
    ensureModalHeaderControls();
    modal.style.display = 'flex';
    modal.classList.add('show');
    syncModalToggleButtons();
    forceModalToggleButtonTitles();
}

function showLoading() {
    const loading = document.getElementById('loading');
    if (loading) loading.style.display = 'flex';
}

function hideLoading() {
    const loading = document.getElementById('loading');
    if (loading) loading.style.display = 'none';
}

function showNotification(message, type) {
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.innerHTML = `<i class="fas fa-${type === 'success' ? 'check-circle' : type === 'error' ? 'times-circle' : 'info-circle'}"></i> ${message}`;
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.classList.add('show');
    }, 10);
    
    setTimeout(() => {
        notification.classList.remove('show');
        setTimeout(() => notification.remove(), 300);
    }, 3000);
}

function getSourceIcon(type) {
    const icons = {
        'POSTGRESQL': 'database',
        'EXCEL': 'file-excel',
        'CSV': 'file-csv'
    };
    return icons[type] || 'database';
}

function getSourceTypeName(type) {
    const names = {
        'POSTGRESQL': 'PostgreSQL',
        'EXCEL': 'Excel文件',
        'CSV': 'CSV文件'
    };
    names.table_level = '表级数据探查';
    names.task_level = '表级数据探查';
    return names[type] || type;
}

function getSensitiveTypeName(type) {
    if (window.sensitiveTypeMap && window.sensitiveTypeMap[type]) {
        return window.sensitiveTypeMap[type];
    }
    const names = {
        'PERSONAL_ID': '个人身份证',
        'PHONE': '手机号码',
        'EMAIL': '电子邮箱',
        'BANK_CARD': '银行卡号',
        'PASSPORT': '护照号码',
        'IP_ADDRESS': 'IP地址',
        'CREDIT_CARD': '信用卡号',
        'ID_CARD': '身份证号',
        'IPV4': 'IPv4地址',
        'USCC': '企业统一社会信用代码',
        'ADMIN_DIVISION': '行政区划代码',
        'DATE_STRING': '文本日期',
        'LANDLINE': '固定电话',
        'URL': 'URL网址链接',
        'ADDRESS': '地址信息',
        'PERCENTAGE': '百分比',
        'MONEY': '货币金额',
        'WEIGHT': '重量数据'
    };
    return names[type] || type;
}

function getSensitiveLevelName(level) {
    const names = {
        'HIGH': '高敏感',
        'MEDIUM': '中敏感',
        'LOW': '低敏感'
    };
    return names[level] || level;
}

function getRuleTypeName(type) {
    const names = {
        'SENSITIVE': '敏感数据识别',
        'CLEAN': '数据清洗',
        'VALIDATE': '数据校验',
        'DESENSITIZE': '数据脱敏'
    };
    return names[type] || type;
}

function getTaskTypeName(type) {
    const names = {
        'quality': '数据质量探查',
        'sensitive': '敏感数据探查',
        'code_field': '代码字段探查'
    };
    return names[type] || type;
}

function getTaskStatusName(status) {
    const names = {
        'PENDING': '等待中',
        'RUNNING': '执行中',
        'SUCCESS': '成功',
        'FAILED': '失败'
    };
    return names[status] || status;
}

document.addEventListener('DOMContentLoaded', function() {
    document.getElementById('modal').addEventListener('click', function(e) {
        if (e.target === this) {
            closeModal();
        }
    });
});

function loadQualityDataPage(container, pageId) {
    if (!pageId) pageId = 'quality-data';
    container.innerHTML = `
        <div class="page-header">
            <h2>数据质量探查</h2>
        </div>
        <div class="filter-bar">
            <select id="qualitySourceSelect" onchange="loadQualityTables()">
                <option value="">选择数据源</option>
            </select>
            <select id="qualityTableSelect">
                <option value="">全部数据表</option>
            </select>
            <button class="btn btn-primary" onclick="createQualityProbeTask()">
                <i class="fas fa-play"></i> 创建探查任务
            </button>
        </div>
        <div id="qualityStats" class="stats-grid" style="margin-bottom: 24px;"></div>
        <div id="qualityResults" class="data-list" data-current-page="1" data-per-page="50" data-sort-field="completeness_rate" data-sort-order="desc"></div>
    `;

    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('qualitySourceSelect');
    loadQualityStats();
    loadQualityResults();
}

function loadQualityTables() {
    const sourceId = document.getElementById('qualitySourceSelect').value;
    const tableSelect = document.getElementById('qualityTableSelect');
    tableSelect.innerHTML = '<option value="">全部数据表</option>';
    
    if (sourceId) {
        fetch(`${API_BASE}/datasources/${sourceId}/tables`)
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    result.data.forEach(table => {
                        const option = document.createElement('option');
                        option.value = table.table_id;
                        option.textContent = table.table_name;
                        tableSelect.appendChild(option);
                    });
                }
            });
    }
}

function createQualityProbeTask() {
    const sourceId = document.getElementById('qualitySourceSelect').value;
    const tableId = document.getElementById('qualityTableSelect').value;
    
    if (!sourceId) {
        showNotification('请选择数据源', 'warning');
        return;
    }
    
    createProbeTask('quality', sourceId, tableId || null);
}

function loadQualityStats() {
    const sourceId = document.getElementById('qualitySourceSelect')?.value || '';
    const tableId = document.getElementById('qualityTableSelect')?.value || '';
    
    let url = `${API_BASE}/quality/stats?`;
    if (sourceId) url += `source_id=${sourceId}&`;
    if (tableId) url += `table_id=${tableId}`;
    
    fetch(url)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const stats = result.data;
                const container = document.getElementById('qualityStats');
                if (!container) return;

                container.innerHTML = `
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value">${formatScientificNumber(stats.total_tables)}</div>
                            <div class="stat-label">已探查数据表量</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value">${formatScientificNumber(stats.total_fields)}</div>
                            <div class="stat-label">已探查字段量</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #52c41a;">${stats.avg_completeness}%</div>
                            <div class="stat-label">平均完整率</div>
                        </div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-info">
                            <div class="stat-value" style="color: #1890ff;">${stats.avg_uniqueness}%</div>
                            <div class="stat-label">平均唯一率</div>
                        </div>
                    </div>
                `;
            }
        });
}

function loadQualityResults() {
    const container = document.getElementById('qualityResults');
    if (!container) return;
    
    const currentPage = parseInt(container.dataset.currentPage, 10) || 1;
    const perPage = parseInt(container.dataset.perPage, 10) || 50;
    const sortField = container.dataset.sortField || 'completeness_rate';
    const sortOrder = container.dataset.sortOrder || 'desc';
    const sourceId = document.getElementById('qualitySourceSelect')?.value || '';
    const tableId = document.getElementById('qualityTableSelect')?.value || '';
    const fieldNameSearch = (document.getElementById('qualityFieldNameSearch')?.value || localStorage.getItem('qualityFieldNameSearch') || '').trim();
    const tableNameSearch = (document.getElementById('qualityTableNameSearch')?.value || localStorage.getItem('qualityTableNameSearch') || '').trim();

    const params = new URLSearchParams({
        page: String(currentPage),
        per_page: String(perPage),
        sort_field: sortField,
        sort_order: sortOrder
    });
    if (sourceId) params.append('source_id', sourceId);
    if (tableId) params.append('table_id', tableId);
    if (fieldNameSearch) params.append('field_name', fieldNameSearch);
    if (tableNameSearch) params.append('table_name', tableNameSearch);
    
    showLoading();
    
    fetch(`${API_BASE}/quality/results?${params.toString()}`)
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                const data = result.data || {};
                const items = Array.isArray(data.items) ? data.items : [];
                const totalItems = Number(data.total || 0);
                const pages = Number(data.pages || 0);
                const page = Number(data.page || currentPage);

                container.innerHTML = `
                    <div class="toolbar">
                        <div class="toolbar-left" style="flex-wrap: wrap; gap: 8px;">
                            <input type="text" id="qualityFieldNameSearch" class="search-input" placeholder="字段名" value="${fieldNameSearch}" style="width: 120px;">
                            <input type="text" id="qualityTableNameSearch" class="search-input" placeholder="表名" value="${tableNameSearch}" style="width: 120px;">
                            <button class="btn btn-secondary" onclick="searchQualityData()">
                                <i class="fas fa-search"></i> 搜索
                            </button>
                            <button class="btn btn-secondary" onclick="resetQualitySearch()">
                                <i class="fas fa-redo"></i> 重置
                            </button>
                        </div>
                        <div class="toolbar-right">
                            <span class="pagination-info">共 ${totalItems} 条</span>
                            <select id="qualityPerPageSelect" class="per-page-select" onchange="changeQualityPerPage(this.value)">
                                <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                                <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                                <option value="500" ${perPage === 500 ? 'selected' : ''}>500条/页</option>
                                <option value="1000" ${perPage === 1000 ? 'selected' : ''}>1000条/页</option>
                            </select>
                        </div>
                    </div>
                    <div class="data-table-responsive">
                        <table class="data-table" id="qualityTable">
                            <thead>
                                <tr>
                                    <th class="sortable" onclick="sortQuality('field_name')">字段名 ${getSortIcon('field_name', sortField, sortOrder)}</th>
                                    <th>中文名</th>
                                    <th class="sortable" onclick="sortQuality('table_name')">表名 ${getSortIcon('table_name', sortField, sortOrder)}</th>
                                    <th>数据类型</th>
                                    <th class="sortable" onclick="sortQuality('total_count')">行数 ${getSortIcon('total_count', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('null_count')">空值行数 ${getSortIcon('null_count', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('unique_count')">去重数 ${getSortIcon('unique_count', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('completeness_rate')">完整率 ${getSortIcon('completeness_rate', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('uniqueness_rate')">唯一率 ${getSortIcon('uniqueness_rate', sortField, sortOrder)}</th>
                                    <th>物理主键</th>
                                    <th>最小字符长度</th>
                                    <th>最大字符长度</th>
                                    <th class="sortable" onclick="sortQuality('check_time')">检测时间 ${getSortIcon('check_time', sortField, sortOrder)}</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${items.length === 0 ? `
                                    <tr>
                                        <td colspan="13">
                                            <div class="empty-state" style="padding: 12px 0;">
                                                <p>暂无数据质量探查结果</p>
                                            </div>
                                        </td>
                                    </tr>
                                ` : items.map(r => `
                                    <tr>
                                        <td>${r.field_name || '-'}</td>
                                        <td>${r.field_name_cn || '-'}</td>
                                        <td>${r.table_name || '-'}</td>
                                        <td>${r.data_type || '-'}</td>
                                        <td>${formatScientificNumber(r.total_count)}</td>
                                        <td>${formatScientificNumber(r.null_count)}</td>
                                        <td>${formatScientificNumber(r.unique_count)}</td>
                                        <td>
                                            <div class="data-bar-container">
                                                <div class="data-bar-fill" style="width: ${r.completeness_rate}%;"></div>
                                                <span class="data-bar-value">${r.completeness_rate}%</span>
                                            </div>
                                        </td>
                                        <td><span class="${r.uniqueness_rate >= 90 ? 'text-success' : r.uniqueness_rate >= 70 ? 'text-warning' : 'text-danger'}">${r.uniqueness_rate}%</span></td>
                                        <td>${r.is_physical_primary_key ? '是' : '否'}</td>
                                        <td>${r.min_length || 0}</td>
                                        <td>${r.max_length || 0}</td>
                                        <td>${r.check_time || '-'}</td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                    ${pages > 1 ? `
                        <div class="pagination">
                            <button class="btn btn-secondary" onclick="goToQualityPage(1)" ${page === 1 ? 'disabled' : ''}>首页</button>
                            <button class="btn btn-secondary" onclick="goToQualityPage(${page - 1})" ${page === 1 ? 'disabled' : ''}>上一页</button>
                            <span class="page-info">第 ${page} / ${pages} 页</span>
                            <button class="btn btn-secondary" onclick="goToQualityPage(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                            <button class="btn btn-secondary" onclick="goToQualityPage(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
                        </div>
                    ` : ''}
                `;
            }
        })
        .catch(err => {
            hideLoading();
            console.error('Load quality results error:', err);
        });
}

function sortQuality(field) {
    const container = document.getElementById('qualityResults');
    if (!container) return;
    
    const currentSort = container.dataset.sortField;
    const currentOrder = container.dataset.sortOrder;
    
    let newField = field;
    let newOrder = 'asc';
    
    if (currentSort === field) {
        newOrder = currentOrder === 'asc' ? 'desc' : 'asc';
    } else {
        newOrder = 'desc';
    }
    
    container.dataset.sortField = newField;
    container.dataset.sortOrder = newOrder;
    container.dataset.currentPage = '1';
    loadQualityResults();
}

function changeQualityPerPage(value) {
    const container = document.getElementById('qualityResults');
    if (container) {
        container.dataset.perPage = value;
        container.dataset.currentPage = '1';
        loadQualityResults();
    }
}

function goToQualityPage(page) {
    const container = document.getElementById('qualityResults');
    if (container) {
        container.dataset.currentPage = String(page);
        loadQualityResults();
    }
}

function searchSensitiveData() {
    const fieldNameSearch = document.getElementById('sensitiveFieldNameSearch')?.value || '';
    const tableNameSearch = document.getElementById('sensitiveTableNameSearch')?.value || '';
    const typeSearch = document.getElementById('sensitiveTypeSearch')?.value || '';
    const levelSearch = document.getElementById('sensitiveLevelSearch')?.value || '';
    const matchDegreeSearch = document.getElementById('sensitiveMatchDegreeSearch')?.value || '';
    
    localStorage.setItem('sensitiveFieldNameSearch', fieldNameSearch);
    localStorage.setItem('sensitiveTableNameSearch', tableNameSearch);
    localStorage.setItem('sensitiveTypeSearch', typeSearch);
    localStorage.setItem('sensitiveLevelSearch', levelSearch);
    localStorage.setItem('sensitiveMatchDegreeSearch', matchDegreeSearch);
    
    if (window.sensitiveDataCache) {
        sortAndRenderSensitiveData(window.sensitiveDataCache);
    }
    loadSensitiveTypes();
}

function resetSensitiveSearch() {
    document.getElementById('sensitiveFieldNameSearch').value = '';
    document.getElementById('sensitiveTableNameSearch').value = '';
    document.getElementById('sensitiveTypeSearch').value = '';
    document.getElementById('sensitiveLevelSearch').value = '';
    document.getElementById('sensitiveMatchDegreeSearch').value = '';
    
    localStorage.removeItem('sensitiveFieldNameSearch');
    localStorage.removeItem('sensitiveTableNameSearch');
    localStorage.removeItem('sensitiveTypeSearch');
    localStorage.removeItem('sensitiveLevelSearch');
    localStorage.removeItem('sensitiveMatchDegreeSearch');
    
    if (window.sensitiveDataCache) {
        sortAndRenderSensitiveData(window.sensitiveDataCache);
    }
    loadSensitiveTypes();
}

function searchQualityData() {
    const fieldNameSearch = document.getElementById('qualityFieldNameSearch')?.value || '';
    const tableNameSearch = document.getElementById('qualityTableNameSearch')?.value || '';
    
    localStorage.setItem('qualityFieldNameSearch', fieldNameSearch);
    localStorage.setItem('qualityTableNameSearch', tableNameSearch);
    
    const container = document.getElementById('qualityResults');
    if (container) {
        container.dataset.currentPage = '1';
    }
    loadQualityResults();
}

function resetQualitySearch() {
    document.getElementById('qualityFieldNameSearch').value = '';
    document.getElementById('qualityTableNameSearch').value = '';
    
    localStorage.removeItem('qualityFieldNameSearch');
    localStorage.removeItem('qualityTableNameSearch');
    
    const container = document.getElementById('qualityResults');
    if (container) {
        container.dataset.currentPage = '1';
    }
    loadQualityResults();
}

function showAddDefaultRuleModal() {
    const modalContent = `
        <div class="modal-content">
            <div class="modal-header">
                <h3>添加敏感识别规则</h3>
                <button class="close-btn" onclick="closeModal()">&times;</button>
            </div>
            <div class="modal-body" style="max-height: 60vh; overflow-y: auto;">
                <form id="defaultRuleForm">
                    <div class="form-row" style="display: flex; gap: 16px;">
                        <div class="form-group" style="flex: 1;">
                            <label>规则代码 <span class="required">*</span></label>
                            <input type="text" id="ruleCode" class="form-control" placeholder="如：PHONE" required style="width: 100%;">
                        </div>
                        <div class="form-group" style="flex: 1;">
                            <label>规则名称 <span class="required">*</span></label>
                            <input type="text" id="ruleName" class="form-control" placeholder="如：手机号" required style="width: 100%;">
                        </div>
                    </div>
                    <div class="form-group">
                        <label>敏感等级</label>
                        <select id="ruleLevel" class="form-control">
                            <option value="HIGH">核心敏感</option>
                            <option value="MEDIUM">重要敏感</option>
                            <option value="LOW" selected>一般敏感</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>检测正则表达式</label>
                        <textarea id="detectionPattern" class="form-control" rows="3" placeholder="请输入正则表达式"></textarea>
                    </div>
                    <div class="form-row" style="display: flex; gap: 16px;">
                        <div class="form-group" style="flex: 1;">
                            <label>适用数据类型（逗号分隔）</label>
                            <input type="text" id="dataTypes" class="form-control" placeholder="如：varchar, char" style="width: 100%;">
                        </div>
                        <div class="form-group" style="flex: 1;">
                            <label>长度范围（最小,最大）</label>
                            <input type="text" id="lengthRange" class="form-control" placeholder="如：11,11" style="width: 100%;">
                        </div>
                    </div>
                    <div class="form-group">
                        <label>中文关键词（JSON格式）</label>
                        <textarea id="cnKeywords" class="form-control" rows="2" placeholder='{"exact": ["手机号"], "fuzzy": ["phone"], "exclude": ["备注"]}'></textarea>
                    </div>
                    <div class="form-group">
                        <label>英文关键词（JSON格式）</label>
                        <textarea id="enKeywords" class="form-control" rows="2" placeholder='{"exact": ["phone"], "fuzzy": ["tel"], "exclude": ["remark"]}'></textarea>
                    </div>
                    <div class="form-group">
                        <label>描述</label>
                        <textarea id="ruleDescription" class="form-control" rows="2" placeholder="请输入规则描述"></textarea>
                    </div>
                </form>
            </div>
            <div class="modal-footer">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="saveDefaultRule()">保存</button>
            </div>
        </div>
    `;
    
    document.getElementById('modal').innerHTML = modalContent;
    document.getElementById('modal').style.display = 'flex';
}

function editDefaultRule(ruleCode) {
    fetch(`${API_BASE}/governance/default-rules`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const rule = result.data.find(r => r.rule_code === ruleCode);
                if (rule) {
                    const modalContent = `
                        <div class="modal-content">
                            <div class="modal-header">
                                <h3>编辑敏感识别规则</h3>
                                <button class="close-btn" onclick="closeModal()">&times;</button>
                            </div>
                            <div class="modal-body" style="max-height: 60vh; overflow-y: auto;">
                                <form id="defaultRuleForm">
                                    <div class="form-row" style="display: flex; gap: 16px;">
                                        <div class="form-group" style="flex: 1;">
                                            <label>规则代码</label>
                                            <input type="text" id="ruleCode" class="form-control" value="${rule.rule_code}" readonly style="background: #f5f5f5; width: 100%;">
                                        </div>
                                        <div class="form-group" style="flex: 1;">
                                            <label>规则名称 <span class="required">*</span></label>
                                            <input type="text" id="ruleName" class="form-control" value="${rule.rule_name}" required style="width: 100%;">
                                        </div>
                                    </div>
                                    <div class="form-group">
                                        <label>敏感等级</label>
                                        <select id="ruleLevel" class="form-control">
                                            <option value="HIGH" ${rule.rule_level === 'HIGH' ? 'selected' : ''}>核心敏感</option>
                                            <option value="MEDIUM" ${rule.rule_level === 'MEDIUM' ? 'selected' : ''}>重要敏感</option>
                                            <option value="LOW" ${rule.rule_level === 'LOW' ? 'selected' : ''}>一般敏感</option>
                                        </select>
                                    </div>
                                    <div class="form-group">
                                        <label>检测正则表达式</label>
                                        <textarea id="detectionPattern" class="form-control" rows="3" placeholder="请输入正则表达式">${rule.detection_pattern || ''}</textarea>
                                    </div>
                                    <div class="form-row" style="display: flex; gap: 16px;">
                                        <div class="form-group" style="flex: 1;">
                                            <label>适用数据类型（逗号分隔）</label>
                                            <input type="text" id="dataTypes" class="form-control" value="${rule.data_types ? rule.data_types.join(', ') : ''}" style="width: 100%;">
                                        </div>
                                        <div class="form-group" style="flex: 1;">
                                            <label>长度范围（最小,最大）</label>
                                            <input type="text" id="lengthRange" class="form-control" value="${rule.length_range ? rule.length_range.join(', ') : ''}" style="width: 100%;">
                                        </div>
                                    </div>
                                    <div class="form-group">
                                        <label>中文关键词（JSON格式）</label>
                                        <textarea id="cnKeywords" class="form-control" rows="2" placeholder='{"exact": [], "fuzzy": [], "exclude": []}'>${rule.cn_keywords ? JSON.stringify(rule.cn_keywords) : ''}</textarea>
                                    </div>
                                    <div class="form-group">
                                        <label>英文关键词（JSON格式）</label>
                                        <textarea id="enKeywords" class="form-control" rows="2" placeholder='{"exact": [], "fuzzy": [], "exclude": []}'>${rule.en_keywords ? JSON.stringify(rule.en_keywords) : ''}</textarea>
                                    </div>
                                    <div class="form-group">
                                        <label>描述</label>
                                        <textarea id="ruleDescription" class="form-control" rows="2" placeholder="请输入规则描述">${rule.description || ''}</textarea>
                                    </div>
                                </form>
                            </div>
                            <div class="modal-footer">
                                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                                <button class="btn btn-primary" onclick="updateDefaultRule('${rule.rule_code}')">保存</button>
                            </div>
                        </div>
                    `;
                    
                    document.getElementById('modal').innerHTML = modalContent;
                    document.getElementById('modal').style.display = 'flex';
                }
            }
        })
        .catch(err => {
            console.error('Edit default rule error:', err);
            showNotification('加载规则失败', 'error');
        });
}

function saveDefaultRule() {
    const ruleCode = document.getElementById('ruleCode').value.trim();
    const ruleName = document.getElementById('ruleName').value.trim();
    const ruleLevel = document.getElementById('ruleLevel').value;
    const detectionPattern = document.getElementById('detectionPattern').value.trim();
    const dataTypesStr = document.getElementById('dataTypes').value.trim();
    const lengthRangeStr = document.getElementById('lengthRange').value.trim();
    const cnKeywordsStr = document.getElementById('cnKeywords').value.trim();
    const enKeywordsStr = document.getElementById('enKeywords').value.trim();
    const description = document.getElementById('ruleDescription').value.trim();
    
    if (!ruleCode || !ruleName) {
        showNotification('请填写规则代码和名称', 'warning');
        return;
    }
    
    const levelNameMap = {'HIGH': '核心敏感', 'MEDIUM': '重要敏感', 'LOW': '一般敏感'};
    
    let cnKeywords = {};
    let enKeywords = {};
    try {
        if (cnKeywordsStr) cnKeywords = JSON.parse(cnKeywordsStr);
        if (enKeywordsStr) enKeywords = JSON.parse(enKeywordsStr);
    } catch (e) {
        showNotification('关键词JSON格式错误', 'error');
        return;
    }
    
    const data = {
        rule_code: ruleCode,
        rule_name: ruleName,
        rule_level: ruleLevel,
        level_name: levelNameMap[ruleLevel],
        detection_pattern: detectionPattern,
        data_types: dataTypesStr ? dataTypesStr.split(',').map(s => s.trim()) : [],
        length_range: lengthRangeStr ? lengthRangeStr.split(',').map(s => parseInt(s.trim())) : [0, 999],
        cn_keywords: cnKeywords,
        en_keywords: enKeywords,
        description: description,
        is_active: true
    };
    
    fetch(`${API_BASE}/governance/default-rules`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(res => res.json())
    .then(result => {
        if (result.code === 200) {
            showNotification('规则创建成功', 'success');
            closeModal();
            loadDefaultRules();
        } else {
            showNotification(result.message || '创建失败', 'error');
        }
    })
    .catch(err => {
        console.error('Save rule error:', err);
        showNotification('创建失败', 'error');
    });
}

function showSampleData(detectionId, fieldName) {
    fetch(`${API_BASE}/sensitive/detections/${detectionId}`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const sampleValues = result.data.sample_values || [];
                const modalContent = `
                    <div class="modal-content">
                        <div class="modal-header">
                            <h3>示例数据 - ${fieldName}</h3>
                            <button class="close-btn" onclick="closeModal()">&times;</button>
                        </div>
                        <div class="modal-body" style="max-height: 60vh; overflow-y: auto;">
                            <table class="data-table" style="width: 100%; border-collapse: collapse;">
                                <thead>
                                    <tr>
                                        <th>序号</th>
                                        <th>示例值</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    ${sampleValues.map((val, index) => `
                                        <tr>
                                            <td>${index + 1}</td>
                                            <td>${val}</td>
                                        </tr>
                                    `).join('')}
                                </tbody>
                            </table>
                        </div>
                        <div class="modal-footer">
                            <button class="btn btn-secondary" onclick="closeModal()">关闭</button>
                        </div>
                    </div>
                `;
                document.getElementById('modal').innerHTML = modalContent;
                document.getElementById('modal').style.display = 'flex';
            } else {
                showNotification('加载示例数据失败', 'error');
            }
        })
        .catch(err => {
            console.error('Load sample data error:', err);
            showNotification('加载示例数据失败', 'error');
        });
}

function updateDefaultRule(ruleCode) {
    const ruleName = document.getElementById('ruleName').value.trim();
    const ruleLevel = document.getElementById('ruleLevel').value;
    const detectionPattern = document.getElementById('detectionPattern').value.trim();
    const dataTypesStr = document.getElementById('dataTypes').value.trim();
    const lengthRangeStr = document.getElementById('lengthRange').value.trim();
    const cnKeywordsStr = document.getElementById('cnKeywords').value.trim();
    const enKeywordsStr = document.getElementById('enKeywords').value.trim();
    const description = document.getElementById('ruleDescription').value.trim();
    
    if (!ruleName) {
        showNotification('请填写规则名称', 'warning');
        return;
    }
    
    const levelNameMap = {'HIGH': '核心敏感', 'MEDIUM': '重要敏感', 'LOW': '一般敏感'};
    
    let cnKeywords = {};
    let enKeywords = {};
    try {
        if (cnKeywordsStr) cnKeywords = JSON.parse(cnKeywordsStr);
        if (enKeywordsStr) enKeywords = JSON.parse(enKeywordsStr);
    } catch (e) {
        showNotification('关键词JSON格式错误', 'error');
        return;
    }
    
    const data = {
        rule_name: ruleName,
        rule_level: ruleLevel,
        level_name: levelNameMap[ruleLevel],
        detection_pattern: detectionPattern,
        data_types: dataTypesStr ? dataTypesStr.split(',').map(s => s.trim()) : [],
        length_range: lengthRangeStr ? lengthRangeStr.split(',').map(s => parseInt(s.trim())) : [0, 999],
        cn_keywords: cnKeywords,
        en_keywords: enKeywords,
        description: description
    };
    
    fetch(`${API_BASE}/governance/default-rules/${ruleCode}`, {
        method: 'PUT',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(res => res.json())
    .then(result => {
        if (result.code === 200) {
            showNotification('规则更新成功', 'success');
            closeModal();
            loadDefaultRules();
        } else {
            showNotification(result.message || '更新失败', 'error');
        }
    })
    .catch(err => {
        console.error('Update rule error:', err);
        showNotification('更新失败', 'error');
    });
}

function deleteDefaultRule(ruleCode) {
    if (!confirm('确定要删除此规则吗？')) {
        return;
    }
    
    fetch(`${API_BASE}/governance/default-rules/${ruleCode}`, {
        method: 'DELETE'
    })
    .then(res => res.json())
    .then(result => {
        if (result.code === 200) {
            showNotification('规则删除成功', 'success');
            loadDefaultRules();
        } else {
            showNotification(result.message || '删除失败', 'error');
        }
    })
    .catch(err => {
        console.error('Delete rule error:', err);
        showNotification('删除失败', 'error');
    });
}

function editGovernanceRule(ruleId) {
    fetch(`${API_BASE}/governance/rules/${ruleId}`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const rule = result.data;
                const ruleConfigStr = typeof rule.rule_config === 'object' 
                    ? JSON.stringify(rule.rule_config, null, 2) 
                    : (rule.rule_config || '');
                
                const modalContent = `
                    <div class="modal-content">
                        <div class="modal-header">
                            <h3>编辑治理规则</h3>
                            <button class="close-btn" onclick="closeModal()">&times;</button>
                        </div>
                        <div class="modal-body" style="max-height: 60vh; overflow-y: auto;">
                            <form id="ruleForm">
                                <div class="form-row" style="display: flex; gap: 16px;">
                                    <div class="form-group" style="flex: 1;">
                                        <label>规则名称 <span class="required">*</span></label>
                                        <input type="text" id="editRuleName" class="form-control" value="${rule.rule_name}" required style="width: 100%;">
                                    </div>
                                    <div class="form-group" style="flex: 1;">
                                        <label>规则类型</label>
                                        <select id="editRuleType" class="form-control" style="width: 100%;">
                                            <option value="SENSITIVE" ${rule.rule_type === 'SENSITIVE' ? 'selected' : ''}>敏感识别</option>
                                            <option value="VALIDATE" ${rule.rule_type === 'VALIDATE' ? 'selected' : ''}>数据校验</option>
                                            <option value="TRANSFORM" ${rule.rule_type === 'TRANSFORM' ? 'selected' : ''}>数据转换</option>
                                        </select>
                                    </div>
                                </div>
                                <div class="form-group">
                                    <label>检测模式（正则表达式）</label>
                                    <textarea id="editRulePattern" class="form-control" rows="3" placeholder="请输入正则表达式">${rule.detection_pattern || ''}</textarea>
                                </div>
                                <div class="form-group">
                                    <label>规则配置（JSON格式）</label>
                                    <textarea id="editRuleConfig" class="form-control" rows="4" placeholder="请输入JSON格式的配置">${ruleConfigStr}</textarea>
                                </div>
                                <div class="form-group">
                                    <label>描述</label>
                                    <textarea id="editRuleDescription" class="form-control" rows="2" placeholder="请输入规则描述">${rule.description || ''}</textarea>
                                </div>
                            </form>
                        </div>
                        <div class="modal-footer">
                            <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                            <button class="btn btn-primary" onclick="updateGovernanceRule('${rule.rule_id}')">保存</button>
                        </div>
                    </div>
                `;
                
                document.getElementById('modal').innerHTML = modalContent;
                document.getElementById('modal').style.display = 'flex';
            }
        })
        .catch(err => {
            console.error('Edit rule error:', err);
            showNotification('加载规则失败', 'error');
        });
}

function updateGovernanceRule(ruleId) {
    const ruleName = document.getElementById('editRuleName').value.trim();
    const ruleType = document.getElementById('editRuleType').value;
    const rulePattern = document.getElementById('editRulePattern').value.trim();
    const ruleConfig = document.getElementById('editRuleConfig').value.trim();
    const description = document.getElementById('editRuleDescription').value.trim();
    
    if (!ruleName) {
        showNotification('请填写规则名称', 'warning');
        return;
    }
    
    const data = {
        rule_name: ruleName,
        rule_type: ruleType,
        detection_pattern: rulePattern,
        rule_config: ruleConfig,
        description: description
    };
    
    fetch(`${API_BASE}/governance/rules/${ruleId}`, {
        method: 'PUT',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(data)
    })
    .then(res => res.json())
    .then(result => {
        if (result.code === 200) {
            showNotification('规则更新成功', 'success');
            closeModal();
            loadGovernanceRules();
        } else {
            showNotification(result.message || '更新失败', 'error');
        }
    })
    .catch(err => {
        console.error('Update governance rule error:', err);
        showNotification('更新失败', 'error');
    });
}


/* [LEGACY BLOCK DISABLED FOR STABILITY] duplicate/corrupted middle section removed. */

/* LEGACY CORRUPTED BLOCK DISABLED
function loadTableLevelProbePage(container, pageId) {
    if (!pageId) pageId = 'table-level-probe';
    container.innerHTML = `
        <div class="page-header">
            <h2>表级数据探查</h2>
        </div>
        <div class="filter-bar">
            <select id="tlSourceSelect" onchange="loadTableLevelTaskStatus(); loadTableLevelReport(1)">
                <option value="">选择数据源</option>
            </select>
            <input type="text" id="tlTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadTableLevelReport(1)">
            <select id="tlTableType" onchange="loadTableLevelReport(1)">
                <option value="">表类型（全部）</option>
                <option value="FACT">事实表</option>
                <option value="DIM">维表</option>
            </select>
            <button class="btn btn-primary" onclick="createTableLevelProbeTask()">
                <i class="fas fa-play"></i> 创建表级数据探查任务
            </button>
            <button class="btn btn-secondary" onclick="loadTableLevelReport(1)">
                <i class="fas fa-search"></i> 查询
            </button>
            <button class="btn btn-secondary" onclick="resetTableLevelFilters()">
                <i class="fas fa-undo"></i> 重置
            </button>
            <button class="btn btn-primary" onclick="downloadTableLevelReportExcel()">
                <i class="fas fa-file-excel"></i> 下载Excel
            </button>
        </div>
        <div class="card">
            <div class="card-body">
                <div id="tlTaskStatus" style="margin-bottom: 10px;"></div>
                <div id="tlReportContainer" class="data-list" style="margin-top: 0;"></div>
                <div id="tlReportPagination" class="pagination" style="margin-top: 12px;"></div>
            </div>
        </div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('tlSourceSelect');
    loadTableLevelTaskStatus();
    loadTableLevelReport(1);
}

// Override tooltip text to keep front-end explanation aligned with latest backend judgment rules.
function getCFJudgmentTooltipText() {
    return [
        '判定结果规则（定量）：',
        '输入：total_count(非空总数)、distinct_count(c)、enum_count、格式得分score、标准匹配交集数(a)、标准代码编号数(b)。',
        'A. 基础判定：先按数据类型/枚举特征/格式规则判定为 代码字段、疑似代码字段、非代码字段。',
        'B. 新增覆盖规则：若 a = c 且 c >= 50，则直接判定为“代码字段”。',
        'C. 高枚举覆盖规则：若 enum_count >= 100 且 (c-a)/b >= 20%，则直接判定为“非代码字段”。',
        '变量：a=交集数(matched_count)，b=标准代码编号数(standard_code_count)，c=字段distinct数(distinct_count)。'
    ].join('\n');
}

// Override comprehensive report query/pagination/render shell for consistent list UX.
function cpBuildReportQuery(page) {
    const sourceId = document.getElementById('cpSourceSelect')?.value || '';
    const tableKeyword = document.getElementById('cpReportTableKeyword')?.value.trim() || '';
    const fieldKeyword = document.getElementById('cpReportFieldKeyword')?.value.trim() || '';
    const sensitiveHit = document.getElementById('cpReportSensitiveHit')?.value || '';
    const codeProbeResult = document.getElementById('cpReportCodeResult')?.value || '';
    const standardMatchMin = document.getElementById('cpReportStdMatchMin')?.value.trim() || '';
    const standardMatchMax = document.getElementById('cpReportStdMatchMax')?.value.trim() || '';
    const qualityCompletenessMin = document.getElementById('cpReportCompletenessMin')?.value.trim() || '';
    const qualityCompletenessMax = document.getElementById('cpReportCompletenessMax')?.value.trim() || '';
    const qualityUniquenessMin = document.getElementById('cpReportUniquenessMin')?.value.trim() || '';
    const qualityUniquenessMax = document.getElementById('cpReportUniquenessMax')?.value.trim() || '';
    const reportContainer = document.getElementById('cpReportContainer');
    const perPageSelect = document.getElementById('cpReportPerPage');
    const perPage = parseInt(perPageSelect?.value || reportContainer?.dataset?.perPage || '50', 10) || 50;

    const params = new URLSearchParams();
    params.set('page', String(page || 1));
    params.set('per_page', String(perPage));
    if (sourceId) params.set('source_id', sourceId);
    if (tableKeyword) params.set('table_keyword', tableKeyword);
    if (fieldKeyword) params.set('field_keyword', fieldKeyword);
    if (sensitiveHit) params.set('sensitive_hit', sensitiveHit);
    if (codeProbeResult) params.set('code_probe_result', codeProbeResult);
    if (standardMatchMin) params.set('standard_match_min', standardMatchMin);
    if (standardMatchMax) params.set('standard_match_max', standardMatchMax);
    if (qualityCompletenessMin) params.set('quality_completeness_min', qualityCompletenessMin);
    if (qualityCompletenessMax) params.set('quality_completeness_max', qualityCompletenessMax);
    if (qualityUniquenessMin) params.set('quality_uniqueness_min', qualityUniquenessMin);
    if (qualityUniquenessMax) params.set('quality_uniqueness_max', qualityUniquenessMax);
    return params;
}

function changeComprehensivePerPage(value) {
    const container = document.getElementById('cpReportContainer');
    if (container) {
        container.dataset.perPage = String(value);
        container.dataset.currentPage = '1';
    }
    loadComprehensiveReport(1);
}

function goToComprehensivePage(page) {
    const container = document.getElementById('cpReportContainer');
    if (container) {
        container.dataset.currentPage = String(page);
    }
    loadComprehensiveReport(page);
}

function loadComprehensiveReport(page) {
    const container = document.getElementById('cpReportContainer');
    const currentPage = parseInt(container?.dataset?.currentPage || '1', 10) || 1;
    const targetPage = Number(page || currentPage || 1);
    if (container) {
        container.dataset.currentPage = String(targetPage);
        container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载综合探查报告中...</div>';
    }

    const params = cpBuildReportQuery(targetPage);
    fetch(`${API_BASE}/probe/comprehensive-report?${params.toString()}`)
        .then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                if (container) container.innerHTML = `<div class="error-state"><p>${result.message || '加载失败'}</p></div>`;
                return;
            }

            const payload = result.data || {};
            renderComprehensiveReport(payload);

            const perPage = Number(payload.per_page || parseInt(container?.dataset?.perPage || '50', 10) || 50);
            const total = Number(payload.total || 0);
            const pageNum = Number(payload.page || 1);
            const totalPages = Number(payload.pages || 0);
            if (container) {
                container.dataset.perPage = String(perPage);
                container.dataset.currentPage = String(pageNum);
            }

            const perPageSelect = document.getElementById('cpReportPerPage');
            if (perPageSelect) {
                perPageSelect.value = String(perPage);
            }

            if (container) {
                const reportWrapper = container.querySelector('.cp-report-wrapper');
                if (reportWrapper) {
                    let toolbar = container.querySelector('.cp-report-toolbar');
                    if (!toolbar) {
                        toolbar = document.createElement('div');
                        toolbar.className = 'toolbar-row cp-report-toolbar';
                        container.insertBefore(toolbar, reportWrapper);
                    }
                    toolbar.innerHTML = `
                        <div class="toolbar-left">
                            <span class="pagination-info">综合探查报告</span>
                        </div>
                        <div class="toolbar-right">
                            <span class="pagination-info">共 ${total} 条</span>
                            <select class="per-page-select" onchange="changeComprehensivePerPage(this.value)">
                                <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                                <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                                <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                                <option value="200" ${perPage === 200 ? 'selected' : ''}>200条/页</option>
                            </select>
                        </div>
                    `;
                }
            }

            const pagination = document.getElementById('cpReportPagination');
            if (!pagination) return;
            if (totalPages <= 0) {
                pagination.innerHTML = '';
                return;
            }
            pagination.innerHTML = `
                <button class="btn btn-secondary" onclick="goToComprehensivePage(1)" ${pageNum <= 1 ? 'disabled' : ''}>首页</button>
                <button class="btn btn-secondary" onclick="goToComprehensivePage(${pageNum - 1})" ${pageNum <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${pageNum} / ${totalPages} 页</span>
                ${generatePageButtons(pageNum, totalPages, 'goToComprehensivePage')}
                <button class="btn btn-secondary" onclick="goToComprehensivePage(${pageNum + 1})" ${pageNum >= totalPages ? 'disabled' : ''}>下一页</button>
                <button class="btn btn-secondary" onclick="goToComprehensivePage(${totalPages})" ${pageNum >= totalPages ? 'disabled' : ''}>末页</button>
            `;
        })
        .catch(err => {
            if (container) container.innerHTML = `<div class="error-state"><p>加载失败: ${err.message}</p></div>`;
        });
}

function loadComprehensiveProbePage(container, pageId) {
    if (!pageId) pageId = 'comprehensive-probe';
    container.innerHTML = `
        <div class="page-header">
            <h2>综合探查</h2>
        </div>
        <div class="filter-bar">
            <select id="cpSourceSelect" onchange="loadComprehensiveTables(); loadComprehensiveReport(1);">
                <option value="">选择数据源</option>
            </select>
            <select id="cpDatabaseSelect" onchange="filterComprehensiveTablesByDb()">
                <option value="">选择数据库</option>
            </select>
            <select id="cpTableSelect">
                <option value="">选择数据表</option>
            </select>
            <button class="btn btn-primary" onclick="createComprehensiveProbeTasks()">
                <i class="fas fa-play"></i> 一键生成三类探查任务
            </button>
        </div>
        <div class="card">
            <div class="card-body">
                <h3 style="margin-top: 0; margin-bottom: 12px;">综合探查报告</h3>
                <div class="filter-bar">
                    <input type="text" id="cpReportTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadComprehensiveReport(1)">
                    <input type="text" id="cpReportFieldKeyword" placeholder="字段名（支持模糊）" onkeyup="if(event.key==='Enter')loadComprehensiveReport(1)">
                    <select id="cpReportSensitiveHit">
                        <option value="">敏感命中状态（全部）</option>
                        <option value="hit">命中</option>
                        <option value="miss">未命中</option>
                    </select>
                    <select id="cpReportCodeResult">
                        <option value="">代码判定（全部）</option>
                        <option value="CODE_FIELD">代码字段</option>
                        <option value="SUSPECT_CODE_FIELD">疑似代码字段</option>
                        <option value="NOT_CODE_FIELD">非代码字段</option>
                    </select>
                    <input type="number" id="cpReportStdMatchMin" placeholder="标准匹配率最小值" min="0" max="100">
                    <input type="number" id="cpReportStdMatchMax" placeholder="标准匹配率最大值" min="0" max="100">
                    <input type="number" id="cpReportCompletenessMin" placeholder="完整率最小值" min="0" max="100">
                    <input type="number" id="cpReportCompletenessMax" placeholder="完整率最大值" min="0" max="100">
                    <input type="number" id="cpReportUniquenessMin" placeholder="唯一率最小值" min="0" max="100">
                    <input type="number" id="cpReportUniquenessMax" placeholder="唯一率最大值" min="0" max="100">
                    </select>
                    <button class="btn btn-secondary" onclick="loadComprehensiveReport(1)">
                        <i class="fas fa-search"></i> 查询
                    </button>
                    <button class="btn btn-secondary" onclick="resetComprehensiveReportFilters()">
                        <i class="fas fa-undo"></i> 重置
                    </button>
                    <button class="btn btn-primary" onclick="downloadComprehensiveReportExcel()">
                        <i class="fas fa-file-excel"></i> 下载Excel
                    </button>
                </div>
                <div id="cpReportContainer" class="data-list" data-current-page="1" data-per-page="50" style="margin-top: 12px;"></div>
                <div id="cpReportPagination" class="pagination" style="margin-top: 12px;"></div>
            </div>
        </div>
    `;
    pageContents[pageId] = container.innerHTML;
loadSourceOptions('cpSourceSelect');
    loadComprehensiveReport(1);
}
*/

// === Final Override: Table-level Probe (latest recovered behavior) ===
(function () {
    if (window.__ddTableLevelLatestOverrideV2) return;
    window.__ddTableLevelLatestOverrideV2 = true;

    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const pager = (p, ps, fn) => (typeof generatePageButtons === 'function' ? generatePageButtons(p, ps, fn) : '');
    const note = (m, tp = 'info') => (typeof showNotification === 'function' ? showNotification(m, tp) : console.log(tp, m));
    const api = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const enc = (v) => encodeURIComponent(String(v ?? ''));
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : num(v, 0).toLocaleString('en-US'));
    const fmtList = (arr) => Array.isArray(arr) && arr.length ? esc(arr.join(', ')) : '-';

    function typeTag(row) {
        const typeCode = txt(row.table_type, '').toUpperCase();
        const label = txt(row.table_type_label, '-');
        const isDim = typeCode === 'DIM' || /维/.test(label);
        const cls = isDim ? 'tl-tag-dim' : 'tl-tag-fact';
        const conf = Number(row.table_type_confidence);
        const confText = Number.isFinite(conf) ? `${conf.toFixed(1)}%` : '-';
        return `<span class="tl-tag ${cls}">${esc(label)}</span><span class="tl-conf">${confText}</span>`;
    }

    function rateBar(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        const safe = Math.max(0, Math.min(100, n));
        return `<div class="data-bar-container cp-data-bar-green"><div class="data-bar-fill" style="width:${safe}%;"></div><span class="data-bar-value">${safe.toFixed(2)}%</span></div>`;
    }

    function metricLink(row, metric, value) {
        const sourceId = txt(row.source_id, '');
        const tableId = txt(row.table_id, '');
        const tableName = txt(row.table_name, '');
        return `<span class="cp-link" onclick="openTableLevelDrilldown(decodeURIComponent('${enc(sourceId)}'), decodeURIComponent('${enc(tableId)}'), decodeURIComponent('${enc(tableName)}'), '${metric}')">${fmtNum(value || 0)}</span>`;
    }

    function tlMetricTitle(metric) {
        const map = {
            sensitive_field_count: '敏感字段明细',
            high_completeness_fields: '高完整度字段明细',
            mid_completeness_fields: '中完整度字段明细',
            low_completeness_fields: '低完整度字段明细',
            code_field_count: '代码字段明细',
            suspect_field_count: '疑似代码字段明细',
            non_code_field_count: '非代码字段明细'
        };
        return map[metric] || '字段明细';
    }

    function tlColumnLabel(metric, key) {
        const common = { field_name: '字段名' };
        const sensitive = {
            sensitive_type: '敏感类型',
            sensitive_level: '敏感等级',
            score: '得分',
            match_rate: '匹配率',
            detection_time: '检测时间'
        };
        const quality = {
            completeness_rate: '完整率',
            uniqueness_rate: '唯一率',
            total_count: '总行数',
            null_count: '空值行数',
            check_time: '检测时间'
        };
        const code = {
            probe_result: '判定结果',
            result_sub_type: '子类型',
            enum_count: '枚举值数',
            probed_at: '检测时间'
        };
        const byMetric = (metric === 'sensitive_field_count') ? sensitive
            : (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') ? quality
            : code;
        return byMetric[key] || common[key] || key;
    }

    function tlTranslateSensitiveLevel(v) {
        const code = String(v || '').toUpperCase();
        const map = { EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' };
        return map[code] || txt(v);
    }

    function tlTranslateSensitiveType(v) {
        const code = String(v || '').toUpperCase();
        const map = {
            PHONE: '手机号',
            MOBILE: '手机号',
            EMAIL: '邮箱',
            ID_CARD: '身份证号',
            BANK_CARD: '银行卡号',
            PERCENTAGE: '百分比',
            NAME: '姓名',
            ADDRESS: '地址',
            BIRTHDAY: '生日'
        };
        return map[code] || txt(v);
    }

    function tlTranslateProbeResult(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getProbeResultName === 'function') return getProbeResultName(code);
        const map = {
            CODE_FIELD: '代码字段',
            SUSPECT_CODE_FIELD: '疑似代码字段',
            NOT_CODE_FIELD: '非代码字段'
        };
        return map[code] || txt(v);
    }

    function tlTranslateResultSubType(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
        return txt(v);
    }

    function tlFormatPercent(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        return `${n.toFixed(2)}%`;
    }

    function tlCellValue(metric, key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') return tlFormatPercent(value);
        if (key === 'score') return Number.isFinite(Number(value)) ? Number(value).toFixed(2) : txt(value);
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return fmtNum(value);
        if (key === 'sensitive_level') return tlTranslateSensitiveLevel(value);
        if (key === 'sensitive_type') return tlTranslateSensitiveType(value);
        if (key === 'probe_result') return tlTranslateProbeResult(value);
        if (key === 'result_sub_type') return tlTranslateResultSubType(value);
        return txt(value);
    }

    async function fetchSourceTables(sourceId) {
        if (!sourceId) return [];
        try {
            const result = await fetch(`${api}/datasources/${sourceId}/tables`).then((r) => r.json());
            return result.code === 200 && Array.isArray(result.data?.items) ? result.data.items : [];
        } catch (_) {
            return [];
        }
    }

    window.openTableLevelDrilldown = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) return note('明细查询参数不完整', 'warning');
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);
        if (typeof showLoading === 'function') showLoading();
        try {
            const result = await fetch(`${api}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (result.code !== 200) return note(result.message || '加载明细失败', 'error');
            const rows = Array.isArray(result.data) ? result.data : [];
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(`明细 - ${tableName || tableId || '-'}`, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const headers = Object.keys(rows[0] || {});
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${headers.map((h) => `<th>${esc(h)}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${headers.map((h) => `<td>${esc(r[h] ?? '-')}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(`明细 - ${tableName || tableId || '-'}`, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSelect = document.getElementById('tlTaskTableSelect');
        if (!tableSelect) return;
        tableSelect.innerHTML = '<option value="">全部数据表</option>';
        if (!sourceId) return;
        const tables = await fetchSourceTables(sourceId);
        tableSelect.innerHTML += tables.map((t) => {
            const tableId = t.id ?? t.table_id ?? '';
            const label = txt(t.table_name_cn) !== '-' ? `${txt(t.table_name)} (${txt(t.table_name_cn)})` : txt(t.table_name);
            return `<option value="${esc(tableId)}">${esc(label)}</option>`;
        }).join('');
    };

    window.createTableLevelProbeTask = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableId = document.getElementById('tlTaskTableSelect')?.value || '';
        if (!sourceId) return note('请先选择任务数据源', 'warning');
        const body = { source_id: sourceId };
        if (tableId) body.table_id = tableId;
        if (typeof showLoading === 'function') showLoading();
        try {
            const result = await fetch(`${api}/probe/table-level/tasks`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            }).then((r) => r.json());
            if (result.code !== 200) return note(result.message || '创建任务失败', 'error');
            note('表级探查任务创建成功', 'success');
            window.loadTableLevelTaskStatus();
            setTimeout(() => window.loadTableLevelReport(1), 1000);
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadTableLevelTaskStatus = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const container = document.getElementById('tlTaskStatus');
        if (!container) return;
        if (!sourceId) {
            container.innerHTML = '<span class="status-tag info">请选择任务数据源后查看状态</span>';
            return;
        }
        try {
            const result = await fetch(`${api}/probe/table-level/tasks?source_id=${encodeURIComponent(sourceId)}&page=1&per_page=3`).then((r) => r.json());
            const items = result.code === 200 && Array.isArray(result.data?.items) ? result.data.items : [];
            if (!items.length) {
                container.innerHTML = '<span class="status-tag info">当前数据源暂无表级任务</span>';
                return;
            }
            const latest = items[0];
            container.innerHTML = `<span class="status-tag info">最近任务：${esc(txt(latest.task_id))} / ${esc(txt(latest.status))}</span>`;
        } catch (err) {
            container.innerHTML = `<span class="status-tag danger">状态加载失败: ${esc(err.message)}</span>`;
        }
    };

    window.tlBuildReportQuery = function (page) {
        const q = new URLSearchParams();
        q.set('page', String(page || 1));
        q.set('per_page', String(parseInt(document.getElementById('tlPerPage')?.value || '50', 10) || 50));
        const sourceId = document.getElementById('tlReportSourceSelect')?.value || '';
        const keyword = (document.getElementById('tlTableKeyword')?.value || '').trim();
        const tableType = document.getElementById('tlTableType')?.value || '';
        if (sourceId) q.set('source_id', sourceId);
        if (keyword) q.set('table_keyword', keyword);
        if (tableType) q.set('table_type', tableType);
        return q;
    };

    window.resetTableLevelFilters = function () {
        ['tlReportSourceSelect', 'tlTableKeyword', 'tlTableType'].forEach((id) => {
            const el = document.getElementById(id);
            if (el) el.value = '';
        });
        window.loadTableLevelReport(1);
    };

    window.downloadTableLevelReportExcel = function () {
        const q = window.tlBuildReportQuery(1);
        q.delete('page');
        q.delete('per_page');
        window.open(`${api}/probe/table-level-report/export?${q.toString()}`, '_blank');
    };

    window.renderTableLevelReport = function (data) {
        const container = document.getElementById('tlReportContainer');
        const pagination = document.getElementById('tlReportPagination');
        if (!container) return;
        const items = Array.isArray(data?.items) ? data.items : [];
        const total = num(data?.total, 0);
        const page = num(data?.page, 1);
        const pages = num(data?.pages, 0);
        const perPage = num(data?.per_page, 50);

        if (!items.length) {
            container.innerHTML = '<div class="empty-state"><p>暂无表级探查结果</p></div>';
            if (pagination) pagination.innerHTML = '';
            return;
        }

        const rowsHtml = items.map((row) => {
            const avgInc = row.avg_daily_increment_7d;
            const avgIncText = (avgInc === null || avgInc === undefined) ? '-' : fmtNum(avgInc);
            return `
                <tr>
                    <td>${esc(txt(row.table_name))}</td>
                    <td>${esc(txt(row.table_name_cn))}</td>
                    <td>${typeTag(row)}</td>
                    <td>${fmtNum(row.row_count || 0)}</td>
                    <td>${fmtList(row.physical_primary_keys)}</td>
                    <td>${fmtList(row.logical_primary_keys)}</td>
                    <td>${esc(txt(row.time_increment_field))}</td>
                    <td>${esc(txt(row.time_increment_min))}</td>
                    <td>${esc(txt(row.time_increment_max))}</td>
                    <td>${avgIncText}</td>
                    <td>${metricLink(row, 'sensitive_field_count', row.sensitive_field_count)}</td>
                    <td>${metricLink(row, 'high_completeness_fields', row.high_completeness_fields)}</td>
                    <td>${metricLink(row, 'mid_completeness_fields', row.mid_completeness_fields)}</td>
                    <td>${metricLink(row, 'low_completeness_fields', row.low_completeness_fields)}</td>
                    <td>${metricLink(row, 'code_field_count', row.code_field_count)}</td>
                    <td>${metricLink(row, 'suspect_field_count', row.suspect_field_count)}</td>
                    <td>${metricLink(row, 'non_code_field_count', row.non_code_field_count)}</td>
                    <td>${rateBar(row.avg_standard_match_rate)}</td>
                    <td>${esc(txt(row.aggregated_at))}</td>
                </tr>
            `;
        }).join('');

        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left"><span class="pagination-info">表级探查报告</span></div>
                <div class="toolbar-right">
                    <span class="pagination-info">共 ${total} 条</span>
                    <select id="tlPerPage" class="per-page-select" onchange="loadTableLevelReport(1)">
                        <option value="20" ${perPage === 20 ? 'selected' : ''}>20条/页</option>
                        <option value="50" ${perPage === 50 ? 'selected' : ''}>50条/页</option>
                        <option value="100" ${perPage === 100 ? 'selected' : ''}>100条/页</option>
                        <option value="200" ${perPage === 200 ? 'selected' : ''}>200条/页</option>
                    </select>
                </div>
            </div>
            <div class="data-table-responsive tl-report-wrapper">
                <table class="data-table tl-report-table">
                    <thead>
                        <tr>
                            <th>表名</th>
                            <th>表中文名</th>
                            <th>表类型</th>
                            <th>总行数</th>
                            <th>物理主键</th>
                            <th>逻辑主键</th>
                            <th>时间增量字段</th>
                            <th>时间增量最小日期</th>
                            <th>时间增量最大日期</th>
                            <th>近7日日均增量</th>
                            <th>敏感字段数</th>
                            <th>高完整度字段数</th>
                            <th>中完整度字段数</th>
                            <th>低完整度字段数</th>
                            <th>代码字段数</th>
                            <th>疑似代码字段数</th>
                            <th>非代码字段数</th>
                            <th>平均标准匹配率</th>
                            <th>聚合时间</th>
                        </tr>
                    </thead>
                    <tbody>${rowsHtml}</tbody>
                </table>
            </div>
        `;

        if (pagination) {
            pagination.innerHTML = pages > 0 ? `
                <button class="btn btn-secondary" onclick="loadTableLevelReport(1)" ${page <= 1 ? 'disabled' : ''}>首页</button>
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${page - 1})" ${page <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${page} / ${pages} 页</span>
                ${pager(page, pages, 'loadTableLevelReport')}
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${page + 1})" ${page >= pages ? 'disabled' : ''}>下一页</button>
                <button class="btn btn-secondary" onclick="loadTableLevelReport(${pages})" ${page >= pages ? 'disabled' : ''}>末页</button>
            ` : '';
        }
    };

    window.loadTableLevelReport = async function (page) {
        const container = document.getElementById('tlReportContainer');
        if (container) container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
        try {
            const q = window.tlBuildReportQuery(page || 1);
            const result = await fetch(`${api}/probe/table-level-report?${q.toString()}`).then((r) => r.json());
            if (result.code !== 200) {
                if (container) container.innerHTML = `<div class="error-state"><p>${esc(result.message || '加载失败')}</p></div>`;
                return;
            }
            window.renderTableLevelReport(result.data || {});
        } catch (err) {
            if (container) container.innerHTML = `<div class="error-state"><p>加载失败: ${esc(err.message)}</p></div>`;
        }
    };

    window.loadTableLevelProbePage = function (container, pageId) {
        if (!pageId) pageId = 'table-level-probe';
        container.innerHTML = `
            <div class="page-header"><h2>表级数据探查</h2></div>
            <div class="card">
                <div class="card-body">
                    <div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">创建探查任务</h3></div>
                    <div class="filter-bar">
                        <select id="tlTaskSourceSelect" onchange="loadTableLevelTables(); loadTableLevelTaskStatus();">
                            <option value="">选择任务数据源</option>
                        </select>
                        <select id="tlTaskTableSelect">
                            <option value="">全部数据表</option>
                        </select>
                        <button class="btn btn-primary" onclick="createTableLevelProbeTask()"><i class="fas fa-play"></i> 创建表级探查任务</button>
                    </div>
                    <div id="tlTaskStatus"></div>
                </div>
            </div>
            <div class="card">
                <div class="card-body">
                    <div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">表级探查报告</h3></div>
                    <div class="filter-bar">
                        <select id="tlReportSourceSelect" onchange="loadTableLevelReport(1)">
                            <option value="">筛选数据源（全部）</option>
                        </select>
                        <input type="text" id="tlTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadTableLevelReport(1)">
                        <select id="tlTableType" onchange="loadTableLevelReport(1)">
                            <option value="">表类型（全部）</option>
                            <option value="FACT">事实表</option>
                            <option value="DIM">维表</option>
                        </select>
                        <button class="btn btn-secondary" onclick="loadTableLevelReport(1)"><i class="fas fa-search"></i> 查询</button>
                        <button class="btn btn-secondary" onclick="resetTableLevelFilters()"><i class="fas fa-undo"></i> 重置</button>
                        <button class="btn btn-primary" onclick="downloadTableLevelReportExcel()"><i class="fas fa-file-excel"></i> 下载Excel</button>
                    </div>
                    <div id="tlReportContainer" class="data-list"></div>
                    <div id="tlReportPagination" class="pagination" style="margin-top:12px;"></div>
                </div>
            </div>
        `;
        if (typeof pageContents === 'object' && pageContents) pageContents[pageId] = container.innerHTML;
        if (typeof loadSourceOptions === 'function') {
            loadSourceOptions('tlTaskSourceSelect');
            loadSourceOptions('tlReportSourceSelect');
        }
        window.loadTableLevelTaskStatus();
        window.loadTableLevelReport(1);
    };
})();

// === Absolute Tail Patch (2026-04-01): appended by Add-Content to guarantee last-wins ===
(function () {
    if (window.__jsAbsoluteTailPatch20260401) return;
    window.__jsAbsoluteTailPatch20260401 = true;

    const API = (typeof API_BASE === 'string' && API_BASE) ? API_BASE : '/api/v1';
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
    const num = (v, d = 0) => Number.isFinite(Number(v)) ? Number(v) : d;
    const note = (m, t = 'info') => (typeof showNotification === 'function' ? showNotification(m, t) : console.log(t, m));
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : String(num(v, 0)));

    if (typeof window.cpEscapeHtml !== 'function') window.cpEscapeHtml = esc;
    window.__ddAppOverridesLoaded = true;

    function renderTrendSparkline(points) {
        const arr = Array.isArray(points) ? points : [];
        if (!arr.length) return '';
        const values = arr.map((p) => num((typeof p === 'object') ? p.count : p));
        if (!values.length) return '';
        const w = 110;
        const h = 24;
        const minV = Math.min(...values);
        const maxV = Math.max(...values);
        const span = Math.max(1, maxV - minV);
        const step = values.length > 1 ? w / (values.length - 1) : w;
        const d = values.map((v, i) => {
            const x = i * step;
            const y = h - ((v - minV) / span) * h;
            return `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
        const last = values[values.length - 1];
        const tip = arr.map((p, i) => `${txt(p?.date, `D${i + 1}`)}: ${fmtNum(values[i])}`).join(' | ');
        return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="近7日增量趋势" title="${esc(tip)}" style="display:block;"><path d="${d}" fill="none" stroke="#43a047" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"></path><circle cx="${w}" cy="${(h - ((last - minV) / span) * h).toFixed(1)}" r="2.2" fill="#2e7d32"></circle></svg>`;
    }

    function percentBar(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return '-';
        const safe = Math.max(0, Math.min(100, n));
        return `<div class="data-bar-container"><div class="data-bar-fill" style="width:${safe}%;"></div><span class="data-bar-value">${safe.toFixed(2)}%</span></div>`;
    }

    function translateSensitiveType(v) {
        const code = String(v || '').toUpperCase();
        return ({
            PHONE: '手机号',
            MOBILE: '手机号',
            EMAIL: '邮箱',
            ID_CARD: '身份证号',
            BANK_CARD: '银行卡号',
            PERCENTAGE: '百分比',
            NAME: '姓名',
            ADDRESS: '地址',
            BIRTHDAY: '生日'
        }[code] || txt(v));
    }

    function translateSensitiveLevel(v) {
        const code = String(v || '').toUpperCase();
        return ({ EXTREME_HIGH: '极高', HIGH: '高', MEDIUM: '中', LOW: '低', EXTREME_LOW: '极低' }[code] || txt(v));
    }

    function translateProbeResult(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getProbeResultName === 'function') return getProbeResultName(code);
        return ({ CODE_FIELD: '代码字段', SUSPECT_CODE_FIELD: '疑似代码字段', NOT_CODE_FIELD: '非代码字段' }[code] || txt(v));
    }

    function translateResultSubType(v) {
        const code = String(v || '').toUpperCase();
        if (typeof getResultSubTypeName === 'function') return getResultSubTypeName(code);
        return txt(v);
    }

    function cellHtml(key, value) {
        if (value === null || value === undefined || value === '') return '-';
        if (key === 'match_rate' || key === 'completeness_rate' || key === 'uniqueness_rate') return percentBar(value);
        if (key === 'score') {
            const n = Number(value);
            return Number.isFinite(n) ? n.toFixed(2) : esc(txt(value));
        }
        if (key === 'total_count' || key === 'null_count' || key === 'enum_count') return esc(fmtNum(value));
        if (key === 'sensitive_type') return esc(translateSensitiveType(value));
        if (key === 'sensitive_level') return esc(translateSensitiveLevel(value));
        if (key === 'probe_result') {
            const code = String(value || '').toUpperCase();
            return `<span class="result-badge result-${esc(code)}">${esc(translateProbeResult(value))}</span>`;
        }
        if (key === 'standard_code_match') {
            if (!value || typeof value !== 'object') return '<span style="color:#8c8c8c;">-</span>';
            const matched = !!value.matched && !!value.matched_table;
            if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
            const rate = Number(value.match_rate || 0);
            const rateText = Number.isFinite(rate) ? `${rate.toFixed(2)}%` : '-';
            return `${esc(txt(value.matched_table))}(${rateText})`;
        }
        if (key === 'result_sub_type') return esc(translateResultSubType(value));
        return esc(txt(value));
    }

    function metricTitle(metric) {
        return ({
            sensitive_field_count: '敏感字段明细',
            high_completeness_fields: '高完整度字段明细',
            mid_completeness_fields: '中完整度字段明细',
            low_completeness_fields: '低完整度字段明细',
            code_field_count: '代码字段明细',
            suspect_field_count: '疑似代码字段明细',
            non_code_field_count: '非代码字段明细',
            logical_foreign_key_count: '逻辑外键字段明细'
        }[metric] || '字段明细');
    }

    function metricCols(metric) {
        if (metric === 'sensitive_field_count') {
            return ['field_name', 'sensitive_type', 'sensitive_level', 'score', 'match_rate', 'detection_time'];
        }
        if (metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') {
            return ['field_name', 'completeness_rate', 'uniqueness_rate', 'total_count', 'null_count', 'check_time'];
        }
        return ['field_name', 'field_name_cn', 'probe_result', 'result_sub_type', 'enum_count', 'standard_code_match', 'probed_at'];
    }

    function metricColLabel(metric, key) {
        const common = { field_name: '字段名', field_name_cn: '字段中文名' };
        const sensitive = { sensitive_type: '敏感类型', sensitive_level: '敏感等级', score: '得分', match_rate: '匹配率', detection_time: '检测时间' };
        const quality = { completeness_rate: '完整率', uniqueness_rate: '唯一率', total_count: '总行数', null_count: '空值行数', check_time: '检测时间' };
        const code = { probe_result: '判定结果', result_sub_type: '子类型', enum_count: '枚举值数', standard_code_match: '标准匹配', probed_at: '检测时间' };
        const dict = (metric === 'sensitive_field_count') ? sensitive : ((metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') ? quality : code);
        return dict[key] || common[key] || key;
    }

    window.__tlDoOpen = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) {
            note('明细查询参数不完整', 'warning');
            return;
        }

        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (tableName) q.set('table_name', tableName);
        q.set('metric', metric);

        if (typeof showLoading === 'function') showLoading();
        try {
            const res = await fetch(`${API}/probe/table-level-report/drilldown?${q.toString()}`).then((r) => r.json());
            if (res.code !== 200) {
                note(res.message || '加载明细失败', 'error');
                return;
            }
            const rows = Array.isArray(res.data) ? res.data : [];
            const title = `${metricTitle(metric)} - ${tableName || tableId || '-'}`;
            if (!rows.length) {
                if (typeof showModal === 'function') showModal(title, '<div class="empty-state"><p>暂无明细数据</p></div>');
                return;
            }
            const keys = Object.keys(rows[0] || {});
            const preferred = metricCols(metric);
            const cols = preferred.filter((k) => keys.includes(k)).concat(keys.filter((k) => !preferred.includes(k)));
            const html = `
                <div class="data-table-responsive" style="max-height:560px;">
                    <table class="data-table">
                        <thead><tr>${cols.map((k) => `<th>${esc(metricColLabel(metric, k))}</th>`).join('')}</tr></thead>
                        <tbody>${rows.map((r) => `<tr>${cols.map((k) => `<td>${cellHtml(k, r[k])}</td>`).join('')}</tr>`).join('')}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') showModal(title, html);
        } catch (err) {
            note(`加载明细失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.openTableLevelDrilldown = window.__tlDoOpen;
    window.__tlOpenFromPayload = function (payload, metric) {
        try {
            const obj = JSON.parse(decodeURIComponent(payload || '') || '{}');
            return window.__tlDoOpen(obj.s || '', obj.t || '', obj.n || '', metric);
        } catch (err) {
            note(`打开明细失败: ${err.message}`, 'error');
        }
    };

    function patchRender() {
        const rawRender = window.renderTableLevelReport;
        if (typeof rawRender !== 'function' || rawRender.__tlPatchedByAbsoluteTail) return;

        const wrapped = function (data) {
            rawRender(data);
            try {
                const rows = Array.isArray(data?.items) ? data.items : [];
                const tableEl = document.querySelector('#tlReportContainer .tl-report-table');
                if (!tableEl) return;
                const headRow = tableEl.querySelector('thead tr');

                if (headRow && !headRow.querySelector('th.tl-logical-fk-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-logical-fk-col';
                    th.textContent = '逻辑外键字段数';
                    headRow.insertBefore(th, headRow.children[6] || null);
                }
                if (headRow && !headRow.querySelector('th.tl-trend-col')) {
                    const th = document.createElement('th');
                    th.className = 'tl-trend-col';
                    th.textContent = '近7日增量趋势';
                    headRow.insertBefore(th, headRow.children[11] || null);
                }

                const trs = tableEl.querySelectorAll('tbody tr');
                const hasFkCol = !!(headRow && headRow.querySelector('th.tl-logical-fk-col'));
                const hasTrendCol = !!(headRow && headRow.querySelector('th.tl-trend-col'));
                const baseOffset = (hasFkCol ? 1 : 0) + (hasTrendCol ? 1 : 0);
                const metricIdx = [
                    ['sensitive_field_count', 10 + baseOffset],
                    ['high_completeness_fields', 11 + baseOffset],
                    ['mid_completeness_fields', 12 + baseOffset],
                    ['low_completeness_fields', 13 + baseOffset],
                    ['code_field_count', 14 + baseOffset],
                    ['suspect_field_count', 15 + baseOffset],
                    ['non_code_field_count', 16 + baseOffset]
                ];

                trs.forEach((tr, i) => {
                    const row = rows[i] || {};
                    const payload = encodeURIComponent(JSON.stringify({
                        s: txt(row.source_id, ''),
                        t: txt(row.table_id, ''),
                        n: txt(row.table_name, '')
                    }));

                    if (hasFkCol) {
                        let fkTd = tr.querySelector('td.tl-logical-fk-col');
                        if (!fkTd) {
                            fkTd = document.createElement('td');
                            fkTd.className = 'tl-logical-fk-col';
                            tr.insertBefore(fkTd, tr.children[6] || null);
                        }
                        fkTd.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','logical_foreign_key_count')">${fmtNum(row.logical_foreign_key_count || 0)}</a>`;
                    }

                    if (hasTrendCol) {
                        let trendTd = tr.querySelector('td.tl-trend-col');
                        if (!trendTd) {
                            trendTd = document.createElement('td');
                            trendTd.className = 'tl-trend-col';
                            tr.insertBefore(trendTd, tr.children[11] || null);
                        }
                        trendTd.innerHTML = renderTrendSparkline(row.daily_increment_trend_7d) || '<span style="color:#8c8c8c;">-</span>';
                    }

                    metricIdx.forEach(([metric, idx]) => {
                        const td = tr.cells[idx];
                        if (!td) return;
                        td.innerHTML = `<a href="javascript:void(0)" class="cp-link" onclick="window.__tlOpenFromPayload('${payload}','${metric}')">${fmtNum(row[metric] || 0)}</a>`;
                    });
                });
            } catch (err) {
                console.warn('absolute tail patch render failed:', err);
            }
        };

        wrapped.__tlPatchedByAbsoluteTail = true;
        window.renderTableLevelReport = wrapped;
    }

    async function fetchTaskTables(sourceId) {
        if (!sourceId) return [];
        try {
            const result = await fetch(`${API}/datasources/${encodeURIComponent(sourceId)}/tables`).then((r) => r.json());
            if (result.code !== 200) return [];
            if (Array.isArray(result.data)) return result.data;
            if (Array.isArray(result.data?.items)) return result.data.items;
            return [];
        } catch (_) {
            return [];
        }
    }

    const getTaskSchema = (row) => txt(row.database_name || row.schema_name || 'public', 'public');
    const getTaskTableId = (row) => txt(row.table_id || row.id || '', '');

    function ensureTaskSchemaSelect() {
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!tableSel) return null;
        let schemaSel = document.getElementById('tlTaskSchemaSelect');
        if (!schemaSel) {
            schemaSel = document.createElement('select');
            schemaSel.id = 'tlTaskSchemaSelect';
            schemaSel.innerHTML = '<option value="">全部Schema</option>';
            schemaSel.addEventListener('change', () => window.filterTableLevelTaskTablesBySchema?.());
            tableSel.parentNode?.insertBefore(schemaSel, tableSel);
        }
        return schemaSel;
    }

    function fillTaskSchemaOptions(tables) {
        const schemaSel = ensureTaskSchemaSelect();
        if (!schemaSel) return;
        const current = schemaSel.value || '';
        const schemaSet = new Set();
        tables.forEach((x) => schemaSet.add(getTaskSchema(x)));
        const schemas = Array.from(schemaSet).sort((a, b) => a.localeCompare(b));
        schemaSel.innerHTML = '<option value="">全部Schema</option>' + schemas.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
        if (current && schemas.includes(current)) schemaSel.value = current;
    }

    function fillTaskTableOptions(tables, schema) {
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (!tableSel) return;
        const current = tableSel.value || '';
        const rows = schema ? tables.filter((x) => getTaskSchema(x) === schema) : tables;
        tableSel.innerHTML = '<option value="">全部数据表</option>' + rows.map((x) => {
            const tableId = getTaskTableId(x);
            if (!tableId) return '';
            const tableName = txt(x.table_name, '');
            const tableCn = txt(x.table_name_cn, '');
            const schemaName = getTaskSchema(x);
            const label = tableCn !== '-' && tableCn ? `${schemaName}.${tableName} (${tableCn})` : `${schemaName}.${tableName}`;
            return `<option value="${esc(tableId)}">${esc(label)}</option>`;
        }).filter(Boolean).join('');
        if (current && Array.from(tableSel.options).some((o) => o.value === current)) tableSel.value = current;
    }

    window.filterTableLevelTaskTablesBySchema = function () {
        const all = Array.isArray(window.__tlTaskTablesCache) ? window.__tlTaskTablesCache : [];
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(all, schema);
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (tableSel) tableSel.innerHTML = '<option value="">全部数据表</option>';
        const schemaSel = ensureTaskSchemaSelect();
        if (schemaSel) schemaSel.innerHTML = '<option value="">全部Schema</option>';
        if (!sourceId) {
            window.__tlTaskTablesCache = [];
            return;
        }
        const tables = await fetchTaskTables(sourceId);
        window.__tlTaskTablesCache = tables;
        fillTaskSchemaOptions(tables);
        fillTaskTableOptions(tables, document.getElementById('tlTaskSchemaSelect')?.value || '');
    };

    function patchTaskArea() {
        ensureTaskSchemaSelect();
        const sourceSel = document.getElementById('tlTaskSourceSelect');
        if (sourceSel && !sourceSel.__tlTaskBindPatchedByAbsoluteTail) {
            sourceSel.__tlTaskBindPatchedByAbsoluteTail = true;
            sourceSel.addEventListener('change', () => window.loadTableLevelTables?.());
        }
    }

    function patchLoadPage() {
        const raw = window.loadTableLevelProbePage;
        if (typeof raw !== 'function' || raw.__tlTaskPatchedByAbsoluteTail) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            patchTaskArea();
            setTimeout(() => patchTaskArea(), 0);
            setTimeout(() => window.loadTableLevelTables?.(), 0);
        };
        wrapped.__tlTaskPatchedByAbsoluteTail = true;
        window.loadTableLevelProbePage = wrapped;
    }

    function patchProbeTaskTypeName() {
        if (window.__probeTaskTypeNamePatchedByAbsoluteTail) return;
        const raw = (typeof window.getTaskTypeName === 'function') ? window.getTaskTypeName : null;
        window.getTaskTypeName = function (type) {
            const code = String(type || '').toLowerCase();
            if (code === 'table_level' || code === 'task_level') return '表级数据探查';
            return raw ? raw(type) : (type || '-');
        };
        window.__probeTaskTypeNamePatchedByAbsoluteTail = true;
    }

    function ensureProbeTaskTypeFilterOption() {
        const sel = document.getElementById('taskTypeFilter');
        if (!sel) return;
        if (sel.querySelector('option[value="table_level"]')) return;
        const opt = document.createElement('option');
        opt.value = 'table_level';
        opt.textContent = '表级数据探查';
        sel.appendChild(opt);
    }

    function patchProbeTasksPageRender() {
        const raw = window.loadProbeTasksPage;
        if (typeof raw !== 'function' || raw.__probeTaskTypeFilterPatchedByAbsoluteTail) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureProbeTaskTypeFilterOption, 0);
            setTimeout(ensureProbeTaskTypeFilterOption, 300);
        };
        wrapped.__probeTaskTypeFilterPatchedByAbsoluteTail = true;
        window.loadProbeTasksPage = wrapped;
    }

    function patchLogicalForeignSubtypeName() {
        if (window.__patchLogicalForeignSubtypeNameByAbsoluteTail) return;
        const raw = (typeof window.getResultSubTypeName === 'function') ? window.getResultSubTypeName : null;
        window.getResultSubTypeName = function (subType) {
            const code = String(subType || '').toUpperCase();
            const map = {
                STANDARD_CODE: '标准代码',
                HIGH_ENUM_CODE: '高枚举代码',
                TRANSLATED_CODE: '翻译后代码',
                FLAG_FIELD: '标识字段',
                DATE_TIME_FIELD: '日期时间字段',
                TIME_INCREMENT_FIELD: '时间增量字段',
                SEQUENCE_FIELD: '序号字段',
                UNIQUE_VALUE_FIELD: '唯一值字段',
                LOGICAL_PRIMARY_KEY_FIELD: '逻辑主键字段',
                LOGICAL_FOREIGN_KEY_FIELD: '逻辑外键字段',
                FREE_TEXT_FIELD: '自由文本',
                MIXED_FIELD: '混合类型',
                EMPTY_FIELD: '空字段',
                UNKNOWN: '未知类型'
            };
            if (map[code]) return map[code];
            return raw ? raw(subType) : (subType || '-');
        };
        window.__patchLogicalForeignSubtypeNameByAbsoluteTail = true;
    }

    function ensureLogicalForeignSubtypeOption() {
        const subtypeSel = document.getElementById('cfFilterResultSubType');
        if (!subtypeSel) return;
        if (subtypeSel.querySelector('option[value="LOGICAL_FOREIGN_KEY_FIELD"]')) return;
        const opt = document.createElement('option');
        opt.value = 'LOGICAL_FOREIGN_KEY_FIELD';
        opt.textContent = '逻辑外键字段';
        subtypeSel.appendChild(opt);
    }

    function patchCodeFieldPageRender() {
        const raw = window.loadCodeFieldProbePage;
        if (typeof raw !== 'function' || raw.__logicalFkSubtypePatchedByAbsoluteTail) return;
        const wrapped = function (...args) {
            raw.apply(this, args);
            setTimeout(ensureLogicalForeignSubtypeOption, 0);
            setTimeout(ensureLogicalForeignSubtypeOption, 300);
        };
        wrapped.__logicalFkSubtypePatchedByAbsoluteTail = true;
        window.loadCodeFieldProbePage = wrapped;
    }

    function applyAll() {
        patchRender();
        patchTaskArea();
        patchLoadPage();
        patchProbeTaskTypeName();
        patchProbeTasksPageRender();
        ensureProbeTaskTypeFilterOption();
        patchLogicalForeignSubtypeName();
        ensureLogicalForeignSubtypeOption();
        patchCodeFieldPageRender();

        window.getCFJudgmentTooltipText = function () {
            return [
                '判定结果规则（定量）：',
                '输入：a=交集数，b=标准代码数，c=字段去重数，table_row_count=数据表总行数。',
                '基础规则：按数据类型/枚举/格式判定。',
                '时间增量字段子类型：仅当字段为日期时间类型，且 c=total_count 且 c=table_row_count 且 c>1。',
                '覆盖1：a=c 且 c>=50 -> 代码字段。',
                '覆盖2：enum_count>=100 且 (c-a)/b>=20% -> 非代码字段。'
            ].join('\n');
        };
    }

    applyAll();
    setTimeout(applyAll, 0);
    setTimeout(applyAll, 300);
    setTimeout(applyAll, 1000);
})();
