from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta

from django.utils import timezone

from apps.security.models import Service, ServiceCredential


_ROTATION_SUFFIX = re.compile(r"\s*\(\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?( #\d+)?\)$")


class ServiceCredentialError(Exception):
    """Erro relacionado a credenciais técnicas de serviço."""


class ServiceCredentialService:
    TOKEN_BYTES = 32
    PREFIX_LENGTH = 6
    LAST_USED_RESOLUTION = timedelta(minutes=1)

    @classmethod
    def create(
        cls,
        *,
        name: str,
        service: Service,
        expires_at=None,
    ) -> tuple[ServiceCredential, str]:
        name = name.strip()

        if not name:
            raise ServiceCredentialError(
                "O nome da credencial é obrigatório."
            )

        if not isinstance(service, Service):
            raise ServiceCredentialError(
                "O serviço informado é inválido."
            )

        if not service.enabled:
            raise ServiceCredentialError(
                "O serviço está desativado."
            )

        if expires_at is not None and expires_at <= timezone.now():
            raise ServiceCredentialError(
                "A data de expiração deve estar no futuro."
            )

        token = secrets.token_urlsafe(cls.TOKEN_BYTES)
        token_hash = cls._hash_token(token)

        credential = ServiceCredential.objects.create(
            name=name,
            service=service,
            token_hash=token_hash,
            token_prefix=token[: cls.PREFIX_LENGTH],
            expires_at=expires_at,
        )

        return credential, token

    @classmethod
    def rotate(
        cls,
        credential: ServiceCredential,
    ) -> tuple[ServiceCredential, str]:
        """
        Troca o token: desativa a credencial e cria outra para o mesmo
        serviço, com o nome seguido da data e hora (o nome é único por
        serviço). Devolve a nova credencial e o token, que só existe
        agora.
        """
        base = _ROTATION_SUFFIX.sub("", credential.name).strip()
        stamp = f"{timezone.localtime():%Y-%m-%d %H:%M:%S}"
        name = f"{base} ({stamp})"
        counter = 2
        while ServiceCredential.objects.filter(service=credential.service, name=name).exists():
            name = f"{base} ({stamp} #{counter})"
            counter += 1
        new_credential, token = cls.create(
            name=name,
            service=credential.service,
            expires_at=(
                credential.expires_at
                if credential.expires_at and credential.expires_at > timezone.now()
                else None
            ),
        )
        cls.disable(credential)
        return new_credential, token

    @classmethod
    def inspect(cls, token: str) -> ServiceCredential | None:
        """A credencial do token, sem registrar uso (para o admin conferir um .env)."""
        token = (token or "").strip()
        if token.lower().startswith("bearer "):
            token = token[7:].strip()
        if not token:
            return None
        return (
            ServiceCredential.objects.select_related("service")
            .filter(token_hash=cls._hash_token(token))
            .first()
        )

    @classmethod
    def authenticate(
        cls,
        *,
        token: str,
    ) -> ServiceCredential | None:
        if not token:
            return None

        token_hash = cls._hash_token(token)

        try:
            credential = ServiceCredential.objects.select_related(
                "service",
            ).get(
                token_hash=token_hash,
            )
        except ServiceCredential.DoesNotExist:
            return None

        if not credential.enabled:
            return None

        if (
            credential.expires_at is not None
            and credential.expires_at <= timezone.now()
        ):
            return None

        # Grava o último uso no máximo uma vez por minuto: cada chamada entre
        # serviços passa aqui, e gravar sempre punha as threads em fila no
        # bloqueio da mesma linha.
        now = timezone.now()
        if (
            credential.last_used_at is None
            or now - credential.last_used_at >= cls.LAST_USED_RESOLUTION
        ):
            credential.last_used_at = now
            credential.save(
                update_fields=("last_used_at",),
            )

        return credential

    @classmethod
    def enable(
        cls,
        credential: ServiceCredential,
    ) -> ServiceCredential:
        credential.enabled = True
        credential.save(update_fields=("enabled",))
        return credential

    @classmethod
    def disable(
        cls,
        credential: ServiceCredential,
    ) -> ServiceCredential:
        credential.enabled = False
        credential.save(update_fields=("enabled",))
        return credential

    @classmethod
    def _hash_token(cls, token: str) -> str:
        return hashlib.sha256(
            token.encode("utf-8"),
        ).hexdigest()