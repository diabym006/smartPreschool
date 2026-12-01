"""
====================================================================================================
TP1 - PARTIE 3 : MODULE D'IMPORTATION ORM ET CONTRÔLE D'INTÉGRITÉ
====================================================================================================
Ce module contient toute la logique métier d'analyse du fichier Excel et d'interaction
avec l'ORM Django.

Il implémente concrètement :
1. [CONSIGNE 2] :
   - Lecture du classeur Excel (.xlsx) avec la bibliothèque openpyxl.
   - Enregistrement des données dans la base de données SQLite via l'ORM Django.
   - Respect strict des relations de dépendance (clés étrangères / ForeignKeys).
   - Gestion et signalement explicite des erreurs (lignes corrompues, champs manquants).

2. [CONSIGNE 3] :
   - Contrôle d'intégrité : calcul des statistiques et comparaison Excel vs Base de données.
   - Prévention des doublons : utilisation de `get_or_create(...)` pour garantir l'idempotence.
====================================================================================================
"""

import os
import re
import io
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
import openpyxl

from django.db import transaction
from django.utils import timezone

# Import des 7 modèles Django conçus d'après le diagramme de classes du TP1
from core.models import (
    AnneeScolaire,
    Enseignant,
    Classe,
    Eleve,
    Inscription,
    Matiere,
    Note,
)


# ==================================================================================================
# FONCTIONS UTILITAIRES DE NETTOYAGE ET CONVERSION DE DONNÉES
# ==================================================================================================

def normalize_key(key):
    """
    Normalise les noms de colonnes provenant d'Excel pour les rendre insensibles
    à la casse, aux accents et aux espaces.
    Exemple : 'Année Scolaire' ou 'ANNEE_SCOLAIRE' devient 'annee_scolaire'.
    """
    if not key:
        return ""
    text = str(key).strip().lower()
    text = text.replace("é", "e").replace("è", "e").replace("ê", "e").replace("à", "a")
    text = text.replace("ï", "i").replace("î", "i").replace("ô", "o").replace("ù", "u")
    text = re.sub(r'[^a-z0-9_]', '_', text)
    text = re.sub(r'_+', '_', text).strip('_')
    return text


def parse_date(value):
    """
    Convertit une date Excel (objet datetime/date natif ou texte) en objet date Python.
    Gère les formats courants : AAAA-MM-JJ, JJ/MM/AAAA, etc.
    Lève une exception explicite si le format est invalide.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value

    s = str(value).strip()
    if not s:
        return None

    date_formats = [
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%d.%m.%Y",
        "%Y/%m/%d",
        "%d/%m/%y",
        "%d-%m-%y",
    ]
    for fmt in date_formats:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Format de date invalide: '{value}' (attendu: AAAA-MM-JJ ou JJ/MM/AAAA)")


def parse_decimal(value):
    """
    Convertit une note en nombre Decimal Python.
    Gère la virgule ou le point comme séparateur décimal.
    """
    if value is None or str(value).strip() == "":
        return None
    s = str(value).strip().replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        raise ValueError(f"Valeur numérique invalide: '{value}'")


def parse_sexe(value):
    """
    Normalise le champ sexe en 'M' (Masculin) ou 'F' (Féminin).
    """
    if not value:
        return 'M'
    val = str(value).strip().upper()
    if val.startswith('F') or 'FEM' in val or 'FILLE' in val:
        return 'F'
    return 'M'


# ==================================================================================================
# CLASSE PRINCIPALE : SchoolDataImporter
# ==================================================================================================

class SchoolDataImporter:
    """
    Classe responsable de l'analyse du fichier Excel, de la validation des données,
    de l'insertion via l'ORM Django et du calcul des statistiques d'intégrité.
    """

    def __init__(self, log_callback=None):
        # Permet d'envoyer des messages de logs vers la console (CLI) ou l'interface graphique
        self.log_callback = log_callback or (lambda msg, level='info': None)

        # Dictionnaires de correspondance ID Excel -> Objet Django (pour les exports relationnels avec *_id)
        self.id_maps = {
            'annee': {},
            'enseignant': {},
            'classe': {},
            'eleve': {},
            'inscription': {},
            'matiere': {},
        }

        # Structure de statistiques pour le suivi de la Consigne 3 (Contrôle d'intégrité)
        self.stats = {
            'AnneeScolaire': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
            'Enseignant': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
            'Classe': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
            'Eleve': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
            'Inscription': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
            'Matiere': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
            'Note': {'excel': 0, 'created': 0, 'existing': 0, 'errors': []},
        }

    def log(self, msg, level='info'):
        self.log_callback(msg, level)

    def import_file(self, file_source, dry_run=False):
        """
        [CONSIGNE 2] : Méthode principale de lecture et d'enregistrement.
        Accepte un chemin de fichier (str) ou un flux binaire (upload Web).
        dry_run=True permet de simuler sans modifier la base de données.
        """
        # 1. Chargement du classeur Excel avec openpyxl
        if isinstance(file_source, (str, bytes, os.PathLike)):
            if isinstance(file_source, (str, os.PathLike)) and not os.path.exists(file_source):
                raise FileNotFoundError(f"Le fichier spécifié n'existe pas : {file_source}")
            wb = openpyxl.load_workbook(file_source, data_only=True)
        else:
            # Cas d'un fichier uploadé via formulaire Web
            content = file_source.read() if hasattr(file_source, 'read') else file_source
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)

        sheet_names = wb.sheetnames
        normalized_sheets = {normalize_key(s): s for s in sheet_names}

        # Détection automatique du format du fichier :
        # - Format multi-feuilles : feuilles séparées (Classes, Eleves, etc.)
        # - Format feuille unique (registre plat) : historique global sur une seule feuille
        is_multi_sheet = any(k in normalized_sheets for k in [
            'annees', 'anneesscolaires', 'annee_scolaire', 'enseignants', 'enseignant',
            'classes', 'classe', 'eleves', 'eleve', 'inscriptions', 'inscription'
        ])

        mode = "multi_sheet" if is_multi_sheet else "flat_sheet"
        self.log(f"Feuilles détectées : {', '.join(sheet_names)}")
        self.log(f"Mode d'importation : {'Multi-Feuilles' if is_multi_sheet else 'Feuille Unique (Données Plates)'}")

        # Utilisation d'une transaction atomique Django :
        # Si une erreur critique survient ou si dry_run est activé, rien n'est écrit en base
        with transaction.atomic():
            if is_multi_sheet:
                self._import_multi_sheet(wb, normalized_sheets)
            else:
                self._import_flat_sheet(wb[sheet_names[0]])

            if dry_run:
                self.log("Mode simulation actif : annulation de la transaction (rollback).", level='warning')
                transaction.set_rollback(True)

        # Regroupement de toutes les erreurs pour le rapport
        all_errors = []
        for model_name, st in self.stats.items():
            for err in st['errors']:
                all_errors.append((model_name, err))

        # [CONSIGNE 3] : Comptage total final en base de données pour chaque modèle
        models_map = {
            'AnneeScolaire': AnneeScolaire,
            'Enseignant': Enseignant,
            'Classe': Classe,
            'Eleve': Eleve,
            'Inscription': Inscription,
            'Matiere': Matiere,
            'Note': Note,
        }
        db_totals = {m: cls.objects.count() for m, cls in models_map.items()}

        return {
            'success': len(all_errors) == 0,
            'dry_run': dry_run,
            'mode': mode,
            'sheet_names': sheet_names,
            'stats': self.stats,
            'db_totals': db_totals,
            'all_errors': all_errors,
            'total_errors': len(all_errors),
        }

    def _read_sheet_rows(self, ws):
        """
        Lit les lignes d'une feuille Excel et retourne une liste de dictionnaires
        avec le numéro de ligne pour localiser précisément les erreurs éventuelles.
        """
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []

        # Recherche de la première ligne non vide contenant les en-têtes
        header_idx = 0
        for i, row in enumerate(rows):
            if any(cell is not None and str(cell).strip() != "" for cell in row):
                header_idx = i
                break

        headers = [normalize_key(cell) for cell in rows[header_idx]]
        data = []
        for line_number, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
            if not any(cell is not None and str(cell).strip() != "" for cell in row):
                continue  # Ignore les lignes complètement vides
            row_dict = {}
            for col_idx, col_name in enumerate(headers):
                if col_name:
                    val = row[col_idx] if col_idx < len(row) else None
                    row_dict[col_name] = val
            row_dict['_row_number'] = line_number
            data.append(row_dict)
        return data

    # ----------------------------------------------------------------------------------------------
    # 1. IMPORTATION EN MODE FEUILLE UNIQUE (DONNÉES PLATES / HISTORIQUE)
    # ----------------------------------------------------------------------------------------------
    def _import_flat_sheet(self, ws):
        """
        [CONSIGNE 2 & 3] : Traitement d'un fichier historique d'école.
        Chaque ligne contient des informations sur un élève, sa classe, son inscription et sa note.
        Le script respecte l'ordre relationnel et évite les doublons via get_or_create.
        """
        rows = self._read_sheet_rows(ws)
        self.log(f"Nombre de lignes détectées : {len(rows)}")

        # Ensembles (sets) pour suivre les éléments uniques rencontrés dans le fichier Excel
        seen_annees = set()
        seen_enseignants = set()
        seen_classes = set()
        seen_eleves = set()
        seen_inscriptions = set()
        seen_matieres = set()
        seen_notes = set()

        for row in rows:
            line_no = row['_row_number']
            try:
                # ----------------------------------------------------------------------
                # 1. Année Scolaire (Parent de Classe)
                # ----------------------------------------------------------------------
                annee_lib = str(row.get('annee_scolaire') or row.get('annee') or '2023-2024').strip()
                date_deb = parse_date(row.get('annee_date_debut') or row.get('date_debut') or '2023-09-01')
                date_fn = parse_date(row.get('annee_date_fin') or row.get('date_fin') or '2024-06-30')

                # get_or_create garantit qu'on ne crée pas de doublon d'année
                annee_obj, a_created = AnneeScolaire.objects.get_or_create(
                    libelle=annee_lib,
                    defaults={'date_debut': date_deb, 'date_fin': date_fn}
                )
                if annee_lib not in seen_annees:
                    seen_annees.add(annee_lib)
                    self.stats['AnneeScolaire']['excel'] += 1
                    if a_created:
                        self.stats['AnneeScolaire']['created'] += 1
                    else:
                        self.stats['AnneeScolaire']['existing'] += 1

                # ----------------------------------------------------------------------
                # 2. Enseignant (optionnel, lié à Classe)
                # ----------------------------------------------------------------------
                ens_mat = str(row.get('enseignant_matricule') or row.get('matricule_enseignant') or '').strip()
                ens_nom = str(row.get('enseignant_nom') or row.get('nom_enseignant') or '').strip()
                ens_prenom = str(row.get('enseignant_prenom') or row.get('prenom_enseignant') or '').strip()
                ens_tel = str(row.get('enseignant_telephone') or row.get('telephone_enseignant') or '').strip()
                enseignant_obj = None

                if ens_mat:
                    # Enregistrement ou récupération de l'enseignant
                    enseignant_obj, e_created = Enseignant.objects.get_or_create(
                        matricule=ens_mat,
                        defaults={'nom': ens_nom or 'Non renseigné', 'prenom': ens_prenom or 'Enseignant', 'telephone': ens_tel}
                    )
                    if ens_mat not in seen_enseignants:
                        seen_enseignants.add(ens_mat)
                        self.stats['Enseignant']['excel'] += 1
                        if e_created:
                            self.stats['Enseignant']['created'] += 1
                        else:
                            self.stats['Enseignant']['existing'] += 1

                # ----------------------------------------------------------------------
                # 3. Classe (Relation ForeignKey vers AnneeScolaire et Enseignant)
                # ----------------------------------------------------------------------
                classe_nom = str(row.get('classe') or row.get('classe_nom') or row.get('nom_classe') or '').strip()
                if not classe_nom:
                    raise ValueError("Nom de la classe manquant.")
                niveau_val = row.get('niveau') or row.get('classe_niveau') or 1
                try:
                    niveau = int(niveau_val)
                except ValueError:
                    niveau = 1

                # Clé unique : (nom de la classe, année scolaire)
                classe_key = (classe_nom, annee_obj.id)
                classe_obj, c_created = Classe.objects.get_or_create(
                    nom=classe_nom,
                    annee_scolaire=annee_obj,
                    defaults={'niveau': niveau, 'enseignant': enseignant_obj}
                )
                if classe_key not in seen_classes:
                    seen_classes.add(classe_key)
                    self.stats['Classe']['excel'] += 1
                    if c_created:
                        self.stats['Classe']['created'] += 1
                    else:
                        self.stats['Classe']['existing'] += 1

                # ----------------------------------------------------------------------
                # 4. Élève
                # ----------------------------------------------------------------------
                eleve_mat = str(row.get('matricule') or row.get('eleve_matricule') or '').strip()
                eleve_nom = str(row.get('nom') or row.get('eleve_nom') or '').strip()
                eleve_prenom = str(row.get('prenom') or row.get('eleve_prenom') or '').strip()

                # Validation des champs requis
                if not eleve_mat or not eleve_nom or not eleve_prenom:
                    raise ValueError(f"Champs obligatoires de l'élève manquants (matricule='{eleve_mat}', nom='{eleve_nom}', prénom='{eleve_prenom}').")

                date_naiss = parse_date(row.get('date_naissance') or row.get('date_de_naissance') or row.get('naissance') or '2015-01-01')
                sexe = parse_sexe(row.get('sexe') or 'M')

                # Un élève est unique par son matricule
                eleve_obj, el_created = Eleve.objects.get_or_create(
                    matricule=eleve_mat,
                    defaults={
                        'nom': eleve_nom,
                        'prenom': eleve_prenom,
                        'date_naissance': date_naiss,
                        'sexe': sexe,
                    }
                )
                if eleve_mat not in seen_eleves:
                    seen_eleves.add(eleve_mat)
                    self.stats['Eleve']['excel'] += 1
                    if el_created:
                        self.stats['Eleve']['created'] += 1
                    else:
                        self.stats['Eleve']['existing'] += 1

                # ----------------------------------------------------------------------
                # 5. Inscription (Relation entre Élève et Classe)
                # ----------------------------------------------------------------------
                date_insc = parse_date(row.get('date_inscription') or row.get('date_inscr') or timezone.now().date())
                statut = str(row.get('statut') or 'Inscrit').strip()

                # Clé unique d'inscription : (eleve, classe)
                inscr_key = (eleve_obj.id, classe_obj.id)
                inscr_obj, i_created = Inscription.objects.get_or_create(
                    eleve=eleve_obj,
                    classe=classe_obj,
                    defaults={'date_inscription': date_insc, 'statut': statut}
                )
                if inscr_key not in seen_inscriptions:
                    seen_inscriptions.add(inscr_key)
                    self.stats['Inscription']['excel'] += 1
                    if i_created:
                        self.stats['Inscription']['created'] += 1
                    else:
                        self.stats['Inscription']['existing'] += 1

                # ----------------------------------------------------------------------
                # 6. Matière et Note (si renseignées sur la ligne)
                # ----------------------------------------------------------------------
                mat_code = str(row.get('matiere_code') or row.get('matiere') or row.get('code_matiere') or '').strip().upper()
                mat_lib = str(row.get('matiere_libelle') or row.get('libelle_matiere') or mat_code).strip()
                note_val_raw = row.get('note') or row.get('valeur') or row.get('note_valeur')

                if mat_code:
                    # Enregistrement ou récupération de la matière
                    mat_obj, m_created = Matiere.objects.get_or_create(
                        code=mat_code,
                        defaults={'libelle': mat_lib or mat_code}
                    )
                    if mat_code not in seen_matieres:
                        seen_matieres.add(mat_code)
                        self.stats['Matiere']['excel'] += 1
                        if m_created:
                            self.stats['Matiere']['created'] += 1
                        else:
                            self.stats['Matiere']['existing'] += 1

                    # Si une note est présente
                    if note_val_raw is not None and str(note_val_raw).strip() != "":
                        valeur = parse_decimal(note_val_raw)
                        evaluation = str(row.get('evaluation') or 'Contrôle 1').strip()
                        date_eval = parse_date(row.get('date_evaluation') or timezone.now().date())

                        # Clé unique de la note : (inscription, matiere, evaluation)
                        note_key = (inscr_obj.id, mat_obj.id, evaluation)
                        note_obj, n_created = Note.objects.get_or_create(
                            inscription=inscr_obj,
                            matiere=mat_obj,
                            evaluation=evaluation,
                            defaults={'valeur': valeur, 'date_evaluation': date_eval}
                        )
                        if note_key not in seen_notes:
                            seen_notes.add(note_key)
                            self.stats['Note']['excel'] += 1
                            if n_created:
                                self.stats['Note']['created'] += 1
                            else:
                                self.stats['Note']['existing'] += 1

            except Exception as e:
                # [CONSIGNE 2] : Signalement explicite des erreurs avec le numéro de ligne
                err_msg = f"Ligne {line_no} : {e}"
                self.stats['Inscription']['errors'].append(err_msg)
                self.log(f"Erreur {err_msg}", level='error')

    # ----------------------------------------------------------------------------------------------
    # 2. IMPORTATION EN MODE MULTI-FEUILLES
    # ----------------------------------------------------------------------------------------------
    def _import_multi_sheet(self, wb, norm_sheets):
        """
        [CONSIGNE 2] : Importation respectant l'ordre de dépendance des tables :
        1. Années Scolaires -> 2. Enseignants -> 3. Classes -> 4. Élèves -> 5. Inscriptions -> 6. Matières -> 7. Notes
        """
        for k in ['anneesscolaires', 'annees_scolaires', 'annee_scolaire', 'annees']:
            if k in norm_sheets:
                self._import_annees(wb[norm_sheets[k]])
                break
        for k in ['enseignants', 'enseignant']:
            if k in norm_sheets:
                self._import_enseignants(wb[norm_sheets[k]])
                break
        for k in ['classes', 'classe']:
            if k in norm_sheets:
                self._import_classes(wb[norm_sheets[k]])
                break
        for k in ['eleves', 'eleve']:
            if k in norm_sheets:
                self._import_eleves(wb[norm_sheets[k]])
                break
        for k in ['inscriptions', 'inscription']:
            if k in norm_sheets:
                self._import_inscriptions(wb[norm_sheets[k]])
                break
        for k in ['matieres', 'matiere']:
            if k in norm_sheets:
                self._import_matieres(wb[norm_sheets[k]])
                break
        for k in ['notes', 'note']:
            if k in norm_sheets:
                self._import_notes(wb[norm_sheets[k]])
                break

    def _import_annees(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['AnneeScolaire']['excel'] = len(rows)
        for row in rows:
            line_no = row['_row_number']
            try:
                libelle = str(row.get('libelle') or row.get('annee') or row.get('nom') or '').strip()
                if not libelle:
                    raise ValueError("Le libellé de l'année scolaire est manquant.")
                date_debut = parse_date(row.get('date_debut') or row.get('debut') or '2023-09-01')
                date_fin = parse_date(row.get('date_fin') or row.get('fin') or '2024-06-30')

                obj, created = AnneeScolaire.objects.get_or_create(
                    libelle=libelle,
                    defaults={'date_debut': date_debut, 'date_fin': date_fin}
                )
                if row.get('id') is not None:
                    self.id_maps['annee'][row.get('id')] = obj
                if created:
                    self.stats['AnneeScolaire']['created'] += 1
                else:
                    self.stats['AnneeScolaire']['existing'] += 1
            except Exception as e:
                self.stats['AnneeScolaire']['errors'].append(f"Ligne {line_no} : {e}")

    def _import_enseignants(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['Enseignant']['excel'] = len(rows)
        for row in rows:
            line_no = row['_row_number']
            try:
                matricule = str(row.get('matricule') or '').strip()
                nom = str(row.get('nom') or '').strip()
                prenom = str(row.get('prenom') or '').strip()
                telephone = str(row.get('telephone') or row.get('tel') or '').strip()

                if not matricule or not nom or not prenom:
                    raise ValueError(f"Champs requis manquants (matricule: '{matricule}', nom: '{nom}', prenom: '{prenom}').")

                obj, created = Enseignant.objects.get_or_create(
                    matricule=matricule,
                    defaults={'nom': nom, 'prenom': prenom, 'telephone': telephone}
                )
                if row.get('id') is not None:
                    self.id_maps['enseignant'][row.get('id')] = obj
                if created:
                    self.stats['Enseignant']['created'] += 1
                else:
                    self.stats['Enseignant']['existing'] += 1
            except Exception as e:
                self.stats['Enseignant']['errors'].append(f"Ligne {line_no} : {e}")

    def _import_classes(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['Classe']['excel'] = len(rows)
        for row in rows:
            line_no = row['_row_number']
            try:
                nom = str(row.get('nom') or row.get('classe') or '').strip()
                niveau_val = row.get('niveau') or 1
                try:
                    niveau = int(niveau_val)
                except ValueError:
                    niveau = 1

                if not nom:
                    raise ValueError("Le nom de la classe est manquant.")

                annee = None
                annee_id = row.get('annee_scolaire_id')
                if annee_id is not None:
                    annee = self.id_maps['annee'].get(annee_id) or AnneeScolaire.objects.filter(id=annee_id).first()

                if not annee:
                    annee_lib = str(row.get('annee_scolaire') or row.get('annee') or '').strip()
                    if annee_lib:
                        annee = AnneeScolaire.objects.filter(libelle__iexact=annee_lib).first()
                        if not annee:
                            annee = AnneeScolaire.objects.create(
                                libelle=annee_lib,
                                date_debut=date(2023, 9, 1),
                                date_fin=date(2024, 6, 30)
                            )
                    else:
                        annee = AnneeScolaire.objects.first()
                        if not annee:
                            annee = AnneeScolaire.objects.create(
                                libelle="2023-2024",
                                date_debut=date(2023, 9, 1),
                                date_fin=date(2024, 6, 30)
                            )

                enseignant = None
                ens_id = row.get('enseignant_id')
                if ens_id is not None:
                    enseignant = self.id_maps['enseignant'].get(ens_id) or Enseignant.objects.filter(id=ens_id).first()
                else:
                    ens_mat = str(row.get('enseignant_matricule') or row.get('enseignant') or '').strip()
                    if ens_mat:
                        enseignant = Enseignant.objects.filter(matricule__iexact=ens_mat).first()

                obj, created = Classe.objects.get_or_create(
                    nom=nom,
                    annee_scolaire=annee,
                    defaults={'niveau': niveau, 'enseignant': enseignant}
                )
                if row.get('id') is not None:
                    self.id_maps['classe'][row.get('id')] = obj
                if created:
                    self.stats['Classe']['created'] += 1
                else:
                    self.stats['Classe']['existing'] += 1
            except Exception as e:
                self.stats['Classe']['errors'].append(f"Ligne {line_no} : {e}")

    def _import_eleves(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['Eleve']['excel'] = len(rows)
        for row in rows:
            line_no = row['_row_number']
            try:
                matricule = str(row.get('matricule') or '').strip()
                nom = str(row.get('nom') or '').strip()
                prenom = str(row.get('prenom') or '').strip()
                date_naiss = parse_date(row.get('date_naissance') or row.get('date_de_naissance') or row.get('naissance'))
                sexe = parse_sexe(row.get('sexe') or 'M')

                if not matricule or not nom or not prenom:
                    raise ValueError(f"Champs requis manquants pour élève (matricule='{matricule}', nom='{nom}', prénom='{prenom}').")
                if not date_naiss:
                    raise ValueError("Date de naissance manquante ou invalide.")

                obj, created = Eleve.objects.get_or_create(
                    matricule=matricule,
                    defaults={
                        'nom': nom,
                        'prenom': prenom,
                        'date_naissance': date_naiss,
                        'sexe': sexe
                    }
                )
                if row.get('id') is not None:
                    self.id_maps['eleve'][row.get('id')] = obj
                if created:
                    self.stats['Eleve']['created'] += 1
                else:
                    self.stats['Eleve']['existing'] += 1
            except Exception as e:
                self.stats['Eleve']['errors'].append(f"Ligne {line_no} : {e}")

    def _import_inscriptions(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['Inscription']['excel'] = len(rows)
        for row in rows:
            line_no = row['_row_number']
            try:
                statut = str(row.get('statut') or 'Inscrit').strip()
                date_insc = parse_date(row.get('date_inscription') or row.get('date') or timezone.now().date())

                eleve = None
                eleve_id = row.get('eleve_id')
                if eleve_id is not None:
                    eleve = self.id_maps['eleve'].get(eleve_id) or Eleve.objects.filter(id=eleve_id).first()
                if not eleve:
                    eleve_mat = str(row.get('eleve_matricule') or row.get('matricule') or row.get('eleve') or '').strip()
                    if eleve_mat:
                        eleve = Eleve.objects.filter(matricule__iexact=eleve_mat).first()
                if not eleve:
                    raise ValueError(f"Élève introuvable (id='{eleve_id}', matricule='{row.get('eleve_matricule') or ''}').")

                classe = None
                classe_id = row.get('classe_id')
                if classe_id is not None:
                    classe = self.id_maps['classe'].get(classe_id) or Classe.objects.filter(id=classe_id).first()
                if not classe:
                    classe_nom = str(row.get('classe_nom') or row.get('classe') or '').strip()
                    annee_lib = str(row.get('annee_scolaire') or row.get('annee') or '').strip()
                    classe_query = Classe.objects.filter(nom__iexact=classe_nom)
                    if annee_lib:
                        classe_query = classe_query.filter(annee_scolaire__libelle__iexact=annee_lib)
                    classe = classe_query.first()
                if not classe:
                    raise ValueError(f"Classe introuvable (id='{classe_id}', nom='{row.get('classe_nom') or row.get('classe') or ''}').")

                obj, created = Inscription.objects.get_or_create(
                    eleve=eleve,
                    classe=classe,
                    defaults={'date_inscription': date_insc, 'statut': statut}
                )
                if row.get('id') is not None:
                    self.id_maps['inscription'][row.get('id')] = obj
                if created:
                    self.stats['Inscription']['created'] += 1
                else:
                    self.stats['Inscription']['existing'] += 1
            except Exception as e:
                self.stats['Inscription']['errors'].append(f"Ligne {line_no} : {e}")

    def _import_matieres(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['Matiere']['excel'] = len(rows)
        for row in rows:
            line_no = row['_row_number']
            try:
                code = str(row.get('code') or '').strip().upper()
                libelle = str(row.get('libelle') or row.get('matiere') or '').strip()
                if not code or not libelle:
                    raise ValueError(f"Code ou libellé matière manquant (code='{code}', libelle='{libelle}').")

                obj, created = Matiere.objects.get_or_create(
                    code=code,
                    defaults={'libelle': libelle}
                )
                if row.get('id') is not None:
                    self.id_maps['matiere'][row.get('id')] = obj
                if created:
                    self.stats['Matiere']['created'] += 1
                else:
                    self.stats['Matiere']['existing'] += 1
            except Exception as e:
                self.stats['Matiere']['errors'].append(f"Ligne {line_no} : {e}")

    def _import_notes(self, ws):
        rows = self._read_sheet_rows(ws)
        self.stats['Note']['excel'] = len(rows)
        existing_keys = set(Note.objects.values_list('inscription_id', 'matiere_id', 'evaluation'))
        to_create = []
        seen_in_file = set()

        for row in rows:
            line_no = row['_row_number']
            try:
                evaluation = str(row.get('evaluation') or 'Évaluation').strip()
                valeur = parse_decimal(row.get('valeur') or row.get('note'))
                date_eval = parse_date(row.get('date_evaluation') or row.get('date') or timezone.now().date())

                if valeur is None:
                    raise ValueError("Valeur de la note manquante.")

                matiere = None
                mat_id = row.get('matiere_id')
                if mat_id is not None:
                    matiere = self.id_maps['matiere'].get(mat_id) or Matiere.objects.filter(id=mat_id).first()
                if not matiere:
                    matiere_code = str(row.get('matiere_code') or row.get('matiere') or row.get('code') or '').strip().upper()
                    if not matiere_code:
                        raise ValueError("Matière manquante.")
                    matiere = Matiere.objects.filter(code__iexact=matiere_code).first()
                    if not matiere:
                        matiere = Matiere.objects.create(code=matiere_code, libelle=matiere_code)

                inscription = None
                inscr_id = row.get('inscription_id')
                if inscr_id is not None:
                    inscription = self.id_maps['inscription'].get(inscr_id) or Inscription.objects.filter(id=inscr_id).first()
                if not inscription:
                    eleve_mat = str(row.get('eleve_matricule') or row.get('matricule') or '').strip()
                    classe_nom = str(row.get('classe_nom') or row.get('classe') or '').strip()
                    inscr_query = Inscription.objects.filter(eleve__matricule__iexact=eleve_mat)
                    if classe_nom:
                        inscr_query = inscr_query.filter(classe__nom__iexact=classe_nom)
                    inscription = inscr_query.first()
                if not inscription:
                    raise ValueError(f"Inscription introuvable (id='{inscr_id}', élève='{row.get('eleve_matricule') or ''}').")

                key = (inscription.id, matiere.id, evaluation)
                if key in existing_keys or key in seen_in_file:
                    self.stats['Note']['existing'] += 1
                else:
                    seen_in_file.add(key)
                    to_create.append(Note(
                        inscription=inscription,
                        matiere=matiere,
                        evaluation=evaluation,
                        valeur=valeur,
                        date_evaluation=date_eval,
                    ))
                    self.stats['Note']['created'] += 1
            except Exception as e:
                self.stats['Note']['errors'].append(f"Ligne {line_no} : {e}")

        if to_create:
            Note.objects.bulk_create(to_create, batch_size=500)
