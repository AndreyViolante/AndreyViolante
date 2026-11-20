"""Configuração lida de variáveis de ambiente (nunca coloque segredos no código)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _carregar_dotenv(caminho: Path) -> None:
    """Lê um .env simples (CHAVE=valor) sem sobrescrever o que já está no ambiente."""
    if not caminho.is_file():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_dotenv(RAIZ / ".env")


@dataclass(frozen=True)
class Config:
    # WhatsApp Cloud API (Meta)
    whatsapp_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_TOKEN", ""))
    whatsapp_phone_number_id: str = field(default_factory=lambda: os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))
    whatsapp_app_secret: str = field(default_factory=lambda: os.getenv("WHATSAPP_APP_SECRET", ""))
    whatsapp_verify_token: str = field(default_factory=lambda: os.getenv("WHATSAPP_VERIFY_TOKEN", ""))
    graph_api_version: str = field(default_factory=lambda: os.getenv("GRAPH_API_VERSION", "v23.0"))

    # IA (Claude)
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    modelo_ia: str = field(default_factory=lambda: os.getenv("MODELO_IA", "claude-opus-5-5"))

    # Proteções
    max_caracteres_mensagem: int = field(default_factory=lambda: int(os.getenv("MAX_CARACTERES", "800")))
    limite_mensagens_por_minuto: int = field(default_factory=lambda: int(os.getenv("LIMITE_POR_MINUTO", "8")))
    sessao_ttl_segundos: int = field(default_factory=lambda: int(os.getenv("SESSAO_TTL", "1800")))

    @property
    def ia_habilitada(self) -> bool:
        return bool(self.anthropic_api_key)


config = Config()
