"""
smoke_test.py — 不需要 API Key 的冒烟测试

验证：
  1. 模块能正常导入
  2. state_manager 能读取 JSON 文件
  3. build_context 能组装上下文
  4. JSON 解析器能处理各种格式
"""

import sys
import traceback
from pathlib import Path

# 确保能导入 engine 包
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


def test_imports():
    """测试所有模块能正常导入。"""
    print("1. 测试模块导入...")
    from engine.state_manager import (  # noqa: F401
        load_characters, load_world_lore, load_plot_timeline,
        build_context, apply_state_updates,
    )
    from engine.agent_callers import (  # noqa: F401
        call_writer, call_critic, call_archivist,
        _parse_json_response,
        WriterResult, CriticResult, ArchivistResult,
    )
    from engine.main_orchestrator import generate_chapter, save_chapter, save_summary  # noqa: F401
    print("   ✅ 所有模块导入成功")


def test_state_loading():
    """测试 JSON 状态文件加载。"""
    print("\n2. 测试状态文件加载...")
    from engine.state_manager import load_characters, load_world_lore, load_plot_timeline

    chars = load_characters()
    assert "characters" in chars, "characters.json 缺少 'characters' 键"
    print(f"   ✅ characters.json: {len(chars['characters'])} 个角色")

    lore = load_world_lore()
    assert "barrier" in lore, "world_lore.json 缺少 'barrier' 键"
    world_count = len(lore.get("worlds", []))
    if lore.get("active_realm"):
        world_count += 1
    assert world_count > 0, "world_lore.json 缺少 worlds 或 active_realm"
    print(f"   ✅ world_lore.json: {world_count} 个世界/活跃世界")

    timeline = load_plot_timeline()
    assert "recent_chapters" in timeline, "plot_timeline.json 缺少 'recent_chapters' 键"
    print(f"   ✅ plot_timeline.json: {len(timeline['recent_chapters'])} 章记录")


def test_build_context():
    """测试上下文组装。"""
    print("\n3. 测试 build_context...")
    from engine.state_manager import build_context

    outline = """
    节拍 B2：等待解释
    - 发生什么：Protagonist在城市异常后等待官方解释，继续处理通信维修
    - 谁：Protagonist
    - 在哪：城市街区/出租屋附近
    - 冲突：全球天空异常带来的公共恐慌与信息不足
    - 情绪：不安→克制
    """

    context = build_context(outline)

    # 基本检查
    assert len(context) > 100, "上下文太短"
    assert "STORY STATE" in context, "缺少 STORY STATE 模块"
    assert "CHARACTER CARDS" in context, "缺少 CHARACTER CARDS 模块"
    assert "WORLD RULES" in context, "缺少 WORLD RULES 模块"
    assert "ACTIVE FORESHADOWING" in context, "缺少 FORESHADOWING 模块"
    assert "Protagonist" in context, "上下文中应该包含Protagonist"

    print(f"   ✅ 上下文组装成功: {len(context)} 字符")
    print("   包含模块: STORY STATE, CHARACTER CARDS, WORLD RULES, FORESHADOWING")


def test_json_parser():
    """测试 JSON 解析器处理各种格式。"""
    print("\n4. 测试 JSON 解析器...")
    from engine.agent_callers import _parse_json_response

    # 纯 JSON
    r1 = _parse_json_response('{"score": 8, "passed": true}')
    assert r1["score"] == 8

    # 带代码块
    r2 = _parse_json_response('```json\n{"score": 7}\n```')
    assert r2["score"] == 7

    # 夹在文本中
    r3 = _parse_json_response('Here is the result:\n{"score": 9}\nDone.')
    assert r3["score"] == 9

    # 无效输入
    try:
        _parse_json_response("no json here at all")
        raise AssertionError("应该抛出 ValueError")
    except ValueError:
        pass

    print("   ✅ JSON 解析器测试全部通过")


def _run_smoke_test(fn) -> bool:
    """脚本模式 helper：复用 pytest 测试函数，但把异常转换成布尔结果。"""
    try:
        fn()
    except Exception as e:
        print(f"   ❌ 测试失败: {e}")
        traceback.print_exc()
        return False
    return True


def main():
    print("=" * 60)
    print("Novel Engine v5.0 — 冒烟测试")
    print("=" * 60)

    tests = [test_imports, test_state_loading, test_build_context, test_json_parser]
    results = [_run_smoke_test(fn) for fn in tests]

    print(f"\n{'='*60}")
    passed = sum(results)
    total = len(results)
    if all(results):
        print(f"✅ 全部通过 ({passed}/{total})")
    else:
        print(f"❌ 部分失败 ({passed}/{total})")
    print(f"{'='*60}")

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
