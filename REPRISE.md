

## Correctif — SMS désactivé par défaut (correctif 7)

`SMS_MODE` vaut désormais `"disabled"` par défaut (au lieu de `"simulated"`). Le mode simulé doit être activé explicitement via la variable d'environnement `SMS_MODE=simulated`. `POST /api/v1/registration/request-code` refuse désormais avec `503` tant qu'aucun mode SMS n'est configuré, au lieu de créer un défi inutilisable.

Test PostgreSQL/API : sans `SMS_MODE` dans l'environnement, une demande d'inscription renvoie `503` et aucun `simulated_code` n'est renvoyé. Les tests d'inscription existants activent désormais explicitement `SMS_MODE=simulated` pour tester les règles métier. Suite complète : 20 tests API et 7 tests de base réussis.

## Correctif — un refus de consentement n'est plus enregistré "Expired"

`POST /api/v1/consents` avec `status="Refused"` ne crée plus aucune ligne dans `consents` (le schéma n'autorise que `Given`, `Withdrawn`, `Expired` ; `Refused` n'en fait pas partie). La réponse indique `consent_status: "Refused"` sans `consent_id`.

Test PostgreSQL/API : un refus ne laisse aucune ligne dans `consents` pour cette finalité, et `GET /api/v1/consents` ne la liste pas. Suite complète : 20 tests API et 7 tests de base réussis.

## Correctif — rejeu TOTP refusé entre connexions

La migration `009_staff_totp_anti_replay.sql` ajoute `staff.last_totp_counter`. Après validation, le compteur accepté est enregistré avec la consommation du défi, sous verrou transactionnel du défi et du compte; un code déjà consommé ne peut donc pas être rejoué via un nouveau défi de connexion. Le schéma de référence et la documentation MFA sont actualisés.

Test PostgreSQL/API : même code TOTP validé puis présenté après une nouvelle connexion, réponse 401 et compteur inchangé. Suites complètes réussies : 18 tests API et 7 tests de base.

## Correctif — HMAC obligatoire pour `phone_hash`

L’inscription et la connexion SMS stockent désormais un HMAC-SHA-256 du numéro normalisé sous `PHONE_HASH_HMAC_KEY`, obligatoire (minimum 32 octets) au démarrage. Les anciennes empreintes SHA-256 d’une identité sont converties lors de sa prochaine demande SMS; les défis d’inscription préexistants sont recalculés à la validation depuis le numéro chiffré. Le générateur et le snapshot des fixtures utilisent des empreintes HMAC et des numéros chiffrés avec des clés d’environnement; aucune clé ni numéro fictif en clair n’est commité.

Tests PostgreSQL/API : HMAC vérifié en inscription et en reconnexion, conversion d’un compte legacy testée, refus si la clé est absente; suites complètes réussies : 17 tests API et 7 tests de base. La même suite confirme aussi les correctifs 1 à 3 : fiche fictive étiquetée en démo, connexion SMS de compte existant, consentement service obligatoire et enregistré.

## Correctif — catalogues santé fermés et provisoires

Le parcours (`care_phase`) et les effets secondaires (`side_effects`) sont limités côté API à des catalogues fermés dont chaque libellé porte `PROVISOIRE`. La migration `008_provisional_health_catalogs.sql` ajoute également des contraintes PostgreSQL; la colonne `side_effect` passe à `VARCHAR(40)` pour les libellés plus longs. Le document technique précise que les catalogues AT-007 et AT-073 restent à valider.

Tests PostgreSQL/API : valeurs hors liste rejetées par l’API et par les contraintes SQL; valeurs provisoires acceptées, dont `Appetite loss (PROVISOIRE)`. Suite complète : 17 tests API et 7 tests de base réussis.

## Correctif — consentement service requis à l’inscription

L’inscription exige `service_consent_given=true` et une version valide avant de créer un défi SMS. La version est conservée dans `registration_challenges`; après validation du code, le consentement `Service use` au statut `Given` est enregistré avec le compte dans la même transaction. Migration : `007_registration_service_consent.sql`.

Tests PostgreSQL/API : refus avant création de défi et vérification après inscription réussis; suite complète : 17 tests API et 7 tests de base réussis.

## Correctif — connexion SMS des comptes existants

`POST /api/v1/sms-login/request-code` et `POST /api/v1/sms-login/verify-code` réutilisent les défis temporaires limités à cinq essais. Un code consommé ne peut pas être rejoué; la vérification renvoie un jeton utilisateur seulement pour une identité existante.

Test PostgreSQL/API ciblé : 1 test réussi, incluant l’accès au profil et le rejet du rejeu du défi.

## Phase API — tâche 8 : bibliothèque médicale

`GET /api/v1/library` fournit une liste filtrable par langue, sujet et mot-clé; `GET /api/v1/library/{content_id}` fournit le détail. Les fiches fictives sont masquées hors démo; avec `DEMO_MODE=true`, elles sont incluses avec `is_fictional`, `demo_only` et un avertissement visible. Les tests PostgreSQL confirment l’exclusion des fiches expirées/brouillons et l’étiquette démo. L’accès hors ligne n’est pas implémenté dans cette API.

Test ciblé PostgreSQL/API : 1 test réussi.

## Phase API — tâche 7 : espace santé protégé par consentement

Les routes de parcours (`/api/v1/health/profile`) et de bilans (`/api/v1/health/checkins`) exigent un consentement `Health data` le plus récent au statut `Given`. La version est enregistrée par le serveur; lecture et écriture sont bloquées après retrait ou refus. La migration `006_health_diagnosis_period_length.sql` corrige le `VARCHAR(10)` incompatible avec la valeur prévue « Prefer not to say ».

Tests PostgreSQL/API réels : 13 tests API et 7 tests de base, tous réussis.

## Phase API — tâche 6 : profil pseudonyme

`GET /api/v1/profile` et `PATCH /api/v1/profile` lisent et modifient les champs autorisés du profil (`age_band`, `governorate`, `preferred_language`). Les gouvernorats sont limités aux 24 codes tunisiens. Le profil est scindé de l’identité : aucun numéro ni nom n’est retourné; le jeton détermine le compte modifié.

Tests PostgreSQL/API réels : 12 tests API et 7 tests de base, tous réussis.

## Phase API — tâche 5 : inscription utilisatrice par SMS simulé

Les routes `POST /api/v1/registration/request-code` et `POST /api/v1/registration/verify-code` vérifient la majorité déclarée, normalisent et hachent le numéro, chiffrent le numéro avec `PII_ENCRYPTION_KEY`, expirent le défi après cinq minutes et bloquent après cinq codes invalides. En mode `SMS_MODE=simulated`, le code de démonstration est renvoyé sans jamais être stocké en clair. La validation crée l’utilisatrice et son jeton user; un défi consommé ou expiré est refusé.

Migration ajoutée : `005_registration_challenges.sql`.

Tests PostgreSQL réels :

```text
Ran 11 tests
OK
```

## Phase API — tâche 4 : configuration de sécurité obligatoire

Le hook de démarrage FastAPI refuse une configuration sans `JWT_SECRET` (minimum 32 octets), `TOTP_ENCRYPTION_KEY` ou `PII_ENCRYPTION_KEY`. Les clés Fernet sont validées; aucun secret de sécurité par défaut n’est utilisé. La procédure est documentée dans `docs/tables-techniques.md`.

Test PostgreSQL/API réel :

```text
Ran 11 tests
OK
```

## Phase API — tâche 3 : rejeu TOTP et enrôlement documentés

Un défi TOTP marqué `verified_at` est désormais explicitement testé comme non réutilisable : le même pré-authentification et le même code renvoient `401`. La procédure de création du secret staff est documentée dans `docs/tables-techniques.md` : génération aléatoire Base32 hors dépôt, remise unique par canal sécurisé, chiffrement côté serveur avec `TOTP_ENCRYPTION_KEY`, stockage paramétré du seul ciphertext et destruction du clair.

Test PostgreSQL réel :

```text
Ran 7 tests
OK
```

## Phase API — tâche 2 : TOTP staff terminée

La connexion staff MFA renvoie maintenant un jeton de pré-authentification lié à un défi serveur de 5 minutes. La route `POST /api/v1/staff-auth/totp/verify` exige un code à 6 chiffres valide, vérifie le secret TOTP déchiffré avec la clé externe `TOTP_ENCRYPTION_KEY`, marque le défi comme consommé et ne délivre le jeton staff qu’après succès.

Les secrets sont chiffrés avec Fernet avant stockage dans `staff.totp_secret_encrypted`. La clé n’est pas dans le dépôt, et le secret n’est ni retourné ni journalisé. Après cinq codes invalides, le défi est bloqué (`429`). Les comptes désactivés, défis expirés, défis consommés, secrets absents ou clé indisponible sont refusés.

La migration `004_staff_totp_challenges.sql` ajoute les défis, leur expiration, le compteur d’échecs et l’état consommé. Le type `staff_preauth` est accepté uniquement par le décodage commun; les dépendances staff/user continuent de le refuser comme jeton d’accès.

Tests exécutés avec PostgreSQL réel et les migrations du dépôt :

```text
Ran 7 tests
OK

Ran 7 tests
OK
```

Commandes de validation :

```bash
DATABASE_URL='postgresql:///cancer_sein_test' TOTP_ENCRYPTION_KEY='...' python3 -m unittest tests.test_database -v
DATABASE_URL='postgresql:///cancer_sein_test' TOTP_ENCRYPTION_KEY='...' python3 -m unittest tests.test_api_postgres -v
```

La prochaine étape est de continuer l’API. Ne pas commencer l’interface ni une nouvelle phase avant instruction.

## Phase API — tâche 1

Le socle FastAPI est créé dans `backend/app.py` avec connexion PostgreSQL, JWT à durée limitée, Argon2, authentification staff, authentification par type de jeton, lecture des consentements, création/retrait de consentement et clôture d’une demande de suppression.

La route `POST /api/v1/data-requests/{request_id}/close` ne lit aucun `staff_id` dans le corps. Elle obtient l’identité du personnel depuis la revendication `sub` du JWT validé, recharge le compte côté serveur et exige le rôle `Data steward`.

Tests API PostgreSQL réels :

```text
Ran 5 tests
OK
```

Ils couvrent le login staff, le JWT, l’isolement des consentements, l’interdiction de croiser les rôles, l’absence de jeton et la suppression exécutée avec l’identité du JWT malgré un `staff_id` trompeur dans le corps.
