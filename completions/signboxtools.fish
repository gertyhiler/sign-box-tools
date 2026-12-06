function __signboxtools_after
    set -l words (commandline -opc)
    set -e words[1]
    test (count $words) -eq (count $argv); or return 1

    for token in $argv
        test "$words[1]" = "$token"; or return 1
        set -e words[1]
    end
end

function __signboxtools_subscriptions
    command signboxtools subscription list
end

function __signboxtools_routing_groups
    command signboxtools routing list
end

function __signboxtools_profiles
    command signboxtools __profile-rows |
        awk -F '\t' '{ description = ($4 == "" ? $2 " " $3 : $4); print $1 "\t" description }'
end

function __signboxtools_sync_from
    set -l words (commandline -opc)
    test "$words[2]" = sync; or return 1
    string match -rq '^[a-z0-9][a-z0-9-]{0,63}$' -- "$words[3]"; or return 1
    test (count $words) -eq 3; or __signboxtools_after sync "$words[3]" --from
end

complete -c signboxtools -f
complete -c signboxtools -n '__signboxtools_after' -s h -l help -d 'Справка (без команды открывается TUI)'
complete -c signboxtools -n '__signboxtools_after' -a help -d 'Справка (без команды открывается TUI)'
complete -c signboxtools -n '__signboxtools_after' -a list -d 'Список профилей'
complete -c signboxtools -n '__signboxtools_after' -a probe-relay -d 'Включить прямой SOCKS для тестов'
complete -c signboxtools -n '__signboxtools_after' -a status -d 'Состояние туннеля и HTTPS'
complete -c signboxtools -n '__signboxtools_after' -a test -d 'Проверить профиль через SOCKS'
complete -c signboxtools -n '__signboxtools_after' -a ip -d 'Диагностика выходного IPv4'
complete -c signboxtools -n '__signboxtools_after ip' -a check -d 'Проверить адрес, геолокацию и HTTPS'
complete -c signboxtools -n '__signboxtools_after ip check' -a '(__signboxtools_profiles)'
complete -c signboxtools -n '__signboxtools_after' -a build -d 'Собрать конфиг'
complete -c signboxtools -n '__signboxtools_after' -a add -d 'Добавить подписку или профиль'
complete -c signboxtools -n '__signboxtools_after' -a apply -d 'Применить профиль'
complete -c signboxtools -n '__signboxtools_after' -a start -d 'Запустить туннель'
complete -c signboxtools -n '__signboxtools_after' -a stop -d 'Остановить туннель'
complete -c signboxtools -n '__signboxtools_after' -a subscription -d 'Управление подписками'
complete -c signboxtools -n '__signboxtools_after' -a sync -d 'Обновить подписки'
complete -c signboxtools -n '__signboxtools_after' -a routing -d 'Профили маршрутизации'

complete -c signboxtools -n '__signboxtools_after routing' -a list -d 'Состояние групп'
complete -c signboxtools -n '__signboxtools_after routing' -a show -d 'Порядок и версии правил'
complete -c signboxtools -n '__signboxtools_after routing' -a refresh -d 'Обновить публичные наборы'
complete -c signboxtools -n '__signboxtools_after routing' -a check -d 'Проверить конфиг без sudo'
complete -c signboxtools -n '__signboxtools_after routing' -a apply -d 'Применить маршрутизацию'
complete -c signboxtools -n '__signboxtools_after routing' -a enable -d 'Включить группу'
complete -c signboxtools -n '__signboxtools_after routing' -a disable -d 'Выключить группу'
complete -c signboxtools -n '__signboxtools_after routing show; or __signboxtools_after routing refresh; or __signboxtools_after routing check; or __signboxtools_after routing apply; or __signboxtools_after routing enable; or __signboxtools_after routing disable' -a '(__signboxtools_routing_groups)'

function __signboxtools_routing_option
    set -l words (commandline -opc)
    contains -- "$words[2]" apply build
end

complete -c signboxtools -n __signboxtools_routing_option -l routing -r -a '(__signboxtools_routing_groups)' -d 'Дополнительная группа маршрутизации'
complete -c signboxtools -n 'set -l words (commandline -opc); test "$words[2] $words[3]" = "routing check"' -l vpn -r -a '(__signboxtools_profiles)' -d 'VPN-профиль для проверки'

complete -c signboxtools -n '__signboxtools_after subscription' -a list -d 'Имена подписок'
complete -c signboxtools -n '__signboxtools_after subscription' -a add -d 'Добавить или заменить ссылку'
complete -c signboxtools -n '__signboxtools_after subscription' -a remove -d 'Удалить подписку и кеш'
complete -c signboxtools -n '__signboxtools_after subscription add; or __signboxtools_after subscription remove; or __signboxtools_after sync' -a '(__signboxtools_subscriptions)'

complete -c signboxtools -n '__signboxtools_after test' -l all -d 'Проверить все профили'
complete -c signboxtools -n '__signboxtools_after test; or __signboxtools_after build; or __signboxtools_after apply' -a '(__signboxtools_profiles)'
complete -c signboxtools -n __signboxtools_sync_from -l from -r -F -a '-' -d 'Импортировать из файла или stdin'

complete -c signboxtools -n '__signboxtools_after add' -a sub -d 'Добавить URL подписки'
complete -c signboxtools -n '__signboxtools_after add' -a config -d 'Добавить ссылку профиля'
