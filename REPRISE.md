# Reprise du projet

## État actuel

La phase autorisée est la base de données uniquement. Aucun écran mobile, backend FastAPI ou bonus quiz n’est commencé.

La structure du dépôt, les deux cahiers des charges, le plan validé et ses amendements sont présents dans `docs/`. La migration PostgreSQL initiale est dans `database/migrations/001_initial_schema.sql`. La migration `002_execute_deletion_request.sql` ajoute la clôture effective d’une demande de suppression par un Data steward actif. Elle supprime le compte et ses données personnelles, conserve les preuves et clôture la demande.

Le MCD Mermaid et son rendu PNG sont dans `database/diagrams/`. Les tables techniques sont documentées séparément dans `docs/tables-techniques.md`. Elles couvrent les défis SMS, les mots-clés, les ressources d’aide et la file de synchronisation hors ligne. Le secret TOTP est stocké chiffré dans `staff.totp_secret_encrypted`; sa clé externe n’est jamais écrite dans Git.

Le générateur déterministe produit 200 utilisatrices, 50 fiches, 30 organisations et 500 messages. Les données sont explicitement fictives.

## Tests exécutés

Commande :

```bash
python3 database/seeds/generate_fixtures.py
python3 -m unittest discover -s tests -v
```

Résultat réel : `Ran 7 tests in 0.014s` puis `OK`.

La sandbox ne fournit ni `psql` ni Docker. Les tests de suppression et contraintes s’exécutent donc sur un harness SQLite avec clés étrangères activées; la migration PostgreSQL et ses règles `CASCADE`, `SET NULL` et `RESTRICT` sont également contrôlées statiquement. Le rapport complet est dans `docs/resultats-tests-base-de-donnees.md`.

## Ce qui ne marche pas encore

Le schéma n’a pas encore été exécuté sur une instance PostgreSQL réelle. Aucun hébergement en ligne n’est configuré. Le catalogue v0.5 et les ressources CHIFAA officielles ne sont pas fournis; les valeurs manquantes restent `PROVISOIRE` et les ressources d’aide restent fictives.

## Prochaine tâche

Créer le dépôt GitHub privé, pousser ce premier lot, puis attendre la validation de la phase base de données avant d’ajouter une nouvelle fonctionnalité. Après validation, exécuter les migrations sur PostgreSQL hébergé et compléter les tests PostgreSQL réels.

## Commandes de reprise

```bash
cd /home/ubuntu/projet-cancer-sein
python3 database/seeds/generate_fixtures.py
python3 -m unittest discover -s tests -v
```

Aucun secret, mot de passe, clé TOTP, fichier `.env` ou valeur privée ne doit être ajouté au dépôt.
