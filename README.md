# Лабораторная работа #5

![GitHub Classroom Workflow](../../workflows/GitHub%20Classroom%20Workflow/badge.svg?branch=master)

## OAuth2 Authorization

```mermaid
sequenceDiagram
    actor Client as Клиент / Postman
    participant Gateway
    participant Keycloak
    participant Flight as Flight Service
    participant Ticket as Ticket Service
    participant Bonus as Bonus Service

    Note over Client,Keycloak: Получение токена
    Client->>Gateway: POST /oauth/token<br/>Логин, пароль, clientId, clientSecret
    Gateway->>Keycloak: POST .../token<br/>grant_type=password, scope=openid profile email
    Keycloak-->>Gateway: Подписанный access_token
    Gateway-->>Client: Ответ Keycloak с access_token

    Note over Client,Bonus: Покупка билета
    Client->>Gateway: POST /api/v1/tickets<br/>Authorization: Bearer JWT
    opt Для проверки требуется обновить ключи Gateway
        Gateway->>Keycloak: GET .../certs
        Keycloak-->>Gateway: JWKS с публичными ключами
    end
    Gateway->>Gateway: Проверка JWT
    alt JWT действителен
        Note over Flight,Bonus: Каждый сервис проверяет исходный JWT по своему кешу JWKS
        Gateway->>Flight: Получить рейс + JWT
        Flight-->>Gateway: Данные рейса
        Gateway->>Ticket: Создать билет + JWT
        Ticket-->>Gateway: Билет с владельцем из preferred_username
        Gateway->>Bonus: Начислить или списать бонусы + JWT
        alt Бонусная операция выполнена
            Bonus-->>Gateway: Суммы оплаты и баланс
            Gateway-->>Client: 200 OK, билет и бонусы
        else Ошибка бонусной операции
            Bonus--xGateway: Ошибка или тайм-аут
            Gateway->>Ticket: Откатить создание билета + JWT
            Note over Gateway,Ticket: При недоступности Ticket откат можно повторить до истечения JWT
            Gateway-->>Client: Ошибка покупки
        end
    else Токен отсутствует или не прошёл проверку
        Gateway-->>Client: 401 Unauthorized
    end
```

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