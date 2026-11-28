# WebDriver в обычном оконном запуске

На пользовательских скриншотах BrowserScan красным отмечен WebDriver; остальные показанные проверки зелёные. Из этого нельзя сделать вывод о полном провале всех отпечатков или о конкретном внешнем verdict после исправления.

Причина установлена по текущим исходникам Chromium 159: content/child/runtime_features.cc включает AutomationControlled для --enable-automation, --headless и --remote-debugging-pipe. Для --remote-debugging-port признак включается только при значении 0; комментарий в исходнике прямо отделяет заданный ненулевой порт от режима автоматизации. Navigator::webdriver в core/frame/navigator.cc возвращает этот признак либо установленный inspector automation override. Менеджер inspector automation override не устанавливает.

Раньше рабочие профили с нативными настройками также запускались через inherited pipe для диагностики и применения оставшихся CDP timezone/screen/geolocation. Поэтому даже при работающих нативных API браузер закономерно показывал webdriver=true.

## Изменение

Lifecycle теперь запускает управляемые рабочие профили через явно заданный ненулевой loopback debugger port. Порт выбирается ОС, но в Chromium передаётся конкретное положительное число, а не --remote-debugging-port=0. Флаги pipe, enable-automation и headless в рабочий запуск не добавляются. navigator.webdriver не переписывается JS, его getter/descriptor не заменяется; AutomationControlled принудительно не отключается.

Сам CDP остаётся для применения timezone/screen/geolocation до навигации и диагностики. Меняется транспорт подключения. Сохранены async конфигурация target sessions, worker resume и ожидание подтверждений до открытия страниц. Приёмочные tools по умолчанию сохраняют pipe как явно автоматизированный тестовый режим; это не запуск рабочего профиля.

Канал: IPv4 127.0.0.1, без remote-allow-origins=*, без внешнего bind и без системных HTTP proxy для служебных запросов. Через GetExtendedTcpTable проверяется, что локальный listener принадлежит именно Popen PID Chromium; wildcard address и чужой процесс отклоняются. Проверки повторяются до/после подключения. При недоступности проверки владельца запуск прерывается, защиту не обходят. Сохранены ограничения размера JSON/frames, маскирование клиентских WebSocket кадров, ping/pong, fragmented frames и handshake validation.

Ядро, C++-патчи, исходники Chromium, профили, прокси-пароли и native-core.json этим шагом не меняются. Пересборка не нужна. Текущий реальный registry подтверждает 11 native capabilities; canvas и webrtc acceptance имеют status=pass.

## Проверки

156 unit-тестов завершились успешно с одним skip: реальная системная owner-table проверка запрещена sandbox среды агента (Windows error 5). Проверены WebSocket обмен на настоящем loopback TCP fixture, маскирование, фрагментация, ping, разрыв соединения, выбор транспорта рабочим Lifecycle и порядок timezone → resume → navigate. Парсинг owner table и отказ чужому PID/wildcard проверены управляемыми системными ответами. Это не запуск Chromium и не BrowserScan pass.

Агентская браузерная проверка verify_window_launch.py остановилась ещё на контрольном pipe-запуске: Browser.getVersion не подтверждён. Отчёт отдельно: outputs/window-launch-agent-check.json. Параметры пользователя и регистрация не менялись.

## Проверка после обновления

Закройте окна профиля и менеджер. Запустите launch-compiled.cmd и заново откройте профиль, затем повторите BrowserScan. Старая уже работающая сессия сохранит старые флаги до перезапуска.

Для локальной API-приёмки без внешних сайтов: verify-window-launch.cmd. Он использует два временных оконных запуска одного ядра: pipe должен показать webdriver=true, loopback — false. В обоих измеряются родной getter, отсутствие own-property и сохранение CPU/timezone в странице и iframe. Результат — outputs/window-launch-acceptance-latest.json. Никаких новых capability регистраций или пересборок этот тест не делает.

Фактический navigator.webdriver=false в новой пользовательской сессии и новый BrowserScan verdict пока не подтверждены. Ненулевой debugger transport не гарантирует неразличимость браузера всеми антифрод-системами.
