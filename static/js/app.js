const API_BASE = '/api/v1';
let openTabs = [];
let activeTab = null;
let pageContents = {};
let pageStates = {};
let pageFirstLoaded = {};
let uiEnhancementQueued = false;
const APP_AUTH_CONFIG = (typeof window !== 'undefined' && window.__APP_AUTH_CONFIG) ? window.__APP_AUTH_CONFIG : {};

const AUTH_STORAGE_KEY = 'dd_auth_state_v1';
const AUTH_REFRESH_PATH = `${API_BASE}/auth/refresh`;
const AUTH_LOGIN_PATH = `${API_BASE}/auth/login`;
const AUTH_ME_PATH = `${API_BASE}/auth/me`;
let authRefreshPromise = null;
const DB_SOURCE_TYPES = ['POSTGRESQL', 'MYSQL', 'ORACLE', 'KINGBASE', 'DAMENG'];

function parseTableFilterTokens(text) {
    const raw = String(text || '').trim();
    if (!raw) return [];
    return raw.split(/[\r\n,;]+/).map((part) => part.trim()).filter(Boolean);
}

function getCompactMultiOptionSearchFields(option) {
    const text = String(option.textContent || '').trim();
    const textLower = text.toLowerCase();
    let tableName = String(option.dataset?.tableName || '').trim();
    if (!tableName && text) {
        const main = text.split(' (')[0].trim();
        tableName = main.includes('.') ? main.split('.').pop() : main;
    }
    return {
        textLower,
        tableNameLower: tableName.toLowerCase(),
        fullNameLower: text.split(' (')[0].trim().toLowerCase()
    };
}

function compactMultiOptionMatchesTokens(option, tokens) {
    const value = String(option.value || '');
    if (!value) return true;
    if (!tokens.length) return true;

    const normalizedTokens = tokens.map((token) => String(token).toLowerCase());
    const { textLower, tableNameLower, fullNameLower } = getCompactMultiOptionSearchFields(option);

    if (normalizedTokens.length === 1) {
        return textLower.includes(normalizedTokens[0]);
    }

    return normalizedTokens.some((token) => tableNameLower === token || fullNameLower === token);
}

function isStrictAuthMode() {
    if (APP_AUTH_CONFIG && Object.prototype.hasOwnProperty.call(APP_AUTH_CONFIG, 'enforce_existing_apis')) {
        return String(APP_AUTH_CONFIG.enforce_existing_apis) === 'true' || APP_AUTH_CONFIG.enforce_existing_apis === true;
    }
    return true;
}

function getAuthState() {
    try {
        const raw = localStorage.getItem(AUTH_STORAGE_KEY);
        if (!raw) return { access_token: '', refresh_token: '', user: null };
        const parsed = JSON.parse(raw);
        return {
            access_token: String(parsed?.access_token || ''),
            refresh_token: String(parsed?.refresh_token || ''),
            user: parsed?.user || null
        };
    } catch (err) {
        return { access_token: '', refresh_token: '', user: null };
    }
}

function setAuthState(nextState) {
    const state = {
        access_token: String(nextState?.access_token || ''),
        refresh_token: String(nextState?.refresh_token || ''),
        user: nextState?.user || null
    };
    try {
        localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(state));
    } catch (err) {
        // ignore storage exceptions (e.g., disabled private storage)
    }
    renderCurrentUser();
    refreshAuthButtons();
    refreshSystemMenuVisibility();
}

function clearAuthState() {
    try {
        localStorage.removeItem(AUTH_STORAGE_KEY);
    } catch (err) {
        // ignore storage exceptions (e.g., disabled private storage)
    }
    renderCurrentUser();
    refreshAuthButtons();
    refreshSystemMenuVisibility();
}

function getAccessToken() {
    return getAuthState().access_token;
}

function getRefreshToken() {
    return getAuthState().refresh_token;
}

function renderCurrentUser() {
    const state = getAuthState();
    const name = state?.user?.display_name || state?.user?.username || '管理员';
    const textNode = document.querySelector('.header-right .user-info span');
    if (textNode) textNode.textContent = name;
}

async function refreshAuthTokens(nativeFetch) {
    if (authRefreshPromise) return authRefreshPromise;
    const refreshToken = getRefreshToken();
    if (!refreshToken) return false;

    authRefreshPromise = (async () => {
        try {
            const response = await nativeFetch(AUTH_REFRESH_PATH, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ refresh_token: refreshToken })
            });
            if (!response.ok) {
                clearAuthState();
                return false;
            }
            const payload = await response.json().catch(() => ({}));
            const data = payload?.data || {};
            if (!data?.access_token || !data?.refresh_token) {
                clearAuthState();
                return false;
            }
            setAuthState({
                access_token: data.access_token,
                refresh_token: data.refresh_token,
                user: data.user || getAuthState().user
            });
            return true;
        } catch (err) {
            clearAuthState();
            return false;
        } finally {
            authRefreshPromise = null;
        }
    })();

    return authRefreshPromise;
}

function isAuthEndpoint(url) {
    const u = String(url || '');
    return u.includes('/api/v1/auth/login') || u.includes('/api/v1/auth/refresh');
}

if (typeof window !== 'undefined' && typeof window.fetch === 'function' && !window.__authFetchPatched) {
    const nativeFetch = window.fetch.bind(window);
    window.fetch = async function authFetch(input, init = {}) {
        const requestIsString = typeof input === 'string';
        const requestUrl = requestIsString ? input : String(input?.url || '');
        const retryMarked = Boolean(init && init.__authRetried);

        const headers = new Headers(init?.headers || {});
        const accessToken = getAccessToken();
        if (accessToken && !headers.has('Authorization') && !isAuthEndpoint(requestUrl)) {
            headers.set('Authorization', `Bearer ${accessToken}`);
        }

        const requestInit = { ...init, headers };
        const response = await nativeFetch(input, requestInit);
        if (response.status !== 401 || retryMarked || isAuthEndpoint(requestUrl) || !requestIsString) {
            return response;
        }

        const refreshed = await refreshAuthTokens(nativeFetch);
        if (!refreshed) return response;

        const retryHeaders = new Headers(init?.headers || {});
        const nextAccessToken = getAccessToken();
        if (nextAccessToken && !retryHeaders.has('Authorization')) {
            retryHeaders.set('Authorization', `Bearer ${nextAccessToken}`);
        }
        return nativeFetch(input, { ...init, __authRetried: true, headers: retryHeaders });
    };
    window.__authFetchPatched = true;
}

window.AuthManager = {
    getState: () => getAuthState(),
    isLoggedIn: () => Boolean(getAccessToken()),
    clear: () => clearAuthState(),
    login: async (username, password) => {
        if (!username || !password) throw new Error('username and password are required');
        const response = await fetch(AUTH_LOGIN_PATH, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok || payload?.code !== 200) {
            throw new Error(payload?.message || 'login failed');
        }
        const data = payload?.data || {};
        setAuthState({
            access_token: data.access_token || '',
            refresh_token: data.refresh_token || '',
            user: data.user || null
        });
        return payload;
    },
    logout: async () => {
        try {
            await fetch(`${API_BASE}/auth/logout`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ refresh_token: getRefreshToken() })
            });
        } catch (err) {
            // ignore logout transport errors and clear local token anyway
        } finally {
            clearAuthState();
        }
    },
    me: async () => {
        const response = await fetch(AUTH_ME_PATH);
        const payload = await response.json().catch(() => ({}));
        if (response.ok && payload?.code === 200 && payload?.data) {
            const state = getAuthState();
            setAuthState({ ...state, user: payload.data });
            return payload.data;
        }
        return null;
    }
};

window.__aiAskState = {
    sessions: [],
    skills: [],
    currentSessionId: '',
    currentSessionDetail: null,
    currentSourceId: '',
    templates: [],
    history: null,
    pendingAttachments: [],
    activeTaskPollingKey: '',
    streamSending: false,
    streamTaskId: '',
    streamAssistantMessageId: '',
    streamSessionId: '',
    streamAbortController: null,
    streamUserStopped: false,
    streamDraftText: '',
    streamDraftReasoning: '',
    streamThinkingCollapsed: false,
    streamDraftUpdatedAt: '',
    streamRenderPending: false,
    streamBlockSigs: [],
    streamBlockSessionId: '',
    streamBlockTextSig: '',
    mainFullscreen: false,
    sessionsCollapsed: false,
    previewCollapsed: false,
    agentPromptInventory: null,
    agentPromptList: [],
    currentAgentPrompt: null,
    agentPromptSelectedRef: '',
    // legacy flow state removed
    sessionFilterKeyword: '',
    sessionFilterAnalysisType: '',
    sessionFilterSourceId: '',
    sessionFilterCreatedFrom: '',
    sessionFilterCreatedTo: '',
    taskTimeline: [],
    taskTimelineByTaskId: {},
    currentTimelineTaskId: '',
    planSnapshot: [],
    retrievalSnapshot: {},
    taskPreviewRenderSeq: 0,
    skillRunKpiCache: {},
    skillRunKpiInflight: {},
    deepThinkingEnabled: true,
    reasoningCacheByResultId: {}
};

function aiAskApplyMainFullscreenState() {
    const panel = document.getElementById('aiAskMessagePanel');
    const btn = document.getElementById('aiAskMainFullscreenBtn');
    if (!panel || !btn) return;
    const isOn = Boolean(window.__aiAskState.mainFullscreen);
    panel.classList.toggle('ai-ask-message-fullscreen', isOn);
    document.body.classList.toggle('ai-ask-fullscreen-lock', isOn);
    btn.innerHTML = isOn ? '<i class="fas fa-compress"></i>' : '<i class="fas fa-expand"></i>';
    btn.title = isOn ? '退出内容全屏' : '内容全屏';
}

window.aiAskToggleMainFullscreen = function () {
    window.__aiAskState.mainFullscreen = !Boolean(window.__aiAskState.mainFullscreen);
    aiAskApplyMainFullscreenState();
};

if (typeof window !== 'undefined' && !window.__aiAskFullscreenEscBound) {
    window.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && window.__aiAskState && window.__aiAskState.mainFullscreen) {
            window.__aiAskState.mainFullscreen = false;
            aiAskApplyMainFullscreenState();
        }
    });
    window.__aiAskFullscreenEscBound = true;
}

function aiAskInitDeepThinking() {
    try {
        const stored = localStorage.getItem('aiAskDeepThinking');
        if (stored === '0' || stored === 'false') {
            window.__aiAskState.deepThinkingEnabled = false;
        } else if (stored === '1' || stored === 'true') {
            window.__aiAskState.deepThinkingEnabled = true;
        }
    } catch (err) {
        /* ignore localStorage errors */
    }
    aiAskUpdateDeepThinkingButton();
}

function aiAskUpdateDeepThinkingButton() {
    const btn = document.getElementById('aiAskDeepThinkingBtn');
    if (!btn) return;
    const on = Boolean(window.__aiAskState.deepThinkingEnabled);
    btn.classList.toggle('active', on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.title = on
        ? '深度思考已开启（模型将输出推理过程，响应可能更慢）'
        : '深度思考已关闭（更快响应，不输出推理链）';
}

window.aiAskToggleDeepThinking = function () {
    window.__aiAskState.deepThinkingEnabled = !Boolean(window.__aiAskState.deepThinkingEnabled);
    try {
        localStorage.setItem('aiAskDeepThinking', window.__aiAskState.deepThinkingEnabled ? '1' : '0');
    } catch (err) {
        /* ignore */
    }
    aiAskUpdateDeepThinkingButton();
    const on = Boolean(window.__aiAskState.deepThinkingEnabled);
    aiAskSetRuntimeHint(on ? '已开启深度思考（thinking.type=enabled）' : '已关闭深度思考（thinking.type=disabled）', 'info');
};

function aiAskAgentDebugLog(hypothesisId, location, message, data) {
    // #region agent log
    fetch('http://127.0.0.1:7374/ingest/c9855614-3dcd-4461-912a-6afdd176e262', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Debug-Session-Id': 'aee0a6' },
        body: JSON.stringify({
            sessionId: 'aee0a6',
            hypothesisId: hypothesisId,
            location: location,
            message: message,
            data: data && typeof data === 'object' ? data : {},
            timestamp: Date.now()
        })
    }).catch(() => {});
    // #endregion
}

function aiAskUpdateStreamButtons() {
    const sending = Boolean(window.__aiAskState.streamSending);
    const sendBtn = document.getElementById('aiAskSendBtn');
    const stopBtn = document.getElementById('aiAskStopBtn');
    if (sendBtn) {
        sendBtn.disabled = sending;
        sendBtn.innerHTML = sending
            ? '<i class="fas fa-spinner fa-spin"></i> 生成中...'
            : '<i class="fas fa-paper-plane"></i> 发送并分析';
    }
    if (stopBtn) {
        stopBtn.disabled = !sending;
    }
}

function aiAskScheduleRenderMessages() {
    if (window.__aiAskState.streamRenderPending) return;
    window.__aiAskState.streamRenderPending = true;
    const raf = (typeof window.requestAnimationFrame === 'function')
        ? window.requestAnimationFrame.bind(window)
        : ((fn) => window.setTimeout(fn, 16));
    raf(() => {
        window.__aiAskState.streamRenderPending = false;
        aiAskRenderMessages();
    });
}

function aiAskResetStreamingBlockState() {
    window.__aiAskState.streamBlockSigs = [];
    window.__aiAskState.streamBlockSessionId = '';
    window.__aiAskState.streamBlockTextSig = '';
}

function aiAskIsNearBottom(el, thresholdPx = 120) {
    if (!el) return true;
    const threshold = Math.max(0, Number(thresholdPx || 0));
    return (el.scrollHeight - el.scrollTop - el.clientHeight) <= threshold;
}

function aiAskEsc(value) {
    return String(value ?? '').replace(/[&<>"']/g, function (m) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m];
    });
}

function aiAskText(value, fallback = '-') {
    if (value === null || value === undefined) return fallback;
    const txt = String(value).trim();
    return txt || fallback;
}

function aiAskCountChar(input, ch) {
    const t = String(input || '');
    if (!t || !ch) return 0;
    let n = 0;
    for (let i = 0; i < t.length; i += 1) {
        if (t[i] === ch) n += 1;
    }
    return n;
}

function aiAskResolveSessionType(analysisTypeValue, skillCodeValue) {
    const analysisType = String(analysisTypeValue || '').trim().toLowerCase();
    const skillCode = String(skillCodeValue || '').trim().toLowerCase();
    if (skillCode === 'relationship') return 'relationship';
    if (analysisType === 'relation') return 'relationship';
    if (analysisType && analysisType !== 'auto') return analysisType;
    if (skillCode) return skillCode;
    return 'auto';
}

function aiAskTopRowsDetails(title, rows, renderRow, topN = 5) {
    const list = Array.isArray(rows) ? rows : [];
    if (!list.length) return '';
    const n = Math.max(1, Number(topN || 5));
    const topRows = list.slice(0, n);
    const body = topRows.map((row, idx) => `<li>${renderRow(row, idx)}</li>`).join('');
    return `
        <details style="margin:6px 0;">
            <summary>${aiAskEsc(title)}（Top ${aiAskEsc(String(topRows.length))}/${aiAskEsc(String(list.length))}）</summary>
            <ol style="margin:6px 0 0 18px;">${body}</ol>
        </details>
    `;
}

function aiAskComputeRunKpi(steps) {
    const rows = Array.isArray(steps) ? steps : [];
    const total = rows.length;
    if (!total) return { total: 0, done: 0, ratio: '-' };
    const done = rows.filter((x) => {
        const status = String(x?.status || '').trim().toUpperCase();
        return status === 'SUCCESS' || status === 'SKIPPED';
    }).length;
    const ratioNum = Math.max(0, Math.min(100, Math.round((done * 100) / total)));
    return { total, done, ratio: `${done}/${total} (${ratioNum}%)` };
}

async function aiAskBackfillTaskPreviewKpi(tasks, renderSeq) {
    const list = Array.isArray(tasks) ? tasks : [];
    const state = window.__aiAskState || {};
    const cache = (state.skillRunKpiCache && typeof state.skillRunKpiCache === 'object') ? state.skillRunKpiCache : {};
    const inflight = (state.skillRunKpiInflight && typeof state.skillRunKpiInflight === 'object') ? state.skillRunKpiInflight : {};
    state.skillRunKpiCache = cache;
    state.skillRunKpiInflight = inflight;
    const runIds = Array.from(new Set(
        list.map((x) => String(x?.skill_run_id || '').trim()).filter(Boolean)
    )).slice(0, 20);
    if (!runIds.length) return;
    const missing = runIds.filter((rid) => !cache[rid] && !inflight[rid]);
    if (!missing.length) return;

    await Promise.all(missing.map(async (rid) => {
        inflight[rid] = true;
        try {
            const data = await aiAskApi(`/ai-ask/skill-runs/${encodeURIComponent(rid)}`);
            const steps = Array.isArray(data?.steps) ? data.steps : [];
            cache[rid] = aiAskComputeRunKpi(steps);
        } catch (err) {
            cache[rid] = { total: 0, done: 0, ratio: '加载失败' };
        } finally {
            delete inflight[rid];
        }
    }));

    if (Number(state.taskPreviewRenderSeq) !== Number(renderSeq)) return;
    aiAskRenderResultPreview();
}

function aiAskBeautifyMarkdownText(rawText, options = {}) {
    const level = String(options.level || 'balanced').toLowerCase();
    const raw = String(rawText || '').replace(/\r\n/g, '\n');
    if (!raw) return '';
    const tokens = raw.split(/(```[\s\S]*?```)/g);
    const out = [];

    const beautifyNonCode = (segment) => {
        let s = String(segment || '');
        if (!s) return '';
        s = s.replace(/\u00a0/g, ' ');
        s = s.replace(/[ \t]+\n/g, '\n');
        s = s.replace(/\n{3,}/g, '\n\n');

        // Typical LLM dense markdown issues: "---##", "##1.xxx"
        s = s.replace(/---\s*(?=##)/g, '\n\n---\n\n');
        s = s.replace(/(#{2,6})\s*(\d+)\.([^\s])/g, '$1 $2. $3');
        s = s.replace(/(^|\n)(#{1,6})([^\s#])/g, '$1$2 $3');

        // If heading is glued with table content, force a line break before table starts.
        s = s.replace(/(#{1,6}[^\n|]{1,120})(\|[^|\n]+\|[^|\n]+\|)/g, '$1\n$2');

        // Densely concatenated tables often use "||" as implicit row separators.
        const lines = s.split('\n');
        const expanded = [];
        for (const line of lines) {
            let current = String(line || '');
            const tableBarThreshold = (level === 'aggressive') ? 4 : 8;
            if (/^\s*\|/.test(current) && current.includes('||') && aiAskCountChar(current, '|') >= tableBarThreshold) {
                current = current.replace(/\|\|/g, '|\n|');
            }
            expanded.push(current);
        }
        s = expanded.join('\n');

        if (level === 'aggressive') {
            s = s.replace(/([。！？；])(?=##)/g, '$1\n\n');
            s = s.replace(/([^\n])(\|[^|\n]+\|[^|\n]+\|)/g, '$1\n$2');
            s = s.replace(/(\|---[^|\n]*\|)(?=\|)/g, '$1\n');
        }

        // Compact excessive blank lines again after transforms.
        s = s.replace(/\n{3,}/g, '\n\n');
        return s.trim();
    };

    for (const tk of tokens) {
        if (!tk) continue;
        if (/^```[\s\S]*```$/.test(tk)) {
            out.push(tk);
            continue;
        }
        out.push(beautifyNonCode(tk));
    }
    return out.join('\n\n').replace(/\n{3,}/g, '\n\n').trim();
}

function aiAskInlineFormat(escapedText) {
    let out = String(escapedText || '');
    out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
    out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    return out;
}

function aiAskInlineFormatFromRaw(rawText) {
    const src = String(rawText || '');
    if (!src) return '';
    const codeTokens = [];
    const tokenized = src.replace(/`([^`\n]+)`/g, (_, codePart) => {
        const idx = codeTokens.length;
        codeTokens.push(aiAskEsc(String(codePart || '')));
        return `__AIASK_CODE_TOKEN_${idx}__`;
    });
    let out = aiAskEsc(tokenized);
    out = out.replace(/\[([^\]\n]{1,300})\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    out = out.replace(/(^|[^\w\\])\*\*([^*\n][^*\n]{0,300}?)\*\*(?=[^\w]|$)/g, (m, lead, body) => `${lead}<strong>${body}</strong>`);
    out = out.replace(/(^|[^\w\\])\*([^*\n][^*\n]{0,300}?)\*(?=[^\w]|$)/g, (m, lead, body) => `${lead}<em>${body}</em>`);
    out = out.replace(/__AIASK_CODE_TOKEN_(\d+)__/g, (m, idxRaw) => {
        const idx = Number(idxRaw);
        if (!Number.isFinite(idx) || idx < 0 || idx >= codeTokens.length) return m;
        return `<code>${codeTokens[idx]}</code>`;
    });
    return out;
}

function aiAskNormalizeMarkdownText(rawText, options = {}) {
    const level = String(options.level || 'balanced').toLowerCase();
    let s = String(rawText || '').replace(/\r\n/g, '\n');
    if (!s) return '';
    s = s.replace(/\u00a0/g, ' ');
    s = s.replace(/[ \t]+\n/g, '\n');
    s = s.replace(/\n{4,}/g, '\n\n');
    s = s.replace(/(^|\n)(#{1,6})([^\s#])/g, '$1$2 $3');
    s = s.replace(/(#{2,6})\s*(\d+)\.([^\s])/g, '$1 $2. $3');
    s = s.replace(/---\s*(?=##)/g, '\n\n---\n\n');
    if (level === 'aggressive') {
        s = s.replace(/([。！？；.!?;])(?=##)/g, '$1\n\n');
    }
    return s.trim();
}

function aiAskPatchMarkdownForTableAndMermaid(rawText) {
    const src = String(rawText || '');
    if (!src) return '';
    const lines = src.split('\n');
    const out = [];
    let inFence = false;
    for (let i = 0; i < lines.length; i += 1) {
        const line = String(lines[i] || '');
        const fence = line.match(/^\s*```([a-zA-Z0-9_+\-#.]*)?\s*$/);
        if (fence) {
            inFence = !inFence;
            out.push(line);
            continue;
        }
        if (!inFence) {
            const prev = out.length ? String(out[out.length - 1] || '').trim() : '';
            const t = line.trim();
            const maybeTable = aiAskLooksLikeTableLine(t);
            if (maybeTable && prev && /^(#{1,6}\s+.+|[-*]\s+.+|\d+\.\s+.+|>\s*.+)$/.test(prev)) {
                out.push('');
            }
        }
        out.push(line);
    }
    return out.join('\n');
}

function aiAskFixUnclosedMarkdownForRender(rawText, options = {}) {
    const forStreaming = Boolean(options.forStreaming);
    let t = String(rawText || '');
    if (!t) return '';
    const fenceCount = (t.match(/```/g) || []).length;
    if (forStreaming && (fenceCount % 2 !== 0)) {
        t += '\n```';
    }
    // best-effort fix for broken inline syntax during streaming
    const inlineCodeCount = (t.match(/`/g) || []).length;
    if (forStreaming && (inlineCodeCount % 2 !== 0)) {
        t += '`';
    }
    const boldCount = (t.match(/\*\*/g) || []).length;
    if (forStreaming && (boldCount % 2 !== 0)) {
        t += '**';
    }
    t = t.replace(/(#{1,6}[^\n]{1,120})(\|[^|\n]+\|[^|\n]+\|)/g, '$1\n$2');
    return t;
}

function aiAskHighlightSqlCode(escapedCode) {
    let html = String(escapedCode || '');
    const kws = [
        'select', 'from', 'where', 'group', 'by', 'order', 'having', 'limit', 'offset',
        'join', 'left', 'right', 'inner', 'outer', 'on',
        'insert', 'into', 'values', 'update', 'set', 'delete',
        'create', 'alter', 'drop', 'table', 'view', 'index', 'with', 'as',
        'and', 'or', 'not', 'in', 'is', 'null', 'like', 'exists', 'distinct',
        'case', 'when', 'then', 'else', 'end', 'union', 'all'
    ];
    const kwReg = new RegExp(`\\b(${kws.join('|')})\\b`, 'gi');
    html = html.replace(/('(?:\\.|[^'])*')/g, '<span class="ai-ask-sql-str">$1</span>');
    html = html.replace(/\b(\d+(?:\.\d+)?)\b/g, '<span class="ai-ask-sql-num">$1</span>');
    html = html.replace(kwReg, '<span class="ai-ask-sql-kw">$1</span>');
    html = html.replace(/(--.*)$/gm, '<span class="ai-ask-sql-comment">$1</span>');
    return html;
}

function aiAskRenderParagraphBody(paragraphLines) {
    const lines = Array.isArray(paragraphLines) ? paragraphLines : [];
    const cleaned = lines
        .map((line) => String(line || '').replace(/\s+$/g, ''))
        .filter((line) => line.trim());
    if (!cleaned.length) return '';
    let out = aiAskInlineFormatFromRaw(cleaned[0]);
    for (let i = 1; i < cleaned.length; i += 1) {
        const prev = cleaned[i - 1].trim();
        const curr = cleaned[i].trim();
        const softJoin = !/[。！？；：.!?;:]$/.test(prev)
            && !/^\|/.test(curr)
            && !/^[-*]\s+/.test(curr)
            && !/^\d+\.\s+/.test(curr);
        out += softJoin ? ` ${aiAskInlineFormatFromRaw(curr)}` : `<br>${aiAskInlineFormatFromRaw(curr)}`;
    }
    return out;
}

function aiAskNormalizeTableCells(line) {
    let t = String(line || '').trim();
    if (!t || !t.includes('|')) return null;
    if (t.startsWith('|')) t = t.slice(1);
    if (t.endsWith('|')) t = t.slice(0, -1);
    const cells = t.split('|').map((x) => String(x || '').trim());
    if (cells.length < 2) return null;
    return cells;
}

function aiAskIsTableSeparatorCells(cells) {
    if (!Array.isArray(cells) || cells.length < 2) return false;
    return cells.every((x) => /^:?-{3,}:?$/.test(String(x || '').replace(/\s+/g, '')));
}

function aiAskLooksLikeTableLine(line) {
    const cells = aiAskNormalizeTableCells(line);
    return Boolean(cells && cells.length >= 2);
}

function aiAskEnsureMarkedConfig() {
    if (window.__aiAskMarkedConfigured) return;
    const mk = (typeof window !== 'undefined') ? window.marked : null;
    if (!mk) return;
    try {
        if (typeof mk.setOptions === 'function') {
            mk.setOptions({
                gfm: true,
                breaks: true,
                mangle: false,
                headerIds: false
            });
        }
    } catch (err) {
        // ignore
    }
    window.__aiAskMarkedConfigured = true;
}

function aiAskRenderMarkdownByMarked(rawText, options = {}) {
    const mk = (typeof window !== 'undefined') ? window.marked : null;
    if (!mk || typeof mk.parse !== 'function') return '';
    const text = aiAskPrepareMarkdownText(rawText, { forStreaming: Boolean(options.forStreaming) });
    if (!String(text || '').trim()) return '<div class="ai-ask-md-empty">（无内容）</div>';
    aiAskEnsureMarkedConfig();
    try {
        const html = mk.parse(text);
        return `<div class="ai-ask-md markdown-body ai-ask-md-marked">${html}</div>`;
    } catch (err) {
        return '';
    }
}

function aiAskRenderMarkdownLike(rawText, options = {}) {
    const markedHtml = aiAskRenderMarkdownByMarked(rawText, options);
    if (markedHtml) return markedHtml;

    let text = aiAskPrepareMarkdownText(rawText, { forStreaming: Boolean(options.forStreaming) });
    if (!text.trim()) return '<div class="ai-ask-md-empty">（无内容）</div>';

    const lines = text.split('\n');
    const htmlParts = [];
    let inCode = false;
    let codeLang = '';
    let codeBuf = [];
    let listMode = ''; // ''|'ul'|'ol'
    let paragraphLines = [];
    let blockquoteLines = [];

    const closeList = () => {
        if (!listMode) return;
        htmlParts.push(`</${listMode}>`);
        listMode = '';
    };

    const flushParagraph = () => {
        if (!paragraphLines.length) return;
        const body = aiAskRenderParagraphBody(paragraphLines);
        htmlParts.push(`<p class="ai-ask-md-p">${body}</p>`);
        paragraphLines = [];
    };

    const flushBlockquote = () => {
        if (!blockquoteLines.length) return;
        const body = aiAskRenderParagraphBody(blockquoteLines);
        htmlParts.push(`<blockquote class="ai-ask-md-quote">${body}</blockquote>`);
        blockquoteLines = [];
    };

    const flushCode = () => {
        if (!codeBuf.length) return;
        const lang = String(codeLang || 'text').toLowerCase();
        const escaped = aiAskEsc(codeBuf.join('\n'));
        let codeHtml = escaped;
        if (lang === 'sql' || lang === 'mysql' || lang === 'postgresql' || lang === 'plsql') {
            codeHtml = aiAskHighlightSqlCode(escaped);
        }
        const wrapCls = (lang === 'mermaid')
            ? 'ai-ask-md-code-wrap ai-ask-md-code-wrap-mermaid'
            : 'ai-ask-md-code-wrap';
        const preCls = (lang === 'mermaid')
            ? 'ai-ask-md-code ai-ask-md-code-mermaid'
            : (lang === 'sql' ? 'ai-ask-md-code ai-ask-md-code-sql' : 'ai-ask-md-code');
        htmlParts.push(
            `<div class="${wrapCls}"><div class="ai-ask-md-code-lang">${aiAskEsc(lang || 'text')}</div><pre class="${preCls}"><code>${codeHtml}</code></pre></div>`
        );
        codeBuf = [];
        codeLang = '';
    };

    const detectTable = (startIdx) => {
        if (!aiAskLooksLikeTableLine(lines[startIdx]) || !aiAskLooksLikeTableLine(lines[startIdx + 1])) return null;
        const header = aiAskNormalizeTableCells(lines[startIdx]);
        if (!header) return null;
        const sep = aiAskNormalizeTableCells(lines[startIdx + 1]);
        if (!sep || !aiAskIsTableSeparatorCells(sep)) return null;
        const rows = [];
        let idx = startIdx + 2;
        while (idx < lines.length) {
            const ln = String(lines[idx] || '');
            if (!ln.trim()) break;
            if (!aiAskLooksLikeTableLine(ln)) break;
            const cells = aiAskNormalizeTableCells(ln);
            if (!cells) break;
            rows.push(cells);
            idx += 1;
        }
        if (forStreaming && !rows.length) return null;
        return { header, rows, nextIdx: idx };
    };

    for (let i = 0; i < lines.length; i += 1) {
        const rawLine = String(lines[i] || '');
        const line = rawLine.trim();
        const fence = rawLine.match(/^\s*```([a-zA-Z0-9_+\-#.]*)?\s*$/);
        if (fence) {
            flushParagraph();
            flushBlockquote();
            closeList();
            if (!inCode) {
                inCode = true;
                codeLang = String(fence[1] || '').trim().toLowerCase();
                codeBuf = [];
            } else {
                inCode = false;
                flushCode();
            }
            continue;
        }

        if (inCode) {
            codeBuf.push(rawLine);
            continue;
        }

        const table = detectTable(i);
        if (table) {
            flushParagraph();
            flushBlockquote();
            closeList();
            const width = Math.max(table.header.length, ...table.rows.map((r) => r.length));
            const norm = (r) => {
                const x = Array.isArray(r) ? r.slice(0, width) : [];
                while (x.length < width) x.push('');
                return x;
            };
            const head = norm(table.header);
            const rows = table.rows.map((r) => norm(r));
            const thead = `<thead><tr>${head.map((x) => `<th>${aiAskInlineFormatFromRaw(x)}</th>`).join('')}</tr></thead>`;
            const tbody = `<tbody>${rows.map((r) => `<tr>${r.map((x) => `<td>${aiAskInlineFormatFromRaw(x)}</td>`).join('')}</tr>`).join('')}</tbody>`;
            htmlParts.push(`<div class="ai-ask-md-table-wrap"><table class="ai-ask-md-table">${thead}${tbody}</table></div>`);
            i = table.nextIdx - 1;
            continue;
        }

        if (!line) {
            flushParagraph();
            flushBlockquote();
            closeList();
            if (htmlParts.length && htmlParts[htmlParts.length - 1] !== '<div class="ai-ask-md-gap"></div>') {
                htmlParts.push('<div class="ai-ask-md-gap"></div>');
            }
            continue;
        }

        const h3 = rawLine.match(/^\s*###\s+(.+)$/);
        if (h3) {
            flushParagraph();
            flushBlockquote();
            closeList();
            htmlParts.push(`<h5 class="ai-ask-md-h3">${aiAskInlineFormatFromRaw(h3[1])}</h5>`);
            continue;
        }
        const h2 = rawLine.match(/^\s*##\s+(.+)$/);
        if (h2) {
            flushParagraph();
            flushBlockquote();
            closeList();
            htmlParts.push(`<h4 class="ai-ask-md-h2">${aiAskInlineFormatFromRaw(h2[1])}</h4>`);
            continue;
        }
        const h1 = rawLine.match(/^\s*#\s+(.+)$/);
        if (h1) {
            flushParagraph();
            flushBlockquote();
            closeList();
            htmlParts.push(`<h3 class="ai-ask-md-h1">${aiAskInlineFormatFromRaw(h1[1])}</h3>`);
            continue;
        }

        const quote = rawLine.match(/^\s*>\s?(.*)$/);
        if (quote) {
            flushParagraph();
            closeList();
            blockquoteLines.push(String(quote[1] || ''));
            continue;
        }

        const ul = rawLine.match(/^(\s*)[-*]\s+(.+)$/);
        if (ul) {
            flushParagraph();
            flushBlockquote();
            if (listMode !== 'ul') {
                closeList();
                htmlParts.push('<ul class="ai-ask-md-ul">');
                listMode = 'ul';
            }
            const indentLevel = Math.max(0, Math.floor(String(ul[1] || '').length / 2));
            const indentClass = indentLevel > 0 ? ` class="ai-ask-li-indent-${Math.min(indentLevel, 4)}"` : '';
            htmlParts.push(`<li${indentClass}>${aiAskInlineFormatFromRaw(ul[2])}</li>`);
            continue;
        }
        const ol = rawLine.match(/^(\s*)\d+\.\s+(.+)$/);
        if (ol) {
            flushParagraph();
            flushBlockquote();
            if (listMode !== 'ol') {
                closeList();
                htmlParts.push('<ol class="ai-ask-md-ol">');
                listMode = 'ol';
            }
            const indentLevel = Math.max(0, Math.floor(String(ol[1] || '').length / 2));
            const indentClass = indentLevel > 0 ? ` class="ai-ask-li-indent-${Math.min(indentLevel, 4)}"` : '';
            htmlParts.push(`<li${indentClass}>${aiAskInlineFormatFromRaw(ol[2])}</li>`);
            continue;
        }

        flushBlockquote();
        closeList();
        paragraphLines.push(rawLine);
    }

    flushParagraph();
    flushBlockquote();
    closeList();
    if (inCode) flushCode();
    return `<div class="ai-ask-md markdown-body">${htmlParts.join('')}</div>`;
}

function aiAskGetResultReasoningMarkdown(result) {
    const structured = result?.structured;
    if (!structured || typeof structured !== 'object') return '';
    const llm = structured.llm;
    if (!llm || typeof llm !== 'object') return '';
    const fromDb = String(llm.reasoning_markdown || '').trim();
    if (fromDb) return fromDb;
    const rid = String(result?.result_id || '').trim();
    const cache = (window.__aiAskState.reasoningCacheByResultId && typeof window.__aiAskState.reasoningCacheByResultId === 'object')
        ? window.__aiAskState.reasoningCacheByResultId
        : {};
    return rid ? String(cache[rid] || '').trim() : '';
}

function aiAskRenderAssistantMessageBody(options = {}) {
    const reasoning = String(options.reasoning || '').replace(/\r\n/g, '\n');
    const answer = String(options.answer || '').replace(/\r\n/g, '\n');
    const showThinking = Boolean(options.showThinking);
    const thinkingCollapsed = Boolean(options.thinkingCollapsed);
    const forStreaming = Boolean(options.forStreaming);
    const hasReasoning = Boolean(reasoning.trim());
    const hasAnswer = Boolean(answer.trim());

    if (!showThinking || !hasReasoning) {
        if (!hasAnswer) return '<div class="ai-ask-md-empty">（无内容）</div>';
        return aiAskRenderMarkdownLike(answer, { forStreaming });
    }

    const thinkingHtml = aiAskRenderMarkdownLike(reasoning, { forStreaming });
    const answerHtml = hasAnswer ? aiAskRenderMarkdownLike(answer, { forStreaming }) : '';
    const openAttr = thinkingCollapsed ? '' : ' open';
    const summaryLabel = thinkingCollapsed
        ? '思考过程'
        : (hasAnswer ? '思考过程' : '思考中…');

    const answerPart = answerHtml
        ? `<div class="ai-ask-answer-body">${answerHtml}</div>`
        : (forStreaming && !thinkingCollapsed
            ? '<div class="ai-ask-answer-pending"><span class="ai-ask-stream-caret"></span></div>'
            : '');

    return `
        <div class="ai-ask-msg-with-thinking">
            <details class="ai-ask-thinking-details"${openAttr}>
                <summary class="ai-ask-thinking-summary"><i class="fas fa-brain" aria-hidden="true"></i> ${aiAskEsc(summaryLabel)}</summary>
                <div class="ai-ask-thinking-body">${thinkingHtml}</div>
            </details>
            ${answerPart}
        </div>
    `;
}

function aiAskRenderStreamingDraft(rawText, reasoningText = '', options = {}) {
    return aiAskRenderAssistantMessageBody({
        reasoning: reasoningText,
        answer: rawText,
        showThinking: Boolean(options.showThinking ?? window.__aiAskState.deepThinkingEnabled),
        thinkingCollapsed: Boolean(options.thinkingCollapsed ?? window.__aiAskState.streamThinkingCollapsed),
        forStreaming: true
    });
}

function aiAskPrepareMarkdownText(rawText, options = {}) {
    const forStreaming = Boolean(options.forStreaming);
    let text = String(rawText || '').replace(/\r\n/g, '\n');
    text = aiAskNormalizeMarkdownText(text, { level: 'balanced' });
    text = aiAskPatchMarkdownForTableAndMermaid(text);
    text = aiAskFixUnclosedMarkdownForRender(text, { forStreaming });
    return text;
}

function aiAskParseMarkdownBlocks(rawText, options = {}) {
    const forStreaming = Boolean(options.forStreaming);
    const text = aiAskPrepareMarkdownText(rawText, { forStreaming });
    if (!text.trim()) return [];
    const lines = text.split('\n');
    const blocks = [];
    let inCode = false;
    let codeLang = '';
    let codeBuf = [];
    let listMode = '';
    let listItems = [];
    let paragraphLines = [];
    let blockquoteLines = [];

    const pushGap = () => {
        if (!blocks.length) return;
        if (blocks[blocks.length - 1]?.type !== 'gap') blocks.push({ type: 'gap' });
    };

    const closeList = () => {
        if (!listMode) return;
        blocks.push({ type: listMode, items: listItems.slice() });
        listMode = '';
        listItems = [];
    };

    const flushParagraph = () => {
        if (!paragraphLines.length) return;
        blocks.push({ type: 'p', lines: paragraphLines.slice() });
        paragraphLines = [];
    };

    const flushBlockquote = () => {
        if (!blockquoteLines.length) return;
        blocks.push({ type: 'quote', lines: blockquoteLines.slice() });
        blockquoteLines = [];
    };

    const flushCode = () => {
        if (!codeBuf.length) return;
        blocks.push({
            type: 'code',
            lang: String(codeLang || 'text').toLowerCase(),
            content: codeBuf.join('\n')
        });
        codeBuf = [];
        codeLang = '';
    };

    const detectTable = (startIdx) => {
        if (!aiAskLooksLikeTableLine(lines[startIdx]) || !aiAskLooksLikeTableLine(lines[startIdx + 1])) return null;
        const header = aiAskNormalizeTableCells(lines[startIdx]);
        if (!header) return null;
        const sep = aiAskNormalizeTableCells(lines[startIdx + 1]);
        if (!sep || !aiAskIsTableSeparatorCells(sep)) return null;
        const rows = [];
        let idx = startIdx + 2;
        while (idx < lines.length) {
            const ln = String(lines[idx] || '');
            if (!ln.trim()) break;
            if (!aiAskLooksLikeTableLine(ln)) break;
            const cells = aiAskNormalizeTableCells(ln);
            if (!cells) break;
            rows.push(cells);
            idx += 1;
        }
        if (forStreaming && !rows.length) return null;
        return { header, rows, nextIdx: idx };
    };

    for (let i = 0; i < lines.length; i += 1) {
        const rawLine = String(lines[i] || '');
        const line = rawLine.trim();
        const fence = rawLine.match(/^\s*```([a-zA-Z0-9_+\-#.]*)?\s*$/);
        if (fence) {
            flushParagraph();
            flushBlockquote();
            closeList();
            if (!inCode) {
                inCode = true;
                codeLang = String(fence[1] || '').trim().toLowerCase();
                codeBuf = [];
            } else {
                inCode = false;
                flushCode();
            }
            continue;
        }
        if (inCode) {
            codeBuf.push(rawLine);
            continue;
        }

        const table = detectTable(i);
        if (table) {
            flushParagraph();
            flushBlockquote();
            closeList();
            blocks.push({
                type: 'table',
                header: table.header.slice(),
                rows: table.rows.map((r) => r.slice())
            });
            i = table.nextIdx - 1;
            continue;
        }

        if (!line) {
            flushParagraph();
            flushBlockquote();
            closeList();
            pushGap();
            continue;
        }

        const h3 = rawLine.match(/^\s*###\s+(.+)$/);
        if (h3) {
            flushParagraph();
            flushBlockquote();
            closeList();
            blocks.push({ type: 'h3', text: String(h3[1] || '') });
            continue;
        }
        const h2 = rawLine.match(/^\s*##\s+(.+)$/);
        if (h2) {
            flushParagraph();
            flushBlockquote();
            closeList();
            blocks.push({ type: 'h2', text: String(h2[1] || '') });
            continue;
        }
        const h1 = rawLine.match(/^\s*#\s+(.+)$/);
        if (h1) {
            flushParagraph();
            flushBlockquote();
            closeList();
            blocks.push({ type: 'h1', text: String(h1[1] || '') });
            continue;
        }

        const quote = rawLine.match(/^\s*>\s?(.*)$/);
        if (quote) {
            flushParagraph();
            closeList();
            blockquoteLines.push(String(quote[1] || ''));
            continue;
        }

        const ul = rawLine.match(/^(\s*)[-*]\s+(.+)$/);
        if (ul) {
            flushParagraph();
            flushBlockquote();
            if (listMode !== 'ul') {
                closeList();
                listMode = 'ul';
            }
            const indentLevel = Math.max(0, Math.floor(String(ul[1] || '').length / 2));
            listItems.push({ indent: Math.min(indentLevel, 4), text: String(ul[2] || '') });
            continue;
        }
        const ol = rawLine.match(/^(\s*)\d+\.\s+(.+)$/);
        if (ol) {
            flushParagraph();
            flushBlockquote();
            if (listMode !== 'ol') {
                closeList();
                listMode = 'ol';
            }
            const indentLevel = Math.max(0, Math.floor(String(ol[1] || '').length / 2));
            listItems.push({ indent: Math.min(indentLevel, 4), text: String(ol[2] || '') });
            continue;
        }

        flushBlockquote();
        closeList();
        paragraphLines.push(rawLine);
    }

    flushParagraph();
    flushBlockquote();
    closeList();
    if (inCode) flushCode();
    return blocks;
}

function aiAskRenderMarkdownBlockHtml(block) {
    const x = block || {};
    const type = String(x.type || '');
    if (type === 'gap') return '<div class="ai-ask-md-gap"></div>';
    if (type === 'h1') return `<h3 class="ai-ask-md-h1">${aiAskInlineFormatFromRaw(x.text || '')}</h3>`;
    if (type === 'h2') return `<h4 class="ai-ask-md-h2">${aiAskInlineFormatFromRaw(x.text || '')}</h4>`;
    if (type === 'h3') return `<h5 class="ai-ask-md-h3">${aiAskInlineFormatFromRaw(x.text || '')}</h5>`;
    if (type === 'p') return `<p class="ai-ask-md-p">${aiAskRenderParagraphBody(x.lines)}</p>`;
    if (type === 'quote') return `<blockquote class="ai-ask-md-quote">${aiAskRenderParagraphBody(x.lines)}</blockquote>`;
    if (type === 'ul' || type === 'ol') {
        const tag = type === 'ol' ? 'ol' : 'ul';
        const cls = type === 'ol' ? 'ai-ask-md-ol' : 'ai-ask-md-ul';
        const items = Array.isArray(x.items) ? x.items : [];
        const lis = items.map((it) => {
            const indent = Math.min(Math.max(0, Number(it?.indent || 0)), 4);
            const indentClass = indent > 0 ? ` class="ai-ask-li-indent-${indent}"` : '';
            return `<li${indentClass}>${aiAskInlineFormatFromRaw(it?.text || '')}</li>`;
        }).join('');
        return `<${tag} class="${cls}">${lis}</${tag}>`;
    }
    if (type === 'code') {
        const lang = String(x.lang || 'text').toLowerCase();
        const escaped = aiAskEsc(String(x.content || ''));
        let codeHtml = escaped;
        if (lang === 'sql' || lang === 'mysql' || lang === 'postgresql' || lang === 'plsql') {
            codeHtml = aiAskHighlightSqlCode(escaped);
        }
        const wrapCls = (lang === 'mermaid')
            ? 'ai-ask-md-code-wrap ai-ask-md-code-wrap-mermaid'
            : 'ai-ask-md-code-wrap';
        const preCls = (lang === 'mermaid')
            ? 'ai-ask-md-code ai-ask-md-code-mermaid'
            : (lang === 'sql' ? 'ai-ask-md-code ai-ask-md-code-sql' : 'ai-ask-md-code');
        return `<div class="${wrapCls}"><div class="ai-ask-md-code-lang">${aiAskEsc(lang || 'text')}</div><pre class="${preCls}"><code>${codeHtml}</code></pre></div>`;
    }
    if (type === 'table') {
        const header = Array.isArray(x.header) ? x.header : [];
        const rows = Array.isArray(x.rows) ? x.rows : [];
        const width = Math.max(header.length || 0, ...rows.map((r) => (Array.isArray(r) ? r.length : 0)));
        if (width < 2) return '';
        const norm = (r) => {
            const row = Array.isArray(r) ? r.slice(0, width) : [];
            while (row.length < width) row.push('');
            return row;
        };
        const head = norm(header);
        const normRows = rows.map((r) => norm(r));
        const thead = `<thead><tr>${head.map((c) => `<th>${aiAskInlineFormatFromRaw(c)}</th>`).join('')}</tr></thead>`;
        const tbody = `<tbody>${normRows.map((r) => `<tr>${r.map((c) => `<td>${aiAskInlineFormatFromRaw(c)}</td>`).join('')}</tr>`).join('')}</tbody>`;
        return `<div class="ai-ask-md-table-wrap"><table class="ai-ask-md-table">${thead}${tbody}</table></div>`;
    }
    return '';
}

function aiAskRenderMarkdownBlockNode(block) {
    const html = aiAskRenderMarkdownBlockHtml(block);
    if (!html) return null;
    const tpl = document.createElement('template');
    tpl.innerHTML = html.trim();
    return tpl.content.firstElementChild || null;
}

function aiAskMarkdownBlockSig(block) {
    const x = block || {};
    const type = String(x.type || '');
    if (type === 'gap') return 'gap';
    if (type === 'h1' || type === 'h2' || type === 'h3') return `${type}:${String(x.text || '')}`;
    if (type === 'p' || type === 'quote') return `${type}:${(Array.isArray(x.lines) ? x.lines : []).join('\n')}`;
    if (type === 'ul' || type === 'ol') {
        const items = (Array.isArray(x.items) ? x.items : []).map((it) => `${Number(it?.indent || 0)}|${String(it?.text || '')}`).join('\n');
        return `${type}:${items}`;
    }
    if (type === 'code') return `${type}:${String(x.lang || '')}:${String(x.content || '')}`;
    if (type === 'table') {
        const head = Array.isArray(x.header) ? x.header.join('|') : '';
        const rows = (Array.isArray(x.rows) ? x.rows : []).map((r) => (Array.isArray(r) ? r.join('|') : '')).join('\n');
        return `${type}:${head}\n${rows}`;
    }
    return `${type}:${JSON.stringify(x)}`;
}

function aiAskPatchStreamingDraftIncremental(panel, options = {}) {
    if (!panel) return false;
    if (window.marked && typeof window.marked.parse === 'function') {
        return false;
    }
    const currentSid = String(options.currentSid || '');
    const draftText = String(options.draftText || '');
    const stickToBottom = Boolean(options.stickToBottom);
    let wrap = panel.querySelector('.ai-ask-msg-streaming');
    if (!wrap) {
        wrap = document.createElement('div');
        wrap.className = 'ai-ask-msg assistant ai-ask-msg-streaming';
        wrap.innerHTML = `
            <div class="ai-ask-msg-head">AI助手 · 生成中</div>
            <div class="ai-ask-msg-body"></div>
        `;
        panel.appendChild(wrap);
    }
    const bodyEl = wrap.querySelector('.ai-ask-msg-body');
    if (!bodyEl) return false;

    if (!draftText.trim()) {
        bodyEl.innerHTML = '<div class="ai-ask-streaming-placeholder">AI正在生成...</div>';
        aiAskResetStreamingBlockState();
        window.__aiAskState.streamBlockSessionId = currentSid;
        if (stickToBottom) panel.scrollTop = panel.scrollHeight;
        return true;
    }

    let mdRoot = bodyEl.querySelector('.ai-ask-md-stream-root');
    if (!mdRoot) {
        bodyEl.innerHTML = '<div class="ai-ask-md markdown-body ai-ask-md-stream-root"></div><span class="ai-ask-stream-caret"></span>';
        mdRoot = bodyEl.querySelector('.ai-ask-md-stream-root');
    }
    if (!mdRoot) return false;

    const blocks = aiAskParseMarkdownBlocks(draftText, { forStreaming: true });
    const sigs = blocks.map((x) => aiAskMarkdownBlockSig(x));
    let prevSigs = Array.isArray(window.__aiAskState.streamBlockSigs) ? window.__aiAskState.streamBlockSigs : [];
    const prevSid = String(window.__aiAskState.streamBlockSessionId || '');
    if (prevSid !== currentSid) prevSigs = [];

    let sameCount = 0;
    while (sameCount < prevSigs.length && sameCount < sigs.length && prevSigs[sameCount] === sigs[sameCount]) {
        sameCount += 1;
    }
    while (mdRoot.children.length > sameCount) {
        mdRoot.removeChild(mdRoot.lastElementChild);
    }
    for (let i = sameCount; i < blocks.length; i += 1) {
        const node = aiAskRenderMarkdownBlockNode(blocks[i]);
        if (node) mdRoot.appendChild(node);
    }

    window.__aiAskState.streamBlockSigs = sigs;
    window.__aiAskState.streamBlockSessionId = currentSid;
    window.__aiAskState.streamBlockTextSig = `${draftText.length}:${sigs.length}`;
    aiAskEnhanceMessageRichContent(wrap);
    if (stickToBottom) panel.scrollTop = panel.scrollHeight;
    return true;
}

function aiAskRenderPendingAttachments() {
    const el = document.getElementById('aiAskAttachmentList');
    if (!el) return;
    const rows = Array.isArray(window.__aiAskState.pendingAttachments) ? window.__aiAskState.pendingAttachments : [];
    if (!rows.length) {
        el.innerHTML = '<div class="ai-ask-attach-empty">\u672a\u9644\u52a0\u6587\u4ef6</div>';
        return;
    }
    el.innerHTML = rows.map((x, idx) => {
        const name = aiAskEsc(aiAskText(x.original_filename || x.filename, `附件${idx + 1}`));
        return `<span class="ai-ask-attach-chip">${name}</span>`;
    }).join('');
}

function aiAskSetRuntimeHint(text, level = 'info') {
    const el = document.getElementById('aiAskRuntimeHint');
    if (!el) return;
    const content = String(text || '').trim();
    if (!content) {
        el.innerHTML = '';
        el.className = 'ai-ask-runtime-hint';
        return;
    }
    el.textContent = content;
    el.className = `ai-ask-runtime-hint ${level}`;
    const taskId = String(
        window.__aiAskState.currentTimelineTaskId
        || window.__aiAskState.streamTaskId
        || window.__aiAskState.currentTaskLogTaskId
        || ''
    ).trim();
    const dedupeKey = `${String(level || 'info')}|${taskId}|${content}`;
    const lastHintLog = (window.__aiAskState && typeof window.__aiAskState.lastRuntimeHintLog === 'object')
        ? window.__aiAskState.lastRuntimeHintLog
        : null;
    if (lastHintLog && String(lastHintLog.key || '') === dedupeKey && (Date.now() - Number(lastHintLog.at || 0)) < 1200) {
        return;
    }
    window.__aiAskState.lastRuntimeHintLog = { key: dedupeKey, at: Date.now() };
    aiAskPushTaskTimeline({
        type: String(level || 'info'),
        title: '状态提示',
        detail: content,
        taskId
    });
}

function aiAskDebugRetrievalHint(payload) {
    const p = (payload && typeof payload === 'object') ? payload : {};
    const chunks = Number(p.retrieval_chunks_count || p.picked_count || 0);
    const tokens = Number(p.retrieval_used_tokens || p.used_tokens || 0);
    if (!chunks && !tokens) return;
    aiAskSetRuntimeHint(`检索调试：命中${chunks}块，预算消耗约${tokens}tokens`, 'info');
}

function aiAskPushTaskTimeline(item) {
    const row = item && typeof item === 'object' ? item : {};
    const taskId = String(row.taskId || window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || '').trim();
    if (!Array.isArray(window.__aiAskState.taskTimeline)) window.__aiAskState.taskTimeline = [];
    const timelineRow = {
        at: new Date().toISOString(),
        type: String(row.type || 'info'),
        title: String(row.title || ''),
        detail: String(row.detail || ''),
    };
    const globalTail = window.__aiAskState.taskTimeline[window.__aiAskState.taskTimeline.length - 1] || null;
    const globalDup = globalTail
        && String(globalTail.type || '') === timelineRow.type
        && String(globalTail.title || '') === timelineRow.title
        && String(globalTail.detail || '') === timelineRow.detail;
    if (!globalDup) {
        window.__aiAskState.taskTimeline.push(timelineRow);
    }
    window.__aiAskState.taskTimeline = window.__aiAskState.taskTimeline.slice(-50);
    if (!window.__aiAskState.taskTimelineByTaskId || typeof window.__aiAskState.taskTimelineByTaskId !== 'object') {
        window.__aiAskState.taskTimelineByTaskId = {};
    }
    if (taskId) {
        const byTask = window.__aiAskState.taskTimelineByTaskId;
        if (!Array.isArray(byTask[taskId])) byTask[taskId] = [];
        const taskTail = byTask[taskId][byTask[taskId].length - 1] || null;
        const taskDup = taskTail
            && String(taskTail.type || '') === timelineRow.type
            && String(taskTail.title || '') === timelineRow.title
            && String(taskTail.detail || '') === timelineRow.detail;
        if (!taskDup) {
            byTask[taskId].push(timelineRow);
        }
        byTask[taskId] = byTask[taskId].slice(-80);
    }
    aiAskRenderTaskLogPanel(taskId);
}

function aiAskResetTaskTimeline() {
    window.__aiAskState.taskTimeline = [];
    window.__aiAskState.taskTimelineByTaskId = {};
    window.__aiAskState.currentTimelineTaskId = '';
    window.__aiAskState.planSnapshot = [];
    window.__aiAskState.retrievalSnapshot = {};
    window.__aiAskState.currentTaskLogTaskId = '';
    aiAskRenderTaskLogPanel('');
}

function aiAskResolveTaskLogTaskId(preferredTaskId) {
    const preferred = String(preferredTaskId || '').trim();
    if (preferred) return preferred;
    const byTask = (window.__aiAskState.taskTimelineByTaskId && typeof window.__aiAskState.taskTimelineByTaskId === 'object')
        ? window.__aiAskState.taskTimelineByTaskId
        : {};
    const current = String(window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || window.__aiAskState.currentTaskLogTaskId || '').trim();
    if (current && Array.isArray(byTask[current])) return current;
    const detailTasks = Array.isArray(window.__aiAskState.currentSessionDetail?.tasks)
        ? window.__aiAskState.currentSessionDetail.tasks
        : [];
    for (const task of detailTasks) {
        const tid = String(task?.task_id || '').trim();
        if (tid && Array.isArray(byTask[tid])) return tid;
    }
    const keys = Object.keys(byTask);
    return keys.length ? String(keys[keys.length - 1] || '').trim() : '';
}

function aiAskRenderTaskLogPanel(preferredTaskId = '') {
    const el = document.getElementById('aiAskTaskLogPanel');
    if (!el) return;
    const taskId = aiAskResolveTaskLogTaskId(preferredTaskId);
    window.__aiAskState.currentTaskLogTaskId = taskId;
    const byTask = (window.__aiAskState.taskTimelineByTaskId && typeof window.__aiAskState.taskTimelineByTaskId === 'object')
        ? window.__aiAskState.taskTimelineByTaskId
        : {};
    const rows = taskId && Array.isArray(byTask[taskId])
        ? byTask[taskId].slice(-120)
        : (Array.isArray(window.__aiAskState.taskTimeline) ? window.__aiAskState.taskTimeline.slice(-120) : []);

    if (!rows.length) {
        el.innerHTML = `
            <div class="ai-ask-task-log-head">任务状态日志</div>
            <div class="ai-ask-task-log-empty">暂无日志，发送问题后将持续记录状态变化。</div>
        `;
        return;
    }
    const lines = rows.map((x) => {
        const atRaw = String(x?.at || '').trim();
        const at = atRaw ? atRaw.replace('T', ' ').replace('Z', '') : '-';
        const title = aiAskEsc(aiAskText(x?.title, '-'));
        const detail = aiAskEsc(aiAskText(x?.detail, ''));
        return `
            <div class="ai-ask-task-log-line">
                <span class="at">[${aiAskEsc(at)}]</span>
                <span class="title">${title}</span>
                <span class="detail">${detail}</span>
            </div>
        `;
    }).join('');
    const taskTitle = taskId ? `（任务ID: ${aiAskEsc(taskId)}）` : '';
    el.innerHTML = `
        <div class="ai-ask-task-log-head">任务状态日志${taskTitle}</div>
        <div class="ai-ask-task-log-body">${lines}</div>
    `;
    const body = el.querySelector('.ai-ask-task-log-body');
    if (body) body.scrollTop = body.scrollHeight;
}

function aiAskIsTerminalStatus(status) {
    const s = String(status || '').toUpperCase();
    return s === 'SUCCESS' || s === 'FAILED' || s === 'CANCELLED';
}

function aiAskParseServerTimeMs(value) {
    const raw = String(value || '').trim();
    if (!raw) return 0;
    const normalized = raw.replace(' ', 'T');
    let ms = Date.parse(`${normalized}+08:00`);
    if (!Number.isFinite(ms)) ms = Date.parse(normalized);
    return Number.isFinite(ms) ? ms : 0;
}

async function aiAskRecoverRecentTaskId(sessionId, startedAtMs) {
    const sid = String(sessionId || '').trim();
    if (!sid) return '';
    try {
        const data = await aiAskApi(`/ai-ask/sessions/${encodeURIComponent(sid)}/tasks?page=1&per_page=12`);
        const items = Array.isArray(data?.items) ? data.items : [];
        if (!items.length) return '';
        const started = Number(startedAtMs || 0);
        const lowerBound = started > 0 ? (started - 120000) : 0;
        for (const item of items) {
            const tid = String(item?.task_id || '').trim();
            if (!tid) continue;
            const createdMs = aiAskParseServerTimeMs(item?.created_at);
            if (lowerBound > 0 && createdMs > 0 && createdMs < lowerBound) continue;
            return tid;
        }
        return '';
    } catch (err) {
        return '';
    }
}

async function aiAskWaitTaskCompletion(sessionId, taskId, options = {}) {
    const timeoutMs = Math.max(10000, Number(options.timeoutMs || 300000));
    const intervalMs = Math.max(800, Number(options.intervalMs || 1500));
    const pollingKey = `${sessionId}::${taskId}::${Date.now()}`;
    window.__aiAskState.activeTaskPollingKey = pollingKey;

    const startedAt = Date.now();
    let lastStatus = '';
    while (Date.now() - startedAt <= timeoutMs) {
        if (window.__aiAskState.activeTaskPollingKey !== pollingKey) return;
        try {
            const data = await aiAskApi(`/ai-ask/tasks/${encodeURIComponent(taskId)}`);
            const status = String(data?.task?.status || '').toUpperCase();
            if (status && status !== lastStatus) {
                lastStatus = status;
                aiAskSetRuntimeHint(`AI任务状态：${status}（自动刷新中）`, status === 'FAILED' ? 'error' : 'info');
            }
            if (aiAskIsTerminalStatus(status)) {
                if (String(window.__aiAskState.currentSessionId || '') === String(sessionId || '')) {
                    await window.aiAskSelectSession(sessionId);
                }
                aiAskDebugRetrievalHint(data?.task?.input?.retrieval_meta || {});
                if (status === 'SUCCESS') {
                    aiAskSetRuntimeHint('AI回复已完成并自动刷新', 'success');
                } else if (status === 'FAILED') {
                    const err = String(data?.task?.error_message || '').trim();
                    aiAskSetRuntimeHint(`AI任务失败：${err || '未知错误'}`, 'error');
                } else {
                    aiAskSetRuntimeHint(`AI任务状态：${status}`, 'warning');
                }
                return;
            }
        } catch (err) {
            // Ignore transient polling errors, keep waiting.
        }
        await new Promise((resolve) => setTimeout(resolve, intervalMs));
    }
    if (window.__aiAskState.activeTaskPollingKey === pollingKey) {
        aiAskSetRuntimeHint('AI任务等待超时，请稍后查看结果或手动刷新。', 'warning');
    }
}

async function aiAskApi(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, options);
    const payload = await response.json().catch(() => ({ code: response.status || 500, message: 'invalid response' }));
    if (!response.ok || payload.code !== 200) {
        throw new Error(payload?.message || `request failed (${response.status})`);
    }
    return payload.data;
}

function aiAskGetCurrentSession() {
    const sid = String(window.__aiAskState.currentSessionId || '');
    return (window.__aiAskState.sessions || []).find((x) => String(x.session_id || '') === sid) || null;
}

function aiAskTypeToSkillCode(typeValue) {
    const t = String(typeValue || '').trim().toLowerCase();
    if (!t || t === 'auto') return '';
    if (t === 'relation') return 'relationship';
    if (['code', 'asset', 'lineage', 'synonym', 'general'].includes(t)) return t;
    return '';
}

function aiAskApplyPanelCollapse() {
    const layout = document.getElementById('aiAskLayout');
    const sessionsPanel = document.getElementById('aiAskSessionsPanel');
    const previewPanel = document.getElementById('aiAskPreviewPanel');
    const sessionList = document.getElementById('aiAskSessionList');
    const preview = document.getElementById('aiAskResultPreview');
    const btnSessions = document.getElementById('aiAskToggleSessionsBtn');
    const btnPreview = document.getElementById('aiAskTogglePreviewBtn');
    if (!layout || !sessionsPanel || !previewPanel || !sessionList || !preview || !btnSessions || !btnPreview) return;

    const sessionsCollapsed = Boolean(window.__aiAskState.sessionsCollapsed);
    const previewCollapsed = Boolean(window.__aiAskState.previewCollapsed);

    sessionsPanel.classList.toggle('collapsed', sessionsCollapsed);
    previewPanel.classList.toggle('collapsed', previewCollapsed);
    sessionList.style.display = sessionsCollapsed ? 'none' : '';
    preview.style.display = previewCollapsed ? 'none' : '';

    layout.classList.remove('sessions-collapsed', 'preview-collapsed', 'both-collapsed');
    if (sessionsCollapsed && previewCollapsed) {
        layout.classList.add('both-collapsed');
    } else if (sessionsCollapsed) {
        layout.classList.add('sessions-collapsed');
    } else if (previewCollapsed) {
        layout.classList.add('preview-collapsed');
    }

    btnSessions.innerHTML = sessionsCollapsed ? '<i class="fas fa-angle-right"></i>' : '<i class="fas fa-angle-left"></i>';
    btnSessions.title = sessionsCollapsed ? '展开会话列表' : '收起会话列表';
    btnPreview.innerHTML = previewCollapsed ? '<i class="fas fa-angle-left"></i>' : '<i class="fas fa-angle-right"></i>';
    btnPreview.title = previewCollapsed ? '展开最新结果预览' : '收起最新结果预览';
}

window.aiAskTogglePanel = function (panelType) {
    const key = String(panelType || '').trim().toLowerCase();
    if (key === 'sessions') {
        window.__aiAskState.sessionsCollapsed = !Boolean(window.__aiAskState.sessionsCollapsed);
    } else if (key === 'preview') {
        window.__aiAskState.previewCollapsed = !Boolean(window.__aiAskState.previewCollapsed);
    }
    aiAskApplyPanelCollapse();
};

function aiAskRenderSessionList() {
    const listEl = document.getElementById('aiAskSessionList');
    if (!listEl) return;
    const sessions = Array.isArray(window.__aiAskState.sessions) ? window.__aiAskState.sessions : [];
    const currentId = String(window.__aiAskState.currentSessionId || '');
    if (!sessions.length) {
        listEl.innerHTML = '<div class="empty-state"><p>暂无会话，点击右上角“新建会话”开始</p></div>';
        return;
    }
    listEl.innerHTML = sessions.map((item) => {
        const sid = String(item.session_id || '');
        const active = sid === currentId ? 'active' : '';
        const title = aiAskEsc(aiAskText(item.session_name, sid));
        const meta = aiAskEsc(aiAskText(item.last_message_at, item.created_at || '-'));
        const sourceName = aiAskEsc(aiAskText(item.source_name || item.source_id, '-'));
        const analysisType = aiAskEsc(aiAskResolveSessionType(item.analysis_type, item.skill_code));
        return `
            <div class="ai-ask-session-item ${active}" onclick="aiAskSelectSession('${aiAskEsc(sid)}')">
                <div class="ai-ask-session-head">
                    <div class="ai-ask-session-title">${title}</div>
                    <div class="ai-ask-session-actions">
                        <button class="btn btn-secondary btn-sm ai-ask-session-btn" onclick="aiAskExportSession('${aiAskEsc(sid)}', event)">导出</button>
                        <button class="btn btn-secondary btn-sm ai-ask-session-btn ai-ask-session-btn-danger" onclick="aiAskDeleteSession('${aiAskEsc(sid)}', event)">删除</button>
                    </div>
                </div>
                <div class="ai-ask-session-meta">${meta}</div>
                <div class="ai-ask-session-tags">
                    <span class="ai-ask-tag">数据源: ${sourceName}</span>
                    <span class="ai-ask-tag">类型: ${analysisType}</span>
                </div>
            </div>
        `;
    }).join('');
}

window.aiAskExportSession = async function (sessionId, evt) {
    if (evt && typeof evt.stopPropagation === 'function') evt.stopPropagation();
    const sid = String(sessionId || '').trim();
    if (!sid) {
        showNotification('会话ID无效', 'warning');
        return;
    }
    try {
        const detail = await aiAskApi(`/ai-ask/sessions/${encodeURIComponent(sid)}`);
        const session = detail?.session || {};
        const exportPayload = {
            exported_at: new Date().toISOString(),
            session,
            messages: Array.isArray(detail?.messages) ? detail.messages : [],
            tasks: Array.isArray(detail?.tasks) ? detail.tasks : [],
            results: Array.isArray(detail?.results) ? detail.results : []
        };
        const sessionName = aiAskText(session.session_name, sid).replace(/[\\/:*?"<>|]/g, '_');
        const filename = `ai_ask_session_${sessionName}_${sid}.json`;
        const blob = new Blob([JSON.stringify(exportPayload, null, 2)], { type: 'application/json;charset=utf-8' });
        const objectUrl = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = objectUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
        showNotification('会话导出成功', 'success');
    } catch (err) {
        showNotification(`会话导出失败: ${err.message || err}`, 'error');
    } finally {
    }
};

window.aiAskDeleteSession = async function (sessionId, evt) {
    if (evt && typeof evt.stopPropagation === 'function') evt.stopPropagation();
    const sid = String(sessionId || '').trim();
    if (!sid) {
        showNotification('会话ID无效', 'warning');
        return;
    }
    if (!window.confirm('确认删除该对话会话吗？删除后将无法恢复。')) return;
    try {
        await aiAskApi(`/ai-ask/sessions/${encodeURIComponent(sid)}`, { method: 'DELETE' });
        if (String(window.__aiAskState.currentSessionId || '') === sid) {
            window.__aiAskState.currentSessionId = '';
            window.__aiAskState.currentSessionDetail = null;
        }
        await aiAskLoadSessions(true);
        if (window.__aiAskState.currentSessionId) {
            await window.aiAskSelectSession(window.__aiAskState.currentSessionId);
        } else {
            aiAskRenderSessionList();
            aiAskRenderMessages();
            aiAskRenderResultPreview();
            aiAskRenderPendingAttachments();
            const metaEl = document.getElementById('aiAskCurrentSessionMeta');
            if (metaEl) metaEl.innerHTML = '';
        }
        showNotification('会话已删除', 'success');
    } catch (err) {
        showNotification(`删除失败: ${err.message || err}`, 'error');
    } finally {
    }
};

function aiAskRenderMessages() {
    const panel = document.getElementById('aiAskMessagePanel');
    if (!panel) return;
    const stickToBottom = aiAskIsNearBottom(panel, 140);
    const detail = window.__aiAskState.currentSessionDetail;
    const messages = Array.isArray(detail?.messages) ? detail.messages : [];
    const results = Array.isArray(detail?.results) ? detail.results : [];
    const resultMap = {};
    results.forEach((x) => {
        const rid = String(x?.result_id || '').trim();
        if (rid) resultMap[rid] = x;
    });
    if (!messages.length) {
        panel.innerHTML = '<div class="empty-state"><p>暂无消息，发送第一条问题开始分析</p></div>';
        aiAskResetStreamingBlockState();
        panel.setAttribute('data-ai-ask-session-id', '');
        panel.setAttribute('data-ai-ask-static-sig', '');
        return;
    }

    const currentSid = String(window.__aiAskState.currentSessionId || '');
    const streamSid = String(window.__aiAskState.streamSessionId || '');
    const draftText = String(window.__aiAskState.streamDraftText || '');
    const draftReasoning = String(window.__aiAskState.streamDraftReasoning || '');
    const showDraft = Boolean(window.__aiAskState.streamSending) && currentSid && streamSid && currentSid === streamSid;
    const showThinkingUi = Boolean(window.__aiAskState.deepThinkingEnabled);

    const staticSig = (() => {
        const msgSig = messages.map((m) => {
            const rid = String(m?.content?.result_id || '');
            const mid = String(m?.message_id || '');
            const role = String(m?.role || '');
            const txtLen = String(m?.content_text || '').length;
            return `${mid}:${role}:${rid}:${txtLen}`;
        }).join('|');
        const resSig = results.map((r) => `${String(r?.result_id || '')}:${String(r?.generated_at || '')}`).join('|');
        return `${currentSid}::${msgSig}::${resSig}`;
    })();

    const canPatchStreamingDraftOnly = Boolean(
        showDraft
        && !draftReasoning
        && panel.getAttribute('data-ai-ask-session-id') === currentSid
        && panel.getAttribute('data-ai-ask-static-sig') === staticSig
    );

    const renderOrPatchStreamingDraft = () => {
        const existed = panel.querySelector('.ai-ask-msg-streaming');
        if (!showDraft) {
            if (existed) existed.remove();
            aiAskResetStreamingBlockState();
            return;
        }
        const patched = aiAskPatchStreamingDraftIncremental(panel, {
            currentSid,
            draftText,
            stickToBottom
        });
        if (patched) {
            return;
        }
        const draftBody = (draftText || draftReasoning)
            ? `${aiAskRenderStreamingDraft(draftText, draftReasoning, { showThinking: showThinkingUi })}${!draftText && draftReasoning ? '' : (draftText ? '<span class="ai-ask-stream-caret"></span>' : '')}`
            : '<div class="ai-ask-streaming-placeholder">AI正在生成...</div>';
        if (existed) {
            const bodyEl = existed.querySelector('.ai-ask-msg-body');
            if (bodyEl) bodyEl.innerHTML = draftBody;
            aiAskEnhanceMessageRichContent(existed);
        } else {
            const wrap = document.createElement('div');
            wrap.className = 'ai-ask-msg assistant ai-ask-msg-streaming';
            wrap.innerHTML = `
                <div class="ai-ask-msg-head">AI助手 · 生成中</div>
                <div class="ai-ask-msg-body">${draftBody}</div>
            `;
            panel.appendChild(wrap);
            aiAskEnhanceMessageRichContent(wrap);
        }
    };

    if (canPatchStreamingDraftOnly) {
        renderOrPatchStreamingDraft();
        if (stickToBottom) panel.scrollTop = panel.scrollHeight;
        return;
    }

    const rowsHtml = messages.map((msg) => {
        const role = String(msg.role || '').toUpperCase();
        const cls = role === 'ASSISTANT' ? 'assistant' : 'user';
        const name = role === 'ASSISTANT' ? 'AI助手' : '你';
        const isStreamingTemp = role === 'ASSISTANT'
            && String(window.__aiAskState.streamAssistantMessageId || '') === String(msg?.message_id || '')
            && Boolean(window.__aiAskState.streamSending);
        let text = aiAskText(msg.content_text, '');
        if (role === 'ASSISTANT') {
            const rid = String(msg?.content?.result_id || '').trim();
            const matched = rid ? resultMap[rid] : null;
            const detailMarkdown = aiAskText(matched?.detail_markdown, '');
            if (detailMarkdown) text = detailMarkdown;
        }
        let reasoningMarkdown = '';
        if (role === 'ASSISTANT') {
            const ridForReasoning = String(msg?.content?.result_id || '').trim();
            const matchedForReasoning = ridForReasoning ? resultMap[ridForReasoning] : null;
            reasoningMarkdown = aiAskGetResultReasoningMarkdown(matchedForReasoning);
        }
        const showStoredThinking = Boolean(reasoningMarkdown.trim());
        let bodyHtml = role === 'ASSISTANT'
            ? aiAskRenderAssistantMessageBody({
                reasoning: reasoningMarkdown,
                answer: text,
                showThinking: showStoredThinking,
                thinkingCollapsed: true,
                forStreaming: false
            })
            : aiAskEsc(text);
        if (isStreamingTemp && !showStoredThinking) {
            bodyHtml += '<span class="ai-ask-stream-caret"></span>';
        }
        if (isStreamingTemp && !String(text || '').trim() && !String(reasoningMarkdown || '').trim()) {
            bodyHtml = '<div class="ai-ask-streaming-placeholder">AI正在生成...</div>';
        }
        const created = aiAskEsc(aiAskText(msg.created_at, '-'));
        return `
            <div class="ai-ask-msg ${cls}">
                <div class="ai-ask-msg-head">${name} · ${created}</div>
                <div class="ai-ask-msg-body">${bodyHtml}</div>
            </div>
        `;
    });

    if (showDraft) {
        const draftBody = (draftText || draftReasoning)
            ? `${aiAskRenderStreamingDraft(draftText, draftReasoning, { showThinking: showThinkingUi })}${draftText ? '<span class="ai-ask-stream-caret"></span>' : ''}`
            : '<div class="ai-ask-streaming-placeholder">AI正在生成...</div>';
        rowsHtml.push(`
            <div class="ai-ask-msg assistant ai-ask-msg-streaming">
                <div class="ai-ask-msg-head">AI助手 · 生成中</div>
                <div class="ai-ask-msg-body">${draftBody}</div>
            </div>
        `);
    }
    panel.innerHTML = rowsHtml.join('');
    aiAskEnhanceMessageRichContent(panel);
    aiAskResetStreamingBlockState();
    panel.setAttribute('data-ai-ask-session-id', currentSid);
    panel.setAttribute('data-ai-ask-static-sig', staticSig);
    if (stickToBottom) {
        panel.scrollTop = panel.scrollHeight;
    }
}

async function aiAskCopyTextToClipboard(text) {
    const value = String(text || '');
    if (!value) return false;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        await navigator.clipboard.writeText(value);
        return true;
    }
    const ta = document.createElement('textarea');
    ta.value = value;
    ta.setAttribute('readonly', 'readonly');
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    ta.style.top = '-9999px';
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
        ok = document.execCommand('copy');
    } catch (err) {
        ok = false;
    }
    ta.remove();
    return ok;
}

function aiAskEnhanceCodeBlocks(rootEl) {
    if (!rootEl) return;
    if (window.hljs && typeof window.hljs.highlightElement === 'function') {
        const codeNodes = rootEl.querySelectorAll('pre code');
        codeNodes.forEach((node) => {
            if (node.getAttribute('data-ai-ask-hljs') === '1') return;
            try {
                window.hljs.highlightElement(node);
                node.setAttribute('data-ai-ask-hljs', '1');
            } catch (err) {
                // ignore single-block highlight errors
            }
        });
    }
    const markedPres = rootEl.querySelectorAll('.ai-ask-md-marked pre');
    markedPres.forEach((pre) => {
        if (pre.closest('.ai-ask-md-code-wrap')) return;
        const wrap = document.createElement('div');
        wrap.className = 'ai-ask-md-code-wrap';
        const parent = pre.parentNode;
        if (!parent) return;
        parent.insertBefore(wrap, pre);
        wrap.appendChild(pre);
    });
    const wraps = rootEl.querySelectorAll('.ai-ask-md-code-wrap, .ai-ask-md-marked pre');
    wraps.forEach((wrap) => {
        if (wrap.querySelector('.ai-ask-code-copy-btn')) return;
        const codeEl = wrap.querySelector('code, .ai-ask-md-code');
        if (!codeEl) return;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'ai-ask-code-copy-btn';
        btn.textContent = '复制';
        btn.addEventListener('click', async (evt) => {
            evt.preventDefault();
            evt.stopPropagation();
            const codeText = String(codeEl.textContent || '');
            if (!codeText) return;
            try {
                const ok = await aiAskCopyTextToClipboard(codeText);
                btn.textContent = ok ? '已复制' : '复制失败';
                btn.classList.toggle('copied', Boolean(ok));
                if (!ok) btn.classList.remove('copied');
            } catch (err) {
                btn.textContent = '复制失败';
                btn.classList.remove('copied');
            } finally {
                window.setTimeout(() => {
                    btn.textContent = '复制';
                    btn.classList.remove('copied');
                }, 1200);
            }
        });
        wrap.appendChild(btn);
    });
}

function aiAskCleanupTransientStreamingState() {
    const panel = document.getElementById('aiAskMessagePanel');
    if (!panel) return;
    if (window.__aiAskState.streamSending) return;
    const draftEl = panel.querySelector('.ai-ask-msg-streaming');
    if (draftEl) draftEl.remove();
}

function aiAskEnhanceTables(rootEl) {
    if (!rootEl) return;
    const tables = rootEl.querySelectorAll('.ai-ask-md-marked table');
    tables.forEach((tb) => {
        tb.classList.add('ai-ask-md-table');
        if (tb.closest('.ai-ask-md-table-wrap')) return;
        const wrap = document.createElement('div');
        wrap.className = 'ai-ask-md-table-wrap';
        const parent = tb.parentNode;
        if (!parent) return;
        parent.insertBefore(wrap, tb);
        wrap.appendChild(tb);
    });
    const wraps = rootEl.querySelectorAll('.ai-ask-md-table-wrap');
    wraps.forEach((wrap) => {
        if (wrap.getAttribute('data-ai-ask-table-enhanced') === '1') return;
        const sync = () => {
            const canScrollX = wrap.scrollWidth > wrap.clientWidth + 1;
            const hasScrolledX = wrap.scrollLeft > 0;
            const atEndX = (wrap.scrollLeft + wrap.clientWidth) >= (wrap.scrollWidth - 1);
            wrap.classList.toggle('can-scroll-x', canScrollX);
            wrap.classList.toggle('is-scrolled-x', hasScrolledX);
            wrap.classList.toggle('is-scroll-end', atEndX);
        };
        wrap.addEventListener('scroll', sync, { passive: true });
        wrap.setAttribute('data-ai-ask-table-enhanced', '1');
        sync();
    });
}

function aiAskEnhanceMessageRichContent(rootEl) {
    aiAskEnhanceCodeBlocks(rootEl);
    aiAskEnhanceTables(rootEl);
    aiAskEnhanceMermaid(rootEl);
    aiAskCleanupTransientStreamingState();
}

function aiAskEnhanceMermaid(rootEl) {
    if (!rootEl) return;
    const mermaidApi = (typeof window !== 'undefined') ? window.mermaid : null;
    if (!mermaidApi) return;
    if (!window.__aiAskMermaidInitDone && typeof mermaidApi.initialize === 'function') {
        try {
            mermaidApi.initialize({ startOnLoad: false, theme: 'neutral', securityLevel: 'loose' });
            window.__aiAskMermaidInitDone = true;
        } catch (err) {
            // ignore init errors
        }
    }
    const blocks = rootEl.querySelectorAll('.ai-ask-md-marked pre code.language-mermaid, .ai-ask-md-marked pre code.lang-mermaid');
    blocks.forEach((codeEl, idx) => {
        if (!codeEl || codeEl.getAttribute('data-ai-ask-mermaid-done') === '1') return;
        const pre = codeEl.closest('pre');
        if (!pre) return;
        const src = String(codeEl.textContent || '').trim();
        if (!src) return;
        const box = document.createElement('div');
        box.className = 'mermaid ai-ask-mermaid';
        box.textContent = src;
        pre.parentNode.insertBefore(box, pre);
        pre.remove();
        box.setAttribute('data-ai-ask-mermaid-id', `aiask-mermaid-${Date.now()}-${idx}`);
    });
    const targets = rootEl.querySelectorAll('.mermaid.ai-ask-mermaid:not([data-ai-ask-mermaid-done="1"])');
    targets.forEach((el) => {
        el.setAttribute('data-ai-ask-mermaid-done', '1');
    });
    if (targets.length && typeof mermaidApi.run === 'function') {
        mermaidApi.run({ nodes: targets }).catch(() => {});
    }
}

function aiAskAppendOptimisticUserMessage({ sessionId, contentText, sourceId, attachments }) {
    const sid = String(sessionId || '').trim();
    if (!sid) return;
    if (String(window.__aiAskState.currentSessionId || '') !== sid) return;
    if (!window.__aiAskState.currentSessionDetail || typeof window.__aiAskState.currentSessionDetail !== 'object') {
        window.__aiAskState.currentSessionDetail = { session: {}, messages: [], tasks: [], results: [] };
    }
    const detail = window.__aiAskState.currentSessionDetail;
    if (!Array.isArray(detail.messages)) detail.messages = [];
    const nowIso = new Date().toISOString();
    const localId = `LOCAL-USER-${Date.now()}`;
    detail.messages.push({
        message_id: localId,
        role: 'USER',
        content_text: String(contentText || ''),
        content: { source_id: String(sourceId || '') },
        attachments: Array.isArray(attachments) ? attachments : [],
        created_at: nowIso,
        status: 'SENT'
    });
    aiAskRenderMessages();
}

function aiAskParseSseData(dataText) {
    const raw = String(dataText || '').trim();
    if (!raw) return {};
    try {
        const parsed = JSON.parse(raw);
        return (parsed && typeof parsed === 'object') ? parsed : {};
    } catch (err) {
        return {};
    }
}

function aiAskReadSseEvent(blockText) {
    const lines = String(blockText || '').split(/\r?\n/);
    let eventName = 'message';
    const dataLines = [];
    for (const line of lines) {
        if (!line) continue;
        if (line.startsWith('event:')) {
            eventName = String(line.slice(6) || '').trim() || 'message';
            continue;
        }
        if (line.startsWith('data:')) {
            dataLines.push(String(line.slice(5) || '').trimStart());
        }
    }
    return {
        eventName,
        dataObj: aiAskParseSseData(dataLines.join('\n'))
    };
}

async function aiAskSendMessageLegacy(sid, payload) {
    aiAskSetRuntimeHint('AI任务已提交，正在后台分析并自动刷新…', 'info');
    const sendData = await aiAskApi(`/ai-ask/sessions/${encodeURIComponent(sid)}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    });
    const createdTaskId = String(sendData?.task?.task_id || '').trim();
    await window.aiAskSelectSession(sid);
    if (createdTaskId) {
        window.__aiAskState.streamTaskId = createdTaskId;
        aiAskSetRuntimeHint('AI任务执行中，完成后自动刷新回复…', 'info');
        await aiAskWaitTaskCompletion(sid, createdTaskId, { timeoutMs: 300000, intervalMs: 1500 });
    } else {
        aiAskSetRuntimeHint('消息已发送，任务ID为空，请手动刷新查看。', 'warning');
    }
}

async function aiAskSendMessageStream(sid, payload) {
    const controller = new AbortController();
    aiAskAgentDebugLog('H4', 'app.js:aiAskSendMessageStream', 'stream_start', {
        session_id: sid,
        stream_sending: Boolean(window.__aiAskState.streamSending)
    });
    window.__aiAskState.streamAbortController = controller;
    window.__aiAskState.streamSessionId = sid;
    window.__aiAskState.streamDraftText = '';
    window.__aiAskState.streamDraftReasoning = '';
    window.__aiAskState.streamThinkingCollapsed = false;
    window.__aiAskState.streamDraftUpdatedAt = '';
    aiAskResetStreamingBlockState();
    window.__aiAskState.streamBlockSessionId = sid;
    aiAskSetRuntimeHint('AI流式生成中…', 'info');
    aiAskScheduleRenderMessages();

    const response = await fetch(`${API_BASE}/ai-ask/sessions/${encodeURIComponent(sid)}/messages/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal: controller.signal
    });
    if (!response.ok) {
        let errMsg = `request failed (${response.status})`;
        try {
            const bodyJson = await response.json();
            errMsg = bodyJson?.message || errMsg;
        } catch (err) {
            const bodyText = await response.text().catch(() => '');
            if (bodyText) errMsg = bodyText.slice(0, 500);
        }
        throw new Error(errMsg);
    }
    if (!response.body || typeof response.body.getReader !== 'function') {
        throw new Error('当前环境不支持流式读取');
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let done = false;
    let buffer = '';
    let streamDonePayload = null;
    let gotAnySseEvent = false;
    let gotAnyDelta = false;
    let gotDoneEvent = false;
    let firstEventAt = 0;
    const streamStartedAt = Date.now();
    // Thinking models in complex prompts may take much longer before first delta.
    // Keep stream connection longer to avoid false fallback and duplicate task submission.
    const firstEventTimeoutMs = 180000;

    while (!done) {
        const chunk = await reader.read();
        done = Boolean(chunk?.done);
        const textChunk = decoder.decode(chunk?.value || new Uint8Array(), { stream: !done });
        if (textChunk) {
            buffer += textChunk;
            // Normalize CRLF/LF to avoid SSE frame split stall under different gateways.
            buffer = buffer.replace(/\r\n/g, '\n').replace(/\r/g, '\n');
        }

        let splitPos = buffer.indexOf('\n\n');
        while (splitPos >= 0) {
            const rawBlock = buffer.slice(0, splitPos);
            buffer = buffer.slice(splitPos + 2);
            const block = rawBlock;
            if (block.trim()) {
                const { eventName, dataObj } = aiAskReadSseEvent(block);
                gotAnySseEvent = true;
                if (!firstEventAt) firstEventAt = Date.now();
                if (eventName === 'start') {
                    const tid = String(dataObj?.task_id || '').trim();
                    if (tid) window.__aiAskState.streamTaskId = tid;
                    if (tid) window.__aiAskState.currentTimelineTaskId = tid;
                    aiAskResetTaskTimeline();
                    if (tid) window.__aiAskState.currentTimelineTaskId = tid;
                    aiAskPushTaskTimeline({ type: 'start', title: '任务启动', detail: tid || '-', taskId: tid });
                    aiAskSetRuntimeHint('AI任务已启动，正在流式返回…', 'info');
                } else if (eventName === 'progress') {
                    const stage = String(dataObj?.stage || '').trim();
                    const progressTaskId = String(dataObj?.task_id || window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || '').trim();
                    if (progressTaskId) window.__aiAskState.currentTimelineTaskId = progressTaskId;
                    if (stage === 'step_finished') {
                        const stepName = String(dataObj?.step_name || dataObj?.step_code || '步骤').trim();
                        const st = String(dataObj?.status || '').trim().toUpperCase();
                        aiAskPushTaskTimeline({ type: 'step', title: `步骤完成: ${stepName}`, detail: st || 'DONE', taskId: progressTaskId });
                        aiAskSetRuntimeHint(`执行进度：${stepName} (${st || 'DONE'})`, st === 'FAILED' ? 'error' : 'info');
                    } else if (stage === 'compression_start') {
                        aiAskPushTaskTimeline({ type: 'compress', title: '上下文压缩开始', detail: '', taskId: progressTaskId });
                        aiAskSetRuntimeHint('上下文接近模型窗口，正在自动压缩…', 'warning');
                    } else if (stage === 'compression_done') {
                        aiAskPushTaskTimeline({ type: 'compress', title: '上下文压缩完成', detail: '', taskId: progressTaskId });
                        aiAskSetRuntimeHint('上下文压缩完成，继续执行同一任务…', 'success');
                    } else if (stage === 'plan_update') {
                        const steps = Array.isArray(dataObj?.steps) ? dataObj.steps : [];
                        window.__aiAskState.planSnapshot = steps;
                        aiAskPushTaskTimeline({ type: 'plan', title: `计划更新`, detail: `${steps.length} steps`, taskId: progressTaskId });
                        aiAskSetRuntimeHint(`计划已更新：${steps.length}个步骤`, 'info');
                    } else if (stage === 'retrieval_update') {
                        const picked = Number(dataObj?.picked_count || 0);
                        const used = Number(dataObj?.used_tokens || 0);
                        window.__aiAskState.retrievalSnapshot = {
                            picked_count: picked,
                            used_tokens: used,
                            budget_tokens: Number(dataObj?.budget_tokens || 0),
                            type_breakdown: (dataObj?.type_breakdown && typeof dataObj.type_breakdown === 'object') ? dataObj.type_breakdown : {},
                        };
                        aiAskPushTaskTimeline({ type: 'retrieval', title: '检索更新', detail: `${picked}块/${used}tok`, taskId: progressTaskId });
                        aiAskSetRuntimeHint(`检索更新：${picked}块，约${used}tokens`, 'info');
                    } else if (stage === 'llm_prepare') {
                        aiAskSetRuntimeHint('已进入LLM生成阶段，正在准备请求…', 'info');
                    } else if (stage === 'llm_request') {
                        const attempt = Number(dataObj?.attempt || 1);
                        const total = Number(dataObj?.retry_total || 1);
                        const payloadChars = Number(dataObj?.payload_chars || 0);
                        aiAskSetRuntimeHint(`LLM请求中（第${attempt}/${total}次），payload≈${payloadChars}字符`, 'info');
                    } else if (stage === 'llm_first_token') {
                        aiAskSetRuntimeHint('LLM已返回首token，正在持续生成…', 'success');
                    } else if (stage === 'llm_error') {
                        aiAskSetRuntimeHint(`LLM请求异常，准备重试：${String(dataObj?.message || '').slice(0, 120)}`, 'warning');
                    } else if (stage === 'llm_done') {
                        aiAskSetRuntimeHint('LLM生成完成，正在落库与刷新…', 'success');
                    }
                } else if (eventName === 'compression_start') {
                    const evTaskId = String(dataObj?.task_id || window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || '').trim();
                    aiAskPushTaskTimeline({ type: 'compress', title: '上下文压缩开始', detail: '', taskId: evTaskId });
                    aiAskSetRuntimeHint('上下文接近模型窗口，正在自动压缩…', 'warning');
                } else if (eventName === 'compression_done') {
                    const evTaskId = String(dataObj?.task_id || window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || '').trim();
                    aiAskPushTaskTimeline({ type: 'compress', title: '上下文压缩完成', detail: '', taskId: evTaskId });
                    aiAskSetRuntimeHint('上下文压缩完成，继续执行同一任务…', 'success');
                } else if (eventName === 'plan_update') {
                    const steps = Array.isArray(dataObj?.steps) ? dataObj.steps : [];
                    const evTaskId = String(dataObj?.task_id || window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || '').trim();
                    window.__aiAskState.planSnapshot = steps;
                    aiAskPushTaskTimeline({ type: 'plan', title: '计划更新', detail: `${steps.length} steps`, taskId: evTaskId });
                    aiAskSetRuntimeHint(`计划已更新：${steps.length}个步骤`, 'info');
                } else if (eventName === 'retrieval_update') {
                    const picked = Number(dataObj?.picked_count || 0);
                    const used = Number(dataObj?.used_tokens || 0);
                    const evTaskId = String(dataObj?.task_id || window.__aiAskState.currentTimelineTaskId || window.__aiAskState.streamTaskId || '').trim();
                    window.__aiAskState.retrievalSnapshot = {
                        picked_count: picked,
                        used_tokens: used,
                        budget_tokens: Number(dataObj?.budget_tokens || 0),
                        type_breakdown: (dataObj?.type_breakdown && typeof dataObj.type_breakdown === 'object') ? dataObj.type_breakdown : {},
                    };
                    aiAskPushTaskTimeline({ type: 'retrieval', title: '检索更新', detail: `${picked}块/${used}tok`, taskId: evTaskId });
                    aiAskSetRuntimeHint(`检索更新：${picked}块，约${used}tokens`, 'info');
                } else if (eventName === 'delta') {
                    const delta = String(dataObj?.text || '');
                    const deltaKind = String(dataObj?.kind || 'content').toLowerCase();
                    if (delta) {
                        gotAnyDelta = true;
                        if (deltaKind === 'reasoning') {
                            window.__aiAskState.streamDraftReasoning = `${window.__aiAskState.streamDraftReasoning || ''}${delta}`;
                        } else {
                            window.__aiAskState.streamDraftText = `${window.__aiAskState.streamDraftText || ''}${delta}`;
                            if (String(window.__aiAskState.streamDraftReasoning || '').trim()) {
                                window.__aiAskState.streamThinkingCollapsed = true;
                            }
                        }
                        window.__aiAskState.streamDraftUpdatedAt = new Date().toISOString();
                        aiAskScheduleRenderMessages();
                    }
                } else if (eventName === 'done') {
                    gotDoneEvent = true;
                    streamDonePayload = dataObj || {};
                    const st = String(streamDonePayload?.status || '').toUpperCase();
                    aiAskAgentDebugLog('H1', 'app.js:aiAskSendMessageStream', 'sse_done_received', {
                        status: st,
                        result_id: String(streamDonePayload?.result_id || ''),
                        reader_done: Boolean(done)
                    });
                    aiAskDebugRetrievalHint(streamDonePayload?.retrieval_meta || streamDonePayload?.context_meta?.retrieval_meta || {});
                    if (st === 'FAILED') {
                        throw new Error(String(streamDonePayload?.error_message || 'AI任务失败'));
                    }
                } else if (eventName === 'error') {
                    aiAskAgentDebugLog('H1', 'app.js:aiAskSendMessageStream', 'sse_error_received', {
                        message: String(dataObj?.message || '').slice(0, 200)
                    });
                    throw new Error(String(dataObj?.message || 'stream execution failed'));
                }
            }
            splitPos = buffer.indexOf('\n\n');
        }

        if (!gotAnySseEvent && (Date.now() - streamStartedAt) > firstEventTimeoutMs) {
            throw new Error('stream first event timeout');
        }
    }

    // Flush final trailing block if server ends without explicit double-newline.
    const trailing = String(buffer || '').trim();
    if (trailing) {
        const { eventName, dataObj } = aiAskReadSseEvent(trailing);
        if (eventName === 'done') {
            streamDonePayload = dataObj || {};
        } else if (eventName === 'error') {
            throw new Error(String(dataObj?.message || 'stream execution failed'));
        } else if (eventName === 'delta') {
            const delta = String(dataObj?.text || '');
            const deltaKind = String(dataObj?.kind || 'content').toLowerCase();
            if (delta) {
                gotAnyDelta = true;
                if (deltaKind === 'reasoning') {
                    window.__aiAskState.streamDraftReasoning = `${window.__aiAskState.streamDraftReasoning || ''}${delta}`;
                } else {
                    window.__aiAskState.streamDraftText = `${window.__aiAskState.streamDraftText || ''}${delta}`;
                    if (String(window.__aiAskState.streamDraftReasoning || '').trim()) {
                        window.__aiAskState.streamThinkingCollapsed = true;
                    }
                }
                window.__aiAskState.streamDraftUpdatedAt = new Date().toISOString();
                aiAskScheduleRenderMessages();
            }
        }
    }

    if (String(window.__aiAskState.streamDraftReasoning || '').trim()) {
        window.__aiAskState.streamThinkingCollapsed = true;
    }

    const doneResultId = String(streamDonePayload?.result_id || '').trim();
    const draftReasoningFinal = String(window.__aiAskState.streamDraftReasoning || '').trim();
    if (doneResultId && draftReasoningFinal) {
        if (!window.__aiAskState.reasoningCacheByResultId || typeof window.__aiAskState.reasoningCacheByResultId !== 'object') {
            window.__aiAskState.reasoningCacheByResultId = {};
        }
        window.__aiAskState.reasoningCacheByResultId[doneResultId] = draftReasoningFinal;
    }

    if (!streamDonePayload && String(window.__aiAskState.streamDraftText || '').trim()) {
        aiAskSetRuntimeHint('流式输出中断，正在自动跟踪同任务最终状态…', 'warning');
        const trackedTaskId = String(window.__aiAskState.streamTaskId || '').trim();
        if (trackedTaskId) {
            await aiAskWaitTaskCompletion(sid, trackedTaskId, { timeoutMs: 900000, intervalMs: 2000 });
            await window.aiAskSelectSession(sid);
            return;
        }
    }
    if (!gotAnyDelta && !streamDonePayload) {
        throw new Error('stream ended without delta');
    }
    aiAskAgentDebugLog('H3', 'app.js:aiAskSendMessageStream', 'stream_loop_exited', {
        got_done_event: gotDoneEvent,
        got_any_delta: gotAnyDelta,
        stream_done_payload: Boolean(streamDonePayload)
    });
    await window.aiAskSelectSession(sid);
    aiAskSetRuntimeHint('AI回复已完成', 'success');
}

function aiAskRenderResultPreview() {
    const preview = document.getElementById('aiAskResultPreview');
    if (!preview) return;
    const detail = window.__aiAskState.currentSessionDetail;
    const session = detail?.session || {};
    const tasks = Array.isArray(detail?.tasks) ? detail.tasks : [];
    const results = Array.isArray(detail?.results) ? detail.results : [];
    const resultMap = {};
    results.forEach((x) => {
        const rid = String(x?.result_id || '').trim();
        if (rid) resultMap[rid] = x;
    });
    const sourceLabel = aiAskEsc(aiAskText(session.source_name || session.source_id, '-'));
    const typeLabel = aiAskEsc(aiAskResolveSessionType(session.analysis_type, session.skill_code));
    if (!tasks.length) {
        preview.innerHTML = `
            <div class="ai-ask-result-card">
                <div class="ai-ask-result-head">当前会话信息</div>
                <div class="ai-ask-result-meta">数据源：${sourceLabel}</div>
                <div class="ai-ask-result-meta">会话类型：${typeLabel}</div>
                <div class="empty-state"><p>暂无任务记录</p></div>
            </div>
        `;
        return;
    }
    const rowsTask = tasks.slice(0, 20);
    const runKpiCache = (window.__aiAskState.skillRunKpiCache && typeof window.__aiAskState.skillRunKpiCache === 'object')
        ? window.__aiAskState.skillRunKpiCache
        : {};
    const rows = rowsTask.map((task) => {
        const tid = aiAskEsc(aiAskText(task.task_id, '-'));
        const status = aiAskEsc(aiAskText(task.status, '-'));
        const skill = aiAskEsc(aiAskResolveSessionType(task.analysis_type, task.skill_code));
        const created = aiAskEsc(aiAskText(task.created_at, '-'));
        const skillRunId = String(task?.skill_run_id || '').trim();
        const kpi = skillRunId ? runKpiCache[skillRunId] : null;
        const kpiCell = kpi ? aiAskEsc(aiAskText(kpi.ratio, '-')) : (skillRunId ? '计算中...' : '-');
        const retrieval = (task?.input?.retrieval_meta && typeof task.input.retrieval_meta === 'object') ? task.input.retrieval_meta : {};
        const retrievalChunks = Number(retrieval?.retrieval_chunks_count || 0);
        const retrievalTokens = Number(retrieval?.retrieval_used_tokens || 0);
        const retrievalCell = retrievalChunks || retrievalTokens
            ? `${aiAskEsc(String(retrievalChunks))}块 / ${aiAskEsc(String(retrievalTokens))}tok`
            : '-';
        const tidRaw = String(task.task_id || '').trim();
        const rid = String(task.output_result_id || '').trim();
        const hasResult = Boolean(rid && resultMap[rid]);
        const detailBtn = hasResult
            ? `<button class="btn btn-secondary btn-sm" onclick="aiAskOpenResultDetail('${aiAskEsc(rid)}')">查看结果</button>`
            : '<button class="btn btn-secondary btn-sm" disabled>无结果</button>';
        const taskBtn = tidRaw
            ? `<button class="btn btn-secondary btn-sm" onclick="aiAskOpenTaskDetail('${aiAskEsc(tidRaw)}')">查看任务详情</button>`
            : '<button class="btn btn-secondary btn-sm" disabled>任务缺失</button>';
        return `
            <tr>
                <td>${tid}</td>
                <td>${status}</td>
                <td>${skill}</td>
                <td>${kpiCell}</td>
                <td>${retrievalCell}</td>
                <td>${created}</td>
                <td>${detailBtn} ${taskBtn}</td>
            </tr>
        `;
    }).join('');
    preview.innerHTML = `
        <div class="ai-ask-result-card">
            <div class="ai-ask-result-head">当前会话任务详情</div>
            <div class="ai-ask-result-meta">数据源：${sourceLabel}</div>
            <div class="ai-ask-result-meta">会话类型：${typeLabel}</div>
            <div class="data-table-responsive ai-ask-task-preview-table">
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>任务ID</th>
                            <th>状态</th>
                            <th>类型</th>
                            <th>Agent完成度</th>
                            <th>检索</th>
                            <th>时间</th>
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>
        </div>
    `;
    window.__aiAskState.taskPreviewRenderSeq = Number(window.__aiAskState.taskPreviewRenderSeq || 0) + 1;
    const renderSeq = window.__aiAskState.taskPreviewRenderSeq;
    aiAskBackfillTaskPreviewKpi(rowsTask, renderSeq).catch(() => {});
}

window.aiAskOpenResultDetail = function (resultId) {
    const detail = window.__aiAskState.currentSessionDetail;
    const rows = Array.isArray(detail?.results) ? detail.results : [];
    const item = rows.find((x) => String(x.result_id || '') === String(resultId || ''));
    if (!item) {
        showNotification('结果不存在或已刷新', 'warning');
        return;
    }
    const structured = item.structured || {};
    const markdown = aiAskEsc(aiAskText(item.detail_markdown, ''));
    const llm = structured.llm || {};
    const queryFocusApplied = structured.query_focus_applied || {};
    const payloadStats = (llm.payload_stats && typeof llm.payload_stats === 'object') ? llm.payload_stats : {};
    const llmDiagHtml = (payloadStats.structured_top_tables_count !== undefined || payloadStats.query_focused_has_evidence !== undefined)
        ? `
            <div class="ai-ask-llm-meta" style="margin-top:6px;">
                <div><strong>结构化表数(top_tables)：</strong>${aiAskEsc(aiAskText(payloadStats.structured_top_tables_count, '-'))}</div>
                <div><strong>送入LLM表数：</strong>${aiAskEsc(aiAskText(payloadStats.top_tables_count, '-'))}</div>
                <div><strong>问题聚焦有证据(有效)：</strong>${aiAskEsc(payloadStats.query_focused_has_evidence === true ? '是' : (payloadStats.query_focused_has_evidence === false ? '否' : '-'))}</div>
                <div><strong>分词命中/探查上下文：</strong>${aiAskEsc(payloadStats.query_focused_token_match_has_evidence === true ? '是' : (payloadStats.query_focused_token_match_has_evidence === false ? '否' : '-'))}/${aiAskEsc(payloadStats.query_focused_probe_context_has_evidence === true ? '是' : (payloadStats.query_focused_probe_context_has_evidence === false ? '否' : '-'))}</div>
                <div><strong>聚焦命中(表/字段)：</strong>${aiAskEsc(aiAskText(payloadStats.query_focused_table_hits, '0'))}/${aiAskEsc(aiAskText(payloadStats.query_focused_field_hits, '0'))}</div>
                <div><strong>检索块数/Token：</strong>${aiAskEsc(aiAskText(payloadStats.retrieval_chunks_count, '0'))}/${aiAskEsc(aiAskText(payloadStats.retrieval_used_tokens, '0'))}</div>
                <div><strong>LLM payload字符数：</strong>${aiAskEsc(aiAskText(payloadStats.payload_chars, '0'))}</div>
                <div><strong>Payload来源：</strong>${aiAskEsc(aiAskText(payloadStats.payload_source, payloadStats.prompt_source || '-'))}</div>
                <div><strong>Payload与structured一致：</strong>${aiAskEsc(payloadStats.llm_payload_matches_structured === true ? '是' : (payloadStats.llm_payload_matches_structured === false ? '否' : '-'))}</div>
                <div><strong>Prompt来源：</strong>${aiAskEsc(aiAskText(payloadStats.prompt_source, '-'))}</div>
                <div><strong>Prompt未替换占位符：</strong>${aiAskEsc(payloadStats.prompt_has_unreplaced_placeholder === true ? '是' : (payloadStats.prompt_has_unreplaced_placeholder === false ? '否' : '-'))}</div>
                <div><strong>已追加探查上下文：</strong>${aiAskEsc(payloadStats.probe_context_appended === true ? '是' : (payloadStats.probe_context_appended === false ? '否' : '-'))}</div>
            </div>
        `
        : '';
    const llmInfoHtml = `
        <div class="ai-ask-llm-meta">
            <div><strong>LLM状态：</strong>${aiAskEsc(aiAskText(llm.status, 'SKIPPED'))}</div>
            <div><strong>模型：</strong>${aiAskEsc(aiAskText(item.model_name || llm.model_name, '-'))}</div>
            <div><strong>返回格式：</strong>${aiAskEsc(aiAskText(llm.response_format, '-'))}</div>
            <div><strong>输入Token：</strong>${aiAskEsc(aiAskText(llm.tokens_input ?? item.tokens_input ?? 0, '0'))}</div>
            <div><strong>输出Token：</strong>${aiAskEsc(aiAskText(llm.tokens_output ?? item.tokens_output ?? 0, '0'))}</div>
            <div><strong>错误：</strong>${aiAskEsc(aiAskText(llm.error, '-'))}</div>
        </div>
        ${llmDiagHtml}
    `;
    const aiAskSkillPanel = (() => {
        const codeSkill = (structured?.code_skill && typeof structured.code_skill === 'object') ? structured.code_skill : {};
        const assetSkill = (structured?.asset_skill && typeof structured.asset_skill === 'object') ? structured.asset_skill : {};
        const lineageSkill = (structured?.lineage_skill && typeof structured.lineage_skill === 'object') ? structured.lineage_skill : {};
        const synonymSkill = (structured?.synonym_skill && typeof structured.synonym_skill === 'object') ? structured.synonym_skill : {};
        const generalSkill = (structured?.general_skill && typeof structured.general_skill === 'object') ? structured.general_skill : {};

        const codeSummary = (codeSkill?.summary && typeof codeSkill.summary === 'object') ? codeSkill.summary : {};
        const codeTranslation = (codeSkill?.translation && typeof codeSkill.translation === 'object') ? codeSkill.translation : {};
        const assetSummary = (assetSkill?.summary && typeof assetSkill.summary === 'object') ? assetSkill.summary : {};
        const generalSummary = (generalSkill?.summary && typeof generalSkill.summary === 'object') ? generalSkill.summary : {};
        const lineagePaths = Array.isArray(lineageSkill?.ranked_paths) ? lineageSkill.ranked_paths : (Array.isArray(lineageSkill?.lineage_paths) ? lineageSkill.lineage_paths : []);
        const synonymClusters = Array.isArray(structured?.synonym_clusters) ? structured.synonym_clusters : [];
        const rankedHighlights = Array.isArray(generalSkill?.highlights) ? generalSkill.highlights : [];
        const rankedClasses = Array.isArray(assetSkill?.ranked_asset_classes) ? assetSkill.ranked_asset_classes : [];
        const knowledgeHits = Array.isArray(assetSkill?.knowledge_hits) ? assetSkill.knowledge_hits : [];
        const highRiskRows = Array.isArray(codeSkill?.high_risk_rows) ? codeSkill.high_risk_rows : [];

        const codeTopHtml = aiAskTopRowsDetails('高风险明细', highRiskRows, (r) => {
            const tableName = aiAskText(r?.table_name, '-');
            const fieldName = aiAskText(r?.field_name, '-');
            const codeValue = aiAskText(r?.code_value, '-');
            const mapped = aiAskText(r?.mapped_value || r?.standard_value, '-');
            const risk = aiAskText(r?.risk_level, '-');
            return `${aiAskEsc(`${tableName}.${fieldName}`)} | code=${aiAskEsc(codeValue)} | 映射=${aiAskEsc(mapped)} | 风险=${aiAskEsc(risk)}`;
        }, 5);
        const codeTranslationTopHtml = aiAskTopRowsDetails('翻译样例', (Array.isArray(codeTranslation?.rows) ? codeTranslation.rows : []), (r) => {
            const tableId = aiAskText(r?.code_table_id, '-');
            const codeValue = aiAskText(r?.code_value, '-');
            const codeName = aiAskText(r?.code_name, '-');
            return `${aiAskEsc(tableId)} | ${aiAskEsc(codeValue)} -> ${aiAskEsc(codeName)}`;
        }, 8);
        const assetClassTopHtml = aiAskTopRowsDetails('优先资产分类', rankedClasses, (r) => {
            const name = aiAskText(r?.asset_class || r?.class_name, '-');
            const score = aiAskText(r?.score, '-');
            const reason = aiAskText(r?.reason, '-');
            return `${aiAskEsc(name)} | score=${aiAskEsc(score)} | ${aiAskEsc(reason)}`;
        }, 5);
        const knowledgeTopHtml = aiAskTopRowsDetails('知识命中', knowledgeHits, (r) => {
            const title = aiAskText(r?.title || r?.name, '-');
            const source = aiAskText(r?.source || r?.doc_id, '-');
            const score = aiAskText(r?.score, '-');
            return `${aiAskEsc(title)} | source=${aiAskEsc(source)} | score=${aiAskEsc(score)}`;
        }, 5);
        const lineageTopHtml = aiAskTopRowsDetails('排序路径', lineagePaths, (r) => {
            const p = Array.isArray(r?.path_nodes)
                ? r.path_nodes.map((x) => aiAskText(x?.label || x?.name || x?.id, '')).filter(Boolean).join(' -> ')
                : aiAskText(r?.path_text || r?.path || r?.description, '-');
            const score = aiAskText(r?.score, '-');
            return `${aiAskEsc(p)} | score=${aiAskEsc(score)}`;
        }, 5);
        const synonymTopHtml = aiAskTopRowsDetails('排序同义词聚类', synonymClusters, (r) => {
            const cluster = aiAskText(r?.cluster_name || r?.cluster_key, '-');
            const score = aiAskText(r?.score, '-');
            const terms = Array.isArray(r?.terms) ? r.terms.slice(0, 4).map((x) => aiAskText(x, '')).filter(Boolean).join(', ') : '';
            return `${aiAskEsc(cluster)} | score=${aiAskEsc(score)}${terms ? ` | terms=${aiAskEsc(terms)}` : ''}`;
        }, 5);
        const highlightTopHtml = aiAskTopRowsDetails('排序洞察', rankedHighlights, (r) => {
            const title = aiAskText(r?.title, '-');
            const score = aiAskText(r?.score, '-');
            const content = aiAskText(r?.content || r?.summary, '-');
            return `${aiAskEsc(title)} | score=${aiAskEsc(score)} | ${aiAskEsc(content)}`;
        }, 5);

        const codeHtml = Object.keys(codeSkill).length
            ? `
                <h5>Code Skill</h5>
                <div class="ai-ask-llm-meta">
                    <div><strong>高风险项：</strong>${aiAskEsc(aiAskText(highRiskRows.length, '0'))}</div>
                    <div><strong>样本绑定：</strong>${aiAskEsc(aiAskText(codeSummary.sample_binding_count, '0'))}</div>
                    <div><strong>字典行数：</strong>${aiAskEsc(aiAskText(codeSummary.dictionary_rows_count, '0'))}</div>
                    <div><strong>完整翻译：</strong>${aiAskEsc(aiAskText(codeTranslation.enabled ? '是' : '否', '否'))}</div>
                    <div><strong>翻译行数：</strong>${aiAskEsc(aiAskText(codeTranslation.row_count, '0'))}</div>
                </div>
                ${codeTopHtml}
                ${codeTranslationTopHtml}
              `
            : '';
        const assetHtml = Object.keys(assetSkill).length
            ? `
                <h5>Asset Skill</h5>
                <div class="ai-ask-llm-meta">
                    <div><strong>知识命中：</strong>${aiAskEsc(aiAskText(knowledgeHits.length, '0'))}</div>
                    <div><strong>资产分类：</strong>${aiAskEsc(aiAskText(assetSummary.asset_class_rows_count, '0'))}</div>
                    <div><strong>优先级分类：</strong>${aiAskEsc(aiAskText(rankedClasses.length, '0'))}</div>
                </div>
                ${assetClassTopHtml}
                ${knowledgeTopHtml}
              `
            : '';
        const lineageHtml = Object.keys(lineageSkill).length
            ? `
                <h5>Lineage Skill</h5>
                <div class="ai-ask-llm-meta">
                    <div><strong>焦点表：</strong>${aiAskEsc(aiAskText((lineageSkill?.summary || {}).focus_table_count, '0'))}</div>
                    <div><strong>路径总数：</strong>${aiAskEsc(aiAskText((lineageSkill?.summary || {}).lineage_path_count, '0'))}</div>
                    <div><strong>排序路径：</strong>${aiAskEsc(aiAskText(lineagePaths.length, '0'))}</div>
                </div>
                ${lineageTopHtml}
              `
            : '';
        const synonymHtml = Object.keys(synonymSkill).length
            ? `
                <h5>Synonym Skill</h5>
                <div class="ai-ask-llm-meta">
                    <div><strong>聚类数：</strong>${aiAskEsc(aiAskText(synonymSkill.cluster_count, '0'))}</div>
                    <div><strong>排序聚类：</strong>${aiAskEsc(aiAskText(synonymClusters.length, '0'))}</div>
                </div>
                ${synonymTopHtml}
              `
            : '';
        const generalHtml = Object.keys(generalSkill).length
            ? `
                <h5>General Skill</h5>
                <div class="ai-ask-llm-meta">
                    <div><strong>洞察总数：</strong>${aiAskEsc(aiAskText(generalSummary.highlight_count, '0'))}</div>
                    <div><strong>排序洞察：</strong>${aiAskEsc(aiAskText(rankedHighlights.length, '0'))}</div>
                </div>
                ${highlightTopHtml}
              `
            : '';
        const full = `${codeHtml}${assetHtml}${lineageHtml}${synonymHtml}${generalHtml}`;
        if (!full.trim()) return '';
        return `<h4>技能摘要视图</h4>${full}<hr/>`;
    })();
    const queryFocusHtml = queryFocusApplied.used_fallback
        ? `<div class="ai-ask-llm-meta"><div><strong>问答校正：</strong>已启用问题聚焦回退（${aiAskEsc(aiAskText(queryFocusApplied.fallback_reason, '-'))}）</div></div>`
        : '';
    const latestTask = Array.isArray(detail?.tasks) ? (detail.tasks[0] || null) : null;
    const resultTask = (Array.isArray(detail?.tasks) ? detail.tasks : []).find((x) => String(x?.output_result_id || '') === String(item?.result_id || '')) || null;
    const timelineTaskId = String(resultTask?.task_id || latestTask?.task_id || '').trim();
    const byTask = (window.__aiAskState.taskTimelineByTaskId && typeof window.__aiAskState.taskTimelineByTaskId === 'object')
        ? window.__aiAskState.taskTimelineByTaskId
        : {};
    const timeline = (timelineTaskId && Array.isArray(byTask[timelineTaskId]))
        ? byTask[timelineTaskId]
        : [];
    const timelineHtml = timeline.length
        ? `<div class="ai-ask-llm-meta">${timeline.map((x) => `<div>[${aiAskEsc(aiAskText(x.at, '-'))}] ${aiAskEsc(aiAskText(x.title, '-'))} ${aiAskEsc(aiAskText(x.detail, ''))}</div>`).join('')}</div>`
        : '<div class="empty-state"><p>暂无任务时间线记录</p></div>';
    const skillCode = aiAskText(item.skill_code || latestTask?.skill_code, '');
    const skillRunId = aiAskText(latestTask?.skill_run_id, '');
    const skillMetaHtml = (skillCode || skillRunId)
        ? `<div class="ai-ask-llm-meta"><div><strong>Skill：</strong>${aiAskEsc(skillCode || '-')}</div><div><strong>Skill Run：</strong>${aiAskEsc(skillRunId || '-')}</div></div>`
        : '';
    const skillRunOpsHtml = skillRunId
        ? `<div style="margin:8px 0;"><button class="btn btn-secondary btn-sm" onclick="aiAskLoadSkillRunDetail('${aiAskEsc(skillRunId)}', true)">刷新Skill运行详情</button></div>`
        : '';
    const html = `
        <div class="ai-ask-result-detail">
            <div><strong>标题：</strong>${aiAskEsc(aiAskText(item.title, '-'))}</div>
            <div><strong>类型：</strong>${aiAskEsc(aiAskText(item.result_type, '-'))}</div>
            <div><strong>摘要：</strong>${aiAskEsc(aiAskText(item.summary_text, '-'))}</div>
            ${llmInfoHtml}
            ${queryFocusHtml}
            ${aiAskSkillPanel}
            ${skillMetaHtml}
            <h4>任务时间线</h4>
            ${timelineHtml}
            <hr/>
            <h4>报告正文</h4>
            <pre class="ai-ask-json-pre">${markdown}</pre>
            <h4>结构化结果(JSON)</h4>
            <pre class="ai-ask-json-pre">${aiAskEsc(JSON.stringify(structured, null, 2))}</pre>
            <hr/>
            <h4>Skill运行链路</h4>
            ${skillRunOpsHtml}
            <div id="aiAskSkillRunDetailWrap">${skillRunId ? '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载Skill运行详情...</div>' : '<div class="empty-state"><p>当前结果未关联Skill Run</p></div>'}</div>
        </div>
    `;
    showModal('AI问数结果详情', html);
    if (skillRunId) {
        window.aiAskLoadSkillRunDetail(skillRunId, false);
    }
};

window.aiAskLoadSkillRunDetail = async function (runRef, silent) {
    const ref = String(runRef || '').trim();
    const wrap = document.getElementById('aiAskSkillRunDetailWrap');
    if (!ref || !wrap) return;
    if (!silent) {
        wrap.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 刷新Skill运行详情...</div>';
    }
    try {
        const data = await aiAskApi(`/ai-ask/skill-runs/${encodeURIComponent(ref)}`);
        const run = data?.run || {};
        const steps = Array.isArray(data?.steps) ? data.steps : [];
        const artifacts = Array.isArray(data?.artifacts) ? data.artifacts : [];
        const plannerStep = steps.find((x) => String(x?.step_code || '') === 'agent_planner') || null;
        const criticStep = steps.find((x) => String(x?.step_code || '') === 'agent_critic') || null;
        const plannerOut = (plannerStep && plannerStep.output && typeof plannerStep.output === 'object') ? plannerStep.output : {};
        const criticOut = (criticStep && criticStep.output && typeof criticStep.output === 'object') ? criticStep.output : {};
        const planSteps = Array.isArray(plannerOut?.steps) ? plannerOut.steps : [];
        const fallbackReasons = Array.isArray(criticOut?.fallback_reasons) ? criticOut.fallback_reasons.filter(Boolean) : [];
        const keyNewSteps = steps.filter((x) => [
            'distinct_sample_bind',
            'code_risk_rank',
            'knowledge_retrieve',
            'asset_class_rank',
            'lineage_focus_bind',
            'lineage_path_rank',
            'synonym_cluster_rank',
            'general_highlight_rank',
        ].includes(String(x?.step_code || '')));
        const keyNewStepsHtml = keyNewSteps.length
            ? `<div><strong>新增关键步骤：</strong>${aiAskEsc(keyNewSteps.map((x) => aiAskText(x?.step_code, '-')).join(', '))}</div>`
            : '<div><strong>新增关键步骤：</strong>-</div>';
        const planStepsHtml = planSteps.length
            ? `<ol style="margin:6px 0 0 18px;">${planSteps.map((x) => `<li>${aiAskEsc(aiAskText(x?.name, '-'))}：${aiAskEsc(aiAskText(x?.goal, '-'))}</li>`).join('')}</ol>`
            : '<span>-</span>';
        const agentViewHtml = (plannerStep || criticStep)
            ? `
                <h5>Agent视图</h5>
                <div class="ai-ask-llm-meta">
                    <div><strong>Planner状态：</strong>${aiAskEsc(aiAskText(plannerStep?.status, '-'))}</div>
                    <div><strong>Critic状态：</strong>${aiAskEsc(aiAskText(criticStep?.status, '-'))}</div>
                    <div><strong>证据命中：</strong>${aiAskEsc(aiAskText(criticOut?.has_evidence, '-'))}</div>
                    <div><strong>一致性：</strong>${aiAskEsc(aiAskText(criticOut?.consistency_ok, '-'))}</div>
                    <div><strong>风险等级：</strong>${aiAskEsc(aiAskText(criticOut?.risk_level, '-'))}</div>
                    <div><strong>回退原因：</strong>${aiAskEsc(fallbackReasons.join(', ') || '-')}</div>
                    <div><strong>命中表/字段：</strong>${aiAskEsc(aiAskText(criticOut?.table_hit_count, '0'))}/${aiAskEsc(aiAskText(criticOut?.field_hit_count, '0'))}</div>
                    ${keyNewStepsHtml}
                    <div><strong>规划步骤：</strong>${planStepsHtml}</div>
                </div>
            `
            : '';
        const stepsHtml = steps.length
            ? `
                <div class="data-table-responsive">
                    <table class="data-table">
                        <thead><tr><th>#</th><th>Step</th><th>类型</th><th>状态</th><th>耗时(ms)</th><th>行数</th><th>错误</th><th>输入/输出</th></tr></thead>
                        <tbody>
                            ${steps.map((s) => `
                                <tr>
                                    <td>${aiAskEsc(aiAskText(s.step_order, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.step_code, '-'))}<br/><small>${aiAskEsc(aiAskText(s.step_name, '-'))}</small></td>
                                    <td>${aiAskEsc(aiAskText(s.step_type, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.status, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.duration_ms, '0'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.row_count, '0'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.error_message, '-'))}</td>
                                    <td>
                                        <details>
                                            <summary>查看</summary>
                                            <div><strong>input:</strong><pre class="ai-ask-json-pre">${aiAskEsc(JSON.stringify(s.input || {}, null, 2))}</pre></div>
                                            <div><strong>output:</strong><pre class="ai-ask-json-pre">${aiAskEsc(JSON.stringify(s.output || {}, null, 2))}</pre></div>
                                        </details>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            `
            : '<div class="empty-state"><p>暂无Step记录</p></div>';
        const artifactsHtml = artifacts.length
            ? `
                <div class="data-table-responsive">
                    <table class="data-table">
                        <thead><tr><th>类型</th><th>文件名</th><th>大小(bytes)</th><th>创建时间</th><th>操作</th></tr></thead>
                        <tbody>
                            ${artifacts.map((a) => `
                                <tr>
                                    <td>${aiAskEsc(aiAskText(a.artifact_type, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(a.file_name, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(a.file_size_bytes, '0'))}</td>
                                    <td>${aiAskEsc(aiAskText(a.created_at, '-'))}</td>
                                    <td>
                                        <button class="btn btn-secondary btn-sm" onclick="aiAskOpenArtifactDetail('${aiAskEsc(aiAskText(a.artifact_id, ''))}')">查看详情</button>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            `
            : '<div class="empty-state"><p>暂无Artifact</p></div>';
        const rerunOpsHtml = run?.run_id
            ? `<div style="margin:8px 0;">
                    <button class="btn btn-secondary btn-sm" onclick="aiAskRerunSkillRun('${aiAskEsc(aiAskText(run.run_id, ''))}','full')">全量重跑</button>
                    <button class="btn btn-secondary btn-sm" style="margin-left:6px;" onclick="aiAskRerunSkillRun('${aiAskEsc(aiAskText(run.run_id, ''))}','from_failed')">从失败步骤重跑</button>
               </div>`
            : '';
        wrap.innerHTML = `
            <div class="ai-ask-llm-meta">
                <div><strong>Run ID：</strong>${aiAskEsc(aiAskText(run.run_id, '-'))}</div>
                <div><strong>Skill：</strong>${aiAskEsc(aiAskText(run.skill_code, '-'))} v${aiAskEsc(aiAskText(run.skill_version, '1'))}</div>
                <div><strong>状态：</strong>${aiAskEsc(aiAskText(run.status, '-'))}</div>
                <div><strong>Token(入/出)：</strong>${aiAskEsc(aiAskText(run.tokens_input, '0'))}/${aiAskEsc(aiAskText(run.tokens_output, '0'))}</div>
                <div><strong>耗时(s)：</strong>${aiAskEsc(aiAskText(run.duration_sec, '0'))}</div>
                <div><strong>错误：</strong>${aiAskEsc(aiAskText(run.error_message, '-'))}</div>
            </div>
            ${rerunOpsHtml}
            ${agentViewHtml}
            <h5>执行步骤</h5>
            ${stepsHtml}
            <h5 style="margin-top:8px;">产物</h5>
            ${artifactsHtml}
        `;
    } catch (err) {
        wrap.innerHTML = `<div class="empty-state"><p>加载Skill运行详情失败: ${aiAskEsc(err.message || err)}</p></div>`;
    }
};

window.aiAskRerunSkillRun = async function (runRef, mode) {
    const ref = String(runRef || '').trim();
    const m = String(mode || 'full').trim().toLowerCase();
    if (!ref) {
        showNotification('Skill Run ID为空', 'warning');
        return;
    }
    if (!['full', 'from_failed'].includes(m)) {
        showNotification('重跑模式不支持', 'warning');
        return;
    }
    showLoading();
    try {
        await aiAskApi(`/ai-ask/skill-runs/${encodeURIComponent(ref)}/rerun`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: m })
        });
        showNotification(m === 'full' ? '已提交全量重跑' : '已提交从失败步骤重跑', 'success');
        if (window.__aiAskState.currentSessionId) {
            await window.aiAskSelectSession(window.__aiAskState.currentSessionId);
        }
    } catch (err) {
        showNotification(`提交重跑失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

async function aiAskLoadSessions(autoSelect = true) {
    const params = new URLSearchParams();
    params.set('page', '1');
    params.set('per_page', '100');
    params.set('sort_by', 'created_at');
    params.set('sort_order', 'desc');
    const keyword = String(window.__aiAskState.sessionFilterKeyword || '').trim();
    const analysisType = String(window.__aiAskState.sessionFilterAnalysisType || '').trim().toLowerCase();
    const sourceId = String(window.__aiAskState.sessionFilterSourceId || '').trim();
    const createdFrom = String(window.__aiAskState.sessionFilterCreatedFrom || '').trim();
    const createdTo = String(window.__aiAskState.sessionFilterCreatedTo || '').trim();
    if (keyword) params.set('keyword', keyword);
    if (analysisType) params.set('analysis_type', analysisType);
    if (sourceId) params.set('source_id', sourceId);
    if (createdFrom) params.set('created_from', createdFrom);
    if (createdTo) params.set('created_to', createdTo);

    const data = await aiAskApi(`/ai-ask/sessions?${params.toString()}`);
    window.__aiAskState.sessions = Array.isArray(data?.items) ? data.items : [];
    if (autoSelect) {
        const current = String(window.__aiAskState.currentSessionId || '');
        const exists = window.__aiAskState.sessions.find((x) => String(x.session_id || '') === current);
        if (!exists) {
            window.__aiAskState.currentSessionId = window.__aiAskState.sessions[0]?.session_id || '';
        }
    }
    aiAskRenderSessionList();
}

window.aiAskApplySessionFilters = async function () {
    window.__aiAskState.sessionFilterKeyword = String(document.getElementById('aiAskSessionFilterKeyword')?.value || '').trim();
    window.__aiAskState.sessionFilterAnalysisType = String(document.getElementById('aiAskSessionFilterAnalysisType')?.value || '').trim().toLowerCase();
    window.__aiAskState.sessionFilterSourceId = String(document.getElementById('aiAskSessionFilterSource')?.value || '').trim();
    window.__aiAskState.sessionFilterCreatedFrom = String(document.getElementById('aiAskSessionFilterFrom')?.value || '').trim();
    window.__aiAskState.sessionFilterCreatedTo = String(document.getElementById('aiAskSessionFilterTo')?.value || '').trim();
    try {
        await aiAskLoadSessions(true);
        if (window.__aiAskState.currentSessionId) {
            await window.aiAskSelectSession(window.__aiAskState.currentSessionId);
        } else {
            aiAskRenderMessages();
            aiAskRenderResultPreview();
            aiAskRenderPendingAttachments();
            const metaEl = document.getElementById('aiAskCurrentSessionMeta');
            if (metaEl) metaEl.innerHTML = '';
        }
    } catch (err) {
        showNotification(`会话筛选失败: ${err.message || err}`, 'error');
    }
};

window.aiAskResetSessionFilters = async function () {
    window.__aiAskState.sessionFilterKeyword = '';
    window.__aiAskState.sessionFilterAnalysisType = '';
    window.__aiAskState.sessionFilterSourceId = '';
    window.__aiAskState.sessionFilterCreatedFrom = '';
    window.__aiAskState.sessionFilterCreatedTo = '';
    const keywordEl = document.getElementById('aiAskSessionFilterKeyword');
    const statusEl = document.getElementById('aiAskSessionFilterAnalysisType');
    const sourceEl = document.getElementById('aiAskSessionFilterSource');
    const fromEl = document.getElementById('aiAskSessionFilterFrom');
    const toEl = document.getElementById('aiAskSessionFilterTo');
    if (keywordEl) keywordEl.value = '';
    if (statusEl) statusEl.value = '';
    if (sourceEl) sourceEl.value = '';
    if (fromEl) fromEl.value = '';
    if (toEl) toEl.value = '';
    await window.aiAskApplySessionFilters();
};

window.aiAskSelectSession = async function (sessionId) {
    const sid = String(sessionId || '').trim();
    if (!sid) return;
    window.__aiAskState.currentSessionId = sid;
    aiAskRenderSessionList();
    const data = await aiAskApi(`/ai-ask/sessions/${encodeURIComponent(sid)}`);
    window.__aiAskState.currentSessionDetail = data;
    window.__aiAskState.pendingAttachments = [];
    aiAskRenderMessages();
    aiAskRenderResultPreview();
    aiAskRenderPendingAttachments();
    const tasks = Array.isArray(data?.tasks) ? data.tasks : [];
    const latestTaskId = String(tasks[0]?.task_id || '').trim();
    aiAskRenderTaskLogPanel(latestTaskId);
    const metaEl = document.getElementById('aiAskCurrentSessionMeta');
    if (metaEl) {
        const session = data?.session || {};
        const sourceText = aiAskEsc(aiAskText(session.source_name || session.source_id, '-'));
        const typeText = aiAskEsc(aiAskResolveSessionType(session.analysis_type, session.skill_code));
        const sidText = aiAskEsc(aiAskText(session.session_id, '-'));
        metaEl.innerHTML = `
            <span class="ai-ask-tag">当前会话: ${sidText}</span>
            <span class="ai-ask-tag">数据源: ${sourceText}</span>
            <span class="ai-ask-tag">类型: ${typeText}</span>
        `;
    }
};

window.aiAskOpenTaskDetail = async function (taskId) {
    const tid = String(taskId || '').trim();
    if (!tid) {
        showNotification('任务ID为空', 'warning');
        return;
    }
    showLoading();
    try {
        const data = await aiAskApi(`/ai-ask/tasks/${encodeURIComponent(tid)}`);
        const task = (data && typeof data.task === 'object') ? data.task : {};
        const statusRaw = String(task?.status || '-').trim();
        const status = aiAskEsc(statusRaw);
        const errorText = aiAskEsc(aiAskText(task?.error_message, '-'));
        const createdAt = aiAskEsc(aiAskText(task?.created_at, '-'));
        const startedAt = aiAskEsc(aiAskText(task?.started_at, '-'));
        const endedAt = aiAskEsc(aiAskText(task?.ended_at, '-'));
        const duration = aiAskEsc(aiAskText(task?.duration_sec, '-'));
        const analysisType = aiAskEsc(aiAskResolveSessionType(task?.analysis_type, task?.skill_code));
        const inputJson = aiAskEsc(JSON.stringify(task?.input || {}, null, 2));
        const byTask = (window.__aiAskState.taskTimelineByTaskId && typeof window.__aiAskState.taskTimelineByTaskId === 'object')
            ? window.__aiAskState.taskTimelineByTaskId
            : {};
        const timeline = Array.isArray(byTask[tid]) ? byTask[tid] : [];
        const timelineHtml = timeline.length
            ? `<div class="ai-ask-llm-meta">${timeline.map((x) => {
                const at = aiAskEsc(aiAskText(String(x?.at || '').replace('T', ' ').replace('Z', ''), '-'));
                const title = aiAskEsc(aiAskText(x?.title, '-'));
                const detail = aiAskEsc(aiAskText(x?.detail, ''));
                return `<div>[${at}] ${title} ${detail}</div>`;
            }).join('')}</div>`
            : '<div class="empty-state"><p>暂无该任务的前端时间线记录</p></div>';
        const html = `
            <div class="ai-ask-result-detail">
                <div><strong>任务ID：</strong>${aiAskEsc(tid)}</div>
                <div><strong>状态：</strong>${status}</div>
                <div><strong>类型：</strong>${analysisType}</div>
                <div><strong>创建时间：</strong>${createdAt}</div>
                <div><strong>开始时间：</strong>${startedAt}</div>
                <div><strong>结束时间：</strong>${endedAt}</div>
                <div><strong>耗时(秒)：</strong>${duration}</div>
                <div><strong>错误信息：</strong>${errorText}</div>
                <hr/>
                <h4>任务输入(JSON)</h4>
                <pre class="ai-ask-json-pre">${inputJson}</pre>
                <h4>任务状态日志</h4>
                ${timelineHtml}
            </div>
        `;
        showModal('AI问数任务详情', html);
        aiAskRenderTaskLogPanel(tid);
    } catch (err) {
        showNotification(`加载任务详情失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.aiAskOpenArtifactDetail = async function (artifactId) {
    const aid = String(artifactId || '').trim();
    if (!aid) {
        showNotification('Artifact ID为空', 'warning');
        return;
    }
    showLoading();
    try {
        const data = await aiAskApi(`/ai-ask/skill-artifacts/${encodeURIComponent(aid)}`);
        const artifact = data?.artifact || {};
        const ext = aiAskEsc(aiAskText(data?.file_ext, '-'));
        const truncated = Boolean(data?.preview_truncated);
        const contentRaw = String(data?.content || '');
        const contentHtml = aiAskEsc(contentRaw);
        const notice = truncated
            ? '<div class="ai-ask-runtime-hint warning">内容较大，仅展示前30万字符。</div>'
            : '';
        const html = `
            <div class="ai-ask-result-detail">
                <div><strong>Artifact ID：</strong>${aiAskEsc(aiAskText(artifact.artifact_id, '-'))}</div>
                <div><strong>类型：</strong>${aiAskEsc(aiAskText(artifact.artifact_type, '-'))}</div>
                <div><strong>文件名：</strong>${aiAskEsc(aiAskText(artifact.file_name, '-'))}</div>
                <div><strong>大小(bytes)：</strong>${aiAskEsc(aiAskText(artifact.file_size_bytes, '0'))}</div>
                <div><strong>扩展名：</strong>${ext}</div>
                <div><strong>创建时间：</strong>${aiAskEsc(aiAskText(artifact.created_at, '-'))}</div>
                ${notice}
                <hr/>
                <h4>产物内容</h4>
                <pre class="ai-ask-json-pre">${contentHtml}</pre>
            </div>
        `;
        showModal('AI问数产物详情', html);
    } catch (err) {
        showNotification(`加载产物详情失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.aiAskCreateSession = async function () {
    const sourceId = String(document.getElementById('aiAskSourceSelect')?.value || '').trim();
    const name = String(document.getElementById('aiAskSessionName')?.value || '').trim();
    const payload = {
        session_name: name || `AI问数会话_${new Date().toISOString().slice(11, 19).replace(/:/g, '')}`,
        source_id: sourceId || undefined
    };
    showLoading();
    try {
        const data = await aiAskApi('/ai-ask/sessions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        window.__aiAskState.currentSessionId = data?.session_id || '';
        await aiAskLoadSessions(false);
        if (window.__aiAskState.currentSessionId) {
            await window.aiAskSelectSession(window.__aiAskState.currentSessionId);
        }
        showNotification('会话已创建', 'success');
    } catch (err) {
        showNotification(`创建会话失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.aiAskSendMessage = async function () {
    const sid = String(window.__aiAskState.currentSessionId || '');
    if (!sid) {
        showNotification('请先创建或选择会话', 'warning');
        return;
    }
    const input = document.getElementById('aiAskInput');
    const sourceSel = document.getElementById('aiAskSourceSelect');
    const text = String(input?.value || '').trim();
    if (!text) {
        showNotification('请输入问题内容', 'warning');
        return;
    }
    const attachments = Array.isArray(window.__aiAskState.pendingAttachments) ? window.__aiAskState.pendingAttachments : [];
    const analysisType = String(document.getElementById('aiAskTypeSelect')?.value || 'auto').trim().toLowerCase();
    const payload = {
        content: text,
        source_id: String(sourceSel?.value || '').trim() || undefined,
        analysis_type: analysisType,
        skill_code: aiAskTypeToSkillCode(analysisType) || undefined,
        track_mode: 'same_task',
        thinking_enabled: Boolean(window.__aiAskState.deepThinkingEnabled),
        attachments
    };
    if (window.__aiAskState.streamSending) {
        showNotification('当前已有消息在发送中，请稍候', 'warning');
        return;
    }
    window.__aiAskState.streamUserStopped = false;
    window.__aiAskState.streamSending = true;
    aiAskUpdateStreamButtons();
    const sendStartedAtMs = Date.now();
    try {
        window.__aiAskState.streamSessionId = sid;
        window.__aiAskState.streamDraftText = '';
        window.__aiAskState.streamDraftReasoning = '';
        window.__aiAskState.streamThinkingCollapsed = false;
        window.__aiAskState.streamDraftUpdatedAt = '';
        aiAskAppendOptimisticUserMessage({
            sessionId: sid,
            contentText: text,
            sourceId: payload.source_id,
            attachments
        });
        if (input) input.value = '';
        window.__aiAskState.pendingAttachments = [];
        aiAskRenderPendingAttachments();
        try {
            await aiAskSendMessageStream(sid, payload);
            showNotification('消息已流式返回并完成', 'success');
        } catch (streamErr) {
            if (streamErr && streamErr.name === 'AbortError') {
                aiAskSetRuntimeHint('已停止接收流式输出，后台任务仍在执行。', 'warning');
                showNotification('已停止流式输出', 'warning');
                return;
            }
            const streamTaskId = String(window.__aiAskState.streamTaskId || '').trim();
            if (streamTaskId) {
                aiAskSetRuntimeHint(`流式连接异常，改为跟踪同一任务：${streamTaskId}`, 'warning');
                await aiAskWaitTaskCompletion(sid, streamTaskId, { timeoutMs: 900000, intervalMs: 2000 });
                showNotification('流式中断，已切换为同任务后台跟踪', 'warning');
                return;
            }
            const recoveredTaskId = await aiAskRecoverRecentTaskId(sid, sendStartedAtMs);
            if (recoveredTaskId) {
                window.__aiAskState.streamTaskId = recoveredTaskId;
                aiAskSetRuntimeHint(`流式连接异常，已接管已有任务：${recoveredTaskId}`, 'warning');
                await aiAskWaitTaskCompletion(sid, recoveredTaskId, { timeoutMs: 900000, intervalMs: 2000 });
                showNotification('流式中断，已接管已有任务继续跟踪', 'warning');
                return;
            }
            aiAskSetRuntimeHint(`流式输出失败且未发现已创建任务，切换后台补提：${streamErr.message || streamErr}`, 'warning');
            await aiAskSendMessageLegacy(sid, payload);
            showNotification('已自动切换后台补提任务', 'warning');
        }
    } catch (err) {
        showNotification(`发送失败: ${err.message || err}`, 'error');
        aiAskSetRuntimeHint(`发送失败：${err.message || err}`, 'error');
    } finally {
        aiAskAgentDebugLog('H3', 'app.js:aiAskSendMessage', 'send_finally', {
            stream_sending_before_reset: Boolean(window.__aiAskState.streamSending),
            has_abort_controller: Boolean(window.__aiAskState.streamAbortController)
        });
        window.__aiAskState.streamSending = false;
        window.__aiAskState.streamTaskId = '';
        window.__aiAskState.streamAssistantMessageId = '';
        window.__aiAskState.streamAbortController = null;
        window.__aiAskState.streamUserStopped = false;
        window.__aiAskState.streamSessionId = '';
        window.__aiAskState.streamDraftText = '';
        window.__aiAskState.streamDraftReasoning = '';
        window.__aiAskState.streamThinkingCollapsed = false;
        window.__aiAskState.streamDraftUpdatedAt = '';
        aiAskResetStreamingBlockState();
        aiAskScheduleRenderMessages();
        aiAskUpdateStreamButtons();
    }
};

window.aiAskStopStreaming = function () {
    const controller = window.__aiAskState.streamAbortController;
    aiAskAgentDebugLog('H5', 'app.js:aiAskStopStreaming', 'stop_clicked', {
        stream_sending: Boolean(window.__aiAskState.streamSending),
        has_controller: Boolean(controller)
    });
    if (!window.__aiAskState.streamSending || !controller) {
        showNotification('当前没有进行中的流式任务', 'info');
        return;
    }
    window.__aiAskState.streamUserStopped = true;
    controller.abort();
};

window.aiAskUploadAndAttach = async function () {
    const sid = String(window.__aiAskState.currentSessionId || '');
    if (!sid) {
        showNotification('请先创建或选择会话', 'warning');
        return;
    }
    const fileInput = document.getElementById('aiAskUploadInput');
    const files = fileInput?.files || [];
    if (!files.length) {
        showNotification('请先选择文件', 'warning');
        return;
    }
    const file = files[0];
    const form = new FormData();
    form.append('file', file);
    showLoading();
    try {
        const response = await fetch(`${API_BASE}/upload/file`, { method: 'POST', body: form });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok || payload.code !== 200) throw new Error(payload.message || '上传失败');
        const data = payload.data || {};
        const attach = {
            file_path: data.file_path,
            filename: data.filename,
            original_filename: data.original_filename || data.filename,
            mime_type: file.type || '',
            file_size_bytes: Number(file.size || 0),
            extra: {}
        };
        window.__aiAskState.pendingAttachments = Array.isArray(window.__aiAskState.pendingAttachments) ? window.__aiAskState.pendingAttachments : [];
        window.__aiAskState.pendingAttachments.push(attach);
        aiAskRenderPendingAttachments();
        const input = document.getElementById('aiAskInput');
        if (input && !String(input.value || '').trim()) {
            input.value = '请结合已上传附件与探查结果进行综合分析。';
        }
        showNotification('附件上传成功，已加入本次提问', 'success');
    } catch (err) {
        showNotification(`上传失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.loadAiAskChatPage = async function (container, pageId) {
    if (!pageId) pageId = 'ai-ask-chat';
    container.innerHTML = `
        <div class="ai-ask-proto-page">
            <div class="page-header"><h2>AI问数专栏 - 智能对话问数</h2></div>
            <div class="ai-ask-proto-hero">
                <div class="title">多轮问数分析工作台</div>
                <div class="sub">支持对话 + 附件 + 技能类型路由，保留完整任务链路与结果追踪。</div>
            </div>
            <div class="card ai-ask-proto-card">
                <div class="card-body">
                    <div class="filter-bar ai-ask-proto-filterbar">
                        <select id="aiAskSourceSelect"><option value="">分析数据源（可选）</option></select>
                        <select id="aiAskTypeSelect" title="分析类型">
                            <option value="auto">类型自动识别（推荐）</option>
                            <option value="general">general（综合）</option>
                            <option value="relation">relation（关联关系）</option>
                            <option value="lineage">lineage（血缘链路）</option>
                            <option value="code">code（代码字段）</option>
                            <option value="synonym">synonym（同义字段）</option>
                            <option value="asset">asset（资产分类）</option>
                        </select>
                        <input id="aiAskSessionName" type="text" placeholder="新会话名称（可选）"/>
                        <button class="btn btn-primary" onclick="aiAskCreateSession()"><i class="fas fa-plus"></i> 新建会话</button>
                    </div>
                    <div class="ai-ask-layout" id="aiAskLayout">
                        <div class="ai-ask-sessions" id="aiAskSessionsPanel">
                            <div class="section-header">
                                <h3>会话列表</h3>
                                <button id="aiAskToggleSessionsBtn" class="btn btn-secondary btn-sm ai-ask-panel-toggle" onclick="aiAskTogglePanel('sessions')" title="收起会话列表"><i class="fas fa-angle-left"></i></button>
                            </div>
                            <div class="ai-ask-session-filters">
                                <input id="aiAskSessionFilterKeyword" class="form-control" placeholder="关键词（会话名/ID）" onkeyup="if(event.key==='Enter')aiAskApplySessionFilters()"/>
                                <select id="aiAskSessionFilterAnalysisType" class="form-control">
                                    <option value="">全部会话类型</option>
                                    <option value="general">general（综合）</option>
                                    <option value="relation">relationship（关联关系）</option>
                                    <option value="lineage">lineage（血缘链路）</option>
                                    <option value="code">code（代码字段）</option>
                                    <option value="synonym">synonym（同义字段）</option>
                                    <option value="asset">asset（资产分类）</option>
                                </select>
                                <select id="aiAskSessionFilterSource" class="form-control">
                                    <option value="">全部数据源</option>
                                </select>
                                <input id="aiAskSessionFilterFrom" type="date" class="form-control" title="创建时间起"/>
                                <input id="aiAskSessionFilterTo" type="date" class="form-control" title="创建时间止"/>
                                <div class="ai-ask-session-filter-actions">
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskApplySessionFilters()"><i class="fas fa-search"></i> 筛选</button>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskResetSessionFilters()"><i class="fas fa-undo"></i> 重置</button>
                                </div>
                            </div>
                            <div id="aiAskCurrentSessionMeta" class="ai-ask-current-meta"></div>
                            <div id="aiAskSessionList" class="ai-ask-session-list"></div>
                        </div>
                        <div class="ai-ask-main">
                            <div class="section-header">
                                <h3>对话窗口</h3>
                                <button id="aiAskMainFullscreenBtn" class="btn btn-secondary btn-sm ai-ask-panel-toggle" onclick="aiAskToggleMainFullscreen()" title="全屏"><i class="fas fa-expand"></i></button>
                            </div>
                            <div id="aiAskMessagePanel" class="ai-ask-message-panel"></div>
                            <div class="ai-ask-input-wrap">
                                <textarea id="aiAskInput" class="form-control" placeholder="输入你的分析问题（支持多轮上下文），如：请分析客户订单主外键关系并列出高风险代码字段"></textarea>
                                <div class="ai-ask-actions">
                                    <input id="aiAskUploadInput" type="file" accept=".xlsx,.xls,.csv,.txt,.log,.json,.md,.sql,.yaml,.yml"/>
                                    <button class="btn btn-secondary" onclick="aiAskUploadAndAttach()"><i class="fas fa-paperclip"></i> 上传附件</button>
                                    <button id="aiAskDeepThinkingBtn" type="button" class="btn btn-secondary ai-ask-deep-thinking-btn active" onclick="aiAskToggleDeepThinking()" title="深度思考已开启（模型将输出推理过程）" aria-pressed="true"><i class="fas fa-brain"></i> 深度思考</button>
                                    <button id="aiAskSendBtn" class="btn btn-primary" onclick="aiAskSendMessage()"><i class="fas fa-paper-plane"></i> 发送并分析</button>
                                    <button id="aiAskStopBtn" class="btn btn-secondary" onclick="aiAskStopStreaming()" disabled><i class="fas fa-stop"></i> 停止生成</button>
                                </div>
                                <div class="ai-ask-proto-note">输入长度由模型上下文窗口自适应管理；已启用多轮上下文与自动压缩。</div>
                                <div id="aiAskAttachmentList" class="ai-ask-attach-list"></div>
                                <div id="aiAskRuntimeHint" class="ai-ask-runtime-hint"></div>
                                <div id="aiAskTaskLogPanel" class="ai-ask-task-log-panel"></div>
                            </div>
                        </div>
                        <div class="ai-ask-side" id="aiAskPreviewPanel">
                            <div class="section-header">
                                <h3>最新结果预览</h3>
                                <button id="aiAskTogglePreviewBtn" class="btn btn-secondary btn-sm ai-ask-panel-toggle" onclick="aiAskTogglePanel('preview')" title="收起最新结果预览"><i class="fas fa-angle-right"></i></button>
                            </div>
                            <div id="aiAskResultPreview" class="ai-ask-result-preview"></div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    `;
    pageContents[pageId] = container.innerHTML;
    aiAskApplyPanelCollapse();
    aiAskInitDeepThinking();
    aiAskAgentDebugLog('H4', 'app.js:loadAiAskChatPage', 'page_loaded', {
        stream_sending: Boolean(window.__aiAskState.streamSending),
        has_abort_controller: Boolean(window.__aiAskState.streamAbortController),
        stream_task_id: String(window.__aiAskState.streamTaskId || '')
    });

    await loadSourceOptions('aiAskSourceSelect');
    await loadSourceOptions('aiAskSessionFilterSource');
    aiAskApplyMainFullscreenState();
    try {
        await aiAskLoadSkills();
        await aiAskLoadSessions(true);
        aiAskUpdateStreamButtons();
        if (window.__aiAskState.currentSessionId) {
            await window.aiAskSelectSession(window.__aiAskState.currentSessionId);
        } else {
            aiAskRenderMessages();
            aiAskRenderResultPreview();
            aiAskRenderPendingAttachments();
            aiAskRenderTaskLogPanel('');
        }
    } catch (err) {
        showNotification(`加载AI问数会话失败: ${err.message || err}`, 'error');
    }
};

window.loadAiAskGraphsPage = async function (container, pageId) {
    if (!pageId) pageId = 'ai-ask-graphs';
    container.innerHTML = `
        <div class="ai-ask-proto-page">
            <div class="page-header"><h2>AI问数专栏 - 关系图谱</h2></div>
            <div class="ai-ask-proto-hero">
                <div class="title">关系图谱独立模块（规划中）</div>
                <div class="sub">已按你的要求与“智能对话问数”链路解耦，后续将作为独立能力单独开发。</div>
            </div>
            <div class="card ai-ask-proto-card">
                <div class="card-body">
                    <div class="section-header"><h3>当前状态</h3></div>
                    <div class="empty-state" style="padding:24px 12px;">
                        <p>当前页面仅保留菜单入口与规划说明，不再读取智能对话结果进行渲染。</p>
                        <p style="margin-top:6px;">后续会基于独立数据模型、独立任务链路、独立交互方式开展开发。</p>
                    </div>
                </div>
            </div>
        </div>
    `;
    pageContents[pageId] = container.innerHTML;
};

window.__aiAskGraphState = {
    overview: null,
    currentGraph: null,
    currentLevel: 'table',
    breadcrumb: [],
    hoveredNodeId: '',
    hoveredEdgeIdx: -1,
    selectedNodeId: '',
    selectedEdgeIdx: -1,
    focusOnlyConnected: true,
    lastPaint: null
};

window.aiAskGraphInitOverview = async function () {
    const data = await aiAskApi('/ai-ask/graphs/overview');
    window.__aiAskGraphState.overview = data || {};
    const sessions = Array.isArray(data?.sessions) ? data.sessions : [];
    const results = Array.isArray(data?.results) ? data.results : [];

    const sessionSel = document.getElementById('aiGraphSessionSelect');
    const resultSel = document.getElementById('aiGraphResultSelect');
    if (!sessionSel || !resultSel) return;

    sessionSel.innerHTML = '<option value="">选择会话</option>' + sessions.map((s) => {
        const sid = aiAskEsc(aiAskText(s.session_id, ''));
        const name = aiAskEsc(aiAskText(s.session_name, sid));
        return `<option value="${sid}">${name}</option>`;
    }).join('');

    if (sessions.length) {
        sessionSel.value = aiAskText(sessions[0].session_id, '');
    }
    window.aiAskGraphReloadResultsBySession(results);
    if (resultSel.value) {
        await window.aiAskGraphRender();
    }
};

window.aiAskGraphReloadResultsBySession = async function (providedResults) {
    const sessionSel = document.getElementById('aiGraphSessionSelect');
    const resultSel = document.getElementById('aiGraphResultSelect');
    if (!sessionSel || !resultSel) return;
    const sid = String(sessionSel.value || '').trim();
    const allResults = Array.isArray(providedResults)
        ? providedResults
        : (Array.isArray(window.__aiAskGraphState?.overview?.results) ? window.__aiAskGraphState.overview.results : []);
    const rows = sid ? allResults.filter((x) => String(x?.session_id || '') === sid) : allResults;
    resultSel.innerHTML = '<option value="">选择结果</option>' + rows.map((r) => {
        const rid = aiAskEsc(aiAskText(r.result_id, ''));
        const title = aiAskEsc(aiAskText(r.title, rid));
        const t = aiAskEsc(aiAskText(r.generated_at, '-'));
        return `<option value="${rid}">${title} (${t})</option>`;
    }).join('');
    if (rows.length) {
        resultSel.value = aiAskText(rows[0].result_id, '');
    }
    if (String(resultSel.value || '').trim()) {
        await window.aiAskGraphRender();
    } else {
        const container = document.getElementById('aiAskGraphContainer');
        const detail = document.getElementById('aiAskGraphDetail');
        if (container) container.innerHTML = '<div class="empty-state"><p>当前会话暂无图谱结果</p></div>';
        if (detail) detail.innerHTML = '<div class="empty-state"><p>请选择节点或边查看详情</p></div>';
    }
};

function aiAskGraphCalcLayout(nodes, width, height) {
    const centerX = Math.max(220, width / 2);
    const centerY = Math.max(220, height / 2);
    const radius = Math.max(100, Math.min(width, height) * 0.35);
    const positioned = [];
    const n = Math.max(1, nodes.length);
    nodes.forEach((node, idx) => {
        const angle = (Math.PI * 2 * idx) / n;
        positioned.push({
            ...node,
            x: Math.round(centerX + radius * Math.cos(angle)),
            y: Math.round(centerY + radius * Math.sin(angle)),
        });
    });
    return positioned;
}

async function aiAskLoadSkills() {
    try {
        const rows = await aiAskApi('/ai-ask/skills');
        window.__aiAskState.skills = Array.isArray(rows) ? rows : [];
    } catch (err) {
        window.__aiAskState.skills = [];
    }
}

function aiAskGraphCalcForceLayout(nodes, edges, width, height) {
    const byId = {};
    const items = nodes.map((n, idx) => {
        const x = 120 + (idx % 16) * ((width - 240) / 16);
        const y = 120 + Math.floor(idx / 16) * 48;
        const item = { ...n, x, y, vx: 0, vy: 0 };
        byId[String(n.id || '')] = item;
        return item;
    });
    const centerX = width / 2;
    const centerY = height / 2;
    const minDist = 42;
    const edgeLen = 110;
    const repulseK = 4200;
    const springK = 0.015;
    const centerK = 0.004;

    for (let iter = 0; iter < 120; iter += 1) {
        for (let i = 0; i < items.length; i += 1) {
            const a = items[i];
            for (let j = i + 1; j < items.length; j += 1) {
                const b = items[j];
                let dx = a.x - b.x;
                let dy = a.y - b.y;
                let dist2 = dx * dx + dy * dy;
                if (dist2 < 1) dist2 = 1;
                const dist = Math.sqrt(dist2);
                const force = repulseK / dist2;
                dx /= dist;
                dy /= dist;
                a.vx += dx * force;
                a.vy += dy * force;
                b.vx -= dx * force;
                b.vy -= dy * force;
            }
        }
        edges.forEach((e) => {
            const s = byId[String(e.source || '')];
            const t = byId[String(e.target || '')];
            if (!s || !t) return;
            let dx = t.x - s.x;
            let dy = t.y - s.y;
            let dist = Math.sqrt(dx * dx + dy * dy);
            if (dist < 1) dist = 1;
            const stretch = dist - edgeLen;
            const fx = (dx / dist) * stretch * springK;
            const fy = (dy / dist) * stretch * springK;
            s.vx += fx;
            s.vy += fy;
            t.vx -= fx;
            t.vy -= fy;
        });
        items.forEach((n) => {
            n.vx += (centerX - n.x) * centerK;
            n.vy += (centerY - n.y) * centerK;
            n.vx *= 0.78;
            n.vy *= 0.78;
            n.x += n.vx;
            n.y += n.vy;
            n.x = Math.max(minDist, Math.min(width - minDist, n.x));
            n.y = Math.max(minDist, Math.min(height - minDist, n.y));
        });
    }

    return items.map((n) => ({
        ...n,
        x: Math.round(n.x),
        y: Math.round(n.y),
    }));
}

function aiAskGraphCalcGridLayout(nodes, width, height) {
    const items = Array.isArray(nodes) ? nodes : [];
    const count = Math.max(1, items.length);
    const cols = Math.max(2, Math.ceil(Math.sqrt(count)));
    const rows = Math.max(1, Math.ceil(count / cols));
    const padX = 90;
    const padY = 90;
    const stepX = Math.max(50, (width - padX * 2) / Math.max(1, cols - 1));
    const stepY = Math.max(50, (height - padY * 2) / Math.max(1, rows - 1));
    return items.map((n, idx) => {
        const r = Math.floor(idx / cols);
        const c = idx % cols;
        return {
            ...n,
            x: Math.round(padX + c * stepX),
            y: Math.round(padY + r * stepY),
        };
    });
}

function aiAskGraphBuildNeighbors(edges) {
    const neighbors = {};
    const add = (a, b) => {
        if (!neighbors[a]) neighbors[a] = new Set();
        neighbors[a].add(b);
    };
    (Array.isArray(edges) ? edges : []).forEach((e) => {
        const s = String(e?.source || '');
        const t = String(e?.target || '');
        if (!s || !t) return;
        add(s, t);
        add(t, s);
    });
    return neighbors;
}

function aiAskGraphCollectConnected(edges, startId) {
    const sid = String(startId || '').trim();
    const nodeSet = new Set();
    const edgeSet = new Set();
    if (!sid) return { nodeSet, edgeSet };
    const adj = {};
    edges.forEach((e, idx) => {
        const s = String(e?.source || '');
        const t = String(e?.target || '');
        if (!s || !t) return;
        if (!adj[s]) adj[s] = [];
        if (!adj[t]) adj[t] = [];
        adj[s].push({ nid: t, edgeIdx: idx });
        adj[t].push({ nid: s, edgeIdx: idx });
    });
    const q = [sid];
    nodeSet.add(sid);
    let guard = 0;
    while (q.length && guard < 100000) {
        const cur = q.shift();
        guard += 1;
        (adj[cur] || []).forEach((x) => {
            edgeSet.add(Number(x.edgeIdx));
            if (!nodeSet.has(x.nid)) {
                nodeSet.add(x.nid);
                q.push(x.nid);
            }
        });
    }
    return { nodeSet, edgeSet };
}

function aiAskGraphUpdateBreadcrumb(nextLevel) {
    const state = window.__aiAskGraphState;
    const list = Array.isArray(state.breadcrumb) ? state.breadcrumb : [];
    if (!list.length || String(list[list.length - 1] || '') !== String(nextLevel || '')) {
        list.push(String(nextLevel || 'table'));
    }
    state.breadcrumb = list.slice(-6);
}

window.aiAskGraphBack = function () {
    const levelSel = document.getElementById('aiGraphLevelSelect');
    const state = window.__aiAskGraphState;
    const list = Array.isArray(state.breadcrumb) ? state.breadcrumb.slice() : [];
    if (!levelSel || list.length <= 1) return;
    list.pop();
    const prev = list[list.length - 1] || 'table';
    state.breadcrumb = list;
    levelSel.value = prev;
    state.selectedNodeId = '';
    window.aiAskGraphRender();
};

window.aiAskGraphExportView = function (format) {
    const graph = window.__aiAskGraphState.currentGraph || {};
    const nodes = Array.isArray(graph.nodes) ? graph.nodes : [];
    const edges = Array.isArray(graph.edges) ? graph.edges : [];
    const resultId = String(graph.resultId || 'graph');
    const level = String(graph.level || 'table');
    const ext = String(format || 'json').toLowerCase();
    if (ext === 'csv') {
        const rows = ['source,target,type,confidence,score,label,explain'];
        edges.forEach((e) => {
            const line = [
                e.source, e.target, e.type, e.confidence, e.score, e.label, e.explain,
            ].map((x) => `"${String(x ?? '').replace(/"/g, '""')}"`).join(',');
            rows.push(line);
        });
        const blob = new Blob([rows.join('\n')], { type: 'text/csv;charset=utf-8' });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `ai_graph_${resultId}_${level}.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
        showNotification('已导出CSV', 'success');
        return;
    }
    const blob = new Blob([JSON.stringify({ result_id: resultId, level, nodes, edges }, null, 2)], { type: 'application/json;charset=utf-8' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `ai_graph_${resultId}_${level}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    showNotification('已导出JSON', 'success');
};

window.aiAskGraphClearSelection = function () {
    const state = window.__aiAskGraphState;
    state.selectedNodeId = '';
    state.selectedEdgeIdx = -1;
    state.hoveredNodeId = '';
    state.hoveredEdgeIdx = -1;
    const last = state.lastPaint;
    const container = document.getElementById('aiAskGraphContainer');
    const detail = document.getElementById('aiAskGraphDetail');
    if (!last || !container || !detail) return;
    aiAskGraphPaintInteractive(container, last.layoutNodes, last.edges, last.width, last.height, last.level, detail, last.stats);
    if (!String(detail.innerHTML || '').trim()) {
        detail.innerHTML = '<div class="empty-state"><p>点击节点/边查看详情</p></div>';
    }
};

window.aiAskGraphToggleFocus = function () {
    const state = window.__aiAskGraphState;
    state.focusOnlyConnected = !Boolean(state.focusOnlyConnected);
    const last = state.lastPaint;
    const container = document.getElementById('aiAskGraphContainer');
    const detail = document.getElementById('aiAskGraphDetail');
    if (!last || !container || !detail) return;
    aiAskGraphPaintInteractive(container, last.layoutNodes, last.edges, last.width, last.height, last.level, detail, last.stats);
};

function aiAskGraphEnableCanvasDrag(wrap) {
    if (!wrap || wrap.dataset.dragBound === '1') return;
    wrap.dataset.dragBound = '1';
    wrap.style.cursor = 'grab';
    let dragging = false;
    let sx = 0;
    let sy = 0;
    let sl = 0;
    let st = 0;

    wrap.addEventListener('mousedown', (evt) => {
        const target = evt.target;
        if (target && (target.closest('[data-node-idx]') || target.closest('[data-edge-idx]'))) return;
        dragging = true;
        sx = evt.clientX;
        sy = evt.clientY;
        sl = wrap.scrollLeft;
        st = wrap.scrollTop;
        wrap.style.cursor = 'grabbing';
        evt.preventDefault();
    });
    window.addEventListener('mousemove', (evt) => {
        if (!dragging) return;
        const dx = evt.clientX - sx;
        const dy = evt.clientY - sy;
        wrap.scrollLeft = sl - dx;
        wrap.scrollTop = st - dy;
    });
    window.addEventListener('mouseup', () => {
        if (!dragging) return;
        dragging = false;
        wrap.style.cursor = 'grab';
    });
}

function aiAskGraphBuildLegendHtml() {
    return `
        <div class="ai-ask-graph-legend">
            <span class="item"><i class="dot hi"></i>高置信(>=85)</span>
            <span class="item"><i class="dot mid"></i>中置信(70~84)</span>
            <span class="item"><i class="dot low"></i>低置信(<70)</span>
            <span class="item"><i class="shape domain"></i>域</span>
            <span class="item"><i class="shape table"></i>表</span>
            <span class="item"><i class="shape field"></i>字段</span>
        </div>
    `;
}

function aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats) {
    const nodeMap = {};
    layoutNodes.forEach((n) => { nodeMap[String(n.id || '')] = n; });
    const state = window.__aiAskGraphState;
    const hoveredNodeId = String(state.hoveredNodeId || '');
    const hoveredEdgeIdx = Number(state.hoveredEdgeIdx || -1);
    const selectedNodeId = String(state.selectedNodeId || '');
    const selectedEdgeIdx = Number(state.selectedEdgeIdx || -1);
    const focusOnlyConnected = Boolean(state.focusOnlyConnected);
    const connected = selectedNodeId ? aiAskGraphCollectConnected(edges, selectedNodeId) : { nodeSet: new Set(), edgeSet: new Set() };
    const hasSelected = Boolean(selectedNodeId && connected.nodeSet.size > 0);

    const edgeSvg = edges.slice(0, 3000).map((e, idx) => {
        const s = nodeMap[String(e.source || '')];
        const t = nodeMap[String(e.target || '')];
        if (!s || !t) return '';
        const conf = Number(e.confidence || 0);
        let stroke = conf >= 85 ? '#16a34a' : conf >= 70 ? '#2563eb' : '#f59e0b';
        const inSelectedComponent = hasSelected ? connected.edgeSet.has(idx) : true;
        const isHover = hoveredEdgeIdx === idx || (hoveredNodeId && (String(e.source) === hoveredNodeId || String(e.target) === hoveredNodeId));
        const isSelectedEdge = selectedEdgeIdx >= 0 && selectedEdgeIdx === idx;
        let widthLine = (isHover || isSelectedEdge) ? 3.2 : 1.6;
        let opacity = (isHover || isSelectedEdge) ? 0.98 : 0.45;
        if (hasSelected && focusOnlyConnected && !inSelectedComponent) {
            stroke = '#94a3b8';
            widthLine = 1.0;
            opacity = 0.05;
        } else if (hasSelected && inSelectedComponent) {
            opacity = (isHover || isSelectedEdge) ? 0.98 : 0.8;
        }
        const safeTitle = aiAskEsc(`${e.type || '-'} | conf=${conf} | ${e.explain || ''}`);
        return `<line x1="${s.x}" y1="${s.y}" x2="${t.x}" y2="${t.y}" stroke="${stroke}" stroke-width="${widthLine}" opacity="${opacity}" data-edge-idx="${idx}" class="${isSelectedEdge ? 'edge-selected' : ''}"><title>${safeTitle}</title></line>`;
    }).join('');

    const nodeSvg = layoutNodes.map((n, idx) => {
        const label = aiAskEsc(aiAskText(n.label, n.id || '-'));
        const type = String(n.type || '').toLowerCase();
        const fill = type === 'domain' ? '#fef3c7' : type === 'field' ? '#e0f2fe' : '#dcfce7';
        const stroke = type === 'domain' ? '#b45309' : type === 'field' ? '#0369a1' : '#15803d';
        const isHover = hoveredNodeId && String(n.id) === hoveredNodeId;
        const inSelectedComponent = hasSelected ? connected.nodeSet.has(String(n.id || '')) : true;
        const isSelectedNode = hasSelected && String(n.id || '') === selectedNodeId;
        const r = (isHover || isSelectedNode) ? 19 : 14;
        const sw = (isHover || isSelectedNode) ? 3.0 : 1.5;
        const dim = hasSelected && focusOnlyConnected && !inSelectedComponent;
        const opacity = dim ? 0.1 : 1;
        const textOpacity = dim ? 0.2 : 1;
        return `
            <g class="ai-ask-graph-node-svg" data-node-idx="${idx}" style="cursor:pointer;">
                <circle cx="${n.x}" cy="${n.y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}" opacity="${opacity}"></circle>
                <text x="${n.x + 18}" y="${n.y + 4}" font-size="12" fill="#0f172a" opacity="${textOpacity}">${label}</text>
            </g>
        `;
    }).join('');

    const crumbs = (Array.isArray(state.breadcrumb) ? state.breadcrumb : []).map((x) => aiAskEsc(x)).join(' / ');
    const canBack = (Array.isArray(state.breadcrumb) ? state.breadcrumb.length : 0) > 1;
    container.innerHTML = `
        <div class="ai-ask-graph-toolbar2">
            <div class="left">
                <button class="btn btn-secondary btn-sm" onclick="aiAskGraphBack()" ${canBack ? '' : 'disabled'}><i class="fas fa-arrow-left"></i> 回退</button>
                <button class="btn btn-secondary btn-sm" onclick="aiAskGraphClearSelection()"><i class="fas fa-broom"></i> 清除选中</button>
                <button class="btn btn-secondary btn-sm" onclick="aiAskGraphToggleFocus()"><i class="fas fa-adjust"></i> ${focusOnlyConnected ? '显示全部节点' : '仅看关联节点'}</button>
                <button class="btn btn-secondary btn-sm" onclick="aiAskGraphExportView('json')"><i class="fas fa-download"></i> 导出JSON</button>
                <button class="btn btn-secondary btn-sm" onclick="aiAskGraphExportView('csv')"><i class="fas fa-file-csv"></i> 导出CSV</button>
            </div>
            <div class="right">面包屑：${crumbs || aiAskEsc(level)}</div>
        </div>
        <div class="ai-ask-graph-stats">节点 ${Number(stats.node_count || layoutNodes.length)} 个，边 ${Number(stats.edge_count || edges.length)} 条，层级：${aiAskEsc(level)}</div>
        ${aiAskGraphBuildLegendHtml()}
        <div class="ai-ask-graph-svg-wrap">
            <svg viewBox="0 0 ${width} ${height}" class="ai-ask-graph-svg">
                ${edgeSvg}
                ${nodeSvg}
            </svg>
        </div>
        <div class="data-table-responsive" style="margin-top:10px;">
            <table class="data-table">
                <thead><tr><th>源</th><th>目标</th><th>类型</th><th>置信度</th><th>解释</th></tr></thead>
                <tbody>
                    ${edges.slice(0, 300).map((e) => `
                        <tr>
                            <td>${aiAskEsc(aiAskText(nodeMap[String(e.source || '')]?.label, e.source || '-'))}</td>
                            <td>${aiAskEsc(aiAskText(nodeMap[String(e.target || '')]?.label, e.target || '-'))}</td>
                            <td>${aiAskEsc(aiAskText(e.type, '-'))}</td>
                            <td>${aiAskEsc(aiAskText(e.confidence, '-'))}</td>
                            <td>${aiAskEsc(aiAskText(e.explain, '-'))}</td>
                        </tr>
                    `).join('')}
                </tbody>
            </table>
        </div>
    `;
    state.lastPaint = { layoutNodes, edges, width, height, level, stats };
    if (!String(detail.innerHTML || '').trim()) {
        detail.innerHTML = '<div class="empty-state"><p>点击节点/边查看详情</p></div>';
    }

    container.querySelectorAll('[data-node-idx]').forEach((el) => {
        el.addEventListener('mouseenter', () => {
            const idx = Number(el.getAttribute('data-node-idx'));
            if (!Number.isFinite(idx)) return;
            const node = layoutNodes[idx];
            state.hoveredNodeId = String(node?.id || '');
            state.hoveredEdgeIdx = -1;
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
        });
        el.addEventListener('mouseleave', () => {
            state.hoveredNodeId = '';
            state.hoveredEdgeIdx = -1;
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
        });
        el.addEventListener('click', async () => {
            const idx = Number(el.getAttribute('data-node-idx'));
            if (!Number.isFinite(idx)) return;
            const node = layoutNodes[idx];
            state.selectedNodeId = String(node?.id || '');
            state.selectedEdgeIdx = -1;
            state.hoveredNodeId = '';
            state.hoveredEdgeIdx = -1;
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
            await aiAskGraphShowNodeDetail(node);
        });
        el.addEventListener('dblclick', () => {
            const next = level === 'domain' ? 'table' : (level === 'table' ? 'field' : 'field');
            const levelSel = document.getElementById('aiGraphLevelSelect');
            if (levelSel && levelSel.value !== next) {
                levelSel.value = next;
                window.aiAskGraphRender();
            }
        });
    });

    container.querySelectorAll('[data-edge-idx]').forEach((el) => {
        el.addEventListener('mouseenter', () => {
            const idx = Number(el.getAttribute('data-edge-idx'));
            if (!Number.isFinite(idx)) return;
            state.hoveredEdgeIdx = idx;
            state.hoveredNodeId = '';
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
        });
        el.addEventListener('mouseleave', () => {
            state.hoveredEdgeIdx = -1;
            state.hoveredNodeId = '';
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
        });
        el.addEventListener('click', () => {
            const idx = Number(el.getAttribute('data-edge-idx'));
            if (!Number.isFinite(idx)) return;
            const e = edges[idx];
            state.selectedEdgeIdx = idx;
            state.selectedNodeId = '';
            state.hoveredEdgeIdx = idx;
            state.hoveredNodeId = '';
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
            aiAskGraphShowEdgeDetail(e, nodeMap);
        });
    });

    const wrap = container.querySelector('.ai-ask-graph-svg-wrap');
    if (wrap) {
        wrap.addEventListener('click', (evt) => {
            const t = evt.target;
            if (t && (t.closest('[data-node-idx]') || t.closest('[data-edge-idx]'))) return;
            state.selectedNodeId = '';
            state.selectedEdgeIdx = -1;
            state.hoveredNodeId = '';
            state.hoveredEdgeIdx = -1;
            aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
            detail.innerHTML = '<div class="empty-state"><p>点击节点/边查看详情</p></div>';
        });
    }
}

window.aiAskGraphRender = async function () {
    const resultId = String(document.getElementById('aiGraphResultSelect')?.value || '').trim();
    const level = String(document.getElementById('aiGraphLevelSelect')?.value || 'table').trim() || 'table';
    const minConf = String(document.getElementById('aiGraphMinConf')?.value || '0').trim() || '0';
    const edgeType = String(document.getElementById('aiGraphEdgeType')?.value || '').trim();
    const keyword = String(document.getElementById('aiGraphKeyword')?.value || '').trim();
    const container = document.getElementById('aiAskGraphContainer');
    const detail = document.getElementById('aiAskGraphDetail');
    if (!container || !detail) return;
    if (!resultId) {
        container.innerHTML = '<div class="empty-state"><p>请先选择结果</p></div>';
        detail.innerHTML = '<div class="empty-state"><p>请选择节点或边查看详情</p></div>';
        return;
    }
    container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 图谱渲染中...</div>';
    try {
        const params = new URLSearchParams();
        params.set('result_id', resultId);
        params.set('level', level);
        params.set('min_conf', minConf);
        if (edgeType) params.set('edge_type', edgeType);
        if (keyword) params.set('q', keyword);
        const data = await aiAskApi(`/ai-ask/graphs/view?${params.toString()}`);
        const nodes = Array.isArray(data?.nodes) ? data.nodes : [];
        const edges = Array.isArray(data?.edges) ? data.edges : [];
        const stats = data?.stats || {};
        window.__aiAskGraphState.currentGraph = { resultId, level, nodes, edges, stats };
        window.__aiAskGraphState.currentLevel = level;
        aiAskGraphUpdateBreadcrumb(level);
        const state = window.__aiAskGraphState;
        state.hoveredNodeId = '';
        state.hoveredEdgeIdx = -1;
        state.selectedEdgeIdx = -1;
        if (!nodes.find((x) => String(x?.id || '') === String(state.selectedNodeId || ''))) {
            state.selectedNodeId = '';
        }

        if (!nodes.length) {
            container.innerHTML = '<div class="empty-state"><p>该条件下无图谱数据，请调低阈值或切换层级</p></div>';
            detail.innerHTML = '<div class="empty-state"><p>请选择节点或边查看详情</p></div>';
            return;
        }

        const width = Math.max(700, container.clientWidth || 900);
        const nodeCount = nodes.length;
        const height = Math.max(560, Math.min(2200, 380 + Math.round(Math.sqrt(Math.max(1, nodeCount)) * 68)));
        const edgeCount = edges.length;
        let layoutNodes = (keyword && (nodeCount > 80 || edgeCount === 0))
            ? aiAskGraphCalcGridLayout(nodes, width, height)
            : aiAskGraphCalcForceLayout(nodes, edges, width, height);
        const uniqueX = new Set(layoutNodes.map((n) => Number(n.x || 0)));
        const uniqueY = new Set(layoutNodes.map((n) => Number(n.y || 0)));
        const xs = layoutNodes.map((n) => Number(n.x || 0)).filter((n) => Number.isFinite(n));
        const ys = layoutNodes.map((n) => Number(n.y || 0)).filter((n) => Number.isFinite(n));
        const xSpread = xs.length ? ((Math.max(...xs) - Math.min(...xs)) / Math.max(1, width)) : 0;
        const ySpread = ys.length ? ((Math.max(...ys) - Math.min(...ys)) / Math.max(1, height)) : 0;
        // Fallback when filtered graph degenerates to line-like shape.
        if (
            (nodeCount >= 12 && (uniqueX.size <= 3 || uniqueY.size <= 3))
            || (nodeCount >= 30 && (uniqueX.size <= 6 || uniqueY.size <= 6))
            || (nodeCount >= 10 && (xSpread < 0.2 || ySpread < 0.2))
        ) {
            layoutNodes = aiAskGraphCalcGridLayout(nodes, width, height);
        }
        if (!String(detail.innerHTML || '').trim() || !window.__aiAskGraphState.selectedNodeId) {
            detail.innerHTML = '<div class="empty-state"><p>点击节点/边查看详情</p></div>';
        }
        aiAskGraphPaintInteractive(container, layoutNodes, edges, width, height, level, detail, stats);
        const wrap = container.querySelector('.ai-ask-graph-svg-wrap');
        aiAskGraphEnableCanvasDrag(wrap);
    } catch (err) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${aiAskEsc(err.message || err)}</p></div>`;
        detail.innerHTML = '<div class="empty-state"><p>详情区不可用</p></div>';
    }
};

async function aiAskGraphShowNodeDetail(node) {
    const detail = document.getElementById('aiAskGraphDetail');
    const graph = window.__aiAskGraphState.currentGraph || {};
    if (!detail || !node || !graph.resultId) return;

    // Local fallback detail: render immediately so panel is never blank even if API is slow/failed.
    const localNodes = Array.isArray(graph.nodes) ? graph.nodes : [];
    const localEdges = Array.isArray(graph.edges) ? graph.edges : [];
    const localNodeMap = {};
    localNodes.forEach((x) => { localNodeMap[String(x?.id || '')] = x; });
    const nodeId = String(node?.id || '');
    const localAdjEdges = [];
    const localAdjNodesMap = {};
    localEdges.forEach((e) => {
        const s = String(e?.source || '');
        const t = String(e?.target || '');
        if (s === nodeId || t === nodeId) {
            localAdjEdges.push(e);
            const other = s === nodeId ? t : s;
            if (other && localNodeMap[other]) localAdjNodesMap[other] = localNodeMap[other];
        }
    });
    const localAdjNodes = Object.values(localAdjNodesMap);
    detail.innerHTML = `
        <div class="section-header"><h3>节点详情（本地快速预览）</h3></div>
        <div class="info-row"><span class="label">ID</span><span class="value">${aiAskEsc(aiAskText(node?.id, '-'))}</span></div>
        <div class="info-row"><span class="label">名称</span><span class="value">${aiAskEsc(aiAskText(node?.label, '-'))}</span></div>
        <div class="info-row"><span class="label">类型</span><span class="value">${aiAskEsc(aiAskText(node?.type, '-'))}</span></div>
        <div class="info-row"><span class="label">邻接节点</span><span class="value">${localAdjNodes.length}</span></div>
        <div class="info-row"><span class="label">邻接边</span><span class="value">${localAdjEdges.length}</span></div>
        <div style="margin-top:8px; font-size:12px; color:#64748b;">正在加载服务端详情...</div>
    `;
    try {
        const params = new URLSearchParams();
        params.set('result_id', graph.resultId);
        params.set('node_id', String(node.id || ''));
        params.set('level', String(graph.level || 'table'));
        const data = await aiAskApi(`/ai-ask/graphs/node-detail?${params.toString()}`);
        const adjNodes = Array.isArray(data?.adjacent_nodes) ? data.adjacent_nodes : [];
        const adjEdges = Array.isArray(data?.adjacent_edges) ? data.adjacent_edges : [];
        const edgesHtml = adjEdges.slice(0, 50).map((e) => `
            <tr>
                <td>${aiAskEsc(aiAskText(e.source, '-'))}</td>
                <td>${aiAskEsc(aiAskText(e.target, '-'))}</td>
                <td>${aiAskEsc(aiAskText(e.type, '-'))}</td>
                <td>${aiAskEsc(aiAskText(e.confidence, '-'))}</td>
            </tr>
        `).join('');
        detail.innerHTML = `
            <div class="section-header"><h3>节点详情</h3></div>
            <div class="info-row"><span class="label">ID</span><span class="value">${aiAskEsc(aiAskText(data?.node?.id, '-'))}</span></div>
            <div class="info-row"><span class="label">名称</span><span class="value">${aiAskEsc(aiAskText(data?.node?.label, '-'))}</span></div>
            <div class="info-row"><span class="label">类型</span><span class="value">${aiAskEsc(aiAskText(data?.node?.type, '-'))}</span></div>
            <div class="info-row"><span class="label">邻接节点</span><span class="value">${adjNodes.length}</span></div>
            <div class="info-row"><span class="label">邻接边</span><span class="value">${adjEdges.length}</span></div>
            <div style="margin-top:8px; font-size:12px; color:#475569;">邻接节点（Top 30）</div>
            <div class="data-table-responsive" style="margin-top:6px;">
                <table class="data-table">
                    <thead><tr><th>ID</th><th>名称</th><th>类型</th></tr></thead>
                    <tbody>
                        ${adjNodes.slice(0, 30).map((x) => `
                            <tr>
                                <td>${aiAskEsc(aiAskText(x.id, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.label, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.type, '-'))}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
            <div style="margin-top:10px; font-size:12px; color:#475569;">邻接边（Top 50）</div>
            <div class="data-table-responsive" style="margin-top:6px;">
                <table class="data-table">
                    <thead><tr><th>源</th><th>目标</th><th>类型</th><th>置信度</th></tr></thead>
                    <tbody>${edgesHtml || '<tr><td colspan="4" class="text-center">无</td></tr>'}</tbody>
                </table>
            </div>
        `;
        const pathSource = document.getElementById('aiGraphPathSource');
        if (pathSource && !String(pathSource.value || '').trim()) {
            pathSource.value = String(data?.node?.id || '');
        }
    } catch (err) {
        detail.innerHTML = `
            <div class="empty-state"><p>节点详情加载失败: ${aiAskEsc(err.message || err)}</p></div>
            <div style="margin-top:8px; font-size:12px; color:#64748b;">已降级展示本地节点信息。</div>
            <div class="info-row"><span class="label">ID</span><span class="value">${aiAskEsc(aiAskText(node?.id, '-'))}</span></div>
            <div class="info-row"><span class="label">名称</span><span class="value">${aiAskEsc(aiAskText(node?.label, '-'))}</span></div>
            <div class="info-row"><span class="label">类型</span><span class="value">${aiAskEsc(aiAskText(node?.type, '-'))}</span></div>
        `;
    }
}

function aiAskGraphShowEdgeDetail(edge, nodeMap) {
    const detail = document.getElementById('aiAskGraphDetail');
    if (!detail || !edge) return;
    const srcLabel = aiAskText(nodeMap[String(edge.source || '')]?.label, edge.source || '-');
    const dstLabel = aiAskText(nodeMap[String(edge.target || '')]?.label, edge.target || '-');
    detail.innerHTML = `
        <div class="section-header"><h3>边详情</h3></div>
        <div class="info-row"><span class="label">源</span><span class="value">${aiAskEsc(srcLabel)}</span></div>
        <div class="info-row"><span class="label">目标</span><span class="value">${aiAskEsc(dstLabel)}</span></div>
        <div class="info-row"><span class="label">类型</span><span class="value">${aiAskEsc(aiAskText(edge.type, '-'))}</span></div>
        <div class="info-row"><span class="label">置信度</span><span class="value">${aiAskEsc(aiAskText(edge.confidence, '-'))}</span></div>
        <div class="info-row"><span class="label">评分</span><span class="value">${aiAskEsc(aiAskText(edge.score, '-'))}</span></div>
        <div class="info-row"><span class="label">解释</span><span class="value">${aiAskEsc(aiAskText(edge.explain, '-'))}</span></div>
        <div style="margin-top:8px; font-size:12px; color:#475569;">提示：已自动把该边两端节点填入下方“路径分析”输入框。</div>
    `;
    const pathSource = document.getElementById('aiGraphPathSource');
    const pathTarget = document.getElementById('aiGraphPathTarget');
    if (pathSource && !String(pathSource.value || '').trim()) pathSource.value = String(edge.source || '');
    if (pathTarget && !String(pathTarget.value || '').trim()) pathTarget.value = String(edge.target || '');
}

window.aiAskGraphPathQuery = async function () {
    const graph = window.__aiAskGraphState.currentGraph || {};
    const resultId = String(graph.resultId || '').trim();
    const level = String(graph.level || 'table');
    const source = String(document.getElementById('aiGraphPathSource')?.value || '').trim();
    const target = String(document.getElementById('aiGraphPathTarget')?.value || '').trim();
    const el = document.getElementById('aiAskGraphPathResult');
    if (!el) return;
    if (!resultId || !source || !target) {
        el.innerHTML = '<div class="empty-state"><p>请先填写起点和终点</p></div>';
        return;
    }
    el.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 路径计算中...</div>';
    try {
        const params = new URLSearchParams();
        params.set('result_id', resultId);
        params.set('source', source);
        params.set('target', target);
        params.set('level', level);
        const data = await aiAskApi(`/ai-ask/graphs/path?${params.toString()}`);
        if (!data?.reachable) {
            el.innerHTML = '<div class="empty-state"><p>不可达：当前层级下未找到连通路径</p></div>';
            return;
        }
        const nodes = Array.isArray(data?.path_nodes) ? data.path_nodes : [];
        const edges = Array.isArray(data?.path_edges) ? data.path_edges : [];
        el.innerHTML = `
            <div class="info-row"><span class="label">可达</span><span class="value">是</span></div>
            <div class="info-row"><span class="label">路径长度</span><span class="value">${Math.max(0, nodes.length - 1)}</span></div>
            <div class="info-row"><span class="label">节点序列</span><span class="value">${aiAskEsc(nodes.map((x) => aiAskText(x.label, x.id)).join(' -> '))}</span></div>
            <div class="data-table-responsive" style="margin-top:8px;">
                <table class="data-table">
                    <thead><tr><th>源</th><th>目标</th><th>类型</th><th>置信度</th></tr></thead>
                    <tbody>
                        ${edges.map((e) => `
                            <tr>
                                <td>${aiAskEsc(aiAskText(e.source, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(e.target, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(e.type, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(e.confidence, '-'))}</td>
                            </tr>
                        `).join('')}
                    </tbody>
                </table>
            </div>
        `;
    } catch (err) {
        el.innerHTML = `<div class="empty-state"><p>路径计算失败: ${aiAskEsc(err.message || err)}</p></div>`;
    }
};

window.loadAiAskHistoryPage = async function (container, pageId) {
    if (!pageId) pageId = 'ai-ask-history';
    container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const data = await aiAskApi('/ai-ask/history/overview');
        const latest = Array.isArray(data?.latest_results) ? data.latest_results : [];
        container.innerHTML = `
            <div class="page-header"><h2>AI问数专栏 - 分析历史</h2></div>
            <div class="stats-grid">
                <div class="stat-card"><div class="stat-info"><div class="stat-value">${data.sessions || 0}</div><div class="stat-label">会话数</div></div></div>
                <div class="stat-card"><div class="stat-info"><div class="stat-value">${data.messages || 0}</div><div class="stat-label">消息数</div></div></div>
                <div class="stat-card"><div class="stat-info"><div class="stat-value">${data.tasks_total || 0}</div><div class="stat-label">任务数</div></div></div>
                <div class="stat-card"><div class="stat-info"><div class="stat-value">${data.tasks_success || 0}</div><div class="stat-label">成功任务</div></div></div>
                <div class="stat-card"><div class="stat-info"><div class="stat-value">${data.tasks_failed || 0}</div><div class="stat-label">失败任务</div></div></div>
            </div>
            <div class="card"><div class="card-body">
                <div class="section-header"><h3>最近结果</h3></div>
                <div class="data-table-responsive">
                    <table class="data-table">
                        <thead><tr><th>结果ID</th><th>类型</th><th>LLM状态</th><th>模型</th><th>Token(入/出)</th><th>时间</th><th>操作</th></tr></thead>
                        <tbody>
                            ${latest.map((x) => `
                                <tr>
                                    <td>${aiAskEsc(aiAskText(x.result_id, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(x.result_type, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(x?.structured?.llm?.status, 'SKIPPED'))}</td>
                                    <td>${aiAskEsc(aiAskText(x.model_name || x?.structured?.llm?.model_name, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText((x?.structured?.llm?.tokens_input ?? x.tokens_input ?? 0), '0'))}/${aiAskEsc(aiAskText((x?.structured?.llm?.tokens_output ?? x.tokens_output ?? 0), '0'))}</td>
                                    <td>${aiAskEsc(aiAskText(x.generated_at, '-'))}</td>
                                    <td><button class="btn btn-secondary btn-sm" onclick="aiAskOpenResultDetail('${aiAskEsc(aiAskText(x.result_id, ''))}')">详情</button></td>
                                </tr>
                            `).join('') || '<tr><td colspan="7" class="text-center">暂无历史</td></tr>'}
                        </tbody>
                    </table>
                </div>
            </div></div>
        `;
        pageContents[pageId] = container.innerHTML;
    } catch (err) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${aiAskEsc(err.message || err)}</p></div>`;
        pageContents[pageId] = container.innerHTML;
    }
};

function _extractFilenameFromDisposition(disposition, fallbackName) {
    const fallback = String(fallbackName || 'download.xlsx');
    const text = String(disposition || '');
    const utf8Match = text.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
        try {
            return decodeURIComponent(utf8Match[1].replace(/["']/g, '')) || fallback;
        } catch (err) {
            return utf8Match[1].replace(/["']/g, '') || fallback;
        }
    }
    const asciiMatch = text.match(/filename\s*=\s*("?)([^";]+)\1/i);
    if (asciiMatch && asciiMatch[2]) {
        return asciiMatch[2].trim() || fallback;
    }
    return fallback;
}

async function downloadFileWithAuth(url, fallbackName) {
    if (!url) {
        showNotification('下载地址无效', 'error');
        return false;
    }
    showLoading();
    try {
        const response = await fetch(url, { method: 'GET' });
        if (!response.ok) {
            let message = `下载失败 (${response.status})`;
            const contentType = String(response.headers.get('content-type') || '').toLowerCase();
            if (contentType.includes('application/json')) {
                const payload = await response.json().catch(() => ({}));
                if (payload && payload.message) message = payload.message;
            } else {
                const text = await response.text().catch(() => '');
                if (text) message = text.slice(0, 200);
            }
            throw new Error(message);
        }
        const blob = await response.blob();
        const disposition = response.headers.get('content-disposition') || response.headers.get('Content-Disposition') || '';
        const filename = _extractFilenameFromDisposition(disposition, fallbackName);
        const objectUrl = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = objectUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
        return true;
    } catch (err) {
        showNotification(`下载失败: ${err.message || err}`, 'error');
        return false;
    } finally {
        hideLoading();
    }
}
window.downloadFileWithAuth = downloadFileWithAuth;

async function downloadFileWithAuthPost(url, body, fallbackName) {
    if (!url) {
        showNotification('下载地址无效', 'error');
        return null;
    }
    showLoading();
    try {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body || {}),
        });
        if (!response.ok) {
            let message = `下载失败 (${response.status})`;
            const contentType = String(response.headers.get('content-type') || '').toLowerCase();
            if (contentType.includes('application/json')) {
                const payload = await response.json().catch(() => ({}));
                if (payload && payload.message) message = payload.message;
            } else {
                const text = await response.text().catch(() => '');
                if (text) message = text.slice(0, 200);
            }
            throw new Error(message);
        }
        const blob = await response.blob();
        const disposition = response.headers.get('content-disposition') || response.headers.get('Content-Disposition') || '';
        const filename = _extractFilenameFromDisposition(disposition, fallbackName);
        const objectUrl = window.URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = objectUrl;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
        return {
            filename,
            includedCount: response.headers.get('X-Export-Included-Count'),
            skippedCount: response.headers.get('X-Export-Skipped-Count'),
        };
    } catch (err) {
        showNotification(`下载失败: ${err.message || err}`, 'error');
        return null;
    } finally {
        hideLoading();
    }
}
window.downloadFileWithAuthPost = downloadFileWithAuthPost;

setTimeout(() => {
    renderCurrentUser();
    if (getAccessToken()) {
        window.AuthManager.me().catch(() => null);
    }
}, 0);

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

        let backBtn = actions.querySelector('.modal-back-btn');
        if (!backBtn) {
            backBtn = document.createElement('button');
            backBtn.className = 'modal-back-btn';
            backBtn.type = 'button';
            backBtn.setAttribute('onclick', 'modalBack()');
            backBtn.innerHTML = '<i class="fas fa-arrow-left"></i>';
            actions.insertBefore(backBtn, toggleBtn);
        }
    });

    syncModalToggleButtons();
    forceModalToggleButtonTitles();
    updateModalBackButton();
}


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
            const actionText = mode === 'edit' ? '修改' : '新增';
            if (!window.confirm(`确认${actionText}该标准代码吗？`)) return;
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
            <div style="margin:10px 0;"><button class="btn btn-secondary" onclick="addStandardCodeItemRow()"><i class="fas fa-plus"></i> 新增代码</button></div>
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
                <button class="btn btn-secondary" onclick="downloadStandardCodeTemplate()"><i class="fas fa-download"></i> 下载模板</button>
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
        downloadFileWithAuth(`${API_BASE}/standard-codes/template`, 'standard_code_items_template.xlsx');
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
        setupCompactMultiSelect(tbSel, 8);
        dbSel.innerHTML = '<option value="">选择数据库</option>';
        tbSel.innerHTML = '<option value="">选择数据表（可选）</option>';
        if (tbSel.options[0]) tbSel.options[0].selected = true;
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
        const selectedIds = new Set(
            Array.from(tbSel.selectedOptions || [])
                .map((option) => String(option.value || ''))
                .filter((value) => value)
        );
        const all = Array.isArray(window.__cpTables) ? window.__cpTables : [];
        const rows = db ? all.filter((x) => (x.database_name || x.schema_name || '') === db) : all;
        tbSel.innerHTML = '<option value="">选择数据表（可选）</option>' + rows.map((x) => {
            const name = t(x.table_name, '');
            const cn = t(x.table_name_cn, '');
            const schema = t(x.database_name || x.schema_name, 'public');
            const label = cn && cn !== '-' ? `${name} (${cn})` : name;
            const tableId = x.id ?? x.table_id ?? '';
            const selected = selectedIds.has(String(tableId)) ? 'selected' : '';
            return `<option value="${e(tableId)}" data-schema="${e(schema)}" data-table-name="${e(name)}" ${selected}>${e(label)}</option>`;
        }).join('');
        if (!selectedIds.size && tbSel.options[0]) tbSel.options[0].selected = true;
        normalizeCompactMultiSelectSelection(tbSel);
        updateCompactMultiSelectTitle(tbSel);
    };

    function resolveComprehensiveTargetsV2() {
        const db = document.getElementById('cpDatabaseSelect')?.value || '';
        const selectedTableIds = getSelectedNonEmptyValuesFromSelect('cpTableSelect');
        const rows = Array.isArray(window.__cpTables) ? window.__cpTables : [];
        const normalized = rows.map((x) => ({
            tableId: String(x.id ?? x.table_id ?? '').trim(),
            tableName: t(x.table_name, ''),
            schema: t(x.database_name || x.schema_name, 'public')
        })).filter((x) => x.tableId && x.tableName);

        let targets = normalized;
        if (db) targets = targets.filter((x) => x.schema === db);
        if (selectedTableIds.length > 0) {
            const selectedSet = new Set(selectedTableIds.map((id) => String(id)));
            targets = targets.filter((x) => selectedSet.has(String(x.tableId)));
        }

        const uniq = new Map();
        targets.forEach((x) => {
            if (!uniq.has(x.tableId)) uniq.set(x.tableId, x);
        });
        return Array.from(uniq.values());
    }

    async function createBaseProbeTaskV2(taskType, sourceId, tableId) {
        return fetch(`${API_BASE}/probe/tasks`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ task_type: taskType, source_id: sourceId, table_id: tableId })
        }).then((res) => res.json());
    }

    async function createCodeFieldTaskV2(sourceId, target, enableAiJudgement = true) {
        return fetch(`${API_BASE}/code-field/probe-tasks`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                task_name: `代码字段探查_${target.schema}.${target.tableName}`,
                datasource_id: sourceId,
                table_id: target.tableId,
                database_name: target.schema,
                table_name: target.tableName,
                params_config: {},
                enable_ai_judgement: Boolean(enableAiJudgement)
            })
        }).then((res) => res.json());
    }

    async function getProbeTaskStatusV2(taskId) {
        try {
            const result = await fetch(`${API_BASE}/probe/tasks/${encodeURIComponent(taskId)}`).then((res) => res.json());
            return result.code === 200 ? (result.data?.status || '') : '';
        } catch (_) {
            return '';
        }
    }

    async function waitProbeTasksV2(taskIds, timeoutMs = 60 * 60 * 1000, intervalMs = 5000) {
        const terminal = new Set(['SUCCESS', 'FAILED', 'CANCELLED']);
        const pending = new Set((taskIds || []).filter(Boolean));
        const statuses = {};
        const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
        const deadline = Date.now() + timeoutMs;

        while (pending.size > 0 && Date.now() < deadline) {
            const ids = Array.from(pending);
            const pairs = await Promise.all(ids.map(async (id) => [id, await getProbeTaskStatusV2(id)]));
            pairs.forEach(([id, status]) => {
                if (!status) return;
                statuses[id] = status;
                if (terminal.has(status)) pending.delete(id);
            });
            if (pending.size > 0) await sleep(intervalMs);
        }

        if (pending.size > 0) {
            pending.forEach((id) => {
                statuses[id] = statuses[id] || 'TIMEOUT';
            });
        }
        return statuses;
    }

    window.createComprehensiveProbeTasks = function () {
        const sourceId = document.getElementById('cpSourceSelect')?.value || '';
        if (!sourceId) return note('请先选择任务数据源', 'warning');
        const aiModeValue = document.getElementById('cpEnableAiJudgement')?.value || 'yes';
        const enableAiJudgement = aiModeValue !== 'no';

        const targets = resolveComprehensiveTargetsV2();
        if (!targets.length) return note('请先选择探查范围（数据源/数据库/数据表）', 'warning');

        note(
            `正在按队列提交任务：最多同时处理10张表（AI判定：${enableAiJudgement ? '是' : '否'}），请在“探查任务历史”查看状态`,
            'info'
        );

        (async () => {
            const maxConcurrentTables = 10;
            const counters = {
                creationFailed: 0,
                precheckBlocked: 0,
                tableLevelCreateFailed: 0,
                tableLevelSuccess: 0,
                tableLevelFailed: 0
            };

            const runTablePipeline = async (target) => {
                const [qualityResult, sensitiveResult, codeFieldResult] = await Promise.all([
                    createBaseProbeTaskV2('quality', sourceId, target.tableId),
                    createBaseProbeTaskV2('sensitive', sourceId, target.tableId),
                    createCodeFieldTaskV2(sourceId, target, enableAiJudgement)
                ]);

                const qualityTaskId = qualityResult?.code === 200 ? qualityResult.data?.task_id : '';
                const sensitiveTaskId = sensitiveResult?.code === 200 ? sensitiveResult.data?.task_id : '';
                const codeFieldTaskId = codeFieldResult?.code === 200 ? codeFieldResult.data?.task_id : '';
                if (!(qualityTaskId && sensitiveTaskId && codeFieldTaskId)) {
                    counters.creationFailed += 1;
                    return;
                }

                const preStatuses = await waitProbeTasksV2([qualityTaskId, sensitiveTaskId, codeFieldTaskId], 4 * 60 * 60 * 1000, 5000);
                const s1 = preStatuses[qualityTaskId] || '';
                const s2 = preStatuses[sensitiveTaskId] || '';
                const s3 = preStatuses[codeFieldTaskId] || '';
                if (!(s1 === 'SUCCESS' && s2 === 'SUCCESS' && s3 === 'SUCCESS')) {
                    counters.precheckBlocked += 1;
                    return;
                }

                const tableLevelResult = await fetch(`${API_BASE}/probe/table-level/tasks`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        source_id: sourceId,
                        table_id: target.tableId,
                        enable_ai_judgement: Boolean(enableAiJudgement)
                    })
                }).then((res) => res.json());
                if (tableLevelResult.code !== 200 || !tableLevelResult?.data?.task_id) {
                    counters.tableLevelCreateFailed += 1;
                    return;
                }
                const tableLevelTaskId = tableLevelResult.data.task_id;
                const tlStatusMap = await waitProbeTasksV2([tableLevelTaskId], 4 * 60 * 60 * 1000, 5000);
                const tlStatus = tlStatusMap[tableLevelTaskId] || '';
                if (tlStatus === 'SUCCESS') {
                    counters.tableLevelSuccess += 1;
                } else {
                    counters.tableLevelFailed += 1;
                }
            };

            let cursor = 0;
            const runWorker = async () => {
                while (cursor < targets.length) {
                    const index = cursor++;
                    const current = targets[index];
                    try {
                        await runTablePipeline(current);
                    } catch (_) {
                        counters.creationFailed += 1;
                    }
                }
            };
            const workerCount = Math.min(maxConcurrentTables, targets.length);
            await Promise.all(Array.from({ length: workerCount }, runWorker));

            if (counters.creationFailed > 0) note(`${counters.creationFailed} 张表前置任务创建失败，已跳过`, 'warning');
            if (counters.precheckBlocked > 0) note(`${counters.precheckBlocked} 张表前置任务未全部成功，未启动表级探查`, 'warning');
            if (counters.tableLevelCreateFailed > 0) note(`${counters.tableLevelCreateFailed} 张表表级任务创建失败`, 'warning');
            if (counters.tableLevelSuccess > 0) note(`已完成 ${counters.tableLevelSuccess} 张表的四类探查流水`, 'success');
            if (counters.tableLevelSuccess === 0 && (counters.tableLevelFailed > 0 || counters.precheckBlocked > 0 || counters.creationFailed > 0)) {
                note('本次未完成有效四类探查流水，请在“探查任务历史”查看详情', 'warning');
            }
        })().catch((err) => {
            note(`任务创建失败: ${err.message}`, 'error');
        });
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
    window.downloadComprehensiveReportExcel = function () {
        const q = window.cpBuildReportQuery(1);
        q.delete('page');
        q.delete('per_page');
        downloadFileWithAuth(`${API_BASE}/probe/comprehensive-report/export?${q.toString()}`, 'comprehensive_report.xlsx');
    };

    // Legacy renderer kept for rollback reference; active renderer is defined later.
    window.renderComprehensiveReportLegacyV1 = function (d) {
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
                            <th>字段</th>
                            <th>字段中文</th>
                            <th>敏感命中</th>
                            <th>完整率</th>
                            <th>唯一率</th>
                            <th>判定结果</th>
                            <th>子类</th>
                            <th>标准匹配</th>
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
                        <select id="cpTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表"><option value="">选择数据表（可选）</option></select>
                        <select id="cpEnableAiJudgement">
                            <option value="yes" selected>是否进行AI判定：是</option>
                            <option value="no">是否进行AI判定：否（跳过AI）</option>
                        </select>
                        <button class="btn btn-primary" onclick="createComprehensiveProbeTasks()"><i class="fas fa-play"></i> 一键创建四类探查任务</button>
                    </div>
                </div>
            </div>
            <div class="card">
                <div class="card-body">
                    <h3 style="margin-top:0; margin-bottom:12px;">综合探查报告</h3>
                    <div class="filter-bar">
                        <select id="cpReportSourceSelect" onchange="loadComprehensiveReport(1)"><option value="">筛选数据源（全部）</option></select>
                        <input type="text" id="cpReportTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadComprehensiveReport(1)">
                        <input type="text" id="cpReportFieldKeyword" placeholder="字段名（支持模糊））" onkeyup="if(event.key==='Enter')loadComprehensiveReport(1)">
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
        loadCodeFieldTaskList();
    };

    window.createCodeFieldProbeTaskFromPage = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const sel = document.getElementById('cfTableSelect');
        const tableId = sel?.value || '';
        const opt = sel?.options?.[sel.selectedIndex];
        const schema = opt?.dataset?.schema || 'public';
        const table = opt?.dataset?.tableName || '';
        if (!sourceId) return note('Please select a data source first', 'warning');
        if (!tableId || !table) return note('Please select a table first', 'warning');
        if (typeof showLoading === 'function') showLoading();
        try {
            const x = await fetch(`${API_BASE}/code-field/probe-tasks`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_name: `代码字段探查_${schema}.${table}`, datasource_id: sourceId, table_id: tableId, database_name: schema, table_name: table, params_config: {} }) }).then((res) => res.json());
            if (x.code !== 200) return note(x.message || '创建任务失败', 'error');
            note('Probe task created', 'success');
            window.loadCodeFieldTasks();
            loadCodeFieldTaskList();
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
                                <th>表名</th>
                                <th>表中文名</th>
                                <th>字段</th>
                                <th>判定结果 <span class="tooltip-info" data-tooltip="${e(tooltip)}">?</span></th>
                                <th>子类</th>
                                <th>枚举值数</th>
                                <th>标准匹配</th>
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

    // Legacy page renderer kept for rollback reference; active renderer is defined later.
    window.loadCodeFieldProbePageLegacyV1 = function (container, pageId) {
        if (!pageId) pageId = 'code-field-probe';
        container.innerHTML = `<div class="page-header"><h2>代码字段探查</h2></div><div class="card"><div class="card-body"><div class="section-header" style="margin-bottom:10px;"><h3 style="margin:0;">创建探查任务</h3></div><div class="filter-bar"><select id="cfSourceSelect" onchange="loadCodeFieldTablesBySource()"><option value="">选择数据源</option></select><select id="cfTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表"><option value="">选择数据表</option></select><button class="btn btn-primary" onclick="createCodeFieldProbeTaskFromPage()"><i class="fas fa-play"></i> 创建探查任务</button></div></div></div><div class="card" style="margin: 12px 0 18px;"><div class="card-body"><div class="section-header" style="margin-bottom:10px; display:flex; align-items:center; justify-content:space-between;"><h3 style="margin:0;">最近探查任务</h3><div class="toolbar-right" style="display:flex; gap:8px;"><button class="btn btn-secondary" onclick="loadCodeFieldTaskList()"><i class="fas fa-sync"></i> 刷新</button><button class="btn btn-secondary" onclick="openProbeTasksWithType('code_field')"><i class="fas fa-list"></i> 查看全部</button></div></div><div id="codeFieldTaskList" class="data-list" data-per-page="10"></div></div></div><div id="cfStats" class="stats-grid"></div><div class="card"><div class="card-body"><div class="filter-bar"><select id="cfTaskSelect" onchange="loadCodeFieldStats(); loadCodeFieldResults(1)"><option value=\"\">全部任务</option></select><input type="text" id="cfTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadCodeFieldResults(1)"><input type="text" id="cfFieldKeyword" placeholder="字段名（支持模糊）" onkeyup="if(event.key==='Enter')loadCodeFieldResults(1)"><select id="cfProbeResult"><option value=\"\">判定结果（全部）</option><option value=\"CODE_FIELD\">代码字段</option><option value=\"SUSPECT_CODE_FIELD\">疑似代码字段</option><option value=\"NOT_CODE_FIELD\">非代码字段</option></select><button class="btn btn-secondary" onclick="loadCodeFieldResults(1)"><i class="fas fa-search"></i> 查询</button><button class="btn btn-secondary" onclick="resetCodeFieldFilters()"><i class="fas fa-undo"></i> 重置</button></div><div id="cfResultContainer" class="data-list"></div><div id="cfResultPagination" class="pagination" style="margin-top:12px;"></div></div></div>`;
        pageContents[pageId] = container.innerHTML;
        if (typeof loadSourceOptions === 'function') loadSourceOptions('cfSourceSelect');
        window.loadCodeFieldTasks();
        window.loadCodeFieldStats();
        window.loadCodeFieldResults(1);
        loadCodeFieldTaskList();
    };
})();

// === Recovery Override: Code-field Probe (latest-style list/filter/sort/detail) ===
(function () {
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));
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
        const keepTables = Array.from(tableSelect.selectedOptions || [])
            .map((option) => String(option.value || ''))
            .filter((value) => value);
        setupCompactMultiSelect(tableSelect, 8);
        dbSelect.innerHTML = '<option value="">选择数据库</option>';
        tableSelect.innerHTML = '<option value="">选择数据表</option>';
        if (tableSelect.options[0]) tableSelect.options[0].selected = true;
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
            window.filterCodeFieldTablesByDb(keepTables);
        } catch (_) {
            window.__cfTables = [];
        }
    };

    window.loadCodeFieldFilterSchemas = async function (preferredSchema) {
        const sourceId = document.getElementById('cfFilterSourceId')?.value || '';
        const schemaSelect = document.getElementById('cfFilterSchemaName');
        if (!schemaSelect) return;

        const keep = String(preferredSchema ?? schemaSelect.value ?? '');
        schemaSelect.innerHTML = '<option value="">全部Schema</option>';
        if (!sourceId) return;

        try {
            const payload = await fetch(`${API_BASE}/datasources/${sourceId}/tables`).then((res) => res.json());
            const tables = normalizeTablesPayload(payload);
            const schemas = Array.from(new Set(
                tables.map((x) => text(x.database_name || x.schema_name, 'public')).filter(Boolean)
            )).sort((a, b) => a.localeCompare(b));

            schemaSelect.innerHTML += schemas.map((schema) => `<option value="${esc(schema)}">${esc(schema)}</option>`).join('');
            if (keep && schemas.includes(keep)) {
                schemaSelect.value = keep;
            }
        } catch (_) {
            // keep default option
        }
    };

    window.onCFResultSourceChange = async function () {
        await window.loadCodeFieldFilterSchemas('');
        window.applyCFResultFilters();
    };

    window.filterCodeFieldTablesByDb = function (preferredTableIds) {
        const db = document.getElementById('cfDatabaseSelect')?.value || '';
        const tableSelect = document.getElementById('cfTableSelect');
        if (!tableSelect) return;
        const keepTableIds = new Set(
            Array.isArray(preferredTableIds)
                ? preferredTableIds.map((id) => String(id))
                : Array.from(tableSelect.selectedOptions || [])
                    .map((option) => String(option.value || ''))
                    .filter((value) => value)
        );
        const all = Array.isArray(window.__cfTables) ? window.__cfTables : [];
        const rows = db ? all.filter((x) => text(x.database_name || x.schema_name, 'public') === db) : all;

        tableSelect.innerHTML = '<option value="">选择数据表</option>' + rows.map((x) => {
            const schema = text(x.database_name || x.schema_name, 'public');
            const tableName = text(x.table_name, '');
            const tableNameCn = text(x.table_name_cn, '');
            const tableId = x.table_id ?? x.id ?? '';
            const label = tableNameCn && tableNameCn !== '-' ? `${schema}.${tableName} (${tableNameCn})` : `${schema}.${tableName}`;
            const selected = keepTableIds.has(String(tableId)) ? 'selected' : '';
            return `<option value="${esc(tableId)}" data-schema="${esc(schema)}" data-table-name="${esc(tableName)}" ${selected}>${esc(label)}</option>`;
        }).join('');
        if (!keepTableIds.size && tableSelect.options[0]) tableSelect.options[0].selected = true;
        normalizeCompactMultiSelectSelection(tableSelect);
        updateCompactMultiSelectTitle(tableSelect);
    };

    window.createCodeFieldProbeTaskFromPage = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const enableAiJudgement = (document.getElementById('cfEnableAiJudgement')?.value || 'true') !== 'false';
        const sel = document.getElementById('cfTableSelect');
        const selectedOptions = Array.from(sel?.selectedOptions || []).filter((option) => option.value);
        const targets = selectedOptions.map((option) => ({
            tableId: option.value,
            schema: option.dataset?.schema || 'public',
            table: option.dataset?.tableName || ''
        })).filter((item) => item.tableId && item.table);

        if (!sourceId) return note('Please select a data source first', 'warning');
        if (!targets.length) return note('Please select at least one table', 'warning');
        if (typeof showLoading === 'function') showLoading();

        try {
            const nowSuffix = new Date().toISOString().replace('T', ' ').slice(0, 19);
            const results = await Promise.all(targets.map(async (target, index) => {
                const payload = {
                    task_name: `代码字段探查_${target.schema}.${target.table}_${nowSuffix}_${index + 1}`,
                    datasource_id: sourceId,
                    table_id: target.tableId,
                    database_name: target.schema,
                    table_name: target.table,
                    params_config: {},
                    enable_ai_judgement: Boolean(enableAiJudgement)
                };
                try {
                    const response = await fetch(`${API_BASE}/code-field/probe-tasks`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(payload)
                    });
                    return await response.json();
                } catch (error) {
                    return { code: 500, message: error.message || '网络异常' };
                }
            }));

            const successCount = results.filter(item => item.code === 200).length;
            const failedCount = results.length - successCount;
            if (successCount > 0 && failedCount === 0) {
                note(`已创建 ${successCount} 个代码字段探查任务`, 'success');
            } else if (successCount > 0) {
                note(`已创建 ${successCount} 个任务，${failedCount} 个失败`, 'warning');
            } else {
                note(results[0]?.message || '创建探查任务失败', 'error');
            }

            await window.loadCodeFieldTasks();
            await window.loadCodeFieldStats();
            setTimeout(() => window.loadCodeFieldResults(1), 1200);
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.createSingleCodeFieldAIBackfill = async function (payload) {
        let parsed = {};
        try {
            parsed = JSON.parse(decodeURIComponent(payload || '') || '{}');
        } catch (err) {
            note(`打开单表AI补判失败: ${err.message}`, 'error');
            return;
        }

        const sourceId = text(parsed.source_id, '');
        const tableId = text(parsed.table_id, '');
        const tableName = text(parsed.table_name, '');
        const tableNameCn = text(parsed.table_name_cn, '');
        if (!sourceId || !tableId) {
            note('单表AI补判参数不完整', 'warning');
            return;
        }

        const tableCaption = (tableNameCn && tableNameCn !== '-') ? `${tableName}（${tableNameCn}）` : (tableName || tableId);
        const confirmText = `确认对单表执行AI补判吗？（强制模式）\n表：${tableCaption}`;
        if (!window.confirm(confirmText)) return;

        if (typeof showLoading === 'function') showLoading();
        try {
            const response = await fetch(`${API_BASE}/code-field/ai-backfill/tasks`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    source_id: sourceId,
                    table_id: tableId,
                    table_name: tableName,
                    only_missing: false,
                    force: true,
                    limit: 1000
                })
            });
            const result = await response.json();
            if (result.code !== 200) {
                note(result.message || '单表AI补判创建失败', 'error');
                return;
            }
            note(`已创建单表AI补判任务：${tableCaption}`, 'success');
            setTimeout(async () => {
                await window.loadCodeFieldTasks();
                await window.loadCodeFieldStats();
                await window.loadCodeFieldResults(1);
            }, 1200);
        } catch (err) {
            note(`单表AI补判创建失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.createCodeFieldAIBackfillTask = async function () {
        const sourceId = document.getElementById('cfSourceSelect')?.value || '';
        const sel = document.getElementById('cfTableSelect');
        const selectedOptions = Array.from(sel?.selectedOptions || []).filter((option) => option.value);
        const targets = selectedOptions.map((option) => ({
            tableId: option.value,
            table: option.dataset?.tableName || ''
        })).filter((item) => item.tableId || item.table);

        if (!sourceId) return note('请先选择数据源', 'warning');
        const confirmText = targets.length > 0
            ? `确认执行代码字段AI补判吗？将对已选 ${targets.length} 张表发起补判任务。`
            : '确认执行代码字段AI补判吗？将按当前数据源范围发起补判任务。';
        if (!window.confirm(confirmText)) return;

        if (typeof showLoading === 'function') showLoading();
        try {
            const finalTargets = targets.length > 0 ? targets : [{ tableId: '', table: '' }];
            const results = await Promise.all(finalTargets.map(async (target) => {
                const body = {
                    source_id: sourceId,
                    only_missing: true,
                    force: false,
                    limit: 1000
                };
                if (target.tableId) body.table_id = target.tableId;
                if (target.table) body.table_name = target.table;
                try {
                    const response = await fetch(`${API_BASE}/code-field/ai-backfill/tasks`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body)
                    });
                    return await response.json();
                } catch (error) {
                    return { code: 500, message: error.message || '网络异常' };
                }
            }));

            const successCount = results.filter((item) => item.code === 200).length;
            const failedCount = results.length - successCount;
            if (successCount > 0 && failedCount === 0) {
                note(`已创建 ${successCount} 个代码字段AI补判任务`, 'success');
            } else if (successCount > 0) {
                note(`已创建 ${successCount} 个任务，${failedCount} 个失败`, 'warning');
            } else {
                note(results[0]?.message || '创建AI补判任务失败', 'error');
            }

            setTimeout(async () => {
                await window.loadCodeFieldTasks();
                await window.loadCodeFieldStats();
                await window.loadCodeFieldResults(1);
            }, 1200);
        } catch (err) {
            note(`创建AI补判任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.loadCodeFieldDistinctTablesBySource = async function () {
        const sourceId = document.getElementById('cfDistinctSourceSelect')?.value || '';
        const schemaSelect = document.getElementById('cfDistinctSchemaSelect');
        const tableSelect = document.getElementById('cfDistinctTableSelect');
        if (!tableSelect || !schemaSelect) return;
        setupCompactMultiSelect(tableSelect, 8);
        schemaSelect.innerHTML = '<option value="">Schema范围：全部</option>';
        tableSelect.innerHTML = '<option value="">数据表范围：全部</option>';
        window.__cfDistinctTables = [];
        if (!sourceId) return;
        try {
            const payload = await fetch(`${API_BASE}/datasources/${sourceId}/tables`).then((res) => res.json());
            const tables = normalizeTablesPayload(payload).filter((x) => {
                const t = String(x.table_type || '').toUpperCase();
                return t === 'TABLE' || t === 'BASE TABLE';
            });
            window.__cfDistinctTables = tables;
            const schemas = Array.from(new Set(
                tables.map((x) => text(x.database_name || x.schema_name, 'public')).filter(Boolean)
            )).sort((a, b) => a.localeCompare(b));
            schemaSelect.innerHTML += schemas.map((schema) => `<option value="${esc(schema)}">${esc(schema)}</option>`).join('');
            if (schemaSelect.options[0]) schemaSelect.options[0].selected = true;
            if (typeof window.filterCodeFieldDistinctTablesBySchema === 'function') {
                window.filterCodeFieldDistinctTablesBySchema();
            }
        } catch (_) {
            // keep default option
        }
    };

    window.filterCodeFieldDistinctTablesBySchema = function () {
        const schema = document.getElementById('cfDistinctSchemaSelect')?.value || '';
        const tableSelect = document.getElementById('cfDistinctTableSelect');
        if (!tableSelect) return;
        const keepTableIds = new Set(
            Array.from(tableSelect.selectedOptions || [])
                .map((option) => String(option.value || ''))
                .filter((value) => value)
        );
        const all = Array.isArray(window.__cfDistinctTables) ? window.__cfDistinctTables : [];
        const rows = schema
            ? all.filter((x) => text(x.database_name || x.schema_name, 'public') === schema)
            : all;
        tableSelect.innerHTML = '<option value="">数据表范围：全部</option>' + rows.map((x) => {
            const schemaText = text(x.database_name || x.schema_name, 'public');
            const tableName = text(x.table_name, '');
            const tableNameCn = text(x.table_name_cn, '');
            const tableId = x.table_id ?? x.id ?? '';
            const selected = keepTableIds.has(String(tableId)) ? 'selected' : '';
            const label = tableNameCn && tableNameCn !== '-' ? `${schemaText}.${tableName} (${tableNameCn})` : `${schemaText}.${tableName}`;
            return `<option value="${esc(tableId)}" ${selected}>${esc(label)}</option>`;
        }).join('');
        if (!keepTableIds.size && tableSelect.options[0]) tableSelect.options[0].selected = true;
        normalizeCompactMultiSelectSelection(tableSelect);
        updateCompactMultiSelectTitle(tableSelect);
    };

    window.createCodeFieldDistinctSyncTask = async function () {
        const sourceId = document.getElementById('cfDistinctSourceSelect')?.value || '';
        const tableIds = getSelectedNonEmptyValuesFromSelect('cfDistinctTableSelect');
        const subTypes = getSelectedNonEmptyValuesFromSelect('cfDistinctSubTypeSelect');
        if (!sourceId) {
            note('请先选择数据源', 'warning');
            return;
        }
        const tip = [
            '确认执行代码字段值同步吗？',
            `数据源: ${sourceId}`,
            `数据表筛选: ${tableIds.length ? tableIds.length + ' 张' : '全部'}`,
            `子类型筛选: ${subTypes.length ? subTypes.join(' / ') : '全部'}`,
            '将按字段逐步提交，同字段旧值会先删除再写入新值。'
        ].join('\n');
        if (!window.confirm(tip)) return;

        if (typeof showLoading === 'function') showLoading();
        try {
            const response = await fetch(`${API_BASE}/code-field/distinct-sync/tasks`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    source_id: sourceId,
                    table_ids: tableIds,
                    result_sub_types: subTypes
                })
            });
            const result = await response.json();
            if (result.code !== 200) {
                note(result.message || '创建代码字段值同步任务失败', 'error');
                return;
            }
            const taskId = text(result.data?.task_id, '');
            note(`已创建代码字段值同步任务: ${taskId}，请在“探查任务历史”页面查看进度与结果`, 'success');
        } catch (err) {
            note(`创建代码字段值同步任务失败: ${err.message}`, 'error');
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
        const sourceId = document.getElementById('cfFilterSourceId')?.value || '';
        const schemaName = document.getElementById('cfFilterSchemaName')?.value || '';
        const params = new URLSearchParams();
        if (taskId) params.set('task_id', taskId);
        if (sourceId) params.set('source_id', sourceId);
        if (schemaName) params.set('schema_name', schemaName);
        const query = params.toString() ? `?${params.toString()}` : '';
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
        const perPage = num(document.getElementById('cfPerPage')?.value || container.dataset.perPage, 20);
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
        const sourceId = document.getElementById('cfFilterSourceId')?.value || '';
        const schemaName = document.getElementById('cfFilterSchemaName')?.value || '';

        if (taskId) params.set('task_id', taskId);
        if (sourceId) params.set('source_id', sourceId);
        if (schemaName) params.set('schema_name', schemaName);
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
            'cfFilterSourceId',
            'cfFilterSchemaName',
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
        if (typeof window.loadCodeFieldFilterSchemas === 'function') {
            window.loadCodeFieldFilterSchemas('');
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
                <div class="detail-item"><label>匹配码表</label><span>${esc(text(matchInfo.matched_table, '-'))}</span></div>
                <div class="detail-item"><label>匹配率：</label><span>${Number(matchInfo.match_rate || 0).toFixed(2)}%</span></div>
                <div class="detail-item"><label>交集数(a)：</label><span>${num(matchInfo.matched_count)}</span></div>
                <div class="detail-item"><label>标准代码数(b)：</label><span>${num(matchInfo.standard_code_count)}</span></div>
                <div class="detail-item"><label>字段去重数(c)：</label><span>${num(matchInfo.field_distinct_count)}</span></div>
                ${matchDetails.length > 0 ? `<div class="detail-item"><label>匹配明细：</label><span>${esc(matchDetails.slice(0, 10).map((item) => `${text(item.enum_value, '-')} -> ${text(item.matched_code || item.code_value, '-')}`).join('；'))}</span></div>` : ''}
            `;

            showModal('代码字段探查详情', `
                <div class="detail-grid">
                    <div class="detail-section">
                        <h4>字段信息</h4>
                        <div class="detail-item"><label>表英文名</label><span>${esc(text(row.table_name, '-'))}</span></div>
                        <div class="detail-item"><label>表中文名</label><span>${esc(text(row.table_name_cn, '-'))}</span></div>
                        <div class="detail-item"><label>字段名称</label><span>${esc(text(row.field_name, '-'))}</span></div>
                        <div class="detail-item"><label>数据类型</label><span>${esc(text(row.data_type, '-'))}</span></div>
                        <div class="detail-item"><label>判定结果</label><span>${esc(typeof getProbeResultName === 'function' ? getProbeResultName(row.probe_result) : text(row.probe_result, '-'))}</span></div>
                        <div class="detail-item"><label>子类型：</label><span>${esc(typeof getResultSubTypeName === 'function' ? getResultSubTypeName(row.result_sub_type) : text(row.result_sub_type, '-'))}</span></div>
                        <div class="detail-item"><label>枚举值数</label><span>${formatEnumCountDisplay(row.enum_count)}</span></div>
                        <div class="detail-item"><label>探查时间</label><span>${esc(text(row.probed_at, '-'))}</span></div>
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
                        <select id="cfTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表">
                            <option value="">选择数据表</option>
                        </select>
                        <select id="cfEnableAiJudgement" title="是否进行AI判定">
                            <option value="true" selected>AI判定：是</option>
                            <option value="false">AI判定：否（跳过AI）</option>
                        </select>
                        <button class="btn btn-primary" onclick="createCodeFieldProbeTaskFromPage()">
                            <i class="fas fa-play"></i> 创建探查任务
                        </button>
                        <button class="btn btn-secondary" onclick="createCodeFieldAIBackfillTask()">
                            <i class="fas fa-robot"></i> AI补判
                        </button>
                    </div>
                </div>
            </div>
            <div class="card">
                <div class="card-body">
                    <div class="section-header" style="margin-bottom: 10px;"><h3 style="margin: 0;">代码字段值同步</h3></div>
                    <div class="filter-bar">
                        <select id="cfDistinctSourceSelect" onchange="loadCodeFieldDistinctTablesBySource()">
                            <option value="">选择数据源（必选）</option>
                        </select>
                        <select id="cfDistinctSchemaSelect" onchange="filterCodeFieldDistinctTablesBySchema()">
                            <option value="">Schema范围：全部</option>
                        </select>
                        <select id="cfDistinctTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表（非必选）">
                            <option value="">数据表范围：全部</option>
                        </select>
                        <select id="cfDistinctSubTypeSelect" multiple title="代码判断子类型（非必选，可多选）">
                            <option value="">子类型范围：全部</option>
                            <option value="STANDARD_CODE">标准代码</option>
                            <option value="HIGH_ENUM_CODE">高枚举代码</option>
                            <option value="TRANSLATED_CODE">翻译后代码</option>
                            <option value="FLAG_FIELD">标识字段</option>
                            <option value="DATE_TIME_FIELD">日期时间字段</option>
                            <option value="TIME_INCREMENT_FIELD">时间增量字段</option>
                            <option value="SEQUENCE_FIELD">序号字段</option>
                            <option value="UNIQUE_VALUE_FIELD">唯一值字段</option>
                            <option value="LOGICAL_PRIMARY_KEY_FIELD">逻辑主键字段</option>
                            <option value="LOGICAL_FOREIGN_KEY_FIELD">逻辑外键字段</option>
                        </select>
                        <button class="btn btn-primary" onclick="createCodeFieldDistinctSyncTask()">
                            <i class="fas fa-database"></i> 同步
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
                        <select id="cfFilterSourceId" onchange="onCFResultSourceChange()">
                            <option value="">全部数据源</option>
                        </select>
                        <select id="cfFilterSchemaName" onchange="applyCFResultFilters()">
                            <option value="">全部Schema</option>
                        </select>
                        <input type="text" id="cfFilterTableName" placeholder="筛选表英文名（模糊）" onkeyup="if(event.key==='Enter')applyCFResultFilters()">
                        <input type="text" id="cfFilterTableNameCn" placeholder="筛选表中文名（模糊）" onkeyup="if(event.key==='Enter')applyCFResultFilters()">
                        <input type="text" id="cfFilterFieldName" placeholder="筛字段名（模糊）" onkeyup="if(event.key==='Enter')applyCFResultFilters()">
                        <select id="cfFilterProbeResult">
                            <option value="">全部判定结果</option>
                            <option value="CODE_FIELD">代码字段</option>
                            <option value="SUSPECT_CODE_FIELD">疑似代码字段</option>
                            <option value="NOT_CODE_FIELD">非代码字段</option>
                        </select>
                        <select id="cfFilterResultSubType">
                            <option value="">全部子类</option>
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
            loadSourceOptions('cfFilterSourceId');
            loadSourceOptions('cfDistinctSourceSelect');
        }
        const distinctSubTypeSelect = document.getElementById('cfDistinctSubTypeSelect');
        if (distinctSubTypeSelect) {
            setupCompactMultiSelect(distinctSubTypeSelect, 8);
            if (distinctSubTypeSelect.options[0]) distinctSubTypeSelect.options[0].selected = true;
            normalizeCompactMultiSelectSelection(distinctSubTypeSelect);
            updateCompactMultiSelectTitle(distinctSubTypeSelect);
        }
        if (typeof window.loadCodeFieldFilterSchemas === 'function') window.loadCodeFieldFilterSchemas('');
        if (typeof window.loadCodeFieldDistinctTablesBySource === 'function') window.loadCodeFieldDistinctTablesBySource();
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
        const semantic = (matchInfo.ai_semantic_check && typeof matchInfo.ai_semantic_check === 'object') ? matchInfo.ai_semantic_check : {};
        const semanticVerdict = text(semantic.verdict, '').toUpperCase();
        const matched = !!matchInfo.matched && !!matchInfo.matched_table;
        const semanticRejected = semanticVerdict === 'REJECTED' && !matched;
        if (semanticRejected) {
            const reason = text(semantic.reason, '语义复核未通过');
            return `<span title="${esc(reason)}" style="color:#c62828;font-weight:600;">语义未通过</span>`;
        }
        const rate = Number(matchInfo.match_rate || 0);
        const level = text(matchInfo.match_level, '');
        if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
        let suffix = '';
        if (semanticVerdict === 'CONFIRMED') suffix = ' <span style="color:#2e7d32;">(语义通过)</span>';
        if (semanticVerdict === 'UNCERTAIN') suffix = ' <span style="color:#ef6c00;">(语义待确认)</span>';
        return `<span class="match-level-${esc(level)}">${esc(matchInfo.matched_table)}(${rate.toFixed(2)}%)</span>${suffix}`;
    }

    function formatSemanticRecheckDisplay(matchInfo) {
        if (!matchInfo || typeof matchInfo !== 'object') return '<span style="color:#8c8c8c;">-</span>';
        const semantic = (matchInfo.ai_semantic_check && typeof matchInfo.ai_semantic_check === 'object') ? matchInfo.ai_semantic_check : {};
        const status = text(semantic.status, '').toUpperCase();
        const verdict = text(semantic.verdict, '').toUpperCase();
        const confRaw = Number(semantic.confidence);
        const confText = Number.isFinite(confRaw) ? ` ${confRaw.toFixed(1)}%` : '';
        const reason = text(semantic.reason, '').trim();
        const title = reason ? ` title="${esc(reason)}"` : '';

        if (!status || status === 'SKIPPED' || status === 'DISABLED') {
            return '<span style="color:#8c8c8c;">未触发</span>';
        }
        if (status === 'FAILED') {
            return `<span style="color:#c62828;"${title}>复核失败</span>`;
        }
        if (verdict === 'CONFIRMED') {
            return `<span style="color:#2e7d32;font-weight:600;"${title}>通过${confText}</span>`;
        }
        if (verdict === 'REJECTED') {
            return `<span style="color:#c62828;font-weight:600;"${title}>驳回${confText}</span>`;
        }
        if (verdict === 'UNCERTAIN') {
            return `<span style="color:#ef6c00;font-weight:600;"${title}>待确认${confText}</span>`;
        }
        return `<span style="color:#8c8c8c;"${title}>${esc(status || '-')}</span>`;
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
                <td colspan="13">
                    <div class="empty-state" style="padding: 12px 0;">
                        <p>暂无代码字段探查结果</p>
                    </div>
                </td>
            </tr>
        ` : rows.map((x) => `
            <tr>
                <td>${esc(text(x.source_name || x.source_id, '-'))}</td>
                <td>${esc(text(x.table_name, '-'))}</td>
                <td>${esc(text(x.table_name_cn, '-'))}</td>
                <td>${esc(text(x.field_name, '-'))}</td>
                <td>${esc(text(x.field_name_cn, '-'))}</td>
                <td>${esc(text(x.data_type, '-'))}</td>
                <td><span class="result-badge result-${esc(text(x.probe_result, 'NOT_CODE_FIELD'))}">${esc(typeof getProbeResultName === 'function' ? getProbeResultName(x.probe_result) : text(x.probe_result, '-'))}</span></td>
                <td>${esc(typeof getResultSubTypeName === 'function' ? getResultSubTypeName(x.result_sub_type) : text(x.result_sub_type, '-'))}</td>
                <td>${formatEnumCountDisplayLocal(x.enum_count)}</td>
                <td>${formatStandardMatchDisplay(x.standard_code_match)}</td>
                <td>${formatSemanticRecheckDisplay(x.standard_code_match)}</td>
                <td>${esc(text(x.probed_at, '-'))}</td>
                <td>
                    <button class="btn-link" onclick="viewCFResultDetail(${num(x.id)})">详情</button>
                    <span style="margin:0 6px;color:#d9d9d9;">|</span>
                    <button class="btn-link" onclick="createSingleCodeFieldAIBackfill('${encodeURIComponent(JSON.stringify({ source_id: text(x.source_id, ''), table_id: text(x.table_id, ''), table_name: text(x.table_name, ''), table_name_cn: text(x.table_name_cn, '') }))}')">AI补判</button>
                </td>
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
                            <th>数据源名称</th>
                            ${sortHeader('表英文名', 'table_name')}
                            ${sortHeader('表中文名', 'table_name_cn')}
                            ${sortHeader('字段名称', 'field_name')}
                            ${sortHeader('字段中文', 'field_name_cn')}
                            ${sortHeader('数据类型', 'data_type')}
                            ${sortHeader(`判定结果 <span class="tooltip-info" data-tooltip="${tooltipText}">i</span>`, 'probe_result')}
                            ${sortHeader('子类型', 'result_sub_type')}
                            ${sortHeader('枚举值数', 'enum_count')}
                            ${sortHeader('标准匹配', 'standard_match')}
                            <th>AI复核</th>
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
        const perPage = num(document.getElementById('cfPerPage')?.value || container.dataset.perPage, 20);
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
        const sourceId = document.getElementById('cfFilterSourceId')?.value || '';
        const schemaName = document.getElementById('cfFilterSchemaName')?.value || '';

        if (taskId) params.set('task_id', taskId);
        if (sourceId) params.set('source_id', sourceId);
        if (schemaName) params.set('schema_name', schemaName);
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
            const matchLevel = text(matchInfo?.match_level, '-');
            const matchDetails = Array.isArray(matchInfo?.details) ? matchInfo.details : [];
            const semanticCheck = (matchInfo && typeof matchInfo.ai_semantic_check === 'object') ? matchInfo.ai_semantic_check : {};
            const semanticStatus = text(semanticCheck.status, '-').toUpperCase();
            const semanticVerdict = text(semanticCheck.verdict, '-').toUpperCase();
            const semanticConf = Number(semanticCheck.confidence || 0);
            const semanticReason = text(semanticCheck.reason, '-');
            const semanticEvidence = Array.isArray(semanticCheck.evidence) ? semanticCheck.evidence.slice(0, 6) : [];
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
                    <div class="detail-item"><label>匹配码表</label><span>${esc(text(matchInfo.matched_table, '-'))}</span></div>
                    <div class="detail-item"><label>匹配率：</label><span>${matchRate.toFixed(2)}%</span></div>
                    <div class="detail-item"><label>匹配等级</label><span class="match-level-${esc(matchLevel)}">${esc(matchLevel)}</span></div>
                    <div class="detail-item"><label>交集数/分母</label><span>${num(matchInfo.matched_count)}/${denominatorCount}</span></div>
                    <div class="detail-item"><label>语义复核</label><span>${esc(semanticVerdict || '-')} ${Number.isFinite(semanticConf) ? `(${semanticConf.toFixed(1)}%)` : ''}</span></div>
                </div>
                <div class="detail-item"><label>复核状态</label><span>${esc(semanticStatus)}</span></div>
                <div class="detail-item"><label>复核理由</label><span>${esc(semanticReason)}</span></div>
                ${semanticEvidence.length ? `<div class="detail-item"><label>复核证据</label><span>${esc(semanticEvidence.join('；'))}</span></div>` : ''}
                ${matchDetails.length > 0 ? `
                    <div class="detail-item" style="margin-top:8px;">
                        <label>匹配明细</label>
                        <span>${esc(matchDetails.slice(0, 10).map((d) => `${text(d.enum_value, '-')}->${text(d.matched_code || d.code_value, '-')}`).join('；'))}</span>
                    </div>
                ` : ''}
            ` : `
                <div style="color:#8c8c8c;">未匹配到标准代码</div>
                <div class="detail-item"><label>语义复核</label><span>${esc(semanticVerdict || '-')} ${Number.isFinite(semanticConf) ? `(${semanticConf.toFixed(1)}%)` : ''}</span></div>
                <div class="detail-item"><label>复核状态</label><span>${esc(semanticStatus)}</span></div>
                <div class="detail-item"><label>复核理由</label><span>${esc(semanticReason)}</span></div>
                ${semanticEvidence.length ? `<div class="detail-item"><label>复核证据</label><span>${esc(semanticEvidence.join('；'))}</span></div>` : ''}
            `;

            const probeResultName = typeof getProbeResultName === 'function' ? getProbeResultName(row.probe_result) : text(row.probe_result, '-');
            const resultSubTypeName = typeof getResultSubTypeName === 'function' ? getResultSubTypeName(row.result_sub_type) : text(row.result_sub_type, '-');
            const nullableText = (row.is_nullable === true || row.is_nullable === 'true' || row.is_nullable === 1) ? '是' : '否';

            showModal(`字段详情 - ${esc(text(row.field_name, '-'))}`, `
                <div class="detail-section">
                    <h4>基本信息</h4>
                    <div class="detail-grid">
                        <div class="detail-item"><label>表英文名</label><span>${esc(text(row.table_name, '-'))}</span></div>
                        <div class="detail-item"><label>表中文名</label><span>${esc(text(row.table_name_cn, '-'))}</span></div>
                        <div class="detail-item"><label>字段名称</label><span>${esc(text(row.field_name, '-'))}</span></div>
                        <div class="detail-item"><label>数据类型</label><span>${esc(text(row.data_type, '-'))}</span></div>
                        <div class="detail-item"><label>可空</label><span>${nullableText}</span></div>
                        <div class="detail-item"><label>判定结果</label><span class="result-badge result-${esc(text(row.probe_result, 'NOT_CODE_FIELD'))}">${esc(probeResultName)}</span></div>
                        <div class="detail-item"><label>子类型：</label><span>${esc(resultSubTypeName)}</span></div>
                        <div class="detail-item"><label>总记录数</label><span>${num(row.total_count)}</span></div>
                        <div class="detail-item"><label>去重计数</label><span>${num(row.distinct_count)}</span></div>
                        <div class="detail-item"><label>枚举值数</label><span>${num(row.enum_count)}</span></div>
                        <div class="detail-item"><label>探查时间</label><span>${esc(text(row.probed_at, '-'))}</span></div>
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
    const txt = (v, d = '-') => (v === null || v === undefined || String(v).trim() === '' ? d : String(v));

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

    function formatCpSemanticRecheckCell(codeField) {
        const row = (codeField && typeof codeField === 'object') ? codeField : {};
        const matchInfo = (row.standard_code_match && typeof row.standard_code_match === 'object') ? row.standard_code_match : {};
        const semantic = (matchInfo.ai_semantic_check && typeof matchInfo.ai_semantic_check === 'object') ? matchInfo.ai_semantic_check : {};
        const verdict = txt(row.standard_semantic_verdict, txt(semantic.verdict, '')).toUpperCase();
        const status = txt(semantic.status, '').toUpperCase();
        const confNum = Number(row.standard_semantic_confidence ?? semantic.confidence);
        const confText = Number.isFinite(confNum) ? ` ${confNum.toFixed(1)}%` : '';
        const reason = txt(row.standard_semantic_reason, txt(semantic.reason, '')).trim();
        const title = reason ? ` title="${esc(reason)}"` : '';

        if (verdict === 'CONFIRMED') {
            return `<span style="color:#2e7d32;font-weight:600;"${title}>通过${confText}</span>`;
        }
        if (verdict === 'REJECTED') {
            return `<span style="color:#c62828;font-weight:600;"${title}>驳回${confText}</span>`;
        }
        if (verdict === 'UNCERTAIN') {
            return `<span style="color:#ef6c00;font-weight:600;"${title}>待确认${confText}</span>`;
        }
        if (status === 'FAILED') {
            return `<span style="color:#c62828;"${title}>复核失败</span>`;
        }
        if (!status || status === 'SKIPPED' || status === 'DISABLED') {
            return '<span style="color:#8c8c8c;">未触发</span>';
        }
        return `<span style="color:#8c8c8c;"${title}>${esc(status)}</span>`;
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
                            <th>匹配</th>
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

    window.openComprehensiveCodeFieldDetail = function (index) {
        const rows = Array.isArray(window.comprehensiveReportRows) ? window.comprehensiveReportRows : [];
        const row = rows[index];
        if (!row) return;
        const codeField = row.code_field || {};
        const resultId = Number(codeField.result_id || 0);
        if (!Number.isFinite(resultId) || resultId <= 0) {
            if (typeof showNotification === 'function') showNotification('暂无代码字段详情', 'info');
            return;
        }
        if (typeof viewCFResultDetail === 'function') {
            viewCFResultDetail(resultId);
            return;
        }
        if (typeof showNotification === 'function') showNotification('代码字段详情功能不可用', 'warning');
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
            const codeDetailLink = Number(codeField.result_id || 0) > 0
                ? `<span class="cp-link" onclick="openComprehensiveCodeFieldDetail(${idx})">查看详情</span>`
                : '-';
            const semanticRecheckText = formatCpSemanticRecheckCell(codeField);

            return `
                <tr>
                    <td class="cp-sticky cp-sticky-1">${esc(row.source_name || row.source_id || '-')}</td>
                    <td class="cp-sticky cp-sticky-2">${esc(row.table_name || '-')}</td>
                    <td class="cp-sticky cp-sticky-3">${esc(row.table_name_cn || '-')}</td>
                    <td class="cp-sticky cp-sticky-4">${esc(row.field_name || '-')}</td>
                    <td class="cp-sticky cp-sticky-5">${esc(row.field_name_cn || '-')}</td>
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
                    <td class="cp-col-code">${semanticRecheckText}</td>
                    <td class="cp-col-code">${esc(codeField.matched_table || '-')}</td>
                    <td class="cp-col-code">${codeDetailLink}</td>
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
                            <th class="cp-sticky cp-sticky-1" rowspan="2">数据源名称</th>
                            <th class="cp-sticky cp-sticky-2" rowspan="2">表名</th>
                            <th class="cp-sticky cp-sticky-3" rowspan="2">表中文名</th>
                            <th class="cp-sticky cp-sticky-4" rowspan="2">字段</th>
                            <th class="cp-sticky cp-sticky-5" rowspan="2">字段中文</th>
                            <th rowspan="2">数据类型</th>
                            <th colspan="8" class="cp-head-sensitive">敏感数据探查</th>
                            <th colspan="9" class="cp-head-quality">数据质量探查</th>
                            <th colspan="8" class="cp-head-code">代码字段探查</th>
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
                            <th class="cp-head-quality">去重</th>
                            <th class="cp-head-quality">完整率</th>
                            <th class="cp-head-quality">唯一率</th>
                            <th class="cp-head-quality">物理主键</th>
                            <th class="cp-head-quality">最小长度</th>
                            <th class="cp-head-quality">最大长度</th>
                            <th class="cp-head-quality">最近检测时间</th>
                            <th class="cp-head-code">判定结果</th>
                            <th class="cp-head-code">子类</th>
                            <th class="cp-head-code">枚举值数</th>
                            <th class="cp-head-code">标准匹配</th>
                            <th class="cp-head-code">标准匹配语义复核</th>
                            <th class="cp-head-code">匹配代码类型</th>
                            <th class="cp-head-code">详情</th>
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
            '疑似代码字段：未触发代码/非代码覆盖规则，但满足疑似条件。',
            '非代码字段：基础规则判定为非代码，或 enum_count >= 100 且 (c-a)/b >= 20%。',
            '说明：a=字段与标准代码编号交集数，b=标准代码编号数，c=字段去重数。'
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
    'dashboard': '首页概览',
    'datasource': '数据源管理',
    'metadata': '元数据管理',
    'governance-rules': '敏感规则配置',
    'sensitive-data': '敏感数据探查',
    'quality-data': '数据质量探查',
    'code-field-probe': '代码字段探查',
    'table-level-probe': '表级数据探查',
    'code-field-std-manage': '标准代码管理',
    'tag-taxonomy-manage': '标签体系管理',
    'probe-tasks': '探查任务历史',
    'field-lineage': '字段全链路探查',
    'field-search': '字段搜索探查',
    'comprehensive-probe': '综合探查',
    'system-users': '用户管理',
    'system-roles': '角色管理',
    'system-permissions': '权限查看',
    'system-audit-logs': '审计日志',
    'system-user-action-logs': '用户操作日志',
    'auth-login': '用户登录',
    'ai-ask-chat': 'AI问数专栏 - 智能对话问数',
    'ai-cursor-agent': 'AI问数专栏 - Agent助手',
    'ai-ask-graphs': 'AI问数专栏 - 关系图谱',
    'ai-ask-history': 'AI问数专栏 - 分析历史',
    'ai-ask-agent-prompts': 'AI问数专栏 - Agent与Prompt',
    'doc-parse-upload': '文件智能解析 - 上传与解析',
    'doc-parse-tasks': '文件智能解析 - 上传与解析',
    'doc-parse-templates': '文件智能解析 - 模板管理',
    'doc-parse-results': '文件智能解析 - 结构化结果',
    'doc-parse-review': '文件智能解析 - AI复核纠正'
};

function getPageTitle(pageId) {
    const mapped = PAGE_TITLES[pageId];
    if (mapped) return mapped;
    const navText = document.querySelector(`.nav-item[data-page="${pageId}"] span`)?.textContent?.trim();
    return navText || pageId;
}

function getInitialPageFromUrl() {
    let page = '';
    try {
        const params = new URLSearchParams(window.location.search || '');
        page = (params.get('page') || '').trim();
        if (!page && window.location.hash) {
            const hash = String(window.location.hash || '').replace(/^#/, '').trim();
            if (hash.startsWith('page=')) {
                page = decodeURIComponent(hash.slice(5)).trim();
            } else if (hash) {
                const hashParams = new URLSearchParams(hash);
                page = (hashParams.get('page') || '').trim();
            }
        }
    } catch (e) {
        console.warn('parse initial page from url failed:', e);
    }
    if (!page) return '';
    if (Object.prototype.hasOwnProperty.call(PAGE_TITLES, page)) return page;
    return '';
}

document.addEventListener('DOMContentLoaded', function() {
    initSidebarToggle();
    initNavigation();
    const initialPage = getInitialPageFromUrl();
    const strictMode = isStrictAuthMode();
    if (strictMode && !window.AuthManager?.isLoggedIn?.()) {
        openTab('auth-login');
        setTimeout(() => openLoginModal(), 0);
    } else {
        openTab(initialPage || 'dashboard');
    }
    initGlobalSearch();
    initUiEnhancementObservers();
});

function applySidebarCollapsedState(collapsed) {
    const isCollapsed = Boolean(collapsed);
    document.body.classList.toggle('sidebar-collapsed', isCollapsed);
    const btn = document.getElementById('sidebarToggleBtn');
    if (!btn) return;
    const icon = btn.querySelector('i');
    if (icon) {
        icon.className = isCollapsed ? 'fas fa-angle-right' : 'fas fa-angle-left';
    }
    btn.title = isCollapsed ? '展开侧边栏' : '收起侧边栏';
    btn.setAttribute('aria-label', btn.title);
}

function initSidebarToggle() {
    const btn = document.getElementById('sidebarToggleBtn');
    if (!btn) return;
    const storageKey = 'sidebar_collapsed';
    const saved = localStorage.getItem(storageKey);
    const collapsed = saved === '1';
    applySidebarCollapsedState(collapsed);
    btn.addEventListener('click', function(e) {
        e.stopPropagation();
        const next = !document.body.classList.contains('sidebar-collapsed');
        applySidebarCollapsedState(next);
        localStorage.setItem(storageKey, next ? '1' : '0');
    });
}

function initNavigation() {
    console.log('Initializing navigation...');
    if (typeof ensureDocParseNav === 'function') ensureDocParseNav();
    ensureSystemManagementNav();
    ensureAuthQuickActions();
    refreshSystemMenuVisibility();

    const tableLevelNav = document.querySelector('.nav-item[data-page="table-level-probe"] span');
    if (tableLevelNav) {
        tableLevelNav.textContent = '表级数据探查';
    }

    const fieldFetchNav = document.querySelector('.nav-group-title .fa-code-branch')?.closest('.nav-group-title')?.querySelector('span');
    if (fieldFetchNav) {
        fieldFetchNav.textContent = '字段取数探查（功能待完善）';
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
    if (isStrictAuthMode() && !window.AuthManager?.isLoggedIn?.() && pageId !== 'auth-login') {
        pageId = 'auth-login';
        setTimeout(() => openLoginModal(), 0);
    }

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
            <span>${getPageTitle(pageId)}</span>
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
        'loadAuthLoginPage',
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
        'loadTagTaxonomyManagePage',
        'loadProbeTasksPage',
        'loadFieldLineagePage',
        'loadFieldSearchPage',
        'loadSystemUsersPage',
        'loadSystemRolesPage',
        'loadSystemPermissionsPage',
        'loadSystemAuditLogsPage',
        'loadSystemUserActionLogsPage',
        'loadAiAskChatPage',
        'loadCursorAgentPage',
        'loadAiAskGraphsPage',
        'loadAiAskHistoryPage',
        'loadAiAskAgentPromptsPage',
        'loadDocParseUploadPage',
        'loadDocParseTasksPage',
        'loadDocParseTemplatesPage',
        'loadDocParseResultsPage',
        'loadDocParseReviewPage'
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
        'auth-login': 'loadAuthLoginPage',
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
        'tag-taxonomy-manage': 'loadTagTaxonomyManagePage',
        'probe-tasks': 'loadProbeTasksPage',
        'field-lineage': 'loadFieldLineagePage',
        'field-search': 'loadFieldSearchPage',
        'system-users': 'loadSystemUsersPage',
        'system-roles': 'loadSystemRolesPage',
        'system-permissions': 'loadSystemPermissionsPage',
        'system-audit-logs': 'loadSystemAuditLogsPage',
        'system-user-action-logs': 'loadSystemUserActionLogsPage',
        'ai-ask-chat': 'loadAiAskChatPage',
        'ai-cursor-agent': 'loadCursorAgentPage',
        'ai-ask-graphs': 'loadAiAskGraphsPage',
        'ai-ask-history': 'loadAiAskHistoryPage',
        'ai-ask-agent-prompts': 'loadAiAskAgentPromptsPage',
        'doc-parse-upload': 'loadDocParseUploadPage',
        'doc-parse-tasks': 'loadDocParseUploadPage',
        'doc-parse-templates': 'loadDocParseTemplatesPage',
        'doc-parse-results': 'loadDocParseResultsPage',
        'doc-parse-review': 'loadDocParseReviewPage'
    };

    const loaderName = pageLoaderNames[page];
    const loader = loaderName ? globalThis[loaderName] : null;
    if (typeof loader === 'function') {
        try {
            const ret = loader(tabPane, page);
            if (ret && typeof ret.then === 'function') {
                ret.catch((err) => {
                    const msg = (err && err.message) ? err.message : String(err);
                    tabPane.innerHTML = `<div class="empty-state"><i class="fas fa-exclamation-triangle"></i><p>页面加载失败：${msg}</p></div>`;
                    pageContents[page] = tabPane.innerHTML;
                });
            }
        } catch (err) {
            const msg = (err && err.message) ? err.message : String(err);
            tabPane.innerHTML = `<div class="empty-state"><i class="fas fa-exclamation-triangle"></i><p>页面加载失败：${msg}</p></div>`;
            pageContents[page] = tabPane.innerHTML;
        }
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
                        <span>已脱敏 <strong>${stats.desensitized || 0}</strong> 项</span>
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
                                    <td>${ds.last_sync_time || '-'}</td>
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
                <option value="MYSQL">MySQL</option>
                <option value="ORACLE">Oracle</option>
                <option value="KINGBASE">Kingbase</option>
                <option value="DAMENG">达梦</option>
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
                                <span class="label">类型</span>
                                <span class="value">${getSourceTypeName(source.source_type)}</span>
                            </div>
                            ${['POSTGRESQL','MYSQL','ORACLE','KINGBASE','DAMENG'].includes(source.source_type) ? `
                                <div class="info-row">
                                    <span class="label">主机</span>
                                    <span class="value">${source.host}:${source.port}</span>
                                </div>
                                <div class="info-row">
                                    <span class="label">数据库：</span>
                                    <span class="value">${source.database}</span>
                                </div>
                            ` : `
                                <div class="info-row">
                                    <span class="label">文件路径</span>
                                    <span class="value" title="${source.file_path || '-'}">${source.file_path || '-'}</span>
                                </div>
                            `}
                            <div class="info-row">
                                <span class="label">同步时间</span>
                                <span class="value">${source.last_sync_time || '-'}</span>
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
                <label>数据源名称*</label>
                <input type="text" id="sourceName" required placeholder="请输入数据源名称">
            </div>
            <div class="form-group">
                <label>数据源类型*</label>
                <select id="sourceType" required onchange="toggleSourceFields()">
                    <option value="">请选择</option>
                    <option value="POSTGRESQL">PostgreSQL</option>
                    <option value="MYSQL">MySQL</option>
                    <option value="ORACLE">Oracle</option>
                    <option value="KINGBASE">Kingbase</option>
                    <option value="DAMENG">达梦</option>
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
                    <label>用户名*</label>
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
    document.getElementById('dbFields').style.display = DB_SOURCE_TYPES.includes(type) ? 'block' : 'none';
    document.getElementById('fileFields').style.display = (type === 'EXCEL' || type === 'CSV') ? 'block' : 'none';
    const portInput = document.getElementById('dbPort');
    if (portInput && DB_SOURCE_TYPES.includes(type)) {
        const defaults = { POSTGRESQL: 5432, MYSQL: 3306, ORACLE: 1521, KINGBASE: 54321, DAMENG: 5236 };
        portInput.value = defaults[type] || 5432;
    }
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
    if (!DB_SOURCE_TYPES.includes(type)) {
        showNotification('测试连接仅支持数据库型数据源', 'warning');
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
        source_type: type,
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
    
    if (DB_SOURCE_TYPES.includes(type)) {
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
        syncButton.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 同步中...';
    }
    
    fetch(`${API_BASE}/datasources/${sourceId}/sync`, {method: 'POST'})
        .then(res => res.json())
        .then(result => {
            if (syncButton) {
                syncButton.disabled = false;
                syncButton.innerHTML = '<i class="fas fa-sync"></i> 同步';
            }
            
            if (result.code === 200) {
                showNotification(`同步成功，共 ${result.data.table_count} 张表，${result.data.field_count} 个字段`, 'success');
                const warnings = Array.isArray(result.data?.warnings) ? result.data.warnings : [];
                if (warnings.length > 0) {
                    const rows = warnings.map((item, idx) => `
                        <tr>
                            <td>${idx + 1}</td>
                            <td>${item.schema_name || '-'}</td>
                            <td>${item.table_name || '-'}</td>
                            <td>${item.stage || '-'}</td>
                            <td>${item.message || '-'}</td>
                        </tr>
                    `).join('');
                    showModal('同步警告', `
                        <div class="data-table-responsive">
                            <table class="data-table">
                                <thead>
                                    <tr>
                                        <th>#</th>
                                        <th>Schema</th>
                                        <th>表名</th>
                                        <th>阶段</th>
                                        <th>原因</th>
                                    </tr>
                                </thead>
                                <tbody>${rows}</tbody>
                            </table>
                        </div>
                    `);
                }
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
                                    <th>字段</th>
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
    if (confirm('确定要删除此数据源吗？相关数据将一并删除。')) {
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
            <select id="metadataSchemaSelect" onchange="loadMetadataTables(1)">
                <option value="">全部Schema</option>
            </select>
            <select id="metadataTypeSelect" onchange="loadMetadataTables(1)">
                <option value="">全部类型</option>
                <option value="TABLE">表</option>
                <option value="VIEW">视图</option>
            </select>
            <input type="text" id="metadataKeyword" placeholder="搜索表名..." onkeyup="if(event.key==='Enter')loadMetadataTables()">
            <button class="btn btn-secondary" onclick="loadMetadataTables()">
                <i class="fas fa-search"></i> 查询
            </button>
            <button class="btn btn-primary" onclick="downloadMetadataExcel()">
                <i class="fas fa-file-excel"></i> 下载Excel
            </button>
        </div>
        <div id="metadataList" class="data-list" data-current-page="1" data-per-page="20"></div>
    `;
    pageContents[pageId] = container.innerHTML;
    loadSourceOptions('metadataSourceSelect');
    loadMetadataTables();
}

function downloadMetadataExcel() {
    const sourceId = document.getElementById('metadataSourceSelect')?.value || '';
    const schemaName = document.getElementById('metadataSchemaSelect')?.value || '';
    const tableType = (document.getElementById('metadataTypeSelect')?.value || '').trim().toUpperCase();
    const keyword = (document.getElementById('metadataKeyword')?.value || '').trim();
    const q = new URLSearchParams();
    if (sourceId) q.set('source_id', sourceId);
    if (schemaName) q.set('schema_name', schemaName);
    if (tableType) q.set('table_type', tableType);
    if (keyword) q.set('keyword', keyword);
    downloadFileWithAuth(`${API_BASE}/metadata/tables/export?${q.toString()}`, 'metadata_tables.xlsx');
}

// Override metadata list rendering to add unified pagination and responsive table behavior.
function loadMetadataTables(pageOverride) {
    const sourceId = document.getElementById('metadataSourceSelect')?.value || '';
    const schemaName = document.getElementById('metadataSchemaSelect')?.value || '';
    const tableType = (document.getElementById('metadataTypeSelect')?.value || '').trim().toUpperCase();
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

    const getSchemaName = (item) => {
        const schema = (item && (item.schema_name || item.database_name)) || '';
        return String(schema || 'public');
    };
    const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
    const normalizeType = (value) => String(value ?? '').trim().toUpperCase();
    const canonicalType = (value) => {
        const type = normalizeType(value);
        if (type === 'BASE TABLE' || type === 'TABLE') return 'TABLE';
        return type;
    };
    const toTypeLabel = (value) => {
        const type = canonicalType(value);
        if (!type || type === 'TABLE') return '表';
        if (type === 'VIEW') return '视图';
        if (type === 'MATERIALIZED VIEW') return '物化视图';
        if (type === 'FOREIGN TABLE') return '外部表';
        return `其他(${type})`;
    };

    const refreshMetadataSchemaOptions = (tables) => {
        const schemaSelect = document.getElementById('metadataSchemaSelect');
        if (!schemaSelect) return;
        const selected = schemaSelect.value || '';
        const list = Array.isArray(tables) ? tables : [];
        const schemas = Array.from(new Set(list.map(getSchemaName))).filter(Boolean).sort((a, b) => a.localeCompare(b));
        schemaSelect.innerHTML = '<option value="">全部Schema</option>' + schemas.map(s => `<option value="${esc(s)}">${esc(s)}</option>`).join('');
        if (selected && schemas.includes(selected)) {
            schemaSelect.value = selected;
        } else {
            schemaSelect.value = '';
        }
    };

    const refreshMetadataTypeOptions = (tables) => {
        const typeSelect = document.getElementById('metadataTypeSelect');
        if (!typeSelect) return;
        const selected = canonicalType(typeSelect.value);
        const list = Array.isArray(tables) ? tables : [];
        const types = Array.from(
            new Set(list.map(item => canonicalType((item && item.table_type) || 'TABLE')))
        ).filter(Boolean).sort((a, b) => a.localeCompare(b));

        typeSelect.innerHTML = '<option value="">全部类型</option>' + types.map(type => `
            <option value="${esc(type)}">${esc(toTypeLabel(type))}</option>
        `).join('');
        if (selected && types.includes(selected)) {
            typeSelect.value = selected;
        } else {
            typeSelect.value = '';
        }
    };

    const applyFilter = (tables) => {
        const list = Array.isArray(tables) ? tables : [];
        return list.filter(t => {
            if (schemaName && getSchemaName(t) !== schemaName) return false;
            if (tableType && canonicalType((t && t.table_type) || 'TABLE') !== tableType) return false;
            if (!keyword) return true;
            const tableName = (t.table_name || '').toLowerCase();
            const tableNameCn = (t.table_name_cn || '').toLowerCase();
            return tableName.includes(keyword) || tableNameCn.includes(keyword);
        });
    };

    const render = (tables, withSourceColumn) => {
        hideLoading();
        refreshMetadataSchemaOptions(tables);
        refreshMetadataTypeOptions(tables);
        const filtered = applyFilter(tables);
        window.metadataTableCache = filtered;
        window.metadataRawTableCache = Array.isArray(tables) ? tables : [];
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

    const asCountText = (value, fallback = '-') => {
        if (value === null || value === undefined || value === '') return fallback;
        const num = Number(value);
        if (!Number.isFinite(num)) return fallback;
        return formatScientificNumber(num);
    };

    const rowsHtml = pageItems.map(t => withSourceColumn ? `
        <tr>
            <td>${t.source_name || '-'}</td>
            <td>${t.table_name || '-'}</td>
            <td>${t.table_name_cn || '-'}</td>
            <td>${t.schema_name || '-'}</td>
            <td>${t.table_type || 'TABLE'}</td>
            <td>${asCountText(t.row_count, '0')}</td>
            <td>${asCountText(t.field_count ?? (Array.isArray(t.fields) ? t.fields.length : null))}</td>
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
            <td>${asCountText(t.row_count, '0')}</td>
            <td>${asCountText(t.field_count ?? (Array.isArray(t.fields) ? t.fields.length : null))}</td>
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
                <option value="table_level">表级数据探查</option>
            </select>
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
                                            ${task.status === 'RUNNING' || task.status === 'STOPPING' ? `
                                                <button class="btn btn-sm btn-warning" onclick="stopTask('${task.task_id}')">
                                                    <i class="fas fa-stop"></i> 停止
                                                </button>
                                            ` : ''}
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
                            <span class="label">结束时间</span>
                            <span class="value">${task.end_time || '-'}</span>
                        </div>
                        <div class="detail-row">
                            <span class="label">耗时</span>
                            <span class="value">${task.duration ? task.duration + 's' : '-'}</span>
                        </div>
                        ${task.error_message ? `
                            <div class="detail-row">
                                <span class="label">错误信息</span>
                                <span class="value text-danger">${task.error_message}</span>
                            </div>
                        ` : ''}
                    </div>
                    <h4 style="margin-top: 16px;">任务日志</h4>
                    <div style="background:#0f172a;color:#e2e8f0;border-radius:8px;padding:12px;max-height:260px;overflow:auto;font-family:Consolas,Monaco,monospace;font-size:12px;line-height:1.5;">
                        ${(() => {
                            const logTail = Array.isArray(task?.task_log?.tail) ? task.task_log.tail : [];
                            const esc = (v) => String(v ?? '')
                                .replace(/&/g, '&amp;')
                                .replace(/</g, '&lt;')
                                .replace(/>/g, '&gt;')
                                .replace(/"/g, '&quot;')
                                .replace(/'/g, '&#39;');
                            if (!logTail.length) return '<div style="color:#94a3b8;">暂无日志（任务刚创建时可能会有短暂延迟）</div>';
                            return logTail.map(line => `<div>${esc(line)}</div>`).join('');
                        })()}
                    </div>
                    ${task.results && task.results.length > 0 ? `
                        <h4 style="margin-top: 16px;">探查结果</h4>
                        <div class="data-table-responsive" style="max-height: 500px; overflow-y: auto;">
                            <table class="data-table">
                                <thead>
                                    <tr>
                                        <th>字段</th>
                                        <th>中文名</th>
                                        <th>数据类型</th>
                                        ${task.task_type === 'sensitive' ? '<th>总得分</th><th>D1</th><th>D2</th><th>D3</th><th>D4</th>' : '<th>行数</th><th>空行</th><th>去重</th><th>完整率</th><th>唯一率</th><th>最小字符长度</th><th>最大字符长度</th>'}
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
    if (!confirm('确认重新探查该任务吗？将基于当前配置重新执行。')) return;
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
            <select id="qualityTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表">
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

- D1(中文名称匹配): exact=100分, contains_exact=90分, fuzzy=60分
- D2(英文名称匹配): exact=100分, contains_exact=90分, fuzzy=60分
- D3(数据值匹配): match_rate≥95%=100分, ≥80%=80分, ≥60%=50分, ≥30%=30分
- D4(类型长度): 类型+长度匹配=100分, 类型匹配=60分

匹配符合度 [90,100]=极高, [80,90)=高, [60,80)=中, [20,60)=低, [0,20)=极低`;

    container.innerHTML = `
        <div class="page-header">
            <h2>敏感数据探查</h2>
        </div>
        <div class="filter-bar">
            <select id="sensitiveSourceSelect" onchange="loadSensitiveTables()">
                <option value="">选择数据源</option>
            </select>
            <select id="sensitiveSchemaSelect" onchange="filterSensitiveTablesBySchema()">
                <option value="">全部Schema</option>
            </select>
            <select id="sensitiveTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表">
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
    const schemaSelect = document.getElementById('sensitiveSchemaSelect');
    const tableSelect = document.getElementById('sensitiveTableSelect');
    const keepSelected = getSelectedNonEmptyValuesFromSelect('sensitiveTableSelect');
    if (tableSelect) {
        setupCompactMultiSelect(tableSelect, 8);
        tableSelect.innerHTML = '<option value="">全部数据</option>';
        if (tableSelect.options[0]) tableSelect.options[0].selected = true;
    }
    if (schemaSelect) {
        schemaSelect.innerHTML = '<option value="">全部Schema</option>';
    }
    
    if (sourceId) {
        fetch(`${API_BASE}/datasources/${sourceId}/tables`)
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    const rows = Array.isArray(result.data?.items) ? result.data.items : (Array.isArray(result.data) ? result.data : []);
                    window.__sensitiveTables = rows;
                    const schemaSet = new Set();
                    rows.forEach((table) => schemaSet.add(table.schema_name || 'public'));
                    const schemas = Array.from(schemaSet).sort((a, b) => a.localeCompare(b));
                    window.__sensitiveFilterSchemasBySource = window.__sensitiveFilterSchemasBySource || {};
                    window.__sensitiveFilterSchemasBySource[sourceId] = schemas;
                    if (schemaSelect) {
                        const current = schemaSelect.value || '';
                        schemaSelect.innerHTML = '<option value="">全部Schema</option>' + schemas.map((s) => `<option value="${s}">${s}</option>`).join('');
                        if (current && schemas.includes(current)) schemaSelect.value = current;
                    }
                    window.filterSensitiveTablesBySchema(keepSelected);
                }
                normalizeCompactMultiSelectSelection(tableSelect);
                updateCompactMultiSelectTitle(tableSelect);
            });
    }
}

async function ensureSensitiveFilterSchemas(sourceId) {
    const sid = String(sourceId || '').trim();
    if (!sid) return [];
    window.__sensitiveFilterSchemasBySource = window.__sensitiveFilterSchemasBySource || {};
    if (Array.isArray(window.__sensitiveFilterSchemasBySource[sid])) {
        return window.__sensitiveFilterSchemasBySource[sid];
    }
    try {
        const result = await fetch(`${API_BASE}/datasources/${sid}/tables`).then(res => res.json());
        if (result.code !== 200) {
            window.__sensitiveFilterSchemasBySource[sid] = [];
            return [];
        }
        const rows = Array.isArray(result.data?.items) ? result.data.items : (Array.isArray(result.data) ? result.data : []);
        const schemas = Array.from(new Set(rows.map((table) => table.schema_name || 'public'))).sort((a, b) => a.localeCompare(b));
        window.__sensitiveFilterSchemasBySource[sid] = schemas;
        return schemas;
    } catch (_) {
        window.__sensitiveFilterSchemasBySource[sid] = [];
        return [];
    }
}

function filterSensitiveTablesBySchema(preferredSelectedIds) {
    const tableSelect = document.getElementById('sensitiveTableSelect');
    if (!tableSelect) return;
    const schema = document.getElementById('sensitiveSchemaSelect')?.value || '';
    const keep = new Set(
        Array.isArray(preferredSelectedIds)
            ? preferredSelectedIds.map((x) => String(x))
            : getSelectedNonEmptyValuesFromSelect('sensitiveTableSelect')
    );
    const rows = Array.isArray(window.__sensitiveTables) ? window.__sensitiveTables : [];
    const filteredRows = schema ? rows.filter((x) => (x.schema_name || 'public') === schema) : rows;

    tableSelect.innerHTML = '<option value="">全部数据</option>';
    filteredRows.forEach((table) => {
        const option = document.createElement('option');
        option.value = table.table_id;
        const schemaName = table.schema_name || 'public';
        const tableName = table.table_name || '';
        const tableNameCn = table.table_name_cn || '';
        option.textContent = tableNameCn && tableNameCn !== '-' ? `${schemaName}.${tableName} (${tableNameCn})` : `${schemaName}.${tableName}`;
        if (keep.has(String(table.table_id))) option.selected = true;
        tableSelect.appendChild(option);
    });
    normalizeCompactMultiSelectSelection(tableSelect);
    updateCompactMultiSelectTitle(tableSelect);
    setupCompactMultiSelect(tableSelect, 8);
}

async function createSensitiveProbeTask() {
    const sourceId = document.getElementById('sensitiveSourceSelect').value;
    const tableIds = getSelectedNonEmptyValuesFromSelect('sensitiveTableSelect');
    
    if (!sourceId) {
        showNotification('请选择数据源', 'warning');
        return;
    }

    const targets = tableIds.length > 0 ? tableIds : [null];
    showLoading();
    let successCount = 0;
    let failedCount = 0;
    try {
        const results = await Promise.all(targets.map(async (tableId) => {
            try {
                const response = await fetch(`${API_BASE}/probe/tasks`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        task_type: 'sensitive',
                        source_id: sourceId,
                        table_id: tableId
                    })
                });
                return await response.json();
            } catch (error) {
                return { code: 500, message: error.message || '网络异常' };
            }
        }));

        results.forEach(item => {
            if (item.code === 200) successCount += 1;
            else failedCount += 1;
        });

        if (successCount > 0 && failedCount === 0) {
            showNotification(`已创建 ${successCount} 个敏感数据探查任务`, 'success');
        } else if (successCount > 0) {
            showNotification(`已创建 ${successCount} 个任务，${failedCount} 个失败`, 'warning');
        } else {
            const message = results[0]?.message || '未知错误';
            showNotification(`创建失败: ${message}`, 'error');
        }
    } finally {
        hideLoading();
    }

}

function loadSensitiveStats() {
    const sourceId = document.getElementById('sensitiveFilterSourceSearch')?.value
        || document.getElementById('sensitiveSourceSelect')?.value
        || '';
    const schemaName = document.getElementById('sensitiveFilterSchemaSearch')?.value || '';
    const params = new URLSearchParams();
    if (sourceId) params.append('source_id', sourceId);
    if (schemaName) params.append('schema_name', schemaName);
    const url = `${API_BASE}/sensitive/stats${params.toString() ? `?${params.toString()}` : ''}`;

    fetch(url)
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
    
    const sourceId = document.getElementById('sensitiveFilterSourceSearch')?.value
        || localStorage.getItem('sensitiveFilterSourceSearch')
        || document.getElementById('sensitiveSourceSelect')?.value
        || '';
    const schemaName = document.getElementById('sensitiveFilterSchemaSearch')?.value
        || localStorage.getItem('sensitiveFilterSchemaSearch')
        || '';

    const params = new URLSearchParams();
    params.append('page', '1');
    params.append('per_page', '10000');
    if (sourceId) params.append('source_id', sourceId);
    if (schemaName) params.append('schema_name', schemaName);

    showLoading();

    fetch(`${API_BASE}/sensitive/detections?${params.toString()}`)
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
    const sourceSearch = (document.getElementById('sensitiveFilterSourceSearch')?.value ?? localStorage.getItem('sensitiveFilterSourceSearch') ?? '').trim();
    const schemaSearch = (document.getElementById('sensitiveFilterSchemaSearch')?.value ?? localStorage.getItem('sensitiveFilterSchemaSearch') ?? '').trim();
    const typeSearch = (document.getElementById('sensitiveTypeSearch')?.value ?? localStorage.getItem('sensitiveTypeSearch') ?? '').trim();
    const levelSearch = (document.getElementById('sensitiveLevelSearch')?.value ?? localStorage.getItem('sensitiveLevelSearch') ?? '').trim();
    const matchDegreeSearch = (document.getElementById('sensitiveMatchDegreeSearch')?.value ?? localStorage.getItem('sensitiveMatchDegreeSearch') ?? '').trim();

    localStorage.setItem('sensitiveFieldNameSearch', fieldNameSearch);
    localStorage.setItem('sensitiveTableNameSearch', tableNameSearch);
    localStorage.setItem('sensitiveFilterSourceSearch', sourceSearch);
    localStorage.setItem('sensitiveFilterSchemaSearch', schemaSearch);
    localStorage.setItem('sensitiveTypeSearch', typeSearch);
    localStorage.setItem('sensitiveLevelSearch', levelSearch);
    localStorage.setItem('sensitiveMatchDegreeSearch', matchDegreeSearch);

    let filteredItems = Array.isArray(items) ? [...items] : [];
    if (sourceSearch) {
        filteredItems = filteredItems.filter(item => String(item.source_id || '') === sourceSearch);
    }
    if (schemaSearch) {
        filteredItems = filteredItems.filter(item => String(item.schema_name || 'public') === schemaSearch);
    }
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

    const sourceTopSelect = document.getElementById('sensitiveSourceSelect');
    let sourceOptionsHtml = '<option value="">数据源</option>';
    if (sourceTopSelect && Array.from(sourceTopSelect.options || []).some(opt => opt && opt.value)) {
        sourceOptionsHtml += Array.from(sourceTopSelect.options || [])
            .filter(opt => opt && opt.value)
            .map(opt => `<option value="${opt.value}" ${String(opt.value) === sourceSearch ? 'selected' : ''}>${opt.textContent || opt.value}</option>`)
            .join('');
    } else if (Array.isArray(window.__sourceListCache) && window.__sourceListCache.length > 0) {
        sourceOptionsHtml += window.__sourceListCache
            .map((source) => {
                const sid = String(source?.source_id || '');
                if (!sid) return '';
                const sname = source?.source_name || sid;
                return `<option value="${sid}" ${sid === sourceSearch ? 'selected' : ''}>${sname}</option>`;
            })
            .join('');
    }
    const schemaCache = (window.__sensitiveFilterSchemasBySource || {})[sourceSearch] || [];
    const schemaBase = (Array.isArray(items) ? items : []).filter(item => !sourceSearch || String(item.source_id || '') === sourceSearch);
    const schemaFromItems = Array.from(new Set(schemaBase.map(item => String(item.schema_name || 'public')).filter(Boolean))).sort((a, b) => a.localeCompare(b));
    const schemaList = schemaCache.length > 0 ? schemaCache : schemaFromItems;
    const schemaOptionsHtml = '<option value="">Schema</option>' + schemaList
        .map(schema => `<option value="${schema}" ${schema === schemaSearch ? 'selected' : ''}>${schema}</option>`)
        .join('');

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
                <select id="sensitiveFilterSourceSearch" class="search-select" style="width: 140px;" onchange="onSensitiveFilterSourceChange()">
                    ${sourceOptionsHtml}
                </select>
                <select id="sensitiveFilterSchemaSearch" class="search-select" style="width: 140px;" onchange="onSensitiveFilterSchemaChange()">
                    ${schemaOptionsHtml}
                </select>
                <input type="text" id="sensitiveFieldNameSearch" class="search-input" placeholder="字段" value="${fieldNameSearch}" style="width: 120px;">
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
                    <option value="">匹配符合</option>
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
            <h2>敏感规则配置</h2>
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

function loadTagTaxonomyManagePage(container, pageId) {
    if (!pageId) pageId = 'tag-taxonomy-manage';
    container.innerHTML = `
        <div class="page-header">
            <h2>标签体系管理</h2>
            <div class="filter-group">
                <button class="btn btn-primary" id="tagTaxonomyTabBusiness" onclick="switchTagTaxonomyTab('business')">业务标签</button>
                <button class="btn btn-secondary" id="tagTaxonomyTabLifecycle" onclick="switchTagTaxonomyTab('lifecycle')">生命周期标签</button>
            </div>
        </div>
        <div class="card">
            <div class="card-body">
                <div class="filter-bar">
                    <input id="tagTaxonomyKeyword" type="text" placeholder="标签名/编码模糊搜索，回车查询" onkeyup="if(event.key==='Enter') loadTagTaxonomyList()">
                    <select id="tagTaxonomyStatusFilter" onchange="loadTagTaxonomyList()">
                        <option value="">状态：全部</option>
                        <option value="enabled">启用</option>
                        <option value="disabled">停用</option>
                    </select>
                    <button class="btn btn-primary" onclick="showTagTaxonomyModal()">新增一级标签</button>
                    <button class="btn btn-secondary" id="tagTaxonomyAddLv2Btn" onclick="showTagTaxonomyModal(null, 2)">新增二级标签</button>
                    <button class="btn btn-secondary" id="tagTaxonomyAddLv3Btn" onclick="showTagTaxonomyModal(null, 3)">新增三级标签</button>
                    <button class="btn btn-secondary" onclick="downloadTagTaxonomyTemplate()">下载模板</button>
                    <input id="tagTaxonomyImportFile" type="file" accept=".xlsx,.xls" style="display:none;" onchange="importTagTaxonomyExcel()">
                    <button class="btn btn-secondary" onclick="document.getElementById('tagTaxonomyImportFile')?.click()">批量导入Excel</button>
                    <button class="btn btn-secondary" onclick="loadTagTaxonomyList()">刷新</button>
                </div>
                <div id="tagTaxonomySummary" class="data-list" style="margin-top:10px;"></div>
                <div id="tagTaxonomyList" class="data-list"></div>
            </div>
        </div>
    `;
    pageContents[pageId] = container.innerHTML;
    window.__tagTaxonomyCurrentType = 'business';
    switchTagTaxonomyTab('business');
}

function switchTagTaxonomyTab(tagType) {
    const t = (tagType === 'lifecycle') ? 'lifecycle' : 'business';
    window.__tagTaxonomyCurrentType = t;
    const btnBiz = document.getElementById('tagTaxonomyTabBusiness');
    const btnLife = document.getElementById('tagTaxonomyTabLifecycle');
    const lv2Btn = document.getElementById('tagTaxonomyAddLv2Btn');
    const lv3Btn = document.getElementById('tagTaxonomyAddLv3Btn');
    if (btnBiz) btnBiz.className = t === 'business' ? 'btn btn-primary' : 'btn btn-secondary';
    if (btnLife) btnLife.className = t === 'lifecycle' ? 'btn btn-primary' : 'btn btn-secondary';
    if (lv2Btn) lv2Btn.style.display = t === 'lifecycle' ? '' : 'none';
    if (lv3Btn) lv3Btn.style.display = t === 'lifecycle' ? '' : 'none';
    loadTagTaxonomyList();
}

function applyTagTaxonomyStatusFilter(nodes, statusFilter) {
    if (!Array.isArray(nodes)) return [];
    if (!statusFilter) return nodes;
    const loop = (node) => {
        const children = Array.isArray(node.children) ? node.children.map(loop).filter(Boolean) : [];
        const statusHit = (node.status || '') === statusFilter;
        if (statusHit || children.length > 0) {
            return { ...node, children };
        }
        return null;
    };
    return nodes.map(loop).filter(Boolean);
}

function buildLifecycleLevel2Cards(parent) {
    const level2Rows = Array.isArray(parent.children) ? parent.children : [];
    if (!level2Rows.length) {
        return '<div class="empty-state" style="padding:10px 0;"><p>暂无二级标签</p></div>';
    }
    return level2Rows.map(level2 => {
        const level3Rows = Array.isArray(level2.children) ? level2.children : [];
        const level3Html = level3Rows.map(level3 => `
            <tr>
                <td>${level3.id}</td>
                <td>${level3.tag_code || '-'}</td>
                <td>${level3.tag_name || '-'}</td>
                <td>${level3.full_name || '-'}</td>
                <td>${(level3.include_keywords || []).join(', ') || '-'}</td>
                <td>${level3.status === 'disabled' ? '禁用' : '启用'}</td>
                <td>
                    <button class="btn btn-sm btn-primary" onclick="showTagTaxonomyModal(${level3.id})">编辑</button>
                    <button class="btn btn-sm btn-secondary" onclick="toggleTagTaxonomyStatus(${level3.id}, '${level3.status === 'disabled' ? 'enabled' : 'disabled'}')">${level3.status === 'disabled' ? '启用' : '停用'}</button>
                    <button class="btn btn-sm btn-danger" onclick="deleteTagTaxonomyItem(${level3.id})">删除</button>
                </td>
            </tr>
        `).join('');

        return `
            <div class="data-card" style="margin-top:10px;">
                <div class="card-header">
                    <div class="card-title">二级：${level2.tag_name || '-'}</div>
                    <span class="status-badge ${level2.status === 'disabled' ? '' : 'active'}">${level2.status === 'disabled' ? '禁用' : '启用'}</span>
                </div>
                <div class="card-body">
                    <div class="info-row"><span class="label">编码</span><span class="value">${level2.tag_code || '-'}</span></div>
                    <div class="info-row"><span class="label">关键词</span><span class="value">${(level2.include_keywords || []).join(', ') || '-'}</span></div>
                </div>
                <div class="card-actions">
                    <button class="btn btn-sm btn-primary" onclick="showTagTaxonomyModal(${level2.id})">编辑二级</button>
                    <button class="btn btn-sm btn-info" onclick="showTagTaxonomyModal(null, 3, ${level2.id})">新增三级</button>
                    <button class="btn btn-sm btn-secondary" onclick="toggleTagTaxonomyStatus(${level2.id}, '${level2.status === 'disabled' ? 'enabled' : 'disabled'}')">${level2.status === 'disabled' ? '启用' : '停用'}</button>
                    <button class="btn btn-sm btn-danger" onclick="deleteTagTaxonomyItem(${level2.id})">删除二级</button>
                </div>
                <div class="data-table-responsive" style="margin-top:8px;">
                    <table class="data-table">
                        <thead>
                            <tr><th>ID</th><th>编码</th><th>三级标签</th><th>完整标签</th><th>关键词</th><th>状态</th><th>操作</th></tr>
                        </thead>
                        <tbody>${level3Html || '<tr><td colspan="7">暂无三级标签</td></tr>'}</tbody>
                    </table>
                </div>
            </div>
        `;
    }).join('');
}

function loadTagTaxonomyList() {
    const tagType = window.__tagTaxonomyCurrentType || 'business';
    const keyword = document.getElementById('tagTaxonomyKeyword')?.value?.trim() || '';
    const statusFilter = document.getElementById('tagTaxonomyStatusFilter')?.value || '';
    const container = document.getElementById('tagTaxonomyList');
    if (!container) return;
    container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    const params = new URLSearchParams();
    params.set('tag_type', tagType);
    params.set('include_disabled', 'true');
    if (keyword) params.set('keyword', keyword);
    fetch(`${API_BASE}/tag-taxonomy/tree?${params.toString()}`)
        .then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                container.innerHTML = `<div class="error-state"><p>${result.message || '加载失败'}</p></div>`;
                return;
            }
            let rows = Array.isArray(result.data) ? result.data : [];
            rows = applyTagTaxonomyStatusFilter(rows, statusFilter);
            if (!rows.length) {
                container.innerHTML = '<div class="empty-state"><p>暂无标签</p></div>';
                return;
            }

            const html = rows.map(parent => {
                const parentStatus = parent.status === 'disabled' ? '禁用' : '启用';
                const parentChildren = Array.isArray(parent.children) ? parent.children : [];
                const businessChildTable = tagType === 'business' ? `
                    <div class="data-table-responsive" style="margin-top:8px;">
                        <table class="data-table">
                            <thead>
                                <tr><th>ID</th><th>编码</th><th>二级标签</th><th>完整标签</th><th>关键词</th><th>状态</th><th>操作</th></tr>
                            </thead>
                            <tbody>
                                ${parentChildren.map(child => `
                                    <tr>
                                        <td>${child.id}</td>
                                        <td>${child.tag_code || '-'}</td>
                                        <td>${child.tag_name || '-'}</td>
                                        <td>${child.full_name || '-'}</td>
                                        <td>${(child.include_keywords || []).join(', ') || '-'}</td>
                                        <td>${child.status === 'disabled' ? '禁用' : '启用'}</td>
                                        <td>
                                            <button class="btn btn-sm btn-primary" onclick="showTagTaxonomyModal(${child.id})">编辑</button>
                                            <button class="btn btn-sm btn-secondary" onclick="toggleTagTaxonomyStatus(${child.id}, '${child.status === 'disabled' ? 'enabled' : 'disabled'}')">${child.status === 'disabled' ? '启用' : '停用'}</button>
                                            <button class="btn btn-sm btn-danger" onclick="deleteTagTaxonomyItem(${child.id})">删除</button>
                                        </td>
                                    </tr>
                                `).join('') || '<tr><td colspan="7">暂无二级标签</td></tr>'}
                            </tbody>
                        </table>
                    </div>
                ` : '';
                const lifecycleSection = tagType === 'lifecycle' ? buildLifecycleLevel2Cards(parent) : '';
                return `
                    <div class="data-card">
                        <div class="card-header">
                            <div class="card-title">${parent.tag_name || '-'}</div>
                            <span class="status-badge ${parent.status === 'disabled' ? '' : 'active'}">${parentStatus}</span>
                        </div>
                        <div class="card-body">
                            <div class="info-row"><span class="label">标签编码</span><span class="value">${parent.tag_code || '-'}</span></div>
                            <div class="info-row"><span class="label">关键词</span><span class="value">${(parent.include_keywords || []).join(', ') || '-'}</span></div>
                            <div class="info-row"><span class="label">同义词</span><span class="value">${(parent.synonyms || []).join(', ') || '-'}</span></div>
                        </div>
                        <div class="card-actions">
                            <button class="btn btn-sm btn-primary" onclick="showTagTaxonomyModal(${parent.id})">编辑</button>
                            ${tagType === 'lifecycle' ? `<button class="btn btn-sm btn-info" onclick="showTagTaxonomyModal(null, 2, ${parent.id})">新增二级</button>` : ''}
                            <button class="btn btn-sm btn-secondary" onclick="toggleTagTaxonomyStatus(${parent.id}, '${parent.status === 'disabled' ? 'enabled' : 'disabled'}')">${parent.status === 'disabled' ? '启用' : '停用'}</button>
                            <button class="btn btn-sm btn-danger" onclick="deleteTagTaxonomyItem(${parent.id})">删除</button>
                        </div>
                        ${businessChildTable}
                        ${lifecycleSection}
                    </div>
                `;
            }).join('');
            container.innerHTML = html;
            loadTagTaxonomySummary();
        })
        .catch(err => {
            container.innerHTML = `<div class="error-state"><p>加载失败: ${err.message}</p></div>`;
            loadTagTaxonomySummary();
        });
}

function stopTask(taskId) {
    if (!confirm('确认停止该任务吗？已执行部分不会回滚。')) return;
    showLoading();
    fetch(`${API_BASE}/probe/tasks/${taskId}/stop`, {method: 'POST'})
        .then(res => res.json())
        .then(result => {
            hideLoading();
            if (result.code === 200) {
                showNotification('停止指令已发送', 'success');
                loadProbeTasks();
            } else {
                showNotification('停止失败: ' + (result.message || '未知错误'), 'error');
            }
        })
        .catch(err => {
            hideLoading();
            showNotification('停止失败: ' + err.message, 'error');
        });
}

function loadTagTaxonomySummary() {
    const tagType = window.__tagTaxonomyCurrentType || 'business';
    const container = document.getElementById('tagTaxonomySummary');
    if (!container) return;
    fetch(`${API_BASE}/tag-taxonomy/summary?tag_type=${encodeURIComponent(tagType)}`)
        .then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                container.innerHTML = '';
                return;
            }
            const d = result.data || {};
            const groups = Array.isArray(d.groups) ? d.groups : [];
            const chips = groups.map(g => {
                const name = g.level1_name || '-';
                const lv2Total = Number(g.level2_total || 0);
                const lv2Enabled = Number(g.level2_enabled || 0);
                const lv3Total = Number(g.level3_total || 0);
                const lv3Enabled = Number(g.level3_enabled || 0);
                return `<span class="tl-lifecycle-tag">${name}: 二级 ${lv2Enabled}/${lv2Total}，三级 ${lv3Enabled}/${lv3Total}</span>`;
            }).join(' ');
            container.innerHTML = `
                <div class="data-card">
                    <div class="card-body">
                        <div class="info-row"><span class="label">一级标签</span><span class="value">${d.enabled_level1 || 0}/${d.total_level1 || 0}</span></div>
                        <div class="info-row"><span class="label">二级标签</span><span class="value">${d.enabled_level2 || 0}/${d.total_level2 || 0}</span></div>
                        <div class="info-row"><span class="label">三级标签</span><span class="value">${d.enabled_level3 || 0}/${d.total_level3 || 0}</span></div>
                        <div class="info-row"><span class="label">按一级分组统计</span><span class="value">${chips || '-'}</span></div>
                    </div>
                </div>
            `;
        })
        .catch(() => { container.innerHTML = ''; });
}

function downloadTagTaxonomyTemplate() {
    const tagType = window.__tagTaxonomyCurrentType || 'business';
    downloadFileWithAuth(`${API_BASE}/tag-taxonomy/template?tag_type=${encodeURIComponent(tagType)}`, `tag_taxonomy_template_${tagType}.xlsx`);
}

function importTagTaxonomyExcel() {
    const input = document.getElementById('tagTaxonomyImportFile');
    const file = input?.files?.[0];
    if (!file) return;
    const form = new FormData();
    form.append('file', file);
    fetch(`${API_BASE}/tag-taxonomy/import`, {
        method: 'POST',
        body: form
    })
        .then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                showNotification(result.message || '导入失败', 'error');
                return;
            }
            const d = result.data || {};
            const warnings = Array.isArray(d.warnings) ? d.warnings : [];
            showNotification(`导入完成：新增${d.created || 0}，更新${d.updated || 0}${warnings.length ? `，警告${warnings.length}` : ''}`, warnings.length ? 'warning' : 'success');
            if (warnings.length) {
                const html = `
                    <div class="data-table-responsive" style="max-height:420px;">
                        <table class="data-table">
                            <thead><tr><th>警告信息</th></tr></thead>
                            <tbody>${warnings.map(w => `<tr><td>${String(w)}</td></tr>`).join('')}</tbody>
                        </table>
                    </div>
                `;
                if (typeof showModal === 'function') showModal('导入警告', html);
            }
            loadTagTaxonomyList();
        })
        .catch(err => showNotification(`导入失败: ${err.message}`, 'error'))
        .finally(() => {
            if (input) input.value = '';
        });
}

function showTagTaxonomyModal(itemId, forceLevel, fixedParentId) {
    const tagType = window.__tagTaxonomyCurrentType || 'business';
    const isEdit = !!itemId;
    const openModalForm = (item, parentOptions) => {
        const editing = item || {};
        const level = Number(forceLevel || editing.level || 1);
        const parentId = fixedParentId || editing.parent_id || '';
        const parentSelect = (Number(level) > 1) ? `
            <div class="form-group">
                <label>所属父级标签 *</label>
                <select id="txParentId" ${fixedParentId ? 'disabled' : ''}>
                    <option value="">请选择</option>
                    ${parentOptions.map(p => `<option value="${p.id}" ${(Number(parentId) === Number(p.id)) ? 'selected' : ''}>[${p.level}级] ${p.tag_name}</option>`).join('')}
                </select>
            </div>
        ` : '';
        showModal(isEdit ? '编辑标签' : '新增标签', `
            <div class="form-group">
                <label>标签类型</label>
                <input type="text" value="${tagType === 'lifecycle' ? '生命周期标签' : '业务标签'}" disabled>
            </div>
            <div class="form-group">
                <label>层级</label>
                <select id="txLevel" ${isEdit ? 'disabled' : ''} onchange="showTagTaxonomyModal(${itemId ? itemId : 'null'}, this.value, ${fixedParentId || 'null'})">
                    <option value="1" ${Number(level) === 1 ? 'selected' : ''}>一级</option>
                    <option value="2" ${Number(level) === 2 ? 'selected' : ''}>二级</option>
                    ${tagType === 'lifecycle' ? `<option value="3" ${Number(level) === 3 ? 'selected' : ''}>三级</option>` : ''}
                </select>
            </div>
            ${parentSelect}
            <div class="form-group">
                <label>标签编码 *</label>
                <input id="txTagCode" type="text" value="${editing.tag_code || ''}" placeholder="如：project_code_assign">
            </div>
            <div class="form-group">
                <label>标签名称 *</label>
                <input id="txTagName" type="text" value="${editing.tag_name || ''}" placeholder="如：项目统一赋码">
            </div>
            <div class="form-group">
                <label>关键词（逗号分隔）</label>
                <input id="txIncludeKeywords" type="text" value="${(editing.include_keywords || []).join(', ')}" placeholder="如：赋码,统一赋码">
            </div>
            <div class="form-group">
                <label>同义词（逗号分隔）</label>
                <input id="txSynonyms" type="text" value="${(editing.synonyms || []).join(', ')}">
            </div>
            <div class="form-group">
                <label>排除词（逗号分隔）</label>
                <input id="txExcludeKeywords" type="text" value="${(editing.exclude_keywords || []).join(', ')}">
            </div>
            <div class="form-group">
                <label>状态</label>
                <select id="txStatus">
                    <option value="enabled" ${(editing.status || 'enabled') === 'enabled' ? 'selected' : ''}>启用</option>
                    <option value="disabled" ${editing.status === 'disabled' ? 'selected' : ''}>停用</option>
                </select>
            </div>
            <div class="form-actions">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="saveTagTaxonomyItem(${itemId || 'null'}, ${fixedParentId || 'null'})">保存</button>
            </div>
        `);
    };

    const loadParents = (level) => {
        const parentLevel = Number(level) - 1;
        return fetch(`${API_BASE}/tag-taxonomy/items?tag_type=${encodeURIComponent(tagType)}&level=${parentLevel}&include_disabled=true`)
            .then(res => res.json())
            .then(result => Array.isArray(result.data) ? result.data : []);
    };

    if (isEdit) {
        Promise.all([
            fetch(`${API_BASE}/tag-taxonomy/items?tag_type=${encodeURIComponent(tagType)}&include_disabled=true`).then(res => res.json()),
            fetch(`${API_BASE}/tag-taxonomy/items?tag_type=${encodeURIComponent(tagType)}&include_disabled=true`).then(res => res.json())
        ]).then(([itemResult, parents]) => {
            const rows = Array.isArray(itemResult.data) ? itemResult.data : [];
            const current = rows.find(x => Number(x.id) === Number(itemId));
            if (!current) {
                showNotification('标签不存在或已删除', 'warning');
                return;
            }
            const parentCandidates = (Array.isArray(parents.data) ? parents.data : []).filter(x => Number(x.level || 1) === (Number(current.level || 1) - 1));
            openModalForm(current, parentCandidates);
        }).catch(err => showNotification(`加载标签失败: ${err.message}`, 'error'));
        return;
    }
    const targetLevel = Number(forceLevel || 1);
    if (targetLevel <= 1) {
        openModalForm(null, []);
        return;
    }
    loadParents(targetLevel).then(parents => openModalForm(null, parents)).catch(err => showNotification(`加载标签失败: ${err.message}`, 'error'));
}

function saveTagTaxonomyItem(itemId, fixedParentId) {
    const tagType = window.__tagTaxonomyCurrentType || 'business';
    const level = parseInt(document.getElementById('txLevel')?.value || '1', 10);
    const tagCode = document.getElementById('txTagCode')?.value?.trim() || '';
    const tagName = document.getElementById('txTagName')?.value?.trim() || '';
    const includeKeywords = (document.getElementById('txIncludeKeywords')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
    const synonyms = (document.getElementById('txSynonyms')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
    const excludeKeywords = (document.getElementById('txExcludeKeywords')?.value || '').split(',').map(s => s.trim()).filter(Boolean);
    const status = document.getElementById('txStatus')?.value || 'enabled';
    const parentId = fixedParentId || (parseInt(document.getElementById('txParentId')?.value || '0', 10) || null);
    if (!tagCode || !tagName) {
        showNotification('请填写标签编码和标签名称', 'warning');
        return;
    }
    if (level > 1 && !parentId) {
        showNotification('请选择所属父级标签', 'warning');
        return;
    }
    if (tagType !== 'lifecycle' && level === 3) {
        showNotification('业务标签暂不支持三级结构', 'warning');
        return;
    }
    const payload = {
        tag_type: tagType,
        level,
        parent_id: level > 1 ? parentId : null,
        tag_code: tagCode,
        tag_name: tagName,
        include_keywords: includeKeywords,
        synonyms,
        exclude_keywords: excludeKeywords,
        status
    };
    const url = itemId ? `${API_BASE}/tag-taxonomy/items/${itemId}` : `${API_BASE}/tag-taxonomy/items`;
    const method = itemId ? 'PUT' : 'POST';
    const actionText = itemId ? '修改' : '新增';
    if (!confirm(`确认${actionText}该标签吗？`)) return;
    fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    }).then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                showNotification(result.message || '保存失败', 'error');
                return;
            }
            closeModal();
            showNotification('保存成功', 'success');
            loadTagTaxonomyList();
        })
        .catch(err => showNotification(`保存失败: ${err.message}`, 'error'));
}

function toggleTagTaxonomyStatus(itemId, nextStatus) {
    const actionText = nextStatus === 'enabled' ? '启用' : '停用';
    if (!confirm(`确认${actionText}该标签吗？`)) return;
    fetch(`${API_BASE}/tag-taxonomy/items/${itemId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus })
    }).then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                showNotification(result.message || '更新状态失败', 'error');
                return;
            }
            showNotification('状态更新成功', 'success');
            loadTagTaxonomyList();
        })
        .catch(err => showNotification(`更新状态失败: ${err.message}`, 'error'));
}

function deleteTagTaxonomyItem(itemId) {
    if (!confirm('确定删除该标签吗？删除父级标签会级联删除所有下级标签。')) return;
    fetch(`${API_BASE}/tag-taxonomy/items/${itemId}`, { method: 'DELETE' })
        .then(res => res.json())
        .then(result => {
            if (result.code !== 200) {
                showNotification(result.message || '删除失败', 'error');
                return;
            }
            showNotification('删除成功', 'success');
            loadTagTaxonomyList();
        })
        .catch(err => showNotification(`删除失败: ${err.message}`, 'error'));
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
        rule_name: '手机号码识别',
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
        description: '检查字段是否唯一',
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
                                <span class="label">规则代码</span>
                                <span class="value"><code>${rule.rule_code}</code></span>
                            </div>
                            <div class="info-row">
                                <span class="label">检测模式：</span>
                                <span class="value"><code style="word-break: break-all;">${rule.detection_pattern || '-'}</code></span>
                            </div>
                            <div class="info-row">
                                <span class="label">适用数据类型</span>
                                <span class="value">${rule.data_types ? rule.data_types.join(', ') : '-'}</span>
                            </div>
                            <div class="info-row">
                                <span class="label">长度范围</span>
                                <span class="value">${rule.length_range ? rule.length_range.join(' - ') : '-'}</span>
                            </div>
                            <div class="info-row">
                                <span class="label">描述</span>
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
                                <span class="label">规则类型</span>
                                <span class="value">${getRuleTypeName(rule.rule_type)}</span>
                            </div>
                            <div class="info-row">
                                <span class="label">创建时间</span>
                                <span class="value">${rule.create_time}</span>
                            </div>
                            ${rule.description ? `
                                <div class="info-row">
                                    <span class="label">描述</span>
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
    showModal('添加敏感规则', `
        <form id="ruleForm">
            <div class="form-group">
                <label>规则名称 *</label>
                <input type="text" id="ruleName" required placeholder="请输入规则名称">
            </div>
            <div class="form-group">
                <label>规则类型 *</label>
                <select id="ruleType" required>
                    <option value="SENSITIVE" selected>敏感数据识别</option>
                </select>
            </div>
            <div class="form-group">
                <label>检测模式（正则表达式）</label>
                <input type="text" id="rulePattern" placeholder="正则表达式">
            </div>
            <div class="form-group">
                <label>规则说明</label>
                <textarea id="ruleDescription" rows="3" placeholder="请输入敏感识别规则说明（可选）"></textarea>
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
    const ruleType = 'SENSITIVE';
    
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
        rule_type: 'SENSITIVE',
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
                            <span class="label">规则类型</span>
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
                            <span class="label">创建时间</span>
                            <span class="value">${rule.create_time}</span>
                        </div>
                        ${rule.description ? `
                            <div class="detail-row">
                                <span class="label">描述</span>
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
                                <th>字段</th>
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
                                <th>字段</th>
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
    showNotification('字段详情功能弢发中...', 'info');
}

function loadSourceOptions(selectId) {
    fetch(`${API_BASE}/datasources?page=1&per_page=100`)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200) {
                const select = document.getElementById(selectId);
                if (!select) return;

                const allSources = Array.isArray(result.data?.items) ? result.data.items : [];
                window.__sourceListCache = allSources;

                let sources = allSources;
                const dbOnlySelectIds = new Set(['cfSourceSelect', 'cfFilterSourceId']);
                if (dbOnlySelectIds.has(String(selectId || ''))) {
                    sources = allSources.filter((source) => {
                        const sourceType = String(source?.source_type || '').toUpperCase();
                        return DB_SOURCE_TYPES.includes(sourceType);
                    });
                }

                const existingValues = new Set(
                    Array.from(select.options || [])
                        .map((opt) => String(opt.value || ''))
                        .filter(Boolean)
                );
                sources.forEach(source => {
                    const sourceId = String(source.source_id || '');
                    if (!sourceId || existingValues.has(sourceId)) return;
                    const option = document.createElement('option');
                    option.value = sourceId;
                    option.textContent = source.source_name || sourceId;
                    select.appendChild(option);
                    existingValues.add(sourceId);
                });
            }
        });
}

window.__modalNavState = window.__modalNavState || {
    stack: [],
    suppressPush: false,
};

function updateModalBackButton() {
    const modal = document.getElementById('modal');
    if (!modal) return;
    const hasBack = Array.isArray(window.__modalNavState?.stack) && window.__modalNavState.stack.length > 1;
    modal.querySelectorAll('.modal-back-btn').forEach((btn) => {
        btn.style.display = hasBack ? 'inline-flex' : 'none';
        btn.disabled = !hasBack;
        btn.title = '返回上一层';
        btn.setAttribute('aria-label', '返回上一层');
    });
}

window.modalBack = function () {
    const state = window.__modalNavState;
    if (!state || !Array.isArray(state.stack) || state.stack.length <= 1) {
        closeModal();
        return;
    }
    state.stack.pop();
    const prev = state.stack[state.stack.length - 1] || {};
    state.suppressPush = true;
    showModal(String(prev.title || ''), String(prev.content || ''));
};

function showModal(title, content) {
    const modalTitle = document.getElementById('modalTitle');
    const modalBody = document.getElementById('modalBody');
    if (!modalTitle || !modalBody) return;

    const modal = document.getElementById('modal');
    const isOpen = Boolean(modal && (modal.classList.contains('show') || modal.style.display === 'flex'));
    const state = window.__modalNavState || { stack: [], suppressPush: false };
    const nextTitle = String(title ?? '');
    const nextContent = String(content ?? '');
    if (!isOpen || !Array.isArray(state.stack) || !state.stack.length) {
        state.stack = [{ title: nextTitle, content: nextContent }];
        state.suppressPush = false;
    } else if (state.suppressPush) {
        state.suppressPush = false;
    } else {
        const prev = state.stack[state.stack.length - 1] || {};
        if (String(prev.title || '') !== nextTitle || String(prev.content || '') !== nextContent) {
            state.stack.push({ title: nextTitle, content: nextContent });
        }
    }
    window.__modalNavState = state;

    modalTitle.textContent = title;
    modalBody.innerHTML = `<div class="modal-body-scrollable">${content}</div>`;
    openModalPanel();
    updateModalBackButton();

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
    if (window.__modalNavState) {
        window.__modalNavState.stack = [];
        window.__modalNavState.suppressPush = false;
    }
    syncModalToggleButtons();
    forceModalToggleButtonTitles();
    updateModalBackButton();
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
        'MYSQL': 'database',
        'ORACLE': 'database',
        'KINGBASE': 'database',
        'DAMENG': 'database',
        'EXCEL': 'file-excel',
        'CSV': 'file-csv'
    };
    return icons[type] || 'database';
}

function getSourceTypeName(type) {
    const names = {
        'POSTGRESQL': 'PostgreSQL',
        'MYSQL': 'MySQL',
        'ORACLE': 'Oracle',
        'KINGBASE': 'Kingbase',
        'DAMENG': '达梦',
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
        'code_field': '代码字段探查',
        'cf_ai_backfill': '代码字段AI补判',
        'cf_distinct_sync': '代码字段值同步',
        'table_level': '表级数据探查',
        'task_level': '表级数据探查',
        'tl_ai_backfill': '表级AI补判',
        'table_level_ai_backfill': '表级AI补判'
    };
    return names[type] || type;
}

function getSelectedValuesFromSelect(selectId) {
    const select = document.getElementById(selectId);
    if (!select || !select.options) return [];
    return Array.from(select.options)
        .filter(option => option.selected)
        .map(option => String(option.value || ''));
}

function getSelectedNonEmptyValuesFromSelect(selectId) {
    return getSelectedValuesFromSelect(selectId).filter(value => value);
}

function getFirstSelectedTableFilterValue(selectId) {
    const select = document.getElementById(selectId);
    const values = getSelectedValuesFromSelect(selectId);
    const nonEmptyValues = values.filter(value => value);
    if (!nonEmptyValues.length || values.includes('')) return '';
    if (select && select.options) {
        const totalNonEmpty = Array.from(select.options).filter((option) => String(option.value || '')).length;
        if (totalNonEmpty > 0 && nonEmptyValues.length >= totalNonEmpty) return '';
    }
    return nonEmptyValues[0];
}

function expandCompactMultiSelect(select, maxVisibleSize = 8) {
    if (!select) return;
    const optionCount = Math.max(1, select.options ? select.options.length : 1);
    const targetSize = Math.max(4, Math.min(maxVisibleSize, optionCount));
    select.size = targetSize;
}

function collapseCompactMultiSelect(select) {
    if (!select) return;
    select.size = 1;
}

function normalizeCompactMultiSelectSelection(select) {
    if (!select || !select.options || !select.options.length) return;
    const options = Array.from(select.options);
    const allOption = options.find(option => String(option.value || '') === '');
    const selectedNonEmpty = options.filter(option => option.selected && String(option.value || ''));

    if (!allOption) return;
    if (selectedNonEmpty.length > 0 && allOption.selected) allOption.selected = false;
    if (selectedNonEmpty.length === 0) allOption.selected = true;
}

function updateCompactMultiSelectTitle(select) {
    if (!select || !select.options) return;
    const baseTitle = select.dataset.compactMultiBaseTitle || '可多选，直接点击即可';
    const selectedNonEmpty = Array.from(select.options).filter(option => option.selected && String(option.value || ''));
    if (selectedNonEmpty.length <= 0) {
        select.title = `${baseTitle}（当前：全部）`;
        return;
    }
    if (selectedNonEmpty.length === 1) {
        const label = String(selectedNonEmpty[0].textContent || '').trim();
        select.title = `${baseTitle}（当前：${label || '1项'}）`;
        return;
    }
    select.title = `${baseTitle}（当前已选 ${selectedNonEmpty.length} 项）`;
}

function setupCompactMultiSelect(select, maxVisibleSize = 8) {
    if (!select) return;
    select.multiple = true;
    select.size = 1;
    if (!select.dataset.compactMultiBaseTitle) {
        select.dataset.compactMultiBaseTitle = select.getAttribute('title') || '可多选，直接点击即可';
    }

    if (!window.__compactMultiSelectState) {
        window.__compactMultiSelectState = new WeakMap();
    }

    const ensureUi = () => {
        let state = window.__compactMultiSelectState.get(select);
        if (state) return state;

        const wrapper = document.createElement('div');
        wrapper.className = 'compact-multi-wrapper';

        const trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.className = 'form-control compact-multi-trigger';
        trigger.innerHTML = '<span class="compact-multi-label">请选择</span><span class="compact-multi-arrow">▾</span>';

        const panel = document.createElement('div');
        panel.className = 'compact-multi-panel';

        const search = document.createElement('textarea');
        search.rows = 3;
        search.className = 'form-control compact-multi-search';
        search.placeholder = '输入数据表名搜索（单行模糊，多行精确）';

        const actionBar = document.createElement('div');
        actionBar.className = 'compact-multi-actions';
        actionBar.style.display = 'flex';
        actionBar.style.gap = '8px';
        actionBar.style.margin = '6px 0';
        actionBar.innerHTML = `
            <button type="button" class="btn btn-secondary btn-sm compact-multi-select-all">全选</button>
            <button type="button" class="btn btn-secondary btn-sm compact-multi-clear-all">清空</button>
        `;

        const list = document.createElement('div');
        list.className = 'compact-multi-list';
        list.style.maxHeight = `${Math.max(160, maxVisibleSize * 28)}px`;

        panel.appendChild(search);
        panel.appendChild(actionBar);
        panel.appendChild(list);
        wrapper.appendChild(trigger);
        wrapper.appendChild(panel);

        select.style.display = 'none';
        select.parentNode?.insertBefore(wrapper, select.nextSibling);

        const closePanel = () => {
            panel.classList.remove('open');
            wrapper.classList.remove('open');
        };
        const openPanel = () => {
            panel.classList.add('open');
            wrapper.classList.add('open');
            search.focus();
        };
        const togglePanel = () => {
            if (panel.classList.contains('open')) closePanel();
            else openPanel();
        };

        trigger.addEventListener('click', (event) => {
            event.preventDefault();
            togglePanel();
        });

        document.addEventListener('click', (event) => {
            if (!wrapper.contains(event.target)) closePanel();
        });

        const getFilteredOptions = () => {
            const tokens = parseTableFilterTokens(search.value);
            return Array.from(select.options).filter((option) => {
                const value = String(option.value || '');
                if (!tokens.length) return true;
                if (!value) return true;
                return compactMultiOptionMatchesTokens(option, tokens);
            });
        };

        const render = () => {
            normalizeCompactMultiSelectSelection(select);
            updateCompactMultiSelectTitle(select);

            const selectedNonEmpty = Array.from(select.options).filter((option) => option.selected && String(option.value || ''));
            const totalNonEmpty = Array.from(select.options).filter((option) => String(option.value || '')).length;
            const labelEl = trigger.querySelector('.compact-multi-label');
            if (labelEl) {
                if (!selectedNonEmpty.length) labelEl.textContent = '全部数据表';
                else if (totalNonEmpty > 0 && selectedNonEmpty.length >= totalNonEmpty) labelEl.textContent = '全部已选';
                else if (selectedNonEmpty.length === 1) labelEl.textContent = String(selectedNonEmpty[0].textContent || '').trim() || '已选1项';
                else labelEl.textContent = `已选 ${selectedNonEmpty.length} 项`;
            }

            const filtered = getFilteredOptions();

            if (!filtered.length) {
                list.innerHTML = '<div class="compact-multi-empty">无匹配数据表</div>';
                return;
            }

            list.innerHTML = filtered.map((option, idx) => {
                const value = String(option.value || '');
                const text = String(option.textContent || '').trim();
                const checked = option.selected ? 'checked' : '';
                const safeValue = value.replace(/"/g, '&quot;');
                const safeText = text
                    .replace(/&/g, '&amp;')
                    .replace(/</g, '&lt;')
                    .replace(/>/g, '&gt;')
                    .replace(/"/g, '&quot;')
                    .replace(/'/g, '&#39;');
                return `
                    <label class="compact-multi-item">
                        <input type="checkbox" data-idx="${idx}" data-v="${safeValue}" ${checked}>
                        <span class="compact-multi-item-text" title="${safeText}">${safeText || (value ? value : '全部数据')}</span>
                    </label>
                `;
            }).join('');

            list.querySelectorAll('input[type="checkbox"]').forEach((checkbox) => {
                checkbox.addEventListener('change', () => {
                    const value = String(checkbox.getAttribute('data-v') || '');
                    const targetOption = Array.from(select.options).find((item) => String(item.value || '') === value);
                    if (!targetOption) return;
                    if (!value) {
                        Array.from(select.options).forEach((item) => {
                            item.selected = String(item.value || '') === '';
                        });
                    } else {
                        targetOption.selected = checkbox.checked;
                        normalizeCompactMultiSelectSelection(select);
                    }
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                    render();
                });
            });
        };

        const selectAllBtn = actionBar.querySelector('.compact-multi-select-all');
        const clearAllBtn = actionBar.querySelector('.compact-multi-clear-all');
        if (selectAllBtn) {
            selectAllBtn.addEventListener('click', (event) => {
                event.preventDefault();
                getFilteredOptions()
                    .filter((option) => String(option.value || ''))
                    .forEach((option) => {
                        option.selected = true;
                    });
                normalizeCompactMultiSelectSelection(select);
                select.dispatchEvent(new Event('change', { bubbles: true }));
                render();
            });
        }
        if (clearAllBtn) {
            clearAllBtn.addEventListener('click', (event) => {
                event.preventDefault();
                Array.from(select.options).forEach((option) => {
                    option.selected = String(option.value || '') === '';
                });
                normalizeCompactMultiSelectSelection(select);
                select.dispatchEvent(new Event('change', { bubbles: true }));
                render();
            });
        }

        search.addEventListener('input', () => render());
        state = { wrapper, trigger, panel, search, list, render };
        window.__compactMultiSelectState.set(select, state);
        return state;
    };

    const state = ensureUi();
    state.render();

    if (select.dataset.compactMultiBound === '1') {
        return;
    }
    select.dataset.compactMultiBound = '1';
    select.addEventListener('change', () => {
        normalizeCompactMultiSelectSelection(select);
        updateCompactMultiSelectTitle(select);
        const currentState = window.__compactMultiSelectState?.get(select);
        if (currentState && typeof currentState.render === 'function') currentState.render();
    });
}

function sysEscape(value) {
    return String(value ?? '').replace(/[&<>"']/g, function (m) {
        return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[m];
    });
}

function sysText(value, fallback) {
    if (value === null || value === undefined) return fallback ?? '-';
    const text = String(value).trim();
    return text ? text : (fallback ?? '-');
}

function getCurrentUserProfile() {
    return window.AuthManager?.getState?.()?.user || null;
}

function getCurrentPermissions() {
    const user = getCurrentUserProfile();
    const perms = Array.isArray(user?.permission_codes) ? user.permission_codes : [];
    return new Set(perms.map(x => String(x || '').trim()).filter(Boolean));
}

function hasSystemPermission(requiredPerm) {
    const user = getCurrentUserProfile();
    if (!user) return false;
    if (user.is_super_admin) return true;
    const perms = getCurrentPermissions();
    if (perms.has('*') || perms.has(requiredPerm)) return true;
    if (requiredPerm && requiredPerm.includes('.')) {
        const root = requiredPerm.split('.')[0] + '.*';
        if (perms.has(root)) return true;
    }
    return false;
}

function ensureSystemManagementNav() {
    const navMenu = document.querySelector('.nav-menu');
    if (!navMenu) return;
    if (document.getElementById('nav-system-mgmt')) return;
    const html = `
        <li class="nav-group" id="nav-system-mgmt">
            <div class="nav-group-title">
                <i class="fas fa-users-cog"></i>
                <span>系统管理</span>
            </div>
            <ul class="nav-submenu">
                <li class="nav-item nav-system-item" data-page="system-users" data-require-perm="user.read">
                    <i class="fas fa-user"></i>
                    <span>用户管理</span>
                </li>
                <li class="nav-item nav-system-item" data-page="system-roles" data-require-perm="role.read">
                    <i class="fas fa-user-tag"></i>
                    <span>角色管理</span>
                </li>
                <li class="nav-item nav-system-item" data-page="system-permissions" data-require-perm="permission.read">
                    <i class="fas fa-key"></i>
                    <span>权限查看</span>
                </li>
                <li class="nav-item nav-system-item" data-page="system-audit-logs" data-require-perm="audit.read">
                    <i class="fas fa-clipboard-list"></i>
                    <span>审计日志</span>
                </li>
                <li class="nav-item nav-system-item" data-page="system-user-action-logs" data-require-perm="audit.read">
                    <i class="fas fa-user-clock"></i>
                    <span>用户操作日志</span>
                </li>
            </ul>
        </li>
    `;
    navMenu.insertAdjacentHTML('beforeend', html);
}

function ensureAuthQuickActions() {
    const headerRight = document.querySelector('.header-right');
    if (!headerRight) return;
    if (headerRight.querySelector('.auth-actions')) return;
    const actions = document.createElement('div');
    actions.className = 'auth-actions';
    actions.style.display = 'inline-flex';
    actions.style.gap = '8px';
    actions.style.marginLeft = '12px';
    actions.innerHTML = `
        <button class="btn btn-secondary btn-sm" id="btnLogin" type="button"><i class="fas fa-sign-in-alt"></i> 登录</button>
        <button class="btn btn-secondary btn-sm" id="btnLogout" type="button"><i class="fas fa-sign-out-alt"></i> 退出</button>
    `;
    headerRight.appendChild(actions);
    const btnLogin = actions.querySelector('#btnLogin');
    const btnLogout = actions.querySelector('#btnLogout');
    if (btnLogin) btnLogin.addEventListener('click', () => openLoginModal());
    if (btnLogout) btnLogout.addEventListener('click', () => handleLogout());
    const userInfo = document.querySelector('.header-right .user-info');
    if (userInfo && !userInfo.__authBound) {
        userInfo.__authBound = true;
        userInfo.style.cursor = 'pointer';
        userInfo.title = '点击登录/刷新登录态';
        userInfo.addEventListener('click', async () => {
            if (!window.AuthManager?.isLoggedIn?.()) {
                openLoginModal();
                return;
            }
            showLoading();
            try {
                const me = await window.AuthManager.me();
                if (me) {
                    showNotification(`当前用户：${me.display_name || me.username || '-'}`, 'info');
                } else {
                    openLoginModal();
                }
            } finally {
                hideLoading();
            }
        });
    }
    refreshAuthButtons();
}

function refreshAuthButtons() {
    const loggedIn = Boolean(getCurrentUserProfile() && window.AuthManager?.isLoggedIn?.());
    const btnLogin = document.getElementById('btnLogin');
    const btnLogout = document.getElementById('btnLogout');
    if (btnLogin) btnLogin.style.display = loggedIn ? 'none' : 'inline-flex';
    if (btnLogout) btnLogout.style.display = loggedIn ? 'inline-flex' : 'none';
}

function refreshSystemMenuVisibility() {
    const loggedIn = Boolean(getCurrentUserProfile() && window.AuthManager?.isLoggedIn?.());
    const strictMode = isStrictAuthMode();

    document.querySelectorAll('.nav-item').forEach(item => {
        const page = String(item.getAttribute('data-page') || '');
        if (!page) return;
        if (page.startsWith('system-')) return;
        if (strictMode && !loggedIn) {
            item.style.display = 'none';
        } else {
            item.style.display = '';
        }
    });

    document.querySelectorAll('.nav-system-item').forEach(item => {
        const required = item.getAttribute('data-require-perm') || '';
        const allowed = loggedIn && hasSystemPermission(required);
        item.style.display = allowed ? '' : 'none';
    });
    const group = document.getElementById('nav-system-mgmt');
    if (group) {
        const visibleItems = Array.from(group.querySelectorAll('.nav-system-item')).filter(x => x.style.display !== 'none');
        group.style.display = visibleItems.length > 0 ? '' : 'none';
    }

    if (strictMode && !loggedIn) {
        const nonLoginTabs = openTabs.filter(pid => pid !== 'auth-login');
        if (nonLoginTabs.length > 0 || activeTab !== 'auth-login') {
            openTabs = ['auth-login'];
            activeTab = 'auth-login';
            renderTabs();
            loadPageContent('auth-login');
        }
    }
}

function ensureSystemAccessOrPrompt(requiredPerm, pageName) {
    const loggedIn = Boolean(getCurrentUserProfile() && window.AuthManager?.isLoggedIn?.());
    if (!loggedIn) {
        showNotification(`请先登录后再访问${pageName}`, 'warning');
        openLoginModal();
        return false;
    }
    if (!hasSystemPermission(requiredPerm)) {
        showNotification('当前账号无权限访问该页面', 'warning');
        return false;
    }
    return true;
}

function openLoginModal() {
    const html = `
        <div class="auth-login-modal">
            <div class="auth-login-modal-head">
                <div class="auth-login-modal-icon"><i class="fas fa-shield-alt"></i></div>
                <div class="auth-login-modal-title-wrap">
                    <h4>账号登录</h4>
                    <p>请输入系统账号与密码，登录后按权限显示菜单</p>
                </div>
            </div>
            <div class="form-grid auth-login-form-grid">
                <div class="form-group auth-login-form-group">
                    <label>用户名</label>
                    <div class="auth-login-input-wrap">
                        <i class="fas fa-user"></i>
                        <input id="loginUsername" class="form-control" value="admin" placeholder="请输入用户名" onkeydown="handleLoginInputKeydown(event)">
                    </div>
                </div>
                <div class="form-group auth-login-form-group">
                    <label>密码</label>
                    <div class="auth-login-input-wrap">
                        <i class="fas fa-key"></i>
                        <input id="loginPassword" class="form-control" type="password" placeholder="请输入密码" onkeydown="handleLoginInputKeydown(event)">
                    </div>
                </div>
            </div>
            <div class="auth-login-tips">
                <i class="fas fa-info-circle"></i>
                <span>登录成功后将自动刷新当前页面可见菜单</span>
            </div>
            <div class="auth-login-actions">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="submitLoginForm()"><i class="fas fa-sign-in-alt"></i> 登录</button>
            </div>
        </div>
    `;
    showModal('用户登录', html);
    setTimeout(() => {
        const userInput = document.getElementById('loginUsername');
        if (userInput) {
            userInput.focus();
            userInput.select();
        }
    }, 0);
}

function handleLoginInputKeydown(event) {
    if (event && event.key === 'Enter') {
        event.preventDefault();
        submitLoginForm();
    }
}
window.handleLoginInputKeydown = handleLoginInputKeydown;

async function submitLoginForm() {
    const username = (document.getElementById('loginUsername')?.value || '').trim();
    const password = document.getElementById('loginPassword')?.value || '';
    if (!username || !password) {
        showNotification('请输入用户名和密码', 'warning');
        return;
    }
    showLoading();
    try {
        await window.AuthManager.login(username, password);
        await window.AuthManager.me();
        closeModal();
        refreshAuthButtons();
        refreshSystemMenuVisibility();
        if (activeTab === 'auth-login') {
            openTab('dashboard');
        }
        showNotification('登录成功', 'success');
    } catch (err) {
        showNotification(`登录失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
}
window.submitLoginForm = submitLoginForm;

async function handleLogout() {
    showLoading();
    try {
        await window.AuthManager.logout();
        refreshAuthButtons();
        refreshSystemMenuVisibility();
        if (isStrictAuthMode()) {
            openTab('auth-login');
            setTimeout(() => openLoginModal(), 0);
        }
        showNotification('已退出登录', 'success');
    } finally {
        hideLoading();
    }
}

async function sysApi(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, options);
    const payload = await response.json().catch(() => ({ code: response.status || 500, message: 'invalid response' }));
    if (!response.ok || payload.code !== 200) {
        const msg = payload?.message || `request failed (${response.status})`;
        throw new Error(msg);
    }
    return payload.data;
}

function formatJson(value) {
    try {
        return JSON.stringify(value ?? {}, null, 2);
    } catch (err) {
        return '{}';
    }
}

window.loadAuthLoginPage = function (container, pageId) {
    if (!pageId) pageId = 'auth-login';
    container.innerHTML = `
        <div class="auth-login-page">
            <div class="auth-login-hero">
                <div class="auth-login-hero-icon"><i class="fas fa-user-shield"></i></div>
                <h2>安全访问已启用</h2>
                <p>当前系统处于强制登录模式，请先完成账号登录，再进入数据探查与系统管理功能。</p>
                <ul class="auth-login-hero-points">
                    <li><i class="fas fa-check-circle"></i> 未登录时自动隐藏功能菜单</li>
                    <li><i class="fas fa-check-circle"></i> 登录后按角色权限展示页面</li>
                    <li><i class="fas fa-check-circle"></i> 全部关键操作均记录审计日志</li>
                </ul>
            </div>
            <div class="card auth-login-card">
                <div class="card-body">
                    <div class="auth-login-card-title">
                        <i class="fas fa-lock"></i>
                        <span>账号认证</span>
                    </div>
                    <p class="auth-login-card-text">点击下方按钮打开登录窗口。</p>
                    <button class="btn btn-primary auth-login-card-btn" onclick="openLoginModal()">
                        <i class="fas fa-sign-in-alt"></i> 立即登录
                    </button>
                </div>
            </div>
        </div>
    `;
    pageContents[pageId] = container.innerHTML;
};

let __sysRoleCache = [];
let __sysPermCache = [];

async function ensureSystemCaches() {
    if (!__sysRoleCache.length && hasSystemPermission('role.read')) {
        try {
            const roleData = await sysApi('/system/roles?page=1&per_page=500');
            __sysRoleCache = Array.isArray(roleData?.items) ? roleData.items : [];
        } catch (err) {
            __sysRoleCache = [];
        }
    }
    if (!__sysPermCache.length && hasSystemPermission('permission.read')) {
        try {
            const permData = await sysApi('/system/permissions');
            __sysPermCache = Array.isArray(permData) ? permData : [];
        } catch (err) {
            __sysPermCache = [];
        }
    }
}

function renderRoleMultiSelect(selectedRoleIds) {
    const selected = new Set((selectedRoleIds || []).map(x => String(x)));
    const opts = (__sysRoleCache || []).map(role => {
        const rid = String(role.role_id || '');
        return `<option value="${sysEscape(rid)}" ${selected.has(rid) ? 'selected' : ''}>${sysEscape(sysText(role.role_name, rid))}</option>`;
    }).join('');
    return `<select id="sysUserRoles" class="form-control" multiple style="min-height:120px;">${opts}</select>`;
}

function getSelectedValues(selectId) {
    const sel = document.getElementById(selectId);
    if (!sel) return [];
    return Array.from(sel.selectedOptions || []).map(x => String(x.value || '')).filter(Boolean);
}

window.loadSystemUsersPage = async function (container, pageId) {
    if (!pageId) pageId = 'system-users';
    if (!ensureSystemAccessOrPrompt('user.read', '用户管理')) {
        container.innerHTML = '<div class="empty-state"><p>需要登录并具备用户管理权限</p></div>';
        pageContents[pageId] = container.innerHTML;
        return;
    }
    const canWriteUser = hasSystemPermission('user.write');
    container.innerHTML = `
        <div class="page-header"><h2>用户管理</h2></div>
        <div class="card"><div class="card-body">
            <div class="filter-bar">
                <input id="sysUserKeyword" class="form-control" placeholder="用户名/显示名/邮箱" onkeyup="if(event.key==='Enter')loadSystemUsers(1)">
                <select id="sysUserStatus" class="form-control" onchange="loadSystemUsers(1)">
                    <option value="">全部状态</option>
                    <option value="ACTIVE">ACTIVE</option>
                    <option value="DISABLED">DISABLED</option>
                </select>
                <button class="btn btn-secondary" onclick="loadSystemUsers(1)"><i class="fas fa-search"></i> 查询</button>
                <button class="btn btn-secondary" onclick="resetSystemUserFilters()"><i class="fas fa-undo"></i> 重置</button>
                ${canWriteUser ? '<button class="btn btn-primary" onclick="openSystemUserCreateModal()"><i class="fas fa-plus"></i> 新增用户</button>' : ''}
            </div>
            <div id="sysUserList" class="data-list"></div>
            <div id="sysUserPagination" class="pagination" style="margin-top:12px;"></div>
        </div></div>
    `;
    pageContents[pageId] = container.innerHTML;
    await ensureSystemCaches();
    await window.loadSystemUsers(1);
};

window.resetSystemUserFilters = function () {
    const kw = document.getElementById('sysUserKeyword');
    const st = document.getElementById('sysUserStatus');
    if (kw) kw.value = '';
    if (st) st.value = '';
    window.loadSystemUsers(1);
};

window.loadSystemUsers = async function (page) {
    const list = document.getElementById('sysUserList');
    const pager = document.getElementById('sysUserPagination');
    if (!list) return;
    list.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const params = new URLSearchParams();
        params.set('page', String(page || 1));
        params.set('per_page', '20');
        const keyword = (document.getElementById('sysUserKeyword')?.value || '').trim();
        const status = (document.getElementById('sysUserStatus')?.value || '').trim();
        if (keyword) params.set('keyword', keyword);
        if (status) params.set('status', status);
        const data = await sysApi(`/system/users?${params.toString()}`);
        const items = Array.isArray(data?.items) ? data.items : [];
        const canWriteUser = hasSystemPermission('user.write');
        if (!items.length) {
            list.innerHTML = '<div class="empty-state"><p>暂无用户</p></div>';
            if (pager) pager.innerHTML = '';
            return;
        }
        list.innerHTML = `
            <div class="data-table-responsive"><table class="data-table">
                <thead><tr>
                    <th>用户名</th><th>显示名</th><th>邮箱</th><th>状态</th><th>超级管理员</th><th>角色</th><th>最后登录</th><th>操作</th>
                </tr></thead>
                <tbody>
                ${items.map(row => `
                    <tr>
                        <td>${sysEscape(sysText(row.username, ''))}</td>
                        <td>${sysEscape(sysText(row.display_name, '-'))}</td>
                        <td>${sysEscape(sysText(row.email, '-'))}</td>
                        <td>${sysEscape(sysText(row.status, '-'))}</td>
                        <td>${row.is_super_admin ? '是' : '否'}</td>
                        <td>${sysEscape((row.roles || []).map(x => x.role_name || x.role_code).join(', ') || '-')}</td>
                        <td>${sysEscape(sysText(row.last_login_at, '-'))}</td>
                        <td>
                            ${canWriteUser ? `<button class="btn btn-sm btn-secondary" onclick="openSystemUserEditModal('${sysEscape(row.user_id)}')"><i class="fas fa-edit"></i></button>
                            <button class="btn btn-sm btn-secondary" onclick="openSystemUserRolesModal('${sysEscape(row.user_id)}')"><i class="fas fa-user-tag"></i></button>
                            <button class="btn btn-sm btn-secondary" onclick="openSystemUserScopesModal('${sysEscape(row.user_id)}')"><i class="fas fa-database"></i></button>
                            <button class="btn btn-sm btn-danger" onclick="deleteSystemUser('${sysEscape(row.user_id)}')"><i class="fas fa-trash"></i></button>` : '-'}
                        </td>
                    </tr>
                `).join('')}
                </tbody>
            </table></div>
        `;
        if (pager) {
            const current = Number(data?.page || page || 1);
            const pages = Number(data?.pages || 1);
            pager.innerHTML = `
                <button class="btn btn-secondary" onclick="loadSystemUsers(${current - 1})" ${current <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${current}/${pages} 页，共 ${Number(data?.total || 0)} 条</span>
                ${typeof generatePageButtons === 'function' ? generatePageButtons(current, pages, 'loadSystemUsers') : ''}
                <button class="btn btn-secondary" onclick="loadSystemUsers(${current + 1})" ${current >= pages ? 'disabled' : ''}>下一页</button>
            `;
        }
    } catch (err) {
        list.innerHTML = `<div class="error-state"><p>加载失败: ${sysEscape(err.message || err)}</p></div>`;
        if (pager) pager.innerHTML = '';
    }
};

window.openSystemUserCreateModal = async function () {
    await ensureSystemCaches();
    const html = `
        <div class="form-grid">
            <div class="form-group"><label>用户名 *</label><input id="sysUserUsername" class="form-control"></div>
            <div class="form-group"><label>初始密码 *</label><input id="sysUserPassword" class="form-control" type="password"></div>
            <div class="form-group"><label>显示名</label><input id="sysUserDisplayName" class="form-control"></div>
            <div class="form-group"><label>邮箱</label><input id="sysUserEmail" class="form-control"></div>
            <div class="form-group"><label>手机号</label><input id="sysUserMobile" class="form-control"></div>
            <div class="form-group"><label>状态</label><select id="sysUserStatusForm" class="form-control"><option value="ACTIVE">ACTIVE</option><option value="DISABLED">DISABLED</option></select></div>
            <div class="form-group"><label>角色（可多选）</label>${renderRoleMultiSelect([])}</div>
            <div class="form-group"><label>超级管理员</label><div><input type="checkbox" id="sysUserIsSuperAdmin"> 是</div></div>
        </div>
        <div style="margin-top:12px; text-align:right;">
            <button class="btn btn-secondary" onclick="closeModal()">取消</button>
            <button class="btn btn-primary" onclick="saveSystemUserCreate()"><i class="fas fa-save"></i> 保存</button>
        </div>
    `;
    showModal('新增用户', html);
};

window.saveSystemUserCreate = async function () {
    const body = {
        username: (document.getElementById('sysUserUsername')?.value || '').trim(),
        password: document.getElementById('sysUserPassword')?.value || '',
        display_name: (document.getElementById('sysUserDisplayName')?.value || '').trim(),
        email: (document.getElementById('sysUserEmail')?.value || '').trim(),
        mobile: (document.getElementById('sysUserMobile')?.value || '').trim(),
        status: (document.getElementById('sysUserStatusForm')?.value || 'ACTIVE').trim(),
        is_super_admin: Boolean(document.getElementById('sysUserIsSuperAdmin')?.checked),
        role_ids: getSelectedValues('sysUserRoles')
    };
    if (!body.username || !body.password) {
        showNotification('用户名和密码不能为空', 'warning');
        return;
    }
    showLoading();
    try {
        await sysApi('/system/users', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        closeModal();
        showNotification('创建成功', 'success');
        await ensureSystemCaches();
        await window.loadSystemUsers(1);
    } catch (err) {
        showNotification(`创建失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.openSystemUserEditModal = async function (userId) {
    await ensureSystemCaches();
    showLoading();
    try {
        const user = await sysApi(`/system/users/${encodeURIComponent(userId)}`);
        const selectedRoles = (user.roles || []).map(x => x.role_id).filter(Boolean);
        const html = `
            <div class="form-grid">
                <div class="form-group"><label>用户名</label><input class="form-control" value="${sysEscape(sysText(user.username, ''))}" disabled></div>
                <div class="form-group"><label>重置密码（留空不改）</label><input id="sysUserPasswordEdit" class="form-control" type="password"></div>
                <div class="form-group"><label>显示名</label><input id="sysUserDisplayNameEdit" class="form-control" value="${sysEscape(sysText(user.display_name, ''))}"></div>
                <div class="form-group"><label>邮箱</label><input id="sysUserEmailEdit" class="form-control" value="${sysEscape(sysText(user.email, ''))}"></div>
                <div class="form-group"><label>手机号</label><input id="sysUserMobileEdit" class="form-control" value="${sysEscape(sysText(user.mobile, ''))}"></div>
                <div class="form-group"><label>状态</label><select id="sysUserStatusEdit" class="form-control"><option value="ACTIVE" ${user.status === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option><option value="DISABLED" ${user.status === 'DISABLED' ? 'selected' : ''}>DISABLED</option></select></div>
                <div class="form-group"><label>角色（可多选）</label>${renderRoleMultiSelect(selectedRoles)}</div>
                <div class="form-group"><label>超级管理员</label><div><input type="checkbox" id="sysUserIsSuperAdminEdit" ${user.is_super_admin ? 'checked' : ''}> 是</div></div>
            </div>
            <div style="margin-top:12px; text-align:right;">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="saveSystemUserEdit('${sysEscape(user.user_id)}')"><i class="fas fa-save"></i> 保存</button>
            </div>
        `;
        showModal('编辑用户', html);
    } catch (err) {
        showNotification(`加载用户失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.saveSystemUserEdit = async function (userId) {
    const body = {
        display_name: (document.getElementById('sysUserDisplayNameEdit')?.value || '').trim(),
        email: (document.getElementById('sysUserEmailEdit')?.value || '').trim(),
        mobile: (document.getElementById('sysUserMobileEdit')?.value || '').trim(),
        status: (document.getElementById('sysUserStatusEdit')?.value || 'ACTIVE').trim(),
        is_super_admin: Boolean(document.getElementById('sysUserIsSuperAdminEdit')?.checked)
    };
    const newPwd = document.getElementById('sysUserPasswordEdit')?.value || '';
    if (newPwd) body.password = newPwd;
    const roleIds = getSelectedValues('sysUserRoles');
    if (!window.confirm('确认保存用户修改吗？')) return;
    showLoading();
    try {
        await sysApi(`/system/users/${encodeURIComponent(userId)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        await sysApi(`/system/users/${encodeURIComponent(userId)}/roles`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ role_ids: roleIds })
        });
        closeModal();
        showNotification('更新成功', 'success');
        await ensureSystemCaches();
        await window.loadSystemUsers(1);
    } catch (err) {
        showNotification(`更新失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.deleteSystemUser = async function (userId) {
    if (!window.confirm('确认删除该用户吗？')) return;
    showLoading();
    try {
        await sysApi(`/system/users/${encodeURIComponent(userId)}`, { method: 'DELETE' });
        showNotification('删除成功', 'success');
        await window.loadSystemUsers(1);
    } catch (err) {
        showNotification(`删除失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.openSystemUserRolesModal = async function (userId) {
    await ensureSystemCaches();
    showLoading();
    try {
        const user = await sysApi(`/system/users/${encodeURIComponent(userId)}`);
        const selected = (user.roles || []).map(x => x.role_id).filter(Boolean);
        const html = `
            <div class="form-group"><label>用户</label><div>${sysEscape(sysText(user.username, '-'))}</div></div>
            <div class="form-group"><label>角色（可多选）</label>${renderRoleMultiSelect(selected)}</div>
            <div style="margin-top:12px; text-align:right;">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="saveSystemUserRoles('${sysEscape(user.user_id)}')"><i class="fas fa-save"></i> 保存</button>
            </div>
        `;
        showModal('分配角色', html);
    } catch (err) {
        showNotification(`加载失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.saveSystemUserRoles = async function (userId) {
    const roleIds = getSelectedValues('sysUserRoles');
    if (!window.confirm('确认保存用户角色修改吗？')) return;
    showLoading();
    try {
        await sysApi(`/system/users/${encodeURIComponent(userId)}/roles`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ role_ids: roleIds })
        });
        closeModal();
        showNotification('角色更新成功', 'success');
        await window.loadSystemUsers(1);
    } catch (err) {
        showNotification(`保存失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.openSystemUserScopesModal = async function (userId) {
    showLoading();
    try {
        const user = await sysApi(`/system/users/${encodeURIComponent(userId)}`);
        const lines = (user.scopes || []).map(x => `${x.scope_type}:${x.scope_value}`).join('\n');
        const html = `
            <div class="form-group"><label>用户</label><div>${sysEscape(sysText(user.username, '-'))}</div></div>
            <div class="form-group">
                <label>数据范围（每行一条，格式：scope_type:scope_value）</label>
                <textarea id="sysUserScopesText" class="form-control" rows="8" placeholder="datasource:DS-001\nschema:public\ntable:orders">${sysEscape(lines)}</textarea>
            </div>
            <div style="margin-top:12px; text-align:right;">
                <button class="btn btn-secondary" onclick="closeModal()">取消</button>
                <button class="btn btn-primary" onclick="saveSystemUserScopes('${sysEscape(user.user_id)}')"><i class="fas fa-save"></i> 保存</button>
            </div>
        `;
        showModal('配置数据范围', html);
    } catch (err) {
        showNotification(`加载失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.saveSystemUserScopes = async function (userId) {
    const raw = (document.getElementById('sysUserScopesText')?.value || '').trim();
    const scopes = raw
        ? raw.split('\n').map(line => line.trim()).filter(Boolean).map(line => {
            const idx = line.indexOf(':');
            if (idx <= 0) return null;
            return { scope_type: line.slice(0, idx).trim(), scope_value: line.slice(idx + 1).trim() };
        }).filter(Boolean)
        : [];
    if (!window.confirm('确认保存用户数据范围修改吗？')) return;
    showLoading();
    try {
        await sysApi(`/system/users/${encodeURIComponent(userId)}/scopes`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ scopes })
        });
        closeModal();
        showNotification('数据范围更新成功', 'success');
        await window.loadSystemUsers(1);
    } catch (err) {
        showNotification(`保存失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

function renderPermissionMultiSelect(selectedCodes) {
    const selected = new Set((selectedCodes || []).map(x => String(x)));
    const groups = {};
    (__sysPermCache || []).forEach(perm => {
        const g = sysText(perm.perm_group, 'other');
        if (!groups[g]) groups[g] = [];
        groups[g].push(perm);
    });
    const sections = Object.keys(groups).sort().map(group => {
        const options = groups[group].map(perm => {
            const code = String(perm.perm_code || '');
            return `<option value="${sysEscape(code)}" ${selected.has(code) ? 'selected' : ''}>${sysEscape(code)} | ${sysEscape(sysText(perm.perm_name, ''))}</option>`;
        }).join('');
        return `<optgroup label="${sysEscape(group)}">${options}</optgroup>`;
    }).join('');
    return `<select id="sysRolePerms" class="form-control" multiple style="min-height:180px;">${sections}</select>`;
}

window.loadSystemRolesPage = async function (container, pageId) {
    if (!pageId) pageId = 'system-roles';
    if (!ensureSystemAccessOrPrompt('role.read', '角色管理')) {
        container.innerHTML = '<div class="empty-state"><p>需要登录并具备角色管理权限</p></div>';
        pageContents[pageId] = container.innerHTML;
        return;
    }
    const canWriteRole = hasSystemPermission('role.write');
    container.innerHTML = `
        <div class="page-header"><h2>角色管理</h2></div>
        <div class="card"><div class="card-body">
            <div class="filter-bar">
                <input id="sysRoleKeyword" class="form-control" placeholder="角色编码/名称" onkeyup="if(event.key==='Enter')loadSystemRoles(1)">
                <select id="sysRoleStatus" class="form-control" onchange="loadSystemRoles(1)">
                    <option value="">全部状态</option>
                    <option value="ACTIVE">ACTIVE</option>
                    <option value="DISABLED">DISABLED</option>
                </select>
                <button class="btn btn-secondary" onclick="loadSystemRoles(1)"><i class="fas fa-search"></i> 查询</button>
                <button class="btn btn-secondary" onclick="resetSystemRoleFilters()"><i class="fas fa-undo"></i> 重置</button>
                ${canWriteRole ? '<button class="btn btn-primary" onclick="openSystemRoleCreateModal()"><i class="fas fa-plus"></i> 新增角色</button>' : ''}
            </div>
            <div id="sysRoleList" class="data-list"></div>
            <div id="sysRolePagination" class="pagination" style="margin-top:12px;"></div>
        </div></div>
    `;
    pageContents[pageId] = container.innerHTML;
    await ensureSystemCaches();
    await window.loadSystemRoles(1);
};

window.resetSystemRoleFilters = function () {
    const kw = document.getElementById('sysRoleKeyword');
    const st = document.getElementById('sysRoleStatus');
    if (kw) kw.value = '';
    if (st) st.value = '';
    window.loadSystemRoles(1);
};

window.loadSystemRoles = async function (page) {
    const list = document.getElementById('sysRoleList');
    const pager = document.getElementById('sysRolePagination');
    if (!list) return;
    list.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const params = new URLSearchParams();
        params.set('page', String(page || 1));
        params.set('per_page', '20');
        const keyword = (document.getElementById('sysRoleKeyword')?.value || '').trim();
        const status = (document.getElementById('sysRoleStatus')?.value || '').trim();
        if (keyword) params.set('keyword', keyword);
        if (status) params.set('status', status);
        const data = await sysApi(`/system/roles?${params.toString()}`);
        __sysRoleCache = Array.isArray(data?.items) ? data.items : __sysRoleCache;
        const items = Array.isArray(data?.items) ? data.items : [];
        const canWriteRole = hasSystemPermission('role.write');
        if (!items.length) {
            list.innerHTML = '<div class="empty-state"><p>暂无角色</p></div>';
            if (pager) pager.innerHTML = '';
            return;
        }
        list.innerHTML = `
            <div class="data-table-responsive"><table class="data-table">
                <thead><tr><th>角色编码</th><th>角色名称</th><th>状态</th><th>系统角色</th><th>权限数</th><th>操作</th></tr></thead>
                <tbody>
                    ${items.map(row => `
                        <tr>
                            <td>${sysEscape(sysText(row.role_code, ''))}</td>
                            <td>${sysEscape(sysText(row.role_name, ''))}</td>
                            <td>${sysEscape(sysText(row.status, '-'))}</td>
                            <td>${row.is_system ? '是' : '否'}</td>
                            <td>${Array.isArray(row.permission_codes) ? row.permission_codes.length : 0}</td>
                            <td>
                                ${canWriteRole ? `<button class="btn btn-sm btn-secondary" onclick="openSystemRoleEditModal('${sysEscape(row.role_id)}')"><i class="fas fa-edit"></i></button>
                                <button class="btn btn-sm btn-danger" onclick="deleteSystemRole('${sysEscape(row.role_id)}')" ${row.is_system ? 'disabled' : ''}><i class="fas fa-trash"></i></button>` : '-'}
                            </td>
                        </tr>
                    `).join('')}
                </tbody>
            </table></div>
        `;
        if (pager) {
            const current = Number(data?.page || page || 1);
            const pages = Number(data?.pages || 1);
            pager.innerHTML = `
                <button class="btn btn-secondary" onclick="loadSystemRoles(${current - 1})" ${current <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${current}/${pages} 页，共 ${Number(data?.total || 0)} 条</span>
                ${typeof generatePageButtons === 'function' ? generatePageButtons(current, pages, 'loadSystemRoles') : ''}
                <button class="btn btn-secondary" onclick="loadSystemRoles(${current + 1})" ${current >= pages ? 'disabled' : ''}>下一页</button>
            `;
        }
    } catch (err) {
        list.innerHTML = `<div class="error-state"><p>加载失败: ${sysEscape(err.message || err)}</p></div>`;
        if (pager) pager.innerHTML = '';
    }
};

window.openSystemRoleCreateModal = async function () {
    await ensureSystemCaches();
    const html = `
        <div class="form-grid">
            <div class="form-group"><label>角色编码 *</label><input id="sysRoleCode" class="form-control" placeholder="如：DATA_ADMIN"></div>
            <div class="form-group"><label>角色名称 *</label><input id="sysRoleName" class="form-control"></div>
            <div class="form-group"><label>状态</label><select id="sysRoleStatusForm" class="form-control"><option value="ACTIVE">ACTIVE</option><option value="DISABLED">DISABLED</option></select></div>
            <div class="form-group"><label>描述</label><input id="sysRoleDesc" class="form-control"></div>
            <div class="form-group" style="grid-column:1 / span 2;"><label>权限（可多选）</label>${renderPermissionMultiSelect([])}</div>
        </div>
        <div style="margin-top:12px; text-align:right;">
            <button class="btn btn-secondary" onclick="closeModal()">取消</button>
            <button class="btn btn-primary" onclick="saveSystemRoleCreate()"><i class="fas fa-save"></i> 保存</button>
        </div>
    `;
    showModal('新增角色', html);
};

window.saveSystemRoleCreate = async function () {
    const body = {
        role_code: (document.getElementById('sysRoleCode')?.value || '').trim(),
        role_name: (document.getElementById('sysRoleName')?.value || '').trim(),
        role_desc: (document.getElementById('sysRoleDesc')?.value || '').trim(),
        status: (document.getElementById('sysRoleStatusForm')?.value || 'ACTIVE').trim(),
        permission_codes: getSelectedValues('sysRolePerms')
    };
    if (!body.role_code || !body.role_name) {
        showNotification('角色编码和名称不能为空', 'warning');
        return;
    }
    showLoading();
    try {
        await sysApi('/system/roles', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        closeModal();
        showNotification('创建成功', 'success');
        await ensureSystemCaches();
        await window.loadSystemRoles(1);
    } catch (err) {
        showNotification(`创建失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.openSystemRoleEditModal = async function (roleId) {
    await ensureSystemCaches();
    const role = (__sysRoleCache || []).find(x => String(x.role_id || '') === String(roleId || ''));
    if (!role) {
        showNotification('角色不存在，请刷新列表后重试', 'warning');
        return;
    }
    const html = `
        <div class="form-grid">
            <div class="form-group"><label>角色编码</label><input class="form-control" value="${sysEscape(sysText(role.role_code, ''))}" disabled></div>
            <div class="form-group"><label>角色名称 *</label><input id="sysRoleNameEdit" class="form-control" value="${sysEscape(sysText(role.role_name, ''))}"></div>
            <div class="form-group"><label>状态</label><select id="sysRoleStatusEdit" class="form-control"><option value="ACTIVE" ${role.status === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option><option value="DISABLED" ${role.status === 'DISABLED' ? 'selected' : ''}>DISABLED</option></select></div>
            <div class="form-group"><label>描述</label><input id="sysRoleDescEdit" class="form-control" value="${sysEscape(sysText(role.role_desc, ''))}"></div>
            <div class="form-group" style="grid-column:1 / span 2;"><label>权限（可多选）</label>${renderPermissionMultiSelect(role.permission_codes || [])}</div>
        </div>
        <div style="margin-top:12px; text-align:right;">
            <button class="btn btn-secondary" onclick="closeModal()">取消</button>
            <button class="btn btn-primary" onclick="saveSystemRoleEdit('${sysEscape(role.role_id)}')"><i class="fas fa-save"></i> 保存</button>
        </div>
    `;
    showModal('编辑角色', html);
};

window.saveSystemRoleEdit = async function (roleId) {
    const body = {
        role_name: (document.getElementById('sysRoleNameEdit')?.value || '').trim(),
        role_desc: (document.getElementById('sysRoleDescEdit')?.value || '').trim(),
        status: (document.getElementById('sysRoleStatusEdit')?.value || 'ACTIVE').trim(),
        permission_codes: getSelectedValues('sysRolePerms')
    };
    if (!window.confirm('确认保存角色修改吗？')) return;
    showLoading();
    try {
        await sysApi(`/system/roles/${encodeURIComponent(roleId)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        closeModal();
        showNotification('更新成功', 'success');
        await ensureSystemCaches();
        await window.loadSystemRoles(1);
    } catch (err) {
        showNotification(`更新失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.deleteSystemRole = async function (roleId) {
    if (!window.confirm('确认删除该角色吗？')) return;
    showLoading();
    try {
        await sysApi(`/system/roles/${encodeURIComponent(roleId)}`, { method: 'DELETE' });
        showNotification('删除成功', 'success');
        await ensureSystemCaches();
        await window.loadSystemRoles(1);
    } catch (err) {
        showNotification(`删除失败: ${err.message || err}`, 'error');
    } finally {
        hideLoading();
    }
};

window.loadSystemPermissionsPage = async function (container, pageId) {
    if (!pageId) pageId = 'system-permissions';
    if (!ensureSystemAccessOrPrompt('permission.read', '权限查看')) {
        container.innerHTML = '<div class="empty-state"><p>需要登录并具备权限查看权限</p></div>';
        pageContents[pageId] = container.innerHTML;
        return;
    }
    container.innerHTML = `
        <div class="page-header"><h2>权限查看</h2></div>
        <div class="card"><div class="card-body">
            <div class="filter-bar">
                <input id="sysPermKeyword" class="form-control" placeholder="权限编码/名称/分组" onkeyup="if(event.key==='Enter')loadSystemPermissions()">
                <button class="btn btn-secondary" onclick="loadSystemPermissions()"><i class="fas fa-search"></i> 查询</button>
            </div>
            <div id="sysPermList" class="data-list"></div>
        </div></div>
    `;
    pageContents[pageId] = container.innerHTML;
    await window.loadSystemPermissions();
};

window.loadSystemPermissions = async function () {
    const list = document.getElementById('sysPermList');
    if (!list) return;
    list.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const keyword = (document.getElementById('sysPermKeyword')?.value || '').trim();
        const q = keyword ? `?keyword=${encodeURIComponent(keyword)}` : '';
        const data = await sysApi(`/system/permissions${q}`);
        __sysPermCache = Array.isArray(data) ? data : __sysPermCache;
        const items = Array.isArray(data) ? data : [];
        if (!items.length) {
            list.innerHTML = '<div class="empty-state"><p>暂无权限</p></div>';
            return;
        }
        list.innerHTML = `
            <div class="data-table-responsive"><table class="data-table">
                <thead><tr><th>权限编码</th><th>权限名称</th><th>分组</th><th>状态</th><th>描述</th></tr></thead>
                <tbody>
                    ${items.map(row => `
                        <tr>
                            <td>${sysEscape(sysText(row.perm_code, ''))}</td>
                            <td>${sysEscape(sysText(row.perm_name, ''))}</td>
                            <td>${sysEscape(sysText(row.perm_group, ''))}</td>
                            <td>${sysEscape(sysText(row.status, '-'))}</td>
                            <td>${sysEscape(sysText(row.perm_desc, '-'))}</td>
                        </tr>
                    `).join('')}
                </tbody>
            </table></div>
        `;
    } catch (err) {
        list.innerHTML = `<div class="error-state"><p>加载失败: ${sysEscape(err.message || err)}</p></div>`;
    }
};

window.loadSystemAuditLogsPage = async function (container, pageId) {
    if (!pageId) pageId = 'system-audit-logs';
    if (!ensureSystemAccessOrPrompt('audit.read', '审计日志')) {
        container.innerHTML = '<div class="empty-state"><p>需要登录并具备审计日志权限</p></div>';
        pageContents[pageId] = container.innerHTML;
        return;
    }
    container.innerHTML = `
        <div class="page-header"><h2>审计日志</h2></div>
        <div class="card"><div class="card-body">
            <div class="filter-bar">
                <input id="sysAuditKeyword" class="form-control" placeholder="动作/用户名/消息" onkeyup="if(event.key==='Enter')loadSystemAuditLogs(1)">
                <input id="sysAuditAction" class="form-control" placeholder="动作精确匹配，如 auth.login" onkeyup="if(event.key==='Enter')loadSystemAuditLogs(1)">
                <button class="btn btn-secondary" onclick="loadSystemAuditLogs(1)"><i class="fas fa-search"></i> 查询</button>
            </div>
            <div id="sysAuditList" class="data-list"></div>
            <div id="sysAuditPagination" class="pagination" style="margin-top:12px;"></div>
        </div></div>
    `;
    pageContents[pageId] = container.innerHTML;
    await window.loadSystemAuditLogs(1);
};

window.loadSystemAuditLogs = async function (page) {
    const list = document.getElementById('sysAuditList');
    const pager = document.getElementById('sysAuditPagination');
    if (!list) return;
    list.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const params = new URLSearchParams();
        params.set('page', String(page || 1));
        params.set('per_page', '20');
        const keyword = (document.getElementById('sysAuditKeyword')?.value || '').trim();
        const action = (document.getElementById('sysAuditAction')?.value || '').trim();
        if (keyword) params.set('keyword', keyword);
        if (action) params.set('action', action);
        const data = await sysApi(`/system/audit-logs?${params.toString()}`);
        const items = Array.isArray(data?.items) ? data.items : [];
        if (!items.length) {
            list.innerHTML = '<div class="empty-state"><p>暂无审计日志</p></div>';
            if (pager) pager.innerHTML = '';
            return;
        }
        list.innerHTML = `
            <div class="data-table-responsive"><table class="data-table">
                <thead><tr><th>时间</th><th>用户</th><th>动作</th><th>资源</th><th>状态</th><th>消息</th><th>详情</th></tr></thead>
                <tbody>
                    ${items.map(row => `
                        <tr>
                            <td>${sysEscape(sysText(row.created_at, '-'))}</td>
                            <td>${sysEscape(sysText(row.username, row.user_id || '-'))}</td>
                            <td>${sysEscape(sysText(row.action, '-'))}</td>
                            <td>${sysEscape(`${sysText(row.resource_type, '-')}:${sysText(row.resource_id, '-')}`)}</td>
                            <td>${sysEscape(String(row.status_code ?? '-'))}</td>
                            <td>${sysEscape(sysText(row.message, '-'))}</td>
                            <td><button class="btn btn-sm btn-secondary" onclick="openSystemAuditDetail('${encodeURIComponent(formatJson(row.details))}')"><i class="fas fa-eye"></i></button></td>
                        </tr>
                    `).join('')}
                </tbody>
            </table></div>
        `;
        if (pager) {
            const current = Number(data?.page || page || 1);
            const pages = Number(data?.pages || 1);
            pager.innerHTML = `
                <button class="btn btn-secondary" onclick="loadSystemAuditLogs(${current - 1})" ${current <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${current}/${pages} 页，共 ${Number(data?.total || 0)} 条</span>
                ${typeof generatePageButtons === 'function' ? generatePageButtons(current, pages, 'loadSystemAuditLogs') : ''}
                <button class="btn btn-secondary" onclick="loadSystemAuditLogs(${current + 1})" ${current >= pages ? 'disabled' : ''}>下一页</button>
            `;
        }
    } catch (err) {
        list.innerHTML = `<div class="error-state"><p>加载失败: ${sysEscape(err.message || err)}</p></div>`;
        if (pager) pager.innerHTML = '';
    }
};

window.openSystemAuditDetail = function (detailsEncoded) {
    const text = decodeURIComponent(String(detailsEncoded || ''));
    const html = `<pre style="white-space:pre-wrap; word-break:break-all; margin:0;">${sysEscape(text)}</pre>`;
    showModal('审计详情', html);
};

window.loadSystemUserActionLogsPage = async function (container, pageId) {
    if (!pageId) pageId = 'system-user-action-logs';
    if (!ensureSystemAccessOrPrompt('audit.read', '用户操作日志')) {
        container.innerHTML = '<div class="empty-state"><p>需要登录并具备审计日志权限</p></div>';
        pageContents[pageId] = container.innerHTML;
        return;
    }
    container.innerHTML = `
        <div class="page-header"><h2>用户操作日志</h2></div>
        <div class="card"><div class="card-body">
            <div class="filter-bar">
                <input id="sysActionKeyword" class="form-control" placeholder="用户名/动作/路径/消息" onkeyup="if(event.key==='Enter')loadSystemUserActionLogs(1)">
                <input id="sysActionType" class="form-control" placeholder="动作关键字，如 op.post / user.update" onkeyup="if(event.key==='Enter')loadSystemUserActionLogs(1)">
                <input id="sysActionResourceType" class="form-control" placeholder="资源类型，如 datasources / system" onkeyup="if(event.key==='Enter')loadSystemUserActionLogs(1)">
                <button class="btn btn-secondary" onclick="loadSystemUserActionLogs(1)"><i class="fas fa-search"></i> 查询</button>
            </div>
            <div id="sysActionList" class="data-list"></div>
            <div id="sysActionPagination" class="pagination" style="margin-top:12px;"></div>
        </div></div>
    `;
    pageContents[pageId] = container.innerHTML;
    await window.loadSystemUserActionLogs(1);
};

window.loadSystemUserActionLogs = async function (page) {
    const list = document.getElementById('sysActionList');
    const pager = document.getElementById('sysActionPagination');
    if (!list) return;
    list.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const params = new URLSearchParams();
        params.set('page', String(page || 1));
        params.set('per_page', '20');
        const keyword = (document.getElementById('sysActionKeyword')?.value || '').trim();
        const action = (document.getElementById('sysActionType')?.value || '').trim();
        const resourceType = (document.getElementById('sysActionResourceType')?.value || '').trim();
        if (keyword) params.set('keyword', keyword);
        if (action) params.set('action', action);
        if (resourceType) params.set('resource_type', resourceType);
        const data = await sysApi(`/system/user-action-logs?${params.toString()}`);
        const items = Array.isArray(data?.items) ? data.items : [];
        if (!items.length) {
            list.innerHTML = '<div class="empty-state"><p>暂无用户操作日志</p></div>';
            if (pager) pager.innerHTML = '';
            return;
        }
        list.innerHTML = `
            <div class="data-table-responsive"><table class="data-table">
                <thead><tr><th>时间</th><th>用户</th><th>动作</th><th>方法</th><th>路径</th><th>资源</th><th>状态</th><th>消息</th><th>详情</th></tr></thead>
                <tbody>
                    ${items.map(row => `
                        <tr>
                            <td>${sysEscape(sysText(row.created_at, '-'))}</td>
                            <td>${sysEscape(sysText(row.username, row.user_id || '-'))}</td>
                            <td>${sysEscape(sysText(row.action, '-'))}</td>
                            <td>${sysEscape(sysText(row.http_method, '-'))}</td>
                            <td>${sysEscape(sysText(row.request_path, '-'))}</td>
                            <td>${sysEscape(`${sysText(row.resource_type, '-')}:${sysText(row.resource_id, '-')}`)}</td>
                            <td>${sysEscape(String(row.status_code ?? '-'))}</td>
                            <td>${sysEscape(sysText(row.message, '-'))}</td>
                            <td><button class="btn btn-sm btn-secondary" onclick="openSystemAuditDetail('${encodeURIComponent(formatJson(row.details))}')"><i class="fas fa-eye"></i></button></td>
                        </tr>
                    `).join('')}
                </tbody>
            </table></div>
        `;
        if (pager) {
            const current = Number(data?.page || page || 1);
            const pages = Number(data?.pages || 1);
            pager.innerHTML = `
                <button class="btn btn-secondary" onclick="loadSystemUserActionLogs(${current - 1})" ${current <= 1 ? 'disabled' : ''}>上一页</button>
                <span class="page-info">第 ${current}/${pages} 页，共 ${Number(data?.total || 0)} 条</span>
                ${typeof generatePageButtons === 'function' ? generatePageButtons(current, pages, 'loadSystemUserActionLogs') : ''}
                <button class="btn btn-secondary" onclick="loadSystemUserActionLogs(${current + 1})" ${current >= pages ? 'disabled' : ''}>下一页</button>
            `;
        }
    } catch (err) {
        list.innerHTML = `<div class="error-state"><p>加载失败: ${sysEscape(err.message || err)}</p></div>`;
        if (pager) pager.innerHTML = '';
    }
};

window.aiAskAgentPromptOpenDetail = async function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    try {
        const row = await aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}`);
        window.__aiAskState.currentAgentPrompt = row;
        const runtimeCfg = (row?.runtime_config && typeof row.runtime_config === 'object') ? row.runtime_config : {};
        const nextAgents = Array.isArray(runtimeCfg.next_agents) ? runtimeCfg.next_agents : [];
        const runtimePretty = aiAskEsc(JSON.stringify(runtimeCfg, null, 2));
        const nextAgentsPretty = aiAskEsc(JSON.stringify(nextAgents, null, 2));
        const inputSchema = aiAskEsc(JSON.stringify(row.input_schema || {}, null, 2));
        const outputSchema = aiAskEsc(JSON.stringify(row.output_schema || {}, null, 2));
        const guardrail = aiAskEsc(JSON.stringify(row.guardrail || {}, null, 2));
        const tags = aiAskEsc(JSON.stringify(row.tags || [], null, 2));
        const html = `
            <div class="ai-ap-detail">
                <div class="empty-state" style="margin:8px 0 12px 0;">
                    <p>此窗口用于查看与编辑 Agent 配置。模型/温度仅在 .env 维护。</p>
                    <p>这里主要维护 Agent 的提示词、路由与运行参数；Skill 的运行参数请到 Skill 页面维护。</p>
                </div>
                <div class="form-grid">
                    <div class="form-group"><label>Agent编码</label><input id="aiApCode" class="form-control" value="${aiAskEsc(aiAskText(row.agent_code, ''))}" disabled></div>
                    <div class="form-group"><label>Agent名称</label><input id="aiApName" class="form-control" value="${aiAskEsc(aiAskText(row.agent_name, ''))}" disabled></div>
                    <div class="form-group"><label>模块</label><input id="aiApModule" class="form-control" value="${aiAskEsc(aiAskText(row.module_code, ''))}" disabled></div>
                    <div class="form-group"><label>场景</label><input id="aiApScenario" class="form-control" value="${aiAskEsc(aiAskText(row.scenario_code, ''))}" disabled></div>
                    <div class="form-group"><label>模型（仅.env）</label><input id="aiApModel" class="form-control" value="${aiAskEsc(aiAskText(row.llm_model, ''))}" disabled></div>
                    <div class="form-group"><label>输出格式</label>
                        <select id="aiApFormat" class="form-control" disabled>
                            <option value="json" ${String(row.response_format || '').toLowerCase() === 'json' ? 'selected' : ''}>json</option>
                            <option value="markdown" ${String(row.response_format || '').toLowerCase() === 'markdown' ? 'selected' : ''}>markdown</option>
                        </select>
                    </div>
                    <div class="form-group"><label>状态</label>
                        <select id="aiApStatus" class="form-control" disabled>
                            <option value="DRAFT" ${String(row.status || '').toUpperCase() === 'DRAFT' ? 'selected' : ''}>DRAFT</option>
                            <option value="ACTIVE" ${String(row.status || '').toUpperCase() === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option>
                            <option value="INACTIVE" ${String(row.status || '').toUpperCase() === 'INACTIVE' ? 'selected' : ''}>INACTIVE</option>
                            <option value="ARCHIVED" ${String(row.status || '').toUpperCase() === 'ARCHIVED' ? 'selected' : ''}>ARCHIVED</option>
                        </select>
                    </div>
                    <div class="form-group"><label>启用</label>
                        <select id="aiApEnabled" class="form-control" disabled>
                            <option value="true" ${Boolean(row.enabled) ? 'selected' : ''}>true</option>
                            <option value="false" ${!Boolean(row.enabled) ? 'selected' : ''}>false</option>
                        </select>
                    </div>
                </div>
                <div class="form-group"><label>说明</label><textarea id="aiApDesc" class="form-control" style="min-height:72px;" disabled>${aiAskEsc(aiAskText(row.description, ''))}</textarea></div>
                <div class="form-group"><label>System Prompt</label><textarea id="aiApSystem" class="form-control" style="min-height:120px;" disabled>${aiAskEsc(aiAskText(row.prompt_system, ''))}</textarea></div>
                <div class="form-group"><label>User Prompt模板</label><textarea id="aiApUserTpl" class="form-control" style="min-height:140px;" disabled>${aiAskEsc(aiAskText(row.prompt_user_template, ''))}</textarea></div>
                <div class="form-grid">
                    <div class="form-group"><label>Input Schema(JSON)</label><textarea id="aiApInSchema" class="form-control" style="min-height:120px;" disabled>${inputSchema}</textarea></div>
                    <div class="form-group"><label>Output Schema(JSON)</label><textarea id="aiApOutSchema" class="form-control" style="min-height:120px;" disabled>${outputSchema}</textarea></div>
                </div>
                <div class="form-grid">
                    <div class="form-group"><label>Guardrail(JSON)</label><textarea id="aiApGuardrail" class="form-control" style="min-height:100px;" disabled>${guardrail}</textarea></div>
                    <div class="form-group"><label>Tags(JSON)</label><textarea id="aiApTags" class="form-control" style="min-height:100px;" disabled>${tags}</textarea></div>
                </div>
                <div class="form-grid">
                    <div class="form-group"><label>下一跳路由 next_agents</label><textarea class="form-control" style="min-height:100px;" disabled>${nextAgentsPretty}</textarea></div>
                    <div class="form-group"><label>运行参数 runtime_config（可编辑）</label><textarea id="aiApRuntimeCfg" class="form-control" style="min-height:100px;">${runtimePretty}</textarea></div>
                </div>
                <div class="btn-group" style="margin-top:10px;">
                    <button class="btn btn-primary" onclick="aiAskAgentPromptSave('${aiAskEsc(ref)}')">保存</button>
                    <button class="btn btn-secondary" onclick="aiAskAgentPromptOpenPublish('${aiAskEsc(ref)}')">发布/回滚</button>
                    <button class="btn btn-secondary" onclick="aiAskAgentPromptOpenTester('${aiAskEsc(ref)}')">测试</button>
                    <button class="btn btn-secondary" onclick="aiAskAgentPromptOpenLogs('${aiAskEsc(ref)}')">日志</button>
                </div>
            </div>
        `;
        showModal('Agent与Prompt - 配置详情', html);
    } catch (err) {
        showNotification(`加载详情失败: ${err.message || err}`, 'error');
    }
};

window.aiAskAgentPromptSave = async function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    let runtime = {};
    let inSchema = {};
    let outSchema = {};
    let guardrail = {};
    let tags = [];
    try {
        inSchema = JSON.parse(String(document.getElementById('aiApInSchema')?.value || '{}'));
        outSchema = JSON.parse(String(document.getElementById('aiApOutSchema')?.value || '{}'));
        guardrail = JSON.parse(String(document.getElementById('aiApGuardrail')?.value || '{}'));
        tags = JSON.parse(String(document.getElementById('aiApTags')?.value || '[]'));
        runtime = JSON.parse(String(document.getElementById('aiApRuntimeCfg')?.value || '{}'));
    } catch (err) {
        showNotification('JSON格式不正确，请检查 Schema/Guardrail/Tags', 'error');
        return;
    }
    if (!runtime || typeof runtime !== 'object' || Array.isArray(runtime)) {
        showNotification('运行参数必须是 JSON 对象', 'error');
        return;
    }
    delete runtime.temperature;
    delete runtime.model;
    const payload = {
        agent_name: String(document.getElementById('aiApName')?.value || '').trim(),
        module_code: String(document.getElementById('aiApModule')?.value || '').trim(),
        scenario_code: String(document.getElementById('aiApScenario')?.value || '').trim(),
        response_format: String(document.getElementById('aiApFormat')?.value || 'json').trim(),
        status: String(document.getElementById('aiApStatus')?.value || 'DRAFT').trim(),
        enabled: String(document.getElementById('aiApEnabled')?.value || 'true').trim() === 'true',
        description: String(document.getElementById('aiApDesc')?.value || '').trim(),
        prompt_system: String(document.getElementById('aiApSystem')?.value || '').trim(),
        prompt_user_template: String(document.getElementById('aiApUserTpl')?.value || '').trim(),
        runtime_config: runtime,
        input_schema: inSchema,
        output_schema: outSchema,
        guardrail: guardrail,
        tags: Array.isArray(tags) ? tags : []
    };
    try {
        await aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        showNotification('保存成功', 'success');
        const tabPane = document.getElementById('tab-ai-ask-agent-prompts');
        if (tabPane) await window.loadAiAskAgentPromptsPage(tabPane, 'ai-ask-agent-prompts');
        await window.aiAskAgentPromptOpenDetail(ref);
    } catch (err) {
        showNotification(`保存失败: ${err.message || err}`, 'error');
    }
};

window.aiAskAgentPromptOpenPublish = function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    const html = `
        <div class="form-group">
            <label>操作</label>
            <select id="aiApPublishAction" class="form-control">
                <option value="PUBLISH">PUBLISH（发布当前版本）</option>
                <option value="ROLLBACK">ROLLBACK（回滚）</option>
            </select>
        </div>
        <div class="form-group">
            <label>回滚版本（仅ROLLBACK使用，可空）</label>
            <input id="aiApRollbackVersion" class="form-control" placeholder="如: 3"/>
        </div>
        <div class="form-group">
            <label>备注</label>
            <input id="aiApPublishNotes" class="form-control" placeholder="发布说明"/>
        </div>
        <button class="btn btn-primary" onclick="aiAskAgentPromptDoPublish('${aiAskEsc(ref)}')">确认执行</button>
    `;
    showModal('Agent与Prompt - 发布/回滚', html);
};

window.aiAskAgentPromptDoPublish = async function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    const action = String(document.getElementById('aiApPublishAction')?.value || 'PUBLISH').trim();
    const rv = String(document.getElementById('aiApRollbackVersion')?.value || '').trim();
    const notes = String(document.getElementById('aiApPublishNotes')?.value || '').trim();
    const payload = { action, notes };
    if (rv) payload.rollback_version = Number(rv);
    try {
        await aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}/publish`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        showNotification('发布/回滚成功', 'success');
        const tabPane = document.getElementById('tab-ai-ask-agent-prompts');
        if (tabPane) await window.loadAiAskAgentPromptsPage(tabPane, 'ai-ask-agent-prompts');
        closeModal();
    } catch (err) {
        showNotification(`发布失败: ${err.message || err}`, 'error');
    }
};

window.aiAskAgentPromptOpenTester = function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    const html = `
        <div class="form-group">
            <label>测试输入</label>
            <textarea id="aiApTestInput" class="form-control" style="min-height:140px;" placeholder="输入测试问题或上下文"></textarea>
        </div>
        <div class="form-grid">
            <div class="form-group"><label>source_id（可选）</label><input id="aiApTestSourceId" class="form-control" placeholder="DS-xxxx"/></div>
            <div class="form-group"><label>max_tokens（可选）</label><input id="aiApTestMaxTokens" class="form-control" placeholder="6400"/></div>
        </div>
        <button class="btn btn-primary" onclick="aiAskAgentPromptDoTest('${aiAskEsc(ref)}')">开始测试</button>
        <div id="aiApTestResult" style="margin-top:10px;"></div>
    `;
    showModal('Agent与Prompt - 在线测试', html);
};

window.aiAskAgentPromptDoTest = async function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    const inputText = String(document.getElementById('aiApTestInput')?.value || '').trim();
    const sourceId = String(document.getElementById('aiApTestSourceId')?.value || '').trim();
    const maxTokens = String(document.getElementById('aiApTestMaxTokens')?.value || '').trim();
    if (!inputText) {
        showNotification('请先输入测试内容', 'warning');
        return;
    }
    const payload = { input_text: inputText };
    if (sourceId) payload.source_id = sourceId;
    if (maxTokens) payload.max_tokens = Number(maxTokens);
    const resultEl = document.getElementById('aiApTestResult');
    if (resultEl) resultEl.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 测试中...</div>';
    try {
        const data = await aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}/test`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const test = data?.test || {};
        const invoke = data?.invoke || {};
        const outputObj = test.output || {};
        const outputPretty = aiAskEsc(JSON.stringify(outputObj, null, 2));
        const outputText = aiAskEsc(aiAskText(test.output_text, ''));
        if (resultEl) {
            resultEl.innerHTML = `
                <div class="ai-ap-test-meta">
                    <div><strong>状态:</strong> ${aiAskEsc(aiAskText(test.status, '-'))}</div>
                    <div><strong>模型:</strong> ${aiAskEsc(aiAskText(test.llm_model, '-'))}</div>
                    <div><strong>Token(入/出):</strong> ${aiAskEsc(aiAskText(test.tokens_input, '0'))}/${aiAskEsc(aiAskText(test.tokens_output, '0'))}</div>
                    <div><strong>耗时(ms):</strong> ${aiAskEsc(aiAskText(test.latency_ms, '0'))}</div>
                    <div><strong>错误:</strong> ${aiAskEsc(aiAskText(test.error_message, '-'))}</div>
                    <div><strong>调用ID:</strong> ${aiAskEsc(aiAskText(invoke.invoke_id, '-'))}</div>
                </div>
                <div class="form-grid">
                    <div class="form-group">
                        <label>输出文本</label>
                        <pre class="ai-ask-json-pre">${outputText}</pre>
                    </div>
                    <div class="form-group">
                        <label>输出JSON</label>
                        <pre class="ai-ask-json-pre">${outputPretty}</pre>
                    </div>
                </div>
            `;
        }
    } catch (err) {
        if (resultEl) resultEl.innerHTML = `<div class="empty-state"><p>测试失败: ${aiAskEsc(err.message || err)}</p></div>`;
    }
};

window.aiAskAgentPromptOpenLogs = async function (assetRef) {
    const ref = String(assetRef || '').trim();
    if (!ref) return;
    try {
        const [pubRows, testRows, invRows] = await Promise.all([
            aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}/publish-records?page=1&per_page=10`),
            aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}/test-logs?page=1&per_page=10`),
            aiAskApi(`/ai-ask/agent-prompts/${encodeURIComponent(ref)}/invocation-logs?page=1&per_page=10`),
        ]);
        const pubs = Array.isArray(pubRows?.items) ? pubRows.items : [];
        const tests = Array.isArray(testRows?.items) ? testRows.items : [];
        const invs = Array.isArray(invRows?.items) ? invRows.items : [];
        const html = `
            <div class="section-header"><h3>发布记录</h3></div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead><tr><th>时间</th><th>动作</th><th>版本</th><th>状态</th><th>备注</th></tr></thead>
                    <tbody>
                        ${pubs.map((x) => `<tr><td>${aiAskEsc(aiAskText(x.created_at, '-'))}</td><td>${aiAskEsc(aiAskText(x.action, '-'))}</td><td>${aiAskEsc(aiAskText(x.version_no, '-'))}</td><td>${aiAskEsc(aiAskText(x.status, '-'))}</td><td>${aiAskEsc(aiAskText(x.notes, '-'))}</td></tr>`).join('') || '<tr><td colspan="5" class="text-center">暂无记录</td></tr>'}
                    </tbody>
                </table>
            </div>
            <div class="section-header" style="margin-top:8px;"><h3>测试记录</h3></div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead><tr><th>时间</th><th>状态</th><th>模型</th><th>Token(入/出)</th><th>耗时(ms)</th><th>错误</th></tr></thead>
                    <tbody>
                        ${tests.map((x) => `<tr><td>${aiAskEsc(aiAskText(x.created_at, '-'))}</td><td>${aiAskEsc(aiAskText(x.status, '-'))}</td><td>${aiAskEsc(aiAskText(x.llm_model, '-'))}</td><td>${aiAskEsc(aiAskText(x.tokens_input, '0'))}/${aiAskEsc(aiAskText(x.tokens_output, '0'))}</td><td>${aiAskEsc(aiAskText(x.latency_ms, '0'))}</td><td>${aiAskEsc(aiAskText(x.error_message, '-'))}</td></tr>`).join('') || '<tr><td colspan="6" class="text-center">暂无记录</td></tr>'}
                    </tbody>
                </table>
            </div>
            <div class="section-header" style="margin-top:8px;"><h3>调用日志</h3></div>
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead><tr><th>时间</th><th>状态</th><th>场景</th><th>模型</th><th>Token(入/出)</th><th>耗时(ms)</th></tr></thead>
                    <tbody>
                        ${invs.map((x) => `<tr><td>${aiAskEsc(aiAskText(x.created_at, '-'))}</td><td>${aiAskEsc(aiAskText(x.status, '-'))}</td><td>${aiAskEsc(aiAskText(x.scene_code, '-'))}</td><td>${aiAskEsc(aiAskText(x.llm_model, '-'))}</td><td>${aiAskEsc(aiAskText(x.tokens_input, '0'))}/${aiAskEsc(aiAskText(x.tokens_output, '0'))}</td><td>${aiAskEsc(aiAskText(x.latency_ms, '0'))}</td></tr>`).join('') || '<tr><td colspan="6" class="text-center">暂无记录</td></tr>'}
                    </tbody>
                </table>
            </div>
        `;
        showModal('Agent与Prompt - 发布/测试/调用日志', html);
    } catch (err) {
        showNotification(`加载日志失败: ${err.message || err}`, 'error');
    }
};

window.aiAskAgentPromptsRefresh = async function () {
    const tabPane = document.getElementById('tab-ai-ask-agent-prompts');
    if (tabPane && typeof window.loadAiAskAgentPromptsPage === 'function') {
        await window.loadAiAskAgentPromptsPage(tabPane, 'ai-ask-agent-prompts');
    }
};

window.aiAskSkillOpenDetail = async function (skillRef) {
    const ref = String(skillRef || '').trim();
    if (!ref) return;
    try {
        const row = await aiAskApi(`/ai-ask/skills/${encodeURIComponent(ref)}`);
        const steps = Array.isArray(row?.steps) ? row.steps : [];
        const html = `
            <div class="ai-ap-detail">
                <div class="form-grid">
                    <div class="form-group"><label>Skill编码</label><input class="form-control" value="${aiAskEsc(aiAskText(row.skill_code, '-'))}" disabled></div>
                    <div class="form-group"><label>Skill名称</label><input class="form-control" value="${aiAskEsc(aiAskText(row.skill_name, '-'))}" disabled></div>
                    <div class="form-group"><label>状态</label><input class="form-control" value="${aiAskEsc(aiAskText(row.status, '-'))}" disabled></div>
                    <div class="form-group"><label>版本</label><input class="form-control" value="${aiAskEsc(aiAskText(row.version_no, '1'))}" disabled></div>
                </div>
                <div class="form-group"><label>说明</label><textarea class="form-control" style="min-height:72px;" disabled>${aiAskEsc(aiAskText(row.description, ''))}</textarea></div>
                <div class="form-group"><label>routing_keywords(JSON)</label><pre class="ai-ask-json-pre">${aiAskEsc(JSON.stringify(row.routing_keywords || [], null, 2))}</pre></div>
                <div class="form-group"><label>runtime_config(JSON)</label><pre class="ai-ask-json-pre">${aiAskEsc(JSON.stringify(row.runtime_config || {}, null, 2))}</pre></div>
                <div class="form-group"><label>output_contract(JSON)</label><pre class="ai-ask-json-pre">${aiAskEsc(JSON.stringify(row.output_contract || {}, null, 2))}</pre></div>
                <div class="section-header" style="margin-top:8px;"><h3>步骤列表</h3></div>
                <div class="data-table-responsive">
                    <table class="data-table">
                        <thead><tr><th>顺序</th><th>步骤编码</th><th>步骤名</th><th>类型</th><th>状态</th><th>超时</th><th>重试</th></tr></thead>
                        <tbody>
                            ${steps.map((s) => `
                                <tr>
                                    <td>${aiAskEsc(aiAskText(s.step_order, '0'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.step_code, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.step_name, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.step_type, '-'))}</td>
                                    <td>${s.enabled ? '启用' : '停用'}</td>
                                    <td>${aiAskEsc(aiAskText(s.timeout_sec, '-'))}</td>
                                    <td>${aiAskEsc(aiAskText(s.retry_count, '-'))}</td>
                                </tr>
                            `).join('') || '<tr><td colspan="7" class="text-center">暂无步骤</td></tr>'}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
        showModal('Skill详情', html);
    } catch (err) {
        showNotification(`加载Skill详情失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillOpenEdit = async function (skillRef) {
    const ref = String(skillRef || '').trim();
    if (!ref) return;
    try {
        const row = await aiAskApi(`/ai-ask/skills/${encodeURIComponent(ref)}`);
        const html = `
            <div class="ai-ap-detail">
                <div class="form-grid">
                    <div class="form-group"><label>Skill编码</label><input id="aiSkillCode" class="form-control" value="${aiAskEsc(aiAskText(row.skill_code, ''))}" disabled></div>
                    <div class="form-group"><label>Skill名称</label><input id="aiSkillName" class="form-control" value="${aiAskEsc(aiAskText(row.skill_name, ''))}"></div>
                    <div class="form-group"><label>状态</label>
                        <select id="aiSkillStatus" class="form-control">
                            <option value="ACTIVE" ${String(row.status || '').toUpperCase() === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option>
                            <option value="DRAFT" ${String(row.status || '').toUpperCase() === 'DRAFT' ? 'selected' : ''}>DRAFT</option>
                            <option value="INACTIVE" ${String(row.status || '').toUpperCase() === 'INACTIVE' ? 'selected' : ''}>INACTIVE</option>
                        </select>
                    </div>
                </div>
                <div class="form-group"><label>说明</label><textarea id="aiSkillDesc" class="form-control" style="min-height:72px;">${aiAskEsc(aiAskText(row.description, ''))}</textarea></div>
                <div class="form-group"><label>routing_keywords(JSON数组)</label><textarea id="aiSkillRouting" class="form-control" style="min-height:100px;">${aiAskEsc(JSON.stringify(row.routing_keywords || [], null, 2))}</textarea></div>
                <div class="form-group"><label>runtime_config(JSON对象)</label><textarea id="aiSkillRuntime" class="form-control" style="min-height:120px;">${aiAskEsc(JSON.stringify(row.runtime_config || {}, null, 2))}</textarea></div>
                <div class="form-group"><label>output_contract(JSON对象/数组)</label><textarea id="aiSkillOutput" class="form-control" style="min-height:120px;">${aiAskEsc(JSON.stringify(row.output_contract || {}, null, 2))}</textarea></div>
                <div class="btn-group" style="margin-top:10px;">
                    <button class="btn btn-primary" onclick="aiAskSkillSave('${aiAskEsc(ref)}')">保存</button>
                </div>
            </div>
        `;
        showModal('编辑Skill', html);
    } catch (err) {
        showNotification(`加载Skill失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillSave = async function (skillRef) {
    const ref = String(skillRef || '').trim();
    if (!ref) return;
    let routingKeywords = [];
    let runtimeConfig = {};
    let outputContract = {};
    try {
        routingKeywords = JSON.parse(String(document.getElementById('aiSkillRouting')?.value || '[]'));
        runtimeConfig = JSON.parse(String(document.getElementById('aiSkillRuntime')?.value || '{}'));
        outputContract = JSON.parse(String(document.getElementById('aiSkillOutput')?.value || '{}'));
    } catch (err) {
        showNotification('JSON格式不正确，请检查 routing/runtime/output', 'error');
        return;
    }
    if (!Array.isArray(routingKeywords)) {
        showNotification('routing_keywords 必须为数组', 'error');
        return;
    }
    if (!runtimeConfig || typeof runtimeConfig !== 'object' || Array.isArray(runtimeConfig)) {
        showNotification('runtime_config 必须为对象', 'error');
        return;
    }
    const payload = {
        skill_name: String(document.getElementById('aiSkillName')?.value || '').trim(),
        description: String(document.getElementById('aiSkillDesc')?.value || '').trim(),
        status: String(document.getElementById('aiSkillStatus')?.value || 'DRAFT').trim(),
        routing_keywords: routingKeywords,
        runtime_config: runtimeConfig,
        output_contract: outputContract,
    };
    try {
        await aiAskApi(`/ai-ask/skills/${encodeURIComponent(ref)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        showNotification('Skill保存成功', 'success');
        await window.aiAskAgentPromptsRefresh();
        await window.aiAskSkillOpenEdit(ref);
    } catch (err) {
        showNotification(`Skill保存失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillOpenSteps = async function (skillRef) {
    const ref = String(skillRef || '').trim();
    if (!ref) return;
    try {
        const steps = await aiAskApi(`/ai-ask/skills/${encodeURIComponent(ref)}/steps`);
        const rows = Array.isArray(steps) ? steps : [];
        const html = `
            <div class="ai-ap-detail">
                <div class="empty-state" style="margin:8px 0 10px 0;"><p>可按步骤单独配置 timeout/retry/runtime_config。Step参数优先于Skill参数。</p></div>
                ${rows.map((s, idx) => {
                    const token = `aiSkillStep_${idx}`;
                    return `
                        <div class="card" style="margin:8px 0;"><div class="card-body">
                            <div class="form-grid">
                                <div class="form-group"><label>步骤编码</label><input class="form-control" value="${aiAskEsc(aiAskText(s.step_code, ''))}" disabled></div>
                                <div class="form-group"><label>步骤名称</label><input id="${token}_name" class="form-control" value="${aiAskEsc(aiAskText(s.step_name, ''))}"></div>
                                <div class="form-group"><label>顺序</label><input id="${token}_order" type="number" class="form-control" value="${aiAskEsc(aiAskText(s.step_order, '100'))}"></div>
                                <div class="form-group"><label>是否启用</label>
                                    <select id="${token}_enabled" class="form-control">
                                        <option value="true" ${s.enabled ? 'selected' : ''}>true</option>
                                        <option value="false" ${!s.enabled ? 'selected' : ''}>false</option>
                                    </select>
                                </div>
                                <div class="form-group"><label>timeout_sec</label><input id="${token}_timeout" type="number" class="form-control" value="${aiAskEsc(aiAskText(s.timeout_sec, '120'))}"></div>
                                <div class="form-group"><label>retry_count</label><input id="${token}_retry" type="number" class="form-control" value="${aiAskEsc(aiAskText(s.retry_count, '1'))}"></div>
                            </div>
                            <div class="form-group"><label>runtime_config(JSON对象)</label><textarea id="${token}_runtime" class="form-control" style="min-height:100px;">${aiAskEsc(JSON.stringify(s.runtime_config || {}, null, 2))}</textarea></div>
                            <button class="btn btn-primary btn-sm" onclick="aiAskSkillSaveStep('${aiAskEsc(ref)}','${aiAskEsc(aiAskText(s.step_code, ''))}','${token}')">保存该步骤</button>
                        </div></div>
                    `;
                }).join('') || '<div class="empty-state"><p>暂无步骤配置</p></div>'}
            </div>
        `;
        showModal('Skill步骤配置', html);
    } catch (err) {
        showNotification(`加载步骤失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillSaveStep = async function (skillRef, stepCode, token) {
    const ref = String(skillRef || '').trim();
    const sc = String(stepCode || '').trim();
    const tk = String(token || '').trim();
    if (!ref || !sc || !tk) return;
    let runtimeConfig = {};
    try {
        runtimeConfig = JSON.parse(String(document.getElementById(`${tk}_runtime`)?.value || '{}'));
    } catch (err) {
        showNotification('步骤 runtime_config JSON格式不正确', 'error');
        return;
    }
    if (!runtimeConfig || typeof runtimeConfig !== 'object' || Array.isArray(runtimeConfig)) {
        showNotification('步骤 runtime_config 必须为对象', 'error');
        return;
    }
    const payload = {
        step_name: String(document.getElementById(`${tk}_name`)?.value || '').trim(),
        step_order: Number(document.getElementById(`${tk}_order`)?.value || 100),
        enabled: String(document.getElementById(`${tk}_enabled`)?.value || 'true') === 'true',
        timeout_sec: Number(document.getElementById(`${tk}_timeout`)?.value || 120),
        retry_count: Number(document.getElementById(`${tk}_retry`)?.value || 1),
        runtime_config: runtimeConfig,
    };
    try {
        await aiAskApi(`/ai-ask/skills/${encodeURIComponent(ref)}/steps/${encodeURIComponent(sc)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        showNotification(`步骤 ${sc} 保存成功`, 'success');
        await window.aiAskAgentPromptsRefresh();
    } catch (err) {
        showNotification(`保存步骤失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillBindingOpenEdit = async function (skillRef) {
    const ref = String(skillRef || '').trim();
    if (!ref) return;
    try {
        const [bindings, providers] = await Promise.all([
            aiAskApi(`/ai-ask/skill-bindings?skill_code=${encodeURIComponent(ref)}`),
            aiAskApi('/ai-ask/providers'),
        ]);
        const row = (Array.isArray(bindings) && bindings.length > 0) ? bindings[0] : {};
        const providerRows = Array.isArray(providers) ? providers : [];
        const providerOptions = providerRows.map((p) => {
            const code = aiAskText(p.provider_code, '');
            return `<option value="${aiAskEsc(code)}" ${String(row.provider_code || '') === code ? 'selected' : ''}>${aiAskEsc(code)}</option>`;
        }).join('');
        const html = `
            <div class="ai-ap-detail">
                <div class="form-grid">
                    <div class="form-group"><label>Skill编码</label><input class="form-control" value="${aiAskEsc(ref)}" disabled></div>
                    <div class="form-group"><label>Provider</label><select id="aiSkillBindingProvider" class="form-control">${providerOptions || '<option value="local">local</option>'}</select></div>
                    <div class="form-group"><label>状态</label>
                        <select id="aiSkillBindingStatus" class="form-control">
                            <option value="DRAFT" ${String(row.status || '').toUpperCase() === 'DRAFT' ? 'selected' : ''}>DRAFT</option>
                            <option value="ACTIVE" ${String(row.status || '').toUpperCase() === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option>
                            <option value="INACTIVE" ${String(row.status || '').toUpperCase() === 'INACTIVE' ? 'selected' : ''}>INACTIVE</option>
                        </select>
                    </div>
                    <div class="form-group"><label>默认绑定</label>
                        <select id="aiSkillBindingDefault" class="form-control">
                            <option value="true" ${Boolean(row.is_default) ? 'selected' : ''}>true</option>
                            <option value="false" ${!Boolean(row.is_default) ? 'selected' : ''}>false</option>
                        </select>
                    </div>
                </div>
                <div class="form-grid">
                    <div class="form-group"><label>remote_app_id</label><input id="aiSkillBindingAppId" class="form-control" value="${aiAskEsc(aiAskText(row.remote_app_id, ''))}"></div>
                    <div class="form-group"><label>remote_flow_id</label><input id="aiSkillBindingFlowId" class="form-control" value="${aiAskEsc(aiAskText(row.remote_flow_id, ''))}"></div>
                </div>
                <div class="form-group"><label>request_template(JSON对象)</label><textarea id="aiSkillBindingReqTpl" class="form-control" style="min-height:100px;">${aiAskEsc(JSON.stringify(row.request_template || {}, null, 2))}</textarea></div>
                <div class="form-group"><label>response_mapping(JSON对象)</label><textarea id="aiSkillBindingRespMap" class="form-control" style="min-height:100px;">${aiAskEsc(JSON.stringify(row.response_mapping || {}, null, 2))}</textarea></div>
                <div class="btn-group" style="margin-top:10px;">
                    <button class="btn btn-primary" onclick="aiAskSkillBindingSave('${aiAskEsc(ref)}')">保存绑定</button>
                    <button class="btn btn-secondary" onclick="aiAskSkillBindingPublish('${aiAskEsc(ref)}','PUBLISH')">发布</button>
                    <button class="btn btn-secondary" onclick="aiAskSkillBindingPublish('${aiAskEsc(ref)}','ROLLBACK')">回滚</button>
                </div>
            </div>
        `;
        showModal('Skill执行引擎绑定', html);
    } catch (err) {
        showNotification(`加载Skill绑定失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillBindingSave = async function (skillRef) {
    const ref = String(skillRef || '').trim();
    if (!ref) return;
    let reqTpl = {};
    let respMap = {};
    try {
        reqTpl = JSON.parse(String(document.getElementById('aiSkillBindingReqTpl')?.value || '{}'));
        respMap = JSON.parse(String(document.getElementById('aiSkillBindingRespMap')?.value || '{}'));
    } catch (err) {
        showNotification('request_template/response_mapping JSON格式不正确', 'error');
        return;
    }
    const payload = {
        provider_code: String(document.getElementById('aiSkillBindingProvider')?.value || 'local').trim(),
        status: String(document.getElementById('aiSkillBindingStatus')?.value || 'DRAFT').trim(),
        is_default: String(document.getElementById('aiSkillBindingDefault')?.value || 'true') === 'true',
        remote_app_id: String(document.getElementById('aiSkillBindingAppId')?.value || '').trim(),
        remote_flow_id: String(document.getElementById('aiSkillBindingFlowId')?.value || '').trim(),
        request_template: reqTpl,
        response_mapping: respMap,
    };
    try {
        await aiAskApi(`/ai-ask/skill-bindings/${encodeURIComponent(ref)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        showNotification('Skill绑定保存成功', 'success');
        await window.aiAskAgentPromptsRefresh();
    } catch (err) {
        showNotification(`Skill绑定保存失败: ${err.message || err}`, 'error');
    }
};

window.aiAskSkillBindingPublish = async function (skillRef, action) {
    const ref = String(skillRef || '').trim();
    const act = String(action || 'PUBLISH').trim().toUpperCase();
    if (!ref) return;
    try {
        await aiAskApi(`/ai-ask/skill-bindings/${encodeURIComponent(ref)}/publish`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: act }),
        });
        showNotification(`Skill绑定${act}成功`, 'success');
        await window.aiAskAgentPromptsRefresh();
    } catch (err) {
        showNotification(`Skill绑定${act}失败: ${err.message || err}`, 'error');
    }
};

window.aiAskProviderOpenEdit = async function (providerRef) {
    const ref = String(providerRef || '').trim();
    if (!ref) return;
    try {
        const rows = await aiAskApi('/ai-ask/providers');
        const row = (Array.isArray(rows) ? rows : []).find((x) => String(x.provider_code || '') === ref);
        if (!row) throw new Error('Provider not found');
        const html = `
            <div class="ai-ap-detail">
                <div class="form-grid">
                    <div class="form-group"><label>Provider编码</label><input class="form-control" value="${aiAskEsc(aiAskText(row.provider_code, ''))}" disabled></div>
                    <div class="form-group"><label>Provider名称</label><input id="aiProviderName" class="form-control" value="${aiAskEsc(aiAskText(row.provider_name, ''))}"></div>
                    <div class="form-group"><label>认证类型</label>
                        <select id="aiProviderAuthType" class="form-control">
                            <option value="none" ${String(row.auth_type || '').toLowerCase() === 'none' ? 'selected' : ''}>none</option>
                            <option value="bearer" ${String(row.auth_type || '').toLowerCase() === 'bearer' ? 'selected' : ''}>bearer</option>
                            <option value="api_key" ${String(row.auth_type || '').toLowerCase() === 'api_key' ? 'selected' : ''}>api_key</option>
                        </select>
                    </div>
                    <div class="form-group"><label>启用</label>
                        <select id="aiProviderEnabled" class="form-control">
                            <option value="true" ${Boolean(row.enabled) ? 'selected' : ''}>true</option>
                            <option value="false" ${!Boolean(row.enabled) ? 'selected' : ''}>false</option>
                        </select>
                    </div>
                    <div class="form-group"><label>timeout_sec</label><input id="aiProviderTimeout" type="number" class="form-control" value="${aiAskEsc(aiAskText(row.timeout_sec, '120'))}"></div>
                    <div class="form-group"><label>retry_count</label><input id="aiProviderRetry" type="number" class="form-control" value="${aiAskEsc(aiAskText(row.retry_count, '1'))}"></div>
                </div>
                <div class="form-group"><label>endpoint</label><input id="aiProviderEndpoint" class="form-control" value="${aiAskEsc(aiAskText(row.endpoint, ''))}"></div>
                <div class="form-group"><label>auth_secret_ref</label><input id="aiProviderSecretRef" class="form-control" value="${aiAskEsc(aiAskText(row.auth_secret_ref, ''))}"></div>
                <div class="form-group"><label>extra_config(JSON对象)</label><textarea id="aiProviderExtraCfg" class="form-control" style="min-height:100px;">${aiAskEsc(JSON.stringify(row.extra_config || {}, null, 2))}</textarea></div>
                <div class="btn-group" style="margin-top:10px;">
                    <button class="btn btn-primary" onclick="aiAskProviderSave('${aiAskEsc(ref)}')">保存Provider</button>
                    <button class="btn btn-secondary" onclick="aiAskProviderTest('${aiAskEsc(ref)}')">连通性测试</button>
                </div>
            </div>
        `;
        showModal('编辑Provider', html);
    } catch (err) {
        showNotification(`加载Provider失败: ${err.message || err}`, 'error');
    }
};

window.aiAskProviderSave = async function (providerRef) {
    const ref = String(providerRef || '').trim();
    if (!ref) return;
    let extraConfig = {};
    try {
        extraConfig = JSON.parse(String(document.getElementById('aiProviderExtraCfg')?.value || '{}'));
    } catch (err) {
        showNotification('extra_config JSON格式不正确', 'error');
        return;
    }
    const payload = {
        provider_name: String(document.getElementById('aiProviderName')?.value || '').trim(),
        endpoint: String(document.getElementById('aiProviderEndpoint')?.value || '').trim(),
        auth_type: String(document.getElementById('aiProviderAuthType')?.value || 'none').trim(),
        auth_secret_ref: String(document.getElementById('aiProviderSecretRef')?.value || '').trim(),
        enabled: String(document.getElementById('aiProviderEnabled')?.value || 'true') === 'true',
        timeout_sec: Number(document.getElementById('aiProviderTimeout')?.value || 120),
        retry_count: Number(document.getElementById('aiProviderRetry')?.value || 1),
        extra_config: extraConfig,
    };
    try {
        await aiAskApi(`/ai-ask/providers/${encodeURIComponent(ref)}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        showNotification('Provider保存成功', 'success');
        await window.aiAskAgentPromptsRefresh();
    } catch (err) {
        showNotification(`Provider保存失败: ${err.message || err}`, 'error');
    }
};

window.aiAskProviderTest = async function (providerRef) {
    const ref = String(providerRef || '').trim();
    if (!ref) return;
    try {
        const payload = {
            ask_text: 'ping',
            analysis_type: 'general',
            skill_code: 'general',
        };
        const data = await aiAskApi(`/ai-ask/providers/${encodeURIComponent(ref)}/test`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const html = `
            <div class="ai-ap-detail">
                <div><strong>Provider:</strong> ${aiAskEsc(aiAskText(data.provider_code, '-'))}</div>
                <div><strong>状态:</strong> ${aiAskEsc(aiAskText(data.status, '-'))}</div>
                <div><strong>耗时:</strong> ${aiAskEsc(aiAskText(data.latency_ms, '0'))} ms</div>
                <div><strong>摘要:</strong> ${aiAskEsc(aiAskText(data.summary, '-'))}</div>
            </div>
        `;
        showModal('Provider测试结果', html);
        showNotification('Provider测试完成', 'success');
    } catch (err) {
        showNotification(`Provider测试失败: ${err.message || err}`, 'error');
    }
};

window.loadAiAskAgentPromptsPage = async function (container, pageId) {
    if (!pageId) pageId = 'ai-ask-agent-prompts';
    const moduleValue = String(document.getElementById('aiApModuleFilter')?.value || '').trim();
    const statusValue = String(document.getElementById('aiApStatusFilter')?.value || '').trim();
    const keywordValue = String(document.getElementById('aiApKeyword')?.value || '').trim();
    container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';
    try {
        const inv = await aiAskApi('/ai-ask/agent-prompts/inventory');
        window.__aiAskState.agentPromptInventory = inv;
        const providers = await aiAskApi('/ai-ask/providers');
        const providerRows = Array.isArray(providers) ? providers : [];
        window.__aiAskState.agentProviders = providerRows;
        const bindings = await aiAskApi('/ai-ask/skill-bindings');
        const bindingRows = Array.isArray(bindings) ? bindings : [];
        window.__aiAskState.skillBindings = bindingRows;

        const params = new URLSearchParams();
        params.set('page', '1');
        params.set('per_page', '200');
        if (moduleValue) params.set('module_code', moduleValue);
        if (statusValue) params.set('status', statusValue);
        if (keywordValue) params.set('keyword', keywordValue);
        const listData = await aiAskApi(`/ai-ask/agent-prompts?${params.toString()}`);
        const rows = Array.isArray(listData?.items) ? listData.items : [];
        window.__aiAskState.agentPromptList = rows;
        const skillRows = await aiAskApi('/ai-ask/skills');
        const skills = Array.isArray(skillRows) ? skillRows : [];
        window.__aiAskState.skills = skills;

        const summary = inv?.summary || {};
        const modules = summary.modules || {};
        const moduleOptions = ['<option value="">全部模块</option>'].concat(
            Object.keys(modules).sort().map((k) => `<option value="${aiAskEsc(k)}" ${moduleValue === k ? 'selected' : ''}>${aiAskEsc(k)} (${modules[k]})</option>`)
        ).join('');

        const tableHtml = `
            <div class="data-table-responsive">
                <table class="data-table">
                    <thead><tr>
                        <th>Agent编码</th><th>名称</th><th>模块</th><th>场景</th><th>模型</th><th>格式</th><th>版本</th><th>状态</th><th>启用</th><th>更新时间</th><th>操作</th>
                    </tr></thead>
                    <tbody>
                        ${rows.map((x) => `
                            <tr>
                                <td>${aiAskEsc(aiAskText(x.agent_code, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.agent_name, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.module_code, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.scenario_code, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.llm_model, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.response_format, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(x.version_no, '1'))}/${aiAskEsc(aiAskText(x.last_published_version, '0'))}</td>
                                <td>${aiAskEsc(aiAskText(x.status, '-'))}</td>
                                <td>${x.enabled ? 'true' : 'false'}</td>
                                <td>${aiAskEsc(aiAskText(x.updated_at, '-'))}</td>
                                <td>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskAgentPromptOpenDetail('${aiAskEsc(aiAskText(x.agent_code, ''))}')">详情</button>
                                    <button class="btn btn-primary btn-sm" onclick="aiAskAgentPromptOpenTester('${aiAskEsc(aiAskText(x.agent_code, ''))}')">测试</button>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskAgentPromptOpenPublish('${aiAskEsc(aiAskText(x.agent_code, ''))}')">发布</button>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskAgentPromptOpenLogs('${aiAskEsc(aiAskText(x.agent_code, ''))}')">日志</button>
                                </td>
                            </tr>
                        `).join('') || '<tr><td colspan="11" class="text-center">暂无数据</td></tr>'}
                    </tbody>
                </table>
            </div>
        `;

        const skillTableHtml = `
            <div class="data-table-responsive" style="margin-top:10px;">
                <table class="data-table">
                    <thead><tr><th>Skill编码</th><th>名称</th><th>状态</th><th>版本</th><th>执行引擎</th><th>绑定状态</th><th>更新时间</th><th>操作</th></tr></thead>
                    <tbody>
                        ${skills.map((s) => {
                            const b = bindingRows.find((x) => String(x.skill_code || '') === String(s.skill_code || '')) || {};
                            return `
                            <tr>
                                <td>${aiAskEsc(aiAskText(s.skill_code, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(s.skill_name, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(s.status, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(s.version_no, '1'))}</td>
                                <td>${aiAskEsc(aiAskText(b.provider_code, 'local'))}</td>
                                <td>${aiAskEsc(aiAskText(b.status, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(s.updated_at, '-'))}</td>
                                <td>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskSkillOpenDetail('${aiAskEsc(aiAskText(s.skill_code, ''))}')">详情</button>
                                    <button class="btn btn-primary btn-sm" onclick="aiAskSkillOpenEdit('${aiAskEsc(aiAskText(s.skill_code, ''))}')">编辑</button>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskSkillOpenSteps('${aiAskEsc(aiAskText(s.skill_code, ''))}')">步骤</button>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskSkillBindingOpenEdit('${aiAskEsc(aiAskText(s.skill_code, ''))}')">绑定</button>
                                </td>
                            </tr>
                        `;
                        }).join('') || '<tr><td colspan="8" class="text-center">暂无Skill数据</td></tr>'}
                    </tbody>
                </table>
            </div>
        `;

        const providerTableHtml = `
            <div class="data-table-responsive" style="margin-top:10px;">
                <table class="data-table">
                    <thead><tr><th>Provider</th><th>名称</th><th>服务地址</th><th>认证</th><th>超时</th><th>重试</th><th>启用</th><th>操作</th></tr></thead>
                    <tbody>
                        ${providerRows.map((p) => `
                            <tr>
                                <td>${aiAskEsc(aiAskText(p.provider_code, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(p.provider_name, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(p.endpoint, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(p.auth_type, '-'))}/${aiAskEsc(aiAskText(p.auth_secret_ref, '-'))}</td>
                                <td>${aiAskEsc(aiAskText(p.timeout_sec, '0'))}</td>
                                <td>${aiAskEsc(aiAskText(p.retry_count, '0'))}</td>
                                <td>${p.enabled ? 'true' : 'false'}</td>
                                <td>
                                    <button class="btn btn-secondary btn-sm" onclick="aiAskProviderOpenEdit('${aiAskEsc(aiAskText(p.provider_code, ''))}')">编辑</button>
                                    <button class="btn btn-primary btn-sm" onclick="aiAskProviderTest('${aiAskEsc(aiAskText(p.provider_code, ''))}')">测试</button>
                                </td>
                            </tr>
                        `).join('') || '<tr><td colspan="8" class="text-center">暂无Provider数据</td></tr>'}
                    </tbody>
                </table>
            </div>
        `;

        container.innerHTML = `
            <div class="ai-ask-proto-page ai-ap-proto-page">
                <div class="page-header"><h2>AI问数专栏 - Agent与Prompt</h2></div>
                <div class="ai-ask-proto-hero">
                    <div class="title">AI能力配置中心（Agent / Skill / Provider）</div>
                    <div class="sub">统一维护 AI 模块能力（Agent）、AI问数会话流程（Skill）与执行引擎（Provider），避免参数交叉与歧义。</div>
                </div>
                <div class="stats-grid">
                    <div class="stat-card"><div class="stat-info"><div class="stat-value">${Number(summary.total_assets || 0)}</div><div class="stat-label">AI资产总数</div></div></div>
                    <div class="stat-card"><div class="stat-info"><div class="stat-value">${Number(summary.active_assets || 0)}</div><div class="stat-label">ACTIVE资产</div></div></div>
                    <div class="stat-card"><div class="stat-info"><div class="stat-value">${Number(summary.enabled_assets || 0)}</div><div class="stat-label">启用资产</div></div></div>
                    <div class="stat-card"><div class="stat-info"><div class="stat-value">${Number(summary.recent_test_failed_rate || 0)}%</div><div class="stat-label">近期待测失败率</div></div></div>
                </div>
                <div class="ai-ap-source-map">
                    <div class="item"><strong>模型 / 温度 / APIKey / 开关：</strong>仅在 <code>.env</code> 维护</div>
                    <div class="item"><strong>Agent：</strong>维护模块级提示词与运行参数（如 timeout/retry/max_tokens）</div>
                    <div class="item"><strong>Skill：</strong>维护 AI问数会话类型流程与步骤参数（Step 优先于 Skill）</div>
                    <div class="item"><strong>Provider：</strong>维护执行引擎连接方式，Skill 通过绑定选择执行引擎</div>
                </div>
                <div class="empty-state" style="margin:10px 0 0 0;">
                    <p>关系说明：Agent 是“能力单元”，Skill 是“会话流程编排”；Skill 会按步骤调用一个或多个 Agent 能力，不与 Agent 并列重复配置。</p>
                </div>
                <div class="card ai-ask-proto-card"><div class="card-body">
                    <div class="section-header"><h3>执行引擎配置（Provider）</h3></div>
                    ${providerTableHtml}
                </div></div>
                <div class="card ai-ask-proto-card"><div class="card-body">
                    <div class="section-header"><h3>Skill配置（AI问数会话类型流程）</h3></div>
                    ${skillTableHtml}
                </div></div>
                <div class="card ai-ask-proto-card"><div class="card-body">
                    <div class="section-header"><h3>Agent配置（AI模块能力单元）</h3></div>
                    <div class="filters-grid ai-ap-proto-filters">
                        <div class="filter-item"><label>模块</label><select id="aiApModuleFilter" class="form-control">${moduleOptions}</select></div>
                        <div class="filter-item">
                            <label>状态</label>
                            <select id="aiApStatusFilter" class="form-control">
                                <option value="" ${statusValue === '' ? 'selected' : ''}>全部状态</option>
                                <option value="DRAFT" ${statusValue === 'DRAFT' ? 'selected' : ''}>DRAFT</option>
                                <option value="ACTIVE" ${statusValue === 'ACTIVE' ? 'selected' : ''}>ACTIVE</option>
                                <option value="INACTIVE" ${statusValue === 'INACTIVE' ? 'selected' : ''}>INACTIVE</option>
                                <option value="ARCHIVED" ${statusValue === 'ARCHIVED' ? 'selected' : ''}>ARCHIVED</option>
                            </select>
                        </div>
                        <div class="filter-item"><label>关键字</label><input id="aiApKeyword" class="form-control" value="${aiAskEsc(keywordValue)}" placeholder="agent_code/名称/场景"></div>
                        <div class="filter-item filter-actions"><button class="btn btn-secondary" onclick="loadAiAskAgentPromptsPage(document.getElementById('tab-ai-ask-agent-prompts'),'ai-ask-agent-prompts')"><i class="fas fa-search"></i> 查询</button></div>
                    </div>
                    ${tableHtml}
                </div></div>
            </div>
        `;
        pageContents[pageId] = container.innerHTML;
    } catch (err) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${aiAskEsc(err.message || err)}</p></div>`;
        pageContents[pageId] = container.innerHTML;
    }
};

function getTaskStatusName(status) {
    const names = {
        'PENDING': '等待中',
        'RUNNING': '执行中',
        'STOPPING': '停止中',
        'STOPPED': '已停止',
        'CANCELLED': '已取消',
        'SUCCESS': '成功',
        'FAILED': '失败'
    };
    return names[status] || status;
}

function openProbeTasksWithType(taskType) {
    if (typeof openTab !== 'function') return;
    openTab('probe-tasks');
    setTimeout(() => {
        const sel = document.getElementById('taskTypeFilter');
        if (sel) sel.value = taskType || '';
        if (typeof loadProbeTasks === 'function') loadProbeTasks(1);
    }, 150);
}

function loadTypeTaskList(containerId, taskType, sourceSelectId, tableSelectId) {
    const container = document.getElementById(containerId);
    if (!container) return;
    const perPage = parseInt(container.dataset.perPage || '10', 10) || 10;
    const sourceId = sourceSelectId ? (document.getElementById(sourceSelectId)?.value || '') : '';
    const tableId = tableSelectId ? getFirstSelectedTableFilterValue(tableSelectId) : '';

    let url = `${API_BASE}/probe/tasks?page=1&per_page=${perPage}&task_type=${encodeURIComponent(taskType)}`;
    if (sourceId) url += `&source_id=${encodeURIComponent(sourceId)}`;
    if (tableId) url += `&table_id=${encodeURIComponent(tableId)}`;

    fetch(url)
        .then(res => res.json())
        .then(result => {
            if (result.code === 200 && Array.isArray(result.data?.items) && result.data.items.length > 0) {
                container.innerHTML = `
                    <div class="data-table-responsive">
                        <table class="data-table">
                            <thead>
                                <tr>
                                    <th>任务ID</th>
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
                                        <td>${task.table_name || '-'}</td>
                                        <td>${task.start_time || '-'}</td>
                                        <td>${task.end_time || '-'}</td>
                                        <td><span class="status-badge ${(task.status || '').toLowerCase()}">${getTaskStatusName(task.status)}</span></td>
                                        <td>
                                            <button class="btn btn-sm btn-info" onclick="viewTaskDetail('${task.task_id}')">
                                                <i class="fas fa-eye"></i> 详情
                                            </button>
                                        </td>
                                    </tr>
                                `).join('')}
                            </tbody>
                        </table>
                    </div>
                `;
            } else {
                container.innerHTML = '<div class="empty-state"><p>暂无探查任务</p></div>';
            }
        })
        .catch(() => {
            container.innerHTML = '<div class="empty-state"><p>任务加载失败</p></div>';
        });
}

function loadQualityTaskList() {
    loadTypeTaskList('qualityTaskList', 'quality', 'qualitySourceSelect', 'qualityTableSelect');
}

function loadSensitiveTaskList() {
    loadTypeTaskList('sensitiveTaskList', 'sensitive', 'sensitiveSourceSelect', 'sensitiveTableSelect');
}

function loadCodeFieldTaskList() {
    loadTypeTaskList('codeFieldTaskList', 'code_field', 'cfSourceSelect', 'cfTableSelect');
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
            <select id="qualitySchemaSelect" onchange="filterQualityTablesBySchema()">
                <option value="">全部Schema</option>
            </select>
            <select id="qualityTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表">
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
    const schemaSelect = document.getElementById('qualitySchemaSelect');
    const tableSelect = document.getElementById('qualityTableSelect');
    const keepSelected = getSelectedNonEmptyValuesFromSelect('qualityTableSelect');
    if (tableSelect) {
        setupCompactMultiSelect(tableSelect, 8);
        tableSelect.innerHTML = '<option value="">全部数据</option>';
        if (tableSelect.options[0]) tableSelect.options[0].selected = true;
    }
    if (schemaSelect) {
        schemaSelect.innerHTML = '<option value="">全部Schema</option>';
    }
    
    if (sourceId) {
        fetch(`${API_BASE}/datasources/${sourceId}/tables`)
            .then(res => res.json())
            .then(result => {
                if (result.code === 200) {
                    const rows = Array.isArray(result.data?.items) ? result.data.items : (Array.isArray(result.data) ? result.data : []);
                    window.__qualityTables = rows;
                    const schemaSet = new Set();
                    rows.forEach((table) => schemaSet.add(table.schema_name || 'public'));
                    const schemas = Array.from(schemaSet).sort((a, b) => a.localeCompare(b));
                    window.__qualityFilterSchemasBySource = window.__qualityFilterSchemasBySource || {};
                    window.__qualityFilterSchemasBySource[sourceId] = schemas;
                    if (schemaSelect) {
                        const current = schemaSelect.value || '';
                        schemaSelect.innerHTML = '<option value="">全部Schema</option>' + schemas.map((s) => `<option value="${s}">${s}</option>`).join('');
                        if (current && schemas.includes(current)) schemaSelect.value = current;
                    }
                    window.filterQualityTablesBySchema(keepSelected);
                }
                normalizeCompactMultiSelectSelection(tableSelect);
                updateCompactMultiSelectTitle(tableSelect);
            });
    }
}

async function ensureQualityFilterSchemas(sourceId) {
    const sid = String(sourceId || '').trim();
    if (!sid) return [];
    window.__qualityFilterSchemasBySource = window.__qualityFilterSchemasBySource || {};
    if (Array.isArray(window.__qualityFilterSchemasBySource[sid])) {
        return window.__qualityFilterSchemasBySource[sid];
    }
    try {
        const result = await fetch(`${API_BASE}/datasources/${sid}/tables`).then(res => res.json());
        if (result.code !== 200) {
            window.__qualityFilterSchemasBySource[sid] = [];
            return [];
        }
        const rows = Array.isArray(result.data?.items) ? result.data.items : (Array.isArray(result.data) ? result.data : []);
        const schemas = Array.from(new Set(rows.map((table) => table.schema_name || 'public'))).sort((a, b) => a.localeCompare(b));
        window.__qualityFilterSchemasBySource[sid] = schemas;
        return schemas;
    } catch (_) {
        window.__qualityFilterSchemasBySource[sid] = [];
        return [];
    }
}

async function onQualityFilterSourceChange() {
    const sourceValue = document.getElementById('qualityFilterSourceSearch')?.value || '';
    localStorage.setItem('qualityFilterSourceSearch', sourceValue);
    localStorage.removeItem('qualityFilterSchemaSearch');
    await ensureQualityFilterSchemas(sourceValue);
    const container = document.getElementById('qualityResults');
    if (container) container.dataset.currentPage = '1';
    loadQualityStats();
    loadQualityResults();
}

function onQualityFilterSchemaChange() {
    const schemaValue = document.getElementById('qualityFilterSchemaSearch')?.value || '';
    localStorage.setItem('qualityFilterSchemaSearch', schemaValue);
    const container = document.getElementById('qualityResults');
    if (container) container.dataset.currentPage = '1';
    loadQualityStats();
    loadQualityResults();
}

function filterQualityTablesBySchema(preferredSelectedIds) {
    const tableSelect = document.getElementById('qualityTableSelect');
    if (!tableSelect) return;
    const schema = document.getElementById('qualitySchemaSelect')?.value || '';
    const keep = new Set(
        Array.isArray(preferredSelectedIds)
            ? preferredSelectedIds.map((x) => String(x))
            : getSelectedNonEmptyValuesFromSelect('qualityTableSelect')
    );
    const rows = Array.isArray(window.__qualityTables) ? window.__qualityTables : [];
    const filteredRows = schema ? rows.filter((x) => (x.schema_name || 'public') === schema) : rows;

    tableSelect.innerHTML = '<option value="">全部数据</option>';
    filteredRows.forEach((table) => {
        const option = document.createElement('option');
        option.value = table.table_id;
        const schemaName = table.schema_name || 'public';
        const tableName = table.table_name || '';
        const tableNameCn = table.table_name_cn || '';
        option.textContent = tableNameCn && tableNameCn !== '-' ? `${schemaName}.${tableName} (${tableNameCn})` : `${schemaName}.${tableName}`;
        if (keep.has(String(table.table_id))) option.selected = true;
        tableSelect.appendChild(option);
    });
    normalizeCompactMultiSelectSelection(tableSelect);
    updateCompactMultiSelectTitle(tableSelect);
    setupCompactMultiSelect(tableSelect, 8);
}

async function createQualityProbeTask() {
    const sourceId = document.getElementById('qualitySourceSelect').value;
    const tableIds = getSelectedNonEmptyValuesFromSelect('qualityTableSelect');
    
    if (!sourceId) {
        showNotification('请选择数据源', 'warning');
        return;
    }

    const targets = tableIds.length > 0 ? tableIds : [null];
    showLoading();
    let successCount = 0;
    let failedCount = 0;
    try {
        const results = await Promise.all(targets.map(async (tableId) => {
            try {
                const response = await fetch(`${API_BASE}/probe/tasks`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        task_type: 'quality',
                        source_id: sourceId,
                        table_id: tableId
                    })
                });
                return await response.json();
            } catch (error) {
                return { code: 500, message: error.message || '网络异常' };
            }
        }));

        results.forEach(item => {
            if (item.code === 200) successCount += 1;
            else failedCount += 1;
        });

        if (successCount > 0 && failedCount === 0) {
            showNotification(`已创建 ${successCount} 个数据质量探查任务`, 'success');
        } else if (successCount > 0) {
            showNotification(`已创建 ${successCount} 个任务，${failedCount} 个失败`, 'warning');
        } else {
            const message = results[0]?.message || '未知错误';
            showNotification(`创建失败: ${message}`, 'error');
        }
    } finally {
        hideLoading();
    }

}

function loadQualityStats() {
    const sourceId = document.getElementById('qualityFilterSourceSearch')?.value
        || localStorage.getItem('qualityFilterSourceSearch')
        || document.getElementById('qualitySourceSelect')?.value
        || '';
    const schemaName = document.getElementById('qualityFilterSchemaSearch')?.value
        || localStorage.getItem('qualityFilterSchemaSearch')
        || '';
    const tableId = getFirstSelectedTableFilterValue('qualityTableSelect');
    
    let url = `${API_BASE}/quality/stats?`;
    if (sourceId) url += `source_id=${sourceId}&`;
    if (schemaName) url += `schema_name=${encodeURIComponent(schemaName)}&`;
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
    const sourceId = document.getElementById('qualityFilterSourceSearch')?.value
        || localStorage.getItem('qualityFilterSourceSearch')
        || document.getElementById('qualitySourceSelect')?.value
        || '';
    const schemaName = document.getElementById('qualityFilterSchemaSearch')?.value
        || localStorage.getItem('qualityFilterSchemaSearch')
        || '';
    const tableId = getFirstSelectedTableFilterValue('qualityTableSelect');
    const fieldNameSearch = (document.getElementById('qualityFieldNameSearch')?.value || localStorage.getItem('qualityFieldNameSearch') || '').trim();
    const tableNameSearch = (document.getElementById('qualityTableNameSearch')?.value || localStorage.getItem('qualityTableNameSearch') || '').trim();

    const params = new URLSearchParams({
        page: String(currentPage),
        per_page: String(perPage),
        sort_field: sortField,
        sort_order: sortOrder
    });
    if (sourceId) params.append('source_id', sourceId);
    if (schemaName) params.append('schema_name', schemaName);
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
                window.__qualityFilterSchemasBySource = window.__qualityFilterSchemasBySource || {};
                if (
                    sourceId &&
                    !Array.isArray(window.__qualityFilterSchemasBySource[sourceId]) &&
                    document.getElementById('qualitySourceSelect')?.value === sourceId &&
                    Array.isArray(window.__qualityTables)
                ) {
                    const inferred = Array.from(new Set(window.__qualityTables.map((x) => x.schema_name || 'public'))).sort((a, b) => a.localeCompare(b));
                    window.__qualityFilterSchemasBySource[sourceId] = inferred;
                }
                const sourceTopSelect = document.getElementById('qualitySourceSelect');
                let qualitySourceOptionsHtml = '<option value="">数据源</option>';
                if (sourceTopSelect) {
                    qualitySourceOptionsHtml += Array.from(sourceTopSelect.options || [])
                        .filter(opt => opt && opt.value)
                        .map(opt => `<option value="${opt.value}" ${String(opt.value) === sourceId ? 'selected' : ''}>${opt.textContent || opt.value}</option>`)
                        .join('');
                }
                const schemaCache = (window.__qualityFilterSchemasBySource || {})[sourceId] || [];
                const qualitySchemaOptionsHtml = '<option value="">Schema</option>' + schemaCache
                    .map(schema => `<option value="${schema}" ${schema === schemaName ? 'selected' : ''}>${schema}</option>`)
                    .join('');

                container.innerHTML = `
                    <div class="toolbar">
                        <div class="toolbar-left" style="flex-wrap: wrap; gap: 8px;">
                            <select id="qualityFilterSourceSearch" class="search-select" style="width: 140px;" onchange="onQualityFilterSourceChange()">
                                ${qualitySourceOptionsHtml}
                            </select>
                            <select id="qualityFilterSchemaSearch" class="search-select" style="width: 140px;" onchange="onQualityFilterSchemaChange()">
                                ${qualitySchemaOptionsHtml}
                            </select>
                            <input type="text" id="qualityFieldNameSearch" class="search-input" placeholder="字段" value="${fieldNameSearch}" style="width: 120px;">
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
                                    <th class="sortable" onclick="sortQuality('field_name')">字段名${getSortIcon('field_name', sortField, sortOrder)}</th>
                                    <th>中文名</th>
                                    <th class="sortable" onclick="sortQuality('table_name')">表名 ${getSortIcon('table_name', sortField, sortOrder)}</th>
                                    <th>数据类型</th>
                                    <th class="sortable" onclick="sortQuality('total_count')">行数 ${getSortIcon('total_count', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('null_count')">空行数${getSortIcon('null_count', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('unique_count')">去重数${getSortIcon('unique_count', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('completeness_rate')">完整率${getSortIcon('completeness_rate', sortField, sortOrder)}</th>
                                    <th class="sortable" onclick="sortQuality('uniqueness_rate')">唯一率${getSortIcon('uniqueness_rate', sortField, sortOrder)}</th>
                                    <th>物理主键</th>
                                    <th>最小字符长度</th>
                                    <th>最大字符长度</th>
                                    <th class="sortable" onclick="sortQuality('check_time')">检测时间${getSortIcon('check_time', sortField, sortOrder)}</th>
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
    loadSensitiveStats();
    loadSensitiveTypes();
}

function resetSensitiveSearch() {
    const sourceFilterEl = document.getElementById('sensitiveFilterSourceSearch');
    const schemaFilterEl = document.getElementById('sensitiveFilterSchemaSearch');
    if (sourceFilterEl) sourceFilterEl.value = '';
    if (schemaFilterEl) schemaFilterEl.value = '';
    document.getElementById('sensitiveFieldNameSearch').value = '';
    document.getElementById('sensitiveTableNameSearch').value = '';
    document.getElementById('sensitiveTypeSearch').value = '';
    document.getElementById('sensitiveLevelSearch').value = '';
    document.getElementById('sensitiveMatchDegreeSearch').value = '';
    
    localStorage.removeItem('sensitiveFilterSourceSearch');
    localStorage.removeItem('sensitiveFilterSchemaSearch');
    localStorage.removeItem('sensitiveFieldNameSearch');
    localStorage.removeItem('sensitiveTableNameSearch');
    localStorage.removeItem('sensitiveTypeSearch');
    localStorage.removeItem('sensitiveLevelSearch');
    localStorage.removeItem('sensitiveMatchDegreeSearch');

    ensureSensitiveFilterSchemas('').finally(() => {
        loadSensitiveDetections();
    });
    loadSensitiveStats();
    loadSensitiveTypes();
}

function onSensitiveFilterSourceChange() {
    const sourceValue = document.getElementById('sensitiveFilterSourceSearch')?.value || '';
    localStorage.setItem('sensitiveFilterSourceSearch', sourceValue);
    localStorage.removeItem('sensitiveFilterSchemaSearch');
    const container = document.getElementById('sensitiveResults');
    if (container) container.dataset.currentPage = '1';
    ensureSensitiveFilterSchemas(sourceValue).finally(() => {
        loadSensitiveStats();
        loadSensitiveDetections();
    });
}

function onSensitiveFilterSchemaChange() {
    const schemaValue = document.getElementById('sensitiveFilterSchemaSearch')?.value || '';
    localStorage.setItem('sensitiveFilterSchemaSearch', schemaValue);
    const container = document.getElementById('sensitiveResults');
    if (container) container.dataset.currentPage = '1';
    loadSensitiveStats();
    loadSensitiveDetections();
}

function searchQualityData() {
    const sourceSearch = document.getElementById('qualityFilterSourceSearch')?.value || localStorage.getItem('qualityFilterSourceSearch') || '';
    const schemaSearch = document.getElementById('qualityFilterSchemaSearch')?.value || localStorage.getItem('qualityFilterSchemaSearch') || '';
    const fieldNameSearch = document.getElementById('qualityFieldNameSearch')?.value || '';
    const tableNameSearch = document.getElementById('qualityTableNameSearch')?.value || '';
    
    localStorage.setItem('qualityFilterSourceSearch', sourceSearch);
    localStorage.setItem('qualityFilterSchemaSearch', schemaSearch);
    localStorage.setItem('qualityFieldNameSearch', fieldNameSearch);
    localStorage.setItem('qualityTableNameSearch', tableNameSearch);
    
    const container = document.getElementById('qualityResults');
    if (container) {
        container.dataset.currentPage = '1';
    }
    loadQualityStats();
    loadQualityResults();
}

function resetQualitySearch() {
    const sourceFilterEl = document.getElementById('qualityFilterSourceSearch');
    const schemaFilterEl = document.getElementById('qualityFilterSchemaSearch');
    if (sourceFilterEl) sourceFilterEl.value = '';
    if (schemaFilterEl) schemaFilterEl.value = '';
    document.getElementById('qualityFieldNameSearch').value = '';
    document.getElementById('qualityTableNameSearch').value = '';
    
    localStorage.removeItem('qualityFilterSourceSearch');
    localStorage.removeItem('qualityFilterSchemaSearch');
    localStorage.removeItem('qualityFieldNameSearch');
    localStorage.removeItem('qualityTableNameSearch');
    
    const container = document.getElementById('qualityResults');
    if (container) {
        container.dataset.currentPage = '1';
    }
    loadQualityStats();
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
                            <label>长度范围（最小-最大）</label>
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
                                            <label>长度范围（最小-最大）</label>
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
                                        <th>???</th>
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
    if (!confirm('确认保存默认规则修改吗？')) return;
    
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
                            <h3>编辑敏感规则</h3>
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
                                            <option value="SENSITIVE" selected>敏感数据识别</option>
                                        </select>
                                    </div>
                                </div>
                                <div class="form-group">
                                    <label>检测模式（正则表达式）</label>
                                    <textarea id="editRulePattern" class="form-control" rows="3" placeholder="请输入正则表达式">${rule.detection_pattern || ''}</textarea>
                                </div>
                                <div class="form-group">
                                    <label>规则配置（JSON格式</label>
                                    <textarea id="editRuleConfig" class="form-control" rows="4" placeholder="请输入JSON格式的配置">${ruleConfigStr}</textarea>
                                </div>
                                <div class="form-group">
                                    <label>规则说明</label>
                                    <textarea id="editRuleDescription" class="form-control" rows="2" placeholder="请输入敏感识别规则说明（可选）">${rule.description || ''}</textarea>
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
    const rulePattern = document.getElementById('editRulePattern').value.trim();
    const ruleConfig = document.getElementById('editRuleConfig').value.trim();
    const description = document.getElementById('editRuleDescription').value.trim();
    
    if (!ruleName) {
        showNotification('请填写规则名称', 'warning');
        return;
    }
    
    const data = {
        rule_name: ruleName,
        rule_type: 'SENSITIVE',
        detection_pattern: rulePattern,
        rule_config: ruleConfig,
        description: description
    };
    if (!confirm('确认保存规则修改吗？')) return;
    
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
    const enc = (v) => encodeURIComponent(String(v ?? ''))
        .replace(/'/g, '%27')
        .replace(/\(/g, '%28')
        .replace(/\)/g, '%29');
    const fmtNum = (v) => (typeof formatScientificNumber === 'function' ? formatScientificNumber(num(v, 0)) : num(v, 0).toLocaleString('en-US'));
    const fmtList = (arr) => Array.isArray(arr) && arr.length ? esc(arr.join(', ')) : '-';

    function typeLabel(code, fallback) {
        const c = txt(code, '').toUpperCase();
        if (c === 'DIM') return '维表';
        if (c === 'FACT') return '事实表';
        return txt(fallback, '-');
    }

    function typeChip(label, confidence) {
        const text = txt(label, '-');
        const isDim = text.includes('维');
        const cls = isDim ? 'tl-tag-dim' : (text.includes('事实') ? 'tl-tag-fact' : 'tl-tag-neutral');
        const conf = Number(confidence);
        const confText = Number.isFinite(conf) ? `${conf.toFixed(1)}%` : '-';
        return `<span class="tl-tag ${cls}">${esc(text)}</span><span class="tl-conf">${esc(confText)}</span>`;
    }

    function typeDecisionCell(row) {
        const ruleLabel = typeLabel(row.rule_table_type, '-');
        const aiLabel = typeLabel(row.ai_table_type, '-');
        const aiConf = row.ai_confidence;
        const ruleConf = row.rule_confidence;
        return `
            <div class="tl-type-cell">
                <div class="tl-type-row"><span class="tl-type-key">RULE</span>${typeChip(ruleLabel, ruleConf)}</div>
                <div class="tl-type-row"><span class="tl-type-key">AI</span>${typeChip(aiLabel, aiConf)}</div>
            </div>
        `;
    }

    function decisionText(row) {
        return esc(txt(row.decision_source, 'RULE'));
    }

    function isAiDebugVisible() {
        try {
            if (window.__DD_AI_DEBUG === true) return true;
            if (typeof localStorage !== 'undefined' && localStorage.getItem('dd_ai_debug') === '1') return true;
        } catch (_) {}
        const userText = (document.querySelector('.user-info span')?.textContent || '').toLowerCase();
        return userText.includes('admin') || userText.includes('管理员') || userText.includes('绠');
    }

    function aiInputDebugCell(row) {
        const decision = decisionText(row);
        const snapshot = row?.rule_detail?.ai_input_snapshot;
        if (!snapshot || !isAiDebugVisible()) return decision;
        const payload = enc(JSON.stringify({
            table_name: txt(row.table_name, '-'),
            table_name_cn: txt(row.table_name_cn, '-'),
            ai_status: txt(row.ai_status, '-'),
            ai_model: txt(row.ai_model, '-'),
            snapshot
        }));
        return `${decision}<br/><a href="javascript:void(0)" class="cp-link" onclick="window.openTableLevelAiInputModal('${payload}'); return false;">AI输入</a>`;
    }

    function prettyJsonHtml(obj) {
        try {
            return esc(JSON.stringify(obj ?? {}, null, 2));
        } catch (_) {
            return esc(String(obj ?? '{}'));
        }
    }

    window.openTableLevelAiInputModal = function (payload) {
        try {
            const parsed = JSON.parse(decodeURIComponent(payload || '') || '{}');
            const snapshot = parsed.snapshot || {};
            const payloadObj = snapshot.payload || {};
            const metricsObj = snapshot.metrics || payloadObj.metrics || {};
            const profile = {
                table_name: parsed.table_name,
                table_name_cn: parsed.table_name_cn,
                ai_status: parsed.ai_status,
                ai_model: parsed.ai_model,
                field_count: Array.isArray(payloadObj.field_names) ? payloadObj.field_names.length : 0,
                row_count: payloadObj?.metrics?.row_count ?? metricsObj?.row_count
            };
            const html = `
                <div class="tl-ai-debug-summary">
                    <div><strong>表名：</strong>${esc(txt(profile.table_name, '-'))}</div>
                    <div><strong>中文名：</strong>${esc(txt(profile.table_name_cn, '-'))}</div>
                    <div><strong>AI状态：</strong>${esc(txt(profile.ai_status, '-'))}</div>
                    <div><strong>AI模型：</strong>${esc(txt(profile.ai_model, '-'))}</div>
                    <div><strong>字段数：</strong>${esc(String(num(profile.field_count, 0)))}</div>
                    <div><strong>行数：</strong>${esc(String(num(profile.row_count, 0)))}</div>
                </div>
                <div class="tl-ai-debug-block">
                    <h4>AI Payload</h4>
                    <pre>${prettyJsonHtml(payloadObj)}</pre>
                </div>
                <div class="tl-ai-debug-block">
                    <h4>Metrics Snapshot</h4>
                    <pre>${prettyJsonHtml(metricsObj)}</pre>
                </div>
            `;
            if (typeof showModal === 'function') {
                showModal('AI输入调试信息', html);
            } else {
                note('未找到弹窗组件，无法展示AI输入调试信息', 'warning');
            }
        } catch (err) {
            note(`打开AI输入调试信息失败: ${err.message}`, 'error');
        }
    };

    function normalizeTagConfidence(v) {
        const n = Number(v);
        if (!Number.isFinite(n)) return null;
        return Math.max(0, Math.min(100, n));
    }

    function parseTagItem(raw) {
        if (!raw && raw !== 0) return null;
        if (typeof raw === 'object') {
            const tag = txt(raw.tag || raw.name || raw.label, '').trim();
            if (!tag) return null;
            return {
                tag,
                confidence: normalizeTagConfidence(raw.confidence),
                reason: txt(raw.reason || raw.why || raw.desc || raw.description, '').trim()
            };
        }

        const rawText = txt(raw, '').trim();
        if (!rawText) return null;
        let tag = rawText;
        let confidence = null;
        let reason = '';

        try {
            const parsed = JSON.parse(rawText);
            const normalized = parseTagItem(parsed);
            if (normalized) return normalized;
        } catch (_) {}

        try {
            if (rawText.startsWith('{') && rawText.includes("'")) {
                const roughJson = rawText.replace(/'/g, '"');
                const parsed2 = JSON.parse(roughJson);
                const normalized2 = parseTagItem(parsed2);
                if (normalized2) return normalized2;
            }
        } catch (_) {}

        try {
            if (rawText.startsWith('{') && rawText.includes(':')) {
                const pythonLike = rawText
                    .replace(/([{,]\s*)'([^']+?)'\s*:/g, '$1"$2":')
                    .replace(/:\s*'([^'\\]*(?:\\.[^'\\]*)*)'/g, (_m, s1) => `: "${String(s1).replace(/"/g, '\\"')}"`)
                    .replace(/\bNone\b/g, 'null')
                    .replace(/\bTrue\b/g, 'true')
                    .replace(/\bFalse\b/g, 'false');
                const parsed3 = JSON.parse(pythonLike);
                const normalized3 = parseTagItem(parsed3);
                if (normalized3) return normalized3;
            }
        } catch (_) {}

        const tagQuoted = rawText.match(/["']?tag["']?\s*[:=]\s*(["'])([\s\S]*?)\1/i);
        const tagMatch = tagQuoted || rawText.match(/["']?tag["']?\s*[:=]\s*([^,'"{}\]\[]+)/i);
        if (tagMatch && txt(tagMatch[1], '').trim()) {
            tag = txt(tagQuoted ? tagMatch[2] : tagMatch[1], '').trim();
        } else {
            const tupleMatch = rawText.match(/^([^|,]+)\s*[|,]\s*\d+(\.\d+)?%?\s*[|,]/);
            if (tupleMatch && txt(tupleMatch[1], '').trim()) {
                tag = txt(tupleMatch[1], '').trim();
            }
        }

        const confMatch = rawText.match(/["']?confidence["']?\s*[:=]\s*(\d+(\.\d+)?)/i) || rawText.match(/[|,]\s*(\d+(\.\d+)?)%/);
        if (confMatch) confidence = normalizeTagConfidence(confMatch[1]);

        const reasonQuoted = rawText.match(/["']?reason["']?\s*[:=]\s*(["'])([\s\S]*?)\1\s*(?:[,}]|$)/i);
        const reasonMatch = reasonQuoted || rawText.match(/["']?reason["']?\s*[:=]\s*(.+?)$/i);
        if (reasonMatch && txt(reasonMatch[1], '').trim()) {
            reason = txt(reasonQuoted ? reasonMatch[2] : reasonMatch[1], '').trim();
        }

        if (tag.startsWith('{') && tag.includes('tag') && tag.includes('confidence')) {
            return null;
        }

        return { tag, confidence, reason };
    }

    function buildBusinessTagDetails(row) {
        const finalTagsRaw = Array.isArray(row.final_business_tags) ? row.final_business_tags : [];
        const aiTagsRaw = Array.isArray(row.ai_business_tags) ? row.ai_business_tags : [];
        const mergedRaw = finalTagsRaw.length ? finalTagsRaw : aiTagsRaw;
        const baseItems = mergedRaw.map(parseTagItem).filter(Boolean);

        const uniq = [];
        const seen = new Set();
        baseItems.forEach((item) => {
            const key = txt(item.tag, '').trim();
            if (!key || seen.has(key)) return;
            seen.add(key);
            uniq.push(item);
        });

        const confMap = new Map();
        const reasonMap = new Map();

        const confRows = Array.isArray(row.ai_business_tags_conf) ? row.ai_business_tags_conf : [];
        confRows.forEach((item) => {
            if (!item || typeof item !== 'object') return;
            const tag = txt(item.tag || item.name, '').trim();
            if (!tag || confMap.has(tag)) return;
            const conf = normalizeTagConfidence(item.confidence);
            if (conf !== null) confMap.set(tag, conf);
        });

        const reasonRows = Array.isArray(row.ai_business_tags_reason) ? row.ai_business_tags_reason : [];
        reasonRows.forEach((item) => {
            if (!item || typeof item !== 'object') return;
            const tag = txt(item.tag || item.name, '').trim();
            if (!tag || reasonMap.has(tag)) return;
            const reason = txt(item.reason || item.why, '').trim();
            if (reason) reasonMap.set(tag, reason);
        });

        const isRuleSource = txt(row.business_tags_source, '').toUpperCase() === 'RULE';
        return uniq.map((item) => {
            const tag = item.tag;
            return {
                tag,
                confidence: confMap.has(tag) ? confMap.get(tag) : (item.confidence ?? null),
                reason: reasonMap.has(tag) ? reasonMap.get(tag) : (item.reason || (isRuleSource ? '规则推断标签（无AI解释）' : ''))
            };
        });
    }

    function businessTagsCell(row) {
        const tagDetails = buildBusinessTagDetails(row);
        if (!tagDetails.length) return '-';

        const payload = enc(JSON.stringify({
            source_id: txt(row.source_id, ''),
            table_name: txt(row.table_name, ''),
            table_name_cn: txt(row.table_name_cn, ''),
            business_tags_source: txt(row.business_tags_source, 'RULE'),
            ai_status: txt(row.ai_status, '-'),
            tag_details: tagDetails
        }));

        const visibleTags = tagDetails.slice(0, 3);
        const links = visibleTags.map((item) => (
            `<a href="javascript:void(0)" class="tl-tag-link cp-link" onclick="window.openTableLevelBusinessTagsModal('${payload}','${enc(item.tag)}'); return false;">${esc(item.tag)}</a>`
        ));

        if (tagDetails.length > 3) {
            links.push(`<a href="javascript:void(0)" class="tl-tag-link tl-tag-link-more cp-link" onclick="window.openTableLevelBusinessTagsModal('${payload}',''); return false;">+${tagDetails.length - 3}</a>`);
        }

        return `<div class="tl-tags-cell">${links.join('')}</div>`;
    }

    function lifecycleStageCell(row) {
        const full = txt(row.lifecycle_stage_full, '').trim();
        if (!full) return '-';
        const parts = full.split('-').map(x => txt(x, '').trim()).filter(Boolean);
        const displayLabel = parts.length >= 3 ? `${parts[1]}-${parts[2]}` : full;
        const conf = Number(row.lifecycle_confidence);
        const confText = Number.isFinite(conf) ? ` (${conf.toFixed(1)}%)` : '';
        const source = txt(row.lifecycle_source, (row.rule_detail?.lifecycle_decision?.source || '-'));
        const review = txt(row.lifecycle_review_status, (row.rule_detail?.lifecycle_decision?.review_status || '-'));
        const sourceCls = source === 'AI' ? 'active' : '';
        const reviewCls = review === 'PASS' ? 'active' : '';
        const payload = enc(JSON.stringify({
            table_name: txt(row.table_name, '-'),
            table_name_cn: txt(row.table_name_cn, '-'),
            lifecycle_stage_display: displayLabel,
            lifecycle_stage_full: full,
            lifecycle_confidence: Number.isFinite(conf) ? conf : null,
            lifecycle_source: source,
            lifecycle_review_status: review,
            lifecycle_fallback_reason: txt(row.lifecycle_fallback_reason, row.rule_detail?.lifecycle_decision?.fallback_reason || ''),
            lifecycle_ai_status: txt(row.rule_detail?.lifecycle_decision?.ai_status, '-'),
            lifecycle_ai_model: txt(row.rule_detail?.lifecycle_decision?.ai_model, '-'),
            lifecycle_ai_reason: txt(row.rule_detail?.lifecycle_decision?.ai_reason, '-'),
            lifecycle_ai_error: txt(row.rule_detail?.lifecycle_decision?.ai_error, ''),
            lifecycle_evidence: Array.isArray(row.rule_detail?.lifecycle_decision?.evidence) ? row.rule_detail.lifecycle_decision.evidence : [],
            lifecycle_ai_evidence: Array.isArray(row.rule_detail?.lifecycle_decision?.ai_evidence) ? row.rule_detail.lifecycle_decision.ai_evidence : [],
            lifecycle_ai_judged_at: txt(row.rule_detail?.lifecycle_decision?.ai_judged_at, row.judged_at || '')
        }));
        return `
            <div class="tl-lifecycle-wrap">
                <span class="tl-lifecycle-tag">${esc(displayLabel)}${esc(confText)}</span>
                <div class="tl-lifecycle-meta">
                    <span class="status-badge ${sourceCls}">${esc(source)}</span>
                    <span class="status-badge ${reviewCls}">${esc(review)}</span>
                    <a href="javascript:void(0)" class="cp-link" onclick="window.openTableLevelLifecycleModal('${payload}'); return false;">详情</a>
                </div>
            </div>
        `;
    }

    window.openTableLevelLifecycleModal = function (payload) {
        try {
            const data = JSON.parse(decodeURIComponent(payload || '') || '{}');
            const conf = Number(data.lifecycle_confidence);
            const confText = Number.isFinite(conf) ? `${conf.toFixed(1)}%` : '-';
            const evidence = Array.isArray(data.lifecycle_evidence) ? data.lifecycle_evidence : [];
            const aiEvidence = Array.isArray(data.lifecycle_ai_evidence) ? data.lifecycle_ai_evidence : [];
            const evidenceHtml = evidence.length ? `<ul>${evidence.map(item => `<li>${esc(txt(item, '-'))}</li>`).join('')}</ul>` : '<span>-</span>';
            const aiEvidenceHtml = aiEvidence.length ? `<ul>${aiEvidence.map(item => `<li>${esc(txt(item, '-'))}</li>`).join('')}</ul>` : '<span>-</span>';
            const tableCaption = txt(data.table_name_cn, '') && txt(data.table_name_cn, '-') !== '-' ? `${txt(data.table_name, '-')}（${txt(data.table_name_cn, '-')}）` : txt(data.table_name, '-');
            const html = `
                <div class="tl-tag-detail-summary">
                    <div><strong>表：</strong>${esc(tableCaption)}</div>
                    <div><strong>生命周期标签（展示）：</strong>${esc(txt(data.lifecycle_stage_display, '-'))}</div>
                    <div><strong>生命周期标签（全路径）：</strong>${esc(txt(data.lifecycle_stage_full, '-'))}</div>
                    <div><strong>来源：</strong>${esc(txt(data.lifecycle_source, '-'))}，<strong>置信度：</strong>${esc(confText)}，<strong>复核状态：</strong>${esc(txt(data.lifecycle_review_status, '-'))}</div>
                    <div><strong>回退原因：</strong>${esc(txt(data.lifecycle_fallback_reason, '-'))}</div>
                    <div><strong>AI状态：</strong>${esc(txt(data.lifecycle_ai_status, '-'))}，<strong>AI模型：</strong>${esc(txt(data.lifecycle_ai_model, '-'))}</div>
                    <div><strong>最近AI判定时间：</strong>${esc(txt(data.lifecycle_ai_judged_at, '-'))}</div>
                    <div><strong>AI理由：</strong>${esc(txt(data.lifecycle_ai_reason, '-'))}</div>
                    ${txt(data.lifecycle_ai_error, '') ? `<div><strong>AI错误：</strong>${esc(txt(data.lifecycle_ai_error, '-'))}</div>` : ''}
                    <div><strong>AI证据：</strong>${aiEvidenceHtml}</div>
                    <div><strong>最终证据：</strong>${evidenceHtml}</div>
                </div>
            `;
            if (typeof showModal === 'function') {
                showModal('生命周期标签详情', html);
            } else {
                note('未找到弹窗组件，无法展示生命周期标签详情', 'warning');
            }
        } catch (err) {
            note(`打开生命周期标签详情失败: ${err.message}`, 'error');
        }
    };

    function aiStatusText(row) {
        const status = txt(row.ai_status, '-');
        const conf = Number(row.ai_confidence);
        const confText = Number.isFinite(conf) ? `${conf.toFixed(1)}%` : '-';
        return `${esc(status)} / ${esc(confText)}`;
    }

    function analysisStatusClass(status) {
        const token = txt(status, '').toUpperCase();
        if (token === 'SUCCESS') return 'active';
        if (token === 'DEGRADED') return 'warning';
        if (token === 'FAILED') return 'danger';
        return '';
    }

    function scoreColor(score) {
        const n = Number(score);
        if (!Number.isFinite(n)) return '#8c8c8c';
        if (n >= 80) return '#2e7d32';
        if (n >= 60) return '#ef6c00';
        return '#c62828';
    }

    function fmtScore(score) {
        const n = Number(score);
        return Number.isFinite(n) ? `${n.toFixed(1)}%` : '-';
    }

    function badgeHtml(text, bg, color = '#fff') {
        return `<span style="display:inline-block;padding:1px 8px;border-radius:10px;background:${bg};color:${color};font-weight:600;font-size:12px;">${esc(txt(text, '-'))}</span>`;
    }

    function severityBadge(sev) {
        const token = txt(sev, '').toUpperCase();
        if (token === '高') return badgeHtml('高风险', '#d32f2f');
        if (token === '中') return badgeHtml('中风险', '#f57c00');
        if (token === '低') return badgeHtml('低风险', '#388e3c');
        return badgeHtml(token || '-', '#607d8b');
    }

    function priorityBadge(priority) {
        const token = txt(priority, '').toUpperCase();
        if (token === 'P0') return badgeHtml('P0', '#b71c1c');
        if (token === 'P1') return badgeHtml('P1', '#ef6c00');
        if (token === 'P2') return badgeHtml('P2', '#1976d2');
        return badgeHtml(token || '-', '#607d8b');
    }

    function renderSimpleRows(rows, emptyText = '-') {
        const arr = Array.isArray(rows) ? rows : [];
        if (!arr.length) return `<div style="color:#8c8c8c;">${esc(emptyText)}</div>`;
        return arr.map((item) => `<div style="margin:2px 0;">• ${esc(txt(item, '-'))}</div>`).join('');
    }

    const FIELD_ROLE_LABELS = {
        identity: '主键/标识',
        relation: '关联/外键',
        code_dict: '代码/枚举',
        measure: '度量/指标',
        dimension_attr: '名称/描述',
        temporal: '时间/期次',
        audit_system: '审计/系统',
        status_workflow: '状态/流程',
        hierarchy: '层级/排序',
        free_text: '自由文本',
        general: '通用',
    };

    function fmtElapsedMs(ms) {
        const n = Number(ms);
        if (!Number.isFinite(n) || n <= 0) return '-';
        return `${(n / 1000).toFixed(1)}s`;
    }

    function inferAnalysisTimingExecutionMode(timing) {
        const mode = String(timing?.execution_mode || '').toLowerCase();
        if (mode === 'parallel' || mode === 'sequential') return mode;
        const mainMs = Number(timing?.main_report_elapsed_ms);
        const semanticMs = Number(timing?.business_semantic_elapsed_ms);
        const totalMs = Number(timing?.total_elapsed_ms);
        if (!Number.isFinite(mainMs) || !Number.isFinite(semanticMs) || !Number.isFinite(totalMs)) {
            return 'sequential';
        }
        if (mainMs > 0 && semanticMs > 0) {
            if (Math.abs(totalMs - Math.max(mainMs, semanticMs)) <= 2000) return 'parallel';
            if (Math.abs(totalMs - (mainMs + semanticMs)) <= 2000) return 'sequential';
        }
        return 'sequential';
    }

    function fmtAnalysisTimingDetail(timing, totalElapsed) {
        const totalMs = totalElapsed != null ? Number(totalElapsed) : Number(timing?.total_elapsed_ms);
        if (!Number.isFinite(totalMs) || totalMs <= 0) return '-';
        const parts = [];
        if (timing?.main_report_elapsed_ms != null) {
            parts.push(`主报告 ${fmtElapsedMs(timing.main_report_elapsed_ms)}`);
        }
        if (timing?.business_semantic_elapsed_ms != null) {
            parts.push(`语义注释 ${fmtElapsedMs(timing.business_semantic_elapsed_ms)}`);
        }
        if (!parts.length) return fmtElapsedMs(totalMs);
        const mode = inferAnalysisTimingExecutionMode({ ...timing, total_elapsed_ms: totalMs });
        if (mode === 'parallel') {
            return `${fmtElapsedMs(totalMs)}（并行：${parts.join('，')}，总用时取较长分支）`;
        }
        return `${fmtElapsedMs(totalMs)}（${parts.join('，')}）`;
    }

    function renderRichBulletRows(rows, tone) {
        const arr = Array.isArray(rows) ? rows : [];
        if (!arr.length) return `<span style="color:#8c8c8c;">-</span>`;
        const color = tone === 'highlight' ? '#2e7d32' : (tone === 'risk' ? '#c62828' : '#333');
        return arr.map((item) => {
            const raw = txt(item, '-');
            const html = esc(raw).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
            return `<div style="margin:2px 0;color:${color};">• ${html}</div>`;
        }).join('');
    }

    function renderDomainMatrixTable(domain) {
        const domainNames = {
            table_level: '表级判定',
            quality: '数据质量',
            sensitive: '敏感数据',
            code: '代码字段',
        };
        const keys = ['table_level', 'quality', 'sensitive', 'code'];
        const header = keys.map((k) => `<th>${esc(domainNames[k])}</th>`).join('');
        const rowDefs = [
            { label: '评分', render: (row) => `<span style="font-weight:700;color:${scoreColor(row.score)};">${esc(fmtScore(row.score))}</span>` },
            { label: '诊断结论', render: (row) => `<strong>「${esc(txt(row.diagnosis, '-'))}」</strong>` },
            { label: '亮点', render: (row) => renderRichBulletRows(row.highlights || [], 'highlight') },
            { label: '风险', render: (row) => renderRichBulletRows(row.risks || [], 'risk') },
        ];
        const body = rowDefs.map((def) => {
            const cells = keys.map((k) => {
                const row = (typeof domain[k] === 'object' && domain[k]) ? domain[k] : {};
                return `<td>${def.render(row)}</td>`;
            }).join('');
            return `<tr><th style="white-space:nowrap;background:#fafbfc;">${esc(def.label)}</th>${cells}</tr>`;
        }).join('');
        return `
            <div class="data-table-responsive" style="border:1px solid #eef0f3;border-radius:6px;">
                <table class="data-table">
                    <thead><tr><th>维度项</th>${header}</tr></thead>
                    <tbody>${body}</tbody>
                </table>
            </div>
        `;
    }

    function renderBusinessSemanticSection(report) {
        const bs = (typeof report.business_semantic === 'object' && report.business_semantic)
            ? report.business_semantic
            : {};
        const tableSemantic = (typeof bs.table_semantic === 'object' && bs.table_semantic) ? bs.table_semantic : {};
        const fieldSemantics = Array.isArray(bs.field_semantics) ? bs.field_semantics : [];
        if (!txt(tableSemantic.comment, '') && !fieldSemantics.length) {
            return '<div style="color:#8c8c8c;">业务语义注释暂无（可能未启用或生成失败）</div>';
        }
        const entities = Array.isArray(tableSemantic.key_entities) ? tableSemantic.key_entities.join('、') : '-';
        const tableBlock = `
            <div style="margin-bottom:8px;padding:8px 10px;border:1px solid #e8f5e9;border-radius:6px;background:#f9fff9;">
                <div><strong>业务域：</strong>${esc(txt(tableSemantic.business_domain, '-'))}</div>
                <div><strong>表用途：</strong>${esc(txt(tableSemantic.table_purpose, '-'))}</div>
                <div><strong>数据粒度：</strong>${esc(txt(tableSemantic.grain, '-'))}</div>
                <div><strong>关键实体：</strong>${esc(entities)}</div>
                <div style="margin-top:4px;"><strong>说明：</strong>${esc(txt(tableSemantic.comment, '-'))}</div>
            </div>
        `;
        const roleOrder = ['identity', 'relation', 'measure', 'code_dict', 'dimension_attr', 'temporal', 'status_workflow', 'hierarchy', 'audit_system', 'free_text', 'general'];
        const roleRank = {};
        roleOrder.forEach((role, idx) => { roleRank[role] = idx; });
        const sortedFields = fieldSemantics.slice().sort((a, b) => {
            const ra = roleRank[txt(a?.field_role, 'general')] ?? 999;
            const rb = roleRank[txt(b?.field_role, 'general')] ?? 999;
            if (ra !== rb) return ra - rb;
            return txt(a?.field_name, '').localeCompare(txt(b?.field_name, ''), 'zh-CN');
        });
        const rowsHtml = sortedFields.map((row, idx) => {
            const role = txt(row?.field_role, 'general');
            const sections = (typeof row.comment_sections === 'object' && row.comment_sections) ? row.comment_sections : {};
            const sectionText = Object.keys(sections).map((k) => `${k}: ${txt(sections[k], '')}`).filter(Boolean).join('；');
            const samples = Array.isArray(row.evidence_samples) ? row.evidence_samples.slice(0, 3).join('、') : '';
            return `
                <tr>
                    <td>${idx + 1}</td>
                    <td>${esc(FIELD_ROLE_LABELS[role] || role)}</td>
                    <td>${esc(txt(row.field_name, '-'))}</td>
                    <td>${esc(txt(row.field_name_cn, '-'))}</td>
                    <td style="font-weight:700;color:${scoreColor(row.confidence)};">${esc(fmtScore(row.confidence))}</td>
                    <td>${esc(txt(row.semantic_comment, '-'))}${samples ? `<div style="font-size:12px;color:#666;margin-top:2px;">样例：${esc(samples)}</div>` : ''}${sectionText ? `<div style="font-size:12px;color:#888;margin-top:2px;">${esc(sectionText)}</div>` : ''}</td>
                </tr>
            `;
        }).join('');
        const fieldsTable = fieldSemantics.length
            ? `
                <div class="data-table-responsive" style="max-height:480px;">
                    <table class="data-table">
                        <thead><tr><th>#</th><th>字段分类</th><th>字段名</th><th>中文名</th><th>置信度</th><th>语义注释</th></tr></thead>
                        <tbody>${rowsHtml}</tbody>
                    </table>
                </div>
            `
            : '';
        return `${tableBlock}${fieldsTable || '<div style="color:#8c8c8c;">-</div>'}`;
    }

    function renderExtractionStrategy(strategy) {
        const s = (typeof strategy === 'object' && strategy) ? strategy : {};
        if (!Object.keys(s).length) return '<div style="color:#8c8c8c;">-</div>';
        const joinKeys = (arr) => (Array.isArray(arr) && arr.length) ? arr.join('、') : '-';
        const trend = Array.isArray(s.increment_trend_7d) ? s.increment_trend_7d.slice(0, 7).map((t) => `${txt(t?.date, '-')}:${txt(t?.count, '-')}`).join('；') : '-';
        return `
            <div style="padding:8px 10px;border:1px dashed #cfd8dc;border-radius:6px;">
                <div><strong>策略摘要：</strong>${esc(txt(s.summary, '-'))}</div>
                <div><strong>推荐模式：</strong>${esc(txt(s.recommended_extract_mode, '-'))}</div>
                <div><strong>物理主键：</strong>${esc(joinKeys(s.physical_primary_keys))}</div>
                <div><strong>逻辑主键：</strong>${esc(joinKeys(s.logical_primary_keys))}</div>
                <div><strong>逻辑外键：</strong>${esc(joinKeys(s.logical_foreign_keys))}</div>
                <div><strong>时间增量字段：</strong>${esc(txt(s.time_increment_field, '-'))}</div>
                <div><strong>近7日日均增量：</strong>${esc(txt(s.avg_daily_increment_7d, '-'))}</div>
                <div><strong>近7日趋势：</strong>${esc(trend)}</div>
                <div style="margin-top:4px;"><strong>增量抽取：</strong>${esc(txt((s.incremental_extract || {}).notes, '-'))}</div>
                <div><strong>全量抽取：</strong>${esc(txt((s.full_extract || {}).notes, '-'))}</div>
                <div><strong>去重策略：</strong>${esc(txt((s.dedup_strategy || {}).rule, '-'))}</div>
                ${renderSimpleRows((s.risks || []).slice(0, 6), '无')}
            </div>
        `;
    }

    function renderAnalysisReportRich(data) {
        const report = (data && typeof data.analysis_report_json === 'object') ? data.analysis_report_json : null;
        if (!report || typeof report !== 'object') return '';

        const overview = (typeof report.overview === 'object' && report.overview) ? report.overview : {};
        const domain = (typeof report.domain_analysis === 'object' && report.domain_analysis) ? report.domain_analysis : {};
        const labels = (typeof report.label_interpretation === 'object' && report.label_interpretation) ? report.label_interpretation : {};
        const lifecycle = (typeof labels.lifecycle === 'object' && labels.lifecycle) ? labels.lifecycle : {};
        const businessTags = Array.isArray(labels.business_tags) ? labels.business_tags : [];
        const risks = Array.isArray(report.risk_matrix) ? report.risk_matrix : [];
        const extraction = (typeof report.extraction_strategy === 'object' && report.extraction_strategy)
            ? report.extraction_strategy
            : {};
        const legacyActions = Array.isArray(report.governance_actions) ? report.governance_actions : [];

        const domainHtml = renderDomainMatrixTable(domain);
        const semanticHtml = renderBusinessSemanticSection(report);
        const extractionHtml = Object.keys(extraction).length
            ? renderExtractionStrategy(extraction)
            : (legacyActions.length ? legacyActions.slice(0, 8).map((a) => `
                <div style="margin:6px 0;padding:6px 8px;border:1px dashed #cfd8dc;border-radius:6px;">
                    ${priorityBadge(a?.priority)} <strong style="margin-left:8px;">${esc(txt(a?.action, '-'))}</strong>
                </div>
            `).join('') : '<div style="color:#8c8c8c;">-</div>');

        const tagsHtml = businessTags.length
            ? businessTags.map((tag) => {
                const conf = fmtScore(tag?.confidence);
                return `<div style="margin:4px 0;">${badgeHtml(`标签:${txt(tag?.tag, '-')}`, '#455a64')} <span style="font-weight:600;color:${scoreColor(tag?.confidence)};">[${esc(conf)}]</span> 「${esc(txt(tag?.reason, '-'))}」</div>`;
            }).join('')
            : '<div style="color:#8c8c8c;">-</div>';

        const lifecycleHtml = `
            <div style="margin-top:6px;">
                ${badgeHtml(`生命周期:${txt(lifecycle.label, '-')}`, '#6a1b9a')}
                <span style="font-weight:700;color:${scoreColor(lifecycle.confidence)};margin-left:8px;">[${esc(fmtScore(lifecycle.confidence))}]</span>
                <div style="margin-top:4px;">理由：<strong>「${esc(txt(lifecycle.reason, '-'))}」</strong></div>
                <div style="margin-top:4px;">证据：${renderSimpleRows(lifecycle.evidence || [], '-')}</div>
            </div>
        `;

        const risksHtml = risks.length
            ? risks.slice(0, 10).map((r) => `
                <div style="margin:6px 0;padding:6px 8px;border-left:3px solid #ffb300;background:#fff8e1;">
                    ${severityBadge(r?.severity)} <span style="margin-left:6px;">概率：${esc(txt(r?.probability, '-'))}</span>
                    <div><strong>「${esc(txt(r?.risk, '-'))}」</strong></div>
                    <div>影响：${esc(txt(r?.impact, '-'))}</div>
                    <div>处置：${esc(txt(r?.mitigation, '-'))}</div>
                </div>
            `).join('')
            : '<div style="color:#8c8c8c;">-</div>';

        const conclusion = txt(report.comprehensive_conclusion, '-');

        return `
            <div style="line-height:1.7;">
                <div style="margin-bottom:8px;padding:10px;border:1px solid #e3f2fd;border-radius:6px;background:#f5faff;">
                    <div><strong>【总体定位】</strong> ${esc(txt(overview.table_positioning, '-'))}</div>
                    <div><strong>【核心结论】</strong> <span style="font-weight:700;color:#0d47a1;">「${esc(txt(overview.core_conclusion, '-'))}」</span></div>
                    <div><strong>【综合置信度】</strong> <span style="font-weight:700;color:${scoreColor(overview.confidence)};">[${esc(fmtScore(overview.confidence))}]</span></div>
                </div>
                <div style="margin:10px 0 6px;"><strong>【业务语义注释】</strong></div>
                ${semanticHtml}
                <div style="margin-bottom:10px;"><strong>【四类探查维度】</strong></div>
                ${domainHtml}
                <div style="margin:10px 0 6px;"><strong>【标签解释】</strong></div>
                <div style="margin-bottom:6px;"><span style="font-weight:600;">业务标签：</span>${tagsHtml}</div>
                ${lifecycleHtml}
                <div style="margin:10px 0 6px;"><strong>【风险矩阵】</strong></div>
                ${risksHtml}
                <div style="margin:10px 0 6px;"><strong>【数据抽取策略】</strong></div>
                ${extractionHtml}
                <div style="margin-top:12px;padding:10px;border-radius:6px;background:#f3e5f5;">
                    <strong>【综合结论】</strong> <span style="font-weight:700;color:#4a148c;">「${esc(conclusion)}」</span>
                </div>
            </div>
        `;
    }

    function analysisReportCell(row) {
        const payload = enc(JSON.stringify({
            source_id: txt(row.source_id, ''),
            table_id: txt(row.table_id, ''),
            table_name: txt(row.table_name, ''),
            table_name_cn: txt(row.table_name_cn, '')
        }));
        const status = txt(row.analysis_report_status, 'SKIPPED').toUpperCase();
        const generatedAt = txt(row.analysis_report_generated_at, '-');
        return `
            <div class="tl-lifecycle-wrap">
                <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                    <a href="javascript:void(0)" class="cp-link" onclick="window.openTableLevelAnalysisReport('${payload}'); return false;">查看报告内容</a>
                    <a href="javascript:void(0)" class="cp-link" onclick="window.exportTableLevelAnalysisHtml('${payload}'); return false;">导出HTML</a>
                    <a href="javascript:void(0)" class="cp-link" onclick="window.createSingleTableLevelAIBackfill('${payload}'); return false;">AI补判</a>
                </div>
                <div class="tl-lifecycle-meta">
                    <span class="status-badge ${analysisStatusClass(status)}">${esc(status)}</span>
                    <span style="font-size:12px;color:#8c8c8c;">${esc(generatedAt)}</span>
                </div>
            </div>
        `;
    }

    window.openTableLevelAnalysisReport = async function (payload) {
        let parsed = {};
        try {
            parsed = JSON.parse(decodeURIComponent(payload || '') || '{}');
        } catch (err) {
            note(`打开综合分析报告失败: ${err.message}`, 'error');
            return;
        }
        const sourceId = txt(parsed.source_id, '');
        const tableId = txt(parsed.table_id, '');
        const tableName = txt(parsed.table_name, '');
        if (!sourceId || (!tableId && !tableName)) {
            note('综合分析报告参数不完整', 'warning');
            return;
        }

        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (!tableId && tableName) q.set('table_name', tableName);

        if (typeof showLoading === 'function') showLoading();
        try {
            const resp = await fetch(`${api}/probe/table-level-report/analysis?${q.toString()}`);
            const rawText = await resp.text();
            let result = null;
            try {
                result = JSON.parse(rawText);
            } catch (_) {
                const preview = txt(rawText, '').slice(0, 160);
                throw new Error(`接口返回非JSON响应(${resp.status})：${preview || 'empty response'}`);
            }
            if (result.code !== 200) {
                note(result.message || '加载综合分析报告失败', 'error');
                return;
            }
            const data = result.data || {};
            const reportText = txt(data.analysis_report_text, '');
            const richReportHtml = renderAnalysisReportRich(data);
            const reportHtml = richReportHtml || (reportText ? esc(reportText).replace(/\n/g, '<br>') : '-');
            const tableCaption = txt(data.table_name_cn, '') && txt(data.table_name_cn, '-') !== '-'
                ? `${txt(data.table_name, '-')}（${txt(data.table_name_cn, '-')}）`
                : txt(data.table_name, '-');
            const status = txt(data.analysis_report_status, 'SKIPPED').toUpperCase();
            const statusCls = analysisStatusClass(status);
            const generatedAt = txt(data.analysis_report_generated_at, '-');
            const model = txt(data.analysis_report_model, '-');
            const errText = txt(data.analysis_report_error, '');
            const reportJson = (typeof data.analysis_report_json === 'object' && data.analysis_report_json) ? data.analysis_report_json : {};
            const timing = (typeof reportJson.analysis_timing === 'object' && reportJson.analysis_timing) ? reportJson.analysis_timing : {};
            const totalElapsed = timing.total_elapsed_ms != null ? timing.total_elapsed_ms : data.analysis_elapsed_ms;
            const semanticStatus = txt(data.business_semantic_status, '-').toUpperCase();

            const exportPayload = enc(JSON.stringify({
                source_id: sourceId,
                table_id: tableId,
                table_name: tableName,
            }));
            const html = `
                <div class="tl-tag-detail-summary">
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
                        <div><strong>表：</strong>${esc(tableCaption)}</div>
                        <button type="button" class="btn btn-secondary btn-sm" onclick="window.exportTableLevelAnalysisHtml('${exportPayload}'); return false;">
                            <i class="fas fa-file-export"></i> 导出HTML
                        </button>
                    </div>
                    <div><strong>状态：</strong><span class="status-badge ${statusCls}">${esc(status)}</span></div>
                    <div><strong>生成时间：</strong>${esc(generatedAt)}，<strong>模型：</strong>${esc(model)}</div>
                    <div><strong>AI分析总用时：</strong>${esc(fmtAnalysisTimingDetail(timing, totalElapsed))}</div>
                    <div><strong>语义注释状态：</strong>${esc(semanticStatus)}</div>
                    ${errText ? `<div><strong>错误信息：</strong>${esc(errText)}</div>` : ''}
                    ${txt(data.business_semantic_error, '') ? `<div><strong>语义注释错误：</strong>${esc(txt(data.business_semantic_error, ''))}</div>` : ''}
                </div>
                <div class="modal-detail-content" style="max-height:560px; overflow:auto; line-height:1.7; white-space:normal;">
                    ${reportHtml}
                </div>
            `;
            if (typeof showModal === 'function') {
                showModal('综合分析报告', html);
            } else {
                note('未找到弹窗组件，无法展示综合分析报告', 'warning');
            }
        } catch (err) {
            note(`加载综合分析报告失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.createSingleTableLevelAIBackfill = async function (payload) {
        let parsed = {};
        try {
            parsed = JSON.parse(decodeURIComponent(payload || '') || '{}');
        } catch (err) {
            note(`打开单表AI补判失败: ${err.message}`, 'error');
            return;
        }

        const sourceId = txt(parsed.source_id, '');
        const tableId = txt(parsed.table_id, '');
        const tableName = txt(parsed.table_name, '');
        const tableNameCn = txt(parsed.table_name_cn, '');
        if (!sourceId || !tableId) {
            note('单表AI补判参数不完整', 'warning');
            return;
        }

        const limit = parseInt(document.getElementById('tlAiBackfillLimit')?.value || '100', 10) || 100;
        const safeLimit = Math.max(1, Math.min(limit, 2000));
        const tableCaption = (tableNameCn && tableNameCn !== '-') ? `${tableName}（${tableNameCn}）` : tableName;
        const confirmText = `确认对单表执行AI补判吗？（强制模式）\n表：${tableCaption || tableId}`;
        if (!window.confirm(confirmText)) return;

        if (typeof showLoading === 'function') showLoading();
        try {
            const body = {
                source_id: sourceId,
                table_id: tableId,
                only_missing: false,
                force: true,
                limit: safeLimit
            };
            const response = await fetch(`${api}/probe/table-level/ai-backfill/tasks`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body)
            });
            const result = await response.json();
            if (result.code !== 200) {
                note(result.message || '单表AI补判创建失败', 'error');
                return;
            }
            note(`已创建单表AI补判任务：${tableCaption || tableId}`, 'success');
            window.loadTableLevelAIBackfillStatus();
            setTimeout(() => window.loadTableLevelReport(1), 1200);
        } catch (err) {
            note(`单表AI补判创建失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.openTableLevelBusinessTagsModal = function (payload, focusTagEncoded) {
        try {
            const data = JSON.parse(decodeURIComponent(payload || '') || '{}');
            const focusTag = decodeURIComponent(focusTagEncoded || '');
            const tableName = txt(data.table_name, '-');
            const tableNameCn = txt(data.table_name_cn, '');
            const sourceId = txt(data.source_id, '-');
            const sourceText = txt(data.business_tags_source, 'RULE');
            const aiStatus = txt(data.ai_status, '-');
            const details = Array.isArray(data.tag_details) ? data.tag_details : [];
            if (!details.length) {
                note('暂无业务标签详情', 'warning');
                return;
            }

            const ordered = details.slice().sort((a, b) => {
                const am = focusTag && txt(a.tag, '') === focusTag ? 1 : 0;
                const bm = focusTag && txt(b.tag, '') === focusTag ? 1 : 0;
                if (am !== bm) return bm - am;

                const ac = normalizeTagConfidence(a.confidence);
                const bc = normalizeTagConfidence(b.confidence);
                const av = ac === null ? -1 : ac;
                const bv = bc === null ? -1 : bc;
                if (av !== bv) return bv - av;

                return txt(a.tag, '').localeCompare(txt(b.tag, ''));
            });

            const rowsHtml = ordered.map((item) => {
                const conf = normalizeTagConfidence(item.confidence);
                const confText = conf === null ? '-' : `${conf.toFixed(1)}%`;
                const reason = txt(item.reason, '-');
                const trCls = focusTag && txt(item.tag, '') === focusTag ? ' class="tl-tag-focus-row"' : '';
                return `<tr${trCls}><td>${esc(txt(item.tag, '-'))}</td><td>${esc(confText)}</td><td>${esc(reason)}</td></tr>`;
            }).join('');

            const tableCaption = tableNameCn && tableNameCn !== '-' ? `${tableName}（${tableNameCn}）` : tableName;
            const html = `
                <div class="tl-tag-detail-summary">
                    <div><strong>表：</strong>${esc(tableCaption)}</div>
                    <div><strong>数据源：</strong>${esc(sourceId)}</div>
                    <div><strong>标签来源：</strong>${esc(sourceText)}，<strong>AI状态：</strong>${esc(aiStatus)}</div>
                </div>
                <div class="data-table-responsive" style="max-height:460px;">
                    <table class="data-table tl-tag-detail-table">
                        <thead>
                            <tr><th>标签</th><th>置信度</th><th>原因</th></tr>
                        </thead>
                        <tbody>${rowsHtml}</tbody>
                    </table>
                </div>
            `;
            if (typeof showModal === 'function') {
                showModal('业务标签详情', html);
            } else {
                note('未找到弹窗组件，无法展示业务标签详情', 'warning');
            }
        } catch (err) {
            note(`打开业务标签详情失败: ${err.message}`, 'error');
        }
    };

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

    // Table-level drilldown/table selector final implementation is maintained by the absolute tail patch.

    window.createTableLevelProbeTask = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableIds = getSelectedNonEmptyValuesFromSelect('tlTaskTableSelect');
        if (!sourceId) return note('Please select a data source first', 'warning');
        if (typeof showLoading === 'function') showLoading();
        try {
            const targets = tableIds.length > 0 ? tableIds : [null];
            const results = await Promise.all(targets.map(async (tableId) => {
                const body = { source_id: sourceId };
                if (tableId) body.table_id = tableId;
                try {
                    const response = await fetch(`${api}/probe/table-level/tasks`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body)
                    });
                    return await response.json();
                } catch (error) {
                    return { code: 500, message: error.message || '网络异常' };
                }
            }));

            const successCount = results.filter(item => item.code === 200).length;
            const failedCount = results.length - successCount;
            if (successCount > 0 && failedCount === 0) {
                note(`已创建 ${successCount} 个表级探查任务`, 'success');
            } else if (successCount > 0) {
                note(`已创建 ${successCount} 个任务，${failedCount} 个失败`, 'warning');
            } else {
                note(results[0]?.message || '创建任务失败', 'error');
            }
            window.loadTableLevelTaskStatus();
            setTimeout(() => window.loadTableLevelReport(1), 1000);
        } catch (err) {
            note(`创建任务失败: ${err.message}`, 'error');
        } finally {
            if (typeof hideLoading === 'function') hideLoading();
        }
    };

    window.createTableLevelAIBackfillTask = async function () {
        const sourceId = document.getElementById('tlReportSourceSelect')?.value || '';
        const taskSourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const selectedTaskTableIds = getSelectedNonEmptyValuesFromSelect('tlTaskTableSelect');
        const tableIds = taskSourceId && taskSourceId === sourceId ? selectedTaskTableIds : [];
        const mode = document.getElementById('tlAiBackfillMode')?.value || 'missing';
        const limit = parseInt(document.getElementById('tlAiBackfillLimit')?.value || '100', 10) || 100;
        if (!sourceId) return note('请先选择筛选数据源', 'warning');

        if (selectedTaskTableIds.length > 0 && taskSourceId && taskSourceId !== sourceId) {
            note('任务数据源与筛选数据源不一致，AI补判将按筛选数据源整库执行', 'info');
        }
        const confirmText = tableIds.length > 0
            ? `确认执行手动AI补判吗？将对已选 ${tableIds.length} 张表发起补判任务。`
            : '确认执行手动AI补判吗？将按当前筛选数据源范围发起补判任务。';
        if (!window.confirm(confirmText)) return;

        if (typeof showLoading === 'function') showLoading();
        try {
            const targets = tableIds.length > 0 ? tableIds : [null];
            const safeLimit = Math.max(1, Math.min(limit, 2000));
            const results = await Promise.all(targets.map(async (tableId) => {
                const body = {
                    source_id: sourceId,
                    only_missing: mode !== 'force',
                    force: mode === 'force',
                    limit: safeLimit
                };
                if (tableId) body.table_id = tableId;
                try {
                    const response = await fetch(`${api}/probe/table-level/ai-backfill/tasks`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(body)
                    });
                    return await response.json();
                } catch (error) {
                    return { code: 500, message: error.message || '网络异常' };
                }
            }));

            const successCount = results.filter(item => item.code === 200).length;
            const failedCount = results.length - successCount;
            if (successCount > 0 && failedCount === 0) {
                note(`已创建 ${successCount} 个表级AI补判任务`, 'success');
            } else if (successCount > 0) {
                note(`已创建 ${successCount} 个任务，${failedCount} 个失败`, 'warning');
            } else {
                note(results[0]?.message || '创建AI补判任务失败', 'error');
            }
            window.loadTableLevelTaskStatus();
            window.loadTableLevelAIBackfillStatus();
            setTimeout(() => window.loadTableLevelReport(1), 1500);
        } catch (err) {
            note(`创建AI补判任务失败: ${err.message}`, 'error');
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
            container.innerHTML = `<span class="status-tag danger">状态加载失败： ${esc(err.message)}</span>`;
        }
    };

    window.loadTableLevelAIBackfillStatus = async function () {
        const sourceId = document.getElementById('tlReportSourceSelect')?.value || '';
        const container = document.getElementById('tlAiBackfillStatus');
        if (!container) return;
        if (!sourceId) {
            container.innerHTML = '<span class="status-tag info">请选择筛选数据源后查看AI补判状态</span>';
            return;
        }
        try {
            const result = await fetch(`${api}/probe/tasks?source_id=${encodeURIComponent(sourceId)}&task_type=tl_ai_backfill&page=1&per_page=3`).then((r) => r.json());
            const items = result.code === 200 && Array.isArray(result.data?.items) ? result.data.items : [];
            if (!items.length) {
                container.innerHTML = '<span class="status-tag info">当前数据源暂无AI补判任务</span>';
                return;
            }
            const latest = items[0];
            container.innerHTML = `<span class="status-tag info">最近AI补判：${esc(txt(latest.task_id))} / ${esc(txt(latest.status))}</span>`;
        } catch (err) {
            container.innerHTML = `<span class="status-tag danger">AI补判状态加载失败： ${esc(err.message)}</span>`;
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
        window.loadTableLevelAIBackfillStatus();
        window.loadTableLevelReport(1);
    };

    window.downloadTableLevelReportExcel = function () {
        const q = window.tlBuildReportQuery(1);
        q.delete('page');
        q.delete('per_page');
        downloadFileWithAuth(`${api}/probe/table-level-report/export?${q.toString()}`, 'table_level_probe.xlsx');
    };

    window.exportTableLevelAnalysisHtml = async function (payload) {
        let parsed = {};
        try {
            parsed = JSON.parse(decodeURIComponent(payload || '') || '{}');
        } catch (err) {
            note(`导出综合分析报告失败: ${err.message}`, 'error');
            return;
        }
        const sourceId = txt(parsed.source_id, '');
        const tableId = txt(parsed.table_id, '');
        const tableName = txt(parsed.table_name, '');
        if (!sourceId || (!tableId && !tableName)) {
            note('导出参数不完整', 'warning');
            return;
        }
        const q = new URLSearchParams();
        q.set('source_id', sourceId);
        if (tableId) q.set('table_id', tableId);
        if (!tableId && tableName) q.set('table_name', tableName);
        const fallback = `${txt(tableName, 'table')}_综合分析报告.html`;
        const ok = await downloadFileWithAuth(`${api}/probe/table-level-report/analysis/export?${q.toString()}`, fallback);
        if (ok) note('HTML报告导出成功', 'success');
    };

    window.getSelectedTableLevelReportItems = function () {
        const checks = Array.from(document.querySelectorAll('.tl-report-check:checked') || []);
        return checks.map((cb) => ({
            source_id: txt(cb.dataset.sourceId, ''),
            table_id: txt(cb.dataset.tableId, ''),
            table_name: txt(cb.dataset.tableName, ''),
        })).filter((item) => item.source_id && (item.table_id || item.table_name));
    };

    window.exportTableLevelAnalysisHtmlBatch = async function () {
        const items = window.getSelectedTableLevelReportItems();
        if (!items.length) {
            note('请先勾选要导出的表', 'warning');
            return;
        }
        const result = await downloadFileWithAuthPost(
            `${api}/probe/table-level-report/analysis/export-batch`,
            { items },
            'table_level_analysis_reports.zip'
        );
        if (!result) return;
        const included = Number(result.includedCount || 0);
        const skipped = Number(result.skippedCount || 0);
        if (skipped > 0) {
            note(`已导出 ${included} 份 HTML 报告，跳过 ${skipped} 份无报告内容`, included > 0 ? 'success' : 'warning');
        } else {
            note(`已导出 ${included} 份 HTML 报告`, 'success');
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

        const rowsHtml = items.map((row) => {
            const avgInc = row.avg_daily_increment_7d;
            const avgIncText = (avgInc === null || avgInc === undefined) ? '-' : fmtNum(avgInc);
            return `
                <tr>
                    <td class="tl-report-select-col">
                        <input type="checkbox" class="tl-report-check"
                            data-source-id="${esc(txt(row.source_id))}"
                            data-table-id="${esc(txt(row.table_id))}"
                            data-table-name="${esc(txt(row.table_name))}">
                    </td>
                    <td>${esc(txt(row.table_name))}</td>
                    <td>${esc(txt(row.table_name_cn))}</td>
                    <td>${typeDecisionCell(row)}</td>
                    <td>${aiInputDebugCell(row)}</td>
                    <td>${businessTagsCell(row)}</td>
                    <td>${lifecycleStageCell(row)}</td>
                    <td>${aiStatusText(row)}</td>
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
                    <td>${analysisReportCell(row)}</td>
                </tr>
            `;
        }).join('');

        container.innerHTML = `
            <div class="toolbar-row">
                <div class="toolbar-left">
                    <span class="pagination-info">表级探查报告</span>
                    <button type="button" class="btn btn-secondary btn-sm" style="margin-left:10px;" onclick="exportTableLevelAnalysisHtmlBatch()">
                        <i class="fas fa-file-archive"></i> 导出HTML报告
                    </button>
                    <label style="margin-left:8px;font-size:13px;cursor:pointer;">
                        <input type="checkbox" id="tlReportSelectAll" style="margin-right:4px;">全选本页
                    </label>
                </div>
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
                            <th class="tl-report-select-col"></th>
                            <th>表名</th>
                            <th>表中文名</th>
                            <th>表类型判定</th>
                            <th>判定来源</th>
                            <th>业务标签</th>
                            <th>生命周期标签</th>
                            <th>AI状态/置信度</th>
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
                            <th>综合分析报告</th>
                        </tr>
                    </thead>
                    <tbody>${rowsHtml}</tbody>
                </table>
            </div>
        `;

        const selectAll = container.querySelector('#tlReportSelectAll');
        if (selectAll) {
            selectAll.addEventListener('change', (e) => {
                container.querySelectorAll('.tl-report-check').forEach((cb) => {
                    cb.checked = e.target.checked;
                });
            });
        }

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
                        <select id="tlTaskTableSelect" multiple title="可多选，按 Ctrl/Shift 选择多张表">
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
                        <select id="tlReportSourceSelect" onchange="loadTableLevelReport(1); loadTableLevelAIBackfillStatus();">
                            <option value="">筛选数据源（AI补判必选）</option>
                        </select>
                        <input type="text" id="tlTableKeyword" placeholder="表名（支持模糊）" onkeyup="if(event.key==='Enter')loadTableLevelReport(1)">
                        <select id="tlTableType" onchange="loadTableLevelReport(1)">
                            <option value="">表类型（全部）</option>
                            <option value="FACT">事实表</option>
                            <option value="DIM">维表</option>
                        </select>
                        <button class="btn btn-primary" onclick="loadTableLevelReport(1)"><i class="fas fa-search"></i> 查询</button>
                        <button class="btn btn-secondary" onclick="resetTableLevelFilters()"><i class="fas fa-undo"></i> 重置</button>
                        <button class="btn btn-secondary" onclick="downloadTableLevelReportExcel()"><i class="fas fa-file-excel"></i> 下载Excel</button>
                        <select id="tlAiBackfillMode">
                            <option value="missing">AI补判: 仅缺失/失败</option>
                            <option value="force">AI补判: 强制全部</option>
                        </select>
                        <select id="tlAiBackfillLimit">
                            <option value="50">50条</option>
                            <option value="100" selected>100条</option>
                            <option value="200">200条</option>
                            <option value="500">500条</option>
                        </select>
                        <button class="btn btn-secondary" onclick="createTableLevelAIBackfillTask()"><i class="fas fa-robot"></i> 手动AI补判</button>
                    </div>
                    <div id="tlAiBackfillStatus" style="margin: 6px 0 10px;"></div>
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
        window.loadTableLevelAIBackfillStatus();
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
            const semantic = (value.ai_semantic_check && typeof value.ai_semantic_check === 'object') ? value.ai_semantic_check : {};
            const verdict = txt(semantic.verdict, '').toUpperCase();
            const matched = !!value.matched && !!value.matched_table;
            const rejected = verdict === 'REJECTED' && !matched;
            if (rejected) {
                return '<span style="color:#c62828;font-weight:600;">语义未通过</span>';
            }
            if (!matched) return '<span style="color:#8c8c8c;">未匹配</span>';
            const rate = Number(value.match_rate || 0);
            const rateText = Number.isFinite(rate) ? `${rate.toFixed(2)}%` : '-';
            const suffix = verdict === 'CONFIRMED' ? ' [通过]' : (verdict === 'UNCERTAIN' ? ' [待确认]' : '');
            return `${esc(txt(value.matched_table))}(${rateText})${esc(suffix)}`;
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
        const code = { probe_result: '判定结果', result_sub_type: '子类型', enum_count: '枚举值数', standard_code_match: '标准匹配率', probed_at: '检测时间' };
        const dict = (metric === 'sensitive_field_count') ? sensitive : ((metric === 'high_completeness_fields' || metric === 'mid_completeness_fields' || metric === 'low_completeness_fields') ? quality : code);
        return dict[key] || common[key] || key;
    }

    window.__tlDoOpen = async function (sourceId, tableId, tableName, metric) {
        if (!sourceId || (!tableId && !tableName) || !metric) {
            note('Incomplete drilldown query parameters', 'warning');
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
        setupCompactMultiSelect(tableSel, 8);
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
        const selectedTableIds = new Set(
            Array.from(tableSel.selectedOptions || [])
                .map((option) => String(option.value || ''))
                .filter((value) => value)
        );
        const rows = schema ? tables.filter((x) => getTaskSchema(x) === schema) : tables;
        tableSel.innerHTML = '<option value="">全部数据</option>' + rows.map((x) => {
            const tableId = getTaskTableId(x);
            if (!tableId) return '';
            const tableName = txt(x.table_name, '');
            const tableCn = txt(x.table_name_cn, '');
            const schemaName = getTaskSchema(x);
            const label = tableCn !== '-' && tableCn ? `${schemaName}.${tableName} (${tableCn})` : `${schemaName}.${tableName}`;
            const selected = selectedTableIds.has(String(tableId)) ? 'selected' : '';
            return `<option value="${esc(tableId)}" ${selected}>${esc(label)}</option>`;
        }).filter(Boolean).join('');
        if (!selectedTableIds.size && tableSel.options[0]) tableSel.options[0].selected = true;
        normalizeCompactMultiSelectSelection(tableSel);
        updateCompactMultiSelectTitle(tableSel);
    }

    window.filterTableLevelTaskTablesBySchema = function () {
        const all = Array.isArray(window.__tlTaskTablesCache) ? window.__tlTaskTablesCache : [];
        const schema = document.getElementById('tlTaskSchemaSelect')?.value || '';
        fillTaskTableOptions(all, schema);
    };

    window.loadTableLevelTables = async function () {
        const sourceId = document.getElementById('tlTaskSourceSelect')?.value || '';
        const tableSel = document.getElementById('tlTaskTableSelect');
        if (tableSel) {
            setupCompactMultiSelect(tableSel, 8);
            tableSel.innerHTML = '<option value="">全部数据</option>';
            if (tableSel.options[0]) tableSel.options[0].selected = true;
        }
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
            if (code === 'tl_ai_backfill' || code === 'table_level_ai_backfill') return '表级AI补判';
            if (code === 'cf_ai_backfill') return '代码字段AI补判';
            return raw ? raw(type) : (type || '-');
        };
        window.__probeTaskTypeNamePatchedByAbsoluteTail = true;
    }

    function ensureProbeTaskTypeFilterOption() {
        const sel = document.getElementById('taskTypeFilter');
        if (!sel) return;
        if (!sel.querySelector('option[value="table_level"]')) {
            const opt = document.createElement('option');
            opt.value = 'table_level';
            opt.textContent = '表级数据探查';
            sel.appendChild(opt);
        }
        const oldOption = sel.querySelector('option[value="table_level_ai_backfill"]');
        if (oldOption) oldOption.value = 'tl_ai_backfill';
        if (!sel.querySelector('option[value="tl_ai_backfill"]')) {
            const aiOpt = document.createElement('option');
            aiOpt.value = 'tl_ai_backfill';
            aiOpt.textContent = '表级AI补判';
            sel.appendChild(aiOpt);
        }
        if (!sel.querySelector('option[value="cf_ai_backfill"]')) {
            const cfOpt = document.createElement('option');
            cfOpt.value = 'cf_ai_backfill';
            cfOpt.textContent = '代码字段AI补判';
            sel.appendChild(cfOpt);
        }
        if (!sel.querySelector('option[value="cf_distinct_sync"]')) {
            const cfDistinctOpt = document.createElement('option');
            cfDistinctOpt.value = 'cf_distinct_sync';
            cfDistinctOpt.textContent = '代码字段值同步';
            sel.appendChild(cfDistinctOpt);
        }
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
                '判定结果规则（定量）',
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




