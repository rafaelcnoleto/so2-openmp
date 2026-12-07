"""Gera figuras PNG e tabelas CSV a partir das medições do projeto SO2/OpenMP.

Na raiz do repositório:
  python -m pip install matplotlib
  python caminho/para/analisar_openmp.py --resultados resultados --saida analise
"""

import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path
import re
from statistics import mean, stdev

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter


CAMPOS = ("parte", "vetor", "limite_cpu", "versao", "threads", "schedule", "chunk")
IDENTIFICADOR = (*CAMPOS, "repeticao")
VETORES = ("intercalada", "concentrada")
LIMITES_A = ("1", "2", "4")
LIMITES_C = ("2", "cpuset-0-1")
POLITICAS = (
    ("static", "padrao"), ("static", "1"), ("static", "1000"),
    ("dynamic", "1"), ("dynamic", "1000"), ("guided", "1"), ("guided", "1000"),
)
CORES = ("#1757a3", "#00766e", "#9a4422", "#7443a0")
MARCADORES = ("o", "s", "^", "D")
LEGENDA_C = ("--cpus=2", "--cpuset-cpus=0,1")
ROTULOS_B = [f"{s} · {c.replace('padrao', 'padrão')}" for s, c in POLITICAS]
REPETICOES = set("12345")


def ler(pasta, nome):
    with (pasta / nome).open(encoding="utf-8-sig", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def gravar(pasta, nome, campos, linhas):
    with (pasta / nome).open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(campos)
        for linha in linhas:
            escritor.writerow(f"{v:.9f}" if isinstance(v, float) else v for v in linha)


def chave(linha, campos=CAMPOS):
    return tuple(linha[campo] for campo in campos)


def indexar(linhas, campos=CAMPOS):
    grupos = defaultdict(list)
    for linha in linhas:
        grupos[chave(linha, campos)].append(linha)
    return grupos


def chave_a(limite, threads):
    if threads == "seq":
        return ("A", "intercalada", limite, "seq", "1", "none", "none")
    return ("A", "intercalada", limite, "omp", str(threads), "static", "padrao")


def chave_b(vetor, politica):
    return ("B", vetor, "2", "omp", "4", *politica)


def chave_c(limite, threads):
    return ("C", "intercalada", limite, "omp", str(threads), "static", "padrao")


def resumo(valores):
    return (mean(valores), stdev(valores) if len(valores) > 1 else None) if valores else (None, None)


def tempos_oficiais(tempos, saida):
    esperadas = [
        chave_a(limite, n) for limite in LIMITES_A for n in ("seq", 1, 2, 4, 8)
    ] + [
        chave_b(vetor, politica) for vetor in VETORES for politica in POLITICAS
    ] + [
        chave_c(limite, n) for limite in LIMITES_C for n in (2, 4)
    ]
    grupos = indexar([linha for linha in tempos if linha["parte"] in ("A", "B", "C")])
    if set(grupos) != set(esperadas):
        raise ValueError(f"Matriz oficial divergente. Faltam {set(esperadas) - set(grupos)}. Sobram {set(grupos) - set(esperadas)}.")
    tempos_por_rep = {}
    estatisticas = {}
    linhas = []
    for config in esperadas:
        grupo = grupos[config]
        por_rep = {linha["repeticao"]: float(linha["tempo_s"]) for linha in grupo}
        if len(grupo) != 5 or set(por_rep) != REPETICOES or min(por_rep.values()) <= 0:
            raise ValueError(f"São esperados cinco tempos positivos, repetições de 1 a 5, em {config}.")
        tempos_por_rep[config] = por_rep
        estatisticas[config] = resumo(list(por_rep.values()))
        primos = resumo([int(linha["primos"]) for linha in grupo])
        linhas.append((*config, len(grupo), *estatisticas[config], *primos))
    gravar(saida, "tempos_resumo.csv", (
        *CAMPOS, "n", "tempo_media_s", "tempo_dp_amostral_s", "primos_media", "primos_dp_amostral",
    ), linhas)

    speedups = {}
    linhas = []
    pares = [
        (chave_a(limite, n), chave_a(limite, "seq"))
        for limite in LIMITES_A for n in (1, 2, 4, 8)
    ] + [
        (chave_b("intercalada", politica), chave_a("2", "seq")) for politica in POLITICAS
    ]
    for config, referencia in pares:
        seq = tempos_por_rep[referencia]
        omp = tempos_por_rep[config]
        razoes = [seq[rep] / omp[rep] for rep in sorted(REPETICOES)]
        speedups[config] = resumo(razoes)
        linhas.append((*config, referencia[0], len(razoes), *razoes, *speedups[config]))
    gravar(saida, "speedup_resumo.csv", (
        *CAMPOS, "parte_referencia_seq", "n_pares",
        *(f"speedup_rep_{rep}" for rep in sorted(REPETICOES)), "speedup_media", "speedup_dp_amostral",
    ), linhas)
    return estatisticas, speedups


def juntar_instrumentacao(tempos, threads, saida):
    campos_juncao = ("vetor", "schedule", "chunk")
    rodadas = indexar([row for row in tempos if row["parte"] == "B_instr"], campos_juncao)
    observacoes = indexar(threads, campos_juncao)
    esperadas = {(vetor, *politica) for vetor in VETORES for politica in POLITICAS}
    if set(rodadas) != esperadas or set(observacoes) != esperadas:
        raise ValueError("Configurações de B_instr e threads.csv não correspondem à Parte B.")
    linhas = []
    por_rodada = []
    for vetor in VETORES:
        for politica in POLITICAS:
            config = (vetor, *politica)
            registros = rodadas[config]
            if len(registros) != 1:
                raise ValueError(f"threads.csv não tem identificador para distinguir rodadas de {config}.")
            rodada = registros[0]
            observacoes[config].sort(key=lambda linha: int(linha["thread"]))
            grupo = observacoes[config]
            if [int(linha["thread"]) for linha in grupo] != list(range(int(rodada["threads"]))):
                raise ValueError(f"IDs de thread incompletos ou repetidos em {config}.")
            iteracoes = [int(linha["iteracoes"]) for linha in grupo]
            tempos_thread = [float(linha["tempo_s"]) for linha in grupo]
            prefixo = (*chave(rodada, IDENTIFICADOR), float(rodada["tempo_s"]))
            linhas.extend((*prefixo, linha["thread"], i, t)
                          for linha, i, t in zip(grupo, iteracoes, tempos_thread))
            por_rodada.append((
                *prefixo, 1, len(grupo), sum(iteracoes), *resumo(iteracoes),
                *resumo(tempos_thread), min(tempos_thread), max(tempos_thread),
                max(tempos_thread) - min(tempos_thread),
            ))
    gravar(saida, "threads_por_rodada.csv", (
        *IDENTIFICADOR, "tempo_global_instrumentado_s", "thread", "iteracoes", "tempo_thread_s",
    ), linhas)
    gravar(saida, "threads_resumo.csv", (
        *IDENTIFICADOR, "tempo_global_instrumentado_s", "n_rodadas", "n_threads", "iteracoes_total",
        "iteracoes_media_entre_threads", "iteracoes_dp_amostral_entre_threads",
        "tempo_media_entre_threads_s", "tempo_dp_amostral_entre_threads_s",
        "tempo_min_thread_s", "tempo_max_thread_s", "tempo_amplitude_threads_s",
    ), por_rodada)
    return observacoes


def memoria_mib(texto):
    uso = texto.split("/", maxsplit=1)[0].strip()
    valor, unidade = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([A-Za-z]+)", uso).groups()
    fatores = {"B": 1, "KiB": 2**10, "MiB": 2**20, "GiB": 2**30,
               "TiB": 2**40, "kB": 10**3, "KB": 10**3, "MB": 10**6, "GB": 10**9}
    return float(valor) * fatores[unidade] / 2**20


def resumir_docker(tempos, inspect, stats, saida):
    id_execucao = ("execucao", "container")
    inspecao = {chave(linha, id_execucao): linha for linha in inspect}
    oficial_e_instr = {chave(linha, IDENTIFICADOR) for linha in tempos}
    amostras = defaultdict(list)
    for linha in stats:
        execucao = chave(linha, id_execucao)
        if execucao not in inspecao or chave(linha, IDENTIFICADOR) != chave(inspecao[execucao], IDENTIFICADOR):
            raise ValueError(f"Amostra Docker divergente da inspeção em {execucao}.")
        amostras[execucao].append((
            float(linha["instante_s"]), float(linha["cpu_perc"].removesuffix("%")),
            memoria_mib(linha["mem_uso"]),
        ))
    grupos = defaultdict(list)
    contagens = Counter()
    linhas = []
    for execucao, linha in inspecao.items():
        if chave(linha, IDENTIFICADOR) not in oficial_e_instr:
            continue
        perfil = (linha["limite_cpu"], linha["nano_cpus"], linha["cpuset_cpus"])
        contagens[perfil] += 1
        pontos = sorted(amostras[execucao])
        cpu = [p[1] for p in pontos]
        mem = [p[2] for p in pontos]
        linha_saida = (
            *execucao, *chave(linha, IDENTIFICADOR), perfil[1], perfil[2], len(pontos),
            *resumo(cpu), max(cpu, default=None), *resumo(mem), max(mem, default=None),
        )
        linhas.append(linha_saida)
        grupos[chave(linha)].append((len(pontos), mean(cpu) if cpu else None, mean(mem) if mem else None))
    gravar(saida, "docker_por_execucao.csv", (
        *id_execucao, *IDENTIFICADOR, "nano_cpus", "cpuset_cpus", "n_amostras",
        "cpu_media_pct", "cpu_dp_amostral_temporal_pct", "cpu_max_amostrado_pct",
        "mem_media_mib", "mem_dp_amostral_temporal_mib", "mem_max_amostrada_mib",
    ), linhas)
    esperadas = Counter(chave(linha) for linha in tempos)
    linhas = []
    for config, total in sorted(esperadas.items()):
        grupo = grupos[config]
        com_amostras = [registro for registro in grupo if registro[0]]
        linhas.append((
            *config, total, len(grupo), len(com_amostras), sum(n for n, _, _ in grupo),
            *resumo([cpu for _, cpu, _ in com_amostras]), *resumo([mem for _, _, mem in com_amostras]),
        ))
    gravar(saida, "docker_resumo.csv", (
        *CAMPOS, "n_execucoes", "n_inspecoes", "n_execucoes_com_amostras", "n_amostras",
        "cpu_media_entre_execucoes_pct", "cpu_dp_amostral_entre_execucoes_pct",
        "mem_media_entre_execucoes_mib", "mem_dp_amostral_entre_execucoes_mib",
    ), linhas)
    gravar(saida, "docker_limites.csv", (
        "limite_cpu", "nano_cpus", "cpuset_cpus", "n_inspecoes",
    ), [(*perfil, total) for perfil, total in sorted(contagens.items())])
    return amostras


def configurar_figuras():
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "text.color": "black",
        "axes.labelcolor": "black", "axes.titlecolor": "black", "axes.edgecolor": "#444444",
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
        "xtick.color": "black", "ytick.color": "black", "legend.frameon": False,
        "grid.color": "#dddddd", "grid.linewidth": 0.7, "savefig.facecolor": "white",
        "axes.titlesize": 11, "axes.titleweight": "bold",
    })


# Tons de cinza e um azul: os gráficos devem ler bem impressos em preto e branco.
CINZAS = ("#1f4e79", "#7f7f7f", "#bfbfbf", "#404040")


def decimal(valor, _):
    return f"{valor:g}".replace(".", ",")


def salvar(fig, pasta, nome):
    fig.savefig(pasta / f"{nome}.png", dpi=200, bbox_inches="tight", pad_inches=0.1)
    plt.close(fig)


def figura_a(tempos, speedups, pasta):
    """Parte A: curva de speedup por número de threads, uma linha por limite de CPU."""
    fig, ax = plt.subplots(figsize=(6.2, 3.6), layout="constrained")
    ts = [1, 2, 4, 8]
    estilos = ("o-", "s-", "^-")
    for i, lim in enumerate(LIMITES_A):
        media = [speedups[chave_a(lim, t)][0] for t in ts]
        ax.plot(range(4), media, estilos[i], color=CINZAS[i], label=f"--cpus={lim}")
    ax.set(xticks=range(4), xticklabels=ts, xlabel="Threads", ylabel="Speedup", ylim=(0, 4))
    ax.yaxis.set_major_formatter(FuncFormatter(decimal))
    ax.legend(loc="upper left")
    ax.grid(axis="y")
    salvar(fig, pasta, "01_parte_a_tempo_speedup")


def figura_b(tempos, pasta):
    """Parte B: tempo de cada configuração, agrupado por vetor."""
    fig, ax = plt.subplots(figsize=(7.2, 3.4), layout="constrained")
    rotulos = [f"{s}\n{c.replace('padrao', 'padrão')}" for s, c in POLITICAS]
    for i, vetor in enumerate(VETORES):
        medias = [tempos[chave_b(vetor, p)][0] for p in POLITICAS]
        ax.bar([k + (i - .5) * .38 for k in range(7)], medias, width=.36,
               color=CINZAS[i], label=vetor.capitalize())
    ax.set(xticks=range(7), ylabel="Tempo (s)", ylim=(0, 2.2))
    ax.set_xticklabels(rotulos, fontsize=8.5)
    ax.yaxis.set_major_formatter(FuncFormatter(decimal))
    fig.legend(loc="outside upper center", ncol=2)
    ax.grid(axis="y")
    salvar(fig, pasta, "02_parte_b_tempo")


def figura_threads(observacoes, pasta):
    """Parte B instrumentada: iterações e tempo de cada thread em cada configuração."""
    fig, axes = plt.subplots(2, 2, figsize=(8.6, 5.4), layout="constrained", sharex=True)
    rotulos = [f"{s}\n{c.replace('padrao', 'padrão')}" for s, c in POLITICAS]
    for i, vetor in enumerate(VETORES):
        for j, (campo, titulo) in enumerate((("iteracoes", "iterações (mil)"), ("tempo_s", "tempo (s)"))):
            ax = axes[j, i]
            for tid in range(4):
                valores = [float(observacoes[(vetor, *p)][tid][campo]) for p in POLITICAS]
                if campo == "iteracoes":
                    valores = [v / 1000 for v in valores]
                ax.bar([k + (tid - 1.5) * .2 for k in range(7)], valores, width=.19,
                       color=CINZAS[tid], label=f"T{tid}")
            ax.set_title(f"{vetor.capitalize()}: {titulo}", loc="left")
            ax.set_xticks(range(7))
            ax.set_xticklabels(rotulos, fontsize=7.5)
            ax.yaxis.set_major_formatter(FuncFormatter(decimal))
            ax.grid(axis="y")
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="outside upper center", ncol=4)
    salvar(fig, pasta, "03_parte_b_instrumentada")


def figura_c(tempos, pasta):
    """Parte C: --cpus=2 contra --cpuset-cpus=0,1, com 2 e 4 threads."""
    fig, ax = plt.subplots(figsize=(5.2, 3.2), layout="constrained")
    for i, (lim, nome) in enumerate(zip(LIMITES_C, LEGENDA_C)):
        medias = [tempos[chave_c(lim, n)][0] for n in (2, 4)]
        barras = ax.bar([k + (i - .5) * .36 for k in range(2)], medias, width=.34,
                        color=CINZAS[i], label=nome)
        ax.bar_label(barras, labels=[f"{m:.2f}".replace(".", ",") for m in medias], fontsize=8.5)
    ax.set(xticks=range(2), xticklabels=["2 threads", "4 threads"], ylabel="Tempo (s)", ylim=(0, 2.4))
    ax.yaxis.set_major_formatter(FuncFormatter(decimal))
    fig.legend(loc="outside upper center", ncol=2)
    ax.grid(axis="y")
    salvar(fig, pasta, "04_parte_c_tempo")


def figura_docker(inspect, amostras, pasta):
    """docker stats da Parte A: CPU média por execução, por threads e limite."""
    por_config = defaultdict(list)
    for r in inspect:
        pontos = amostras.get(chave(r, ("execucao", "container")), [])
        if pontos and r["parte"] == "A":
            por_config[chave(r)].append(mean(p[1] for p in pontos))
    fig, ax = plt.subplots(figsize=(6.2, 3.4), layout="constrained")
    ts = ("seq", 1, 2, 4, 8)
    estilos = ("o-", "s-", "^-")
    for i, lim in enumerate(LIMITES_A):
        medias = [mean(por_config[chave_a(lim, t)]) for t in ts]
        ax.plot(range(5), medias, estilos[i], color=CINZAS[i], label=f"--cpus={lim}")
    ax.set(xticks=range(5), xticklabels=["Seq.", "1", "2", "4", "8"], xlabel="Threads",
           ylabel="CPU no docker stats (%)", ylim=(0, 350))
    ax.legend(loc="upper left")
    ax.grid(axis="y")
    salvar(fig, pasta, "05_docker_cpu_por_limite")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--resultados", type=Path, default=Path("resultados"))
    parser.add_argument("--saida", type=Path, default=Path("analise"))
    args = parser.parse_args()
    args.saida.mkdir(parents=True, exist_ok=True)
    figuras = args.saida / "graficos"
    tabelas = args.saida / "tabelas"
    figuras.mkdir(exist_ok=True)
    tabelas.mkdir(exist_ok=True)
    tempos = ler(args.resultados, "tempos.csv")
    threads = ler(args.resultados, "threads.csv")
    inspect = ler(args.resultados, "docker_inspect.csv")
    stats = ler(args.resultados, "docker_stats.csv")
    oficiais, speedups = tempos_oficiais(tempos, tabelas)
    observacoes = juntar_instrumentacao(tempos, threads, tabelas)
    amostras = resumir_docker(tempos, inspect, stats, tabelas)
    configurar_figuras()
    figura_a(oficiais, speedups, figuras)
    figura_b(oficiais, figuras)
    figura_threads(observacoes, figuras)
    figura_c(oficiais, figuras)
    figura_docker(inspect, amostras, figuras)
    print(f"{len(oficiais)} configurações oficiais, {len(observacoes)} rodadas instrumentadas, "
          f"{len(inspect)} inspeções Docker e {len(stats)} amostras de telemetria.")
    print(f"Figuras e tabelas em {args.saida.resolve()}")


if __name__ == "__main__":
    main()


