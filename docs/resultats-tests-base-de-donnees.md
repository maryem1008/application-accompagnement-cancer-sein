# Résultats réels — phase base de données

Date d’exécution : 2026-12-23.

## Commandes exécutées

```bash
python3 database/seeds/generate_fixtures.py
python3 -m unittest discover -s tests -v
```

## Résultat des fixtures

```text
generated=/home/ubuntu/projet-cancer-sein/database/seeds/fixtures.sql
users=200 kb_items=50 organisations=30 messages=500
```

## Résultat des tests

```text
Ran 7 tests in 0.014s
OK
```

Les tests couvrent les 21 noms de tables métier, les tables techniques séparées, les contraintes d’âge et de clé étrangère, la suppression en cascade des données personnelles, la conservation anonymisée des consentements, événements de sécurité et demandes, la clôture par Data steward, le rejet du rôle non autorisé et la présence des règles de suppression PostgreSQL.

## Limite de l’exécution locale

Cette sandbox ne fournit ni `psql` ni Docker. La migration PostgreSQL n’a donc pas été exécutée contre un serveur PostgreSQL local. Le test automatisé utilise un modèle SQLite de compatibilité avec `PRAGMA foreign_keys = ON` pour exercer les cascades et contraintes principales. Les fichiers PostgreSQL restent la source de vérité et devront être rejoués sur PostgreSQL hébergé avant la validation de cette phase.
