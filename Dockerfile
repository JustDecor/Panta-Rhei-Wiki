# syntax=docker/dockerfile:1

# Етап 1: завантажуємо лише ті файли гри, які потрібні для вікі.
FROM alpine:3.20 AS game
RUN apk add --no-cache git
ARG GAME_REPO=https://github.com/JustDecor/Panta-Rhei.git
ARG GAME_REF=master
WORKDIR /src
RUN git clone --filter=blob:none --sparse --depth 1 --branch "$GAME_REF" "$GAME_REPO" _game \
 && git -C _game sparse-checkout set \
      Resources/ServerInfo \
      Resources/Prototypes \
      Resources/Locale \
      Resources/Textures \
      Resources/Fonts \
      Resources/_JustDecor

# Етап 2: збираємо сайт. Скрипти та файли гри у фінальний образ не потрапляють.
FROM python:3.12-slim AS builder
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pyyaml==6.0.2
COPY scripts/ scripts/
COPY --from=game /src/_game _game
RUN python scripts/build.py _game site \
 && python scripts/nav_tree.py _game site \
 && python scripts/add_search.py site \
 && python scripts/ui_fix.py _game site

# Етап 3: у фінальному образі лише готовий сайт і nginx.
FROM nginx:1.27-alpine
COPY --from=builder /work/site /usr/share/nginx/html
EXPOSE 80
