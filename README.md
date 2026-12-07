# Programação Paralela com OpenMP — Grupo 5

Projeto final da disciplina **Sistemas Operacionais II** (Prof. Roussian Gaioso), dedicado à investigação de escalabilidade, balanceamento de carga (`schedule` e `chunk`) e limites de recursos em containers Docker utilizando **OpenMP** na contagem de números primos.

## Integrantes do Grupo 5

- Pedro Blamires Cordeiro
- Gabriel Borges
- Gabriel Pereira
- Daniel Carvalho Coutinho
- Rafael de Castro Noleto

---

## Contrato de Uso do `primos_omp`

### Compilação

```bash
gcc -O2 -Wall -Wextra -fopenmp -o primos_omp src/primos_omp.c
```

### Sintaxe e Flags Aceitas

```bash
./primos_omp <vetor.txt> --versao seq|omp [opções]
```

| Parâmetro / Flag | Obrigatório | Valores aceitos | Padrão / Comportamento |
| :--- | :---: | :--- | :--- |
| `<vetor.txt>` | Sim | Caminho para arquivo `.txt` (1 inteiro `>= 0` por linha) | Define o nome base registrado nos CSVs (ex.: `entradas/intercalada.txt` -> `intercalada`). |
| `--versao` | Sim | `seq` \| `omp` | `seq` executa o laço sequencialmente (`threads=1`, `schedule=none`, `chunk=none`, ignora `--instrumentar`); `omp` executa em paralelo com OpenMP. |
| `--threads` | Não | Inteiro `N > 0` | Em `omp`, usa `omp_get_max_threads()` quando omitido ou `<= 0`. Em `seq`, fixa `1`. |
| `--schedule` | Não | `static` \| `dynamic` \| `guided` | Padrão: `static` em `omp` (registrado como `none` em `seq`). |
| `--chunk` | Não | Inteiro `C >= 0` | `0` (ou omitido) aciona o chunk padrão da política no OpenMP (registrado como `padrao` em `omp` e `none` em `seq`). |
| `--instrumentar` | Não | *(flag sem valor)* | Ativa medição individual por thread com cláusula `nowait` e grava `resultados/threads.csv`. Se `--parte` for omitido ou `B`, registra `B_instr` em `resultados/tempos.csv`. |
| `--parte` | Não | String (ex.: `A`, `B`, `C`) | Identificador do experimento em `resultados/tempos.csv`. Padrão: `NA` (ou `B_instr` com `--instrumentar`). |
| `--limite-cpu` | Não | String (ex.: `1`, `2`, `4`, `cpuset-0-1`) | Metadado do limite de CPU do container registrado em `resultados/tempos.csv`. Padrão: `NA`. Evite vírgulas no valor (como `cpuset-0,1`) para não quebrar as colunas do CSV. |
| `--repeticao` | Não | Inteiro (ex.: `1`..`5`) | Número da repetição registrado em `resultados/tempos.csv`. Padrão: `1`. |

### Saída Padrão (`stdout`)

Cada execução imprime o resumo no formato:

```text
Elementos analisados: 200000
Números primos encontrados: 100000
Threads: 4
Schedule: dynamic
Chunk: 1000
Tempo de execução: 1.27 s
```

### Arquivos CSV Gerados (`resultados/`)

O programa cria automaticamente o diretório `resultados/` (caso não exista) e acrescenta linhas aos arquivos abaixo (escrevendo o cabeçalho apenas na criação do arquivo):

1. **`resultados/tempos.csv`** (gerado em todas as execuções):
   ```csv
   parte,vetor,limite_cpu,versao,threads,schedule,chunk,repeticao,tempo_s,primos
   ```

2. **`resultados/threads.csv`** (gerado apenas em execuções `--versao omp` com `--instrumentar`, uma linha por thread):
   ```csv
   vetor,schedule,chunk,thread,iteracoes,tempo_s
   ```

### Exemplos de Execução

```bash
# Execução sequencial
./primos_omp entradas/intercalada.txt --versao seq --parte A --limite-cpu 1 --repeticao 1

# Execução paralela com schedule static e chunk padrão
./primos_omp entradas/intercalada.txt --versao omp --threads 4 --parte A --limite-cpu 2 --repeticao 1

# Execução paralela com schedule dynamic e chunk 1000
./primos_omp entradas/concentrada.txt --versao omp --threads 4 --schedule dynamic --chunk 1000 --parte B --limite-cpu 2 --repeticao 1

# Execução instrumentada por thread (grava em tempos.csv como B_instr e em threads.csv)
./primos_omp entradas/concentrada.txt --versao omp --threads 4 --schedule guided --chunk 1000 --parte B --limite-cpu 2 --instrumentar
```

---

## Etapas de Execução do Projeto

### 1. Construir ou baixar a imagem Docker

A imagem usada nos testes tem a tag `so2-openmp`, que é a que os scripts usam. Há duas formas de obtê-la.

Carregar o arquivo `so2-openmp.tar`, exportado com `docker save` e entregue junto com o projeto (ele não fica no Git, por causa do tamanho):

```bash
docker load -i so2-openmp.tar
```

Ou construir a partir do `Dockerfile`, na raiz do repositório:

```bash
docker build -t so2-openmp .
```

O arquivo da entrega foi gerado a partir da imagem da coleta com:

```bash
docker save -o so2-openmp.tar so2-openmp
```

### 2. Gerar os arquivos de entrada

Gerar `entradas/intercalada.txt` e `entradas/concentrada.txt` com calibração automática (começa em `200000` elementos, mede `--repeticoes-calibracao` vezes com padrão `3` e dobra o tamanho até o tempo médio sequencial superar `2.0 s` dentro do container, salvando o histórico em `resultados/calibracao.csv`):

```bash
python3 geradores/gerar_entradas.py --calibrar
python3 geradores/gerar_entradas.py --calibrar --repeticoes-calibracao 3
```

Para gerar com um tamanho fixo específico (sem calibração):

```bash
python3 geradores/gerar_entradas.py --tamanho 200000
```

### 3. Compilar e executar cada versão do programa

Compilação com GCC e OpenMP:

```bash
gcc -O2 -Wall -Wextra -fopenmp -o primos_omp src/primos_omp.c
```

Execução da versão sequencial:

```bash
./primos_omp entradas/intercalada.txt --versao seq
```

Execução da versão paralela (OpenMP):

```bash
./primos_omp entradas/intercalada.txt --versao omp --threads 4 --schedule static
./primos_omp entradas/concentrada.txt --versao omp --threads 4 --schedule dynamic --chunk 1000
./primos_omp entradas/concentrada.txt --versao omp --threads 4 --schedule guided --chunk 1000 --instrumentar
```

### 4. Rodar a suíte de testes de validação

Regenerar (caso necessário) os arquivos e saídas esperadas da pasta `tests/`:

```bash
python3 geradores/gerar_testes.py
```

Executar a suíte funcional completa sobre o binário `primos_omp` (gera `resultados/validacao_testes.csv`) ou a versão rápida (`--rapido`):

```bash
python3 scripts/rodar_testes.py
python3 scripts/rodar_testes.py --rapido
```

Validar integridade das entradas, contagem de primos por vetor, soma das iterações e completude da matriz de experimentos (5 repetições nas Partes A, B e C + 14 rodadas instrumentadas com 4 threads; gera `resultados/validacao_resultados.csv`):

```bash
python3 scripts/validar_resultados.py --apenas-entradas
python3 scripts/validar_resultados.py --parcial
python3 scripts/validar_resultados.py
```

### 5. Reproduzir todos os experimentos

Execute na raiz do projeto, com Python 3 e Docker. O executor arquiva a coleta anterior em `resultados/backup_*`, constrói a imagem, usa as entradas existentes e executa as partes A, B e C em cinco repetições, além de 14 rodadas instrumentadas.

```bash
python3 scripts/rodar_experimentos.py --repeticoes 5
```

Use `--pular-build` para reutilizar a imagem da etapa 1 ou `--recalibrar` para repetir a calibração.

### 6. Gerar os gráficos a partir da pasta `resultados/`

Para reproduzir a análise da coleta já incluída, use Python 3.9 ou posterior na raiz do projeto.

```bash
python3 -m pip install matplotlib
python3 scripts/analisar_openmp.py --resultados resultados --saida analise
```

O script grava os PNGs em [analise/graficos](analise/graficos/) e os resumos em [analise/tabelas](analise/tabelas/). Os tempos oficiais e o speedup usam cinco repetições. As linhas `B_instr` fornecem a identificação das rodadas da figura por thread.

### Experimento complementar da Questão 2 (laço sem `reduction`)

`src/demo_sem_reduction.c` conta os primos do vetor duas vezes por repetição: uma com `total++` compartilhado e sem sincronização, outra com `reduction(+:total)`. A saída usada no relatório está em `resultados/demo_sem_reduction.csv`. Dentro do container:

```bash
docker run --rm -v "$(pwd)/entradas:/app/entradas" -v "$(pwd)/src:/app/src" so2-openmp sh -c \
  "gcc -O2 -Wall -Wextra -fopenmp -o demo src/demo_sem_reduction.c && ./demo entradas/intercalada.txt 4 5"
```

### Relatório

O relatório final é o [relatorio.pdf](relatorio.pdf), gerado a partir de [relatorio/relatorio.html](relatorio/relatorio.html) (que usa as figuras de `analise/graficos/`). Para gerar o PDF de novo, abra o HTML no Chrome ou no Edge e use Imprimir → Salvar como PDF (A4, sem cabeçalho e rodapé do navegador), ou:

```bash
chrome --headless --no-pdf-header-footer --print-to-pdf=relatorio.pdf relatorio/relatorio.html
```

[Saída da suíte funcional completa](resultados/validacao_testes.csv) · [Validação da coleta](resultados/validacao_resultados.csv)
