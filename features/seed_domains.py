# features/seed_domains.py
# ============================================================
# Usage:
# ============================================================

"""分野別の架空Markdownを既存DBへ冪等に追加する。"""
import json
from pathlib import Path

from lib import admin, importer
from lib.access import LGError, make_actor
from lib.config import ROOT, db_path
from lib.db import connect

DOMAIN_USERS = ("aoki", "ito", "ueno", "mori")
DOMAIN_PROJECTS = ("ゲーム開発", "数学研究", "歴史ゼミ")
MEMBERSHIPS = {"aoki": ("ゲーム開発",), "ito": ("数学研究",),
               "ueno": ("歴史ゼミ",), "mori": ("数学研究", "歴史ゼミ")}


def main(user: str, db: str | None = None) -> int:
    conn = connect(Path(db or db_path()))
    try:
        actor = make_actor(conn, user, "cli")
        setup = admin.seed_domain_setup(conn, actor, DOMAIN_USERS, DOMAIN_PROJECTS, MEMBERSHIPS)
        docs = read_docs()
        report = importer.run_import(conn, docs)
        if report["errors"]:
            raise LGError("\n".join(report["errors"]))
        conn.commit()
        print(json.dumps({**setup, **report}, ensure_ascii=False))
        return 0
    except LGError as exc:
        conn.rollback()
        print(json.dumps({"error": str(exc), "status": exc.code}, ensure_ascii=False))
        return 1
    finally:
        conn.close()


def read_docs() -> list:
    docs = []
    for owner in DOMAIN_USERS:
        directory = ROOT / "seed_domains" / owner
        docs.extend(importer.read_doc(path, owner, f"{owner}/{path.name}")
                    for path in sorted(directory.glob("*.md")))
    return docs
