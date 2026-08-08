let socket = null;
let roomCode = '';
let nickname = '';
let roomOwner = '';
let isOwner = false;
let storyKey = '';
let messages = [];
let chatMessages = [];
let queueState = {active: null, pending: [], locked: false};
let personalClues = [];
let roomResolved = false;
let chatUnread = 0;
let tabUnread = 0;
let heartbeatTimer = null;
let editingClueIndex = -1;
let confirmResolver = null;
let lastResetCaseId = '';

const followState = {
    ruling: {initialized: false, unseen: 0},
    chat: {initialized: false, unseen: 0},
};

const baseDocumentTitle = '海龟汤 - AI 悬疑推理';

const $ = (id) => document.getElementById(id);

function iconElement(name) {
    const icon = document.createElement('span');
    icon.className = 'iconify';
    icon.dataset.icon = name;
    return icon;
}

function toast(message, type = 'info') {
    const item = document.createElement('div');
    item.className = `toast ${type}`;
    item.textContent = message;
    $('toast-region').append(item);
    window.setTimeout(() => item.remove(), 3600);
}

function markUnread(message, type = 'info') {
    if (document.hidden) {
        tabUnread += 1;
        document.title = `(${tabUnread}) ${baseDocumentTitle}`;
        return;
    }
    toast(message, type);
}

function clearTabUnread() {
    tabUnread = 0;
    document.title = baseDocumentTitle;
}

function showPage(name) {
    ['home', 'create', 'join', 'room'].forEach((page) => {
        const element = $(`page-${page}`);
        if (element) element.hidden = page !== name;
    });
    document.body.classList.toggle('room-mode', name === 'room');
    if (name !== 'room') {
        const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        window.scrollTo({top: 0, behavior: reducedMotion ? 'auto' : 'smooth'});
    }
}

function noteStorageKey(caseId = storyKey) {
    return `turtle-soup:notes:${roomCode}:${nickname}:${caseId}`;
}

function activeCaseStorageKey() {
    return `turtle-soup:active-case:${roomCode}:${nickname}`;
}

function adoptCaseId(caseId) {
    const nextCaseId = String(caseId || '').trim();
    if (!nextCaseId) return false;
    const previousRuntimeCase = storyKey;
    const previousStoredCase = localStorage.getItem(activeCaseStorageKey()) || '';
    [previousRuntimeCase, previousStoredCase].forEach((previousCase) => {
        if (previousCase && previousCase !== nextCaseId) {
            localStorage.removeItem(noteStorageKey(previousCase));
        }
    });
    localStorage.setItem(activeCaseStorageKey(), nextCaseId);
    storyKey = nextCaseId;
    return Boolean(previousRuntimeCase && previousRuntimeCase !== nextCaseId);
}

function loadPersonalClues() {
    try {
        personalClues = JSON.parse(localStorage.getItem(noteStorageKey()) || '[]');
        if (!Array.isArray(personalClues)) personalClues = [];
        personalClues = personalClues.map((clue) => clue?.type === 'neutral' ? {...clue, label: '不重要'} : clue);
    } catch (_) {
        personalClues = [];
    }
    renderClues();
}

function savePersonalClues() {
    if (!storyKey) return;
    localStorage.setItem(noteStorageKey(), JSON.stringify(personalClues));
}

function isNearBottom(element, threshold = 72) {
    return element.scrollHeight - element.scrollTop - element.clientHeight <= threshold;
}

function updateJumpIndicator(kind) {
    const state = followState[kind];
    const button = $(kind === 'ruling' ? 'jump-latest-btn' : 'chat-jump-latest-btn');
    const label = $(kind === 'ruling' ? 'jump-latest-count' : 'chat-jump-latest-count');
    button.hidden = state.unseen <= 0;
    label.textContent = state.unseen > 0 ? `${state.unseen} 条新记录 / 回到最新` : '回到最新';
}

function clearFollowNotice(kind) {
    followState[kind].unseen = 0;
    updateJumpIndicator(kind);
}

function jumpToLatest(kind) {
    const element = $(kind === 'ruling' ? 'comic-feed' : 'chat-box-chat');
    element.scrollTop = element.scrollHeight;
    followState[kind].initialized = true;
    clearFollowNotice(kind);
}

function answerType(reply) {
    const content = String(reply || '').trim();
    if (content.startsWith('是')) return {type: 'yes', label: '是'};
    if (content.startsWith('不是')) return {type: 'no', label: '不是'};
    if (content.startsWith('不重要')) return {type: 'neutral', label: '不重要'};
    return null;
}

function renderClues() {
    const list = $('clue-list');
    list.replaceChildren();
    if (!personalClues.length) {
        const empty = document.createElement('div');
        empty.className = 'clue-empty';
        empty.textContent = '你的裁定笔记会保存在这里';
        list.append(empty);
        return;
    }
    personalClues.slice().reverse().forEach((clue, reverseIndex) => {
        const index = personalClues.length - reverseIndex - 1;
        const item = document.createElement('div');
        item.className = 'clue-item';
        const tag = document.createElement('span');
        tag.className = `clue-tag ${clue.type}`;
        tag.textContent = clue.label;
        const text = document.createElement('p');
        text.textContent = clue.question;
        const actions = document.createElement('div');
        actions.className = 'clue-actions';
        const edit = document.createElement('button');
        edit.type = 'button';
        edit.title = '编辑笔记';
        edit.setAttribute('aria-label', '编辑笔记');
        edit.append(iconElement('lucide:pencil'));
        edit.addEventListener('click', () => editClue(index));
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.title = '删除笔记';
        remove.setAttribute('aria-label', '删除笔记');
        remove.append(iconElement('lucide:trash-2'));
        remove.addEventListener('click', () => {
            personalClues.splice(index, 1);
            savePersonalClues();
            renderClues();
        });
        actions.append(edit, remove);
        item.append(tag, text, actions);
        list.append(item);
    });
    if (window.Iconify) window.Iconify.scan(list);
}

function editClue(index) {
    const clue = personalClues[index];
    if (!clue) return;
    editingClueIndex = index;
    $('clue-edit-input').value = clue.question;
    const selected = document.querySelector(`input[name="clue-edit-verdict"][value="${clue.type}"]`);
    if (selected) selected.checked = true;
    $('clue-edit-modal').showModal();
    $('clue-edit-input').focus();
}

function submitClueEdit(event) {
    event.preventDefault();
    const clue = personalClues[editingClueIndex];
    const question = $('clue-edit-input').value.trim();
    const selected = document.querySelector('input[name="clue-edit-verdict"]:checked');
    if (!clue || !question || !selected) return;
    const type = selected.value;
    const label = type === 'yes' ? '是' : type === 'no' ? '不是' : '不重要';
    personalClues[editingClueIndex] = {question, type, label};
    savePersonalClues();
    renderClues();
    editingClueIndex = -1;
    $('clue-edit-modal').close();
}

function closeClueEdit() {
    editingClueIndex = -1;
    $('clue-edit-modal').close();
}

function confirmAction(message, title = '确认操作', confirmLabel = '确认') {
    if (confirmResolver) settleConfirm(false);
    $('confirm-title').textContent = title;
    $('confirm-copy').textContent = message;
    $('confirm-ok-btn').textContent = confirmLabel;
    $('confirm-dialog').showModal();
    return new Promise((resolve) => { confirmResolver = resolve; });
}

function settleConfirm(confirmed) {
    if ($('confirm-dialog').open) $('confirm-dialog').close();
    const resolve = confirmResolver;
    confirmResolver = null;
    if (resolve) resolve(confirmed);
}

function addPersonalClue(question, reply) {
    const verdict = answerType(reply);
    if (!question || !verdict || personalClues.some((clue) => clue.question === question && clue.label === verdict.label)) return;
    personalClues.push({question, ...verdict});
    savePersonalClues();
    renderClues();
}

function messageQuestion(message) {
    if (message.question_id) {
        const matched = messages.find((item) => item.id === message.question_id);
        if (matched) return matched.content;
    }
    for (let index = messages.length - 1; index >= 0; index -= 1) {
        if (messages[index].role === 'user') return messages[index].content;
    }
    return '';
}

function renderComic(options = {}) {
    if (typeof options === 'boolean') options = {forceLatest: options};
    const feed = $('comic-feed');
    const state = followState.ruling;
    const oldScrollTop = feed.scrollTop;
    const shouldFollow = Boolean(options.forceLatest) || !state.initialized || isNearBottom(feed);
    feed.replaceChildren();
    if (!messages.length) {
        const empty = document.createElement('div');
        empty.className = 'comic-empty';
        empty.textContent = '本话尚未开始。提交第一个问题，主持人会给出裁定。';
        feed.append(empty);
    } else {
        const records = [];
        const questionById = new Map();
        let lastUnjudged = null;
        messages.forEach((message) => {
            if (message.role === 'user') {
                const record = {kind: 'question', message, reply: null};
                records.push(record);
                if (message.id) questionById.set(message.id, record);
                lastUnjudged = record;
                return;
            }
            if (message.role === 'assistant') {
                const record = (message.question_id && questionById.get(message.question_id)) || lastUnjudged;
                if (record) {
                    record.reply = message;
                    lastUnjudged = null;
                }
                return;
            }
            records.push({kind: message.role, message});
        });
        let questionNumber = 0;
        records.forEach((record) => {
            const panel = document.createElement('article');
            if (record.kind === 'question') {
                questionNumber += 1;
                panel.className = 'judgement-card';
                const header = document.createElement('div');
                header.className = 'judgement-header';
                const order = document.createElement('span');
                order.textContent = `QUESTION ${String(questionNumber).padStart(2, '0')}`;
                const author = document.createElement('b');
                author.textContent = record.message.nickname || '调查员';
                header.append(order, author);
                const question = document.createElement('p');
                question.className = 'judgement-question';
                question.textContent = record.message.content;
                const ruling = document.createElement('div');
                ruling.className = 'judgement-ruling';
                const result = record.reply && answerType(record.reply.content);
                const badge = document.createElement('span');
                badge.className = `verdict-badge verdict-${result ? result.type : record.reply ? 'unknown' : 'pending'}`;
                badge.textContent = result ? result.label : record.reply ? '裁定异常' : '裁定中';
                ruling.append(badge);
                panel.append(header, question, ruling);
            } else {
                const verdictFailed = record.kind === 'verdict' && String(record.message.content || '').includes('错误');
                panel.className = `comic-panel ${record.kind === 'verdict' ? `verdict ${verdictFailed ? 'failed' : 'passed'}` : 'system'}`;
                const label = document.createElement('div');
                label.className = 'panel-label';
                label.textContent = record.kind === 'resolution' ? `${record.message.nickname} 提交了故事还原` : record.kind === 'verdict' ? '结案裁定' : '案件记录';
                const content = document.createElement('p');
                content.textContent = record.message.content;
                panel.append(label, content);
            }
            feed.append(panel);
        });
    }
    const questions = messages.filter((message) => message.role === 'user').length;
    $('question-count').textContent = String(questions);
    if (options.resetNotice) state.unseen = 0;
    if (shouldFollow) {
        feed.scrollTop = feed.scrollHeight;
        state.unseen = 0;
    } else {
        feed.scrollTop = oldScrollTop;
        state.unseen += Number(options.newItems || 0);
    }
    state.initialized = true;
    updateJumpIndicator('ruling');
}

function appendComicMessage(message) {
    if (message.id && messages.some((item) => item.id === message.id)) return;
    messages.push(message);
    renderComic({newItems: 1});
    if (message.role === 'assistant') {
        const verdict = answerType(message.content);
        if (verdict) {
            addPersonalClue(messageQuestion(message), message.content);
            markUnread(`AI 主持人裁定：${verdict.label}`, 'success');
        } else {
            markUnread('AI 主持人未能给出标准裁定', 'error');
        }
    }
}

function rebuildPersonalCluesIfNew() {
    if (personalClues.length) return;
    let latestQuestion = '';
    messages.forEach((message) => {
        if (message.role === 'user') latestQuestion = message.content;
        if (message.role === 'assistant') addPersonalClue(messageQuestion(message) || latestQuestion, message.content);
    });
}

function renderQueue(queue = queueState) {
    queueState = queue || {active: null, pending: [], locked: false};
    const strip = $('question-queue');
    strip.replaceChildren();
    const hasQueue = queueState.active || queueState.pending.length || queueState.locked;
    strip.hidden = !hasQueue;
    if (queueState.locked) {
        strip.textContent = roomResolved ? '本话已结案。' : '主持人正在裁定结案陈述。';
    } else {
        if (queueState.active) {
            const active = document.createElement('div');
            active.className = 'queue-current';
            active.textContent = `正在裁定：${queueState.active.nickname} 的问题`;
            strip.append(active);
        }
        if (queueState.pending.length) {
            const list = document.createElement('div');
            list.className = 'queue-list';
            queueState.pending.forEach((item, index) => {
                const entry = document.createElement('span');
                entry.className = 'queue-item';
                entry.append(document.createTextNode(`${index + 1}. ${item.nickname}`));
                if (item.nickname === nickname) {
                    const cancel = document.createElement('button');
                    cancel.type = 'button';
                    cancel.title = '取消待处理问题';
                    cancel.textContent = '×';
                    cancel.addEventListener('click', () => socket.emit('cancel_queued_question', {id: item.id}));
                    entry.append(cancel);
                }
                list.append(entry);
            });
            strip.append(list);
        }
    }
    const busy = Boolean(queueState.active) || queueState.locked;
    $('thinking-status').textContent = roomResolved ? '本话已结案' : queueState.locked ? '正在裁定结案陈述' : busy ? '正在裁定问题' : '等待调查问题';
    $('send-btn').disabled = queueState.locked || roomResolved;
    $('user-input').disabled = queueState.locked || roomResolved;
    $('restore-story-btn').disabled = queueState.locked || roomResolved;
}

function renderMembers(users) {
    const list = $('user-list');
    list.replaceChildren();
    $('member-count').textContent = String(users.length);
    users.forEach((user) => {
        const row = document.createElement('div');
        row.className = 'member-row';
        const chip = document.createElement('span');
        chip.className = 'member-chip';
        chip.textContent = user.slice(0, 1).toUpperCase();
        const name = document.createElement('span');
        name.textContent = user === roomOwner ? `${user} / 房主` : user;
        row.append(chip, name);
        list.append(row);
    });
}

function renderChat(options = {}) {
    const box = $('chat-box-chat');
    const state = followState.chat;
    const oldScrollTop = box.scrollTop;
    const shouldFollow = Boolean(options.forceLatest) || !state.initialized || isNearBottom(box);
    box.replaceChildren();
    chatMessages.forEach((message) => {
        const item = document.createElement('div');
        item.className = `room-chat-message${message.nickname === nickname ? ' self' : ''}${message.system ? ' system' : ''}`;
        const sender = document.createElement('b');
        sender.textContent = message.nickname || '系统';
        const content = document.createElement('span');
        content.textContent = message.content;
        item.append(sender, content);
        box.append(item);
    });
    if (options.resetNotice) state.unseen = 0;
    if (shouldFollow) {
        box.scrollTop = box.scrollHeight;
        state.unseen = 0;
    } else {
        box.scrollTop = oldScrollTop;
        state.unseen += Number(options.newItems || 0);
    }
    state.initialized = true;
    updateJumpIndicator('chat');
}

function appendChat(message) {
    if (message.id && chatMessages.some((item) => item.id === message.id)) return;
    chatMessages.push(message);
    renderChat({newItems: 1});
    if (!message.system && message.nickname !== nickname) {
        if (!isDiscussionVisible()) {
            chatUnread += 1;
            updateChatUnread();
        }
        markUnread(`${message.nickname} 发来了讨论消息`);
    }
}

function isDiscussionVisible() {
    const panel = document.querySelector('.discussion-sheet');
    if (window.matchMedia('(max-width: 900px)').matches) return panel.classList.contains('mobile-active');
    return true;
}

function updateChatUnread() {
    $('chat-unread').textContent = chatUnread ? String(chatUnread) : '';
    $('mobile-chat-unread').hidden = !chatUnread;
    $('mobile-chat-unread').textContent = chatUnread > 9 ? '9+' : String(chatUnread);
}

function activateRoomPanel(panelName) {
    document.querySelectorAll('[data-mobile-panel]').forEach((panel) => {
        panel.classList.toggle('mobile-active', panel.dataset.mobilePanel === panelName);
    });
    document.querySelectorAll('[data-room-panel]').forEach((button) => {
        const active = button.dataset.roomPanel === panelName;
        button.classList.toggle('active', active);
        button.setAttribute('aria-current', active ? 'page' : 'false');
    });
    if (panelName === 'chat') {
        chatUnread = 0;
        updateChatUnread();
    }
}

function renderStory(story) {
    const target = $('current-story');
    target.replaceChildren();
    if (!story) {
        target.textContent = '房主尚未载入案件。';
        $('chapter-title').textContent = '等待案件';
        return;
    }
    $('chapter-title').textContent = story.name || '本话案件';
    const surface = document.createElement('p');
    surface.textContent = story.surface || '暂无汤面';
    target.append(surface);
    if (story.answer) {
        const answer = document.createElement('div');
        answer.className = 'story-answer';
        const label = document.createElement('b');
        label.textContent = '汤底';
        const text = document.createElement('p');
        text.textContent = story.answer;
        answer.append(label, text);
        target.append(answer);
    }
}

function closeDialogIfOpen(id) {
    const dialog = $(id);
    if (dialog?.open) dialog.close();
}

function applyCaseReset(data = {}) {
    if (!data.reset) return false;
    const nextCaseId = String(data.case_id || '').trim();
    if (nextCaseId) adoptCaseId(nextCaseId);
    if (nextCaseId && lastResetCaseId === nextCaseId) {
        if (data.chat_marker) appendChat(data.chat_marker);
        return false;
    }
    lastResetCaseId = nextCaseId || `legacy-${Date.now()}`;
    messages = [];
    personalClues = [];
    roomResolved = false;
    editingClueIndex = -1;
    queueState = {active: null, pending: [], locked: false};
    $('user-input').value = '';
    $('restore-input').value = '';
    $('toast-region').replaceChildren();
    closeDialogIfOpen('restore-modal');
    closeDialogIfOpen('resolution-dialog');
    closeDialogIfOpen('clue-edit-modal');
    if (storyKey) localStorage.removeItem(noteStorageKey());
    renderClues();
    followState.ruling.initialized = false;
    renderComic({forceLatest: true, resetNotice: true});
    renderQueue(queueState);
    chatUnread = 0;
    followState.chat.unseen = 0;
    updateJumpIndicator('chat');
    updateChatUnread();
    clearTabUnread();
    if (data.chat_marker) appendChat(data.chat_marker);
    return true;
}

async function fetchCurrentStory() {
    if (!roomCode) return;
    try {
        const response = await fetch('/api/get_current_story', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code: roomCode})});
        const data = await response.json();
        if (!response.ok) {
            renderStory(null);
            return;
        }
        adoptCaseId(data.case_id || data.surface || 'no-story');
        renderStory(data);
        loadPersonalClues();
        rebuildPersonalCluesIfNew();
    } catch (_) {
        toast('案件档案加载失败', 'error');
    }
}

function saveSession() {
    localStorage.setItem('turtle-soup:room', JSON.stringify({roomCode, nickname}));
}

function clearSession() {
    localStorage.removeItem('turtle-soup:room');
}

function closeSocket() {
    if (heartbeatTimer) window.clearInterval(heartbeatTimer);
    heartbeatTimer = null;
    if (socket) socket.disconnect();
    socket = null;
}

function enterRoom(room = {}) {
    roomOwner = room.owner || '';
    isOwner = roomOwner === nickname;
    roomResolved = false;
    messages = [];
    chatMessages = [];
    personalClues = [];
    storyKey = '';
    lastResetCaseId = '';
    chatUnread = 0;
    followState.ruling = {initialized: false, unseen: 0};
    followState.chat = {initialized: false, unseen: 0};
    $('invite-code').textContent = roomCode;
    $('owner-controls').hidden = !isOwner;
    $('reveal-answer-btn').hidden = !isOwner;
    renderComic({forceLatest: true, resetNotice: true});
    renderChat({forceLatest: true, resetNotice: true});
    renderClues();
    renderMembers([]);
    updateChatUnread();
    renderQueue({active: null, pending: [], locked: false});
    activateRoomPanel('ruling');
    showPage('room');
    saveSession();
    fetchCurrentStory();
    closeSocket();
    // Werkzeug's development server can fail the WebSocket handshake on
    // Python 3.12. Long polling keeps every Socket.IO event available and
    // avoids a noisy 500 response during local development.
    socket = io({transports: ['polling'], upgrade: false});
    socket.on('connect', () => socket.emit('join', {code: roomCode, nickname}));
    socket.on('initial_state', (data) => {
        roomOwner = data.owner || roomOwner;
        isOwner = roomOwner === nickname;
        $('owner-controls').hidden = !isOwner;
        $('reveal-answer-btn').hidden = !isOwner;
        adoptCaseId(data.case_id);
        messages = data.messages || [];
        chatMessages = data.chat_messages || [];
        roomResolved = Boolean(data.passed);
        renderComic({forceLatest: true, resetNotice: true});
        renderChat({forceLatest: true, resetNotice: true});
        renderQueue(data.queue);
        fetchCurrentStory();
    });
    socket.on('user_message', appendComicMessage);
    socket.on('ai_reply', appendComicMessage);
    socket.on('question_queue_update', renderQueue);
    socket.on('online_users_update', (data) => renderMembers(data.users || []));
    socket.on('chat_message', appendChat);
    socket.on('resolution_started', (data) => toast(`${data.nickname} 正在提交结案陈述`, 'info'));
    socket.on('resolution_result', (data) => {
        appendComicMessage({role: 'verdict', content: data.verdict, nickname: 'AI 主持人'});
        if (data.passed) {
            roomResolved = true;
            $('resolution-copy').textContent = '主持人确认了核心因果链。汤底已经归档到本话。';
            $('resolution-dialog').showModal();
            markUnread('本话已结案', 'success');
        } else {
            toast('这份还原还没有覆盖全部关键点。', 'error');
        }
    });
    socket.on('room_resolved', () => { roomResolved = true; fetchCurrentStory(); });
    socket.on('story_update', (data) => {
        applyCaseReset(data || {});
        fetchCurrentStory();
    });
    socket.on('room_closed', (data) => { toast(data.message || '房间已关闭', 'error'); leaveRoom(); });
    socket.on('error', (data) => toast(data.message || '连接发生错误', 'error'));
    socket.on('disconnect', () => { if (roomCode) $('thinking-status').textContent = '连接已断开'; });
    heartbeatTimer = window.setInterval(() => { if (socket && socket.connected) socket.emit('heartbeat'); }, 25000);
}

function leaveRoom() {
    closeSocket();
    clearSession();
    roomCode = '';
    nickname = '';
    showPage('home');
}

async function createRoom(event) {
    event.preventDefault();
    const useDefault = document.querySelector('input[name="api-mode"]:checked').value === 'default';
    const payload = {
        nickname: $('create-nickname').value.trim(),
        use_default: useDefault,
        model: useDefault ? $('create-model-select').value : $('create-model').value.trim(),
        base_url: $('create-base-url').value.trim(),
        api_key: $('create-api-key').value.trim(),
    };
    $('create-error').textContent = '';
    try {
        const response = await fetch('/api/create_room', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '创建失败');
        roomCode = data.code;
        nickname = payload.nickname;
        enterRoom(data.room);
    } catch (error) {
        $('create-error').textContent = error.message || '网络错误';
    }
}

async function joinRoom(event) {
    event.preventDefault();
    const payload = {nickname: $('join-nickname').value.trim(), code: $('join-code').value.trim().toUpperCase()};
    $('join-error').textContent = '';
    try {
        const response = await fetch('/api/join_room', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '加入失败');
        roomCode = payload.code;
        nickname = payload.nickname;
        enterRoom(data.room);
    } catch (error) {
        $('join-error').textContent = error.message || '网络错误';
    }
}

function sendQuestion(event) {
    event.preventDefault();
    const content = $('user-input').value.trim();
    if (!content || !socket || !socket.connected) return toast('主持人连接尚未建立', 'error');
    socket.emit('enqueue_ai_question', {content});
    $('user-input').value = '';
}

function sendRoomChat(event) {
    event.preventDefault();
    const content = $('chat-input').value.trim();
    if (!content || !socket || !socket.connected) return;
    socket.emit('send_chat_message', {content});
    $('chat-input').value = '';
}

function openRestore() {
    if (!socket || !socket.connected || roomResolved) return;
    $('restore-input').value = '';
    $('restore-modal').showModal();
    $('restore-input').focus();
}

function submitRestore(event) {
    event.preventDefault();
    const content = $('restore-input').value.trim();
    if (!content || !socket || !socket.connected) return;
    socket.emit('restore_story', {content});
    $('restore-modal').close();
}

async function getPlazaStories() {
    const response = await fetch('/api/get_plaza_stories');
    const data = await response.json();
    return data.stories || data || [];
}

async function openPlaza() {
    try {
        const stories = await getPlazaStories();
        const select = $('plaza-story-select');
        select.replaceChildren();
        stories.forEach((story) => {
            const option = document.createElement('option');
            option.value = story.filename;
            option.textContent = `${story.id || ''} ${story.name || '未命名案件'}`.trim();
            select.append(option);
        });
        if (!stories.length) toast('故事广场暂时没有可载入的案件', 'info');
        $('plaza-modal').showModal();
    } catch (_) {
        toast('故事广场加载失败', 'error');
    }
}

async function loadPlazaStory(event) {
    event.preventDefault();
    const filename = $('plaza-story-select').value;
    if (!filename) return;
    const confirmed = await confirmAction(
        '开启新题后，上一题的提问、AI 裁定、结案记录和个人笔记都会永久清除；房间群聊会保留。',
        '开启新题',
        '清除并开启'
    );
    if (!confirmed) return;
    $('plaza-select-result').textContent = '';
    try {
        const response = await fetch('/api/load_story_from_plaza', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code: roomCode, filename})});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '载入失败');
        $('plaza-modal').close();
        applyCaseReset(data);
        fetchCurrentStory();
        toast('新案件已载入', 'success');
    } catch (error) {
        $('plaza-select-result').textContent = error.message || '载入失败';
    }
}

async function uploadStory(event) {
    const input = event.target;
    const file = input.files && input.files[0];
    if (!file) return;
    const confirmed = await confirmAction(
        '上传并开启新题后，上一题的提问、AI 裁定、结案记录和个人笔记都会永久清除；房间群聊会保留。',
        '上传新题',
        '清除并上传'
    );
    if (!confirmed) {
        input.value = '';
        return;
    }
    const form = new FormData();
    form.append('file', file);
    form.append('code', roomCode);
    try {
        const response = await fetch('/api/upload_story', {method: 'POST', body: form});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '上传失败');
        applyCaseReset(data);
        fetchCurrentStory();
        toast('题目已载入本话', 'success');
    } catch (error) {
        toast(error.message || '上传失败', 'error');
    }
    input.value = '';
}

async function revealAnswer() {
    const confirmed = await confirmAction('汤底将立即向房间内所有调查员公开，且无法重新隐藏。', '揭晓汤底', '确认揭晓');
    if (!confirmed) return;
    try {
        const response = await fetch('/api/reveal_answer', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code: roomCode})});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '揭晓失败');
        fetchCurrentStory();
    } catch (error) { toast(error.message || '揭晓失败', 'error'); }
}

async function deleteRoom() {
    const confirmed = await confirmAction('关闭后，所有调查员都会离开本案件室，当前房间记录也会被清除。', '关闭案件室', '确认关闭');
    if (!confirmed) return;
    try {
        const response = await fetch('/api/delete_room', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({code: roomCode})});
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '关闭失败');
        leaveRoom();
    } catch (error) { toast(error.message || '关闭失败', 'error'); }
}

async function copyInvite() {
    try {
        await navigator.clipboard.writeText(roomCode);
        toast('邀请码已复制', 'success');
    } catch (_) { toast(`邀请码：${roomCode}`, 'info'); }
}

async function initOptions() {
    try {
        const response = await fetch('/api/get_options');
        const data = await response.json();
        const select = $('create-model-select');
        (data.options?.models || []).forEach((model) => {
            const option = document.createElement('option');
            option.value = model;
            option.textContent = model;
            select.append(option);
        });
    } catch (_) { /* Custom API mode remains available. */ }
}

async function initAnnouncements() {
    try {
        const response = await fetch('/api/get_announcements');
        const data = await response.json();
        if (data.content) {
            $('announcement-text').textContent = data.content;
            $('announcement-banner').hidden = false;
        }
    } catch (_) { /* Announcement is optional. */ }
}

function toggleApiMode() {
    const useDefault = document.querySelector('input[name="api-mode"]:checked').value === 'default';
    $('api-default-group').hidden = !useDefault;
    $('api-custom-group').hidden = useDefault;
    $('create-model-select').required = useDefault;
    $('create-base-url').required = !useDefault;
    $('create-api-key').required = !useDefault;
    $('create-model').required = !useDefault;
}

function resumeSession() {
    try {
        const saved = JSON.parse(localStorage.getItem('turtle-soup:room') || 'null');
        if (saved?.roomCode && saved?.nickname) {
            roomCode = saved.roomCode;
            nickname = saved.nickname;
            enterRoom({});
        }
    } catch (_) { clearSession(); }
}

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-page]').forEach((button) => button.addEventListener('click', () => showPage(button.dataset.page)));
    $('create-form').addEventListener('submit', createRoom);
    $('join-form').addEventListener('submit', joinRoom);
    document.querySelectorAll('input[name="api-mode"]').forEach((input) => input.addEventListener('change', toggleApiMode));
    $('question-form').addEventListener('submit', sendQuestion);
    $('user-input').addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
            event.preventDefault();
            $('question-form').requestSubmit();
        }
    });
    $('room-chat-form').addEventListener('submit', sendRoomChat);
    $('restore-story-btn').addEventListener('click', openRestore);
    $('restore-form').addEventListener('submit', submitRestore);
    $('close-restore-btn').addEventListener('click', () => $('restore-modal').close());
    $('cancel-restore-btn').addEventListener('click', () => $('restore-modal').close());
    $('close-resolution-btn').addEventListener('click', () => $('resolution-dialog').close());
    $('copy-invite-btn').addEventListener('click', copyInvite);
    $('leave-room-btn').addEventListener('click', leaveRoom);
    $('open-plaza-btn').addEventListener('click', openPlaza);
    $('plaza-select-form').addEventListener('submit', loadPlazaStory);
    $('close-plaza-btn').addEventListener('click', () => $('plaza-modal').close());
    $('cancel-plaza-btn').addEventListener('click', () => $('plaza-modal').close());
    $('upload-story-file').addEventListener('change', uploadStory);
    $('jump-latest-btn').addEventListener('click', () => jumpToLatest('ruling'));
    $('chat-jump-latest-btn').addEventListener('click', () => jumpToLatest('chat'));
    $('comic-feed').addEventListener('scroll', () => {
        if (isNearBottom($('comic-feed'))) clearFollowNotice('ruling');
    }, {passive: true});
    $('chat-box-chat').addEventListener('scroll', () => {
        if (isNearBottom($('chat-box-chat'))) clearFollowNotice('chat');
    }, {passive: true});
    $('reveal-answer-btn').addEventListener('click', revealAnswer);
    $('delete-room-btn').addEventListener('click', deleteRoom);
    $('clear-clues-btn').addEventListener('click', async () => {
        if (personalClues.length) {
            const confirmed = await confirmAction('这些笔记只保存在当前浏览器。清空后无法恢复。', '清空推理笔记', '确认清空');
            if (!confirmed) return;
        }
        personalClues = [];
        savePersonalClues();
        renderClues();
    });
    document.querySelectorAll('[data-room-panel]').forEach((button) => {
        button.addEventListener('click', () => activateRoomPanel(button.dataset.roomPanel));
    });
    $('clue-edit-form').addEventListener('submit', submitClueEdit);
    $('close-clue-edit-btn').addEventListener('click', closeClueEdit);
    $('cancel-clue-edit-btn').addEventListener('click', closeClueEdit);
    $('clue-edit-modal').addEventListener('cancel', () => { editingClueIndex = -1; });
    $('confirm-form').addEventListener('submit', (event) => { event.preventDefault(); settleConfirm(true); });
    $('confirm-cancel-btn').addEventListener('click', () => settleConfirm(false));
    $('confirm-dialog').addEventListener('cancel', (event) => { event.preventDefault(); settleConfirm(false); });
    window.addEventListener('focus', clearTabUnread);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) clearTabUnread();
    });
    $('dismiss-announcement').addEventListener('click', () => { $('announcement-banner').hidden = true; });
    toggleApiMode();
    initOptions();
    initAnnouncements();
    resumeSession();
});
