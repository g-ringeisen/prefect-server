# Conception — couche ACL par tags (côté serveur)

Statut : **approche validée** le 16/12/2026 (filtre SQL automatique, section 2.2) ; points de la section 6 tranchés. Prefect 3.9.6 installé. Implémenté dans `src/wf_prefect/rbac/acl/` ; matrice de tests : `tests/acl_matrix.py`.

## 1. Rappel des décisions

| Sujet | Décision |
|---|---|
| Architecture | Extension dans le process (`wf_prefect`), pas de fork ni de proxy séparé. |
| Modèle | RBAC (rôle → scopes : *ce qu'on peut faire*) **et** ACL (rôle → tags `ACL:*` : *sur quoi*). Les deux doivent passer. |
| Porteur des tags | Les **deployments**, déclarés dans le code (`to_deployment(tags=...)`, `prefect.yaml`). |
| Propagation | Deployment → flow run (Prefect fait l'union, l'appelant ne peut pas retirer). Task runs, logs, artifacts, états : via `flow_run_id`. Flow : visible si un de ses deployments l'est. |
| Rôles | Tags ACL d'un utilisateur = union de ceux de ses rôles. Drapeau explicite « voit tout » ; un seul rôle avec le drapeau suffit. |
| Objets sans tag ACL | Refusés aux utilisateurs soumis à l'ACL. |
| Écriture de tags `ACL:*` | Scope dédié requis. |

## 2. Le choix technique principal : où appliquer le filtre

### 2.1 Pourquoi pas la réécriture du corps des requêtes

C'était l'approche envisagée au départ (ajouter `tags.any_` dans les `/filter`). En regardant le code, elle a trois défauts :

- **Contournable** : chaque filtre Prefect a un champ `operator` (`and_` / `or_`). Un client qui envoie `"operator": "or_"` transforme le filtre ACL injecté en simple alternative.
- **Conflits** : si le client envoie déjà `flow_runs.tags.any_`, il faut fusionner sans changer le sens de sa requête.
- **Volume** : environ **80 routes** touchent des objets soumis à l'ACL (flows, deployments, flow runs, task runs, logs, artifacts, états, inputs, routes `/ui/*`, graphes, historiques). Chacune devrait être traitée à la main, et chaque montée de version peut en ajouter.

### 2.2 Proposition : un critère ajouté à chaque requête SQL (SQLAlchemy)

SQLAlchemy permet d'ajouter une condition à **toute requête ORM** qui touche une classe donnée, via l'événement `do_orm_execute` et l'option `with_loader_criteria`. C'est un point d'extension de SQLAlchemy : on ne modifie pas Prefect.

Principe :

1. Un middleware place le contexte ACL de l'utilisateur (`unrestricted`, `tags`) dans une `ContextVar`.
2. Un écouteur `do_orm_execute`, enregistré une fois sur `Session`, ajoute à chaque requête une condition par classe (voir 2.3) quand le contexte ACL est restreint.
3. Pas de contexte (services d'arrière-plan de Prefect : scheduler, late runs, automations…) ou contexte « voit tout » → rien n'est ajouté.

**Spike réalisé** (SQLAlchemy 2.1.9, version installée) : la condition s'applique bien à un `select` d'entités, à un `select` de colonnes, à un `count()` avec `select_from`, à une lecture par id (→ `None`, donc 404 sans révéler l'existence), aux jointures, et aussi aux `UPDATE` et `DELETE` ORM (0 ligne touchée). Elle **ne s'applique pas** aux requêtes écrites sur la table brute (`Model.__table__`). Dans `prefect/server/api` et `models`, une seule occurrence existe, un `insert` des états par le scheduler, donc sans effet sur la lecture.

Avantages :

- Une seule règle par type d'objet, au lieu d'un traitement par route.
- Couvre automatiquement les nouvelles routes de Prefect qui passent par l'ORM.
- Impossible à contourner par le contenu de la requête (`operator`, filtres imbriqués).
- Pagination, `count`, historiques et graphes restent cohérents.

Risques et parades :

- Une requête Prefect écrite sur la table brute échapperait au filtre → test de non-régression sur toutes les routes (section 7) et recherche de `__table__` dans `upgrade-prefect`.
- Coût SQL : `flow_run.tags` est en JSON sans index GIN → mesurer ; si besoin, ajouter un index dans **notre** chaîne de migrations (à décider : c'est un index sur une table de Prefect).

Si le spike échouait sur le vrai serveur, l'alternative de repli est la réécriture des corps de requête, en forçant `operator = and_` sur tout le chemin du filtre et en traitant chaque route.

### 2.3 Les règles par objet

Notation : `T` = tags ACL de l'utilisateur ; `has_any(T)` = « au moins un tag en commun ».

| Objet (classe ORM) | Visible si |
|---|---|
| `Deployment` | `deployment.tags has_any(T)` |
| `FlowRun` | `flow_run.tags has_any(T)` (contient déjà les tags du deployment) |
| `Flow` | existe un deployment visible de ce flow, **ou** un flow run visible de ce flow. Un flow sans deployment ni flow run n'est visible que des rôles « voit tout » (voir 6.1). |
| `TaskRun` | `flow_run_id` visible (les task runs sans flow run sont refusés) |
| `Log` | `flow_run_id` visible |
| `Artifact`, `ArtifactCollection` (routes `/artifacts/latest/*`) | `flow_run_id` visible |
| `FlowRunState`, `FlowRunInput` | `flow_run_id` visible |
| `TaskRunState` | `task_run_id` visible |
| `DeploymentSchedule` | `deployment_id` visible |

`flow_run_id` est facultatif sur `TaskRun`, `Log` et `Artifact` : un objet sans flow run (log ou artifact créé hors d'un run) est refusé aux utilisateurs restreints.

Les work pools, work queues, blocks, variables, limites de concurrence et automations ne sont **pas** soumis à l'ACL : seuls les scopes s'appliquent (voir 5).

## 3. Contrôles à l'écriture

Le filtre SQL protège la lecture et la modification d'objets existants. Les **créations** et le **contenu** des écritures demandent un contrôle sur le corps de la requête, beaucoup plus simple : pas de réécriture, un refus 403 avec un message clair.

| Route | Contrôle |
|---|---|
| `POST /deployments/`, `PATCH /deployments/{id}` | Si les tags `ACL:*` changent par rapport à l'existant → scope `manage_acl_tags` requis. Sans ce scope, création acceptée seulement si les tags `ACL:*` ⊆ `T` et non vides. |
| `POST /flow_runs/` (run sans deployment) | Tags `ACL:*` ⊆ `T`. Sans tag `ACL:*` : si l'utilisateur n'a qu'un tag ACL, il est ajouté au corps de la requête ; s'il en a plusieurs, 403 avec un message demandant `with tags("ACL:...")` (sinon le run serait invisible pour son propre lanceur et le moteur échouerait en le relisant). |
| `POST /deployments/{id}/create_flow_run` (et `/bulk`) | Tags `ACL:*` ajoutés ⊆ `T` (Prefect fait l'union avec ceux du deployment). |
| `PATCH /flow_runs/{id}` | Modification des tags `ACL:*` → `manage_acl_tags`. |
| `POST /task_runs/` sans `flow_run_id` | Refusé aux utilisateurs restreints. |

Nouveau scope : `MANAGE_ACL_TAGS = "manage_acl_tags"`.

Le préfixe est configurable : variable `RBAC_ACL_TAG_PREFIX` (défaut `ACL:`), à documenter dans `.env.example`.

## 4. Modèle de données

Nouvelle révision Alembic `0003` sur `rbac_role` :

| Colonne | Type | Défaut |
|---|---|---|
| `acl_unrestricted` | `bool` | `false` pour les nouveaux rôles |
| `acl_tags` | JSON `list[str]` (tags complets, ex. `ACL:COMPTA`) | `[]` |

Dans la migration, les **rôles existants** passent à `acl_unrestricted = true`, pour qu'activer l'ACL ne bloque personne. Le `downgrade` supprime les deux colonnes.

API `/roles` : les schémas `RoleCreate` / `RoleUpdate` / `Role` exposent les deux champs.

## 5. Contexte ACL par requête

- `AuthBackend._for_account` charge, avec les scopes, `acl_unrestricted` et l'union des `acl_tags` des rôles (même requête).
- Résultat placé dans `scope["acl"]` : `AclContext(unrestricted: bool, tags: frozenset[str])`.
- Cas particuliers :
  - admin Basic (`RBAC_ADMIN_AUTH_STRING`) et scope `admin` → `unrestricted` ;
  - authentifié sans compte RBAC → restreint, aucun tag : ne voit rien ;
  - ACL désactivée (`RBAC_ENABLED` absent) → aucun contexte, aucun filtre.
- `GET /me` renvoie aussi `acl: {unrestricted, tags}` pour l'UI.

**Identités machine** : les workers interrogent `get_scheduled_flow_runs` et `work_queues/{id}/get_runs`. Leur compte de service doit avoir un rôle « voit tout », sauf si l'on veut volontairement qu'un worker ne prenne que les runs d'une équipe (le filtre SQL le permettrait).

**Canaux non couverts en phase 1** (réservés aux rôles « voit tout », par leurs scopes) :

- **Événements** (`/events/filter`, `/events/count-by`, WebSocket `/events/out`) : ils ne passent pas par les tables ACL. Phase 2 possible : filtrer sur les ressources liées `prefect.tag.ACL:*`.
- **WebSocket `/logs/out`**.
- **Automations** : elles s'exécutent côté serveur sans contexte utilisateur ; un utilisateur restreint pourrait créer une automation qui lance le deployment d'une autre équipe. Phase 1 : `manage_automations` réservé aux rôles « voit tout ». Phase 2 : vérifier à l'écriture que chaque deployment référencé est visible.
- **Blocks** : ils contiennent des secrets, mais restent hors ACL (scopes seulement). À rediscuter si des équipes doivent avoir des blocks séparés.

## 6. Points tranchés (16/12/2026)

1. **Flows orphelins** (sans deployment ni flow run) : visibles **uniquement par les rôles « voit tout »**.
   Conséquence : `POST /flows/` (appelé par `prefect deploy` et au lancement d'un run ad hoc) crée le flow puis le relit ; pour un utilisateur restreint, cette relecture ne le trouverait pas et l'appel échouerait. **Décision** : le filtre ACL est désactivé pour la seule route `POST /flows/`. Elle ne renvoie que le flow dont l'appelant a donné le nom ; le flow reste absent des listes et des lectures par id tant qu'il n'a pas de deployment ou de run visible. Sans cette exception, seuls les comptes « voit tout » (CI, admins) peuvent déployer ou lancer un flow nouveau.
2. **Lancement ad hoc sans tag ACL** : tag ajouté automatiquement si l'utilisateur n'en a qu'un ; sinon refus 403 lui demandant de choisir (`with tags("ACL:...")`). Voir section 3.
3. **Index GIN** : pas d'index au départ. Mesurer avec le filtre en place ; si besoin, l'ajouter dans notre chaîne de migrations.

## 7. Tests et maintenance

- **Matrice de non-régression** : données de test avec deux équipes (`ACL:A`, `ACL:B`), un objet sans tag, un run ad hoc. Pour chaque route de l'inventaire (section 8), vérifier ce que voient un utilisateur `A`, un utilisateur `B`, un utilisateur « voit tout » et l'admin (listes, `count`, accès par id → 404, modification → 404).
- **Garde-fou de montée de version** : un test liste toutes les routes de Prefect qui touchent une classe soumise à l'ACL et échoue si une route n'est pas classée. `upgrade-prefect` vérifie en plus que les classes ORM et colonnes utilisées (`Deployment.tags`, `FlowRun.tags`, `flow_run_id`…) existent toujours.
- Démarrage réel et `/api/health`, comme pour le reste du projet.

## 8. Organisation du code

Nouveau sous-package `src/wf_prefect/rbac/acl/`, un fichier par responsabilité :

| Fichier | Rôle |
|---|---|
| `context.py` | `AclContext`, `ContextVar`, lecture depuis `scope["acl"]`. |
| `criteria.py` | Écouteur `do_orm_execute` et règles par classe (section 2.3). |
| `middleware.py` | Place le contexte ACL dans la `ContextVar` pour la durée de la requête. |
| `write_guard.py` | Contrôles à l'écriture (section 3). |
| `routes.py` | Inventaire des routes soumises à l'ACL, utilisé par les tests et `upgrade-prefect`. |

Ordre des middlewares (de l'extérieur vers l'intérieur) : authentification → autorisation par scopes → contexte ACL → contrôles d'écriture → app Prefect.

### Inventaire des routes concernées (Prefect 3.9.6)

- **Couvertes par le filtre SQL** : `/flows/*`, `/deployments/*` (dont `schedules`, `create_flow_run`, `pause`/`resume`), `/flow_runs/*` (dont `graph`, `graph-v2`, `history`, `lateness`, `input`, `logs/download`, `labels`), `/task_runs/*`, `/logs/filter`, `/artifacts/*`, `/flow_run_states/*`, `/task_run_states/*`, `/ui/flows/*`, `/ui/flow_runs/*`, `/ui/task_runs/*`, `/deployments/get_scheduled_flow_runs`, `/work_pools/{name}/get_scheduled_flow_runs`, `/work_queues/{id}/get_runs`.
- **Contrôle à l'écriture en plus** : voir section 3.
- **Réservées aux rôles « voit tout » en phase 1** : `/events/*`, `/logs/out`, `/automations/*` (écriture), `/task_runs/subscriptions/scheduled`.
