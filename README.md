# Arcanum Renaissance en français

Ce pack ajoute les textes, les dialogues et les voix de la campagne **Arcanum**
à l’édition anglaise du jeu. Il comprend aussi l’interface de Renaissance,
les textes du tutoriel et les logements. Les vidéos et les voix du tutoriel
restent dans leur langue d’origine.

## Installation

1. Installez [Arcanum Renaissance 2.6.1 ou ultérieur](https://github.com/adraenor/arcanum-modern/releases/latest) sur le jeu anglais.
2. Dans le lanceur, installez l’UAP 2.0.2 (Base + Race Mod) et les correctifs 1.2.0.
3. Si votre système est en français, acceptez le pack proposé. Vous pouvez aussi
   ouvrir **Game language** et choisir **Français · Download & select**.

Pour revenir à l’anglais, choisissez **Désactivé** dans **Langue du jeu**.
Le jeu français d’origine fonctionne directement, sans ce pack.

## Crédits

Philippe Tessier a participé à la traduction française. Merci à toute l’équipe
qui a traduit et doublé le jeu. Les [crédits et leurs sources](pack/notices/credits.txt)
accompagnent chaque version. Vous pouvez [signaler un nom manquant](https://github.com/adraenor/arcanum-renaissance-french-pack/issues)
en indiquant le rôle et une source permettant de le vérifier.

## Construire le pack

Exécutez `python3 build.py` à la racine du dépôt. Le dossier `dist/` contient
l’archive installable et son empreinte SHA-256. Les fichiers MES et DLG utilisent
Windows-1252 et le catalogue d’interface utilise UTF-8.
