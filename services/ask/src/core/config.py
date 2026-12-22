from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "my-service"
    app_env: str = "dev"
    port: int = 8000
    log_level: str = "INFO"

    # Routing — leave empty in local dev, set to /my-service behind a proxy
    application_url_prefix: str = ""

    # CORS — comma-separated origins
    cors_origins: str = "http://localhost:3000"

    # Auth — optional, uncomment if this service requires authentication
    secret_key: str | None = None

    # Database — optional, uncomment if this service needs persistent storage
    database_url: str | None = None

    # Frontière de service déclarée : seul appel HTTP sortant autorisé pour ce
    # service (voir service-graph.yaml à la racine du repo). N'ajouter une
    # nouvelle _url ici que si l'appel correspondant est aussi déclaré là-bas.
    ml_inference_service_url: str | None = None

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def cors_allow_credentials(self) -> bool:
        """Credentials seulement si aucune origin n'est '*' (web:S5122)."""
        return "*" not in self.cors_origins_list


settings = Settings()
