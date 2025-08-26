"""
Configuration Module - Marketing Ops AI Agent with extensible LLM and service configuration.

This module provides a factory pattern for LangChain LLMs with support for multiple providers
and extensible configuration management for the entire agent system.
"""

import os
import logging
from typing import Dict, Any, Optional, Union
from dataclasses import dataclass, field
from dotenv import load_dotenv

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


@dataclass
class LLMConfig:
    """Configuration for LLM providers."""
    provider: str = "openai"
    model: str = ""
    temperature: float = 0.0
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    max_tokens: Optional[int] = None
    timeout: int = 30
    extra_params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EmailConfig:
    """Configuration for email service."""
    host: str = ""
    user: str = ""
    password: str = ""
    folder: str = "INBOX"
    port: int = 993
    check_interval: int = 30
    max_emails_per_batch: int = 10
    connection_timeout: int = 30


@dataclass
class APIConfig:
    """Configuration for API services."""
    mock_api_url: str = "http://localhost:5000/store_draft"
    rest_api_host: str = "0.0.0.0"
    rest_api_port: int = 8000
    request_timeout: int = 30
    max_retries: int = 5


@dataclass
class SystemConfig:
    """Overall system configuration."""
    environment: str = "development"
    log_level: str = "INFO"
    log_format: str = "console"
    stats_interval: int = 300
    dry_run: bool = False


class ConfigurationError(Exception):
    """Custom exception for configuration errors."""
    pass


class ConfigManager:
    """
    Enhanced configuration manager with extensible provider support.
    
    Features:
    - Factory pattern for LLM providers with extensibility
    - Comprehensive configuration validation
    - Environment-based configuration with fallbacks
    - Support for custom provider registration
    - Configuration caching and validation
    """
    
    def __init__(self):
        """Initialize configuration manager."""
        self._llm_cache = {}
        self._custom_providers = {}
        self._load_configuration()
    
    def _load_configuration(self):
        """Load and validate configuration from environment."""
        # LLM Configuration
        self.llm_config = LLMConfig(
            provider=os.getenv("LLM_PROVIDER", "openai"),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.0")),
            max_tokens=int(os.getenv("LLM_MAX_TOKENS", "2000")) if os.getenv("LLM_MAX_TOKENS") else None,
            timeout=int(os.getenv("LLM_TIMEOUT", "30"))
        )
        
        # Email Configuration
        self.email_config = EmailConfig(
            host=os.getenv("IMAP_HOST", ""),
            user=os.getenv("IMAP_USER", os.getenv("IMAP_USERNAME", "")),
            password=os.getenv("IMAP_PASSWORD", ""),
            folder=os.getenv("IMAP_FOLDER", "INBOX"),
            port=int(os.getenv("IMAP_PORT", "993")),
            check_interval=int(os.getenv("IMAP_CHECK_INTERVAL", "30")),
            max_emails_per_batch=int(os.getenv("MAX_EMAILS_PER_BATCH", "10")),
            connection_timeout=int(os.getenv("IMAP_TIMEOUT", "30"))
        )
        
        # API Configuration
        self.api_config = APIConfig(
            mock_api_url=os.getenv("MOCK_API_URL", "http://localhost:5000/store_draft"),
            rest_api_host=os.getenv("API_HOST", "0.0.0.0"),
            rest_api_port=int(os.getenv("API_PORT", "8000")),
            request_timeout=int(os.getenv("API_TIMEOUT", "30")),
            max_retries=int(os.getenv("API_MAX_RETRIES", "5"))
        )
        
        # System Configuration
        self.system_config = SystemConfig(
            environment=os.getenv("ENVIRONMENT", "development"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            log_format=os.getenv("LOG_FORMAT", "console"),
            stats_interval=int(os.getenv("STATS_INTERVAL", "300")),
            dry_run=os.getenv("DRY_RUN", "false").lower() in ("true", "1", "yes")
        )
        
        logger.info(f"Configuration loaded: LLM={self.llm_config.provider}, ENV={self.system_config.environment}")
    
    def register_custom_llm_provider(self, name: str, provider_factory: callable):
        """
        Register a custom LLM provider for extensibility.
        
        Args:
            name (str): Provider name
            provider_factory (callable): Factory function that returns LLM instance
        """
        self._custom_providers[name] = provider_factory
        logger.info(f"Registered custom LLM provider: {name}")
    
    def get_langchain_llm(self, provider: Optional[str] = None, **kwargs) -> Any:
        """
        Get a LangChain LLM instance with enhanced configuration and caching.
        
        Args:
            provider: Optional provider override
            **kwargs: Additional parameters to override configuration
            
        Returns:
            LangChain LLM instance
            
        Raises:
            ConfigurationError: If provider is unsupported or configuration is invalid
        """
        provider = provider or self.llm_config.provider
        
        # Check cache first
        cache_key = f"{provider}_{hash(str(sorted(kwargs.items())))}"
        if cache_key in self._llm_cache:
            logger.debug(f"Using cached LLM instance for {provider}")
            return self._llm_cache[cache_key]
        
        try:
            # Handle custom providers
            if provider in self._custom_providers:
                logger.info(f"Using custom LLM provider: {provider}")
                llm = self._custom_providers[provider](self.llm_config, **kwargs)
                self._llm_cache[cache_key] = llm
                return llm
            
            # Handle built-in providers
            llm = self._create_builtin_llm(provider, **kwargs)
            self._llm_cache[cache_key] = llm
            return llm
            
        except Exception as e:
            logger.error(f"Failed to create LLM instance for provider {provider}: {e}")
            raise ConfigurationError(f"LLM initialization failed: {e}")
    
    def _create_builtin_llm(self, provider: str, **kwargs) -> Any:
        """Create built-in LLM providers."""
        if provider == "openai":
            return self._create_openai_llm(**kwargs)
        elif provider == "anthropic":
            return self._create_anthropic_llm(**kwargs)
        elif provider == "local":
            return self._create_local_llm(**kwargs)
        else:
            available_providers = list(self._custom_providers.keys()) + ["openai", "anthropic", "local"]
            raise ConfigurationError(
                f"Unsupported LLM provider: {provider}. "
                f"Available providers: {', '.join(available_providers)}"
            )
    
    def _create_openai_llm(self, **kwargs):
        """Create OpenAI LLM instance."""
        api_key = kwargs.get("api_key") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ConfigurationError("OPENAI_API_KEY environment variable is required for OpenAI provider")
        
        model = kwargs.get("model") or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        temperature = kwargs.get("temperature", self.llm_config.temperature)
        max_tokens = kwargs.get("max_tokens", self.llm_config.max_tokens)
        
        try:
            from langchain_openai import ChatOpenAI
            
            llm_params = {
                "model": model,
                "temperature": temperature,
                "api_key": api_key,
                "request_timeout": self.llm_config.timeout
            }
            
            if max_tokens:
                llm_params["max_tokens"] = max_tokens
            
            logger.info(f"Creating OpenAI LLM: model={model}, temp={temperature}")
            return ChatOpenAI(**llm_params)
            
        except ImportError:
            raise ConfigurationError("langchain-openai is not installed. Install it with: pip install langchain-openai")
    
    def _create_anthropic_llm(self, **kwargs):
        """Create Anthropic LLM instance."""
        api_key = kwargs.get("api_key") or os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ConfigurationError("ANTHROPIC_API_KEY environment variable is required for Anthropic provider")
        
        model = kwargs.get("model") or os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")
        temperature = kwargs.get("temperature", self.llm_config.temperature)
        max_tokens = kwargs.get("max_tokens", self.llm_config.max_tokens)
        
        try:
            from langchain_anthropic import ChatAnthropic
            
            llm_params = {
                "model": model,
                "temperature": temperature,
                "api_key": api_key,
                "timeout": self.llm_config.timeout
            }
            
            if max_tokens:
                llm_params["max_tokens"] = max_tokens
            
            logger.info(f"Creating Anthropic LLM: model={model}, temp={temperature}")
            return ChatAnthropic(**llm_params)
            
        except ImportError:
            raise ConfigurationError("langchain-anthropic is not installed. Install it with: pip install langchain-anthropic")
    
    def _create_local_llm(self, **kwargs):
        """Create local LLM instance (Ollama)."""
        base_url = kwargs.get("base_url") or os.getenv("OLLAMA_URL", "http://localhost:11434")
        model = kwargs.get("model") or os.getenv("OLLAMA_MODEL", "llama3.2")
        temperature = kwargs.get("temperature", self.llm_config.temperature)
        
        try:
            from langchain_ollama import ChatOllama
            
            logger.info(f"Creating Ollama LLM: model={model}, url={base_url}")
            return ChatOllama(
                model=model,
                base_url=base_url,
                temperature=temperature
            )
            
        except ImportError:
            raise ConfigurationError(
                "langchain-ollama is not installed. Install it with: "
                "pip install 'langchain-ollama>=0.3.7'"
            )
    
    def validate_configuration(self) -> Dict[str, bool]:
        """
        Validate the current configuration.
        
        Returns:
            Dict[str, bool]: Validation results for each component
        """
        results = {}
        
        # Validate LLM configuration
        try:
            self.get_langchain_llm()
            results["llm"] = True
            logger.info("✓ LLM configuration is valid")
        except Exception as e:
            results["llm"] = False
            logger.error(f"✗ LLM configuration error: {e}")
        
        # Validate email configuration
        email_valid = all([
            self.email_config.host,
            self.email_config.user,
            self.email_config.password
        ])
        results["email"] = email_valid
        if email_valid:
            logger.info("✓ Email configuration is valid")
        else:
            logger.error("✗ Email configuration incomplete")
        
        # Validate API configuration
        api_valid = bool(self.api_config.mock_api_url)
        results["api"] = api_valid
        if api_valid:
            logger.info("✓ API configuration is valid")
        else:
            logger.error("✗ API configuration incomplete")
        
        return results
    
    def get_config_summary(self) -> Dict[str, Any]:
        """Get a summary of current configuration (excluding sensitive data)."""
        return {
            "llm": {
                "provider": self.llm_config.provider,
                "temperature": self.llm_config.temperature,
                "timeout": self.llm_config.timeout
            },
            "email": {
                "host": self.email_config.host,
                "user": self.email_config.user[:3] + "***" if self.email_config.user else "",
                "folder": self.email_config.folder,
                "check_interval": self.email_config.check_interval
            },
            "api": {
                "mock_url": self.api_config.mock_api_url,
                "rest_port": self.api_config.rest_api_port,
                "timeout": self.api_config.request_timeout
            },
            "system": {
                "environment": self.system_config.environment,
                "log_level": self.system_config.log_level,
                "dry_run": self.system_config.dry_run
            }
        }


# Global configuration manager instance
_config_manager = None

def get_config_manager() -> ConfigManager:
    """Get or create global configuration manager instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager


def get_langchain_llm(provider: Optional[str] = None, **kwargs) -> Any:
    """
    Legacy function: Get a LangChain LLM instance.
    
    Args:
        provider: Optional provider override
        **kwargs: Additional configuration parameters
        
    Returns:
        LangChain LLM instance
        
    Raises:
        ConfigurationError: If provider is unsupported or configuration is invalid
    """
    config_manager = get_config_manager()
    return config_manager.get_langchain_llm(provider, **kwargs)


def validate_system_configuration() -> bool:
    """
    Validate entire system configuration.
    
    Returns:
        bool: True if all components are configured correctly
    """
    config_manager = get_config_manager()
    results = config_manager.validate_configuration()
    return all(results.values())


def get_system_config() -> Dict[str, Any]:
    """Get system configuration summary."""
    config_manager = get_config_manager()
    return config_manager.get_config_summary()
