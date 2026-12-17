# OCP — Mine AI : Cracking Rock Profile
## Recommandations scientifiques et techniques pour une solution mine-to-process

**Note de travail pour l'équipe Méthodes — 15 décembre 2026**  
**Objectif :** sélectionner des méthodes avancées, justifiées par les données disponibles, et construire un démonstrateur de décision industrielle de bout en bout.

---

## 1. Recommandation centrale

Le projet ne devrait pas être présenté comme une simple régression de la consommation spécifique d'acide sulfurique (Cs ACS), ni comme un problème classique d'optimisation du transport. Sa valeur réside dans le couplage entre **profil chimique, performance du procédé phosphorique et décisions minières et logistiques sous incertitude**.

La combinaison recommandée est la suivante :

1. **Chimiométrie compositionnelle (ILR-PCA et PLS)** pour comprendre les profils chimiques et caractériser des familles de pulpes.
2. **Régression sur distributions (Distribution Regression)** pour exploiter les analyses journalières ou par train sans perdre toute l'information en moyennant les observations.
3. **Processus gaussien hiérarchique grey-box à observations agrégées (Aggregate-output Gaussian Process)** pour relier les différentes échelles temporelles, incorporer la chimie et quantifier l'incertitude.
4. **Optimisation robuste du mélange et de l'affectation**, puis optimisation distributionnellement robuste (DRO) si le temps et les données le permettent.
5. **Jumeau de simulation et Model Predictive Control (MPC)** pour tester les recettes face aux perturbations et replanifier les flux.

La régression sur distributions et le GP à observations agrégées constituent deux modèles candidats complémentaires, à comparer expérimentalement. Il n'est pas nécessaire de les empiler dans un même modèle pour obtenir une solution crédible. Le LP/MILP reste la référence décisionnelle à battre.

### 1.1. Classement des techniques

| Technique | Problème résolu | Adéquation au projet | Décision |
|---|---|---|---|
| Ridge / PLS / régression physique | Faible nombre de cibles, colinéarité | Très forte | Références indispensables |
| ILR-PCA / PCA robuste | Géométrie des compositions chimiques | Forte si unités compatibles | À implémenter conditionnellement |
| GMM sur coordonnées ILR | Familles de profils observés | Forte | À implémenter |
| Distribution Regression (KME) | Entrées fines, cible mensuelle | Très forte | Priorité scientifique |
| Sliced Wasserstein Kernel | Géométrie des distributions mensuelles | Forte | Variante avancée |
| GP grey-box hiérarchique agrégé | Faible nombre de labels, incertitude, multi-clients | Très forte | Priorité scientifique |
| Modèle d'état / temps de séjour | Décalage entre livraison et consommation | Très forte | À intégrer avec parcimonie |
| LP/MILP de blending | Recettes et affectations réalisables | Très forte | Socle de la démo |
| Robust optimization / DRO | Variabilité et incertitude des teneurs | Très forte | Priorité décisionnelle |
| Pooling non convexe | Mélange intermédiaire commun aux clients | Dépend du réseau | Extension conditionnelle |
| MPC | Replanification après perturbation | Forte | Démo dynamique |
| Decision-Focused Learning | Apprentissage orienté coût opérationnel | Forte à terme | Extension sur scénarios |
| Réseau monotone intégré au MILP | Prédiction contrainte et optimisation | Moyenne | Challenger facultatif |
| Constrained RL | Politique dynamique de contrôle | Faible avec les données actuelles | Ne pas prioriser |

## 2. Ce qui est réellement disponible et ce que cela implique

D'après le document de contexte de l'équipe [S0, sections 2–5, 7, 14–15] :

- L'axe 02 comporte environ 6 000 lignes d'analyses par train ou par jour pour trois clients. Le rapprochement avec la Cs ne donne qu'environ 50–55 mois pour les clients 1 et 2 et 35 mois pour le client 3.
- L'axe 01 fournit des profils de pulpe non affectés explicitement aux huit clients ; certains KPI sont identiques entre clients sur plusieurs mois.
- Les variables sont anonymisées et leurs échelles et unités doivent être confirmées. Les deux axes présentent des niveaux de Cs différents.
- L'EDA rapportée montre des corrélations fortes en niveau, mais très faibles sur les différences mensuelles et instables selon les périodes. Cela limite fortement les conclusions causales et les modèles extrapolatifs.
- Aucune donnée de gisement n'est disponible. Le réseau supply chain détaillé, les capacités, coûts, rendements et cahiers des charges doivent encore être obtenus.

**Conséquence :** les milliers d'analyses chimiques ne constituent pas des milliers de cibles indépendantes. Répliquer une Cs mensuelle sur chaque jour puis procéder à un split aléatoire serait une fuite d'information majeure. Toute solution avancée doit être validée au niveau client-mois, avec une séparation temporelle stricte.

| Nature de l'information | Statut |
|---|---|
| Chimie de la pulpe et Cs mensuelle | Données réelles décrites dans [S0] |
| Résultats de corrélation et PCA | Résultats EDA rapportés dans [S0], non reproduits ici |
| Identité de certains éléments | Hypothèses à vérifier |
| Tonnages, acheminement exact et délais | À obtenir ou à modéliser explicitement |
| Mines, capacités, coûts et perturbations synthétiques | Scénarios de démonstration, pas des données OCP |

## 3. Couche 1 — Représentation avancée des profils chimiques

### 3.1. Compositional Data Analysis (CoDA) : ILR-PCA

Les teneurs chimiques, lorsqu'elles représentent des parties positives et compatibles d'une même composition, vivent dans un simplexe. Les corrélations calculées dans l'espace euclidien brut peuvent être affectées par la contrainte de fermeture. Une transformation log-ratio appropriée permet une analyse plus cohérente de la géométrie relative des concentrations [R1].

Pour une composition positive $x=(x_1,\ldots,x_D)$, une base ILR possible est :

$$
z_j=\sqrt{\frac{j}{j+1}}\log\left(\frac{(\prod_{i=1}^{j}x_i)^{1/j}}{x_{j+1}}\right),\qquad j=1,\ldots,D-1.
$$

On effectue ensuite une PCA sur les coordonnées $z$, éventuellement avec une estimation robuste de la covariance. Les composantes peuvent être interprétées via des balances log-ratio, par exemple richesse phosphatée versus gangue, une fois les identités confirmées.

**Application OCP :** vérifier si les deux axes de variation rapportés par la PCA classique restent stables avec une géométrie compositionnelle et au cours du temps.

**Garde-fous :** ne pas mélanger aveuglément ppm, ratios dérivés, densité, mesures totales et réactives, ou éléments qui ne constituent pas des parties distinctes. Les valeurs nulles, sous seuil de détection et manquantes nécessitent des traitements différents. Conserver aussi les teneurs absolues utiles aux bilans de matière et à la stœchiométrie ; le mélange s'effectue en masse dans l'espace physique, jamais par moyenne des coordonnées ILR.

### 3.2. Sparse Partial Least Squares (sPLS)

La PCA maximise la variance des entrées sans tenir compte de la cible. La PLS recherche des directions latentes informatives pour la Cs. La version sparse combine réduction de dimension et sélection de variables [R2]. Une représentation intuitive de son objectif est de rechercher une direction $w$ maximisant la covariance avec la cible sous une contrainte de parcimonie :

$$
\max_w\;\operatorname{Cov}(Xw,y)^2,
\qquad \|w\|_2=1,\quad \|w\|_1\leq s.
$$

Cette expression est une formulation illustrative d'une direction supervisée parcimonieuse, et non l'algorithme sPLS complet.

**Application :** comparer une PLS à très peu de composantes, Ridge et sPLS sur des observations client-mois. Sélectionner les composantes et la régularisation uniquement dans les fenêtres d'entraînement. Rapporter la stabilité des variables sélectionnées selon les périodes, plutôt qu'une seule liste d'importance.

### 3.3. Familles de pulpes par Gaussian Mixture Models (GMM)

Après standardisation ou transformation ILR si admissible, ajuster :

$$
p(z)=\sum_{k=1}^{K}\pi_k\,\mathcal N(z;\mu_k,\Sigma_k),\qquad \sum_k\pi_k=1.
$$

Comparer quelques valeurs de $K$ à l'aide du BIC, de la stabilité des clusters selon les périodes et de leur interprétabilité. Utiliser une covariance régularisée si nécessaire. Les classes obtenues fournissent des familles chimiques, des proportions historiques et des scénarios corrélés de composition. Une loi logistique-normale dans le cas ILR permet de simuler des compositions positives après transformation inverse.

**Point critique :** les classes sont des familles de pulpes déjà préparées ou mélangées. Il est impossible de les identifier comme des gisements réels à partir de ces seules données. Les « mines virtuelles » sont des sources synthétiques utilisées pour tester le moteur de décision. Les limites et variabilités retenues ne prouvent pas la faisabilité minière.

**Alternatives :** Kernel PCA, Diffusion Maps et UMAP peuvent explorer des structures non linéaires ; ils sont secondaires face à ILR-PCA et sPLS, car leur représentation n'est pas forcément utile à la prédiction ni aux bilans physiques.

## 4. Couche 2 — Rapprochement temporel pulpe → consommation

La date d'analyse n'est pas nécessairement la date d'utilisation dans l'atelier. Il faut reconstituer, autant que possible, le profil de la matière réellement consommée.

### 4.1. Modèle de temps de séjour (Residence Time Distribution)

Soit $x_d$ la composition observée à la livraison au jour $d$. Pour une cuve idéale parfaitement mélangée et des conditions approximativement stationnaires, on peut utiliser un noyau exponentiel normalisé :

$$
h_j(\tau)=\frac{(1-e^{-1/\tau})e^{-j/\tau}}{1-e^{-(J+1)/\tau}},\quad j=0,\ldots,J,
\qquad \widetilde x_d=\sum_{j=0}^{J}h_j(\tau)x_{d-\ell-j}.
$$

$\ell$ représente un délai fixe et $\tau$ un temps de mélange effectif. Cette approximation suppose notamment un débit et un inventaire suffisamment stables. Avec les données de flux et de stock, utiliser plutôt un bilan dynamique de masse et de composants.

Comparer : sans décalage, décalages fixes plausibles et noyau de mélange. Limiter le nombre de paramètres et les calibrer sur l'entraînement seulement. Un décalage choisi statistiquement ne constitue pas une mesure physique du transit : le confirmer auprès d'OCP.

### 4.2. Contrôle des tendances et des confusions

Inclure une référence temporelle (dernière Cs disponible, moyenne mobile, tendance simple), comparer les performances sur niveaux et différences, et mesurer l'apport des variables chimiques au-delà du temps. Les résidus de procédé peuvent être autocorrélés ; un terme AR(1) ou un état latent simple peut être testé si les données le justifient.

Ne pas utiliser d'information future : pour prédire avant livraison, seules les informations disponibles à cette date peuvent entrer dans le modèle. Une estimation rétrospective à partir de la chimie du mois complet constitue une autre tâche, à évaluer séparément.

## 5. Couche 3 — Prédiction multi-échelle de la Cs ACS

### 5.1. Modèle physique grey-box : référence structurante

Si les identités, unités et bases de mesure sont confirmées, une approximation de la demande stœchiométrique s'appuie sur les masses molaires : $98.08/56.08\simeq1.75$ pour CaO et $98.08/40.30\simeq2.43$ pour MgO. Une base simplifiée est :

$$
m_{\mathrm{phys}}(x;\eta)=\frac{1.75\,x_{\mathrm{CaO}}+2.43\,x_{\mathrm{MgO}}}{\eta\,x_{\mathrm{P_2O_5}}}.
$$

Les teneurs doivent être exprimées sur la même base massique sèche, avec $\eta$ le rendement de récupération du P₂O₅. Il s'agit d'une approximation conditionnelle, pas d'un bilan de procédé complet. Le rôle des impuretés, des minéraux, de l'excès de sulfate et des conditions de marche doit être établi avec les spécialistes [R3].

Apprendre ensuite une correction :

$$
\mathrm{Cs}_{c,m}=m_{\mathrm{phys},c,m}+b_c+g(X_{c,m})+\epsilon_{c,m}.
$$

$b_c$ représente un effet client et $g$ une correction régularisée. Ne pas compter deux fois le calcium des carbonates : si le CaO total est déjà comptabilisé, un terme CO₂ indépendant dans le numérateur doit avoir une justification chimique distincte. La monotonie du ratio CaO/P₂O₅ est physiquement plausible toutes choses égales par ailleurs, mais ne doit pas être imposée aux associations marginales ou aux colonnes anonymisées sans confirmation.

En attendant le dictionnaire des variables, utiliser une régression empirique sur les colonnes anonymisées et présenter la stœchiométrie comme une architecture à activer après confirmation. Ne pas convertir les deux axes dans une unité commune sans vérifier leurs KPI.

### 5.2. Distribution Regression avec Kernel Mean Embeddings (KME)

**Question scientifique : deux mois ayant la même composition moyenne mais une variabilité différente produisent-ils une Cs différente ?**

Pour un client $c$ et un mois $m$, les observations fines forment une distribution empirique :

$$
P_{c,m}=\sum_{i=1}^{n_{c,m}}w_{c,m,i}\delta_{x_{c,m,i}},\qquad \sum_iw_{c,m,i}=1.
$$

Les poids devraient représenter la matière réellement consommée ; pour la Cs agrégée, la pondération appropriée dépend de sa base de calcul. À défaut, tester des poids uniformes et clairement les qualifier d'approximation.

Avec un noyau $k$ sur les profils (par exemple un RBF), représenter chaque distribution par :

$$
\mu_P=\sum_iw_i k(x_i,\cdot).
$$

Le noyau entre deux distributions $P$ et $Q$ s'écrit :

$$
K(P,Q)=\langle\mu_P,\mu_Q\rangle=\sum_{i,j}w_i v_j k(x_i,z_j).
$$

Il est positif semi-défini. Appliquer une Kernel Ridge Regression sur les observations client-mois, éventuellement aux résidus du modèle physique :

$$
\alpha=(K+\lambda I)^{-1}r,\qquad \widehat{\mathrm{Cs}}(P)=m_{\mathrm{phys}}(P)+b_c+k_P^T\alpha.
$$

**Pourquoi cette technique est prioritaire :** elle tient compte de la distribution des profils au lieu de résumer chaque mois par une seule moyenne, sans inventer de labels journaliers. Le noyau RBF est non linéaire dans les variables chimiques. Le cadre théorique est développé dans [R4].

**Protocole :** comparer les moyennes, les statistiques moyenne + écart-type + quelques quantiles, et le noyau de distributions. Employer une dimension et une grille de paramètres raisonnables. Pour accélérer les calculs, une approximation par Random Fourier Features peut résumer chaque distribution en un vecteur de caractéristiques moyennes.

**Limite décisionnelle :** un modèle qui apprend la distribution d'un mois a besoin de cette distribution pour évaluer une recette. Un simple vecteur de teneurs moyennes ne suffit pas. Il faut donc simuler les profils de lots et leur mélange avant d'évaluer le coût, ou réserver un modèle linéaire à la première optimisation.

### 5.3. Variante : Sliced Wasserstein Kernel (Optimal Transport)

Une variante compare la géométrie des distributions via des projections unidimensionnelles :

$$
SW_2^2(P,Q)=\int_{\mathbb S^{p-1}} W_2^2(\theta_\#P,\theta_\#Q)\,d\theta.
$$

En pratique, on moyenne sur un ensemble fixe de directions. Pour des mesures à moment d'ordre deux fini, le noyau suivant est un candidat :

$$
K_{SW}(P,Q)=\exp\{-\gamma SW_2^2(P,Q)\}.
$$

L'intérêt est de comparer des changements de distributions de teneurs plutôt que seulement des distances entre moyennes. Voir les travaux de Meunier, Pontil et Ciliberto (ICML 2022) [R5]. Tester la valeur ajoutée par rapport au KME standard avant d'introduire ce coût de calcul supplémentaire. Les échelles chimiques doivent être définies sur l'entraînement.

### 5.4. Aggregate-output Gaussian Process (GP) : modèle phare

On suppose une fonction latente de consommation spécifique $f_c(x)$, évaluée sur des profils fins. La cible mensuelle n'observe qu'une agrégation de cette fonction.

$$
f_c(x)=m_{\mathrm{phys}}(x)+b_c+g_0(x)+g_c(x),
$$

avec $g_0\sim\mathcal{GP}(0,k_0)$ une correction partagée, $b_c\sim\mathcal N(0,\sigma_b^2)$ un effet client, et éventuellement $g_c$ une correction client fortement régularisée. Commencer sans $g_c$ afin de limiter le nombre de paramètres.

Si la Cs mensuelle correspond au ratio acide consommé / P₂O₅ produit, l'agrégation cohérente est :

$$
y_{c,m}=\sum_{d\in m}a_{c,m,d}f_c(\widetilde x_{c,d})+\epsilon_{c,m},
\qquad a_{c,m,d}=\frac{P_{c,d}}{\sum_{d'\in m}P_{c,d'}}.
$$

Ici $P_{c,d}$ est la quantité de P₂O₅ produite au jour $d$. Les poids doivent être adaptés si OCP utilise une autre base pour son KPI. En l'absence de production journalière, des poids uniformes sont une hypothèse de démonstration, pas une mesure exacte.

En notation matricielle, $y=Af+\epsilon$, où $A$ encode l'agrégation. Avec un GP et un bruit gaussien $\Sigma_\epsilon$, on obtient :

$$
\boxed{K_y=AK_fA^T+\Sigma_\epsilon}.
$$

La moyenne est $Am_f$. L'ajustement peut s'effectuer par vraisemblance marginale sur les observations agrégées. Pour une nouvelle observation agrégée de covariance croisée $k_*$ et de variance a priori $k_{**}$ :

$$
\begin{aligned}
\widehat y_* &= m_*+k_*^T K_y^{-1}(y-Am_f),\\
\operatorname{Var}(y_*\mid y)&=k_{**}-k_*^T K_y^{-1}k_*.
\end{aligned}
$$

Ajouter la variance du bruit si l'on prédit une nouvelle mesure plutôt que sa valeur latente. Pour le calcul, ne pas inverser explicitement la matrice : utiliser Cholesky et des résolutions triangulaires.

**Avantage pratique :** la matrice à factoriser est de dimension égale au nombre de cibles agrégées. Les blocs de $AK_fA^T$ peuvent être calculés directement comme des sommes de noyaux pondérées, sans matérialiser toute la matrice quotidienne. Cela rapproche cette méthode de la régression sur distributions, tout en offrant un modèle probabiliste et une interprétation latente. L'article [R6] traite plus généralement l'apprentissage sur sorties agrégées.

**Attention :** l'observation mensuelle ne permet pas d'identifier de manière unique les variations quotidiennes. Les prédictions quotidiennes sont des estimations dépendant du modèle et de ses hypothèses, et ne doivent pas être présentées comme des mesures vérifiées. Les intervalles GP ne sont pas automatiquement calibrés face à une dérive industrielle.

### 5.5. Réseau de neurones contraint : alternative, non priorité

Pour répondre à la piste de la professeure, un petit réseau monotone ou régularisé physiquement pourrait apprendre $g_\theta$ dans un grey-box. Une pénalité indicative, sur les variables dont la monotonie est validée, serait :

$$
\mathcal L(\theta)=\mathcal L_{\mathrm{prediction}}+\lambda\sum_{j\in M}\mathbb E_x\big[\max(0,-\partial_j f_\theta(x))^2\big]+\gamma\|\theta\|^2.
$$

Cette pénalité ne garantit pas la monotonie globale ; une architecture monotone ou une vérification des contraintes sur le domaine est préférable pour une garantie formelle. Un petit réseau ReLU peut être encodé en MILP avec des bornes valides, mais les ratios, les produits variables et la physique non linéaire ne deviennent pas linéaires par cette seule opération.

Ne pas investir en premier dans un Transformer, LSTM massif, VAE ou PINN : le goulot est le manque de cibles et de traçabilité. Un modèle hybride parcimonieux a une meilleure justification ici. Un réseau contraint ne doit être retenu que s'il bat les baselines temporelles.

## 6. Couche 4 — Optimisation mine-to-client sous incertitude

### 6.1. LP/MILP de référence avec bilans physiques

Pour une première matrice de fabrication sans pools partagés, définir $x_{ic}$ comme les tonnes sèches livrées de la source virtuelle $i$ au client $c$, et $g_{ie}$ la teneur massique de l'élément $e$. Si $D_c>0$ est la demande sèche fixée :

$$
\sum_i x_{ic}=D_c,\qquad \sum_c x_{ic}\leq \mathrm{Cap}_i,\qquad x_{ic}\geq0.
$$

$$
L_{ce}D_c\leq\sum_i g_{ie}x_{ic}\leq U_{ce}D_c.
$$

Pour un ratio maximal CaO/P₂O₅, avec dénominateur strictement positif :

$$
\sum_i(g_{i,\mathrm{CaO}}-r_c g_{i,\mathrm{P_2O_5}})x_{ic}\leq0.
$$

L'objectif doit être exprimé en coûts cohérents. Par exemple, avec $P_c=\eta_c\sum_i g_{i,\mathrm{P_2O_5}}x_{ic}$, la masse de P₂O₅ produite, et $\mathrm{Cs}_c$ exprimée en tonnes d'acide par tonne de P₂O₅ :

$$
\min_x\;\sum_{i,c}c_{ic}x_{ic}+p_a\sum_c P_c\,\mathrm{Cs}_c(q_c).
$$

Un point essentiel est que $P_c\,\mathrm{Cs}_c(q_c)$ n'est pas nécessairement linéaire, même si la Cs est prédite par une régression linéaire sur les concentrations. Dans le modèle stœchiométrique simplifié du §5.1, le dénominateur peut s'annuler exactement avec $P_c$, ce qui donne un coût acide linéaire. Pour un modèle ML non linéaire, utiliser des recettes candidates préévaluées, une approximation contrôlée ou un solveur adapté.

**Solution pragmatique :** générer une bibliothèque de recettes physiquement admissibles, évaluer leur coût et leur incertitude avec le modèle Cs, puis optimiser les quantités et affectations par LP/MILP. Une sélection de recettes par lot permet de préserver la cohérence de la prédiction au niveau du mélange. Cette discrétisation limite le domaine exploré et ne garantit pas l'optimum du problème continu ; comparer les résultats en enrichissant la bibliothèque.

### 6.2. Le Pooling Problem : extension si des bacs de mélange sont partagés

Lorsque plusieurs flux entrent dans un même bac et que le mélange est ensuite réparti entre différents clients, tous les flux sortants du bac doivent avoir la même qualité instantanée (hypothèse de mélange parfait).

$$
q_{ke}\sum_c y_{kc}=\sum_i g_{ie}x_{ik},\qquad \sum_i x_{ik}=\sum_c y_{kc}.
$$

Le composant $e$ livré au client $c$ depuis le bac $k$ vaut $q_{ke}y_{kc}$, produit de deux variables. Le problème devient potentiellement non convexe. Une relaxation de McCormick pour $w=ab$ avec $a\in[a_L,a_U]$, $b\in[b_L,b_U]$ est :

$$
\begin{aligned}
w&\ge a_Lb+b_La-a_Lb_L,\\
w&\ge a_Ub+b_Ua-a_Ub_U,\\
w&\le a_Ub+b_La-a_Ub_L,\\
w&\le a_Lb+b_Ua-a_Lb_U.
\end{aligned}
$$

On peut raffiner les bornes par partitionnement et spatial branch-and-bound [R7]. Une relaxation ne suffit pas à garantir la faisabilité du mélange original : vérifier les bilans et les produits bilinéaires après résolution. Si le réseau réel comporte des routes indépendantes sans pools partagés, conserver le LP/MILP plus simple.

Pour un stockage multi-période, suivre non seulement la masse totale mais aussi les masses de chaque constituant ; imposer les bilans de stock, délais et capacités. Les variables de flux doivent distinguer tonnage extrait, traité, transporté et livré lorsque les rendements diffèrent.

### 6.3. Optimisation robuste : première extension recommandée

Si les teneurs $g_{ie}$ sont incertaines, utiliser par exemple un ensemble d'incertitude en intervalles ou à budget. Pour des impuretés dont la teneur doit rester sous un seuil :

$$
\sup_{g\in\mathcal U}\sum_i g_{ie}x_{ic}\leq U_{ce}D_c.
$$

Pour la qualité minimale, employer le pire cas inférieur. Dans le cas d'intervalles indépendants et de flux non négatifs, la borne supérieure est obtenue en utilisant les concentrations maximales. Des ensembles corrélés ou à budget évitent un conservatisme excessif, sous réserve de respecter la cohérence des compositions.

### 6.4. Distributionally Robust Optimization (DRO) avec distance de Wasserstein

La robustesse classique porte sur des réalisations possibles ; la DRO porte sur l'incertitude de la loi de probabilité elle-même [R8]. Soit $\xi$ un scénario conjoint (teneurs, rendement, disponibilité, coûts, résidus de prédiction). L'objectif est :

$$
\min_{x\in\mathcal X}\sup_{Q\in\mathcal P}\mathbb E_Q[C(x,\xi)],
\qquad \mathcal P=\{Q: W_1(Q,\widehat P_N)\leq\varepsilon\}.
$$

Une contrainte de qualité robuste en probabilité peut être exprimée par :

$$
\sup_{Q\in\mathcal P}Q\big(g_j(x,\xi)>0\big)\leq\alpha.
$$

Ici $g_j>0$ représente une violation de spécification. Les contraintes probabilistes conjointes nécessitent une attention particulière ; elles ne sont pas généralement des LP. Une approximation par CVaR, un ensemble de scénarios fini ou une reformulation robuste spécifique peut être utilisée, en distinguant clairement garanties et approximations.

**Prototype réellement faisable :** commencer par des scénarios conjoints et une fonction de coût affine en flux pour chaque scénario. Sur un support fini de scénarios $\xi_s$ et de poids nominaux $\hat p_r$, définir les masses de transport $\pi_{rs}$ avec $\sum_s\pi_{rs}=\hat p_r$, $\pi_{rs}\ge0$, et $\sum_{r,s}d_{rs}\pi_{rs}\le\varepsilon$. Le pire coût espéré sur ce support est donné par le dual :

$$
\min_{\lambda\ge0,\,v_r\in\mathbb R}\;\lambda\varepsilon+\sum_r\hat p_r v_r
\quad\text{s.c.}\quad v_r+\lambda d_{rs}\ge C(x,\xi_s)\;\forall r,s.
$$

Cette formulation permet une intégration LP/MILP lorsque $C(x,\xi_s)$ est affine en $x$ et les autres contraintes sont linéaires. Elle est exacte pour l'ensemble d'ambiguïté discret spécifié, pas pour un support continu arbitraire. Choisir une distance tenant compte des unités et corrélations, et tester la sensibilité au rayon $\varepsilon$.

**Démonstration :** comparer coût nominal, coût moyen hors échantillon, quantile du coût, fréquence et ampleur de non-conformité. La robustesse ne concerne que les scénarios et ensembles étudiés. Avec des sources virtuelles, elle ne démontre pas une fiabilité minière réelle.

## 7. Couche 5 — Simulation, replanification et apprentissage orienté décision

### 7.1. Jumeau de simulation et Model Predictive Control (MPC)

Construire une maquette de simulation à événements discrets ou à pas de temps, avec stocks, flux, mélange, délais, capacité et panne. Utiliser les profils de pulpe observés pour caractériser des scénarios chimiques ; préserver autant que possible les corrélations et les dépendances temporelles (rééchantillonnage par blocs, par exemple).

À chaque période, MPC résout un problème sur l'horizon $H$ :

$$
\min_{u_t,\ldots,u_{t+H-1}}\sum_{h=0}^{H-1}C(s_{t+h},u_{t+h}),
\qquad s_{t+h+1}=F(s_{t+h},u_{t+h},\xi_{t+h}).
$$

On applique uniquement $u_t$, puis on met à jour les stocks et les disponibilités et on résout à nouveau. Les contraintes de qualité et de capacité restent explicites [R9].

**Scénarios live :** une source indisponible, une hausse des exigences de BPL, une dérive MgO confirmée ou une réduction de capacité logistique. Comparer plan fixe et replanification. Prévoir des demandes non satisfaites pénalisées ou des variables d'écart explicitement signalées pour diagnostiquer une situation infaisable ; ne jamais afficher une violation comme un plan conforme.

Sans connexion aux systèmes réels et sans calibration opérationnelle, le terme rigoureux est **prototype de jumeau numérique / simulateur de chaîne**, et non jumeau industriel opérationnel validé.

### 7.2. Decision-Focused Learning (DFL) / Smart Predict, then Optimize (SPO)

L'erreur de prédiction n'est pas nécessairement proportionnelle à la perte économique. Pour un vecteur de coûts vrai $c$ et prédit $\hat c$, définir :

$$
z^*(\hat c)=\arg\min_{z\in\mathcal Z}\hat c^Tz,
\qquad \mathcal L_{\mathrm{SPO}}=c^Tz^*(\hat c)-c^Tz^*(c).
$$

SPO+ offre une perte de substitution pour des formulations adaptées [R10]. Cette approche est particulièrement pertinente si l'on dispose de coûts observés sur des recettes ou lots et d'instances historiques complètes de décision. Les trois clients et les Cs mensuelles ne suffisent pas à identifier directement ces coûts contrefactuels.

**Recommandation :** démontrer d'abord le cadre predict-then-optimize classique. Si le moteur fonctionne, comparer sur scénarios synthétiques une prédiction entraînée pour MAE à une prédiction orientée coût, sans présenter les gains simulés comme historiques.

### 7.3. Reinforcement Learning (RL)

Un agent pourrait observer les stocks, demandes, états des équipements et qualités, puis agir sur l'allocation des flux. Les contraintes de sécurité et de qualité devraient être garanties par un filtre d'actions réalisables, un solveur ou une méthode de RL contraint adaptée. Le simple ajout d'une pénalité à la récompense ne garantit pas la conformité.

**Décision :** MPC d'abord. Il est plus direct, explicable et adapté à l'absence de simulateur calibré. RL uniquement comme extension expérimentale comparée à MPC sur exactement les mêmes scénarios. Un agent LLM peut servir d'interface au solveur et à la simulation, mais ne doit pas décider lui-même de la faisabilité ni inventer des gains.

## 8. Validation scientifique : protocole à suivre avant la démo

### 8.1. Comparaisons de modèles

| Expérience | Entrée | Modèle | Question testée |
|---|---|---|---|
| B0 | Historique de Cs | Moyenne par client / dernière valeur disponible | La chimie apporte-t-elle plus que la persistance ? |
| B1 | BPL + ratio CaO/P₂O₅ confirmés | Régression linéaire | Référence explicitement demandée par OCP |
| B2 | Moyennes chimiques mensuelles | Ridge ou PLS | L'enrichissement multiparamétrique aide-t-il ? |
| B3 | Moyennes, écarts-types, quantiles limités | Ridge ou PLS | La variabilité apporte-t-elle de l'information ? |
| M1 | Distribution des profils | Kernel Ridge avec KME | Le traitement distributionnel est-il utile ? |
| M2 | Distribution des profils | Sliced Wasserstein Kernel | La géométrie de transport optimal améliore-t-elle M1 ? |
| M3 | Observations fines et agrégation | GP hiérarchique, avec et sans physique | La structure multi-échelle et le partage entre clients améliorent-ils la prédiction ? |

Les modèles M1 et M3 sont les deux premiers challengers avancés à réaliser. M2 est une extension si M1 présente déjà un intérêt ou si les données montrent des changements de distribution significatifs.

### 8.2. Découpage temporel

- Axe 02 en priorité : conserver un bloc final de mois réellement observés (idéalement 9 à 12 mois si la couverture le permet), avec les mêmes dates limites entre clients.
- Confirmer d'abord si le bloc 2026 correspond à une performance réalisée ou à une cible. Sinon, l'exclure de la validation des performances réalisées.
- Utiliser une validation rolling-origin sur la partie apprentissage : par exemple entraîner sur les premiers mois, valider sur les trois mois suivants, puis avancer la fenêtre.
- Recalculer imputation, échelles, PCA, clusters et hyperparamètres dans chaque fenêtre. Si les fenêtres de consommation se chevauchent, employer un embargo temporel adapté au délai de transit et aux caractéristiques utilisées.
- Traiter l'axe 01 séparément ; en l'absence de traçabilité, ses huit clients ne constituent pas huit expériences indépendantes. Ne pas fusionner les KPI entre axes sans unités et définitions compatibles.
- Conserver le test final jusqu'au choix du modèle ; ne pas l'utiliser pour sélectionner un décalage ou une méthode.

### 8.3. Métriques de prédiction et explicabilité

$$
\mathrm{MAE}=\frac1n\sum_i|y_i-\widehat y_i|,
\qquad \mathrm{Bias}=\frac1n\sum_i(\widehat y_i-y_i).
$$

Rapporter les erreurs par client, par période, la moyenne macro entre clients, les erreurs sur variations mensuelles et le gain de MAE par rapport à B0 et B1. Comparer les erreurs de manière appariée ; si possible, utiliser un bootstrap par blocs temporels en signalant son incertitude avec si peu de périodes.

Pour les modèles probabilistes, mesurer la couverture empirique et la largeur des intervalles. La prédiction conforme standard ne donne pas automatiquement sa garantie sous dépendance temporelle et dérive ; une calibration chronologique ou des variantes pondérées peuvent être étudiées [R11]. Avec peu de mois de calibration, les intervalles sont eux-mêmes incertains.

Pour l'explication : coefficients et balances interprétables, ablation de groupes chimiques, courbes ALE et sensibilités locales sur le domaine observé. SHAP est envisageable, mais les variables chimiques corrélées rendent l'attribution ambiguë. Les effets estimés ne sont pas des effets causaux démontrés ; sans conditions de marche, des confusions persistent. Comparer les effets aux mécanismes chimiques connus et aux résultats sur différences mensuelles.

**Critère de sélection :** si aucun modèle n'améliore de façon crédible les références temporelles et le modèle demandé par OCP, garder la meilleure référence. Montrer le résultat négatif et expliciter les données de procédé nécessaires ; ne pas transformer un bon ajustement en entraînement en promesse industrielle.

### 8.4. Comparaisons d'optimisation

| Plan | Méthode | Mesures |
|---|---|---|
| O0 | Recette fondée sur BPL seul ou allocation nominale | Coût, acide, conformité |
| O1 | LP/MILP multiparamétrique déterministe | Même mesures + temps de résolution |
| O2 | LP robuste à intervalles / budget | Coût de robustesse et violations hors échantillon |
| O3 | DRO à scénarios | Coût moyen et extrême, robustesse au changement de loi |
| O4 | MPC avec O1 ou O2/O3 comme planificateur | Ruptures, retards, stabilité des recettes, temps de replanification |

Toutes les méthodes doivent recevoir les mêmes demandes, scénarios de test et contraintes. Les scénarios d'évaluation doivent être distincts de ceux utilisés pour régler les marges. Présenter le compromis coût/conformité sous forme de frontière de Pareto. Pour un modèle approché, rapporter le gap solveur et la faisabilité dans le modèle physique original, en distinguant gap de résolution et erreur d'approximation du modèle.

Le gain en tonnes d'acide ne peut être calculé physiquement qu'avec les unités confirmées et les tonnages de P₂O₅ correspondants. Les gains calculés avec des volumes et coûts hypothétiques sont des gains **conditionnels à un scénario**, et non des économies réelles d'OCP.

## 9. Architecture proposée

```mermaid
flowchart TD
    A[Analyses chimiques réelles] --> B[Nettoyage, CoDA et familles de pulpes]
    A --> C[Alignement temporel et agrégation]
    D[Cs mensuelles réelles] --> E[Modèle Cs et validation temporelle]
    B --> E
    C --> E
    F[Chimie et bilans physiques confirmés] --> E
    E --> G[Évaluation des recettes et incertitude]
    H[Sources virtuelles et réseau hypothétique] --> G
    G --> I[LP MILP de référence et optimisation robuste]
    I --> J[Simulateur de chaîne et stress tests]
    J --> K[MPC et replanification]
    K --> I
    J --> L[Tableau de bord pour ingénieurs]
```

Le modèle Cs est évalué sur des données réelles de pulpe et de performance. L'optimisation amont est testée sur des hypothèses explicites jusqu'à réception des données de gisement et du schéma logistique. Cette séparation doit être visible dans l'interface.

### 9.1. Répartition des tâches de l'équipe

| Lot | Responsabilité | Livrable |
|---|---|---|
| Data / EDA | Audit des unités, jointures, dérives, ILR-PCA conditionnelle, clusters | Table client-mois et profils chimiques documentés |
| ML | Baselines, KME, GP agrégé, calibration temporelle | Tableau comparatif, prédictions et incertitudes |
| Recherche opérationnelle | Matrice de fabrication, contraintes, LP/MILP puis robuste | Recettes, coûts, écarts de faisabilité et prix duaux LP |
| Simulation | Scénarios, stocks, mélange, perturbations et MPC | Comparatif plan nominal / robuste et replanification |
| Intégration | Interface et scénario de démonstration | Workflow complet, provenance des données et hypothèses |

### 9.2. Ordre d'implémentation et critères de passage

| Étape | À réaliser | Condition pour avancer |
|---|---|---|
| 0 | Dictionnaire des colonnes, unités, statut 2026, traçabilité | Définition du KPI et limites documentées |
| 1 | Baselines temporelles et PLS/Ridge | Pipeline sans fuite, métriques reproductibles |
| 2 | KME puis GP agrégé avec noyau simple | Comparaison honnête avec les baselines |
| 3 | Familles synthétiques et LP/MILP | Bilans corrects, recettes faisables, hypothèses visibles |
| 4 | Robustesse et scénarios | Test hors échantillon, coût de robustesse mesuré |
| 5 | Simulateur et MPC | Démo reproductible après une perturbation |
| 6 | DRO Wasserstein, pooling avancé, DFL ou RL | Uniquement si le socle est stable et la technique justifiée |

**Outils possibles :** scikit-learn pour les références et les noyaux ; NumPy/SciPy pour le GP agrégé (ou GPyTorch si nécessaire) ; POT pour les variantes de transport optimal ; Pyomo/HiGHS pour LP/MILP et formulations robustes linéaires ; SimPy pour la simulation. Pour un pooling non convexe, étudier un solveur global compatible ou une approximation MILP avec bornes. Aucun code n'est inclus dans cette note.

## 10. Positionnement devant OCP et déroulé de la démo

OCP a déjà publié un travail de transformation industrielle par la recherche opérationnelle, reconnu dans le cadre du Franz Edelman Award 2021 [R12]. Le simple fait de présenter un MILP de supply chain n'est donc pas en soi une innovation pour ce groupe.

La différenciation proposée est de transformer la qualité de la roche en une **variable de décision multiparamétrique et incertaine**, avec un modèle de performance procédé validé dans le temps et un mécanisme explicite de gestion du risque dans les recettes. Il s'agit d'une proposition de contribution appliquée, pas d'une revendication de nouveauté mondiale démontrée.

Démo recommandée en 5–7 minutes :

1. Montrer deux profils de pulpe de BPL comparable et expliquer pourquoi leurs distributions chimiques et performances prédites peuvent différer.
2. Présenter la performance du modèle sur des mois non vus, l'incertitude et ses limites.
3. Sélectionner des demandes clients et afficher la matrice de fabrication proposée, avec les spécifications et coûts de scénario.
4. Modifier une disponibilité ou une exigence client ; montrer comment le plan se réajuste.
5. Comparer le plan nominal et robuste sur les mêmes stress tests : coût, conformité et risque.
6. Conclure sur les données nécessaires pour passer de la maquette synthétique à une intégration réelle chez OCP.

## 11. Informations indispensables à demander à OCP

| Donnée à confirmer / obtenir | Raison scientifique ou opérationnelle |
|---|---|
| Identité, unité, base sèche/humide et mise à l'échelle de chaque élément | Activer CoDA, stœchiométrie et contraintes chimiques |
| Définition des KPI des deux axes et statut du bloc 2026 | Validité de la cible et comparaisons |
| Tonnages par train, dates de consommation et production P₂O₅ | Pondération correcte des agrégations et coûts acide |
| Affectation aux ateliers et inventaires des bacs | Reconstruction du profil réellement consommé |
| Débit, temps de transit, stockage et mélange | Estimation physique des délais |
| Température, taux de solides, rendement, excès de sulfate, arrêts | Distinguer effet qualité et effet conduite du procédé |
| Analyses de gisement, provenance des lots et rendements de préparation | Relier la recette minière aux teneurs livrées |
| Réseau, capacités, coûts et contraintes de lots | Formulation logistique opérationnelle |
| Spécifications contractuelles client | Garanties de conformité réelles |

Les quantiles historiques de qualité peuvent servir de bornes de scénario en attendant les spécifications, mais ne sont pas des exigences contractuelles. Les bornes marginales seules ne garantissent pas non plus qu'une combinaison de teneurs soit physiquement réalisable.

## 12. Références et lectures prioritaires

### Source interne

- **[S0]** Équipe OCP, *OCP « Mine AI : Cracking Rock Profile » — Contexte complet du projet*, 15 décembre 2026, fichier `OCP_Rock_Profile_contexte_complet (1).md`. Source des contraintes, résultats EDA rapportés et informations sur les jeux de données ; le PDF du brief et les fichiers Excel d'origine n'ont pas été réanalysés pour cette note.

### Sources scientifiques et institutionnelles

Les pages d'éditeurs, actes de conférences ou dépôts institutionnels ci-dessous ont été retrouvés lors de la préparation de cette note. Les références étayent les cadres méthodologiques ; elles ne constituent pas une validation expérimentale de leur efficacité chez OCP.

- **[R1]** Filzmoser, P., Hron, K., & Reimann, C. (2009). *Principal component analysis for compositional data with outliers*. Environmetrics, 20, 621–632. [DOI](https://doi.org/10.1002/env.966) · [Dépôt TU Wien](https://repositum.tuwien.at/handle/20.500.12708/165919). **À lire pour :** ACP robuste de données géochimiques et transformation log-ratio.
- **[R2]** Chun, H., & Keleş, S. (2010). *Sparse partial least squares regression for simultaneous dimension reduction and variable selection*. JRSS Series B, 72(1), 3–25. [DOI](https://doi.org/10.1111/j.1467-9868.2009.00723.x) · [Texte intégral](https://pmc.ncbi.nlm.nih.gov/articles/PMC2810828/). **À lire pour :** réduction de dimension supervisée.
- **[R3]** *Quality of Phosphate Rocks from Various Deposits Used in Wet Phosphoric Acid and P-Fertilizer Production* (2023). Materials, 16(2), 793. [Article](https://www.mdpi.com/1996-1944/16/2/793) · [PubMed Central](https://pmc.ncbi.nlm.nih.gov/articles/PMC9864751/). **À lire pour :** composition et impuretés des phosphates, dont Khouribga et Bou Craa, procédé humide.
- **[R4]** Szabó, Z., Sriperumbudur, B. K., Póczos, B., & Gretton, A. (2016). *Learning Theory for Distribution Regression*. JMLR, 17(152), 1–40. [Article](https://www.jmlr.org/beta/papers/v17/14-510.html). **À lire en priorité :** apprentissage à partir de distributions empiriques.
- **[R5]** Meunier, D., Pontil, M., & Ciliberto, C. (2022). *Distribution Regression with Sliced Wasserstein Kernels*. ICML, PMLR 162, 15501–15523. [Actes officiels](https://proceedings.mlr.press/v162/meunier22b.html) · [Prépublication](https://arxiv.org/abs/2202.03926). **À lire pour :** noyaux fondés sur le transport optimal.
- **[R6]** Law, H. C. L., et al. (2018). *Variational Learning on Aggregate Outputs with Gaussian Processes*. NeurIPS 31. [Actes officiels](https://proceedings.neurips.cc/paper/2018/hash/24b43fb034a10d78bec71274033b4096-Abstract.html). **À lire en priorité :** cibles observées à une échelle agrégée.
- **[R7]** Dey, S. S., & Gupte, A. (2015). *Analysis of MILP Techniques for the Pooling Problem*. Operations Research, 63(2), 412–427. [Notice bibliographique](https://ideas.repec.org/a/inm/oropre/v63y2015i2p412-427.html) · [Version de recherche](https://optimization-online.org/2013/04/3849/). **À lire pour :** relaxations et approximations MILP du pooling.
- **[R8]** Mohajerin Esfahani, P., & Kuhn, D. (2018). *Data-driven distributionally robust optimization using the Wasserstein metric: performance guarantees and tractable reformulations*. Mathematical Programming, 171, 115–166. [DOI / article ouvert](https://doi.org/10.1007/s10107-017-1172-1) · [EPFL](https://infoscience.epfl.ch/entities/publication/a785a796-96d5-4510-84e1-8ab1b7f903b2). **À lire en priorité :** optimisation robuste face à l'incertitude distributionnelle.
- **[R9]** Qin, S. J., & Badgwell, T. A. (2003). *A survey of industrial model predictive control technology*. Control Engineering Practice, 11(7), 733–764. [DOI](https://doi.org/10.1016/S0967-0661(02)00186-7). **À lire pour :** MPC industriel et replanification.
- **[R10]** Elmachtoub, A. N., & Grigas, P. (2022). *Smart “Predict, then Optimize”*. Management Science, 68(1), 9–26. [DOI](https://doi.org/10.1287/mnsc.2020.3922) · [Prépublication](https://arxiv.org/abs/1710.08005). **À lire pour :** loss orientée décision.
- **[R11]** Barber, R. F., Candès, E. J., Ramdas, A., & Tibshirani, R. J. (2023). *Conformal prediction beyond exchangeability*. Annals of Statistics, 51(2). [Prépublication](https://arxiv.org/abs/2202.13415). **À lire pour :** limites des garanties conformes sous dérive et dépendance.
- **[R12]** Becker, A., Benabderrazik, K., Bertsimas, D., et al. (2022). *Toward Global Food Security: Transforming OCP Through Analytics*. INFORMS Journal on Applied Analytics, 52(1), 90–107. [Notice bibliographique](https://ideas.repec.org/a/inm/orinte/v52y2022i1p90-107.html) · [Présentation institutionnelle INFORMS](https://www.informs.org/Impact/O.R.-Analytics-Success-Stories/Global-Food-Security). **À lire en priorité :** état de l'art spécifique à OCP et positionnement du projet.

---

## Conclusion : choix définitif proposé

**Pilier ML :** Kernel Mean Embeddings et GP grey-box agrégé, comparés aux références PLS/Ridge et temporelles.  
**Pilier optimisation :** blending LP/MILP robuste, puis DRO Wasserstein discret si les premières expériences sont concluantes.  
**Pilier démo :** simulateur et replanification MPC, avec distinction explicite des données réelles et synthétiques.

La qualité du projet reposera sur la preuve que les informations chimiques améliorent réellement la prédiction, que les recettes respectent des bilans physiques, et que la prise en compte de l'incertitude apporte un bénéfice opérationnel mesurable dans les scénarios étudiés. Ces trois preuves priment sur le nombre de techniques employées.
