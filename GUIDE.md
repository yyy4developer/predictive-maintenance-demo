# Predictive Maintenance Demo - ツール・機能ガイド

## 概要

製造業向け「Maintenance Control Tower」デモ。工場の機器センサーデータをリアルタイム収集・分析し、AIが故障予測・修理プラン生成を行うシステム。

**Workspace**: https://fe-sandbox-serverless-sandbox-tjmjb6-yao.cloud.databricks.com
**App URL**: https://maintenance-control-tower-7474651662447546.aws.databricksapps.com

---

## アーキテクチャ

```
[モックデータ生成] → [Unity Catalog Volume] → [Lakeflow SDP Pipeline]
                                                    ↓
                                          Bronze → Silver → Gold
                                                    ↓
                              ┌──────────────────────┼──────────────────────┐
                              ↓                      ↓                      ↓
                        [Genie Space]          [Lakebase]            [Risk Agent]
                       Conversational BI    ヘルススコア格納       異常検知+LLM評価
                              ↓                      ↓                      ↓
                              └──────────────────────┼──────────────────────┘
                                                     ↓
                                          [Databricks App]
                                       Maintenance Control Tower
                                    ダッシュボード / AIチャット
```

---

## 1. Simulate（モックデータ生成）

### 説明
14台の工場機器（Motor, Pump, Compressor）の30日分センサーデータと保全ログを生成し、Unity Catalog Volumeにアップロードする。

### ファイル
| ファイル | 役割 |
|---------|------|
| `src/predictive_maintenance/simulate/generate_sensor_data.py` | センサーデータ生成（振動、温度、圧力、電流）。Motor-4は劣化パターンを含む |
| `src/predictive_maintenance/simulate/generate_maintenance_logs.py` | 保全ログ生成（定期点検、緊急修理、故障イベント） |
| `src/predictive_maintenance/simulate/upload_to_volume.py` | 生成したCSV/JSONをUnity Catalog Volumeにアップロード |

### データ仕様
- **sensor_readings**: ~120,000行（14台 x 30日 x 5分間隔）
- **maintenance_logs**: ~350行（作業オーダー、故障イベント）
- **格納先**: `/Volumes/serverless_sandbox_tjmjb6_yao_catalog/predictive_maintenance/raw_data/`

### 利用方法
```bash
# DABsジョブとして実行（data-refreshジョブの最初のタスク）
databricks bundle run maintenance_data_job --profile fe-vm-serverless-sandbox-tjmjb6

# または個別にDatabricks上で実行
databricks jobs run-now <job_id> --profile fe-vm-serverless-sandbox-tjmjb6
```

---

## 2. Lakeflow SDP Pipeline（Bronze → Silver → Gold）

### 説明
Spark Declarative Pipeline（SDP）でメダリオンアーキテクチャを実装。Volumeの生データからDeltaテーブルを段階的に精製する。

### パイプライン構成
| レイヤー | テーブル | 処理内容 |
|---------|---------|---------|
| **Bronze** | `bronze_sensor_readings` | Volumeからストリーミング取込。タイムスタンプ付与 |
| **Bronze** | `bronze_maintenance_logs` | 保全ログをストリーミング取込 |
| **Silver** | `silver_sensor_readings` | Z-score計算（24hローリング統計）、異常フラグ付与 |
| **Silver** | `silver_maintenance_logs` | クリーニング、型変換 |
| **Gold** | `gold_asset_health` | センサー集計 + 保全履歴JOIN → 資産ヘルスサマリ（14行） |

### ファイル
| ファイル | 役割 |
|---------|------|
| `src/predictive_maintenance/pipeline/ingest_sensor_readings.py` | Bronze: センサーデータ取込 |
| `src/predictive_maintenance/pipeline/ingest_maintenance_logs.py` | Bronze: 保全ログ取込 |
| `src/predictive_maintenance/pipeline/silver_sensor_readings.py` | Silver: Z-score計算、異常検知 |
| `src/predictive_maintenance/pipeline/silver_maintenance_logs.py` | Silver: ログクリーニング |
| `src/predictive_maintenance/pipeline/gold_asset_health.py` | Gold: 資産ヘルスサマリ |

### リソース定義
- `resources/telemetry_pipeline.yml` — サーバーレスパイプライン定義

### 利用方法
```bash
# パイプライン実行
databricks bundle run telemetry_pipeline --profile fe-vm-serverless-sandbox-tjmjb6

# テーブル確認
databricks api post /api/2.0/sql/statements --profile fe-vm-serverless-sandbox-tjmjb6 \
  --json '{"warehouse_id":"fbf839b7f79a5d11","statement":"SELECT * FROM serverless_sandbox_tjmjb6_yao_catalog.predictive_maintenance.gold_asset_health","wait_timeout":"30s"}'
```

### Goldテーブルのカラム
| カラム | 説明 |
|--------|------|
| `asset_id` | 機器ID（Motor-1〜8, Pump-1〜4, Compressor-1〜2） |
| `asset_type` | 機器種別（Motor, Pump, Compressor） |
| `production_line` | 生産ライン（Line-A, Line-B, Line-C） |
| `health_score` | ヘルススコア（0-100、低いほど危険） |
| `risk_level` | リスクレベル（critical/high/medium/low） |
| `vibration_anomaly_count` | 振動異常検知回数 |
| `temperature_anomaly_count` | 温度異常検知回数 |
| `emergency_count` | 緊急保全回数 |
| `total_maintenance_cost` | 累計保全コスト |

---

## 3. Genie Space（Conversational BI）

### 説明
プラントマネージャーがSQLを書かずに自然言語で資産データを分析できるインターフェース。Silver/Goldテーブルを参照。

### 設定
- **Genie Space ID**: `01f118568f851daca4963d2b5e408a98`
- **参照テーブル**: `silver_sensor_readings`, `silver_maintenance_logs`, `gold_asset_health`

### 利用方法
1. Workspace UIで **Genie** メニューを開く
2. Space ID `01f118568f851daca4963d2b5e408a98` にアクセス
3. 自然言語で質問する

### サンプル質問
- 「Motor-4の振動上昇により、どの生産ラインがリスクにあるか？」
- 「ヘルススコアが80以下の機器を一覧表示」
- 「過去30日でもっとも保全コストが高い機器は？」
- 「Line-Bの緊急保全回数の推移」

---

## 4. Risk Agent（異常検知 + AIリスク評価）

### 説明
Silverテーブルからセンサー異常を検知し、Foundation Model API（Meta Llama 3.3 70B）でリスク評価と修理推奨を生成するエージェント。

### 検知ロジック
| 条件 | 閾値 |
|------|------|
| 振動Z-score | \|z\| > 3.0 → `vibration_spike` |
| 温度Z-score | \|z\| > 3.0 → `thermal_spike` |
| 振動絶対値 | > 8.0 mm/s → `vibration_excess` |
| 温度絶対値 | > 95°C → `overheating` |

複数条件合致 → `critical`、単一条件 → `high`

### ファイル
| ファイル | 役割 |
|---------|------|
| `src/predictive_maintenance/evaluate/run_risk_agent.py` | Databricksノートブック：異常検知 + LLMリスク評価（Job実行用） |
| `src/predictive_maintenance/evaluate/risk_agent.py` | リスクエージェントのコアロジック |

### リソース定義
- `resources/risk_agent_job.yml` — Job定義（依存: `openai`パッケージ）

### 利用方法
```bash
# ジョブ実行
databricks jobs run-now 926913016786795 --profile fe-vm-serverless-sandbox-tjmjb6
```

### 出力例（LLM応答）
```json
{
  "risk_summary": "Motor-4 vibration spike indicates bearing degradation...",
  "affected_lines": ["Line-B"],
  "recommendations": [
    {"asset_id": "Motor-4", "action": "Replace bearings", "urgency": 48, "estimated_cost": 2500}
  ]
}
```

---

## 5. Lakebase（ヘルススコア格納）

### 説明
Gold層のヘルススコアをLakebase（Databricks管理PostgreSQL）にupsertし、アプリからのサブ秒クエリを実現する。

### インフラ
| 項目 | 値 |
|------|-----|
| プロジェクト | `predictive-maintenance` |
| エンドポイント | `ep-snowy-darkness-d1ejamyg.database.us-west-2.cloud.databricks.com` |
| データベース | `databricks_postgres` |
| テーブル | `asset_health_scores` |
| PostgreSQLバージョン | 17 |

### テーブルスキーマ
```sql
CREATE TABLE asset_health_scores (
    asset_id TEXT PRIMARY KEY,
    asset_type TEXT,
    production_line TEXT,
    health_score NUMERIC,
    risk_level TEXT,
    vibration_anomaly_count INTEGER,
    temperature_anomaly_count INTEGER,
    emergency_count INTEGER,
    total_maintenance_cost NUMERIC,
    last_updated TIMESTAMP
);
```

### ファイル
| ファイル | 役割 |
|---------|------|
| `src/predictive_maintenance/triage/run_lakebase_upsert.py` | Databricksノートブック：Gold → Lakebase upsert |
| `src/predictive_maintenance/triage/lakebase_upsert.py` | upsertロジック |
| `src/predictive_maintenance/triage/health_score_calculator.py` | ヘルススコア計算ロジック |

### 利用方法
```bash
# data-refreshジョブの一部として自動実行される
databricks bundle run maintenance_data_job --profile fe-vm-serverless-sandbox-tjmjb6

# Lakebaseの直接確認（psycopg経由）
TOKEN=$(databricks auth token --profile fe-vm-serverless-sandbox-tjmjb6 | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
# Python: psycopg.connect(f"postgresql://user:{TOKEN}@ep-snowy-darkness-d1ejamyg...:5432/databricks_postgres?sslmode=require")
```

---

## 6. Databricks App（Maintenance Control Tower）

### 説明
Flask製Webアプリ。3つのタブで資産ヘルスの可視化、保全履歴の閲覧、AIチャットによる修理プラン生成を提供。

### 画面構成
| タブ | 機能 |
|------|------|
| **Dashboard** | 全14台のヘルススコア、リスクレベル、異常回数、保全コストを一覧表示。色分けで視覚的にリスクを把握 |
| **Asset Detail** | 個別機器の保全履歴（直近10件）を表示。作業種別、故障モード、コスト、所要時間 |
| **AI Assistant** | 自然言語で資産データについて質問。修理プラン、コスト見積り、リスク評価を生成 |

### APIエンドポイント
| エンドポイント | メソッド | 説明 |
|--------------|---------|------|
| `/` | GET | メインHTML（SPA） |
| `/api/dashboard` | GET | 全機器のヘルスデータ（JSON） |
| `/api/assets` | GET | 機器ID一覧 |
| `/api/maintenance?asset_id=xxx` | GET | 指定機器の保全履歴 |
| `/api/chat` | POST | AIチャット（`{"message":"...","history":[]}`) |

### 認証
アプリはService Principal（SP）で動作。`DATABRICKS_TOKEN`が空の場合、`DATABRICKS_CLIENT_ID` / `DATABRICKS_CLIENT_SECRET`を使いOAuthトークンを動的取得。

### ファイル
| ファイル | 役割 |
|---------|------|
| `app/app.py` | Flaskアプリ本体（HTML/CSS/JS含む） |
| `app/app.yaml` | アプリ設定（環境変数） |
| `app/requirements.txt` | 依存パッケージ（flask, openai, requests） |

### リソース定義
- `resources/app.yml` — Databricks App定義

### 利用方法
```bash
# デプロイ
databricks bundle deploy --profile fe-vm-serverless-sandbox-tjmjb6

# アプリ再デプロイ（コード変更時）
databricks apps deploy maintenance-control-tower \
  --source-code-path /Workspace/Users/yunyi.yao@databricks.com/.bundle/predictive-maintenance-demo/dev/files/app \
  --profile fe-vm-serverless-sandbox-tjmjb6

# ブラウザでアクセス
open https://maintenance-control-tower-7474651662447546.aws.databricksapps.com
```

### AIチャットのサンプル質問
- 「Motor-4の状態を教えてください」
- 「Compressor-1の修理プランを生成してください。コストと緊急度も含めて」
- 「Line-Bの全機器のリスク評価をしてください」
- 「ヘルススコアが最も低い機器の故障原因と対策は？」

---

## DABs（Databricks Asset Bundles）

### 説明
全リソースをコードとして管理し、`databricks bundle` コマンドでデプロイ。

### 構成
```
databricks.yml                    # ルート設定（変数、ターゲット）
resources/
  telemetry_pipeline.yml          # Lakeflow SDPパイプライン
  maintenance_job.yml             # データ更新ジョブ（3タスク）
  risk_agent_job.yml              # リスクエージェントジョブ
  app.yml                         # Databricks App
```

### 変数
| 変数 | デフォルト値 |
|------|------------|
| `catalog` | `serverless_sandbox_tjmjb6_yao_catalog` |
| `schema` | `predictive_maintenance` |

### コマンド
```bash
# バンドル検証
databricks bundle validate

# デプロイ（dev環境）
databricks bundle deploy --profile fe-vm-serverless-sandbox-tjmjb6

# 個別リソース実行
databricks bundle run telemetry_pipeline      # パイプライン
databricks bundle run maintenance_data_job    # データ更新ジョブ
databricks bundle run risk_agent_job          # リスクエージェント
```

### データ更新ジョブのタスクフロー
```
[generate_and_upload_data] → [run_pipeline] → [upsert_to_lakebase]
     モックデータ生成          Bronze→Silver→Gold      Gold→Lakebase
```

---

## Unity Catalog 構成

```
serverless_sandbox_tjmjb6_yao_catalog
  └── predictive_maintenance
        ├── Tables
        │   ├── bronze_sensor_readings      (STREAMING_TABLE)
        │   ├── bronze_maintenance_logs     (STREAMING_TABLE)
        │   ├── silver_sensor_readings      (MATERIALIZED_VIEW)
        │   ├── silver_maintenance_logs     (MATERIALIZED_VIEW)
        │   └── gold_asset_health           (MATERIALIZED_VIEW)
        └── Volumes
            └── raw_data/
                  ├── sensor_readings/      (CSV)
                  └── maintenance_logs/     (JSON)
```

---

## テスト

### ファイル
| ファイル | テスト対象 |
|---------|-----------|
| `tests/test_simulate.py` | データ生成のスキーマ、値範囲 |
| `tests/test_health_score.py` | ヘルススコア計算ロジック |
| `tests/test_risk_agent.py` | 異常検知のプロンプト構築、閾値判定 |

### 実行方法
```bash
uv run pytest tests/ -v
```

---

## クイックスタート（全体の再実行手順）

```bash
# 1. 認証確認
databricks auth profiles | grep fe-vm-serverless-sandbox-tjmjb6

# 2. バンドル検証 & デプロイ
databricks bundle validate
databricks bundle deploy --profile fe-vm-serverless-sandbox-tjmjb6

# 3. データ更新ジョブ実行（生成 → パイプライン → Lakebase）
databricks bundle run maintenance_data_job --profile fe-vm-serverless-sandbox-tjmjb6

# 4. リスクエージェント実行
databricks bundle run risk_agent_job --profile fe-vm-serverless-sandbox-tjmjb6

# 5. アプリにアクセス
open https://maintenance-control-tower-7474651662447546.aws.databricksapps.com
```
