#!/usr/bin/env python3
"""未読対応の「確認済み台帳」。一度見た件に下書きを作り直さないための記録。

使い方:
  ledger.py check <key> <last_ts>    → 台帳にあり、その後に新着が無ければ "SKIP <決定>"、無ければ "NEW"
  ledger.py add <key> <last_ts> <decision> [note]
  ledger.py list [days]

key の形:  gmail:<アカウント>:<threadId>  /  slack:<channel>:<thread_ts または ts>
last_ts:   そのスレッドで自分以外が最後に書いた時刻（ISO 8601 か UNIX 秒）
decision:  draft / proposed / no-draft / not-needed / done / checked / waiting
本文や秘密値は書かない（件名の要約程度まで）。
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _path():
    if os.environ.get("INBOX_GO_LEDGER"):
        return os.environ["INBOX_GO_LEDGER"]
    conf = Path(os.path.expanduser(os.environ.get("INBOX_GO_CONFIG", "~/.claude/inbox-go/config.json")))
    if conf.exists():
        v = json.loads(conf.read_text()).get("ledger_path")
        if v:
            return v
    return "~/.claude/inbox-go/checked.jsonl"


PATH = Path(os.path.expanduser(_path()))


def ts(v):
    try:
        return float(v)
    except ValueError:
        return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp()


def load():
    rows = {}
    if PATH.exists():
        for line in PATH.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                rows[r["key"]] = r
    return rows


def main(a):
    need = {"check": 3, "add": 4}
    if a[0] in need and len(a) < need[a[0]]:
        sys.exit(__doc__)
    if a[0] == "check":
        r = load().get(a[1])
        if r and ts(a[2]) <= r["last_ts"] + 1:
            print(f"SKIP {r['decision']} {r.get('note', '')}".strip())
        else:
            print("NEW")
    elif a[0] == "add":
        PATH.parent.mkdir(parents=True, exist_ok=True)
        row = {"key": a[1], "last_ts": ts(a[2]), "decision": a[3], "note": a[4] if len(a) > 4 else "",
               "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with PATH.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("OK")
    elif a[0] == "list":
        since = datetime.now(timezone.utc) - timedelta(days=int(a[1]) if len(a) > 1 else 14)
        for r in load().values():
            if datetime.fromisoformat(r["checked_at"]) >= since:
                print(r["key"], r["decision"], r.get("note", ""))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:] or ["?"])
