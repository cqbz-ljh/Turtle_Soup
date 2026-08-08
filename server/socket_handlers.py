"""Socket.IO room, queue, AI referee, and presence handlers."""

import time
import uuid
from typing import Any, Dict, Optional

from flask import request, session
from flask_socketio import emit, join_room, leave_room
from openai import OpenAI

from .prompts import build_referee_prompt, build_restore_prompt


def normalize_ruling(reply: Optional[str]) -> str:
    """Keep the public game record to the three legal turtle-soup rulings."""
    content = str(reply or '').strip()
    if content.startswith('不是'):
        return '不是'
    if content.startswith('不重要'):
        return '不重要'
    if content.startswith('是'):
        return '是'
    return content if content.startswith('[AI错误]') else '不重要'


def register_socket_handlers(socketio, runtime):
    """Register realtime handlers using the mutable state supplied by app.py."""

    def queue_payload(room: Dict[str, Any]) -> Dict[str, Any]:
        active = room.get('active_question')
        return {
            'active': ({
                'id': active['id'],
                'nickname': active['nickname'],
                'content': active['content'],
            } if active else None),
            'pending': [{
                'id': item['id'],
                'nickname': item['nickname'],
                'content': item['content'],
            } for item in room.get('question_queue', [])],
            'locked': bool(room.get('resolving') or room.get('passed')),
        }

    def emit_queue(code: str) -> None:
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            payload = queue_payload(room) if room else {'active': None, 'pending': [], 'locked': True}
        socketio.emit('question_queue_update', payload, room=code)

    def emit_online_users(code: str) -> None:
        now = time.time()
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if room and 'online_users' in room:
                users = [user for user, last_seen in room['online_users'].items()
                         if now - last_seen < 60]
            else:
                users = []
        socketio.emit('online_users_update', {'users': users}, room=code)

    def remove_room_if_empty(code: str) -> None:
        """Keep rooms through brief reconnects, then release unused state."""
        socketio.sleep(runtime.empty_room_grace_seconds)
        now = time.time()
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room:
                return
            active_users = {
                nickname: last_seen
                for nickname, last_seen in room.get('online_users', {}).items()
                if now - last_seen < 60
            }
            room['online_users'] = active_users
            if active_users:
                return
            runtime.rooms.pop(code, None)
        with runtime.socket_users_lock:
            for sid, info in list(runtime.socket_users.items()):
                if info.get('room_code') == code:
                    del runtime.socket_users[sid]
        print(f'[房间清理] {code} 已连续 {runtime.empty_room_grace_seconds} 秒无人在线，已删除')

    def process_next_question(code: str) -> None:
        """Consume exactly one question so all clients share one canonical chronology."""
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room or room.get('active_question') or room.get('resolving') or room.get('passed'):
                return
            queue = room.setdefault('question_queue', [])
            if not queue:
                return
            question = queue.pop(0)
            room['active_question'] = question
            room['messages'].append({
                'id': question['id'],
                'role': 'user',
                'content': question['content'],
                'nickname': question['nickname'],
            })
            room_copy = {
                'base_url': room['base_url'],
                'api_key': room['api_key'],
                'model': room['model'],
                'stories': room.get('stories'),
                'current_story': room.get('current_story'),
                'case_id': room.get('case_id'),
            }
            ai_context_copy = list(room.get('ai_context', []))

        socketio.emit('user_message', {
            'id': question['id'],
            'role': 'user',
            'content': question['content'],
            'nickname': question['nickname'],
            }, room=code)
        emit_queue(code)

        prompt = build_referee_prompt(room_copy, runtime.preset, runtime.story_restore_guide)
        messages = [{'role': 'system', 'content': prompt}]
        messages.extend(ai_context_copy)
        messages.append({'role': 'user', 'content': f"{question['nickname']}: {question['content']}"})
        try:
            client = OpenAI(base_url=room_copy['base_url'], api_key=room_copy['api_key'])
            completion = client.chat.completions.create(model=room_copy['model'], messages=messages)
            reply = normalize_ruling(completion.choices[0].message.content)
        except Exception:
            reply = '[AI错误]主持人暂时无法裁定，请稍后重试。'

        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room:
                return
            if room.get('case_id') != room_copy.get('case_id'):
                return
            active = room.get('active_question')
            if not active or active.get('id') != question['id']:
                return
            room['active_question'] = None
            if room.get('resolving') or room.get('passed'):
                return
            room['messages'].append({
                'id': str(uuid.uuid4()),
                'role': 'assistant',
                'content': reply,
                'nickname': 'AI 主持人',
                'question_id': question['id'],
            })
            room.setdefault('ai_context', []).extend([
                {'role': 'user', 'content': f"{question['nickname']}: {question['content']}"},
                {'role': 'assistant', 'content': reply},
            ])
            if len(room['ai_context']) > 40:
                room['ai_context'] = room['ai_context'][-40:]

        socketio.emit('ai_reply', {
            'role': 'assistant',
            'content': reply,
            'nickname': 'AI 主持人',
            'question_id': question['id'],
        }, room=code)
        emit_queue(code)
        socketio.start_background_task(process_next_question, code)

    def enqueue_question(code: str, nickname: str, content: str) -> Optional[str]:
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room:
                return '房间不存在'
            if room.get('resolving') or room.get('passed'):
                return '本话已经结案，不能继续提问'
            item = {'id': str(uuid.uuid4()), 'nickname': nickname, 'content': content}
            room.setdefault('question_queue', []).append(item)
        socketio.emit('question_queued', item, room=code)
        emit_queue(code)
        socketio.start_background_task(process_next_question, code)
        return None

    @socketio.on('connect')
    def handle_connect() -> None:
        pass

    @socketio.on('disconnect')
    def handle_disconnect() -> None:
        with runtime.socket_users_lock:
            user_info = runtime.socket_users.pop(request.sid, None)
        if not user_info:
            return
        code = user_info['room_code']
        nickname = user_info['nickname']
        leave_room(code)
        queue_changed = False
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if room:
                room.get('online_users', {}).pop(nickname, None)
                queue = room.setdefault('question_queue', [])
                filtered = [item for item in queue if item['nickname'] != nickname]
                queue_changed = len(filtered) != len(queue)
                room['question_queue'] = filtered
        emit_online_users(code)
        if queue_changed:
            emit_queue(code)
        socketio.start_background_task(remove_room_if_empty, code)

    @socketio.on('join')
    def handle_join(data: Dict[str, Any]) -> None:
        code = (data.get('code') or '').strip().upper()
        nickname = (data.get('nickname') or '').strip()
        if not code or not nickname:
            emit('error', {'message': '参数不完整'})
            return
        if session.get('room_code') != code or session.get('nickname') != nickname:
            emit('error', {'message': '房间身份已失效，请重新加入'})
            return
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room:
                emit('error', {'message': '房间不存在'})
                return
            if nickname not in room['members']:
                emit('error', {'message': '未加入房间'})
                return
            room.setdefault('online_users', {})
            room.setdefault('question_queue', [])
            room.setdefault('active_question', None)
        with runtime.socket_users_lock:
            for sid, info in list(runtime.socket_users.items()):
                if info['room_code'] == code and info['nickname'] == nickname:
                    del runtime.socket_users[sid]
            runtime.socket_users[request.sid] = {'room_code': code, 'nickname': nickname}
        join_room(code)
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if room:
                room['online_users'][nickname] = time.time()
                initial = {
                    'messages': room.get('messages', []),
                    'chat_messages': room.get('chat_messages', []),
                    'owner': room['owner'],
                    'model': room['model'],
                    'queue': queue_payload(room),
                    'passed': bool(room.get('passed')),
                    'case_id': room.get('case_id'),
                }
            else:
                initial = None
        emit_online_users(code)
        if initial:
            emit('initial_state', initial)

    @socketio.on('enqueue_ai_question')
    @socketio.on('send_ai_message')
    def handle_enqueue_ai_question(data: Dict[str, Any]) -> None:
        with runtime.socket_users_lock:
            user_info = runtime.socket_users.get(request.sid)
        if not user_info:
            emit('error', {'message': '请先加入房间'})
            return
        content = (data.get('content') or '').strip()
        if not content:
            return
        if len(content) > 2000:
            emit('error', {'message': '问题不能超过2000个字符'})
            return
        error = enqueue_question(user_info['room_code'], user_info['nickname'], content)
        if error:
            emit('error', {'message': error})

    @socketio.on('cancel_queued_question')
    def handle_cancel_queued_question(data: Dict[str, Any]) -> None:
        with runtime.socket_users_lock:
            user_info = runtime.socket_users.get(request.sid)
        question_id = (data.get('id') or '').strip()
        if not user_info or not question_id:
            emit('error', {'message': '未找到待取消的问题'})
            return
        code = user_info['room_code']
        nickname = user_info['nickname']
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room:
                emit('error', {'message': '房间不存在'})
                return
            queue = room.setdefault('question_queue', [])
            updated = [item for item in queue if not (item['id'] == question_id and item['nickname'] == nickname)]
            if len(updated) == len(queue):
                emit('error', {'message': '该问题已开始处理或不存在'})
                return
            room['question_queue'] = updated
        emit_queue(code)

    @socketio.on('send_chat_message')
    def handle_send_chat_message(data: Dict[str, Any]) -> None:
        with runtime.socket_users_lock:
            user_info = runtime.socket_users.get(request.sid)
        if not user_info:
            emit('error', {'message': '请先加入房间'})
            return
        content = (data.get('content') or '').strip()
        if not content:
            return
        if len(content) > 2000:
            emit('error', {'message': '消息不能超过2000个字符'})
            return
        code = user_info['room_code']
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room:
                emit('error', {'message': '房间不存在'})
                return
            room.setdefault('chat_messages', []).append({
                'nickname': user_info['nickname'], 'content': content, 'time': int(time.time())
            })
            if len(room['chat_messages']) > 100:
                room['chat_messages'] = room['chat_messages'][-100:]
        socketio.emit('chat_message', {
            'nickname': user_info['nickname'], 'content': content
        }, room=code)

    @socketio.on('restore_story')
    def handle_restore_story(data: Dict[str, Any]) -> None:
        with runtime.socket_users_lock:
            user_info = runtime.socket_users.get(request.sid)
        if not user_info:
            emit('error', {'message': '请先加入房间'})
            return
        content = (data.get('content') or '').strip()
        if not content:
            return
        if len(content) > 4000:
            emit('error', {'message': '还原内容不能超过4000个字符'})
            return
        code = user_info['room_code']
        nickname = user_info['nickname']
        with runtime.rooms_lock:
            room = runtime.rooms.get(code)
            if not room or not room.get('stories') or room.get('current_story') is None:
                emit('error', {'message': '当前房间没有题目'})
                return
            if room.get('resolving') or room.get('passed'):
                emit('error', {'message': '本话正在结案或已结束'})
                return
            story = room['stories'][room['current_story']]
            room['resolving'] = True
            room['question_queue'] = []
            room['messages'].append({
                'id': str(uuid.uuid4()),
                'role': 'resolution',
                'content': content,
                'nickname': nickname,
            })
            room_copy = {
                'base_url': room['base_url'],
                'api_key': room['api_key'],
                'model': room['model'],
                'answer': story.get('answer', ''),
                'victory_condition': story.get('victory_condition', ''),
                'case_id': room.get('case_id'),
            }
        socketio.emit('resolution_started', {'nickname': nickname}, room=code)
        emit_queue(code)

        def restore_task() -> None:
            prompt = build_restore_prompt(
                room_copy['answer'], room_copy['victory_condition'], content
            )
            try:
                client = OpenAI(base_url=room_copy['base_url'], api_key=room_copy['api_key'])
                completion = client.chat.completions.create(
                    model=room_copy['model'], messages=[{'role': 'user', 'content': prompt}]
                )
                verdict = completion.choices[0].message.content or '故事还原错误'
            except Exception:
                verdict = '[AI错误]主持人暂时无法裁定，请稍后重试。'
            passed = '故事还原正确' in verdict or '故事还原大致正确' in verdict
            with runtime.rooms_lock:
                room = runtime.rooms.get(code)
                if not room:
                    return
                if room.get('case_id') != room_copy.get('case_id'):
                    return
                room['resolving'] = False
                room['active_question'] = None
                if passed:
                    room['passed'] = True
                    room['reveal_answer_flag'] = True
                room['messages'].append({
                    'id': str(uuid.uuid4()),
                    'role': 'verdict',
                    'content': verdict,
                    'nickname': 'AI 主持人',
                })
            socketio.emit('resolution_result', {'verdict': verdict, 'passed': passed}, room=code)
            if passed:
                socketio.emit('story_update', {}, room=code)
                socketio.emit('room_resolved', {'message': '本话结案'}, room=code)
                socketio.emit('pass', {'message': '本话结案'}, room=code)
            emit_queue(code)
            if not passed:
                socketio.start_background_task(process_next_question, code)

        socketio.start_background_task(restore_task)

    @socketio.on('heartbeat')
    def handle_heartbeat() -> None:
        with runtime.socket_users_lock:
            user_info = runtime.socket_users.get(request.sid)
        if user_info:
            with runtime.rooms_lock:
                room = runtime.rooms.get(user_info['room_code'])
                if room and 'online_users' in room:
                    room['online_users'][user_info['nickname']] = time.time()
