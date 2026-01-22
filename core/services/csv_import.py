from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Iterable, Optional

from django.db import transaction
from django.utils.dateparse import parse_date

from core.models import Client, Candidate, Job, Placement, PlacementStage
from core.services.stage_tracking import save_placement_with_stage_history

@dataclass
class ImportCounters:
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "created": self.created,
            "updated": self.updated,
            "skipped": self.skipped,
            "errors": self.errors,
        }


def _read_csv(uploaded_file) -> list[dict]:
    """
    Reads an uploaded CSV file and returns a list of dict rows.
    Uses utf-8-sig to handle Excel BOM safely.
    """
    raw = uploaded_file.read()
    text = raw.decode("utf-8-sig")
    f = io.StringIO(text)
    reader = csv.DictReader(f)
    return list(reader)

def _normalize_phone(val: str | None) -> str | None:
    """
    Convert common human formats to +CCC-AREA-NUMBER.
    Example: '+385 91 123 4567' -> '+385-91-1234567'
    """
    if not val:
        return None
    v = val.strip()
    if not v:
        return None
    # Replace spaces with dashes, collapse multiple dashes
    v = v.replace(" ", "-")
    while "--" in v:
        v = v.replace("--", "-")
    return v

def _validate_headers(actual: set[str], required: set[str]) -> Optional[str]:
    missing = required - actual
    extra = actual - required
    if missing:
        return f"Missing headers: {', '.join(sorted(missing))}"
    if extra:
        # strict header validation (per your spec)
        return f"Unexpected headers: {', '.join(sorted(extra))}"
    return None


def _parse_decimal(val: str) -> Optional[Decimal]:
    v = (val or "").strip()
    if not v:
        return None
    try:
        return Decimal(v)
    except InvalidOperation:
        return None


@transaction.atomic
def import_clients(uploaded_file) -> ImportCounters:
    required = {"client_id", "name", "contact_email"}
    counters = ImportCounters()

    rows = _read_csv(uploaded_file)
    if not rows:
        counters.skipped += 1
        return counters

    header_err = _validate_headers(set(rows[0].keys()), required)
    if header_err:
        counters.errors.append(f"clients.csv: {header_err}")
        return counters

    for line_no, row in enumerate(rows, start=2):
        client_id = (row.get("client_id") or "").strip()
        name = (row.get("name") or "").strip()
        contact_email = (row.get("contact_email") or "").strip() or None

        if not client_id or not name:
            counters.errors.append(f"clients.csv line {line_no}: client_id and name are required")
            continue

        obj, created = Client.objects.get_or_create(
            client_id=client_id,
            defaults={"name": name, "contact_email": contact_email},
        )
        if created:
            counters.created += 1
            continue

        changed = False
        if obj.name != name:
            obj.name = name
            changed = True
        if obj.contact_email != contact_email:
            obj.contact_email = contact_email
            changed = True

        if changed:
            obj.save()
            counters.updated += 1
        else:
            counters.skipped += 1

    return counters

@transaction.atomic
def import_candidates(uploaded_file) -> ImportCounters:
    required = {
        "PREZIME",
        "IME",
        "PRIJAVA DRB",
        "OBRAZAC ZA VIZU (D) / REF. BR.",
        "STATUS VIZE (D)",
        "AVIONSKA KARTA",
        "INTERNA ŠIFRA / POVEZNICA PROFILA",
        "MJESTO I DRŽAVA ROĐENJA",
        "DATUM ROĐENJA",
        "DRŽAVLJANSTVO",
        "VRSTA I BROJ PUTOVNICE",
        "MJESTO IZDAVANJA PUTOVNICE",
        "VRIJEDI OD – DO",
        "VRSTA I BROJ VIZE, MJESTO IZDAVANJA",
        "ROK VAŽENJA VIZE",
        "DATUM I MJESTO ULASKA U RH",
        "ROK ODOBRENJA BORAVKA",
        "NOVI SMJEŠTAJ (BORAVIŠTE)",
        "PRETHODNI SMJEŠTAJ",
        "DATUM PRIJAVE (16A)",
        "DATUM ODJAVE (16A)",
        "OIB",
        "IME OCA",
        "IME MAJKE",
        "ZANIMANJE",
        "STRUČNA SPREMA",
        "RADNO MJESTO",
        "TERMIN LIJEČNIČKOG PREGLEDA",
        "E-MAIL",
        "MOBITEL",
        "IBAN",
        "PRIJAVA HZMO",
        "ODJAVA HZMO",
        "ORDINACIJA OPĆE MEDICINE",
        "GINEKOLOG",
        "STOMATOLOG",
        "TERAPIJA / KOMENTAR",
    }
    counters = ImportCounters()

    rows = _read_csv(uploaded_file)
    if not rows:
        counters.skipped += 1
        return counters

    header_err = _validate_headers(set(rows[0].keys()), required)
    if header_err:
        counters.errors.append(f"candidates.csv: {header_err}")
        return counters

    for line_no, row in enumerate(rows, start=2):
        candidate_id = (row.get("INTERNA ŠIFRA / POVEZNICA PROFILA") or "").strip()
        first_name = (row.get("IME") or "").strip()
        last_name = (row.get("PREZIME") or "").strip()

        if not candidate_id or not first_name or not last_name:
            counters.errors.append(
                f"candidates.csv line {line_no}: INTERNA ŠIFRA / POVEZNICA PROFILA, IME, PREZIME are required"
            )
            continue

        def s(key):
            v = (row.get(key) or "").strip()
            return v or None

        def d(key):
            v = (row.get(key) or "").strip()
            return parse_date(v) if v else None

        defaults = {
            "first_name": first_name,
            "last_name": last_name,
            "phone": _normalize_phone(s("MOBITEL")),
            "email": s("E-MAIL"),

            "prijava_drb": s("PRIJAVA DRB"),
            "obrazac_za_vizu_ref_br": s("OBRAZAC ZA VIZU (D) / REF. BR."),
            "status_vize_d": s("STATUS VIZE (D)"),
            "avionska_karta": s("AVIONSKA KARTA"),

            "mjesto_i_drzava_rodjenja": s("MJESTO I DRŽAVA ROĐENJA"),
            "datum_rodjenja": d("DATUM ROĐENJA"),
            "drzavljanstvo": s("DRŽAVLJANSTVO"),

            "vrsta_i_broj_putovnice": s("VRSTA I BROJ PUTOVNICE"),
            "mjesto_izdavanja_putovnice": s("MJESTO IZDAVANJA PUTOVNICE"),
            "vrijedi_od_do": s("VRIJEDI OD – DO"),

            "vrsta_i_broj_vize_mjesto_izdavanja": s("VRSTA I BROJ VIZE, MJESTO IZDAVANJA"),
            "rok_vazenja_vize": d("ROK VAŽENJA VIZE"),
            "datum_i_mjesto_ulaska_u_rh": s("DATUM I MJESTO ULASKA U RH"),
            "rok_odobrenja_boravka": d("ROK ODOBRENJA BORAVKA"),

            "novi_smjestaj_boraviste": s("NOVI SMJEŠTAJ (BORAVIŠTE)"),
            "prethodni_smjestaj": s("PRETHODNI SMJEŠTAJ"),

            "datum_prijave_16a": d("DATUM PRIJAVE (16A)"),
            "datum_odjave_16a": d("DATUM ODJAVE (16A)"),

            "oib": s("OIB"),
            "ime_oca": s("IME OCA"),
            "ime_majke": s("IME MAJKE"),

            "zanimanje": s("ZANIMANJE"),
            "strucna_sprema": s("STRUČNA SPREMA"),
            "radno_mjesto": s("RADNO MJESTO"),

            "termin_lijecnickog_pregleda": d("TERMIN LIJEČNIČKOG PREGLEDA"),

            "iban": s("IBAN"),
            "prijava_hzmo": d("PRIJAVA HZMO"),
            "odjava_hzmo": d("ODJAVA HZMO"),

            "ordinacija_opce_medicine": s("ORDINACIJA OPĆE MEDICINE"),
            "ginekolog": s("GINEKOLOG"),
            "stomatolog": s("STOMATOLOG"),

            "terapija_komentar": s("TERAPIJA / KOMENTAR"),
        }

        obj = Candidate.objects.filter(candidate_id=candidate_id).first()
        if not obj:
            Candidate.objects.create(candidate_id=candidate_id, **defaults)
            counters.created += 1
            continue

        changed = False
        for field, val in defaults.items():
            if getattr(obj, field) != val:
                setattr(obj, field, val)
                changed = True

        if changed:
            obj.save()
            counters.updated += 1
        else:
            counters.skipped += 1

    return counters



@transaction.atomic
def import_jobs(uploaded_file) -> ImportCounters:
    required = {"job_id", "client_id", "title", "location"}
    counters = ImportCounters()

    rows = _read_csv(uploaded_file)
    if not rows:
        counters.skipped += 1
        return counters

    header_err = _validate_headers(set(rows[0].keys()), required)
    if header_err:
        counters.errors.append(f"jobs.csv: {header_err}")
        return counters

    for line_no, row in enumerate(rows, start=2):
        job_id = (row.get("job_id") or "").strip()
        client_id = (row.get("client_id") or "").strip()
        title = (row.get("title") or "").strip()
        location = (row.get("location") or "").strip() or None

        if not job_id or not client_id or not title:
            counters.errors.append(f"jobs.csv line {line_no}: job_id, client_id, title are required")
            continue

        client = Client.objects.filter(client_id=client_id).first()
        if not client:
            counters.errors.append(f"jobs.csv line {line_no}: client_id '{client_id}' not found (import clients first)")
            continue

        obj, created = Job.objects.get_or_create(
            job_id=job_id,
            defaults={"client": client, "title": title, "location": location},
        )
        if created:
            counters.created += 1
            continue

        changed = False
        if obj.client_id != client.id:
            obj.client = client
            changed = True
        if obj.title != title:
            obj.title = title
            changed = True
        if obj.location != location:
            obj.location = location
            changed = True

        if changed:
            obj.save()
            counters.updated += 1
        else:
            counters.skipped += 1

    return counters


@transaction.atomic
def import_placements(uploaded_file) -> ImportCounters:
    required = {
        "placement_id",
        "client_id",
        "candidate_id",
        "job_id",
        "current_stage",
        "start_date",
        "end_date",
        "hourly_rate",
    }
    counters = ImportCounters()

    rows = _read_csv(uploaded_file)
    if not rows:
        counters.skipped += 1
        return counters

    header_err = _validate_headers(set(rows[0].keys()), required)
    if header_err:
        counters.errors.append(f"placements.csv: {header_err}")
        return counters

    valid_stages = {s for s, _ in PlacementStage.choices}

    for line_no, row in enumerate(rows, start=2):
        placement_id = (row.get("placement_id") or "").strip()
        client_id = (row.get("client_id") or "").strip()
        candidate_id = (row.get("candidate_id") or "").strip()
        job_id = (row.get("job_id") or "").strip() or None
        current_stage = (row.get("current_stage") or "").strip()

        start_date_raw = (row.get("start_date") or "").strip()
        end_date_raw = (row.get("end_date") or "").strip()

        start_date = parse_date(start_date_raw) if start_date_raw else None
        end_date = parse_date(end_date_raw) if end_date_raw else None

        hourly_rate_raw = (row.get("hourly_rate") or "").strip()
        hourly_rate = _parse_decimal(hourly_rate_raw)

        if not placement_id or not client_id or not candidate_id or not current_stage:
            counters.errors.append(
                f"placements.csv line {line_no}: placement_id, client_id, candidate_id, current_stage are required"
            )
            continue

        if current_stage not in valid_stages:
            counters.errors.append(f"placements.csv line {line_no}: invalid current_stage '{current_stage}'")
            continue

        if (hourly_rate_raw and hourly_rate is None):
            counters.errors.append(f"placements.csv line {line_no}: invalid hourly_rate '{hourly_rate_raw}'")
            continue

        client = Client.objects.filter(client_id=client_id).first()
        if not client:
            counters.errors.append(f"placements.csv line {line_no}: client_id '{client_id}' not found (import clients first)")
            continue

        candidate = Candidate.objects.filter(candidate_id=candidate_id).first()
        if not candidate:
            counters.errors.append(
                f"placements.csv line {line_no}: candidate_id '{candidate_id}' not found (import candidates first)"
            )
            continue

        job = None
        if job_id:
            job = Job.objects.filter(job_id=job_id).first()
            if not job:
                counters.errors.append(
                    f"placements.csv line {line_no}: job_id '{job_id}' not found (import jobs first or leave blank)"
                )
                continue

        obj = Placement.objects.filter(placement_id=placement_id).first()

        if not obj:
            obj = Placement(
                placement_id=placement_id,
                client=client,
                candidate=candidate,
                job=job,
                current_stage=current_stage,
                start_date=start_date,
                end_date=end_date,
                hourly_rate=hourly_rate,
            )
            save_placement_with_stage_history(obj, note="Imported (new)")
            counters.created += 1
            continue

        changed = False
        if obj.client_id != client.id:
            obj.client = client
            changed = True
        if obj.candidate_id != candidate.id:
            obj.candidate = candidate
            changed = True
        if (obj.job_id or None) != (job.id if job else None):
            obj.job = job
            changed = True
        if obj.current_stage != current_stage:
            obj.current_stage = current_stage
            changed = True
        if obj.start_date != start_date:
            obj.start_date = start_date
            changed = True
        if obj.end_date != end_date:
            obj.end_date = end_date
            changed = True
        if obj.hourly_rate != hourly_rate:
            obj.hourly_rate = hourly_rate
            changed = True

        if changed:
            save_placement_with_stage_history(obj, note="Imported (update)")
            counters.updated += 1
        else:
            counters.skipped += 1

    return counters
