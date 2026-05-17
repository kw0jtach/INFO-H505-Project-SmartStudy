#!/bin/bash

PROJECT_ID="smartstudy-ca"

echo "Setting project..."
gcloud config set project $PROJECT_ID

echo "Enabling APIs..."
gcloud services enable \
  cloudfunctions.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  eventarc.googleapis.com \
  run.googleapis.com \
  storage.googleapis.com \
  aiplatform.googleapis.com

echo "Setup done."