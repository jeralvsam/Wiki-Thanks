from django.urls import path
from .views import (
    home,
    get_revisions,
    send_thank,
    wiki_login,
    wiki_callback,
    wiki_login_status,
)

urlpatterns = [
    path("", home, name="home"),
    path("get-revisions/", get_revisions, name="get_revisions"),
    path("send-thank/", send_thank, name="send_thank"),
    path("wiki-login-status/", wiki_login_status, name="wiki_login_status"),  # works now

    # Wikipedia OAuth
    path("login/", wiki_login, name="wiki_login"),
    path("wiki-callback/", wiki_callback, name="wiki_callback"),
]