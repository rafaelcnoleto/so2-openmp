/*
 * Experimento complementar da Questao 2: o que acontece com a contagem quando
 * o acumulador compartilhado e incrementado sem reduction nem sincronizacao.
 *
 * Uso: ./demo_sem_reduction <vetor.txt> [threads] [repeticoes]
 * Compilacao: gcc -O2 -Wall -Wextra -fopenmp -o demo_sem_reduction src/demo_sem_reduction.c
 *
 * Saida (stdout, CSV): versao,threads,repeticao,primos,esperado,tempo_s
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <omp.h>

static int eh_primo(uint64_t n) {
    if (n < 2) return 0;
    if (n % 2 == 0) return n == 2;
    for (uint64_t d = 3; d * d <= n; d += 2)
        if (n % d == 0) return 0;
    return 1;
}

static uint64_t *ler_vetor(const char *caminho, size_t *tam) {
    FILE *f = fopen(caminho, "r");
    if (!f) {
        perror("Erro ao abrir arquivo de entrada");
        exit(1);
    }
    size_t cap = 1024, n = 0;
    uint64_t *v = malloc(cap * sizeof(uint64_t));
    unsigned long long x;
    while (v && fscanf(f, "%llu", &x) == 1) {
        if (n == cap) {
            cap *= 2;
            uint64_t *tmp = realloc(v, cap * sizeof(uint64_t));
            if (!tmp) {
                free(v);
                v = NULL;
                break;
            }
            v = tmp;
        }
        v[n++] = (uint64_t)x;
    }
    fclose(f);
    if (!v || n == 0) {
        fprintf(stderr, "Entrada vazia ou erro de alocacao\n");
        exit(1);
    }
    *tam = n;
    return v;
}

int main(int argc, char *argv[]) {
    if (argc < 2) {
        fprintf(stderr, "Uso: %s <vetor.txt> [threads] [repeticoes]\n", argv[0]);
        return 1;
    }
    int threads = argc > 2 ? atoi(argv[2]) : 4;
    int repeticoes = argc > 3 ? atoi(argv[3]) : 5;
    if (threads < 1 || repeticoes < 1) {
        fprintf(stderr, "threads e repeticoes devem ser positivos\n");
        return 1;
    }

    size_t n;
    uint64_t *v = ler_vetor(argv[1], &n);
    omp_set_num_threads(threads);

    uint64_t esperado = 0;
    for (size_t i = 0; i < n; i++)
        esperado += eh_primo(v[i]);

    printf("versao,threads,repeticao,primos,esperado,tempo_s\n");
    for (int r = 1; r <= repeticoes; r++) {
        /* Versao incorreta: total e compartilhado e total++ e ler-somar-gravar. */
        uint64_t total = 0;
        double t0 = omp_get_wtime();
        #pragma omp parallel for schedule(static, 1)
        for (size_t i = 0; i < n; i++) {
            if (eh_primo(v[i])) total++;
        }
        double t1 = omp_get_wtime();
        printf("sem_reduction,%d,%d,%llu,%llu,%.6f\n", threads, r,
               (unsigned long long)total, (unsigned long long)esperado, t1 - t0);

        /* Versao correta, igual a do primos_omp.c. */
        uint64_t total_red = 0;
        t0 = omp_get_wtime();
        #pragma omp parallel for schedule(static, 1) reduction(+:total_red)
        for (size_t i = 0; i < n; i++) {
            if (eh_primo(v[i])) total_red++;
        }
        t1 = omp_get_wtime();
        printf("reduction,%d,%d,%llu,%llu,%.6f\n", threads, r,
               (unsigned long long)total_red, (unsigned long long)esperado, t1 - t0);
    }

    free(v);
    return 0;
}
