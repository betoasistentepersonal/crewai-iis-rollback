"""
CrewAI IIS Rollback - Configuration Settings

This module provides centralized configuration management using Pydantic settings.
Load environment variables from .env file or environment.
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class SSHSettings(BaseSettings):
    """SSH connection settings."""
    
    model_config = SettingsConfigDict(
        env_prefix="SSH_",
        case_sensitive=False,
    )
    
    host: str = Field(..., description="Windows Server IP address or hostname")
    port: int = Field(default=22, description="SSH port")
    username: str = Field(..., description="SSH username")
    password: Optional[SecretStr] = Field(default=None, description="SSH password")
    key_path: Optional[Path] = Field(default=None, description="Path to private key file")
    timeout: int = Field(default=30, description="SSH connection timeout in seconds")
    banner_timeout: int = Field(default=30, description="SSH banner timeout in seconds")
    auth_timeout: int = Field(default=30, description="SSH authentication timeout in seconds")


class IISSettings(BaseSettings):
    """IIS configuration settings."""
    
    model_config = SettingsConfigDict(
        env_prefix="IIS_",
        case_sensitive=False,
    )
    
    site_name: str = Field(default="Default Web Site", description="IIS site name")
    backup_path: str = Field(..., description="Path to backup for rollback")
    site_path: str = Field(default="C:\\inetpub\\wwwroot", description="IIS site root path")
    app_pool_name: Optional[str] = Field(default=None, description="Application pool name")
    rollback_timeout: int = Field(default=300, description="Rollback operation timeout in seconds")


class GmailSettings(BaseSettings):
    """Gmail API settings for email notifications."""
    
    model_config = SettingsConfigDict(
        env_prefix="GMAIL_",
        case_sensitive=False,
    )
    
    sender_email: str = Field(..., description="Gmail address to send from")
    app_password: Optional[SecretStr] = Field(default=None, description="Gmail app password")
    recipient_email: str = Field(..., description="Recipient email address")
    enabled: bool = Field(default=False, description="Enable email notifications")


class AppSettings(BaseSettings):
    """Application settings."""
    
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        case_sensitive=False,
    )
    
    log_level: str = Field(default="INFO", description="Logging level (DEBUG, INFO, WARNING, ERROR)")
    debug_mode: bool = Field(default=False, description="Enable debug mode")
    log_file: Optional[Path] = Field(default=None, description="Log file path")
    temp_dir: str = Field(default="C:\\Temp\\IISRollback", description="Temporary directory for operations")


class OpenAISettings(BaseSettings):
    """OpenAI settings for CrewAI agents."""
    
    model_config = SettingsConfigDict(
        env_prefix="OPENAI_",
        case_sensitive=False,
    )
    
    api_key: Optional[SecretStr] = Field(default=None, description="OpenAI API key")
    model: str = Field(default="gpt-4o-mini", description="OpenAI model to use")
    temperature: float = Field(default=0.1, description="Model temperature")


class Settings(BaseSettings):
    """Main settings class that combines all configuration sections."""
    
    ssh: SSHSettings = Field(default_factory=SSHSettings)
    iis: IISSettings = Field(default_factory=IISSettings)
    gmail: GmailSettings = Field(default_factory=GmailSettings)
    app: AppSettings = Field(default_factory=AppSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    
    @classmethod
    def from_env(cls) -> "Settings":
        """Load settings from environment variables."""
        return cls()
    
    @classmethod
    def from_file(cls, config_path: Path) -> "Settings":
        """Load settings from a configuration file."""
        # Support for future config file formats (yaml, json, etc.)
        if config_path.suffix == ".env":
            from pydantic_settings import DotEnvSettingsSource
            
            class FileSettings(BaseSettings):
                model_config = SettingsConfigDict(env_file=str(config_path))
            
            return cls()  # Pydantic handles .env loading automatically
        
        return cls()


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.
    
    This function uses lru_cache to ensure settings are only loaded once.
    Call this function to get the settings throughout the application.
    
    Returns:
        Settings: The application settings instance.
    """
    return Settings.from_env()


def reload_settings() -> Settings:
    """
    Reload settings from environment.
    
    Use this function to refresh settings after environment changes.
    
    Returns:
        Settings: The refreshed application settings instance.
    """
    get_settings.cache_clear()
    return get_settings()
