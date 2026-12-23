# Résultats réels — phase base de données

Date d’exécution : 2026-12-23.

## Environnement réel

- PostgreSQL 16.16 installé dans la sandbox.
- Base de test isolée : `cancer_sein_test`.
- Base recréée avant l’exécution pour éviter toute donnée résiduelle.

## Commandes exécutées

```bash
sudo -u postgres dropdb --if-exists cancer_sein_test
sudo -u postgres createdb cancer_sein_test
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/migrations/001_initial_schema.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/migrations/002_execute_deletion_request.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/migrations/003_access_log_append_only.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/seeds/fixtures.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f tests/postgres_integration.sql
```

## Chargement réel des fixtures

```text
users=200
kb_items=50
organisations=30
messages=500
```

Les fiches sont fictives et portent le texte `Contenu fictif – non validé`. Les numéros et identités sont manifestement fictifs.

## Résultats d’intégration PostgreSQL

```text
PASS check_age_band
PASS fk_identity_user
PASS staff_relit_kb_items clinical_reviewer -> staff.staff_id
PASS staff_restrict_when_referenced_by_kb_items
PASS data_steward_deletion_cascade_and_proofs
PASS non_data_steward_rejected
PASS access_log_update_rejected
PASS access_log_delete_rejected
ROLLBACK
```

Le `ROLLBACK` final laisse la base de test propre après les scénarios d’intégration. Les fixtures restent chargées dans la base et les compteurs finaux sont `users=200`, `kb_items=50`, `organisations=30`, `messages=500`.

## Vérifications réalisées

La contrainte d’âge rejette une valeur hors liste. Une identité qui référence un utilisateur inexistant est rejetée par clé étrangère. Le lien `kb_items.clinical_reviewer → staff.staff_id` existe réellement et empêche la suppression d’un relecteur encore référencé.

La fonction `execute_deletion_request` accepte uniquement un compte actif ayant le rôle `Data steward`. Elle supprime le compte et les données personnelles en cascade, met à NULL les liens conservés comme preuve, puis clôture la demande. Un compte `Admin` est rejeté.

La table `access_log` accepte les insertions. La migration 003 ajoute un trigger PostgreSQL qui rejette réellement toute modification et toute suppression avec le code SQLSTATE `55000`.

## Tests Python conservés

Les tests de compatibilité restent disponibles :

```bash
python3 -m unittest discover -s tests -v
```

Ils vérifient la structure déclarée et les comportements de base. La validation de référence pour cette livraison est désormais le script PostgreSQL réel `tests/postgres_integration.sql`.
