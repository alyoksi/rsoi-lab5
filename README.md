# Лабораторная работа #5

![GitHub Classroom Workflow](../../workflows/GitHub%20Classroom%20Workflow/badge.svg?branch=master)

## OAuth2 Authorization

### Формулировка

На базе [Лабораторной работы #4](https://github.com/bmstu-rsoi/lab2-template) реализовать OAuth2 token-based
авторизацию.

* Для авторизации использовать OpenID Connect, в роли Identity Provider использовать стороннее решение.
* На Identity Provider настроить
  использование [Resource Owner Password flow](https://auth0.com/docs/authorization/flows/resource-owner-password-flow)
  (в одном запросе передается `clientId`, `clientSecret`, `username`, `password`).
* Все методы `/api/**` (кроме `/api/v1/authorize` и `/api/v1/callback`) на всех сервисах закрыть token-based
  авторизацией.
* В качестве токена использовать [JWT](https://jwt.io/introduction), для валидации токена
  использовать [JWKs](https://auth0.com/docs/security/tokens/json-web-tokens/json-web-key-sets), _запрос к Identity
  Provider делать не нужно_.
* JWT токен пробрасывать между сервисами, при получении запроса валидацию токена так же реализовать через JWKs.
* Убрать заголовок `X-User-Name` и получать пользователя из JWT-токена.
* Если авторизация некорректная (отсутствие токена, ошибка валидации JWT токена, закончилось время жизни токена
  (поле `exp` в payload)), то отдавать 401 ошибку.
* В `scope` достаточно указывать `openid profile email`.

### Требования

1. Для автоматических прогонов тестов в файле [autograding.json](.github/classroom/autograding.json)
   и [classroom.yml](.github/workflows/classroom.yml) заменить `<variant>` на ваш вариант.
1. Код хранить на Github, для сборки использовать Github Actions.
1. Каждый сервис должен быть завернут в docker.
1. В classroom.yml дописать шаги на сборку, прогон unit-тестов.

### Пояснения

1. В роли Identity Provider можно использовать любое решение, вот несколько рабочих вариантов:
    1. [Okta](https://developer.okta.com/docs/guides/)
    2. [Auth0](https://auth0.com/developers)
2. Для получения metadata для OpenID Connect можно
   использовать [Well-Known URI](https://auth0.com/docs/security/tokens/json-web-tokens/locate-json-web-key-sets):
   `https://[base-server-url]/.well-known/openid-configuration`.
3. Из Well-Known metadata можно получить Issuer URI и JWKs URI.
4. Для реализации OAuth2 можно использовать сторонние библиотеки.

### Прием задания

1. При получении задания у вас создается fork этого репозитория для вашего пользователя.
2. После того как все тесты успешно завершатся, в Github Classroom на Dashboard будет отмечено успешное выполнение
   тестов.

### Варианты заданий

Распределение вариантов заданий аналогично [ЛР #2](https://github.com/bmstu-rsoi/lab2-template).

## Вариант 1. Flight Booking System

Gateway принимает совместимую с коллекцией форму на `POST /oauth/token`, преобразует
`clientId` и `clientSecret` в поля Keycloak и запрашивает scope `openid profile email`.
Keycloak выдаёт JWT для клиента `flight-api`. Каждый сервис проверяет подпись RS256,
`exp`, `iss`, `aud` и тип access token, а имя пользователя берёт из `preferred_username`.
Gateway передаёт исходный токен всем сервисам. Публичный issuer может отличаться
от внутреннего адреса JWKS. Каждый процесс хранит ключи пять минут и может обновить
их раньше при неизвестном `kid`. Повторные запросы из-за неизвестного ключа или сбоя
JWKS ограничены интервалом в пять секунд.

Health endpoints открыты для проб. Исключения `/api/v1/authorize` и `/api/v1/callback`
зарезервированы в проверке доступа. В Password Grant клиент использует `/oauth/token`.
Отложенные компенсации сохраняют исходный токен в памяти Gateway. Если следующая попытка
приходится на время после истечения токена или сервис возвращает 401, Gateway завершает
эту попытку и пишет в журнал URL операции и причину. При длительном сбое такая компенсация
может остаться невыполненной.

### Локальный запуск с существующим Keycloak

В realm `rsoi` клиенту `flight-api` нужны **Client authentication** и **Direct access grants**.
Если проверка ниже показывает, что в `aud` отсутствует `flight-api`, в выделенном client scope
клиента добавьте mapper типа **Audience**, укажите **Included Client Audience** `flight-api`
и включите **Add to access token**. [Справочник мапперов Keycloak](https://www.keycloak.org/admin-api/protocol-mappers)

Сохраните client secret и пароль `test-user` в локальном `.env` как присваивания Bash
`KEYCLOAK_CLIENT_SECRET='…'` и `KEYCLOAK_TEST_PASSWORD='…'`. Для другого пользователя
задайте `KEYCLOAK_TEST_USERNAME`.

```bash
set -a
source ./.env
set +a
python3 tools/check_keycloak.py

# Один раз для уже запущенного контейнера rsoi-keycloak
docker network create rsoi-lab5-local
docker network connect --alias keycloak rsoi-lab5-local rsoi-keycloak

docker compose -p rsoi-lab5 -f docker-compose.yml -f docker-compose.local.yml up -d --build --wait
```

Gateway слушает `http://127.0.0.1:8080`. Его контейнер обращается к Keycloak через
`keycloak:8080`, а сервисы ожидают issuer `http://localhost:8081/realms/rsoi`.
Порт Gateway можно изменить через `GATEWAY_PORT`.

### Тесты

```bash
# В активном Python 3.10 virtualenv
python -m pip install -r common/requirements.txt -r gateway/requirements.txt -r ticket-service/requirements.txt pytest==8.3.5
python -m pytest -q gateway

# В Bash с экспортированными переменными из .env и Newman 6.2.3
(
  postman_file=$(mktemp)
  trap 'unlink "$postman_file"' EXIT
  python3 tools/postman_environment.py "$postman_file" &&
    newman run -e "$postman_file" v1/postman/collection.json
)
```

GitHub Actions собирает образы и поднимает PostgreSQL и отдельный Keycloak с
`docker-compose.keycloak.yml`. Workflow генерирует одноразовые учётные данные, проверяет
audience и запускает оригинальную коллекцию через Newman. На push в `master`
Newman запускается через GitHub Classroom. На pull request он запускается напрямую.

### Подготовка к развёртыванию в Timeweb Cloud

GitHub Actions проверяет Compose-стенд на runner. Для Timeweb подготовлены чарты,
которые устанавливаются в отдельный namespace `rsoi-lab5`. Traefik принимает публичные
запросы на HTTPS-хостах API и Keycloak. Сервисам доступны внутренние HTTP-адреса,
а Keycloak хранит состояние в отдельном PostgreSQL с PVC. [Keycloak за reverse proxy](https://www.keycloak.org/server/reverseproxy)

Для установки нужны DNS-записи обоих хостов на адрес Traefik, IngressClass
`traefik`, entrypoint `websecure` и TLS Secrets `lab5-api-tls` и `lab5-id-tls`
в namespace `rsoi-lab5`. Кластеру нужен StorageClass по умолчанию для PVC.

Соберите и опубликуйте образы под отдельным тегом ЛР № 5. Подставьте имя своего
репозитория Docker Hub и домены.

```bash
export DOCKERHUB_USERNAME=your-dockerhub-user
export IMAGE_TAG="lab5-$(git rev-parse --short HEAD)"
docker compose build --push

kubectl create namespace rsoi-lab5
bash k8s/create-db-secret.sh rsoi-lab5
kubectl apply -n rsoi-lab5 -f k8s/postgres.yaml
kubectl rollout status -n rsoi-lab5 statefulset/postgres --timeout=5m
```

Создайте TLS Secrets для выбранных хостов и Secret `keycloak-secrets` с ключами
`db-password`, `admin-password`, `client-secret`, `test-password` из безопасного
локального источника. Keycloak использует эти значения для PostgreSQL, начального
администратора, OIDC-клиента и пользователя `test-user`. Сохраните Secret при обновлении
релиза с существующим PVC. Параметры импортированного realm после первого запуска
обновляются через администрирование Keycloak. [Импорт realm](https://www.keycloak.org/server/importExport)

```bash
api_host=flight.example.org
id_host=sso.example.org

helm upgrade --install keycloak helm/keycloak -n rsoi-lab5 --wait --timeout 7m \
  --set-string host="$id_host" --set-string ingress.tlsSecret=lab5-id-tls \
  --set-file realm=keycloak/rsoi-realm.json

for service in flight-service ticket-service bonus-service gateway; do
  helm upgrade --install "$service" helm/service -n rsoi-lab5 --wait --timeout 5m \
    -f "helm/values/$service.yaml" \
    --set-string imageRegistry="docker.io/$DOCKERHUB_USERNAME" \
    --set-string imageTag="$IMAGE_TAG" \
    --set-string oidc.issuer="https://$id_host/realms/rsoi" \
    --set-string ingress.host="$api_host" --set-string ingress.tlsSecret=lab5-api-tls
done
```

Для проверки кластера экспортируйте `OIDC_ISSUER=https://$id_host/realms/rsoi`,
`SERVICE_URL=https://$api_host` и учётные данные из `keycloak-secrets`. Затем выполните
`python3 tools/check_keycloak.py` и команду Newman из раздела «Тесты».
