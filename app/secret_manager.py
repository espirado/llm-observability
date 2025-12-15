"""
Secret Manager integration for secure credential storage.

Fetches API keys and secrets from GCP Secret Manager instead of environment variables.
This is a security best practice and adds another GCP service.
"""
import os
import logging
from typing import Optional
from functools import lru_cache

logger = logging.getLogger(__name__)

# Try to import Secret Manager
try:
    from google.cloud import secretmanager
    SECRET_MANAGER_AVAILABLE = True
except ImportError:
    SECRET_MANAGER_AVAILABLE = False
    logger.warning("google-cloud-secret-manager not installed. Using environment variables.")


class SecretManager:
    """
    Fetches secrets from GCP Secret Manager.
    
    Falls back to environment variables if Secret Manager is not available.
    """
    
    def __init__(self, project_id: Optional[str] = None):
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID")
        self._client = None
        self._initialized = False
        
        if SECRET_MANAGER_AVAILABLE and self.project_id:
            try:
                self._client = secretmanager.SecretManagerServiceClient()
                self._initialized = True
                logger.info(f"Secret Manager initialized for project: {self.project_id}")
            except Exception as e:
                logger.warning(f"Failed to initialize Secret Manager: {e}")
        else:
            logger.info("Using environment variables for secrets")
    
    @lru_cache(maxsize=32)
    def get_secret(
        self,
        secret_id: str,
        version: str = "latest",
        fallback_env_var: Optional[str] = None
    ) -> Optional[str]:
        """
        Get a secret value from Secret Manager.
        
        Args:
            secret_id: The secret ID in Secret Manager
            version: The version to fetch (default: latest)
            fallback_env_var: Environment variable to use if Secret Manager fails
        
        Returns:
            The secret value, or None if not found
        """
        # Try Secret Manager first
        if self._initialized and self._client:
            try:
                name = f"projects/{self.project_id}/secrets/{secret_id}/versions/{version}"
                response = self._client.access_secret_version(request={"name": name})
                secret_value = response.payload.data.decode("UTF-8")
                logger.debug(f"Retrieved secret '{secret_id}' from Secret Manager")
                return secret_value
            except Exception as e:
                logger.warning(f"Failed to get secret '{secret_id}' from Secret Manager: {e}")
        
        # Fall back to environment variable
        if fallback_env_var:
            value = os.getenv(fallback_env_var)
            if value:
                logger.debug(f"Using environment variable '{fallback_env_var}' for secret")
                return value
        
        # Try common naming patterns
        for env_var in [secret_id.upper(), secret_id.replace("-", "_").upper()]:
            value = os.getenv(env_var)
            if value:
                logger.debug(f"Using environment variable '{env_var}' for secret")
                return value
        
        logger.warning(f"Secret '{secret_id}' not found")
        return None
    
    def get_datadog_api_key(self) -> Optional[str]:
        """Get Datadog API key."""
        return self.get_secret("datadog-api-key", fallback_env_var="DD_API_KEY")
    
    def get_datadog_app_key(self) -> Optional[str]:
        """Get Datadog App key."""
        return self.get_secret("datadog-app-key", fallback_env_var="DD_APP_KEY")
    
    def get_google_api_key(self) -> Optional[str]:
        """Get Google API key (for Gemini API fallback)."""
        return self.get_secret("google-api-key", fallback_env_var="GOOGLE_API_KEY")


# Global instance
_secret_manager: Optional[SecretManager] = None


def get_secret_manager() -> SecretManager:
    """Get or create global Secret Manager instance."""
    global _secret_manager
    if _secret_manager is None:
        _secret_manager = SecretManager()
    return _secret_manager


# Convenience functions
def get_secret(secret_id: str, fallback_env_var: Optional[str] = None) -> Optional[str]:
    """Get a secret value."""
    return get_secret_manager().get_secret(secret_id, fallback_env_var=fallback_env_var)



