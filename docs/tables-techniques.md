# Tables techniques hors modèle métier

Ces tables sont séparées des 21 tables métier du cahier des charges. Elles sont documentées et justifiées ici.

## `otp_challenges`

Stocke les défis SMS simulés d’inscription et de connexion des comptes existants. Le code n’est jamais conservé en clair : seul un hash est stocké. Les défis expirent après cinq minutes, sont bloqués après cinq essais invalides et ne sont consommables qu’une fois. En `SMS_MODE=simulated`, le code est renvoyé une seule fois dans la réponse de démonstration; un fournisseur SMS réel ne doit jamais le renvoyer à l’API cliente. Les lignes expirées sont supprimables par une tâche de maintenance documentée.

Les métadonnées privées temporaires d’inscription sont dans `registration_challenges`, avec le numéro chiffré par la clé externe `PII_ENCRYPTION_KEY`. L’accord explicite au service et sa version sont requis avant l’émission du code; à la validation SMS, le compte et le consentement `Service use` sont créés dans la même transaction. `JWT_SECRET` (au moins 32 octets), `TOTP_ENCRYPTION_KEY`, `PII_ENCRYPTION_KEY` et `PHONE_HASH_HMAC_KEY` (au moins 32 octets) sont obligatoires au démarrage. Toutes ces clés sont générées et conservées dans le gestionnaire de secrets du déploiement, jamais dans Git; aucune valeur de repli n’est utilisée.

`identities.phone_hash` et `otp_challenges.phone_hash` sont des HMAC-SHA-256 du numéro normalisé, calculés avec `PHONE_HASH_HMAC_KEY`; un SHA-256 sans clé n’est plus utilisé pour les nouvelles opérations. La clé doit rester stable : la changer exige une migration contrôlée des numéros chiffrés avec `PII_ENCRYPTION_KEY`. Les anciennes empreintes SHA-256 des comptes existants sont remplacées par le HMAC lors de la prochaine demande de code d’inscription ou de connexion SMS; les défis d’inscription déjà émis sont recalculés depuis leur numéro chiffré à la vérification. Les fixtures utilisent le générateur `database/seeds/generate_fixtures.py`, qui exige les clés externes et n’écrit ni numéro fictif en clair ni clé dans le SQL généré. Pour régénérer les fixtures, fournir `PHONE_HASH_HMAC_KEY` et `PII_ENCRYPTION_KEY` depuis l’environnement de test/déploiement; ne pas utiliser la snapshot générée avec une autre clé si l’on doit vérifier ses numéros.

## Accès aux données de santé

Les routes de parcours et de bilans vérifient que le consentement `Health data` le plus récent est au statut `Given`, avant toute lecture ou écriture. Le retrait ou un refus ultérieur bloque l’espace santé. La version du consentement est déterminée par le serveur et copiée dans `health_profiles.health_consent_version`.

Les champs `health_profiles.care_phase` et `checkin_side_effects.side_effect` sont limités aux valeurs provisoires explicitement énumérées dans `database/migrations/008_provisional_health_catalogs.sql`; l’API les valide également avant toute écriture. Chaque libellé porte la mention `PROVISOIRE`, y compris la valeur générique. Ces catalogues ne constituent pas un référentiel clinique validé : les remplacer après validation des référentiels AT-007 et AT-073. La colonne `side_effect` accepte jusqu’à 40 caractères afin de stocker ces libellés sans troncature.

## Bibliothèque médicale

Les routes de bibliothèque ne publient que les fiches `Clinically approved` et non expirées. Les fiches fictives restent masquées, sauf si `DEMO_MODE=true`; dans ce cas, chaque fiche et son détail portent `is_fictional`, `demo_only` et l’avertissement « CONTENU FICTIF — DÉMONSTRATION UNIQUEMENT ». La liste se filtre par langue, sujet et mot-clé; le détail expose la source, la date de revue et le niveau de preuve. La mise en cache hors ligne relève du client mobile, pas de cette API.

## `safety_keywords`

Stocke les mots-clés de détresse synchronisables en français, arabe, darija et valeurs mixtes. La copie locale chiffrée du mobile est la source de détection hors ligne par défaut. Les versions permettent de synchroniser les ajouts, retraits et remplacements.

## `help_resources`

Stocke les ressources d’aide affichées immédiatement en cas de détresse. Les valeurs actuelles sont fictives et marquées `is_fictional = TRUE` jusqu’à réception des valeurs CHIFAA. Elles sont synchronisées avec une copie locale chiffrée par défaut.

## `distress_sync_outbox`

File serveur de suivi des événements de détresse détectés hors ligne. Le payload est chiffré avant stockage. Le `local_event_id` garantit l’idempotence lors de la synchronisation et évite les doublons.

## Secret TOTP

Le secret TOTP du personnel est stocké dans `staff.totp_secret_encrypted` sous forme `BYTEA` chiffrée côté serveur. La clé de chiffrement provient d’une variable d’environnement injectée au déploiement et n’est jamais incluse dans Git, les migrations, les données fictives ou le ZIP. Le secret n’est jamais écrit dans les logs ni retourné par l’API.

### Création et enrôlement d’un secret

L’administrateur génère le secret sur une machine d’administration, jamais dans Git ni dans les journaux :

```bash
python3 - <<'PY'
import base64, secrets
print(base64.b32encode(secrets.token_bytes(20)).decode().rstrip('='))
PY
```

La valeur affichée est saisie directement dans le gestionnaire de secrets de l’outil d’enrôlement, avec `TOTP_ENCRYPTION_KEY` déjà injectée. L’outil appelle `encrypt_totp_secret()` puis écrit uniquement le résultat chiffré dans `staff.totp_secret_encrypted` avec une requête paramétrée. Il remet le secret en clair une seule fois au membre du staff via un canal sécurisé pour l’ajouter à son application TOTP; il ne l’enregistre pas dans un fichier, une commande historisée ou un ticket. L’enrôlement est vérifié par un code TOTP, puis le secret en clair est détruit de la session d’administration.

### Protection contre le rejeu

La migration `009_staff_totp_anti_replay.sql` ajoute `staff.last_totp_counter`. Une vérification réussie enregistre le compteur TOTP correspondant dans la même transaction que la consommation du défi; les lignes du défi et du membre du personnel sont verrouillées pour empêcher deux validations concurrentes. Toute validation dont le compteur est inférieur ou égal au dernier compteur accepté est rejetée, y compris après une nouvelle connexion.

Une nouvelle clé TOTP est générée lors d’une rotation de secret ou après révocation. La clé de chiffrement Fernet reste dans le gestionnaire de secrets; sa rotation nécessite un processus de déchiffrement-rechiffrement contrôlé, sans export du secret en clair.

Le déploiement devra documenter :

1. création de la clé hors dépôt ;
2. stockage dans le gestionnaire de secrets de l’hébergeur ;
3. rotation de la clé ;
4. impossibilité de restaurer un secret TOTP sans la clé ;
5. révocation d’un secret lors de la désactivation du compte.
