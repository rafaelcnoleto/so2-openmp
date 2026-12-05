import argparse
import csv
import os
import subprocess
import sys
import tempfile

VALOR_BARATO = 100000000
TAMANHO_INICIAL = 200000
REPETICOES_CALIBRACAO = 3

CABECALHO_CALIBRACAO = [
    "tamanho",
    "valor_barato",
    "valor_caro",
    "repeticoes",
    "tempo_min_s",
    "tempo_medio_s",
    "tempo_max_s",
    "primos",
    "escolhido",
]


def eh_primo(n):
    if n < 2:
        return 0
    if n % 2 == 0:
        return 1 if n == 2 else 0
    divisor = 3
    while divisor * divisor <= n:
        if n % divisor == 0:
            return 0
        divisor += 2
    return 1


def encontrar_maior_primo(limite):
    for candidato in range(limite - 1, 1, -1):
        if eh_primo(candidato):
            return candidato
    raise ValueError(f"Nenhum primo encontrado abaixo de {limite}")


def gerar_arquivos(diretorio, tamanho, barato, caro):
    if tamanho < 2 or tamanho % 2 != 0:
        raise ValueError("O tamanho dos vetores precisa ser par e maior ou igual a 2.")

    os.makedirs(diretorio, exist_ok=True)
    metade = tamanho // 2

    caminho_intercalada = os.path.join(diretorio, "intercalada.txt")
    caminho_concentrada = os.path.join(diretorio, "concentrada.txt")

    par_intercalado = f"{barato}\n{caro}\n"
    with open(caminho_intercalada, "w", encoding="utf-8", newline="\n") as arquivo:
        for _ in range(metade):
            arquivo.write(par_intercalado)

    linha_barato = f"{barato}\n"
    linha_caro = f"{caro}\n"
    with open(caminho_concentrada, "w", encoding="utf-8", newline="\n") as arquivo:
        for _ in range(metade):
            arquivo.write(linha_barato)
        for _ in range(metade):
            arquivo.write(linha_caro)

    return caminho_intercalada, caminho_concentrada


def medir_sequencial(binario, arquivo_vetor):
    with tempfile.TemporaryDirectory(prefix="calibra_primos_") as diretorio_temp:
        resultado = subprocess.run(
            [binario, arquivo_vetor, "--versao", "seq"],
            cwd=diretorio_temp,
            capture_output=True,
            text=True,
        )
        if resultado.returncode != 0:
            detalhe = resultado.stderr.strip() or resultado.stdout.strip()
            raise RuntimeError(f"Falha ao executar {binario}: {detalhe}")

        caminho_csv = os.path.join(diretorio_temp, "resultados", "tempos.csv")
        if not os.path.isfile(caminho_csv):
            raise RuntimeError("O programa nao gerou resultados/tempos.csv durante a calibracao.")

        with open(caminho_csv, newline="", encoding="utf-8") as arquivo:
            linhas = list(csv.DictReader(arquivo))

        if not linhas:
            raise RuntimeError("Arquivo resultados/tempos.csv vazio durante a calibracao.")

        tempo_s = float(linhas[0]["tempo_s"])
        primos = int(linhas[0]["primos"])
        return tempo_s, primos


def salvar_calibracao(caminho_csv, tentativas):
    pasta = os.path.dirname(os.path.abspath(caminho_csv))
    os.makedirs(pasta, exist_ok=True)
    with open(caminho_csv, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(CABECALHO_CALIBRACAO)
        escritor.writerows(tentativas)


def calibrar_e_gerar(
    diretorio,
    tamanho_inicial,
    tempo_minimo,
    repeticoes,
    binario,
    relatorio_calibracao,
    barato,
    caro,
):
    if not os.path.isfile(binario):
        raise FileNotFoundError(
            f"Executavel nao encontrado: {binario}\n"
            "Compile com: gcc -O2 -Wall -Wextra -fopenmp -o primos_omp src/primos_omp.c"
        )

    tamanho = tamanho_inicial
    tentativas = []

    while True:
        caminho_intercalada, caminho_concentrada = gerar_arquivos(
            diretorio, tamanho, barato, caro
        )
        arquivo_abs = os.path.abspath(caminho_intercalada)

        tempos = []
        primos_medidos = set()
        for _ in range(repeticoes):
            tempo_s, primos = medir_sequencial(binario, arquivo_abs)
            tempos.append(tempo_s)
            primos_medidos.add(primos)

        if len(primos_medidos) != 1:
            raise RuntimeError(
                f"Contagem inconsistente de primos na calibracao: {sorted(primos_medidos)}"
            )

        primos_final = next(iter(primos_medidos))
        tempo_min_s = min(tempos)
        tempo_medio_s = sum(tempos) / len(tempos)
        tempo_max_s = max(tempos)
        superou = tempo_medio_s > tempo_minimo

        tentativas.append(
            [
                tamanho,
                barato,
                caro,
                repeticoes,
                f"{tempo_min_s:.6f}",
                f"{tempo_medio_s:.6f}",
                f"{tempo_max_s:.6f}",
                primos_final,
                "sim" if superou else "nao",
            ]
        )

        print(
            f"Calibracao: tamanho={tamanho}, repeticoes={repeticoes}, "
            f"tempo_medio={tempo_medio_s:.6f} s "
            f"(min={tempo_min_s:.6f} s, max={tempo_max_s:.6f} s), "
            f"primos={primos_final}"
        )

        if superou:
            salvar_calibracao(relatorio_calibracao, tentativas)
            return tamanho, tempo_medio_s, caminho_intercalada, caminho_concentrada

        tamanho *= 2


def main():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    parser = argparse.ArgumentParser(
        description="Gera os vetores de entrada intercalada.txt e concentrada.txt."
    )
    parser.add_argument(
        "--saida",
        default=os.path.join(raiz, "entradas"),
        help="Diretorio de destino dos arquivos de entrada (padrao: entradas/)",
    )
    parser.add_argument(
        "--tamanho",
        type=int,
        default=TAMANHO_INICIAL,
        help="Quantidade de elementos por vetor (padrao: 200000)",
    )
    parser.add_argument(
        "--calibrar",
        action="store_true",
        help="Dobra o tamanho a partir de --tamanho ate a media sequencial superar --tempo-minimo",
    )
    parser.add_argument(
        "--tempo-minimo",
        type=float,
        default=2.0,
        help="Tempo minimo em segundos a ser superado na calibracao sequencial (padrao: 2.0)",
    )
    parser.add_argument(
        "--repeticoes-calibracao",
        type=int,
        default=REPETICOES_CALIBRACAO,
        help="Numero de medicoes sequenciais por tamanho na calibracao (padrao: 3)",
    )
    parser.add_argument(
        "--relatorio-calibracao",
        default=os.path.join(raiz, "resultados", "calibracao.csv"),
        help="CSV com o historico da calibracao (padrao: resultados/calibracao.csv)",
    )
    parser.add_argument(
        "--bin",
        default=os.path.join(raiz, "primos_omp"),
        help="Caminho do executavel primos_omp usado na calibracao (padrao: ./primos_omp)",
    )
    args = parser.parse_args()

    if args.tamanho < 2 or args.tamanho % 2 != 0:
        sys.exit("ERRO: --tamanho deve ser um numero inteiro par maior ou igual a 2.")
    if args.tempo_minimo <= 0:
        sys.exit("ERRO: --tempo-minimo deve ser maior que zero.")
    if args.repeticoes_calibracao < 1:
        sys.exit("ERRO: --repeticoes-calibracao deve ser maior ou igual a 1.")

    valor_caro = encontrar_maior_primo(VALOR_BARATO)

    try:
        if args.calibrar:
            binario = os.path.abspath(args.bin)
            tamanho_final, tempo_seq, arq_intercalada, arq_concentrada = calibrar_e_gerar(
                args.saida,
                args.tamanho,
                args.tempo_minimo,
                args.repeticoes_calibracao,
                binario,
                args.relatorio_calibracao,
                VALOR_BARATO,
                valor_caro,
            )
        else:
            tamanho_final = args.tamanho
            tempo_seq = None
            arq_intercalada, arq_concentrada = gerar_arquivos(
                args.saida, tamanho_final, VALOR_BARATO, valor_caro
            )
    except (OSError, ValueError, RuntimeError) as erro:
        sys.exit(f"ERRO: {erro}")

    print(f"Valor de baixo custo: {VALOR_BARATO}")
    print(f"Valor de alto custo: {valor_caro}")
    print(f"Tamanho final de cada vetor: {tamanho_final} elementos")
    print(f"Primos esperados por arquivo: {tamanho_final // 2}")
    if tempo_seq is not None:
        print(f"Tempo medio sequencial calibrado: {tempo_seq:.6f} s")
        print(f"Historico da calibracao: {args.relatorio_calibracao}")
    print(f"Gerado: {arq_intercalada}")
    print(f"Gerado: {arq_concentrada}")


if __name__ == "__main__":
    main()
