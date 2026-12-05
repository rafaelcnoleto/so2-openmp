import argparse
import csv
import os
import sys

BARATO = 100000000
CARO = 99999989

BORDA = [
    0,
    1,
    2,
    3,
    4,
    5,
    9,
    15,
    25,
    49,
    97,
    121,
    7919,
    99460729,
    99999999,
    BARATO,
    CARO,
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


def verificar_maior_primo(limite, candidato):
    if not eh_primo(candidato):
        return False
    for numero in range(candidato + 1, limite):
        if eh_primo(numero):
            return False
    return True


def gerar_intercalado(tamanho):
    valores = []
    for indice in range(tamanho):
        if indice % 2 == 0:
            valores.append(BARATO)
        else:
            valores.append(CARO)
    return valores


def gerar_concentrado(tamanho):
    metade = tamanho // 2
    return [BARATO] * metade + [CARO] * (tamanho - metade)


def listar_casos():
    return [
        (
            "borda.txt",
            BORDA,
            6,
            "0, 1, 2, primos pequenos, quadrados de primos e os valores dos experimentos",
        ),
        (
            "um_primo.txt",
            [CARO],
            1,
            "um unico elemento (primo caro): menos iteracoes que threads",
        ),
        (
            "um_par.txt",
            [BARATO],
            0,
            "um unico elemento (par barato)",
        ),
        (
            "intercalada_1000.txt",
            gerar_intercalado(1000),
            500,
            "mesmo padrao de entradas/intercalada.txt em escala reduzida",
        ),
        (
            "concentrada_1000.txt",
            gerar_concentrado(1000),
            500,
            "mesmo padrao de entradas/concentrada.txt em escala reduzida",
        ),
        (
            "intercalada_1001.txt",
            gerar_intercalado(1001),
            500,
            "tamanho impar: nao divide igualmente entre threads nem chunks",
        ),
        (
            "so_baratos_1000.txt",
            [BARATO] * 1000,
            0,
            "nenhum primo",
        ),
        (
            "so_caros_100.txt",
            [CARO] * 100,
            100,
            "todos primos",
        ),
        (
            "sequencia_2_100000.txt",
            list(range(2, 100001)),
            9592,
            "inteiros de 2 a 100000: pi(100000) = 9592",
        ),
    ]


def gravar_vetor(caminho, valores):
    with open(caminho, "w", encoding="utf-8", newline="\n") as arquivo:
        for valor in valores:
            arquivo.write(f"{valor}\n")


def main():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    parser = argparse.ArgumentParser(
        description="Gera as entradas e as saidas esperadas dos testes de validacao (tests/)."
    )
    parser.add_argument(
        "--saida",
        default=os.path.join(raiz, "tests"),
        help="Diretorio de destino (padrao: tests/)",
    )
    args = parser.parse_args()

    if not verificar_maior_primo(BARATO, CARO):
        sys.exit(f"ERRO: {CARO} nao e o maior primo menor que {BARATO}")

    os.makedirs(args.saida, exist_ok=True)
    linhas_esperadas = []

    for nome, valores, conhecido, descricao in listar_casos():
        calculado = sum(eh_primo(v) for v in valores)
        if calculado != conhecido:
            sys.exit(
                f"ERRO: {nome}: eh_primo() contou {calculado}, "
                f"valor conhecido e {conhecido}"
            )

        caminho_arquivo = os.path.join(args.saida, nome)
        gravar_vetor(caminho_arquivo, valores)
        linhas_esperadas.append([nome, len(valores), conhecido, descricao])
        print(f"{nome}: {len(valores)} elementos, {conhecido} primos")

    caminho_vazio = os.path.join(args.saida, "vazio.txt")
    with open(caminho_vazio, "w", encoding="utf-8", newline="\n"):
        pass
    print("vazio.txt: 0 elementos (deve ser rejeitado)")

    caminho_esperados = os.path.join(args.saida, "esperados.csv")
    with open(caminho_esperados, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(["arquivo", "elementos", "primos", "descricao"])
        escritor.writerows(linhas_esperadas)
    print(f"Saidas esperadas gravadas em {caminho_esperados}")


if __name__ == "__main__":
    main()
