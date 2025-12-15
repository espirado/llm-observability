#!/bin/bash
# Deploy LLM Reliability Observatory to Google Cloud Run
# This script sets up all required GCP services
#
# Usage: ./scripts/deploy_cloudrun.sh

set -e

# ============================================================================
# Configuration
# ============================================================================
PROJECT_ID="${GCP_PROJECT_ID:-your-project-id}"
REGION="${GCP_REGION:-us-central1}"
SERVICE_NAME="llm-observatory"
REPO_NAME="llm-observatory"
BUCKET_NAME="${PROJECT_ID}-llm-observatory-responses"

echo "🚀 LLM Reliability Observatory Deployment"
echo "==========================================="
echo "Project: $PROJECT_ID"
echo "Region: $REGION"
echo "Service: $SERVICE_NAME"
echo ""

# ============================================================================
# Validate Environment
# ============================================================================
if [ -z "$DD_API_KEY" ]; then
    echo "❌ Error: DD_API_KEY not set"
    echo "   Get your key from: https://app.datadoghq.com/organization-settings/api-keys"
    exit 1
fi

if [ "$PROJECT_ID" == "your-project-id" ]; then
    echo "❌ Error: GCP_PROJECT_ID not set"
    echo "   Run: export GCP_PROJECT_ID=your-actual-project-id"
    exit 1
fi

# ============================================================================
# Enable GCP APIs
# ============================================================================
echo "📦 Step 1: Enabling Google Cloud APIs..."
gcloud services enable \
    run.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    aiplatform.googleapis.com \
    storage.googleapis.com \
    secretmanager.googleapis.com \
    logging.googleapis.com \
    --project=$PROJECT_ID

echo "✅ APIs enabled"

# ============================================================================
# Create Cloud Storage Bucket
# ============================================================================
echo "📦 Step 2: Creating Cloud Storage bucket..."
if ! gsutil ls -b gs://$BUCKET_NAME 2>/dev/null; then
    gsutil mb -l $REGION -p $PROJECT_ID gs://$BUCKET_NAME
    echo "✅ Bucket created: gs://$BUCKET_NAME"
else
    echo "ℹ️  Bucket already exists: gs://$BUCKET_NAME"
fi

# ============================================================================
# Store Secrets in Secret Manager
# ============================================================================
echo "🔐 Step 3: Storing secrets in Secret Manager..."

# Datadog API Key
if ! gcloud secrets describe datadog-api-key --project=$PROJECT_ID 2>/dev/null; then
    echo -n "$DD_API_KEY" | gcloud secrets create datadog-api-key \
        --data-file=- \
        --project=$PROJECT_ID
    echo "✅ Secret created: datadog-api-key"
else
    echo "ℹ️  Secret already exists: datadog-api-key"
fi

# Datadog App Key (optional)
if [ -n "$DD_APP_KEY" ]; then
    if ! gcloud secrets describe datadog-app-key --project=$PROJECT_ID 2>/dev/null; then
        echo -n "$DD_APP_KEY" | gcloud secrets create datadog-app-key \
            --data-file=- \
            --project=$PROJECT_ID
        echo "✅ Secret created: datadog-app-key"
    fi
fi

# ============================================================================
# Create Artifact Registry Repository
# ============================================================================
echo "📦 Step 4: Creating Artifact Registry repository..."
if ! gcloud artifacts repositories describe $REPO_NAME --location=$REGION --project=$PROJECT_ID 2>/dev/null; then
    gcloud artifacts repositories create $REPO_NAME \
        --repository-format=docker \
        --location=$REGION \
        --project=$PROJECT_ID
    echo "✅ Repository created"
else
    echo "ℹ️  Repository already exists"
fi

# ============================================================================
# Build Container Image
# ============================================================================
IMAGE_URL="$REGION-docker.pkg.dev/$PROJECT_ID/$REPO_NAME/app"

echo "🔨 Step 5: Building container image..."
gcloud builds submit \
    --tag $IMAGE_URL \
    --project=$PROJECT_ID \
    .

echo "✅ Image built: $IMAGE_URL"

# ============================================================================
# Get Service Account Email
# ============================================================================
SA_EMAIL=$(gcloud iam service-accounts list \
    --filter="displayName:Compute Engine default service account" \
    --format="value(email)" \
    --project=$PROJECT_ID)

if [ -z "$SA_EMAIL" ]; then
    SA_EMAIL="$PROJECT_ID-compute@developer.gserviceaccount.com"
fi

echo "ℹ️  Using service account: $SA_EMAIL"

# ============================================================================
# Grant Permissions
# ============================================================================
echo "🔑 Step 6: Granting permissions..."

# Secret Manager access
gcloud secrets add-iam-policy-binding datadog-api-key \
    --member="serviceAccount:$SA_EMAIL" \
    --role="roles/secretmanager.secretAccessor" \
    --project=$PROJECT_ID 2>/dev/null || true

# Cloud Storage access
gsutil iam ch serviceAccount:$SA_EMAIL:objectAdmin gs://$BUCKET_NAME 2>/dev/null || true

# Vertex AI access
gcloud projects add-iam-policy-binding $PROJECT_ID \
    --member="serviceAccount:$SA_EMAIL" \
    --role="roles/aiplatform.user" 2>/dev/null || true

echo "✅ Permissions granted"

# ============================================================================
# Deploy to Cloud Run
# ============================================================================
echo "🚀 Step 7: Deploying to Cloud Run..."
gcloud run deploy $SERVICE_NAME \
    --image $IMAGE_URL \
    --platform managed \
    --region $REGION \
    --project $PROJECT_ID \
    --allow-unauthenticated \
    --memory 1Gi \
    --cpu 1 \
    --min-instances 0 \
    --max-instances 10 \
    --set-env-vars "GCP_PROJECT_ID=$PROJECT_ID" \
    --set-env-vars "GCP_LOCATION=$REGION" \
    --set-env-vars "GCS_BUCKET_NAME=$BUCKET_NAME" \
    --set-env-vars "DD_API_KEY=$DD_API_KEY" \
    --set-env-vars "DD_SITE=${DD_SITE:-datadoghq.com}" \
    --set-env-vars "DD_SERVICE=llm-observatory" \
    --set-env-vars "DD_ENV=production" \
    --set-env-vars "DD_TRACE_ENABLED=true" \
    --set-env-vars "DD_LOGS_INJECTION=true"

# ============================================================================
# Get Service URL
# ============================================================================
SERVICE_URL=$(gcloud run services describe $SERVICE_NAME \
    --region $REGION \
    --project $PROJECT_ID \
    --format 'value(status.url)')

echo ""
echo "==========================================="
echo "✅ DEPLOYMENT COMPLETE!"
echo "==========================================="
echo ""
echo "📍 Service URL: $SERVICE_URL"
echo ""
echo "🏗️  GCP Services Deployed:"
echo "   ✅ Cloud Run: $SERVICE_NAME"
echo "   ✅ Vertex AI: gemini-1.5-flash-002"
echo "   ✅ Cloud Storage: gs://$BUCKET_NAME"
echo "   ✅ Secret Manager: datadog-api-key"
echo "   ✅ Cloud Logging: enabled"
echo ""
echo "📊 Datadog Integration:"
echo "   ✅ APM: ddtrace enabled"
echo "   ✅ Custom Metrics: llm.calibration.ece, etc."
echo "   ✅ Service: llm-observatory"
echo ""
echo "🧪 Test the deployment:"
echo ""
echo "   # Health check"
echo "   curl $SERVICE_URL/health"
echo ""
echo "   # Ask a question"
echo "   curl -X POST $SERVICE_URL/ask \\"
echo "     -H 'Content-Type: application/json' \\"
echo "     -d '{\"question\": \"Best smartphones under \$500?\"}'"
echo ""
echo "   # View architecture"
echo "   curl $SERVICE_URL/architecture"
echo ""
echo "📈 Next steps:"
echo "   1. Create Datadog dashboard: https://app.datadoghq.com/dashboard"
echo "   2. Set up monitors: https://app.datadoghq.com/monitors"
echo "   3. Run the demo: python demo/run_demo.py"
echo ""
