/* Cursor Agent 助手页面 */
window.__cursorAgentState = {
    config: null,
    sessions: [],
    currentSessionId: '',
    messages: [],
    currentRun: null,
    toolEvents: [],
    streamSending: false,
    streamAbortController: null,
    streamDraftText: '',
    streamThinkingText: '',
    runPanelOpen: true,
};

function cursorAgentEsc(text) {
    const s = String(text == null ? '' : text);
    return s
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

async function cursorAgentApi(path, options = {}) {
    const response = await fetch(`${API_BASE}${path}`, options);
    const payload = await response.json().catch(() => ({ code: response.status || 500, message: 'invalid response' }));
    if (!response.ok || payload.code !== 200) {
        throw new Error(payload?.message || `request failed (${response.status})`);
    }
    return payload.data;
}

function cursorAgentReadSseBlock(block) {
    let eventName = 'message';
    let dataText = '';
    block.split('\n').forEach((line) => {
        if (line.startsWith('event:')) eventName = line.slice(6).trim();
        if (line.startsWith('data:')) dataText += line.slice(5).trim();
    });
    let dataObj = {};
    try {
        dataObj = dataText ? JSON.parse(dataText) : {};
    } catch (err) {
        dataObj = { raw: dataText };
    }
    return { eventName, dataObj };
}

function cursorAgentFormatStatus(status) {
    const s = String(status || '').toUpperCase();
    if (s === 'RUNNING') return '运行中';
    if (s === 'FINISHED') return '已完成';
    if (s === 'ERROR') return '失败';
    if (s === 'CANCELLED') return '已取消';
    return s || '-';
}

function cursorAgentRenderSessions() {
    const list = document.getElementById('cursorAgentSessionList');
    if (!list) return;
    const sid = String(window.__cursorAgentState.currentSessionId || '');
    const items = window.__cursorAgentState.sessions || [];
    list.innerHTML = items.map((x) => {
        const id = String(x.session_id || '');
        const active = id === sid ? 'active' : '';
        return `
            <div class="cursor-agent-session-item ${active}" data-sid="${cursorAgentEsc(id)}" onclick="cursorAgentSelectSession('${cursorAgentEsc(id)}')">
                <div class="name">${cursorAgentEsc(x.session_name || id)}</div>
                <div class="meta">${cursorAgentEsc(cursorAgentFormatStatus(x.last_run_status))}</div>
            </div>
        `;
    }).join('') || '<div style="padding:12px;color:#858585;font-size:12px;">暂无 Agent 会话</div>';
}

function cursorAgentRenderThread() {
    const thread = document.getElementById('cursorAgentThread');
    if (!thread) return;
    const parts = [];
    (window.__cursorAgentState.messages || []).forEach((m) => {
        const role = String(m.role || '').toLowerCase();
        const cls = role === 'user' ? 'user' : 'assistant';
        const label = role === 'user' ? 'You' : 'Agent';
        const text = String(m.content_text || '');
        parts.push(`
            <div class="cursor-agent-msg ${cls}">
                <div class="cursor-agent-msg-label">${label}</div>
                <div class="cursor-agent-msg-body">${cursorAgentEsc(text)}</div>
            </div>
        `);
    });
    if (window.__cursorAgentState.streamSending) {
        const draft = String(window.__cursorAgentState.streamDraftText || '');
        const thinking = String(window.__cursorAgentState.streamThinkingText || '');
        let inner = '';
        if (thinking) {
            inner += `<div class="cursor-agent-thinking"><strong>Thinking</strong><br/>${cursorAgentEsc(thinking)}</div>`;
        }
        inner += `<div>${cursorAgentEsc(draft)}<span class="cursor-agent-caret">▌</span></div>`;
        parts.push(`
            <div class="cursor-agent-msg assistant cursor-agent-stream-draft">
                <div class="cursor-agent-msg-label">Agent</div>
                <div class="cursor-agent-msg-body">${inner}</div>
            </div>
        `);
    }
    (window.__cursorAgentState.toolEvents || []).forEach((t) => {
        const blocked = t.blocked ? 'blocked' : '';
        parts.push(`
            <div class="cursor-agent-tool-card ${blocked}">
                <strong>${cursorAgentEsc(t.tool_name || 'tool')}</strong>
                <span style="color:#858585;"> — ${cursorAgentEsc(t.summary || '')}</span>
                ${t.blocked ? '<div style="color:#f48771;margin-top:4px;">已拦截</div>' : ''}
            </div>
        `);
    });
    thread.innerHTML = parts.join('') || '<div style="color:#858585;font-size:13px;">发送消息开始与 Cloud Agent 对话</div>';
    thread.scrollTop = thread.scrollHeight;
}

function cursorAgentRenderRunPanel() {
    const panel = document.getElementById('cursorAgentRunPanel');
    if (!panel) return;
    const run = window.__cursorAgentState.currentRun || {};
    const cfg = window.__cursorAgentState.config || {};
    panel.innerHTML = `
        <h4 style="margin:0 0 10px;font-size:13px;">Run 详情</h4>
        <div style="margin-bottom:8px;"><span style="color:#858585;">仓库</span><br/>${cursorAgentEsc(cfg.repo_display || '-')}</div>
        <div style="margin-bottom:8px;"><span style="color:#858585;">模型</span><br/>${cursorAgentEsc(cfg.model || '-')}</div>
        <div style="margin-bottom:8px;"><span style="color:#858585;">状态</span><br/>${cursorAgentEsc(cursorAgentFormatStatus(run.status))}</div>
        <div style="margin-bottom:8px;"><span style="color:#858585;">run_id</span><br/><code>${cursorAgentEsc(run.run_id || '-')}</code></div>
        <div style="margin-bottom:8px;"><span style="color:#858585;">cursor_agent_id</span><br/><code style="word-break:break-all;">${cursorAgentEsc(run.cursor_agent_id || '-')}</code></div>
        <div style="margin-bottom:8px;"><span style="color:#858585;">cursor_run_id</span><br/><code style="word-break:break-all;">${cursorAgentEsc(run.cursor_run_id || '-')}</code></div>
        ${run.pr_url ? `<div style="margin-bottom:8px;"><a href="${cursorAgentEsc(run.pr_url)}" target="_blank" rel="noopener" style="color:#3794ff;">PR 链接</a></div>` : ''}
        <hr style="border-color:#3c3c3c;margin:12px 0;"/>
        <div style="font-size:11px;color:#858585;">安全策略：仅可在 agent-output/ 下新建文件；禁止改删已有代码；禁止输出密钥。</div>
    `;
}

function cursorAgentUpdateComposerButtons() {
    const sendBtn = document.getElementById('cursorAgentSendBtn');
    const stopBtn = document.getElementById('cursorAgentStopBtn');
    const sending = Boolean(window.__cursorAgentState.streamSending);
    if (sendBtn) sendBtn.disabled = sending;
    if (stopBtn) stopBtn.disabled = !sending;
}

window.cursorAgentToggleRunPanel = function () {
    window.__cursorAgentState.runPanelOpen = !window.__cursorAgentState.runPanelOpen;
    const panel = document.getElementById('cursorAgentRunPanel');
    if (panel) panel.classList.toggle('collapsed', !window.__cursorAgentState.runPanelOpen);
};

window.cursorAgentCreateSession = async function () {
    const nameInput = document.getElementById('cursorAgentNewName');
    const name = String(nameInput?.value || '').trim() || '新 Agent 会话';
    try {
        const row = await cursorAgentApi('/cursor-agent/sessions', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_name: name }),
        });
        if (nameInput) nameInput.value = '';
        await cursorAgentLoadSessions();
        await cursorAgentSelectSession(row.session_id);
    } catch (err) {
        showNotification(`创建会话失败: ${err.message || err}`, 'error');
    }
};

async function cursorAgentLoadSessions() {
    const data = await cursorAgentApi('/cursor-agent/sessions?per_page=50');
    window.__cursorAgentState.sessions = Array.isArray(data?.items) ? data.items : [];
    cursorAgentRenderSessions();
}

window.cursorAgentSelectSession = async function (sessionId) {
    const sid = String(sessionId || '').trim();
    if (!sid) return;
    window.__cursorAgentState.currentSessionId = sid;
    try {
        const detail = await cursorAgentApi(`/cursor-agent/sessions/${encodeURIComponent(sid)}`);
        window.__cursorAgentState.messages = Array.isArray(detail?.messages) ? detail.messages : [];
        const runs = Array.isArray(detail?.runs) ? detail.runs : [];
        window.__cursorAgentState.currentRun = runs[0] || null;
        window.__cursorAgentState.toolEvents = [];
        cursorAgentRenderSessions();
        cursorAgentRenderThread();
        cursorAgentRenderRunPanel();
    } catch (err) {
        showNotification(`加载会话失败: ${err.message || err}`, 'error');
    }
};

async function cursorAgentSendStream(sid, content) {
    const controller = new AbortController();
    window.__cursorAgentState.streamAbortController = controller;
    window.__cursorAgentState.streamDraftText = '';
    window.__cursorAgentState.streamThinkingText = '';
    window.__cursorAgentState.toolEvents = [];
    cursorAgentRenderThread();

    const response = await fetch(`${API_BASE}/cursor-agent/sessions/${encodeURIComponent(sid)}/messages/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
        signal: controller.signal,
    });
    if (!response.ok) {
        let errMsg = `request failed (${response.status})`;
        try {
            const bodyJson = await response.json();
            errMsg = bodyJson?.message || errMsg;
        } catch (e) {
            /* ignore */
        }
        throw new Error(errMsg);
    }
    if (!response.body) throw new Error('流式响应不可用');

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let done = false;

    while (!done) {
        const chunk = await reader.read();
        done = Boolean(chunk?.done);
        buffer += decoder.decode(chunk?.value || new Uint8Array(), { stream: !done });
        buffer = buffer.replace(/\r\n/g, '\n');
        let splitPos = buffer.indexOf('\n\n');
        while (splitPos >= 0) {
            const rawBlock = buffer.slice(0, splitPos);
            buffer = buffer.slice(splitPos + 2);
            const { eventName, dataObj } = cursorAgentReadSseBlock(rawBlock);
            if (eventName === 'delta') {
                const channel = String(dataObj.channel || 'assistant');
                const text = String(dataObj.text || '');
                if (channel === 'thinking') {
                    window.__cursorAgentState.streamThinkingText += text;
                } else {
                    window.__cursorAgentState.streamDraftText += text;
                }
                cursorAgentRenderThread();
            } else if (eventName === 'tool') {
                window.__cursorAgentState.toolEvents.push({
                    tool_name: dataObj.tool_name,
                    summary: dataObj.summary,
                    blocked: dataObj.blocked,
                });
                cursorAgentRenderThread();
            } else if (eventName === 'security') {
                window.__cursorAgentState.toolEvents.push({
                    tool_name: 'security',
                    summary: String(dataObj.reason || dataObj.action || 'blocked'),
                    blocked: true,
                });
                cursorAgentRenderThread();
            } else if (eventName === 'start') {
                window.__cursorAgentState.currentRun = {
                    run_id: dataObj.run_id,
                    cursor_run_id: dataObj.cursor_run_id,
                    cursor_agent_id: dataObj.cursor_agent_id,
                    status: 'RUNNING',
                };
                cursorAgentRenderRunPanel();
            } else if (eventName === 'done') {
                window.__cursorAgentState.currentRun = {
                    run_id: dataObj.run_id,
                    cursor_run_id: dataObj.cursor_run_id,
                    cursor_agent_id: dataObj.cursor_agent_id,
                    status: dataObj.status,
                    pr_url: dataObj.pr_url,
                };
                cursorAgentRenderRunPanel();
            } else if (eventName === 'error') {
                throw new Error(String(dataObj.message || 'stream error'));
            }
            splitPos = buffer.indexOf('\n\n');
        }
    }
}

window.cursorAgentSendMessage = async function () {
    const sid = String(window.__cursorAgentState.currentSessionId || '').trim();
    if (!sid) {
        showNotification('请先创建或选择 Agent 会话', 'warning');
        return;
    }
    const input = document.getElementById('cursorAgentInput');
    const content = String(input?.value || '').trim();
    if (!content) {
        showNotification('请输入任务描述', 'warning');
        return;
    }
    if (window.__cursorAgentState.streamSending) return;

    window.__cursorAgentState.streamSending = true;
    cursorAgentUpdateComposerButtons();
    if (input) input.value = '';

    window.__cursorAgentState.messages.push({
        role: 'USER',
        content_text: content,
    });
    cursorAgentRenderThread();

    try {
        await cursorAgentSendStream(sid, content);
        await cursorAgentSelectSession(sid);
        await cursorAgentLoadSessions();
    } catch (err) {
        if (err.name !== 'AbortError') {
            showNotification(`发送失败: ${err.message || err}`, 'error');
        }
    } finally {
        window.__cursorAgentState.streamSending = false;
        window.__cursorAgentState.streamAbortController = null;
        window.__cursorAgentState.streamDraftText = '';
        window.__cursorAgentState.streamThinkingText = '';
        cursorAgentUpdateComposerButtons();
        cursorAgentRenderThread();
    }
};

window.cursorAgentStopStreaming = async function () {
    const controller = window.__cursorAgentState.streamAbortController;
    const run = window.__cursorAgentState.currentRun || {};
    if (controller) controller.abort();
    const runId = String(run.run_id || '').trim();
    if (runId) {
        try {
            await cursorAgentApi(`/cursor-agent/runs/${encodeURIComponent(runId)}/cancel`, { method: 'POST' });
        } catch (err) {
            /* ignore cancel errors */
        }
    }
    window.__cursorAgentState.streamSending = false;
    cursorAgentUpdateComposerButtons();
};

window.loadCursorAgentPage = async function (container, pageId) {
    if (!pageId) pageId = 'ai-cursor-agent';
    container.innerHTML = '<div class="loading-content"><i class="fas fa-spinner fa-spin"></i> 加载中...</div>';

    try {
        const cfg = await cursorAgentApi('/cursor-agent/config');
        window.__cursorAgentState.config = cfg;

        if (!cfg.enabled) {
            container.innerHTML = `
                <div class="cursor-agent-page cursor-agent-disabled">
                    <h2>Agent 助手未启用</h2>
                    <p>请在 .env 中配置 <code>CURSOR_AGENT_ENABLED=true</code>、<code>CURSOR_API_KEY</code> 与 <code>CURSOR_AGENT_REPO_URL</code>。</p>
                    <p>SDK 可用: ${cfg.sdk_available ? '是' : '否'}</p>
                </div>
            `;
            pageContents[pageId] = container.innerHTML;
            return;
        }

        container.innerHTML = `
            <div class="cursor-agent-page" id="cursorAgentPageRoot">
                <div class="cursor-agent-layout">
                    <aside class="cursor-agent-sidebar">
                        <div class="cursor-agent-sidebar-header">
                            <h3>Agents</h3>
                            <button class="cursor-agent-new-btn" onclick="cursorAgentCreateSession()">新建</button>
                        </div>
                        <div style="padding:8px 10px;">
                            <input id="cursorAgentNewName" class="form-control" placeholder="会话名称（可选）" style="font-size:12px;background:#3c3c3c;border-color:#3c3c3c;color:#ccc;"/>
                        </div>
                        <div id="cursorAgentSessionList" class="cursor-agent-session-list"></div>
                    </aside>
                    <section class="cursor-agent-main">
                        <div class="cursor-agent-header">
                            <span class="cursor-agent-badge secure"><i class="fas fa-shield-alt"></i> 只增不改删</span>
                            <span class="cursor-agent-badge" id="cursorAgentRepoBadge">${cursorAgentEsc(cfg.repo_display || '仓库')}</span>
                            <span class="cursor-agent-badge">${cursorAgentEsc(cfg.model || '')}</span>
                            <button class="cursor-agent-btn cursor-agent-btn-secondary" style="margin-left:auto;" onclick="cursorAgentToggleRunPanel()">Run 面板</button>
                        </div>
                        <div class="cursor-agent-thread-wrap">
                            <div id="cursorAgentThread" class="cursor-agent-thread"></div>
                            <div id="cursorAgentRunPanel" class="cursor-agent-run-panel"></div>
                        </div>
                        <div class="cursor-agent-composer">
                            <textarea id="cursorAgentInput" placeholder="描述工程任务（Ctrl+Enter 发送）…"></textarea>
                            <div class="cursor-agent-composer-actions">
                                <span class="hint">Cloud Agent · 新建文件仅限 agent-output/{session}/</span>
                                <button id="cursorAgentStopBtn" class="cursor-agent-btn cursor-agent-btn-secondary" onclick="cursorAgentStopStreaming()" disabled>停止</button>
                                <button id="cursorAgentSendBtn" class="cursor-agent-btn cursor-agent-btn-primary" onclick="cursorAgentSendMessage()">发送</button>
                            </div>
                        </div>
                    </section>
                </div>
            </div>
        `;

        const input = document.getElementById('cursorAgentInput');
        if (input) {
            input.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                    cursorAgentSendMessage();
                }
            });
        }

        await cursorAgentLoadSessions();
        cursorAgentRenderThread();
        cursorAgentRenderRunPanel();
        cursorAgentUpdateComposerButtons();
        pageContents[pageId] = container.innerHTML;
    } catch (err) {
        container.innerHTML = `<div class="empty-state"><p>加载失败: ${cursorAgentEsc(err.message || err)}</p></div>`;
        pageContents[pageId] = container.innerHTML;
    }
};
