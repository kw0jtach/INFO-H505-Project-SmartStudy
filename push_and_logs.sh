#!/bin/bash

PROJECT_ID="smartstudy-ca"
REGION="europe-west1"

echo "Setting project..."
gcloud config set project $PROJECT_ID

echo "Pushing the PDF to the Bucket"
gcloud storage cp project.pdf  gs://smartstudy-pdfs-kacper/


echo "Waiting 5 seconds before reading logs..."
sleep 5


echo "Observing the results"
gcloud functions logs read process_pdf --region=$REGION --gen2 --limit=50