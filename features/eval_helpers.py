# features/eval_helpers.py
# ============================================================
# Usage:
# ============================================================

"""評価実行時にLLMの使用量を記録する小さなラッパー。"""


class UsageLLM:
    """LLM の使用量を記録するだけの包み。"""

    def __init__(self, inner, usages: list):
        self.inner, self.usages = inner, usages

    def complete(self, messages, tools):
        result = self.inner.complete(messages, tools)
        self.usages.append(result.get("usage"))
        return result

    def close(self):
        if hasattr(self.inner, "close"):
            self.inner.close()
