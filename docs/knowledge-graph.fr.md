# Le Knowledge Graph de GUESS.ARC : à quoi il sert, comment le construire, comment savoir s'il est bon

- **Périmètre :** étape 4 de la pipeline (Knowledge Graph), et seulement elle. Les étapes voisines
  (Events en entrée, état narratif et fusion en sortie) ne sont décrites que là où elles touchent le KG.
- **État du projet (mis à jour le 1ᵉʳ décembre 2026) :** le KG n'est pas encore construit.
  L'extraction des Events (étape 3, spec #114) avance ticket par ticket :

  | Ticket | Contenu | État |
  |---|---|---|
  | #116 | Glossaire des Events, ADR 0004 (un Event par chapitre), Participants autorisés par chapitre | fusionné dans `main` |
  | #117 | Backend LLM interchangeable, cache des réponses | PR #138 (`events/llm-backend`) |
  | #118 | Découverte automatique des Event types sur 30 chapitres | PR #147 (`events/type-discovery`) : 90 candidats, [`event-type-candidates.md`](event-type-candidates.md) sur cette branche |
  | #119 | Revue humaine et gel de la Taxonomy v1 (`event_types.json`, ~10–15 types) | à faire |
  | #120 → #125 | Extraction d'un chapitre, échantillon de validation, annotation, scoring, choix du modèle, extraction complète 1–1193 | à faire |

  Les sorties de l'étape 3 seront dans `data/gold/events/runs/<selected_model>/events.jsonl` (§2.6).
  Tant que la Taxonomy v1 n'est pas gelée, **tous les noms d'Event types de ce document sont
  provisoires** : ils reprennent les candidats de #118.
- **Qualité :** `QUALITY.md` est remplacé par un registre d'exigences (`quality/`, venu de la
  branche `quality/requirements-history`, pas encore dans `main`). Les critères du KG y sont inscrits
  sous REQ-20 à REQ-23 (§5.1).
- **Présentation :** `knowledge-graph.fr.pptx` date d'avant cette mise à jour. Il ne contient ni le
  système de poids (§4.3 c), ni le contrat d'entrée (§2.6), ni les REQ.
- **Public :** l'équipe de développement et le client. Aucune connaissance préalable des graphes
  de connaissances n'est supposée.
- **Liste annotée des articles :** [knowledge-graph-articles.fr.md](knowledge-graph-articles.fr.md)

Les termes du domaine (Event, Entity, Participant, Registry(t), Revelation, Disguise…) restent en
anglais et ont le sens défini dans [CONTEXT.md](../CONTEXT.md).

### Comment lire ce document

Chaque affirmation importante porte une étiquette :

| Étiquette | Signification |
|---|---|
| **[Littérature]** | Affirmé ou démontré dans l'article cité. |
| **[Proposition]** | Choix que nous proposons pour le projet. Aucun article ne le démontre pour notre cas. |
| **[Hypothèse]** | Seuil chiffré ou attente que nous fixons nous-mêmes, à confirmer par la mesure. |
| **[Décision projet]** | Déjà décidé dans un ADR, dans `CONTEXT.md`, dans une spec d'issue ou dans le registre qualité (`quality/requirements/REQ-n.yaml`). |

---

## 1. Résumé

Un **Knowledge Graph** (graphe de connaissances, « KG ») est un ensemble de faits écrits sous la
forme *chose → relation → chose* : « Luffy → membre de → Équipage du Chapeau de paille ». Les choses
sont des nœuds, les relations sont des flèches entre eux [Hogan 2021].

Dans GUESS.ARC, le KG sert à **garder en mémoire, chapitre après chapitre, qui est lié à qui et de
quelle façon** : alliances, inimitiés, appartenance à un équipage, captivité, possession d'une arme ou
d'un fruit du démon, lieu où se trouve chacun. Les Events de l'étape 3 disent *ce qui s'est passé dans
un chapitre* ; le KG dit *où en sont les relations après tous les chapitres lus jusqu'ici*. C'est
cette situation accumulée que le GRU ne voit pas directement dans le texte d'un seul chapitre.

Ce que la littérature appuie :

- prédire les faits du pas de temps t+1 à partir d'une **suite de graphes** KG(1)…KG(t) est une tâche
  étudiée, appelée *prévision sur graphe de connaissances temporel*, et les modèles de référence
  encodent cette suite avec un réseau **récurrent**, la même famille que le GRU [Jin 2020 ; Li 2021] ;
- les relations entre personnages de fiction **évoluent** au fil du récit et peuvent être extraites de
  **résumés d'intrigue** [Srivastava 2016 ; Chaturvedi 2016 ; Iyyer 2016].

Ce que la littérature **ne prouve pas** : qu'un KG améliore la prédiction d'Events dans des résumés de
fiction. Les travaux de prévision sur KG temporel sont évalués sur de l'actualité géopolitique, avec
des centaines de milliers de faits, pas sur 1 193 chapitres d'un manga. Et une méthode très simple
(« ce qui est arrivé arrivera encore ») bat ou égale une partie des modèles publiés [Gastinger 2024].
Le KG doit donc **démontrer son utilité par une ablation** (voir §5, critère C9), pas être supposé utile.

Recommandation **[Proposition]** : un KG temporel à deux couches, construit uniquement à partir des
Events et du Registry(t), daté par chapitre de Revelation, résumé en un petit vecteur de
caractéristiques lisibles pour la fusion. Chaque Event d'un chapitre fait bouger les relations entre
ses Participants selon un **système de poids** (§4.3 c) qui tient compte de son Event type, de son
Event phase, du flashback et du nombre de Scenes. Ces poids sont rangés dans un fichier de
configuration lié à la version de la Taxonomy. Les méthodes plus lourdes (embeddings de graphe, GNN)
viennent ensuite, seulement si elles battent ce point de départ.

---

## 2. Rôle du KG dans la pipeline

### 2.1 Ce qui entre, ce qui sort

| | Contenu | Source |
|---|---|---|
| **Entrée** | KG(t−1) : le graphe obtenu au chapitre précédent (vide pour t = 1) | étape 4 elle-même, fichier `data/gold/kg/kg_{t−1}.json` |
| **Entrée** | Registry(t) : les Entities connues au chapitre t, avec leur Entity type | étape 2, `data/gold/entities/registry.jsonl` |
| **Entrée** | Les Events du chapitre t : Event type, Sources et Targets (orienté) ou Participants (non orienté), Scenes, Event phase, flashback | étape 3, lignes `chapter == t` de `data/gold/events/runs/<selected_model>/events.jsonl` (§2.6) |
| **Entrée** | Les poids et règles du KG pour la Taxonomy en vigueur | `configs/kg_weights.json` (§4.3 c) |
| **Sortie** | KG(t) : l'état de tout ce que le lecteur sait au chapitre t, dans `data/gold/kg/kg_{t}.json` | consommé par l'état narratif (étape 5) et la fusion (étape 6) |
| **Sortie** | ΔKG(t) : ce que le chapitre t a changé (nœuds ajoutés, faits ajoutés ou retirés, relations qui ont bougé), dans le même fichier | idem |

### 2.2 Un KG incrémental : KG(t) se construit à partir de KG(t−1)

**[Proposition]** KG(t) n'est pas le graphe des seules relations du chapitre t. C'est un **état** qui
s'enrichit :

```
KG(t) = KG(t−1)
        + nœuds des Entities qui entrent dans Registry(t)
        + nœuds des Events du chapitre t
        + faits d'état ajoutés par ces Events  (ex. MEMBRE_DE)
        − faits d'état retirés par ces Events  (ex. fin de captivité)
        + mise à jour de la relation de chaque paire concernée  (polarité, compteurs)
```

Exemple : Zoro rejoint l'équipage au chapitre a. Le fait `Zoro –MEMBRE_DE→ Chapeau de paille`
reste dans KG(a+1), KG(a+2)…, même dans les chapitres où Zoro n'apparaît pas, jusqu'à un Event qui le
retire. Un graphe qui ne contiendrait que les faits du chapitre l'aurait oublié dès le chapitre a+1.

**Stockage : un fichier par chapitre.** Chaque `kg_NNNN.json` contient l'état complet KG(t) et le
changement ΔKG(t). Il est écrit une fois, à partir de `kg_{t−1}` et des Events du chapitre t, puis
jamais réécrit. Format détaillé en §4.4.

**Ce que fait la littérature, et pourquoi on s'en écarte.** Dans les modèles de prévision de
référence, le graphe du pas t ne contient que les faits **survenus** à t. C'est le réseau récurrent
qui porte la mémoire du passé **[Littérature]** [Jin 2020 ; Li 2021]. Leurs données (actualité
géopolitique) sont denses : les mêmes acteurs interagissent presque à chaque pas. Dans un récit en
chapitres, les interactions sont rares et discontinues. Un personnage absent dix chapitres n'a pas
perdu ses relations. Les travaux sur la fiction reconstruisent donc un état des relations entre
deux interactions [Bost 2016], et un modèle qui accumule l'historique d'une relation la prédit mieux
[Chaturvedi 2016] **[Littérature]**. Aucun article ne compare les deux options pour la prédiction :
c'est à mesurer.

**Ce qu'on donne à la fusion [Proposition] :** les deux vues.

| Vue | Contenu | Ce qu'elle apporte au GRU |
|---|---|---|
| **KG(t)**, état cumulé | Les faits vrais et l'état de chaque relation au chapitre t | La mémoire longue que le GRU perd sur des centaines de chapitres |
| **ΔKG(t)**, changement | Ce que le chapitre t a ajouté, retiré ou fait bouger | Le format des articles de référence [Jin 2020 ; Li 2021], et le signal « ce qui vient de bouger » |

L'ablation (critère C9) compare trois variantes : ΔKG seul, KG(t) seul, et les deux ensemble.

### 2.3 Pourquoi un graphe en plus des Events et du texte

Trois informations sont difficiles à obtenir à partir des seuls Events d'un chapitre ou de son vecteur
de texte :

1. **La persistance.** Zoro reste membre de l'équipage même dans les chapitres où il n'apparaît pas. Un
   Event ne dit que ce qui change ; le graphe garde ce qui dure. Les travaux sur les réseaux de
   personnages de séries télévisées montrent que les interactions observées sont rares et
   discontinues, et qu'il faut lisser dans le temps pour obtenir un état des relations à chaque instant
   **[Littérature]** [Bost 2016 ; Labatut & Bost 2019].
2. **L'évolution d'une relation.** Une paire de personnages peut passer d'amis à ennemis. Modéliser cette
   trajectoire, plutôt qu'une étiquette fixe, est l'objet de [Chaturvedi 2016] et [Iyyer 2016]
   **[Littérature]**. Dans le KG, chaque relation a donc une date de début et, le cas échéant, une date
   de fin.
3. **La structure de groupe.** La nature d'une relation dépend du reste du groupe (les alliés de mes
   alliés…). Sur des résumés de films, prédire la polarité de toutes les relations d'un récit
   ensemble, plutôt que paire par paire, réduit l'erreur de plus de 30 % **[Littérature]**
   [Srivastava 2016]. Un graphe rend cette structure explicite.

### 2.4 Le lien avec le GRU

La tâche visée par la pipeline, prédire les faits du chapitre t+1 à partir des chapitres 1…t, correspond
à ce que la littérature appelle la **prévision sur KG temporel** (*temporal KG forecasting*) : un KG
temporel est une suite de graphes, un par pas de temps, et l'on prédit les faits du pas suivant
**[Littérature]** [Li 2021]. Les modèles de référence de cette tâche, RE-NET [Jin 2020] et RE-GCN
[Li 2021], combinent :

- un module qui **résume le graphe d'un pas de temps** (agrégation des voisins d'un nœud),
- un module **récurrent** qui enchaîne ces résumés dans le temps.

C'est la même architecture que notre pipeline : le KG résume la situation au chapitre t, le GRU
(étape 7) enchaîne les chapitres. L'idée d'encoder l'information temporelle d'un KG avec un réseau
récurrent remonte au moins à [García-Durán 2018] **[Littérature]**.

> **Limite.** Ces modèles apprennent le graphe et la récurrence *ensemble*, de bout en bout. Notre
> pipeline les sépare (KG → fusion → GRU). Aucun article cité ne montre que cette séparation donne
> les mêmes résultats. C'est un choix de simplicité et de lisibilité **[Proposition]**.

### 2.5 Ce que le KG ne doit jamais contenir

KG(t) ne contient que ce que le lecteur sait au chapitre t, daté de sa Revelation **[Décision projet]**
(ADR 0002 ; REQ-15 pour le Registry, REQ-10 pour le design du GRU). Concrètement, les attributs de
fin d'histoire des fichiers du wiki (affiliation, status, bounty, relationships) n'y entrent pas, et
un Disguise reste un nœud distinct jusqu'à sa Revelation. Une fuite de l'avenir gonflerait les
scores ; les protocoles d'évaluation incohérents sont un problème documenté de la prévision sur KG
temporel **[Littérature]** [Gastinger 2023].

Deux points s'ajoutent pour le KG :

- **Les poids se calibrent sur les seuls chapitres d'entraînement.** Régler γ ou les poids des Event
  types en regardant les chapitres de test serait une fuite, au même titre qu'un fit sur le test
  (REQ-10).
- **Le KG du chapitre t ne sert jamais de cible.** Les cibles du chapitre t+1 sont ses Events
  (étape 9). KG(t+1) n'est construit qu'après coup, pour le pas suivant.

### 2.6 Ce que l'étape 3 fournit au KG (contrat d'entrée)

Ce que le KG reçoit de l'étape 3 est fixé par la spec #114, ADR 0004 et `CONTEXT.md` **[Décision
projet]** :

| Point | Ce que dit l'étape 3 | Conséquence pour le KG |
|---|---|---|
| **Fichier** | Une ligne par Event dans `runs/<model>/events.jsonl`. Les étapes suivantes lisent le dossier du modèle nommé par le réglage `selected_model` (#124), sans copie | `load_events(t)` filtre `chapter == t` dans ce fichier. `built_from` enregistre `selected_model` |
| **Champs** | `chapter`, `scenes`, `event_type`, `directed`, `sources` + `targets` (orienté) ou `participants` (non orienté), `phase`, `flashback`, `prompt_version`, `taxonomy_version` | Ni lieu, ni extrait de texte. La preuve d'un fait est l'Event et ses `scenes`, que l'on retrouve dans le Long Summary. Un lieu n'apparaît que comme Participant de type Place |
| **Participants** | Toujours des Canonical names de Registry(t), limités aux Entities mentionnées dans le chapitre et au Cast. Un Event avec un Participant hors liste est rejeté et journalisé, jamais corrigé | Tout nœud cité par un Event existe dans Registry(t). C3 le vérifie quand même |
| **Un Event par chapitre** (ADR 0004) | Un combat sur dix chapitres donne dix Events, sans identifiant commun, chacun avec une Event phase `start`, `ongoing` ou `end` déduite du texte du chapitre | Le KG ne relie pas les Events entre chapitres. Le facteur de phase (§4.3 c) évite qu'un long combat compte dix fois |
| **Dédoublonnage** | Dans un chapitre, le même Event (même type, mêmes Participants) vu dans plusieurs Scenes n'est écrit qu'une fois, avec la liste de ses Scenes | La clé (chapitre, type, Participants) est unique dans un chapitre et sert d'identifiant d'Event (§4.4). Le nombre de Scenes mesure l'importance de l'Event dans le chapitre |
| **Flashback** | Extrait et marqué `flashback: true`. Jamais une cible de prédiction | Il entre dans KG(t) comme connaissance acquise au chapitre t, avec des règles restreintes (§4.3, principe 2) |
| **Taxonomy** | Liste fermée, figée et versionnée (`event_types.json`), sans type `Other`. Tout changement oblige à tout réextraire | Les poids et les règles du KG sont liés à `taxonomy_version`. Un changement de Taxonomy oblige à reconstruire le KG |
| **Qualité attendue** | Seuils proposés pour l'extraction (correspondance stricte) : précision ≥ 0,80, rappel ≥ 0,60, kappa ≥ 0,6 (#114, #124 ; à inscrire dans REQ-19) | Environ un Event sur cinq peut être faux : aucun Event isolé ne doit pouvoir renverser une relation (§4.3 c) |

---

## 3. Définition et structures possibles

### 3.1 Définition

Un KG est un graphe de données destiné à accumuler et transmettre des connaissances du monde réel, dont
les nœuds représentent des entités et les arêtes des relations entre elles **[Littérature]**
[Hogan 2021]. Un fait de base est un **triplet** (sujet, relation, objet). Un **KG temporel** ajoute le
temps à chaque fait : un quadruplet (sujet, relation, objet, date), ou une période de validité
[début, fin] **[Littérature]** [Leblay & Chekol 2018 ; Ji 2022 ; Cai 2023].

### 3.2 Comparaison des structures

| Structure | Forme d'un fait | Ce qu'elle sait faire | Ce qu'elle perd | Références | Adaptée à GUESS.ARC ? |
|---|---|---|---|---|---|
| **Graphe statique de triplets** | (Luffy, membre_de, Chapeau de paille) | Simple ; modèle de base de tout KG | Le temps : pas de « depuis quand », pas de fin de relation | [Hogan 2021 ; Bordes 2013] | Non seul : One Piece est un récit qui change |
| **Graphe de propriétés** (*property graph*) | Arêtes et nœuds portent des attributs clé-valeur (chapitre, preuve, poids) | Annoter chaque fait avec sa provenance et sa date | Pas de sémantique formelle standard | [Hogan 2021] | Oui, comme format de stockage |
| **KG temporel par horodatage** | (Luffy, combat, Kuro, ch. k) | Faits ponctuels datés ; tâche de prévision bien étudiée | Les états qui durent doivent être reconstruits | [Leblay & Chekol 2018 ; Jin 2020 ; Li 2021] | Oui, pour les Events |
| **KG temporel par intervalles** | (Zoro, membre_de, Chapeau de paille, [ch. a, —)) | États qui durent, avec ouverture et fermeture | Il faut des règles pour fixer les bornes | [Leblay & Chekol 2018 ; Cai 2023] | Non : bon pour des faits vrais/faux, mais déforme les relations entre personnages, qui évoluent progressivement (§4.3) |
| **Suite de snapshots** KG(1)…KG(t) | Un graphe complet par pas de temps | Correspond exactement à « un état par chapitre » | Redondant si on stocke chaque copie | [Li 2021 ; Jin 2020] | **Oui, retenu** : un fichier par chapitre, comme le reste du projet |
| **KG centré sur les événements** | L'Event est un nœud, relié à ses Participants, son lieu, sa date | Garde les Events à n Participants sans les découper en paires | Graphe plus gros, requêtes plus longues | [Rospocher 2016 ; Gottschalk & Demidova 2018 ; Guan 2022] | Oui : nos Events ont 1 à n Participants |
| **KG hyper-relationnel** (qualificatifs) | Triplet + paires (rôle : valeur), comme Wikidata | Garder le contexte d'un fait ; améliore la prédiction de liens par rapport aux triplets seuls | Moins d'outils et de modèles disponibles | [Rosso 2020 ; Galkin 2020] | Équivalent au centré-événements pour nous |
| **Réseau de personnages** (co-occurrence, interaction) | (Luffy, co-apparaît, Nami, poids) | Facile à extraire ; mesures de centralité éprouvées | Ne dit pas la *nature* de la relation | [Elson 2010 ; Labatut & Bost 2019] | Oui, comme couche secondaire, gratuite via le Cast |

### 3.3 Ce qu'on retient **[Proposition]**

Une **suite de snapshots** KG(1), KG(2)…, un fichier par chapitre, chacun étant un graphe de
propriétés qui contient :

- les **Events** cités par leur identifiant : chaque fait et chaque relation renvoie aux Events qui
  l'ont créé, avec leurs Participants et leurs rôles. Rien de ce qui a été extrait n'est perdu ;
- des **faits d'état** vrais ou faux à ce chapitre (membre de, captif de, possède, se trouve à…) ;
- pour chaque paire d'Entities, l'**état de leur relation** : une polarité entre hostile et
  coopérative, et des compteurs d'Events. Cette valeur évolue à chaque chapitre ; elle n'a ni début
  ni fin ;
- une **couche de co-apparition**, issue directement du Cast de chaque chapitre.

Pourquoi une trajectoire plutôt que des périodes pour les relations entre personnages : une relation
de fiction n'est pas un interrupteur. Elle se dégrade et se répare progressivement [Chaturvedi 2016 ;
Iyyer 2016]. Les articles cités valident chaque structure séparément, pas leur combinaison sur un récit
de fiction. Le détail est en §4.3 et le format en §4.4.

---

## 4. Adaptation à One Piece

### 4.1 Nœuds

| Nœud | Origine | Attributs datés (valeur, chapitre de Revelation) |
|---|---|---|
| Character | Registry(t), Entity type Character | statut (vivant, blessé, mort), Titles portés, pouvoirs révélés, dernier chapitre d'Appearance |
| Group | Registry(t) | — |
| Place | Registry(t) | — |
| Ship, Devil Fruit, Weapon, Object | Registry(t) | détenteur courant (via la relation POSSEDE) |
| Event | étape 3 | Identifiant (§4.4), Event type, `directed`, chapitre, `scenes`, Event phase, `flashback`, `taxonomy_version` |

Règles **[Décision projet]** (CONTEXT.md, ADR 0002) : un nœud n'existe dans KG(t) qu'à partir de sa
première Mention ou Appearance ; un Title est un attribut, jamais un nœud ; un Concept (Haki,
« Pirate ») n'est jamais un nœud ; un Disguise est un nœud distinct jusqu'à sa Revelation. Les
Disguises confirmés et leur chapitre de Revelation viennent du Registry (`reference/disguises.csv`,
#136, PR #145), pas des Events.

### 4.2 Schéma

```mermaid
graph LR
  E((Event orienté)) -- SOURCE --> C1[Character]
  E -- TARGET --> C2[Character]
  E2((Event non orienté)) -- PARTICIPANT --> G[Group]
  E2 -- PARTICIPANT --> P[Place]

  C1 == "RELATION (polarité +0,9)" === C2
  C1 == "RELATION (polarité −0,8)" === C3[Character]
  C1 -- MEMBRE_DE --> G
  C3 -- CAPTIF_DE --> G
  C1 -- POSSEDE --> W[Weapon / Devil Fruit / Ship / Object]
  C1 -- SE_TROUVE_A --> P
  C1 -- PARENT_DE --> C2
  C4[Disguise] -- MEME_QUE --> C2
  C1 -. CO_APPARAIT .- C2
  P -- SITUE_DANS --> P2[Place]
```

Traits simples : faits d'état, présents ou absents dans KG(t). Traits doubles : relation entre deux
Entities, avec une polarité qui évolue à chaque chapitre. Pointillés : co-apparition. Chaque élément
garde les identifiants des Events qui le justifient. Format exact en §4.4. Un Event orienté relie ses
Sources et ses Targets ; un Event non orienté relie ses Participants sans rôle.

### 4.3 Deux sortes de liens, deux représentations **[Proposition]**

Tous les liens ne se comportent pas de la même façon :

- certains sont **vrais ou faux** à un chapitre donné : Zoro *est* membre de l'équipage ou ne l'est
  pas, Robin *est* captive ou ne l'est pas ;
- la **relation entre deux personnages** n'est pas de cette nature. Elle se dégrade, se répare,
  mélange rivalité et respect. La couper en périodes « alliés de a à b, ennemis de b à c » la déforme.
  La littérature sur la fiction la représente d'ailleurs comme une **trajectoire** qui évolue à chaque
  étape du récit, et non comme une étiquette avec une date de début et de fin **[Littérature]**
  [Chaturvedi 2016 ; Iyyer 2016]. Chez [Iyyer 2016], l'état d'une relation à un instant est un
  *mélange* de plusieurs descripteurs, pas une seule catégorie.

On utilise donc deux représentations. Les deux sont **dérivées des Events** par des règles
déterministes. Les rôles sont ceux de `CONTEXT.md` : un Event orienté a des `sources` (qui agit) et
des `targets` (qui subit) ; un Event non orienté a seulement des `participants`.

#### a) Faits d'état : présents ou absents dans KG(t)

Les noms d'Event types ci-dessous sont les **candidats de #118**, pas la Taxonomy v1. La table sera
reprise après le gel (#119). Les règles sont rangées dans `configs/kg_weights.json` avec les poids
(§4.3 c), pour qu'un changement de Taxonomy se règle dans un seul fichier.

| Fait | Domaine → portée | Ajouté par | Retiré par |
|---|---|---|---|
| MEMBRE_DE | Character → Group | `joining_organization` : chaque Source devient membre du Group Target | `resignation` ; `betrayal` dont une Target est le Group. **Lacune :** aucun candidat ne décrit un départ simple |
| CAPTIF_DE | Character → Character/Group | `capture` : chaque Target devient captive des Sources | `liberation` ou `rescue` (Targets libérées) ; `escape` (Sources évadées) |
| POSSEDE | Character → Weapon/Devil Fruit/Ship/Object | `item_handover` (les Targets reçoivent l'objet) ; `theft` (les Sources le prennent) | Le même objet acquis par un autre. **Lacune :** aucun candidat pour « mange un Devil Fruit » |
| SE_TROUVE_A | Character/Group/Ship → Place | `arrival`, seulement si l'Event a exactement un Participant de type Place | Un autre `arrival` ailleurs. Sinon, le fait reste avec son `since` |
| STATUT | Character → valeur | `killing` → mort (Targets) ; `defeat` → vaincu (Targets) ; `injury` → blessé (Targets) ; `presumed_death` → présumé mort | `healing` retire « blessé ». « vaincu » n'est valable que pour le chapitre t ; il ne persiste que dans les `counts` |
| TITLE | Character → valeur | **Lacune :** aucun candidat (ancien `status_change`) | `resignation` |
| MEME_QUE | Disguise → Character | Revelation du Disguise dans Registry(t) (#136), pas un Event | jamais : un lien révélé reste |
| PARENT_DE | Character → Character | **Lacune :** `identity_reveal` et `secret_revelation` ne disent pas *ce qui* est révélé (voir plus bas) | jamais |
| SITUE_DANS | Place → Place | invariant (ADR 0002) | jamais |

Les faits sont **idempotents** : un `capture` répété en `ongoing` sur trois chapitres ne crée qu'un
seul fait CAPTIF_DE, dont `since` reste le premier chapitre et dont `evidence` s'allonge. Une Event
phase `end` ne retire jamais un fait à elle seule : seul un Event du type contraire le retire (un
`capture` en `end` ne veut pas forcément dire que la captivité est finie).

Un fait retiré au chapitre t n'apparaît plus dans KG(t), mais il reste dans tous les fichiers des
chapitres précédents, et le fichier du chapitre t indique qu'il a été retiré (§4.4).

#### b) Relation entre deux Entities : une trajectoire, mise à jour à chaque chapitre

Pour chaque paire d'Entities de type Character ou Group qui ont déjà été Participants d'un même
Event, KG(t) contient un **état de la relation** au chapitre t, qui n'a ni début ni fin. Les Places,
Objects, Ships, Weapons et Devil Fruits n'ont pas de relation : ils n'alimentent que les faits
d'état. La paire est rangée dans l'ordre alphabétique des Canonical names (`a` < `b`).

| Champ | Sens |
|---|---|
| `polarity` | Entre −1 (hostile) et +1 (coopérative), calculée à partir de `score` (§4.3 c). La polarité coopérative / non coopérative est la dimension étudiée par [Srivastava 2016] et [Chaturvedi 2016] |
| `score` | Score cumulé avant le `tanh`, gardé pour pouvoir reprendre la construction au chapitre suivant |
| `counts` | Nombre brut d'Events de chaque type entre les deux depuis le début, séparés selon le sens : `a_to_b` (a Source, b Target), `b_to_a`, `together` (Event non orienté, ou même côté d'un Event orienté). Exemple : `{"a_to_b": {"attack": 3}, "b_to_a": {"defeat": 1}, "together": {}}` |
| `counts_start` | Même chose, en ne gardant que les Events en phase `start` : ce qui commence vraiment, pas ce qui continue (ADR 0004) |
| `recent` | Compteurs par type atténués avec γ (§4.3 c) : un résumé de la relation qui s'efface lentement, en plusieurs dimensions (un mélange de descripteurs, comme chez [Iyyer 2016]) |
| `first_interaction`, `last_interaction` | Premier et dernier chapitre où ils ont été Participants d'un même Event |
| `evidence` | Identifiants des derniers Events qui ont fait bouger la relation (les 10 derniers au plus) |

Le lien `Luffy –allié→ Zoro` du schéma de la pipeline devient : *la paire (Luffy, Zoro) a une polarité
fortement positive au chapitre t*.

**Couche de co-apparition.** Même principe, sans Event : pour chaque paire de Characters, le nombre de
chapitres où ils sont dans le même Cast, et le dernier chapitre où c'est arrivé [Elson 2010 ;
Labatut & Bost 2019]. Elle ne dépend pas de l'étape 3 : elle reste utilisable même si l'extraction
des Events est mauvaise.

#### c) Le système de poids : comment un Event du chapitre t fait bouger une relation **[Hypothèse]**

**Principe.** Chaque Event du chapitre t apporte une contribution à chaque paire qu'il touche. La
contribution dépend de quatre choses que l'étape 3 fournit déjà : l'Event type, l'Event phase, le
drapeau `flashback` et le nombre de Scenes. Le score d'une paire s'atténue d'un chapitre à l'autre,
lentement, pour qu'une relation ne s'efface pas quand les personnages sont absents [Bost 2016].

```
score_ab(t)    = γ × score_ab(t−1) + Σ  contribution(e, a, b)    (somme sur les Events e du chapitre t qui touchent a et b)
polarity_ab(t) = tanh(score_ab(t))

contribution(e, a, b) = w_rôle(e, a, b) × f_phase(e.phase) × f_flashback(e) × f_scenes(e) / √n_paires(e)
```

| Terme | Définition | Valeur de départ |
|---|---|---|
| `w_rôle` | Le poids de l'Event type `w_type[e.event_type]` si a et b sont de part et d'autre (une Source et une Target), ou si l'Event est non orienté. `w_même_côté` si a et b sont tous deux Sources ou tous deux Targets d'un Event orienté : agir ensemble, ou subir ensemble, rapproche | `w_même_côté = +0,2` |
| `f_phase` | Évite qu'un Event qui dure plusieurs chapitres (ADR 0004 : un Event par chapitre) compte autant de fois. `end` garde un poids plein car c'est souvent l'issue (qui a gagné) | `start` 1,0 · `ongoing` 0,3 · `end` 1,0 |
| `f_flashback` | Un Event en flashback est une connaissance nouvelle pour le lecteur, mais il décrit le passé de l'histoire, pas la relation d'aujourd'hui | 0,5 |
| `f_scenes` | Un Event présent dans plusieurs Scenes du chapitre (dédoublonné par l'étape 3) en occupe une plus grande part | `min(2, 1 + ln(nombre de Scenes))` |
| `n_paires` | Nombre de paires que l'Event touche. Sans cette division, une bataille à 20 Participants (190 paires) écraserait toutes les relations du chapitre | — |
| `γ` | Atténuation par chapitre. Avec 0,99, la moitié de l'effet reste après environ 69 chapitres, ce qui correspond à l'ordre de grandeur d'un arc | 0,99 |

Les compteurs `recent` suivent la même règle sans poids de type :
`recent_ab[type](t) = γ × recent_ab[type](t−1) + f_phase × f_flashback × f_scenes`.

**Poids des Event types, à partir des candidats de #118.** Ces valeurs servent seulement à démarrer.
Elles seront refaites après le gel de la Taxonomy (#119) :

| Signe | Event types candidats et poids de départ |
|---|---|
| Hostile | `killing` −1,0 · `betrayal` −1,0 · `capture` −0,8 · `defeat` −0,7 · `attack` −0,5 · `fight` −0,4 · `deception` −0,4 · `threat` −0,4 · `challenge` −0,3 · `pursuit` −0,3 · `injury` −0,3 · `accusation` −0,3 · `taunt` −0,2 · `escape` −0,2 |
| Coopératif | `alliance` +1,0 · `protection` +0,8 · `rescue` +0,8 · `liberation` +0,8 · `reunion` +0,6 · `comfort` +0,5 · `hospitality` +0,5 · `healing` +0,5 · `warning` +0,3 · `item_handover` +0,3 · `information_sharing` +0,2 · `request` +0,1 · `order` +0,1 |
| Neutre (0) | `power_use`, `vow`, `identity_reveal`, `arrival`, `reprimand`, `planning`, `recollection`… Ils ne bougent pas la polarité, mais ils comptent dans `counts` et `recent` |

`reprimand` est volontairement neutre : chez One Piece, on se fait gronder surtout entre membres d'un
même équipage. `taunt` et `escape` sont faiblement négatifs : une moquerie ou une fuite ne fait pas
deux ennemis à elle seule.

**Pourquoi ces choix tiennent face au bruit de l'étape 3.** Avec une précision visée de 0,80, un
Event sur cinq peut être faux. Un Event isolé de poids maximal (|w| = 1, `start`, une Scene) fait
passer un score nul à une polarité de ±0,76. En revanche, sur une relation déjà établie (score ≈ 3,
polarité ≈ 0,995), le même Event ne la ramène qu'à tanh(2) ≈ 0,96. Il faut donc plusieurs Events
concordants pour renverser une relation installée. Cela règle aussi les combats d'entraînement
entre alliés : un `fight` en `ongoing` vaut −0,4 × 0,3 = −0,12.

**Le fichier `configs/kg_weights.json`.** Les poids, les facteurs et les règles des faits d'état
(§4.3 a) sont dans un seul fichier versionné, lié à une version de Taxonomy :

```json
{
  "taxonomy_version": "v1",
  "gamma": 0.99,
  "same_side": 0.2,
  "phase": {"start": 1.0, "ongoing": 0.3, "end": 1.0},
  "flashback": 0.5,
  "max_scene_factor": 2.0,
  "types": {"attack": -0.5, "fight": -0.4, "defeat": -0.7, "rescue": 0.8, "power_use": 0.0},
  "facts": {"capture": {"adds": "CAPTIF_DE", "subject": "targets", "object": "sources"}}
}
```

Règles **[Proposition]** :

- la construction **refuse de démarrer** si `taxonomy_version` diffère de celle des Events, ou si un
  type de `event_types.json` n'a pas de poids. Comme il n'y a pas de type `Other`, un type oublié
  doit produire une erreur visible, pas un 0 silencieux. Un type neutre a un `0.0` écrit en toutes
  lettres ;
- une règle de fait d'état qui cite un type absent de la Taxonomy est aussi une erreur ;
- l'empreinte du fichier est écrite dans `built_from` de chaque `kg_NNNN.json` (§4.4).

**Calibration.** Les valeurs ci-dessus sont des choix de départ. On les règle **uniquement sur les
chapitres d'entraînement** (§2.5, REQ-10) :

1. sur la liste de référence de C8 (paires dont on connaît le signe à des chapitres donnés), chercher
   γ, `f_phase(ongoing)` et `w_même_côté` qui maximisent la part de polarités du bon signe ;
2. garder les poids des types à leurs valeurs de départ tant que la liste de référence est petite,
   pour ne pas les sur-ajuster ;
3. si la polarité n'aide pas dans l'ablation C9 alors que `recent` et `counts` aident, abandonner les
   poids à la main et laisser le modèle apprendre à partir des compteurs.

#### Principes communs

1. **L'absence n'efface rien.** Un personnage absent garde ses faits d'état et sa polarité : les
   interactions observées sont discontinues [Bost 2016]. Seule l'atténuation γ, très lente, agit.
2. **Les Events en flashback datent la connaissance, pas l'histoire** [Décision projet, ADR 0002 et
   `CONTEXT.md`]. Un Event `flashback: true` du chapitre t entre dans KG(t), marqué `in_flashback`.
   Il met à jour les `counts`, les `recent` et la polarité (facteur 0,5), et les faits **durables**
   (STATUT mort, PARENT_DE). Il ne crée ni ne retire jamais un fait **passager** (CAPTIF_DE,
   SE_TROUVE_A, POSSEDE, MEMBRE_DE) : une capture racontée en flashback ne fait pas de quelqu'un
   un captif aujourd'hui.
3. **Chaque fait et chaque relation gardent leurs preuves** : les identifiants des Events, et par eux
   le chapitre et les Scenes du Long Summary. C'est ce qui rend le KG vérifiable par un humain
   (critère C2).
4. **Rien n'est corrigé en silence.** Un Event que les règles ne savent pas traiter (par exemple un
   `arrival` avec deux Places) ne crée pas de fait. Il est compté dans `kg_quality.json` avec la
   raison.

**Lacune identifiée.** Les candidats `identity_reveal` et `secret_revelation` ne disent pas *ce
qui* est révélé (parenté, identité, trahison passée). Pour créer PARENT_DE, il faut soit un sous-type
dans la Taxonomy v1 (à proposer lors de la revue #119), soit une extraction ciblée sur ces seuls
Events. C'est le seul endroit où une extraction de relations dédiée paraît nécessaire. MEME_QUE n'en
a plus besoin : il vient des Disguises confirmés du Registry (#136).

### 4.4 Format de stockage : un fichier par chapitre **[Proposition]**

Même logique que le silver (`chapter_NNNN.md`) : **un fichier JSON par chapitre**, qui contient
l'**état complet** KG(t), pas seulement ce qui s'est passé dans le chapitre.

```
data/gold/kg/
├── kg_0001.json       # KG(1)
├── kg_0002.json       # KG(2) = KG(1) mis à jour avec les Events du chapitre 2
├── ...
├── kg_1193.json       # KG(1193)
├── kg_features.npz    # un vecteur de caractéristiques par chapitre, pour l'étape 6
└── kg_quality.json    # résultats des critères C1 à C6
```

#### Comment on le construit : une fonction, un chapitre à la fois

```python
def step(kg_prev: dict, events_t: list[dict], registry_t: dict, cast_t: set[str],
         weights: KgWeights, t: int) -> dict:
    """KG(t) à partir de KG(t−1), des Events du chapitre t, de Registry(t), du Cast du chapitre t
    et des poids (§4.3 c). Rien d'autre."""

weights = load_weights("configs/kg_weights.json")        # refuse une Taxonomy qui ne correspond pas
events = load_events(selected_model)                     # runs/<selected_model>/events.jsonl
kg = empty_kg()
for t in range(1, last_chapter + 1):
    kg = step(kg, events.of_chapter(t), load_registry(t), load_cast(t), weights, t)
    write_json(f"data/gold/kg/kg_{t:04d}.json", kg)   # écrit une fois, jamais réécrit
```

La fonction `step` ne reçoit **physiquement** que le chapitre t et l'état précédent. Elle ne peut pas
lire l'avenir. C'est la garantie principale contre la fuite, plus simple et plus sûre qu'un filtre
sur des dates. Les poids sont les mêmes pour tous les chapitres : ils ne dépendent pas de t.

#### Contenu d'un fichier

```json
{
  "chapter": 41,
  "built_from": {"commit": "abc1234", "selected_model": "anthropic:claude-…",
                 "taxonomy_version": "v1", "prompt_version": "events-v1",
                 "events_sha256": "9c1e…", "weights_sha256": "41d0…"},
  "nodes": [
    {"id": "Roronoa Zoro", "entity_type": "Character", "first_seen": 3, "last_seen": 41}
  ],
  "facts": [
    {"fact": "MEMBRE_DE", "source": "Roronoa Zoro", "target": "Straw Hat Pirates",
     "since": 6, "in_flashback": false, "evidence": ["E0006-joining_organization-5b2e90aa"]},
    {"fact": "STATUT", "source": "Kuro", "target": "vaincu",
     "since": 41, "in_flashback": false, "evidence": ["E0041-defeat-3f9a1c2b"]}
  ],
  "pairs": [
    {"a": "Kuro", "b": "Monkey D. Luffy", "polarity": -0.83, "score": -1.19,
     "counts": {"a_to_b": {"attack": 2}, "b_to_a": {"attack": 2, "defeat": 1}, "together": {"fight": 3}},
     "counts_start": {"a_to_b": {"attack": 1}, "b_to_a": {"defeat": 1}, "together": {"fight": 1}},
     "recent": {"attack": 2.6, "fight": 1.4, "defeat": 1.0},
     "first_interaction": 24, "last_interaction": 41,
     "evidence": ["E0040-fight-a07c41d3", "E0041-defeat-3f9a1c2b"]}
  ],
  "co_appearance": [
    {"a": "Monkey D. Luffy", "b": "Roronoa Zoro", "chapters_together": 33, "last_together": 41}
  ],
  "delta": {
    "nodes_added": [],
    "facts_added": [{"fact": "STATUT", "source": "Kuro", "target": "vaincu"}],
    "facts_removed": [],
    "pairs_changed": [{"a": "Kuro", "b": "Monkey D. Luffy", "polarity_before": -0.71, "polarity_after": -0.83}]
  }
}
```

*(Valeurs et numéros de chapitres illustratifs.)*

| Bloc | Ce qu'il contient |
|---|---|
| `nodes` | Les Entities de Registry(t), avec leur identifiant (Canonical name) et leur type |
| `facts` | Les faits d'état **vrais au chapitre t** (§4.3 a) |
| `pairs` | L'état de chaque relation au chapitre t (§4.3 b) |
| `co_appearance` | La couche de co-apparition |
| `delta` | ΔKG(t) : ce que le chapitre t a changé par rapport à `kg_{t−1}` |

**Comment les éléments sont reliés.** Rien n'est imbriqué : chaque Entity a un identifiant unique, son
Canonical name (le même que dans `registry.jsonl`), et un fait ou une paire cite simplement deux
identifiants. Le détail d'un Event reste dans `runs/<selected_model>/events.jsonl`.

**Identifiant d'un Event [Proposition].** `events.jsonl` n'a pas de champ `id`, et ADR 0004 exclut
tout identifiant d'un chapitre à l'autre. Dans un chapitre, en revanche, l'étape 3 dédoublonne les
Events par (Event type, Participants). Ce couple est donc unique, et on en tire un identifiant
stable, qui ne dépend pas de l'ordre des lignes :

```
E<chapitre sur 4 chiffres>-<event_type>-<8 premiers caractères du sha1 de
    json.dumps({"sources": triés, "targets": triés, "participants": triés, "flashback": …}, sort_keys=True)>
```

Exemple : `E0041-defeat-3f9a1c2b`. Le KG le calcule lui-même tant que l'étape 3 ne l'écrit pas. Le
plus sûr serait que #120 écrive ce même `id` sur chaque ligne de `events.jsonl`, pour que les
validateurs, le scoring et le KG citent tous le même identifiant.

#### Lire les KG pour le modèle

```python
import json

def load_kg(t: int) -> dict:
    with open(f"data/gold/kg/kg_{t:04d}.json", encoding="utf-8") as f:
        return json.load(f)

kg_t = load_kg(100)                                   # état au chapitre 100
window = [load_kg(t) for t in range(95, 101)]         # KG(95) … KG(100)
```

- **Différencier KG(t−5) et KG(t)** : ce sont deux fichiers ; on compare leurs `facts` et `pairs`, ou
  on lit les `delta` des chapitres intermédiaires.
- **L'historique dans KG(t)** : les `counts`, `first_interaction` et `since` résument tout le passé. Le
  détail d'un fait retiré se trouve dans les fichiers antérieurs et dans le `delta` du chapitre où il a
  été retiré.
- **Pour les calculs de graphe** (centralité, voisins), on charge `facts` et `pairs` dans `networkx`.

#### Coût en place **[Hypothèse]**

Chaque fichier répète l'état complet, donc la taille totale croît plus vite qu'avec un seul journal.
Avec quelques milliers de faits et de paires par chapitre en fin de série, on reste de l'ordre de
quelques centaines de Mo pour tous les chapitres, compressible avec gzip. Si cela devient gênant, on
peut ne garder qu'un état complet tous les 50 chapitres et les `delta` entre les deux. Le format de
lecture (`load_kg`) ne change pas.

#### `kg_features.npz` : ce que reçoit la fusion

Même structure que `chapter_embeddings.npz`, pour que l'étape 6 aligne les deux par numéro de chapitre :

| Clé | Forme | Contenu |
|---|---|---|
| `chapters` | (N,) int64 | Numéros de chapitre, triés |
| `features` | (N, d) float32 | Ligne i = caractéristiques calculées sur `kg_{chapters[i]}.json` seul |
| `feature_names` | (d,) str | Nom de chaque colonne, par exemple `n_MEMBRE_DE`, `mean_polarity_cast`, `n_pairs_turned_hostile`, `max_degree_cast`, `sum_recent_attack_cast` |
| `built_from` | () str | Commit, `selected_model`, `taxonomy_version`, `prompt_version` et empreintes des Events et des poids, pour la traçabilité (REQ-17, REQ-18) |

#### Le test qui prouve « ni fuite, ni information manquante »

La fonction `step` empêche déjà de lire l'avenir. On le vérifie par un **test de préfixe**
**[Proposition]** :

1. Construire les fichiers en ne donnant au constructeur **que les Events des chapitres 1…t**.
2. Les comparer aux fichiers `kg_0001.json` … `kg_{t}.json` de la construction complète.
3. Ils doivent être **identiques octet pour octet**.

Une différence signifie que la construction complète a utilisé une information postérieure à t (fuite)
ou en a perdu une. Le test se lance sur un échantillon de t (par exemple les chapitres de début et de
fin d'arc) et fait partie du critère C1.

### 4.5 Choix encore ouverts

**D'où viennent les relations ?**

| Option | Pour | Contre |
|---|---|---|
| **A. Dérivées des Events par règles** (recommandée pour la v1) | Aucun appel LLM en plus ; chaque relation est traçable jusqu'à un Event ; cohérent avec les cibles de prédiction | La qualité du KG est plafonnée par celle de l'étape 3 ; les relations jamais exprimées comme Event sont absentes |
| **B. Extraction dédiée** (LLM ou classifieur, sur les résumés) | Capte des relations implicites ; [Srivastava 2016] montre que c'est faisable sur des résumés | Coût, nouvelle source d'erreurs, et une seconde vérité à réconcilier avec les Events |

Recommandation **[Proposition]** : A, plus l'extraction ciblée sur `revelation`. Passer à B seulement
si le critère de rappel C7 échoue.

**Comment le KG entre-t-il dans la fusion (étape 6) ?**

| Option | Principe | Références | Risque principal |
|---|---|---|---|
| **1. Caractéristiques calculées** (recommandée pour commencer) | Un vecteur court par chapitre : nombre d'alliances et d'inimitiés actives, captifs, membres de l'équipage principal, nouvelles relations, relations fermées, centralité des personnages présents… | Mesures de réseau de personnages [Labatut & Bost 2019] | Choix manuel des mesures ; peut oublier un signal |
| **2. Embeddings de KG statiques** par snapshot | Vecteur appris par nœud (TransE, R-GCN), agrégé sur le Cast du chapitre | [Bordes 2013 ; Schlichtkrull 2018] | Réentraînement à chaque t pour éviter la fuite ; peu de faits pour apprendre |
| **3. Modèle de KG temporel** de bout en bout | Graphe et récurrence appris ensemble | [Jin 2020 ; Li 2021 ; Han 2021] | Conçu pour des données bien plus volumineuses ; remplace en partie le GRU |

Recommandation **[Proposition]** : option 1 d'abord, car elle est lisible, rapide et sans risque de
fuite par l'entraînement. Les options 2 et 3 ne valent l'effort que si elles battent l'option 1 dans
l'ablation (critère C9).

---

## 5. Critères de succès

Les critères C1 à C6 vérifient que le graphe est **bien construit** ; C7 et C8 qu'il est **juste** ;
C9 qu'il est **utile**. Les dimensions de qualité (exactitude, couverture, cohérence) suivent la
classification de [Hogan 2021] et [Zaveri 2016] ; l'évaluation par échantillon partiel annoté à la
main suit [Paulheim 2017] et [Gao 2019].

| # | Critère | Mesure | Seuil | Source du seuil |
|---|---|---|---|---|
| C1 | **Aucune fuite de l'avenir, aucune information perdue** | (a) Nombre d'éléments de `kg_{t}.json` qui citent un Event d'un chapitre > t, pour tout t ; (b) test de préfixe (§4.4) : différences entre les fichiers construits sur 1…t et ceux de la construction complète | **0** et **0** | [Décision projet] ADR 0002, REQ-10, REQ-15 ; enjeu documenté par [Gastinger 2023] |
| C2 | **Traçabilité** | Part des faits et des paires dont chaque identifiant d'`evidence` correspond à une ligne de `events.jsonl` du chapitre indiqué, avec ses Scenes | **100 %** | [Proposition] ; la provenance est un élément du contexte d'un KG selon [Hogan 2021] |
| C3 | **Intégrité des nœuds** | Part des nœuds qui sont un Canonical name de Registry(t) au chapitre où ils apparaissent | **100 %** | [Décision projet] CONTEXT.md, ADR 0002, REQ-15 |
| C4 | **Cohérence avec le schéma et la Taxonomy** | Nombre d'arêtes qui violent le domaine ou la portée (§4.3), de cycles dans SITUE_DANS, de relations fermées avant d'être ouvertes, de faits passagers créés par un flashback, d'Event types de `event_types.json` sans poids dans `configs/kg_weights.json` | **0** | [Hypothèse] ; la cohérence est une dimension de qualité chez [Hogan 2021 ; Zaveri 2016], sans seuil chiffré |
| C5 | **Reproductibilité** | Deux constructions successives depuis les mêmes Events et les mêmes poids donnent des fichiers identiques (même empreinte) | **identiques** | [Proposition], dans l'esprit de REQ-18 |
| C6 | **Monotonie de la couche Events** | Pour tout t, la couche Events de KG(t) est incluse dans celle de KG(t+1) | **100 % des t** | [Proposition] ; conséquence directe de la bronze append-only (ADR 0002) |
| C7 | **Exactitude des relations** | Précision estimée sur un échantillon aléatoire stratifié par type de relation, annoté à la main (relation vraie au chapitre indiqué ?) | **≥ 0,85**, intervalle de confiance à 95 % rapporté | Seuil : [Hypothèse]. Méthode d'échantillonnage avec garantie statistique : [Gao 2019] |
| C8 | **Rappel et dates des relations clés** | Sur une liste de référence écrite à la main (recrutements de l'équipage principal, parentés et Disguises révélés, alliances et rivalités d'arc majeures) : part des faits retrouvés au bon chapitre à ±1 près, et part des paires dont la polarité a le bon signe (coopérative ou hostile) aux chapitres de la liste | **≥ 0,80** retrouvées ; **≥ 0,80** bien datées | Seuils : [Hypothèse]. Référence partielle comme méthode d'évaluation : [Paulheim 2017] |
| C9 | **Utilité pour la prédiction** | Ablation sur le découpage chronologique de test : F1 et Précision@K du modèle avec KG (variantes ΔKG seul, KG(t) seul, les deux, §2.2), contre (a) le même modèle sans KG et (b) une baseline de récurrence (« les Events récents se répètent ») | Gain sur (a) et (b) dont l'intervalle de confiance bootstrap à 95 % (sur les chapitres de test) exclut 0 | Seuil : [Hypothèse]. Nécessité d'une baseline de récurrence : [Gastinger 2024] |

**Taille de l'échantillon pour C7.** Pour estimer une proportion à ±7 points avec 95 % de confiance dans
le pire cas (p = 0,5), il faut environ n = 1,96² × 0,25 / 0,07² ≈ 196 arêtes ; ±5 points demandent
environ 385 arêtes. Nous proposons **200 arêtes** stratifiées par type de relation, ce qui tient en une
demi-journée d'annotation **[Proposition]**.

**Accord entre annotateurs pour C7 et C8.** Si deux personnes annotent, mesurer leur accord sur une
partie commune de l'échantillon (au moins 50 arêtes **[Hypothèse]**). [Artstein & Poesio 2008]
rapportent la recommandation de Krippendorff : α ≥ 0,8 pour des conclusions fiables, 0,667 pour des
conclusions provisoires **[Littérature]**. Ce sont des conventions, pas des seuils démontrés ; sous
0,667, la définition des relations est trop floue et doit être reprise avant de mesurer C7.

### 5.1 Inscription dans le registre qualité

Les exigences de qualité ne sont plus dans `QUALITY.md`. Elles sont dans le registre `quality/` : un
Thread par Requirement (`quality/requirements/REQ-<n>.yaml`), une liste datée d'Entries que l'on ne
modifie jamais, seulement complétée (voir `quality/README.md`). Les vues `quality/CURRENT.md` et
`quality/OVERVIEW.md` sont générées par `python scripts/quality/regenerate.py`. L'outil local
`python scripts/quality/tool.py` permet de lire les Threads et d'enregistrer des Entries pendant la
réunion client.

Les critères de ce document y sont inscrits en **backlog** : une Entry `proposed` sans date de
livraison. Une exigence en backlog n'apparaît pas dans `CURRENT.md` tant qu'un sprint ne s'est pas
engagé dessus par une Entry `revised` qui fixe la `delivery`.

| Requirement | Titre | Critères | Récurrente |
|---|---|---|---|
| REQ-20 | KG(t) holds only what the reader knows at t | C1 | oui (tests) |
| REQ-21 | Every KG fact traceable to its Events | C2, C4, C5 | oui (tests) |
| REQ-22 | KG relations are correct | C7, C8 | non |
| REQ-23 | The KG improves the forecasts | C9 | non |

C3 (intégrité des nœuds) et C6 (monotonie) n'ont pas de Requirement à part : ce sont des tests
internes qui découlent de REQ-15 et de REQ-20.

Exigences voisines dont le KG dépend :

| Requirement | Lien avec le KG |
|---|---|
| REQ-10 (pas d'information du futur dans le design du GRU) | Calibrer les poids sur les seuls chapitres d'entraînement |
| REQ-15 (Registry limité à ce que le lecteur sait) | Les nœuds de KG(t) sont ceux de Registry(t) |
| REQ-17, REQ-18 (manifeste, reproductibilité) | `built_from` de chaque fichier et de `kg_features.npz` |
| REQ-19 (Events extraits et traçables) | Plafonne la qualité du KG. Les seuils de #124 (précision ≥ 0,80, rappel ≥ 0,60, kappa ≥ 0,6) doivent y entrer par une Entry `revised`, et non plus dans `QUALITY.md` comme le dit encore #124 |

---

## 6. Risques

### 6.1 Risques de construction

| Risque | Effet | Parade proposée |
|---|---|---|
| **Les erreurs de l'étape 3 se propagent.** Un Event mal typé ouvre ou ferme une mauvaise relation. | KG faux, et le GRU apprend sur un état faux | Preuves sur chaque arête (C2) ; mesurer C7 par type de relation pour voir quelle règle fautive corriger |
| **Faits d'état jamais retirés.** Un départ ou une libération peut ne pas être extrait comme Event. | Membres ou captifs « éternels » | Vérifier sur la liste de référence de C8 ; contrôler les faits très anciens sans Event récent |
| **Formule de polarité mal réglée** (poids des Events, γ). | Deux alliés passent pour ennemis après un combat d'entraînement, ou l'inverse | Garder les `counts` bruts dans chaque fichier ; calibrer les poids sur la liste de référence de C8, sur les chapitres d'entraînement seulement ; laisser le modèle utiliser `counts` et `recent` si la polarité n'aide pas |
| **Event phase subjective** (ADR 0004) : un combat repris après une pause peut être noté `start` ou `ongoing`. | Un même combat compte une ou plusieurs fois à plein poids | `f_phase(end)` et `f_phase(start)` bornés à 1 ; `counts_start` séparé ; le désaccord sur la phase se lit dans le kappa de #123 |
| **Changement de Taxonomy** : la v1 n'est pas gelée (#119), et toute nouvelle version oblige à tout réextraire. | Poids et règles qui citent des types disparus | Poids et règles liés à `taxonomy_version` ; la construction refuse une Taxonomy qui ne correspond pas (§4.3 c) ; reconstruction complète du KG à chaque nouvelle version |
| **Bruit de l'étape 3** (précision visée 0,80) et **Participants rejetés** (hors liste, jamais corrigés). | Relations fausses ou manquantes | Un Event isolé ne renverse pas une relation établie (§4.3 c) ; relire le nombre de Participants rejetés par arc (#125) avant de juger C7 |
| **Événements à beaucoup de Participants** (batailles, annonces au monde). | Des centaines de paires touchées par un seul Event | Division par √n_paires ; seuls Characters et Groups forment des paires |
| **Taille des fichiers** : chaque `kg_NNNN.json` répète l'état complet. | Disque et temps de chargement | Compression ; à défaut, un état complet tous les 50 chapitres et des `delta` entre les deux (§4.4) |
| **Revelations mal datées** : le résumé du wiki peut employer des formulations rétrospectives. | Fuite partielle de l'avenir | Limite déjà acceptée et documentée dans ADR 0002 ; C1 ne la détecte pas, il faut la garder en tête en lisant les scores |
| **Lacunes de la Taxonomy** : rien pour un départ d'équipage, un Title acquis, un Devil Fruit mangé ; `identity_reveal` ne dit pas ce qui est révélé. | Faits d'état jamais créés ou jamais retirés ; parentés absentes du KG | Proposer ces types (ou sous-types) lors de la revue #119 ; à défaut, extraction ciblée (§4.3) |

### 6.2 Risques pour la prédiction

| Risque | Effet | Parade proposée |
|---|---|---|
| **Redondance avec le vecteur de texte.** Le KG peut ne rien apprendre au GRU que le texte ne contienne déjà. | Aucun gain, complexité inutile | Ablation C9 ; si pas de gain, simplifier ou retirer le KG |
| **Le KG encode seulement « ce qui vient de se passer ».** | Le modèle se contente de répéter, comme la baseline de récurrence | Baseline de récurrence obligatoire dans C9 [Gastinger 2024] |
| **Circularité.** Les vraies cibles (étape 9) sont extraites par le même outil que les Events qui construisent le KG. | Le modèle apprend les biais de l'extracteur plutôt que l'histoire ; scores optimistes | Annotation manuelle d'un petit jeu de chapitres de test pour contrôler l'écart |
| **Peu de données.** 1 193 pas de temps, beaucoup d'Entities rares. | Les embeddings appris (options 2 et 3) sur-apprennent | Commencer par les caractéristiques calculées (option 1) |

### 6.3 Ce que la littérature ne prouve pas pour « résumés de fiction + GRU »

- **Aucun article trouvé ne prévoit les Events d'un récit de fiction à partir d'un KG temporel.** Les
  modèles de prévision sur KG temporel [Trivedi 2017 ; Jin 2020 ; Li 2021 ; Han 2021] sont évalués sur
  des bases d'actualité (ICEWS, GDELT) ou des bases encyclopédiques (Wikidata, YAGO). Les travaux sur
  la fiction [Elson 2010 ; Srivastava 2016 ; Chaturvedi 2016 ; Iyyer 2016 ; Bost 2016] *décrivent*
  les relations ; ils ne prédisent pas le chapitre suivant.
- **Aucun article ne mesure la séparation « KG puis GRU ».** Les références combinent graphe et
  récurrence dans un seul modèle entraîné de bout en bout.
- **Aucun article ne fixe de seuils de qualité de KG suffisants pour la prédiction.** Les surveys
  [Hogan 2021 ; Zaveri 2016 ; Paulheim 2017] définissent les dimensions et les méthodes de mesure, sans
  chiffre universel. Nos seuils C4, C7, C8 et C9 sont donc des hypothèses.
- **La valeur des modèles sophistiqués est elle-même discutée** : une baseline de récurrence se classe
  première ou troisième face à 11 méthodes sur trois des cinq jeux de données testés [Gastinger 2024].
  Il n'y a aucune raison de penser que notre cas fasse exception.
- **Taille des données.** Les jeux de prévision sur KG temporel comptent des centaines de milliers de
  faits ; notre KG sera bien plus petit. Rien dans la littérature citée n'indique comment les méthodes
  se comportent à cette échelle.

---

## 7. Bibliographie

Liste complète, avec liens et ce que chaque article justifie dans le projet :
[knowledge-graph-articles.fr.md](knowledge-graph-articles.fr.md). Toutes les références ont été vérifiées
le 17 novembre 2026 sur Crossref, arXiv, l'ACL Anthology ou le site de l'éditeur.

- **[Artstein & Poesio 2008]** Artstein, R., Poesio, M. Inter-Coder Agreement for Computational Linguistics. *Computational Linguistics* 34(4). https://doi.org/10.1162/coli.07-034-R2
- **[Bordes 2013]** Bordes, A., Usunier, N., García-Durán, A., Weston, J., Yakhnenko, O. Translating Embeddings for Modeling Multi-relational Data. *NeurIPS 2013*. https://papers.nips.cc/paper_files/paper/2013/hash/1cecc7a77928ca8133fa24680a88d2f9-Abstract.html
- **[Bost 2016]** Bost, X., Labatut, V., Gueye, S., Linarès, G. Narrative Smoothing: Dynamic Conversational Network for the Analysis of TV Series Plots. *ASONAM 2016*. https://doi.org/10.1109/ASONAM.2016.7752379
- **[Cai 2023]** Cai, B., Xiang, Y., Gao, L., Zhang, H., Li, Y., Li, J. Temporal Knowledge Graph Completion: A Survey. *IJCAI 2023*. https://doi.org/10.24963/ijcai.2023/734
- **[Chaturvedi 2016]** Chaturvedi, S., Srivastava, S., Daumé III, H., Dyer, C. Modeling Evolving Relationships Between Characters in Literary Novels. *AAAI 2016*. https://doi.org/10.1609/aaai.v30i1.10358
- **[Elson 2010]** Elson, D., Dames, N., McKeown, K. Extracting Social Networks from Literary Fiction. *ACL 2010*, p. 138–147. https://aclanthology.org/P10-1015/
- **[Galkin 2020]** Galkin, M., Trivedi, P., Maheshwari, G., Usbeck, R., Lehmann, J. Message Passing for Hyper-Relational Knowledge Graphs. *EMNLP 2020*. https://doi.org/10.18653/v1/2020.emnlp-main.596
- **[Gao 2019]** Gao, J., Li, X., Xu, Y. E., Sisman, B., Dong, X. L., Yang, J. Efficient Knowledge Graph Accuracy Evaluation. *Proceedings of the VLDB Endowment* 12(11). https://doi.org/10.14778/3342263.3342642
- **[García-Durán 2018]** García-Durán, A., Dumančić, S., Niepert, M. Learning Sequence Encoders for Temporal Knowledge Graph Completion. *EMNLP 2018*. https://aclanthology.org/D18-1516/
- **[Gastinger 2023]** Gastinger, J., Sztyler, T., Sharma, L., Schuelke, A., Stuckenschmidt, H. Comparing Apples and Oranges? On the Evaluation of Methods for Temporal Knowledge Graph Forecasting. *ECML PKDD 2023*. https://doi.org/10.1007/978-3-031-43418-1_32
- **[Gastinger 2024]** Gastinger, J., Meilicke, C., Errica, F., Sztyler, T., Schuelke, A., Stuckenschmidt, H. History Repeats Itself: A Baseline for Temporal Knowledge Graph Forecasting. *IJCAI 2024*. https://doi.org/10.24963/ijcai.2024/444
- **[Gottschalk & Demidova 2018]** Gottschalk, S., Demidova, E. EventKG: A Multilingual Event-Centric Temporal Knowledge Graph. *ESWC 2018*. https://doi.org/10.1007/978-3-319-93417-4_18
- **[Guan 2022]** Guan, S., Cheng, X., Bai, L., Zhang, F., Li, Z., Zeng, Y., et al. What is Event Knowledge Graph: A Survey. *IEEE TKDE*. https://doi.org/10.1109/TKDE.2022.3180362
- **[Han 2021]** Han, Z., Chen, P., Ma, Y., Tresp, V. Explainable Subgraph Reasoning for Forecasting on Temporal Knowledge Graphs (xERTE). *ICLR 2021*. https://arxiv.org/abs/2012.15537
- **[Hogan 2021]** Hogan, A., Blomqvist, E., Cochez, M., d'Amato, C., de Melo, G., Gutierrez, C., et al. Knowledge Graphs. *ACM Computing Surveys* 54(4). https://doi.org/10.1145/3447772
- **[Iyyer 2016]** Iyyer, M., Guha, A., Chaturvedi, S., Boyd-Graber, J., Daumé III, H. Feuding Families and Former Friends: Unsupervised Learning for Dynamic Fictional Relationships. *NAACL 2016*. https://doi.org/10.18653/v1/N16-1180
- **[Ji 2022]** Ji, S., Pan, S., Cambria, E., Marttinen, P., Yu, P. S. A Survey on Knowledge Graphs: Representation, Acquisition, and Applications. *IEEE TNNLS* 33(2). https://doi.org/10.1109/TNNLS.2021.3070843
- **[Jin 2020]** Jin, W., Qu, M., Jin, X., Ren, X. Recurrent Event Network: Autoregressive Structure Inference over Temporal Knowledge Graphs. *EMNLP 2020*. https://doi.org/10.18653/v1/2020.emnlp-main.541
- **[Labatut & Bost 2019]** Labatut, V., Bost, X. Extraction and Analysis of Fictional Character Networks: A Survey. *ACM Computing Surveys* 52(5). https://doi.org/10.1145/3344548
- **[Leblay & Chekol 2018]** Leblay, J., Chekol, M. W. Deriving Validity Time in Knowledge Graph. *Companion of The Web Conference 2018*. https://doi.org/10.1145/3184558.3191639
- **[Li 2021]** Li, Z., Jin, X., Li, W., Guan, S., Guo, J., Shen, H., Wang, Y., Cheng, X. Temporal Knowledge Graph Reasoning Based on Evolutional Representation Learning (RE-GCN). *SIGIR 2021*. https://doi.org/10.1145/3404835.3462963
- **[Paulheim 2017]** Paulheim, H. Knowledge Graph Refinement: A Survey of Approaches and Evaluation Methods. *Semantic Web* 8(3). https://doi.org/10.3233/SW-160218
- **[Rospocher 2016]** Rospocher, M., van Erp, M., Vossen, P., Fokkens, A., Aldabe, I., Rigau, G., Soroa, A., et al. Building Event-Centric Knowledge Graphs from News. *Journal of Web Semantics* 37–38. https://doi.org/10.1016/j.websem.2015.12.004
- **[Rosso 2020]** Rosso, P., Yang, D., Cudré-Mauroux, P. Beyond Triplets: Hyper-Relational Knowledge Graph Embedding for Link Prediction. *The Web Conference 2020*. https://doi.org/10.1145/3366423.3380257
- **[Schlichtkrull 2018]** Schlichtkrull, M., Kipf, T. N., Bloem, P., van den Berg, R., Titov, I., Welling, M. Modeling Relational Data with Graph Convolutional Networks. *ESWC 2018*. https://doi.org/10.1007/978-3-319-93417-4_38
- **[Srivastava 2016]** Srivastava, S., Chaturvedi, S., Mitchell, T. Inferring Interpersonal Relations in Narrative Summaries. *AAAI 2016*. https://doi.org/10.1609/aaai.v30i1.10349
- **[Trivedi 2017]** Trivedi, R., Dai, H., Wang, Y., Song, L. Know-Evolve: Deep Temporal Reasoning for Dynamic Knowledge Graphs. *ICML 2017*, PMLR 70. https://proceedings.mlr.press/v70/trivedi17a.html
- **[Zaveri 2016]** Zaveri, A., Rula, A., Maurino, A., Pietrobon, R., Lehmann, J., Auer, S. Quality Assessment for Linked Data: A Survey. *Semantic Web* 7(1). https://doi.org/10.3233/SW-150175
