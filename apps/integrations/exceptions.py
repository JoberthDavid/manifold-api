class IntegrationError(Exception):
    """Base exception for integration domain errors."""


class IntegrationNotConfiguredError(IntegrationError):
    """Raised when an integration is missing required configuration."""


class IntegrationCredentialError(IntegrationError):
    """Raised when an integration credential cannot be used."""

class IntegrationClientError(IntegrationError):
    """
    O destino recusou o pedido (4xx) e a operação pede que a resposta
    seja repassada ao consumidor (request_schema.forward_client_errors).
    """

    def __init__(self, status_code, payload):
        super().__init__(f"A integração retornou HTTP {status_code}.")
        self.status_code = status_code
        self.payload = payload
