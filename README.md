# Reclame Aqui Extraction (HTTP)

Coletor HTTP para extração de reclamações do Reclame Aqui sem Selenium, com foco em execução simples via PowerShell, retries automáticos, suporte a `Copy as cURL` e exportação em CSV/JSONL.

## O que este projeto resolve

- Coleta reclamações por empresa via endpoint HTTP (`companyComplains`).
- Aceita `--company` como ID numérico ou nome (com tentativa de resolução automática).
- Faz varredura por categorias (`--scan`) e consolida tudo em um CSV único.
- Aplica deduplicação por chave (`id`, fallback `legacyId` ou `url`).
- Suporta transporte via `requests` ou `curl` (incluindo headers/cookies de navegador).

## Requisitos

- Python 3.10+
- Windows PowerShell (exemplos e script auxiliar)
- `curl.exe` no PATH (necessário ao usar `--curl-file` ou `--transport curl`)

## Instalação

```powershell
# dentro da pasta do repositório
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Execução rápida

Via script PowerShell:

```powershell
.\run.ps1 -Company 928
```

Varredura por categorias:

```powershell
.\run.ps1 -Company 928 -Scan
```

Via Python diretamente:

```powershell
python .\requests-reclameAqui.py --company 928
python .\requests-reclameAqui.py --company 928 --scan
```

O atalho da raiz (`run.ps1`) redireciona para `scripts/run.ps1`, deixando a organização mais clara sem quebrar compatibilidade.

## Como usar `Copy as cURL` do navegador

1. Abra o DevTools, copie a request do endpoint como cURL.
2. Salve em um arquivo local (ex.: `examples/curl.local.txt`).
3. Rode:

```powershell
python .\requests-reclameAqui.py --company 928 --curl-file examples\curl.local.txt
```

Notas:
- Se `examples/curl.txt` existir, ele é usado automaticamente como padrão.
- Quando `--curl-file` é informado e `--transport` está em `requests`, a CLI troca automaticamente para `curl`.

## Comportamento padrão da coleta

- `--transport requests`
- `--page-size 10`
- `--start-page 1`
- `--max-pages 500`
- `--cursor-mode page`
- `--export-csv` ligado
- `--save-jsonl` desligado
- `--save-meta` desligado

## Parâmetros mais importantes

- `--company`: ID ou nome da empresa.
- `--scan` / `--scan-categories`: varredura por categorias da empresa.
- `--category-workers`: quantidade de threads no scan (padrão: `2`).
- `--export-csv` / `--no-export-csv`: liga/desliga geração de CSV.
- `--save-jsonl`: salva todas as reclamações em JSONL.
- `--save-meta`: salva metadados da execução (`.meta.json`).
- `--page-size`, `--start-page`, `--max-pages`: paginação.
- `--cursor-mode` (`page` ou `offset`) e `--cursor-step`: controle do cursor da URL.
- `--empty-tolerance`: quantidade de páginas vazias consecutivas antes de parar.
- `--timeout`: timeout base por request.
- `--retries`, `--retry-wait`, `--retry-wait-429`: política de retry/backoff.
- `--request-min-interval`: intervalo mínimo global entre requests.
- `--header CHAVE=VALOR`, `--param CHAVE=VALOR`: customizações extras.
- `--referer`, `--accept-language`, `--cookie`: headers explícitos.
- `--use-curl-cursor`: reaproveita cursor do cURL para ajustar `--start-page`.

## Saídas geradas

Arquivos ficam em `data/` (ou em `--output-dir`):

- Coleta simples: `reclameaqui_company_<company>_p<start>_<timestamp>.csv`
- Scan por categorias: `reclameaqui_company_<company>_categories.csv`
- Opcionais: `*.jsonl` e `*.meta.json`

Colunas principais do CSV:

- `id`, `created`, `companyName`, `status`, `solved`, `hasReply`, `title`
- `data` (texto da reclamação vindo de `descriptionMasked`)
- `category`, `problemType`, `producType` (com mapeamento de códigos quando disponível)

## Resolução de empresa por nome

Quando `--company` não é numérico, a CLI tenta:

1. Resolver por alias local em `config/company_aliases.json`.
2. Extrair ID via resposta do endpoint de reclamações.
3. Buscar por nome via endpoint `mainSearch`.

Exemplo de alias:

```json
{
  "portoseguro": "764"
}
```

## Estrutura do projeto

- `requests-reclameAqui.py`: entrypoint principal.
- `run.ps1`: atalho compatível (wrapper para `scripts/run.ps1`).
- `scripts/run.ps1`: script principal de execução em PowerShell.
- `src/reclameaqui_extraction/cli.py`: orquestração de coleta, retries e scan.
- `src/reclameaqui_extraction/services/parsing.py`: parsing de cURL/params/headers.
- `src/reclameaqui_extraction/services/storage.py`: escrita JSONL/CSV e deduplicação.
- `config/company_aliases.json`: aliases opcionais de empresa.
- `examples/curl.txt`: exemplo de cURL (referência).
- `requirements.txt`: dependências Python do projeto.

## Troubleshooting

- `403 Forbidden`
  - Gere novo `Copy as cURL` no navegador e use `--curl-file`.
  - Atualize cookie/sessão e confirme `Referer`.
- `429 Too Many Requests`
  - Aumente `--request-min-interval`.
  - Reduza `--category-workers` no modo scan.
- Coleta para cedo com páginas vazias
  - Ajuste `--empty-tolerance` e valide filtros em `--param`.
- Timeout no modo `curl`
  - Aumente `--timeout` e valide conectividade/rede.

## Segurança e publicação

- Não versione cookies reais, tokens ou headers sensíveis.
- Prefira arquivo local ignorado pelo Git, como `examples/curl.local.txt`.
- Revise o conteúdo de `examples/curl.txt` antes de publicar.

## Aviso legal

Use este projeto com responsabilidade e em conformidade com os Termos de Uso do Reclame Aqui, políticas de acesso e legislação aplicável.
