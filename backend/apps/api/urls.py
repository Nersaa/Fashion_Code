from django.urls import path

from . import views

app_name = "api"

urlpatterns = [
    # Content
    path("site/", views.site, name="site"),
    path("home/", views.home, name="home"),
    path("offer/", views.offer, name="offer"),
    path("looks/", views.looks, name="looks"),
    path("looks/<slug:slug>/", views.look_detail, name="look"),
    # Buying
    path("products/<slug:slug>/", views.product, name="product"),
    path("checkout/<slug:slug>/", views.checkout, name="checkout"),
    path("payment-status/", views.payment_status, name="payment_status"),
    path("health/", views.health, name="health"),
    path("account/", views.account, name="account"),
    path("account/cancel/", views.cancel, name="cancel"),
    path("account/delete/", views.account_delete, name="account_delete"),
    path("style-test/", views.style_test, name="style_test"),
    path("style-test/answer/", views.style_test_answer, name="style_test_answer"),
    path("style-test/finish/", views.style_test_finish, name="style_test_finish"),
    path("style-test/restart/", views.style_test_restart, name="style_test_restart"),
    path("telegram/link/", views.telegram_link, name="telegram_link"),
    # Accounts
    path("auth/csrf/", views.csrf, name="csrf"),
    path("auth/login/", views.sign_in, name="login"),
    path("auth/logout/", views.sign_out, name="logout"),
    path("auth/signup/", views.sign_up, name="signup"),
    path("auth/confirm-email/", views.confirm_email, name="confirm_email"),
    path("auth/confirm-email/send/", views.confirm_email_send, name="confirm_email_send"),
    path("auth/password-reset/", views.password_reset, name="password_reset"),
    path("auth/password-reset/check/", views.password_reset_check, name="password_reset_check"),
    path("auth/password-reset/confirm/", views.password_reset_confirm, name="password_reset_confirm"),
]
