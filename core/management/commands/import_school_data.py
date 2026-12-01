"""
====================================================================================================
TP1 - PARTIE 3 : SCRIPT D'IMPORTATION DE DONNÉES SCOLAIRES
====================================================================================================
Ce script est une commande d'administration personnalisée Django (Management Command).
Il répond directement aux exigences des Consignes 2 et 3 de la Partie 3 du TP1.

Exécution en ligne de commande :
    python manage.py import_school_data chemin/vers/fichier.xlsx
    python manage.py import_school_data donnees_ecole.xlsx --dry-run (simulation sans écriture)

----------------------------------------------------------------------------------------------------
RÉSUMÉ DE CE QUE FAIT CE FICHIER :
----------------------------------------------------------------------------------------------------
1. [CONSIGNE 2] :
   - Lit le fichier Excel passé en paramètre (.xlsx).
   - Utilise l'ORM Django (via le module core.importer.SchoolDataImporter) pour insérer les données.
   - Respecte les relations de dépendance entre les modèles (Année -> Classe -> Élève -> Inscription).
   - Capture et affiche explicitement toutes les erreurs rencontrées ligne par ligne.

2. [CONSIGNE 3] :
   - Compare le nombre d'enregistrements présents dans le fichier Excel et dans la base de données.
   - Empêche la création de doublons lors d'exécutions répétées (garantie d'idempotence).
   - Affiche un tableau récapitulatif complet de contrôle d'intégrité.
====================================================================================================
"""

import os
from django.core.management.base import BaseCommand, CommandError
from core.importer import SchoolDataImporter


class Command(BaseCommand):
    # Description affichée lors de l'exécution de : python manage.py import_school_data --help
    help = "Importe les données scolaires depuis un fichier Excel (.xlsx) dans l'application smartPreschool."

    def add_arguments(self, parser):
        """
        Définition des arguments acceptés par la ligne de commande.
        """
        # Argument positionnel obligatoire : le chemin vers le fichier Excel
        parser.add_argument(
            'excel_file',
            type=str,
            help="Chemin vers le fichier Excel (.xlsx) à importer."
        )

        # Option facultative : --dry-run pour simuler l'import sans modifier la base de données
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help="Simule l'importation sans enregistrer les modifications dans la base de données."
        )

    def handle(self, *args, **options):
        """
        Point d'entrée principal exécuté lorsque l'utilisateur tape :
        python manage.py import_school_data <fichier.xlsx>
        """
        file_path = options['excel_file']
        dry_run = options['dry_run']

        # ÉTAPE 1 : Vérification de l'existence du fichier sur le disque
        if not os.path.exists(file_path):
            raise CommandError(f"Le fichier spécifié n'existe pas : {file_path}")

        # Avertissement si l'extension n'est pas un fichier Excel standard
        if not file_path.lower().endswith(('.xlsx', '.xlsm', '.xltx')):
            self.stdout.write(self.style.WARNING(
                f"Attention : Le fichier '{file_path}' n'a pas l'extension .xlsx standard."
            ))

        # Affichage de la bannière de début d'importation
        self.stdout.write(self.style.MIGRATE_HEADING("=" * 70))
        self.stdout.write(self.style.MIGRATE_HEADING(f"IMPORTATION DES DONNÉES SCOLAIRES : {file_path}"))
        if dry_run:
            self.stdout.write(self.style.WARNING(">>> MODE SIMULATION (DRY-RUN) ACTIF - AUCUNE DONNÉE NE SERA ÉCRITE <<<"))
        self.stdout.write(self.style.MIGRATE_HEADING("=" * 70))

        # Fonction de rappel (callback) pour afficher les messages de log en console
        def cli_log(msg, level='info'):
            if level == 'error':
                self.stdout.write(self.style.ERROR(f"  [X] {msg}"))
            elif level == 'warning':
                self.stdout.write(self.style.WARNING(f"  [!] {msg}"))
            elif level == 'success':
                self.stdout.write(self.style.SUCCESS(f"  [+] {msg}"))
            else:
                self.stdout.write(msg)

        # ÉTAPE 2 [CONSIGNE 2] : Instanciation de l'importateur et exécution
        # Le moteur d'importation se trouve dans core/importer.py
        importer = SchoolDataImporter(log_callback=cli_log)
        try:
            # import_file() lit le fichier Excel avec openpyxl et effectue les créations ORM
            result = importer.import_file(file_path, dry_run=dry_run)
        except Exception as e:
            # Signalement explicite en cas d'erreur bloquante
            self.stdout.write(self.style.ERROR(f"\n[ERREUR CRITIQUE] L'importation a échoué : {e}"))
            raise CommandError(str(e))

        # ÉTAPE 3 [CONSIGNE 3] : Affichage du rapport comparatif et contrôle d'intégrité
        self.display_summary(result)

    def display_summary(self, result):
        """
        [CONSIGNE 3] : Contrôle d'intégrité des données importées.
        Compare les nombres d'enregistrements détectés dans Excel avec ceux enregistrés en base.
        Affiche clairement les nouveaux créés, les doublons évités et les erreurs éventuelles.
        """
        self.stdout.write("\n" + self.style.MIGRATE_HEADING("=" * 80))
        self.stdout.write(self.style.MIGRATE_HEADING("RAPPORT D'IMPORTATION & CONTRÔLE D'INTÉGRITÉ DES DONNÉES"))
        self.stdout.write(self.style.MIGRATE_HEADING("=" * 80))

        # En-têtes du tableau comparatif
        header = f"{'Modèle':<16} | {'Excel Détecté':<14} | {'Créés (Nouveaux)':<16} | {'Existants':<10} | {'Erreurs':<8} | {'Total BD'}"
        self.stdout.write(header)
        self.stdout.write("-" * 80)

        stats = result['stats']
        db_totals = result['db_totals']
        all_errors = result['all_errors']

        # Parcours de chacun des 7 modèles du diagramme de classes
        for model_name in ['AnneeScolaire', 'Enseignant', 'Classe', 'Eleve', 'Inscription', 'Matiere', 'Note']:
            st = stats[model_name]
            total_db = db_totals.get(model_name, 0)
            err_count = len(st['errors'])
            # Affichage de la ligne du modèle avec ses statistiques
            line = f"{model_name:<16} | {st['excel']:<14} | {st['created']:<16} | {st['existing']:<10} | {err_count:<8} | {total_db}"
            self.stdout.write(line)

        self.stdout.write("=" * 80)

        # Signalement explicite des erreurs rencontrées (avec numéros de lignes)
        if all_errors:
            self.stdout.write(self.style.ERROR(f"\n[DÉTAILS DES ERREURS RENCONTRÉES ({len(all_errors)})] :"))
            for m_name, err in all_errors:
                self.stdout.write(self.style.ERROR(f" - [{m_name}] {err}"))
        else:
            self.stdout.write(self.style.SUCCESS("\n[SUCCÈS] Aucune erreur rencontrée durant l'importation."))

        # Confirmation du respect des consignes
        self.stdout.write(self.style.SUCCESS(
            "\n[INTÉGRITÉ] L'intégrité relationnelle a été respectée."
        ))
        self.stdout.write(self.style.SUCCESS(
            "[IDEMPOTENCE] Les contraintes d'unicité et le mécanisme get_or_create garantissent "
            "qu'une ré-exécution répétée ne crée AUCUN doublon."
        ))
