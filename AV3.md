# Relatório - Multiplicação de Matrizes Distribuída

---

## Resumo

Este projeto implementa a multiplicação de matrizes de forma distribuída usando WebSockets. Um servidor central divide o trabalho em unidades independentes e clientes remotos as consomem, calculam e devolvem os resultados. A comunicação é feita via serialização binária com `pickle`. Os experimentos foram comparados com o modelo teórico da Lei de Amdahl.

---

## Arquitetura

O sistema é composto por dois processos: `server.py` e `client.py`, comunicando-se via WebSocket (biblioteca `websockets`).

### Servidor

Ao iniciar, o servidor gera duas matrizes aleatórias **N×N** e divide a multiplicação em **N unidades de trabalho**, uma por linha da matriz resultado. Cada unidade contém a linha correspondente de **A** e a matriz completa **B**.

O servidor mantém três filas internas:

- `_pending` - linhas ainda não atribuídas;
- `_inflight` - linhas atribuídas aguardando resultado;
- `_done` - linhas concluídas com seus resultados.

Se um cliente não devolver um resultado dentro de `STALE_SEC` segundos, a linha é devolvida à fila `_pending` para ser reatribuída. Ao concluir todas as linhas, o servidor imprime um preview da matriz resultado e encerra.

### Cliente

O cliente conecta ao servidor e entra em loop: solicita uma unidade, calcula o produto escalar da linha contra cada coluna de **B** localmente em Python puro, e devolve o vetor resultado. Repete até receber `done` do servidor.

### Protocolo

Todas as mensagens são dicionários Python serializados com `pickle` sobre WebSocket binário:

| Direção             | Tipo      | Campos              |
| ------------------- | --------- | ------------------- |
| Cliente -> Servidor | `request` | n/a                 |
| Cliente -> Servidor | `result`  | `row`, `data`       |
| Servidor -> Cliente | `work`    | `row`, `a_row`, `b` |
| Servidor -> Cliente | `wait`    | n/a                 |
| Servidor -> Cliente | `done`    | n/a                 |

### Containerização

O projeto inclui um `Dockerfile` e um `docker-compose.yml`. Cada cliente é executado em um container separado, conectando ao servidor pelo hostname interno da rede Docker. O número de clientes é controlado via `--scale`:

```bash
docker compose up --build --scale client=4
```

---

## Experimentos

### Configuração

- Matrizes: **500x500** (floats aleatórios)
- Unidades de trabalho: **500 linhas**
- Rodadas por configuração: **10**
- Hardware: Virtualizado, via docker

### Resultados

Tempo medido entre o início dos clientes e o retorno do último resultado ao servidor:

| Clientes | Média (s) | Speedup Observado |
| :------: | :-------: | :---------------: |
|    1     |   1.525   |       1.00×       |
|    2     |   0.863   |       1.76×       |
|    4     |   0.491   |       3.10×       |
|    8     |   0.304   |       5.01×       |

Os dados sugerem valor `p = 0.894` para aplicação com a Lei de Amdahl, sendo menor que o valor esperado para p de 0.96~. A diferença se dá devido à overhead introduzido pela camada de comunicação entre instâncias de contêiners no Windows.

Os mesmos testes, quando executados fora do escopo de contêiners:

| Clientes | Média (s) | Speedup Observado |
| :------: | :-------: | :---------------: |
|    1     |   1.525   |       1.00×       |
|    2     |   0.811   |       1.88×       |
|    4     |   0.453   |       3.37×       |
|    8     |   0.298   |       5.12×       |

Gera `p = 0.931`, uma melhoria.
