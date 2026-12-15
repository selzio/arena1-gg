# ARENA1 FFA: тестовый сервер

- Карта: Almost Lost (`almostlost`), стандартный режим FFA.
- Linux VPS x86-64: `docker compose up -d --build`; первый запуск скачивает сервер Steam (349090).
- Mac Apple Silicon: сначала скачайте Linux-сервер штатным macOS SteamCMD: `./steamcmd.sh -tcp +@sSteamCmdForcePlatformType linux +force_install_dir "$HOME/Downloads/arena1-qlds" +login anonymous +app_update 349090 +quit`. На Mac 32-битный Linux SteamCMD может не запуститься в контейнере.
- После успешной загрузки на Mac запустите: `QL_DEPOT_PATH="$HOME/Downloads/arena1-qlds" docker compose -f compose.yaml -f compose.mac.yaml up -d --build`. Используйте фактический путь к папке с `qzeroded.x64`.
- Проверка: `python3 verify.py` запрашивает карту и режим через Steam A2S_INFO; это не замена полноценному матчу.
- Логи: `docker compose logs -f ql`. Остановка: `docker compose down` (файлы игры остаются в Docker volumes).
- На Mac порт по умолчанию: только `127.0.0.1:27961/udp`, режим LAN. Порты сайта и демовьюера не используются.
- На Linux VPS x86-64 переносится эта папка без локальных данных и секретов. Сначала запустить с теми же настройками. Доступ для удалённых игроков включать отдельно: создать закрытый пароль в `.env.local` (`QL_PASSWORD`), выставить `QL_SERVER_TYPE=2`, выбрать нужный `QL_BIND_IP` и разрешённый UDP-порт. Не включать RCON или добавлять плагины в первый тест.
- Режим LAN не проверяет внешний пинг и нагрузку турнира.
