/* ═══════════════════════════════════════════
   VigiLens v2.0 — Frontend Controller
   ═══════════════════════════════════════════ */

// ── State ────────────────────────────────────
const S = {
    loggedIn:       false,
    monitoring:     false,
    source:         '0',       // camera index or file path
    sourceName:     'Camera 0',
    pollId:         null,
    knownAlerts:    new Set(),
    chart:          null,
    alertsHash:     null,
    user:           null,
};

// ── Boot ─────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
    // Clear any stale auth keys from older versions
    localStorage.removeItem('vigilens_auth');  // old key from v1
    // Always show login on fresh page load — never auto-skip it
    initDropdown();
    initPasswordToggle();
    bindEvents();
});

// ════════════════════════════════════════════
// CUSTOM DROPDOWN (replaces broken <select>)
// ════════════════════════════════════════════
function initDropdown() {
    const trigger = document.getElementById('dropdown-trigger');
    const menu    = document.getElementById('dropdown-menu');

    trigger.addEventListener('click', e => {
        e.stopPropagation();
        const open = !menu.classList.contains('hidden');
        menu.classList.toggle('hidden', open);
        trigger.classList.toggle('open', !open);
    });

    // Close when clicking outside
    document.addEventListener('click', () => {
        menu.classList.add('hidden');
        trigger.classList.remove('open');
    });
}

function setDropdownValue(value, label) {
    S.source     = value;
    S.sourceName = label;
    document.getElementById('dropdown-selected').textContent = label;

    // Update selected state in list
    document.querySelectorAll('.dropdown-item').forEach(el => {
        el.classList.toggle('selected', el.dataset.value === value);
    });
}

function populateCameraDropdown(cameras) {
    const container = document.getElementById('dropdown-camera-items');
    container.innerHTML = '';

    if (!cameras || cameras.length === 0) {
        container.innerHTML = `<div style="padding:8px 10px;font-size:0.78rem;color:var(--c-text-3);">No cameras found</div>`;
        setDropdownValue('0', 'No Camera Found');
        return;
    }

    cameras.forEach(cam => {
        const btn = document.createElement('button');
        btn.className = 'dropdown-item';
        btn.dataset.value = cam.index;
        btn.innerHTML = `
            <span class="cam-index">${cam.index}</span>
            <span>${cam.name}</span>
        `;
        btn.addEventListener('click', () => {
            setDropdownValue(cam.index, cam.name);
            document.getElementById('dropdown-menu').classList.add('hidden');
            document.getElementById('dropdown-trigger').classList.remove('open');
        });
        container.appendChild(btn);
    });

    // Auto-select first
    setDropdownValue(cameras[0].index, cameras[0].name);
}

function appendFileToDropdown(filepath) {
    const filename  = filepath.split(/[\\/]/).pop();
    const container = document.getElementById('dropdown-camera-items');
    const label     = `📹 ${filename}`;

    // Remove existing file option if any
    container.querySelectorAll('.file-option').forEach(el => el.remove());

    const btn = document.createElement('button');
    btn.className = 'dropdown-item file-option';
    btn.dataset.value = filepath;
    btn.innerHTML = `
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>
        <span>${filename}</span>
    `;
    btn.addEventListener('click', () => {
        setDropdownValue(filepath, filename);
        document.getElementById('dropdown-menu').classList.add('hidden');
        document.getElementById('dropdown-trigger').classList.remove('open');
    });
    container.appendChild(btn);
    setDropdownValue(filepath, filename);
}

// ════════════════════════════════════════════
// PASSWORD TOGGLE
// ════════════════════════════════════════════
function initPasswordToggle() {
    document.getElementById('pw-toggle').addEventListener('click', () => {
        const pw = document.getElementById('password');
        pw.type = pw.type === 'password' ? 'text' : 'password';
    });

    const regToggle = document.getElementById('reg-pw-toggle');
    if (regToggle) {
        regToggle.addEventListener('click', () => {
            const pw = document.getElementById('reg-password');
            pw.type = pw.type === 'password' ? 'text' : 'password';
        });
    }

    const confirmToggle = document.getElementById('reg-confirm-pw-toggle');
    if (confirmToggle) {
        confirmToggle.addEventListener('click', () => {
            const pw = document.getElementById('reg-confirm-password');
            pw.type = pw.type === 'password' ? 'text' : 'password';
        });
    }
}

// ════════════════════════════════════════════
// EVENT BINDINGS
// ════════════════════════════════════════════
function bindEvents() {
    // Login & Auth Toggles
    document.getElementById('login-form').addEventListener('submit', handleLogin);
    document.getElementById('register-form').addEventListener('submit', handleRegister);
    document.getElementById('btn-toggle-auth').addEventListener('click', toggleAuthMode);

    // Nav
    ['dashboard','history','settings'].forEach(id => {
        document.getElementById(`nav-${id}`).addEventListener('click', () => switchPage(id));
    });
    document.getElementById('logout-btn').addEventListener('click', handleLogout);

    // Dashboard
    document.getElementById('btn-refresh').addEventListener('click', loadCameras);
    document.getElementById('dropdown-open-file').addEventListener('click', handleOpenFile);
    document.getElementById('btn-start').addEventListener('click', startMonitoring);
    document.getElementById('btn-stop').addEventListener('click', stopMonitoring);
    document.getElementById('btn-reset').addEventListener('click', resetAlerts);

    // History
    document.getElementById('btn-clear-history').addEventListener('click', clearHistory);

    // Settings sliders
    [
        { id: 'slider-distance', valId: 'val-distance', fmt: v => `${v} px` },
        { id: 'slider-time',     valId: 'val-time',     fmt: v => `${v} s`  },
        { id: 'slider-conf',     valId: 'val-conf',     fmt: v => `${v}%`   },
    ].forEach(({ id, valId, fmt }) => {
        document.getElementById(id).addEventListener('input', e => {
            document.getElementById(valId).textContent = fmt(e.target.value);
        });
    });
    document.getElementById('btn-save-settings').addEventListener('click', applySettings);
}

// ════════════════════════════════════════════
// AUTH
// ════════════════════════════════════════════
async function handleLogin(e) {
    e.preventDefault();
    const btn = document.getElementById('login-btn');
    const errBox = document.getElementById('login-error');
    const errMsg = document.getElementById('login-error-msg');

    btn.textContent = 'Authenticating…';
    btn.disabled = true;
    errBox.classList.add('hidden');

    try {
        const res  = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                username: document.getElementById('username').value,
                password: document.getElementById('password').value,
            }),
        });
        const data = await res.json();
        if (res.ok && data.success) {
            loginSuccess(data.user);
        } else {
            errMsg.textContent = data.error || 'Incorrect credentials. Try again.';
            errBox.classList.remove('hidden');
        }
    } catch {
        errMsg.textContent = 'Cannot reach backend server.';
        errBox.classList.remove('hidden');
    } finally {
        btn.innerHTML = '<span>Access Console</span><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"></line><polyline points="12 5 19 12 12 19"></polyline></svg>';
        btn.disabled = false;
    }
}

function loginSuccess(user) {
    S.loggedIn = true;
    S.user = user || { name: 'Admin', role: 'Operator' };

    const avatarEl = document.getElementById('sidebar-user-avatar');
    const nameEl = document.getElementById('sidebar-user-name');
    const roleEl = document.getElementById('sidebar-user-role');

    if (avatarEl && nameEl && roleEl) {
        nameEl.textContent = S.user.name || 'Admin';
        roleEl.textContent = S.user.role || 'Operator';

        if (S.user.name) {
            const parts = S.user.name.trim().split(/\s+/);
            let initials = '';
            if (parts.length > 0 && parts[0]) initials += parts[0][0].toUpperCase();
            if (parts.length > 1 && parts[1]) initials += parts[1][0].toUpperCase();
            avatarEl.textContent = initials || 'OP';
        } else {
            avatarEl.textContent = 'AD';
        }
    }

    document.getElementById('login-screen').classList.add('hidden');
    document.getElementById('app-container').classList.remove('hidden');
    loadCameras();
    loadSettings();
    startPolling();
}

function toggleAuthMode() {
    const loginForm = document.getElementById('login-form');
    const regForm = document.getElementById('register-form');
    const toggleBtn = document.getElementById('btn-toggle-auth');
    const cardTitle = document.querySelector('.login-title');
    const cardSub = document.querySelector('.login-sub');

    if (loginForm.classList.contains('hidden')) {
        loginForm.classList.remove('hidden');
        regForm.classList.add('hidden');
        toggleBtn.textContent = 'New Registration';
        cardTitle.textContent = 'VigiLens';
        cardSub.textContent = 'AI Surveillance Console — v2.0';
    } else {
        loginForm.classList.add('hidden');
        regForm.classList.remove('hidden');
        toggleBtn.textContent = 'Back to Log In';
        cardTitle.textContent = 'Register User';
        cardSub.textContent = 'Create surveillance operator profile';
    }
}

async function handleRegister(e) {
    e.preventDefault();
    const name = document.getElementById('reg-name').value;
    const phone = document.getElementById('reg-phone').value;
    const role = document.getElementById('reg-role').value;
    const department = document.getElementById('reg-department').value;
    const email = document.getElementById('reg-email').value;
    const password = document.getElementById('reg-password').value;
    const confirmPw = document.getElementById('reg-confirm-password').value;

    const errBox = document.getElementById('reg-error');
    const errMsg = document.getElementById('reg-error-msg');
    const btn = document.getElementById('reg-btn');

    if (password !== confirmPw) {
        errMsg.textContent = 'Passwords do not match.';
        errBox.classList.remove('hidden');
        return;
    }

    btn.textContent = 'Registering…';
    btn.disabled = true;
    errBox.classList.add('hidden');

    try {
        const res = await fetch('/api/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password, name, phone, role, department })
        });
        const data = await res.json();
        if (res.ok && data.success) {
            alert('Account created successfully! You can now log in.');
            toggleAuthMode();
            document.getElementById('username').value = email;
            document.getElementById('password').value = '';
        } else {
            errMsg.textContent = data.error || 'Registration failed.';
            errBox.classList.remove('hidden');
        }
    } catch (err) {
        errMsg.textContent = 'Cannot reach backend server.';
        errBox.classList.remove('hidden');
    } finally {
        btn.innerHTML = '<span>Create Account</span><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"></line><polyline points="12 5 19 12 12 19"></polyline></svg>';
        btn.disabled = false;
    }
}

function handleLogout() {
    stopMonitoring();
    stopPolling();
    S.loggedIn = false;
    localStorage.removeItem('vl_auth');
    document.getElementById('app-container').classList.add('hidden');
    document.getElementById('login-screen').classList.remove('hidden');
    document.getElementById('username').value = '';
    document.getElementById('password').value = '';
    document.getElementById('login-error').classList.add('hidden');
}

// ════════════════════════════════════════════
// NAVIGATION
// ════════════════════════════════════════════
function switchPage(pageId) {
    ['dashboard','history','settings'].forEach(id => {
        document.getElementById(`nav-${id}`).classList.toggle('active', id === pageId);
        document.getElementById(`page-${id}`).classList.toggle('active', id === pageId);
    });
    if (pageId === 'history')  loadHistory();
    if (pageId === 'settings') loadSettings();
}

// ════════════════════════════════════════════
// CAMERAS
// ════════════════════════════════════════════
async function loadCameras() {
    document.getElementById('dropdown-selected').textContent = 'Scanning…';
    try {
        const res  = await fetch('/api/cameras');
        const data = await res.json();
        populateCameraDropdown(data.cameras || []);
    } catch {
        populateCameraDropdown([]);
    }
}

async function handleOpenFile() {
    // Close dropdown first
    document.getElementById('dropdown-menu').classList.add('hidden');
    document.getElementById('dropdown-trigger').classList.remove('open');

    try {
        const res  = await fetch('/api/select_video', { method: 'POST' });
        const data = await res.json();
        if (data.filepath) appendFileToDropdown(data.filepath);
    } catch (err) { console.error(err); }
}

// ════════════════════════════════════════════
// MONITORING
// ════════════════════════════════════════════
async function startMonitoring() {
    try {
        const res  = await fetch('/api/start', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ source: S.source }),
        });
        const data = await res.json();
        if (!data.success) { alert(data.error || 'Failed to start.'); return; }

        S.monitoring = true;
        setMonitoringUI(true);
        document.getElementById('video-stream').src = `/api/video_feed?t=${Date.now()}`;
    } catch { alert('Cannot reach backend server.'); }
}

async function stopMonitoring() {
    if (!S.monitoring) return;
    try { await fetch('/api/stop', { method: 'POST' }); } catch { /* ignore */ }
    S.monitoring = false;
    setMonitoringUI(false);
}

function setMonitoringUI(active) {
    const startBtn  = document.getElementById('btn-start');
    const stopBtn   = document.getElementById('btn-stop');
    const stream    = document.getElementById('video-stream');
    const offline   = document.getElementById('feed-offline');
    const feedDot   = document.querySelector('.feed-dot');
    const feedLabel = document.querySelector('.feed-label');
    const sourceTag = document.getElementById('feed-source-tag');
    const liveTag   = document.getElementById('live-tag');

    startBtn.disabled = active;
    stopBtn.disabled  = !active;

    stream.classList.toggle('hidden', !active);
    offline.classList.toggle('hidden', active);

    feedDot.className = active ? 'feed-dot live' : 'feed-dot idle';
    feedLabel.textContent = active ? 'Monitoring' : 'System Idle';
    sourceTag.textContent = active ? S.sourceName : '— No Source —';

    liveTag.classList.toggle('live-active', active);
}

async function resetAlerts() {
    try {
        await fetch('/api/reset_alerts', { method: 'POST' });
        clearAlertPanel();
        clearObjectsPanel();
        S.knownAlerts.clear();
    } catch (err) { console.error(err); }
}

function clearAlertPanel() {
    const list = document.getElementById('alert-list');
    list.innerHTML = '';
    document.getElementById('no-alerts-msg').classList.remove('hidden');
    document.getElementById('active-alert-count').textContent = '0';
}

function clearObjectsPanel() {
    const grid = document.getElementById('detected-objects-grid');
    grid.classList.add('hidden');
    grid.innerHTML = '';
    document.getElementById('no-objects-msg').classList.remove('hidden');
}

// ════════════════════════════════════════════
// POLLING
// ════════════════════════════════════════════
function startPolling() {
    if (S.pollId) clearInterval(S.pollId);
    S.pollId = setInterval(poll, 400);
}
function stopPolling() {
    clearInterval(S.pollId); S.pollId = null;
}

async function poll() {
    if (!S.loggedIn) return;
    try {
        const res  = await fetch('/api/status');
        const data = await res.json();

        if (S.monitoring && !data.active_monitoring) stopMonitoring();

        // ── Detected Objects ─────────────────────────────────────
        const grid    = document.getElementById('detected-objects-grid');
        const noObjEl = document.getElementById('no-objects-msg');
        const objs    = data.detected_objects || [];

        if (objs.length > 0) {
            noObjEl.classList.add('hidden');
            grid.classList.remove('hidden');
            grid.innerHTML = '';
            objs.forEach(obj => {
                const row = document.createElement('div');
                row.className = 'obj-row';
                row.innerHTML = `
                    <span class="obj-label">${obj.label}</span>
                    <div class="obj-conf-bar">
                        <span class="conf-pill">${(obj.conf * 100).toFixed(0)}%</span>
                    </div>`;
                grid.appendChild(row);
            });
        } else {
            noObjEl.classList.remove('hidden');
            grid.classList.add('hidden');
        }

        // ── Active Alerts ────────────────────────────────────────
        const alerts   = data.active_alerts || [];
        const list     = document.getElementById('alert-list');
        const noAlerts = document.getElementById('no-alerts-msg');
        const badge    = document.getElementById('active-alert-count');
        const navBadge = document.getElementById('history-badge');

        const alertsHash = alerts.map(a => `${a.bag_id}-${a.time}-${a.status}-${a.threat_level}`).join('|');
        if (S.alertsHash !== alertsHash) {
            S.alertsHash = alertsHash;
            list.innerHTML = '';
            if (alerts.length > 0) {
                noAlerts.classList.add('hidden');
                badge.textContent = alerts.length;

                [...alerts].reverse().forEach(a => {
                    const li = document.createElement('li');
                    const threat = (a.threat_level || 'high').toLowerCase();
                    const status = a.status || 'Alert';
                    
                    li.className = `alert-card threat-${threat} status-${status.replace(/\s+/g, '-').toLowerCase()}`;
                    
                    let actionMarkup = '';
                    if (status === 'Alert') {
                        actionMarkup = `
                            <div class="alert-actions" style="margin-top: 8px; display: flex; gap: 8px;">
                                <button type="button" class="action-btn-sm btn-verify" onclick="classifyAlert('${a.bag_id}', 'Verified Threat')">Verify Threat</button>
                                <button type="button" class="action-btn-sm btn-false" onclick="classifyAlert('${a.bag_id}', 'False Alarm')">False Alarm</button>
                            </div>`;
                    } else if (status === 'Verified Threat') {
                        actionMarkup = `
                            <div style="margin-top: 6px; display: flex; align-items: center; gap: 8px;">
                                <span class="status-badge-verified">
                                    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 4px; display: inline-block; vertical-align: middle;"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path></svg>
                                    Verified Threat
                                </span>
                                <button type="button" class="action-btn-sm btn-resolve" onclick="classifyAlert('${a.bag_id}', 'Resolved')">Resolve</button>
                            </div>`;
                    } else if (status === 'Resolved') {
                        actionMarkup = `
                            <div style="margin-top: 6px;">
                                <span class="status-badge-resolved">
                                    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 4px; display: inline-block; vertical-align: middle;"><polyline points="20 6 9 17 4 12"></polyline></svg>
                                    Resolved
                                </span>
                            </div>`;
                    } else {
                        const badgeClass = status === 'False Alarm' ? 'status-badge-false' : 'status-badge-verified';
                        actionMarkup = `
                            <div class="alert-actions-result" style="margin-top: 6px; font-size: 0.72rem; font-weight: 600;">
                                Verification: <span class="${badgeClass}">${status}</span>
                            </div>`;
                    }

                    li.innerHTML = `
                        <div class="alert-card-icon">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>
                        </div>
                        <div style="flex: 1;">
                            <div class="alert-card-title" style="display: flex; justify-content: space-between; align-items: center;">
                                <span>UNATTENDED ${a.object.toUpperCase()}</span>
                                <span class="threat-pill threat-${threat}">${threat}</span>
                            </div>
                            <div class="alert-card-meta">${a.time} · ${a.source || S.sourceName}</div>
                            ${actionMarkup}
                        </div>`;
                    list.appendChild(li);
                });
            } else {
                noAlerts.classList.remove('hidden');
                badge.textContent = '0';
            }
        }

        const histCount = data.alert_history_count || 0;
        if (histCount > 0) {
            navBadge.textContent = histCount;
            navBadge.classList.remove('hidden');
        } else {
            navBadge.classList.add('hidden');
        }

    } catch { /* silent fail during polling */ }
}

// ════════════════════════════════════════════
// HISTORY
// ════════════════════════════════════════════
async function loadHistory() {
    try {
        const res  = await fetch('/api/history');
        const data = await res.json();

        document.getElementById('metric-total-alerts').textContent  = data.total_alerts || 0;
        document.getElementById('metric-today-alerts').textContent  = data.today_alerts || 0;
        document.getElementById('metric-last-alert-type').textContent = data.last_alert_type || '—';

        // Chart
        const counts = {};
        (data.history || []).forEach(e => {
            const k = (e.object || 'unknown').toLowerCase();
            counts[k] = (counts[k] || 0) + 1;
        });
        renderChart(counts);

        // Table
        const tbody = document.getElementById('history-table-body');
        tbody.innerHTML = '';
        const rows = data.history || [];

        if (rows.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="table-empty-cell">No historical alerts recorded.</td></tr>';
            return;
        }

        [...rows].forEach(entry => {
            const tr = document.createElement('tr');
            const threat = (entry.threat_level || 'high').toLowerCase();
            const status = entry.status || 'Alert';
            tr.className = `row-threat-${threat} row-status-${status.replace(/\s+/g, '-').toLowerCase()}`;
            
            let actionMarkup = '';
            if (status === 'Alert') {
                actionMarkup = `
                    <div style="display: flex; gap: 6px;">
                        <button type="button" class="action-btn-sm btn-verify" onclick="classifyHistoryAlert('${entry.bag_id}', 'Verified Threat')">Verify</button>
                        <button type="button" class="action-btn-sm btn-false" onclick="classifyHistoryAlert('${entry.bag_id}', 'False Alarm')">False</button>
                        <button type="button" class="action-btn-sm btn-resolve" onclick="classifyHistoryAlert('${entry.bag_id}', 'Resolved')">Resolve</button>
                    </div>`;
            } else if (status === 'Verified Threat') {
                actionMarkup = `
                    <div style="display: flex; gap: 6px; align-items: center;">
                        <span class="status-badge-verified">
                            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 4px; display: inline-block; vertical-align: middle;"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path></svg>
                            Verified Threat
                        </span>
                        <button type="button" class="action-btn-sm btn-resolve" onclick="classifyHistoryAlert('${entry.bag_id}', 'Resolved')">Resolve</button>
                    </div>`;
            } else if (status === 'Resolved') {
                let resolvedDetails = '';
                if (entry.resolved_by_name || entry.resolved_at) {
                    let timeStr = '';
                    if (entry.resolved_at) {
                        try {
                            const dateObj = new Date(entry.resolved_at);
                            timeStr = dateObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) + ' ' + dateObj.toLocaleDateString([], { month: 'short', day: 'numeric' });
                        } catch (e) {
                            timeStr = entry.resolved_at;
                        }
                    }
                    const nameStr = entry.resolved_by_name && entry.resolved_by_name !== '-' ? `by ${entry.resolved_by_name}` : '';
                    resolvedDetails = `<span style="display: block; font-size: 0.68rem; color: var(--c-text-3); margin-top: 3px;">Resolved ${timeStr} ${nameStr}</span>`;
                }
                actionMarkup = `
                    <div>
                        <span class="status-badge-resolved">
                            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 4px; display: inline-block; vertical-align: middle;"><polyline points="20 6 9 17 4 12"></polyline></svg>
                            Resolved
                        </span>
                        ${resolvedDetails}
                    </div>`;
            } else {
                if (status === 'False Alarm') {
                    actionMarkup = `
                        <span class="status-badge-false">
                            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 4px; display: inline-block; vertical-align: middle;"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>
                            False Alarm
                        </span>`;
                } else {
                    const badgeClass = status === 'False Alarm' ? 'status-badge-false' : 'status-badge-verified';
                    actionMarkup = `<span class="${badgeClass}">${status}</span>`;
                }
            }

            tr.innerHTML = `
                <td>${entry.date || '—'}</td>
                <td>${entry.time}</td>
                <td style="font-weight:600;text-transform:capitalize;color:var(--c-text)">${entry.object}</td>
                <td>${entry.source || 'Camera 0'}</td>
                <td>
                    <span class="threat-pill threat-${threat}">
                        <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="margin-right: 4px; display: inline-block; vertical-align: middle;"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path></svg>
                        ${threat}
                    </span>
                </td>
                <td>${actionMarkup}</td>`;
            tbody.appendChild(tr);
        });
    } catch (err) { console.error(err); }
}

function renderChart(counts) {
    const ctx    = document.getElementById('alert-chart').getContext('2d');
    const labels = Object.keys(counts).map(l => l.charAt(0).toUpperCase() + l.slice(1));
    const values = Object.values(counts);
    const palette = ['#ef4444','#3b82f6','#f59e0b','#10b981','#a78bfa'];

    if (S.chart) S.chart.destroy();

    S.chart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Alerts',
                data: values,
                backgroundColor: palette.slice(0, labels.length).map(c => c + '28'),
                borderColor:     palette.slice(0, labels.length),
                borderWidth: 2,
                borderRadius: 8,
                borderSkipped: false,
            }],
        },
        options: {
            responsive: true, maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: 'rgba(12,17,32,0.95)',
                    titleColor: '#f1f5f9', bodyColor: '#94a3b8',
                    borderColor: 'rgba(255,255,255,0.08)', borderWidth: 1,
                    padding: 10, cornerRadius: 8,
                },
            },
            scales: {
                x: {
                    ticks: { color: '#64748b', font: { family: 'Outfit', size: 12, weight: '600' } },
                    grid: { display: false },
                    border: { color: 'rgba(255,255,255,0.06)' },
                },
                y: {
                    ticks: { color: '#64748b', font: { family: 'Outfit', size: 11 }, stepSize: 1 },
                    grid: { color: 'rgba(255,255,255,0.04)' },
                    border: { display: false },
                    beginAtZero: true,
                },
            },
        },
    });
}

async function clearHistory() {
    if (!confirm('Permanently erase the entire alert history log (including the CSV file)?')) return;
    try {
        const res = await fetch('/api/clear_history', { method: 'POST' });
        if ((await res.json()).success) {
            loadHistory();
            document.getElementById('history-badge').classList.add('hidden');
        }
    } catch (err) { console.error(err); }
}

// ════════════════════════════════════════════
// SETTINGS
// ════════════════════════════════════════════
async function loadSettings() {
    try {
        const res  = await fetch('/api/settings');
        const data = await res.json();

        const d = document.getElementById('slider-distance');
        const t = document.getElementById('slider-time');
        const c = document.getElementById('slider-conf');

        d.value = data.distance_threshold;
        t.value = data.time_threshold;
        c.value = Math.round(data.conf_threshold * 100);

        document.getElementById('val-distance').textContent = `${data.distance_threshold} px`;
        document.getElementById('val-time').textContent     = `${data.time_threshold} s`;
        document.getElementById('val-conf').textContent     = `${Math.round(data.conf_threshold * 100)}%`;
    } catch (err) { console.error(err); }
}

async function applySettings() {
    const payload = {
        distance_threshold: parseInt(document.getElementById('slider-distance').value),
        time_threshold:     parseInt(document.getElementById('slider-time').value),
        conf_threshold:     parseInt(document.getElementById('slider-conf').value) / 100,
    };
    try {
        const res  = await fetch('/api/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (data.success) {
            const banner = document.getElementById('settings-saved-banner');
            banner.classList.remove('hidden');
            setTimeout(() => banner.classList.add('hidden'), 3500);
        }
    } catch (err) { console.error(err); }
}

// ════════════════════════════════════════════
// ALERT CLASSIFICATION HELPERS
// ════════════════════════════════════════════
window.classifyAlert = async function(bagId, newStatus) {
    if (!bagId) {
        alert("Invalid Bag ID.");
        return;
    }
    try {
        const res = await fetch('/api/update_alert_status', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ bag_id: bagId, status: newStatus, resolved_by: S.user ? S.user.id : null })
        });
        const data = await res.json();
        if (res.ok && data.success) {
            S.alertsHash = null; // force redraw
            poll();
        } else {
            alert(data.error || 'Failed to update alert status.');
        }
    } catch (err) {
        console.error(err);
        alert('Network error updating alert status.');
    }
};

window.classifyHistoryAlert = async function(bagId, newStatus) {
    if (!bagId || bagId === 'undefined' || bagId === '') {
        alert("Older offline alerts do not support online classification modifications.");
        return;
    }
    try {
        const res = await fetch('/api/update_alert_status', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ bag_id: bagId, status: newStatus, resolved_by: S.user ? S.user.id : null })
        });
        const data = await res.json();
        if (res.ok && data.success) {
            loadHistory();
        } else {
            alert(data.error || 'Failed to update alert status.');
        }
    } catch (err) {
        console.error(err);
        alert('Network error updating alert status.');
    }
};
