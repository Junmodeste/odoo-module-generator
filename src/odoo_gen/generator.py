"""Validation des paramètres et rendu des templates Jinja2."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

# Types simples acceptés pour --field nom:type, et leur classe Odoo.
FIELD_TYPES = {
    "char": "Char",
    "text": "Text",
    "html": "Html",
    "integer": "Integer",
    "float": "Float",
    "boolean": "Boolean",
    "date": "Date",
    "datetime": "Datetime",
    # Types à paramètre : many2one:<modèle>, many2many:<modèle>, one2many:<modèle>:<inverse>,
    # selection:<clé>,<clé>...
    "many2one": "Many2one",
    "many2many": "Many2many",
    "one2many": "One2many",
    "selection": "Selection",
}

# Types relationnels qui prennent un comodèle en paramètre.
RELATIONAL_TYPES = ("many2one", "many2many")

# Versions d'Odoo ciblées par --odoo-version.
ODOO_VERSIONS = ("17.0", "18.0", "19.0", "20.0")
# Valeur par défaut gardée à 19.0 : passer à 20.0 changerait le résultat des commandes existantes.
DEFAULT_ODOO_VERSION = "19.0"

MODULE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
MODEL_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
FIELD_RE = re.compile(r"^[a-z][a-z0-9_]*$")
# Le champ `name` est toujours généré ; les autres noms réservés casseraient l'ORM.
RESERVED_FIELDS = {"name", "id", "create_uid", "create_date", "write_uid", "write_date", "display_name"}

# Template -> chemin de sortie (formaté avec les attributs de ModuleSpec).
FILES = {
    "__init__.py.j2": "__init__.py",
    "__manifest__.py.j2": "__manifest__.py",
    "README.md.j2": "README.md",
    "models/__init__.py.j2": "models/__init__.py",
    "models/model.py.j2": "models/{model_file}.py",
    "views/views.xml.j2": "views/{model_file}_views.xml",
    "security/access.csv.j2": "security/{access_file}",
    "tests/__init__.py.j2": "tests/__init__.py",
    "tests/test_model.py.j2": "tests/test_{model_file}.py",
}
# Règle multi-société en XML jusqu'à Odoo 19 (en 20 elle devient une ligne de ir.access.csv).
COMPANY_RULE_FILE = ("security/security.xml.j2", "security/{model_file}_security.xml")
SEQUENCE_FILE = ("data/sequence.xml.j2", "data/{model_file}_sequence.xml")
# Données de démonstration : chargées par défaut en 17 et 18, avec --with-demo à partir de 19.
DEMO_FILE = ("demo/demo.xml.j2", "demo/{model_file}_demo.xml")


class GeneratorError(ValueError):
    """Paramètre invalide ou dossier de sortie déjà présent."""


_IRREGULAR_PLURALS = {"child": "children", "person": "people", "man": "men", "woman": "women"}


def _plural(name):
    """Pluralise le dernier mot anglais d'un nom technique (tag → tags, child → children)."""
    head, _, word = name.rpartition("_")
    if word in _IRREGULAR_PLURALS:
        word = _IRREGULAR_PLURALS[word]
    elif word.endswith("ed"):  # participe/adjectif : related, linked restent tels quels
        pass
    elif word.endswith("y") and word[-2:-1] not in ("a", "e", "i", "o", "u", ""):
        word = word[:-1] + "ies"
    elif word.endswith(("s", "x", "z", "ch", "sh")):
        word += "es"
    else:
        word += "s"
    return f"{head}_{word}" if head else word


@dataclass
class Field:
    name: str
    type: str
    comodel: str = ""
    selection: list = field(default_factory=list)
    relation: str = ""  # table de relation explicite d'un many2many (sinon nom par défaut d'Odoo)
    inverse: str = ""  # many2one inverse d'un one2many

    @property
    def trackable(self):
        # Champs suivis dans le chatter : ni texte long ni x2many (valeurs illisibles dans un message).
        return self.type not in ("text", "html", "many2many", "one2many")

    @property
    def odoo_class(self):
        return FIELD_TYPES[self.type]

    @property
    def label(self):
        # Convention Odoo : partner_id s'affiche « Partner », tag_ids « Tags ».
        base = self.name
        if self.type == "many2one" and base.endswith("_id"):
            base = base[:-3]
        elif self.type in ("many2many", "one2many") and base.endswith("_ids"):
            base = _plural(base[:-4])
        return base.replace("_", " ").capitalize()

    @property
    def selection_items(self):
        return [(key, key.replace("_", " ").capitalize()) for key in self.selection]


@dataclass
class ModuleSpec:
    technical_name: str
    title: str
    author: str
    model: str
    fields: list = field(default_factory=list)
    odoo_version: str = DEFAULT_ODOO_VERSION
    chatter: bool = False  # mail.thread + mail.activity.mixin, chatter sous le formulaire
    company: bool = False  # champ company_id + règle multi-société
    archive: bool = False  # champ active : archivage, filtre « Archived » et ruban
    sequence: bool = False  # champ reference numéroté par ir.sequence à la création
    kanban: bool = False  # vue kanban (cartes), première vue de l'action
    demo: bool = False  # trois enregistrements de démonstration

    @property
    def depends(self):
        return ["mail"] if self.chatter else ["base"]

    @property
    def odoo_major(self):
        return int(self.odoo_version.split(".")[0])

    @property
    def access_file(self):
        # Odoo 20 fusionne ir.model.access et ir.rule dans ir.access (colonne operation = "crud").
        return "ir.access.csv" if self.odoo_major >= 20 else "ir.model.access.csv"

    @property
    def files(self):
        files = dict(FILES)
        if self.company and self.odoo_major < 20:
            files[COMPANY_RULE_FILE[0]] = COMPANY_RULE_FILE[1]
        if self.sequence:
            files[SEQUENCE_FILE[0]] = SEQUENCE_FILE[1]
        if self.demo:
            files[DEMO_FILE[0]] = DEMO_FILE[1]
        return files

    @property
    def demo_files(self):
        return [DEMO_FILE[1].format(model_file=self.model_file)] if self.demo else []

    @property
    def data_files(self):
        # Ordre de chargement du manifeste : droits, règles, données, puis vues.
        data = [f"security/{self.access_file}"]
        for template, output in (COMPANY_RULE_FILE, SEQUENCE_FILE):
            if template in self.files:
                data.append(output.format(model_file=self.model_file))
        data.append(f"views/{self.model_file}_views.xml")
        return data

    @property
    def sequence_prefix(self):
        # library.book -> BOOK/ ; library.book_loan -> BL/
        words = self.model.split(".")[-1].split("_")
        return (words[0][:4] if len(words) == 1 else "".join(w[0] for w in words)).upper() + "/"

    @property
    def kanban_fields(self):
        # Trois champs courts au plus sous le nom sur la carte (pas de texte long ni de one2many).
        return [f for f in self.fields if f.type not in ("text", "html", "one2many", "boolean")][:3]

    @property
    def kanban_group_by(self):
        # Colonnes par état si le modèle a un champ sélection (ex. state).
        return next((f.name for f in self.fields if f.type == "selection"), "")

    @property
    def view_mode(self):
        return f"kanban,{self.list_tag},form" if self.kanban else f"{self.list_tag},form"

    @property
    def list_tag(self):
        # La vue liste s'appelle <tree> jusqu'à Odoo 17, <list> à partir de 18.
        return "tree" if self.odoo_major < 18 else "list"

    @property
    def model_file(self):
        return self.model.replace(".", "_")

    @property
    def model_class(self):
        return "".join(part.capitalize() for part in re.split(r"[._]", self.model))

    @property
    def model_description(self):
        return self.model.split(".")[-1].replace("_", " ").capitalize()

    def is_self_relation(self, fld):
        return fld.type == "many2many" and fld.comodel == self.model

    def checks_company(self, fld):
        # check_company seulement vers le modèle généré : lui seul a sûrement un company_id.
        return self.company and fld.type in RELATIONAL_TYPES and fld.comodel == self.model

    @property
    def company_checked_fields(self):
        return [f for f in self.fields if self.checks_company(f)]

    def relation_table(self, fld):
        # Même règle que l'ORM (17, 18, 19) : tables des deux modèles triées, suffixe _rel.
        if fld.relation:
            return fld.relation
        if self.is_self_relation(fld):
            # L'ORM refuse le nom implicite quand les deux modèles sont identiques : on en propose un.
            return f"{self.model_file}_{fld.name.removesuffix('_ids')}_rel"
        tables = sorted([self.model_file, fld.comodel.replace(".", "_")])
        return "{}_{}_rel".format(*tables)

    def relation_columns(self, fld):
        # Many2many vers le modèle lui-même : les colonnes par défaut (<table>_id) seraient identiques.
        return f"{self.model_file}_id", f"{fld.name.removesuffix('_ids')}_id"

    def validate(self):
        if not MODULE_RE.match(self.technical_name):
            raise GeneratorError(
                f"Invalid module name {self.technical_name!r}: use lowercase letters, digits and underscores."
            )
        if not MODEL_RE.match(self.model):
            raise GeneratorError(f"Invalid model name {self.model!r}: expected something like 'library.book'.")
        if self.odoo_version not in ODOO_VERSIONS:
            raise GeneratorError(
                f"Unsupported Odoo version {self.odoo_version!r}: choose among {', '.join(ODOO_VERSIONS)}."
            )
        if not self.title.strip():
            raise GeneratorError("The module title cannot be empty.")
        if not self.author.strip():
            raise GeneratorError("The author cannot be empty.")
        names = [f.name for f in self.fields]
        duplicates = {n for n in names if names.count(n) > 1}
        if duplicates:
            raise GeneratorError(f"Duplicate field(s): {', '.join(sorted(duplicates))}.")
        if self.company and "company_id" in names:
            raise GeneratorError("Field 'company_id' is generated by --company: remove it from the fields.")
        if self.sequence and "reference" in names:
            raise GeneratorError("Field 'reference' is generated by --sequence: remove it from the fields.")
        if self.archive and "active" in names:
            raise GeneratorError("Field 'active' is generated by --archive: remove it from the fields.")
        by_name = {f.name: f for f in self.fields}
        for f in self.fields:
            if f.type != "one2many":
                continue
            # L'ORM lit comodel._fields[inverse] au chargement : sans many2one inverse, l'installation échoue.
            # Le générateur ne crée qu'un modèle, et un modèle existant n'a pas de many2one vers lui.
            if f.comodel != self.model:
                raise GeneratorError(
                    f"Field {f.name!r}: one2many only supports the generated model {self.model!r} as comodel "
                    "(its inverse many2one must exist on the comodel)."
                )
            inverse = by_name.get(f.inverse)
            if not inverse or inverse.type != "many2one" or inverse.comodel != self.model:
                raise GeneratorError(
                    f"Field {f.name!r}: inverse {f.inverse!r} must be a many2one field to {self.model!r} "
                    f"in the same module, e.g. {f.inverse}:many2one:{self.model}."
                )
        many2many = [f for f in self.fields if f.type == "many2many"]
        for f in many2many:
            if f.relation == self.model_file:
                raise GeneratorError(f"Field {f.name!r}: relation {f.relation!r} is the model's own table.")
            if self.is_self_relation(f):
                column1, column2 = self.relation_columns(f)
                if column1 == column2:
                    raise GeneratorError(
                        f"Field {f.name!r}: both columns of the relation table would be {column1!r}; "
                        "choose another field name (e.g. parent_ids)."
                    )
                if len(self.relation_table(f)) > 63:
                    raise GeneratorError(
                        f"Field {f.name!r}: relation table {self.relation_table(f)!r} exceeds 63 characters; "
                        "give a shorter one with name:many2many:model:relation."
                    )
        # Deux many2many sur la même table de relation partageraient leurs données.
        tables = [self.relation_table(f) for f in many2many]
        shared = {t for t in tables if tables.count(t) > 1}
        if shared:
            raise GeneratorError(
                f"Several many2many fields would share the relation table {', '.join(sorted(shared))}: "
                "give each one its own table with name:many2many:model:relation."
            )


def parse_field(text):
    """Transforme 'pages:integer', 'partner_id:many2one:res.partner',
    'tag_ids:many2many:res.partner.category' (table de relation optionnelle :
    'reader_ids:many2many:res.partner:library_book_reader_rel'),
    'child_ids:one2many:library.book:parent_id' ou
    'state:selection:draft,done' en Field ; lève GeneratorError si invalide."""
    name, sep, rest = text.strip().partition(":")
    ftype, _, param = rest.partition(":")
    name, ftype, param = name.strip(), ftype.strip().lower(), param.strip()
    if not sep or not name or not ftype:
        raise GeneratorError(f"Invalid field {text!r}: expected name:type, e.g. pages:integer.")
    if not FIELD_RE.match(name):
        raise GeneratorError(f"Invalid field name {name!r}: use lowercase letters, digits and underscores.")
    if name in RESERVED_FIELDS:
        raise GeneratorError(f"Field name {name!r} is reserved ('name' is always generated).")
    if ftype not in FIELD_TYPES:
        raise GeneratorError(f"Unknown field type {ftype!r}: choose among {', '.join(FIELD_TYPES)}.")
    if ftype == "many2many":
        comodel, _, relation = (part.strip() for part in param.partition(":"))
        if not MODEL_RE.match(comodel):
            raise GeneratorError(
                f"Invalid field {text!r}: expected name:many2many:model[:relation], e.g. tag_ids:many2many:res.partner.category."
            )
        # Nom de table PostgreSQL valide pour check_pg_name d'Odoo (63 caractères au plus).
        if ":" in param and (not FIELD_RE.match(relation) or len(relation) > 63):
            raise GeneratorError(
                f"Invalid relation table {relation!r}: use lowercase letters, digits and underscores (63 characters max)."
            )
        return Field(name, ftype, comodel=comodel, relation=relation)
    if ftype == "one2many":
        comodel, _, inverse = (part.strip() for part in param.partition(":"))
        if not MODEL_RE.match(comodel) or not FIELD_RE.match(inverse):
            raise GeneratorError(
                f"Invalid field {text!r}: expected name:one2many:model:inverse_field, "
                "e.g. child_ids:one2many:library.book:parent_id."
            )
        return Field(name, ftype, comodel=comodel, inverse=inverse)
    if ftype in RELATIONAL_TYPES:
        if not MODEL_RE.match(param):
            example = "partner_id:many2one:res.partner" if ftype == "many2one" else "tag_ids:many2many:res.partner.category"
            raise GeneratorError(f"Invalid field {text!r}: expected name:{ftype}:model, e.g. {example}.")
        return Field(name, ftype, comodel=param)
    if ftype == "selection":
        keys = [key.strip() for key in param.split(",")]
        if not param or not all(FIELD_RE.match(key) for key in keys):
            raise GeneratorError(f"Invalid field {text!r}: expected name:selection:key1,key2, e.g. state:selection:draft,done.")
        if len(set(keys)) != len(keys):
            raise GeneratorError(f"Invalid field {text!r}: duplicate selection key.")
        return Field(name, ftype, selection=keys)
    if param:
        raise GeneratorError(f"Invalid field {text!r}: type {ftype!r} takes no parameter.")
    return Field(name, ftype)


def _environment():
    env = Environment(
        loader=PackageLoader("odoo_gen", "templates/module"),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    # Chaîne Python valide entre guillemets doubles (apostrophes, accents, guillemets échappés).
    env.filters["pyrepr"] = lambda value: json.dumps(value, ensure_ascii=False)
    return env


def generate(spec, output_dir="."):
    """Écrit le module dans output_dir/<technical_name> et renvoie son chemin."""
    spec.validate()
    target = Path(output_dir) / spec.technical_name
    if target.exists():
        raise GeneratorError(f"{target} already exists.")
    env = _environment()
    for template_name, output in spec.files.items():
        path = target / output.format(model_file=spec.model_file, access_file=spec.access_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        content = env.get_template(template_name).render(spec=spec)
        path.write_text(content, encoding="utf-8", newline="\n")
    return target
