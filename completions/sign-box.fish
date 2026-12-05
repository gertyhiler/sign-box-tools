function __sign_box_after
    set -l words (commandline -opc)
    set -e words[1]
    test (count $words) -eq (count $argv); or return 1

    for token in $argv
        test "$words[1]" = "$token"; or return 1
        set -e words[1]
    end
end

function __sign_box_subscriptions
    command sign-box subscription list
end

function __sign_box_profiles
    command sign-box __profile-rows |
        awk -F '\t' '{ description = ($4 == "" ? $2 " " $3 : $4); print $1 "\t" description }'
end

function __sign_box_sync_from
    set -l words (commandline -opc)
    test "$words[2]" = sync; or return 1
    string match -rq '^[a-z0-9][a-z0-9-]{0,63}$' -- "$words[3]"; or return 1
    test (count $words) -eq 3; or __sign_box_after sync "$words[3]" --from
end

complete -c sign-box -f
complete -c sign-box -n '__sign_box_after' -s h -l help -d 'Показать справку'
complete -c sign-box -n '__sign_box_after' -a help -d 'Показать справку'
complete -c sign-box -n '__sign_box_after' -a list -d 'Список профилей'
complete -c sign-box -n '__sign_box_after' -a status -d 'Состояние туннеля и HTTPS'
complete -c sign-box -n '__sign_box_after' -a test -d 'Проверить профиль через SOCKS'
complete -c sign-box -n '__sign_box_after' -a build -d 'Собрать конфиг'
complete -c sign-box -n '__sign_box_after' -a apply -d 'Применить профиль'
complete -c sign-box -n '__sign_box_after' -a start -d 'Запустить туннель'
complete -c sign-box -n '__sign_box_after' -a stop -d 'Остановить туннель'
complete -c sign-box -n '__sign_box_after' -a subscription -d 'Управление подписками'
complete -c sign-box -n '__sign_box_after' -a sync -d 'Обновить подписки'

complete -c sign-box -n '__sign_box_after subscription' -a list -d 'Имена подписок'
complete -c sign-box -n '__sign_box_after subscription' -a add -d 'Добавить или заменить ссылку'
complete -c sign-box -n '__sign_box_after subscription' -a remove -d 'Удалить подписку и кеш'
complete -c sign-box -n '__sign_box_after subscription add; or __sign_box_after subscription remove; or __sign_box_after sync' -a '(__sign_box_subscriptions)'

complete -c sign-box -n '__sign_box_after test' -l all -d 'Проверить все профили'
complete -c sign-box -n '__sign_box_after test; or __sign_box_after build; or __sign_box_after apply' -a '(__sign_box_profiles)'
complete -c sign-box -n __sign_box_sync_from -l from -r -F -a '-' -d 'Импортировать из файла или stdin'
