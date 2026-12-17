# Rock Profile Optimization — Contexte et feuille de route pour une IA d'analyse

## 1. Mission de l'IA

Agir comme un expert en data science, machine learning statistique, géométallurgie et optimisation industrielle. Interpréter les résultats des notebooks exploratoires, identifier les relations robustes entre les éléments et la performance, puis, si les données le permettent, construire et valider un modèle prédisant la performance pour un vecteur d'éléments donné. La cible est à **minimiser**. Ne pas confondre importance prédictive, association statistique et effet causal d'une intervention industrielle.

Le travail doit privilégier des conclusions concrètes, interprétables, reproductibles et utiles aux ingénieurs, plutôt que la seule maximisation d'un score. Ne jamais inventer de résultats, d'identités chimiques, de poids ou de contraintes métier. Distinguer observations, hypothèses, résultats validés et recommandations candidates.

## 2. Contexte industriel et fichiers

Le PDF `Mine_AI_Cracking_Rock_Profile.pdf` présente une démarche Mine-to-Plant : relier le profil qualité de la matière première aux performances des procédés, avec comme première application la consommation spécifique (Cs ACS) du procédé phosphorique. Deux profils de richesse comparable peuvent présenter des comportements différents. L'ambition finale est de guider la préparation, les mélanges et l'orientation des flux.

Fichiers de travail :
- `dataset_Axe_01_.xlsx` : `Sheet_01`, `Sortie Mining_Pulpe`, `KPIs client`.
- `dataset_Axe_02_.xlsx` : `SortieMining_Client01_Axe02`, `SortieMining_Client02_Axe02`, `SortieMining_Client03_Axe02`, `CS Spec_Clients`.
- `EDA_Rock_Profile.ipynb` (ou `Rock_Profile_EDA_notebook.ipynb`) : EDA générale, agrégations, corrélations, PCA et robustesse.
- `EDA_Interactions_Non_Lineaires.ipynb` : dépendances non linéaires, combinaisons avant/après agrégation, covariance et modèles d'interaction.
- `eda/` : éventuels exports `audit.csv`, `monthly.csv`, `correlations.csv`, graphiques et script.

Les notebooks constituent des points de départ, pas une preuve que toutes les analyses ont été exécutées ou validées. Inspecter le code et les sorties effectives avant toute conclusion.

### Structure connue (audit préliminaire à reproduire)

| Source | Analyses brutes | Mois de qualité | Mois appariés avec KPI |
|---|---:|---:|---:|
| Axe 01, pulpe | 2040 | 66 | 50–53 par client |
| Axe 02, client 01 | 2388 | 55 | 55 |
| Axe 02, client 02 | 2442 | 54 | 54 |
| Axe 02, client 03 | 1170 | 35 | 35 |

L'Axe 01 comporte huit clients et un profil qualité commun en sortie Mining, sans affectation individuelle explicite. Les 1479 profils de `Sheet_01` semblent être inclus dans la feuille enrichie : ne pas concaténer sans vérifier les doublons. L'Axe 02 dispose de profils par client. Les KPI sont mensuels, les prélèvements journaliers ou infrajournaliers. Le nombre d'observations supervisées est donc faible malgré les milliers de prélèvements. Les KPI ont des ordres de grandeur différents selon l'axe (environ 2,7 et 5,5) ; définition et unités à confirmer avant toute fusion. Des KPI identiques entre certains clients de l'Axe 01 ont été signalés : ne pas les considérer automatiquement comme indépendants.

## 3. Hypothèses de travail et prétraitement

- Correspondance directe par mois calendaire, sans recherche de décalage temporel (hypothèse fournie par le porteur du projet).
- Conserver les noms anonymisés ; aucune identification chimique supposée ni sélection fondée sur les connaissances métier à ce stade. L'interprétation industrielle finale pourra mobiliser un dictionnaire validé.
- Séparer les axes et analyser les clients individuellement avant de tester un apprentissage partagé.
- Conserver les données brutes ; convertir les entrées numériques invalides et infinies en NaN ; dates invalides exclues uniquement des analyses temporelles. Auditer les doublons et anomalies, sans éliminer automatiquement les valeurs extrêmes.
- Baseline sans imputation : distributions et agrégations sur valeurs disponibles ; corrélations par paires complètes ; PCA sur cas complets après sélection de colonnes suffisamment renseignées. Les KPI non positifs sont provisoirement exclus, à confirmer.
- Documenter effectifs, nombre de jours couverts, taux de couverture par variable et mois, valeurs absentes, constantes et périodes manquantes. Tester des seuils de couverture (25/50/75/90 %) et comparer les scores sur les mêmes mois.
- Seuils initiaux des notebooks : 20 couples mensuels pour les corrélations, 3 mesures pour dispersion/quantiles, 8 pour asymétrie/kurtosis ; ce sont des choix exploratoires, pas des garanties statistiques.
- Ne pas répliquer un KPI mensuel sur chaque prélèvement : pseudo-réplication et fuite d'information.
- Aucun poids de tonnage explicite identifié ; ne pas inventer de poids ni utiliser la densité seule comme substitut. La vraie pondération physique est conditionnelle à la disponibilité des masses sèches.

## 4. Axe I — Feature engineering statistique et distributionnel

Pour chaque élément i et mois m, construire les mappings suivants et conserver leurs effectifs :

| Famille | Features |
|---|---|
| Niveau | moyenne, médiane, moyenne à poids égal par jour, moyenne pondérée par masse si disponible |
| Dispersion | variance, écart-type, coefficient de variation (moyenne non proche de zéro), IQR, MAD |
| Extrêmes | min, max, étendue |
| Quantiles | Q05, Q10, Q25, Q75, Q90, Q95 |
| Forme | skewness, kurtosis, entropie exploratoire si effectif suffisant |
| Dépassements | fraction au-dessus ou en dessous d'un seuil |
| Dynamique interne au mois | variations successives, amplitude et stabilité ; tenir compte des intervalles irréguliers |

Moyenne à poids égal par jour : `mean(day_mean(x))`. Moyenne massique : `sum(w*x)/sum(w)` sur paires valides, poids positifs. La première réduit le biais de fréquence de prélèvement mais n'est pas une moyenne massique. Pour les dépassements, `F(i,tau) = count(x_i > tau)/n_valid`; apprendre les seuils sur la période de découverte seulement.

Variance et écart-type sont mathématiquement redondants ; plusieurs quantiles, ratios existants et moyennes peuvent aussi porter la même information. Explorer puis filtrer, ne pas accumuler aveuglément les features.

Visualisations : histogrammes, KDE si approprié, ECDF, boxplots, violons par client, séries temporelles, bandes de quantiles, couverture et valeurs manquantes, comparaison des mappings. Examiner séparément distributions des KPI et profils chimiques.

## 5. Axe II — Dépendances internes entre éléments

Objectif : comprendre quelles variables évoluent ensemble, les relations conditionnelles et les contraintes statistiques de composition, indépendamment du KPI.

- Pearson (linéaire), Spearman (monotone), Kendall (ordinale), distance correlation (dépendance générale), mutual information (MI).
- Corrélation partielle : `r12.3 = (r12-r13*r23)/sqrt((1-r13²)*(1-r23²))` ; extension multivariée régularisée lorsque nécessaire. Conditional MI : option exploratoire, estimation délicate avec peu de données.
- Réseaux de corrélation, réseaux partiels, Gaussian Graphical Models et Graphical Lasso (graphe parcimonieux, à valider et à interpréter sous ses hypothèses).
- Étudier les prélèvements bruts et les mappings mensuels séparément ; ne pas confondre relations intra-mois et inter-mois.
- Vérifier les relations mathématiques construites (ratios, conversions), ainsi que l'éventuel effet de fermeture des compositions. ALR/CLR/ILR uniquement si un ensemble de constituants comparables, positifs et de base commune est identifié ; ne pas traiter indistinctement ppm, pourcentages, ratios et densité comme une composition fermée.

Visualisations : heatmaps signées avec effectifs, scatterplots, courbes de tendance, réseaux pondérés, comparaison des dépendances brutes et conditionnelles. Une arête n'est pas un lien causal : on ne peut pas conclure que modifier A changera physiquement B.

## 6. Axe III — Structure latente et groupes de variables

Clustering hiérarchique de variables sur une dissimilarité explicitée (p. ex. `1-|rho|` pour regrouper associations positives et négatives, avec linkage compatible). PCA standardisée, Sparse PCA, analyse factorielle ; Kernel PCA en exploration secondaire. PLS et Sparse PLS pour les directions supervisées, en ajustant uniquement sur l'apprentissage.

PCA maximise la variance des entrées, pas l'association au KPI ; les loadings et la variance expliquée ne sont pas des importances prédictives. Une composante de faible variance peut être pertinente. Le clustering de variables n'est pas le clustering de prélèvements.

Évaluer chaque groupe S par plusieurs scores : `abs(corr(PC1(X_S),Y))`, Spearman, dCor/MI de la composante, dCor multivariée directe `dCor(X_S,Y)`, puis MAE/R² hors apprentissage d'un modèle PLS ou Ridge. Comparer plusieurs composantes si justifié. Attention au biais dimensionnel des estimateurs de dépendance et à la sélection du meilleur score a posteriori.

Visualisations : dendrogramme, heatmap ordonnée, scree plot, loadings, biplot, variance expliquée vs corrélation cible, scores par groupe. Clustering de profils (GMM, k-means, éventuellement UMAP pour visualiser) en complément ; ne pas assimiler automatiquement les clusters à des familles géologiques réelles.

## 7. Axe IV — Interactions et transformations

### Transformations individuelles

Carré, cube, logarithme, racine, inverse, fonctions de seuil `max(0,x-tau)`, splines. Vérifier domaines de définition, dénominateurs proches de zéro et sensibilité aux extrêmes. Standardiser sur apprentissage seulement lorsque nécessaire.

### Combinaisons par paires

Produits `Xi*Xj`, ratios dans les deux sens, log-ratios, sommes/différences standardisées, différence absolue, produit standardisé, min/max standardisés, interaction conditionnelle `Xi * 1(Xj > tau)`. Une somme de variables d'unités différentes n'est pas une quantité physique ; la standardisation en fait un indicateur statistique uniquement.

### Avant et après agrégation

Comparer `A_s(g(Xi,Xj))` et `g(A_s(Xi),A_t(Xj))` : les premières features sont calculées au niveau des prélèvements puis agrégées ; les secondes combinent les statistiques mensuelles. Exemple : `E[Xi Xj] = E[Xi]E[Xj] + Cov(Xi,Xj)` sur les mêmes paires, avec covariance population. Tester moyenne, dispersion, quantiles des produits/ratios, puis croisements mean–mean, mean–std, std–std, mean–quantile, IQR–IQR, variance–mean.

### Distributions conjointes

Covariance mensuelle, corrélation interne mensuelle, MI interne si suffisamment de paires, fréquence de dépassement simultané `P(Xi>tau_i, Xj>tau_j)`. Vérifier le nombre de prélèvements communs. Deux mois peuvent avoir des distributions marginales identiques et des structures conjointes opposées.

### Dépendance non linéaire et interaction réelle

Comparer Pearson/Spearman avec dCor et MI ; `dCor-|Pearson|` n'est qu'un indicateur de présélection, pas un test de non-linéarité. Une forte corrélation d'un produit peut être héritée d'un seul élément.

Comparer sur les mêmes mois et folds :
1. modèle additif linéaire `Y ~ Xi + Xj` ;
2. modèle additif non linéaire `Y ~ Xi + Xj + Xi² + Xj²` (ou splines) ;
3. modèle avec interaction `Y ~ Xi + Xj + Xi² + Xj² + Xi*Xj`.

Gains : `MAE1-MAE2` pour la courbure, `MAE2-MAE3` pour l'interaction. Ridge ou modèles additifs pénalisés ; un gain hors apprentissage constitue un indice d'utilité, pas une preuve causale.

Visualisations : scatterplots avec LOWESS/quadratique, heatmaps de dépendance, scores par transformation, matrices de gains d'interaction, scatter coloré par KPI, contours/surfaces de réponse limités aux zones observées, effets conditionnels.

## 8. Axe V — Sélection de sous-ensembles, redondance et synergie

Évaluer la pertinence d'un groupe par une fonction F(S) cohérente : corrélation absolue de PC1, dCor directe, ou de préférence score prédictif validé (`-MAE`, R²). Comparer sur les mêmes observations et partitions. Recalculer PCA/PLS après chaque retrait : l'ablation mesure l'effet sur la représentation reconstruite.

- Ablation individuelle : `I_j(S)=F(S)-F(S\{j})`.
- Ablation de groupe : retirer simultanément des variables substituables ou tous les mappings d'un élément (y compris interactions dérivées si l'objectif est de retirer toute information sur l'élément).
- Forward : partir de petits groupes et ajouter le meilleur gain marginal `F(S∪{j})-F(S)`.
- Backward : partir d'un groupe et retirer la variable dont le retrait améliore ou dégrade le moins le score.
- Floating selection : alternance ajouts/retraits ; Beam Search : conserver plusieurs trajectoires ; recherche exhaustive des paires si faisable, y compris variables peu corrélées seules.
- mRMR : pertinence vs redondance ; Conditional MI : complémentarité conditionnelle ; Shapley sur une fonction de score pour moyenner les contributions marginales dans différents sous-ensembles (approximation si nécessaire).
- Sélection hiérarchique : élément, mapping, groupe, puis interactions. Front de Pareto performance/complexité et stabilité.

Distinguer variable dominante, redondante, complémentaire, synergique, perturbatrice, instable ou non informative. Deux variables interchangeables peuvent chacune avoir une ablation quasi nulle mais être essentielles collectivement. Un gain collectif ne démontre pas à lui seul une interaction non additive. Le forward univarié peut manquer `Y=Xi*Xj` avec entrées indépendantes et centrées.

Avec 28 variables : 378 paires, 3276 triplets, 20475 quadruplets, avant les mappings. Limiter la complexité et documenter toutes les familles testées. Visualiser courbes forward/backward, heatmaps d'ablation, gains par paire, fréquences de sélection, front de Pareto.

## 9. Axe VI — Réponse du KPI et direction des effets

L'objectif est de minimiser Y, pas simplement de maximiser |corrélation|. Conserver le signe des associations ; rechercher effets décroissants/croissants, seuils, plateaux, U ou U inversés, effets conditionnels et plages favorables.

Méthodes : LOWESS (descriptif), polynômes simples, splines pénalisées, GAM `Yhat=b+sum f_i(Xi)`, GA²M/EBM `Yhat=b+sum f_i(Xi)+sum f_ij(Xi,Xj)` avec peu d'interactions et forte régularisation. PDP/ICE/ALE pour expliquer des modèles ; ALE peut limiter certains problèmes d'extrapolation liés aux corrélations, sans les éliminer. SHAP et SHAP interaction values, permutation importance groupée, Friedman H-statistic en complément si modèle validé.

Restituer courbes de réponse, incertitudes, densité des données, plages couvertes, différences par client et interactions. Ne pas présenter les minima d'une courbe extrapolée comme des consignes industrielles. Une variable peut être prédictive sans être modifiable ; retirer une feature du modèle n'est pas retirer l'élément de la roche.

## 10. Axe VII — Dépendances prédictives entre éléments, plausibilité et découverte symbolique

Construire éventuellement des modèles `Xi_hat=f_i(X_-i)` et mesurer leur performance hors apprentissage. Une sensibilité locale `Jij=∂f_i/∂Xj` décrit une réponse du modèle, pas une loi physique ou une propagation causale. Ne pas simuler en boucle ces modèles comme un système causal non identifié.

Estimer le domaine statistique des profils plausibles : erreur de reconstruction PCA, distance de Mahalanobis régularisée, voisins proches, GMM, KDE à faible dimension, One-Class SVM ou enveloppe convexe si adaptée. Calibrer les seuils sur données de référence. L'historique ne définit pas à lui seul la faisabilité industrielle.

Régression symbolique : rechercher des expressions simples (ratios, produits, logarithmes, seuils) avec pénalisation de complexité et validation indépendante. Exemple purement fictif : `Yhat=a+b*mean(X4)/mean(X1)+c*std(X8)-d*log(mean(X3))+e*mean(X5)*mean(X7)`. Ne pas utiliser cette expression comme résultat. Causal discovery uniquement pour générer des hypothèses, sous hypothèses explicitement vérifiées. Les interventions nécessitent données expérimentales ou identification causale crédible et validation métier.

## 11. Axe VIII — Robustesse et validation

- Séparer découverte et confirmation chronologiquement ; validation imbriquée pour sélection, transformations, seuils, scaling, PCA/PLS, imputation éventuelle et hyperparamètres. Garder une période finale non consultée si la taille le permet.
- Employer fenêtres expanding/rolling ; grouper par mois calendaire pour les modèles multi-clients, notamment Axe 01 où le même profil est partagé. Ne jamais séparer aléatoirement des prélèvements associés au même KPI.
- Comparer sur mêmes mois et folds ; signaler la couverture perdue. Évaluer niveaux et différences entre mois réellement consécutifs, tendances et changements de régime. Pas de recherche de lag qualité-performance dans le périmètre actuel.
- Examiner influence d'un mois, sensibilité aux seuils de couverture, valeurs atypiques, stabilité des sélections, comparaison entre clients. Bloc bootstrap et permutations compatibles avec la structure temporelle lorsque défendables ; expliciter l'incertitude si trop peu de blocs.
- Contrôler les comparaisons multiples (BH sous hypothèses appropriées, alternatives plus conservatrices si nécessaire). Les p-values classiques supposant l'indépendance sont nominales si autocorrélation présente. Ne pas présenter la meilleure corrélation découverte parmi des milliers comme confirmée.
- Conserver effectifs, signe, score, intervalle d'incertitude, période, méthode et niveau de validation. Si les données sont insuffisantes, déclarer le résultat indéterminé.

## 12. Passage au modèle prédictif

### Définir le contrat d'entrée et de sortie AVANT l'entraînement

`Yhat = f(X, client, axe)` : la sortie est le KPI mensuel attendu dans l'unité documentée de l'axe/client, et éventuellement un intervalle prédictif et un avertissement hors domaine. Préciser si le vecteur X représente un profil mensuel agrégé, un ensemble de prélèvements ou un profil chimique unique. Un modèle entraîné sur des KPI mensuels ne fournit pas une prédiction individuelle validée pour un prélèvement. Pour un vecteur unique, un modèle mean-only peut estimer le KPI d'un mois hypothétiquement représenté par ce profil, sous hypothèse d'homogénéité ; ne pas fabriquer des variances ou des quantiles manquants. Si le modèle requiert des distributions, demander ces informations ou utiliser un modèle distinct compatible avec les entrées. L'agrégation d'un mois complet permet une estimation rétrospective ou un scénario planifié, pas nécessairement une prévision disponible au début du mois.

### Stratégie de benchmark

1. Baselines : moyenne/médiane historique d'apprentissage par client, dernier KPI connu si disponible au moment de prédire, modèle simple sur un élément.
2. Régressions linéaires Ridge, Elastic Net, PLS/PCR ; tester modèles hiérarchiques ou effets clients si partage justifié.
3. GAM pénalisés, Gaussian Process Regression (petits groupes, incertitude), arbres/Random Forest/gradient boosting peu complexes comme comparateurs ; EBM/GA²M si données suffisantes.
4. Comparer mean-only, autres mappings, features conjointes et sous-ensembles sélectionnés ; mesurer le gain réel hors apprentissage. MIL/agrégation ensembliste simple éventuellement, sans multiplier artificiellement les labels. Deep learning non prioritaire.
5. Modèle hybride physique + résidu ML seulement après validation des identités chimiques et conventions. RAG utile pour documenter/interpréter des hypothèses scientifiques, pas pour remplacer une régression numérique calibrée.

Métriques : MAE (principale, unité KPI), RMSE, biais moyen, R² hors apprentissage, erreurs par client/période, couverture des intervalles si disponibles. Comparer aux baselines sur partitions identiques. Préférer le modèle parcimonieux lorsque les gains sont faibles ou incertains. Enregistrer pipeline de prétraitement, noms/ordre/unités des features, paramètres, domaine de validité et procédure de prédiction. Ne pas annoncer un modèle fiable si les tests ne montrent pas de gain reproductible.

## 13. Vers l'optimisation métier

Après validation prédictive, formuler `min f_hat(X)` sous contraintes de plausibilité et contraintes industrielles réelles. Privilégier des scénarios observés ou proches de l'historique. Si les décisions réelles sont des proportions de mélange, optimiser ces proportions plutôt que des teneurs indépendantes ; imposer non-négativité, somme des proportions égale à 1, disponibilités et bilans massiques sur base commune. Les mappings de dispersion d'un mélange ne se combinent pas tous linéairement. Intégrer à terme rendement, coût, qualité et autres objectifs pour éviter de minimiser le KPI au détriment de la production. Tenir compte de l'incertitude prédictive et tester les profils candidats industriellement.

## 14. Livrables attendus et priorités

| Livrable | Contenu |
|---|---|
| Dependency Map | Dépendances internes brutes/conditionnelles, groupes, redondances |
| Feature Importance Map | Contributions individuelles et collectives, mappings, gains validés |
| Target Response Map | Signes, courbes, seuils, plages candidates, interactions |
| Feasible Composition Map | Domaine statistiquement couvert et limites de faisabilité |
| Predictive Model Card | Contrat d'entrée, validation, métriques, limites, usage autorisé |

Priorité 1 : qualité/couverture, mappings distributionnels, Pearson/Spearman/dCor, corrélations partielles, clustering, PCA/PLS, ablations, recherche par paires et validation. Priorité 2 : MI/CMI, Sparse PCA/PLS, Graphical Lasso, Beam Search, GAM/GA²M/EBM, régression symbolique. Priorité 3 : Kernel PCA, méthodes complexes, causal discovery exploratoire et optimisation. La priorité est une proposition méthodologique, pas un classement empirique.

Organisation suggérée : 01 Statistical Feature Engineering ; 02 Internal Dependency Analysis ; 03 Structural Analysis ; 04 Interaction Discovery ; 05 Subset Selection ; 06 Target Response Analysis ; 07 Knowledge Discovery ; 08 Robustness and Business Insights ; 09 Predictive Modeling.

## 15. Instructions pour interpréter les résultats fournis à l'IA

Pour chaque résultat ou graphique, préciser : fichier/cellule/source, axe/client, granularité, variables et mapping, effectif et couverture, méthode, direction et magnitude, stabilité, limites et implication métier possible. Comparer les méthodes plutôt que commenter isolément chaque heatmap. Rechercher les contradictions entre Pearson, Spearman, MI/dCor et performances hors apprentissage. Identifier les variables qui semblent utiles uniquement via un mapping ou une interaction, puis les soumettre à ablation et validation. Séparer les résultats réellement calculés des exemples pédagogiques des notebooks.

Produire une synthèse sous forme de tableau : `élément/groupe | mapping | relation interne | association KPI signée | gain validé | stabilité | niveau de confiance | action candidate | validation nécessaire`. Ne pas conclure à une causalité ni conseiller une modification physique sans information sur les leviers industriels. Si des données manquent, préciser exactement lesquelles et pourquoi elles sont nécessaires. Fournir un code reproductible avec paragraphes explicatifs et visualisations adaptées si une implémentation est demandée.

### Critère de réussite

Identifier un ensemble restreint et stable d'informations pertinentes, comprendre la direction et les interactions de leurs associations avec le KPI, puis établir si un modèle peut prédire la performance de profils dans le domaine couvert. Les recommandations de diminution/augmentation d'éléments sont des hypothèses à valider, non des conséquences garanties des corrélations.
