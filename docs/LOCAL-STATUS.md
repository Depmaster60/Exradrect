## Проверка приватности перед выпуском 0.5.0, 30 ноября 2026

На собственном Chromium три временных профиля одного сайта сохранили только свои HttpOnly-сессии, cookies, регистрации service worker, localStorage, IndexedDB и Cache Storage после перезапуска. При отказе HTTP-прокси локальный сервер назначения не получил запрос. Из 277 локальных тестов прошли 276. Проверка системного буфера пропущена из-за отсутствия разрешения на отдельную оконную станцию и включена на одноразовой машине GitHub Actions.

Исправлены привязка секретов прокси к профилю и записи библиотеки, отзыв запросов API в очереди, перенос параметров авторизации в шаблонах, проверка общих файлов и каталогов, запись событий, очистка журнала доменов и передача ссылок между процессами. Проверки проводились с временными данными. [Что защищено и какие ограничения остаются](SETTINGS.md#границы-изоляции)

## Настройки и проверка маршрута, версия 0.5.0 · 29 ноября 2026

Настройки Extrad разделены на десять страниц. Поиск работает по названиям разделов и параметров на русском и английском. Для обычных профилей применяются настройки существующего ядра и менеджера запуска. В редактор добавлены выбор сохранённого прокси при создании, индивидуальный DNS и список доменов. Исходники и сборка Chromium в этом выпуске не менялись. [Описание настроек](SETTINGS.md)

В очереди запуска повторное выделение профиля учитывает уже начатые запуски. Восстановление сеанса ждёт штатного завершения процессов. При занятом порте API предыдущий рабочий порт и настройки сохраняются. Повреждённые настройки требуют проверки перед запуском профилей. При сохранении исправлений создаётся копия исходного файла. История доменов очищается при полном удалении профиля, включая счётчики завершившихся позже соединений.

Локально прошли:

- Проверка исходников, 255 модульных и интеграционных тестов, 20 графических smoke-сценариев и отдельная проверка команд интерфейса. Использованы временные хранилища.
- На собственном Chromium 159.0.8153.0 два профиля сохранили изолированные cookies, localStorage, IndexedDB и Cache Storage после перезапуска. Подтверждено открытие штатной страницы расширений. В одном первом прогоне ожидание локального канала превысило тайм-аут. Повторный одиночный запуск и два одновременных запуска с отдельными хранилищами прошли.
- Chromium получил ответ локального сервера через HTTP, HTTPS, SOCKS4 и SOCKS5. Каждый протокол проверен с учётными данными, с их отклонением и без авторизации. Отдельный тест подтвердил блокировку при недоступном HTTP-прокси. Сервер назначения не получил прямого запроса при проверенных отказах.
- Проверены A и AAAA, DNS по TCP/TLS/HTTPS, отклонение недоверенного сертификата и неверного имени узла, запрос к DNS через назначенный прокси. В реальном профиле Chromium с локальным DNS запрос к разрешённому имени дошёл до сервера. Запрещённые имена из обоих списков не дошли ни до DNS, ни до HTTP-сервера.
- Проверены CRUD-сценарии интерфейса профилей и прокси, Ctrl+F, светлая и тёмная темы, перенос конфигураций с паролем, эталонный вектор AES-GCM, ошибочный пароль и повреждение файла. Для API проверены реальные HTTP-запросы с ключом и после отзыва ключа. Командный сервер принял запросы двух локальных клиентов. Менеджер получил текущий выпуск через официальный API GitHub.

Изменение приложений по умолчанию и реестра автозапуска проверено на подменённой границе Windows API. Параметры реальной учётной записи не менялись. Наличие физического RAM-диска, отображение баллона Windows и слышимость звука на устройстве пользователя не проверялись. Журнал и доменные правила охватывают TCP через локальный адаптер. Исследование пользовательских прокси, внешних антифрод-сервисов и всех возможных маршрутов UDP в эти результаты не входит.

## Рабочее окно 0.4.0 · 29 ноября 2026

У менеджера появилась узкая навигация со значками, вкладки групп с количеством профилей и меню для групп, которые не помещаются в окно. Запуск, остановка и меню профиля доступны прямо в строке. Выделение открывает панель массовых действий. В каталогах и настройках работают поиск и клавиатурная навигация. Формы создания профиля, назначения и добавления прокси используют общие элементы Tk. Обе темы можно посмотреть в [README](../README.md#рабочее-окно).

Таблицы и формы реализованы на Python/Tk по [публичному визуальному референсу](https://github.com/donutbrowser/donutbrowser/tree/075568400cddfc19fe75f0f711cf9ae39b229006). Значки поставляются с [лицензиями авторов](../exradrect/assets/LUCIDE-LICENSE.txt). Команды интерфейса вызывают существующие менеджеры профилей, запуска и прокси. Формат пользовательского хранилища сохранён.

Локально прошли сборочная проверка, 234 модульных теста и графические сценарии создания и редактирования, шаблонов, выбора групп, работы с корзиной, резервного копирования и восстановления, назначения прокси, поиска, переключения тем и скрытия столбцов. На окне 900×560 отдельно проверены переполнение вкладок и привязка кнопки запуска к правильной строке после прокрутки. Проверки проводились во временных хранилищах. В сценарии интерфейса каталога прокси сетевой ответ задаёт тестовый стенд.

Кнопкой одной строки запущен и штатно остановлен локальный Chromium 159.0.8153.0. Проверены открытие встроенного менеджера расширений, изоляция двух профилей и сохранение cookies и хранилищ после перезапуска. При недоступном HTTP-прокси тестовый сервер назначения не получил запрос.

## Назначение прокси из настроек профиля

В окне прокси профиля можно выбрать сохранённую запись библиотеки или ввести адрес вручную. Для адреса без схемы доступен выбор HTTP, HTTPS, SOCKS4 или SOCKS5. При выборе записи логин и пароль передаются существующему сервису назначения и шифруются через DPAPI. В сообщении об ошибке CSV указывается номер строки файла. Изменены `proxy_assign_ui.py`, `proxy_files.py`, `locales/en.json` и графический тест библиотеки. Прошли проверка исходников, графический сценарий назначения двух записей с одним адресом и разными учётными данными и 20 тестов импорта, парсинга и хранения. Ядро и движок запуска в этой правке не менялись.

## Диагностика ошибок импорта прокси

При ошибке импорта показываются номер строки с учётом пустых строк и причина отказа. В сообщение не включаются введённые логин и пароль. Добавлена поддержка записи с явной схемой перед host:port:login:password и завершающего слеша в URL сервера. Пройдены 20 проверок парсера, импорта и библиотеки прокси. Скриншот не содержит исходную строку, поэтому причину конкретного отказа и доступность сервера пользователя установить по нему нельзя.

## Менеджер профилей и прокси · 26 ноября 2026

Обновлён существующий менеджер на Python 3.12 и Tk. Перед правками сохранена контрольная точка исходников `outputs/source-checkpoint-20261126-013256.zip`. Работа велась в каталоге менеджера. Для проверок использовались временные профили и имеющийся Windows Chromium.

**Архитектура.** В качестве референса изучены навигация по сущностям, управление таблицами и разделение хранения, диагностики и транспорта прокси в [исходном проекте на ревизии 0755684](https://github.com/donutbrowser/donutbrowser/tree/075568400cddfc19fe75f0f711cf9ae39b229006). Компоненты React/Tauri и Rust-код под лицензией AGPL-3.0 в Extrad не копировались. Страницы и таблицы реализованы средствами Tk, хранение использует SQLite и Windows DPAPI. Для запуска используются существующие Lifecycle и Chromium. В поставку не добавлялись другой движок, подписки, платные API, сторонняя авторизация или телеметрия.

**Работа с профилями.** В навигации появились группы и расширения. Группы используют существующие папки, показывают число профилей и открывают отфильтрованную таблицу. Расширения открываются на встроенной странице выбранного профиля. Редактор разделён на вкладки профиля и подключения. Настройки столбцов сохраняются отдельно для профилей и прокси. Уведомления отражают результаты операций. При дублировании профиля с авторизацией создаётся отдельная зашифрованная запись прокси.

**Прокси.** Импорт поддерживает четыре схемы, вставку из буфера и файлы TXT/CSV. Доступен автоматический предпросмотр. Проверка измеряет время HTTPS-запроса через выбранный прокси. После получения IP менеджер запрашивает геоданные тем же маршрутом и сверяет адреса. Таблица показывает страну, регион и город при наличии, время проверки и профили с теми же учётными данными. Одинаковые адреса с разными паролями различаются. Отдельное окно диагностики показывает этап сбоя. SOCKS4 передаёт User ID, для имён назначения используется SOCKS4a. SOCKS4 не поддерживает пароль, IPv6-адрес назначения или UDP. Импорт ограничен 500 строками за операцию, в библиотеке сохраняется прежний локальный предел 2000 активных записей.

**Основные файлы.** Интерфейс и перевод — `workspace_ui.py`, `workspace_directory.py`, `workspace_summary.py`, `appearance.py`, `localization.py`, `locales/en.json`, `notifications.py`, `table_controls.py`, `dashboard.py`, `ui.py`, `entry_edit.py`. Профили и маршрут — `service.py`, `store.py`, `model.py`, `lifecycle.py`. Библиотека и транспорт — `proxy_files.py`, `proxy_check.py`, `proxy_geo.py`, `proxy_library.py`, `proxy_library_ui.py`, `proxy_ui.py`, `proxy_assign_ui.py`, `proxy_vault.py`, `proxy_settings.py`, `proxy_relay.py`. Все перечисленные модули расположены в `exradrect/`.

**Проверки.** Прошли 210 тестов unittest. Пройдены 16 сценариев `*smoke.py` с реальными окнами Tk и отдельный `ui_action_audit`; часть сетевых и clipboard-границ в них заменена стендами. Реальный Chromium прошёл 12 сетевых сценариев: успешный запрос с учётными данными, без них и отказ при неверных данных для HTTP, HTTPS, SOCKS4 и SOCKS5. При отказах тестовый сервер назначения не получил запроса. Подробности — `outputs/proxy-routing-latest.json`. Два профиля отдельно подтвердили изоляцию данных и их сохранение после перезапуска. Через менеджер открыт и проверен DOM встроенного chrome://extensions/. Для этой проверки исходная конфигурация профиля была сверена после открытия. Проверка менеджера на месте — `python tools/build.py`; запуск с имеющимся ядром — `launch-compiled.cmd`.

**Границы проверки.** Локальные сетевые стенды подтверждают работу маршрутов и авторизации. Доступность сервера конкретного провайдера, живые ответы GeoIP и WebRTC в этот прогон не входят. В английском режиме переведены основные рабочие разделы, отдельные расширенные диалоги, справка и сообщения остаются на русском. Для уже открытого профиля без управляющего соединения менеджер предлагает открыть chrome://extensions/ в его окне. Основное окно Tk и Chromium проверены отдельно; дополнительная проверка двойного запуска через командный файл не выполнена из-за лимита автоматического согласования.

## Папки, логотип и журнал Extrad

Светлый фон PNG скрывается при отображении. Папки хранятся в SQLite и могут быть пустыми. При создании доступны цвет и значок. История показывает события из четырёх локальных файлов журнала и фильтр периода, изменения конфигурации доступны отдельно. Проверены действия папок и восстановление версии в Tk на временных профилях. Время посещения сайтов и полный аудит действий Chromium не собираются.

## Визуальный ребрендинг Extrad

Менеджер использует название Extrad и знак из присланного PNG в навигации, на стартовом экране и в значке окна. Для нового хранилища выбрана графитовая тема с фиолетовым акцентом. При наличии сохранённой темы используется выбор пользователя. Из пустого списка доступны создание профиля, переход к прокси и восстановление копии. Проверены рабочее окно, действия профиля, редактор и сохранение оформления в реальном Tk с временными данными. Ребрендинг относится к менеджеру, встроенные страницы Chromium в эту правку не входят.

## Оформление рабочего пространства — 24 ноября 2026

В боковой панели кнопка «Настройки» открывает выбор светлой или тёмной темы, акцента, высоты строк и видимости диаграммы. Там же доступен выбор исполняемого файла Chromium. Настройки вида сохраняются в `appearance.json` в хранилище менеджера. Системные диалоги выбора файла оформляет Windows.

Диаграмма учитывает все профили вне корзины, даже если в таблице действует фильтр. Отдельно видны работающие и остановленные профили, операции в процессе и профили, требующие проверки. Тема применяется к главному окну, библиотеке прокси, формам и уже открытому редактору параметров. Проверены переключение с несохранённым текстом в редакторе, сохранность выбора строки, отмена, запуск нового менеджера с сохранённым оформлением и возврат к исходному виду. Для проверок использовались временные хранилища. Изменения относятся к интерфейсу менеджера.

## Рабочее окно и запуск — 24 ноября 2026

Обновлено главное окно менеджера. Пустой список профилей предлагает восстановить копию, при пустом поиске доступен сброс фильтров, из пустой корзины можно вернуться к профилям. Обновление списка сохраняет выбранную строку и клавиатурный фокус. В корзине доступны восстановление и окончательное удаление с подтверждением. Счётчик библиотеки прокси обновляется при вводе поискового запроса. Команда запуска определяет расположение ядра относительно папки менеджера.

В редакторе режима WebRTC недоступные для выбранного ядра кнопки имеют пояснение. «Прокси UDP» также требует назначенного SOCKS5. В окнах назначения прокси выбор нового режима UDP доступен при наличии регистрации этой возможности. Проверка хешей при запуске остаётся обязательной для нативных возможностей. Регистрация и файлы ядра не менялись.

Проверки выполнялись с временными данными. Через `launch-compiled.cmd --data` открыто и закрыто настоящее окно менеджера. Отдельно из менеджера запущен профиль со штатной средой, оконный Chromium загрузил страницу локального сервера, после команды закрытия профиль перешёл в состояние «Остановлен» с подтверждённым сохранением. Четыре профиля прошли проверку разделения cookies, localStorage, IndexedDB и Cache Storage и повторное открытие. Локальные HTTP CONNECT и SOCKS5 прошли проверки правильного и неверного пароля. Недоступный HTTP-прокси не пропустил прямой запрос. Первые одновременно запущенные браузерные проверки завершились по тайм-ауту, последовательный повтор прошёл. Причина первого тайм-аута не установлена.

Прошли 200 модульных тестов, проверки Tk для рабочего окна, действий профиля, библиотеки прокси и редактора настроек. Внешний прокси пользователя в прогоне не участвовал. Режимы «Подмена», «Отключить» и «Прокси UDP» ожидают успешной браузерной приёмки. Оценка сторонними антифрод-системами не входила в проверку.

## Прокси, окончательное удаление и резервные копии

- В корзине доступна команда «Удалить навсегда» для одного выбранного профиля. После подтверждения и проверки процессов удаляются локальный каталог профиля, запись и история в SQLite, файл его пароля прокси и сохранённый диагностический отчёт. При ошибке файловой системы профиль остаётся в корзине с возможностью повторить удаление. Незавершённое окончательное удаление нельзя отменить восстановлением из корзины. Отдельные архивы и библиотека прокси сохраняются.
- Новые копии включают DPAPI-защищённый пароль назначенного прокси. При восстановлении секрет проверяется на соответствие адресу прокси и сохраняется под новым ID. Старые архивы без пароля по-прежнему открываются, интерфейс указывает, если прокси нужно назначить заново. Сохраняются ограничения текущего формата: та же учётная запись Windows, совпадающий SHA-256 исполняемого файла ядра и 127 МиБ исходных данных.
- Менеджер записывает политику WebRTC в профиль перед запуском. На этом ядре флаг запуска сам по себе не применял политику в рендерере. Chromium подтвердил `disable_non_proxied_udp` и `nonproxied_udp: 0` для защищённого режима, `default` и `nonproxied_udp: 1` для явно выбранного реального режима. Удаление SOCKS5 или замена его на HTTP/HTTPS сбрасывает несовместимый режим «Прокси UDP» в защищённый.
- Собранный Chromium прошёл проверки локальных HTTP CONNECT и SOCKS5 с авторизацией. Неверные пароли и недоступный HTTP-прокси не дали прямого запроса на тестовый origin. TLS адаптера проверен с локальным сертификатом и отклонением недоверенного сертификата. Работу внешнего провайдера и утечки за пределами стенда не проверяли.
- Отдельный тест «Прокси UDP» остался заблокирован. NetLog Chromium показывает отправку UDP на loopback, но шлюз Python не получил пакеты и не открыл UDP ASSOCIATE. Причина разрыва между ними не подтверждена. Sandbox и TLS не изменялись, capability UDP не зарегистрирована.
- Прошли 200 unit-тестов, проверки интерфейса профилей, кнопок и библиотеки прокси. На новом временном профиле в Chromium проверены создание копии во внешней для хранилища папке, окончательное удаление оригинала, восстановление cookies, localStorage, IndexedDB и Cache Storage под новым ID, а также расшифровка восстановленного пароля прокси.

## Создание профиля со штатной средой Chromium

В форме «Создать профиль» появился флажок «Штатная среда Chromium». При выборе профиль сохраняется без переопределений среды. Дополнительно заданный прокси сохраняется независимо от флажка. Проверки Tk подтвердили сохранение новой настройки, работу обычного создания и сохранность ранее созданного профиля. Два временных профиля со штатной средой прошли проверку изоляции и восстановления данных в собранном Chromium, а тест отказа HTTP-прокси подтвердил отсутствие запроса к локальному адресу назначения.

## Локальная проверка 100 профилей — 2026-11-18

Исправлен разбор результата в `tests/browser_checks.py`: прежний тест находил строку RESULT внутри ещё выполняющегося HTML-скрипта и передавал её в JSON-декодер. Новый тест ждёт готовый текст из DOM через локальное подключение к Chromium. Параметр `--profiles 100` проверяет временные профили со штатными параметрами на loopback-стенде.

Собранный Chromium прошёл проверку изоляции cookies, localStorage, IndexedDB и Cache Storage в 100 из 100 временных профилей. Десять из них повторно запущены с проверкой сохранности данных. Отказ локального HTTP-прокси дал `ERR_PROXY_CONNECTION_FAILED`, запросов на целевой сервер не было. Прошли 195 unit-тестов. Пользовательские профили не открывались для теста, генератор и ядро не менялись, внешние антифрод-проверки не выполнялись.

Отдельный запуск Chromium с окном и штатной средой показал версию ядра `159.0.8153.0`, сокращённый User-Agent `Chrome/159.0.0.0` и `navigator.product = Gecko`. Высота физического экрана и доступная высота на этом ПК составили 1080 и 1032 соответственно. Это наблюдение для данного ПК, а не универсальное правило для Windows.

## Генерация отпечатков по четырём примерам — 2026-11-18

При создании профиля с проверенным ядром модель, число логических потоков и память выбираются вместе: Radeon 610M / 8 / 8 ГБ, Radeon 680M / 20 / 8 ГБ, Radeon 890M / 20 / 4 ГБ или RX 6400 / 12 / 8 ГБ. Кнопка генерации использует те же сочетания при включённых метаданных GPU. User-Agent использует фактический major Chromium. Сохранённые профили не перегенерировались. Экран новых профилей остаётся 1920×1080. ClientRects, подмена имени хоста и MAC и отдельная защита от сканирования портов в эту правку не вошли.

Прошли 195 unit-тестов и проверки интерфейса каталога и генерации. В собранном Chromium для всех четырёх наборов проверены версия в User-Agent, hardwareConcurrency, deviceMemory и согласованные метаданные WebGL/WebGPU.

## Настройки новых профилей — 2026-11-18

Быстрое создание, новый профиль через редактор и создание первого профиля в папке используют общие значения. WebRTC по умолчанию блокирует прямой UDP. Пояс, геолокация и язык берутся по IP, геолокация запрашивает разрешение, язык интерфейса следует языку профиля. Размер экрана 1920×1080, масштаб 100%. При наличии подтверждённых возможностей ядра выбираются AMD Radeon 610M с WebGPU на основе WebGL, синтетические тестовые медиа и фильтр голосов по языку ru. ClientRects и WebGL Image недоступны. Сохранённые настройки прежних профилей не изменялись.

Прошли 194 unit-теста и два Tk smoke-теста. Во временном профиле с собранным Chromium подтверждены метрики экрана, часовой пояс и язык из локальной GeoIP-фикстуры, состояние permission prompt и связанные метаданные WebGL/WebGPU. Внешний GeoIP в этой проверке не вызывался.

## Каталог WebGL и WebGPU — 2026-11-18

Добавлено 47 уникальных пар Vendor/Renderer из списка пользователя: AMD — 7, Intel — 5, NVIDIA — 35. Имена прежних профилей и ключи их GPU сохранены. Точные повторы исключены, варианты с разными Device ID или версиями Direct3D доступны отдельно. WebGPU в режиме «На основе WebGL» использует вендора и описание той же модели. Настройка относится к метаданным API, физический рендеринг и лимиты GPU определяет оборудование.

Прошли 193 unit-теста и Tk smoke-тест выбора всех 54 записей каталога, фильтрации по вендору и повторного открытия сохранённого профиля. В собранном Chromium проверены WebGL, WebGL2 и WebGPU в странице, iframe и dedicated worker для RX 7800 XT, Intel HD 515, RTX 4090 и GTX 750 Ti с D3D9Ex. Ядро не пересобиралось, изменения внесены в каталог менеджера.

## Восстановление сборочной среды на новом ПК — 2026-11-18

После добавления точного пути собранного ядра в исключения Windhawk Chromium снова запускается. Нативные проверки прошли и зарегистрировали CPU, идентификацию Windows, память, WebGL, WebGPU, Canvas, автономное аудио, список шрифтов и голосов, синтетические медиа. На новом бинарнике временные профили через CDP подтвердили изоляцию cookies, localStorage, IndexedDB и Cache Storage и сохранение данных после полного закрытия браузера. Отдельная проверка недоступного HTTP-прокси получила `ERR_PROXY_CONNECTION_FAILED` без запросов на локальный origin. Старый HTML-парсер `tests/browser_checks.py` ошибся на первом запуске теста; фактические данные временных профилей проверены через чтение DOM по CDP.

WebRTC остаётся частично непроверенным. В проверке UDP DataChannel не обменялся данными, стенд не увидел UDP ASSOCIATE и вернулись ICE-ошибки 701. В проверке подмены в ответе сохранился исходный адрес кандидата. `webrtc` и `webrtc_modes` для этой сборки не зарегистрированы.

Прямой запуск нового `chrome.exe` с отдельным временным профилем оставался на ранней стадии запуска до 60 секунд. Создавался только каталог Crashpad, DevTools не открывался. Контрольный `chrome-win\chrome.exe` открыл DevTools в том же тесте. CDB обнаружил в зависшем процессе поток Windhawk и стек загрузки DLL с кадрами модуля Windhawk. Для проверки этой гипотезы нужно исключить только собранный Exradrect chrome.exe из внедрения Windhawk и повторить запуск. Настройка Windhawk доступна для записи только с правами администратора. Sandbox, TLS, профили и регистрация возможностей не изменялись.

Компиляция завершилась, новый `out\Exradrect\chrome.exe` создан. Приёмка нового ядра остановилась до проверки функций. Повторный запуск с временными профилями воспроизвёл отсутствие ответа `Browser.getVersion` через pipe. Через loopback контроллер также завершился по тайм-ауту. Старые подтверждения не применяются к новому бинарнику. Причина отсутствия ответа пока не установлена. Настройки профилей и регистрация возможностей не изменялись.

Повторная синхронизация с `src@unmanaged`, включая hooks, завершилась с кодом 0. GN сгенерировал 36 971 цель. Для четырёх восстановленных файлов Blink обновлены исходные хеши manifest после сверки с Git HEAD и точного совпадения заново рассчитанных байтов патчей с подготовленными. Проверка manifest прошла, патчи применены и Siso начал сборку `chrome`. Журнал — `outputs/chromium-build-current.log`. Результат компиляции и проверки в браузере пока ожидаются.

Текущая цель — сборка Chromium с пятью режимами WebRTC и проверка надёжности профилей в браузере. Проверки профилей охватывают изоляцию cookies и хранилищ, восстановление сессии после перезапуска и отсутствие прямого подключения при отказе назначенного прокси. «Переадресация» в текущем коде блокирует прямой UDP, а отдельная реализация Google Forwarding из примера отсутствует. Для «Прокси UDP» требуется поддержка SOCKS5 UDP ASSOCIATE сервером. Проверки новой сборки предшествуют регистрации возможностей.

Первая синхронизация остановилась на локальных изменениях исходного дерева. После сверки HEAD с закреплённой ревизией повторная синхронизация запущена с `src@unmanaged`, чтобы сохранить исходное дерево и загрузить зависимости и инструменты из DEPS. Журнал — `outputs/chromium-restore-sync.log`.

Повторная проверка после установки Visual Studio: `D:\Visual Studio`, версия 18.13.12412.241, обнаруживается через `vswhere -prerelease`. Предварительная проверка C++/ATL/MFC, SDK и Debugging Tools прошла. Компилятор MSVC и заголовки ATL/MFC присутствуют в выбранном по умолчанию наборе 14.52.37025. Синхронизация Chromium ещё выполняет Git-проверку исходного дерева. `clang-cl.exe` из Chromium пока отсутствует, сборка ядра ещё не началась.

- Установлены Python 3.12.10 x64 с Tk 8.6, Git for Windows 2.56.0.windows.4 в `D:\Extradrect Chorme\Git`, Windows SDK 10.0.28000.2957 и Debugging Tools 10.0.28000.2957. Windows зарегистрировала SDK в `D:\Programs`. Скрипт сборки использует этот путь как резервный и учитывает явно заданный `WINDOWSSDKDIR`. Предварительная проверка принимает текущий путь с пробелом и находит SDK. Она останавливается на отсутствии Visual Studio 2026 с C++/ATL/MFC. Запуск установщика Visual Studio из сессии заблокирован политикой среды.
- `depot_tools` скачан и инициализирован. Закреплённая ревизия Chromium — `586ab14421387016fcd09299e5779b944e09384c`. Восстановлены 301 621 отсутствовавший обычный файл из Git index без перезаписи существующих файлов. После восстановления отсутствующих обычных файлов не осталось. 203 отсутствующих Git-ссылки на зависимости были обнаружены до запуска `gclient sync --nohooks --no-history` на той же ревизии. Журнал синхронизации — `outputs/chromium-restore-sync.log`.
- Старый `out\Exradrect` и журналы Siso не перенесены. В рабочем checkout восстановлен исходный `field_mask.py` (11 317 байт, объявляет `class FieldMask`). Git blob совпадает с закреплённой ревизией, SHA-256 — `651C7FE7460883C914CC3E83A91B99690DEA90D2E6474C11702964F28EA34788`. Сборочной копии `pyproto` для сравнения нет. Причина прежнего сбоя и второй упавший target пока не установлены. Имеющийся `outputs/webrtc-build.log` содержит более ранние ошибки генерации Blink CSS. В восстановленном каталоге сборки создан `args.gn` для прежней конфигурации debug/component x64.
- На новом ПК прошли 192 unit-теста менеджера и `tests.ui_smoke` с реальным окном Tk. Новое ядро не собрано, проверки WebRTC в браузере не запускались, новые capabilities не зарегистрированы.

## Inspector protocol dependency path fix — 2026-11-14

The resumed full build found another unescaped-space depfile in V8 inspector protocol generation. Both V8 and Chromium inspector code_generator.py / concatenate_protocols.py now emit relative forward-slash dependencies with spaces escaped, instead of absolute paths containing the checkout name. Checked installer: tools/inspector_depfile_patch.py, also called by apply-native-core.cmd; originals are preserved. The actual failed gen/v8/src/inspector/protocol/Forward.h target rebuilt successfully (build exit 0). Full chrome build resumed again; no completed new core or runtime acceptance is claimed.

## Path and UI audit — 2026-11-14

Audited manager/tool launch paths, quoted build commands, current checkout/compiler/SDK locations and stale saved browser paths. All required selected paths exist. startup.browser_setting now detects a moved D:\ExradrectBuild core at the current sibling ExradrectBuild location and reports it without rewriting saved settings; missing browser executables now produce an actionable warning. Current build instructions show quoted commands and the new path.

Found and fixed MIDL failure MIDL1016 / error 267: its GN-captured environment retained a long, obsolete agent TEMP directory. apply-native-core.cmd now sets process-scoped TEMP/TMP to the project's .browser-tmp folder; tools/midl_temp_patch.py makes MIDL inherit those current paths. Actual iaccessible2 IDL target rebuilt successfully. Rust escaped-space and TS-proto launcher fixes remain installed and reproducible. Full Chromium compilation resumed with the short temp path; this is still not a verified new binary.

192 unit tests pass with one environment skip. All 13 real Tk smoke scenarios pass (workspace, proxy catalogue, paste, fingerprint controls, GPU selector, GeoIP drafts/preflight, summary/auth, timezone, environment persistence, privacy controls, blocked observation, base UI). One stale test referenced the removed old preset button and was adapted to the current editor; its persistence/concurrent-edit/reset assertions remain. Results: outputs/ui-audit-latest.json. Clipboard reads, network GeoIP and browser launch in these UI fixtures use controlled boundaries; no claim of actual external provider or Chromium acceptance. This is a bounded audit, not proof that every possible path/desktop interaction is error-free.

## TS-proto launcher paths containing spaces — 2026-11-14

The next full-build failure was client_variations_proto_gen: protoc-gen-ts_proto.bat invoked depot_tools' python3 shim, which broke on the space in the relocated checkout path. The launcher now invokes Chromium's pinned third_party/cpython3/host/bin/python3.exe using a quoted path relative to the batch file. The Python TS-proto wrapper now propagates Node's exit status rather than reporting success after Node failure. Originals are backed up beside the source files with .exradrect-spaces-original suffix. tools/protoc_launcher_patch.py applies these checked changes reproducibly; apply-native-core.cmd calls it before building.

Verification: the actual failed gen/components/variations/proto/client_variations.pb.h target rebuilt successfully, including its TS-proto generation action (exit 0). Full chrome compilation resumed separately; the new core is not yet verified or registered.

## Rust depfile paths containing spaces — 2026-11-14

Fixed the actual serde_core Rust failure after checkout relocation. rustc_wrapper.py split Make dependency lines with str.split(), splitting the escaped `Extradrect\ Chorme` path into two nonexistent dependencies. The wrapper now tokenizes escaped spaces, normalizes whole paths, re-escapes normalized paths, and retains strict GN sources/inputs verification. Original wrapper is backed up as rustc_wrapper.py.exradrect-spaces-original. tools/rust_depfile_patch.py installs the checked fix reproducibly and is called by apply-native-core.cmd.

Validation: actual failing serde_core depfile now matches GN sources; the failed serde_core rlib target and its build-script dependencies rebuilt successfully (3 executed steps, build exit 0). This confirms this Rust error is fixed, not a completed Chromium build. Full chrome build was resumed separately; see outputs/webrtc-build.log for its result.

## Native WebRTC modes implementation — 2026-11-14

Implemented and installed native source changes for PeerConnection constructor blocking (including Window/iframe realms) and egress-IP presentation masking across ICE candidate getters/toJSON, local session descriptions, promise/callback offer/answer SDP and candidate stats. Address-bearing ICE error events are suppressed in masking mode. Masking uses one fresh prelaunch connection GeoIP result, with proxy priority, and keeps non-proxied UDP disabled. Masking does not fabricate server-reflexive candidates, implement Google Forwarding or override upstream UDP denial; calls can fail because presented candidates differ from real routes. Protected/real/SOCKS5 UDP retain their existing meanings. The editor exposes all five choices; launch of the two new modes requires the new hash-bound webrtc_modes capability, which is NOT registered yet.

Validation completed: seven affected WebRTC C++ translation units pass clang syntax/semantic checks, with compiler path positive/negative controls. 190 Python unit tests pass (one environment skip); Tk mode selection and persistence smoke passes. New tools/verify_webrtc_modes.py checks constructor blocking in both realms, ICE presentation, candidate statistics and direct STUN isolation after a successful build. It has NOT run on a new binary yet. The existing UDP verifier remains required.

Build ATTEMPT FAILED before new binary/link verification: ACTION //third_party/blink/renderer/platform:color_data invokes the pinned third_party/gperf/bin/gperf.exe, which fails Windows CreateProcess with WinError 623 (illegal DLL relocation). This is a build helper execution failure in the agent process, not a C++ diagnostic. The full failed command/output is in the checkout's out/Exradrect/siso_output and siso_failed_commands.bat. Native capabilities were not registered and the old binary must not be called the new build. Do not disable Windows security/ASLR or browser sandbox to work around this. Run apply-native-core.cmd normally from Explorer outside this restricted agent session; it installs the reviewed sources, builds, runs existing acceptance tools plus verify_webrtc_modes.py, and registers only passing native capabilities. If Windows 623 persists there, the build dependency/runtime needs repair before continuing.

GN, SDK module map and system PCM were regenerated after the checkout move. Build paths and quoted autoninja.py invocation now target D:\Extradrect Chorme\ExradrectBuild. The build script runs all native acceptance suites because changed binary hashes invalidate prior capability registrations.

## Relocated Chromium checkout — 2026-11-14

Confirmed writable checkout at D:\Extradrect Chorme\ExradrectBuild\chromium\src. Updated source/build/verification launch paths after the move from D:\ExradrectBuild. GN regeneration succeeds with local Visual Studio/SDK environment. depot_tools autoninja.bat breaks on the space in the new path; apply-native-core.cmd now invokes autoninja.py with a quoted path. The baseline build was started and interrupted before compilation completed. No new WebRTC mode was implemented or registered in this step; five-mode request remains unfinished.

## WebRTC segmented selector — 2026-11-14

The light editor shows five buttons in reference order: Переадресация / Подмена / Реальный / Отключить / Прокси UDP. Tooltips now work for enabled as well as disabled segments. Переадресация is explicitly documented as the existing no-direct-UDP policy (protected), not an implemented Google Forwarding service. Spoof and full API disable remain disabled with explanations; no fake implementation is advertised. Real and strict SOCKS5 UDP retain their existing meanings. Existing saved modes and launch behavior are unchanged. The summary uses the new label with its no-direct-UDP meaning. Real Tk checks exercise button order, disabled states, selection and tooltip open/close.

## IP defaults and proxy settings — 2026-11-13

New profiles made through the normal editor, quick-create and new-folder paths default to IP-based timezone, approximate geolocation and languages. Generated environments use the same defaults. Existing stored profiles, imported configurations and restored backups are not migrated implicitly. Assigned proxy takes precedence over the OS/VPN route; failed GeoIP stops launch as before.

Both proxy assignment windows now include an enabled-by-default IP-localization checkbox and a WebRTC mode dropdown: “Без прямого UDP — любой прокси”, strict SOCKS5 UDP, or keep the current WebRTC mode. Assignment applies the requested settings together with the proxy in the existing metadata transaction; public endpoint and credentials handling remain unchanged. IP binding removes stale explicit timezone, coordinates, languages and UI locale; browser UI language follows the IP language. HTTP/HTTPS cannot be assigned strict SOCKS5 UDP. The fingerprint editor also has a “Связать локализацию с IP прокси / VPN” action; changes require Save and profile restart.

“Без прямого UDP” uses Chromium's existing disable_non_proxied_udp policy and does not fabricate STUN candidates. It does not promise a proxy IP in STUN for servers that prohibit UDP; strict UDP still fails on REP 0x02/0x07. No automatic direct fallback or textual ICE spoofing was introduced. Real provider/Chromium routing remains unverified in this environment. Four new backend regression tests and four real Tk smoke scenarios pass. Full suite: 187 tests, OK with one pre-existing environment skip.

## SOCKS5 UDP preflight diagnostics — 2026-11-13

The launch error previously combined authentication, DNS, timeout, protocol and UDP rejection into one generic message. SOCKS5 UDP replies now retain REP codes and distinguish malformed protocol headers; the launcher displays safe, specific reasons and the manual alternative “Без прямого UDP”. No automatic mode switch or direct UDP fallback was added. The server's 0x07 reply means command unsupported; a timeout does not establish lack of UDP support. Local authenticated socket fixtures confirm rejection code 0x07 versus invalid credentials and continued absence of direct fallback. User's real proxy was not contacted, so the exact cause in the supplied old screenshot remains unknown.

## Proxy import paste fix — 2026-11-13

The new bulk-import Text widget and tags field were missing the project's explicit Windows editing bindings. Installed the shared clipboard handler (Ctrl+V using physical V in Latin/Russian layouts, Shift+Insert, Paste virtual event, right-click menu and select-all), added a visible Paste button and initial focus on the multiline field. Existing profiles and proxy records are unchanged. The actual import-window Tk regression covers all paste paths, multiline input and selection replacement using a mocked clipboard boundary; this does not claim OS clipboard availability in restricted processes.

## Proxy catalogue — 2026-11-13

The light Proxy page now has an independent SQLite catalogue (up to 2000 active entries), bulk import (up to 500 lines), HTTP/HTTPS/SOCKS5, IPv4/bracketed IPv6, URL and host:port:user:password syntax, encrypted rotation URL storage, tags, notes, credential-aware optional deduplication, search/status filters, checkboxes, endpoint/auth editing, assignment to a stopped profile, public export, removal/undo and background checks limited to four workers. Existing profile endpoints remain visible without migration. Profile counts explicitly mean profiles with the same public endpoint; they do not assert identical passwords. Removing/editing a catalogue record does not rewrite already assigned profiles.

Catalogue passwords and rotation URLs are DPAPI-encrypted BLOBs; exports and previews omit passwords/tokens. Results use revision guards to ignore checks arriving after edits/deletion. HTTP and SOCKS5 use existing authenticated transports. HTTPS upstreams now use a loopback SOCKS adapter with verified TLS to the proxy, including authentication inside TLS; launch, checker and GeoIP share this path. No direct fallback is added. Chromium binaries, native capability registration, profiles/cookies and OS settings are unchanged.

Validation: 182 unittest cases pass (one pre-existing environment skip); real local socket fixtures cover authenticated HTTP/SOCKS5, HTTPS upstream transfer, rejection of untrusted upstream certificates, end-to-end target TLS and no direct fallback. Real Tk checks cover bulk preview/save, DPAPI assignment, asynchronous result display, edit window, delete/undo, page switching and 1100px width. The workspace smoke test also passes. The table and import form were inspected in disposable UI windows. These tests do not prove external provider availability or Chromium's live route.

Not implemented: SSH tunnels, proxy purchase/renewal, automatic rotation requests and IP2Location/ip-api/IPFoxy integrations. Unsupported providers/types are disabled with explanations; the working checker is the fixed HTTPS ipify endpoint. Rotation URLs are stored encrypted only. No actual user proxy/provider credentials were used for verification. Restart the manager with launch-compiled.cmd to load changes; no Chromium rebuild is needed.

## JavaScript local-time consistency

IP timezone is applied before page navigation. Manual observation now captures Date local/UTC/offset and Intl local time; the light summary displays measured JavaScript time and UTC offset. The diagnostic page compares the same instant in the requested IP timezone. UTC/system clock are not modified. Language follows the same GeoIP response when IP mode is selected; explicit manual settings keep priority.

176 unit tests OK (1 environment skip), including V8/Node winter/summer Tallinn offsets and unchanged UTC, plus GeoIP-to-timezone/language configuration. Real Chromium/VPN behavior remains unverified in the assistant environment. No background audits, workers or C++ changes added. See [IP-MODE-FIX.md](IP-MODE-FIX.md).

## IP-mode fix after stable-editor rollback

No-proxy IP mode no longer silently removes timezone/language/geolocation overrides. One prelaunch GeoIP result is required and applied, using an assigned proxy first or the OS/VPN route when no proxy is configured. Failure stops launch; manual/device choices remain. No post-launch audits, diagnostic servers or worker hooks restored. See [IP-MODE-FIX.md](IP-MODE-FIX.md).

174 unit tests OK (1 environment skip) plus a real Tk preflight test using a controlled resolver. The live GeoIP call from the assistant environment was blocked, so actual VPN/Chromium acceptance remains unverified. No core rebuild, profile rewrite or capability registration change.

## Stable-editor rollback

Late automatic fingerprint audits, Chromium GeoIP rechecks, localization logs, shader probes, per-profile HTTP servers and their proxy exceptions removed from normal launch. The light editor remains. No-proxy Auto returns to device values without network lookup; proxy Auto remains. Existing GPU keys retained solely for profile compatibility. Production CDP filters no longer pause workers; a failed new target no longer closes the entire live browser. Startup validation remains fail-closed.

169 unit tests OK (1 environment skip) and six editor/privacy/timezone/GeoIP/summary/observation Tk checks are the validation target. Actual long-running Chromium stability remains unverified. args.gn confirms is_debug=true/is_component_build=true; binaries, native registration, user profiles and credentials were not changed. See [STABLE-EDITOR.md](STABLE-EDITOR.md). Older notes below are historical and may describe removed features.

## Diagnostic origin crash fix

The reported DCHECK compares opaque null and file origins during worker startup. The manager diagnostic page used file:// plus a Blob worker. It now uses an owned 127.0.0.1 HTTP origin and a static same-origin worker; direct file opening does not start a worker. Only the owned diagnostic port is excluded from a configured proxy; all previous bypass rules remain. See STABLE-EDITOR.md (supersedes the removed HTTP-origin workaround).

Real regression invocation was BLOCKED before browser configuration (Chromium exit 4294930433), so actual core acceptance remains unverified. 180 unit tests OK (1 environment skip); loopback resources and proxy exception scope are tested. No C++ origin checks, sandbox, TLS or core capability registrations changed. Restart the manager/profile; no rebuild required.

## Журнал локализации и сравнение WebGL

Добавлены источник/IP/время GeoIP и параметры каждого запуска, автоматическое фоновое чтение настроек Chromium и независимый запрос GeoIP из браузера. Ожидание, совпадение и виды расхождений разделены; отчёты привязаны к запуску и конфигурации. Сводка отдельно показывает выбранные и измеренные значения. Подробности: STABLE-EDITOR.md (automatic audits removed).

Сравнение WebGL запускает реальный GPU и выбранный пресет в отдельных временных профилях, сохраняя ошибки, пиксели, лимиты, расширения и SystemInfo. Реальные попытки real/amd_vega8 завершились BLOCKED: тайм-аут Browser.getVersion и код выхода Chromium 4294930433. Исправление драйвера или замечания чекера не объявляется выполненным. 177 модульных тестов OK (1 пропуск из-за среды); автоматический аудит и существующие Tk-проверки PASS. C++, sandbox, TLS и регистрация возможностей не менялись.

## Локализация по IP: системный VPN и приоритет прокси

Режим «На основе IP» использует назначенный прокси, а без него — маршрут ОС/VPN. Ошибка прокси не переключает запрос на системный маршрут. Для EE формируется et-EE,et,en-US,en; --lang=et инициализирует Chromium/ICU, когда язык интерфейса следует языку профиля. Ручные/системные режимы сохраняются. Запрос повторяется перед каждым запуском; изменения на лету нет. Подробности: STABLE-EDITOR.md (system-route GeoIP removed).

Проверки: 171 модульный тест OK (1 пропуск из-за среды), реальные Tk-проверки асинхронного запуска без прокси, часового пояса, GeoIP, редактора и сохранения — PASS. Реальный GeoIP-запрос заблокирован в среде помощника; результат на пользовательском VPN/Chromium не подтверждён. C++ и регистрация возможностей не менялись.

## Каталог и диагностика GPU — 12 ноября 2026

Каталог Windows/D3D11 расширен с 3 до 7 пар: AMD Vega 8, Intel UHD 620/630, NVIDIA GTX 1650 добавлены к существующим моделям. Пары атомарные, Renderer фильтруется по Vendor, сводка обновляется после выбора Renderer. Это нормализованные шаблоны метаданных, без эмуляции аппаратных возможностей. Старые профили и регистрация ядра не изменены.

Диагностика WebGL1/2 дополнена компиляцией/сборкой шейдеров и отрисовкой; исправлена очистка ресурсов. Добавлен `verify-webgl.cmd` и подробности в [GPU-CATALOG.md](GPU-CATALOG.md). Реальный запуск в среде помощника заблокирован завершением Chromium (4294930433) до получения API-результата. Драйвер и внешние сайты не объявляются исправленными или прошедшими проверку.

Проверки: 166 модульных тестов OK (1 пропуск из-за ограничений среды), включая JS fault injection: сбой компиляции/link, неправильные пиксели, недоступный контекст, GL error и ошибка cleanup. Реальные Tk-выборы всех 7 записей, фильтр Vendor, ограничения CPU/RAM, сводка и save/reopen — PASS. Это не приёмка GPU-драйвера.


## Светлое окно настроек

[Редактор параметров](FINGERPRINT-SETTINGS.md). Перезапустите менеджер через `launch-compiled.cmd`; пересборка Chromium не требуется.
# Текущее состояние рабочей папки Exradrect

## После «ботов нет»: timezone mismatch и WebGL

Новый пользовательский скрин показывает «Обнаружение роботов: нет». Остались Europe/Tallinn по IP против Asia/Novosibirsk по JS и замечание WebGL с Microsoft Basic renderer. По скриншоту причина именно WebGL-замечания не установлена.

Добавлен реальный Auto timezone перед каждым запуском через назначенный proxy (опциональный timezone_mode=proxy; device/manual сохранены). GUI preflight фоновый, с отменой и проверкой исходной конфигурации; ошибка GeoIP не запускает профиль с системным поясом. Runtime timezone передаётся до навигации без перезаписи Auto в базе; диагностика сравнивает effective environment. Старые профили автоматически не мигрируют.

Генератор новых профилей теперь оставляет GPU реальным, ручные GPU-пресеты остаются явным выбором. Кнопка «Использовать реальные GPU-данные» убирает override из черновика. Добавлены фактический GPU через SystemInfo и clear/readPixels/getError/context-loss WebGL пробы. Это диагностика: исчезновение внешнего WebGL-замечания не заявляется.

160 unit-тестов OK с одним owner-table skip; UI timezone/GeoIP/privacy/observation и JS syntax/build.py PASS. Источники: docs/TIMEZONE-GPU.md. Пересборка не нужна; C++/native registry/пользовательские данные не переписывались. Требуется выбрать Auto/real GPU в текущем профиле, сохранить и перезапустить, затем повторить внешний checker. Внешний GeoIP/новая WebGL приёмка пока отсутствуют.


## После полного PASS: рабочий запуск и WebDriver

Пользовательская сборка теперь успешна; memory/GPU, privacy, identity, Canvas и WebRTC UDP приёмки pass. Реальный native-core.json содержит 11 возможностей; canvas/webrtc отчёты проверены. Затем BrowserScan отметил WebDriver.

Причина: менеджер добавлял --remote-debugging-pipe; текущий runtime_features.cc включает для него AutomationControlled. Исправлен рабочий Lifecycle: используется loopback WebSocket debugger с явно заданным ненулевым портом. Нативный navigator.webdriver не переопределяется и JS-инъекции нет. Настройки профиля и ожидание CDP ack перед навигацией сохранены. Проверяются loopback bind и принадлежность порта Popen PID через WinAPI; при отказе нет подключения к чужому процессу.

156 unit-тестов OK, один skip из-за запрета GetExtendedTcpTable в sandbox агента (error 5); протокол/порядок/отказы и parser WinAPI проверены fixtures. Агентский browser audit blocked на контрольном pipe / Browser.getVersion, отдельно outputs/window-launch-agent-check.json. Новый BrowserScan verdict не подтверждён. Инструкция: docs/WINDOW-LAUNCH.md; дополнительная приёмка без сборки — verify-window-launch.cmd. Нужно полностью закрыть старые окна профиля/менеджер и заново открыть через launch-compiled.cmd. C++/бинарники/профили/registry не менялись.


## Исправление остановки image_data_buffer.obj / unsafe-buffer

Пользовательская сборка остановилась до линковки и API-приёмок: image_data_buffer.cc, создание base::span из сырого указателя, function introduces unsafe buffer manipulation. Предыдущий syntax PASS оказался недостаточным: файлы проверялись по staging-пути вне Chromium source root, поэтому path-sensitive unsafe-buffers plugin не применял штатные правила. Это ошибка нашей предварительной проверки, не ошибка пользовательской среды.

Исправлен Canvas-код: память получаем штатным gfx::SkPixmapToWritableSpan; строки и пиксели выделяются ограниченными subspan с учётом rowBytes. Убраны арифметика сырых указателей и UNSAFE_BUFFERS-конструкция. Обновлён staged source/manifest; read-only check показывает один файл к замене. Оригинальные backups, профили, credentials и capability registry не переписывались.

Проверка C++ теперь читает staged-файлы через VFS overlay по исходным относительным путям ../../third_party/... с обычными флагами текущего Ninja. Checkout остаётся read-only, compiler output files не создаются. Сообщение plugin bad test against path теперь делает проверку неуспешной. Негативный контроль на временной копии установленного ошибочного файла воспроизводит тот же unsafe-buffer error; исправленный Canvas проходит. Артефакт: outputs/native-unsafe-buffer-regression.json.

Все 19 файлов прошли повторную проверку с исходными относительными путями и проверкой отсутствия bad test against path. Добавлен обязательный compiler self-test: безопасный span принимается, сырой pointer/span отклоняется; при провале контрольных проб инструмент не выдаёт misleading PASS. 151 unit-тест и tools/build.py PASS. Это ещё не успешная полная сборка или runtime-приёмка. Следующий шаг — повторный apply-native-core.cmd: он заменит один известный файл и продолжит инкрементальную сборку без очистки out/профилей. Новые Canvas/WebRTC возможности по-прежнему не зарегистрированы до фактических API pass.


## Canvas + нативная маршрутизация ICE/WebRTC через SOCKS5 UDP

Добавлены Python SOCKS5 UDP ASSOCIATE, локальный стандартный UDP relay и отдельный WebRTC gateway, а также 9 новых C++/header targets и обновлённая передача переключателей. Staged-набор теперь содержит 19 файлов (10 изменений относительно текущего checkout). Новый бинарник не собран и не принят. Подробности/ограничения — docs/CANVAS-WEBRTC-UDP.md.

Canvas: нативный стабильный идемпотентный шум непрозрачного цветного RGBA8/BGRA8 readback и экспорта, crop и Offscreen/worker. Это не полный GPU/float/HDR/WebGL readPixels. WebRTC: P2P UDP на loopback gateway → настоящая SOCKS5 UDP ассоциация; внутренний kNoHost сохраняет реальные srflx/relay. Нет текстовой подмены ICE адресов; кандидат получается из реального STUN после прокси. Нативный транспорт IPv4; QUIC не включён, HTTP upstream UDP не поддерживает. При отказе CMD=3 профиль не запускается; прямого UDP fallback нет.

Все 19 staged C++/header файлов прошли syntax/semantic checks. 151 unit-тест, UI privacy smoke, syntax новых JS-проб и tools/build.py PASS. Реальные локальные UDP обмены и отказы подтверждены тестами; это не браузерный runtime PASS. Новые canvas/webrtc реальные браузерные попытки агента blocked на старте Chromium (4294930433), сохранены отдельно. Пересборка/линковка и новая пользовательская приёмка ещё необходимы.

Новые capabilities canvas_rgba8 и webrtc_socks5_udp включаются только после независимых фактических браузерных приёмок и привязки к хешам 8 бинарников, включая network service. Существующая семифайловая регистрация сохраняет прежние 9 возможностей, но не даёт новые. Профили/credentials/native-core.json не изменены. Следующий шаг — apply-native-core.cmd в обычной Windows-сессии (checkout вне разрешённой области записи агента). Скрипт пересобирает и вызывает все пять групп приёмки.


## Подбор языка, timezone и примерных координат через прокси

Добавлены proxy_geo.py и кнопка в редакторе отпечатка. Фоновый запрос через назначенный HTTP/SOCKS5 upstream к фиксированному ipwho.is с проверкой HTTPS; DPAPI credentials не передаются целевому сервису. Ручные значения сохраняются, неполные/ошибочные ответы и приватные IP отклоняются, прямого fallback нет. Координаты только opt-in и с условной точностью 100 км. Изменения остаются черновиком до сохранения. Это подбор по кнопке; автоматического обновления при каждом старте пока нет.

140 unit-тестов, новый tests.ui_geoip_smoke и tools/build.py PASS. Транспорт GeoIP проверен управляемыми ответами; настоящий внешний сервис через пользовательский прокси не проверен. Инструкция и ограничения — docs/PROXY-GEOIP.md. Chromium и native-core.json на этом шаге не менялись.

Из запрошенного списка уже доступны нативные CPU/Windows identity, реальный GPU при выборе «Реальный» и ввод proxy URL с авторизацией (секреты остаются в DPAPI/relay). В этом шаге добавлен GeoIP. Нативные Canvas, подмена ICE с правильной маршрутизацией и SOCKS5 UDP ASSOCIATE ещё не реализованы; флаги чужого ядра не добавлялись как фиктивная поддержка. Полной эквивалентности CloakBrowser пока нет.


## Сравнение CloakBrowser: экран и форматы прокси

Локальная папка CloakBrowser содержит MIT-обёртки, но не C++-исходники/patch-файлы Chromium. Подробное сравнение: docs/CLOAKBROWSER-COMPARISON.md. Закрытое ядро и его маркетинговые claims не переносились. Наши 9 принятых возможностей сохранены; текущие user identity-отчёты подтверждают Windows 10/11 pass (87 совпадений, 9 непроверяемых HTTP hints на конфигурацию).

Исправлено: экран новых профилей по умолчанию реальный; генерация в редакторе сохраняет выбранный manual/real режим. Существующие конфигурации не менялись. Парсер прокси принимает bare userinfo и socks5h, сохраняя старые host:port:login:password и спецсимволы. Добавлен verify-proxy-routing.cmd для реального Chromium через оба локальных авторизованных upstream (HTTP CONNECT и SOCKS5). Пароли не попадают в argv, HTTP origin или экспорт.

133 unit-теста, UI summary/auth/privacy smoke и tools/build.py PASS. Агентский фактический proxy-routing запуск blocked на старте Chromium (4294930433), отчёт outputs/proxy-routing-agent-review.json. Это не browser/network PASS; нужен отдельный запуск verify-proxy-routing.cmd. C++ и ядро на этом шаге не менялись, пересборка не нужна. GeoIP Auto, полный Canvas/GPU/audio/WebRTC и внешняя checker-приёмка остаются отдельной работой.


## Исправление WinError 32 при очистке identity-аудита

Пользователь пересобрал 10-патчевое ядро: Build Succeeded (8 steps), memory/GPU и privacy приёмки успешны. Identity-аудит дошёл до configured: collect six contexts, затем получил WinError 32 на chromium-stderr.log во временной папке. Прежний TemporaryDirectory.__exit__ мог заменить исходный результат или API-ошибку исключением очистки; по этому логу нельзя установить, совпали ли значения.

Исправлен tools/verify_contexts.py: Browser.close и ожидание завершения процесса разделены (ожидание выполняется и при закрытом CDP-канале); ошибки завершения не заменяют основной результат. Очистка выполняет восемь ограниченных попыток. Оставшаяся блокировка оставляет временный профиль и предупреждение cleanup_warnings в наблюдениях/диагностике, сохраняя исходную API-ошибку либо собранные данные. Существующие пользовательские профили и процессы других браузеров не затрагиваются.

Добавлен verify-identity-core.cmd: повторяет только проверку CPU/Windows identity и регистрирует их исключительно после двух успешных шестиконтекстных прогонов. Пересборка не требуется. Отчёт остаётся outputs/identity-acceptance-latest.json. При pass можно запустить launch-compiled.cmd.

Подтверждено: 131 unit-тест PASS, включая постоянную/временную блокировку файла, сохранение первоначальной API-ошибки и ожидание завершения при ошибке Browser.close; tools/build.py PASS. Агентский реальный повтор blocked при старте Chromium, код 4294930433, ещё до получения API. Этот результат записан отдельно в outputs/identity-agent-cleanup-check.json без регистрации и без перезаписи пользовательского отчёта. Успех нативных CPU/identity пока не подтверждён.


## Текущий шаг: нативные CPU и Windows Client Hints (сборка ещё не выполнена)

Последний пользовательский аудит blocked на service_worker / Emulation.setUserAgentOverride. Предыдущее предположение о достаточности worker CDP-команд не подтвердилось. Ниже сохранена история прежних попыток; актуален этот раздел.

Подготовлены два C++-изменения: общий NavigatorConcurrentHardware::hardwareConcurrency и общий embedder_support::GetUserAgentMetadata для Windows 10/11. CPU и platformVersion/architecture/bitness теперь берутся из переключателей профиля в исходниках; сохраняются штатные Chromium brands/GREASE/fullVersion. Передача переключателей renderer обновлена. Итого staged-набор содержит 10 файлов; по сравнению с установленными восемью меняются 3 файла. Никакой JS-инъекции для новых двух возможностей нет. GPU-пиксели, canvas и прочие неподготовленные поверхности не заявляются реализованными.

Контроллер при нативных переключателях не отправляет UA/CPU Emulation-команды странице, iframe или worker. Проверка major ядра сохраняется. Установка умеет обновить известный предыдущий патч, проверяет SHA-256 установленного файла и оригинального backup, сохраняет оригинал; неизвестные локальные изменения отклоняются.

Добавлена приёмка tools/verify_identity_core.py: две Windows-конфигурации (CPU 4 и 8), каждая с независимыми reference/configured временными профилями, по шесть контекстов. Регистрация cpu_native/identity_native разрешена только при status=pass обоих прогонов и неизменившихся хешах бинарников. Отсутствующие в reference HTTP hints остаются непроверенными, а не успешными. В контроль целостности добавлен blink_core.dll; прежняя регистрация семи возможностей без него больше не активирует профиль до повторной приёмки.

Проверки агента: C++ syntax/semantic PASS для всех 10 staged-файлов компилятором и заголовками текущего Chromium, без записи в checkout; 127 unit-тестов PASS; privacy UI smoke и tools/build.py PASS. Это не link/runtime-проверка нового ядра. Пользовательские профили и native-core.json не изменены. Chromium checkout вне разрешённой области записи агента, поэтому установка и пересборка из этой среды не выполнены.

Следующий шаг: закрыть окна собранного Chromium и выполнить apply-native-core.cmd из этой папки в обычной Windows-сессии. Скрипт устанавливает staged-обновление, собирает chrome, повторяет memory/GPU/privacy-проверки и новую identity-приёмку. Отчёт новой приёмки: outputs/identity-acceptance-latest.json. Затем launch-compiled.cmd; повторный диагностический аудит — verify-contexts.cmd. Успех живого браузера пока не подтверждён. «87 патчей», humanize, reCAPTCHA 0.9 и прохождение Turnstile/50 сайтов не реализованы и не подтверждены этим шагом.

## История предыдущих шагов

## Получены значения шести контекстов; исправлены worker CPU и UA-CH

Пользовательский аудит завершился status=mismatch без обрыва канала. Фактические отличия: dedicated/shared/service worker показывают CPU=12 вместо запрошенных 4; shared/service worker возвращают UA-CH platformVersion=19.0.0 вместо 10.0.0. Страница и оба iframe показывают нужные JS-параметры; память и WebGL совпадают. Во всех workers отсутствуют high-entropy HTTP UA-CH; в cross-origin iframe отсутствуют эти три high-entropy заголовка, хотя JS значения правильные.

Исправление контроллера: Emulation.setUserAgentOverride и Emulation.setHardwareConcurrencyOverride теперь применяются также к worker/shared_worker/service_worker перед Runtime.runIfWaitingForDebugger. Page-only метрики экрана/геолокации и Target auto-attach не отправляются workers. Поддержка этих двух команд проверена по InspectorEmulationAgent и WorkerInspectorController текущего Chromium; WorkerGlobalScope metadata и NavigatorBase CPU используют соответствующие probe-hooks. C++ не менялся, пересборка не нужна.

Исправлена методика HTTP-аудита: локальный сервер явно делегирует ch-ua-* обоим тестовым origin через Permissions-Policy; iframe содержит соответствующий allow. Прежде этого делегирования не было. Добавлен отдельный контрольный прогон того же ядра без эмуляции. Отсутствующий в обоих корректно считанных HTTP-ответах заголовок отмечается matches=null/status=not_emitted_in_reference, а не успешным измерением его значения. Переданные неправильные значения, неверные JS CPU/UA-CH и отсутствие заголовка, присутствующего в контрольном запросе, остаются несовпадениями. Ошибка контрольного fetch не оправдывает пропуск.

Пройдены 124 unit-теста, включая реальный Windows pipe-fixture с порядком worker UA/CPU → resume, проверку Permissions-Policy настоящего loopback-сервера и отрицательные контроли классификации заголовков; ui_observation_smoke/ui_privacy_smoke, JS syntax и tools/build.py также проходят. Реальный повтор изменённого аудита из среды агента blocked на старте; он записан отдельно. Требуется запустить обновлённый verify-contexts.cmd в обычной Windows-сессии. Подтверждение исправленных значений в живом Chromium пока не получено; старый mismatch не перезаписан агентским запуском. Семь зарегистрированных возможностей не изменялись.

## Ожидание Runtime.runIfWaitingForDebugger при сборе контекстов

Новый пользовательский отчёт дошёл до collect six contexts. Браузер оставался жив (exit_code=null), но контроллер не дождался Runtime.runIfWaitingForDebugger и сам инициировал Browser.close. По старому trace нельзя определить тип последней сессии или waitingForDebugger.

Устранено блокирующее устройство диспетчера: он больше не ждёт синхронного ответа одной цели до обработки следующих attached/detached событий. Настройка реализована как независимая очередь команд для каждой сессии: begin_call/poll обрабатывают ответы без блокировки диспетчера; внутри сессии следующая команда отправляется только после ACK предыдущей. Навигация по-прежнему разрешается только после всех подтверждений настройки. Resume отправляется только для waitingForDebugger=true; уже работающие targets не получают лишнюю команду. Отказы настройки и тайм-ауты не считаются успехом.

В настоящем дочернем Windows pipe-fixture воспроизведён сценарий 12 зависимых workers трёх видов: ни один resume не подтверждается, пока не получены все 12 команд, затем ACK возвращаются в обратном порядке. Регрессионный тест проходит. Отдельно проверены запрет навигации до задержанного ACK и отсутствие resume для уже работающего service worker. Полный набор — 120 unit-тестов PASS; ui_observation_smoke/ui_privacy_smoke и tools/build.py также проходят.

Диагностика теперь включает target_type и status каждой команды (pending/ack/error/timeout/abandoned), а также тип и waitingForDebugger последних attached-событий, без параметров команд. Существующая регистрация семи возможностей не менялась. Повторный реальный запуск из среды агента по-прежнему не дошёл до Browser.getVersion (exit 4294930433); это не приёмка нового диспетчера на пользовательском Chromium. Требуется повторить verify-contexts.cmd в обычной сессии. Пересборка Chromium не нужна.

## Обрыв канала во время context-аудита

Получен пользовательский context-отчёт status=blocked с общей ошибкой «Chromium закрыл канал настроек до подтверждения команды». Это не результат сравнения значений; причина по старому отчёту не определялась.

В контроллере исправлен конкретный дефект: ошибка backend «Session with given id not found.» у завершившегося дочернего target больше не вызывает Browser.close для всего браузера. Цель не добавляется в настроенные сессии, обработка остальных целей продолжается. Другие ошибки, в том числе отказ применения настроек, по-прежнему останавливают запуск. Исчезновение worker во время подтверждения resume воспроизведено регрессионным тестом; это возможная, но ещё не подтверждённая причина пользовательского обрыва.

Ошибки CDP теперь сохраняют имя метода, code и исходное сообщение backend. Ошибка настройки, вызвавшая защитное закрытие браузера, больше не заменяется общим сообщением последующего disconnect. История содержит только имена последних 60 команд и признак дочерней сессии, без параметров и секретов.

verify_contexts.py сохраняет phase, controller_error, код выхода браузера при наличии, историю команд и ограниченный stderr_tail. Перед этапами выводится прогресс. Повторная попытка агента записана отдельно в context-agent-recheck.json: блокировка на launch/configure, exit 4294930433. Она не заменяет пользовательский отчёт и не отменяет семь зарегистрированных возможностей. Нужен повторный обычный запуск verify-contexts.cmd; пересборка C++ не требуется.

Пройдены 117 unit-тестов, включая настоящий Windows pipe-fixture для исходной ошибки backend и стартового отказа настройки, а также ui_observation_smoke, ui_privacy_smoke и tools/build.py. Исправленный шестиконтекстный аудит на пользовательском Chromium ещё не принят.

## Все семь возможностей приняты; следующий этап — шесть контекстов

Последний пользовательский outputs/native-acceptance-latest.json имеет status=pass и подтверждает device_memory/webgl_info/webgpu_info для страницы, same-origin iframe и dedicated worker. Вместе с privacy-проверкой native-core.json содержит все семь реализованных возможностей. Повторять установку патчей и сборку для этой приёмки больше не требуется.

Исправлена диагностика менеджера: вместо sessions[0] открывается свежая локальная диагностическая страница, ожидается загрузка точного URL и измеряется возвращённая sessionId. Target.detachedFromTarget удаляет закрытые вкладки из инвентаря. Инструменты native/privacy также используют явную sessionId вместо выбора по разности sets. Новая проверка не читает содержимое сторонней вкладки и не открывает дубликат страницы. Несовпадения выводятся в сообщении менеджера; данные незагрузившейся страницы и конфигурации, изменившейся в процессе, не кэшируются.

Добавлены verify-contexts.cmd, tools/verify_contexts.py и web/context-probe.js: отдельный временный профиль, два loopback-origin, страница/два iframe/три вида workers. Сравниваются параметры JS и фактические HTTP UA/Accept-Language/UA-CH/memory. Существующая регистрация не изменяется. Agent-запуск blocked до Browser.getVersion, сохранён отдельно в outputs/context-agent-recheck.json. Пользовательский результат нового аудита ещё не получен; не заявляется согласованность всех этих контекстов.

Пройдены 114 unit-тестов, ui_action_audit, ui_environment_smoke, ui_privacy_smoke, node --check и tools/build.py. Подробности и порядок проверки — CONTEXT-AUDIT.md. Внешние чекеры и внешний пользовательский прокси пока не подтверждены.

Проверка отпечатка менеджера дополнительно переведена в фоновый поток: Tk и SQLite используются только владельцем на основном потоке. Введены защита от повторного запроса и отказ от сохранения после закрытия/перезапуска профиля или ошибки контроллера. ui_observation_smoke проходит с настоящим Tk и задержанным browser fixture: интерфейс продолжает обрабатывать события, запись корректна, при завершении профиля старый отчёт не перезаписывается.

## Пересборка пользователем и исправление worker-проверки

Пользователь установил восемь патчей и успешно пересобрал Chromium: Build Succeeded, 13 steps, 1m30.59s. Файлы native-core.json и outputs/privacy-acceptance-latest.json подтверждают четыре зарегистрированные возможности: audio_offline_noise, fonts_allowlist, voices_filtered и media_synthetic. Это результаты настоящей страницы/iframe в обычной пользовательской сессии; ограничения scope этих проверок сохраняются.

Проверка memory/GPU остановилась на worker timeout, поэтому эти три возможности ещё не зарегистрированы. В Python-контроллере обнаружен пробел: auto-attach использовал waitForDebuggerOnStart, но фильтры исключали worker/shared_worker/service_worker. Теперь эти цели подключаются и получают Runtime.runIfWaitingForDebugger без отправки им неподдерживаемых page-only команд эмуляции. Регрессия проверена через настоящий дочерний процесс и Windows inherited pipes: проверяются и фильтры, и возобновление worker.

Дополнительно worker-проба сообщает этапы started/webgl-complete/complete, отдельно ограничивает ожидание requestAdapter и загрузку iframe. Проверки совпадения памяти, WebGL1/2 и WebGPU между страницей/iframe/worker не ослаблены. Полный набор: 109 unit-тестов PASS; JS пробы проходит node --check, исходники Python — tools/build.py.

Для повторной приёмки добавлен verify-native-core.cmd: запускает только реальную проверку и регистрацию memory/GPU, без установки патчей и пересборки. Уже подтверждённые четыре возможности сохраняются при совпадении файлов ядра. После успеха необходимо перезапустить менеджер, чтобы он загрузил изменённый Python-контроллер.

Попытка агента повторить реальный тест всё ещё не получает Browser.getVersion в изолированной среде. Она записана отдельно в outputs/native-agent-recheck.json и не перезаписывает пользовательский отчёт/регистрацию. Успех исправленной worker-пробы в обычной сессии пока не подтверждён. Публичные checker-вердикты не получены.

## 12 ноября: новые режимы приватности и проверка C++

Добавлены opt-in настройки offline audio noise, фильтра реальных speech voices по языку/seed, локальных Windows-core fonts и синтетических тестовых устройств. Они сохраняются с профилем, отражаются в сводке; seed стабилен при обычном сохранении и меняется кнопкой «Новый отпечаток». Реальные API не подменяются JS-обёртками. Подготовлены дополнительные четыре изменения C++ (всего восемь), а также нативный фильтр Local Font Access. Тестовые медиа используют штатный fake-device flag, без fake-ui/auto-grant в профиле. Это распознаваемые тестовые устройства, не незаметная веб-камера.

Все восемь staged C++ файлов прошли штатный clang-cl в режиме синтаксической/семантической проверки с актуальными заголовками и флагами существующей сборки. Вывод в объекты/зависимости запрещён и проверен предварительным -###. Отчёт outputs/native-syntax-latest.json. Исходный checkout не изменён, новый chrome.exe не скомпонован. Резервное копирование исходников, установка и пересборка остаются в apply-native-core.cmd.

Полный набор unit-тестов: 108 PASS. Реальные Tk ui_privacy_smoke, ui_environment_smoke, ui_summary_auth_smoke, ui_action_audit, ui_paste_smoke проходят; privacy-probe.js проходит node --check. Новые элементы редактора и доступ к ним через scrollbar проверены визуально на временном хранилище. Native gate проверен до Popen. Добавлены отрицательные контроли audio/copy/silence, шрифтов, голосов и тестовых устройств, а также независимая регистрация способностей с привязкой к шести файлам ядра.

Живые headed-проверки памяти/GPU и новых API **blocked**: нет ответа Browser.getVersion. В диагностическом stderr записано Crashpad TransactNamedPipe: «Канал был закрыт» (0x6D). Ранее также наблюдались sandbox failure/exit 4294930433; защита не отключалась. Регистрация новых возможностей не создана. Отчёты: outputs/native-acceptance-latest.json и outputs/privacy-acceptance-latest.json. Эти ошибки запуска не являются результатом проверки API или выводом о работоспособности внешнего прокси.

В «Ещё → Проверки на сайтах» добавлены десять сервисов из запроса и разделы BrowserLeaks. Навигация теперь сообщает errorText CDP, в том числе ERR_PROXY_CONNECTION_FAILED. В отчёте открытия verdict всегда not_measured: открытие страницы не считается её прохождением. Реальная проверка собственного ядра на этих сайтах не выполнена. Найденное открытое окно Chromium/Pixelscan также не удалось прочитать: две привязки CUA после обновления списка окон вернули «window id ... no longer belongs to Chrome; current owner is Chrome». Результаты другого браузера/поискового робота за результат проекта не выдаются.

Полный состав режимов, источники исследования и ограничения: PRIVACY-SURFACES.md. Realtime/AnalyserNode, голосовая озвучка, редкие письменности/font fallback, Local Font Access после разрешения, все workers и внешние checker-вердикты остаются непроверенными. Нет заявления о гарантированной несвязываемости профилей.

## Дополнение: тёмный редактор и подготовка нативных GPU/RAM

Редактор переделан по пользовательскому образцу: «Основное»/«Расширенные», тёмная тема, закреплённая сводка, поля метаданных, страниц, сохранение и отмена. Переключение вкладок и прокрутка осмотрены в настоящем окне на временном хранилище. Сводка отражает черновик, а изменение настроек не перезаписывает неотредактированные метаданные/прокси из другого окна. Добавлена корректная вставка с заменой выделения в многострочный Text; проверка использует подставленный источник буфера, не доказывает доступ к буферу Windows.

Подготовлены четыре изменения C++ в tools/native-patches с хешами и проверкой VERSION; readonly-проверка исходного checkout пройдена (4 файла ожидают применения). В D:\ExradrectBuild ничего не записано. Добавлены каталог GPU, проверка совместимости CPU/RAM, аргументы запуска, запрет использования непроверенного ядра и apply-native-core.cmd. Регистрация возможностей возможна лишь после реальных контрастных измерений страницы/iframe/worker через verify_native_core.py. Нативный runtime-тест из среды агента завершился exit 4294930433 до handshake; регистрация не создана. C++ изменения не скомпилированы. Не заявляется изменение пикселей/лимитов GPU или реализация остальных нативных поверхностей.

Пройдены 104 unit-теста, ui_smoke, ui_workspace_smoke, ui_action_audit, ui_environment_smoke, ui_summary_auth_smoke, ui_paste_smoke и tools/build.py. Локальные тесты авторизованных HTTP/SOCKS5 и TLS включены; внешний прокси и реальный запуск ядра не подтверждены. Подробнее: NATIVE-PERSONA.md и HEXIUM-REVIEW.md.

## Сводка, случайная генерация и авторизация браузерного прокси — 12 ноября 2026

Добавлены компактная тёмная сводка по пользовательскому образцу, «Новый отпечаток» и случайный сохраняемый набор для быстрого профиля. Наборы синтетические: Windows 10/11 (UA/CH), CPU, экран/DPR, DNT и seed. Версия UA соответствует определённому major ядра, а runtime сверяет её с Browser.getVersion. UA и CH отправляются одной командой. Навигация к стартовому сайту теперь выполняется только после создания about:blank, применения настроек именно к новой вкладке и подтверждения её session. Метрики экрана и геолокация не отправляются в iframe-target как top-level-команды. Workers не объявляются согласованными.

Расширены валидатор и prefs-merge: identity, DNT, ручные координаты с точностью в метрах; исходные параметры языка/DNT возвращаются при отключении. Добавлены измерение одной вкладки и observations cache, привязанный к digest конфигурации; устаревшие значения не выдаются за свежие. WebGL/GPU и память в сводке реальны либо отмечены как ещё не измеренные. Подмены WebGL/WebGPU/Canvas/ClientRects/audio/fonts/Voices/camera/deviceName/MAC не добавлены и не заявляются.

Авторизация HTTP/SOCKS5 при запуске профиля реализована через loopback SOCKS5 relay, отдельный DPAPI-vault и endpoint binding. Секреты не помещаются в конфигурацию/историю/экспорт/argv/логи. Валидатор принимает auth=managed, но browser_arguments требует локальный адаптер, а запуск — доступный подходящий секрет. На ошибке upstream прямого fallback нет. При закрытии профиля адаптер останавливается; обычное закрытие менеджера блокируется при активном relay. Добавлено назначение с логином/паролем и повторное использование сохранённого секрета. Обычный редактор больше не сбрасывает auth при неизменённом адресе.

Реальные локальные сетевые проверки HTTP и SOCKS5, отказ пароля, недоступный upstream без DIRECT и TLS end-to-end — PASS. DPAPI и rollback PASS. UI-сводка/генерация/auth/save/reuse/basic-editor PASS; окно сводки осмотрено визуально и закрыто. Новые сквозные попытки настоящего Chromium не прошли: auth_browser_checks завершился до теста маршрута с FATAL sandbox.cc:71 / SBOX_ALL_OK и Crashpad 0x6D, exit 4294930433; environment_browser_checks завершился до применения команд с тем же exit. Sandbox не отключался. Внешний пользовательский proxy в обоих вариантах получил TCP 10013; credentials/IP не проверены.

Подробная матрица и шаги проверки: [FEATURE-STATUS.md](FEATURE-STATUS.md). Исходники/out Chromium и реальные пользовательские профили не изменялись. Полноценная нативная подмена всех перечисленных поверхностей не завершена.

Итоговые проверки этого цикла: `python -m unittest discover` — 98 PASS; `python -m tests.ui_environment_smoke` и `python -m tests.ui_summary_auth_smoke` — PASS; `python tools/build.py` — PASS. К числу PASS не относятся две отдельно выполненные неуспешные реальные browser-проверки, перечисленные выше. UI-аудит и workspace-smoke также прошли в этом цикле.

## Первая экспериментальная настройка отпечатка — 12 ноября 2026

Изменения внесены в текущий проект. Добавлены environment.py, environment_runtime.py, fingerprint_ui.py и локальная web/fingerprint.html. Настраиваются languages/timezone/cpu/screen; UA/Client Hints и прочие поверхности остаются штатными. Кнопка «Отпечаток» сохраняет настройки, пресеты и возврат к native. Меню «Проверить отпечаток» открывает локальное сравнение в работающем экспериментальном профиле.

Языки сливаются с Preferences остановленного профиля с резервированием исходных двух значений и возвратом при выключении режима. Остальные значения отправляются по наследуемым Windows pipes, без listening port. Перед стартовыми страницами требуется подтверждение первой страницы; настройки новых page/iframe отправляются перед Runtime.runIfWaitingForDebugger. Worker/service-worker coverage не заявляется. При отказе команды запрашивается закрытие браузера; неуспешный запуск остаётся в recovery. Менеджер не закрывается обычной кнопкой, пока работают его экспериментальные профили, потому что настройки зависят от живого канала. Перезапуск менеджера с уже работающим экспериментальным браузером требует отдельной приёмки.

Исправлена потеря новых environment-настроек при сохранении старого окна обычного редактора. Настройки сохраняются в истории и шаблонах в существующей схеме; неизвестные environment-поля отклоняются.

8 новых unit/regression tests PASS; отдельный настоящий дочерний Python-процесс с наследованием Windows HANDLE проверил IPC, порядок команд и завершение — PASS. Это не выдано за тест настоящего Chromium. Настоящий редактор отпечатка проверен Tk-smoke (presets/save/reopen/reset/старый редактор/1100×680), визуально осмотрен, тестовое окно закрыто. Настоящая попытка headless-запуска собранного ядра в текущей среде завершилась до подтверждения Browser.getVersion; применение реальных значений НЕ ПОДТВЕРЖДЕНО. Обычный headless-probe без контроллера также завершился с exit 2147483651. Требуется пользовательский запуск из Проводника. Chromium src/out и пользовательские профили не изменялись.

Подробности и порядок проверки: [EXPERIMENTAL-ENVIRONMENT.md](EXPERIMENTAL-ENVIRONMENT.md).

Итог этого цикла: `python -m unittest discover` — 84 PASS; `python -m tests.ui_environment_smoke` — PASS; `python tools/build.py` — PASS. Прежний TCP-тест в текущем запуске также прошёл. Полная браузерная приёмка новых настроек по-прежнему не прошла.

## Подтверждён запуск собранного Chromium — 12 ноября 2026

Пользователь предоставил chrome://version: Chromium 159.0.8153.0, Windows x64, V8 15.9.111.1. Путь EXE: D:\ExradrectBuild\chromium\src\out\Exradrect\chrome.exe. Тестовый профиль: .qa-data\compiled-core-smoke\Default. Сам EXE также найден read-only проверкой. Это подтверждает интерактивный запуск ядра у пользователя; не является подтверждением маршрутизации прокси или подмены отпечатков. Предыдущие ошибки Crashpad из среды помощника не отменяют этот успешный пользовательский запуск.

Добавлен launch-compiled.cmd: передаёт существующему launch.cmd явный --browser с путём собранного ядра. Существующий каталог пользовательских данных и settings.json не заменяются, прежний launch.cmd сохранён. Выходные файлы Chromium не копируются, не перемещаются и не изменяются. Этот способ позволяет запустить менеджер с новым ядром без ручного редактирования пользовательских настроек. Управляемая авторизация прокси и изменения отпечатка по-прежнему не реализованы.

## Повторная проверка вставки: подтверждён отказ ОС — 11 ноября 2026

После повторной жалобы пользователя воспроизведена неудачная вставка в настоящем свежем окне через native paste и отдельную кнопку. Предыдущий PASS теста Tk clipboard был недостаточен для заявления об исправлении: он создавал и читал буфер внутри той же Tk-среды.

Прямой диагностический вызов Windows: Unicode-формат доступен, но OpenClipboard возвращает False и GetLastError=5 (access denied). Tk сообщает, что clipboard cannot be opened. Это подтверждено для процесса, запущенного инструментом помощника; процесс обычного пользовательского запуска из Проводника не проверен. Нельзя считать вставку полностью исправленной по текущим тестам и нельзя утверждать, что ограничения среды сняты.

Добавлен `clipboard_win.py`: чтение системного CF_UNICODETEXT с корректными 64-битными типами HANDLE/указателей, ограничением размера, GlobalUnlock и CloseClipboard. `entry_edit.py` использует этот Windows backend; при отказе больше не молчит, а показывает причину и предлагает обычный запуск launch.cmd из Проводника. Запрос повышения прав, изменение системной защиты и обход запрета не выполнялись. Шорткаты, кнопка и меню сохранены.

3 регрессионных теста API-границы PASS, включая UTF-16 с emoji, отказ в доступе и очистку handles. Исправленный `ui_paste_smoke` PASS проверяет настоящие Tk-поля с явно подменённой границей чтения буфера и обработку access_denied; он больше не заявляет проверку системного доступа. `python tools/build.py` PASS. Проверка реального доступа через Windows backend в текущей среде вернула access_denied. Для окончательной приёмки требуется обычный запуск пользователем вне процесса помощника. Сборка Chromium не затрагивалась.

## Вставка в окне проверки прокси — 11 ноября 2026

Добавлен общий обработчик редактирования `entry_edit.py` для трёх полей окна проверки прокси: строка подключения, логин и пароль. Доступны явная кнопка «Вставить», меню по правой кнопке («Вставить», «Выделить всё»), Shift+Insert, виртуальное событие Paste и Ctrl+V/Ctrl+A по физическим Windows-кодам V/A независимо от раскладки. Стандартная обработка горячей клавиши останавливается после вставки, чтобы текст не дублировался. Выделение заменяется вставляемым текстом; без выделения вставка идёт у курсора. Пустой буфер обрабатывается без ошибки; disabled/readonly не изменяются. Маскирование строки и пароля сохраняется.

`python -m tests.ui_paste_smoke`: PASS — настоящее окно Tk и настоящий буфер обмена с тестовыми строками, Paste/Shift+Insert/Control с keycode 86, замена выделения, вставка у курсора, вызов команды контекстного меню, пустой буфер, блокировка disabled, все три поля и отдельная кнопка вставки. Системная раскладка не переключалась; проверялся путь физического кода клавиши. Тест восстанавливает захваченное содержимое буфера после завершения. Пользовательские профили и сборка Chromium не затрагивались.

## Аудит кнопок и проверка авторизованных прокси — 11 ноября 2026

Дополнительно устранено накопление повторных таймеров проверки процессов после ручного обновления и F5: начальный и очередной таймеры отслеживаются одним `_poll_after`. После четырёх последовательных ручных обновлений проверяется наличие ровно одного Tk-таймера. Это сокращает лишние проверки процессов при длительной работе менеджера.

Добавлены `proxy_check.py`, `proxy_ui.py`, `tools/check_proxy.py`: разбор строк поставщика и URL, HTTP Basic CONNECT и SOCKS5 username/password, проверка HTTPS-сертификата и внешний IP через фиксированный api.ipify.org. Прямого fallback нет. Ответы ограничены по размеру, редиректы не выполняются. Ошибки выводятся фиксированными кодами без необработанного ответа сервера или исключения с секретом. Пароли не записываются в проект или настройки, строки в окне скрыты по умолчанию; результат можно скопировать. Работа идёт в фоне. Авторизация браузерного трафика этим изменением НЕ добавлена.

Два реальных запуска проверки предоставленного сервера (HTTP 3130 и SOCKS5 1081) завершились на DNS с 11001: TCP, credentials и внешний IP не проверены. Это ограничение проверки из текущей среды, а не доказательство неисправного прокси.

Проведён новый `tests.ui_action_audit`: настоящее окно, редактор и сохранение, заметки, история и восстановление ревизии, дублирование, шаблоны, импорт/экспорт, DPAPI-копия с проверкой файла после восстановления, recovery, настройки ядра, диагностика с отсутствующим ядром, справка, окно команды, новый сетевой диалог с тестовой фоновой границей, удаление и отмена. PASS. Файловые диалоги подменены временными путями, сетевой worker и старт/стоп браузера проверены на уровне вызова — эти результаты не выданы за внешний запуск. Исправлены падение диагностики без выбранного ядра, принятие отсутствующего файла ядра и порядок сохранения настроек до смены текущего пути. Справка актуализирована.

9 новых protocol/parser/error/redaction тестов PASS. Полный unittest: 71 PASS / 1 прежний FAIL из 72, TCP connected ожидался, получен failed. UI workspace smoke PASS. Настоящие browser_checks повторены на ранее доступном браузере, НЕ на собираемом ядре: FAIL exit 4294930433 / Crashpad crash server failed to launch. Team_network_checks повторены: FAIL WinError 10013. Матрица и план приёмки сохранены в [READINESS.md](READINESS.md). Исходники, out и процессы сборки Chromium не изменялись; пользовательские базы и профили не использовались для аудита.

## Удаление, восстановление и удобство менеджера — 11 ноября 2026

Добавлена отдельная красная кнопка «Удалить» под таблицей профилей. Перед переносом в корзину показываются число и названия выбранных профилей. Удаление обратимо: файлы данных сайтов, конфигурации и история остаются на месте. В корзине кнопка меняется на «Восстановить», запуск и редактирование отключены. После удаления последней группы доступна кнопка «Отменить удаление»; после перезапуска восстановление доступно через корзину. Delete работает только в таблице активных профилей, Ctrl+A выделяет все видимые строки.

Массовые удаление и восстановление теперь предварительно проверяют все выбранные профили и сохраняют изменения одной транзакцией. Занятый/отсутствующий профиль либо ошибка SQLite отменяют всю операцию. Восстановление не сбрасывает состояние recovery и не объявляет данные корректно сохранёнными. Повторные операции над уже перемещёнными профилями не меняют modified и не создают повторных событий.

Дополнительно: кнопка «Сбросить» очищает поиск и фильтры; флажок заголовка показывает полное выделение; недоступные действия блокируются (в частности, одиночный редактор при нескольких строках). При открытии назначения прокси из выбранного маршрута подставляется связанный профиль, а сведения читаются заново из базы.

Проверки: 6 новых тестов `tests.test_trash_many` PASS — откат при занятом/отсутствующем профиле и ошибке базы, сохранение файлов, конфигураций, истории и recovery, повторные операции и открытие базы заново. `python -m tests.ui_smoke` и расширенная `python -m tests.ui_workspace_smoke` PASS — настоящие окна Tk, отмена подтверждения, массовое удаление, отмена удаления, восстановление кнопкой, фильтры и компоновка 1100×680. Полный unittest: 62 PASS / 1 прежний FAIL из 63; `test_proxy_tcp_probe_is_not_auth_success` по-прежнему получает failed вместо connected. Визуально проверено расположение кнопки на временном демонстрационном окне. Пользовательские базы, ключи и профили не использовались для проверок; исходники Chromium, out и процессы сборки не изменялись. Новая браузерная функциональность не заявляется.

## Светлый интерфейс рабочего пространства — 11 ноября 2026

Главный экран обновлён на месте по пользовательским примерам: белый фон, синяя основная кнопка, узкое меню разделов, панель папок, компактная таблица с выбором строк, запуском/закрытием, заметками, тегами и адресами прокси. Действия доступны под таблицей и в меню «Ещё» / по правой кнопке. Ctrl+F переводит фокус в поиск. Основные диалоги приведены к светлой теме.

Добавлены быстрый профиль со штатной средой (без автоматического запуска браузера), поиск и выбор папок, создание папки для выделенных профилей либо вместе с новым профилем. Экран «Прокси» группирует адреса из активных профилей, показывает тип, хост, порт, число назначений и честное состояние «Не проверено». Назначение прокси выполняется через выбор профиля с обычной проверкой состояния и конфигурации. Авторизация прокси не добавлена, результаты TCP/TLS показываются отдельно и не объявляются проверкой внешнего IP или маршрута браузера.

Проверки: `python -m tests.ui_smoke`, `python -m tests.team_ui_smoke`, `python -m tests.ui_workspace_smoke` — PASS. Новая проверка использует настоящее окно Tk и временное хранилище: создание профиля, папка, флажки выбора/снятия (включая двойной клик), назначение SOCKS5, поиск, переключение экранов и компоновка 1100×680. Дополнительно оба основных экрана осмотрены через снимки настоящего окна с временными демонстрационными данными; окно закрыто. Найденная ошибка двойного клика по флажку исправлена. `python -m unittest discover -v`: 56 PASS / 1 прежний FAIL из 57 — TCP-тест `test_proxy_tcp_probe_is_not_auth_success`. `python tools/build.py`: PASS.

Пользовательские базы, ключи, профили и настройки не изменялись при проверке. Компиляция Chromium, исходники и каталог out не затрагивались. Менеджер можно открывать во время сборки; запуск нескольких браузеров добавит нагрузку. Новое ядро до завершения сборки не проверялось и не запускалось. Для обновления уже открытого менеджера требуется закрыть и снова открыть launch.cmd.

## Массовое редактирование метаданных — 11 ноября 2026

В текущий менеджер добавлена кнопка «Теги и папка». Выбранным 1–500 остановленным профилям можно добавить, удалить или заменить теги, назначить или очистить папку и пользовательский статус. Окно сохраняет исходный набор выбранных UUID; дальнейшая смена выделения в таблице не меняет цель операции. Неотмеченные поля сохраняются. Профили из корзины отклоняются.

Проверка всех профилей и итоговых конфигураций выполняется до записи. Конфигурации и их ревизии сохраняются одной SQLite-транзакцией, с откатом при ошибке. Неизменённые конфигурации не создают лишних ревизий. Данные сайтов, пользовательские базы, ключи и сборочные файлы Chromium не менялись при разработке: проверки используют временные хранилища.

Проверки: 6 новых регрессионных тестов PASS, включая занятый/отсутствующий/удалённый профиль, превышение лимита тегов, откат при ошибке SQLite, сохранение истории и повторное открытие базы. `python -m tests.ui_smoke`: PASS; настоящее окно Tk открывает массовое редактирование, применяет тег кнопкой и проверяет компоновку при минимальном размере главного окна. `python tools/build.py`: PASS. `python -m unittest discover -v`: 56 PASS / 1 FAIL из 57; остаётся прежний сетевой тест `test_proxy_tcp_probe_is_not_auth_success` (TCP connected ожидался, получен failed). Браузерные/сетевые проверки не повторялись: новый функционал меняет только локальные метаданные. Пользовательская сборка Chromium по присланному скриншоту продолжается; успешное завершение не подтверждено.

Использование: выделить строки с Ctrl/Shift → «Теги и папка» → выбрать изменения → «Применить». Пустые поля папки/статуса очищают значение только при установленном флажке. Пустой список в режиме «Заменить все теги» очищает теги.

Проверено 11 ноября 2026. Изменения внесены на месте, без новой папки выпуска и без нового архива.

## Повторная проверка и подготовка Chromium — 11 ноября 2026

Текущий проект подтверждён в `D:\Extradrect Chorme\Exradrect`, инструкции AGENTS.md прочитаны. Профили, настройки, базы и ключи не изменялись.

- `python -m unittest discover -v`: снова **45 PASS / 1 FAIL** из 46; прежний TCP-тест по-прежнему получает `failed` вместо `connected`.
- `python -m tests.ui_smoke` и `python -m tests.team_ui_smoke`: PASS.
- `python -m tests.team_network_checks`: FAIL, реальное соединение запрещено с WinError 10013.
- `python -m tests.browser_checks`: FAIL, Chromium exit 4294930433, Crashpad `crash server failed to launch`.
- `python tools/build.py`: PASS, исходники проверены на месте, архив не создавался.
- Git по пользовательскому пути: 2.56.1.windows.1. D: — NTFS, около 607,8 GiB свободно. CIM недоступен, NTFS удалось проверить через .NET DriveInfo.
- Стандартные каталоги Visual Studio и vswhere отсутствуют. Зарегистрированный Windows Kits root существует, но требуемые headers/libraries/rc.exe и Debugging Tools не обнаружены. Полная инвентаризация нестандартных установок не выполнена.
- `D:\ExradrectBuild` и depot_tools отсутствуют. Оба Git-запроса к googlesource (Chromium и depot_tools) из среды помощника завершаются DNS-ошибкой. Загрузка не начиналась.

Добавлены `tools/chromium_preflight.ps1`, `tools/prepare_chromium.cmd`, `tools/chromium-revision.txt` и [инструкция сборки](CHROMIUM-BUILD.md). Выбран commit `586ab14421387016fcd09299e5779b944e09384c` для первой воспроизводимой попытки; это не проверенная стабильная сборка. Требования main просмотрены на официальном сайте, требования именно этого commit ещё нужно сверить после загрузки.

Проверено: синтаксис PowerShell; запуск preflight через PowerShell 7; отсутствие аргумента у CMD возвращает код 2; режим `prepare` возвращает код 1 при отсутствующих инструментах и не создаёт сборочный каталог. Windows PowerShell 5.1 в этой среде блокирует скрипт ошибкой AuthorizationManager; CMD предпочитает доступный PowerShell 7. Политики выполнения не менялись. Успешные ветки clone/gclient/fetch/sync и команды gn/autoninja **не проверены**, загрузка и компиляция не выполнены.

## Добавлено в текущем цикле

- Серверная история конфигураций и чтение отдельной версии.
- Просмотр различий между текущей и выбранной версией в интерфейсе команды.
- Восстановление исторической или конфликтующей конфигурации новой версией без удаления истории.
- Проверка контрольной суммы источника, принадлежности профилю, роли, аренды и исходной версии при восстановлении.
- Смена ролей editor/viewer владельцем; понижение роли немедленно отменяет аренды участника. Роль владельца и роли отозванных участников не меняются этим API.
- Пять новых регрессионных тестов прошли.
- `python -m tests.team_ui_smoke`: PASS — реальные окна Tk, предпросмотр различий и восстановление истории/конфликта через хранилище сервера внутри процесса; это не TCP-проверка.

Сведения прежней среды о 39,7 GiB устарели. Текущая проверка диска и инструментов описана выше; ядро по-прежнему не собиралось, подмена отпечатка не добавлена, облако не развёрнуто.

## Исправлено

- Шифрование ключа выполняется до создания файла. При ошибке записи/flush частичный файл удаляется; существующие ключи не перезаписываются.
- Выдача и восстановление ключа владельца откатываются в SQLite, если ключ не удалось сохранить. Старый доступ при неудачном восстановлении остаётся действующим.
- При неудачном сохранении ключа приглашённого участника клиент пытается немедленно отозвать его доступ; если отзыв не подтверждён, сообщает UUID для ручного отзыва.
- Сохранение приглашения выполняется в фоновой операции, поэтому закрытие окна до ответа больше не отменяет запись уже выданного ключа.
- Предпросмотр отправки и список участников привязаны к исходному подключению. После смены подключения отправка/отзыв из старого окна запрещены.
- Повреждённый settings.json не прерывает запуск: показывается предупреждение, выполняется поиск браузера, исходный файл не изменяется.
- Настройки читаются как UTF-8; относительный путь браузера нормализуется.
- Автопоиск включает chrome-win внутри Exradrect и соседнюю папку chrome-win.
- UUID неправильного типа отклоняется как ошибка валидации, а не как внутренняя ошибка сервера.
- tools/build.py по умолчанию проверяет/компилирует исходники на месте. Создание архива требует явного --archive.

## Проверки

| Команда | Результат |
|---|---|
| `python tools/build.py` | PASS, исходники скомпилированы на месте |
| `python -m unittest discover -v` | 46 тестов: 45 PASS, 1 FAIL |
| `python -m tests.ui_smoke` | PASS: окно менеджера, таблица, редактор, окно команды и минимальная компоновка |
| `python -m tests.team_network_checks` | FAIL: Windows запрещает соединение с loopback, WinError 10013 |
| `python -m tests.browser_checks` | FAIL: Chromium exit 4294930433, Crashpad crash server failed to launch |

Единственный FAIL в unittest — test_proxy_tcp_probe_is_not_auth_success: вместо connected получено failed.
Тест не скрыт и не заменён принудительным успехом. Все восемь новых регрессионных тестов исправлений прошли.

## Оставшиеся ограничения

Приложение нельзя назвать полностью проверенным рабочим браузером: запуск Chromium и реальные сетевые сценарии здесь по-прежнему не проходят.
Собственное ядро, подмена отпечатка и публичное облако не реализованы. Сервер команды остаётся локальным стендом передачи конфигураций.
Для полной приёмки нужны успешные browser_checks и team_network_checks в Windows-среде с доступной сетью и работоспособным Chromium.
Защита Chromium, проверка TLS и блокировка операций при недоступной проверке процессов не отключались.

## Как продолжать

Открывать и менять именно эту папку Exradrect. Для запуска — launch.cmd.
Архивы в outputs являются предыдущими снимками и не содержат последних исправлений.
Пользовательские базы, ключи и каталоги профилей не переносились и не заменялись.

## Исправление поиска SDK после установки Visual Studio

11 ноября 2026: Visual Studio C++/ATL/MFC найдена в D:\Visual Studio. SDK установлен в D:\Windows Kits\10, путь зарегистрирован в 32-битной ветви реестра WOW6432Node. Старый preflight ошибочно выбирал неполный каталог C:\Program Files\Windows Kits\10 из другой ветви. Исправлен перебор обеих ветвей и выбор каталога с полным набором требуемых файлов. Повторный запуск chromium_preflight.ps1: код 0, все проверки PASS; SDK 28000 headers/libraries/rc.exe найдены, Debugging Tools 10.0.26100.9457. Версия patch-пакета SDK отдельно не подтверждена. depot_tools и Chromium ещё не скачаны; подготовка и сборка не объявляются завершёнными.

## Общая коррекция MIDL для русской локали — 11 ноября 2026

По пользовательским логам Chromium синхронизирован на 586ab14421387016fcd09299e5779b944e09384c, hooks и gn gen завершены. Сборка остановилась на сравнении TLB сначала tracing_service_idl, затем updater_legacy_idl. Ранее предлагалась замена отдельных эталонов; она не устраняла общую причину.

Прямое сравнение выявило в обоих случаях различие только в хеше имени библиотеки и цепочках таблицы поиска имён. Заголовок TLB содержит LCID 0x409, но полученный хеш совпадает с LHashValOfNameSys для русского LCID 0x419. Явный MIDL /lcid 1033 не устранил различие в проведённом эксперименте. Добавлен tools/fix_midl_locale.py: встраивает в ZapTimestamp нормализацию хеша ASCII-имени библиотеки по LCID самого TLB и перестраивает цепочки поиска. Другие имена, GUID, интерфейсы и проверка filecmp не меняются. Область обработки ограничена английским LCID 0x409 и x86/x64 MSFT TLB; прочие варианты остаются под исходной проверкой Chromium.

Проверки: оба IDL заново скомпилированы настоящим установленным MIDL в .qa-data; обработаны исправленным ZapTimestamp; все 5 выходных файлов каждого задания побайтно совпали с исходными эталонами, включая сохранённые .original. Все 48 эталонных TLB checkout проходят нормализацию без изменений. Повторное построение патча идемпотентно. python -m unittest tests.test_midl_locale -v: 5 PASS, включая сохранение постороннего смыслового изменения. python tools/build.py: PASS. Полный набор приложения в этом цикле не повторялся.

Скрипт без --apply проверяет патч без записи. С --apply сохраняет midl.py.exradrect-original, атомарно устанавливает исправление в build/toolchain/win/midl.py и восстанавливает два ранее заменённых эталона из .original, только если проверка подтверждает отсутствие других изменений. Запись в D:\ExradrectBuild вне разрешённой помощнику области: установку должен выполнить пользователь из своего PowerShell. На момент отчёта патч в Chromium ещё не установлен и полная сборка не завершена.
## Модернизация рабочего пространства и прокси — 26 ноября 2026

В каталоге добавлен фильтр «Выходной IPv4». Он учитывает адрес, полученный при проверке, в том числе из ранее сохранённых результатов. Отчёт показывает версию внешнего IP. Фильтр и подпись проверены в `tests.ui_proxy_library_smoke`. Также пройдены десять тестов `tests.test_proxy_check` и проверка сборки.

### Распознавание IPv4 и IPv6

Форма и импорт принимают `192.0.2.4:3128`, `[2001:db8::1]:1080` и вставку `2001:db8::1:1080`. В записи без скобок последнее десятичное поле читается как порт. Для однозначной записи IPv6 с авторизацией используйте `socks5://login:password@[2001:db8::1]:1080`. Форма показывает распознанную версию адреса, а каталог фильтрует по IPv4 или IPv6, возвращённому проверкой.

Проверка HTTP, HTTPS и SOCKS5 обращается к двухстековому адресу ipify. При отказе маршрута предусмотрен повтор к IPv4-адресу сервиса через тот же прокси. SOCKS4 проверяется через IPv4. Ошибка записи файла `.dpapi.partial` воспроизведена на длинном пути Windows. Для таких путей запись использует расширенный синтаксис Win32. Зашифрованная запись была успешно прочитана после назначения прокси.

Прошли 218 тестов, проверка сборки и проверка формы Tk с сохранением адресов и фильтрами IPv4/IPv6. Диагностика прошла через локальные IPv6-прокси HTTP и SOCKS5 с TLS до IPv6-стенда. Отдельная проверка реального Chromium подтвердила маршрут через эти прокси с авторизацией и без неё. При неверном пароле SOCKS5 запрос до стенда не дошёл. Пользовательские прокси в проверках не использовались.

### Быстрая проверка прокси

Файл `check-proxy.cmd` открывает окно проверки с полем для прокси и кнопкой открытия списка TXT, CSV или TSV. Вставка запускает проверку автоматически. Файл также можно перетащить на `check-proxy.cmd`. Для строки с явной схемой используется указанный протокол. Для строки без схемы Extrad определяет HTTP, HTTPS, SOCKS4 или SOCKS5 по ответу указанного сервера. При распознавании учётные данные не передаются.

Проверка показывает протокол, выходной IP, число успешных запросов и медианную задержку. Выполняется до трёх HTTPS-запросов через выбранный прокси. После отказа авторизации или ошибки сертификата проверка может завершиться раньше. Ошибки формата отмечены по строкам. Импорт в каталог показывает пригодные строки и причины отказа остальных, позволяя сохранить подходящие записи.

Прошли 232 теста, проверки обоих окон Tk и проверка сборки. Запуск через `check-proxy.cmd` проверен с путём к TXT-файлу, содержащим пробелы. Автоопределение проверено на локальных IPv4- и IPv6-серверах всех четырёх протоколов. На смешанном файле с локальным HTTP-прокси с авторизацией проверены три успешных запроса через TLS, отказ при неверном пароле и отметка строки с неверным форматом. Для пользовательского списка результат зависит от доступности указанных в нём прокси.

Extrad использует Python 3.12, Tk/ttk, SQLite, Windows DPAPI и существующую сборку Chromium. Референс использует React, TypeScript, Vite и Tauri с Rust. В текущем проекте функции менеджера вынесены в Python-модули, а браузер запускает существующий контроллер профилей. Для обновления выбран существующий стек, работа на месте и прежний формат SQLite. Резервная точка исходников — `outputs/before-workspace-modernization.zip`. Она содержит код, тесты и документацию к изменениям.

### Маршрутизация и каталог

- `proxy_check.py`, `proxy_relay.py`, `proxy_geo.py` и `proxy_ui.py` обрабатывают результат проверки. Исправлена обработка служебных TLS-записей на HTTPS-апстриме. Проверка использует туннель выбранного прокси и проверяет сертификаты. Диагностика сохраняет время, внешний IP, доступное местоположение и этап отказа. Для SOCKS4 используется User ID и при необходимости SOCKS4a.
- `proxy_library.py` проверяет дубликаты и вставляет строки в одной транзакции. Разные записи одного адреса IPv6 сравниваются одинаково. Логины, пароли и ссылки смены IP по-прежнему шифруются DPAPI. Общий предел в 2000 записей снят. Один импорт ограничен 500 строками, файл — 4 МиБ.
- Назначение из каталога записывает параметры и зашифрованный секрет в профиль. Редактирование и удаление записи каталога сохраняют уже назначенные настройки. Профили в деталях записи сопоставляются по протоколу, адресу, порту и учётным данным.

### Интерфейс

- `appearance.py`, `workspace_ui.py` и `table_controls.py` задают оформление заголовков, навигацию, таблицы и настройки столбцов. Сохранённые темы, язык и пользовательские настройки по-прежнему читаются из хранилища Extrad.
- `proxy_library_ui.py` добавляет отдельную форму для одного прокси со вставкой строки, маскировкой пароля и выбором протокола. У массового импорта есть живой предпросмотр и загрузка TXT/CSV. В таблице есть фильтры по состоянию, панель действий по выделению и детали с названиями связанных профилей. Проверка нескольких адресов работает в очереди с четырьмя фоновыми обработчиками.
- `ui.py` обновляет форму профиля, а `workspace_directory.py` — таблицы групп и расширений. Управление расширениями открывает штатную страницу Chromium в выбранном профиле. `entry_edit.py`, `localization.py` и `locales/en.json` добавляют английские подписи и сообщения об ошибках в обновлённых сценариях.

Для референса изучены прокси-менеджер, хранилище и прокси-сервер, UDP, системный прокси, исключения, DNS профиля и компоненты страниц и таблиц. В Tk реализованы общая таблица сущностей и панель действий по выделению. Код Rust/React и ресурсы референса не включены. В проект не добавлены подписки, облачные сервисы, авторизация референса, телеметрия и новые зависимости.

### Проверки и запуск

- `python -m unittest discover` — 213 тестов. В том числе реальные локальные TLS-запросы через все четыре протокола с авторизацией и без неё, DPAPI, сохранение данных и распознавание форматов.
- `python -m tests.auth_browser_checks --report outputs/proxy-routing-modernization.json` — 12 успешных сценариев Chromium с локальными прокси. Неверные учётные данные ни разу не привели к прямому запросу к тестовому серверу.
- `python -m tests.browser_checks --browser <chrome.exe> --profiles 4` — четыре изолированных профиля сохранили cookies, localStorage, IndexedDB и Cache Storage после перезапуска. При недоступном HTTP-прокси запрос к локальному серверу назначения не поступил.
- Проверены окна Tk на временных данных. Пройдены `ui_proxy_library_smoke`, `ui_appearance_smoke`, `ui_workspace_smoke`, `ui_action_audit` и `ui_directory_smoke`. Последний тест открыл реальную страницу `chrome://extensions/` и проверил английские подписи, переход из группы к профилям и сохранение столбцов.
- Через штатную точку входа Extrad открыто окно менеджера, создан профиль со штатной средой Chromium и запущена его страница на локальном стенде. После команды «Закрыть» профиль перешёл в состояние «Остановлен» с подтверждённым сохранением.
- `python tools/build.py` — валидация исходников на месте. `launch.cmd` запускает менеджер под Python 3.12 с Tk. `launch-compiled.cmd` выбирает существующую сборку Chromium из соседней папки. Для отдельного хранилища можно передать `--data`.
- Реальные HTTPS-ответы ipify и ipwho.is получены через локальный HTTP CONNECT-прокси. Стенд зафиксировал оба туннеля, приложение получило выходной IP и страну. При расхождении выходных IP между запросами география не приписывается к другому IP. Доступность пользовательских прокси и внешний аудит утечек отдельно не проверялись.

## Откат изменений WebGL · 27 ноября 2026

Восстановлены прежние пресеты, редактор и порядок запуска профилей. Для конфигураций с полем `hardware_id` валидатор пропускает устаревшую ссылку при чтении. Проверены 233 теста, окна редактора GPU и быстрой проверки прокси. Сохранённая конфигурация из основной базы прошла проверку в режиме чтения.

## Публикация менеджера для Windows · 28 ноября 2026

В чистой копии на Windows прошли 233 теста. Два профиля в установленном Chrome сохранили данные после перезапуска. При ошибке HTTP-прокси тестовый сервер не получил прямых запросов. Проверен запуск и закрытие Extrad.exe из распакованного ZIP с временным хранилищем. В пакет входит менеджер с Python и Tcl/Tk. Полная пересборка собственного Chromium в эту проверку не входила.

Первый запуск GitHub Actions выявил зависимость теста экспорта от системной кодировки Windows. Для чтения экспортированного JSON и журнала в тесте явно указан UTF-8. Текущие результаты каждого коммита доступны на вкладке Actions.

## Руководство разработчика · 28 ноября 2026

Проверены локальные ссылки README, CONTRIBUTING и архитектуры, версия Python и аргумент запуска на отдельном хранилище. Команды используют python из PATH. В локальной среде launcher py не обнаружил установку Python.

## Случайные конфигурации · 28 ноября 2026

Проверены 234 теста и сценарий Tk с кнопкой «Новый отпечаток», сохранением и быстрым созданием. Два различных случайных профиля запущены на собственном Chromium с временными данными. В обоих совпали выбранный WebGL Vendor/Renderer, hardwareConcurrency и deviceMemory. Штатная среда доступна отдельным выбором при создании.

## Настройки устройства профиля · 28 ноября 2026

Через окно редактора проверены выбор Windows 10/11, выключенные по умолчанию поля MAC и имени устройства, ошибка некорректного MAC, сохранение, повторное открытие и независимое отключение имени. Редактирование этих полей сохраняет штатный режим браузера. Значения относятся к карточке профиля.
