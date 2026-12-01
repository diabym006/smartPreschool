"""
Commande utilitaire de déploiement :
Crée le compte administrateur initial (si absent) et importe les données
de smartPreschool_data.xlsx si la base de données est vide (ex. premier déploiement).
"""

import os
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from core.models import Inscription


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
        if Inscription.objects.count() == 0 and os.path.exists(data_file):
            self.stdout.write("Base vide détectée : lancement de l'importation initiale...")
            call_command('import_school_data', data_file)
        else:
            self.stdout.write(f"Base déjà peuplée ({Inscription.objects.count()} inscriptions).")
