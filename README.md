# Odoo Module Generator

[![tests](https://github.com/Junmodeste/odoo-module-generator/actions/workflows/tests.yml/badge.svg)](https://github.com/Junmodeste/odoo-module-generator/actions/workflows/tests.yml)
[![Odoo 17 | 18 | 19 | 20](https://img.shields.io/badge/Odoo-17.0%20|%2018.0%20|%2019.0%20|%2020.0-714B67)](https://www.odoo.com)
[![License: LGPL-3](https://img.shields.io/badge/License-LGPL--3-blue.svg)](LICENSE)

🇫🇷 [Français](#français) · 🇬🇧 [English](#english)

## Français

`odoo-gen` est un outil en ligne de commande qui génère le squelette d'un module Odoo 17, 18, 19 ou 20 : manifeste, modèle, vues (liste, formulaire, recherche, action, menu), droits d'accès, test de base et README.
Il pose quelques questions (nom lisible, auteur, modèle, champs `nom:type`, options) ou fonctionne sans interaction via des arguments.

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
Add the chatter (messages, followers, activities)? [y/N]: y
Add multi-company support (company_id + record rule)? [y/N]: n
Add archiving (active field)? [y/N]: y
Add an automatic reference (ir.sequence)? [y/N]: y
Add a kanban view? [y/N]: y
Add demo data (3 records)? [y/N]: y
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
├── security/library_book_security.xml  # avec --company, jusqu'en 19
├── data/library_book_sequence.xml      # avec --sequence
├── demo/library_book_demo.xml          # avec --demo
└── tests/test_library_book.py
```

La vue de recherche reçoit un filtre par champ booléen et un « Regrouper par » par champ `many2one` ou `selection`.

### Options facultatives

Sans ces options, le module généré reste un modèle simple qui dépend de `base`. Chacune ajoute son test dans `tests/`, installé et lancé par la CI sur Odoo 17 à 20.

| Option | Ce qu'elle ajoute |
|---|---|
| `--chatter` | `mail.thread` + `mail.activity.mixin`, dépendance `mail`, suivi (`tracking=True`) du nom et des champs simples, chatter sous le formulaire (`<chatter/>` en 18+, `div.oe_chatter` en 17) |
| `--company` | `company_id` (société courante par défaut), `_check_company_auto`, règle multi-société (`ir.rule` en 17-19, ligne sans groupe de `ir.access.csv` en 20), `check_company=True` sur les `many2one`/`many2many` vers le modèle généré (lien vers une autre société refusé) |
| `--archive` | champ `active`, actions Archiver/Désarchiver, ruban « Archived » et filtre « Archived » |
| `--sequence` | champ `reference` en lecture seule rempli par une `ir.sequence` à la création (préfixe tiré du modèle : `library.book` → `BOOK/00001`) |
| `--kanban` | vue kanban en première vue de l'action : nom, référence et trois champs courts par carte, colonnes par le premier champ `selection` (gabarit `kanban-box` en 17, `card` en 18+) |
| `--demo` | trois enregistrements de démonstration (`demo/`), clés de sélection alternées ; chargés par défaut en 17/18, avec `--with-demo` à partir de 19 |

### Prérequis

- Python 3.10 ou plus récent (Jinja2 est installé automatiquement)
- Odoo 17, 18, 19 ou 20 pour installer les modules générés

### Installation

1. `git clone https://github.com/Junmodeste/odoo-module-generator.git && cd odoo-module-generator`
2. `pip install .`
3. `odoo-gen new mon_module` (ou `odoo-gen new mon_module --no-input --model x.y --field note:text`)

Options : `--title`, `--author`, `--model`, `--odoo-version 17.0|18.0|19.0|20.0` (défaut 19.0), `--field nom:type` (répétable), `--chatter`, `--company`, `--archive`, `--sequence`, `--kanban`, `--demo` (voir ci-dessus), `-o/--output`, `--no-input`. Types : `char`, `text`, `html`, `integer`, `float`, `boolean`, `date`, `datetime`, `many2one:<modèle>` (ex. `partner_id:many2one:res.partner`), `many2many:<modèle>` (ex. `tag_ids:many2many:res.partner.category`, affiché en étiquettes ; pour plusieurs `many2many` vers le même comodèle, donnez à chacun sa table de relation : `genre_ids:many2many:res.partner.category:library_book_genre_rel` ; vers le modèle lui-même, ex. `related_book_ids:many2many:library.book`, la table `library_book_related_book_rel` et ses colonnes `library_book_id`/`related_book_id` sont nommées pour vous), `one2many:<modèle>:<inverse>` (ex. `parent_id:many2one:library.book` puis `child_ids:one2many:library.book:parent_id` pour une hiérarchie ; le générateur ne crée qu'un modèle, donc le comodèle doit être le modèle généré et l'inverse un `many2one` vers lui déclaré dans la même commande ; affiché dans le formulaire seulement), `selection:<clé>,<clé>` (ex. `state:selection:draft,done`, libellés déduits des clés). Le champ `name` est toujours créé. Le manifeste dépend de `base` seul (`mail` avec `--chatter`) : pour un `many2one` ou un `many2many` vers un modèle d'un autre module (ex. `product.product`), ajoutez ce module (`product`) dans `depends`.

Tests de l'outil : `pip install .[test]` puis `pytest`.

### Versions supportées

Génère des modules pour Odoo **17.0**, **18.0**, **19.0** et **20.0** (`--odoo-version`, défaut 19.0). Selon la version : numéro du manifeste, vue liste `<tree>` en 17 et `<list>` en 18+, `view_mode` de l'action, droits d'accès dans `security/ir.access.csv` (colonne `operation`) en 20 au lieu de `ir.model.access.csv`. La CI installe et teste deux modules générés (sans option, et avec les quatre options) sur les images Community `odoo:17`, `odoo:18`, `odoo:19` et `odoo:20`.

### Licence

[LGPL-3](LICENSE)

### Auteur

Koffi Modeste Junior — [@Junmodeste](https://github.com/Junmodeste)

## English

`odoo-gen` is a command line tool that generates an Odoo 17, 18, 19 or 20 module skeleton: manifest, model, views (list, form, search, action, menu), access rights, a basic test and a README.
It asks a few questions (title, author, model, `name:type` fields, optional features) or runs non-interactively from arguments.

The search view gets a filter for each boolean field and a group-by for each `many2one` or `selection` field.

### Optional features

Without these options the generated module stays a plain model depending on `base`. Each one adds its own test in `tests/`, installed and run by the CI on Odoo 17 to 20.

| Option | What it adds |
|---|---|
| `--chatter` | `mail.thread` + `mail.activity.mixin`, `mail` dependency, tracking (`tracking=True`) of the name and simple fields, chatter below the form (`<chatter/>` in 18+, `div.oe_chatter` in 17) |
| `--company` | `company_id` (current company by default), `_check_company_auto`, multi-company rule (`ir.rule` in 17-19, group-less `ir.access.csv` row in 20), `check_company=True` on `many2one`/`many2many` fields to the generated model (links to another company are refused) |
| `--archive` | `active` field, Archive/Unarchive actions, "Archived" ribbon and filter |
| `--sequence` | read-only `reference` field filled by an `ir.sequence` at creation (prefix taken from the model: `library.book` → `BOOK/00001`) |
| `--kanban` | kanban view as the action's first view: name, reference and three short fields per card, columns by the first `selection` field (`kanban-box` template in 17, `card` in 18+) |
| `--demo` | three demo records (`demo/`), alternating selection keys; loaded by default in 17/18, with `--with-demo` from 19 |

### Requirements

- Python 3.10 or newer (Jinja2 is installed automatically)
- Odoo 17, 18, 19 or 20 to install the generated modules

### Installation

1. `git clone https://github.com/Junmodeste/odoo-module-generator.git && cd odoo-module-generator`
2. `pip install .`
3. `odoo-gen new my_module` (or `odoo-gen new my_module --no-input --model x.y --field note:text`)

Options: `--title`, `--author`, `--model`, `--odoo-version 17.0|18.0|19.0|20.0` (default 19.0), `--field name:type` (repeatable), `--chatter`, `--company`, `--archive`, `--sequence`, `--kanban`, `--demo` (see above), `-o/--output`, `--no-input`. Types: `char`, `text`, `html`, `integer`, `float`, `boolean`, `date`, `datetime`, `many2one:<model>` (e.g. `partner_id:many2one:res.partner`), `many2many:<model>` (e.g. `tag_ids:many2many:res.partner.category`, shown as tags; for several `many2many` to the same comodel, give each one its own relation table: `genre_ids:many2many:res.partner.category:library_book_genre_rel`; to the model itself, e.g. `related_book_ids:many2many:library.book`, the `library_book_related_book_rel` table and its `library_book_id`/`related_book_id` columns are named for you), `one2many:<model>:<inverse>` (e.g. `parent_id:many2one:library.book` then `child_ids:one2many:library.book:parent_id` for a hierarchy; the generator creates a single model, so the comodel must be the generated model and the inverse a `many2one` to it declared in the same command; shown in the form only), `selection:<key>,<key>` (e.g. `state:selection:draft,done`, labels derived from keys). A `name` field is always created. The manifest only depends on `base` (`mail` with `--chatter`): for a `many2one` or `many2many` to a model from another module (e.g. `product.product`), add that module (`product`) to `depends`.

Tool tests: `pip install .[test]` then `pytest`.

### Supported versions

Generates modules for Odoo **17.0**, **18.0**, **19.0** and **20.0** (`--odoo-version`, default 19.0). Per version: manifest number, `<tree>` list view in 17 and `<list>` in 18+, action `view_mode`, access rights in `security/ir.access.csv` (`operation` column) in 20 instead of `ir.model.access.csv`. CI installs and tests two generated modules (without options, and with all four) on the Community images `odoo:17`, `odoo:18`, `odoo:19` and `odoo:20`.

### License

[LGPL-3](LICENSE)

### Author

Koffi Modeste Junior — [@Junmodeste](https://github.com/Junmodeste)
