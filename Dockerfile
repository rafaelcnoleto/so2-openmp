FROM debian:bookworm-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends gcc libc6-dev libgomp1 python3 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY src/ src/
COPY geradores/ geradores/
COPY scripts/ scripts/
COPY tests/ tests/

RUN gcc -O2 -Wall -Wextra -fopenmp -o primos_omp src/primos_omp.c \
 && mkdir -p entradas resultados \
 && chmod 777 entradas resultados

CMD ["./primos_omp"]