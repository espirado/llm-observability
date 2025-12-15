# LLM Reliability Observatory - Docker Image
# For deployment to Google Cloud Run

FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for layer caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/

# Set environment variables
ENV PORT=8080
ENV PYTHONUNBUFFERED=1

# Datadog APM - Agentless mode (required for Cloud Run)
ENV DD_TRACE_ENABLED=true
ENV DD_TRACE_AGENT_URL=""
ENV DD_TRACE_AGENTLESS_ENABLED=true
ENV DD_LOGS_INJECTION=true
ENV DD_SERVICE=llm-observatory
ENV DD_ENV=production

# Expose port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# Run with Datadog tracing
# Note: ddtrace-run automatically instruments FastAPI
CMD ["ddtrace-run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]



