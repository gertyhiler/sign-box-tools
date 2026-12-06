# signboxtools

[![Проверки и сборка](https://github.com/gertyhiler/sign-box-tools/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/gertyhiler/sign-box-tools/actions/workflows/verify.yml)
[![Лицензия MIT](https://img.shields.io/badge/license-MIT-38a3a5)](LICENSE)
[![Linux и WSL](https://img.shields.io/badge/runtime-Linux%20%2F%20WSL-514fe1)](docs/runbooks/wsl.md)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-306998)](pyproject.toml)

[English](README.md) · **Русский**

Терминальный интерфейс и CLI для управления **sing-box** на Linux и WSL
с systemd. Переключайте VPN-профили, объединяйте группы маршрутизации,
проверяйте выходной IPv4. При сбое HTTPS после применения утилита
восстанавливает предыдущую конфигурацию и состояние сервиса.

![Демо signboxtools в терминале](docs/media/demo.webp)

[Скачать видео MP4](https://raw.githubusercontent.com/gertyhiler/sign-box-tools/main/docs/media/demo.mp4) · [Как воспроизвести демо](docs/media/README.md)

[Установка](#установка) · [Терминальный интерфейс](#терминальный-интерфейс) · [Маршрутизация](#маршрутизация) · [Документация](docs/README.md)

## Установка

На целевой Linux-машине или в WSL нужны `uv`, Python 3.11+, GNU Make,
`sing-box` и `curl`. Операции с системным сервисом используют `sudo` и
`/usr/bin/python3`.

```bash
git clone https://github.com/gertyhiler/sign-box-tools.git
cd sign-box-tools
make setup
make verify
make install
signboxtools --help
```

Бинарь устанавливается в `~/.local/bin/signboxtools`. При необходимости
добавьте `~/.local/bin` в PATH. Fish подхватывает дополнения из своего
пользовательского каталога. `make uninstall` удаляет бинарь и дополнения,
сохраняя данные пользователя.

## Терминальный интерфейс

Запустите `signboxtools` без аргументов. В шапке отображаются состояние
сервиса, публичный IP, задержка HTTPS, текущий VPN и применённые
группы маршрутизации. Профили сгруппированы по подпискам.

| Клавиша | Действие |
| --- | --- |
| `j` / `↓`, `k` / `↑` | Перемещение по строкам |
| `h` / `←`, `l` / `→` | Свернуть или свернуть либо раскрыть группу |
| `p` | Замерить задержку HTTPS для выбранного профиля |
| `i` | Проверить IPv4 выбранного профиля, на строке группы — текущего подключения |
| `a` | Добавить подписку или конфиг по ссылке |
| `Enter` | Открыть подтверждение применения профиля или переключить состояние группы |
| `r` | Обновить выбранную подписку |
| `t` | Выбрать группы маршрутизации |
| `s` | Запустить или остановить системный сервис |
| `/` | Поиск по имени, ID, адресу сервера или подписке |
| `q`, `Esc` | Выйти из главного экрана |

### Оформление

Необязательные параметры в `~/.config/sign-box/tui.toml`:

```toml
colors = true
nerd_icons = true
ip_url = "https://api.ipify.org/"

[palette]
accent = "#89b4fa"
success = "#a6e3a1"
error = "#f38ba8"
pending = "#f9e2af"

[icons]
status = "●"
group_open = "▾"
group_closed = "▸"
```

`colors = false` включает монохромный режим. При `nerd_icons = false`
обычные символы используются для ключей без переопределения. Пустая
строка скрывает отдельную иконку. `ip_url = ""` отключает запрос публичного
IP для шапки. Перезапустите TUI после сохранения файла.

## Профили и подписки

```bash
signboxtools add sub 'https://provider.example/feed'
signboxtools sync provider-example
signboxtools add config 'hy2://password@proxy.example:443#Example'
signboxtools list
signboxtools test PROFILE_ID
signboxtools build PROFILE_ID
signboxtools apply PROFILE_ID
signboxtools status
```

Поддерживаются ссылки Hysteria2 и VLESS TCP. Подписки принимаются в виде
текста или Base64. `sync --from FILE` читает подписку из файла, `--from -`
читает из stdin. Неудачная загрузка сохраняет предыдущий кэш.

Тест активного профиля выполняется через текущий туннель, тест кандидата —
через временный SOCKS. При включённом TUN для кандидатов один раз настройте
локальный релей командой `signboxtools probe-relay`. Она запрашивает
`sudo` и перезапускает sing-box. Для настройки нужен запущенный systemd-сервис,
который читает каталог `/etc/sing-box`. После настройки тесты идут без `sudo`. Применение профиля проверяет собранный конфиг и HTTPS после
перезапуска.

## Маршрутизация

`base.json` содержит общую конфигурацию TUN, DNS и маршрут по умолчанию.
Все включённые группы из `routing/*.json` добавляются вместе. Можно
использовать локальные наборы и публичные HTTPS-источники в формате JSON
или `.srs`. Пример файла `~/.config/sign-box/routing/work.json`:

```json
{
  "private": { "path": "/path/to/private-checkout/domains.json" },
  "rules": [
    {
      "tag": "geosite-github",
      "url": "https://raw.githubusercontent.com/SagerNet/sing-geosite/rule-set/geosite-github.srs",
      "action": "proxy"
    }
  ]
}
```

Обе части необязательны. Относительные пути считаются от файла группы.
Если у источника нет расширения, задайте `"format": "source"` для JSON
или `"format": "binary"` для `.srs`. Для публичных наборов доступны
`proxy` (по умолчанию), `direct` и `reject`. Приватный набор идёт напрямую.

Порядок групп задаёт `priority` по возрастанию, при равенстве — имя группы.
По умолчанию группа с приватным файлом получает `0`, группа только
с публичными наборами — `100`. Чтобы указать место вставки, добавьте
`{"signboxtools": "routing-groups"}` в `route.rules` базы. Без маркера
правила групп добавляются в конец.

```bash
signboxtools routing list
signboxtools routing refresh work
signboxtools routing show work
signboxtools routing enable work
signboxtools routing check
signboxtools routing check --vpn PROFILE_ID
signboxtools routing apply
```

`enable` и `disable` сохраняют выбор. `routing apply` применяет его к
текущему VPN. В TUI нажмите `t`, переключайте группы через Enter или
пробел и нажмите `a` для применения. Встроенная группа `udp-direct`
изначально выключена.

## Диагностика IPv4

```bash
signboxtools ip check
signboxtools ip check PROFILE_ID
```

Команда берёт несколько проб выходного IPv4 и сравнивает геолокацию
**одного и того же** адреса по GeoJS и ipapi.is. Для дополнительных
HTTPS-проверок задайте список в `~/.config/sign-box/ip-check.toml`:

```toml
endpoints = ["example.com", "https://example.org/health"]
```

Список общий для CLI и TUI. Пустой список или отсутствие файла скрывает
этот раздел. Проверка показывает HTTP-ответ или ошибку соединения.
Для приложений в Windows проверяйте маршрут из Windows, поскольку у WSL
может быть другой путь выхода.

## Документация и разработка

Пользовательские настройки, кэш и состояние используют XDG и каталог
`sign-box`. См. [карту путей](README.md#configuration).
Приватные правила, ссылки подписок и учётные данные держите в пользовательских
файлах или отдельном приватном репозитории.

- [Карта документации](docs/README.md)
- [Глоссарий](GLOSSARY.md) и [архитектурные решения](docs/adr/README.md)
- [Ранбук Linux и WSL](docs/runbooks/wsl.md)
- [Как внести вклад](CONTRIBUTING.md) и [тестирование](docs/TESTING.md)
- [История изменений](CHANGELOG.md), [порядок сообщения об уязвимости](SECURITY.md) и [кодекс поведения](CODE_OF_CONDUCT.md)

`make setup` устанавливает зависимости и подключает Git-хуки.
`make doctor` проверяет окружение, `make verify` запускает проверки проекта.
Процесс разработки следует [project-harness](https://github.com/gertyhiler/project-harness).
