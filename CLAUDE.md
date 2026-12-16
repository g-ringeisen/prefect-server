# CLAUDE.md — prefect-server

Consignes et guidelines pour travailler sur ce projet. À compléter au fil de l'eau.

## Contexte

- Serveur **Prefect** (API + UI + scheduler) personnalisé, faisant partie de l'écosystème WurthETL.
- Dépôts voisins (dossier parent `WurthETL/`) : `PrefectGateway`, `prefect-file-transfer`, `prefect-rbac`, `prefect-wf`, `prefect-workers`. Ne pas les modifier depuis ce projet sans demande explicite.
- Ce dépôt ne contient **pas de flows** : uniquement le démarrage et la personnalisation du serveur, et son UI React (`ui/`).

## Structure

| Fichier | Rôle |
|---|---|
| `src/wf_prefect/` | Package du serveur (code source). Installé en mode éditable (`pip install -e .`). |
| `src/wf_prefect/cli.py`, `__main__.py` | Ligne de commande : `python -m wf_prefect [start]` (défaut) et `python -m wf_prefect migrate ...`. |
| `src/wf_prefect/main.py` | Lancement du serveur : bannière, uvicorn. |
| `src/wf_prefect/app.py` | Fabrique `create_custom_app()` : app Prefect + surcharges de dépendances. |
| `src/wf_prefect/dependencies.py` | `custom_get_created_by` / `custom_get_updated_by` (provenance : automation, puis utilisateur authentifié, puis en-têtes `X-User-Id` / `X-User-Name`). |
| `src/wf_prefect/config.py` | `AuthSettings` / `JWTSettings`, lues dans les variables d'environnement. |
| `src/wf_prefect/openapi.py` | Swagger : préfixe `/api` des chemins du schéma public (`/docs`), schémas de sécurité Basic/Bearer (bouton *Authorize*) et cadenas sur les routes non publiques. Avec RBAC : scopes requis, réponses 401/403/404 et règles ACL ajoutés à chaque route (ce que les middlewares imposent et que FastAPI ne voit pas). |
| `src/wf_prefect/schemas.py` | Schémas de réponse des routes ajoutées à l'API (`UserInfo` / `AclInfo` de `GET /me`). |
| `src/wf_prefect/auth.py` | Décodage JWT (PyJWT) et `AuthBackend` Starlette (Basic admin / compte, Bearer JWT, API key) → `scope["user"]` + scopes. |
| `src/wf_prefect/rbac/` | RBAC, porté depuis `prefect-rbac` (branche `wip/oss-rbac`) : `scopes.py`, `api_scopes.py` (arbre route → scopes requis), `models.py` (tables + accès base), `schemas.py`, `router.py` (`/accounts`, `/roles`), `middleware.py` (`AuthorizationMiddleware`), `migrate.py` + `migrations/` (Alembic). |
| `src/wf_prefect/rbac/acl/` | ACL par tags (`docs/acl-design.md`) : `context.py` (`AclContext`, `ContextVar`), `middleware.py` (ACL de la requête courante, exception `POST /flows/`), `criteria.py` (filtre SQLAlchemy `do_orm_execute` + `with_loader_criteria` sur les tables Prefect), `write_guard.py` (contrôles à l'écriture des tags `ACL:*`, canaux réservés). |
| `src/wf_prefect/ui.py` | Sert l'UI React compilée (`ui/dist`, ou `WF_UI_DIRECTORY`) à `/` à la place de l'UI de Prefect, et laisse `ui-v2` de Prefect à `/v2` (réservée aux admins). `GET /ui-settings` garde le format de Prefect, lu par les deux UI, plus `acl_tag_prefix` (affichage des tags ACL). Sans build, l'UI de Prefect reste servie. |
| `ui/` | UI React (même pile que `ui-v2` de Prefect : Vite, React 19, TanStack Router/Query, Tailwind 4, `openapi-fetch`). Client API typé `src/api/prefect.ts` généré depuis notre OpenAPI ; droits via `GET /me` (`src/auth/`, `usePermissions`, `<Can>`). Composants repris de `ui-v2` listés dans `ui/NOTICE.md`. |
| `tests/acl_matrix.py` | Matrice de non-régression ACL contre un serveur démarré (`--admin user:password`). |
| `pyproject.toml` | Paquet `wf-prefect` : point d'entrée console `wf_prefect` (`wf_prefect.cli:main`), dépendances lues dans `requirements.txt`, |
| `src/wf_prefect/paths.py`, `upgrade.py` | `PREFECT_HOME` / répertoire de travail ; commande `upgrade-prefect`. |
| `requirements.txt` | Dépendances d'exécution (source unique, lue par `pyproject.toml`) : `prefect` épinglé. |
| `docs/acl-design.md` | Conception de la couche ACL par tags (validée, implémentée dans `rbac/acl/`). |
| `.env.example` | Modèle de `.env` : toutes les variables (JWT, RBAC, réglages Prefect) commentées et expliquées. Copier en `.env` (dans `PREFECT_HOME`) ; `.env` n'est **jamais** versionné. |
| `prefect.toml` | Configuration serveur (API 127.0.0.1:4200, PostgreSQL, UI, scheduler). |
| `profiles.toml`, `memo_store.toml` | Générés par Prefect dans `PREFECT_HOME`. Ne pas éditer à la main. |
| `.venv/`, `__pycache__/`, `.sdk_telemetry/` | Artefacts locaux, hors périmètre. |

## Commandes

Installation en développement : `python -m venv .venv`, activer, puis `pip install -e .` → commande `wf_prefect`.

```bash
wf_prefect start                      # démarre le serveur (défaut sans argument)
wf_prefect migrate upgrade [rev]      # schéma RBAC : upgrade / downgrade [rev] / current / history
wf_prefect migrate revision -m "msg"  # nouvelle révision (autogenerate)
wf_prefect upgrade-prefect [version]  # met à jour Prefect (sans argument : dernière version)
```

UI (dans `ui/`, Node >= 22.13) :

```bash
npm install                # une fois (.npmrc : legacy-peer-deps, comme ui-v2)
npm run dev                # serveur Vite, proxy /api et /ui-settings vers 127.0.0.1:4200
npm run build              # ui/dist, servi par `wf_prefect start` à la racine
npm run service-sync       # régénère src/api/prefect.ts (serveur démarré avec RBAC_ENABLED=true)
```

`PREFECT_HOME` : variable d'environnement si définie, sinon la racine du projet. C'est aussi le répertoire de travail, car Prefect y lit `prefect.toml`. `python -m wf_prefect` reste équivalent.

Prérequis : PostgreSQL local sur `localhost:5432` (base `prefect`). UI : http://127.0.0.1:4200, docs API : `/docs`.

## Guidelines

### Général
- Python, version Prefect 3.x (`prefect.toml`, `prefect.server.*`). Vérifier la version installée dans `.venv` avant d'utiliser une API : les modules internes de Prefect (`prefect.server.api.*`, `prefect.cli._app`) peuvent changer entre versions mineures.
- Préférer **surcharger** (dependency overrides, settings) plutôt que patcher ou copier du code Prefect.
- Organisation du code : un fichier par responsabilité dans `src/wf_prefect/` (`main` = lancement, `app` = fabrique de l'app, `dependencies` = surcharges de dépendances FastAPI). Nouveau besoin = nouveau module, pas un fichier fourre-tout. Imports relatifs dans le package.
- **Exécutable `wf_prefect.exe`** : lanceur léger généré par pip à partir du point d'entrée `[project.scripts]` de `pyproject.toml` (comme `prefect.exe`), dans `.venv/Scripts/`. Pas de PyInstaller : une nouvelle commande = une fonction dans `cli.py`, rien à reconstruire en mode éditable. Après modification de `pyproject.toml`, relancer `pip install -e .`.
- **CLI : `cyclopts`** (déjà fourni par Prefect), jamais `argparse`. Les commandes sont déclarées dans `src/wf_prefect/cli.py` ; une nouvelle commande = une fonction décorée `@app.command` (ou sur un sous-`App`).
- Changements minimaux et ciblés ; pas de refactor non demandé du package `wf_prefect`.
- Langue : échanges en français ; code, identifiants et commentaires techniques en anglais (cohérent avec le code existant).

### Configuration et secrets
- `<PREFECT_HOME>/.env` est chargé au démarrage (`paths.setup_home`) ; les variables réelles de l'environnement l'emportent. Toute nouvelle variable d'environnement doit être ajoutée à `.env.example` avec son explication.
- Toute configuration passe par `prefect.toml` ou variables `PREFECT_*`, jamais en dur dans le code.
- Les identifiants actuels (`prefect:prefect`, `admin:admin` commenté) sont des valeurs de **développement**. Ne jamais committer de vrais secrets ; pour un environnement partagé/prod, utiliser des variables d'environnement.
- `PREFECT_HOME` = dossier du projet : ne pas déplacer `profiles.toml` / `memo_store.toml`.

### Base de données
- **Schéma RBAC** : tables `rbac_*` gérées par Alembic dans `src/wf_prefect/rbac/migrations/`, chaîne **indépendante** de celle de Prefect (table de version `alembic_version_rbac`). Au démarrage avec RBAC actif, `upgrade head` est appliqué si `migrate_on_start = true` (même interrupteur que Prefect), après les migrations de Prefect. Sinon : `wf_prefect migrate upgrade`.
- **Modifier `rbac/models.py`** = créer une révision : `wf_prefect migrate revision -m "description"` (autogenerate limité aux tables `rbac_*`), relire le fichier généré, tester `upgrade` puis `downgrade`. Ne jamais modifier une révision déjà appliquée ailleurs. La révision `0001` est idempotente (ignore les tables déjà présentes).
- `migrate_on_start = true` : un démarrage applique les migrations. Prévenir avant tout changement de version Prefect, et sauvegarder la base avant une montée de version.
- Aucune opération destructive sur la base (reset, drop) sans confirmation explicite.

### Sécurité / authentification
- L'API écoute sur `127.0.0.1` uniquement ; ne pas ouvrir sur `0.0.0.0` sans décision explicite.
- **Variables d'environnement** (jamais de secret dans le dépôt) :
  - `JWT_SECRET_KEY` (secret HS* ou clé publique RS*/ES*), `JWT_ALGORITHM` (défaut `HS256`), `JWT_ISSUER`, `JWT_AUDIENCE` (optionnels) : active l'authentification Bearer JWT. Claims : `sub` (obligatoire ; UUID utilisé tel quel, sinon UUID dérivé de façon stable), `name` ou `preferred_username`.
  - `RBAC_ADMIN_AUTH_STRING` (`user:password`) : identifiants Basic qui donnent le scope `admin` (amorçage, workers). À utiliser **à la place** de `PREFECT_SERVER_API_AUTH_STRING`, dont le contrôle Basic natif rejette JWT et API keys.
  - `RBAC_ENABLED=true` : applique les scopes par route, expose `/api/accounts` et `/api/roles`, utilise les tables `rbac_*`.
- **Authentification** (`Authorization`) : `Basic` (admin ou compte `username:password`), `Bearer <jwt>`, `Bearer`/`ApiKey <clé>` (clé de compte, RBAC ; seul son SHA-256 est stocké et la clé n'est renvoyée qu'**une fois**, par `POST /accounts/{id}/api_keys/` ; ensuite seul son `prefix` permet de l'identifier). Un schéma non configuré est ignoré (les clients Prefect standard continuent de fonctionner) ; des identifiants invalides pour un schéma configuré → 401. Avec RBAC, les scopes viennent des rôles du compte dont l'`id` = `sub` du JWT (créer le compte avec cet `id`).
- **Autorisation** : route publique (liste vide) → ok ; scope `admin` → ok ; au moins un des scopes de la route → ok ; non authentifié → 401 ; authentifié sans scope → 403. Route absente de `api_scopes.py` → `admin` uniquement : toute nouvelle route Prefect (montée de version) doit y être ajoutée.
- **Swagger** : `/docs` (schéma public) et `/api/docs` ; `/docs`, `/redoc` et `/openapi.json` sont des routes **publiques** dans `api_scopes.py` (comme dans Prefect par défaut). Les endpoints `/accounts` et `/roles` n'apparaissent que si `RBAC_ENABLED=true`. *Authorize* : Basic, ou Bearer avec un JWT ou une clé API.
- L'UI et les clients sans identifiants reçoivent un 401 dès que RBAC est actif (hors routes publiques) ; les WebSockets sont contrôlés **au handshake** (entrée `__WS__` de `api_scopes.py`, refus = fermeture avant `accept`, HTTP 403) : le client doit envoyer l'en-tête `Authorization` (ex. `PREFECT_CLIENT_CUSTOM_HEADERS='{"Authorization": "Bearer ..."}'`) ; l'authentification « par message » de Prefect n'est pas utilisée. Événements : `see_events` (lecture, `/events/out`) et `write_events` (ingestion, `POST /events`, `/events/in`) ; les workers/runs qui émettent des événements doivent avoir `write_events`.
- Ordre de provenance dans `custom_get_*_by` : automation Prefect > utilisateur authentifié (`scope["user"]`) > en-têtes `X-User-*`.
- Les en-têtes `X-User-*` ne sont pas authentifiés par ce serveur : n'importe quel client qui les envoie fixe la provenance (`created_by` / `updated_by`). Ne jamais exposer ce serveur directement à des clients non fiables.

### Qualité
- Tester en démarrant réellement le serveur et en appelant `/api/health` ; un import qui passe ne prouve pas que l'app démarre.
- Pas de nouvelle dépendance sans la signaler (et l'ajouter à `requirements.txt`, volontairement minimal : seul `prefect` y figure, épinglé ; il apporte déjà `asyncpg`, `fastapi` et `uvicorn`).
- **Mise à jour de Prefect** : uniquement via `wf_prefect upgrade-prefect [version]` (sans argument = dernière version). La commande met à jour le pin, vérifie que les points d'extension du package `wf_prefect` existent encore et revient en arrière sinon. Ne pas éditer le pin à la main.

### UI
- Reprendre les composants de `ui-v2` (`../prefect-rbac/ui-v2`) plutôt que les réécrire : copie sélective, puis ajout dans `ui/NOTICE.md` (licence Apache 2.0, commit d'origine). Pas de dépendance aux paquets Vue `@prefecthq/*` (UI v1 supprimée en Prefect 3.10).
- L'UI ne fait qu'afficher selon les droits (`/me`) : toute la sécurité reste côté serveur.
- Après un changement de l'API (routes, schémas), relancer `npm run service-sync`.
- **`ui-v2` de Prefect à `/v2`, réservée aux admins** : elle ne s'adapte pas aux droits. Sa connexion (`identifiant:mot de passe` dans le champ mot de passe, encodé en Basic) est validée par `GET /api/admin/version`, une route `admin` : un compte sans le scope `admin` reçoit un 403 et ne peut pas se connecter. Ne pas ouvrir `/admin/version` à d'autres scopes. Après une montée de version de Prefect, vérifier `/v2/` et `/ui-settings` (format `UISettings`).

### Git
- `.gitignore` exclut `.venv/`, `__pycache__/`, `.sdk_telemetry/`, `.env`, `*.db` et les fichiers générés par Prefect (`profiles.toml`, `memo_store.toml`). Commits seulement sur demande.

## Points à préciser (à décider ensemble)
- Environnements cibles (dev / recette / prod) et mode de déploiement (service Windows, Docker, autre).
- Passage à plusieurs workers : la branche `workers > 1` de `src/wf_prefect/main.py` n'est qu'une **ébauche** (non testée, non supportée). Ne pas s'appuyer dessus ni la modifier sans demande ; le serveur tourne avec `workers = 1`.
