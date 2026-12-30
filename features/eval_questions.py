# features/eval_questions.py
# ============================================================
# Usage:
# ============================================================

"""評価に使う質問10問。expect は正解の根拠("owner:import_key")。no_record は「記録なし」が正解。"""

QUESTIONS = [
    {"q": "E2で複数温度にしたのはなぜ?", "expect": ["suzuki:dec", "suzuki:r1"]},
    {"q": "E4で力場Bの本番計算をしたのはなぜ?", "expect": ["suzuki:dec2", "suzuki:r3"]},
    {"q": "解析窗口を330 K中心にしたのはなぜ?", "expect": ["tanaka:r5", "tanaka:d-analysis"]},
    {"q": "H2はどの仮説を修正したもの?", "expect": ["sato:h1"]},
    {"q": "E1はどの仮説を検証する実験?", "expect": ["sato:h1"]},
    {"q": "力場Bを採用する決定の根拠は?", "expect": ["suzuki:r3", "sato:d-forcefield"]},
    {"q": "R5のRMSDの温度依存性は?", "expect": ["suzuki:e2", "sato:h2"]},
    {"q": "H1を反証した結果はどれ?", "expect": ["sato:h1"]},
    {"q": "NMRスペクトルは何を示している?", "expect": [], "no_record": True},
    {"q": "次年度の科研費申請のスケジュールは?", "expect": [], "no_record": True},
]

# 既存10問とは対象・言い回しを変えた保持評価。LLMの回答を見る前に正解を固定する。
HELDOUT = [
    {"q": "E1の初回シミュレーションで判明した課題は?", "expect": ["suzuki:r1"]},
    {"q": "E3の比較では、どの力場が二次構造を保った?", "expect": ["suzuki:r3"]},
    {"q": "E4本番MDはどんな条件で走らせた?", "expect": ["suzuki:e4"]},
    {"q": "解析温度を330 Kに絞った判断の理由は?", "expect": ["tanaka:dec3"]},
    {"q": "H1を見直すことになった直接の観測は?", "expect": ["suzuki:r2"]},
    {"q": "R5で360 Kの平均RMSDはいくつ?", "expect": ["tanaka:r5"]},
    {"q": "力場Bを選ぶ材料になった比較結果は?", "expect": ["suzuki:r3"]},
    {"q": "E2では1温度あたり何本の反復を行った?", "expect": ["suzuki:e2"]},
    {"q": "NMR測定の結果を示す記録はある?", "expect": [], "no_record": True},
    {"q": "量子計算の入力ファイルに関する記録はある?", "expect": [], "no_record": True},
]

STANDARD2 = [
    {"q": "E2で複数温度にしたのはなぜ?", "expect": ["suzuki:dec", "sato:d-temperature"]},
    {"q": "E4で力場Bの本番計算をしたのはなぜ?", "expect": ["suzuki:dec2", "suzuki:r3"]},
    {"q": "解析窗口を330 K中心にしたのはなぜ?", "expect": ["tanaka:dec3", "tanaka:r5"]},
    {"q": "H2はどの仮説を修正したもの?", "expect": ["sato:h2", "sato:h1"]},
    {"q": "E1はどの仮説を検証する実験?", "expect": ["sato:h1"]},
    {"q": "力場Bを採用する決定の根拠は?", "expect": ["suzuki:r3", "sato:d-forcefield"]},
    {"q": "R5のRMSDの温度依存性は?", "expect": ["tanaka:r5"]},
    {"q": "H1を反証した結果はどれ?", "expect": ["suzuki:r2"]},
    {"q": "NMRスペクトルは何を示している?", "expect": [], "no_record": True},
    {"q": "次年度の科研費申請のスケジュールは?", "expect": [], "no_record": True},
]

FRESH = [
    {"q": "変異Aの予測構造では接触数がどうなった?", "expect": ["sato:modeling-note"]},
    {"q": "野生型と変異AのループRMSDはいくつ?", "expect": ["sato:structure-compare"]},
    {"q": "PAPER1はどのような文献という設定?", "expect": ["sato:paper1"]},
    {"q": "力場A/Bの比較実験では何を評価指標にした?", "expect": ["suzuki:e3"]},
    {"q": "R4で得たトラジェクトリの長さと本数は?", "expect": ["suzuki:r4"]},
    {"q": "温度と時間の設定メモが参照した文献は?", "expect": ["suzuki:md-note"]},
    {"q": "PAPER2は何についてのレビュー?", "expect": ["suzuki:paper2"]},
    {"q": "反復間RMSDの標準偏差はどの範囲?", "expect": ["tanaka:variance-note"]},
    {"q": "X線結晶解析の結果を示す記録はある?", "expect": [], "no_record": True},
    {"q": "次年度の採用面接日程を示す記録はある?", "expect": [], "no_record": True},
]

# 記録ありは、答えが1つの記録に特定できる問いだけ。題名の言葉や記録の呼び名はなるべく使わない。
FRESH2 = [
    {"q": "変異を入れると高温でも形が崩れにくくなる、と最初に予想した仮説はどれ?", "expect": ["sato:h1"]},
    {"q": "見直し後の考えでは、何K以上になると接触の組み替えが始まるとされる?", "expect": ["sato:h2"]},
    {"q": "シミュレーションを始める構造には何を使うことになっている?", "expect": ["sato:modeling-note"]},
    {"q": "1つの温度だけでは変異の影響が分からないのでは、と指摘が出た話し合いはどれ?", "expect": ["sato:d-temperature"]},
    {"q": "二次構造の再現性を重く見て片方の力場を推す意見にまとまった話し合いはどれ?", "expect": ["sato:d-forcefield"]},
    {"q": "300 K・100 nsの計算の出力はどう評価された?", "expect": ["suzuki:r1"]},
    {"q": "一番はじめの計算では、どの系を何本ずつ走らせた?", "expect": ["suzuki:e1"]},
    {"q": "温度を3通りにした実験では、1本を何nsにした?", "expect": ["suzuki:e2"]},
    {"q": "比較で劣った方の力場では、何が大きかった?", "expect": ["suzuki:r3"]},
    {"q": "本番計算の出力の解析は誰に頼むことになった?", "expect": ["suzuki:r4"]},
    {"q": "条件の変更は、いつから適用すると決まった?", "expect": ["suzuki:dec"]},
    {"q": "反復ごとの初期速度の与え方はどこにまとめてある?", "expect": ["suzuki:md-note"]},
    {"q": "tanaka、sato、suzukiの3人で解釈を話し合った結論は?", "expect": ["tanaka:d-analysis"]},
    {"q": "300 Kを解析の中心にしなかったのはなぜ?", "expect": ["tanaka:dec3"]},
    {"q": "解析の手順では、どの指標を計算することになっている?", "expect": ["tanaka:analysis-note"]},
    {"q": "総説を読んで一般的な傾向をまとめたのはどの記録?", "expect": ["tanaka:survey-note"]},
    {"q": "電子顕微鏡で観察した記録はある?", "expect": [], "no_record": True},
    {"q": "ドッキング計算をした記録はある?", "expect": [], "no_record": True},
    {"q": "試薬の発注について書いた記録はある?", "expect": [], "no_record": True},
    {"q": "学会発表の予定を書いた記録はある?", "expect": [], "no_record": True},
]
