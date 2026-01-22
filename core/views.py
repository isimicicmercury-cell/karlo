from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from core.forms import CSVImportForm, CandidateForm, CreateCandidateForm
from core.models import Candidate, Client, Placement, PlacementStage
from core.services.csv_import import import_candidates, import_clients, import_jobs, import_placements


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    total_clients = Client.objects.count()
    total_candidates = Candidate.objects.count()
    active_placements = Placement.objects.exclude(
        current_stage__in=[PlacementStage.FINISHED, PlacementStage.REJECTED]
    ).count()
    ready_to_work = Placement.objects.filter(current_stage=PlacementStage.READY_TO_WORK).count()

    return render(
        request,
        "core/dashboard.html",
        {
            "total_clients": total_clients,
            "total_candidates": total_candidates,
            "active_placements": active_placements,
            "ready_to_work": ready_to_work,
        },
    )


@login_required
def clients_list(request: HttpRequest) -> HttpResponse:
    q = (request.GET.get("q") or "").strip()
    qs = Client.objects.all().annotate(placements_count=Count("placements"))

    if q:
        qs = qs.filter(
            Q(name__icontains=q) |
            Q(client_id__icontains=q) |
            Q(contact_email__icontains=q)
        )

    return render(request, "core/clients_list.html", {"clients": qs, "q": q})


@login_required
def client_detail(request: HttpRequest, client_id: str) -> HttpResponse:
    client = get_object_or_404(Client, client_id=client_id)

    active = client.placements.exclude(
        current_stage__in=[PlacementStage.FINISHED, PlacementStage.REJECTED]
    ).select_related("candidate", "job")

    past = client.placements.filter(
        current_stage__in=[PlacementStage.FINISHED, PlacementStage.REJECTED]
    ).select_related("candidate", "job")

    return render(
        request,
        "core/client_detail.html",
        {"client": client, "active_placements": active, "past_placements": past},
    )


@login_required
def candidates_list(request: HttpRequest) -> HttpResponse:
    q = (request.GET.get("q") or "").strip()
    qs = Candidate.objects.all().annotate(placements_count=Count("placements"))

    if q:
        qs = qs.filter(
            Q(first_name__icontains=q) |
            Q(last_name__icontains=q) |
            Q(candidate_id__icontains=q) |
            Q(email__icontains=q) |
            Q(phone__icontains=q)
        )

    return render(request, "core/candidates_list.html", {"candidates": qs, "q": q})


@login_required
def candidate_create(request: HttpRequest) -> HttpResponse:
    """
    Quick mode: minimal fields (CreateCandidateForm)
    Advanced mode: all fields (CandidateForm) grouped into sections
    """

    def _groups_definition():
        return {
            "Identity": [
                "candidate_id",
                "first_name",
                "last_name",
                "email",
                "phone",
                "oib",
                "ime_oca",
                "ime_majke",
                "datum_rodjenja",
                "mjesto_i_drzava_rodjenja",
                "drzavljanstvo",
            ],
            "Work": [
                "zanimanje",
                "strucna_sprema",
                "radno_mjesto",
            ],
            "Visa / Residence": [
                "prijava_drb",
                "obrazac_za_vizu_ref_br",
                "status_vize_d",
                "vrsta_i_broj_vize_mjesto_izdavanja",
                "rok_vazenja_vize",
                "datum_i_mjesto_ulaska_u_rh",
                "rok_odobrenja_boravka",
            ],
            "Passport / Documents": [
                "vrsta_i_broj_putovnice",
                "mjesto_izdavanja_putovnice",
                "vrijedi_od_do",
                "avionska_karta",
            ],
            "Housing": [
                "novi_smjestaj_boraviste",
                "prethodni_smjestaj",
                "datum_prijave_16a",
                "datum_odjave_16a",
            ],
            "Finance / HZMO": [
                "iban",
                "prijava_hzmo",
                "odjava_hzmo",
            ],
            "Medical": [
                "termin_lijecnickog_pregleda",
                "ordinacija_opce_medicine",
                "ginekolog",
                "stomatolog",
            ],
            "Notes": [
                "terapija_komentar",
            ],
        }

    # Determine mode
    show_advanced = (request.GET.get("advanced") == "1")
    FormClass = CandidateForm if show_advanced else CreateCandidateForm

    if request.method == "POST":
        show_advanced = (request.POST.get("advanced") == "1")
        FormClass = CandidateForm if show_advanced else CreateCandidateForm

        form = FormClass(request.POST)
        if form.is_valid():
            candidate = form.save()
            return render(request, "core/candidate_created.html", {"candidate": candidate})
    else:
        form = FormClass()

    # Build render-friendly groups (no dynamic indexing in templates)
    render_groups = []
    if show_advanced:
        groups = _groups_definition()
        for section, field_names in groups.items():
            items = []
            for name in field_names:
                if name in form.fields:
                    items.append(
                        {
                            "name": name,
                            "label": form.fields[name].label or name,
                            "field": form[name],  # BoundField (safe to render)
                            "full_width": (name == "terapija_komentar"),
                        }
                    )
            render_groups.append({"section": section, "items": items})

    return render(
        request,
        "core/candidate_create.html",
        {
            "form": form,
            "show_advanced": show_advanced,
            "render_groups": render_groups,
        },
    )


@login_required
def candidate_detail(request: HttpRequest, candidate_id: str) -> HttpResponse:
    candidate = get_object_or_404(Candidate, candidate_id=candidate_id)

    def _groups_definition():
        return {
            "Identity": [
                "candidate_id",
                "first_name",
                "last_name",
                "email",
                "phone",
                "oib",
                "ime_oca",
                "ime_majke",
                "datum_rodjenja",
                "mjesto_i_drzava_rodjenja",
                "drzavljanstvo",
            ],
            "Work": [
                "zanimanje",
                "strucna_sprema",
                "radno_mjesto",
            ],
            "Visa / Residence": [
                "prijava_drb",
                "obrazac_za_vizu_ref_br",
                "status_vize_d",
                "vrsta_i_broj_vize_mjesto_izdavanja",
                "rok_vazenja_vize",
                "datum_i_mjesto_ulaska_u_rh",
                "rok_odobrenja_boravka",
            ],
            "Passport / Documents": [
                "vrsta_i_broj_putovnice",
                "mjesto_izdavanja_putovnice",
                "vrijedi_od_do",
                "avionska_karta",
            ],
            "Housing": [
                "novi_smjestaj_boraviste",
                "prethodni_smjestaj",
                "datum_prijave_16a",
                "datum_odjave_16a",
            ],
            "Finance / HZMO": [
                "iban",
                "prijava_hzmo",
                "odjava_hzmo",
            ],
            "Medical": [
                "termin_lijecnickog_pregleda",
                "ordinacija_opce_medicine",
                "ginekolog",
                "stomatolog",
            ],
            "Notes": [
                "terapija_komentar",
            ],
        }

    if request.method == "POST":
        form = CandidateForm(request.POST, instance=candidate)
        if form.is_valid():
            form.save()
    else:
        form = CandidateForm(instance=candidate)

    # Build render-friendly groups (no dynamic indexing in template)
    render_groups = []
    groups = _groups_definition()
    for section, field_names in groups.items():
        items = []
        for name in field_names:
            if name in form.fields:
                items.append(
                    {
                        "name": name,
                        "label": form.fields[name].label or name,
                        "field": form[name],
                        "full_width": (name == "terapija_komentar"),
                    }
                )
        render_groups.append({"section": section, "items": items})

    return render(
        request,
        "core/candidate_detail.html",
        {
            "candidate": candidate,
            "form": form,
            "render_groups": render_groups,
        },
    )


@login_required
def placement_detail(request: HttpRequest, placement_id: str) -> HttpResponse:
    placement = get_object_or_404(
        Placement.objects.select_related("client", "candidate", "job"),
        placement_id=placement_id,
    )
    history = placement.stage_history.all()
    return render(request, "core/placement_detail.html", {"placement": placement, "history": history})


@login_required
def csv_import(request: HttpRequest) -> HttpResponse:
    summary = {}

    if request.method == "POST":
        form = CSVImportForm(request.POST, request.FILES)
        if form.is_valid():
            if form.cleaned_data.get("clients_csv"):
                summary["clients.csv"] = import_clients(form.cleaned_data["clients_csv"]).as_dict()
            if form.cleaned_data.get("candidates_csv"):
                summary["candidates.csv"] = import_candidates(form.cleaned_data["candidates_csv"]).as_dict()
            if form.cleaned_data.get("jobs_csv"):
                summary["jobs.csv"] = import_jobs(form.cleaned_data["jobs_csv"]).as_dict()
            if form.cleaned_data.get("placements_csv"):
                summary["placements.csv"] = import_placements(form.cleaned_data["placements_csv"]).as_dict()
    else:
        form = CSVImportForm()

    return render(request, "core/csv_import.html", {"form": form, "summary": summary})
