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

## 🌐 Déploiement Chez un Hébergeur Gratuit (TP2 - Section D)

Le projet est déjà configuré pour la production :
- [`requirements.txt`](requirements.txt) : dépendances (`gunicorn`, `whitenoise`, `dj-database-url`, `psycopg2-binary`, `reportlab`, `django-jazzmin`, etc.).
- [`Procfile`](Procfile) : commande WSGI `gunicorn`.
- [`build.sh`](build.sh) : collecte des fichiers statiques, migrations et initialisation automatique des données (`init_demo`).
- [`smartPreschool/settings.py`](smartPreschool/settings.py) : prise en charge des variables d'environnement (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL`) et `WhiteNoiseMiddleware`.

### Option 1 : Déploiement sur **Render.com** (Gratuit, recommandé)
1. Poussez ce dossier sur un dépôt **GitHub**.
2. Créez un compte sur [render.com](https://render.com) → **New +** → **Web Service** et connectez votre dépôt GitHub.
3. Renseignez :
   - **Runtime** : `Python 3`
   - **Build Command** : `./build.sh` *(ou `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate && python manage.py init_demo`)*
   - **Start Command** : `gunicorn smartPreschool.wsgi:application --bind 0.0.0.0:$PORT`
4. Ajoutez les **Environment Variables** dans Render :
   - `SECRET_KEY` : une chaîne secrète aléatoire longue
   - `DEBUG` : `False`
   - `DJANGO_SUPERUSER_PASSWORD` : mot de passe fort pour le compte administrateur initial
5. Cliquez sur **Create Web Service** → votre site sera accessible sur `https://<votre-app>.onrender.com/admin/` !

### Option 2 : Déploiement sur **PythonAnywhere** (Gratuit)
1. Créez un compte gratuit sur [pythonanywhere.com](https://www.pythonanywhere.com).
2. Envoyez le projet (via Git ou onglet *Files*) dans `/home/<user>/smartPreschool`.
3. Dans une console Bash PythonAnywhere :
   ```bash
   mkvirtualenv --python=/usr/bin/python3.11 venv
   pip install -r requirements.txt
   python manage.py collectstatic --noinput
   python manage.py migrate
   export DJANGO_SUPERUSER_PASSWORD='votre-mot-de-passe-fort'
   python manage.py init_demo
   ```
4. Dans l'onglet **Web** → *Add a new web app* → *Manual configuration*, pointez le *Virtualenv* vers `/home/<user>/.virtualenvs/venv`, configurez le fichier WSGI et ajoutez la variable `DEBUG=False` et `ALLOW_ANY_HOST=True` (ou `ALLOWED_HOSTS=<user>.pythonanywhere.com`).
