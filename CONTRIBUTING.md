# Как продолжить разработку Extrad

Extrad — менеджер профилей для Windows 10/11 x64 на Python 3.12, Tk и SQLite. Менеджер хранит настройки и запускает отдельные процессы Chromium. Обычные профили можно разрабатывать с установленным Chrome или Edge. Работа над патчами браузера требует [собственной сборки Chromium](docs/CHROMIUM-BUILD.md).

## Первый запуск

Установите Git, Python 3.12 x64 с Tcl/Tk и доступной командой `python`, а также Chrome или Edge. Если у вас нет доступа на запись в исходный репозиторий, создайте fork и укажите его URL в команде клонирования.

```powershell
git clone https://github.com/Depmaster60/Exradrect.git
cd Exradrect
git switch -c feature/my-change
python --version
python -m tkinter
python -m exradrect --data ".runtime-data/dev"
```

Закройте демонстрационное окно Tk перед запуском менеджера. В менеджере создайте профиль со штатной средой Chromium, запустите его и откройте страницу. Остановите профиль через менеджер и проверьте, что его можно открыть повторно. Пример использует отдельное хранилище, исключённое из Git.

## Где менять код

| Задача | Откуда начать |
| --- | --- |
| Главное окно, вкладки, поиск и темы | [workspace_ui.py](exradrect/workspace_ui.py), [ui_components.py](exradrect/ui_components.py), [appearance.py](exradrect/appearance.py) |
| Таблицы и действия в строках | [table_controls.py](exradrect/table_controls.py), [profile_table_ui.py](exradrect/profile_table_ui.py), [workspace_directory.py](exradrect/workspace_directory.py) |
| Форма профиля и команды менеджера | [ui.py](exradrect/ui.py), [dashboard.py](exradrect/dashboard.py) |
| Создание и изменение профилей | [service.py](exradrect/service.py), [model.py](exradrect/model.py), [store.py](exradrect/store.py) |
| Запуск и остановка | [lifecycle.py](exradrect/lifecycle.py), [startup.py](exradrect/startup.py), [environment_runtime.py](exradrect/environment_runtime.py) |
| Импорт, проверка и применение прокси | [proxy_files.py](exradrect/proxy_files.py), [proxy_check.py](exradrect/proxy_check.py), [proxy_library_ui.py](exradrect/proxy_library_ui.py), [proxy_relay.py](exradrect/proxy_relay.py) |
| Настройки, сохранение и очередь | [preferences_ui.py](exradrect/preferences_ui.py), [manager_settings.py](exradrect/manager_settings.py), [manager_runtime.py](exradrect/manager_runtime.py) |
| DNS и доменные правила | [profile_resolver.py](exradrect/profile_resolver.py), [site_activity.py](exradrect/site_activity.py) |
| Архивы настроек, API и интеграция с Windows | [portable_settings.py](exradrect/portable_settings.py), [local_api.py](exradrect/local_api.py), [windows_settings.py](exradrect/windows_settings.py) |
| Переводы | [localization.py](exradrect/localization.py), [en.json](exradrect/locales/en.json) |
| Сборка и публикация | [package_windows.py](tools/package_windows.py), [windows.yml](.github/workflows/windows.yml) |

## Проверить и отправить изменение

```powershell
python tools/build.py
python -m unittest discover -v
python -m tests.ui_proxy_quick_smoke
python -m tests.ui_manager_settings_smoke
python -m tests.manager_browser_checks
python -m tests.browser_checks --profiles 2
git diff --check
```

Проверка браузера открывает временные профили, проверяет сохранение данных после перезапуска и убеждается, что при недоступном прокси запрос не ушёл напрямую. При изменении интерфейса проверьте нужное действие в окне с тестовыми данными. Инструкции по локальной упаковке EXE есть в [README](README.md).

Добавьте только файлы вашей правки, сделайте коммит и отправьте ветку командой `git push -u origin feature/my-change`. Откройте pull request в `main` исходного репозитория. Укажите задачу, способ воспроизведения, результаты проверок и сценарии, которые ещё требуют проверки. GitHub Actions запустит проверки Windows для pull request. Публикация нового выпуска запускается при отправке тега версии.

Используйте тестовые учётные данные. Рабочие профили, пароли, ключи, базы и локальные отчёты хранятся вне Git. При изменении схемы SQLite проверьте открытие базы предыдущей версии на копии. Ограничения работы с рабочими данными описаны в [AGENTS.md](AGENTS.md).

Для первой правки можно улучшить сообщение диагностики прокси и его перевод либо воспроизвести ошибку на синтетических данных и добавить регрессионную проверку. [История локальных проверок](docs/LOCAL-STATUS.md) помогает найти предыдущие сценарии и их ограничения.
