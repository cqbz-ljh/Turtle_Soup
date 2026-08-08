const $ = (id) => document.getElementById(id);

const PAGE_SIZE = 24;
const animeCoverFallback = document.body.dataset.animeCoverFallback;
const animeCoverCachePrefix = 'turtle-soup:anime-cover:v2:';

let allStories = [];
let visibleStories = [];
let currentPage = 1;
let selectedStoryId = '';
let selectedStoryFilename = '';
let coverObserver = null;
let plazaOptions = {models: [], base_urls: []};
let optionsLoaded = false;

function createIcon(name) {
    const icon = document.createElement('span');
    icon.className = 'iconify';
    icon.dataset.icon = name;
    return icon;
}

function scanIcons(target = document) {
    if (window.Iconify) window.Iconify.scan(target);
}

function setResult(id, message = '', type = '') {
    const target = $(id);
    target.textContent = message;
    target.className = `form-result${type ? ` ${type}` : ''}`;
}

function modalAlert(message, title = '提示') {
    return new Promise((resolve) => {
        const dialog = document.createElement('dialog');
        dialog.className = 'manga-dialog feedback-dialog';

        const panel = document.createElement('div');
        const kicker = document.createElement('span');
        kicker.className = 'issue-no';
        kicker.textContent = 'ARCHIVE NOTICE';
        const heading = document.createElement('h2');
        heading.textContent = title;
        const copy = document.createElement('p');
        copy.className = 'dialog-copy';
        copy.textContent = message;
        const actions = document.createElement('div');
        actions.className = 'form-actions dialog-actions';
        const ok = document.createElement('button');
        ok.className = 'action-button action-primary';
        ok.type = 'button';
        ok.textContent = '知道了';
        actions.append(ok);
        panel.append(kicker, heading, copy, actions);
        dialog.append(panel);

        const close = () => {
            if (dialog.open) dialog.close();
            dialog.remove();
            resolve();
        };
        ok.addEventListener('click', close);
        dialog.addEventListener('cancel', (event) => {
            event.preventDefault();
            close();
        });
        dialog.addEventListener('click', (event) => {
            if (event.target === dialog) close();
        });
        document.body.append(dialog);
        dialog.showModal();
        ok.focus();
    });
}

function switchTab(tabId) {
    document.querySelectorAll('.tab-btn').forEach((button) => {
        const active = button.dataset.tabTarget === tabId;
        button.classList.toggle('active', active);
        button.setAttribute('aria-selected', String(active));
    });
    document.querySelectorAll('.tab-content').forEach((content) => {
        const active = content.id === tabId;
        content.classList.toggle('active', active);
        content.hidden = !active;
    });
}

function getCachedAnimeCover(key) {
    try {
        return sessionStorage.getItem(animeCoverCachePrefix + key);
    } catch (_) {
        return null;
    }
}

function cacheAnimeCover(key, url) {
    try {
        sessionStorage.setItem(animeCoverCachePrefix + key, url);
    } catch (_) {
        // Covers remain random when session storage is unavailable.
    }
}

function resizedAnimeCover(url) {
    return `https://wsrv.nl/?url=${encodeURIComponent(url)}&w=640&output=webp`;
}

function useFallbackCover(image) {
    image.onerror = null;
    image.src = animeCoverFallback;
}

async function loadAnimeCover(image) {
    const key = image.dataset.coverKey;
    const cached = getCachedAnimeCover(key);
    image.onerror = () => useFallbackCover(image);
    if (cached) {
        image.src = cached.includes('wsrv.nl/') ? cached : resizedAnimeCover(cached);
        return;
    }
    try {
        const response = await fetch('https://nekos.best/api/v2/neko');
        const data = await response.json();
        const coverUrl = data.results?.[0]?.url;
        if (!response.ok || !coverUrl || !/^https:\/\//.test(coverUrl)) throw new Error('Invalid cover response');
        const resizedUrl = resizedAnimeCover(coverUrl);
        cacheAnimeCover(key, resizedUrl);
        image.src = resizedUrl;
    } catch (_) {
        useFallbackCover(image);
    }
}

function hydrateAnimeCovers(grid) {
    if (coverObserver) coverObserver.disconnect();
    const covers = [...grid.querySelectorAll('.story-cover')];
    if (!('IntersectionObserver' in window)) {
        covers.forEach(loadAnimeCover);
        return;
    }
    coverObserver = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            coverObserver.unobserve(entry.target);
            loadAnimeCover(entry.target);
        });
    }, {rootMargin: '320px 0px'});
    covers.forEach((cover) => coverObserver.observe(cover));
}

function createEmptyState(message, iconName = 'lucide:archive-x') {
    const empty = document.createElement('div');
    empty.className = 'empty-state';
    empty.append(createIcon(iconName));
    const copy = document.createElement('p');
    copy.textContent = message;
    empty.append(copy);
    return empty;
}

function createStoryCard(story, absoluteIndex) {
    const article = document.createElement('article');
    article.className = 'story-card';

    const frame = document.createElement('div');
    frame.className = 'story-cover-frame';
    const image = document.createElement('img');
    image.className = 'story-cover';
    image.dataset.coverKey = story.filename || story.id || String(absoluteIndex);
    image.src = animeCoverFallback;
    image.alt = `${story.name || '未命名案件'}的二次元封面`;
    image.loading = 'lazy';
    image.decoding = 'async';
    image.width = 640;
    frame.append(image);

    const body = document.createElement('div');
    body.className = 'story-card-body';
    const heading = document.createElement('div');
    heading.className = 'story-card-heading';
    const title = document.createElement('h3');
    title.textContent = story.name || '未命名案件';
    const id = document.createElement('span');
    id.className = 'story-id';
    id.textContent = story.id || '#';
    heading.append(title, id);

    const summary = document.createElement('p');
    summary.className = 'story-summary';
    summary.textContent = story.surface || '暂无汤面';

    const start = document.createElement('button');
    start.className = 'btn';
    start.type = 'button';
    start.disabled = !story.filename;
    start.append(createIcon('lucide:play-circle'), document.createTextNode('开始调查'));
    start.addEventListener('click', () => openStartModal(story.filename));

    body.append(heading, summary, start);
    article.append(frame, body);
    return article;
}

function paginationItems(page, totalPages) {
    if (totalPages <= 7) return Array.from({length: totalPages}, (_, index) => index + 1);
    const pages = new Set([1, totalPages, page - 1, page, page + 1]);
    const sorted = [...pages].filter((item) => item >= 1 && item <= totalPages).sort((a, b) => a - b);
    const items = [];
    sorted.forEach((item, index) => {
        if (index && item - sorted[index - 1] > 1) items.push('ellipsis');
        items.push(item);
    });
    return items;
}

function renderPagination(totalPages) {
    const pagination = $('pagination');
    pagination.replaceChildren();
    if (totalPages <= 1) return;

    const previous = document.createElement('button');
    previous.type = 'button';
    previous.title = '上一页';
    previous.setAttribute('aria-label', '上一页');
    previous.disabled = currentPage === 1;
    previous.append(createIcon('lucide:chevron-left'));
    previous.addEventListener('click', () => changePage(currentPage - 1));
    pagination.append(previous);

    paginationItems(currentPage, totalPages).forEach((item) => {
        if (item === 'ellipsis') {
            const ellipsis = document.createElement('span');
            ellipsis.className = 'pagination-ellipsis';
            ellipsis.textContent = '...';
            pagination.append(ellipsis);
            return;
        }
        const button = document.createElement('button');
        button.type = 'button';
        button.textContent = String(item);
        button.classList.toggle('active', item === currentPage);
        button.setAttribute('aria-label', `第 ${item} 页`);
        if (item === currentPage) button.setAttribute('aria-current', 'page');
        button.addEventListener('click', () => changePage(item));
        pagination.append(button);
    });

    const next = document.createElement('button');
    next.type = 'button';
    next.title = '下一页';
    next.setAttribute('aria-label', '下一页');
    next.disabled = currentPage === totalPages;
    next.append(createIcon('lucide:chevron-right'));
    next.addEventListener('click', () => changePage(currentPage + 1));
    pagination.append(next);
    scanIcons(pagination);
}

function renderStoryPage() {
    const grid = $('stories-grid');
    grid.replaceChildren();
    const totalPages = Math.max(1, Math.ceil(visibleStories.length / PAGE_SIZE));
    currentPage = Math.min(Math.max(currentPage, 1), totalPages);
    $('story-result-count').textContent = `共 ${visibleStories.length} 份档案`;

    if (!visibleStories.length) {
        grid.append(createEmptyState('没有找到符合条件的案件'));
        $('pagination').replaceChildren();
        scanIcons(grid);
        return;
    }

    const startIndex = (currentPage - 1) * PAGE_SIZE;
    visibleStories.slice(startIndex, startIndex + PAGE_SIZE).forEach((story, index) => {
        grid.append(createStoryCard(story, startIndex + index));
    });
    renderPagination(totalPages);
    hydrateAnimeCovers(grid);
    scanIcons(grid);
}

function changePage(page) {
    currentPage = page;
    renderStoryPage();
    $('browse-search').scrollIntoView({block: 'start'});
}

function filterStories(query = '') {
    const normalized = query.trim().toLocaleLowerCase('zh-CN');
    visibleStories = allStories.filter((story) => {
        if (!normalized) return true;
        return [story.name, story.surface, story.id].some((value) => String(value || '').toLocaleLowerCase('zh-CN').includes(normalized));
    });
    currentPage = 1;
    renderStoryPage();
}

async function loadStories() {
    try {
        const response = await fetch('/api/get_plaza_stories');
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || '档案加载失败');
        allStories = Array.isArray(data.stories) ? data.stories : [];
        filterStories($('browse-search').value);
    } catch (error) {
        $('stories-grid').replaceChildren(createEmptyState(error.message || '档案加载失败，请稍后重试', 'lucide:circle-alert'));
        $('story-result-count').textContent = '载入失败';
        scanIcons($('stories-grid'));
    }
}

function renderEditMatches(query) {
    const dropdown = $('edit-story-dropdown');
    dropdown.replaceChildren();
    const normalized = query.trim().toLocaleLowerCase('zh-CN');
    if (!normalized) {
        dropdown.hidden = true;
        return;
    }
    const matches = allStories.filter((story) => {
        return [story.name, story.id].some((value) => String(value || '').toLocaleLowerCase('zh-CN').includes(normalized));
    }).slice(0, 30);
    if (!matches.length) {
        const empty = document.createElement('div');
        empty.className = 'dropdown-empty';
        empty.textContent = '无匹配案件';
        dropdown.append(empty);
    } else {
        matches.forEach((story) => {
            const button = document.createElement('button');
            button.className = 'dropdown-item';
            button.type = 'button';
            const name = document.createElement('b');
            name.textContent = story.name || '未命名案件';
            const id = document.createElement('span');
            id.textContent = story.id || '';
            button.append(name, id);
            button.addEventListener('click', () => selectEditStory(story));
            dropdown.append(button);
        });
    }
    dropdown.hidden = false;
}

function selectEditStory(story) {
    selectedStoryId = story.id || '';
    selectedStoryFilename = story.filename || '';
    $('edit-story-search').value = `${story.name || '未命名案件'} (${story.id || '-'})`;
    $('edit-story-dropdown').hidden = true;
    $('edit-form').hidden = true;
    setResult('edit-story-result');
}

async function loadStoryForEdit() {
    const password = $('edit-story-password').value;
    if (!selectedStoryId) return modalAlert('请先从搜索结果中选择一份案件。');
    if (!password) return modalAlert('请输入发布案件时设置的管理密码。');
    try {
        const response = await fetch('/api/get_story_for_edit', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({story_id: selectedStoryId, password}),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '案件载入失败');
        const story = data.story || {};
        $('edit-surface').value = story.surface || '';
        $('edit-answer').value = story.answer || '';
        $('edit-victory').value = story.victory_condition || '';
        $('edit-additional').value = story.additional || '';
        $('edit-form').hidden = false;
        setResult('edit-story-result', `已载入 ${selectedStoryFilename || selectedStoryId}`, 'success');
    } catch (error) {
        setResult('edit-story-result', error.message || '案件载入失败', 'error');
    }
}

async function submitStoryEdit(event) {
    event.preventDefault();
    try {
        const response = await fetch('/api/edit_story', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                story_id: selectedStoryId,
                password: $('edit-story-password').value,
                surface: $('edit-surface').value,
                answer: $('edit-answer').value,
                victory_condition: $('edit-victory').value,
                additional: $('edit-additional').value,
            }),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '保存失败');
        setResult('edit-story-result', '修改已保存', 'success');
        await loadStories();
    } catch (error) {
        setResult('edit-story-result', error.message || '保存失败', 'error');
    }
}

async function uploadStory(event) {
    event.preventDefault();
    const formData = new FormData();
    formData.append('name', $('story-name').value);
    formData.append('password', $('story-password').value);
    formData.append('file', $('story-file').files[0]);
    setResult('upload-result', '正在上传档案...', 'pending');
    try {
        const response = await fetch('/api/upload_to_plaza', {method: 'POST', body: formData});
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '上传失败');
        $('upload-form').reset();
        setResult('upload-result', '案件已发布', 'success');
        await loadStories();
        switchTab('browse');
    } catch (error) {
        setResult('upload-result', error.message || '上传失败', 'error');
    }
}

async function submitOnlineStory(event) {
    event.preventDefault();
    setResult('online-result', '正在归档...', 'pending');
    try {
        const response = await fetch('/api/submit_story_online', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                name: $('online-name').value,
                password: $('online-password').value,
                surface: $('online-surface').value,
                answer: $('online-answer').value,
                victory_condition: $('online-victory').value,
                additional: $('online-additional').value,
            }),
        });
        const data = await response.json();
        if (!response.ok || !data.success) throw new Error(data.error || '发布失败');
        $('online-form').reset();
        setResult('online-result', '案件已发布', 'success');
        await loadStories();
        switchTab('browse');
    } catch (error) {
        setResult('online-result', error.message || '发布失败', 'error');
    }
}

function openStartModal(filename) {
    $('start-story-filename').value = filename || '';
    $('start-result').textContent = '';
    $('start-modal').classList.add('open');
    $('start-modal').setAttribute('aria-hidden', 'false');
    document.body.classList.add('modal-open');
    initPlazaOptions();
    window.setTimeout(() => $('start-nickname').focus(), 0);
}

function closeStartModal() {
    $('start-modal').classList.remove('open');
    $('start-modal').setAttribute('aria-hidden', 'true');
    document.body.classList.remove('modal-open');
}

function toggleStartApiMode() {
    const isDefault = document.querySelector('input[name="start-api-mode"]:checked').value === 'default';
    $('start-api-default-group').hidden = !isDefault;
    $('start-api-custom-group').hidden = isDefault;
    $('start-model-select').required = isDefault;
    $('start-base-url').required = !isDefault;
    $('start-api-key').required = !isDefault;
    $('start-model-custom').required = !isDefault;
}

async function initPlazaOptions() {
    if (optionsLoaded) return;
    try {
        const response = await fetch('/api/get_options');
        const data = await response.json();
        if (!response.ok) throw new Error('配置加载失败');
        const options = data.options || {};
        plazaOptions = {models: options.models || [], base_urls: options.base_urls || []};
        const select = $('start-model-select');
        select.replaceChildren();
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = '请选择模型';
        select.append(placeholder);
        plazaOptions.models.forEach((model) => {
            const option = document.createElement('option');
            option.value = model;
            option.textContent = model;
            select.append(option);
        });
        if (plazaOptions.models.length) select.value = plazaOptions.models[0];
        optionsLoaded = true;
    } catch (_) {
        $('start-result').textContent = '服务器预设读取失败，可切换到自定义 API。';
    }
}

async function startStory(event) {
    event.preventDefault();
    const nickname = $('start-nickname').value.trim();
    const isDefault = document.querySelector('input[name="start-api-mode"]:checked').value === 'default';
    let payload;

    if (isDefault) {
        const model = $('start-model-select').value;
        if (!model) {
            $('start-result').textContent = '请选择服务器预设模型。';
            return;
        }
        payload = {nickname, use_default: true, model};
    } else {
        const baseUrl = $('start-base-url').value.trim();
        const apiKey = $('start-api-key').value.trim();
        const model = $('start-model-custom').value.trim();
        if (!baseUrl || !apiKey || !model) {
            $('start-result').textContent = '请填写完整的自定义 API 配置。';
            return;
        }
        payload = {nickname, use_default: false, base_url: baseUrl, api_key: apiKey, model};
    }

    const submit = $('start-submit-btn');
    submit.disabled = true;
    $('start-result').textContent = '正在创建案件室...';
    try {
        const createResponse = await fetch('/api/create_room', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload),
        });
        const createData = await createResponse.json();
        if (!createResponse.ok || !createData.code) throw new Error(createData.error || '创建房间失败');

        const roomCode = createData.code;
        const loadResponse = await fetch('/api/load_story_from_plaza', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({code: roomCode, nickname, filename: $('start-story-filename').value}),
        });
        const loadData = await loadResponse.json();
        if (!loadResponse.ok || !loadData.success) throw new Error(loadData.error || '载入案件失败');

        localStorage.setItem('turtle-soup:room', JSON.stringify({roomCode, nickname}));
        window.location.href = '/';
    } catch (error) {
        $('start-result').textContent = error.message || '开始游戏失败';
        submit.disabled = false;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('[data-tab-target]').forEach((button) => {
        button.addEventListener('click', () => switchTab(button.dataset.tabTarget));
    });
    $('browse-search').addEventListener('input', (event) => filterStories(event.target.value));
    $('edit-story-search').addEventListener('input', (event) => {
        selectedStoryId = '';
        selectedStoryFilename = '';
        $('edit-form').hidden = true;
        setResult('edit-story-result');
        renderEditMatches(event.target.value);
    });
    document.addEventListener('click', (event) => {
        if (!$('edit-story-search').contains(event.target) && !$('edit-story-dropdown').contains(event.target)) {
            $('edit-story-dropdown').hidden = true;
        }
    });
    $('edit-story-btn').addEventListener('click', loadStoryForEdit);
    $('edit-form').addEventListener('submit', submitStoryEdit);
    $('upload-form').addEventListener('submit', uploadStory);
    $('online-form').addEventListener('submit', submitOnlineStory);
    $('close-start-modal').addEventListener('click', closeStartModal);
    $('start-modal').addEventListener('click', (event) => {
        if (event.target === $('start-modal')) closeStartModal();
    });
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && $('start-modal').classList.contains('open')) closeStartModal();
    });
    document.querySelectorAll('input[name="start-api-mode"]').forEach((input) => {
        input.addEventListener('change', toggleStartApiMode);
    });
    $('start-form').addEventListener('submit', startStory);
    toggleStartApiMode();
    loadStories();
});
