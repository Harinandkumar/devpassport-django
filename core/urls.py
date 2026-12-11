from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('signup', views.signup, name='signup'),
    path('login', views.login_view, name='login'),
    path('logout', views.logout_view, name='logout'),
    path('dashboard', views.dashboard, name='dashboard'),
    path('profile/edit', views.profile_edit, name='profile_edit'),
    path('import', views.import_github, name='import'),
    path('p/<slug:handle>', views.passport, name='passport'),
    path('projects', views.projects, name='projects'),
    path('projects/new', views.project_new, name='project_new'),
    path('projects/<int:pk>', views.project_detail, name='project_detail'),
    path('projects/<int:pk>/apply', views.apply, name='apply'),
    path('applications/<int:pk>/decide', views.decide, name='decide'),
    path('projects/<int:pk>/board', views.board, name='board'),
    path('projects/<int:pk>/tasks/add', views.add_task, name='add_task'),
    path('tasks/<int:pk>/move', views.move_task, name='move_task'),
    path('tasks/<int:pk>/claim', views.claim_task, name='claim_task'),
    path('match', views.match, name='match'),
    path('contributions', views.contributions, name='contributions'),
    path('settings', views.settings_view, name='settings'),
]
