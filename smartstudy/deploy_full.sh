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

echo "Getting project number..."
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"

echo "Checking bucket exists..."
gcloud storage buckets describe "gs://$BUCKET_NAME" >/dev/null

echo "Granting Eventarc access to the bucket..."
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET_NAME" \
  --member="serviceAccount:service-$PROJECT_NUMBER@gcp-sa-eventarc.iam.gserviceaccount.com" \
  --role="roles/storage.admin"

echo "Granting Cloud Storage service agent Pub/Sub publisher role..."
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:service-$PROJECT_NUMBER@gs-project-accounts.iam.gserviceaccount.com" \
  --role="roles/pubsub.publisher"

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