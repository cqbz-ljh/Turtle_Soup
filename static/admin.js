const $ = (id) => document.getElementById(id);

let releasedCache = [];

function createIcon(name) {
    const icon = document.createElement('span');
    icon.className = 'iconify';
    icon.dataset.icon = name;
    return icon;
}

function scanIcons(target = document) {
    if (window.Iconify) window.Iconify.scan(target);
}

function uiDialog({title = '提示', message = '', confirm = false, confirmLabel = '确定'}) {
    return new Promise((resolve) => {
        const dialog = document.createElement('dialog');
        dialog.className = 'manga-dialog feedback-dialog';
        const panel = document.createElement('div');
        const kicker = document.createElement('span');
        kicker.className = 'issue-no';
        kicker.textContent = confirm ? 'CONFIRM ACTION' : 'SYSTEM NOTICE';
        const heading = document.createElement('h2');
        heading.textContent = title;
        const copy = document.createElement('p');
        copy.className = 'dialog-copy';
        copy.textContent = message;
        const actions = document.createElement('div');
        actions.className = 'form-actions dialog-actions';

        const close = (value) => {
            if (dialog.open) dialog.close();
            dialog.remove();
            resolve(value);
        };

        if (confirm) {
            const cancel = document.createElement('button');
            cancel.className = 'action-button action-secondary';
            cancel.type = 'button';
            cancel.textContent = '取消';
            cancel.addEventListener('click', () => close(false));
            actions.append(cancel);
        }
        const ok = document.createElement('button');
        ok.className = confirm ? 'action-button btn-danger' : 'action-button action-primary';
        ok.type = 'button';
        ok.textContent = confirmLabel;
        ok.addEventListener('click', () => close(true));
        actions.append(ok);
        panel.append(kicker, heading, copy, actions);
        dialog.append(panel);

        dialog.addEventListener('cancel', (event) => {
            event.preventDefault();
            close(false);
        });
        dialog.addEventListener('click', (event) => {
            if (event.target === dialog) close(false);
        });
        document.body.append(dialog);
        dialog.showModal();
        ok.focus();
    });
}

function uiAlert(message, title = '提示') {
    return uiDialog({title, message});
}

function uiConfirm(message, title = '确认操作', confirmLabel = '确定') {
    return uiDialog({title, message, confirm: true, confirmLabel});
}

function showResult(id, message, type) {
    const target = $(id);
    target.textContent = message;
    target.className = `inline-result ${type}`;
    window.setTimeout(() => {
        if (target.textContent === message) target.textContent = '';
    }, 3200);
}

async function deleteRoom(code) {
    const confirmed = await uiConfirm('房间内的所有调查员会被移出，当前房间状态将被永久清除。', `强制关闭 ${code}`, '确认关闭');
    if (!confirmed) return;
    try {
        const response = await fetch('/admin/delete_room', {
            method: 'POST',
            headers: {'Content-Type': 'application/x-www-form-urlencoded'},
            body: `code=${encodeURIComponent(code)}`,
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '操作失败');
        window.location.reload();
    } catch (error) {
        uiAlert(error.message || '网络错误', '关闭失败');
    }
}

function appendCell(row, content, className = '') {
    const cell = document.createElement('td');
    if (className) cell.className = className;
    if (content instanceof Node) cell.append(content);
    else cell.textContent = content;
    row.append(cell);
    return cell;
}

function renderStories(stories) {
    const tbody = document.querySelector('#released-stories-table tbody');
    tbody.replaceChildren();
    if (!stories.length) {
        const row = document.createElement('tr');
        const cell = document.createElement('td');
        cell.className = 'table-empty';
        cell.colSpan = 4;
        cell.textContent = '暂无公开案件';
        row.append(cell);
        tbody.append(row);
        return;
    }

    stories.forEach((story) => {
        const row = document.createElement('tr');
        appendCell(row, story.name || '无名称');
        const id = document.createElement('code');
        id.className = 'table-code muted-code';
        id.textContent = story.id || '';
        appendCell(row, id);
        appendCell(row, story.filename || '', 'filename-cell');

        const remove = document.createElement('button');
        remove.className = 'btn-danger compact-button';
        remove.type = 'button';
        remove.append(createIcon('lucide:trash-2'), document.createTextNode('删除'));
        remove.addEventListener('click', () => deleteReleased(story.filename));
        appendCell(row, remove);
        tbody.append(row);
    });
    scanIcons(tbody);
}

function filterReleasedStories(query) {
    const normalized = query.trim().toLocaleLowerCase('zh-CN');
    const filtered = releasedCache.filter((story) => {
        if (!normalized) return true;
        return [story.name, story.id, story.filename].some((value) => String(value || '').toLocaleLowerCase('zh-CN').includes(normalized));
    });
    renderStories(filtered);
}

async function loadReleasedStories() {
    try {
        const response = await fetch('/api/get_plaza_stories');
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '读取失败');
        releasedCache = Array.isArray(data.stories) ? data.stories : [];
        $('total-stories-count').textContent = String(releasedCache.length);
        filterReleasedStories($('released-search').value);
    } catch (error) {
        $('total-stories-count').textContent = '!';
        renderStories([]);
        uiAlert(error.message || '故事库读取失败', '读取失败');
    }
}

async function deleteReleased(filename) {
    const confirmed = await uiConfirm('删除后无法从故事广场恢复此案件文件。', '永久删除案件', '确认删除');
    if (!confirmed) return;
    const formData = new FormData();
    formData.append('filename', filename);
    try {
        const response = await fetch('/api/delete_released_story', {method: 'POST', body: formData});
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '删除失败');
        await loadReleasedStories();
    } catch (error) {
        uiAlert(error.message || '网络错误', '删除失败');
    }
}

async function loadOptions() {
    try {
        const response = await fetch('/api/get_admin_options');
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '配置读取失败');
        const options = data.options || {};
        $('opt-models').value = (options.models || []).join('\n');
        $('opt-base-urls').value = (options.base_urls || []).join('\n');
        $('opt-api-keys').value = (options.api_keys || []).join('\n');
        $('opt-api-keys').classList.add('masked-secret');
        $('toggle-api-keys').textContent = '显示';
    } catch (_) {
        showResult('opt-result', '配置读取失败', 'error');
    }
}

function toggleApiKeysVisibility() {
    const masked = $('opt-api-keys').classList.toggle('masked-secret');
    $('toggle-api-keys').textContent = masked ? '显示' : '隐藏';
}

function lines(value) {
    return value.split(/\n+/).map((item) => item.trim()).filter(Boolean);
}

async function saveOptions() {
    try {
        const response = await fetch('/api/save_options', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                models: lines($('opt-models').value),
                base_urls: lines($('opt-base-urls').value),
                api_keys: lines($('opt-api-keys').value),
            }),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '保存失败');
        showResult('opt-result', '配置已保存', 'success');
    } catch (error) {
        showResult('opt-result', error.message || '网络错误', 'error');
    }
}

async function loadAnnouncements() {
    try {
        const response = await fetch('/api/get_announcements');
        const data = await response.json();
        if (response.ok) $('ann-content').value = data.content || '';
    } catch (_) {
        showResult('ann-result', '公告读取失败', 'error');
    }
}

async function saveAnnouncements() {
    try {
        const response = await fetch('/api/save_announcements', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({content: $('ann-content').value}),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '发布失败');
        showResult('ann-result', '公告已发布', 'success');
    } catch (error) {
        showResult('ann-result', error.message || '网络错误', 'error');
    }
}

async function loadPlazaPasswordStatus() {
    try {
        const response = await fetch('/api/get_plaza_password_status');
        const data = await response.json();
        if (response.ok) {
            $('plaza-password-status').textContent = data.set ? '发布口令：已设置' : '发布口令：未设置（广场发布功能不可用）';
            $('plaza-password-status').className = `inline-result ${data.set ? 'success' : ''}`;
        } else {
            throw new Error(data.error || '状态读取失败');
        }
    } catch (error) {
        $('plaza-password-status').textContent = error.message || '状态读取失败';
        $('plaza-password-status').className = 'inline-result error';
    }
}

function togglePlazaPasswordVisibility() {
    const field = $('plaza-password');
    const masked = field.type === 'password';
    field.type = masked ? 'text' : 'password';
    $('toggle-plaza-password').textContent = masked ? '隐藏' : '显示';
}

async function savePlazaPassword() {
    const password = $('plaza-password').value;
    const confirm = $('plaza-password-confirm').value;
    if (!password) return showResult('plaza-password-result', '请填写发布口令', 'error');
    if (password.length < 6) return showResult('plaza-password-result', '发布口令至少6个字符', 'error');
    if (password !== confirm) return showResult('plaza-password-result', '两次输入不一致', 'error');
    try {
        const response = await fetch('/api/save_plaza_password', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({password, confirm}),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '保存失败');
        $('plaza-password').value = '';
        $('plaza-password-confirm').value = '';
        await loadPlazaPasswordStatus();
        showResult('plaza-password-result', '发布口令已保存', 'success');
    } catch (error) {
        showResult('plaza-password-result', error.message || '网络错误', 'error');
    }
}

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.room-delete-button').forEach((button) => {
        button.addEventListener('click', () => deleteRoom(button.dataset.roomCode));
    });
    $('released-search').addEventListener('input', (event) => filterReleasedStories(event.target.value));
    $('released-refresh').addEventListener('click', loadReleasedStories);
    $('toggle-api-keys').addEventListener('click', toggleApiKeysVisibility);
    $('save-options-btn').addEventListener('click', saveOptions);
    $('save-announcements-btn').addEventListener('click', saveAnnouncements);
    $('toggle-plaza-password').addEventListener('click', togglePlazaPasswordVisibility);
    $('save-plaza-password-btn').addEventListener('click', savePlazaPassword);
    loadReleasedStories();
    loadOptions();
    loadAnnouncements();
    loadPlazaPasswordStatus();
});
