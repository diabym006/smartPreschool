from datetime import date
from urllib.parse import urlencode
from django.contrib import admin, messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import path, reverse
from django.utils.html import format_html

from .models import AnneeScolaire, Enseignant, Classe, Eleve, Inscription, Matiere, Note
from .pdf_utils import (
    format_mois_fr,
    generate_attestation_pdf,
    generate_cartes_scolaires_pdf,
    generate_releves_notes_pdf,
)


def _parse_mois_param(mois_str):
    """Analyse une chaîne 'AAAA-MM' et retourne (year, month) ou None si invalide."""
    if not mois_str:
        return None
    try:
        parts = mois_str.strip().split('-')
        if len(parts) != 2:
            return None
        year, month = int(parts[0]), int(parts[1])
        if not (1 <= month <= 12):
            return None
        return year, month
    except (ValueError, TypeError):
        return None


def _get_available_months(inscriptions):
    """Retourne les mois ayant au moins une note pour les inscriptions données."""
    month_dates = (
        Note.objects
        .filter(inscription__in=inscriptions)
        .dates('date_evaluation', 'month', order='DESC')
    )
    return [(f"{d.year:04d}-{d.month:02d}", format_mois_fr(d.year, d.month)) for d in month_dates]


def _make_verify_url_builder(request):
    """Construit l'URL absolue de vérification publique intégrée dans le QR code du relevé."""
    def builder(inscription_id, mois_str, sig_token):
        rel_url = reverse('verifier_releve', kwargs={
            'inscription_id': inscription_id,
            'mois': mois_str,
        })
        return request.build_absolute_uri(f"{rel_url}?{urlencode({'sig': sig_token})}")
    return builder


@admin.register(AnneeScolaire)
class AnneeScolaireAdmin(admin.ModelAdmin):
    list_display = ('id', 'libelle', 'date_debut', 'date_fin')
    search_fields = ('libelle',)
    ordering = ('-date_debut',)


@admin.register(Enseignant)
class EnseignantAdmin(admin.ModelAdmin):
    list_display = ('id', 'matricule', 'nom', 'prenom', 'telephone')
    search_fields = ('matricule', 'nom', 'prenom')
    list_filter = ('nom',)


@admin.register(Classe)
class ClasseAdmin(admin.ModelAdmin):
    list_display = ('id', 'nom', 'niveau', 'annee_scolaire', 'enseignant', 'bouton_cartes', 'bouton_releves')
    search_fields = ('nom',)
    list_filter = ('niveau', 'annee_scolaire')
    actions = ['generer_cartes_scolaires_pdf', 'generer_releves_notes_pdf']

    def get_urls(self):
        """
        Déclare les URLs admin personnalisées pour la classe :
        - Cartes scolaires (8 par feuille) [Section B.1 & B.2]
        - Relevés de notes mensuels [Section C.1 & C.2]
        """
        urls = super().get_urls()
        custom_urls = [
            path(
                '<int:classe_id>/cartes-scolaires-pdf/',
                self.admin_site.admin_view(self.cartes_scolaires_pdf_view),
                name='core_classe_cartes_pdf',
            ),
            path(
                '<int:classe_id>/releves-notes-pdf/',
                self.admin_site.admin_view(self.releves_notes_pdf_view),
                name='core_classe_releves_pdf',
            ),
            path(
                'releves-notes-selection/',
                self.admin_site.admin_view(self.releves_notes_selection_view),
                name='core_classe_releves_selection_pdf',
            ),
        ]
        return custom_urls + urls

    @admin.display(description="Cartes scolaires")
    def bouton_cartes(self, obj):
        """Bouton direct sur chaque ligne de la liste des classes (B.1)."""
        url = reverse('admin:core_classe_cartes_pdf', args=[obj.pk])
        return format_html(
            '<a class="btn btn-sm btn-outline-info" href="{}" target="_blank">'
            '<i class="fas fa-id-card"></i> Cartes (8/p)</a>',
            url,
        )

    @admin.display(description="Relevés de notes")
    def bouton_releves(self, obj):
        """Bouton direct sur chaque ligne de la liste des classes pour les relevés mensuels (C.1)."""
        url = reverse('admin:core_classe_releves_pdf', args=[obj.pk])
        return format_html(
            '<a class="btn btn-sm btn-outline-success" href="{}">'
            '<i class="fas fa-chart-bar"></i> Relevés PDF</a>',
            url,
        )

    def cartes_scolaires_pdf_view(self, request, classe_id):
        """
        [SECTION B.1 & B.2] : Génère le PDF des cartes scolaires (8 par feuille)
        pour tous les élèves inscrits dans la classe sélectionnée.
        """
        classe = get_object_or_404(Classe.objects.select_related('annee_scolaire'), pk=classe_id)
        inscriptions = (
            classe.inscriptions
            .select_related('eleve', 'classe', 'classe__annee_scolaire')
            .order_by('eleve__nom', 'eleve__prenom')
        )
        if not inscriptions.exists():
            messages.warning(request, f"Aucun élève inscrit dans la classe '{classe}'.")
            return redirect('admin:core_classe_change', classe.pk)

        pdf_buffer = generate_cartes_scolaires_pdf(inscriptions)
        filename = f"cartes_scolaires_{classe.nom}_{classe.annee_scolaire.libelle}.pdf".replace(" ", "_")
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

    def releves_notes_pdf_view(self, request, classe_id):
        """
        [SECTION C.1 & C.2] : Génère le PDF des relevés de notes de tous les élèves
        d'une classe pour un mois donné. Si '?mois=AAAA-MM' n'est pas fourni, affiche
        une page de sélection des mois disponibles.
        """
        classe = get_object_or_404(Classe.objects.select_related('annee_scolaire', 'enseignant'), pk=classe_id)
        inscriptions = (
            classe.inscriptions
            .select_related('eleve', 'classe', 'classe__annee_scolaire', 'classe__enseignant')
            .order_by('eleve__nom', 'eleve__prenom')
        )
        if not inscriptions.exists():
            messages.warning(request, f"Aucun élève inscrit dans la classe '{classe}'.")
            return redirect('admin:core_classe_change', classe.pk)

        parsed = _parse_mois_param(request.GET.get('mois'))
        if not parsed:
            available = _get_available_months(inscriptions)
            default_month = available[0][0] if available else date.today().strftime("%Y-%m")
            context = {
                **self.admin_site.each_context(request),
                'title': f"Relevés de notes — {classe}",
                'target_label': f"Classe : {classe} ({inscriptions.count()} élève(s) inscrit(s))",
                'available_months': available,
                'default_month': default_month,
                'form_action': reverse('admin:core_classe_releves_pdf', args=[classe.pk]),
                'back_url': reverse('admin:core_classe_changelist'),
            }
            return render(request, 'admin/core/select_month_releve.html', context)

        year, month = parsed
        pdf_buffer = generate_releves_notes_pdf(
            inscriptions,
            year=year,
            month=month,
            build_verify_url=_make_verify_url_builder(request),
        )
        filename = f"releves_notes_{classe.nom}_{year:04d}-{month:02d}.pdf".replace(" ", "_")
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

    def releves_notes_selection_view(self, request):
        """
        [SECTION C.1] : Gère la génération de relevés pour une ou plusieurs classes
        sélectionnées via l'action groupée dans la liste des classes.
        """
        class_ids = request.GET.getlist('ids')
        classes_qs = Classe.objects.filter(pk__in=class_ids)
        inscriptions = (
            Inscription.objects
            .filter(classe__in=classes_qs)
            .select_related('eleve', 'classe', 'classe__annee_scolaire', 'classe__enseignant')
            .order_by('classe__nom', 'eleve__nom', 'eleve__prenom')
        )
        if not inscriptions.exists():
            messages.warning(request, "Aucun élève inscrit dans la ou les classes sélectionnées.")
            return redirect('admin:core_classe_changelist')

        parsed = _parse_mois_param(request.GET.get('mois'))
        if not parsed:
            available = _get_available_months(inscriptions)
            default_month = available[0][0] if available else date.today().strftime("%Y-%m")
            context = {
                **self.admin_site.each_context(request),
                'title': "Relevés de notes — Sélection de classe(s)",
                'target_label': f"{classes_qs.count()} classe(s) sélectionnée(s) ({inscriptions.count()} élève(s))",
                'available_months': available,
                'default_month': default_month,
                'selected_class_ids': class_ids,
                'form_action': reverse('admin:core_classe_releves_selection_pdf'),
                'back_url': reverse('admin:core_classe_changelist'),
            }
            return render(request, 'admin/core/select_month_releve.html', context)

        year, month = parsed
        pdf_buffer = generate_releves_notes_pdf(
            inscriptions,
            year=year,
            month=month,
            build_verify_url=_make_verify_url_builder(request),
        )
        filename = f"releves_notes_classes_{year:04d}-{month:02d}.pdf"
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

    @admin.action(description="🪪 Générer les cartes scolaires (8/page PDF)")
    def generer_cartes_scolaires_pdf(self, request, queryset):
        """
        [SECTION B.1] : Action groupée depuis la liste des classes pour générer
        les cartes scolaires de tous les élèves des classes sélectionnées.
        """
        inscriptions = (
            Inscription.objects
            .filter(classe__in=queryset)
            .select_related('eleve', 'classe', 'classe__annee_scolaire')
            .order_by('classe__nom', 'eleve__nom', 'eleve__prenom')
        )
        if not inscriptions.exists():
            messages.warning(request, "Aucun élève inscrit dans la ou les classes sélectionnées.")
            return None

        pdf_buffer = generate_cartes_scolaires_pdf(inscriptions)
        filename = "cartes_scolaires_selection.pdf"
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

    @admin.action(description="📊 Générer les relevés de notes mensuels (PDF)")
    def generer_releves_notes_pdf(self, request, queryset):
        """
        [SECTION C.1] : Action groupée depuis la liste des classes pour générer
        les relevés de notes de la ou des classes sélectionnées.
        """
        ids = list(queryset.values_list('pk', flat=True))
        query_str = urlencode([('ids', cid) for cid in ids])
        url = reverse('admin:core_classe_releves_selection_pdf')
        return redirect(f"{url}?{query_str}")


@admin.register(Eleve)
class EleveAdmin(admin.ModelAdmin):
    list_display = ('id', 'matricule', 'nom', 'prenom', 'date_naissance', 'sexe')
    search_fields = ('matricule', 'nom', 'prenom')
    list_filter = ('sexe',)

    def get_urls(self):
        """
        Déclare les URLs admin pour générer :
        - La carte scolaire d'un élève à partir de sa dernière inscription [Section B.3]
        - Le relevé de notes mensuel à partir de sa dernière inscription [Section C.3]
        """
        urls = super().get_urls()
        custom_urls = [
            path(
                '<int:eleve_id>/carte-scolaire-pdf/',
                self.admin_site.admin_view(self.carte_scolaire_pdf_view),
                name='core_eleve_carte_pdf',
            ),
            path(
                '<int:eleve_id>/releve-notes-pdf/',
                self.admin_site.admin_view(self.releve_notes_pdf_view),
                name='core_eleve_releve_pdf',
            ),
        ]
        return custom_urls + urls

    def _get_last_inscription(self, eleve):
        return (
            eleve.inscriptions
            .select_related('eleve', 'classe', 'classe__annee_scolaire', 'classe__enseignant')
            .order_by('-classe__annee_scolaire__date_debut', '-date_inscription', '-id')
            .first()
        )

    def carte_scolaire_pdf_view(self, request, eleve_id):
        """
        [SECTION B.3] : Retourne la carte scolaire PDF d'un élève en édition,
        en utilisant automatiquement sa dernière inscription connue.
        """
        eleve = get_object_or_404(Eleve, pk=eleve_id)
        derniere_inscription = self._get_last_inscription(eleve)
        if not derniere_inscription:
            messages.warning(
                request,
                f"Impossible de générer la carte : l'élève '{eleve}' n'a aucune inscription enregistrée."
            )
            return redirect('admin:core_eleve_change', eleve.pk)

        pdf_buffer = generate_cartes_scolaires_pdf([derniere_inscription])
        filename = f"carte_scolaire_{eleve.matricule}.pdf"
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

    def releve_notes_pdf_view(self, request, eleve_id):
        """
        [SECTION C.3] : Génère le relevé de notes mensuel d'un élève en édition,
        en considérant sa dernière inscription.
        """
        eleve = get_object_or_404(Eleve, pk=eleve_id)
        derniere_inscription = self._get_last_inscription(eleve)
        if not derniere_inscription:
            messages.warning(
                request,
                f"Impossible de générer le relevé : l'élève '{eleve}' n'a aucune inscription enregistrée."
            )
            return redirect('admin:core_eleve_change', eleve.pk)

        parsed = _parse_mois_param(request.GET.get('mois'))
        if not parsed:
            available = _get_available_months([derniere_inscription])
            default_month = available[0][0] if available else date.today().strftime("%Y-%m")
            context = {
                **self.admin_site.each_context(request),
                'title': f"Relevé de notes — {eleve}",
                'target_label': f"Élève : {eleve} | Dernière classe : {derniere_inscription.classe}",
                'available_months': available,
                'default_month': default_month,
                'form_action': reverse('admin:core_eleve_releve_pdf', args=[eleve.pk]),
                'back_url': reverse('admin:core_eleve_change', args=[eleve.pk]),
            }
            return render(request, 'admin/core/select_month_releve.html', context)

        year, month = parsed
        pdf_buffer = generate_releves_notes_pdf(
            [derniere_inscription],
            year=year,
            month=month,
            build_verify_url=_make_verify_url_builder(request),
        )
        filename = f"releve_notes_{eleve.matricule}_{year:04d}-{month:02d}.pdf"
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response


@admin.register(Inscription)
class InscriptionAdmin(admin.ModelAdmin):
    # On ajoute 'bouton_attestation' dans list_display pour générer un PDF directement depuis chaque ligne (A.1)
    list_display = ('id', 'eleve', 'classe', 'date_inscription', 'statut', 'bouton_attestation')
    search_fields = ('eleve__nom', 'eleve__prenom', 'eleve__matricule', 'classe__nom')
    list_filter = ('statut', 'classe__annee_scolaire', 'classe')
    # Action groupée pour générer 1 seul PDF contenant 1 ou plusieurs attestations (A.1 & A.3)
    actions = ['generer_attestations_pdf']

    def get_urls(self):
        """
        Déclare une URL personnalisée dans l'admin pour générer l'attestation PDF
        d'une inscription précise (utilisée par la liste et la page d'édition).
        """
        urls = super().get_urls()
        custom_urls = [
            path(
                '<int:inscription_id>/attestation-pdf/',
                self.admin_site.admin_view(self.attestation_pdf_view),
                name='core_inscription_attestation_pdf',
            ),
        ]
        return custom_urls + urls

    @admin.display(description="Attestation")
    def bouton_attestation(self, obj):
        """Affiche un bouton 'Attestation PDF' sur chaque ligne de la liste des inscriptions."""
        url = reverse('admin:core_inscription_attestation_pdf', args=[obj.pk])
        return format_html(
            '<a class="btn btn-sm btn-outline-primary" href="{}" target="_blank">'
            '<i class="fas fa-file-pdf"></i> PDF</a>',
            url,
        )

    def attestation_pdf_view(self, request, inscription_id):
        """
        [SECTION A.1 & A.2] : Retourne le fichier PDF de l'attestation pour une inscription donnée.
        """
        inscription = get_object_or_404(
            Inscription.objects.select_related('eleve', 'classe', 'classe__annee_scolaire', 'classe__enseignant'),
            pk=inscription_id,
        )
        pdf_buffer = generate_attestation_pdf([inscription])
        filename = f"attestation_{inscription.eleve.matricule}_{inscription.classe.nom}.pdf".replace(" ", "_")
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response

    @admin.action(description="📄 Générer l'attestation d'inscription (PDF)")
    def generer_attestations_pdf(self, request, queryset):
        """
        [SECTION A.1 & A.3] : Génère un seul fichier PDF contenant page par page
        les attestations de toutes les inscriptions sélectionnées dans la liste.
        """
        inscriptions = queryset.select_related(
            'eleve', 'classe', 'classe__annee_scolaire', 'classe__enseignant'
        ).order_by('classe__nom', 'eleve__nom', 'eleve__prenom')

        pdf_buffer = generate_attestation_pdf(inscriptions)
        count = inscriptions.count()
        filename = (
            f"attestation_{inscriptions[0].eleve.matricule}.pdf"
            if count == 1
            else f"attestations_inscriptions_{count}.pdf"
        )
        response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        return response


@admin.register(Matiere)
class MatiereAdmin(admin.ModelAdmin):
    list_display = ('id', 'code', 'libelle')
    search_fields = ('code', 'libelle')


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ('id', 'inscription', 'matiere', 'valeur', 'evaluation', 'date_evaluation')
    search_fields = ('inscription__eleve__nom', 'inscription__eleve__matricule', 'matiere__libelle')
    list_filter = ('matiere', 'evaluation', 'date_evaluation')
