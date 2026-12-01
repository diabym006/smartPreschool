"""
====================================================================================================
TP2 - PARTIE 2 : MODULE DE GÉNÉRATION DE DOCUMENTS PDF (smartPreschool)
====================================================================================================
Ce module centralise la génération des fichiers PDF avec la bibliothèque ReportLab :
- Section A : Attestation d'inscription (unitaire ou multi-pages)
- Section B : Carte scolaire (à venir à l'étape 3)
- Section C : Relevé de notes mensuel (à venir à l'étape 4)
====================================================================================================
"""

import io
import hmac
import hashlib
from datetime import date
from decimal import Decimal
import qrcode
from django.conf import settings
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


# Informations officielles de l'établissement (réutilisées sur tous les PDF)
SCHOOL_INFO = {
    "pays": "RÉPUBLIQUE DU MALI",
    "devise": "Un Peuple - Un But - Une Foi",
    "ministere": "MINISTÈRE DE L'ÉDUCATION NATIONALE",
    "nom": "GROUPE SCOLAIRE SMARTPRESCHOOL",
    "sous_titre": "Établissement d'Enseignement Fondamental & Préscolaire",
    "adresse": "Quartier Hamdallaye ACI 2000, Bamako - Mali",
    "telephone": "(+223) 20 22 00 00 / 70 00 00 00",
    "email": "contact@smartpreschool.ml",
    "ville": "Bamako",
    "signataire_titre": "Le Directeur Général",
    "signataire_nom": "Dr H. KASSOGUE",
}


def make_qr_image_reader(data_str: str) -> ImageReader:
    """
    Génère un QR code en mémoire (sans écrire de fichier temporaire sur le disque)
    et retourne un objet ImageReader utilisable directement par ReportLab.
    """
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(data_str)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    return ImageReader(buffer)


def _draw_wrapped_line(c, x, y, text, font_name="Helvetica", font_size=12, max_width=16 * cm, line_height=18):
    """Dessine un paragraphe avec retour à la ligne automatique sur un Canvas ReportLab."""
    c.setFont(font_name, font_size)
    words = text.split()
    lines = []
    current_line = ""
    for word in words:
        test_line = f"{current_line} {word}".strip()
        if c.stringWidth(test_line, font_name, font_size) <= max_width:
            current_line = test_line
        else:
            if current_line:
                lines.append(current_line)
            current_line = word
    if current_line:
        lines.append(current_line)

    for line in lines:
        c.drawString(x, y, line)
        y -= line_height
    return y


def generate_attestation_pdf(inscriptions) -> io.BytesIO:
    """
    [SECTION A] : Génère un fichier PDF contenant une ou plusieurs attestations d'inscription.
    Chaque inscription est imprimée sur sa propre page A4 (page par page).
    Fonctionne aussi bien pour 1 inscription (A.1 / A.2) que pour N inscriptions (A.3).
    """
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    navy = colors.HexColor("#1e3a8a")
    gold = colors.HexColor("#d97706")
    slate = colors.HexColor("#475569")
    light_bg = colors.HexColor("#f8fafc")

    for inscription in inscriptions:
        eleve = inscription.eleve
        classe = inscription.classe
        annee = classe.annee_scolaire

        # ------------------------------------------------------------------
        # 1. Cadre décoratif officiel (Double bordure)
        # ------------------------------------------------------------------
        c.setStrokeColor(navy)
        c.setLineWidth(2.5)
        c.rect(1.2 * cm, 1.2 * cm, width - 2.4 * cm, height - 2.4 * cm)

        c.setStrokeColor(gold)
        c.setLineWidth(1.0)
        c.rect(1.45 * cm, 1.45 * cm, width - 2.9 * cm, height - 2.9 * cm)

        # ------------------------------------------------------------------
        # 2. En-tête administratif (Gauche : Pays / Droite : Établissement)
        # ------------------------------------------------------------------
        top_y = height - 2.5 * cm

        # Bloc gauche : Pays & Devise
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(5.3 * cm, top_y, SCHOOL_INFO["pays"])
        c.setFont("Helvetica-Oblique", 8.5)
        c.drawCentredString(5.3 * cm, top_y - 13, SCHOOL_INFO["devise"])
        c.setFont("Helvetica", 8)
        c.drawCentredString(5.3 * cm, top_y - 26, SCHOOL_INFO["ministere"])

        # Bloc droite : École
        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(width - 6.0 * cm, top_y, SCHOOL_INFO["nom"])
        c.setFillColor(slate)
        c.setFont("Helvetica", 8.5)
        c.drawCentredString(width - 6.0 * cm, top_y - 13, SCHOOL_INFO["sous_titre"])
        c.drawCentredString(width - 6.0 * cm, top_y - 25, SCHOOL_INFO["adresse"])
        c.drawCentredString(width - 6.0 * cm, top_y - 37, f"Tél : {SCHOOL_INFO['telephone']}")

        # Ligne de séparation
        c.setStrokeColor(navy)
        c.setLineWidth(1.2)
        c.line(2.0 * cm, top_y - 52, width - 2.0 * cm, top_y - 52)

        # Numéro de référence et année scolaire
        c.setFillColor(slate)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(2.2 * cm, top_y - 72, f"Réf : ATT-{annee.libelle}-{inscription.id:05d}")
        c.drawRightString(width - 2.2 * cm, top_y - 72, f"Année scolaire : {annee.libelle}")

        # ------------------------------------------------------------------
        # 3. Titre principal encadré
        # ------------------------------------------------------------------
        title_y = top_y - 115
        c.setFillColor(navy)
        c.roundRect(4.0 * cm, title_y - 10, width - 8.0 * cm, 34, 6, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 16)
        c.drawCentredString(width / 2.0, title_y + 1, "ATTESTATION D'INSCRIPTION")

        # ------------------------------------------------------------------
        # 4. Corps officiel de l'attestation
        # ------------------------------------------------------------------
        body_y = title_y - 55
        c.setFillColor(colors.black)
        intro = (
            f"Je soussigné(e), {SCHOOL_INFO['signataire_titre']} du {SCHOOL_INFO['nom']}, "
            f"atteste par la présente que l'élève identifié(e) ci-dessous est régulièrement inscrit(e) "
            f"dans notre établissement au titre de l'année scolaire {annee.libelle} :"
        )
        body_y = _draw_wrapped_line(c, 2.3 * cm, body_y, intro, font_size=11.5, max_width=width - 4.6 * cm, line_height=18)

        # Encadré fiche élève & inscription
        box_top = body_y - 15
        box_height = 6.8 * cm
        c.setFillColor(light_bg)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(1)
        c.roundRect(2.3 * cm, box_top - box_height, width - 4.6 * cm, box_height, 6, stroke=1, fill=1)

        sexe_label = eleve.get_sexe_display()
        date_naiss_str = eleve.date_naissance.strftime("%d/%m/%Y") if eleve.date_naissance else "Non renseignée"
        date_insc_str = inscription.date_inscription.strftime("%d/%m/%Y") if inscription.date_inscription else "-"
        titulaire = f"{classe.enseignant.prenom} {classe.enseignant.nom}" if classe.enseignant else "Non assigné"

        details = [
            ("Matricule élève :", eleve.matricule),
            ("Nom et Prénom(s) :", f"{eleve.nom.upper()} {eleve.prenom}"),
            ("Date de naissance :", date_naiss_str),
            ("Sexe :", sexe_label),
            ("Classe :", f"{classe.nom} (Niveau {classe.niveau})"),
            ("Année scolaire :", annee.libelle),
            ("Enseignant titulaire :", titulaire),
            ("Date d'inscription :", date_insc_str),
            ("Statut du dossier :", inscription.statut),
        ]

        row_y = box_top - 22
        for label, value in details:
            c.setFillColor(slate)
            c.setFont("Helvetica-Bold", 10.5)
            c.drawString(2.8 * cm, row_y, label)
            c.setFillColor(colors.black)
            c.setFont("Helvetica", 10.5)
            c.drawString(7.8 * cm, row_y, str(value))
            row_y -= 20

        # Formule de clôture
        closing_y = box_top - box_height - 32
        c.setFillColor(colors.black)
        closing_text = (
            "La présente attestation est délivrée à l'intéressé(e) pour servir et valoir ce que de droit."
        )
        _draw_wrapped_line(c, 2.3 * cm, closing_y, closing_text, font_size=11.5, max_width=width - 4.6 * cm)

        # ------------------------------------------------------------------
        # 5. Pied de page : QR code de vérification + Date & Signature
        # ------------------------------------------------------------------
        footer_y = 3.2 * cm

        # QR code en bas à gauche
        qr_payload = (
            f"ATTESTATION|{SCHOOL_INFO['nom']}|"
            f"REF:ATT-{annee.libelle}-{inscription.id:05d}|"
            f"MAT:{eleve.matricule}|NOM:{eleve.nom} {eleve.prenom}|"
            f"CLASSE:{classe.nom}|ANNEE:{annee.libelle}|STATUT:{inscription.statut}"
        )
        qr_img = make_qr_image_reader(qr_payload)
        c.drawImage(qr_img, 2.3 * cm, footer_y, width=2.8 * cm, height=2.8 * cm)
        c.setFillColor(slate)
        c.setFont("Helvetica", 7.5)
        c.drawCentredString(3.7 * cm, footer_y - 10, "Code de contrôle")

        # Date & Signature en bas à droite
        today_str = date.today().strftime("%d/%m/%Y")
        sig_x = width - 5.2 * cm
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 10.5)
        c.drawCentredString(sig_x, footer_y + 2.5 * cm, f"Fait à {SCHOOL_INFO['ville']}, le {today_str}")
        c.setFont("Helvetica-Bold", 10.5)
        c.drawCentredString(sig_x, footer_y + 1.9 * cm, SCHOOL_INFO["signataire_titre"])

        # Ligne de signature manuscrite stylisée
        c.setStrokeColor(navy)
        c.setLineWidth(0.8)
        c.line(sig_x - 2.3 * cm, footer_y + 0.7 * cm, sig_x + 2.3 * cm, footer_y + 0.7 * cm)
        c.setFillColor(navy)
        c.setFont("Helvetica-BoldOblique", 10)
        c.drawCentredString(sig_x, footer_y + 0.25 * cm, SCHOOL_INFO["signataire_nom"])

        # Bas de page discret
        c.setFillColor(slate)
        c.setFont("Helvetica", 8)
        c.drawCentredString(width / 2.0, 1.7 * cm, f"{SCHOOL_INFO['nom']} • {SCHOOL_INFO['email']}")

        # Termine la page courante (permet d'enchaîner 1 attestation par page en mode groupé)
        c.showPage()

    c.save()
    buffer.seek(0)
    return buffer


def generate_cartes_scolaires_pdf(inscriptions) -> io.BytesIO:
    """
    [SECTION B] : Génère un fichier PDF contenant les cartes scolaires des élèves inscrits,
    disposées à raison de 8 cartes par feuille A4 (grille 2 colonnes x 4 lignes).
    Chaque carte intègre les informations de l'école, de l'élève, sa classe et un QR code.
    """
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    navy = colors.HexColor("#1e3a8a")
    sky = colors.HexColor("#0284c7")
    gold = colors.HexColor("#f59e0b")
    slate = colors.HexColor("#475569")
    card_bg = colors.HexColor("#f8fafc")

    # Paramètres de la grille 2x4 (8 cartes par page A4)
    margin_x = 1.0 * cm
    margin_y = 1.0 * cm
    gap_x = 0.6 * cm
    gap_y = 0.45 * cm

    card_w = (width - 2 * margin_x - gap_x) / 2.0      # ~9.2 cm
    card_h = (height - 2 * margin_y - 3 * gap_y) / 4.0  # ~6.59 cm

    for idx, inscription in enumerate(inscriptions):
        pos_in_page = idx % 8
        # Nouvelle page A4 toutes les 8 cartes
        if idx > 0 and pos_in_page == 0:
            c.showPage()

        col = pos_in_page % 2       # 0 (gauche) ou 1 (droite)
        row = pos_in_page // 2      # 0 (haut) à 3 (bas)

        # Coin inférieur gauche de la carte courante
        x = margin_x + col * (card_w + gap_x)
        y = height - margin_y - (row + 1) * card_h - row * gap_y

        eleve = inscription.eleve
        classe = inscription.classe
        annee = classe.annee_scolaire

        # 1. Fond et bordure de la carte
        c.setFillColor(card_bg)
        c.setStrokeColor(navy)
        c.setLineWidth(1.2)
        c.roundRect(x, y, card_w, card_h, 6, stroke=1, fill=1)

        # Trait de découpe léger en pointillés autour de la carte
        c.saveState()
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.5)
        c.setDash(3, 3)
        c.rect(x - 0.1 * cm, y - 0.1 * cm, card_w + 0.2 * cm, card_h + 0.2 * cm)
        c.restoreState()

        # 2. Bandeau d'en-tête (Informations de l'école)
        header_h = 1.45 * cm
        c.setFillColor(navy)
        c.roundRect(x, y + card_h - header_h, card_w, header_h, 6, stroke=0, fill=1)
        # Recouvre les coins arrondis inférieurs du bandeau pour un bord droit net
        c.rect(x, y + card_h - header_h, card_w, 0.35 * cm, stroke=0, fill=1)

        # Liseré doré sous le bandeau
        c.setFillColor(gold)
        c.rect(x, y + card_h - header_h - 0.08 * cm, card_w, 0.08 * cm, stroke=0, fill=1)

        # Textes de l'école dans l'en-tête
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawCentredString(x + card_w / 2.0, y + card_h - 0.45 * cm, SCHOOL_INFO["nom"])
        c.setFont("Helvetica", 6.5)
        c.drawCentredString(x + card_w / 2.0, y + card_h - 0.80 * cm, f"{SCHOOL_INFO['adresse']} • Tél: {SCHOOL_INFO['telephone']}")

        # Sous-titre "CARTE SCOLAIRE" + Année
        c.setFillColor(colors.HexColor("#fde68a"))
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(x + card_w / 2.0, y + card_h - 1.22 * cm, f"CARTE D'IDENTITÉ SCOLAIRE • {annee.libelle}")

        # 3. Zone d'identité élève (à gauche)
        content_top = y + card_h - header_h - 0.42 * cm

        # Badge initiales / emplacement photo stylisé
        photo_w, photo_h = 1.65 * cm, 1.95 * cm
        photo_x = x + 0.35 * cm
        photo_y = content_top - photo_h + 0.15 * cm
        c.setFillColor(colors.HexColor("#e2e8f0"))
        c.setStrokeColor(sky)
        c.setLineWidth(0.8)
        c.roundRect(photo_x, photo_y, photo_w, photo_h, 4, stroke=1, fill=1)

        initiales = f"{(eleve.prenom[:1] or '').upper()}{(eleve.nom[:1] or '').upper()}"
        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(photo_x + photo_w / 2.0, photo_y + photo_h / 2.0 - 0.1 * cm, initiales)
        c.setFillColor(slate)
        c.setFont("Helvetica", 5.5)
        c.drawCentredString(photo_x + photo_w / 2.0, photo_y + 0.18 * cm, eleve.matricule)

        # Informations textuelles de l'élève à droite de la photo
        info_x = photo_x + photo_w + 0.28 * cm
        cur_y = content_top

        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 8.5)
        full_name = f"{eleve.nom.upper()} {eleve.prenom}"
        # Tronque proprement si nom très long pour ne pas chevaucher le QR code
        if len(full_name) > 22:
            full_name = full_name[:21] + "…"
        c.drawString(info_x, cur_y, full_name)

        cur_y -= 0.42 * cm
        date_naiss = eleve.date_naissance.strftime("%d/%m/%Y") if eleve.date_naissance else "-"
        sexe_lbl = "Masculin" if eleve.sexe == "M" else "Féminin"

        lines_info = [
            ("Matricule :", eleve.matricule),
            ("Né(e) le :", date_naiss),
            ("Sexe :", sexe_lbl),
            ("Classe :", classe.nom),
        ]
        for lbl, val in lines_info:
            c.setFillColor(slate)
            c.setFont("Helvetica-Bold", 7)
            c.drawString(info_x, cur_y, lbl)
            c.setFillColor(colors.black)
            c.setFont("Helvetica", 7)
            c.drawString(info_x + 1.45 * cm, cur_y, str(val)[:18])
            cur_y -= 0.38 * cm

        # 4. QR Code (à droite de la carte)
        qr_size = 2.05 * cm
        qr_x = x + card_w - qr_size - 0.32 * cm
        qr_y = y + 0.85 * cm
        qr_payload = (
            f"CARTE_SCOLAIRE|{SCHOOL_INFO['nom']}|"
            f"MAT:{eleve.matricule}|NOM:{eleve.nom} {eleve.prenom}|"
            f"NE:{date_naiss}|CLASSE:{classe.nom}|ANNEE:{annee.libelle}"
        )
        qr_img = make_qr_image_reader(qr_payload)
        c.drawImage(qr_img, qr_x, qr_y, width=qr_size, height=qr_size)

        # 5. Pied de carte (Signature / Validité)
        c.setStrokeColor(colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.5)
        c.line(x + 0.3 * cm, y + 0.62 * cm, x + card_w - 0.3 * cm, y + 0.62 * cm)

        c.setFillColor(slate)
        c.setFont("Helvetica-Oblique", 6.2)
        c.drawString(x + 0.35 * cm, y + 0.28 * cm, f"Valable pour l'année scolaire {annee.libelle}")
        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 6.5)
        c.drawRightString(x + card_w - 0.35 * cm, y + 0.28 * cm, f"{SCHOOL_INFO['signataire_titre']} : {SCHOOL_INFO['signataire_nom']}")

    c.save()
    buffer.seek(0)
    return buffer


# ==================================================================================================
# SECTION C : RELEVÉ DE NOTES MENSUEL + VÉRIFICATION D'AUTHENTICITÉ
# ==================================================================================================

MOIS_FR = {
    1: "Janvier", 2: "Février", 3: "Mars", 4: "Avril",
    5: "Mai", 6: "Juin", 7: "Juillet", 8: "Août",
    9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Décembre",
}


def format_mois_fr(year: int, month: int) -> str:
    """Retourne le nom du mois en français suivi de l'année (ex: 'Décembre 2025')."""
    return f"{MOIS_FR.get(month, str(month))} {year}"


def get_mention(moyenne: Decimal) -> str:
    """Calcule la mention officielle correspondant à une moyenne sur 20."""
    if moyenne is None:
        return "Non évalué"
    val = float(moyenne)
    if val >= 16.0:
        return "Très Bien"
    if val >= 14.0:
        return "Bien"
    if val >= 12.0:
        return "Assez Bien"
    if val >= 10.0:
        return "Passable"
    return "Insuffisant"


def get_appreciation(note_val: Decimal) -> str:
    """Appréciation courte pour une matière individuelle."""
    val = float(note_val)
    if val >= 16.0:
        return "Excellent"
    if val >= 14.0:
        return "Très bien"
    if val >= 12.0:
        return "Assez bien"
    if val >= 10.0:
        return "Passable"
    return "À améliorer"


def compute_releve_signature(inscription_id: int, mois_str: str) -> str:
    """
    Calcule une signature cryptographique HMAC-SHA256 (16 caractères hexadécimaux)
    pour authentifier le lien de vérification contenu dans le QR code du relevé.
    """
    msg = f"releve:{inscription_id}:{mois_str}".encode("utf-8")
    key = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()[:16]


def generate_releves_notes_pdf(inscriptions, year: int, month: int, build_verify_url=None) -> io.BytesIO:
    """
    [SECTION C] : Génère un fichier PDF contenant le relevé de notes d'un mois donné
    pour une ou plusieurs inscriptions (1 relevé complet par page A4).
    """
    from core.models import Note

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    navy = colors.HexColor("#1e3a8a")
    gold = colors.HexColor("#d97706")
    slate = colors.HexColor("#475569")
    light_bg = colors.HexColor("#f8fafc")
    border_col = colors.HexColor("#cbd5e1")
    emerald = colors.HexColor("#047857")
    red_col = colors.HexColor("#b91c1c")

    mois_str = f"{year:04d}-{month:02d}"
    mois_label = format_mois_fr(year, month)

    for inscription in inscriptions:
        eleve = inscription.eleve
        classe = inscription.classe
        annee = classe.annee_scolaire

        # Récupération des notes du mois concerné pour cette inscription
        notes_qs = (
            Note.objects
            .filter(
                inscription=inscription,
                date_evaluation__year=year,
                date_evaluation__month=month,
            )
            .select_related('matiere')
            .order_by('matiere__code', 'date_evaluation')
        )
        notes_list = list(notes_qs)

        # 1. Bordure extérieure élégante
        c.setStrokeColor(navy)
        c.setLineWidth(2.0)
        c.rect(1.2 * cm, 1.2 * cm, width - 2.4 * cm, height - 2.4 * cm)

        # 2. En-tête établissement
        top_y = height - 2.2 * cm
        c.setFillColor(colors.black)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawCentredString(5.2 * cm, top_y, SCHOOL_INFO["pays"])
        c.setFont("Helvetica-Oblique", 8)
        c.drawCentredString(5.2 * cm, top_y - 12, SCHOOL_INFO["devise"])
        c.setFont("Helvetica", 7.5)
        c.drawCentredString(5.2 * cm, top_y - 23, SCHOOL_INFO["ministere"])

        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 10.5)
        c.drawCentredString(width - 5.8 * cm, top_y, SCHOOL_INFO["nom"])
        c.setFillColor(slate)
        c.setFont("Helvetica", 8)
        c.drawCentredString(width - 5.8 * cm, top_y - 12, SCHOOL_INFO["sous_titre"])
        c.drawCentredString(width - 5.8 * cm, top_y - 23, SCHOOL_INFO["adresse"])
        c.drawCentredString(width - 5.8 * cm, top_y - 34, f"Tél : {SCHOOL_INFO['telephone']}")

        c.setStrokeColor(navy)
        c.setLineWidth(1.2)
        c.line(1.8 * cm, top_y - 45, width - 1.8 * cm, top_y - 45)

        # 3. Bannière titre avec le mois concerné
        title_y = top_y - 78
        c.setFillColor(navy)
        c.roundRect(2.2 * cm, title_y - 8, width - 4.4 * cm, 28, 5, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 13.5)
        c.drawCentredString(width / 2.0, title_y + 1, f"RELEVÉ DE NOTES — {mois_label.upper()}")

        # 4. Informations de l'élève & scolarité
        info_top = title_y - 24
        info_h = 2.8 * cm
        c.setFillColor(light_bg)
        c.setStrokeColor(border_col)
        c.setLineWidth(0.8)
        c.roundRect(1.8 * cm, info_top - info_h, width - 3.6 * cm, info_h, 5, stroke=1, fill=1)

        date_naiss_str = eleve.date_naissance.strftime("%d/%m/%Y") if eleve.date_naissance else "-"
        titulaire = f"{classe.enseignant.prenom} {classe.enseignant.nom}" if classe.enseignant else "Non assigné"

        # Colonne gauche de la fiche élève
        c.setFont("Helvetica-Bold", 9.5)
        c.setFillColor(slate)
        c.drawString(2.2 * cm, info_top - 18, "Élève :")
        c.drawString(2.2 * cm, info_top - 36, "Matricule :")
        c.drawString(2.2 * cm, info_top - 54, "Né(e) le :")
        c.drawString(2.2 * cm, info_top - 72, "Sexe :")

        c.setFont("Helvetica-Bold", 9.5)
        c.setFillColor(colors.black)
        c.drawString(4.6 * cm, info_top - 18, f"{eleve.nom.upper()} {eleve.prenom}")
        c.setFont("Helvetica", 9.5)
        c.drawString(4.6 * cm, info_top - 36, eleve.matricule)
        c.drawString(4.6 * cm, info_top - 54, date_naiss_str)
        c.drawString(4.6 * cm, info_top - 72, eleve.get_sexe_display())

        # Colonne droite de la fiche élève
        right_lbl_x = 11.2 * cm
        right_val_x = 14.3 * cm
        c.setFont("Helvetica-Bold", 9.5)
        c.setFillColor(slate)
        c.drawString(right_lbl_x, info_top - 18, "Classe :")
        c.drawString(right_lbl_x, info_top - 36, "Année scolaire :")
        c.drawString(right_lbl_x, info_top - 54, "Mois concerné :")
        c.drawString(right_lbl_x, info_top - 72, "Titulaire :")

        c.setFont("Helvetica", 9.5)
        c.setFillColor(colors.black)
        c.drawString(right_val_x, info_top - 18, classe.nom)
        c.drawString(right_val_x, info_top - 36, annee.libelle)
        c.setFont("Helvetica-Bold", 9.5)
        c.setFillColor(navy)
        c.drawString(right_val_x, info_top - 54, mois_label)
        c.setFont("Helvetica", 9.5)
        c.setFillColor(colors.black)
        c.drawString(right_val_x, info_top - 72, titulaire[:24])

        # 5. Tableau des matières et notes associées
        table_top = info_top - info_h - 18
        col_x = [1.8 * cm, 3.6 * cm, 9.4 * cm, 12.8 * cm, 15.2 * cm, 17.4 * cm]
        table_w = width - 3.6 * cm
        row_h = 0.72 * cm

        # En-tête du tableau
        c.setFillColor(navy)
        c.rect(1.8 * cm, table_top - row_h, table_w, row_h, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 9)
        c.drawString(col_x[0] + 5, table_top - 14, "Code")
        c.drawString(col_x[1] + 5, table_top - 14, "Matière")
        c.drawString(col_x[2] + 5, table_top - 14, "Évaluation")
        c.drawString(col_x[3] + 5, table_top - 14, "Date")
        c.drawCentredString((col_x[4] + col_x[5]) / 2.0, table_top - 14, "Note / 20")
        c.drawString(col_x[5] + 4, table_top - 14, "Appréciation")

        cur_y = table_top - row_h
        if notes_list:
            total_notes = Decimal("0")
            for idx_n, note in enumerate(notes_list):
                cur_y -= row_h
                bg = colors.white if idx_n % 2 == 0 else light_bg
                c.setFillColor(bg)
                c.setStrokeColor(border_col)
                c.setLineWidth(0.5)
                c.rect(1.8 * cm, cur_y, table_w, row_h, stroke=1, fill=1)

                c.setFillColor(slate)
                c.setFont("Helvetica-Bold", 8.5)
                c.drawString(col_x[0] + 5, cur_y + 6, note.matiere.code)

                c.setFillColor(colors.black)
                c.setFont("Helvetica", 9)
                c.drawString(col_x[1] + 5, cur_y + 6, note.matiere.libelle[:28])
                c.drawString(col_x[2] + 5, cur_y + 6, note.evaluation[:18])
                c.drawString(col_x[3] + 5, cur_y + 6, note.date_evaluation.strftime("%d/%m/%Y"))

                note_color = emerald if float(note.valeur) >= 10.0 else red_col
                c.setFillColor(note_color)
                c.setFont("Helvetica-Bold", 9.5)
                c.drawCentredString((col_x[4] + col_x[5]) / 2.0, cur_y + 6, f"{note.valeur:.2f}")

                c.setFillColor(slate)
                c.setFont("Helvetica-Oblique", 8.5)
                c.drawString(col_x[5] + 4, cur_y + 6, get_appreciation(note.valeur))

                total_notes += note.valeur

            moyenne = (total_notes / Decimal(len(notes_list))).quantize(Decimal("0.01"))
            mention = get_mention(moyenne)
        else:
            cur_y -= 1.4 * cm
            c.setFillColor(light_bg)
            c.setStrokeColor(border_col)
            c.rect(1.8 * cm, cur_y, table_w, 1.4 * cm, stroke=1, fill=1)
            c.setFillColor(slate)
            c.setFont("Helvetica-Oblique", 10)
            c.drawCentredString(width / 2.0, cur_y + 0.55 * cm, f"Aucune note enregistrée pour le mois de {mois_label}.")
            moyenne = None
            mention = "Non évalué"

        # 6. Encadré Synthèse : Moyenne & Mention
        summary_y = cur_y - 1.55 * cm
        c.setFillColor(colors.HexColor("#eff6ff"))
        c.setStrokeColor(navy)
        c.setLineWidth(1.2)
        c.roundRect(1.8 * cm, summary_y, table_w, 1.2 * cm, 5, stroke=1, fill=1)

        moy_text = f"{moyenne:.2f} / 20" if moyenne is not None else "N/A"
        c.setFillColor(navy)
        c.setFont("Helvetica-Bold", 11.5)
        c.drawString(2.3 * cm, summary_y + 0.42 * cm, f"MOYENNE GÉNÉRALE :  {moy_text}")

        c.setFillColor(gold if moyenne is not None and float(moyenne) >= 10 else red_col)
        c.setFont("Helvetica-Bold", 11.5)
        c.drawRightString(width - 2.3 * cm, summary_y + 0.42 * cm, f"MENTION :  {mention.upper()}")

        # 7. Pied de page : QR code de vérification (lien d'authenticité) + Signature autorité
        footer_y = 2.6 * cm
        sig_token = compute_releve_signature(inscription.id, mois_str)
        if build_verify_url:
            verify_url = build_verify_url(inscription.id, mois_str, sig_token)
        else:
            verify_url = f"/verifier-releve/{inscription.id}/{mois_str}/?sig={sig_token}"

        qr_img = make_qr_image_reader(verify_url)
        c.drawImage(qr_img, 2.0 * cm, footer_y, width=2.8 * cm, height=2.8 * cm)
        c.setFillColor(slate)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawString(5.1 * cm, footer_y + 2.2 * cm, "Vérification d'authenticité :")
        c.setFont("Helvetica", 7.2)
        c.drawString(5.1 * cm, footer_y + 1.65 * cm, "Scannez ce code QR pour consulter et")
        c.drawString(5.1 * cm, footer_y + 1.2 * cm, "vérifier l'authenticité du relevé en ligne.")
        c.setFont("Helvetica-Oblique", 6.8)
        c.drawString(5.1 * cm, footer_y + 0.55 * cm, f"Code de signature : {sig_token.upper()}")

        # Autorité signataire (droite)
        sig_x = width - 5.0 * cm
        today_str = date.today().strftime("%d/%m/%Y")
        c.setFillColor(colors.black)
        c.setFont("Helvetica", 9.5)
        c.drawCentredString(sig_x, footer_y + 2.4 * cm, f"Fait à {SCHOOL_INFO['ville']}, le {today_str}")
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(sig_x, footer_y + 1.8 * cm, SCHOOL_INFO["signataire_titre"])

        c.setStrokeColor(navy)
        c.setLineWidth(0.8)
        c.line(sig_x - 2.2 * cm, footer_y + 0.75 * cm, sig_x + 2.2 * cm, footer_y + 0.75 * cm)
        c.setFillColor(navy)
        c.setFont("Helvetica-BoldOblique", 10)
        c.drawCentredString(sig_x, footer_y + 0.3 * cm, SCHOOL_INFO["signataire_nom"])

        # Bas de page discret
        c.setFillColor(slate)
        c.setFont("Helvetica", 7.5)
        c.drawCentredString(width / 2.0, 1.55 * cm, f"{SCHOOL_INFO['nom']} • {SCHOOL_INFO['email']} • Document officiel")

        c.showPage()

    c.save()
    buffer.seek(0)
    return buffer
