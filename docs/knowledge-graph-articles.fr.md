# Knowledge Graph : articles scientifiques et ce qu'ils justifient

Liste annotée qui accompagne [knowledge-graph.fr.md](knowledge-graph.fr.md).

- **Vérification :** chaque référence (titre, auteurs, année, lieu de publication, lien) a été contrôlée
  le 17 novembre 2026 sur Crossref, arXiv, l'ACL Anthology, OJS AAAI ou PMLR. Aucune n'est citée de
  mémoire seulement.
- **Lecture de la colonne « justifie » :** ce que l'article apporte *au projet*. Quand l'article ne
  couvre qu'une partie du choix, la limite est écrite à côté.

---

## 1. Ce qu'est un KG et quelles structures il peut avoir

**Hogan, A., Blomqvist, E., Cochez, M., d'Amato, C., de Melo, G., Gutierrez, C., Kirrane, S., Labra Gayo, J. E., Navigli, R., Neumaier, S., Ngonga Ngomo, A.-C., Polleres, A., Rashid, S. M., Rula, A., Schmelzeisen, L., Sequeda, J., Staab, S., Zimmermann, A. (2021).** Knowledge Graphs. *ACM Computing Surveys* 54(4).
https://doi.org/10.1145/3447772 · version ouverte : https://arxiv.org/abs/2003.02320
→ **Justifie :** la définition du KG utilisée dans le document ; la comparaison des modèles de données (graphe de triplets, graphe de propriétés) ; la notion de contexte d'un fait (temps, provenance) ; les dimensions de qualité (exactitude, couverture, cohérence) d'où viennent les critères C2, C4, C7, C8.

**Ji, S., Pan, S., Cambria, E., Marttinen, P., Yu, P. S. (2022).** A Survey on Knowledge Graphs: Representation, Acquisition, and Applications. *IEEE Transactions on Neural Networks and Learning Systems* 33(2).
https://doi.org/10.1109/TNNLS.2021.3070843 · https://arxiv.org/abs/2002.00388
→ **Justifie :** l'existence du KG temporel comme branche à part entière de la recherche, à côté de la représentation et de l'acquisition de connaissances.

**Leblay, J., Chekol, M. W. (2018).** Deriving Validity Time in Knowledge Graph. *Companion Proceedings of The Web Conference 2018*.
https://doi.org/10.1145/3184558.3191639
→ **Justifie :** représenter un fait avec une période de validité, d'où les champs `debut` / `fin` des relations de la couche relations.

**Cai, B., Xiang, Y., Gao, L., Zhang, H., Li, Y., Li, J. (2023).** Temporal Knowledge Graph Completion: A Survey. *IJCAI 2023*.
https://doi.org/10.24963/ijcai.2023/734
→ **Justifie :** l'inventaire des représentations temporelles (horodatage, intervalles) et la distinction entre compléter le passé et prévoir l'avenir. Notre tâche est la seconde.

## 2. KG centrés sur les événements et faits à plusieurs participants

**Rospocher, M., van Erp, M., Vossen, P., Fokkens, A., Aldabe, I., Rigau, G., Soroa, A., Ploeger, T., Bogaard, T. (2016).** Building Event-Centric Knowledge Graphs from News. *Journal of Web Semantics* 37–38.
https://doi.org/10.1016/j.websem.2015.12.004
→ **Justifie :** construire un KG dont les nœuds centraux sont des événements extraits de textes qui racontent des changements, ce qui décrit nos résumés de chapitres. **Limite :** articles de presse, pas de fiction.

**Gottschalk, S., Demidova, E. (2018).** EventKG: A Multilingual Event-Centric Temporal Knowledge Graph. *ESWC 2018*, LNCS 10843.
https://doi.org/10.1007/978-3-319-93417-4_18
→ **Justifie :** combiner un KG centré sur les événements avec des informations temporelles, comme notre couche Events.

**Guan, S., Cheng, X., Bai, L., Zhang, F., Li, Z., Zeng, Y., Jin, X., Guo, J. (2022).** What is Event Knowledge Graph: A Survey. *IEEE Transactions on Knowledge and Data Engineering*.
https://doi.org/10.1109/TKDE.2022.3180362
→ **Justifie :** le vocabulaire et la place des KG d'événements parmi les structures de KG, utilisés dans le tableau comparatif.

**Rosso, P., Yang, D., Cudré-Mauroux, P. (2020).** Beyond Triplets: Hyper-Relational Knowledge Graph Embedding for Link Prediction. *The Web Conference 2020*.
https://doi.org/10.1145/3366423.3380257
→ **Justifie :** découper un fait à n participants en triplets perd de l'information ; garder les qualificatifs améliore la prédiction de liens. D'où le choix de garder les Events entiers comme nœuds.

**Galkin, M., Trivedi, P., Maheshwari, G., Usbeck, R., Lehmann, J. (2020).** Message Passing for Hyper-Relational Knowledge Graphs. *EMNLP 2020*.
https://doi.org/10.18653/v1/2020.emnlp-main.596
→ **Justifie :** même point que Rosso 2020, avec un modèle à base de graphe (passage de messages). Option possible si l'on apprend un jour des représentations de la couche Events.

## 3. Prévoir l'avenir sur un KG temporel (le lien avec le GRU)

**Trivedi, R., Dai, H., Wang, Y., Song, L. (2017).** Know-Evolve: Deep Temporal Reasoning for Dynamic Knowledge Graphs. *ICML 2017*, PMLR 70.
https://proceedings.mlr.press/v70/trivedi17a.html
→ **Justifie :** apprendre des représentations d'entités qui évoluent dans le temps pour prédire l'apparition future d'un fait. Premier jalon de la prévision sur KG temporel.

**García-Durán, A., Dumančić, S., Niepert, M. (2018).** Learning Sequence Encoders for Temporal Knowledge Graph Completion. *EMNLP 2018*.
https://aclanthology.org/D18-1516/
→ **Justifie :** utiliser un réseau récurrent pour intégrer le temps dans un KG. **Limite :** complétion de faits passés, pas prévision.

**Jin, W., Qu, M., Jin, X., Ren, X. (2020).** Recurrent Event Network: Autoregressive Structure Inference over Temporal Knowledge Graphs. *EMNLP 2020*.
https://doi.org/10.18653/v1/2020.emnlp-main.541
→ **Justifie :** l'argument central du rôle du KG. Un fait futur est prédit à partir de la *suite* des graphes passés, avec un agrégateur de voisinage par pas de temps et un encodeur récurrent qui enchaîne les pas. C'est l'architecture « KG(t) → GRU » de notre pipeline. **Limite :** évalué sur ICEWS, GDELT, WIKI, YAGO, pas sur de la fiction ; graphe et récurrence entraînés ensemble.

**Li, Z., Jin, X., Li, W., Guan, S., Guo, J., Shen, H., Wang, Y., Cheng, X. (2021).** Temporal Knowledge Graph Reasoning Based on Evolutional Representation Learning (RE-GCN). *SIGIR 2021*.
https://doi.org/10.1145/3404835.3462963 · https://arxiv.org/abs/2104.10353
→ **Justifie :** la définition « un KG temporel est une suite de KG, un par pas de temps », et l'intérêt de modéliser cette suite de façon récurrente pour prédire les faits futurs. Justifie la vue « snapshot KG(t) par chapitre ». **Limite :** mêmes jeux de données d'actualité.

**Han, Z., Chen, P., Ma, Y., Tresp, V. (2021).** Explainable Subgraph Reasoning for Forecasting on Temporal Knowledge Graphs (xERTE). *ICLR 2021*.
https://arxiv.org/abs/2012.15537
→ **Justifie :** une prévision sur KG temporel peut rester explicable, en raisonnant sur un sous-graphe autour de la question. Piste si le client demande *pourquoi* un Event est prédit.

**Gastinger, J., Sztyler, T., Sharma, L., Schuelke, A., Stuckenschmidt, H. (2023).** Comparing Apples and Oranges? On the Evaluation of Methods for Temporal Knowledge Graph Forecasting. *ECML PKDD 2023*, LNCS 14171.
https://doi.org/10.1007/978-3-031-43418-1_32
→ **Justifie :** les protocoles d'évaluation de la prévision sur KG temporel sont souvent incohérents entre articles, ce qui rend les résultats non comparables. Appuie le critère C1 (aucune fuite) et l'exigence d'un protocole chronologique strict.

**Gastinger, J., Meilicke, C., Errica, F., Sztyler, T., Schuelke, A., Stuckenschmidt, H. (2024).** History Repeats Itself: A Baseline for Temporal Knowledge Graph Forecasting. *IJCAI 2024*.
https://doi.org/10.24963/ijcai.2024/444 · https://arxiv.org/abs/2404.16726
→ **Justifie :** l'obligation de comparer le modèle avec KG à une baseline de récurrence (« les faits récents se répètent ») dans le critère C9. Cette baseline se classe première ou troisième face à 11 méthodes sur trois des cinq jeux testés. C'est aussi la principale raison de ne pas supposer le KG utile d'avance.

## 4. Représenter un KG par des vecteurs (options 2 et 3 de la fusion)

**Bordes, A., Usunier, N., García-Durán, A., Weston, J., Yakhnenko, O. (2013).** Translating Embeddings for Modeling Multi-relational Data. *NeurIPS 2013*.
https://papers.nips.cc/paper_files/paper/2013/hash/1cecc7a77928ca8133fa24680a88d2f9-Abstract.html
→ **Justifie :** TransE, méthode de référence pour transformer les nœuds et relations d'un KG statique en vecteurs (option 2).

**Schlichtkrull, M., Kipf, T. N., Bloem, P., van den Berg, R., Titov, I., Welling, M. (2018).** Modeling Relational Data with Graph Convolutional Networks. *ESWC 2018*, LNCS 10843.
https://doi.org/10.1007/978-3-319-93417-4_38
→ **Justifie :** R-GCN, réseau de graphe qui tient compte du type de relation ; c'est la brique utilisée par RE-GCN pour résumer chaque snapshot (options 2 et 3).

## 5. Relations entre personnages de fiction

**Elson, D., Dames, N., McKeown, K. (2010).** Extracting Social Networks from Literary Fiction. *ACL 2010*, p. 138–147.
https://aclanthology.org/P10-1015/
→ **Justifie :** extraire automatiquement un réseau de personnages à partir du texte d'œuvres de fiction ; fondement de la couche de co-apparition.

**Srivastava, S., Chaturvedi, S., Mitchell, T. (2016).** Inferring Interpersonal Relations in Narrative Summaries. *AAAI 2016*.
https://doi.org/10.1609/aaai.v30i1.10349
→ **Justifie :** on peut inférer la polarité des relations entre personnages (coopérative ou non) à partir de **résumés** d'intrigue (résumés de films de Wikipédia), et prédire toutes les relations d'un récit ensemble réduit l'erreur de plus de 30 % par rapport à une approche paire par paire. C'est le cas le plus proche du nôtre (résumés écrits par des fans) et l'argument pour l'option B (extraction dédiée) si elle devient nécessaire.

**Chaturvedi, S., Srivastava, S., Daumé III, H., Dyer, C. (2016).** Modeling Evolving Relationships Between Characters in Literary Novels. *AAAI 2016*.
https://doi.org/10.1609/aaai.v30i1.10358
→ **Justifie :** les relations entre personnages évoluent au fil du récit et se modélisent comme une séquence, avec un modèle qui accumule l'historique de la relation. Justifie de représenter la relation entre deux personnages comme une trajectoire mise à jour à chaque chapitre, avec la polarité coopérative / non coopérative, plutôt qu'avec une étiquette fixe ou des périodes.

**Iyyer, M., Guha, A., Chaturvedi, S., Boyd-Graber, J., Daumé III, H. (2016).** Feuding Families and Former Friends: Unsupervised Learning for Dynamic Fictional Relationships. *NAACL 2016*.
https://doi.org/10.18653/v1/N16-1180
→ **Justifie :** même constat (une relation passe d'amis à ennemis), appris sans annotation sur des romans. Le modèle retrouve des descripteurs d'*événements* (mariage, meurtre) comme moteurs de ces changements, ce qui appuie l'idée de dériver les relations des Events.

**Bost, X., Labatut, V., Gueye, S., Linarès, G. (2016).** Narrative Smoothing: Dynamic Conversational Network for the Analysis of TV Series Plots. *ASONAM 2016*.
https://doi.org/10.1109/ASONAM.2016.7752379
→ **Justifie :** dans un récit en épisodes, les interactions observées sont discontinues ; il faut lisser dans le temps pour connaître l'état des relations à chaque épisode. Justifie la règle « l'absence d'un personnage n'efface rien » et le facteur γ proche de 1 dans la mise à jour de la polarité.

**Labatut, V., Bost, X. (2019).** Extraction and Analysis of Fictional Character Networks: A Survey. *ACM Computing Surveys* 52(5).
https://doi.org/10.1145/3344548
→ **Justifie :** l'état de l'art des réseaux de personnages (types d'arêtes, réseaux dynamiques, mesures comme la centralité). Source des caractéristiques calculées de l'option 1. **Limite :** analyse de récits, pas prédiction.

## 6. Mesurer la qualité d'un KG

**Paulheim, H. (2017).** Knowledge Graph Refinement: A Survey of Approaches and Evaluation Methods. *Semantic Web* 8(3).
https://doi.org/10.3233/SW-160218
→ **Justifie :** les méthodes d'évaluation d'un KG, dont l'évaluation sur une référence partielle annotée à la main (critère C8).

**Zaveri, A., Rula, A., Maurino, A., Pietrobon, R., Lehmann, J., Auer, S. (2016).** Quality Assessment for Linked Data: A Survey. *Semantic Web* 7(1).
https://doi.org/10.3233/SW-150175
→ **Justifie :** la liste des dimensions de qualité (dont la cohérence et l'exactitude) et l'idée de les mesurer par des métriques explicites (critères C4, C7). **Limite :** aucun seuil universel.

**Gao, J., Li, X., Xu, Y. E., Sisman, B., Dong, X. L., Yang, J. (2019).** Efficient Knowledge Graph Accuracy Evaluation. *Proceedings of the VLDB Endowment* 12(11).
https://doi.org/10.14778/3342263.3342642
→ **Justifie :** estimer l'exactitude d'un KG par échantillonnage annoté à la main, avec un intervalle de confiance, plutôt que tout vérifier (critère C7).

**Artstein, R., Poesio, M. (2008).** Inter-Coder Agreement for Computational Linguistics. *Computational Linguistics* 34(4).
https://doi.org/10.1162/coli.07-034-R2
→ **Justifie :** mesurer l'accord entre annotateurs (α de Krippendorff, κ) avant de faire confiance à une annotation manuelle, et les repères 0,8 / 0,667 rapportés de Krippendorff. **Limite :** ce sont des conventions, que les auteurs eux-mêmes discutent.

---

## Points sans appui dans la littérature

Ces choix du document ne reposent sur **aucun** article ; ils sont signalés comme propositions ou
hypothèses :

- Séparer le KG et le GRU (KG → fusion → GRU) au lieu d'un modèle de bout en bout.
- Les règles qui ajoutent et retirent les faits d'état à partir de nos Event types, et la formule de
  polarité (poids des Events, facteur γ).
- Le stockage d'un fichier d'état complet par chapitre.
- Tous les seuils chiffrés de C4, C7, C8 et C9.
- L'idée qu'un KG améliore la prédiction d'Events sur des résumés de fiction.
