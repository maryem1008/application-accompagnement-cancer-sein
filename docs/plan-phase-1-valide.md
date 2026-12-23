

## Amendements validés après revue du plan

Les ajouts suivants sont obligatoires et font partie du périmètre validé :

- L’écran **Demandes de suppression** du back-office permet au Data steward d’ouvrir une demande, de consulter son détail, de confirmer la clôture et d’exécuter la suppression effective du compte.
- L’action de clôture exige une confirmation explicite. Elle supprime en cascade les données personnelles et met à NULL les liens conservés comme preuve, notamment les consentements, les événements de sécurité et la demande elle-même.
- Un écran **Comptes du personnel** est ajouté au back-office. Il permet à l’Admin de créer, consulter, désactiver et réactiver les comptes du personnel. Les comptes ne sont jamais supprimés.
- Le secret TOTP est stocké chiffré dans `staff.totp_secret_encrypted`. La clé de chiffrement est externe au dépôt et fournie par le gestionnaire de secrets de l’hébergeur.
- Les mots-clés de détresse et les ressources d’aide sont synchronisés avec une copie locale chiffrée par défaut. La détection hors ligne utilise cette copie locale.
- La couleur `#8972B8` est strictement décorative. Aucun texte, libellé ou icône porteuse d’information n’est placé dessus.
- Le quiz et ses tables sont reportés après M1 à M7 et B1 à B4. Ils ne font pas partie de la phase base de données actuelle.
