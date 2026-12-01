from django.db import models


class AnneeScolaire(models.Model):
    """
    Modèle représentant une année scolaire (ex: 2023-2024).
    Comprend une ou plusieurs classes.
    """
    libelle = models.CharField(max_length=50, unique=True, verbose_name="Libellé")
    date_debut = models.DateField(verbose_name="Date de début")
    date_fin = models.DateField(verbose_name="Date de fin")

    class Meta:
        verbose_name = "Année Scolaire"
        verbose_name_plural = "Années Scolaires"
        ordering = ['-date_debut']

    def __str__(self):
        return self.libelle


class Enseignant(models.Model):
    """
    Modèle représentant un enseignant de l'école primaire.
    Prend en charge une classe.
    """
    matricule = models.CharField(max_length=50, unique=True, verbose_name="Matricule")
    nom = models.CharField(max_length=100, verbose_name="Nom")
    prenom = models.CharField(max_length=100, verbose_name="Prénom")
    telephone = models.CharField(max_length=30, blank=True, verbose_name="Téléphone")

    class Meta:
        verbose_name = "Enseignant"
        verbose_name_plural = "Enseignants"
        ordering = ['nom', 'prenom']

    def __str__(self):
        return f"{self.prenom} {self.nom} ({self.matricule})"


class Classe(models.Model):
    """
    Modèle représentant une classe au sein d'une année scolaire.
    Exemple : CP1 A, CE2, CM2.
    """
    nom = models.CharField(max_length=50, verbose_name="Nom de la classe")
    niveau = models.IntegerField(verbose_name="Niveau")
    annee_scolaire = models.ForeignKey(
        AnneeScolaire,
        on_delete=models.CASCADE,
        related_name="classes",
        verbose_name="Année scolaire"
    )
    enseignant = models.ForeignKey(
        Enseignant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="classes",
        verbose_name="Enseignant titulaire"
    )

    class Meta:
        verbose_name = "Classe"
        verbose_name_plural = "Classes"
        unique_together = ('nom', 'annee_scolaire')
        ordering = ['niveau', 'nom']

    def __str__(self):
        return f"{self.nom} ({self.annee_scolaire.libelle})"


class Eleve(models.Model):
    """
    Modèle représentant un élève de l'école primaire.
    """
    SEXE_CHOICES = [
        ('M', 'Masculin'),
        ('F', 'Féminin'),
    ]

    matricule = models.CharField(max_length=50, unique=True, verbose_name="Matricule")
    nom = models.CharField(max_length=100, verbose_name="Nom")
    prenom = models.CharField(max_length=100, verbose_name="Prénom")
    date_naissance = models.DateField(verbose_name="Date de naissance")
    sexe = models.CharField(max_length=10, choices=SEXE_CHOICES, verbose_name="Sexe")

    class Meta:
        verbose_name = "Élève"
        verbose_name_plural = "Élèves"
        ordering = ['nom', 'prenom']

    def __str__(self):
        return f"{self.prenom} {self.nom} ({self.matricule})"


class Inscription(models.Model):
    """
    Modèle représentant l'inscription d'un élève dans une classe donnée.
    """
    eleve = models.ForeignKey(
        Eleve,
        on_delete=models.CASCADE,
        related_name="inscriptions",
        verbose_name="Élève"
    )
    classe = models.ForeignKey(
        Classe,
        on_delete=models.CASCADE,
        related_name="inscriptions",
        verbose_name="Classe"
    )
    date_inscription = models.DateField(verbose_name="Date d'inscription")
    statut = models.CharField(max_length=50, default="Inscrit", verbose_name="Statut")

    class Meta:
        verbose_name = "Inscription"
        verbose_name_plural = "Inscriptions"
        unique_together = ('eleve', 'classe')
        ordering = ['-date_inscription']

    def __str__(self):
        return f"{self.eleve} -> {self.classe} ({self.statut})"


class Matiere(models.Model):
    """
    Modèle représentant une matière enseignée (ex: MATH, FRAN).
    """
    code = models.CharField(max_length=20, unique=True, verbose_name="Code matière")
    libelle = models.CharField(max_length=100, verbose_name="Libellé de la matière")

    class Meta:
        verbose_name = "Matière"
        verbose_name_plural = "Matières"
        ordering = ['code']

    def __str__(self):
        return f"{self.code} - {self.libelle}"


class Note(models.Model):
    """
    Modèle représentant la note obtenue par un élève inscrit pour une matière donnée.
    """
    inscription = models.ForeignKey(
        Inscription,
        on_delete=models.CASCADE,
        related_name="notes",
        verbose_name="Inscription élève"
    )
    matiere = models.ForeignKey(
        Matiere,
        on_delete=models.CASCADE,
        related_name="notes",
        verbose_name="Matière"
    )
    valeur = models.DecimalField(max_digits=5, decimal_places=2, verbose_name="Note")
    evaluation = models.CharField(max_length=100, verbose_name="Évaluation")
    date_evaluation = models.DateField(verbose_name="Date de l'évaluation")

    class Meta:
        verbose_name = "Note"
        verbose_name_plural = "Notes"
        unique_together = ('inscription', 'matiere', 'evaluation')
        ordering = ['-date_evaluation', 'inscription']

    def __str__(self):
        return f"{self.inscription.eleve.nom} - {self.matiere.code}: {self.valeur} ({self.evaluation})"
