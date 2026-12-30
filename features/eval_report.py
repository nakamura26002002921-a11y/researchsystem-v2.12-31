# features/eval_report.py
# ============================================================
# Usage:
# ============================================================

"""評価結果の画面表示と保存。"""
import json
from pathlib import Path


def print_row(number: int, row: dict, item: dict) -> None:
    score = row["score"]
    elapsed = f"{score['elapsed_seconds']:.1f}s"
    if score["error"]:
        print(f"Q{number}: エラー: {score['error']} ({elapsed})")
    elif item.get("no_record"):
        print(f"Q{number}: 「記録なし」が正解 → {'OK' if score['no_record_ok'] else 'NG'} / {elapsed}  {item['q']}")
    else:
        print(f"Q{number}: 再現率 {score['recall']:.0%} / 誤引用 {len(score['unverified'])} / {elapsed}  {item['q']}")
        if score["missing_ids"]:
            print(f"    不足: {score['missing_ids']}")
        if score["unverified"]:
            print(f"    未確認の引用: {score['unverified']}")


def print_summary(s: dict, questions: list) -> None:
    answerable = sum(not q.get("no_record") for q in questions)
    print("\n== まとめ ==")
    print(f"根拠の再現率(平均, 記録あり{answerable}問): {s['recall_mean']:.0%}")
    print(f"誤った引用の数(合計): {s['wrong_citation_count']}")
    print(f"「記録なし」正解: {s['no_record_ok']}/{len(questions) - answerable}")
    print(f"応答時間: 平均 {s['response_seconds_mean']:.1f}s / 合計 {s['response_seconds_total']:.1f}s")


def save_report(path: Path, report: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"評価結果を保存しました: {path}")
