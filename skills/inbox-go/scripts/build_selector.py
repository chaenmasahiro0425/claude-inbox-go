#!/usr/bin/env python3
"""未読対応の選択UI（不要／すすめる／詳細＋GO）を組み立てる。

入力 JSON（1件ずつ）:
{"sections":[{"title":"至急・今日","items":[
  {"id":"G1","prio":1,"who":"個人Gmail｜相手","title":"何の件か","summary":"状況・中身",
   "action":"すすめるを選んだら何をするか","rec":"s|d|n",
   "key":"gmail:<acct>:<threadId>","last_ts":1767225600,"note":"台帳用の短いメモ"}]}]}

出力:
  --html  show_widget の widget_code にそのまま渡すHTML
  --map   id → 台帳キー・last_ts・推奨・メモ の対応表（GO後の作業と台帳記録に使う）
秘密値（パスワード・APIキー・認証コード）は入力に入れない。
"""
import argparse, json, pathlib, sys

TPL = pathlib.Path(__file__).resolve().parent.parent / "assets" / "selector.html"
MARK = "/*__DATA__*/[]"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--html", required=True)
    ap.add_argument("--map", required=True)
    a = ap.parse_args()
    paths = [pathlib.Path(p).resolve() for p in (a.input, a.html, a.map)]
    if len(set(paths)) < 3:
        sys.exit("入力・--html・--map は別々のファイルにしてください")
    src = json.loads(pathlib.Path(a.input).read_text())
    data, mp, seen = [], {}, set()
    for sec in src["sections"]:
        rows = []
        for it in sec["items"]:
            i = it["id"]
            if i in seen:
                sys.exit(f"id が重複: {i}")
            seen.add(i)
            if it.get("rec", "n") not in ("s", "d", "n"):
                sys.exit(f"rec は s/d/n のどれか: {i}")
            if it.get("prio") not in (1, 2, 3):
                sys.exit(f"prio は 1/2/3: {i}")
            rows.append([i, it["prio"], it["who"], it["title"], it.get("summary", ""),
                         it["action"], it.get("rec", "n")])
            mp[i] = {k: it.get(k) for k in ("key", "last_ts", "rec", "note", "title")}
        data.append([sec["title"], rows])
    tpl = TPL.read_text()
    if MARK not in tpl:
        sys.exit("テンプレートの差し込み位置が見つからない")
    js = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    pathlib.Path(a.html).write_text(tpl.replace(MARK, js))
    pathlib.Path(a.map).write_text(json.dumps(mp, ensure_ascii=False, indent=1))
    n = sum(len(s[1]) for s in data)
    nokey = [i for i, v in mp.items() if not v.get("key")]
    print(f"{n}件 → {a.html}")
    if nokey:
        print("台帳キーなし（記録できない）: " + ", ".join(nokey))

if __name__ == "__main__":
    main()
