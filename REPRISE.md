

## Phase API — tâche 1

Le socle FastAPI est créé dans `backend/app.py` avec connexion PostgreSQL, JWT à durée limitée, Argon2, authentification staff, authentification par type de jeton, lecture des consentements, création/retrait de consentement et clôture d’une demande de suppression.

La route `POST /api/v1/data-requests/{request_id}/close` ne lit aucun `staff_id` dans le corps. Elle obtient l’identité du personnel depuis la revendication `sub` du JWT validé, recharge le compte côté serveur et exige le rôle `Data steward`.

Tests API PostgreSQL réels :

```text
Ran 5 tests
OK
```

Ils couvrent le login staff, le JWT, l’isolement des consentements, l’interdiction de croiser les rôles, l’absence de jeton et la suppression exécutée avec l’identité du JWT malgré un `staff_id` trompeur dans le corps.

Limite connue de cette petite tâche : la vérification TOTP est encore un point d’intégration à compléter avant la validation finale de la phase API. Le secret reste prévu dans `staff.totp_secret_encrypted` et ne doit jamais être exposé.

Commande de reprise API :

```bash
cd /home/ubuntu/projet-cancer-sein
DATABASE_URL='postgresql:///cancer_sein_test' python3 -m unittest tests.test_api_postgres -v
```
