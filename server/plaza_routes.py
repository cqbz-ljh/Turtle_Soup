"""Story plaza and room-story HTTP routes."""

import datetime
import json
import os
import shutil
import uuid
from typing import Any, Dict, Iterator, List, Optional, Tuple

from flask import Blueprint, jsonify, render_template, request, session

from .ratelimit import limiter
from .security import safe_story_path, verify_password


bp = Blueprint('plaza', __name__)


def register_plaza_routes(app, runtime):
    bp.runtime = runtime
    app.register_blueprint(bp)


def _runtime():
    return bp.runtime


def _plaza_password_guard(runtime) -> Optional[Tuple[Dict[str, str], int]]:
    """Return an error response when the global publish password is unusable."""
    if not runtime.plaza_password_hash:
        return jsonify({'error': '发布口令尚未配置，请联系管理员设置'}), 403
    return None


def _list_story_files(directory: str) -> Iterator[str]:
    for filename in sorted(os.listdir(directory)):
        if filename.endswith('.json'):
            yield filename


def _load_json(directory: str, filename: str) -> Optional[Dict[str, Any]]:
    try:
        with open(os.path.join(directory, filename), 'r', encoding='utf-8-sig') as file:
            return json.load(file)
    except Exception:
        return None


def _find_story(directory: str, story_id: str) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    for filename in _list_story_files(directory):
        story = _load_json(directory, filename)
        if story and story.get('id') == story_id:
            return filename, story
    return None, None


def _plaza_story_summary(story: Dict[str, Any], filename: str) -> Dict[str, str]:
    return {
        'name': story.get('name', ''),
        'id': story.get('id', ''),
        'surface': story.get('surface', ''),
        'filename': filename,
    }


def _reset_room_for_new_case(room: Dict[str, Any], message: str) -> Dict[str, Any]:
    """Start an isolated case while preserving room membership and discussion."""
    case_id = str(uuid.uuid4())
    room['case_id'] = case_id
    room['reveal_answer_flag'] = False
    room['passed'] = False
    room['resolving'] = False
    room['question_queue'] = []
    room['active_question'] = None
    room['ai_context'] = []
    room['messages'] = []
    chat_marker = {
        'id': str(uuid.uuid4()),
        'nickname': '系统',
        'content': '新题已开启，上一题的提问、裁定和个人笔记已清除。',
        'time': int(datetime.datetime.now().timestamp()),
        'system': True,
        'case_id': case_id,
    }
    room.setdefault('chat_messages', []).append(chat_marker)
    room['chat_messages'] = room['chat_messages'][-100:]
    return {
        'reset': True,
        'case_id': case_id,
        'message': message,
        'chat_marker': chat_marker,
    }


@bp.route('/api/upload_story', methods=['POST'])
def upload_story():
    runtime = _runtime()
    code = (request.form.get('code') or '').strip().upper()
    if not runtime.room_session_matches(code, owner_only=True):
        return jsonify({'error': '只有房主可以上传题目'}), 403
    with runtime.rooms_lock:
        room = runtime.rooms.get(code)
        if not room:
            return jsonify({'error': '房间不存在'}), 404
        if 'stories' not in room:
            room['stories'] = []
        files = request.files.getlist('file')
        for file in files:
            file.seek(0, 2)
            file_size = file.tell()
            file.seek(0)
            if file_size > 20 * 1024 * 1024:
                return jsonify({'error': '文件大小不能超过20MB'}), 400
            try:
                story = json.load(file)
                if isinstance(story, list):
                    room['stories'].extend(story)
                else:
                    room['stories'].append(story)
            except Exception as error:
                return jsonify({'error': f'文件解析失败: {str(error)}'}), 400
        reset_data = None
        room['current_story'] = len(room['stories']) - 1 if room['stories'] else None
        if room['current_story'] is not None:
            reset_data = _reset_room_for_new_case(room, '房主已载入新案件')
        story_count = len(room['stories'])
    if reset_data:
        runtime.socketio.emit('story_update', reset_data, room=code)
        runtime.socketio.emit(
            'question_queue_update', {'active': None, 'pending': [], 'locked': False}, room=code
        )
    return jsonify({'success': True, 'count': story_count, **(reset_data or {})})


@bp.route('/api/set_story', methods=['POST'])
def set_story():
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()
    idx = data.get('index')
    if not runtime.room_session_matches(code, owner_only=True):
        return jsonify({'error': '只有房主可以切换题目'}), 403
    if not (code and isinstance(idx, int)):
        return jsonify({'error': '参数不完整'}), 400
    with runtime.rooms_lock:
        room = runtime.rooms.get(code)
        if not room:
            return jsonify({'error': '房间不存在'}), 404
        if 'stories' not in room or not room['stories']:
            return jsonify({'error': '题库为空'}), 400
        if not (0 <= idx < len(room['stories'])):
            return jsonify({'error': '题目索引超出范围'}), 400
        room['current_story'] = idx
        reset_data = _reset_room_for_new_case(room, '房主已切换其他题目')
    runtime.socketio.emit('story_update', reset_data, room=code)
    runtime.socketio.emit(
        'question_queue_update', {'active': None, 'pending': [], 'locked': False}, room=code
    )
    return jsonify({'success': True, **reset_data})


@bp.route('/api/get_current_story', methods=['POST'])
def get_current_story():
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()
    if not runtime.room_session_matches(code):
        return jsonify({'error': '未加入房间'}), 403
    if not code:
        return jsonify({'error': '参数不完整'}), 400
    with runtime.rooms_lock:
        room = runtime.rooms.get(code)
        if not room or 'stories' not in room or room.get('current_story') is None:
            return jsonify({'error': '暂无题目'}), 404
        story = room['stories'][room['current_story']]
        victory_condition = story.get('victory_condition', '')
        answer = story.get('answer', '') if room.get('reveal_answer_flag') else ''
        return jsonify({
            'case_id': room.get('case_id', ''),
            'name': story.get('_title', story.get('name', '本话案件')),
            'surface': story.get('surface', ''),
            'victory_condition': victory_condition,
            'answer': answer,
        })


@bp.route('/api/reveal_answer', methods=['POST'])
def reveal_answer():
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()
    if not runtime.room_session_matches(code, owner_only=True):
        return jsonify({'error': '只有房主可以揭晓答案'}), 403
    if not code:
        return jsonify({'error': '参数不完整'}), 400
    with runtime.rooms_lock:
        room = runtime.rooms.get(code)
        if not room:
            return jsonify({'error': '房间不存在'}), 404
        room['reveal_answer_flag'] = True
        story = room['stories'][room['current_story']]
        room['messages'].append({
            'role': 'system',
            'content': f"房主已揭晓答案：{story.get('answer', '')}",
            'nickname': '系统',
        })
    runtime.socketio.emit('story_update', {}, room=code)
    return jsonify({'success': True})


@bp.route('/story_plaza')
def story_plaza():
    """故事广场页面"""
    return render_template('story_plaza.html')


@bp.route('/api/upload_to_plaza', methods=['POST'])
@limiter.limit('5 per minute')
def upload_to_plaza():
    """上传故事到广场（需全局发布口令）"""
    runtime = _runtime()
    name = request.form.get('name')
    password = request.form.get('password') or ''
    if not name:
        return jsonify({'error': '请填写故事名称'}), 400
    if not password:
        return jsonify({'error': '请填写发布口令'}), 400
    guard = _plaza_password_guard(runtime)
    if guard:
        return guard
    if not verify_password(password, runtime.plaza_password_hash):
        return jsonify({'error': '发布口令错误'}), 403
    if 'file' not in request.files:
        return jsonify({'error': '没有选择文件'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': '没有选择文件'}), 400
    if not file.filename.endswith('.json'):
        return jsonify({'error': '只支持JSON文件'}), 400
    file.seek(0, 2)
    file_size = file.tell()
    file.seek(0)
    if file_size > 20 * 1024 * 1024:
        return jsonify({'error': '文件大小不能超过20MB'}), 400
    try:
        content = file.read().decode('utf-8')
        story_data = json.loads(content)
        story_id = f"#{runtime.STORY_COUNTER:05d}"
        runtime.STORY_COUNTER += 1
        runtime.save_story_counter(runtime.STORY_COUNTER)
        plaza_story = {
            'name': name,
            'id': story_id,
            'surface': story_data.get('surface', ''),
            'data': story_data,
        }
        filename = f"{uuid.uuid4()}.json"
        filepath = os.path.join(runtime.STORY_RELEASE_DIR, filename)
        with open(filepath, 'w', encoding='utf-8') as file_out:
            json.dump(plaza_story, file_out, ensure_ascii=False, indent=2)
        return jsonify({'success': True, 'message': '故事已发布到广场', 'id': story_id})
    except Exception as error:
        return jsonify({'error': f'文件解析失败: {str(error)}'}), 400


@bp.route('/api/submit_story_online', methods=['POST'])
@limiter.limit('5 per minute')
def submit_story_online():
    """在线编辑并提交故事到广场（需全局发布口令）"""
    runtime = _runtime()
    try:
        if request.is_json:
            data = request.get_json(silent=True) or {}
            name = data.get('name', '').strip()
            surface = data.get('surface', '').strip()
            answer = data.get('answer', '').strip()
            additional = data.get('additional', '').strip()
            victory_condition = data.get('victory_condition', '').strip()
            password = data.get('password', '').strip()
        else:
            name = (request.form.get('name') or '').strip()
            surface = (request.form.get('surface') or '').strip()
            answer = (request.form.get('answer') or '').strip()
            additional = (request.form.get('additional') or '').strip()
            victory_condition = (request.form.get('victory_condition') or '').strip()
            password = (request.form.get('password') or '').strip()

        if not name:
            return jsonify({'error': '请填写故事名称'}), 400
        if not surface:
            return jsonify({'error': '请填写汤面'}), 400
        if not answer:
            return jsonify({'error': '请填写汤底'}), 400
        if not victory_condition:
            return jsonify({'error': '请填写获胜条件'}), 400
        if not password:
            return jsonify({'error': '请填写发布口令'}), 400
        guard = _plaza_password_guard(runtime)
        if guard:
            return guard
        if not verify_password(password, runtime.plaza_password_hash):
            return jsonify({'error': '发布口令错误'}), 403

        story_id = f"#{runtime.STORY_COUNTER:05d}"
        runtime.STORY_COUNTER += 1
        runtime.save_story_counter(runtime.STORY_COUNTER)

        story_data = {
            'surface': surface,
            'answer': answer,
            'additional': additional,
            'victory_condition': victory_condition,
        }
        plaza_story = {
            'name': name,
            'id': story_id,
            'surface': surface,
            'data': story_data,
        }
        filename = f"{uuid.uuid4()}.json"
        filepath = os.path.join(runtime.STORY_RELEASE_DIR, filename)
        with open(filepath, 'w', encoding='utf-8') as file_out:
            json.dump(plaza_story, file_out, ensure_ascii=False, indent=2)

        return jsonify({'success': True, 'message': '故事已发布到广场', 'id': story_id})
    except Exception as error:
        return jsonify({'error': f'提交失败: {str(error)}'}), 500


@bp.route('/api/edit_story', methods=['POST'])
@limiter.limit('5 per minute')
def edit_story():
    """修改已发布的故事（需全局发布口令）"""
    runtime = _runtime()
    try:
        if request.is_json:
            data = request.get_json(silent=True) or {}
        else:
            data = request.form.to_dict()

        story_id = data.get('story_id', '').strip()
        password = data.get('password', '').strip()
        new_surface = data.get('surface', '').strip()
        new_answer = data.get('answer', '').strip()
        new_additional = data.get('additional', '').strip()
        new_victory_condition = data.get('victory_condition', '').strip()

        if not story_id:
            return jsonify({'error': '请输入故事编号'}), 400
        if not password:
            return jsonify({'error': '请填写发布口令'}), 400
        guard = _plaza_password_guard(runtime)
        if guard:
            return guard
        if not verify_password(password, runtime.plaza_password_hash):
            return jsonify({'error': '发布口令错误'}), 403

        story_file, story_data = _find_story(runtime.STORY_RELEASE_DIR, story_id)
        if not story_file or story_data is None:
            return jsonify({'error': '未找到对应的故事'}), 404

        if new_surface:
            story_data['surface'] = new_surface
            story_data['data']['surface'] = new_surface
        if new_answer:
            story_data['data']['answer'] = new_answer
        if new_additional:
            story_data['data']['additional'] = new_additional
        if new_victory_condition:
            story_data['data']['victory_condition'] = new_victory_condition
        story_data.pop('password', None)

        filepath = os.path.join(runtime.STORY_RELEASE_DIR, story_file)
        with open(filepath, 'w', encoding='utf-8') as file_out:
            json.dump(story_data, file_out, ensure_ascii=False, indent=2)

        return jsonify({'success': True, 'message': '故事修改成功'})
    except Exception as error:
        return jsonify({'error': f'修改失败: {str(error)}'}), 500


@bp.route('/api/get_story_for_edit', methods=['POST'])
@limiter.limit('5 per minute')
def get_story_for_edit():
    """获取故事内容用于编辑（需全局发布口令）"""
    runtime = _runtime()
    try:
        data = request.get_json(silent=True) or {}
        story_id = data.get('story_id', '').strip()
        password = data.get('password', '').strip()

        if not story_id:
            return jsonify({'error': '请输入故事编号'}), 400
        if not password:
            return jsonify({'error': '请填写发布口令'}), 400
        guard = _plaza_password_guard(runtime)
        if guard:
            return guard
        if not verify_password(password, runtime.plaza_password_hash):
            return jsonify({'error': '发布口令错误'}), 403

        story_file, story_data = _find_story(runtime.STORY_RELEASE_DIR, story_id)
        if not story_file or story_data is None:
            return jsonify({'error': '未找到对应的故事'}), 404

        return jsonify({
            'success': True,
            'story': {
                'id': story_data.get('id'),
                'name': story_data.get('name'),
                'surface': story_data['data'].get('surface', ''),
                'answer': story_data['data'].get('answer', ''),
                'additional': story_data['data'].get('additional', ''),
                'victory_condition': story_data['data'].get('victory_condition', ''),
            },
        })
    except Exception as error:
        return jsonify({'error': f'获取失败: {str(error)}'}), 500


@bp.route('/api/admin_view_story', methods=['POST'])
def admin_view_story():
    """管理员查看故事详情"""
    runtime = _runtime()
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未登录'}), 403

    filename = request.form.get('filename')
    if not filename:
        return jsonify({'error': '参数不完整'}), 400

    filepath = safe_story_path(runtime.STORY_RELEASE_DIR, filename)
    if not filepath or not os.path.exists(filepath):
        return jsonify({'error': '文件不存在'}), 404

    try:
        with open(filepath, 'r', encoding='utf-8-sig') as file:
            story_data = json.load(file)
        return jsonify({
            'success': True,
            'story': {
                'id': story_data.get('id'),
                'name': story_data.get('name'),
                'surface': story_data['data'].get('surface', ''),
                'answer': story_data['data'].get('answer', ''),
                'additional': story_data['data'].get('additional', ''),
                'victory_condition': story_data['data'].get('victory_condition', ''),
            },
        })
    except Exception as error:
        return jsonify({'error': f'读取失败: {str(error)}'}), 500


@bp.route('/api/search_stories', methods=['GET'])
def search_stories():
    """搜索故事（用于下拉菜单）"""
    runtime = _runtime()
    query = request.args.get('q', '').strip().lower()
    stories: List[Dict[str, str]] = []
    for filename in _list_story_files(runtime.STORY_RELEASE_DIR):
        story_data = _load_json(runtime.STORY_RELEASE_DIR, filename)
        if story_data is None:
            continue
        story_info = _plaza_story_summary(story_data, filename)
        if query:
            if (query in story_info['name'].lower()
                    or query in story_info['id'].lower()
                    or query in story_info['surface'].lower()):
                stories.append(story_info)
        else:
            stories.append(story_info)
    stories.sort(key=lambda item: item.get('id', ''))
    return jsonify({'stories': stories})


@bp.route('/api/get_plaza_stories', methods=['GET'])
def get_plaza_stories():
    """获取故事广场列表"""
    runtime = _runtime()
    stories = []
    for filename in _list_story_files(runtime.STORY_RELEASE_DIR):
        story_data = _load_json(runtime.STORY_RELEASE_DIR, filename)
        if story_data is None:
            continue
        stories.append(_plaza_story_summary(story_data, filename))
    return jsonify({'stories': stories})


@bp.route('/api/get_pending_stories', methods=['GET'])
def get_pending_stories():
    """获取待审核故事列表（管理员专用）"""
    runtime = _runtime()
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未登录'}), 403
    stories = []
    for filename in _list_story_files(runtime.STORY_UPLOAD_DIR):
        story_data = _load_json(runtime.STORY_UPLOAD_DIR, filename)
        if story_data is None:
            continue
        stories.append(_plaza_story_summary(story_data, filename))
    return jsonify({'stories': stories})


@bp.route('/api/delete_released_story', methods=['POST'])
def delete_released_story():
    """删除已发布的故事（管理员）"""
    runtime = _runtime()
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未登录'}), 403
    filename = request.form.get('filename')
    if not filename:
        return jsonify({'error': '参数不完整'}), 400
    filepath = safe_story_path(runtime.STORY_RELEASE_DIR, filename)
    if not filepath or not os.path.exists(filepath):
        return jsonify({'error': '文件不存在'}), 404
    try:
        os.remove(filepath)
        return jsonify({'success': True})
    except Exception as error:
        return jsonify({'error': f'操作失败: {str(error)}'}), 500


@bp.route('/api/approve_story', methods=['POST'])
def approve_story():
    """审核通过故事"""
    runtime = _runtime()
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未登录'}), 403
    filename = request.form.get('filename')
    if not filename:
        return jsonify({'error': '参数不完整'}), 400
    source_path = safe_story_path(runtime.STORY_UPLOAD_DIR, filename)
    target_path = safe_story_path(runtime.STORY_RELEASE_DIR, filename)
    if not source_path or not target_path or not os.path.exists(source_path):
        return jsonify({'error': '文件不存在'}), 404
    try:
        shutil.move(source_path, target_path)
        return jsonify({'success': True})
    except Exception as error:
        return jsonify({'error': f'操作失败: {str(error)}'}), 500


@bp.route('/api/reject_story', methods=['POST'])
def reject_story():
    """拒绝故事"""
    runtime = _runtime()
    if not session.get('admin_logged_in'):
        return jsonify({'error': '未登录'}), 403
    filename = request.form.get('filename')
    if not filename:
        return jsonify({'error': '参数不完整'}), 400
    filepath = safe_story_path(runtime.STORY_UPLOAD_DIR, filename)
    if not filepath or not os.path.exists(filepath):
        return jsonify({'error': '文件不存在'}), 404
    try:
        os.remove(filepath)
        return jsonify({'success': True})
    except Exception as error:
        return jsonify({'error': f'操作失败: {str(error)}'}), 500


@bp.route('/api/load_story_from_plaza', methods=['POST'])
def load_story_from_plaza():
    """从故事广场加载故事到房间"""
    runtime = _runtime()
    data = request.get_json(silent=True) or {}
    code = (data.get('code') or '').strip().upper()
    filename = data.get('filename')
    if not runtime.room_session_matches(code, owner_only=True):
        return jsonify({'error': '只有房主可以加载故事'}), 403
    if not (code and filename):
        return jsonify({'error': '参数不完整'}), 400
    with runtime.rooms_lock:
        room = runtime.rooms.get(code)
        if not room:
            return jsonify({'error': '房间不存在'}), 404
        filepath = safe_story_path(runtime.STORY_RELEASE_DIR, filename)
        if not filepath or not os.path.exists(filepath):
            return jsonify({'error': '故事不存在'}), 404
        try:
            with open(filepath, 'r', encoding='utf-8-sig') as file:
                plaza_story = json.load(file)
            if 'stories' not in room:
                room['stories'] = []
            story = dict(plaza_story['data'])
            story['_title'] = plaza_story.get('name', '本话案件')
            room['stories'].append(story)
            room['current_story'] = len(room['stories']) - 1
            reset_data = _reset_room_for_new_case(room, '房主已载入新案件')
            story_count = len(room['stories'])
        except Exception as error:
            return jsonify({'error': f'加载失败: {str(error)}'}), 500
    runtime.socketio.emit('story_update', reset_data, room=code)
    runtime.socketio.emit(
        'question_queue_update', {'active': None, 'pending': [], 'locked': False}, room=code
    )
    return jsonify({'success': True, 'count': story_count, **reset_data})
