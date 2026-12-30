# features/eval_domain_heldout.py
# ============================================================
# Usage:
# ============================================================

"""最終確認用の分野別固定質問。評価結果を見る前に正解を固定する。"""


def question(domain: str, user: str, text: str, expect: list[str] | None = None) -> dict:
    item = {"domain": domain, "user": user, "q": text, "expect": expect or []}
    if not item["expect"]:
        item["no_record"] = True
    return item


QUESTIONS = [
    question("game", "aoki", "短い案内でも目的を保てるとした前提は?", ["aoki:hypothesis-game"]),
    question("game", "aoki", "お試し版の後、参加者の理解について何が確認された?", ["aoki:result-game"]),
    question("game", "aoki", "追加機能の案内を後から出す案を扱った話し合いは?", ["aoki:discussion-game"]),
    question("game", "aoki", "確認結果を受けて採択された最初の画面の方針は?", ["aoki:decision-game"]),
    question("game", "aoki", "最初の画面に盛り込む表示と補助機能は?", ["aoki:spec-game"]),
    question("game", "aoki", "画面の試作が前提にした成果物は?", ["aoki:prototype-game"]),
    question("game", "aoki", "協力する目的を冒頭で示す根拠資料は?", ["aoki:source-game"]),
    question("game", "aoki", "後から提示する案内の候補をまとめたものは?", ["aoki:note-game"]),
    question("game", "aoki", "実在ゲームの販売本数を比較した記録はある?"),
    question("game", "aoki", "次の版の公開日を決めた記録はある?"),
    question("game", "aoki", "音声入力の精度を測った記録はある?"),
    question("game", "aoki", "海外利用者の支払額を分析した記録はある?"),
    question("math", "ito", "最初に置かれた反復の収束予測は?", ["ito:conjecture-math"]),
    question("math", "ito", "異なる出発点を使った数値確認はどの記録か?", ["ito:check-math"]),
    question("math", "ito", "予測に反して周期が残った結果は?", ["ito:counterexample-math"]),
    question("math", "ito", "反例の後、どんな条件を付ける案を検討した?", ["ito:seminar-math"]),
    question("math", "ito", "反例と議論を受けて採択した方針は?", ["ito:decision-math"]),
    question("math", "ito", "条件を付けた後の収束予測を記したものは?", ["ito:revised-math"]),
    question("math", "ito", "反復のたびに距離がどう変わるとした補題は?", ["ito:lemma-math"]),
    question("math", "ito", "縮小する補題を使った証明の骨格は?", ["ito:proof-math"]),
    question("math", "ito", "素数の分布を証明する記録はある?"),
    question("math", "ito", "実在大学の授業日程を扱う記録はある?"),
    question("math", "ito", "暗号秘密鍵の作り方を扱う記録はある?"),
    question("math", "ito", "気象センサーの時系列を扱う記録はある?"),
    question("history", "ueno", "制度変更の原因について最初に置いた見方は?", ["ueno:interpretation-a"]),
    question("history", "ueno", "港の記録を順番に確認した作業は?", ["ueno:archive-check"]),
    question("history", "ueno", "税の記述と交易量の前後関係を示す結果は?", ["ueno:source-result"]),
    question("history", "ueno", "変更を担った主体を再検討した話し合いは?", ["ueno:seminar-history"]),
    question("history", "ueno", "行政組織の変化を重視する見方は?", ["ueno:interpretation-b"]),
    question("history", "ueno", "発表で軸にすると決めた説明は?", ["ueno:decision-history"]),
    question("history", "ueno", "制度を考える際に使った一次資料は?", ["ueno:source-history"]),
    question("history", "ueno", "史料の年代を突き合わせたメモは?", ["ueno:note-history"]),
    question("history", "ueno", "実在王朝の系図を扱う記録はある?"),
    question("history", "ueno", "来年の博物館の開館予定を扱う記録はある?"),
    question("history", "ueno", "港町の人口推移を扱う記録はある?"),
    question("history", "ueno", "海外旅行の日程を扱う記録はある?"),
]
