"""
smartPreschool - Interface Graphique Desktop (Tkinter) de Test d'Importation Excel
Permet de tester l'importation de fichiers .xlsx, d'observer le rapport d'intégrité,
de vérifier l'absence de doublons et de visualiser directement les données en base.
"""

import os
import sys
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# Initialisation de l'environnement Django
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'smartPreschool.settings')

import django
django.setup()

from core.importer import SchoolDataImporter
from core.models import (
    AnneeScolaire,
    Enseignant,
    Classe,
    Eleve,
    Inscription,
    Matiere,
    Note,
)


class SchoolTestApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("smartPreschool - Interface de Test d'Importation Excel")
        self.geometry("980x680")
        self.minsize(850, 550)

        # Style
        self.style = ttk.Style(self)
        self.style.theme_use('clam')
        self.configure(bg="#f1f5f9")

        # Variables
        self.file_path_var = tk.StringVar(value=str(BASE_DIR / "donnees_ecole.xlsx"))
        self.dry_run_var = tk.BooleanVar(value=False)

        self._create_widgets()
        self.refresh_all_tables()

    def _create_widgets(self):
        # 1. En-tête
        header_frame = tk.Frame(self, bg="#1e3a8a", height=60)
        header_frame.pack(fill=tk.X, side=tk.TOP)

        title_lbl = tk.Label(
            header_frame,
            text="🎓 smartPreschool - Module de Test d'Importation Excel",
            font=("Segoe UI", 15, "bold"),
            fg="white",
            bg="#1e3a8a",
            padx=15,
            pady=12,
        )
        title_lbl.pack(side=tk.LEFT)

        # 2. Zone de Contrôle / Fichier
        ctrl_card = tk.LabelFrame(
            self,
            text="Sélection du fichier Excel à tester",
            font=("Segoe UI", 10, "bold"),
            bg="#ffffff",
            fg="#1e3a8a",
            padx=15,
            pady=12,
        )
        ctrl_card.pack(fill=tk.X, padx=15, pady=10)

        # Ligne 1 : Chemin + Parcourir
        row1 = tk.Frame(ctrl_card, bg="#ffffff")
        row1.pack(fill=tk.X, pady=4)

        tk.Label(row1, text="Fichier Excel :", font=("Segoe UI", 9, "bold"), bg="#ffffff").pack(side=tk.LEFT, padx=(0, 8))
        entry_file = ttk.Entry(row1, textvariable=self.file_path_var, font=("Segoe UI", 9))
        entry_file.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))

        btn_browse = ttk.Button(row1, text="📁 Parcourir...", command=self.browse_file)
        btn_browse.pack(side=tk.LEFT)

        # Ligne 2 : Fichiers exemples rapides
        row2 = tk.Frame(ctrl_card, bg="#ffffff")
        row2.pack(fill=tk.X, pady=6)

        tk.Label(row2, text="Exemples prêts :", font=("Segoe UI", 8, "italic"), bg="#ffffff", fg="#64748b").pack(side=tk.LEFT, padx=(0, 8))
        btn_sample_flat = ttk.Button(row2, text="📄 donnees_ecole.xlsx (Plat)", command=lambda: self.load_sample("donnees_ecole.xlsx"))
        btn_sample_flat.pack(side=tk.LEFT, padx=3)

        btn_sample_multi = ttk.Button(row2, text="📑 donnees_ecole_multi.xlsx (Multi)", command=lambda: self.load_sample("donnees_ecole_multi.xlsx"))
        btn_sample_multi.pack(side=tk.LEFT, padx=3)

        # Ligne 3 : Options et Boutons d'Action
        row3 = tk.Frame(ctrl_card, bg="#ffffff")
        row3.pack(fill=tk.X, pady=(8, 2))

        chk_dry_run = ttk.Checkbutton(row3, text="Mode Simulation (Dry-Run sans écriture)", variable=self.dry_run_var)
        chk_dry_run.pack(side=tk.LEFT, padx=(0, 15))

        btn_run = tk.Button(
            row3,
            text="▶ Lancer l'Importation",
            font=("Segoe UI", 10, "bold"),
            bg="#2563eb",
            fg="white",
            activebackground="#1d4ed8",
            activeforeground="white",
            relief=tk.FLAT,
            padx=14,
            pady=4,
            cursor="hand2",
            command=self.run_import,
        )
        btn_run.pack(side=tk.LEFT, padx=5)

        btn_refresh = ttk.Button(row3, text="🔄 Actualiser les vues", command=self.refresh_all_tables)
        btn_refresh.pack(side=tk.LEFT, padx=5)

        btn_reset = tk.Button(
            row3,
            text="🗑 Vider la BD",
            font=("Segoe UI", 9),
            bg="#fee2e2",
            fg="#b91c1c",
            activebackground="#fecaca",
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.reset_db,
        )
        btn_reset.pack(side=tk.RIGHT)

        # 3. Zone Centrale avec Onglets
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 10))

        # Onglet 1 : Rapport d'Intégrité
        self.tab_report = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_report, text="📊 Rapport d'Intégrité")
        self._build_report_tab()

        # Onglet 2 : Journal / Logs
        self.tab_logs = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_logs, text="📜 Journal & Erreurs")
        self._build_logs_tab()

        # Onglet 3 : Élèves
        self.tab_eleves = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_eleves, text="🎒 Élèves")
        self._build_table_tab(
            self.tab_eleves,
            columns=("ID", "Matricule", "Nom", "Prénom", "Date Naissance", "Sexe"),
            attr_name="tree_eleves"
        )

        # Onglet 4 : Classes
        self.tab_classes = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_classes, text="🏫 Classes")
        self._build_table_tab(
            self.tab_classes,
            columns=("ID", "Nom", "Niveau", "Année Scolaire", "Enseignant"),
            attr_name="tree_classes"
        )

        # Onglet 5 : Inscriptions
        self.tab_inscriptions = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_inscriptions, text="📝 Inscriptions")
        self._build_table_tab(
            self.tab_inscriptions,
            columns=("ID", "Élève", "Classe", "Date Inscription", "Statut"),
            attr_name="tree_inscriptions"
        )

        # Onglet 6 : Notes
        self.tab_notes = ttk.Frame(self.notebook)
        self.notebook.add(self.tab_notes, text="⭐ Notes")
        self._build_table_tab(
            self.tab_notes,
            columns=("ID", "Élève", "Matière", "Évaluation", "Note /20", "Date"),
            attr_name="tree_notes"
        )

        # 4. Barre de statut inférieure
        self.status_bar = tk.Label(
            self,
            text="Prêt. Choisissez un fichier Excel et cliquez sur 'Lancer l'Importation'.",
            font=("Segoe UI", 9),
            bg="#e2e8f0",
            anchor=tk.W,
            padx=12,
            pady=5,
        )
        self.status_bar.pack(fill=tk.X, side=tk.BOTTOM)

    def _build_report_tab(self):
        container = tk.Frame(self.tab_report, bg="#ffffff", padx=10, pady=10)
        container.pack(fill=tk.BOTH, expand=True)

        self.lbl_report_summary = tk.Label(
            container,
            text="Exécutez un import pour afficher le tableau comparatif d'intégrité.",
            font=("Segoe UI", 10, "bold"),
            bg="#ffffff",
            fg="#1e3a8a",
            anchor=tk.W,
        )
        self.lbl_report_summary.pack(fill=tk.X, pady=(0, 8))

        columns = ("Modèle", "Détecté Excel", "Créés (Nouveaux)", "Existants (Doublons évités)", "Erreurs", "Total BD")
        self.tree_report = ttk.Treeview(container, columns=columns, show="headings", height=8)
        for col in columns:
            self.tree_report.heading(col, text=col)
            self.tree_report.column(col, anchor=tk.CENTER, width=130)
        self.tree_report.column("Modèle", anchor=tk.W, width=140)
        self.tree_report.pack(fill=tk.BOTH, expand=True)

    def _build_logs_tab(self):
        container = tk.Frame(self.tab_logs, bg="#ffffff")
        container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self.txt_logs = tk.Text(container, wrap=tk.WORD, font=("Consolas", 9), bg="#0f172a", fg="#f8fafc")
        scroll = ttk.Scrollbar(container, orient=tk.VERTICAL, command=self.txt_logs.yview)
        self.txt_logs.configure(yscrollcommand=scroll.set)

        self.txt_logs.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_table_tab(self, parent, columns, attr_name):
        container = tk.Frame(parent, bg="#ffffff")
        container.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        tree = ttk.Treeview(container, columns=columns, show="headings")
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, anchor=tk.CENTER, width=120)
        tree.column(columns[0], width=50)

        scroll_y = ttk.Scrollbar(container, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=scroll_y.set)

        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_y.pack(side=tk.RIGHT, fill=tk.Y)
        setattr(self, attr_name, tree)

    def log(self, message, level="info"):
        self.txt_logs.insert(tk.END, f"[{level.upper()}] {message}\n")
        self.txt_logs.see(tk.END)

    def browse_file(self):
        f = filedialog.askopenfilename(
            title="Sélectionner un fichier Excel",
            filetypes=[("Fichiers Excel", "*.xlsx;*.xlsm"), ("Tous les fichiers", "*.*")],
            initialdir=str(BASE_DIR),
        )
        if f:
            self.file_path_var.set(f)

    def load_sample(self, name):
        p = BASE_DIR / name
        if p.exists():
            self.file_path_var.set(str(p))
            self.status_bar.config(text=f"Fichier exemple chargé : {name}")
        else:
            messagebox.showwarning("Fichier introuvable", f"Le fichier '{name}' n'a pas été trouvé.")

    def run_import(self):
        path_str = self.file_path_var.get().strip()
        if not path_str or not os.path.exists(path_str):
            messagebox.showerror("Erreur", "Le fichier spécifié est introuvable.")
            return

        dry_run = self.dry_run_var.get()
        self.txt_logs.delete("1.0", tk.END)
        self.log(f"Démarrage de l'importation : {path_str}")
        if dry_run:
            self.log("MODE SIMULATION ACTIF (aucune écriture en base).", level="warning")

        importer = SchoolDataImporter(log_callback=lambda msg, lvl='info': self.log(msg, lvl))

        try:
            result = importer.import_file(path_str, dry_run=dry_run)
            self._display_report(result)
            self.refresh_all_tables()

            total_err = result['total_errors']
            if total_err == 0:
                msg = f"Importation réussie{' (Simulation)' if dry_run else ''} sans aucune erreur !"
                self.status_bar.config(text=f"✔ {msg}")
                messagebox.showinfo("Succès", msg)
            else:
                msg = f"Importation terminée avec {total_err} erreur(s)/avertissement(s). Consultez l'onglet 'Journal & Erreurs'."
                self.status_bar.config(text=f"⚠ {msg}")
                messagebox.showwarning("Avertissement", msg)

        except Exception as e:
            self.log(f"ERREUR CRITIQUE : {e}", level="error")
            self.status_bar.config(text=f"❌ Erreur critique : {e}")
            messagebox.showerror("Erreur critique", str(e))

    def _display_report(self, result):
        for item in self.tree_report.get_children():
            self.tree_report.delete(item)

        stats = result['stats']
        db_totals = result['db_totals']
        dry_run = result['dry_run']

        mode_desc = "Multi-Feuilles" if result['mode'] == "multi_sheet" else "Feuille Unique (Données Plates)"
        self.lbl_report_summary.config(
            text=f"Rapport : Mode {mode_desc} | Feuilles : {', '.join(result['sheet_names'])} | Simulation : {'Oui' if dry_run else 'Non'}"
        )

        for model_name in ['AnneeScolaire', 'Enseignant', 'Classe', 'Eleve', 'Inscription', 'Matiere', 'Note']:
            st = stats[model_name]
            err_count = len(st['errors'])
            db_tot = db_totals.get(model_name, 0)
            self.tree_report.insert("", tk.END, values=(
                model_name,
                st['excel'],
                st['created'],
                st['existing'],
                err_count,
                db_tot,
            ))

        self.notebook.select(self.tab_report)

    def refresh_all_tables(self):
        # 1. Élèves
        self._populate_tree(
            self.tree_eleves,
            Eleve.objects.all().order_by('nom', 'prenom'),
            lambda e: (e.id, e.matricule, e.nom, e.prenom, str(e.date_naissance), e.get_sexe_display())
        )
        # 2. Classes
        self._populate_tree(
            self.tree_classes,
            Classe.objects.select_related('annee_scolaire', 'enseignant').all(),
            lambda c: (c.id, c.nom, c.niveau, c.annee_scolaire.libelle, str(c.enseignant or "Aucun"))
        )
        # 3. Inscriptions
        self._populate_tree(
            self.tree_inscriptions,
            Inscription.objects.select_related('eleve', 'classe').all(),
            lambda i: (i.id, f"{i.eleve.prenom} {i.eleve.nom}", i.classe.nom, str(i.date_inscription), i.statut)
        )
        # 4. Notes
        self._populate_tree(
            self.tree_notes,
            Note.objects.select_related('inscription__eleve', 'matiere').all(),
            lambda n: (n.id, f"{n.inscription.eleve.prenom} {n.inscription.eleve.nom}", n.matiere.libelle, n.evaluation, str(n.valeur), str(n.date_evaluation))
        )

    def _populate_tree(self, tree, queryset, mapper):
        for item in tree.get_children():
            tree.delete(item)
        for obj in queryset:
            tree.insert("", tk.END, values=mapper(obj))

    def reset_db(self):
        if messagebox.askyesno("Confirmation", "Voulez-vous vraiment vider toutes les données d'élèves, classes et notes pour réinitialiser les tests ?"):
            Note.objects.all().delete()
            Inscription.objects.all().delete()
            Eleve.objects.all().delete()
            Classe.objects.all().delete()
            Enseignant.objects.all().delete()
            Matiere.objects.all().delete()
            AnneeScolaire.objects.all().delete()

            self.refresh_all_tables()
            for item in self.tree_report.get_children():
                self.tree_report.delete(item)
            self.status_bar.config(text="Base de données vidée avec succès. Vous pouvez tester un import à blanc.")
            messagebox.showinfo("Réinitialisation", "Base de données vidée.")


if __name__ == "__main__":
    app = SchoolTestApp()
    app.mainloop()
