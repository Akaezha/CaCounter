# Деплой CaCounter на сервер — шпаргалка

Сервер: Datacheap VPS, IP `46.8.113.3`, домен `akaezha.datacheap.ru`
Панель: https://vm.retzor.com (VMmanager) — управление самой машиной, диска/файлов там нет
GitHub: приватный репозиторий `Akaezha/CaCounter`

---

## 1. Первичная настройка (один раз)

### 1.1 Залить проект на GitHub

```bash
git init
git add .
git commit -m "Первый коммит"
git branch -M main
git remote add origin https://github.com/Akaezha/CaCounter.git
git push -u origin main
```

### 1.2 Подключиться к серверу

```bash
ssh root@46.8.113.3
```
Пароль — из письма при заказе VPS (или сбросить в панели VMmanager → Информация).

### 1.3 Поставить Docker

```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin docker-buildx-plugin
```

### 1.4 Настроить deploy key для приватного репозитория

На сервере:
```bash
ssh-keygen -t ed25519 -C "cacounter-server" -f ~/.ssh/cacounter_deploy -N ""
cat ~/.ssh/cacounter_deploy.pub
```
Скопировать вывод → GitHub репозиторий → Settings → Deploy keys → Add deploy key → вставить (read-only достаточно).

### 1.5 Клонировать репозиторий

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/cacounter_deploy -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new" git clone git@github.com:Akaezha/CaCounter.git /opt/cacounter

cd /opt/cacounter
git config core.sshCommand "ssh -i ~/.ssh/cacounter_deploy -o IdentitiesOnly=yes"
```
(вторая команда — чтобы дальше `git pull` работал без указания ключа вручную)

### 1.6 Создать .env с секретами

```bash
cat > /opt/cacounter/.env << 'EOF'
GEMINI__API_KEYS=твой_ключ_gemini
TELEGRAM__BOT_TOKEN=твой_токен_бота
TELEGRAM__ALLOWED_USER_IDS=
LOG_LEVEL=INFO
EOF
```

### 1.7 Закрыть Mongo/Redis от интернета + включить пароли

**Важно:** по умолчанию `docker-compose.yml` может публиковать порты 27017 (Mongo) и 6379 (Redis) наружу без пароля — это дыра в безопасности, её сканируют боты и чистят данные. Обязательно:

```bash
cat > /opt/cacounter/setup_auth.sh << 'EOF'
#!/bin/bash
set -e
MONGO_PASS=$(openssl rand -hex 24)
REDIS_PASS=$(openssl rand -hex 24)

cat > /opt/cacounter/docker-compose.yml << YAML
services:
  cacounter_app:
    build:
      context: .
    env_file:
      - .env
    depends_on:
      cacounter_base:
        condition: service_healthy
      cacounter_cache:
        condition: service_started
    restart: unless-stopped

  cacounter_base:
    image: mongo:8.0
    restart: unless-stopped
    environment:
      MONGO_INITDB_ROOT_USERNAME: cacounter_admin
      MONGO_INITDB_ROOT_PASSWORD: ${MONGO_PASS}
    volumes:
      - cacounter_base_data:/data/db
    healthcheck:
      test: ["CMD-SHELL", "mongosh --quiet -u cacounter_admin -p ${MONGO_PASS} --authenticationDatabase admin --eval \"db.adminCommand('ping').ok\""]
      interval: 10s
      timeout: 5s
      retries: 10

  cacounter_cache:
    image: redis:7-alpine
    restart: unless-stopped
    command: ["redis-server", "--requirepass", "${REDIS_PASS}"]

volumes:
  cacounter_base_data:
YAML

sed -i '/^MONGO__URI=/d; /^REDIS__URI=/d' /opt/cacounter/.env
echo "MONGO__URI=mongodb://cacounter_admin:${MONGO_PASS}@cacounter_base:27017/?authSource=admin" >> /opt/cacounter/.env
echo "REDIS__URI=redis://:${REDIS_PASS}@cacounter_cache:6379/0" >> /opt/cacounter/.env

echo "Готово. Пароли сгенерированы и записаны в docker-compose.yml и .env"
EOF
chmod +x /opt/cacounter/setup_auth.sh
bash /opt/cacounter/setup_auth.sh
```

### 1.8 Первый запуск

```bash
cd /opt/cacounter
docker compose down -v      # если до этого что-то уже стояло без auth
docker compose up -d --build
```

---

## 2. Обычный цикл обновлений (после каждого пуша)

**На своём компьютере**, в папке проекта:
```bash
git add .
git commit -m "описание изменений"
git push
```

**На сервере** (по SSH, в `/opt/cacounter`):
```bash
git pull && docker compose up -d --build
```
Пересборка нужна всегда — код "зашит" в Docker-образ, простого `git pull` без `--build` недостаточно.
Базы (Mongo/Redis) при этом не трогаются, данные сохраняются.

---

## 3. Полезные команды

**Логи бота (в реальном времени):**
```bash
docker compose logs -f cacounter_app
```

**Логи всех контейнеров:**
```bash
docker compose logs -f
```

**Последние 100 строк без live-режима:**
```bash
docker compose logs --tail 100 cacounter_app
```

**Статус контейнеров:**
```bash
docker ps -a
```

**Посмотреть профили пользователей в базе:**
```bash
docker exec -it cacounter-cacounter_base-1 mongosh --quiet -u cacounter_admin -p "$(grep MONGO_INITDB_ROOT_PASSWORD docker-compose.yml | awk '{print $2}')" --authenticationDatabase admin --eval "printjson(db.getSiblingDB('normeat').user_profiles.find({}, {telegram_user_id:1, sex:1, created_at:1, _id:0}).toArray())"
```

**Проверить, что порты Mongo/Redis не торчат наружу (пусто = хорошо):**
```bash
ss -tlnp | grep -E "27017|6379"
```

---

## 4. Редактирование файлов сервера визуально (VS Code Remote-SSH)

1. В VS Code: Extensions (`Ctrl+Shift+X`) → установить **Remote - SSH** (Microsoft)
2. `Ctrl+Shift+P` → `Remote-SSH: Add New SSH Host` → ввести `ssh root@46.8.113.3`
3. `Ctrl+Shift+P` → `Remote-SSH: Connect to Host` → выбрать `46.8.113.3` → платформа **Linux** → ввести пароль
4. File → Open Folder → `/opt/cacounter`

Если при подключении ошибка про права на `.ssh/config` — в PowerShell на своём компьютере:
```powershell
icacls "$env:USERPROFILE\.ssh\config" /inheritance:r
icacls "$env:USERPROFILE\.ssh\config" /grant:r "$($env:USERNAME):F"
```

---

## 5. Где что лежит

| Что | Где |
|---|---|
| Код проекта на сервере | `/opt/cacounter` |
| Секреты (.env) | `/opt/cacounter/.env` (не в git) |
| GitHub репозиторий | `github.com/Akaezha/CaCounter` (приватный) |
| Deploy key на сервере | `~/.ssh/cacounter_deploy` |
| Панель VPS | `https://vm.retzor.com` |
| Telegram-бот | `@CaCountbot` |
