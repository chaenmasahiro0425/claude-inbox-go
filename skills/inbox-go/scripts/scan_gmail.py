#!/usr/bin/env python3
"""未読対応のGmail集計（読み取りのみ）。確認済み台帳に載っている件を除き、新着だけを出す。

使い方:
  scan_gmail.py [--chars 400]

出力:
  ■新着        台帳にない、または前回確認の後に相手の新着があるスレッド（最終2通の要約つき）
  ■止まり案件  自分が送信済みで、最後が社外の相手のまま7日以上動いていないスレッド（台帳NEWのみ）
  ■下書き消失  台帳は draft なのに下書きが無く、送信もされていないスレッド（1行だけ）
  ■下書き済み  相手の最新の連絡に対する下書きが既にあるスレッド（一覧に出さない）
  ■要確認の通知 自動送信のうち件名に「重要・期限・失敗・承認依頼」等があるもの
  ■通知        それ以外の定型通知の件名（読むだけ）
  ■除外件数    台帳で確認済みとして除いた件数

台帳へは書かない。判定後に ledger.py add で記録する。
"""
import argparse
import base64
import html
import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

CONF = Path(os.path.expanduser(os.environ.get("INBOX_GO_CONFIG", "~/.claude/inbox-go/config.json")))
if not CONF.exists():
    CONF = Path(__file__).resolve().parent.parent / "config.example.json"
C = json.loads(CONF.read_text())
ACCOUNTS = C["gmail_accounts"]
LEDGER = Path(os.path.expanduser(os.environ.get("INBOX_GO_LEDGER") or C.get("ledger_path") or "~/.claude/inbox-go/checked.jsonl"))
SKIP_LABEL = C.get("no_reply_label", "返信不要")
FORM_FROM = C.get("form_from") or ""
STALLED_DAYS = int(C.get("stalled_days", 7))
QUERIES = {
    "inbox": f"in:inbox newer_than:7d -label:{SKIP_LABEL} -category:promotions -category:social",
    "star": f"is:starred newer_than:60d -label:{SKIP_LABEL}",
    "stalled": f'newer_than:60d older_than:{max(STALLED_DAYS - 1, 0)}d -label:{SKIP_LABEL} -in:sent ("社内で検討" OR "社内にて検討" OR "社内で確認" OR "社内にて確認" OR "改めてご連絡" OR "追ってご連絡" OR "検討させていただきます")',
}
if FORM_FROM:
    QUERIES["form"] = f"from:{FORM_FROM} newer_than:60d -label:{SKIP_LABEL}"
ME = re.compile(C["me_regex"], re.I)
STAFF = re.compile(C["staff_regex"], re.I) if C.get("staff_regex") else None
STAFF_ACCOUNT = C.get("staff_account_suffix") or ""
# 定型通知。新着でも「■通知」に件名だけ出す。迷うものはここに足さない
NOISE = re.compile(
    "|".join([r"amazon|google alerts|alerts-noreply|search console|paypal|zoom|linkedin|medium|eventbrite|hubspot"]
             + [re.escape(s) for s in C.get("noise_senders", []) if s]),
    re.I,
)


# 自動送信の差出人。件名に ACTION の語があるものだけ「要確認の通知」に出す
# 必ず自動送信と言える差出人
AUTO = re.compile(r"no-?reply|do-?not-?reply|notifications?@|notify@|alerts?@|receipts?@|newsletter|mailer-daemon|bounces?@", re.I)
# 窓口のアドレス。メルマガにも人の返信にも使われるので、こちらから送ったことのないスレッドだけ通知扱いにする
DESK = re.compile(r"info@|support@|news@|mail@|hello@|team@|press@|service|account|magazine|marketing|campaign|offers?@|promo", re.I)


def is_bulk(msg):
    """配信停止ヘッダーなど、一斉配信・自動送信の印が付いているか（人の返信には付かない）"""
    auto = header(msg, "auto-submitted").lower()
    return bool(header(msg, "list-unsubscribe") or header(msg, "precedence").lower() in ("bulk", "list", "junk")
                or (auto and auto != "no"))
ACTION = re.compile(r"重要|至急|期限|要確認|要対応|ご確認ください|お手続き|未払|支払.*(失敗|期日|超過)|失敗|停止|凍結|ロック|不正|漏[洩えい]|セキュリティ|ログイン|サインイン|新しい端末|見慣れない|パスワード|承認依頼|確認依頼|"
                    r"action required|overdue|failed|suspend|verify|expire|sign-?in|log-?in|security alert|new device|password", re.I)
# 本文に出てきた秘密値らしきものは、スキャン結果に出す前に伏せる
SECRET = re.compile(
    r"((?:password|passcode|pwd|otp|token|api[ _-]?key|secret|パスワード|暗証番号|認証コード|確認コード|ワンタイム\S*)"
    r"(?:\s*[:：=]\s*|\s*(?:は|is)?\s*(?=[!-~]*[0-9])))[!-~]{4,}"
    r"|\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abposr]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,})\b",
    re.I,
)


def redact(text):
    return SECRET.sub(lambda m: (m.group(1) or "") + "［伏せ字］", text)


def notice(acct, tid, frm, subject):
    kind = "action" if ACTION.search(subject) else "noise"
    return dict(kind=kind, line=f"{acct.split('@')[0]} {tid} | {re.sub(r'<.*?>', '', frm)[:20]} | {subject[:60]}")


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=120).stdout


def load_ledger():
    rows = {}
    if LEDGER.exists():
        for line in LEDGER.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                rows[r["key"]] = r
    return rows


def search(acct, q):
    out, token = [], None
    for _ in range(4):
        cmd = ["gog", "gmail", "-a", acct, "search", q, "--max", "100", "--json"]
        if token:
            cmd += ["--page", token]
        try:
            d = json.loads(run(*cmd))
        except ValueError:
            print(f"!! 検索に失敗: {acct} {q[:30]}（gog のトークン切れの可能性）")
            return out
        out += d.get("threads") or []
        token = d.get("nextPageToken")
        if not token:
            break
    else:
        if token:
            print(f"!! 件数が多く途中で打ち切り: {acct} {q[:30]}（400件より先は未確認）")
    return out


def header(msg, name):
    for h in msg.get("payload", {}).get("headers") or []:
        if h.get("name", "").lower() == name:
            return h.get("value", "")
    return ""


def text_of(payload):
    found = {}

    def walk(p):
        data = (p.get("body") or {}).get("data")
        if data:
            found.setdefault(p.get("mimeType"), base64.urlsafe_b64decode(data + "===").decode("utf-8", "ignore"))
        for c in p.get("parts") or []:
            walk(c)

    walk(payload)
    t = found.get("text/plain") or html.unescape(re.sub(r"<(style|script).*?</\1>|<[^>]+>", " ", found.get("text/html", ""), flags=re.S))
    lines = []
    for raw in t.splitlines():
        s = raw.strip()
        if s.startswith(">") or re.match(r"^(On .*wrote:|\d{4}年\d+月\d+日.*(:|：)$|差出人:|送信元:|From: |-+ ?Original Message)", s):
            break
        if s:
            lines.append(s)
    return redact(re.sub(r"<?https?://\S+", "[URL]", " ".join(lines)))


def inspect(item, ledger, chars):
    (acct, tid), t = item
    try:
        d = json.loads(run("gog", "gmail", "-a", acct, "thread", "get", tid, "--json"))
    except ValueError:
        return dict(kind="error", line=f"!! 読めず {acct} {tid}")
    msgs = d.get("thread", d).get("messages") or []
    real = [m for m in msgs if "DRAFT" not in (m.get("labelIds") or [])]
    if not real:
        return None
    drafts = [int(m.get("internalDate") or 0) // 1000 for m in msgs if "DRAFT" in (m.get("labelIds") or [])]
    has_draft = bool(drafts)
    froms = [header(m, "from") for m in real]
    others = [int(m["internalDate"]) // 1000 for m, f in zip(real, froms) if not ME.search(f)]
    last_other = max(others) if others else 0
    key = f"gmail:{acct}:{tid}"
    rec = ledger.get(key)
    seen = bool(rec and last_other <= rec["last_ts"] + 1)
    subject = header(real[0], "subject")[:70]
    last, last_from = real[-1], froms[-1]
    last_ts = int(last["internalDate"]) // 1000
    age = (time.time() - last_ts) / 86400
    unread = "UNREAD" in (last.get("labelIds") or [])
    head = f"{acct.split('@')[0]} {tid} {time.strftime('%m-%d %H:%M', time.localtime(last_ts))} {'未読' if unread else '既読'} {'下書きあり' if has_draft else ''}".strip()
    src = ",".join(t.get("src", []))

    if seen:
        # 問い合わせフォームの返信は別スレッド（相手のアドレス宛て）になるので対象外
        if rec["decision"] == "draft" and not has_draft and not ME.search(last_from) and "form" not in src:
            return dict(kind="lost", line=f"{head} | {subject} | {rec.get('note', '')[:40]}")
        return dict(kind="skip")
    if ME.search(last_from):  # 最後が自分なら新着ではない
        return dict(kind="skip")
    if has_draft and max(drafts) >= last_other:  # 相手の最新に対する下書きが既にある
        return dict(kind="drafted", line=f"{head} | {subject}")
    if STAFF and STAFF.search(last_from) and (not STAFF_ACCOUNT or acct.endswith(STAFF_ACCOUNT)) and "star" not in src:
        return dict(kind="staff", line=f"{re.sub(r'<.*?>', '', last_from)[:14]} | {subject}")
    talked = any(ME.search(f) for f in froms)
    automated = NOISE.search(last_from) or AUTO.search(last_from) or is_bulk(last) or (DESK.search(last_from) and not talked)
    if automated and "star" not in src and "form" not in src:
        return notice(acct, tid, last_from, subject)
    if "stalled" in src and "inbox" not in src and "star" not in src and "form" not in src:
        if age < STALLED_DAYS or not any(ME.search(f) for f in froms):
            return dict(kind="skip")
        kind = "stalled"
    else:
        kind = "new"
    parts = [f"{head} [{src}] last_other_ts={last_other} last_mid={last.get('id')}", f"  件名: {subject}"]
    if rec:
        parts.append(f"  前回: {rec['decision']} {rec.get('note', '')[:50]}")
    for m, f in list(zip(real, froms))[-2:]:
        reply_to = header(m, "reply-to")
        parts.append(f"  [{header(m, 'date')[:25]}] {f[:40]} → {header(m, 'to')[:40]}{' reply-to=' + reply_to if reply_to else ''}")
        parts.append("    " + text_of(m.get("payload", {}))[:chars])
    return dict(kind=kind, line="\n".join(parts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chars", type=int, default=400)
    args = ap.parse_args()
    ledger = load_ledger()
    threads = {}
    for acct in ACCOUNTS:
        for name, q in QUERIES.items():
            for t in search(acct, q):
                threads.setdefault((acct, t["id"]), dict(t, src=[]))["src"].append(name)
    # 検索結果だけで判定できるものはスレッドを読みに行かない（全件読むと数分かかる）
    results, todo = [], {}
    for (acct, tid), t in threads.items():
        rec = ledger.get(f"gmail:{acct}:{tid}")
        iso = t.get("internalDateIso")
        latest = datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() if iso else None
        star = "star" in t["src"]
        if rec and latest and latest <= rec["last_ts"] + 1 and rec["decision"] != "draft":
            results.append(dict(kind="skip"))
        elif (NOISE.search(t.get("from", "")) or AUTO.search(t.get("from", ""))) and not star and "form" not in t["src"]:
            results.append(notice(acct, tid, t.get("from", ""), t.get("subject", "")))
        else:
            todo[(acct, tid)] = t
    with ThreadPoolExecutor(8) as ex:
        results += [r for r in ex.map(lambda i: inspect(i, ledger, args.chars), todo.items()) if r]
    by = {}
    for r in results:
        by.setdefault(r["kind"], []).append(r.get("line"))
    titles = [("error", "読めなかった"), ("new", "新着"), ("stalled", "止まり案件"), ("action", "要確認の通知"), ("lost", "下書き消失"), ("drafted", "下書き済み（一覧に出さない）"), ("staff", "同僚が最後（対応中）"), ("noise", "通知")]
    for kind, title in titles:
        if by.get(kind):
            print(f"\n■{title} {len(by[kind])}件")
            print("\n".join(by[kind]))
    print(f"\n■除外件数 {len(by.get('skip', []))}件（確認済み・最後が自分） / 対象 {len(threads)}件")


if __name__ == "__main__":
    main()
