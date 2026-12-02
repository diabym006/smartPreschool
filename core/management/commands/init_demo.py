"""
Commande utilitaire de déploiement :
Crée le compte administrateur initial (si absent) et importe les données
de smartPreschool_data.xlsx si la base de données est vide (ex. premier déploiement).
"""

import os
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from core.models import (
    AnneeScolaire,
    Classe,
    Eleve,
    Enseignant,
    Inscription,
    Matiere,
    Note,
)


class Command(BaseCommand):
    help = "Initialise le superutilisateur et peuple la base si elle est vide (utile en production)."

    def handle(self, *args, **options):
        User = get_user_model()
        username = os.environ.get('DJANGO_SUPERUSER_USERNAME', 'admin')
        email = os.environ.get('DJANGO_SUPERUSER_EMAIL', 'admin@smartpreschool.ml')
        password = os.environ.get('DJANGO_SUPERUSER_PASSWORD')

        if not User.objects.filter(username=username).exists():
            if not password:
                raise CommandError(
                    "Définissez DJANGO_SUPERUSER_PASSWORD pour créer le compte administrateur."
                )
            User.objects.create_superuser(username=username, email=email, password=password)
            self.stdout.write(self.style.SUCCESS(f"Superutilisateur '{username}' créé."))
        else:
            self.stdout.write(f"Superutilisateur '{username}' déjà présent.")

        data_file = os.path.join(settings.BASE_DIR, 'smartPreschool_data.xlsx')
        if Inscription.objects.count() == 0:
            if os.path.exists(data_file):
                self.stdout.write("Base vide détectée : lancement de l'importation initiale...")
                call_command('import_school_data', data_file)
            else:
                self.stdout.write("Aucun fichier Excel : création des données fictives de démonstration...")
                self.create_demo_data()
        else:
            self.stdout.write(f"Base déjà peuplée ({Inscription.objects.count()} inscriptions).")

    def create_demo_data(self):
        annee, _ = AnneeScolaire.objects.get_or_create(
            libelle="Démo 2026-2027",
            defaults={
                "date_debut": date(2026, 9, 1),
                "date_fin": date(2027, 6, 30),
            },
        )
        enseignants = [
            Enseignant.objects.get_or_create(
                matricule=f"DEMO-ENS-{index:02}",
                defaults={"nom": "Enseignant", "prenom": f"Démo {index}"},
            )[0]
            for index in range(1, 3)
        ]
        classes = [
            Classe.objects.get_or_create(
                nom=nom,
                annee_scolaire=annee,
                defaults={"niveau": niveau, "enseignant": enseignants[index]},
            )[0]
            for index, (nom, niveau) in enumerate(
                [("CP1 Démo", 1), ("CE1 Démo", 2)]
            )
        ]
        matieres = [
            Matiere.objects.get_or_create(code=code, defaults={"libelle": libelle})[0]
            for code, libelle in [
                ("FR-DEMO", "Français (démo)"),
                ("MA-DEMO", "Mathématiques (démo)"),
                ("SC-DEMO", "Sciences (démo)"),
            ]
        ]

        for index in range(1, 5):
            eleve, _ = Eleve.objects.get_or_create(
                matricule=f"DEMO-ELV-{index:03}",
                defaults={
                    "nom": "TEST",
                    "prenom": f"Élève {index:02}",
                    "date_naissance": date(2018 + index % 2, index, 10),
                    "sexe": "F" if index % 2 == 0 else "M",
                },
            )
            classe = classes[(index - 1) // 2]
            inscription, _ = Inscription.objects.get_or_create(
                eleve=eleve,
                classe=classe,
                defaults={
                    "date_inscription": date(2026, 9, 1),
                    "statut": "Inscrit (démo)",
                },
            )

            for matiere_index, matiere in enumerate(matieres):
                for evaluation, valeur, date_evaluation in [
                    ("Devoir démo 1", Decimal("14.50") + matiere_index, date(2026, 10, 15)),
                    ("Devoir démo 2", Decimal("16.00") + matiere_index, date(2026, 11, 15)),
                ]:
                    Note.objects.get_or_create(
                        inscription=inscription,
                        matiere=matiere,
                        evaluation=evaluation,
                        defaults={
                            "valeur": valeur,
                            "date_evaluation": date_evaluation,
                        },
                    )

        self.stdout.write(self.style.SUCCESS("Données fictives de démonstration créées."))
