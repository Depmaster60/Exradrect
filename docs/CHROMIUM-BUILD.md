# Сборка собственного Chromium для Windows

Команды запускаются из корня клонированного репозитория. Скрипты используют соседний каталог `..\ExradrectBuild` для исходников и инструментов. Для запуска переносимого менеджера этот этап необязателен.

## Требования

Официальная [инструкция Windows](https://chromium.googlesource.com/chromium/src/+/main/docs/windows_build_instructions.md), просмотренная 11 ноября 2026, указывает Visual Studio 2026 >=18.0, Desktop development with C++, MFC/ATL, Windows SDK **10.0.28000.2270**; для Windows 11 — SDK Debugging Tools >=10.0.26100.3323. Минимум 8 GiB RAM, рекомендовано более 16 GiB, NTFS и не менее 100 GB свободного места; полный checkout и сборка могут потребовать существенно больше.

Скачивать Visual Studio следует с [официального сайта Microsoft](https://visualstudio.microsoft.com/downloads/), SDK — с [официальной страницы Windows SDK](https://developer.microsoft.com/windows/downloads/windows-sdk/). Установщик автоматически не запускается. Наличие папки Include\10.0.28000.0 само по себе не доказывает установленный patch-пакет 10.0.28000.2270: номер пакета нужно сверить в установщике.

В `tools/chromium-revision.txt` выбран конкретный исходный commit:

```text
586ab14421387016fcd09299e5779b944e09384c
```

Это snapshot main, commit position 1738829 от 9 ноября 2026, полученный из [официальных метаданных Gitiles](https://chromium.googlesource.com/chromium/src/+/586ab14421387016fcd09299e5779b944e09384c). Он выбран для воспроизводимой первой попытки, а не как проверенный стабильный выпуск. Страница инструкции именно этой ревизии через веб-просмотр не открылась. После скачивания нужно прочитать `src\docs\windows_build_instructions.md` и сверить требования с установленными компонентами до компиляции.

## Запуск из пользовательского PowerShell

Сначала выполнить проверку без изменений файлов, реестра и PATH:

```powershell
& '.\tools\chromium_preflight.ps1'
```

Код возврата 1 означает отсутствующие предпосылки или невозможность проверки. Скрипт показывает Git, место, NTFS, найденные компоненты VS и SDK. Он не проверяет сеть, RAM и успешность компиляции. В среде помощника Windows PowerShell 5.1 блокирует запуск ошибкой AuthorizationManager; PowerShell 7 выполняет скрипт. Команда подготовки предпочитает установленный `pwsh.exe`, иначе использует `powershell.exe`. Политики выполнения не меняются. Если запуск запрещён, согласовать запуск локального скрипта с политикой компьютера.

После установки компонентов подготовить инструменты:

```powershell
& '.\tools\prepare_chromium.cmd' prepare
```

Команда проверяет предпосылки, клонирует depot_tools только при отсутствии каталога, проверяет origin и отсутствие изменений в существующем checkout. Первый запуск gclient происходит внутри cmd.exe. `DEPOT_TOOLS_WIN_TOOLCHAIN=0` и PATH действуют только в процессе скрипта. Глобальные настройки Git не меняются. depot_tools может обновляться своим стандартным механизмом; его фактический HEAD выводится после инициализации.

Загрузить исходники и зависимости, затем закрепить указанную ревизию:

```powershell
& '.\tools\prepare_chromium.cmd' fetch
```

Загрузка длительная и объёмная. Сначала официальный fetch получает исходники без hooks и полной истории, затем Git переключается на заданный commit, а gclient синхронизирует зависимости и hooks для этого commit. Успех выводится только после проверки HEAD. Это ещё не сборка браузера.

## Если checkout уже существует или загрузка прервалась

Скрипт не клонирует поверх существующего `..\ExradrectBuild\chromium`, не удаляет его и не выполняет reset/clean. Сначала в **cmd.exe** проверить состояние:

```bat
for %I in ("..\ExradrectBuild") do set "BUILD_ROOT=%~fI"
set "PATH=%BUILD_ROOT%\depot_tools;%PATH%"
set "DEPOT_TOOLS_WIN_TOOLCHAIN=0"
cd /d "%BUILD_ROOT%\chromium"
type .gclient
git -C src remote -v
git -C src status --short
git -C src rev-parse HEAD
```

При отсутствующем `src` или повреждённом Git сначала установить, на каком этапе произошёл сбой. Не удалять каталог автоматически. Для целого checkout с правильным origin `https://chromium.googlesource.com/chromium/src.git` и без локальных изменений можно продолжить в cmd.exe:

```bat
git -C src fetch --depth 1 origin 586ab14421387016fcd09299e5779b944e09384c
git -C src checkout --detach 586ab14421387016fcd09299e5779b944e09384c
gclient sync --no-history --revision src@586ab14421387016fcd09299e5779b944e09384c
git -C src rev-parse HEAD
```

Выполнять следующую команду только при успешном завершении предыдущей. Перед изменением ревизии сохранять локальные патчи, если они появятся.

## Первая компиляция после сверки требований

Откройте cmd.exe в корне проекта. Подготовьте каталог сборки, затем запустите скрипт установки патчей и проверки ядра. Каждый шаг требует успешного завершения предыдущего.

```bat
for %I in ("..\ExradrectBuild") do set "BUILD_ROOT=%~fI"
set "PATH=%BUILD_ROOT%\depot_tools;%PATH%"
set "DEPOT_TOOLS_WIN_TOOLCHAIN=0"
pushd "%BUILD_ROOT%\chromium\src"
type docs\windows_build_instructions.md
gn gen out\Exradrect --args="is_debug=true is_component_build=true target_cpu=\"x64\" symbol_level=1 blink_symbol_level=0 v8_symbol_level=0"
popd
apply-native-core.cmd
```

Закройте окна собственной сборки Chromium перед запуском скрипта. После успешной сборки и проверок откройте `launch-compiled.cmd` в корне проекта. Для запуска нужны также DLL и ресурсы из каталога сборки.

## Ошибка MIDL на русской локали

Если MIDL сообщает `output different` и различие находится в хеше ASCII-имени библиотеки TLB, для выбранной ревизии подготовлено общее исправление:

```powershell
py -3.12 '.\tools\fix_midl_locale.py' --apply
```

Скрипт сохраняет исходный midl.py в соседний midl.py.exradrect-original, оставляет сравнение с эталонами включённым и возвращает два ранее заменённых эталона из .original после проверки. Нормализуется хеш имени библиотеки согласно LCID в заголовке TLB; не выполняется принятие произвольных результатов компилятора. Патч проверен нативной компиляцией обоих проблемных IDL, 48 исходными TLB и пятью регрессионными тестами; полная сборка требует отдельного завершения. После будущего обновления Chromium необходимо повторно сверить совместимость патча. Подробности и границы проверки — в LOCAL-STATUS.md.
