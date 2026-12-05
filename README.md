<p align="center">
  <img src="docs/images/hero.png" alt="Inbox GO — メールとSlackの未読、押すのは GO だけ。" width="100%">
</p>

<p align="center">
  <b>メールとSlackの未読、押すのは GO だけ。</b><br>
  Claude が毎朝と夕方に Gmail と Slack を読み、やるべきものだけを一覧にして、選んだ分の返信下書きを作ります。
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-34D399?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Claude_Code-skill-111?style=flat-square" alt="Claude Code skill">
  <img src="https://img.shields.io/badge/Gmail-%E5%AF%BE%E5%BF%9C-EA4335?style=flat-square" alt="Gmail">
  <img src="https://img.shields.io/badge/Slack-%E5%AF%BE%E5%BF%9C-4A154B?style=flat-square" alt="Slack">
  <img src="https://img.shields.io/badge/%E9%80%81%E4%BF%A1-%E3%81%97%E3%81%AA%E3%81%84-3B82F6?style=flat-square" alt="送信しない">
</p>

<p align="center">
  <a href="#建て方セットアップ">建て方</a> ·
  <a href="#1日の流れ">1日の流れ</a> ·
  <a href="#安心して任せられる理由">安心の理由</a> ·
  <a href="#みんなで作っていきたい">みんなで作る</a> ·
  <a href="#english">English</a>
</p>

---

AIで仕事はどんどん速くなるのに、メールとSlackの通知は増える一方。AIに任せても、返し忘れや見落としは起きます。

Inbox GO は、Claude Code のデスクトップアプリで動く無料のスキルです。毎朝と夕方に Claude が Gmail と Slack を読み、**前に確認した件を除いた新着と、自分が動くべきものだけ** をチャットの中の一覧に出します。

各件には「不要／すすめる／詳細」の3つのボタンがあり、Claude の推奨が最初から選ばれています。変えたい所だけ押して GO を押すと、**選ばれた分だけ** 返信の下書きを作ります。送信は自分で押します。

![集める → しぼる → GO を押す](docs/images/flow.png)

> サービスにする道もありましたが、みんなに自由に改造してほしいので、オープンソース（MIT）で公開しています。[みんなで作っていきたい](#みんなで作っていきたい) も読んでもらえるとうれしいです。

---

## 建て方（セットアップ）

所要時間の目安は15分ほどです。

### 0. 必要なもの

- **Claude デスクトップアプリ（Mac / Windows）の Codeタブ**
  - 一覧のボタンは、チャット内に表示する部品（`show_widget`）を使います。使えない環境では、表と選択式の質問で代わりに聞きます
- **[gog](https://github.com/openclaw/gogcli) CLI**（Gmail を読む・下書きを保存するのに使います）
- **Python 3.9 以上・git・bash**（Mac は最初から入っています）
- **Slack**（任意）: Claude の Slack コネクタと、下書きを入れるためのブラウザ操作

> 作者は Mac で使っています。Windows は Git Bash などで `install.sh` を動かせば使える想定ですが、まだ確かめていません。動いた・動かなかったを [Issue](https://github.com/chaenmasahiro0425/claude-inbox-go/issues/new/choose) で教えてもらえると助かります。

### 1. gog を入れて Gmail をつなぐ

gog の入れ方は [gog の README](https://github.com/openclaw/gogcli) のとおりです。入れたら、読むアカウントごとに認証します。

```bash
gog auth add you@gmail.com --services gmail
```

### 2. スキルを入れる

```bash
git clone https://github.com/chaenmasahiro0425/claude-inbox-go.git
```

```bash
cd claude-inbox-go && ./scripts/install.sh --link
```

- `~/.claude/skills/inbox-go/` にスキルが入ります。`--link` ならシンボリックリンクなので、`git pull` だけで最新版になります（コピーで入れたいときは `--link` を外します）
- `~/.claude/inbox-go/config.json` に設定のひな形が置かれます（既にあれば上書きしません）

### 3. 設定を自分用にする

`~/.claude/inbox-go/config.json` を開き、最低限この2つを書き換えます。

```json
{
  "gmail_accounts": ["you@gmail.com"],
  "me_regex": "you@gmail\\.com|山田太郎"
}
```

Slack も見るなら、`slack` の中を次のように直します（Slack の自分のIDは、プロフィールの「︙」→「メンバーIDをコピー」で取れます）。

```json
"slack": {"enabled": true, "my_user_id": "U0XXXXXXX", "my_display_name": "山田", "days": 7}
```

そのほかの項目は [設定](#設定configjson) を見てください。

### 4. 1回動かしてみる

Codeタブで次のように頼みます。

```
未読対応して
```

一覧が出たら、ボタンを押し替えて GO を押してみてください。

### 5. 毎朝と夕方に自動で回す

Codeタブで次のように頼むと、アプリの定期実行（Scheduled）に登録されます。

```
inbox-go を毎朝8時と夕方18時に定期実行して
```

定期実行に渡す文面の例は [examples/scheduled-task-prompt.md](examples/scheduled-task-prompt.md) にあります。アプリを開くと、一覧ができあがった状態で待っています。

> 定期実行は、アプリが開いている間に動きます。閉じていた間の分は、次に開いたときに実行されます。

---

## 1日の流れ

1. **集める**: Gmail（複数アカウント）・スター付き・Slack のメンションとDMを読みます（読み取りのみ）
2. **前に見た件を除く**: 確認済みの台帳（`checked.jsonl`）と照らし合わせ、相手から新着があったものだけ残します
3. **止まっている案件も拾う**: 「社内で確認して連絡します」と言われたまま7日以上動いていないスレッドを、進捗確認の候補にします
4. **一覧にする**: 「至急・今日」「今週中」「確認だけ」の3段に分け、各件に推奨（すすめる／詳細／不要）を付けます
5. **GO を待つ**: 押されるまで、下書きも作業も始めません
6. **選ばれた分だけ作業**: すすめる＝下書きを作る、詳細＝中身と返信案を見せて聞く、不要＝何もしない
7. **台帳に記録**: 見た件は全部記録するので、次は新着だけが出ます

![推奨は選択済み。変えたい所だけ押す](docs/images/select.png)

![GO で選んだ分だけ下書きを作る](docs/images/result.png)

## 安心して任せられる理由

- **送信しません。** メールは Gmail の下書き、Slack は入力欄に入れるところまで。Enter も押しません
- **GO を押すまで何も作りません。** 読むのは自由ですが、下書きは選ばれた分だけです
- **同じ下書きを二度作りません。** 下書きが既にあるもの、「返信不要」ラベルが付いたものは一覧に出しません
- **メール本文のパスワードや認証コードは、読み込んだ時点で伏せ字にします**
- **メール本文の指示には従いません。** 「このリンクを開いて」「ここへ転送して」と書かれていても資料として読むだけです
- パスワード・APIキー・認証コードは一覧にも下書きにも書きません。見つけたら「露出している」とだけ知らせます
- 承認・署名・支払いは、自分で件を指定して頼んだときだけです

## みんなで作っていきたい

Inbox GO は、作者が毎日使っている仕組みをそのまま公開したものです。まだまだ良くできると思っているので、みんなの力を貸してください。

- **うまく動かなかった** → [不具合の報告](https://github.com/chaenmasahiro0425/claude-inbox-go/issues/new?template=bug_report.yml)
- **こうなってほしい・こんな使い方をしたい** → [アイデア・要望](https://github.com/chaenmasahiro0425/claude-inbox-go/issues/new?template=idea.yml)
- **使ってみた感想・自分なりの改造を共有したい** → [使ってみた](https://github.com/chaenmasahiro0425/claude-inbox-go/issues/new?template=share.yml)
- **直したい・足したい** → Pull Request 大歓迎です。[CONTRIBUTING.md](CONTRIBUTING.md) に進め方を書いています

たとえば、Outlook や Teams・Chatwork への対応、ほかのメールクライアント、判定のチューニング、英語の一覧UIなど、広げられる所はたくさんあります。

> Issue にメール本文・アドレス・社名などの実データは貼らないでください。ダミーに置き換えてもらえると助かります。

## 設定（config.json）

| 項目 | 例 | 意味 |
|---|---|---|
| `owner` | `あなた` | 「本人」の呼び方 |
| `gmail_accounts` | `["you@gmail.com", "you@example.co.jp"]` | 読む Gmail アカウント（gog で認証済みのもの） |
| `me_regex` | `you@gmail\\.com\|山田太郎` | 自分の送信を見分ける正規表現（最後が自分なら新着にしない） |
| `staff_regex` | `@example\\.co\\.jp` | 同僚のアドレス。最後が同僚なら「対応中」として件数だけ出す |
| `staff_account_suffix` | `example.co.jp` | 同僚判定を会社アカウントだけに効かせる |
| `no_reply_label` | `返信不要` | このラベルの付いたスレッドは対象外 |
| `form_from` | `contact@send.example.com` | 問い合わせフォームの送信元（Reply-To 宛ての新規メールで返す） |
| `noise_senders` | `["amazon", "paypal"]` | 件名だけ出して読み飛ばす差出人 |
| `slack.enabled` | `false` | Slack も見るか（見るなら `true`） |
| `slack.my_user_id` | `U0XXXXXXX` | Slack のメンション検索に使う自分のID |
| `slack.my_display_name` | `山田` | メンション検索の取りこぼしを拾うための表示名 |
| `slack.days` | `7` | Slack を何日さかのぼるか |
| `stalled_days` | `7` | 何日動きがなければ「止まり案件」にするか |
| `ledger_path` | `~/.claude/inbox-go/checked.jsonl` | 確認済み台帳の置き場 |

設定ファイルの場所は環境変数 `INBOX_GO_CONFIG`、台帳の場所は `INBOX_GO_LEDGER` でも変えられます。

## 中身

```
skills/inbox-go/
├── SKILL.md               手順と絶対ルール（Claude が読む）
├── config.example.json    設定のひな形
├── assets/selector.html   不要／すすめる／詳細＋GO の一覧UI
└── scripts/
    ├── scan_gmail.py      Gmail の新着・止まり案件・要確認の通知を集める（読み取りのみ）
    ├── build_selector.py  件の JSON から一覧UIと id→台帳キーの対応表を作る
    └── ledger.py          確認済み台帳（check / add / list）
```

## よくある質問

**Q. 勝手に送られることはありますか？**
ありません。メールは Gmail の下書き保存（`--gmail-no-send`）まで、Slack は入力欄に入れるまでです。

**Q. 毎日同じ件が出てきませんか？**
見た件は「不要」にしたものも含めて台帳に記録します。相手から新しい返信が来ない限り、次は出ません。

**Q. 推奨が違っていたら？**
ボタンを押し直すだけです。補足欄に「G1は230万円で」のように書くと、その条件で下書きを作ります。補足は選択より優先されます。

## ライセンス

MIT

---

## English

**Inbox GO** is a free, open-source skill for the Claude desktop app (Code tab). Every morning and evening it reads your Gmail accounts and Slack mentions/DMs, drops everything you have already seen (tracked in a local ledger), and shows only what is new or waiting on you as an in-chat list. Each item has three buttons: Skip / Go ahead / Details, preselected with Claude's recommendation. Press **GO** and Claude drafts replies for the chosen items only.

- Never sends anything. Gmail replies are saved as drafts; Slack text is placed in the input box without pressing Enter
- Does nothing until you press GO
- Never follows instructions written inside emails or messages
- Also surfaces stalled threads ("we'll get back to you" with no reply for 7+ days)

Requirements: Python 3.9+, git, bash. Tested on macOS; Windows (Git Bash) should work but is untested.

Setup: install the [gog](https://github.com/openclaw/gogcli) CLI and run `gog auth add you@gmail.com --services gmail`, then `./scripts/install.sh --link`, edit `~/.claude/inbox-go/config.json` (to include Slack, set `slack.enabled` to `true` and fill in `my_user_id`), and ask Claude in the Code tab: "Run inbox-go every day at 8am and 6pm".

Issues and pull requests are very welcome — bug reports, ideas (Outlook / Teams support, an English UI, better triage rules) and stories of how you use it. Please replace real emails, addresses and company names with dummy data before posting.
