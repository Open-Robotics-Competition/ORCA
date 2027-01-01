from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path, re_path
from django.views.generic import RedirectView
from . import views, transfer, results, hosting

urlpatterns = [
    path("events/<slug:public_id>/start/", hosting.start, name="start"),
    re_path(r"^(?P<public_id>ORC-[A-Za-z0-9-]+)/(?P<role>control|inspection|info)/$", hosting.display,name="display"),
    re_path(r"^(?P<path>assets/[\w.-]+|[\w-]+\.(?:png|gif|ttf|mp3))$", hosting.asset),
    path("venue/", RedirectView.as_view(pattern_name="workspace", permanent=False)),
    path("events/<uuid:pk>/venue/", transfer.connect, name="connect"),
    path("venue/offline/<str:source>/", transfer.connect, name="connect_offline"),
    path("api/v1/venue/", transfer.venue),
    path("demo/", transfer.demo, name="demo"),
    path("results/<int:pk>/", results.detail, name="results"),
    path("robots/<int:pk>/", results.robot, name="robot"),
    path("", views.events, {"home": True}, name="home"),
    path("events/", views.events, name="events"),
    path("login/", LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("signup/", views.signup, name="signup"),
    path("my-teams-events/", views.workspace, name="workspace"),
    path("workspace/", RedirectView.as_view(pattern_name="workspace", permanent=True)),
    path("teams/", views.teams, name="teams"),
    path("teams/new/", views.new_team, name="new_team"),
    path("teams/<int:pk>/", views.team, name="team"),
    path("events/new/", views.edit_event, name="new_event"),
    path("events/<uuid:pk>/edit/", views.edit_event, name="edit_event"),
    path("events/<uuid:pk>/", views.event, name="event"),
    path("events/<slug:public_id>/live/", results.live, name="live"),
    path("events/<slug:public_id>/", views.event, name="public_event"),
    path("events/<uuid:pk>/action/", views.event_action, name="event_action"),
    path("reviews/", views.reviews, name="reviews"),
]
