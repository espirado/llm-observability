#!/bin/bash
# Quick GCP Setup for LLM Reliability Observatory
# Run this FIRST before local development or deployment
#
# Usage: ./scripts/setup_gcp.sh

set -e

echo "🔧 GCP Setup for LLM Reliability Observatory"
echo "=============================================="
echo ""

# ============================================================================
# Check Prerequisites
# ============================================================================
if ! command -v gcloud &> /dev/null; then
    echo "❌ gcloud CLI not found. Install it from:"
    echo "   https://cloud.google.com/sdk/docs/install"
    exit 1
fi

echo "✅ gcloud CLI found"

# ============================================================================
# Authenticate
# ============================================================================
echo ""
echo "📋 Step 1: Authentication"
echo "-------------------------"

CURRENT_ACCOUNT=$(gcloud config get-value account 2>/dev/null)
if [ -n "$CURRENT_ACCOUNT" ]; then
    echo "Currently logged in as: $CURRENT_ACCOUNT"
    read -p "Re-authenticate? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        gcloud auth login
        gcloud auth application-default login
    fi
else
    echo "No active account. Logging in..."
    gcloud auth login
    gcloud auth application-default login
fi

# ============================================================================
# Set Project
# ============================================================================
echo ""
echo "📋 Step 2: Project Selection"
echo "----------------------------"

# List available projects
echo "Your available projects:"
gcloud projects list --format="table(projectId, name)" 2>/dev/null || echo "(Unable to list projects)"

echo ""
CURRENT_PROJECT=$(gcloud config get-value project 2>/dev/null)
if [ -n "$CURRENT_PROJECT" ]; then
    echo "Current project: $CURRENT_PROJECT"
    read -p "Use this project? (Y/n): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Nn]$ ]]; then
        read -p "Enter project ID: " PROJECT_ID
        gcloud config set project $PROJECT_ID
    else
        PROJECT_ID=$CURRENT_PROJECT
    fi
else
    read -p "Enter your GCP project ID: " PROJECT_ID
    gcloud config set project $PROJECT_ID
fi

echo "✅ Using project: $PROJECT_ID"

# ============================================================================
# Set Region
# ============================================================================
echo ""
echo "📋 Step 3: Region Selection"
echo "---------------------------"
echo "Recommended regions for Vertex AI:"
echo "  1. us-central1 (Iowa)"
echo "  2. us-east4 (N. Virginia)"
echo "  3. europe-west1 (Belgium)"
echo ""
read -p "Enter region [us-central1]: " REGION
REGION=${REGION:-us-central1}
echo "✅ Using region: $REGION"

# ============================================================================
# Enable APIs
# ============================================================================
echo ""
echo "📋 Step 4: Enabling Required APIs"
echo "----------------------------------"
echo "This may take a few minutes..."

APIs=(
    "aiplatform.googleapis.com"        # Vertex AI (Gemini)
    "storage.googleapis.com"            # Cloud Storage
    "secretmanager.googleapis.com"      # Secret Manager
    "logging.googleapis.com"            # Cloud Logging
    "run.googleapis.com"                # Cloud Run (for deployment)
    "cloudbuild.googleapis.com"         # Cloud Build (for deployment)
    "artifactregistry.googleapis.com"   # Artifact Registry (for deployment)
)

for api in "${APIs[@]}"; do
    echo "  Enabling $api..."
    gcloud services enable $api --project=$PROJECT_ID 2>/dev/null || true
done

echo "✅ APIs enabled"

# ============================================================================
# Create Storage Bucket
# ============================================================================
echo ""
echo "📋 Step 5: Creating Cloud Storage Bucket"
echo "-----------------------------------------"

BUCKET_NAME="${PROJECT_ID}-llm-observatory"

if gsutil ls -b gs://$BUCKET_NAME 2>/dev/null; then
    echo "✅ Bucket already exists: gs://$BUCKET_NAME"
else
    echo "Creating bucket: gs://$BUCKET_NAME"
    gsutil mb -l $REGION -p $PROJECT_ID gs://$BUCKET_NAME
    echo "✅ Bucket created"
fi

# ============================================================================
# Create .env File
# ============================================================================
echo ""
echo "📋 Step 6: Creating .env File"
echo "------------------------------"

ENV_FILE=".env"
if [ -f "$ENV_FILE" ]; then
    read -p ".env file exists. Overwrite? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        echo "Keeping existing .env file"
        ENV_FILE=""
    fi
fi

if [ -n "$ENV_FILE" ]; then
    echo "Enter your Datadog API key (from https://app.datadoghq.com/organization-settings/api-keys)"
    read -p "DD_API_KEY: " DD_API_KEY

    echo "Enter your Datadog App key (optional, press Enter to skip)"
    read -p "DD_APP_KEY: " DD_APP_KEY

    cat > $ENV_FILE << EOF
# LLM Reliability Observatory - Environment Variables
# Generated by setup_gcp.sh on $(date)

# ============================================================================
# Google Cloud Platform
# ============================================================================
GCP_PROJECT_ID=$PROJECT_ID
GCP_LOCATION=$REGION
GEMINI_MODEL=gemini-1.5-flash-002
GCS_BUCKET_NAME=$BUCKET_NAME

# ============================================================================
# Datadog
# ============================================================================
DD_API_KEY=$DD_API_KEY
DD_APP_KEY=$DD_APP_KEY
DD_SITE=datadoghq.com
DD_SERVICE=llm-observatory
DD_ENV=dev
DD_AGENT_HOST=localhost
DD_DOGSTATSD_PORT=8125

# ============================================================================
# Application
# ============================================================================
DEBUG=false
ECE_WINDOW_SIZE=1000
EOF

    echo "✅ .env file created"
fi

# ============================================================================
# Summary
# ============================================================================
echo ""
echo "=============================================="
echo "✅ GCP SETUP COMPLETE!"
echo "=============================================="
echo ""
echo "📍 Configuration:"
echo "   Project ID: $PROJECT_ID"
echo "   Region: $REGION"
echo "   Storage Bucket: gs://$BUCKET_NAME"
echo ""
echo "🔧 GCP Services Enabled:"
echo "   ✅ Vertex AI (Gemini)"
echo "   ✅ Cloud Storage"
echo "   ✅ Secret Manager"
echo "   ✅ Cloud Logging"
echo "   ✅ Cloud Run"
echo "   ✅ Cloud Build"
echo "   ✅ Artifact Registry"
echo ""
echo "🚀 Next Steps:"
echo ""
echo "   1. Start the local server:"
echo "      source venv/bin/activate"
echo "      uvicorn app.main:app --reload"
echo ""
echo "   2. Open the dashboard:"
echo "      http://localhost:8000"
echo ""
echo "   3. Pre-seed calibration data:"
echo "      Click 'Pre-seed Data' button on the dashboard"
echo ""
echo "   4. Deploy to Cloud Run (optional):"
echo "      ./scripts/deploy_cloudrun.sh"
echo ""
echo "   5. Run the demo:"
echo "      python demo/run_demo.py"
echo ""

