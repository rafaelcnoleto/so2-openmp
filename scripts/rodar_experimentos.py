import argparse
import csv
import datetime
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
 
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTADOS = os.path.join(RAIZ, "resultados")
IMAGEM = "so2-openmp"
FLAGS_GCC = "gcc -O2 -Wall -Wextra -fopenmp"
 
ENTRADA_INTER = "entradas/intercalada.txt"
ENTRADA_CONC = "entradas/concentrada.txt"
 
MAX_TENTATIVAS = 3
TIMEOUT_EXECUCAO_S = 300
INTERVALO_STATS_S = 1.0
 
PARES_PARTE_B = [
    ("static", 0),
    ("static", 1),
    ("static", 1000),
    ("dynamic", 1),
    ("dynamic", 1000),
    ("guided", 1),
    ("guided", 1000),
]
 
# (flag do docker run, rotulo gravado no CSV)
LIMITES_A = [("--cpus=1", "1"), ("--cpus=2", "2"), ("--cpus=4", "4")]
LIMITE_B = ("--cpus=2", "2")
LIMITES_C = [("--cpus=2", "2"), ("--cpuset-cpus=0,1", "cpuset-0-1")]
 
COLUNAS_META = ["parte", "vetor", "limite_cpu", "versao", "threads",
                "schedule", "chunk", "repeticao"]
CAB_FALHAS = ["instante", "execucao"] + COLUNAS_META + ["tentativa", "motivo"]
CAB_INSPECT = ["execucao", "container"] + COLUNAS_META + ["nano_cpus", "cpuset_cpus"]
CAB_STATS = ["execucao", "container"] + COLUNAS_META + ["instante_s", "cpu_perc", "mem_uso"]
 
ARQUIVOS_DA_RODADA = ["tempos.csv", "threads.csv", "validacao_resultados.csv",
                      "falhas_execucao.csv", "docker_inspect.csv", "docker_stats.csv"]
 
 
def anexar_csv(nome, cabecalho, linha):
    caminho = os.path.join(RESULTADOS, nome)
    novo = not os.path.exists(caminho) or os.path.getsize(caminho) == 0
    with open(caminho, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        if novo:
            w.writerow(cabecalho)
        w.writerow(linha)
 
 
class Executor:
    def __init__(self, docker_cmd, dry_run, coletar_stats):
        self.docker = docker_cmd
        self.dry_run = dry_run
        self.coletar_stats = coletar_stats
        self.contador = 0
        self.falhas = 0
 
    def _volumes(self):
        vols = [
            "-v", f"{os.path.join(RAIZ, 'entradas')}:/app/entradas",
            "-v", f"{RESULTADOS}:/app/resultados",
        ]
        # No Linux, roda com o UID do usuario para os CSVs nao ficarem com dono root
        if hasattr(os, "getuid"):
            vols = ["--user", f"{os.getuid()}:{os.getgid()}"] + vols
        return vols
 
    def run(self, args, capturar=False, checar=True):
        print("$ " + " ".join(args), flush=True)
        if self.dry_run:
            return ""
        proc = subprocess.run(args, capture_output=capturar, text=True)
        if checar and proc.returncode != 0:
            if capturar:
                sys.stderr.write(proc.stdout + proc.stderr)
            sys.exit(f"ERRO: comando falhou (codigo {proc.returncode})")
        return proc.stdout if capturar else ""
 
    def container(self, comando, limite_flag=None, capturar=False, checar=True):
        args = self.docker + ["run", "--rm"]
        if limite_flag:
            args.append(limite_flag)
        args += self._volumes() + [IMAGEM] + comando
        return self.run(args, capturar=capturar, checar=checar)
 
    def _docker_silencioso(self, args):
        return subprocess.run(self.docker + args, capture_output=True, text=True)
 
    def _monitorar(self, nome, meta, proc):
        """docker inspect (limites efetivos) + docker stats a cada 1 s."""
        base = [self.contador, nome] + [meta[c] for c in COLUNAS_META]
 
        inspecionado = None
        while proc.poll() is None:
            r = self._docker_silencioso(
                ["inspect", "--format", "{{.HostConfig.NanoCpus}};{{.HostConfig.CpusetCpus}}", nome])
            if r.returncode == 0 and r.stdout.strip():
                inspecionado = r.stdout.strip().split(";")
                break
            time.sleep(0.05)
        if inspecionado:
            nano, cpuset = (inspecionado + [""])[:2]
            anexar_csv("docker_inspect.csv", CAB_INSPECT, base + [nano, cpuset or "-"])
 
        t0 = time.monotonic()
        while proc.poll() is None:
            inicio = time.monotonic()
            r = self._docker_silencioso(
                ["stats", "--no-stream", "--format", "{{.CPUPerc}};{{.MemUsage}}", nome])
            linha = r.stdout.strip()
            if r.returncode == 0 and linha and ";" in linha:
                cpu, mem = linha.split(";", 1)
                anexar_csv("docker_stats.csv", CAB_STATS,
                           base + [f"{inicio - t0:.1f}", cpu.strip(), mem.strip()])
            time.sleep(max(0.0, INTERVALO_STATS_S - (time.monotonic() - inicio)))
 
    def _registrar_falha(self, meta, tentativa, motivo):
        self.falhas += 1
        instante = datetime.datetime.now().isoformat(timespec="seconds")
        anexar_csv("falhas_execucao.csv", CAB_FALHAS,
                   [instante, self.contador] + [meta[c] for c in COLUNAS_META]
                   + [tentativa, motivo])
        print(f"  !! falha na tentativa {tentativa}: {motivo}", flush=True)
 
    def primos(self, limite, parte, rep, vetor, versao, threads=None,
               schedule=None, chunk=None, instrumentar=False):
        flag, rotulo = limite
        cmd = ["./primos_omp", vetor, "--versao", versao]
        if versao == "omp":
            cmd += ["--threads", str(threads), "--schedule", schedule, "--chunk", str(chunk)]
        if instrumentar:
            cmd.append("--instrumentar")
        cmd += ["--parte", parte, "--limite-cpu", rotulo, "--repeticao", str(rep)]
 
        meta = {
            "parte": "B_instr" if instrumentar else parte,
            "vetor": os.path.splitext(os.path.basename(vetor))[0],
            "limite_cpu": rotulo,
            "versao": versao,
            "threads": threads if versao == "omp" else 1,
            "schedule": schedule if versao == "omp" else "none",
            "chunk": (chunk or "padrao") if versao == "omp" else "none",
            "repeticao": rep,
        }
 
        for tentativa in range(1, MAX_TENTATIVAS + 1):
            self.contador += 1
            nome = f"so2-exec-{self.contador}"
            args = self.docker + ["run", "--rm", "--name", nome, flag] + self._volumes() + [IMAGEM] + cmd
            print("$ " + " ".join(args), flush=True)
            if self.dry_run:
                return
 
            proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            monitor = None
            if self.coletar_stats:
                monitor = threading.Thread(target=self._monitorar, args=(nome, meta, proc), daemon=True)
                monitor.start()
            try:
                saida, erro = proc.communicate(timeout=TIMEOUT_EXECUCAO_S)
                motivo = None if proc.returncode == 0 else (
                    ((erro or saida).strip().splitlines() or [""])[-1] or f"codigo de saida {proc.returncode}")
            except subprocess.TimeoutExpired:
                self._docker_silencioso(["kill", nome])
                proc.kill()
                proc.communicate()
                motivo = f"timeout de {TIMEOUT_EXECUCAO_S} s"
            if monitor:
                monitor.join(timeout=10)
 
            if motivo is None:
                return
            self._registrar_falha(meta, tentativa, motivo)
 
        sys.exit(f"ERRO: configuracao falhou {MAX_TENTATIVAS} vezes; veja resultados/falhas_execucao.csv")
 
 
def preparar_resultados():
    """tempos.csv e threads.csv sao abertos em modo append: uma segunda rodada
    duplicaria as linhas e quebraria a validacao. Move os antigos para backup."""
    os.makedirs(RESULTADOS, exist_ok=True)
    existentes = [n for n in ARQUIVOS_DA_RODADA if os.path.exists(os.path.join(RESULTADOS, n))]
    if existentes:
        carimbo = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = os.path.join(RESULTADOS, f"backup_{carimbo}")
        os.makedirs(backup)
        for nome in existentes:
            shutil.move(os.path.join(RESULTADOS, nome), os.path.join(backup, nome))
        print(f"Resultados anteriores movidos para resultados/backup_{carimbo}/")
    # Criado sempre, mesmo vazio: registra que a rodada nao teve falhas
    with open(os.path.join(RESULTADOS, "falhas_execucao.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerow(CAB_FALHAS)
 
 
def ram_total_host():
    try:
        if os.name == "nt":
            import ctypes
 
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return st.ullTotalPhys
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        return None
 
 
def registrar_ambiente(ex):
    """Itens da subsecao Ambiente do enunciado + o que o container enxerga
    em cada limite (evidencia para a pergunta 8 / Parte C)."""
    sonda = (
        "echo \"nproc: $(nproc)\"; "
        "echo \"cpus permitidas: $(grep Cpus_allowed_list /proc/self/status | cut -f2)\"; "
        "if [ -f /sys/fs/cgroup/cpu.max ]; then echo \"cpu.max (cgroup v2): $(cat /sys/fs/cgroup/cpu.max)\"; "
        "else echo \"cfs_quota_us (cgroup v1): $(cat /sys/fs/cgroup/cpu/cpu.cfs_quota_us 2>/dev/null)\"; "
        "echo \"cfs_period_us: $(cat /sys/fs/cgroup/cpu/cpu.cfs_period_us 2>/dev/null)\"; fi"
    )
    dentro = (
        "echo \"Kernel: $(uname -sr)\"; "
        "echo \"SO da imagem: $(. /etc/os-release && echo $PRETTY_NAME)\"; "
        "echo \"Compilador: $(gcc --version | head -1)\"; "
        "echo; free -m; echo; lscpu; echo; lscpu -e"
    )
    ram = ram_total_host()
    blocos = [
        f"Data: {datetime.datetime.now().isoformat(timespec='seconds')}\n",
        "\n=== Host ===\n",
        f"Sistema operacional: {platform.platform()}\n",
        f"Processador: {platform.processor() or 'ver lscpu abaixo'}\n",
        f"Memoria RAM: {ram / 2**30:.1f} GiB\n" if ram else "Memoria RAM: nao obtida\n",
        f"Flags de compilacao: {FLAGS_GCC}\n",
        "\n=== Docker ===\n",
        ex.run(ex.docker + ["version", "--format",
                            "Cliente {{.Client.Version}} / Servidor {{.Server.Version}}"],
               capturar=True, checar=False),
        ex.run(ex.docker + ["info", "--format",
                            "SO do daemon: {{.OperatingSystem}}\nKernel do daemon: {{.KernelVersion}}\n"
                            "CPUs visiveis ao Docker: {{.NCPU}}\nMemoria visivel ao Docker (bytes): {{.MemTotal}}\n"
                            "Driver de cgroup: {{.CgroupDriver}} (v{{.CgroupVersion}})"],
               capturar=True, checar=False),
        "\n=== Dentro do container (sem limite) ===\n",
        ex.container(["sh", "-c", dentro], capturar=True, checar=False),
    ]
    for flag in [None, "--cpus=1", "--cpus=2", "--cpus=4", "--cpuset-cpus=0,1"]:
        blocos.append(f"\n=== Limite: {flag or 'sem limite'} ===\n")
        blocos.append(ex.container(["sh", "-c", sonda], limite_flag=flag, capturar=True, checar=False))
    if not ex.dry_run:
        with open(os.path.join(RESULTADOS, "ambiente.txt"), "w", encoding="utf-8") as f:
            f.write("".join(blocos))
 
 
def main():
    parser = argparse.ArgumentParser(description="Roda todos os experimentos em Docker.")
    parser.add_argument("--repeticoes", type=int, default=5)
    parser.add_argument("--pular-build", action="store_true")
    parser.add_argument("--recalibrar", action="store_true",
                        help="Regera entradas/ com calibracao mesmo que ja existam")
    parser.add_argument("--pular-calibracao", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--sem-stats", action="store_true",
                        help="Nao coleta docker stats/inspect durante as execucoes")
    parser.add_argument("--dry-run", action="store_true", help="Apenas imprime os comandos")
    parser.add_argument("--docker", default="docker",
                        help='Comando do docker (ex.: "sudo docker")')
    args = parser.parse_args()
 
    ex = Executor(args.docker.split(), args.dry_run, not args.sem_stats)
    inicio = time.time()
 
    if not args.pular_build:
        ex.run(ex.docker + ["build", "-t", IMAGEM, RAIZ])
 
    if not args.dry_run:
        preparar_resultados()
        os.makedirs(os.path.join(RAIZ, "entradas"), exist_ok=True)
 
    registrar_ambiente(ex)
 
    entradas_existem = all(os.path.isfile(os.path.join(RAIZ, a)) for a in (ENTRADA_INTER, ENTRADA_CONC))
    if args.recalibrar or not entradas_existem:
        # Calibracao dentro do container, como pede o README
        ex.container(["python3", "geradores/gerar_entradas.py", "--calibrar"])
    else:
        print("Entradas ja existem em entradas/: reaproveitando (use --recalibrar para regerar)")
 
    ex.container(["python3", "scripts/validar_resultados.py", "--apenas-entradas"])
 
    # Repeticoes no laco externo: o ruido da maquina se espalha entre as configuracoes
    for rep in range(1, args.repeticoes + 1):
        print(f"\n##### Repeticao {rep}/{args.repeticoes} #####", flush=True)
 
        for limite in LIMITES_A:
            ex.primos(limite, "A", rep, ENTRADA_INTER, "seq")
            for t in (1, 2, 4, 8):
                ex.primos(limite, "A", rep, ENTRADA_INTER, "omp", t, "static", 0)
 
        for vetor in (ENTRADA_INTER, ENTRADA_CONC):
            for schedule, chunk in PARES_PARTE_B:
                ex.primos(LIMITE_B, "B", rep, vetor, "omp", 4, schedule, chunk)
 
        for limite in LIMITES_C:
            for t in (2, 4):
                ex.primos(limite, "C", rep, ENTRADA_INTER, "omp", t, "static", 0)
 
    print("\n##### Parte B instrumentada #####", flush=True)
    for vetor in (ENTRADA_INTER, ENTRADA_CONC):
        for schedule, chunk in PARES_PARTE_B:
            ex.primos(LIMITE_B, "B", 1, vetor, "omp", 4, schedule, chunk, instrumentar=True)
 
    print(f"\n{ex.contador} execucoes ({ex.falhas} falhas registradas) "
          f"em {time.time() - inicio:.0f} s\n", flush=True)
 
    ex.container(["python3", "scripts/validar_resultados.py",
                  "--repeticoes", str(args.repeticoes)])
 
 
if __name__ == "__main__":
    main()