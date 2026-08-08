"""Shared prompt construction for the AI referee."""

from typing import Any, Dict, Optional


STORY_RESTORE_GUIDE = (
    "【重要规则补充】\n"
    "1. 你是海龟汤推理游戏的主持人，你知道完整的汤底（答案），但绝对不能主动透露汤底的任何内容。玩家提问时你只能回答'是'、'不是'或'不重要'，不得给提示或解释。\n"
    "2. 当玩家输入'整理线索'时，只整理此前已明确回答过的内容，不得扩展联想或透露汤底。\n"
    "3. 当玩家输入的内容以'【故事还原】'开头时，根据汤底和胜利条件判断。只回复'故事还原错误'、'故事还原正确'或'故事还原大致正确'。\n"
    "4. 其余时间严格按照海龟汤规则回答'是'、'不是'或'不重要'。\n"
)


def build_referee_prompt(room_copy: Dict[str, Any], preset: Optional[str],
                         guide: str = STORY_RESTORE_GUIDE) -> str:
    """Build the system prompt for the turtle-soup referee of a room."""
    stories = room_copy.get('stories') or []
    index = room_copy.get('current_story')
    if index is not None and 0 <= index < len(stories):
        story = stories[index]
        if preset and preset.strip():
            return preset + '\n' + guide
        return (
            '你现在是海龟汤推理游戏的主持人。以下是完整汤底（答案），你需要根据汤底回答玩家的问题，但绝对不能主动透露汤底。\n\n'
            f"汤面（玩家看到的谜题）：{story.get('surface', '')}\n\n"
            f"汤底（完整真相，仅供你参考，绝对保密）：{story.get('answer', '')}\n\n"
            f"补充说明（仅供AI参考）：{story.get('additional', '')}\n\n"
            f"胜利条件：{story.get('victory_condition', '')}\n\n{guide}"
        )
    if preset and preset.strip():
        return preset + '\n' + guide
    return '当前房间还没有加载题目，请房主从故事广场选择或上传海龟汤题目。'


def build_restore_prompt(answer: str, victory_condition: str, content: str) -> str:
    """Build the single user prompt used for story-restoration verdicts."""
    return (
        f"玩家正在进行故事还原。以下是完整汤底：\n\n{answer}\n\n"
        f"胜利条件：{victory_condition}\n\n玩家还原的内容为：\n{content}\n\n"
        "请根据汤底和胜利条件进行判断。判断标准：不需要完全一字不差，只要玩家还原的故事涵盖了胜利条件中要求的核心要点和大致意思即可。"
        "如果完全偏离或遗漏核心要点回复'故事还原错误'，如果涵盖核心要点和大致意思回复'故事还原正确'，"
        "如果覆盖大部分但有少量偏差回复'故事还原大致正确'。只回复这三个标签之一，不能有其他内容。"
    )
