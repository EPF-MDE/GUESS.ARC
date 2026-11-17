# Le Knowledge Graph de GUESS.ARC : à quoi il sert, comment le construire, comment savoir s'il est bon

- **Périmètre :** étape 4 de la pipeline (Knowledge Graph), et seulement elle. Les étapes voisines
  (Events en entrée, état narratif et fusion en sortie) ne sont décrites que là où elles touchent le KG.
- **État du projet au moment de l'écriture :** l'extraction des Events (étape 3) est en cours
  (issue #114, sorties dans `data/event/out/`). Le KG n'est pas encore construit.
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
| **[Décision projet]** | Déjà décidé dans un ADR ou dans `QUALITY.md`. |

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
caractéristiques lisibles pour la fusion. Les méthodes plus lourdes (embeddings de graphe, GNN)
viennent ensuite, seulement si elles battent ce point de départ.

---

## 2. Rôle du KG dans la pipeline

### 2.1 Ce qui entre, ce qui sort

| | Contenu | Source |
|---|---|---|
| **Entrée** | KG(t−1) : le graphe obtenu au chapitre précédent (vide pour t = 1) | étape 4 elle-même, fichier `data/gold/kg/kg_{t−1}.json` |
| **Entrée** | Registry(t) : les Entities connues au chapitre t, avec leur Entity type | étape 2, `data/gold/entities/registry.jsonl` |
| **Entrée** | Les Events du chapitre t : type, Participants et leurs rôles, lieu, phase, flashback, extrait justificatif | étape 3, `data/event/out/events_NNNN.json` |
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
(ADR 0002, REQ-20). Concrètement, les attributs de fin d'histoire des fichiers du wiki (affiliation,
status, bounty, relationships) n'y entrent pas, et un Disguise reste un nœud distinct jusqu'à sa
Revelation. Une fuite de l'avenir gonflerait les scores ; les protocoles d'évaluation incohérents sont
un problème documenté de la prévision sur KG temporel **[Littérature]** [Gastinger 2023].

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
| Event | étape 3 | Event type, chapitre, Event phase, `in_flashback`, extrait justificatif, source (long/short summary, notes) |

Règles **[Décision projet]** (CONTEXT.md, ADR 0002) : un nœud n'existe dans KG(t) qu'à partir de sa
première Mention ou Appearance ; un Title est un attribut, jamais un nœud ; un Concept (Haki,
« Pirate ») n'est jamais un nœud ; un Disguise est un nœud distinct jusqu'à sa Revelation.

### 4.2 Schéma

```mermaid
graph LR
  E((Event)) -- SOURCE --> C1[Character]
  E -- CIBLE --> C2[Character]
  E -- IMPLIQUE --> G[Group]
  E -- SE_PASSE_A --> P[Place]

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
garde les identifiants des Events qui le justifient. Format exact en §4.4.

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
déterministes. Le rôle `agent` du schéma d'Events correspond à Source, `target` à Target
(CONTEXT.md).

#### a) Faits d'état : présents ou absents dans KG(t)

| Fait | Domaine → portée | Orienté ? | Ajouté par l'Event | Retiré par l'Event |
|---|---|---|---|---|
| MEMBRE_DE | Character → Group | oui | `recruitment` (la Target rejoint le Group de la Source) | `departure` du Group, `betrayal` envers le Group |
| CAPTIF_DE | Character → Character/Group | oui | `capture` | `escape_rescue` |
| POSSEDE | Character → Weapon/Devil Fruit/Ship/Object | oui | `acquisition` | `acquisition` du même objet par un autre |
| SE_TROUVE_A | Character/Group/Ship → Place | oui | `arrival` | `departure`, ou `arrival` ailleurs |
| PARENT_DE, MEME_QUE | Character → Character | selon le type | `revelation` (voir la lacune ci-dessous), Revelation d'un Disguise | jamais : un lien révélé reste |
| STATUT | Character → valeur | oui | `death` (mort), `injury` (blessé), `defeat` (vaincu) | Event contraire (guérison, retour) |
| TITLE | Character → valeur | oui | `status_change` | `status_change` suivant |
| SITUE_DANS | Place → Place | oui | invariant (ADR 0002) | jamais |

Un fait retiré au chapitre t n'apparaît plus dans KG(t), mais il reste dans tous les fichiers des
chapitres précédents, et le fichier du chapitre t indique qu'il a été retiré (§4.4).

#### b) Relation entre deux Entities : une trajectoire, mise à jour à chaque chapitre

Pour chaque paire d'Entities (personnages ou groupes) qui ont déjà interagi, KG(t) contient un **état
de la relation** au chapitre t, qui n'a ni début ni fin :

| Champ | Sens |
|---|---|
| `polarity` | Entre −1 (hostile) et +1 (coopérative). La polarité coopérative / non coopérative est la dimension étudiée par [Srivastava 2016] et [Chaturvedi 2016] |
| `counts` | Nombre d'Events de chaque type entre les deux depuis le début (`alliance: 2, combat: 3, escape_rescue: 1`…) |
| `first_interaction`, `last_interaction` | Premier et dernier chapitre où ils ont été Participants d'un même Event |
| `evidence` | Identifiants des derniers Events qui ont fait bouger la relation |

Mise à jour **[Hypothèse]**, à calibrer :

```
score(t)    = γ × score(t−1) + Σ poids(Event) pour les Events du chapitre t entre les deux
polarity(t) = tanh(score(t))
```

avec par exemple `poids(alliance) = +1`, `poids(escape_rescue) = +0,5`, `poids(combat) = −0,5`,
`poids(defeat) = −0,7`, `poids(betrayal) = −1`, et γ proche de 1 (0,99) pour que la relation ne
s'efface pas quand les personnages sont absents [Bost 2016].

Ce choix règle le problème des combats d'entraînement entre alliés : un seul combat fait baisser la
polarité un peu, sans transformer deux amis en ennemis. Les `counts` gardent l'histoire brute, au cas
où la formule de polarité se révèle mauvaise : on peut la recalculer, ou laisser le modèle apprendre
directement à partir des `counts`.

Le lien `Luffy –allié→ Zoro` du schéma de la pipeline devient : *la paire (Luffy, Zoro) a une polarité
fortement positive au chapitre t*.

**Couche de co-apparition.** Même principe, sans Event : pour chaque paire de Characters, le nombre de
chapitres où ils sont dans le même Cast, et le dernier chapitre où c'est arrivé [Elson 2010 ;
Labatut & Bost 2019].

Les types `declaration`, `celebration`, `world_reaction`, `reunion`, `first_appearance`, `power_reveal`
et `other` restent dans la liste des Events du chapitre ; ils ne modifient que les `counts`.

#### Principes communs

1. **L'absence n'efface rien.** Un personnage absent garde ses faits d'état et sa polarité : les
   interactions observées sont discontinues [Bost 2016].
2. **Les Events en flashback datent la connaissance, pas l'histoire.** Un lien de parenté montré en
   flashback au chapitre t entre dans KG(t), marqué `in_flashback` [Décision projet, ADR 0002].
3. **Chaque fait et chaque relation gardent leurs preuves** (identifiants d'Events, donc extrait de
   texte). C'est ce qui rend le KG vérifiable par un humain (critère C2).

**Lacune identifiée.** Le type `revelation` ne dit pas *ce qui* est révélé (parenté, identité, trahison
passée). Pour créer PARENT_DE ou MEME_QUE, il faut soit un sous-type dans le schéma d'Events, soit une
extraction ciblée sur les seuls Events `revelation`. C'est le seul endroit où une extraction de relations
dédiée paraît nécessaire.

### 4.4 Format de stockage : un fichier par chapitre **[Proposition]**

Même logique que le reste du projet (`chapter_NNNN.md` en silver, `events_NNNN.json` pour les Events) :
**un fichier JSON par chapitre**, qui contient l'**état complet** KG(t), pas seulement ce qui s'est
passé dans le chapitre.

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
def step(kg_prev: dict, events_t: list[dict], registry_t: dict, t: int) -> dict:
    """KG(t) à partir de KG(t−1), des Events du chapitre t et de Registry(t). Rien d'autre."""

kg = empty_kg()
for t in range(1, last_chapter + 1):
    kg = step(kg, load_events(t), load_registry(t), t)
    write_json(f"data/gold/kg/kg_{t:04d}.json", kg)   # écrit une fois, jamais réécrit
```

La fonction `step` ne reçoit **physiquement** que le chapitre t et l'état précédent. Elle ne peut pas
lire l'avenir. C'est la garantie principale contre la fuite, plus simple et plus sûre qu'un filtre
sur des dates.

#### Contenu d'un fichier

```json
{
  "chapter": 41,
  "built_from": {"commit": "abc1234", "events_files": "events_0001..0041"},
  "nodes": [
    {"id": "Roronoa Zoro", "entity_type": "Character", "first_seen": 3, "last_seen": 41}
  ],
  "facts": [
    {"fact": "MEMBRE_DE", "source": "Roronoa Zoro", "target": "Straw Hat Pirates",
     "since": 6, "in_flashback": false, "evidence": ["E0006-03"]},
    {"fact": "STATUT", "source": "Kuro", "target": "vaincu",
     "since": 41, "in_flashback": false, "evidence": ["E0041-01"]}
  ],
  "pairs": [
    {"a": "Kuro", "b": "Monkey D. Luffy", "polarity": -0.83,
     "counts": {"combat": 4, "defeat": 1}, "first_interaction": 24, "last_interaction": 41,
     "evidence": ["E0040-02", "E0041-01"]}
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
identifiants. Les Events sont cités par un identifiant `E` + chapitre + position (`E0006-03` = 4ᵉ Event
du chapitre 6) ; leur détail reste dans `data/event/out/events_NNNN.json`.

> **À noter :** les fichiers `events_NNNN.json` n'ont pas encore d'identifiant d'Event. L'identifiant
> par position ne reste stable que si un fichier d'Events n'est pas régénéré dans un autre ordre. Il
> serait plus sûr que l'étape 3 écrive un champ `id` dans chaque Event.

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
| `feature_names` | (d,) str | Nom de chaque colonne, par exemple `n_MEMBRE_DE`, `mean_polarity_cast`, `n_pairs_turned_hostile`, `max_degree_cast` |
| `built_from` | () str | Commit et date des Events utilisés, pour la traçabilité (REQ-18) |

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
| C1 | **Aucune fuite de l'avenir, aucune information perdue** | (a) Nombre d'éléments de `kg_{t}.json` qui citent un Event d'un chapitre > t, pour tout t ; (b) test de préfixe (§4.4) : différences entre les fichiers construits sur 1…t et ceux de la construction complète | **0** et **0** | [Décision projet] ADR 0002, REQ-20 ; enjeu documenté par [Gastinger 2023] |
| C2 | **Traçabilité** | Part des arêtes de la couche relations qui pointent vers ≥ 1 Event existant avec son extrait | **100 %** | [Proposition] ; la provenance est un élément du contexte d'un KG selon [Hogan 2021] |
| C3 | **Intégrité des nœuds** | Part des nœuds qui sont un Canonical name de Registry(t) au chapitre où ils apparaissent | **100 %** | [Décision projet] CONTEXT.md, REQ-20 |
| C4 | **Cohérence avec le schéma** | Nombre d'arêtes qui violent le domaine ou la portée (§4.3), de cycles dans SITUE_DANS, de relations fermées avant d'être ouvertes | **0** | [Hypothèse] ; la cohérence est une dimension de qualité chez [Hogan 2021 ; Zaveri 2016], sans seuil chiffré |
| C5 | **Reproductibilité** | Deux constructions successives depuis les mêmes Events donnent des fichiers identiques (même empreinte) | **identiques** | [Proposition], dans l'esprit de REQ-17 |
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

---

## 6. Risques

### 6.1 Risques de construction

| Risque | Effet | Parade proposée |
|---|---|---|
| **Les erreurs de l'étape 3 se propagent.** Un Event mal typé ouvre ou ferme une mauvaise relation. | KG faux, et le GRU apprend sur un état faux | Preuves sur chaque arête (C2) ; mesurer C7 par type de relation pour voir quelle règle fautive corriger |
| **Faits d'état jamais retirés.** Un départ ou une libération peut ne pas être extrait comme Event. | Membres ou captifs « éternels » | Vérifier sur la liste de référence de C8 ; contrôler les faits très anciens sans Event récent |
| **Formule de polarité mal réglée** (poids des Events, γ). | Deux alliés passent pour ennemis après un combat d'entraînement, ou l'inverse | Garder les `counts` bruts dans chaque fichier ; calibrer les poids sur la liste de référence de C8 ; laisser le modèle utiliser les `counts` si la polarité n'aide pas |
| **Taille des fichiers** : chaque `kg_NNNN.json` répète l'état complet. | Disque et temps de chargement | Compression ; à défaut, un état complet tous les 50 chapitres et des `delta` entre les deux (§4.4) |
| **Revelations mal datées** : le résumé du wiki peut employer des formulations rétrospectives. | Fuite partielle de l'avenir | Limite déjà acceptée et documentée dans ADR 0002 ; C1 ne la détecte pas, il faut la garder en tête en lisant les scores |
| **Lacune `revelation`** : le type ne dit pas ce qui est révélé. | Parentés et identités absentes du KG | Sous-type ou extraction ciblée (§4.3) |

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
