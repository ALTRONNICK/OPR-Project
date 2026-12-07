# Публикация сайта: Render Web Service + Render PostgreSQL

Проект подготовлен для бесплатного учебного развёртывания на Render. Веб-приложение и PostgreSQL создаются в одном регионе Frankfurt и связываются через приватный внутренний адрес базы данных. Neon и другие внешние базы данных не нужны.

> **Важное ограничение бесплатного тарифа:** бесплатная база Render Postgres имеет 1 ГБ хранилища и удаляется через 30 дней после создания (после окончания срока есть 14-дневное окно для перехода на платный тариф, затем база с данными удаляется). Автоматические резервные копии для Free Postgres не предоставляются. Бесплатный Web Service засыпает после 15 минут без обращений и обычно просыпается примерно за минуту. Эти условия подходят для короткой демонстрации на 1–2 недели, но не для долговременной эксплуатации.

## Что уже настроено в проекте

- `render.yaml` описывает бесплатные Web Service и PostgreSQL, оба в Frankfurt.
- `build.sh` устанавливает зависимости, собирает статику и применяет миграции.
- Gunicorn запускает Django через `optimization_site.wsgi:application`.
- WhiteNoise обслуживает CSS, JavaScript и локальную копию Plotly.js.
- `DATABASE_URL` автоматически поступает из внутреннего connection string Render Postgres.
- `DJANGO_SECRET_KEY` генерируется Render.
- `DJANGO_DEBUG=false`, HTTPS, безопасные cookies, `ALLOWED_HOSTS` и CSRF-настройки включаются для production.
- Если `DATABASE_URL` отсутствует в локальном режиме, приложение по-прежнему использует SQLite `db.sqlite3`.
- `/health/` проверяет доступность приложения и БД.

## Шаг 1. Загрузить проект в GitHub

Render Blueprint разворачивает проект из Git-репозитория; ZIP напрямую как источник кода не подключается.

1. Создайте на GitHub новый приватный репозиторий, например `opr-optimization-site`.
2. Распакуйте ZIP проекта.
3. Откройте PowerShell в папке, где лежат `manage.py`, `render.yaml` и `build.sh`.
4. Выполните команды, заменив адрес репозитория на свой:

```powershell
git init
git add .
git commit -m "Prepare OPR Django app for Render"
git branch -M main
git remote add origin https://github.com/YOUR_ACCOUNT/opr-optimization-site.git
git push -u origin main
```

Не добавляйте `db.sqlite3`, `.env`, резервные копии или экспорт пользовательских данных в GitHub. `.gitignore` уже исключает локальную базу и секреты.

## Шаг 2. Создать Render Blueprint

1. Зарегистрируйтесь или войдите на <https://dashboard.render.com/>.
2. Подключите GitHub в настройках Render и разрешите доступ к приватному репозиторию.
3. В панели Render нажмите **New → Blueprint**.
4. Выберите репозиторий `opr-optimization-site` и ветку `main`.
5. Render прочитает `render.yaml`. В Blueprint будут определены два ресурса:
   - Web Service `opr-optimization` — план Free;
   - Postgres `opr-optimization-db` — план Free.
6. Оба ресурса размещаются во Frankfurt. Не меняйте регион только у одного из ресурсов: для приватного внутреннего подключения регион должен совпадать.
7. Нажмите **Apply** и дождитесь сборки.

Render сам создаст базу и передаст веб-сервису внутренний адрес через `DATABASE_URL`. Не нужно вручную копировать внешний URL базы. Секретный ключ Django генерируется автоматически.

## Шаг 3. Проверить развёртывание

После успешного Deploy Render покажет публичный адрес, например:

`https://opr-optimization.onrender.com/`

Проверьте:

- `https://ВАШ-СЕРВИС.onrender.com/health/` — должен вернуть `{"status":"ok"}` при доступной БД;
- главную страницу — регистрация и вход;
- создание расчёта каждым методом;
- сохранение параметров, выход и повторный вход;
- открытие уже рассчитанной задачи после обновления страницы;
- обе 3D-визуализации генетического алгоритма;
- приватность: второй тестовый пользователь не должен видеть расчёты первого.

## Шаг 4. Перенос локальных пользователей и расчётов (необязательно)

Новая облачная база создаётся пустой. Если нужно перенести данные из локального `db.sqlite3`, сначала сделайте резервную копию.

1. В локальной папке проекта (без `DATABASE_URL`) примените все миграции:

```powershell
python manage.py migrate
```

2. Экспортируйте пользователей и расчёты в fixture:

```powershell
python manage.py dumpdata auth.user optimizer.calculation --indent 2 --output deployment_data.json
```

3. В панели Render откройте PostgreSQL `opr-optimization-db` → **Connect** и скопируйте **External Database URL**. Не передавайте его в чат и не сохраняйте в Git.

4. В PowerShell временно задайте URL и загрузите fixture в облачную базу:

```powershell
$env:DATABASE_URL = Read-Host "Вставьте External Database URL из Render"
python manage.py migrate
python manage.py loaddata deployment_data.json
Remove-Item Env:DATABASE_URL
```

Внешняя строка подключения Render должна требовать TLS (`sslmode=require`). Не используйте внутренний URL с локального компьютера: он доступен только из сервисов Render в том же регионе.

5. После успешного импорта удалите `deployment_data.json` или сохраните его в безопасном месте. Не добавляйте fixture в репозиторий.

Сессии браузеров не переносятся: пользователям потребуется войти в опубликованный сайт заново. Django-пароли хранятся в виде хешей и при корректном импорте сохраняются.

## Шаг 5. Резервная копия перед окончанием бесплатного срока

У Render Free Postgres нет автоматических резервных копий. Перед окончанием демонстрации обязательно сделайте экспорт из Render Dashboard или через `pg_dump`, используя **External Database URL**:

```powershell
pg_dump "$env:DATABASE_URL" --format=custom --file=opr_backup.dump
```

Для `pg_dump` потребуется установленный PostgreSQL client tools. Храните `opr_backup.dump` вне GitHub. Восстановление в новую PostgreSQL-базу выполняется через `pg_restore`.

## Лимиты бесплатного Render

- Free Web Service: 512 МБ RAM и 0.1 CPU; засыпает после 15 минут бездействия, холодный запуск обычно занимает около минуты.
- Render выделяет 750 бесплатных instance-hours на workspace за календарный месяц.
- Free Postgres: 1 ГБ, до 100 подключений, одна бесплатная база на workspace; срок жизни — 30 дней.
- Free Postgres может перезапускаться и проходить обслуживание; автоматические резервные копии и managed connection pooling не входят в бесплатный план.

Для учебной демонстрации с небольшим количеством пользователей этих ресурсов должно хватить. Генетический алгоритм с очень большой популяцией или сотнями поколений может приближаться к лимитам CPU/времени выполнения бесплатного сервиса; для демонстрации используйте умеренные параметры и проверьте расчёт на опубликованной версии.

## Локальная работа не меняется

На Windows можно продолжать запускать сайт локально через SQLite:

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Без переменной `DATABASE_URL` используется `db.sqlite3`; в Render она автоматически формируется из ресурса Postgres в `render.yaml`.
