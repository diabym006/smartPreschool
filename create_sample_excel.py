import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from datetime import date


def create_flat_school_excel(filename="donnees_ecole.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Historique_Inscriptions"

    # Style
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

    headers = [
        "annee_scolaire", "niveau", "classe",
        "enseignant_matricule", "enseignant_nom", "enseignant_prenom", "enseignant_telephone",
        "matricule", "nom", "prenom", "date_naissance", "sexe",
        "date_inscription", "statut",
        "matiere_code", "matiere_libelle", "note", "evaluation", "date_evaluation"
    ]
    ws.append(headers)

    # Données réalistes d'école primaire
    rows = [
        # CP1
        ("2023-2024", 1, "CP1 A", "ENS001", "TRAORE", "Fatoumata", "+223 70 11 22 33",
         "ELV001", "DIARRA", "Moussa", "2017-04-12", "M", "2023-09-10", "Validé",
         "FRAN", "Français", 16.5, "Devoir 1", "2023-10-15"),
        ("2023-2024", 1, "CP1 A", "ENS001", "TRAORE", "Fatoumata", "+223 70 11 22 33",
         "ELV002", "COULIBALY", "Aminata", "2017-06-25", "F", "2023-09-11", "Validé",
         "FRAN", "Français", 18.0, "Devoir 1", "2023-10-15"),
        ("2023-2024", 1, "CP1 A", "ENS001", "TRAORE", "Fatoumata", "+223 70 11 22 33",
         "ELV003", "KONATE", "Sekou", "2017-01-08", "M", "2023-09-12", "Validé",
         "MATH", "Mathématiques", 14.0, "Devoir 1", "2023-10-16"),

        # CE1
        ("2023-2024", 3, "CE1 B", "ENS002", "SANOGO", "Oumar", "+223 76 44 55 66",
         "ELV004", "KEITA", "Mariam", "2015-09-19", "F", "2023-09-12", "Validé",
         "FRAN", "Français", 15.0, "Devoir 1", "2023-10-15"),
        ("2023-2024", 3, "CE1 B", "ENS002", "SANOGO", "Oumar", "+223 76 44 55 66",
         "ELV005", "TOURE", "Ibrahim", "2015-11-30", "M", "2023-09-14", "Validé",
         "MATH", "Mathématiques", 17.5, "Devoir 1", "2023-10-16"),

        # CM2
        ("2023-2024", 6, "CM2", "ENS003", "BAMBA", "Adama", "+223 66 77 88 99",
         "ELV006", "CISSE", "Awa", "2012-03-05", "F", "2023-09-08", "Validé",
         "MATH", "Mathématiques", 19.0, "Devoir 1", "2023-10-16"),
        ("2023-2024", 6, "CM2", "ENS003", "BAMBA", "Adama", "+223 66 77 88 99",
         "ELV007", "SISSOKO", "Cheick", "2012-07-22", "M", "2023-09-09", "Validé",
         "HIST", "Histoire-Géo", 13.5, "Devoir 1", "2023-10-18"),
        ("2023-2024", 6, "CM2", "ENS003", "BAMBA", "Adama", "+223 66 77 88 99",
         "ELV008", "SAMAKE", "Fanta", "2012-12-14", "F", "2023-09-10", "Validé",
         "SCI", "Sciences d'Observation", 16.0, "Devoir 1", "2023-10-20"),
    ]

    for r in rows:
        ws.append(r)

    # Style Header
    for col_num in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_num)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # Ajustement colonnes
    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    wb.save(filename)
    print(f"Fichier plat généré avec succès : {filename}")


def create_multi_sheet_school_excel(filename="donnees_ecole_multi.xlsx"):
    wb = openpyxl.Workbook()
    # Supprimer la feuille par défaut
    wb.remove(wb.active)

    header_fill = PatternFill(start_color="203764", end_color="203764", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

    def format_sheet(ws, headers, rows):
        ws.append(headers)
        for r in rows:
            ws.append(r)
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_num)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        for col in ws.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = col[0].column_letter
            ws.column_dimensions[col_letter].width = max(max_len + 3, 14)

    # 1. AnneesScolaires
    ws_annees = wb.create_sheet("AnneesScolaires")
    format_sheet(
        ws_annees,
        ["libelle", "date_debut", "date_fin"],
        [
            ("2023-2024", "2023-09-01", "2024-06-30"),
            ("2024-2025", "2024-09-01", "2025-06-30"),
        ]
    )

    # 2. Enseignants
    ws_ens = wb.create_sheet("Enseignants")
    format_sheet(
        ws_ens,
        ["matricule", "nom", "prenom", "telephone"],
        [
            ("ENS001", "TRAORE", "Fatoumata", "+223 70 11 22 33"),
            ("ENS002", "SANOGO", "Oumar", "+223 76 44 55 66"),
            ("ENS003", "BAMBA", "Adama", "+223 66 77 88 99"),
        ]
    )

    # 3. Classes
    ws_classes = wb.create_sheet("Classes")
    format_sheet(
        ws_classes,
        ["nom", "niveau", "annee_scolaire", "enseignant_matricule"],
        [
            ("CP1 A", 1, "2023-2024", "ENS001"),
            ("CE1 B", 3, "2023-2024", "ENS002"),
            ("CM2", 6, "2023-2024", "ENS003"),
        ]
    )

    # 4. Eleves
    ws_eleves = wb.create_sheet("Eleves")
    format_sheet(
        ws_eleves,
        ["matricule", "nom", "prenom", "date_naissance", "sexe"],
        [
            ("ELV001", "DIARRA", "Moussa", "2017-04-12", "M"),
            ("ELV002", "COULIBALY", "Aminata", "2017-06-25", "F"),
            ("ELV003", "KONATE", "Sekou", "2017-01-08", "M"),
            ("ELV004", "KEITA", "Mariam", "2015-09-19", "F"),
            ("ELV005", "TOURE", "Ibrahim", "2015-11-30", "M"),
        ]
    )

    # 5. Inscriptions
    ws_inscriptions = wb.create_sheet("Inscriptions")
    format_sheet(
        ws_inscriptions,
        ["eleve_matricule", "classe_nom", "annee_scolaire", "date_inscription", "statut"],
        [
            ("ELV001", "CP1 A", "2023-2024", "2023-09-10", "Validé"),
            ("ELV002", "CP1 A", "2023-2024", "2023-09-11", "Validé"),
            ("ELV003", "CP1 A", "2023-2024", "2023-09-12", "Validé"),
            ("ELV004", "CE1 B", "2023-2024", "2023-09-12", "Validé"),
            ("ELV005", "CE1 B", "2023-2024", "2023-09-14", "Validé"),
        ]
    )

    # 6. Matieres
    ws_matieres = wb.create_sheet("Matieres")
    format_sheet(
        ws_matieres,
        ["code", "libelle"],
        [
            ("FRAN", "Français"),
            ("MATH", "Mathématiques"),
            ("HIST", "Histoire-Géo"),
            ("SCI", "Sciences d'Observation"),
        ]
    )

    # 7. Notes
    ws_notes = wb.create_sheet("Notes")
    format_sheet(
        ws_notes,
        ["eleve_matricule", "classe_nom", "matiere_code", "valeur", "evaluation", "date_evaluation"],
        [
            ("ELV001", "CP1 A", "FRAN", 16.5, "Devoir 1", "2023-10-15"),
            ("ELV002", "CP1 A", "FRAN", 18.0, "Devoir 1", "2023-10-15"),
            ("ELV003", "CP1 A", "MATH", 14.0, "Devoir 1", "2023-10-16"),
            ("ELV004", "CE1 B", "FRAN", 15.0, "Devoir 1", "2023-10-15"),
            ("ELV005", "CE1 B", "MATH", 17.5, "Devoir 1", "2023-10-16"),
        ]
    )

    wb.save(filename)
    print(f"Fichier multi-feuilles généré avec succès : {filename}")


if __name__ == "__main__":
    create_flat_school_excel("donnees_ecole.xlsx")
    create_multi_sheet_school_excel("donnees_ecole_multi.xlsx")
