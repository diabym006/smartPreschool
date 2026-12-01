import os
import hmac
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.http import HttpResponse, Http404
from django.conf import settings
from django.contrib import messages
from core.importer import SchoolDataImporter
from core.pdf_utils import (
    SCHOOL_INFO,
    compute_releve_signature,
    format_mois_fr,
    get_mention,
)
from core.models import (
    AnneeScolaire,
    Enseignant,
    Classe,
    Eleve,
    Inscription,
    Matiere,
    Note,
)


def dashboard(request):
    """
    Vue principale : tableau de bord, import Excel et exploration des données.
    """
    import_result = None

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'import':
            excel_file = request.FILES.get('excel_file')
            dry_run = request.POST.get('dry_run') == 'on'

            if not excel_file:
                messages.error(request, "Veuillez sélectionner un fichier Excel (.xlsx).")
            elif not excel_file.name.lower().endswith(('.xlsx', '.xlsm')):
                messages.error(request, "Format non supporté. Veuillez fournir un fichier avec l'extension .xlsx.")
            else:
                try:
                    importer = SchoolDataImporter()
                    import_result = importer.import_file(excel_file, dry_run=dry_run)
                    if import_result['success']:
                        if dry_run:
                            messages.warning(
                                request,
                                f"[SIMULATION] Analyse réussie du fichier '{excel_file.name}'. Aucune modification n'a été enregistrée en base."
                            )
                        else:
                            messages.success(
                                request,
                                f"[SUCCÈS] Importation du fichier '{excel_file.name}' terminée sans erreur."
                            )
                    else:
                        messages.warning(
                            request,
                            f"Importation terminée avec {import_result['total_errors']} avertissement(s)/erreur(s)."
                        )
                except Exception as e:
                    messages.error(request, f"Erreur critique lors de la lecture du fichier : {e}")

        elif action == 'reset':
            # Réinitialisation des données pour les tests
            Note.objects.all().delete()
            Inscription.objects.all().delete()
            Eleve.objects.all().delete()
            Classe.objects.all().delete()
            Enseignant.objects.all().delete()
            Matiere.objects.all().delete()
            AnneeScolaire.objects.all().delete()
            messages.info(request, "La base de données a été réinitialisée. Vous pouvez tester un import à blanc.")
            return redirect('dashboard')

    # Données statistiques et aperçus pour les onglets
    context = {
        'import_result': import_result,
        'counts': {
            'eleves': Eleve.objects.count(),
            'classes': Classe.objects.count(),
            'enseignants': Enseignant.objects.count(),
            'inscriptions': Inscription.objects.count(),
            'notes': Note.objects.count(),
            'matieres': Matiere.objects.count(),
            'annees': AnneeScolaire.objects.count(),
        },
        'eleves': Eleve.objects.all().order_by('nom', 'prenom')[:50],
        'classes': Classe.objects.select_related('annee_scolaire', 'enseignant').all(),
        'enseignants': Enseignant.objects.all(),
        'inscriptions': Inscription.objects.select_related('eleve', 'classe').all()[:50],
        'notes': Note.objects.select_related('inscription__eleve', 'matiere').all()[:50],
        'matieres': Matiere.objects.all(),
        'annees': AnneeScolaire.objects.all(),
    }
    return render(request, 'core/dashboard.html', context)


def download_sample(request, filename):
    """
    Permet de télécharger les fichiers d'exemple directement depuis l'interface web.
    """
    allowed_files = {
        'donnees_ecole.xlsx': 'donnees_ecole.xlsx',
        'donnees_ecole_multi.xlsx': 'donnees_ecole_multi.xlsx',
    }

    if filename not in allowed_files:
        raise Http404("Fichier d'exemple introuvable.")

    file_path = os.path.join(settings.BASE_DIR, allowed_files[filename])
    if not os.path.exists(file_path):
        raise Http404("Fichier non disponible sur le serveur.")

    with open(file_path, 'rb') as f:
        response = HttpResponse(
            f.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


def verifier_releve(request, inscription_id, mois):
    """
    [SECTION C - QR Code] : Page publique de vérification d'authenticité d'un relevé de notes.
    Le QR code imprimé sur chaque relevé PDF pointe vers cette URL signée par HMAC.
    """
    sig = request.GET.get('sig', '').strip()
    expected_sig = compute_releve_signature(inscription_id, mois)
    is_valid = bool(sig) and hmac.compare_digest(sig, expected_sig)

    inscription = None
    notes = []
    moyenne = None
    mention = "Non évalué"
    mois_label = mois

    try:
        year_str, month_str = mois.split('-')
        year, month = int(year_str), int(month_str)
        mois_label = format_mois_fr(year, month)
    except ValueError:
        is_valid = False
        year, month = None, None

    if is_valid and year and month:
        inscription = get_object_or_404(
            Inscription.objects.select_related('eleve', 'classe', 'classe__annee_scolaire'),
            pk=inscription_id,
        )
        notes = list(
            Note.objects.filter(
                inscription=inscription,
                date_evaluation__year=year,
                date_evaluation__month=month,
            )
            .select_related('matiere')
            .order_by('matiere__code', 'date_evaluation')
        )
        if notes:
            total = sum((n.valeur for n in notes), Decimal("0"))
            moyenne = (total / Decimal(len(notes))).quantize(Decimal("0.01"))
            mention = get_mention(moyenne)

    return render(request, 'core/verifier_releve.html', {
        'school_info': SCHOOL_INFO,
        'is_valid': is_valid,
        'inscription': inscription,
        'notes': notes,
        'moyenne': moyenne,
        'mention': mention,
        'mois_label': mois_label,
    })
