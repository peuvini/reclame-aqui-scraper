# Reclame Aqui Extraction (HTTP)

Coletor HTTP para extração de reclamações no endpoint de busca do Reclame Aqui, sem Selenium.

## Objetivo

- Coletar reclamações por empresa com paginação e retry.
- Exportar dados em CSV com o texto completo da reclamação em `data` (via `descriptionMasked`).
- Permitir varredura por categorias da empresa com consolidação em um único CSV.

## Requisitos

- Python 3.10+
- Windows PowerShell (scripts e exemplos no formato PowerShell)
- `curl.exe` disponível no sistema (usado quando `--curl-file` é informado)

## Uso rápido

Execução mais simples:

```powershell
.\run.ps1 -Company 928
```

Com varredura por categorias:

```powershell
.\run.ps1 -Company 928 -Scan
```

Chamando a CLI diretamente:

```powershell
python .\requests-reclameAqui.py --company 928
python .\requests-reclameAqui.py --company 928 --scan
```

## Padrões da execução

- Usa `examples/curl.txt` automaticamente (se o arquivo existir).
- Exporta CSV por padrão.
- Não salva JSONL/META por padrão (ative com `--save-jsonl` e `--save-meta`).
- Paginação padrão: `cursor_mode=page` (incremento de 1 em 1).

## Saídas

Arquivos gerados em `data/`:

- Coleta simples: `reclameaqui_company_<company>_p<start>_<timestamp>.csv`
- Scan por categoria: `reclameaqui_company_<company>_categories.csv` (consolidado, sem duplicados)
- Opcional: `*.jsonl` e `*.meta.json`

## Fluxo por categorias

Quando `--scan`/`--scan-categories` é usado:

- O script consulta `companyMainProblems/{company}` para listar categorias.
- Executa coleta por categoria em paralelo (`--category-workers`).
- Consolida tudo em um CSV único.
- Evita duplicação por `id` (fallback `legacyId`, `url`).

## Principais flags

- `--company`: ID ou nome da empresa.
- `--scan`: ativa varredura por categorias.
- `--category-workers`: número de threads do scan (padrão: `2`).
- `--export-csv` / `--no-export-csv`: liga/desliga CSV.
- `--save-jsonl` / `--save-meta`: salva artefatos JSON opcionais.
- `--page-size`, `--max-pages`, `--start-page`: controle de paginação.
- `--retry-wait`, `--retry-wait-429`: backoff geral e específico para 429.
- `--request-min-interval`: intervalo global mínimo entre requests.
- `--curl-file`: importa headers/cookies de um `Copy as cURL`.

## Estrutura do projeto

- `requests-reclameAqui.py`: entrypoint.
- `run.ps1`: atalho para execução simples.
- `src/reclameaqui_extraction/cli.py`: orquestração da coleta.
- `src/reclameaqui_extraction/services/parsing.py`: parsing de cURL/params.
- `src/reclameaqui_extraction/services/storage.py`: persistência e deduplicação.
- `examples/curl.txt`: exemplo de cURL.

## Boas práticas

- Se houver `429`, reduza concorrência (`--category-workers`) e aumente `--request-min-interval`.
- Se houver `403`, renove cookies e gere novo `curl-file` no DevTools.
- Respeite os termos de uso da plataforma e limites de requisição.
