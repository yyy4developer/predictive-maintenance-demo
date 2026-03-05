# Agentic Predictive Maintenance & Asset Health Intelligence - 実装プラン

## Context
製造業向けデモ「Maintenance Control Tower」を構築する。工場のセンサーデータからAIが故障予測・修理プラン生成を行うエージェントシステム。DABs（Databricks Asset Bundles）でデプロイし、uv/git/テストを標準ワークフローとする。

- **Workspace**: https://fe-sandbox-serverless-sandbox-tjmjb6-yao.cloud.databricks.com
- **Python管理**: uv
- **デプロイ**: DABs
- **テスト**: deploy前に必ず実行

---

## プロジェクト構成

```
2026_tko_build_with_ai_demo/
├── databricks.yml                    # DABsルート設定
├── resources/
│   ├── unity_catalog.yml             # Schema, Volume定義
│   ├── telemetry_pipeline.yml        # Lakeflow SDPパイプライン
│   ├── maintenance_job.yml           # データ生成・アップロードJob
│   ├── risk_agent_job.yml            # Risk Agent Job
│   ├── lakebase.yml                  # Lakebase (Serverless Postgres)
│   ├── serving_endpoint.yml          # Model Serving
│   └── app.yml                       # Databricks App
├── src/predictive_maintenance/
│   ├── simulate/                     # モックデータ生成
│   │   ├── generate_sensor_data.py
│   │   ├── generate_maintenance_logs.py
│   │   └── upload_to_volume.py
│   ├── pipeline/                     # Lakeflow SDP (Bronze→Silver→Gold)
│   │   ├── ingest_sensor_readings.py
│   │   ├── ingest_maintenance_logs.py
│   │   ├── silver_sensor_readings.py
│   │   ├── silver_maintenance_logs.py
│   │   └── gold_asset_health.py
│   ├── evaluate/
│   │   └── risk_agent.py             # サーマルスパイク検知→機械マッピング
│   ├── triage/
│   │   ├── health_score_calculator.py
│   │   └── lakebase_upsert.py        # Lakebase upsert (psycopg)
│   └── genie/
│       └── setup_genie_space.py      # Genie Space設定
├── app/
│   ├── app.py                        # Databricks App (Gradio)
│   └── requirements.txt
├── tests/
│   ├── test_simulate.py
│   ├── test_health_score.py
│   ├── test_risk_agent.py
│   └── conftest.py
├── fixtures/                         # テスト用サンプルデータ
├── pyproject.toml
├── Makefile
└── .gitignore
```

---

## 実装ステップ（利用スキル付き）

### Phase 0: プロジェクトスキャフォールド
- git init, .gitignore作成
- `pyproject.toml` 作成 → `uv sync`
- `databricks.yml` 作成（variables, targets, include）
- Databricks認証設定 → **skill: `databricks-authentication`**
- `databricks bundle validate` で確認
- **skill: `databricks-asset-bundles`** でDABs構成

### Phase 1: Simulate（モックデータ生成）
- **skill: `databricks-synthetic-data-generation`** でセンサーデータ・保全ログ生成
- sensor_readings: 14台の機械、30日分、5分間隔（~120K行）
- maintenance_logs: 作業オーダー、故障イベント
- Motor-4は48時間で振動が着実に上昇するパターン
- Unity Catalog Volume定義 → **skill: `databricks-unity-catalog`**
- `resources/unity_catalog.yml` にSchema + Volume定義
- テスト: データスキーマ、値範囲、劣化パターンの検証

### Phase 2: Lakeflow SDPパイプライン
- **skill: `databricks-spark-declarative-pipelines`** でパイプライン構築
- Bronze: Auto LoaderでVolume → Streaming Table
- Silver: クリーニング、Z-score計算、ローリング統計
- Gold: センサー集計 + 保全履歴のJOIN → 資産ヘルスサマリ
- `resources/telemetry_pipeline.yml` 定義
- deploy & run で Delta テーブル生成を確認

### Phase 3: Conversational BI（Genie Space）
- **skill: `databricks-genie`** でGenie Space作成
- Silver/Goldテーブルを参照、Certified Calculations設定
- サンプル質問: 「モーター4の振動上昇により、どの生産ラインがリスクにあるか？」
- MTBF（平均故障間隔）等のメトリクス計算指示を設定

### Phase 4: Evaluate（Risk Agent）
- **skill: `databricks-model-serving`** でFoundation Model API利用
- サーマルスパイク検出ロジック（温度閾値超過、Z-score > 3）
- 機械IDと生産ラインへのマッピング → リスク評価JSON出力
- **skill: `databricks-jobs`** でスケジュール実行Job定義
- テスト: プロンプト構築、JSON解析のユニットテスト

### Phase 5: Triage（Lakebase ヘルススコア）
- **skill: `databricks-lakebase-autoscale`** でLakebase設定
- `resources/lakebase.yml`: postgres_project, branch, endpoint定義
- asset_health_scores テーブル（asset_id PK, health_score, time_to_failure_hours, risk_level）
- psycopgで `INSERT ... ON CONFLICT DO UPDATE` upsert
- テスト: スコア計算ロジックのユニットテスト

### Phase 6: Serve（Maintenance Control Tower App）
- **skill: `databricks-app-python`** でGradioアプリ構築
- ダッシュボード: Lakebaseからヘルススコア表示（色分け）
- チャット: Model Servingエンドポイントで対話
- 修理プラン生成: LLMによる構造化出力
- `resources/app.yml` にLakebase + Serving Endpointをリソース指定
- **skill: `databricks-apps`** でデプロイ

---

## テスト戦略

```makefile
test:        uv run pytest tests/ -v --cov=src/predictive_maintenance
lint:        uv run ruff check src/ tests/
validate:    databricks bundle validate
pre-deploy:  lint test validate
deploy-dev:  pre-deploy && databricks bundle deploy --target dev
```

| テスト対象 | 内容 |
|-----------|------|
| データ生成 | CSV/JSONスキーマ、値範囲、劣化パターン |
| ヘルススコア | 既知入力でのスコア計算検証 |
| Risk Agent | プロンプト構築、JSON解析 |
| Lakebase upsert | SQL生成の正確性（DB接続なし） |
| バンドル | `databricks bundle validate` |

---

## 検証方法
1. `uv run pytest` → 全テストパス
2. `databricks bundle validate` → 設定検証パス
3. `databricks bundle deploy --target dev` → リソースデプロイ成功
4. パイプライン実行 → Unity CatalogにBronze/Silver/Goldテーブル生成確認
5. Genie Space → 自然言語クエリで結果返却確認
6. Lakebase → ヘルススコアのupsert確認
7. App → ブラウザでMaintenance Control Towerにアクセス、チャットで修理プラン生成確認
