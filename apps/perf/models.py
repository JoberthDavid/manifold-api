import uuid

from django.db import models


class PerfSample(models.Model):
    """Uma requisição medida (do usuário, pelo eng-app, ou do benchmark).

    Os tempos são em milissegundos. "manifold" é o que roda aqui; "motores"
    são os serviços chamados (budget, pricebook, composition), somados.
    """

    class Source(models.TextChoices):
        USER = "USER", "Usuário"
        BENCHMARK = "BENCHMARK", "Benchmark"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField("medido em", auto_now_add=True, db_index=True)
    source = models.CharField("origem", max_length=10, choices=Source.choices, default=Source.USER)
    method = models.CharField("método", max_length=10)
    path = models.CharField("caminho", max_length=255)
    operation = models.CharField("operação", max_length=160, db_index=True)
    status = models.PositiveSmallIntegerField("HTTP", default=0)
    user_email = models.CharField("usuário", max_length=254, blank=True)

    client_ms = models.FloatField("visto no navegador", null=True, blank=True)
    total_ms = models.FloatField("total no manifold", default=0)
    app_ms = models.FloatField("Python do manifold", default=0)
    db_ms = models.FloatField("banco do manifold", default=0)
    db_queries = models.PositiveIntegerField("consultas do manifold", default=0)
    ext_ms = models.FloatField("chamadas aos motores", default=0)
    ext_calls = models.PositiveIntegerField("nº de chamadas", default=0)
    deep_db_ms = models.FloatField("banco (cadeia)", default=0)
    deep_app_ms = models.FloatField("Python (cadeia)", default=0)
    deep_net_ms = models.FloatField("rede interna (cadeia)", default=0)
    deep_other_ms = models.FloatField("serviço sem medição", default=0)
    deep_queries = models.PositiveIntegerField("consultas (cadeia)", default=0)

    class Meta:
        db_table = "perf_samples"
        ordering = ("-created_at",)
        verbose_name = "medição"
        verbose_name_plural = "medições"

    def __str__(self) -> str:
        return f"{self.operation} · {self.total_ms:.0f} ms"

    # Partes do tempo, para o resumo.
    @property
    def browser_net_ms(self) -> float | None:
        """Navegador ↔ manifold: rede, TLS, Caddy e fila do navegador."""
        if self.client_ms is None:
            return None
        return max(self.client_ms - self.total_ms, 0.0)

    @property
    def engines_db_ms(self) -> float:
        return max(self.deep_db_ms - self.db_ms, 0.0)

    @property
    def engines_app_ms(self) -> float:
        return max(self.deep_app_ms - self.app_ms, 0.0)

    @classmethod
    def from_values(cls, values: dict, **fields) -> "PerfSample":
        return cls(
            total_ms=values.get("total", 0.0),
            app_ms=values.get("app", 0.0),
            db_ms=values.get("db", 0.0),
            db_queries=int(values.get("db_queries", 0)),
            ext_ms=values.get("ext", 0.0),
            ext_calls=int(values.get("ext_calls", 0)),
            deep_db_ms=values.get("deep-db", 0.0),
            deep_app_ms=values.get("deep-app", 0.0),
            deep_net_ms=values.get("deep-net", 0.0),
            deep_other_ms=values.get("deep-other", 0.0),
            deep_queries=int(values.get("deep-queries", 0)),
            **fields,
        )


class PerfSwitch(models.Model):
    """Liga e desliga a medição pelo admin (uma linha só)."""

    enabled = models.BooleanField("ligada", default=False)
    until = models.DateTimeField("desliga sozinha em", null=True, blank=True)
    changed_by = models.CharField("alterada por", max_length=254, blank=True)
    changed_at = models.DateTimeField("alterada em", auto_now=True)

    class Meta:
        db_table = "perf_switch"
        verbose_name = "chave da medição"
        verbose_name_plural = "chave da medição"

    def __str__(self) -> str:
        return "ligada" if self.enabled else "desligada"

    @classmethod
    def load(cls) -> "PerfSwitch":
        switch, _ = cls.objects.get_or_create(pk=1)
        return switch
