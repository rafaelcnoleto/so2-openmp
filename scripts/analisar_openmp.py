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
        "font.family": "DejaVu Sans", "font.size": 10, "text.color": "#18283b",
        "axes.labelcolor": "#18283b", "axes.titlecolor": "#18283b", "axes.spines.top": False,
        "axes.spines.right": False, "axes.edgecolor": "#98a5b5", "axes.axisbelow": True,
        "xtick.color": "#34465a", "ytick.color": "#34465a", "legend.frameon": False,
        "grid.color": "#dce3ea", "grid.linewidth": 0.8, "savefig.facecolor": "white",
    })


def decimal(valor, _):
    return f"{valor:g}".replace(".", ",")


def salvar(fig, pasta, nome):
    fig.savefig(pasta / f"{nome}.png", dpi=240, bbox_inches="tight", pad_inches=0.14)
    plt.close(fig)


def pt(x, d):
    return f"{x:.{d}f}".replace(".", ",")


def figura_a(tempos, speedups, pasta):
    # Curva de speedup em função do número de threads, uma série por limite de CPU
    # no mesmo eixo (tracejado = speedup ideal min(threads, cpus)).
    fig, (sp, ax) = plt.subplots(1, 2, figsize=(10.5, 4.2), layout="constrained",
                                 gridspec_kw={"width_ratios": [1, 1.3]})
    cores = ("#225b85", "#008071", "#ac5829")
    ts = [1, 2, 4, 8]
    for i, lim in enumerate(LIMITES_A):
        media, dp = zip(*(speedups[chave_a(lim, t)] for t in ts))
        sp.plot(range(4), [min(t, int(lim)) for t in ts], "--", color=cores[i], alpha=.5, lw=1.2)
        sp.errorbar(range(4), media, yerr=dp, fmt="o-", color=cores[i], capsize=3,
                    label=f"--cpus={lim}")
        valores = [tempos[chave_a(lim, t)] for t in ("seq", 1, 2, 4, 8)]
        medias, dps = zip(*valores)
        ax.bar([j + (i - 1) * .25 for j in range(5)], medias, width=.23, yerr=dps,
               capsize=2, color=cores[i], label=f"--cpus={lim}")
    sp.set(xticks=range(4), xticklabels=ts, xlabel="Threads", ylabel="Speedup (×)",
           ylim=(0, 4.4), title="Speedup (tracejado: ideal)")
    sp.legend(loc="upper left", fontsize=8)
    sp.grid(axis="y")
    ax.set(xticks=range(5), xticklabels=["Seq.", "1", "2", "4", "8"], xlabel="Threads",
           ylabel="Tempo médio do laço (s)", title="Tempo")
    ax.legend(ncol=3, loc="upper left", fontsize=8)
    ax.grid(axis="y")
    salvar(fig, pasta, "01_parte_a_tempo_speedup")


def figura_b(tempos, pasta):
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.55), sharex=True, layout="constrained")
    for ax, vetor in zip(axes, VETORES):
        valores = [tempos[chave_b(vetor, p)] for p in POLITICAS]
        medias, desvios = zip(*valores)
        cores = ["#006859" if t == min(medias) else "#96b4cb" for t in medias]
        ax.barh(range(7), medias, xerr=desvios, color=cores, height=.62, capsize=2)
        ax.set(yticks=range(7), yticklabels=ROTULOS_B, xlabel="Tempo médio (s)")
        ax.set_title(vetor.capitalize(), loc="left", fontweight="bold")
        ax.invert_yaxis()
        ax.grid(axis="x")
        ax.tick_params(axis="y", labelsize=9, length=0)
        ax.xaxis.set_major_formatter(FuncFormatter(decimal))
    salvar(fig, pasta, "02_parte_b_tempo")


def figura_threads(observacoes, pasta):
    fig, axes = plt.subplots(2,2,figsize=(10,6),layout="constrained",sharex="col",sharey="col")
    cores = ("#205783","#009182","#c27730","#7a5292")
    for i,vetor in enumerate(VETORES):
        for j,(campo,unidade) in enumerate((("tempo_s","Tempo por thread (s)"),("iteracoes","Iterações por thread (mil)"))):
            ax=axes[i,j]
            for tid in range(4):
                valores=[float(observacoes[(vetor,*p)][tid][campo]) for p in POLITICAS]
                if campo=="iteracoes":
                    valores=[v/1000 for v in valores]
                ax.barh([k+(tid-1.5)*.20 for k in range(7)],valores,height=.18,color=cores[tid],label=f"T{tid}")
            ax.set(yticks=range(7),yticklabels=ROTULOS_B,xlabel=unidade,title=vetor.capitalize())
            ax.grid(axis="x")
            ax.tick_params(labelsize=9)
    for j in range(2):
        axes[0,j].invert_yaxis()
    fig.legend(*axes[0,0].get_legend_handles_labels(),loc="outside upper center",ncol=4)
    salvar(fig,pasta,"03_parte_b_instrumentada")


def figura_c(tempos, pasta):
    fig, ax = plt.subplots(figsize=(8, 3.25), layout="constrained")
    configs = [(n, lim) for n in (2, 4) for lim in LIMITES_C]
    pares = [tempos[chave_c(lim, n)] for n, lim in configs]
    medias, desvios = zip(*pares)
    cores = ["#235c89", "#087766"] * 2
    ax.barh(range(4), medias, xerr=desvios, color=cores, height=.55, capsize=3)
    ax.set(yticks=range(4), yticklabels=[f"{n} threads · {lim}" for n, lim in configs],
           xlabel="Tempo médio do laço (s)", xlim=(0, max(medias) * 1.16))
    ax.invert_yaxis()
    ax.grid(axis="x")
    ax.xaxis.set_major_formatter(FuncFormatter(decimal))
    for y, t in enumerate(medias):
        ax.text(.06, y, pt(t, 3) + " s", va="center", color="white", fontsize=10)
    salvar(fig, pasta, "04_parte_c_tempo")


def figura_docker(inspect, amostras, pasta):
    grupos=defaultdict(list)
    for r in inspect:
        pontos=amostras.get(chave(r,("execucao","container")), [])
        if pontos:
            grupos[chave(r)].append(max(p[1] for p in pontos))
    fig=plt.figure(figsize=(10,5.8),layout="constrained")
    grid=fig.add_gridspec(2,2,width_ratios=(1.6,1))
    ax=fig.add_subplot(grid[0,:])
    def barras(eixo, pos, configs, largura, nome, cor):
        medias, desvios=zip(*(resumo(grupos[c]) for c in configs))
        eixo.bar(pos,medias,width=largura,yerr=desvios,capsize=2,label=nome,color=cor)
    cores=("#225b85","#008071","#ad6332","#825795","#5c7078")
    for i,t in enumerate(("seq",1,2,4,8)):
        barras(ax,[k+(i-2)*.14 for k in range(3)],[chave_a(l,t) for l in LIMITES_A],.13,str(t),cores[i])
    for k,l in enumerate(LIMITES_A):
        ax.hlines(int(l)*100,k-.42,k+.42,linestyle="--",color="#363636")
    ax.set(xticks=range(3),xticklabels=["Quota 1","Quota 2","Quota 4"],title="A · Escalabilidade",ylabel="CPU (%)")
    ax.legend(ncol=5,loc="upper left",title="Sequencial / threads",fontsize=8)
    bx=fig.add_subplot(grid[1,0])
    for i,v in enumerate(VETORES):
        barras(bx,[k+(i-.5)*.35 for k in range(7)],[chave_b(v,p) for p in POLITICAS],.33,v.capitalize(),cores[i])
    bx.set(xticks=range(7),xticklabels=[s+"\n"+c.replace("padrao","padrão") for s,c in POLITICAS],
           title="B · Quota 2",ylabel="CPU (%)",ylim=(0,250))
    bx.legend(loc="upper right",ncol=2,fontsize=8)
    cx=fig.add_subplot(grid[1,1])
    for i,t in enumerate((2,4)):
        barras(cx,[k+(i-.5)*.32 for k in range(2)],[chave_c(l,t) for l in LIMITES_C],.30,f"{t} threads",cores[i])
    cx.set(xticks=[0,1],xticklabels=["Quota 2","Cpuset 0,1"],title="C · Quota e afinidade",ylim=(0,250))
    cx.legend(ncol=2,fontsize=8,loc="upper center")
    for eixo in (bx,cx):
        eixo.axhline(200,linestyle="--",color="#363636",lw=1)
    for eixo in (ax,bx,cx):
        eixo.grid(axis="y")
    salvar(fig,pasta,"05_docker_cpu_por_limite")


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


