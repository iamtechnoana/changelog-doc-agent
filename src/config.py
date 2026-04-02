"""Application configuration — all secrets from env, never hardcoded."""

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # App
    app_name: str = "changelog-doc-agent"
    app_env: str = "development"
    app_port: int = 8000
    app_log_level: str = "INFO"
    app_secret_key: str = Field(description="App secret key for signing")
    internal_api_key: str = Field(default="", description="n8n → Python API auth key")

    # Database
    database_url: str = "sqlite:///./data/docagent.db"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Claude API
    anthropic_api_key: str = Field(description="Anthropic API key")
    anthropic_model_primary: str = "claude-sonnet-4-6-20250514"
    anthropic_model_qa: str = "claude-haiku-4-5-20251001"
    anthropic_max_tokens: int = 4096

    # Linear
    linear_api_key: str = Field(description="Linear API key")
    linear_webhook_secret: str = Field(description="Linear webhook signing secret")
    linear_doc_label: str = "doc-required"

    # GitHub
    github_app_id: str = Field(default="", description="GitHub App ID")
    github_app_private_key_path: str = Field(default="", description="GitHub App private key path")
    github_token: str = Field(default="", description="GitHub PAT (alternative to App)")
    github_webhook_secret: str = Field(description="GitHub webhook signing secret")
    github_docs_repo: str = Field(description="owner/repo for Mintlify docs")
    github_docs_repo_branch: str = "main"

    # ChromaDB
    chroma_persist_dir: str = "./data/chromadb"
    chroma_collection_name: str = "product-docs"
    rag_max_tokens: int = 2000

    # Dashboard
    dashboard_port: int = 8501
    dashboard_auth_password: str = Field(description="Dashboard access password")

    # Slack
    slack_webhook_url: str = ""
    slack_channel_alerts: str = "#doc-alerts"
    slack_channel_reviews: str = "#doc-reviews"

    # n8n
    n8n_base_url: str = "http://localhost:5678"

    # Playwright / Product UI
    product_app_url: str = "https://app.example.com"
    playwright_headless: bool = True

    # Cost tracking
    cost_tracking_enabled: bool = True

    @property
    def debug(self) -> bool:
        return self.app_env == "development"

    @property
    def celery_broker_url(self) -> str:
        return self.redis_url

    @property
    def celery_result_backend(self) -> str:
        # Use DB 1 for results, DB 0 for broker
        return self.redis_url.replace("/0", "/1") if "/0" in self.redis_url else self.redis_url


settings = Settings()
