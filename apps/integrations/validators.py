import re
from urllib.parse import urlsplit

from django.core.validators import URLValidator
from django.utils.deconstruct import deconstructible

# Nome de uma parte só, como os serviços na rede do Docker (budget-engine).
SINGLE_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$", re.IGNORECASE)


@deconstructible
class ServiceURLValidator(URLValidator):
    """URL http(s), aceitando também os nomes da rede interna do Docker.

    O URLValidator do Django exige domínio com ponto (só aceita
    "localhost" sem ponto) e recusava http://pricebook-engine:8000.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("schemes", ["http", "https"])
        super().__init__(**kwargs)

    def __call__(self, value):
        text = str(value)
        host = urlsplit(text).hostname or ""
        if host and "." not in host and host.lower() != "localhost" and SINGLE_LABEL.match(host):
            # Valida o resto da URL como se o nome tivesse domínio.
            text = re.sub(re.escape(host), f"{host}.internal", text, count=1, flags=re.IGNORECASE)
        super().__call__(text)
