# Style LAB: закрытые лукбуки стилиста

Сайт под одного автора: стилист публикует лукбуки (образы + ссылки на вещи),
полные лукбуки открываются после оплаты. Оплата через Stripe, модерация через админку.

## Что уже работает

| Часть | Где в коде |
|---|---|
| Лукбуки и вещи, статусы `черновик → на модерации → опубликован / отклонён` | `apps/lookbooks/models.py` |
| Кабинет автора и модерация (Django Admin, группа «Редактор») | `apps/lookbooks/admin.py` |
| Пейволл: без доступа в HTML нет ни вещей, ни ссылок, ни фото | `templates/lookbooks/detail.html` |
| Ссылки на вещи через `/go/<id>/`: проверка доступа + счётчик кликов | `apps/lookbooks/views.py` |
| Фото вещей в приватном хранилище, отдаются только с доступом | `apps/lookbooks/views.py → private_media` |
| Тарифы: разовый «Сезон» (29 €, 92 дня), подписка (5 €/мес), консультация | `apps/billing/models.py` |
| Stripe Checkout, Customer Portal, вебхуки с проверкой подписи и защитой от дублей | `apps/billing/services.py`, `views.py` |
| Регистрация по email, вход, восстановление пароля, кабинет | `apps/accounts/` |
| Тесты на оплату, вебхуки, доступ, модерацию (26 шт.) | `apps/*/tests.py` |

## Запуск на Windows

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # заполнить SECRET_KEY, DEMO_PASSWORD
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo --users
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Сайт: http://127.0.0.1:8000, админка: http://127.0.0.1:8000/admin/

Тестовые пользователи из `seed_demo --users` (пароль = `DEMO_PASSWORD` из `.env`):
- `editor@demo.local`: редактор, может создавать лукбуки, но не публиковать;
- `member@demo.local`: участница с оплаченным сезоном.

Тесты: `.\.venv\Scripts\python.exe manage.py test apps`

## Как подключить Stripe (тестовый режим, бесплатно)

1. Зарегистрироваться на stripe.com. Ничего не платится, тестовый режим включён сразу.
2. Dashboard → Developers → API keys → скопировать `sk_test_...` в `STRIPE_SECRET_KEY`.
3. Product catalog → создать продукты и цены:
   - «Сезон»: One-off, 29 EUR;
   - «Помесячно»: Recurring, monthly, 5 EUR;
   - «Консультация»: One-off.
   Скопировать `price_...` каждой цены в админке: **Оплата → Тарифы → Stripe price ID**.
4. Settings → Billing → Customer portal → сохранить настройки (нужно один раз для кнопки «Управлять оплатой»).
5. Вебхуки локально через [Stripe CLI](https://docs.stripe.com/stripe-cli):
   ```powershell
   stripe login
   stripe listen --forward-to localhost:8000/billing/webhook/stripe/
   ```
   CLI напечатает `whsec_...`, его в `STRIPE_WEBHOOK_SECRET`.
6. Оплатить тестовой картой `4242 4242 4242 4242`, любая будущая дата, любой CVC.

Даже без `stripe listen` доступ откроется: страница успеха сама спрашивает Stripe о платеже.
Вебхуки нужны для продлений подписки, отмен и возвратов.

На сервере: Dashboard → Developers → Webhooks → endpoint `https://домен/billing/webhook/stripe/`,
события `checkout.session.*`, `customer.subscription.*`, `charge.refunded`.

## Роли

- **Ты (суперпользователь)**: всё видишь, одобряешь лукбуки действием «Одобрить и опубликовать».
- **Автор**: в админке создать пользователя, отметить «Статус персонала», добавить в группу «Редактор».
  Она добавляет лукбук, вещи (фото, магазин, цена, ссылка) и сохраняет с галочкой «Отправить на модерацию».
  Любая её правка опубликованного лукбука снова отправляет его на модерацию.
  `EDITOR_AUTOPUBLISH=True` в `.env` отключает модерацию.

## Что дальше (по плану из чата)

1. Ключи Stripe и прогон реальной тестовой оплаты (нужен аккаунт Stripe).
2. Настоящий контент и фото от автора, тексты оферты и политики (с бухгалтером/юристом).
3. Деплой: VPS (Hetzner / OVH / Netcup, ~5–10 €/мес), домен, nginx + Let's Encrypt,
   `PRIVATE_MEDIA_X_ACCEL=True` для отдачи приватных фото через nginx, бэкапы Postgres.
4. Почта (SMTP, например Brevo или Postmark) для восстановления пароля и уведомлений.
5. Потом: Telegram-бот с тестами из документа автора, он подключится к тем же оплатам и доступам.
