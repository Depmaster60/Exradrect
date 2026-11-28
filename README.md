# Extrad для Windows

Extrad управляет локальными браузерными профилями, прокси, группами и шаблонами. Поддерживаются Windows 10/11 x64 и Chromium-совместимые браузеры. Профили и настройки сохраняются в `%LOCALAPPDATA%\Exradrect`. Для паролей прокси используется Windows DPAPI.

## Скачать и запустить

1. Откройте [выпуски Extrad](https://github.com/Depmaster60/Exradrect/releases) и скачайте **Extrad-Windows-x64.zip** из раздела Assets.
2. Распакуйте архив целиком. Откройте папку **Extrad** и запустите **Extrad.exe**. Python и Git для этой версии не требуются.
3. Менеджер ищет установленный Chrome, Edge или Chromium. При необходимости выберите его исполняемый файл в настройках ядра.
4. Нажмите **Создать профиль**, укажите имя, выберите **Штатная среда Chromium**, сохраните профиль и нажмите **Запустить**.

Архив выпуска содержит менеджер. Для обычных профилей подходит установленный браузер. Для специальных возможностей собственного ядра потребуется соответствующая сборка Chromium и её локальная проверка.

## Запуск из исходников

Установите [Python для Windows](https://www.python.org/downloads/windows/) версии **3.12 x64** с Tcl/Tk и доступной командой `python`. Скачайте **Code → Download ZIP** и распакуйте его либо клонируйте репозиторий. Откройте `launch.cmd`. Менеджер использует стандартную библиотеку Python.

```powershell
git clone https://github.com/Depmaster60/Exradrect.git
cd Exradrect
.\launch.cmd
```

Для выбора конкретного браузера или отдельного хранилища используйте `python -m exradrect --browser "C:\Chromium\chrome.exe" --data "C:\ExtradData"`. Если рядом с репозиторием собран собственный Chromium в `ExradrectBuild/chromium/src/out/Exradrect`, используйте `launch-compiled.cmd`. Для разработчиков ядра есть [инструкция по сборке](docs/CHROMIUM-BUILD.md).

## Продолжить разработку

Начните с [CONTRIBUTING.md](CONTRIBUTING.md). В нём есть первый запуск на тестовых данных, карта кода и путь от правки до pull request. [Архитектура](docs/ARCHITECTURE.md) описывает запуск профилей, хранение и применение прокси.

## Прокси

В разделе **Прокси** можно вставить строку, импортировать список из TXT/CSV, проверить прокси и назначить его профилю. Поддерживаются HTTP, HTTPS, SOCKS4, SOCKS5 и адреса IPv4/IPv6. Для отдельной проверки из исходников откройте `check-proxy.cmd`.

## Проверки и публикация

При push и pull request GitHub Actions запускает проверки на Windows, тестирует изоляцию профилей в браузере, собирает переносимый менеджер и проверяет его запуск. Результаты доступны на вкладке [Actions](https://github.com/Depmaster60/Exradrect/actions). При отправке тега вида `v1.2.3` успешно проверенный ZIP публикуется в Releases.

```powershell
python tools/build.py
python -m unittest discover -v
python -m tests.browser_checks --profiles 2
```

Для локальной упаковки выполните `python -m pip install pyinstaller==6.16.0`, затем `python tools/package_windows.py`. Готовый файл появится в `dist/Extrad-Windows-x64.zip`.

Чтобы сохранить правки на GitHub, проверьте `git status` и `git diff`, добавьте нужные файлы командой `git add`, затем выполните `git commit -m "Описание изменения"` и `git push`. Рабочие базы, пароли, кэши и локальные отчёты исключены из Git.

[Лицензия менеджера](LICENSE) · [Лицензия включённых исходников Chromium](tools/native-patches/CHROMIUM-LICENSE)
