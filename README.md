# Panta-Rhei Wiki

Автоматична вікі для гри Panta-Rhei. Сайт будується з файлів гри та публікується на GitHub Pages.

## Джерела даних

- `Resources/ServerInfo/**/*.xml` — тексти сторінок.
- `Resources/Prototypes/Guidebook/*.yml` — меню, розділи та зв'язки між сторінками.
- `Resources/Locale` — назви сторінок.
- `Resources/Textures` — картинки, які використовуються XML.
- `Resources/Prototypes/Recipes/Construction/Graphs` — графіки створення предметів (наступний крок).

## Онлайн

Workflow `Build wiki` запускається першого числа кожного місяця та вручну: вкладка **Actions** → **Build wiki** → **Run workflow**.

## Увімкнення Pages

Settings → Pages → Source: **GitHub Actions**.

## Локальний запуск

    git clone https://github.com/JustDecor/Panta-Rhei _game
    pip install pyyaml
    python scripts/build.py _game site

## Docker

Збірка образу. Docker клонує гру з гілки `master` і бере лише потрібні каталоги `Resources`:

    docker build -t panta-rhei-wiki .

Інша гілка гри:

    docker build --build-arg GAME_REF=master -t panta-rhei-wiki .

Запуск:

    docker run --rm -p 8080:80 panta-rhei-wiki

Сайт буде на http://localhost:8080.

Або через Docker Compose:

    docker compose up --build
