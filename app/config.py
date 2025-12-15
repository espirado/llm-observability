"""Configuration settings for the LLM Reliability Observatory."""
import os
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # App
    app_name: str = "LLM Reliability Observatory"
    debug: bool = False
    demo_mode: bool = False  # When True, uses mock responses (no Gemini API calls)
    
    # Google Cloud Platform
    gcp_project_id: str = ""
    gcp_location: str = "us-central1"
    
    # Vertex AI (Gemini)
    gemini_model: str = "gemini-1.5-flash-002"
    
    # Cloud Storage
    gcs_bucket_name: str = "llm-observatory-responses"
    
    # Datadog Core
    dd_api_key: str = ""
    dd_app_key: str = ""
    dd_site: str = "datadoghq.com"  # or datadoghq.eu
    dd_service: str = "llm-observatory"
    dd_env: str = "dev"
    dd_agent_host: str = "localhost"
    dd_dogstatsd_port: int = 8125
    
    # Datadog LLM Observability
    dd_llmobs_enabled: str = "1"
    dd_llmobs_ml_app: str = "llm-reliability-observatory"
    dd_llmobs_agentless_enabled: str = "1"
    dd_trace_enabled: str = "false"
    
    # Calibration
    ece_window_size: int = 1000  # Number of samples to keep for ECE computation
    ece_n_bins: int = 10  # Number of bins for reliability diagram
    
    # Confidence Estimation
    consistency_samples: int = 5  # Number of samples for self-consistency
    consistency_temperature: float = 0.7  # Temperature for varied responses
    
    # Thresholds
    ece_warning_threshold: float = 0.10
    ece_critical_threshold: float = 0.15
    high_confidence_threshold: float = 0.80  # Above this = "high confidence"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        # Allow reading from environment variables with these prefixes
        env_prefix = ""
        # Allow extra fields (like DD_LLMOBS_* from Datadog)
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
