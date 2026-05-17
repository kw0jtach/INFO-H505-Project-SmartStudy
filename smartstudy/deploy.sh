#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="smartstudy-ca"
REGION="europe-west1"
BUCKET_NAME="smartstudy-pdfs-kacper"
FUNCTION_NAME="process_pdf"
RUNTIME="python312"
ENTRY_POINT="process_pdf"

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FUNCTION_DIR="$ROOT_DIR/function"

echo "Using project: $PROJECT_ID"
gcloud config set project "$PROJECT_ID" >/dev/null

echo "Deploying function from: $FUNCTION_DIR"
gcloud functions deploy "$FUNCTION_NAME" \
  --gen2 \
  --runtime="$RUNTIME" \
  --region="$REGION" \
  --source="$FUNCTION_DIR" \
  --entry-point="$ENTRY_POINT" \
  --trigger-bucket="$BUCKET_NAME" \
  --env-vars-file="$FUNCTION_DIR/.env.yaml" \
  --memory=512Mi

echo "Deployment complete."