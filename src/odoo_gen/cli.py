"""Point d'entrée `odoo-gen`.

    odoo-gen new library_demo                      # questions interactives
    odoo-gen new library_demo --no-input \\
        --title "Library" --author "Me" --model library.book \\
        --field pages:integer --field price:float --odoo-version 17.0
    odoo-gen new library_demo --no-input --chatter --company --archive --sequence --kanban --demo
"""
import argparse
import sys

from . import __version__
from .generator import (
    DEFAULT_ODOO_VERSION,
    FIELD_TYPES,
    ODOO_VERSIONS,
    GeneratorError,
    ModuleSpec,
    generate,
    parse_field,
)


def _ask(prompt, default):
    answer = input(f"{prompt} [{default}]: ").strip()
    return answer or default


def _ask_yes_no(prompt):
    while True:
        answer = input(f"{prompt} [y/N]: ").strip().lower()
        if answer in ("", "n", "no"):
            return False
        if answer in ("y", "yes"):
            return True
        print("  answer y or n")


# Options facultatives : (attribut d'argparse, question posée en mode interactif).
OPTIONS = (
    ("chatter", "Add the chatter (messages, followers, activities)?"),
    ("company", "Add multi-company support (company_id + record rule)?"),
    ("archive", "Add archiving (active field)?"),
    ("sequence", "Add an automatic reference (ir.sequence)?"),
    ("kanban", "Add a kanban view?"),
    ("demo", "Add demo data (3 records)?"),
)


def _ask_fields():
    fields = []
    print(f"Fields as name:type ({', '.join(FIELD_TYPES)}); empty line to finish.")
    print("  e.g. partner_id:many2one:res.partner, tag_ids:many2many:res.partner.category, state:selection:draft,done")
    print("  one2many needs its inverse many2one on the same model: parent_id:many2one:library.book,")
    print("  then child_ids:one2many:library.book:parent_id")
    while True:
        answer = input("Field: ").strip()
        if not answer:
            return fields
        try:
            fields.append(parse_field(answer))
        except GeneratorError as exc:
            print(f"  {exc}")


def build_spec(args, interactive):
    name = args.name
    defaults = {
        "title": args.title or name.replace("_", " ").title(),
        "author": args.author or "Your Name",
        "model": args.model or name.replace("_", "."),
        "odoo_version": args.odoo_version or DEFAULT_ODOO_VERSION,
    }
    fields = [parse_field(f) for f in args.field]
    if interactive:
        # On ne pose que les questions dont la réponse n'a pas été passée en argument.
        if not args.title:
            defaults["title"] = _ask("Module title", defaults["title"])
        if not args.author:
            defaults["author"] = _ask("Author", defaults["author"])
        if not args.model:
            defaults["model"] = _ask("Model name", defaults["model"])
        if not args.odoo_version:
            defaults["odoo_version"] = _ask("Odoo version", defaults["odoo_version"])
        if not args.field:
            fields = _ask_fields()
    options = {option: getattr(args, option) for option, _question in OPTIONS}
    if interactive:
        # Une option déjà passée en argument n'est pas redemandée.
        for option, question in OPTIONS:
            if not options[option]:
                options[option] = _ask_yes_no(question)
    if "." not in defaults["model"]:
        defaults["model"] = f"{name}.{defaults['model']}"
    return ModuleSpec(name, defaults["title"], defaults["author"], defaults["model"], fields,
                      defaults["odoo_version"], **options)


def make_parser():
    parser = argparse.ArgumentParser(prog="odoo-gen", description="Odoo module skeleton generator.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new", help="create a new module")
    new.add_argument("name", help="technical module name, e.g. library_demo")
    new.add_argument("--title", help="human readable name")
    new.add_argument("--author", help="manifest author")
    new.add_argument("--model", help="model name, e.g. library.book")
    # --version est déjà pris par la version de l'outil, d'où --odoo-version.
    new.add_argument("--odoo-version", choices=ODOO_VERSIONS,
                     help=f"target Odoo version (default: {DEFAULT_ODOO_VERSION})")
    new.add_argument("--field", action="append", default=[], metavar="NAME:TYPE",
                     help=f"extra field (repeatable); types: {', '.join(FIELD_TYPES)}")
    new.add_argument("--chatter", action="store_true",
                     help="add the chatter (messages, followers, activities); depends on mail")
    new.add_argument("--company", action="store_true",
                     help="add a company_id field and a multi-company record rule")
    new.add_argument("--archive", action="store_true",
                     help="add an active field (archive/unarchive, Archived filter and ribbon)")
    new.add_argument("--sequence", action="store_true",
                     help="add a reference field numbered by an ir.sequence at creation")
    new.add_argument("--kanban", action="store_true",
                     help="add a kanban view (cards), first view of the action")
    new.add_argument("--demo", action="store_true",
                     help="add 3 demo records (loaded with --with-demo from Odoo 19)")
    new.add_argument("-o", "--output", default=".", help="parent directory (default: current)")
    new.add_argument("--no-input", action="store_true", help="never ask questions, use defaults")
    return parser


def main(argv=None):
    args = make_parser().parse_args(argv)
    interactive = not args.no_input and sys.stdin.isatty()
    try:
        spec = build_spec(args, interactive)
        path = generate(spec, args.output)
    except GeneratorError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Module created in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
