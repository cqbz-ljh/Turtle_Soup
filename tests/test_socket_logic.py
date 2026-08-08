from server.plaza_routes import _reset_room_for_new_case
from server.prompts import STORY_RESTORE_GUIDE, build_referee_prompt, build_restore_prompt
from server.socket_handlers import normalize_ruling


def test_normalize_ruling():
    assert normalize_ruling('是') == '是'
    assert normalize_ruling('是的，他是凶手') == '是'
    assert normalize_ruling('不是这样') == '不是'
    assert normalize_ruling('不重要') == '不重要'
    assert normalize_ruling('[AI错误]超时') == '[AI错误]超时'
    assert normalize_ruling('随便说的话') == '不重要'
    assert normalize_ruling(None) == '不重要'


def test_build_referee_prompt_with_story():
    room = {
        'stories': [{
            'surface': '汤面内容',
            'answer': '汤底秘密',
            'additional': '补充说明',
            'victory_condition': '胜利条件',
        }],
        'current_story': 0,
    }
    prompt = build_referee_prompt(room, None, STORY_RESTORE_GUIDE)
    assert '汤面内容' in prompt
    assert '汤底秘密' in prompt
    assert '胜利条件' in prompt
    assert '绝不能主动透露' not in prompt or '不能' in prompt


def test_build_referee_prompt_without_story():
    prompt = build_referee_prompt({'stories': [], 'current_story': None}, None, STORY_RESTORE_GUIDE)
    assert '还没有加载题目' in prompt


def test_build_referee_prompt_uses_preset():
    room = {'stories': [], 'current_story': None}
    prompt = build_referee_prompt(room, '自定义预设', STORY_RESTORE_GUIDE)
    assert prompt.startswith('自定义预设')


def test_build_restore_prompt():
    prompt = build_restore_prompt('完整汤底', '核心条件', '玩家还原内容')
    assert '完整汤底' in prompt
    assert '核心条件' in prompt
    assert '玩家还原内容' in prompt


def test_reset_room_for_new_case():
    room = {
        'messages': [{'role': 'user'}],
        'question_queue': [{'id': 'q1'}],
        'chat_messages': [],
        'passed': True,
        'resolving': True,
        'active_question': {'id': 'a1'},
    }
    result = _reset_room_for_new_case(room, '新题已开启')
    assert result['reset'] is True
    assert room['case_id'] == result['case_id']
    assert room['messages'] == []
    assert room['question_queue'] == []
    assert room['active_question'] is None
    assert room['passed'] is False
    assert room['resolving'] is False
    assert len(room['chat_messages']) == 1
    assert room['chat_messages'][0]['system'] is True
