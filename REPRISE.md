# Reprise du projet

## État actuel

La phase base de données est validée sous réserve du test complet ajouté dans cette livraison. Aucun écran mobile, backend FastAPI ou bonus quiz n’est commencé.

Les migrations PostgreSQL sont dans `database/migrations/`. La migration 001 crée les 21 tables métier et les tables techniques. La migration 002 ajoute la clôture effective d’une demande par un Data steward actif. La migration 003 protège `access_log` contre UPDATE et DELETE.

Le MCD Mermaid et son rendu PNG sont dans `database/diagrams/`. Les tables techniques sont documentées séparément dans `docs/tables-techniques.md`. Elles couvrent les défis SMS, les mots-clés, les ressources d’aide et la file de synchronisation hors ligne. Le secret TOTP est stocké chiffré dans `staff.totp_secret_encrypted`; sa clé externe n’est jamais écrite dans Git.

Le générateur déterministe produit 200 utilisatrices, 50 fiches, 30 organisations et 500 messages. Les données sont explicitement fictives.

## Tests PostgreSQL réels

PostgreSQL 16.16 a été installé dans la sandbox. La base `cancer_sein_test` a reçu les trois migrations et les fixtures. Le script `tests/postgres_integration.sql` teste maintenant une suppression complète avec santé, traitement, bilan, effet secondaire, conversation, message, alerte, jeu et enquête.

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
PASS complete_user_deletion_health_checkin_chat_safety_game_survey
ROLLBACK
```

Le rapport détaillé est `docs/resultats-tests-base-de-donnees.md`.

## Phase suivante autorisée

La phase API est autorisée après ce test, mais elle doit rester séparée de la phase base de données. Elle couvrira l’authentification, les consentements, les droits et les tests PostgreSQL.

Règle obligatoire : l’identité du personnel est extraite du jeton côté serveur. Elle ne doit jamais être fournie dans le corps d’une requête, en particulier pour la clôture ou l’exécution d’une suppression de compte. Les routes de suppression utiliseront donc le `staff_id` authentifié issu du JWT et le corps ne contiendra aucun champ d’identité du personnel.

Après chaque petite tâche de la phase API, pousser un commit GitHub, mettre à jour ce fichier et attendre la validation finale de la phase API avant de continuer.

## Commandes de reprise base de données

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
