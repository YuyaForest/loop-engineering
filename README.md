# loop-engineering (`requirements-writer-and-harness`)

[`managed-deepagents`](https://github.com/langchain-ai/managed-deepagents-sdk) 上で動作する、`openai:gpt-6-luna` ベースの **要件定義書作成・審査ループ（Verification Loop）エージェント** です。

ビジネス課題を受け取ると、**通常の Tavily Web Search**（Pro / Deep Research ではない `search_depth="basic"`）で調査を行い、**`RubricMiddleware` のハーネス** で審査・校正（最大5回）を繰り返して要件定義書を作成・提示します。

## ワークフロー

```text
request
  └─▶ agent loop (model: openai:gpt-6-luna <-> tools)
        ├─ 1. tavily_prompt(challenge_example) で初回 Web Search（basic）
        ├─ 2. 指定様式で requirement_v0.md を UTF-8 保存
        ├─ 3. write_todos で「要件定義の完了とレビュー」を登録（利用可能な場合）
        └─ 4. 未確定事項を tavily_web_search(query) で追跡調査 → requirement_r1〜r5.md
  └─▶ grader (RubricMiddleware / max_iterations=5)
        ├─ pass ──▶ done
        └─ fail ──▶ retry with feedback（model へ差し戻し）
  └─▶ 最終版の要件定義書全文をチャット上に表示（合格・上限到達に関わらず）
```

## スクリーンショット

### LangGraph グラフ構成（ハーネス・ミドルウェア）

`DefaultRubricMiddleware`・`RubricMiddleware`・`SkillsMiddleware`・`model`・`tools` が組み込まれた実行グラフです。

![LangGraph graph with harness middleware](./ss1_graph_harness.png)

### 動作例（1回の校正 / 未確定の MVP 要件 `0 / 20 = 0.0%`）

FastAPI + SQLite を使った学内スタディルーム予約 Web アプリの要件定義を実行し、確認事項・校正履歴・参照リンクと全文を出力した例です。

![Testing harness output (1 calibration round)](./ss2_testing_harness.png)

### 動作例（校正5回上限到達 / 未確定率 `4 / 20 = 20.0%`・出典 URL 付き）

「未確定要件および修正事項なし」または「校正5回」を上限として厳格に審査し、Tavily 検索クエリ・出典名・実 URL と未確定項目数の比率を明示した例です。

![Requirements harness output (5 calibration rounds with Tavily URLs)](./ss3_requirements_harness.png)

## プロジェクト構成

```text
loop-engineering/
  agent.py                                   # define_deep_agent(...) — name="loop-engineering", model="openai:gpt-6-luna"
  instructions.md                            # 常時ロードされるシステムプロンプト
  tools/
    __init__.py
    tavily_search.py                         # 通常の Tavily Search API ツール (tavily_prompt / tavily_web_search)
  middleware/
    __init__.py
    requirements_harness.py                  # RubricMiddleware と DefaultRubricMiddleware の定義
  skills/
    requirements-writer-and-harness/
      SKILL.md                               # 要件定義手順・Rubric・校正上限・特記仕様・テンプレート
  identity.py                                # マネージド認証 (langsmith_api_key)
  sandbox/__init__.py                        # マネージド LangSmith サンドボックス定義
  pyproject.toml                             # 依存パッケージ定義 (managed-deepagents==0.11.1)
  .env.example                               # 環境変数テンプレート
  .gitignore                                 # .env / .venv / .mda / samples / images などを除外
```

> `samples/`、`images/`、`.env`、`.venv/`、`.mda/` は GitHub へアップロードしないよう `.gitignore` で除外しています。

## セットアップ

### 1. 依存パッケージのインストール

```powershell
uv sync
```

### 2. 環境変数（`.env`）

`.env.example` を `.env` にコピーし、以下を設定してください（`.env` は Git 管理外）。

```dotenv
LANGSMITH_API_KEY=<your-langsmith-api-key>
OPENAI_API_KEY=<your-openai-api-key>
MDA_DEV_ORGANIZATION_TAVILY=<your-tavily-api-key>
# または TAVILY_API_KEY=<your-tavily-api-key>
```

- `tools/tavily_search.py` は Tavily Search REST API（`POST https://api.tavily.com/search`）に `Authorization: Bearer <api_key>` ヘッダーで認証します。
- Windows の古いユーザー環境変数 `TAVILY_API_KEY` との競合を防ぐため、プロジェクト直下の `.env`（`MDA_DEV_ORGANIZATION_TAVILY` → `TAVILY_API_KEY`）を OS 環境変数より優先して読み込みます（`.env` がない実行環境では `os.environ` にフォールバックします）。

## ローカル実行（`mda dev`）

Windows 環境（既定文字コード `cp932`）では `langgraph_api` 起動時の `UnicodeDecodeError` を防ぐため、`PYTHONUTF8=1` を付けて起動します。実行中の自動リロードによる中断を避けたい場合は `--no-reload` を推奨します。

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
mda dev --no-reload
```

ターミナルから対話したい場合は `mda chat` も利用できます。

> **毎回の指定を省略したい場合**（一度だけ実行し、ターミナルを再起動）：
>
> ```powershell
> [System.Environment]::SetEnvironmentVariable("PYTHONUTF8", "1", "User")
> ```

## ハーネス（審査基準・校正ルール）

`middleware/requirements_harness.py` の `RubricMiddleware` が応答完了後に自動で起動し、以下の観点で審査します。

- **Completeness**：全要件条項が Confirmed Facts に網羅されているか
- **Clarity**：曖昧・未確定事項が Ambiguities に逐語引用と理由付きで挙げられ、`tavily_web_search` で追跡調査されているか
- **Consistency**：指定 Markdown 様式（見出し階層・`- [ ]` チェックボックス）に一致し、`## 7. 今後の検討事項` が空でないこと
- **Prototype Scope（特記仕様）**：コードエージェントで簡易に可視化・ローカル起動できるシンプルな試作品の範囲に収まっているか

### 校正上限・出力ルール

- 校正バージョンは `requirement_v0.md` → `requirement_r1.md` → `requirement_r2.md` → `requirement_r3.md` → `requirement_r4.md` → `requirement_r5.md`
- レビューの結果未確定要件および修正事項がなく校了となるか、または校正を **5回** 行うまで繰り返す
- 各校正回および最終報告で **`未確定項目数 / 全要件項目数 = XX.X%`** を参考値として数値表示し、外部調査の出典には Tavily から取得した実 URL を併記する
- ルーブリックの通過有無に関わらず、最後に**最終版の要件定義書全文をチャット上に表示**する

## 補足：コード変更後の反映とデプロイ

- `--no-reload` 使用時に `agent.py`・`instructions.md`・`tools/`・`middleware/`・`skills/` を変更した場合は、`Ctrl+C` で停止してから `mda dev --no-reload` を再起動してください。
- ホスティング URL が必要な場合は `mda deploy` で LangSmith 上へデプロイできます（デプロイ後は `agent.py` の `name="loop-engineering"` を変更しないでください）。
- サーバーログの確認は `mda logs`、削除は `mda delete` を使用します。
