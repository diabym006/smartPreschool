from datetime import date
from decimal import Decimal
import io
import os
import openpyxl
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.utils import IntegrityError
from django.core.files.uploadedfile import SimpleUploadedFile
from core.models import (
    AnneeScolaire,
    Enseignant,
    Classe,
    Eleve,
    Inscription,
    Matiere,
    Note
)


class SchoolModelsTestCase(TestCase):
    def setUp(self):
        self.annee = AnneeScolaire.objects.create(
            libelle="2023-2024",
            date_debut=date(2023, 9, 1),
            date_fin=date(2024, 6, 30)
        )
        self.enseignant = Enseignant.objects.create(
            matricule="ENS100",
            nom="TRAORE",
            prenom="Fatoumata",
            telephone="+223 70 00 00 00"
        )
        self.classe = Classe.objects.create(
            nom="CP1 A",
            niveau=1,
            annee_scolaire=self.annee,
            enseignant=self.enseignant
        )
        self.eleve = Eleve.objects.create(
            matricule="ELV100",
            nom="DIARRA",
            prenom="Moussa",
            date_naissance=date(2017, 5, 12),
            sexe="M"
        )
        self.inscription = Inscription.objects.create(
            eleve=self.eleve,
            classe=self.classe,
            date_inscription=date(2023, 9, 15),
            statut="Inscrit"
        )
        self.matiere = Matiere.objects.create(
            code="FRAN",
            libelle="Français"
        )
        self.note = Note.objects.create(
            inscription=self.inscription,
            matiere=self.matiere,
            valeur=Decimal("17.50"),
            evaluation="Devoir 1",
            date_evaluation=date(2023, 10, 20)
        )

    def test_model_relationships(self):
        """Vérifie que les relations entre les modèles fonctionnent correctement."""
        self.assertEqual(self.classe.annee_scolaire, self.annee)
        self.assertEqual(self.classe.enseignant, self.enseignant)
        self.assertEqual(self.inscription.eleve, self.eleve)
        self.assertEqual(self.inscription.classe, self.classe)
        self.assertEqual(self.note.inscription, self.inscription)
        self.assertEqual(self.note.matiere, self.matiere)

    def test_duplicate_inscription_constraint(self):
        """Vérifie qu'un élève ne peut pas s'inscrire deux fois dans la même classe."""
        with self.assertRaises(IntegrityError):
            Inscription.objects.create(
                eleve=self.eleve,
                classe=self.classe,
                date_inscription=date(2023, 9, 20),
                statut="En double"
            )

    def test_duplicate_matricule_eleve(self):
        """Vérifie que le matricule élève est unique."""
        with self.assertRaises(IntegrityError):
            Eleve.objects.create(
                matricule="ELV100",
                nom="AUTRE",
                prenom="Jean",
                date_naissance=date(2017, 1, 1),
                sexe="M"
            )


class ImportSchoolDataCommandTestCase(TestCase):
    def test_import_school_data_command(self):
        """Vérifie l'exécution de la commande d'importation et l'absence de doublons."""
        call_command('import_school_data', 'donnees_ecole.xlsx')
        nb_eleves_1 = Eleve.objects.count()
        nb_classes_1 = Classe.objects.count()
        nb_inscr_1 = Inscription.objects.count()
        self.assertGreater(nb_eleves_1, 0)
        self.assertGreater(nb_classes_1, 0)
        self.assertGreater(nb_inscr_1, 0)

        # Deuxième import : vérification de l'idempotence (aucun doublon créé)
        call_command('import_school_data', 'donnees_ecole.xlsx')
        self.assertEqual(Eleve.objects.count(), nb_eleves_1)
        self.assertEqual(Classe.objects.count(), nb_classes_1)
        self.assertEqual(Inscription.objects.count(), nb_inscr_1)

    def test_init_demo_requires_admin_password(self):
        with patch.dict(
            os.environ,
            {
                'DJANGO_SUPERUSER_USERNAME': 'admin',
                'DJANGO_SUPERUSER_PASSWORD': '',
            },
        ):
            with self.assertRaises(CommandError):
                call_command('init_demo')

        self.assertFalse(get_user_model().objects.filter(username='admin').exists())

    def test_init_demo_creates_idempotent_demo_data_without_workbook(self):
        with (
            patch.dict(
                os.environ,
                {
                    'DJANGO_SUPERUSER_USERNAME': 'demo_admin',
                    'DJANGO_SUPERUSER_PASSWORD': 'demo-password',
                },
            ),
            patch('core.management.commands.init_demo.os.path.exists', return_value=False),
        ):
            call_command('init_demo')
            first_counts = (
                AnneeScolaire.objects.count(),
                Enseignant.objects.count(),
                Classe.objects.count(),
                Eleve.objects.count(),
                Inscription.objects.count(),
                Matiere.objects.count(),
                Note.objects.count(),
            )
            call_command('init_demo')
            second_counts = (
                AnneeScolaire.objects.count(),
                Enseignant.objects.count(),
                Classe.objects.count(),
                Eleve.objects.count(),
                Inscription.objects.count(),
                Matiere.objects.count(),
                Note.objects.count(),
            )

        self.assertEqual(first_counts, (1, 2, 2, 4, 4, 3, 24))
        self.assertEqual(second_counts, first_counts)


class WebUITestCase(TestCase):
    def setUp(self):
        self.client = Client()

    def test_dashboard_get(self):
        """Vérifie que l'interface Web s'affiche correctement en GET."""
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "smartPreschool")
        self.assertContains(response, "Importer un Fichier Excel")

    def test_dashboard_upload_excel(self):
        """Vérifie l'importation d'un fichier Excel via le formulaire Web."""
        with open('donnees_ecole.xlsx', 'rb') as f:
            uploaded = SimpleUploadedFile('donnees_ecole.xlsx', f.read(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

        response = self.client.post(reverse('dashboard'), {
            'action': 'import',
            'excel_file': uploaded,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Rapport d'Intégrité")
        self.assertGreater(Eleve.objects.count(), 0)

    def test_download_sample(self):
        """Vérifie le téléchargement du fichier exemple."""
        response = self.client.get(reverse('download_sample', kwargs={'filename': 'donnees_ecole.xlsx'}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


class AttestationAdminTestCase(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.admin_user = User.objects.create_superuser('admin_test', 'admin@test.com', 'pass1234')
        self.client.force_login(self.admin_user)

        self.annee = AnneeScolaire.objects.create(
            libelle="2025-2026",
            date_debut=date(2025, 10, 1),
            date_fin=date(2026, 7, 31),
        )
        self.enseignant = Enseignant.objects.create(
            matricule="ENS200", nom="KONE", prenom="Amadou", telephone="70 00 00 01"
        )
        self.classe = Classe.objects.create(
            nom="6e année", niveau=6, annee_scolaire=self.annee, enseignant=self.enseignant
        )
        self.eleve1 = Eleve.objects.create(
            matricule="SP901", nom="DIARRA", prenom="Awa", date_naissance=date(2014, 3, 15), sexe="F"
        )
        self.eleve2 = Eleve.objects.create(
            matricule="SP902", nom="TOURE", prenom="Bakary", date_naissance=date(2014, 7, 22), sexe="M"
        )
        self.inscr1 = Inscription.objects.create(
            eleve=self.eleve1, classe=self.classe, date_inscription=date(2025, 9, 10), statut="Validée"
        )
        self.inscr2 = Inscription.objects.create(
            eleve=self.eleve2, classe=self.classe, date_inscription=date(2025, 9, 11), statut="Validée"
        )

    def test_single_attestation_pdf_view(self):
        """Vérifie la génération PDF d'une seule attestation (A.1 / A.2)."""
        url = reverse('admin:core_inscription_attestation_pdf', args=[self.inscr1.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))

    def test_change_form_has_attestation_button(self):
        """Vérifie la présence du bouton PDF sur la page d'édition d'une inscription (A.2)."""
        url = reverse('admin:core_inscription_change', args=[self.inscr1.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        expected_pdf_url = reverse('admin:core_inscription_attestation_pdf', args=[self.inscr1.pk])
        self.assertContains(response, expected_pdf_url)

    def test_multiple_attestations_admin_action(self):
        """Vérifie la génération d'un PDF multi-pages pour plusieurs inscriptions sélectionnées (A.3)."""
        changelist_url = reverse('admin:core_inscription_changelist')
        response = self.client.post(changelist_url, {
            'action': 'generer_attestations_pdf',
            '_selected_action': [str(self.inscr1.pk), str(self.inscr2.pk)],
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))
        # Vérifie que ReportLab a bien généré 2 pages (/Count 2 dans le PDF)
        self.assertIn(b'/Count 2', response.content)


class CarteScolaireAdminTestCase(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        self.admin_user = User.objects.create_superuser('admin_carte', 'carte@test.com', 'pass1234')
        self.client.force_login(self.admin_user)

        self.annee_old = AnneeScolaire.objects.create(
            libelle="2024-2025",
            date_debut=date(2024, 10, 1),
            date_fin=date(2025, 7, 31),
        )
        self.annee_new = AnneeScolaire.objects.create(
            libelle="2025-2026",
            date_debut=date(2025, 10, 1),
            date_fin=date(2026, 7, 31),
        )
        self.classe_old = Classe.objects.create(nom="5e année", niveau=5, annee_scolaire=self.annee_old)
        self.classe_new = Classe.objects.create(nom="6e année", niveau=6, annee_scolaire=self.annee_new)

        # Création de 10 élèves inscrits dans classe_new (donc 8 sur page 1 + 2 sur page 2 = 2 pages)
        self.eleves = []
        for i in range(1, 11):
            el = Eleve.objects.create(
                matricule=f"SP8{i:02d}",
                nom=f"NOM{i}",
                prenom=f"Prenom{i}",
                date_naissance=date(2014, 1, i),
                sexe="M" if i % 2 == 0 else "F",
            )
            Inscription.objects.create(
                eleve=el,
                classe=self.classe_new,
                date_inscription=date(2025, 9, 10),
                statut="Validée",
            )
            self.eleves.append(el)

        # Le 1er élève a aussi une ancienne inscription (pour tester la priorité à la dernière inscription)
        Inscription.objects.create(
            eleve=self.eleves[0],
            classe=self.classe_old,
            date_inscription=date(2024, 9, 10),
            statut="Validée",
        )

    def test_classe_cartes_8_par_feuille_pdf(self):
        """Vérifie qu'une classe de 10 élèves génère bien un PDF de 2 pages (8 cartes par page) (B.1 & B.2)."""
        url = reverse('admin:core_classe_cartes_pdf', args=[self.classe_new.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue(response.content.startswith(b'%PDF'))
        self.assertIn(b'/Count 2', response.content)

    def test_classe_change_form_has_cartes_button(self):
        """Vérifie la présence du bouton Cartes scolaires sur la page d'édition d'une classe (B.2)."""
        url = reverse('admin:core_classe_change', args=[self.classe_new.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('admin:core_classe_cartes_pdf', args=[self.classe_new.pk]))

    def test_eleve_change_form_and_carte_last_inscription(self):
        """Vérifie le bouton et la génération de carte pour un élève sur sa dernière inscription (B.3)."""
        eleve = self.eleves[0]
        change_url = reverse('admin:core_eleve_change', args=[eleve.pk])
        res_form = self.client.get(change_url)
        self.assertEqual(res_form.status_code, 200)
        pdf_url = reverse('admin:core_eleve_carte_pdf', args=[eleve.pk])
        self.assertContains(res_form, pdf_url)

        res_pdf = self.client.get(pdf_url)
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF'))
        self.assertIn(b'/Count 1', res_pdf.content)


class ReleveNotesAdminTestCase(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from core.pdf_utils import compute_releve_signature
        self.compute_sig = compute_releve_signature

        User = get_user_model()
        self.admin_user = User.objects.create_superuser('admin_releve', 'releve@test.com', 'pass1234')
        self.client.force_login(self.admin_user)

        self.annee = AnneeScolaire.objects.create(
            libelle="2025-2026", date_debut=date(2025, 10, 1), date_fin=date(2026, 7, 31)
        )
        self.classe = Classe.objects.create(nom="6e année", niveau=6, annee_scolaire=self.annee)
        self.mat1 = Matiere.objects.create(code="FRA", libelle="Français")
        self.mat2 = Matiere.objects.create(code="MAT", libelle="Mathématiques")

        self.eleve1 = Eleve.objects.create(
            matricule="SP701", nom="SISSOKO", prenom="Moussa", date_naissance=date(2014, 2, 10), sexe="M"
        )
        self.eleve2 = Eleve.objects.create(
            matricule="SP702", nom="KEITA", prenom="Salimata", date_naissance=date(2014, 4, 20), sexe="F"
        )
        self.inscr1 = Inscription.objects.create(
            eleve=self.eleve1, classe=self.classe, date_inscription=date(2025, 9, 10), statut="Validée"
        )
        self.inscr2 = Inscription.objects.create(
            eleve=self.eleve2, classe=self.classe, date_inscription=date(2025, 9, 10), statut="Validée"
        )

        # Notes en Décembre 2025
        Note.objects.create(
            inscription=self.inscr1, matiere=self.mat1, valeur=Decimal("16.00"),
            evaluation="Composition 1", date_evaluation=date(2025, 12, 11)
        )
        Note.objects.create(
            inscription=self.inscr1, matiere=self.mat2, valeur=Decimal("14.00"),
            evaluation="Composition 1", date_evaluation=date(2025, 12, 12)
        )
        Note.objects.create(
            inscription=self.inscr2, matiere=self.mat1, valeur=Decimal("12.00"),
            evaluation="Composition 1", date_evaluation=date(2025, 12, 11)
        )

    def test_classe_releves_month_selector_and_pdf(self):
        """Vérifie la page de choix du mois puis le PDF multi-pages pour une classe (C.1 & C.2)."""
        url = reverse('admin:core_classe_releves_pdf', args=[self.classe.pk])

        # Sans paramètre mois : page de sélection avec 'Décembre 2025'
        res_select = self.client.get(url)
        self.assertEqual(res_select.status_code, 200)
        self.assertContains(res_select, "2025-12")
        self.assertContains(res_select, "Décembre 2025")

        # Avec paramètre mois : PDF contenant 2 pages (2 élèves)
        res_pdf = self.client.get(f"{url}?mois=2025-12")
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF'))
        self.assertIn(b'/Count 2', res_pdf.content)

    def test_classe_change_form_has_releve_button(self):
        """Vérifie la présence du bouton Relevés de notes sur la fiche d'édition d'une classe (C.2)."""
        url = reverse('admin:core_classe_change', args=[self.classe.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('admin:core_classe_releves_pdf', args=[self.classe.pk]))

    def test_eleve_releve_last_inscription(self):
        """Vérifie le bouton et la génération de relevé pour un élève en édition (C.3)."""
        change_url = reverse('admin:core_eleve_change', args=[self.eleve1.pk])
        res_form = self.client.get(change_url)
        self.assertEqual(res_form.status_code, 200)
        releve_url = reverse('admin:core_eleve_releve_pdf', args=[self.eleve1.pk])
        self.assertContains(res_form, releve_url)

        res_pdf = self.client.get(f"{releve_url}?mois=2025-12")
        self.assertEqual(res_pdf.status_code, 200)
        self.assertEqual(res_pdf['Content-Type'], 'application/pdf')
        self.assertTrue(res_pdf.content.startswith(b'%PDF'))
        self.assertIn(b'/Count 1', res_pdf.content)

    def test_verifier_releve_qr_endpoint(self):
        """Vérifie l'endpoint public de vérification d'authenticité (signature valide vs invalide)."""
        sig = self.compute_sig(self.inscr1.pk, "2025-12")
        verify_url = reverse('verifier_releve', kwargs={'inscription_id': self.inscr1.pk, 'mois': '2025-12'})

        # Signature valide (Django localise la décimale avec une virgule en fr-fr)
        res_ok = self.client.get(f"{verify_url}?sig={sig}")
        self.assertEqual(res_ok.status_code, 200)
        self.assertContains(res_ok, "Document Authentique Vérifié")
        self.assertContains(res_ok, "15,00 / 20")
        self.assertContains(res_ok, "Bien")

        # Signature falsifiée
        res_bad = self.client.get(f"{verify_url}?sig=fausse_signature")
        self.assertEqual(res_bad.status_code, 200)
        self.assertContains(res_bad, "Signature Invalide")
