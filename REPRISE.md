# Reprise du projet

## État actuel

La phase autorisée est la base de données uniquement. Aucun écran mobile, backend FastAPI ou bonus quiz n’est commencé.

La structure du dépôt, les deux cahiers des charges, le plan validé et ses amendements sont présents dans `docs/`. Les migrations PostgreSQL sont dans `database/migrations/` : `001_initial_schema.sql` crée les 21 tables métier et les tables techniques, `002_execute_deletion_request.sql` ajoute la clôture effective d’une demande par un Data steward actif, et `003_access_log_append_only.sql` protège `access_log` contre UPDATE et DELETE.

Le MCD Mermaid et son rendu PNG sont dans `database/diagrams/`. Les tables techniques sont documentées séparément dans `docs/tables-techniques.md`. Elles couvrent les défis SMS, les mots-clés, les ressources d’aide et la file de synchronisation hors ligne. Le secret TOTP est stocké chiffré dans `staff.totp_secret_encrypted`; sa clé externe n’est jamais écrite dans Git.

Le générateur déterministe produit 200 utilisatrices, 50 fiches, 30 organisations et 500 messages. Les données sont explicitement fictives.

## Tests PostgreSQL réels

PostgreSQL 16.16 a été installé dans la sandbox. Une base propre `cancer_sein_test` a été créée. Les trois migrations et `database/seeds/fixtures.sql` ont été exécutés avec `ON_ERROR_STOP=1`.

La commande d’intégration est :

```bash
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f tests/postgres_integration.sql
```

Résultats réels :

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

Compteurs après chargement : `users=200`, `kb_items=50`, `organisations=30`, `messages=500`.

Le rapport détaillé est `docs/resultats-tests-base-de-donnees.md`. Les tests Python précédents restent disponibles, mais la validation de référence de cette livraison est désormais le test PostgreSQL réel.

## Ce qui ne marche pas encore

Aucun hébergement PostgreSQL en ligne n’est configuré. Le catalogue v0.5 et les ressources CHIFAA officielles ne sont pas fournis; les valeurs manquantes restent `PROVISOIRE` et les ressources d’aide restent fictives.

## Prochaine tâche

Attendre la validation explicite de la phase base de données. Ne commencer ni l’API, ni l’application Android, ni le quiz avant cette validation.

## Commandes de reprise

```bash
cd /home/ubuntu/projet-cancer-sein
python3 database/seeds/generate_fixtures.py
sudo -u postgres dropdb --if-exists cancer_sein_test
sudo -u postgres createdb cancer_sein_test
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/migrations/001_initial_schema.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/migrations/002_execute_deletion_request.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/migrations/003_access_log_append_only.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f database/seeds/fixtures.sql
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f tests/postgres_integration.sql
```

Aucun secret, mot de passe, clé TOTP, fichier `.env` ou valeur privée ne doit être ajouté au dépôt.
