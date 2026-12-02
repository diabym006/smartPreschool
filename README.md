# smartPreschool — TP1 (Partie 3) & TP2 (Partie 2)

Application Django de gestion scolaire (`smartPreschool`), importation Excel, génération de documents PDF officiels (attestations, cartes scolaires 8/page, relevés de notes mensuels avec QR code de vérification) et préparation au déploiement en production.

---

## 🚀 Fonctionnalités Implémentées

### 1. Importation Excel & Tableau de bord (TP1 - Partie 3)
- Modèles Django (`AnneeScolaire`, `Enseignant`, `Classe`, `Eleve`, `Inscription`, `Matiere`, `Note`) dans [`core/models.py`](core/models.py).
- Commande d'importation idempotente (sans doublons) :
  ```powershell
  python manage.py import_school_data smartPreschool_data.xlsx
  ```
- Tableau de bord Web d'importation sur `/` et interface desktop Tkinter (`gui_test.py`).

### 2. Administration Jazzmin & Génération PDF (TP2 - Partie 2)
- Interface d'administration modernisée avec **Django Jazzmin** sur `/admin/`.
- **Section A — Attestations d'inscription (PDF)** :
  - Bouton par ligne et action groupée (1 ou N inscriptions → 1 seul PDF multi-pages) dans la liste des inscriptions.
  - Bouton direct dans la page d'édition d'une inscription.
- **Section B — Cartes scolaires (8 par feuille A4 + QR Code)** :
  - Bouton par ligne, action groupée et bouton sur la page d'édition d'une classe.
  - Bouton sur la page d'édition d'un élève (utilise sa dernière inscription).
- **Section C — Relevés de notes mensuels (PDF + QR Code + Vérification)** :
  - Sélecteur intelligent des mois disponibles contenant des notes.
  - Tableau des notes du mois, moyenne générale, mention, signature et QR code pointant vers `/verifier-releve/<inscription_id>/<mois>/?sig=<token>`.
  - Accessible depuis la liste des classes, l'édition d'une classe et l'édition d'un élève (dernière inscription).

---

## 🧪 Tests Automatisés

```powershell
python manage.py test
```
Vérifie les contraintes de modèles, l'idempotence de l'import Excel, les vues Web, les PDF d'attestations, les cartes scolaires (8 par feuille), les relevés de notes mensuels et la vérification HMAC du QR code.

---

## Déploiement de démonstration sur Render (offre gratuite)

Le fichier [`render.yaml`](render.yaml) configure le service Django et sa base PostgreSQL. Le projet utilise aussi Gunicorn, WhiteNoise et `dj-database-url`.

1. Poussez le dépôt sur GitHub.
2. Créez un compte sur [Render](https://render.com), puis ouvrez **New → Blueprint**.
3. Connectez le dépôt `diabym006/smartPreschool` et lancez la création du Blueprint.
4. Lorsque Render le demande, définissez `DJANGO_SUPERUSER_PASSWORD` avec un mot de passe robuste et unique. Render génère automatiquement `SECRET_KEY`.
5. Une fois le déploiement terminé, ouvrez `https://<nom-du-service>.onrender.com/admin/` et connectez-vous avec l’identifiant `admin` et le mot de passe défini à l’étape 4.

Le service web gratuit se met en veille après 15 minutes sans visite et peut prendre environ une minute à redémarrer. **La base PostgreSQL gratuite expire après 30 jours et ses données sont supprimées.** Ce déploiement convient donc à une démonstration uniquement : n’y stockez pas de vrais dossiers scolaires ni de données personnelles.

Le fichier `smartPreschool_data.xlsx` est ignoré par Git et ne sera pas envoyé à Render. Si vous souhaitez des données de démonstration, utilisez un jeu de données fictif et ajoutez-le explicitement au dépôt avant le déploiement.

Sans ce fichier Excel, la commande `init_demo` crée automatiquement des données fictives (classes, élèves, matières et notes) uniquement lorsque la base ne contient encore aucune inscription.
