import pytest
from django.core.exceptions import ValidationError

from apps.integrations.validators import ServiceURLValidator


@pytest.mark.parametrize(
    "url",
    [
        "http://pricebook-engine:8000",
        "http://budget-engine:8000/",
        "https://budget.orcamentoinfra.com.br",
        "http://127.0.0.1:8003",
        "http://localhost:8000",
    ],
)
def test_aceita_publico_e_interno(url):
    ServiceURLValidator()(url)


@pytest.mark.parametrize("url", ["pricebook-engine:8000", "ftp://budget-engine", "http://-ruim-:80", "http://a b:80"])
def test_recusa_invalido(url):
    with pytest.raises(ValidationError):
        ServiceURLValidator()(url)


def test_formulario_do_admin_comporta_integracao_com_muitas_operacoes(settings):
    assert settings.DATA_UPLOAD_MAX_NUMBER_FIELDS >= 5000
