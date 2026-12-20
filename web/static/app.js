// --- state ---
let loggedIn = false;

// --- elements ---
const loginView = document.getElementById('login-view');
const scannerView = document.getElementById('scanner-view');
const loginForm = document.getElementById('login-form');
const loginUser = document.getElementById('login-user');
const loginPass = document.getElementById('login-pass');
const loginError = document.getElementById('login-error');
const logoutBtn = document.getElementById('logout-btn');
const fileInput = document.getElementById('file-input');
const uploadArea = document.getElementById('upload-area');
const mapSelect = document.getElementById('map-select');
const scanBtn = document.getElementById('scan-btn');
const resultsArea = document.getElementById('results-area');

const MAP_NAMES = { dc: 'Washington D.C.', ny: 'New York', bk: 'Brooklyn', cp: 'Central Park' };

// --- auth ---
loginForm.addEventListener('submit', async (e) => {
  e.preventDefault();
  loginError.classList.add('hidden');
  try {
    const res = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: loginUser.value, password: loginPass.value }),
    });
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      showLoginError(j.error || 'Login failed');
      return;
    }
    enterScanner();
  } catch {
    showLoginError('Network error');
  }
});

logoutBtn.addEventListener('click', async () => {
  await fetch('/api/logout', { method: 'POST' });
  exitScanner();
});

function showLoginError(msg) {
  loginError.textContent = msg;
  loginError.classList.remove('hidden');
}

function enterScanner() {
  loggedIn = true;
  loginView.classList.add('hidden');
  scannerView.classList.remove('hidden');
  logoutBtn.classList.remove('hidden');
}

function exitScanner() {
  loggedIn = false;
  scannerView.classList.add('hidden');
  loginView.classList.remove('hidden');
  logoutBtn.classList.add('hidden');
  resultsArea.innerHTML = '';
}

// Check if already logged in (session cookie from previous load)
(async () => {
  try {
    const res = await fetch('/api/health');
    if (res.ok) {
      // Try a benign authenticated check — if health passes we probe auth state
      // by attempting a 0-byte scan which will return 401 if not logged in
      const probe = await fetch('/api/scan', { method: 'POST', body: new Uint8Array(0) });
      if (probe.status !== 401) enterScanner();
    }
  } catch { /* ignore — stay on login */ }
})();

// --- file drop & pick ---
uploadArea.addEventListener('dragover', (e) => { e.preventDefault(); uploadArea.classList.add('drag-over'); });
uploadArea.addEventListener('dragleave', () => uploadArea.classList.remove('drag-over'));
uploadArea.addEventListener('drop', (e) => {
  e.preventDefault();
  uploadArea.classList.remove('drag-over');
  const files = [...e.dataTransfer.files].filter(f => f.type.startsWith('image/'));
  if (files.length) scanFiles(files);
});

fileInput.addEventListener('change', () => {
  if (fileInput.files.length) scanFiles([...fileInput.files]);
  fileInput.value = '';
});

scanBtn.addEventListener('click', () => fileInput.click());

// --- scanning ---
async function scanFiles(files) {
  const mode = document.getElementById('scan-mode').value;
  const city = mapSelect.value;
  for (const file of files) {
    const card = createPendingCard(file.name);
    resultsArea.prepend(card);
    try {
      const data = await file.arrayBuffer();
      const url = `/api/scan?${new URLSearchParams({map: city, mode})}`;
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': file.type || 'application/octet-stream' },
        body: data,
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) {
        if (res.status === 401) { exitScanner(); return; }
        fillCardError(card, json?.error || `HTTP ${res.status}`);
      } else {
        fillCardResult(card, json, mode);
      }
    } catch (err) {
      fillCardError(card, err.message || 'Network error');
    }
  }
}

// --- card rendering ---
function createPendingCard(filename) {
  const card = document.createElement('div');
  card.className = 'result-card';
  card.innerHTML = `
    <div class="result-card-header">
      <span class="spinner"></span>
      <h3>${escHtml(filename)}</h3>
    </div>`;
  return card;
}

function fillCardError(card, msg) {
  card.innerHTML = `
    <div class="result-card-header">
      <h3 class="error">${escHtml(msg)}</h3>
    </div>`;
}

function fillCardResult(card, data, mode) {
  const storage = mode !== 'save' ? 'Test only' : data.saved ? 'Saved' : 'Save failed';
  const mapName = MAP_NAMES[data.map] || data.map.toUpperCase();
  const rows = Object.entries(data.results)
    .map(([id, r]) => renderRow(id, r))
    .join('');

  card.innerHTML = `
    <div class="result-card-header">
      <span class="map-badge">${escHtml(data.map)}</span>
      <h3>${escHtml(mapName)}</h3>
      <span class="${storage === 'Save failed' ? 'error' : ''}">${storage}</span>
      <span class="elapsed">${data.elapsedMs} ms</span>
    </div>
    <table>
      <thead><tr><th>Location</th><th>Loot</th><th>Score</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function renderRow(id, r) {
  const name = r.top?.[0]?.name || '—';
  const statusClass = r.status === 'candidate' ? 'status-found'
    : ['review', 'ambiguous'].includes(r.status) ? 'status-ambiguous'
    : 'status-unknown';
  const label = r.status === 'candidate' ? name : `${r.status} — suggestion: ${name}`;
  const warning = (r.warnings || []).join(' ');
  const score = r.score ?? 0;
  const barWidth = Math.round(score * 60);
  return `<tr>
    <td>${escHtml(r.location || id)}</td>
    <td class="${statusClass}">${escHtml(label)}
      ${warning ? `<br><small>${escHtml(warning)}</small>` : ''}</td>
    <td>${(score * 100).toFixed(1)}%<span class="score-bar" style="width:${barWidth}px"></span></td>
  </tr>`;
}

function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}
