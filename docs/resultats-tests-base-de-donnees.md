# Résultats réels — phase base de données

Date d’exécution : 2026-12-23.

## Environnement réel

- PostgreSQL 16.16 installé dans la sandbox.
- Base de test isolée : `cancer_sein_test`.
- Base recréée avant l’exécution initiale pour éviter toute donnée résiduelle.

## Chargement réel

Les migrations `001_initial_schema.sql`, `002_execute_deletion_request.sql` et `003_access_log_append_only.sql` ont été exécutées avec `ON_ERROR_STOP=1`, puis `database/seeds/fixtures.sql` a été chargé.

```text
users=200
kb_items=50
organisations=30
messages=500
```

## Résultats d’intégration PostgreSQL

Commande :

```bash
sudo -u postgres psql -v ON_ERROR_STOP=1 -d cancer_sein_test -f tests/postgres_integration.sql
```

Sortie fonctionnelle :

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

## Vérifications réalisées

La contrainte d’âge rejette une valeur hors liste. Une identité qui référence un utilisateur inexistant est rejetée par clé étrangère. Le lien `kb_items.clinical_reviewer → staff.staff_id` existe réellement et empêche la suppression d’un relecteur encore référencé.

La fonction `execute_deletion_request` accepte uniquement un compte actif ayant le rôle `Data steward`. Elle supprime le compte et les données personnelles en cascade, met à NULL les liens conservés comme preuve, puis clôture la demande. Un compte `Admin` est rejeté.

Le scénario complet crée une utilisatrice avec profil santé, traitement, bilan, effet secondaire, session de conversation, message, alerte de sécurité, tentative de jeu et réponse d’enquête. Après la clôture par le Data steward, toutes les données personnelles associées sont supprimées. L’alerte et les consentements sont conservés sans lien vers l’utilisatrice.

La table `access_log` accepte les insertions. La migration 003 ajoute un trigger PostgreSQL qui rejette réellement toute modification et toute suppression avec le code SQLSTATE `55000`.

Le `ROLLBACK` final laisse la base de test propre après les scénarios d’intégration.
