#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <omp.h>

int eh_primo(uint64_t n) {
    if (n < 2) return 0;
    if (n % 2 == 0) return n == 2;
    for (uint64_t d = 3; d * d <= n; d += 2)
        if (n % d == 0) return 0;
    return 1;
}

uint64_t *ler_vetor(const char *caminho, size_t *tam) {
    FILE *f = fopen(caminho, "r");
    if (!f) {
        perror("Erro ao abrir arquivo de entrada");
        exit(1);
    }

    size_t cap = 200000;
    size_t n = 0;
    uint64_t *v = malloc(cap * sizeof(uint64_t));
    if (!v) {
        fprintf(stderr, "Erro de alocacao\n");
        fclose(f);
        exit(1);
    }

    unsigned long long x;
    while (fscanf(f, "%llu", &x) == 1) {
        if (n == cap) {
            cap *= 2;
            uint64_t *tmp = realloc(v, cap * sizeof(uint64_t));
            if (!tmp) {
                fprintf(stderr, "Erro no realloc\n");
                free(v);
                fclose(f);
                exit(1);
            }
            v = tmp;
        }
        v[n++] = (uint64_t)x;
    }

    fclose(f);
    if (n == 0) {
        fprintf(stderr, "Arquivo de entrada vazio\n");
        free(v);
        exit(1);
    }

    *tam = n;
    return v;
}

void nome_base(const char *caminho, char *dest, size_t tam) {
    const char *p = strrchr(caminho, '/');
    p = p ? p + 1 : caminho;
    snprintf(dest, tam, "%s", p);
    char *ext = strstr(dest, ".txt");
    if (ext && strcmp(ext, ".txt") == 0) {
        *ext = '\0';
    }
}

void salvar_tempos(const char *parte, const char *vetor, const char *lim_cpu,
                   const char *versao, int threads, const char *sched,
                   const char *chunk_str, int rep, double tempo, uint64_t primos) {
    struct stat st;
    if (stat("resultados", &st) == -1) {
        mkdir("resultados", 0755);
    }

    int novo = (stat("resultados/tempos.csv", &st) == -1 || st.st_size == 0);
    FILE *f = fopen("resultados/tempos.csv", "a");
    if (!f) {
        perror("Erro ao abrir resultados/tempos.csv");
        return;
    }

    if (novo) {
        fprintf(f, "parte,vetor,limite_cpu,versao,threads,schedule,chunk,repeticao,tempo_s,primos\n");
    }

    fprintf(f, "%s,%s,%s,%s,%d,%s,%s,%d,%.6f,%llu\n",
            parte, vetor, lim_cpu, versao, threads, sched, chunk_str, rep,
            tempo, (unsigned long long)primos);
    fclose(f);
}

void salvar_threads(const char *vetor, const char *sched, const char *chunk_str,
                    int n_threads, uint64_t *iters, double *tempos) {
    struct stat st;
    if (stat("resultados", &st) == -1) {
        mkdir("resultados", 0755);
    }

    int novo = (stat("resultados/threads.csv", &st) == -1 || st.st_size == 0);
    FILE *f = fopen("resultados/threads.csv", "a");
    if (!f) {
        perror("Erro ao abrir resultados/threads.csv");
        return;
    }

    if (novo) {
        fprintf(f, "vetor,schedule,chunk,thread,iteracoes,tempo_s\n");
    }

    for (int i = 0; i < n_threads; i++) {
        fprintf(f, "%s,%s,%s,%d,%llu,%.6f\n",
                vetor, sched, chunk_str, i,
                (unsigned long long)iters[i], tempos[i]);
    }
    fclose(f);
}

int main(int argc, char *argv[]) {
    if (argc < 4) {
        fprintf(stderr, "Uso: %s <vetor.txt> --versao seq|omp [--threads N] [--schedule static|dynamic|guided] [--chunk C] [--instrumentar]\n", argv[0]);
        return 1;
    }

    const char *arquivo = NULL;
    const char *versao = NULL;
    const char *sched_str = "static";
    omp_sched_t sched_tipo = omp_sched_static;
    int threads = 0;
    int chunk = 0;
    int instrumentar = 0;

    const char *parte = NULL;
    const char *lim_cpu = "NA";
    int rep = 1;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--versao") == 0 && i + 1 < argc) {
            versao = argv[++i];
        } else if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            threads = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--schedule") == 0 && i + 1 < argc) {
            sched_str = argv[++i];
            if (strcmp(sched_str, "static") == 0) sched_tipo = omp_sched_static;
            else if (strcmp(sched_str, "dynamic") == 0) sched_tipo = omp_sched_dynamic;
            else if (strcmp(sched_str, "guided") == 0) sched_tipo = omp_sched_guided;
            else {
                fprintf(stderr, "Schedule invalido: %s\n", sched_str);
                return 1;
            }
        } else if (strcmp(argv[i], "--chunk") == 0 && i + 1 < argc) {
            chunk = atoi(argv[++i]);
            if (chunk < 0) chunk = 0;
        } else if (strcmp(argv[i], "--instrumentar") == 0) {
            instrumentar = 1;
        } else if (strcmp(argv[i], "--parte") == 0 && i + 1 < argc) {
            parte = argv[++i];
        } else if (strcmp(argv[i], "--limite-cpu") == 0 && i + 1 < argc) {
            lim_cpu = argv[++i];
        } else if (strcmp(argv[i], "--repeticao") == 0 && i + 1 < argc) {
            rep = atoi(argv[++i]);
        } else if (argv[i][0] != '-' && arquivo == NULL) {
            arquivo = argv[i];
        } else {
            fprintf(stderr, "Parametro invalido: %s\n", argv[i]);
            return 1;
        }
    }

    if (!arquivo || !versao || (strcmp(versao, "seq") != 0 && strcmp(versao, "omp") != 0)) {
        fprintf(stderr, "Informe o arquivo de entrada e --versao seq ou omp\n");
        return 1;
    }

    if (strcmp(versao, "seq") == 0) {
        threads = 1;
        sched_str = "none";
        chunk = 0;
        instrumentar = 0;
    } else if (threads <= 0) {
        threads = omp_get_max_threads();
    }

    if (instrumentar && (!parte || strcmp(parte, "B") == 0)) {
        parte = "B_instr";
    } else if (!parte) {
        parte = "NA";
    }

    size_t n = 0;
    uint64_t *vetor = ler_vetor(arquivo, &n);

    uint64_t total = 0;
    double inicio, fim, tempo;
    uint64_t *iters_t = NULL;
    double *tempo_t = NULL;

    if (strcmp(versao, "seq") == 0) {
        inicio = omp_get_wtime();
        for (size_t i = 0; i < n; i++) {
            total += eh_primo(vetor[i]);
        }
        fim = omp_get_wtime();
        tempo = fim - inicio;
    } else {
        omp_set_dynamic(0);
        omp_set_num_threads(threads);
        omp_set_schedule(sched_tipo, chunk);

        if (!instrumentar) {
            inicio = omp_get_wtime();
            #pragma omp parallel for schedule(runtime) reduction(+:total)
            for (size_t i = 0; i < n; i++) {
                total += eh_primo(vetor[i]);
            }
            fim = omp_get_wtime();
            tempo = fim - inicio;
        } else {
            iters_t = calloc(threads, sizeof(uint64_t));
            tempo_t = calloc(threads, sizeof(double));
            if (!iters_t || !tempo_t) {
                fprintf(stderr, "Erro de alocacao\n");
                free(iters_t);
                free(tempo_t);
                free(vetor);
                return 1;
            }

            inicio = omp_get_wtime();
            #pragma omp parallel
            {
                int tid = omp_get_thread_num();
                uint64_t cont = 0;
                double t0 = omp_get_wtime();

                #pragma omp for schedule(runtime) reduction(+:total) nowait
                for (size_t i = 0; i < n; i++) {
                    total += eh_primo(vetor[i]);
                    cont++;
                }

                double t1 = omp_get_wtime();
                iters_t[tid] = cont;
                tempo_t[tid] = t1 - t0;
            }
            fim = omp_get_wtime();
            tempo = fim - inicio;
        }
    }

    char chunk_str[32];
    if (strcmp(versao, "seq") == 0) {
        strcpy(chunk_str, "none");
    } else if (chunk == 0) {
        strcpy(chunk_str, "padrao");
    } else {
        snprintf(chunk_str, sizeof(chunk_str), "%d", chunk);
    }

    printf("Elementos analisados: %zu\n", n);
    printf("Números primos encontrados: %llu\n", (unsigned long long)total);
    printf("Threads: %d\n", threads);
    printf("Schedule: %s\n", sched_str);
    printf("Chunk: %s\n", chunk_str);
    printf("Tempo de execução: %.2f s\n", tempo);

    char nome_vetor[256];
    nome_base(arquivo, nome_vetor, sizeof(nome_vetor));

    salvar_tempos(parte, nome_vetor, lim_cpu, versao, threads, sched_str, chunk_str, rep, tempo, total);
    if (instrumentar) {
        salvar_threads(nome_vetor, sched_str, chunk_str, threads, iters_t, tempo_t);
        free(iters_t);
        free(tempo_t);
    }

    free(vetor);
    return 0;
}
