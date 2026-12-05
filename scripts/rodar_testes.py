import argparse
import csv
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(RAIZ, "tests")

THREADS = [1, 2, 3, 4, 8]
SCHEDULES = ["static", "dynamic", "guided"]
CHUNKS = [0, 1, 7, 1000]

THREADS_RAPIDO = [1, 4]
CHUNKS_RAPIDO = [0, 1000]


def executar(binario, args, cwd):
    for nome in ("tempos.csv", "threads.csv"):
        caminho = os.path.join(cwd, "resultados", nome)
        if os.path.exists(caminho):
            os.remove(caminho)

    proc = subprocess.run([binario] + args, cwd=cwd, capture_output=True, timeout=300)
    saida = proc.stdout.decode("utf-8", errors="replace")
    erro = proc.stderr.decode("utf-8", errors="replace")
    return proc.returncode, saida, erro


def extrair_campo(saida, rotulo):
    correspondencia = re.search(rf"{rotulo}:\s*(\S+)", saida)
    if correspondencia:
        return correspondencia.group(1)
    return None


def ler_csv(cwd, nome):
    caminho = os.path.join(cwd, "resultados", nome)
    if not os.path.exists(caminho):
        return None
    with open(caminho, newline="", encoding="utf-8") as arquivo:
        return list(csv.DictReader(arquivo))


def validar_stdout(saida, total_elementos, total_primos, threads):
    problemas = []
    if extrair_campo(saida, "Elementos analisados") != str(total_elementos):
        problemas.append(f"stdout elementos={extrair_campo(saida, 'Elementos analisados')}")
    if extrair_campo(saida, "encontrados") != str(total_primos):
        problemas.append(f"stdout primos={extrair_campo(saida, 'encontrados')}")
    if extrair_campo(saida, "Threads") != str(threads):
        problemas.append(f"stdout threads={extrair_campo(saida, 'Threads')}")
    return problemas


def validar_csv_tempos(tempos, versao, total_primos, threads, schedule, chunk, instrumentar):
    if not tempos or len(tempos) != 1:
        return ["tempos.csv sem exatamente 1 linha"]

    problemas = []
    linha = tempos[0]
    parte_esperada = "B_instr" if instrumentar else "NA"
    esperado = {
        "parte": parte_esperada,
        "versao": versao,
        "primos": str(total_primos),
        "threads": str(threads),
        "schedule": schedule,
        "chunk": chunk,
    }
    for chave, valor in esperado.items():
        if linha.get(chave) != valor:
            problemas.append(f"tempos.csv {chave}={linha.get(chave)} (esperado {valor})")

    try:
        tempo_s = float(linha["tempo_s"])
        if not math.isfinite(tempo_s) or tempo_s < 0:
            problemas.append("tempos.csv tempo_s negativo ou invalido")
    except (KeyError, ValueError):
        problemas.append("tempos.csv tempo_s invalido")

    return problemas


def validar_csv_threads(linhas_thr, total_elementos, threads, instrumentar):
    if not instrumentar:
        if linhas_thr:
            return ["threads.csv gerado sem --instrumentar"]
        return []

    if not linhas_thr:
        return ["threads.csv nao gerado"]

    problemas = []
    try:
        ids = sorted(int(linha["thread"]) for linha in linhas_thr)
        soma = sum(int(linha["iteracoes"]) for linha in linhas_thr)
    except (KeyError, ValueError):
        return ["threads.csv com valores de thread ou iteracoes invalidos"]

    if ids != list(range(threads)):
        problemas.append(f"threads.csv ids={ids}")
    if soma != total_elementos:
        problemas.append(f"soma das iteracoes={soma} (esperado {total_elementos})")

    for linha in linhas_thr:
        try:
            iteracoes = int(linha["iteracoes"])
            tempo_s = float(linha["tempo_s"])
            if iteracoes < 0 or not math.isfinite(tempo_s) or tempo_s < 0:
                problemas.append("threads.csv com iteracoes ou tempo_s negativos")
                break
        except (KeyError, ValueError):
            problemas.append("threads.csv com tempo_s invalido")
            break

    return problemas


def verificar(binario, cwd, caso, args, versao, threads, schedule, chunk, instrumentar):
    total_elementos = caso["elementos"]
    total_primos = caso["primos"]

    rc, saida, erro = executar(binario, args, cwd)
    if rc != 0:
        return [f"codigo de saida {rc}: {erro.strip()[:200]}"]

    problemas = []
    problemas.extend(validar_stdout(saida, total_elementos, total_primos, threads))
    problemas.extend(
        validar_csv_tempos(
            ler_csv(cwd, "tempos.csv"),
            versao,
            total_primos,
            threads,
            schedule,
            chunk,
            instrumentar,
        )
    )
    problemas.extend(
        validar_csv_threads(
            ler_csv(cwd, "threads.csv"),
            total_elementos,
            threads,
            instrumentar,
        )
    )
    return problemas


def montar_configuracoes(threads_lista, chunks_lista):
    configs = [(["--versao", "seq"], "seq", 1, "none", "none", False, "seq")]
    for threads in threads_lista:
        for schedule in SCHEDULES:
            for chunk in chunks_lista:
                chunk_str = "padrao" if chunk == 0 else str(chunk)
                base = [
                    "--versao",
                    "omp",
                    "--threads",
                    str(threads),
                    "--schedule",
                    schedule,
                    "--chunk",
                    str(chunk),
                ]
                nome = f"omp t={threads} {schedule} chunk={chunk_str}"
                configs.append((base, "omp", threads, schedule, chunk_str, False, nome))
                configs.append(
                    (
                        base + ["--instrumentar"],
                        "omp",
                        threads,
                        schedule,
                        chunk_str,
                        True,
                        nome + " instrumentar",
                    )
                )
    return configs


def carregar_casos(caminho_csv):
    casos = []
    with open(caminho_csv, newline="", encoding="utf-8") as arquivo:
        for linha in csv.DictReader(arquivo):
            casos.append(
                {
                    "arquivo": linha["arquivo"],
                    "elementos": int(linha["elementos"]),
                    "primos": int(linha["primos"]),
                }
            )
    return casos


def rodar_testes_negativos(binario, cwd):
    negativos = [
        ("sem --versao", [os.path.join(TESTS, "borda.txt")]),
        ("--versao invalida", [os.path.join(TESTS, "borda.txt"), "--versao", "xyz"]),
        (
            "--schedule invalido",
            [os.path.join(TESTS, "borda.txt"), "--versao", "omp", "--schedule", "xyz"],
        ),
        ("arquivo inexistente", [os.path.join(TESTS, "nao_existe.txt"), "--versao", "seq"]),
        ("arquivo vazio", [os.path.join(TESTS, "vazio.txt"), "--versao", "seq"]),
    ]

    registros = []
    falhas = 0
    for nome, argv in negativos:
        rc, _, _ = executar(binario, argv, cwd)
        tempos = ler_csv(cwd, "tempos.csv")
        linhas_thr = ler_csv(cwd, "threads.csv")
        sem_csv = tempos is None and linhas_thr is None
        ok = rc != 0 and sem_csv
        if not ok:
            falhas += 1

        obtido = f"codigo de saida {rc}"
        if not sem_csv:
            obtido += " (gerou CSV indevidamente)"

        registros.append(
            [nome, "teste negativo", "codigo de saida != 0 e sem CSV", obtido, "OK" if ok else "FALHOU"]
        )
        print(f"[{'OK' if ok else 'FALHOU'}] {nome} ({obtido})")

    return registros, falhas


def main():
    parser = argparse.ArgumentParser(
        description="Roda a suite de testes de validacao do primos_omp com os casos de tests/."
    )
    parser.add_argument(
        "--bin",
        default=os.path.join(RAIZ, "primos_omp"),
        help="Caminho do executavel (padrao: ./primos_omp)",
    )
    parser.add_argument(
        "--rapido",
        action="store_true",
        help="Testa menos combinacoes de threads e chunk",
    )
    parser.add_argument(
        "--saida",
        default=os.path.join(RAIZ, "resultados", "validacao_testes.csv"),
        help="Relatorio da suite (padrao: resultados/validacao_testes.csv)",
    )
    args = parser.parse_args()

    binario = os.path.abspath(args.bin)
    if not os.path.isfile(binario):
        sys.exit(
            f"Executavel nao encontrado: {binario}\n"
            "Compile com: gcc -O2 -Wall -Wextra -fopenmp -o primos_omp src/primos_omp.c"
        )

    casos = carregar_casos(os.path.join(TESTS, "esperados.csv"))
    threads_lista = THREADS_RAPIDO if args.rapido else THREADS
    chunks_lista = CHUNKS_RAPIDO if args.rapido else CHUNKS
    configs = montar_configuracoes(threads_lista, chunks_lista)

    relatorio = []
    falhas = 0
    cwd = tempfile.mkdtemp(prefix="testes_primos_")
    try:
        for caso in casos:
            entrada = os.path.join(TESTS, caso["arquivo"])
            erros_caso = []
            for extra, versao, threads, schedule, chunk, instr, nome in configs:
                problemas = verificar(
                    binario, cwd, caso, [entrada] + extra, versao, threads, schedule, chunk, instr
                )
                if problemas:
                    erros_caso.append(f"{nome}: {'; '.join(problemas)}")

            ok = not erros_caso
            if not ok:
                falhas += 1

            esperado = (
                f"{caso['primos']} primos em {caso['elementos']} elementos; "
                f"soma das iteracoes = {caso['elementos']} nas instrumentadas"
            )
            obtido = "todas as configuracoes conferem" if ok else " | ".join(erros_caso[:5])
            relatorio.append(
                [caso["arquivo"], f"{len(configs)} configuracoes", esperado, obtido, "OK" if ok else "FALHOU"]
            )
            print(f"[{'OK' if ok else 'FALHOU'}] {caso['arquivo']} ({len(configs)} configuracoes)")
            for erro in erros_caso[:5]:
                print(f"    {erro}")
            if len(erros_caso) > 5:
                print(f"    ... e mais {len(erros_caso) - 5} falhas")

        registros_neg, falhas_neg = rodar_testes_negativos(binario, cwd)
        relatorio.extend(registros_neg)
        falhas += falhas_neg
    finally:
        shutil.rmtree(cwd, ignore_errors=True)

    os.makedirs(os.path.dirname(os.path.abspath(args.saida)), exist_ok=True)
    with open(args.saida, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(["teste", "configuracao", "esperado", "obtido", "status"])
        escritor.writerows(relatorio)

    total = len(relatorio)
    print(f"\n{total - falhas}/{total} testes passaram. Relatorio: {args.saida}")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
