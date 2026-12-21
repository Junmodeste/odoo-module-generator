import ast
import csv
import xml.etree.ElementTree as ET

import pytest

from odoo_gen import cli
from odoo_gen.generator import GeneratorError, ModuleSpec, generate, parse_field

EXPECTED_FILES = {
    "__init__.py",
    "__manifest__.py",
    "README.md",
    "models/__init__.py",
    "models/library_book.py",
    "views/library_book_views.xml",
    "security/ir.model.access.csv",
    "tests/__init__.py",
    "tests/test_library_book.py",
}


@pytest.fixture
def spec():
    return ModuleSpec(
        "library_demo", "Library Demo", "Koffi's Lab", "library.book",
        [parse_field("pages:integer"), parse_field("price:float"), parse_field("summary:text")],
    )


def test_generates_all_files(tmp_path, spec):
    path = generate(spec, tmp_path)
    files = {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}
    assert files == EXPECTED_FILES


def test_python_files_compile_and_manifest_is_valid(tmp_path, spec):
    path = generate(spec, tmp_path)
    for py in path.rglob("*.py"):
        compile(py.read_text(encoding="utf-8"), str(py), "exec")
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["version"] == "19.0.1.0.0"
    assert manifest["license"] == "LGPL-3"
    assert manifest["author"] == "Koffi's Lab"  # apostrophe correctement échappée
    for data_file in manifest["data"]:
        assert (path / data_file).exists()


def test_model_fields(tmp_path, spec):
    model = (generate(spec, tmp_path) / "models/library_book.py").read_text(encoding="utf-8")
    assert "class LibraryBook(models.Model):" in model
    assert '_name = "library.book"' in model
    assert "pages = fields.Integer(" in model
    assert "price = fields.Float(" in model


def test_views_are_valid_odoo_19_xml(tmp_path, spec):
    root = ET.parse(generate(spec, tmp_path) / "views/library_book_views.xml").getroot()
    archs = {rec.get("id"): rec for rec in root.iter("record")}
    assert set(archs) == {
        "library_book_view_list", "library_book_view_form", "library_book_view_search", "library_book_action",
    }
    assert root.find(".//list") is not None and root.find(".//tree") is None
    list_fields = [f.get("name") for f in root.find(".//list").iter("field")]
    assert list_fields == ["name", "pages", "price"]  # pas de champ text en liste
    assert root.find("menuitem").get("action") == "library_book_action"


def test_access_csv(tmp_path, spec):
    with open(generate(spec, tmp_path) / "security/ir.model.access.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows == [{
        "id": "access_library_book_user", "name": "library.book user", "model_id:id": "model_library_book",
        "group_id:id": "base.group_user", "perm_read": "1", "perm_write": "1", "perm_create": "1", "perm_unlink": "1",
    }]


def test_access_csv_odoo_20(tmp_path, spec):
    # Odoo 20 remplace ir.model.access par ir.access : autre fichier, colonne operation.
    spec.odoo_version = "20.0"
    path = generate(spec, tmp_path)
    assert not (path / "security/ir.model.access.csv").exists()
    with open(path / "security/ir.access.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows == [{
        "id": "access_library_book_user", "name": "library.book user", "model_id:id": "model_library_book",
        "group_id:id": "base.group_user", "operation": "crud", "domain": "",
    }]
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert "security/ir.access.csv" in manifest["data"]


@pytest.mark.parametrize("version, tag", [("17.0", "tree"), ("18.0", "list"), ("19.0", "list"), ("20.0", "list")])
def test_views_and_manifest_follow_odoo_version(tmp_path, spec, version, tag):
    spec.odoo_version = version
    path = generate(spec, tmp_path)
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["version"] == f"{version}.1.0.0"
    root = ET.parse(path / "views/library_book_views.xml").getroot()
    other = "list" if tag == "tree" else "tree"
    assert root.find(f".//{tag}") is not None and root.find(f".//{other}") is None
    assert root.find(".//field[@name='view_mode']").text == f"{tag},form"
    assert f"Odoo {version[:2]} module" in (path / "README.md").read_text(encoding="utf-8")


def test_cli_odoo_version(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--odoo-version", "17.0"]) == 0
    manifest = ast.literal_eval((tmp_path / "library_demo/__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["version"] == "17.0.1.0.0"


def test_cli_rejects_unknown_odoo_version(tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--odoo-version", "16.0"])


def test_relational_and_selection_fields(tmp_path, spec):
    spec.fields = [
        parse_field("partner_id:many2one:res.partner"),
        parse_field("state:selection:draft, in_progress,done"),
    ]
    path = generate(spec, tmp_path)
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert 'partner_id = fields.Many2one("res.partner", string="Partner")' in model_src
    assert '[("draft", "Draft"), ("in_progress", "In progress"), ("done", "Done")]' in model_src
    search = ET.parse(path / "views/library_book_views.xml").getroot().find(".//search")
    assert [f.get("name") for f in search.iter("field")] == ["name", "partner_id", "state"]


def test_many2many_field(tmp_path, spec):
    spec.fields = [parse_field("tag_ids:many2many:res.partner.category")]
    path = generate(spec, tmp_path)
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert 'tag_ids = fields.Many2many("res.partner.category", string="Tags")' in model_src
    root = ET.parse(path / "views/library_book_views.xml").getroot()
    for view in ("list", "form"):
        field_node = root.find(f".//{view}//field[@name='tag_ids']")
        assert field_node.get("widget") == "many2many_tags"
    assert root.find(".//search/field[@name='tag_ids']") is not None


def test_two_many2many_to_same_comodel_rejected(tmp_path, spec):
    spec.fields = [parse_field("tag_ids:many2many:res.partner"), parse_field("reader_ids:many2many:res.partner")]
    with pytest.raises(GeneratorError, match="share the relation table library_book_res_partner_rel"):
        generate(spec, tmp_path)


def test_many2many_explicit_relation(tmp_path, spec):
    spec.fields = [
        parse_field("tag_ids:many2many:res.partner.category"),
        parse_field("genre_ids:many2many:res.partner.category:library_book_genre_rel"),
    ]
    model_src = (generate(spec, tmp_path) / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert 'tag_ids = fields.Many2many("res.partner.category", string="Tags")' in model_src
    assert (
        'genre_ids = fields.Many2many("res.partner.category", relation="library_book_genre_rel", string="Genres")'
        in model_src
    )


def test_many2many_to_model_itself(tmp_path, spec):
    spec.fields = [
        parse_field("related_ids:many2many:library.book"),
        parse_field("sequel_ids:many2many:library.book:library_book_sequel_link"),
    ]
    model_src = (generate(spec, tmp_path) / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    tree = ast.parse(model_src)
    calls = {
        node.targets[0].id: {kw.arg: kw.value.value for kw in node.value.keywords}
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and node.value.func.attr == "Many2many"
    }
    assert calls["related_ids"] == {
        "relation": "library_book_related_rel", "column1": "library_book_id", "column2": "related_id", "string": "Related",
    }
    assert calls["sequel_ids"]["relation"] == "library_book_sequel_link"
    assert calls["sequel_ids"]["column2"] == "sequel_id"


@pytest.mark.parametrize("fields_text, message", [
    # Table explicite identique au nom par défaut de l'autre champ.
    (["tag_ids:many2many:res.partner", "reader_ids:many2many:res.partner:library_book_res_partner_rel"], "share"),
    (["tag_ids:many2many:res.partner:book_rel", "reader_ids:many2many:res.users:book_rel"], "share"),
    (["tag_ids:many2many:res.partner:library_book"], "own table"),
    # Many2many vers le modèle lui-même.
    (["library_book_ids:many2many:library.book"], "both columns"),
    (["related_ids:many2many:library.book", "other_ids:many2many:library.book:library_book_related_rel"], "share"),
    (["r" * 52 + "_ids:many2many:library.book"], "63 characters"),
])
def test_invalid_many2many_relations(tmp_path, spec, fields_text, message):
    spec.fields = [parse_field(text) for text in fields_text]
    with pytest.raises(GeneratorError, match=message):
        generate(spec, tmp_path)


def test_one2many_field(tmp_path, spec):
    spec.fields = [
        parse_field("parent_id:many2one:library.book"),
        parse_field("child_ids:one2many:library.book:parent_id"),
    ]
    path = generate(spec, tmp_path)
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert 'child_ids = fields.One2many("library.book", "parent_id", string="Children")' in model_src
    root = ET.parse(path / "views/library_book_views.xml").getroot()
    assert root.find(".//form//field[@name='child_ids']") is not None
    assert root.find(".//list//field[@name='child_ids']") is None
    assert root.find(".//search/field[@name='child_ids']") is None


@pytest.mark.parametrize("fields_text, message", [
    (["child_ids:one2many:res.partner:parent_id"], "only supports the generated model"),
    (["child_ids:one2many:library.book:parent_id"], "inverse 'parent_id'"),
    (["parent_id:many2one:res.partner", "child_ids:one2many:library.book:parent_id"], "inverse 'parent_id'"),
    (["pages:integer", "child_ids:one2many:library.book:pages"], "inverse 'pages'"),
])
def test_invalid_one2many(tmp_path, spec, fields_text, message):
    spec.fields = [parse_field(text) for text in fields_text]
    with pytest.raises(GeneratorError, match=message):
        generate(spec, tmp_path)


@pytest.mark.parametrize("text", [
    "pages", "pages:", "Pages:integer", "name:char", "x:money", "2x:char",
    "partner_id:many2one", "partner_id:many2one:partner", "tag_ids:many2many", "state:selection", "state:selection:a,,b",
    "state:selection:Draft", "state:selection:a,a", "pages:integer:10",
    "tag_ids:many2many:res.partner:", "tag_ids:many2many:res.partner:Book-Rel", "tag_ids:many2many:res.partner:" + "x" * 64,
    "partner_id:many2one:res.partner:rel",
    "child_ids:one2many", "child_ids:one2many:library.book", "child_ids:one2many:library.book:",
    "child_ids:one2many:book:parent_id",
])
def test_invalid_fields(text):
    with pytest.raises(GeneratorError):
        parse_field(text)


@pytest.mark.parametrize("kwargs", [
    {"technical_name": "Library"},
    {"model": "book"},
    {"title": " "},
    {"odoo_version": "16.0"},
    {"fields": [parse_field("pages:integer"), parse_field("pages:float")]},
])
def test_invalid_spec(tmp_path, spec, kwargs):
    for key, value in kwargs.items():
        setattr(spec, key, value)
    with pytest.raises(GeneratorError):
        generate(spec, tmp_path)


def test_refuses_existing_directory(tmp_path, spec):
    generate(spec, tmp_path)
    with pytest.raises(GeneratorError):
        generate(spec, tmp_path)


def test_cli_non_interactive(tmp_path, capsys):
    code = cli.main([
        "new", "library_demo", "--no-input", "-o", str(tmp_path),
        "--title", "Library", "--author", "Me", "--model", "library.book", "--field", "pages:integer",
    ])
    assert code == 0
    assert (tmp_path / "library_demo/models/library_book.py").exists()
    assert "Module created" in capsys.readouterr().out


def test_cli_defaults(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path)]) == 0
    assert (tmp_path / "library_demo/models/library_demo.py").exists()


def test_cli_error_exit_code(tmp_path, capsys):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--field", "bad"]) == 1
    assert "error:" in capsys.readouterr().err


def test_cli_interactive(tmp_path, monkeypatch):
    answers = iter(["Ma Bibliothèque", "Koffi", "library.book", "17.0", "pages:integer", "oops", "price:float", "",
                    "", "", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    assert cli.main(["new", "library_demo", "-o", str(tmp_path)]) == 0
    manifest = ast.literal_eval((tmp_path / "library_demo/__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["name"] == "Ma Bibliothèque"
    assert manifest["version"] == "17.0.1.0.0"
    model = (tmp_path / "library_demo/models/library_book.py").read_text(encoding="utf-8")
    assert "pages = fields.Integer(" in model and "price = fields.Float(" in model


def test_no_chatter_by_default(tmp_path, spec):
    path = generate(spec, tmp_path)
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["depends"] == ["base"]
    assert "_inherit" not in (path / "models/library_book.py").read_text(encoding="utf-8")
    assert "chatter" not in (path / "views/library_book_views.xml").read_text(encoding="utf-8")


@pytest.mark.parametrize("version", ["17.0", "18.0", "19.0", "20.0"])
def test_chatter(tmp_path, spec, version):
    spec.odoo_version, spec.chatter = version, True
    path = generate(spec, tmp_path)
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["depends"] == ["mail"]
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert '_inherit = ["mail.thread", "mail.activity.mixin"]' in model_src
    assert "name = fields.Char(required=True, tracking=True)" in model_src
    assert 'pages = fields.Integer(string="Pages", tracking=True)' in model_src
    assert 'summary = fields.Text(string="Summary")' in model_src  # texte long non suivi
    form = ET.parse(path / "views/library_book_views.xml").getroot().find(".//form")
    # <chatter/> à partir de 18 ; en 17, div.oe_chatter avec les trois champs du chatter.
    if version == "17.0":
        assert form.find("chatter") is None
        div = form.find("div[@class='oe_chatter']")
        assert [f.get("name") for f in div.iter("field")] == ["message_follower_ids", "activity_ids", "message_ids"]
    else:
        assert form.find("chatter") is not None and form.find("div") is None
    assert form[-1].tag in ("chatter", "div")  # après la feuille, pas dedans
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert "def test_chatter(self):" in test_src and "def test_name_tracking(self):" in test_src


def test_cli_chatter(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--chatter"]) == 0
    manifest = ast.literal_eval((tmp_path / "library_demo/__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["depends"] == ["mail"]


@pytest.mark.parametrize("version", ["17.0", "18.0", "19.0"])
def test_company_rule_xml(tmp_path, spec, version):
    spec.odoo_version, spec.company = version, True
    path = generate(spec, tmp_path)
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["data"] == [
        "security/ir.model.access.csv", "security/library_book_security.xml", "views/library_book_views.xml",
    ]
    rule = ET.parse(path / "security/library_book_security.xml").getroot().find("record")
    assert rule.get("model") == "ir.rule"
    assert rule.find("field[@name='model_id']").get("ref") == "model_library_book"
    assert rule.find("field[@name='domain_force']").text == "[('company_id', 'in', company_ids)]"
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert "_check_company_auto = True" in model_src
    assert 'company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)' in model_src
    root = ET.parse(path / "views/library_book_views.xml").getroot()
    for view in ("list" if version != "17.0" else "tree", "form"):
        field = root.find(f".//{view}//field[@name='company_id']")
        assert field.get("groups") == "base.group_multi_company"
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert "def test_company_rule(self):" in test_src


def test_company_rule_odoo_20(tmp_path, spec):
    # En 20, la règle est une ligne sans groupe de ir.access.csv (pas de fichier ir.rule).
    spec.odoo_version, spec.company = "20.0", True
    path = generate(spec, tmp_path)
    assert not (path / "security/library_book_security.xml").exists()
    with open(path / "security/ir.access.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows[1] == {
        "id": "rule_library_book_company", "name": "library.book multi-company", "model_id:id": "model_library_book",
        "group_id:id": "", "operation": "crud", "domain": "[('company_id', 'in', company_ids)]",
    }
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["data"] == ["security/ir.access.csv", "views/library_book_views.xml"]


def test_check_company_on_relations_to_generated_model(tmp_path, spec):
    spec.company = True
    spec.fields = [
        parse_field("parent_id:many2one:library.book"), parse_field("partner_id:many2one:res.partner"),
        parse_field("related_book_ids:many2many:library.book"),
    ]
    path = generate(spec, tmp_path)
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    assert 'parent_id = fields.Many2one("library.book", string="Parent", check_company=True)' in model_src
    # Comodèle externe : on ne sait pas s'il a un company_id, pas de check_company.
    assert 'partner_id = fields.Many2one("res.partner", string="Partner")' in model_src
    assert model_src.count("check_company=True") == 2
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert test_src.startswith("from odoo.exceptions import UserError\nfrom odoo.tests import")
    assert test_src.count("def test_check_company(self):") == 1
    assert '"parent_id": other.id' in test_src


@pytest.mark.parametrize("version, hidden", [("17.0", 1), ("18.0", 0), ("20.0", 0)])
def test_check_company_form_field_odoo_17(tmp_path, spec, version, hidden):
    # En 17, le domaine de check_company lit company_id : il doit être dans le formulaire sans groupe.
    spec.odoo_version, spec.company = version, True
    spec.fields = [parse_field("parent_id:many2one:library.book")]
    form = ET.parse(generate(spec, tmp_path) / "views/library_book_views.xml").getroot().find(".//form")
    assert len(form.findall(".//field[@name='company_id'][@invisible='1']")) == hidden


def test_no_check_company_without_company_option(tmp_path, spec):
    spec.fields = [parse_field("parent_id:many2one:library.book")]
    path = generate(spec, tmp_path)
    assert "check_company" not in (path / "models/library_book.py").read_text(encoding="utf-8")
    assert "UserError" not in (path / "tests/test_library_book.py").read_text(encoding="utf-8")


def test_company_field_conflict(tmp_path, spec):
    spec.company = True
    spec.fields.append(parse_field("company_id:many2one:res.company"))
    with pytest.raises(GeneratorError, match="--company"):
        generate(spec, tmp_path)


def test_no_company_by_default(tmp_path, spec):
    path = generate(spec, tmp_path)
    assert "company" not in (path / "models/library_book.py").read_text(encoding="utf-8")
    assert not (path / "security/library_book_security.xml").exists()


def test_cli_company(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--company"]) == 0
    assert (tmp_path / "library_demo/security/library_demo_security.xml").exists()


@pytest.mark.parametrize("version", ["17.0", "18.0", "19.0", "20.0"])
def test_archive(tmp_path, spec, version):
    spec.odoo_version, spec.archive = version, True
    path = generate(spec, tmp_path)
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    assert "active = fields.Boolean(default=True)" in model_src
    root = ET.parse(path / "views/library_book_views.xml").getroot()
    sheet = root.find(".//form/sheet")
    ribbon = sheet.find("widget[@name='web_ribbon']")
    assert ribbon.get("invisible") == "active" and ribbon.get("bg_color") == "text-bg-danger"
    # Un champ cité dans invisible doit être présent dans la vue (sinon ParseError en 17).
    assert sheet.find("field[@name='active']").get("invisible") == "1"
    archived = root.find(".//search/filter[@name='inactive']")
    assert archived.get("domain") == "[('active', '=', False)]"
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert "def test_archive(self):" in test_src


def test_no_archive_by_default(tmp_path, spec):
    path = generate(spec, tmp_path)
    assert "active" not in (path / "models/library_book.py").read_text(encoding="utf-8")
    assert "web_ribbon" not in (path / "views/library_book_views.xml").read_text(encoding="utf-8")


def test_archive_field_conflict(tmp_path, spec):
    spec.archive = True
    spec.fields.append(parse_field("active:boolean"))
    with pytest.raises(GeneratorError, match="--archive"):
        generate(spec, tmp_path)


def test_cli_archive(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--archive"]) == 0
    assert "active = fields.Boolean" in (tmp_path / "library_demo/models/library_demo.py").read_text(encoding="utf-8")


def test_sequence(tmp_path, spec):
    spec.sequence = True
    path = generate(spec, tmp_path)
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["data"] == [
        "security/ir.model.access.csv", "data/library_book_sequence.xml", "views/library_book_views.xml",
    ]
    root = ET.parse(path / "data/library_book_sequence.xml").getroot()
    assert root.get("noupdate") == "1"
    seq = {f.get("name"): f.text for f in root.find("record[@model='ir.sequence']").iter("field")}
    assert seq["code"] == "library.book" and seq["prefix"] == "BOOK/" and seq["padding"] == "5"
    model_src = (path / "models/library_book.py").read_text(encoding="utf-8")
    compile(model_src, "model.py", "exec")
    assert model_src.startswith("from odoo import api, fields, models")
    assert 'reference = fields.Char(required=True, readonly=True, copy=False, default="New")' in model_src
    assert "@api.model_create_multi" in model_src and 'next_by_code("library.book")' in model_src
    views = ET.parse(path / "views/library_book_views.xml").getroot()
    assert views.find(".//list/field").get("name") == "reference"
    assert views.find(".//form//h1/field").get("name") == "reference"
    assert views.find(".//search/field[@name='reference']") is not None
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert 'startswith("BOOK/")' in test_src


@pytest.mark.parametrize("model, prefix", [("library.book", "BOOK/"), ("library.book_loan", "BL/"), ("x.ab", "AB/")])
def test_sequence_prefix(model, prefix):
    assert ModuleSpec("m", "M", "A", model).sequence_prefix == prefix


def test_no_sequence_by_default(tmp_path, spec):
    path = generate(spec, tmp_path)
    assert not (path / "data").exists()
    assert (path / "models/library_book.py").read_text(encoding="utf-8").startswith("from odoo import fields, models")


def test_sequence_field_conflict(tmp_path, spec):
    spec.sequence = True
    spec.fields.append(parse_field("reference:char"))
    with pytest.raises(GeneratorError, match="--sequence"):
        generate(spec, tmp_path)


def test_cli_sequence(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--sequence"]) == 0
    assert (tmp_path / "library_demo/data/library_demo_sequence.xml").exists()


@pytest.mark.parametrize("version, template", [("17.0", "kanban-box"), ("18.0", "card"), ("19.0", "card"), ("20.0", "card")])
def test_kanban(tmp_path, spec, version, template):
    spec.odoo_version, spec.kanban, spec.sequence = version, True, True
    spec.fields = [
        parse_field("summary:text"), parse_field("partner_id:many2one:res.partner"),
        parse_field("tag_ids:many2many:res.partner.category"), parse_field("state:selection:draft,done"),
        parse_field("due_on:date"), parse_field("pages:integer"),
    ]
    path = generate(spec, tmp_path)
    root = ET.parse(path / "views/library_book_views.xml").getroot()
    kanban = root.find("record[@id='library_book_view_kanban']/field[@name='arch']/kanban")
    assert kanban.get("default_group_by") == "state"
    card = kanban.find(f"templates/t[@t-name='{template}']")
    names = [f.get("name") for f in card.iter("field")]
    # Nom, référence, puis trois champs courts au plus (ni texte long ni au-delà de trois).
    assert names == ["name", "reference", "partner_id", "tag_ids", "state"]
    assert card.find(".//field[@name='tag_ids']").get("widget") == "many2many_tags"
    action = root.find("record[@id='library_book_action']/field[@name='view_mode']").text
    assert action == f"kanban,{'tree' if version == '17.0' else 'list'},form"
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert f'assertIn("{template}"' in test_src


def test_no_kanban_by_default(tmp_path, spec):
    text = (generate(spec, tmp_path) / "views/library_book_views.xml").read_text(encoding="utf-8")
    assert "kanban" not in text and "</record>\n\n    <record" in text and "\n\n\n" not in text


def test_kanban_without_selection_has_no_group_by(tmp_path, spec):
    spec.kanban = True
    path = generate(spec, tmp_path)
    kanban = ET.parse(path / "views/library_book_views.xml").getroot().find(".//kanban")
    assert kanban.get("default_group_by") is None
    assert "\n\n\n" not in (path / "views/library_book_views.xml").read_text(encoding="utf-8")


def test_cli_kanban(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--kanban"]) == 0
    assert "_view_kanban" in (tmp_path / "library_demo/views/library_demo_views.xml").read_text(encoding="utf-8")


def test_demo(tmp_path, spec):
    spec.demo = True
    spec.fields.append(parse_field("state:selection:draft,done"))
    path = generate(spec, tmp_path)
    manifest = ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["demo"] == ["demo/library_book_demo.xml"]
    assert "demo/library_book_demo.xml" not in manifest["data"]
    records = ET.parse(path / "demo/library_book_demo.xml").getroot().findall("record")
    assert [r.get("id") for r in records] == ["library_book_demo_1", "library_book_demo_2", "library_book_demo_3"]
    assert all(r.get("model") == "library.book" for r in records)
    assert [r.find("field[@name='name']").text for r in records] == ["Book 1", "Book 2", "Book 3"]
    # Les clés de sélection tournent : la vue kanban groupée a plusieurs colonnes.
    assert [r.find("field[@name='state']").text for r in records] == ["draft", "done", "draft"]
    test_src = (path / "tests/test_library_book.py").read_text(encoding="utf-8")
    compile(test_src, "test.py", "exec")
    assert 'self.env.ref("base.module_library_demo").demo' in test_src


def test_no_demo_by_default(tmp_path, spec):
    path = generate(spec, tmp_path)
    assert not (path / "demo").exists()
    assert "demo" not in ast.literal_eval((path / "__manifest__.py").read_text(encoding="utf-8"))


def test_cli_demo(tmp_path):
    assert cli.main(["new", "library_demo", "--no-input", "-o", str(tmp_path), "--demo"]) == 0
    assert (tmp_path / "library_demo/demo/library_demo_demo.xml").exists()


def test_search_filters_and_group_by(tmp_path, spec):
    spec.fields = [
        parse_field("available:boolean"), parse_field("partner_id:many2one:res.partner"),
        parse_field("state:selection:draft,done"), parse_field("pages:integer"),
    ]
    search = ET.parse(generate(spec, tmp_path) / "views/library_book_views.xml").getroot().find(".//search")
    flt = search.find("filter[@name='filter_available']")
    assert flt.get("string") == "Available" and flt.get("domain") == "[('available', '=', True)]"
    group_by = {f.get("name"): f.get("context") for f in search.find("group").iter("filter")}
    assert group_by == {
        "groupby_partner_id": "{'group_by': 'partner_id'}", "groupby_state": "{'group_by': 'state'}",
    }


def test_no_search_filters_without_matching_fields(tmp_path, spec):
    search = ET.parse(generate(spec, tmp_path) / "views/library_book_views.xml").getroot().find(".//search")
    assert search.find("filter") is None and search.find("group") is None and search.find("separator") is None


def test_cli_interactive_options(tmp_path, monkeypatch):
    # --chatter passé en argument n'est pas redemandé ; « maybe » est redemandé.
    answers = iter(["Lib", "Me", "library.book", "19.0", "", "y", "maybe", "n", "yes", "", "y"])
    prompts = []

    def fake_input(prompt=""):
        prompts.append(prompt)
        return next(answers)

    monkeypatch.setattr("builtins.input", fake_input)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    assert cli.main(["new", "library_demo", "-o", str(tmp_path), "--chatter"]) == 0
    assert not any("chatter" in p for p in prompts)
    model = (tmp_path / "library_demo/models/library_book.py").read_text(encoding="utf-8")
    assert "mail.thread" in model and "company_id" in model and "active =" not in model and "reference =" in model
    assert (tmp_path / "library_demo/demo/library_book_demo.xml").exists()
    assert next(answers, None) is None


@pytest.mark.parametrize("text, label", [
    ("tag_ids:many2many:res.partner.category", "Tags"),
    ("child_ids:one2many:library.book:parent_id", "Children"),
    ("related_ids:many2many:library.book", "Related"),
    ("category_ids:many2many:product.category", "Categories"),
    ("day_ids:many2many:res.partner", "Days"),
    ("box_ids:many2many:res.partner", "Boxes"),
    ("sale_branch_ids:many2many:res.partner", "Sale branches"),
    ("partner_id:many2one:res.partner", "Partner"),
])
def test_relational_labels(text, label):
    assert parse_field(text).label == label
