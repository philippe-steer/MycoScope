# Calages

## 2026-10-30 — adopté : phénologie de 3 espèces

Rapport complet : [report-2026-10-30.md](report-2026-10-30.md), figures : `figures-2026-10-30/`.

Adopté dans `species.json` (paramètres de fructification seulement) :

| Espèce | délai pluie → poussée | R₀ | gain VC (nats/obs.) |
|---|---|---|---|
| Cèpe de Bordeaux | 10 → 14,5 j | 30 → 39 mm | +0,13 |
| Cèpe d'été / tête de nègre | 9 → 15,6 j | 25 → 33 mm | +0,15 |
| Coulemelle | 8 → 13,5 j | 20 → 33 mm | +0,18 |

Non adopté :
- **Phénologie des 9 autres espèces** : score encore inférieur au hasard après calage, délais peu crédibles
  (4 j pour la girolle). Probable biais d'effort : les observateurs sortent juste après la pluie.
  À refaire avec des témoins pondérés par l'effort (observations des autres champignons).
- **Habitat** : gains d'AUC faibles et poids marqués par l'accessibilité (alluvions en tête pour le cèpe,
  hêtre en baisse) ; on garde les a priori.
- **Nappes** : gain estimé nul (observations rarement en fond humide) ; on garde l'a priori 0,15.
  TWI confirmé (0,026 contre 0,03).

## 2026-10-30 (soir) — correction du biais d'effort, phénologie de 8 espèces de plus

Rapport : [report-2026-10-30-effort.md](report-2026-10-30-effort.md), figures : `figures-2026-10-30-effort/`.

Les observateurs sortent juste après la pluie : sans correction, le délai pluie → poussée
s'effondre (girolle 4 j au premier calage ; test synthétique : 3 j estimés pour 12 j vrais).
Les jours témoins sont désormais pondérés par les observations de **polypores pérennes**
(amadouvier, ganoderme, tramète…, 14 560 observations), visibles toute l'année et donc
traceurs des sorties. Après correction, le score a priori devient positif pour 10 espèces sur 12.

Adopté (phénologie, gain VC ≥ 0,02) :

| Espèce | délai | R₀ | gain VC | remarque |
|---|---|---|---|---|
| Bolet bai | 9 → 8,5 j | 25 → 40 mm | +0,11 | |
| Lactaire délicieux / sanguin | 10 → 14,5 j | 30 → 41 mm | +0,08 | |
| Chanterelle jaunissante | 12 → 6,4 j | 30 → 45 mm | +0,07 | 177 obs. |
| Trompette de la mort | 14 → 23,2 j | 35 → 46 mm | +0,07 | poussée lente |
| Pied de mouton | 12 → 13,5 j | 25 → 19 mm | +0,04 | |
| Cèpe des pins | 10 → 12 j | 30 → 41 mm | +0,04 | 130 obs., incertain |
| Girolle | 8 → 5,5 j | 20 → 30 mm | +0,03 | délai court, à surveiller |
| Chanterelle en tube | 12 → 9,5 j | 30 → 33 mm | +0,03 | |

Inchangé : cèpes de Bordeaux et d'été, coulemelle (déjà calés, gain nul) ; morille (score
toujours négatif) ; habitat ; nappes (gain estimé nul). Tendance générale : R₀ plus élevé
(≈ 40 mm) que les a priori. Les intervalles bootstrap du rapport ne sont pas fiables
(ré-ajustements trop courts) : à refaire avant toute publication.

## 2026-11-29 — mesure honnête de la prévision, recalage, climat régional, lisières

Données : 12 836 observations datées (GBIF, 2000-2025), météo SAFRAN-SIM2 (8 km), 14 500 traceurs d'effort
(polypores pérennes). **Nettoyage** : un jeu de données (785 observations, 10 espèces) portait une date de
remplissage (1ᵉʳ avril 2016) ; il faussait le calage précédent. Les jeux dont plus de 20 % des dates tombent
le 1ᵉʳ du mois sont désormais écartés.

**Nouvelle mesure** : gain de log-vraisemblance par observation *au-delà de l'effort seul* (combien de
naturalistes sortaient ce jour-là), avec deux jeux de témoins : même lieu ±1-3 semaines (le bon moment dans
la saison) et même date ±1-10 ans (la bonne année). Fenêtres de 75 jours comme dans l'appli. Le calage
précédent comparait au hasard, pas à l'effort : plusieurs espèces semblaient prédites alors que le modèle
n'apportait rien de plus que le calendrier des sorties.

| Espèce | obs. | score a priori (VC) | score calé (VC) | adopté | délai | climat (AUC VC) |
|---|---|---|---|---|---|---|
| Bolet bai | 1354 | -0.129 | +0.006 | oui | 8.5 → 21.7 j | 0.63 (adopté) |
| Cèpe de Bordeaux | 1767 | +0.053 | +0.065 | non | 14.5 → 14.5 j | 0.59 (adopté) |
| Cèpe des pins | 160 | -0.159 | +0.072 | oui | 12.0 → 16.5 j | 0.70 (adopté) |
| Cèpe d'été / tête de nègre | 1106 | +0.423 | +0.413 | non | 15.6 → 15.6 j | 0.59 |
| Chanterelle jaunissante | 192 | -0.236 | -0.291 | non | 6.4 → 6.4 j | 0.71 (adopté) |
| Chanterelle en tube | 1017 | -0.214 | -0.124 | oui | 9.5 → 10.5 j | 0.63 (adopté) |
| Coulemelle | 1739 | +0.188 | +0.209 | oui | 13.5 → 13.5 j | 0.57 (adopté) |
| Girolle | 1520 | -0.068 | +0.032 | oui | 5.5 → 3.5 j | 0.63 (adopté) |
| Lactaire délicieux / sanguin | 1122 | -0.185 | +0.009 | oui | 14.5 → 24.5 j | 0.65 |
| Morille | 476 | -0.580 | -0.118 | oui | 7.0 → 13.5 j | 0.54 |
| Pied de mouton | 1700 | -0.158 | -0.026 | oui | 13.5 → 22.5 j | 0.59 |
| Trompette de la mort | 683 | +0.056 | +0.125 | oui | 23.2 → 22.9 j | 0.54 |

Phénologie adoptée si le gain en validation croisée (blocs d'années) dépasse 0,02 ; les **bornes de saison
restent a priori** : le calage les raccourcissait (fin de saison avancée), signe d'un biais d'effort résiduel
en fin d'automne plutôt que d'une vraie fin de pousse. Après recalage, 8 espèces sur 12 ont un score positif
au-delà de l'effort ; girolle (délai 3,5 j) et lactaires (24,5 j) restent à surveiller.

**Habitat.** La plupart des coordonnées GBIF de champignons sont floutées (médiane 2,8 km) : l'habitat au
pixel ne peut être validé que sur les ~16 % d'observations précises à 200 m. Sur celles-ci, contre les
traceurs d'effort : habitat a priori AUC 0,49-0,67. Deux améliorations adoptées :
- **lissage de lisière** (moyenne sur 7×7 pixels, ≈ 190 m) : AUC +0,01 à +0,05 pour 10 espèces sur 10 ;
- **enveloppe climatique** (normales SIM2 2000-2025 : T été, TN hiver, P annuelle, P automne, bilan hydrique
  d'été ; régression présence/traceurs, VC spatiale par blocs de 0,5°), facteur 0,3-1 (α = 0,5), adoptée
  pour 7 espèces où l'AUC hors échantillon de habitat × climat progresse.
Le tableau d'hôtes n'est pas recalé : les traceurs (polypores, souvent sur hêtre) biaisent la comparaison
par essence.

Scripts d'analyse : données exportées par le workflow « Export données de calage » (release sources-calib).

## 2026-11-29 (soir) — observations européennes

Observations GBIF de 15 pays (Danemark, Suède, Norvège, Finlande, Pays-Bas, Belgique, Luxembourg,
Allemagne, Suisse, Autriche, Irlande, Tchéquie, Pologne, Italie, Slovénie ; Espagne, Portugal et
Royaume-Uni interrompus par la limite de débit de GBIF) : 57 500 observations des 12 espèces
(≤ 8 000 par espèce, réparties entre pays) et 420 000 traceurs d'effort. Météo : E-OBS v33 (0,25°),
ETP d'Oudin recalée mois par mois sur l'ETP SAFRAN. Altitude : Copernicus DEM.

Protocole : mêmes témoins que ci-dessus ; validation croisée par blocs d'années, **toujours évaluée
sur les observations françaises** ; « FR » = recalage sur la France seule, « FR + EU » = France + Europe.
Workflows « Données de calage Europe » et « Calage phénologique France + Europe » (module
`calib/honest.py`).

| Espèce | obs. FR / EU | VC FR | VC FR + EU | adopté |
|---|---|---|---|---|
| Bolet bai | 1354 / 5313 | +0.030 | +0.004 | non |
| Cèpe de Bordeaux | 1767 / 5581 | +0.086 | +0.092 | oui (délai 15.5 j) |
| Cèpe des pins | 160 / 2275 | +0.113 | +0.062 | non |
| Cèpe d'été / tête de nègre | 1106 / 3840 | +0.408 | +0.412 | non |
| Chanterelle jaunissante | 192 / 1967 | -0.321 | -0.157 | oui (délai 6.7 j) |
| Chanterelle en tube | 1017 / 3571 | -0.088 | -0.081 | oui (délai 9.5 j) |
| Coulemelle | 1718 / 5247 | +0.233 | +0.242 | non |
| Girolle | 1520 / 5211 | +0.036 | +0.041 | non |
| Lactaire délicieux / sanguin | 1122 / 4304 | -0.026 | -0.029 | non |
| Morille | 476 / 4104 | -0.225 | -0.304 | non |
| Pied de mouton | 1700 / 4269 | -0.013 | +0.001 | oui (délai 30.5 j) |
| Trompette de la mort | 683 / 3671 | +0.132 | +0.119 | non |

Les données européennes améliorent la prévision française pour 7 espèces sur 12 et la dégradent pour
5 (bolet bai, cèpe des pins, lactaires, morille, trompette) : leur rythme de pousse semble différer selon
les régions. Adopté seulement là où le gain dépasse 0,01 ou corrige un score négatif : cèpe de Bordeaux,
chanterelles jaunissante et en tube, pied de mouton (délai long, 30 j, à vérifier sur le terrain).

## 2026-11-30 — Espagne, Portugal, Royaume-Uni (téléchargement GBIF par compte)

Les trois pays manquants ont été ajoutés par l'API de téléchargement GBIF (compte du projet ; le
téléchargement et son DOI figurent dans l'espace « Downloads » du compte) : 18 pays, 60 000 observations
des 12 espèces après plafonnement, 521 000 traceurs. Même protocole, évalué sur la France.

| Espèce | obs. EU | VC FR | VC FR + EU (18 pays) |
|---|---|---|---|
| Bolet bai | 5366 | +0.030 | -0.005 |
| Cèpe de Bordeaux | 5626 | +0.109 | +0.102 |
| Cèpe des pins | 2576 | +0.113 | +0.027 |
| Cèpe d'été / tête de nègre | 4219 | +0.408 | +0.406 |
| Chanterelle jaunissante | 2272 | -0.121 | -0.143 |
| Chanterelle en tube | 3630 | -0.082 | -0.072 |
| Coulemelle | 5293 | +0.233 | +0.250 |
| Girolle | 5460 | +0.036 | +0.041 |
| Lactaire délicieux / sanguin | 4820 | -0.026 | -0.016 |
| Morille | 4322 | -0.225 | -0.254 |
| Pied de mouton | 4556 | -0.003 | +0.000 |
| Trompette de la mort | 3940 | +0.132 | +0.140 |

Les écarts entre « FR » et « FR + EU » restent de l'ordre de ±0,01, c'est-à-dire dans le bruit de la
validation croisée, et changent de signe par rapport au calage à 15 pays pour plusieurs espèces. Les
observations ibériques et britanniques n'apportent donc pas d'amélioration robuste : **aucun paramètre
n'est modifié** (v0.3.1 conservée). La limite vient désormais moins du nombre d'observations que de leur
nature (présences seules, effort d'observation imparfaitement corrigé) ; des comptages réguliers sur
placettes (La Chanéaz) seraient l'étape suivante.
