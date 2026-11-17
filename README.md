# Odoo Module Generator

[![tests](https://github.com/Junmodeste/odoo-module-generator/actions/workflows/tests.yml/badge.svg)](https://github.com/Junmodeste/odoo-module-generator/actions/workflows/tests.yml)
[![Odoo 17 | 18 | 19 | 20](https://img.shields.io/badge/Odoo-17.0%20|%2018.0%20|%2019.0%20|%2020.0-714B67)](https://www.odoo.com)
[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](LICENSE)

🇫🇷 [Français](#français) · 🇬🇧 [English](#english)

## Français

`odoo-gen` est un outil en ligne de commande qui génère le squelette d'un module Odoo 17, 18, 19 ou 20 : manifeste, modèle, vues (liste, formulaire, recherche, action, menu), droits d'accès, test de base et README.
Il pose quelques questions (nom lisible, auteur, modèle, champs `nom:type`) ou fonctionne sans interaction via des arguments.

```console
$ odoo-gen new library_demo
Module title [Library Demo]: Bibliothèque
Author [Your Name]: Koffi Modeste Junior
Model name [library.demo]: library.book
Odoo version [19.0]: 19.0
Fields as name:type (char, text, html, integer, float, boolean, date, datetime, many2one, many2many, one2many, selection); empty line to finish.
  e.g. partner_id:many2one:res.partner, tag_ids:many2many:res.partner.category, state:selection:draft,done
  one2many needs its inverse many2one on the same model: parent_id:many2one:library.book,
  then child_ids:one2many:library.book:parent_id
Field: pages:integer
Field: author_id:many2one:res.partner
Field: tag_ids:many2many:res.partner.category
Field: state:selection:draft,available,borrowed
Field:
Module created in library_demo
```

Module généré (Odoo 19) :

```
library_demo/
├── __init__.py
├── __manifest__.py            # 19.0.1.0.0 (17.0.1.0.0 avec --odoo-version 17.0), LGPL-3
├── README.md
├── models/library_book.py     # champ name + vos champs
├── views/library_book_views.xml   # <list> (<tree> en 17), form, search, action, menu
├── security/ir.model.access.csv   # ir.access.csv en 20
└── tests/test_library_book.py
```

### Prérequis

- Python 3.10 ou plus récent (Jinja2 est installé automatiquement)
- Odoo 17, 18, 19 ou 20 pour installer les modules générés

### Installation

1. `git clone https://github.com/Junmodeste/odoo-module-generator.git && cd odoo-module-generator`
2. `pip install .`
3. `odoo-gen new mon_module` (ou `odoo-gen new mon_module --no-input --model x.y --field note:text`)

Options : `--title`, `--author`, `--model`, `--odoo-version 17.0|18.0|19.0|20.0` (défaut 19.0), `--field nom:type` (répétable), `-o/--output`, `--no-input`. Types : `char`, `text`, `html`, `integer`, `float`, `boolean`, `date`, `datetime`, `many2one:<modèle>` (ex. `partner_id:many2one:res.partner`), `many2many:<modèle>` (ex. `tag_ids:many2many:res.partner.category`, affiché en étiquettes ; pour plusieurs `many2many` vers le même comodèle, donnez à chacun sa table de relation : `genre_ids:many2many:res.partner.category:library_book_genre_rel` ; vers le modèle lui-même, ex. `related_book_ids:many2many:library.book`, la table `library_book_related_book_rel` et ses colonnes `library_book_id`/`related_book_id` sont nommées pour vous), `one2many:<modèle>:<inverse>` (ex. `parent_id:many2one:library.book` puis `child_ids:one2many:library.book:parent_id` pour une hiérarchie ; le générateur ne crée qu'un modèle, donc le comodèle doit être le modèle généré et l'inverse un `many2one` vers lui déclaré dans la même commande ; affiché dans le formulaire seulement), `selection:<clé>,<clé>` (ex. `state:selection:draft,done`, libellés déduits des clés). Le champ `name` est toujours créé. Le manifeste dépend de `base` seul : pour un `many2one` ou un `many2many` vers un modèle d'un autre module (ex. `product.product`), ajoutez ce module (`product`) dans `depends`.

Tests de l'outil : `pip install .[test]` puis `pytest`.

### Versions supportées

Génère des modules pour Odoo **17.0**, **18.0**, **19.0** et **20.0** (`--odoo-version`, défaut 19.0). Selon la version : numéro du manifeste, vue liste `<tree>` en 17 et `<list>` en 18+, `view_mode` de l'action, droits d'accès dans `security/ir.access.csv` (colonne `operation`) en 20 au lieu de `ir.model.access.csv`. La CI installe et teste un module généré sur les images Community `odoo:17`, `odoo:18`, `odoo:19` et `odoo:20`.

### Licence

[LGPL-3](LICENSE)

### Auteur

Koffi Modeste Junior — [@Junmodeste](https://github.com/Junmodeste)

## English

`odoo-gen` is a command line tool that generates an Odoo 17, 18, 19 or 20 module skeleton: manifest, model, views (list, form, search, action, menu), access rights, a basic test and a README.
It asks a few questions (title, author, model, `name:type` fields) or runs non-interactively from arguments.

### Requirements

- Python 3.10 or newer (Jinja2 is installed automatically)
- Odoo 17, 18, 19 or 20 to install the generated modules

### Installation

1. `git clone https://github.com/Junmodeste/odoo-module-generator.git && cd odoo-module-generator`
2. `pip install .`
3. `odoo-gen new my_module` (or `odoo-gen new my_module --no-input --model x.y --field note:text`)

Options: `--title`, `--author`, `--model`, `--odoo-version 17.0|18.0|19.0|20.0` (default 19.0), `--field name:type` (repeatable), `-o/--output`, `--no-input`. Types: `char`, `text`, `html`, `integer`, `float`, `boolean`, `date`, `datetime`, `many2one:<model>` (e.g. `partner_id:many2one:res.partner`), `many2many:<model>` (e.g. `tag_ids:many2many:res.partner.category`, shown as tags; for several `many2many` to the same comodel, give each one its own relation table: `genre_ids:many2many:res.partner.category:library_book_genre_rel`; to the model itself, e.g. `related_book_ids:many2many:library.book`, the `library_book_related_book_rel` table and its `library_book_id`/`related_book_id` columns are named for you), `one2many:<model>:<inverse>` (e.g. `parent_id:many2one:library.book` then `child_ids:one2many:library.book:parent_id` for a hierarchy; the generator creates a single model, so the comodel must be the generated model and the inverse a `many2one` to it declared in the same command; shown in the form only), `selection:<key>,<key>` (e.g. `state:selection:draft,done`, labels derived from keys). A `name` field is always created. The manifest only depends on `base`: for a `many2one` or `many2many` to a model from another module (e.g. `product.product`), add that module (`product`) to `depends`.

Tool tests: `pip install .[test]` then `pytest`.

### Supported versions

Generates modules for Odoo **17.0**, **18.0**, **19.0** and **20.0** (`--odoo-version`, default 19.0). Per version: manifest number, `<tree>` list view in 17 and `<list>` in 18+, action `view_mode`, access rights in `security/ir.access.csv` (`operation` column) in 20 instead of `ir.model.access.csv`. CI installs and tests a generated module on the Community images `odoo:17`, `odoo:18`, `odoo:19` and `odoo:20`.

### License

[LGPL-3](LICENSE)

### Author

Koffi Modeste Junior — [@Junmodeste](https://github.com/Junmodeste)
