const byId = (id) => document.getElementById(id);
const dateTimeFormat = new Intl.DateTimeFormat('ja-JP', {
  timeZone: 'Asia/Tokyo',
  dateStyle: 'short',
  timeStyle: 'medium'
});
const timeFormat = new Intl.DateTimeFormat('ja-JP', {
  timeZone: 'Asia/Tokyo',
  hour: '2-digit',
  minute: '2-digit'
});

let session;
let refreshing = false;
let refreshPending = false;

async function requestJson(url, options) {
  const response = await fetch(url, options);
  if (response.redirected || response.status === 401) {
    location.href = '/login';
    throw new Error('もう一度ログインしてください');
  }
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.message || '処理できませんでした。更新して再度お試しください');
  }
  return data;
}

function showMessage(text, isError = false) {
  const message = byId('message');
  message.textContent = text;
  message.className = 'small mb-0 mt-2 ' + (isError ? 'text-danger' : 'text-success');
}

function addCell(row, text = '') {
  const cell = row.insertCell();
  cell.textContent = text;
  return cell;
}

function addDateAndOperator(row, timestamp, operator) {
  const cell = addCell(row);
  if (!timestamp) {
    cell.textContent = '—';
    return;
  }
  const time = document.createElement('time');
  time.dateTime = timestamp;
  time.textContent = dateTimeFormat.format(new Date(timestamp));

  const name = document.createElement('span');
  name.className = 'd-block small text-body-secondary';
  name.textContent = operator;
  cell.append(time, name);
}

function renderLoans(loans) {
  const rows = document.createDocumentFragment();
  for (const loan of loans) {
    const row = document.createElement('tr');
    const returned = Boolean(loan.returnedAt);
    addCell(row, loan.studentId);
    addCell(row, loan.documentType === 'PASSPORT' ? 'パスポート' : '在留カード');

    const status = document.createElement('span');
    status.className = returned ? 'badge text-bg-secondary' : 'badge text-bg-primary';
    status.textContent = returned ? '返却済み' : '貸出中';
    addCell(row).append(status);

    addDateAndOperator(row, loan.borrowedAt, loan.borrowedBy);
    addDateAndOperator(row, loan.returnedAt, loan.returnedBy);
    rows.append(row);
  }
  byId('rows').replaceChildren(rows);
  byId('empty').hidden = loans.length !== 0;
  byId('record-count').textContent = String(loans.length).padStart(2, '0');
  byId('sync-status').textContent = '更新済み · ' + timeFormat.format(new Date());
}

async function refreshLoans() {
  // A filter change during a request gets one follow-up with the latest filters.
  if (refreshing) {
    refreshPending = true;
    return;
  }

  refreshing = true;
  try {
    const filters = new URLSearchParams({
      student: byId('student').value.trim(),
      active: byId('scope').value,
      document_type: byId('document-type').value
    });
    const loans = await requestJson('/api/loans?' + filters);
    renderLoans(loans);
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    refreshing = false;
    if (refreshPending) {
      refreshPending = false;
      refreshLoans();
    }
  }
}

async function submitCommand(event) {
  event.preventDefault();
  const submit = byId('submit');
  if (!session || submit.disabled) return;

  const input = byId('command');
  submit.disabled = true;
  try {
    const result = await requestJson('/api/commands', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        [session.header]: session.token
      },
      body: JSON.stringify({command: input.value})
    });
    showMessage(result.message);
    input.value = '';
    await refreshLoans();
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    submit.disabled = false;
    input.focus();
  }
}

async function logout() {
  if (!session) return;
  try {
    const response = await fetch('/logout', {
      method: 'POST',
      headers: {[session.header]: session.token}
    });
    if (!response.ok && response.status !== 401) {
      throw new Error('ログアウトできませんでした。');
    }
    location.href = '/login';
  } catch (error) {
    showMessage(error.message, true);
  }
}

async function initialize() {
  try {
    session = await requestJson('/api/session');
    byId('operator').textContent = session.operator;
    await refreshLoans();
    setInterval(refreshLoans, 15000);
  } catch (error) {
    showMessage(error.message, true);
  }
}

byId('entry').addEventListener('submit', submitCommand);
byId('refresh').addEventListener('click', refreshLoans);
byId('scope').addEventListener('change', refreshLoans);
byId('document-type').addEventListener('change', refreshLoans);
byId('student').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') refreshLoans();
});
byId('logout').addEventListener('click', logout);
initialize();
