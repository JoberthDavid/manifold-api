# Teste de carga

Quantas pessoas a VPS atende ao mesmo tempo com tempos de resposta aceitáveis. O resultado serve para a precificação: custo por cliente = custo mensal da VPS ÷ clientes que ela comporta.

Três peças:

| Peça | Onde roda | Para quê |
|---|---|---|
| `perfil_de_uso` | VPS (manifold) | o que os usuários reais fazem e em que ritmo, tirado da medição de desempenho |
| `teste_carga criar` / `remover` | VPS (manifold) | usuários de teste com sessões curtas, numa equipe só deles |
| `tools/carga/locustfile.py` | seu notebook | simula as pessoas usando o eng-app, pelo gateway do manifold |

## 1. Conhecer a máquina

Na VPS:

```
nproc; free -h; docker stats --no-stream
```

Anote os núcleos e a memória. O cálculo do orçamento é Python e usa CPU o tempo todo, então o número de núcleos é o que mais pesa.

## 2. Perfil de uso real (opcional, mas recomendado)

Com a medição de desempenho ligada por alguns dias de uso real (admin › Medição de desempenho):

```
cd /opt/eng/manifold-api/deploy/vps
docker compose exec manifold-api python manage.py perfil_de_uso --dias 7
```

Mostra:

- as operações mais chamadas, com p50 e p95;
- quantas chamadas cada usuário faz por minuto ativo e o intervalo típico entre elas;
- o pico de usuários ao mesmo tempo.

Use o resultado para ajustar o roteiro do teste: os pesos das tarefas no `locustfile.py` (o número em `@task(n)`) e a espera entre ações (`LOCUST_ESPERA_MIN`/`MAX`, a faixa p25–p75 do intervalo).

## 3. Preparar os dados do teste

1. No eng-app, crie uma equipe chamada **Teste de carga**.
2. Ponha nela um projeto com orçamentos realistas (com serviços e composições como os dos clientes). Dá para mudar a equipe de um projeto existente e devolvê-lo depois.
3. Na VPS, crie os usuários de teste e salve os tokens:

```
cd /opt/eng/manifold-api/deploy/vps
docker compose exec -T manifold-api python manage.py teste_carga criar \
  --equipe "Teste de carga" --usuarios 30 --grupo "Orçamentista" --horas 3 > ~/tokens.json
```

- Os usuários são `carga-001@teste-carga.invalid` em diante, sem senha, só na equipe Teste de carga.
- As sessões são criadas direto, sem login nem 2FA, e valem só o tempo pedido (padrão 3 h).
- O `-T` é necessário para o arquivo receber só o JSON.

4. Copie o arquivo para o notebook, na pasta do script:

```
scp deploy@orcamentoinfra.com.br:~/tokens.json .
```

O `tokens.json` dá acesso à equipe Teste de carga enquanto as sessões valerem: não o envie a ninguém e apague depois.

## 4. Rodar o teste no notebook

```
pip install locust
cd manifold-api/tools/carga      # com o tokens.json aqui
locust -f locustfile.py
```

Abra http://localhost:8089, informe o número de usuários e a taxa de entrada (ex.: 5 usuários, 1 por segundo) e clique em Start. O endereço do manifold já vem do `tokens.json`.

Roteiro de cada usuário simulado, com espera de 3 a 12 s entre as ações:

| Ação | Peso |
|---|---|
| abrir um orçamento | 4 |
| calcular o orçamento | 3 |
| listar projetos | 2 |
| curva ABC de composições | 1 |
| curva ABC de insumos | 1 |
| cronograma | 1 |
| dados do cálculo | 1 |
| ajustar uma composição (grava o mesmo fator: o orçamento não muda) | 1 |

Para um teste sem nenhuma gravação: `LOCUST_SEM_ESCRITA=1 locust -f locustfile.py`.

Cuidados:

- **cabo em vez de Wi-Fi**, e o notebook sem dormir durante o teste;
- **horário sem uso real**: o teste deixa o sistema lento para todos;
- os tokens valem para um número de usuários: com mais usuários simulados do que tokens, alguns compartilham a mesma sessão, o que não muda a carga.

## 5. Subir a carga e ler o resultado

Comece com 5 usuários e suba aos poucos: 10, 20, 40, 60... Fique 3 a 5 minutos em cada patamar.

Acompanhe:

- no Locust: o **p95** de cada operação (aba Statistics) e a taxa de falhas;
- na VPS, ao mesmo tempo: `docker stats` (CPU e memória de cada serviço);
- opcional: com a medição de desempenho ligada, o resumo do admin mostra onde o tempo foi gasto em cada patamar.

Defina antes o que é satisfatório. Sugestão:

- calcular o orçamento: p95 até 3 s;
- telas de consulta: p95 até 1 s;
- falhas: menos de 1%.

A **capacidade** é o maior número de usuários simulados que ainda cumpre esses limites. O serviço que chega a 100% de CPU primeiro é o gargalo.

## 6. De usuários simultâneos a clientes

Usuários simultâneos não são cadastrados. Em sistemas de trabalho como este, de 5% a 15% dos cadastrados costumam estar ativos ao mesmo tempo no pico. Exemplo: capacidade de 40 simultâneos ≈ 270 a 800 cadastrados. Depois do lançamento, o `perfil_de_uso` mostra a proporção real (pico simultâneo ÷ usuários distintos).

## 7. Limpar

Na VPS:

```
docker compose exec manifold-api python manage.py teste_carga remover
rm ~/tokens.json
```

Revoga as sessões e apaga os usuários de teste. Apague também o `tokens.json` do notebook e, se for o caso, devolva o projeto à equipe original.
