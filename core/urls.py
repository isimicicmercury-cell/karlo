from django.urls import path

from core import views

urlpatterns = [
    # Dashboard
    path("", views.dashboard, name="dashboard"),

    # Clients
    path("clients/", views.clients_list, name="clients_list"),
    path("clients/<str:client_id>/", views.client_detail, name="client_detail"),

    # Candidates
    path("candidates/", views.candidates_list, name="candidates_list"),
    path("candidates/new/", views.candidate_create, name="candidate_create"),
    path("candidates/<str:candidate_id>/", views.candidate_detail, name="candidate_detail"),

    # Placements
    path("placements/<str:placement_id>/", views.placement_detail, name="placement_detail"),

    # CSV Import
    path("import/", views.csv_import, name="csv_import"),
]
