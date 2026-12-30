# features/eval_domain_questions.py
# ============================================================
# Usage:
# ============================================================

"""分野横断評価の固定質問。評価実行は行わず、正解と質問者だけを定義する。"""


def question(domain: str, user: str, text: str, expect: list[str] | None = None) -> dict:
    item = {"domain": domain, "user": user, "q": text, "expect": expect or []}
    if not item["expect"]:
        item["no_record"] = True
    return item


QUESTIONS = [
    question("game", "aoki", "導入説明を短くしても協力の目的が伝わると予想した内容は?", ["aoki:hypothesis-game"]),
    question("game", "aoki", "試遊後も参加者が説明できたものは何?", ["aoki:result-game"]),
    question("game", "aoki", "導入後のヘルプをどう扱う案が話し合われた?", ["aoki:discussion-game"]),
    question("game", "aoki", "試遊と話し合いを踏まえ、どの導入方針を採用した?", ["aoki:decision-game"]),
    question("game", "aoki", "導入画面の仕様に含めた操作と支援は何?", ["aoki:spec-game"]),
    question("game", "aoki", "協力の目的を最初に示す資料はどれ?", ["aoki:source-game"]),
    question("game", "aoki", "導入画面の試作が依存している成果物は?", ["aoki:prototype-game"]),
    question("game", "aoki", "導入後に表示する支援候補を整理した記録は?", ["aoki:note-game"]),
    question("game", "aoki", "音声認識の評価結果を示す記録はある?"),
    question("game", "aoki", "次回アップデートの発売日を示す記録はある?"),
    question("game", "aoki", "実在タイトルの売上推移を扱う記録はある?"),
    question("game", "aoki", "海外ユーザーの課金額を比較した記録はある?"),
    question("math", "ito", "数値計算で有限回の安定という予想に反した現象は?", ["ito:counterexample-math"]),
    question("math", "ito", "反例を受けて、どのような条件付きの見方に直した?", ["ito:revised-math"]),
    question("math", "ito", "反例を避けるために議論した修正案は?", ["ito:seminar-math"]),
    question("math", "ito", "条件付きの収束を示す証明の骨子はどれ?", ["ito:proof-math"]),
    question("math", "ito", "条件付き反復で縮む量を記した成果物は?", ["ito:lemma-math"]),
    question("math", "ito", "収束条件を整理する講義ノートはどれ?", ["ito:source-math"]),
    question("math", "ito", "複数の初期値で反復列を確かめた記録は?", ["ito:check-math"]),
    question("math", "ito", "初期値に依存しない収束を問う記録は?", ["ito:question-math"]),
    question("math", "ito", "素数分布の証明を扱う記録はある?"),
    question("math", "ito", "実在する大学の講義日程を扱う記録はある?"),
    question("math", "ito", "暗号鍵の生成手順を扱う記録はある?"),
    question("math", "ito", "気象観測の時系列を扱う記録はある?"),
    question("history", "ueno", "制度変更を行政側の再編から説明する解釈は?", ["ueno:interpretation-b"]),
    question("history", "ueno", "税の記載方法について先に起きた変化は?", ["ueno:source-result"]),
    question("history", "ueno", "制度変更の主体を見直す話し合いはどれ?", ["ueno:seminar-history"]),
    question("history", "ueno", "発表で中心にする立場として決めたものは?", ["ueno:decision-history"]),
    question("history", "ueno", "港の制度を考える一次資料として扱ったものは?", ["ueno:source-history"]),
    question("history", "ueno", "ゼミ発表の構成案をまとめた成果物は?", ["ueno:poster-history"]),
    question("history", "ueno", "ポスターの構成に依存する発表資料は?", ["ueno:presentation-history"]),
    question("history", "ueno", "史料に記された年代を照合したメモは?", ["ueno:note-history"]),
    question("history", "ueno", "実在する王朝の系譜を扱う記録はある?"),
    question("history", "ueno", "来年度の博物館の開館日を扱う記録はある?"),
    question("history", "ueno", "港町の人口統計を扱う記録はある?"),
    question("history", "ueno", "海外旅行の行程を扱う記録はある?"),
]
