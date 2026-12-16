#!/bin/zsh
cd -- "${0:A:h}" || exit 1
command -v python3 >/dev/null || { echo "Для загрузки рейтингов нужен Python 3. Без него открой ARENA1-Draw.html."; read -r; exit 1; }
echo "ARENA1 FFA. Не закрывай это окно, пока нужна загрузка рейтингов."
exec python3 server.py
