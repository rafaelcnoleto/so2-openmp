import argparse
import csv
import math
import os
import sys
from collections import Counter, defaultdict

VALOR_BARATO = 100000000
VALOR_CARO = 99999989

CABECALHO_TEMPOS = [
    "parte",
    "vetor",
    "limite_cpu",
    "versao",
    "threads",
    "schedule",
    "chunk",
    "repeticao",
    "tempo_s",
    "primos",
]

CABECALHO_THREADS = [
    "vetor",
    "schedule",
    "chunk",
    "thread",
    "iteracoes",
    "tempo_s",
]

PARES_PARTE_B = [
    ("static", "padrao"),
    ("static", "1"),
    ("static", "1000"),
    ("dynamic", "1"),
    ("dynamic", "1000"),
    ("guided", "1"),
    ("guided", "1000"),
]

VETORES_OFICIAIS = ("intercalada", "concentrada")


def verificar_intercalada(caminho):
    if not os.path.isfile(caminho):
        return None, [f"arquivo nao encontrado: {caminho}"]

    erros = []
    total = 0
    with open(caminho, encoding="utf-8") as arquivo:
        for indice, linha in enumerate(arquivo):
            texto = linha.strip()
            if not texto:
                erros.append(f"linha {indice + 1} vazia")
                break
            try:
                valor = int(texto)
            except ValueError:
                erros.append(f"linha {indice + 1} invalida: {texto}")
                break

            esperado = VALOR_BARATO if indice % 2 == 0 else VALOR_CARO
            if valor != esperado:
                erros.append(f"linha {indice + 1} tem {valor}, esperado {esperado}")
                break
            total += 1

    if not erros:
        if total == 0:
            erros.append("arquivo vazio")
        elif total % 2 != 0:
            erros.append(f"quantidade impar de elementos ({total})")

    return (total if not erros else None), erros


def verificar_concentrada(caminho):
    if not os.path.isfile(caminho):
        return None, [f"arquivo nao encontrado: {caminho}"]

    erros = []
    qtd_barato = 0
    qtd_caro = 0
    viu_caro = False

    with open(caminho, encoding="utf-8") as arquivo:
        for indice, linha in enumerate(arquivo):
            texto = linha.strip()
            if not texto:
                erros.append(f"linha {indice + 1} vazia")
                break
            try:
                valor = int(texto)
            except ValueError:
                erros.append(f"linha {indice + 1} invalida: {texto}")
                break

            if valor == VALOR_BARATO:
                if viu_caro:
                    erros.append(
                        f"valor barato ({VALOR_BARATO}) apos valor caro na linha {indice + 1}"
                    )
                    break
                qtd_barato += 1
            elif valor == VALOR_CARO:
                viu_caro = True
                qtd_caro += 1
            else:
                erros.append(f"valor inesperado na linha {indice + 1}: {valor}")
                break

    total = qtd_barato + qtd_caro
    if not erros:
        if total == 0:
            erros.append("arquivo vazio")
        elif qtd_barato != qtd_caro:
            erros.append(f"metades desiguais: {qtd_barato} baratos e {qtd_caro} caros")

    return (total if not erros else None), erros


def validar_entradas(dir_entradas):
    resultados = []

    tam_intercalada, erros_intercalada = verificar_intercalada(
        os.path.join(dir_entradas, "intercalada.txt")
    )
    ok_inter = not erros_intercalada
    resultados.append(
        (
            "entradas_intercalada",
            f"valores alternados ({VALOR_BARATO} e {VALOR_CARO}), quantidade par",
            f"{tam_intercalada} elementos validos" if ok_inter else "; ".join(erros_intercalada),
            "OK" if ok_inter else "FALHOU",
        )
    )

    tam_concentrada, erros_concentrada = verificar_concentrada(
        os.path.join(dir_entradas, "concentrada.txt")
    )
    ok_conc = not erros_concentrada
    resultados.append(
        (
            "entradas_concentrada",
            f"primeira metade {VALOR_BARATO} e segunda metade {VALOR_CARO}",
            f"{tam_concentrada} elementos validos" if ok_conc else "; ".join(erros_concentrada),
            "OK" if ok_conc else "FALHOU",
        )
    )

    if ok_inter and ok_conc:
        mesmo_tam = tam_intercalada == tam_concentrada
        resultados.append(
            (
                "entradas_consistencia",
                "intercalada.txt e concentrada.txt com o mesmo tamanho par",
                f"ambos com {tam_intercalada} elementos"
                if mesmo_tam
                else f"tamanhos divergentes ({tam_intercalada} vs {tam_concentrada})",
                "OK" if mesmo_tam else "FALHOU",
            )
        )
    else:
        resultados.append(
            (
                "entradas_consistencia",
                "intercalada.txt e concentrada.txt com o mesmo tamanho par",
                "nao verificado devido a erro nos arquivos de entrada",
                "FALHOU",
            )
        )

    tamanhos_por_vetor = {
        "intercalada": tam_intercalada,
        "concentrada": tam_concentrada,
    }
    return tamanhos_por_vetor, resultados


def carregar_tempos(caminho_csv):
    if not os.path.isfile(caminho_csv):
        return False, [f"arquivo nao encontrado: {caminho_csv}"], []

    with open(caminho_csv, newline="", encoding="utf-8") as arquivo:
        linhas = list(csv.reader(arquivo))

    if not linhas:
        return False, ["arquivo vazio"], []
    if linhas[0] != CABECALHO_TEMPOS:
        return (
            False,
            [f"cabecalho invalido: {linhas[0]} (esperado {CABECALHO_TEMPOS})"],
            [],
        )
    if len(linhas) < 2:
        return False, ["sem linhas de dados"], []

    erros_estrutura = []
    linhas_validas = []

    for numero_linha, linha in enumerate(linhas[1:], start=2):
        if len(linha) != len(CABECALHO_TEMPOS):
            erros_estrutura.append(
                f"linha {numero_linha} tem {len(linha)} colunas "
                f"(esperado {len(CABECALHO_TEMPOS)}; verifique virgula extra em --limite-cpu)"
            )
            continue

        parte, vetor, limite_cpu, versao, threads_txt, schedule, chunk, rep_txt, tempo_txt, primos_txt = linha
        if versao not in ("seq", "omp"):
            erros_estrutura.append(f"linha {numero_linha}: versao invalida ({versao})")
            continue

        try:
            threads = int(threads_txt)
            rep = int(rep_txt)
            tempo_s = float(tempo_txt)
            primos = int(primos_txt)
        except ValueError:
            erros_estrutura.append(f"linha {numero_linha}: campo numerico invalido")
            continue

        if threads < 1 or rep < 1 or not math.isfinite(tempo_s) or tempo_s < 0 or primos < 0:
            erros_estrutura.append(f"linha {numero_linha}: valores fora do intervalo")
            continue

        linhas_validas.append(
            {
                "linha": numero_linha,
                "parte": parte,
                "vetor": vetor,
                "limite_cpu": limite_cpu,
                "versao": versao,
                "threads": threads,
                "schedule": schedule,
                "chunk": chunk,
                "repeticao": rep,
                "tempo_s": tempo_s,
                "primos": primos,
            }
        )

    return True, erros_estrutura, linhas_validas


def validar_primos_tempos(linhas_validas, erros_estrutura, tamanhos_por_vetor):
    if not linhas_validas:
        return (
            "tempos_primos",
            "execucoes paralelas com o mesmo total de primos da versao sequencial do mesmo vetor",
            "nenhuma linha valida para conferir",
            "FALHOU",
        )

    seq_por_vetor = defaultdict(list)
    omp_por_vetor = defaultdict(list)
    for item in linhas_validas:
        if item["versao"] == "seq":
            seq_por_vetor[item["vetor"]].append(item)
        else:
            omp_por_vetor[item["vetor"]].append(item)

    erros_primos = []
    if not seq_por_vetor:
        erros_primos.append("nenhuma execucao sequencial encontrada")
    if not omp_por_vetor:
        erros_primos.append("nenhuma execucao paralela (omp) encontrada")

    referencia_por_vetor = {}
    for vetor, itens in sorted(seq_por_vetor.items()):
        distintos = sorted({item["primos"] for item in itens})
        if len(distintos) > 1:
            erros_primos.append(f"vetor {vetor}: valores divergentes nas execucoes seq ({distintos})")

        tam_entrada = tamanhos_por_vetor.get(vetor)
        esperado_entrada = tam_entrada // 2 if tam_entrada is not None else None
        if esperado_entrada is not None:
            for item in itens:
                if item["primos"] != esperado_entrada:
                    erros_primos.append(
                        f"linha {item['linha']} ({vetor}): seq contou {item['primos']} primos "
                        f"(esperado {esperado_entrada})"
                    )
            referencia_por_vetor[vetor] = esperado_entrada
        else:
            referencia_por_vetor[vetor] = distintos[0]

    for vetor, itens in sorted(omp_por_vetor.items()):
        ref = referencia_por_vetor.get(vetor)
        if ref is None:
            tam_entrada = tamanhos_por_vetor.get(vetor)
            if tam_entrada is not None:
                ref = tam_entrada // 2
            else:
                erros_primos.append(
                    f"vetor {vetor}: sem execucao seq nem arquivo de entrada valido para referencia"
                )
                continue

        for item in itens:
            if item["primos"] != ref:
                erros_primos.append(
                    f"linha {item['linha']} ({vetor}): omp contou {item['primos']} primos (esperado {ref})"
                )

    total_seq = sum(len(v) for v in seq_por_vetor.values())
    total_omp = sum(len(v) for v in omp_por_vetor.values())
    ok = not erros_primos
    if ok:
        obtido = f"{total_seq} seq e {total_omp} omp conferem por vetor"
        if erros_estrutura:
            obtido += f" ({len(erros_estrutura)} linha(s) ignorada(s) por falha de estrutura)"
    else:
        obtido = " | ".join(erros_primos[:5])

    return (
        "tempos_primos",
        "todas as execucoes omp com o mesmo total de primos que a referencia do respectivo vetor",
        obtido,
        "OK" if ok else "FALHOU",
    )


def conferir_matriz(nome, esperado_txt, contagem_obtida, esperado_por_config):
    faltando = []
    divergentes = []
    extras = []

    for config, qtd_esperada in sorted(esperado_por_config.items()):
        qtd_obtida = contagem_obtida.get(config, 0)
        if qtd_obtida == 0:
            faltando.append(f"{config} (0/{qtd_esperada})")
        elif qtd_obtida != qtd_esperada:
            divergentes.append(f"{config} ({qtd_obtida}/{qtd_esperada})")

    for config, qtd_obtida in sorted(contagem_obtida.items()):
        if config not in esperado_por_config:
            extras.append(f"{config} ({qtd_obtida}x)")

    erros = []
    if faltando:
        erros.append(f"faltando: {', '.join(faltando[:3])}")
    if divergentes:
        erros.append(f"repeticoes incorretas: {', '.join(divergentes[:3])}")
    if extras:
        erros.append(f"inesperadas: {', '.join(extras[:3])}")

    total_esperado = sum(esperado_por_config.values())
    total_obtido = sum(contagem_obtida.values())
    ok = not erros
    obtido = (
        f"{len(esperado_por_config)} configuracoes, {total_obtido} execucoes"
        if ok
        else f"{total_obtido}/{total_esperado} execucoes; " + " | ".join(erros)
    )
    return nome, esperado_txt, obtido, "OK" if ok else "FALHOU"


def validar_completude_tempos(linhas_validas, repeticoes):
    por_parte = defaultdict(Counter)
    for item in linhas_validas:
        chave = (
            item["vetor"],
            item["limite_cpu"],
            item["versao"],
            item["threads"],
            item["schedule"],
            item["chunk"],
        )
        por_parte[item["parte"]][chave] += 1

    esperado_a = {}
    for limite in ("1", "2", "4"):
        esperado_a[("intercalada", limite, "seq", 1, "none", "none")] = repeticoes
        for threads in (1, 2, 4, 8):
            esperado_a[("intercalada", limite, "omp", threads, "static", "padrao")] = repeticoes

    esperado_b = {}
    esperado_b_instr = {}
    for vetor in VETORES_OFICIAIS:
        for schedule, chunk in PARES_PARTE_B:
            cfg = (vetor, "2", "omp", 4, schedule, chunk)
            esperado_b[cfg] = repeticoes
            esperado_b_instr[cfg] = 1

    esperado_c = {}
    for limite in ("2", "cpuset-0-1"):
        for threads in (2, 4):
            esperado_c[("intercalada", limite, "omp", threads, "static", "padrao")] = repeticoes

    return [
        conferir_matriz(
            "experimentos_parte_a",
            f"15 configuracoes da Parte A x {repeticoes} repeticoes ({15 * repeticoes} execucoes)",
            por_parte["A"],
            esperado_a,
        ),
        conferir_matriz(
            "experimentos_parte_b",
            f"14 configuracoes da Parte B x {repeticoes} repeticoes ({14 * repeticoes} execucoes)",
            por_parte["B"],
            esperado_b,
        ),
        conferir_matriz(
            "experimentos_parte_b_instr",
            "14 configuracoes da Parte B instrumentada x 1 execucao (14 execucoes)",
            por_parte["B_instr"],
            esperado_b_instr,
        ),
        conferir_matriz(
            "experimentos_parte_c",
            f"4 configuracoes da Parte C x {repeticoes} repeticoes ({4 * repeticoes} execucoes)",
            por_parte["C"],
            esperado_c,
        ),
    ]


def carregar_threads(caminho_csv):
    if not os.path.isfile(caminho_csv):
        return False, [f"arquivo nao encontrado: {caminho_csv}"], []

    with open(caminho_csv, newline="", encoding="utf-8") as arquivo:
        linhas = list(csv.reader(arquivo))

    if not linhas:
        return False, ["arquivo vazio"], []
    if linhas[0] != CABECALHO_THREADS:
        return (
            False,
            [f"cabecalho invalido: {linhas[0]} (esperado {CABECALHO_THREADS})"],
            [],
        )
    if len(linhas) < 2:
        return False, ["sem linhas de dados"], []

    erros_estrutura = []
    linhas_validas = []

    for numero_linha, linha in enumerate(linhas[1:], start=2):
        if len(linha) != len(CABECALHO_THREADS):
            erros_estrutura.append(
                f"linha {numero_linha} tem {len(linha)} colunas (esperado {len(CABECALHO_THREADS)})"
            )
            continue

        vetor, schedule, chunk, thread_txt, iters_txt, tempo_txt = linha
        try:
            thread_id = int(thread_txt)
            iteracoes = int(iters_txt)
            tempo_s = float(tempo_txt)
        except ValueError:
            erros_estrutura.append(f"linha {numero_linha}: campo numerico invalido")
            continue

        if thread_id < 0 or iteracoes < 0 or not math.isfinite(tempo_s) or tempo_s < 0:
            erros_estrutura.append(f"linha {numero_linha}: valores negativos ou invalidos")
            continue

        linhas_validas.append(
            {
                "linha": numero_linha,
                "vetor": vetor,
                "schedule": schedule,
                "chunk": chunk,
                "thread": thread_id,
                "iteracoes": iteracoes,
                "tempo_s": tempo_s,
            }
        )

    return True, erros_estrutura, linhas_validas


def agrupar_rodadas(linhas_validas):
    rodadas = []
    rodada_atual = []
    chave_atual = None

    for item in linhas_validas:
        chave = (item["vetor"], item["schedule"], item["chunk"])
        if rodada_atual and (chave != chave_atual or item["thread"] == 0):
            rodadas.append((chave_atual, rodada_atual))
            rodada_atual = []

        chave_atual = chave
        rodada_atual.append(item)

    if rodada_atual:
        rodadas.append((chave_atual, rodada_atual))

    return rodadas


def validar_iteracoes_threads(rodadas, erros_estrutura, tamanhos_por_vetor):
    if not rodadas:
        return (
            "threads_iteracoes",
            "IDs completos 0..N-1 e soma das iteracoes igual ao tamanho do respectivo vetor",
            "nenhuma rodada valida para conferir",
            "FALHOU",
        )

    erros_iters = []
    for indice, (chave, itens) in enumerate(rodadas, start=1):
        vetor, schedule, chunk = chave
        ids = sorted(item["thread"] for item in itens)
        soma_iters = sum(item["iteracoes"] for item in itens)

        if ids != list(range(len(itens))):
            erros_iters.append(f"rodada {indice} ({vetor}, {schedule}, {chunk}): IDs {ids}")

        tam_vetor = tamanhos_por_vetor.get(vetor)
        if tam_vetor is None:
            erros_iters.append(
                f"rodada {indice} ({vetor}, {schedule}, {chunk}): tamanho da entrada desconhecido"
            )
        elif soma_iters != tam_vetor:
            erros_iters.append(
                f"rodada {indice} ({vetor}, {schedule}, {chunk}): "
                f"soma das iteracoes={soma_iters}, esperado {tam_vetor}"
            )

    ok = not erros_iters
    if ok:
        obtido = f"{len(rodadas)} rodadas instrumentadas conferem"
        if erros_estrutura:
            obtido += f" ({len(erros_estrutura)} linha(s) ignorada(s) por falha de estrutura)"
    else:
        obtido = " | ".join(erros_iters[:5])

    return (
        "threads_iteracoes",
        "IDs completos 0..N-1 e soma das iteracoes igual ao tamanho do respectivo vetor",
        obtido,
        "OK" if ok else "FALHOU",
    )


def validar_completude_threads(rodadas):
    esperado_por_config = {}
    for vetor in VETORES_OFICIAIS:
        for schedule, chunk in PARES_PARTE_B:
            esperado_por_config[(vetor, schedule, chunk)] = 1

    contagem = Counter()
    erros_threads = []
    for indice, (chave, itens) in enumerate(rodadas, start=1):
        contagem[chave] += 1
        ids = sorted(item["thread"] for item in itens)
        if ids != [0, 1, 2, 3]:
            vetor, schedule, chunk = chave
            erros_threads.append(
                f"rodada {indice} ({vetor}, {schedule}, {chunk}): esperado 4 threads [0..3], obtido {ids}"
            )

    _, _, obtido_matriz, status_matriz = conferir_matriz(
        "threads_completude",
        "14 rodadas instrumentadas (2 vetores x 7 configuracoes) com 4 threads cada",
        contagem,
        esperado_por_config,
    )

    if status_matriz == "OK" and not erros_threads:
        return (
            "threads_completude",
            "14 rodadas instrumentadas (2 vetores x 7 configuracoes) com 4 threads cada",
            "14 rodadas com 4 threads cada",
            "OK",
        )

    mensagens = []
    if status_matriz != "OK":
        mensagens.append(obtido_matriz)
    if erros_threads:
        mensagens.append(" | ".join(erros_threads[:3]))

    return (
        "threads_completude",
        "14 rodadas instrumentadas (2 vetores x 7 configuracoes) com 4 threads cada",
        "; ".join(mensagens),
        "FALHOU",
    )


def salvar_resumo(caminho_saida, registros):
    pasta = os.path.dirname(os.path.abspath(caminho_saida))
    os.makedirs(pasta, exist_ok=True)
    with open(caminho_saida, "w", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        escritor.writerow(["verificacao", "esperado", "obtido", "status"])
        escritor.writerows(registros)


def main():
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    parser = argparse.ArgumentParser(
        description="Valida as entradas, resultados e completude dos experimentos."
    )
    parser.add_argument(
        "--entradas",
        default=os.path.join(raiz, "entradas"),
        help="Diretorio com intercalada.txt e concentrada.txt (padrao: entradas/)",
    )
    parser.add_argument(
        "--resultados",
        default=os.path.join(raiz, "resultados"),
        help="Diretorio com tempos.csv e threads.csv (padrao: resultados/)",
    )
    parser.add_argument(
        "--saida",
        default=os.path.join(raiz, "resultados", "validacao_resultados.csv"),
        help="Arquivo CSV com o resumo da validacao (padrao: resultados/validacao_resultados.csv)",
    )
    parser.add_argument(
        "--apenas-entradas",
        action="store_true",
        help="Valida somente os arquivos em entradas/ sem exigir os CSVs de resultados",
    )
    parser.add_argument(
        "--parcial",
        action="store_true",
        help="Valida estrutura, primos e iteracoes sem exigir a matriz completa dos experimentos",
    )
    parser.add_argument(
        "--repeticoes",
        type=int,
        default=5,
        help="Repeticoes esperadas por configuracao nas Partes A, B e C (padrao: 5)",
    )
    args = parser.parse_args()

    if args.repeticoes < 1:
        sys.exit("ERRO: --repeticoes deve ser maior ou igual a 1.")

    tamanhos_por_vetor, registros = validar_entradas(args.entradas)

    if not args.apenas_entradas:
        caminho_tempos = os.path.join(args.resultados, "tempos.csv")
        cab_tempos_ok, erros_est_tempos, linhas_tempos = carregar_tempos(caminho_tempos)

        registros.append(
            (
                "tempos_estrutura",
                "cabecalho exato e 10 colunas validas em todas as linhas",
                f"{len(linhas_tempos)} linhas validas"
                if cab_tempos_ok and not erros_est_tempos
                else " | ".join(erros_est_tempos[:5]),
                "OK" if cab_tempos_ok and not erros_est_tempos else "FALHOU",
            )
        )

        if cab_tempos_ok:
            registros.append(
                validar_primos_tempos(linhas_tempos, erros_est_tempos, tamanhos_por_vetor)
            )
            if not args.parcial:
                registros.extend(validar_completude_tempos(linhas_tempos, args.repeticoes))
        else:
            registros.append(
                (
                    "tempos_primos",
                    "todas as execucoes omp com o mesmo total de primos que a referencia do respectivo vetor",
                    f"nao verificado: {erros_est_tempos[0]}",
                    "FALHOU",
                )
            )
            if not args.parcial:
                for nome, esp in (
                    ("experimentos_parte_a", f"15 configuracoes x {args.repeticoes} repeticoes"),
                    ("experimentos_parte_b", f"14 configuracoes x {args.repeticoes} repeticoes"),
                    ("experimentos_parte_b_instr", "14 configuracoes x 1 execucao"),
                    ("experimentos_parte_c", f"4 configuracoes x {args.repeticoes} repeticoes"),
                ):
                    registros.append(
                        (nome, esp, f"nao verificado: {erros_est_tempos[0]}", "FALHOU")
                    )

        caminho_threads = os.path.join(args.resultados, "threads.csv")
        cab_threads_ok, erros_est_threads, linhas_threads = carregar_threads(caminho_threads)

        registros.append(
            (
                "threads_estrutura",
                "cabecalho exato e 6 colunas validas em todas as linhas",
                f"{len(linhas_threads)} linhas validas"
                if cab_threads_ok and not erros_est_threads
                else " | ".join(erros_est_threads[:5]),
                "OK" if cab_threads_ok and not erros_est_threads else "FALHOU",
            )
        )

        if cab_threads_ok:
            rodadas = agrupar_rodadas(linhas_threads)
            registros.append(
                validar_iteracoes_threads(rodadas, erros_est_threads, tamanhos_por_vetor)
            )
            if not args.parcial:
                registros.append(validar_completude_threads(rodadas))
        else:
            registros.append(
                (
                    "threads_iteracoes",
                    "IDs completos 0..N-1 e soma das iteracoes igual ao tamanho do respectivo vetor",
                    f"nao verificado: {erros_est_threads[0]}",
                    "FALHOU",
                )
            )
            if not args.parcial:
                registros.append(
                    (
                        "threads_completude",
                        "14 rodadas instrumentadas (2 vetores x 7 configuracoes) com 4 threads cada",
                        f"nao verificado: {erros_est_threads[0]}",
                        "FALHOU",
                    )
                )

    salvar_resumo(args.saida, registros)

    falhas = 0
    for verificacao, _, obtido, status in registros:
        print(f"[{status}] {verificacao}: {obtido}")
        if status != "OK":
            falhas += 1

    total = len(registros)
    print(f"\n{total - falhas}/{total} verificacoes passaram. Resumo: {args.saida}")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
